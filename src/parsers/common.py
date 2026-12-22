"""Utilidades binarias compartidas por los parsers."""

from __future__ import annotations

import hashlib
from pathlib import Path


OLE_MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
ZIP_MAGIC = b"PK"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def read_magic(path: Path, size: int = 8) -> bytes:
    with path.open("rb") as handle:
        return handle.read(size)
