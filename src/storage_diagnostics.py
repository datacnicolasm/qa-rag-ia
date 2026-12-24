"""Diagnóstico de acceso a carpetas de entrada y salida."""

from __future__ import annotations

import logging
import os
from pathlib import Path
from typing import Any

from src.storage.uc_files import (
    UcFilesClient,
    UcVolumeError,
    needs_files_api,
    normalize_volume_path,
    volumes_mount_available,
)


LOGGER = logging.getLogger("qa_rag.storage")
MAX_LISTED_NAMES = 12


def _ensure_logger() -> None:
    if LOGGER.handlers:
        return
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    LOGGER.addHandler(handler)
    LOGGER.setLevel(logging.INFO)
    LOGGER.propagate = False


def inspect_uc_path(path: Path, client: UcFilesClient | None = None) -> dict[str, Any]:
    """Inspecciona una ruta de Volume mediante Files API."""
    info: dict[str, Any] = {
        "path": str(path),
        "exists": False,
        "is_dir": False,
        "readable": False,
        "writable": False,
        "listable": False,
        "entries": [],
        "error_type": "",
        "error": "",
        "access": "files_api",
    }
    files_client = client or UcFilesClient()
    remote = normalize_volume_path(path)
    try:
        exists = files_client.directory_exists(remote)
    except UcVolumeError as exc:
        info["error_type"] = "permission" if "permiso" in str(exc).lower() else "os_error"
        info["error"] = str(exc)
        return info

    if not exists:
        info["error_type"] = "not_found"
        info["error"] = "No existe"
        return info

    info["exists"] = True
    info["is_dir"] = True
    info["readable"] = True
    info["writable"] = True
    try:
        entries = files_client.list_directory(remote)
        info["listable"] = True
        info["entries"] = [entry.name for entry in entries[:MAX_LISTED_NAMES]]
        info["entry_count"] = len(entries)
    except UcVolumeError as exc:
        info["error_type"] = "permission" if "permiso" in str(exc).lower() else "os_error"
        info["error"] = str(exc)
        info["readable"] = False
        info["writable"] = False
    return info


def inspect_path(path: Path, client: UcFilesClient | None = None) -> dict[str, Any]:
    """Inspecciona una ruta sin ocultar errores de permiso como si no existiera.

    Recibe la ruta. Devuelve existencia, tipo, lectura, escritura, listado y el error real.
    En Databricks Apps, si `/Volumes` no está montado, consulta el Volume por Files API.
    """
    if needs_files_api(path):
        return inspect_uc_path(path, client)

    info: dict[str, Any] = {
        "path": str(path),
        "exists": False,
        "is_dir": False,
        "readable": False,
        "writable": False,
        "listable": False,
        "entries": [],
        "error_type": "",
        "error": "",
        "access": "filesystem",
    }
    try:
        path.stat()
        info["exists"] = True
        info["is_dir"] = path.is_dir()
    except FileNotFoundError:
        info["error_type"] = "not_found"
        info["error"] = "No existe"
        return info
    except PermissionError as exc:
        info["error_type"] = "permission"
        info["error"] = str(exc) or "Permiso denegado"
        return info
    except OSError as exc:
        info["error_type"] = "os_error"
        info["error"] = str(exc)
        return info

    info["readable"] = os.access(path, os.R_OK)
    info["writable"] = os.access(path, os.W_OK)
    if not info["is_dir"]:
        info["error_type"] = "not_dir"
        info["error"] = "La ruta existe pero no es una carpeta"
        return info

    try:
        names = sorted(item.name for item in path.iterdir())
        info["listable"] = True
        info["entries"] = names[:MAX_LISTED_NAMES]
        info["entry_count"] = len(names)
    except PermissionError as exc:
        info["error_type"] = "permission"
        info["error"] = str(exc) or "Permiso denegado al listar"
    except OSError as exc:
        info["error_type"] = "os_error"
        info["error"] = str(exc)
    return info


def _volume_chain(path: Path) -> list[Path]:
    """Arma la cadena desde la raíz del Volume hasta la carpeta final."""
    parts = path.parts
    if len(parts) < 5 or parts[1] != "Volumes":
        return [path]
    current = Path("/Volumes") / parts[2] / parts[3] / parts[4]
    chain = [current]
    for part in parts[5:]:
        current = current / part
        chain.append(current)
    return chain


def inspect_path_chain(path: Path, client: UcFilesClient | None = None) -> list[dict[str, Any]]:
    """Inspecciona la ruta y cada carpeta padre, de la raíz hacia la hoja.

    Recibe la ruta final. Devuelve una fila de diagnóstico por cada nivel.
    """
    if needs_files_api(path):
        return [inspect_path(item, client) for item in _volume_chain(path)]

    chain: list[Path] = []
    current = path
    seen: set[str] = set()
    while True:
        marker = str(current)
        if marker in seen:
            break
        seen.add(marker)
        chain.append(current)
        if current.parent == current:
            break
        current = current.parent
    return [inspect_path(item, client) for item in reversed(chain)]


def _effective_dir(env_name: str, volume_path: str, subdir: str) -> str:
    """Devuelve la ruta efectiva: variable explícita o subcarpeta de VOLUME_PATH."""
    explicit = (os.getenv(env_name) or "").strip()
    if explicit:
        return explicit
    if volume_path:
        return f"{volume_path.rstrip('/')}/{subdir}"
    return "(no definida)"


def environment_snapshot() -> dict[str, str]:
    """Resume las variables de entorno relevantes, sin secretos."""
    volume_path = (os.getenv("VOLUME_PATH") or "").rstrip("/")
    files_api = needs_files_api(volume_path) if volume_path else False
    app_env = (os.getenv("APP_ENV") or "").strip()
    if not app_env and (os.getenv("DATABRICKS_HOST") or volume_path.startswith("/Volumes/")):
        app_env = "databricks (detectado)"
    return {
        "APP_ENV": app_env or "(no definida)",
        "VOLUME_PATH": volume_path or "(no definida)",
        "INPUT_DIR": _effective_dir("INPUT_DIR", volume_path, "archivos"),
        "OUTPUT_DIR": _effective_dir("OUTPUT_DIR", volume_path, "evidencias"),
        "DATABRICKS_HOST_definido": "si" if os.getenv("DATABRICKS_HOST") else "no",
        "DATABRICKS_RUNTIME_VERSION": os.getenv("DATABRICKS_RUNTIME_VERSION") or "(no definida)",
        "volumes_montado": "si" if volumes_mount_available() else "no",
        "acceso_volume": "files_api" if files_api else "filesystem",
        "cwd": str(Path.cwd()),
    }


def path_detail(info: dict[str, Any]) -> str:
    """Arma el detalle visible de una carpeta: error, contenido o vacía."""
    if info.get("error"):
        return f"{info.get('error_type')}: {info['error']}"
    entries = info.get("entries") or []
    if entries:
        return ", ".join(entries)
    if info.get("exists") and info.get("listable"):
        count = info.get("entry_count")
        if count == 0:
            return "vacía (0 archivos)"
        return "sin detalle"
    return ""


def format_path_status(info: dict[str, Any]) -> str:
    """Arma una línea legible con el resultado de `inspect_path`."""
    flags = (
        f"existe={info['exists']} carpeta={info['is_dir']} "
        f"lectura={info['readable']} escritura={info['writable']} listado={info['listable']}"
    )
    access = info.get("access")
    prefix = f"{info['path']} | acceso={access} | {flags}" if access else f"{info['path']} | {flags}"
    if info.get("error"):
        return f"{prefix} | {info['error_type']}: {info['error']}"
    count = info.get("entry_count")
    extra = f" | entradas={count}" if count is not None else ""
    return f"{prefix}{extra}"


def log_storage_diagnostics(input_dir: Path, output_dir: Path) -> None:
    """Escribe en logs el entorno y la cadena de acceso de entrada y salida."""
    _ensure_logger()
    snapshot = environment_snapshot()
    LOGGER.info("Diagnóstico de entorno: %s", snapshot)
    for label, path in (("entrada", input_dir), ("salida", output_dir)):
        LOGGER.info("Diagnóstico de %s: %s", label, path)
        for info in inspect_path_chain(path):
            LOGGER.info("  %s", format_path_status(info))


def check_input_access(path: Path) -> tuple[bool, str]:
    """Valida lectura de la carpeta de entrada y explica el fallo real."""
    info = inspect_path(path)
    if info["error_type"] == "permission":
        return False, (
            f"No hay permiso para ver la carpeta de entrada: {path}. "
            "En Databricks Apps agregue el Volume como recurso de la app y confirme READ VOLUME."
        )
    if info["error_type"] == "os_error":
        return False, f"No se pudo acceder a la carpeta de entrada: {info['error']}"
    if not info["exists"]:
        parent = inspect_path(path.parent)
        if parent["error_type"] == "permission":
            return False, (
                f"No se puede ver la carpeta padre de la entrada: {path.parent}. "
                "El Volume puede existir en el catálogo y no estar montado o autorizado en la app."
            )
        if not parent["exists"]:
            return False, (
                f"La carpeta de entrada no existe: {path}. "
                f"Tampoco está visible la carpeta padre: {path.parent}."
            )
        return False, (
            f"La carpeta de entrada no existe: {path}. "
            f"La carpeta padre sí es visible: {path.parent}."
        )
    if not info["is_dir"]:
        return False, f"La ruta de entrada no es una carpeta: {path}"
    if not info["listable"]:
        return False, (
            f"La carpeta de entrada existe pero no se puede listar: {path}. "
            f"{info.get('error') or 'Revise READ VOLUME y el recurso del Volume en la app.'}"
        )
    return True, "Lectura disponible."


def check_output_access(path: Path) -> tuple[bool, str]:
    """Valida escritura de la carpeta de salida y explica el fallo real."""
    info = inspect_path(path)
    if info["error_type"] == "permission":
        return False, (
            f"No hay permiso para ver la carpeta de salida: {path}. "
            "En Databricks Apps agregue el Volume como recurso de la app y confirme WRITE VOLUME."
        )
    if info["error_type"] == "os_error":
        return False, f"No se pudo acceder a la carpeta de salida: {info['error']}"
    if info["exists"]:
        if not info["is_dir"]:
            return False, f"La ruta de salida no es una carpeta: {path}"
        if not info["writable"] or not info["listable"]:
            return False, (
                f"La carpeta de salida existe pero no se puede escribir o listar: {path}. "
                f"{info.get('error') or 'Revise WRITE VOLUME y el recurso del Volume en la app.'}"
            )
        return True, "Escritura disponible."

    parent = inspect_path(path.parent)
    if parent["error_type"] == "permission":
        return False, (
            f"No se puede ver la carpeta padre de la salida: {path.parent}. "
            "El Volume puede existir en el catálogo y no estar montado o autorizado en la app."
        )
    if parent["exists"] and parent["is_dir"] and parent["writable"]:
        return True, "La carpeta de salida aún no existe; se podrá crear al ejecutar."
    if not parent["exists"]:
        return False, (
            f"No se puede escribir en la carpeta de salida: {path}. "
            f"Tampoco está visible la carpeta padre: {path.parent}."
        )
    return False, f"No se puede escribir en la carpeta de salida: {path}"
