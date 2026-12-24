"""Materializa Volumes de Databricks Apps en una caché local del motor."""

from __future__ import annotations

import json
import logging
import os
import shutil
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path

from src.config import resolve_app_path
from src.storage.uc_files import (
    MAX_IO_WORKERS,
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


def cache_ready() -> bool:
    """Indica si la caché local de entrada y salida ya existe."""
    root = cache_root()
    return (root / "archivos").is_dir() and (root / "evidencias").is_dir()


def _relative_to_remote(remote_root: str, remote_path: str) -> Path:
    root = normalize_volume_path(remote_root)
    current = normalize_volume_path(remote_path)
    if current == root:
        return Path()
    prefix = root + "/"
    if not current.startswith(prefix):
        raise RuntimePathError(f"La ruta {current} no pertenece a {root}.")
    return Path(current[len(prefix) :])


def _needs_download(local_path: Path, size_bytes: int) -> bool:
    """Descarga si el archivo local no existe o el tamaño remoto cambió."""
    if not local_path.is_file():
        return True
    if size_bytes <= 0:
        return False
    try:
        return local_path.stat().st_size != size_bytes
    except OSError:
        return True


def _run_parallel(jobs: list) -> None:
    """Ejecuta trabajos de I/O en paralelo y propaga el primer error."""
    if not jobs:
        return
    workers = min(MAX_IO_WORKERS, len(jobs))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(func, *args) for func, args in jobs]
        for future in as_completed(futures):
            future.result()


def download_tree(
    client: UcFilesClient,
    remote_dir: str | Path,
    local_dir: Path,
    force: bool = False,
) -> None:
    """Copia un directorio remoto a disco local y elimina restos que ya no existen.

    Si `force` es falso, omite archivos locales cuyo tamaño coincide con el remoto.
    """
    remote_root = normalize_volume_path(remote_dir)
    if not client.directory_exists(remote_root):
        raise RuntimePathError(f"La carpeta del Volume no existe: {remote_root}")

    local_dir.mkdir(parents=True, exist_ok=True)
    remote_files: set[str] = set()
    remote_dirs: set[str] = set()
    pending: list[tuple[str, Path]] = []

    for entry in client.walk(remote_root):
        relative = _relative_to_remote(remote_root, entry.path)
        target = local_dir / relative
        if entry.is_directory:
            target.mkdir(parents=True, exist_ok=True)
            remote_dirs.add(relative.as_posix())
            continue
        remote_files.add(relative.as_posix())
        if force or _needs_download(target, entry.size_bytes):
            pending.append((entry.path, target))

    _run_parallel([(client.download_file, item) for item in pending])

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

    directories: list[str] = []
    files: list[tuple[Path, str]] = []
    for local_path in sorted(local_dir.rglob("*")):
        relative = local_path.relative_to(local_dir).as_posix()
        remote_path = f"{remote_root}/{relative}"
        if local_path.is_dir():
            directories.append(remote_path)
        elif local_path.is_file():
            files.append((local_path, remote_path))

    for remote_path in directories:
        client.ensure_directory(remote_path)
    _run_parallel([(client.upload_file, item) for item in files])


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


def _invalidate_cached_runs(local_output: Path) -> None:
    """Vacía las carpetas locales de corrida para forzar una nueva descarga."""
    if not local_output.is_dir():
        return
    for local_path in local_output.iterdir():
        if local_path.is_dir() and local_path.name.startswith("run_"):
            shutil.rmtree(local_path)
            local_path.mkdir(parents=True, exist_ok=True)


def sync_output_index(
    client: UcFilesClient,
    remote_dir: str | Path,
    local_dir: Path,
) -> None:
    """Lista las corridas remotas y crea carpetas locales vacías, sin bajar cada run.

    Recibe el cliente, la carpeta remota de evidencias y la caché local.
    Descarga solo `latest.json`; el contenido de cada corrida se baja al seleccionarla.
    """
    remote_root = normalize_volume_path(remote_dir)
    local_dir.mkdir(parents=True, exist_ok=True)
    if not client.directory_exists(remote_root):
        client.ensure_directory(remote_root)
        return

    remote_runs: set[str] = set()
    latest_remote = ""
    for entry in client.list_directory(remote_root):
        if entry.is_directory and entry.name.startswith("run_"):
            remote_runs.add(entry.name)
            (local_dir / entry.name).mkdir(parents=True, exist_ok=True)
            continue
        if not entry.is_directory and entry.name == "latest.json":
            latest_remote = entry.path

    if latest_remote:
        client.download_file(latest_remote, local_dir / "latest.json")
        _rewrite_latest_path(local_dir)
    elif (local_dir / "latest.json").exists():
        (local_dir / "latest.json").unlink()

    for local_path in list(local_dir.iterdir()):
        if local_path.is_dir() and local_path.name.startswith("run_") and local_path.name not in remote_runs:
            shutil.rmtree(local_path)


def ensure_run_cached(
    local_output_dir: Path,
    volume_output_dir: str | Path,
    run_name: str,
    client: UcFilesClient | None = None,
) -> Path:
    """Descarga una corrida concreta si todavía no está completa en la caché."""
    local_run = local_output_dir / run_name
    if (local_run / "report.json").is_file() and (local_run / "reporte.md").is_file():
        return local_run

    files_client = client or UcFilesClient()
    remote_run = f"{normalize_volume_path(volume_output_dir)}/{run_name}"
    try:
        with _SYNC_LOCK:
            download_tree(files_client, remote_run, local_run)
    except UcVolumeError as exc:
        raise RuntimePathError(str(exc)) from exc
    return local_run


def sync_input_cache(
    config: dict,
    root: str | Path,
    client: UcFilesClient | None = None,
) -> Path:
    """Sincroniza solo la carpeta de entrada del Volume hacia la caché local."""
    runtime = prepare_runtime_paths(config, root, client=client, force_sync=True, sync_output=False)
    return runtime.input_dir


def prepare_runtime_paths(
    config: dict,
    root: str | Path,
    client: UcFilesClient | None = None,
    force_sync: bool = True,
    sync_output: bool = True,
) -> RuntimePaths:
    """Resuelve las carpetas de entrada y salida para local o Databricks Apps.

    En Databricks Apps descarga el Volume a una caché local, porque `/Volumes`
    no está montado en el contenedor. El motor sigue leyendo archivos locales.
    Si `force_sync` es falso y la caché ya existe, reutiliza los archivos locales.
    """
    root_path = Path(root)
    volume_input = resolve_app_path(config["paths"]["input_dir"], root_path)
    volume_output = resolve_app_path(config["paths"]["output_dir"], root_path)
    local_input = cache_root() / "archivos"
    local_output = cache_root() / "evidencias"

    if not needs_files_api(volume_input, volume_output):
        return RuntimePaths(
            input_dir=volume_input,
            output_dir=volume_output,
            volume_input_dir=volume_input,
            volume_output_dir=volume_output,
            uses_files_api=False,
        )

    if not force_sync and cache_ready():
        LOGGER.info("Caché local reutilizada sin sincronizar el Volume: %s", cache_root())
        return RuntimePaths(
            input_dir=local_input,
            output_dir=local_output,
            volume_input_dir=volume_input,
            volume_output_dir=volume_output,
            uses_files_api=True,
        )

    files_client = client or UcFilesClient()
    started = time.perf_counter()
    try:
        with _SYNC_LOCK:
            if not files_client.directory_exists(volume_input):
                raise RuntimePathError(
                    f"La carpeta de entrada no existe en el Volume: {volume_input}"
                )
            files_client.ensure_directory(volume_output)
            download_tree(files_client, volume_input, local_input)
            if sync_output:
                sync_output_index(files_client, volume_output, local_output)
                if force_sync:
                    _invalidate_cached_runs(local_output)
            else:
                local_output.mkdir(parents=True, exist_ok=True)
    except UcVolumeError as exc:
        raise RuntimePathError(str(exc)) from exc

    LOGGER.info(
        "Volume sincronizado por Files API en %.2fs: entrada=%s salida=%s cache=%s",
        time.perf_counter() - started,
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
    started = time.perf_counter()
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
    LOGGER.info("Corrida publicada en el Volume en %.2fs: %s", time.perf_counter() - started, remote_run)
