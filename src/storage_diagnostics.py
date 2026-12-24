"""Diagnóstico de acceso a carpetas de entrada y salida."""

from __future__ import annotations

import logging
import os
from pathlib import Path
from typing import Any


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


def inspect_path(path: Path) -> dict[str, Any]:
    """Inspecciona una ruta sin ocultar errores de permiso como si no existiera.

    Recibe la ruta. Devuelve existencia, tipo, lectura, escritura, listado y el error real.
    """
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


def inspect_path_chain(path: Path) -> list[dict[str, Any]]:
    """Inspecciona la ruta y cada carpeta padre, de la raíz hacia la hoja.

    Recibe la ruta final. Devuelve una fila de diagnóstico por cada nivel.
    """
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
    return [inspect_path(item) for item in reversed(chain)]


def environment_snapshot() -> dict[str, str]:
    """Resume las variables de entorno relevantes, sin secretos."""
    return {
        "APP_ENV": os.getenv("APP_ENV") or "(no definida)",
        "VOLUME_PATH": os.getenv("VOLUME_PATH") or "(no definida)",
        "INPUT_DIR": os.getenv("INPUT_DIR") or "(no definida)",
        "OUTPUT_DIR": os.getenv("OUTPUT_DIR") or "(no definida)",
        "DATABRICKS_HOST_definido": "si" if os.getenv("DATABRICKS_HOST") else "no",
        "DATABRICKS_RUNTIME_VERSION": os.getenv("DATABRICKS_RUNTIME_VERSION") or "(no definida)",
        "cwd": str(Path.cwd()),
    }


def format_path_status(info: dict[str, Any]) -> str:
    """Arma una línea legible con el resultado de `inspect_path`."""
    flags = (
        f"existe={info['exists']} carpeta={info['is_dir']} "
        f"lectura={info['readable']} escritura={info['writable']} listado={info['listable']}"
    )
    if info.get("error"):
        return f"{info['path']} | {flags} | {info['error_type']}: {info['error']}"
    count = info.get("entry_count")
    extra = f" | entradas={count}" if count is not None else ""
    return f"{info['path']} | {flags}{extra}"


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
