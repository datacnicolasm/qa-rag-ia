"""Parser de documentos Word .docx."""

from __future__ import annotations

import zipfile
from pathlib import Path
from typing import Any

from src.models import FileCandidate, ParsedDocument
from src.parsers.common import OLE_MAGIC, ZIP_MAGIC, read_magic


def _password_document(candidate: FileCandidate, digest: str) -> ParsedDocument:
    return ParsedDocument(
        relative_path=candidate.relative_path,
        absolute_path=candidate.path,
        format="docx",
        size_bytes=candidate.size_bytes,
        sha256=digest,
        text="",
        parse_ok=False,
        password_protected=True,
        error_code="PASSWORD",
        error_message="El documento Word parece protegido o cifrado.",
        ctime=candidate.ctime,
        mtime=candidate.mtime,
    )


def _corrupt_document(candidate: FileCandidate, digest: str, message: str) -> ParsedDocument:
    return ParsedDocument(
        relative_path=candidate.relative_path,
        absolute_path=candidate.path,
        format="docx",
        size_bytes=candidate.size_bytes,
        sha256=digest,
        text="",
        parse_ok=False,
        error_code="CORRUPT",
        error_message=message,
        ctime=candidate.ctime,
        mtime=candidate.mtime,
    )


def _core_metadata(document: Any) -> dict[str, Any]:
    props = document.core_properties
    modified = props.modified.isoformat() if props.modified else None
    created = props.created.isoformat() if props.created else None
    custom: dict[str, Any] = {}
    return {
        "autor": props.author or props.last_modified_by,
        "area": custom.get("area"),
        "fecha_actualizacion": modified,
        "vigencia": custom.get("vigencia"),
        "created": created,
        "modified": modified,
        "title": props.title,
        "subject": props.subject,
    }


def parse_word(path: Path, candidate: FileCandidate, digest: str) -> ParsedDocument:
    """Parsea un documento Word .docx.

    Recibe la ruta, el candidato descubierto y el hash SHA-256.
    Devuelve un `ParsedDocument` con párrafos, tablas y metadatos.
    """
    magic = read_magic(path)
    if magic.startswith(OLE_MAGIC) and not magic.startswith(ZIP_MAGIC):
        return _password_document(candidate, digest)
    if not magic.startswith(ZIP_MAGIC):
        return _corrupt_document(candidate, digest, "El archivo .docx no es un ZIP válido.")

    try:
        with zipfile.ZipFile(path) as archive:
            names = archive.namelist()
            if any(info.flag_bits & 0x1 for info in archive.infolist()):
                return _password_document(candidate, digest)
            media = [name for name in names if name.startswith("word/media/")]
            if "word/document.xml" not in names:
                return _corrupt_document(candidate, digest, "Falta word/document.xml en el .docx.")
    except zipfile.BadZipFile as exc:
        return _corrupt_document(candidate, digest, str(exc))
    except RuntimeError as exc:
        if "password" in str(exc).lower() or "encrypted" in str(exc).lower():
            return _password_document(candidate, digest)
        return _corrupt_document(candidate, digest, str(exc))

    try:
        from docx import Document
        from docx.opc.exceptions import PackageNotFoundError

        document = Document(str(path))
    except PackageNotFoundError as exc:
        return _corrupt_document(candidate, digest, str(exc))
    except Exception as exc:  # noqa: BLE001
        message = str(exc).lower()
        if "password" in message or "encrypted" in message:
            return _password_document(candidate, digest)
        return _corrupt_document(candidate, digest, str(exc))

    paragraphs = [paragraph.text.strip() for paragraph in document.paragraphs if paragraph.text.strip()]
    tables_text: list[str] = []
    n_tables = len(document.tables)
    for table in document.tables:
        for row in table.rows:
            cells = [cell.text.strip() for cell in row.cells]
            if any(cells):
                tables_text.append(" | ".join(cells))

    inline_images = 0
    try:
        inline_images = len(document.inline_shapes)
    except Exception:  # noqa: BLE001
        inline_images = 0

    text_parts = paragraphs + tables_text
    n_images = max(len(media), inline_images)
    return ParsedDocument(
        relative_path=candidate.relative_path,
        absolute_path=candidate.path,
        format="docx",
        size_bytes=candidate.size_bytes,
        sha256=digest,
        text="\n".join(text_parts).strip(),
        metadata=_core_metadata(document),
        structure={
            "n_paragraphs": len(paragraphs),
            "n_tables": n_tables,
            "n_images": n_images,
            "paragraphs": paragraphs,
            "table_rows": tables_text,
        },
        parse_ok=True,
        ctime=candidate.ctime,
        mtime=candidate.mtime,
    )
