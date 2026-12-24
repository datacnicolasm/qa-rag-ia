"""Materializa Volumes de Databricks Apps en una caché local del motor."""

from __future__ import annotations

import json
import logging
import os
import shutil
import threading
from dataclasses import dataclass
from pathlib import Path

from src.config import resolve_app_path
from src.storage.uc_files import (
    UcFilesClient,
    UcVolumeError,
    needs_files_api,
    normalize_volume_path,
)


LOGGER = logging.getLogger("qa_rag.storage")
CACHE_ENV = "QA_RAG_CACHE_DIR"
DEFAULT_CACHE_DIR = Path("/tmp/qa_rag_ia")
_SYNC_LOCK = threading.Lock()


class RuntimePathError(RuntimeError):
    """Error controlado al preparar las carpetas de ejecución."""


@dataclass(frozen=True)
class RuntimePaths:
    """Rutas que usa el dashboard: caché local y Volume original."""

    input_dir: Path
    output_dir: Path
    volume_input_dir: Path
    volume_output_dir: Path
    uses_files_api: bool


def cache_root() -> Path:
    """Devuelve la carpeta local donde se copian los archivos del Volume."""
    configured = (os.getenv(CACHE_ENV) or "").strip()
    return Path(configured) if configured else DEFAULT_CACHE_DIR


def _relative_to_remote(remote_root: str, remote_path: str) -> Path:
    root = normalize_volume_path(remote_root)
    current = normalize_volume_path(remote_path)
    if current == root:
        return Path()
    prefix = root + "/"
    if not current.startswith(prefix):
        raise RuntimePathError(f"La ruta {current} no pertenece a {root}.")
    return Path(current[len(prefix) :])


def download_tree(client: UcFilesClient, remote_dir: str | Path, local_dir: Path) -> None:
    """Copia un directorio remoto a disco local y elimina restos que ya no existen."""
    remote_root = normalize_volume_path(remote_dir)
    if not client.directory_exists(remote_root):
        raise RuntimePathError(f"La carpeta del Volume no existe: {remote_root}")

    local_dir.mkdir(parents=True, exist_ok=True)
    remote_files: set[str] = set()
    remote_dirs: set[str] = set()

    for entry in client.walk(remote_root):
        relative = _relative_to_remote(remote_root, entry.path)
        target = local_dir / relative
        if entry.is_directory:
            target.mkdir(parents=True, exist_ok=True)
            remote_dirs.add(relative.as_posix())
            continue
        client.download_file(entry.path, target)
        remote_files.add(relative.as_posix())

    for local_path in sorted(local_dir.rglob("*"), reverse=True):
        relative = local_path.relative_to(local_dir).as_posix()
        if local_path.is_file() and relative not in remote_files:
            local_path.unlink()
        elif local_path.is_dir() and relative not in remote_dirs:
            try:
                local_path.rmdir()
            except OSError:
                shutil.rmtree(local_path)


def upload_tree(client: UcFilesClient, local_dir: Path, remote_dir: str | Path) -> None:
    """Sube un directorio local completo hacia el Volume."""
    remote_root = normalize_volume_path(remote_dir)
    client.ensure_directory(remote_root)
    if not local_dir.exists():
        return
    for local_path in sorted(local_dir.rglob("*")):
        relative = local_path.relative_to(local_dir).as_posix()
        remote_path = f"{remote_root}/{relative}"
        if local_path.is_dir():
            client.ensure_directory(remote_path)
            continue
        if local_path.is_file():
            client.upload_file(local_path, remote_path)


def _rewrite_latest_path(local_output: Path) -> None:
    """Ajusta `latest.json` para que apunte a la carpeta local de la corrida."""
    latest_path = local_output / "latest.json"
    if not latest_path.is_file():
        return
    try:
        payload = json.loads(latest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return
    run_id = str(payload.get("run_id") or "").strip()
    if not run_id:
        return
    local_run = local_output / f"run_{run_id}"
    if local_run.is_dir():
        payload["path"] = str(local_run)
        latest_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def prepare_runtime_paths(
    config: dict,
    root: str | Path,
    client: UcFilesClient | None = None,
) -> RuntimePaths:
    """Resuelve las carpetas de entrada y salida para local o Databricks Apps.

    En Databricks Apps descarga el Volume a una caché local, porque `/Volumes`
    no está montado en el contenedor. El motor sigue leyendo archivos locales.
    """
    root_path = Path(root)
    volume_input = resolve_app_path(config["paths"]["input_dir"], root_path)
    volume_output = resolve_app_path(config["paths"]["output_dir"], root_path)
    if not needs_files_api(volume_input, volume_output):
        return RuntimePaths(
            input_dir=volume_input,
            output_dir=volume_output,
            volume_input_dir=volume_input,
            volume_output_dir=volume_output,
            uses_files_api=False,
        )

    files_client = client or UcFilesClient()
    local_input = cache_root() / "archivos"
    local_output = cache_root() / "evidencias"
    try:
        with _SYNC_LOCK:
            if not files_client.directory_exists(volume_input):
                raise RuntimePathError(
                    f"La carpeta de entrada no existe en el Volume: {volume_input}"
                )
            files_client.ensure_directory(volume_output)
            download_tree(files_client, volume_input, local_input)
            download_tree(files_client, volume_output, local_output)
            _rewrite_latest_path(local_output)
    except UcVolumeError as exc:
        raise RuntimePathError(str(exc)) from exc

    LOGGER.info(
        "Volume materializado por Files API: entrada=%s salida=%s cache=%s",
        volume_input,
        volume_output,
        cache_root(),
    )
    return RuntimePaths(
        input_dir=local_input,
        output_dir=local_output,
        volume_input_dir=volume_input,
        volume_output_dir=volume_output,
        uses_files_api=True,
    )


def publish_run(
    run_dir: Path,
    local_output_dir: Path,
    volume_output_dir: str | Path,
    client: UcFilesClient | None = None,
) -> None:
    """Sube al Volume la corrida recién escrita y el puntero `latest.json`."""
    files_client = client or UcFilesClient()
    remote_output = normalize_volume_path(volume_output_dir)
    remote_run = f"{remote_output}/{run_dir.name}"
    try:
        with _SYNC_LOCK:
            upload_tree(files_client, run_dir, remote_run)
            latest_path = local_output_dir / "latest.json"
            if latest_path.is_file():
                payload = json.loads(latest_path.read_text(encoding="utf-8"))
                payload["path"] = remote_run
                latest_path.write_text(
                    json.dumps(payload, ensure_ascii=False, indent=2),
                    encoding="utf-8",
                )
                files_client.upload_file(latest_path, f"{remote_output}/latest.json")
                payload["path"] = str(run_dir)
                latest_path.write_text(
                    json.dumps(payload, ensure_ascii=False, indent=2),
                    encoding="utf-8",
                )
    except (UcVolumeError, OSError, json.JSONDecodeError) as exc:
        raise RuntimePathError(
            f"La corrida se generó en la app, pero no se pudo guardar en el Volume: {exc}"
        ) from exc
