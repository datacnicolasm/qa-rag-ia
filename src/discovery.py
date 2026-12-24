"""Descubrimiento determinístico de documentos en la carpeta de entrada."""

from __future__ import annotations

import fnmatch
from pathlib import Path

from src.models import FileCandidate


HIDDEN_KEEP = {".gitkeep"}


def _matches_ignore(name: str, patterns: list[str]) -> bool:
    for pattern in patterns:
        if fnmatch.fnmatch(name, pattern):
            return True
    return False


def discover_files(input_dir: str | Path, config: dict) -> tuple[list[FileCandidate], list[FileCandidate]]:
    """Descubre documentos soportados y omitidos en la carpeta de entrada.

    Recibe la carpeta y la configuración. Devuelve `(soportados, omitidos)` ordenados.
    """
    root = Path(input_dir)
    if not root.exists() or not root.is_dir():
        raise FileNotFoundError(f"La carpeta de entrada no existe: {root}")

    extensions = {ext.lower() if ext.startswith(".") else f".{ext.lower()}" for ext in config["discovery"]["extensions"]}
    ignore_globs = list(config["discovery"].get("ignore_globs") or [])

    supported: list[FileCandidate] = []
    skipped: list[FileCandidate] = []

    for path in sorted(root.rglob("*"), key=lambda item: str(item).lower()):
        if not path.is_file():
            continue
        if path.name in HIDDEN_KEEP:
            continue
        relative = path.relative_to(root).as_posix()
        parts = Path(relative).parts
        if any(_matches_ignore(part, ignore_globs) for part in parts):
            skipped.append(
                FileCandidate(
                    path=str(path),
                    relative_path=relative,
                    extension=path.suffix.lower(),
                    size_bytes=path.stat().st_size if path.exists() else 0,
                    ctime=path.stat().st_ctime if path.exists() else 0.0,
                    mtime=path.stat().st_mtime if path.exists() else 0.0,
                    supported=False,
                    skipped_reason="ignorado",
                )
            )
            continue
        try:
            stat = path.stat()
        except OSError:
            skipped.append(
                FileCandidate(
                    path=str(path),
                    relative_path=relative,
                    extension=path.suffix.lower(),
                    size_bytes=0,
                    ctime=0.0,
                    mtime=0.0,
                    supported=False,
                    skipped_reason="sin_permiso",
                )
            )
            continue

        extension = path.suffix.lower()
        candidate = FileCandidate(
            path=str(path.resolve()),
            relative_path=relative,
            extension=extension,
            size_bytes=stat.st_size,
            ctime=stat.st_ctime,
            mtime=stat.st_mtime,
            supported=extension in extensions,
            skipped_reason=None if extension in extensions else "extension_no_soportada",
        )
        if candidate.supported:
            supported.append(candidate)
        else:
            skipped.append(candidate)

    supported.sort(key=lambda item: item.relative_path.lower())
    skipped.sort(key=lambda item: item.relative_path.lower())
    return supported, skipped
