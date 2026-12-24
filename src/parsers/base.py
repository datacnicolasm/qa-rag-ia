"""Utilidades comunes e interfaz de parseo."""

from __future__ import annotations

from pathlib import Path

from src.models import FileCandidate, ParsedDocument
from src.parsers.common import sha256_file
from src.parsers.excel_parser import parse_excel
from src.parsers.markdown_parser import parse_markdown
from src.parsers.word_parser import parse_word


def failed_document(
    candidate: FileCandidate,
    error_code: str,
    error_message: str,
    password_protected: bool = False,
    sha256: str = "",
) -> ParsedDocument:
    """Construye un documento fallido con código y mensaje de error.

    Recibe el candidato, el código, el mensaje, si está protegido y el hash opcional.
    Devuelve un `ParsedDocument` con `parse_ok=False`.
    """
    suffix = candidate.extension.lstrip(".")
    return ParsedDocument(
        relative_path=candidate.relative_path,
        absolute_path=candidate.path,
        format=suffix,
        size_bytes=candidate.size_bytes,
        sha256=sha256,
        text="",
        parse_ok=False,
        password_protected=password_protected,
        error_code=error_code,
        error_message=error_message,
        ctime=candidate.ctime,
        mtime=candidate.mtime,
    )


def parse_file(candidate: FileCandidate) -> ParsedDocument:
    """Parsea un archivo según su extensión.

    Recibe el candidato descubierto. Devuelve el documento parseado o uno fallido.
    """
    path = Path(candidate.path)
    try:
        digest = sha256_file(path)
    except OSError as exc:
        return failed_document(candidate, "UNREADABLE", f"No se pudo leer el archivo: {exc}")

    try:
        if candidate.extension == ".md":
            document = parse_markdown(path, candidate, digest)
        elif candidate.extension in {".xlsx", ".xls"}:
            document = parse_excel(path, candidate, digest)
        elif candidate.extension == ".docx":
            document = parse_word(path, candidate, digest)
        else:
            return failed_document(
                candidate,
                "UNSUPPORTED",
                f"Extensión no soportada: {candidate.extension}",
                sha256=digest,
            )
    except PermissionError as exc:
        return failed_document(candidate, "PERMISSION", f"Permiso denegado: {exc}", sha256=digest)
    except Exception as exc:  # noqa: BLE001 - el motor no debe abortar por un archivo
        return failed_document(candidate, "PARSE_ERROR", str(exc), sha256=digest)

    document.sha256 = digest
    document.ctime = candidate.ctime
    document.mtime = candidate.mtime
    document.size_bytes = candidate.size_bytes
    return document
