"""Parser de archivos Markdown con frontmatter y fallback de encoding."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import yaml

from src.models import FileCandidate, ParsedDocument


ENCODINGS = ("utf-8", "utf-8-sig", "cp1252", "latin-1")
HEADING_RE = re.compile(r"^(#{1,6})\s+(.*\S)\s*$")
LINK_RE = re.compile(r"(!)?\[([^\]]*)\]\(([^)]+)\)")
FRONTMATTER_RE = re.compile(r"\A---\s*\n(.*?)\n---\s*\n?", re.DOTALL)


def _json_safe(value):
    if hasattr(value, "isoformat"):
        return value.isoformat()
    if isinstance(value, dict):
        return {str(key): _json_safe(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_json_safe(item) for item in value]
    return value


def decode_markdown(raw: bytes) -> tuple[str, str, bool]:
    """Decodifica un Markdown probando UTF-8 y encodings de respaldo.

    Recibe los bytes del archivo. Devuelve el texto, el encoding usado y si hubo fallback.
    """
    last_error: Exception | None = None
    # Si UTF-8 falla, se prueban utf-8-sig, cp1252 y latin-1 y se marca fallback.
    for encoding in ENCODINGS:
        try:
            text = raw.decode(encoding)
            fallback = encoding not in {"utf-8", "utf-8-sig"}
            return text, encoding, fallback
        except UnicodeDecodeError as exc:
            last_error = exc
    raise UnicodeDecodeError(
        "utf-8",
        raw,
        0,
        1,
        f"No se pudo decodificar el Markdown: {last_error}",
    )


def _extract_frontmatter(text: str) -> tuple[dict[str, Any], str, str | None]:
    match = FRONTMATTER_RE.match(text)
    if not match:
        return {}, text, None
    raw_yaml = match.group(1)
    body = text[match.end() :]
    try:
        loaded = yaml.safe_load(raw_yaml) or {}
        if not isinstance(loaded, dict):
            return {}, body, "El frontmatter YAML no es un mapa."
        normalized = {str(key).strip().lower(): _json_safe(value) for key, value in loaded.items()}
        return normalized, body, None
    except yaml.YAMLError as exc:
        return {}, body, f"Frontmatter YAML inválido: {exc}"


def _extract_headings(text: str) -> list[dict[str, Any]]:
    headings: list[dict[str, Any]] = []
    for index, line in enumerate(text.splitlines(), start=1):
        match = HEADING_RE.match(line)
        if match:
            headings.append(
                {
                    "level": len(match.group(1)),
                    "text": match.group(2).strip(),
                    "line": index,
                }
            )
    return headings


def _extract_links(text: str) -> list[dict[str, Any]]:
    links: list[dict[str, Any]] = []
    for match in LINK_RE.finditer(text):
        target = match.group(3).strip().strip("<>")
        links.append(
            {
                "image": bool(match.group(1)),
                "label": match.group(2),
                "target": target,
            }
        )
    return links


def _extract_paragraphs(text: str) -> list[str]:
    paragraphs: list[str] = []
    buffer: list[str] = []
    for line in text.splitlines():
        if line.strip():
            buffer.append(line.strip())
        elif buffer:
            paragraphs.append(" ".join(buffer))
            buffer = []
    if buffer:
        paragraphs.append(" ".join(buffer))
    return paragraphs


def parse_markdown(path: Path, candidate: FileCandidate, digest: str) -> ParsedDocument:
    """Parsea un archivo Markdown.

    Recibe la ruta, el candidato descubierto y el hash SHA-256.
    Devuelve un `ParsedDocument` con frontmatter, encabezados, enlaces y texto.
    """
    raw = path.read_bytes()
    try:
        text, encoding, fallback = decode_markdown(raw)
    except UnicodeDecodeError as exc:
        return ParsedDocument(
            relative_path=candidate.relative_path,
            absolute_path=candidate.path,
            format="md",
            size_bytes=candidate.size_bytes,
            sha256=digest,
            text="",
            parse_ok=False,
            error_code="ENCODING",
            error_message=str(exc),
            ctime=candidate.ctime,
            mtime=candidate.mtime,
        )

    frontmatter, body, frontmatter_error = _extract_frontmatter(text)
    headings = _extract_headings(body)
    links = _extract_links(body)
    paragraphs = _extract_paragraphs(body)

    metadata = {
        "autor": frontmatter.get("autor") or frontmatter.get("author"),
        "area": frontmatter.get("area"),
        "fecha_actualizacion": frontmatter.get("fecha_actualizacion")
        or frontmatter.get("updated_at")
        or frontmatter.get("fecha"),
        "vigencia": frontmatter.get("vigencia"),
        "frontmatter": frontmatter,
        "frontmatter_error": frontmatter_error,
    }

    return ParsedDocument(
        relative_path=candidate.relative_path,
        absolute_path=candidate.path,
        format="md",
        size_bytes=candidate.size_bytes,
        sha256=digest,
        text=body,
        metadata=metadata,
        structure={
            "headings": headings,
            "links": links,
            "paragraphs": paragraphs,
            "raw_text": text,
        },
        parse_ok=True,
        encoding=encoding,
        encoding_fallback=fallback,
        ctime=candidate.ctime,
        mtime=candidate.mtime,
    )
