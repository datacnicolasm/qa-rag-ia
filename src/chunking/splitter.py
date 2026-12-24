"""Splitter configurable sin modelo: headings, párrafos y filas."""

from __future__ import annotations

import re
from typing import Callable

from src.models import ChunkRecord, ParsedDocument


TokenEstimator = Callable[[str], int]


def _heuristic_tokens(text: str, heuristic: str) -> int:
    if not text:
        return 0
    if heuristic == "words_x_1_3":
        words = len(re.findall(r"\S+", text))
        return max(1, int(round(words * 1.3))) if text.strip() else 0
    return max(1, int(round(len(text) / 4.0))) if text.strip() else 0


def resolve_token_estimator(config: dict) -> tuple[TokenEstimator, str]:
    """Elige el estimador de tokens según la configuración.

    Recibe el mapa de config. Devuelve la función de estimación y su nombre.
    """
    chunking = config["chunking"]
    heuristic = chunking.get("heuristic", "chars_div_4")
    mode = chunking.get("token_estimator", "auto")

    def heuristic_fn(text: str) -> int:
        return _heuristic_tokens(text, heuristic)

    if mode == "heuristic":
        return heuristic_fn, f"heuristic:{heuristic}"

    try:
        import tiktoken

        encoder = tiktoken.get_encoding("cl100k_base")

        def tiktoken_fn(text: str) -> int:
            if not text:
                return 0
            return len(encoder.encode(text))

        if mode in {"auto", "tiktoken"}:
            return tiktoken_fn, "tiktoken:cl100k_base"
    except Exception:
        if mode == "tiktoken":
            return heuristic_fn, f"heuristic:{heuristic}"
    return heuristic_fn, f"heuristic:{heuristic}"


def _split_long_unit(text: str, max_tokens: int, estimate: TokenEstimator) -> list[tuple[str, bool]]:
    if estimate(text) <= max_tokens:
        return [(text, False)]
    sentences = re.split(r"(?<=[\.\!\?])\s+", text)
    pieces: list[tuple[str, bool]] = []
    buffer = ""
    truncated = True
    for sentence in sentences:
        candidate = f"{buffer} {sentence}".strip() if buffer else sentence
        if estimate(candidate) <= max_tokens:
            buffer = candidate
            continue
        if buffer:
            pieces.append((buffer, True))
        if estimate(sentence) <= max_tokens:
            buffer = sentence
            continue
        words = sentence.split()
        current: list[str] = []
        for word in words:
            trial = " ".join(current + [word])
            if current and estimate(trial) > max_tokens:
                pieces.append((" ".join(current), True))
                current = [word]
            else:
                current.append(word)
        buffer = " ".join(current)
    if buffer:
        pieces.append((buffer, truncated))
    return pieces or [(text, True)]


def _overlap_suffix(text: str, overlap_tokens: int, estimate: TokenEstimator) -> str:
    if overlap_tokens <= 0 or not text:
        return ""
    words = text.split()
    suffix: list[str] = []
    for word in reversed(words):
        suffix.insert(0, word)
        if estimate(" ".join(suffix)) >= overlap_tokens:
            break
    return " ".join(suffix)


def _pack_units(
    units: list[tuple[str, str, bool]],
    doc_id: str,
    max_tokens: int,
    overlap_tokens: int,
    min_tokens: int,
    estimate: TokenEstimator,
) -> list[ChunkRecord]:
    chunks: list[ChunkRecord] = []
    buffer_text = ""
    buffer_origin = "parrafo"
    buffer_truncated = False

    def flush() -> None:
        nonlocal buffer_text, buffer_origin, buffer_truncated
        text = buffer_text.strip()
        tokens = estimate(text)
        chunks.append(
            ChunkRecord(
                doc_id=doc_id,
                chunk_id=f"{doc_id}::{len(chunks) + 1:04d}",
                texto=text,
                n_chars=len(text),
                n_tokens_aprox=tokens,
                origen=buffer_origin,
                huerfano=bool(text) and tokens < min_tokens,
                vacio=not text,
                truncado=buffer_truncated,
            )
        )
        buffer_text = ""
        buffer_truncated = False

    for text, origin, forced in units:
        for piece, truncated in _split_long_unit(text, max_tokens, estimate):
            piece_truncated = forced or truncated
            if not buffer_text:
                buffer_text = piece
                buffer_origin = origin
                buffer_truncated = piece_truncated
                continue
            candidate = f"{buffer_text}\n\n{piece}".strip()
            if estimate(candidate) <= max_tokens:
                buffer_text = candidate
                buffer_truncated = buffer_truncated or piece_truncated
            else:
                previous = buffer_text
                flush()
                overlap = _overlap_suffix(previous, overlap_tokens, estimate)
                buffer_text = f"{overlap}\n\n{piece}".strip() if overlap else piece
                buffer_origin = origin
                buffer_truncated = piece_truncated
    if buffer_text or not chunks:
        flush()
    return chunks


def _markdown_units(document: ParsedDocument) -> list[tuple[str, str, bool]]:
    text = document.text or ""
    headings = document.structure.get("headings") or []
    if not headings:
        paragraphs = document.structure.get("paragraphs") or [text]
        return [(paragraph, "parrafo", False) for paragraph in paragraphs if paragraph.strip()]

    lines = text.splitlines()
    units: list[tuple[str, str, bool]] = []
    current_heading = "documento"
    buffer: list[str] = []

    def flush_section() -> None:
        body = "\n".join(buffer).strip()
        if not body:
            return
        paragraphs = [part.strip() for part in re.split(r"\n\s*\n", body) if part.strip()]
        if not paragraphs:
            units.append((body, current_heading, False))
            return
        for paragraph in paragraphs:
            units.append((paragraph, current_heading, False))

    heading_lines = {item["line"]: item for item in headings}
    # headings were computed on body; line numbers match body.splitlines()
    for index, line in enumerate(lines, start=1):
        if index in heading_lines:
            flush_section()
            buffer = [line]
            current_heading = f"h{heading_lines[index]['level']}"
        else:
            buffer.append(line)
    flush_section()
    return units or [(text, "parrafo", False)]


def _word_units(document: ParsedDocument) -> list[tuple[str, str, bool]]:
    units: list[tuple[str, str, bool]] = []
    for paragraph in document.structure.get("paragraphs") or []:
        if paragraph.strip():
            units.append((paragraph.strip(), "parrafo", False))
    for row in document.structure.get("table_rows") or []:
        if row.strip():
            units.append((row.strip(), "fila", False))
    if not units and document.text:
        units.append((document.text, "parrafo", False))
    return units


def _excel_units(document: ParsedDocument) -> list[tuple[str, str, bool]]:
    units: list[tuple[str, str, bool]] = []
    for sheet in document.structure.get("sheets") or []:
        header = sheet.get("header") or []
        header_line = " | ".join(str(cell) for cell in header)
        prefix = f"Hoja: {sheet.get('name')}"
        if header_line:
            prefix = f"{prefix} | {header_line}"
        rows = sheet.get("rows") or []
        data_rows = rows[1:] if rows else []
        if not data_rows and header_line:
            units.append((prefix, "fila", False))
            continue
        for row in data_rows:
            if not any(str(cell).strip() for cell in row):
                continue
            units.append((f"{prefix}\n{' | '.join(str(cell) for cell in row)}", "fila", False))
    if not units and document.text:
        units.append((document.text, "fila", False))
    return units


def _excel_chunk(
    doc_id: str,
    index: int,
    text: str,
    origin: str,
    tokens: int,
    min_tokens: int,
    truncated: bool,
    orphan_requires_text: bool = True,
) -> ChunkRecord:
    """Arma un chunk de Excel a partir de una o más filas."""
    if orphan_requires_text:
        orphan = bool(text.strip()) and tokens < min_tokens
    else:
        orphan = tokens < min_tokens
    return ChunkRecord(
        doc_id=doc_id,
        chunk_id=f"{doc_id}::{index:04d}",
        texto=text,
        n_chars=len(text),
        n_tokens_aprox=tokens,
        origen=origin,
        huerfano=orphan,
        vacio=not text.strip(),
        truncado=truncated,
    )


def _pack_excel_rows(
    units: list[tuple[str, str, bool]],
    doc_id: str,
    max_tokens: int,
    min_tokens: int,
    estimate: TokenEstimator,
) -> list[ChunkRecord]:
    """Empaqueta filas de Excel sin partirlas; una fila grande se marca truncada."""
    chunks: list[ChunkRecord] = []
    buffer = ""
    origin = "fila"
    truncated = False
    for text, unit_origin, _forced in units:
        row_tokens = estimate(text)
        row_truncated = row_tokens > max_tokens
        if not buffer:
            buffer = text
            origin = unit_origin
            truncated = row_truncated
            if row_truncated:
                chunks.append(
                    _excel_chunk(
                        doc_id,
                        len(chunks) + 1,
                        buffer,
                        origin,
                        row_tokens,
                        min_tokens,
                        True,
                        orphan_requires_text=False,
                    )
                )
                buffer = ""
                truncated = False
            continue
        candidate = f"{buffer}\n{text}"
        if estimate(candidate) <= max_tokens and not row_truncated:
            buffer = candidate
        else:
            tokens = estimate(buffer)
            chunks.append(
                _excel_chunk(doc_id, len(chunks) + 1, buffer, origin, tokens, min_tokens, truncated)
            )
            buffer = text
            origin = unit_origin
            truncated = row_truncated
    if buffer:
        tokens = estimate(buffer)
        chunks.append(
            _excel_chunk(doc_id, len(chunks) + 1, buffer, origin, tokens, min_tokens, truncated)
        )
    return chunks


def chunk_document(
    document: ParsedDocument,
    config: dict,
    estimate: TokenEstimator,
) -> list[ChunkRecord]:
    """Simula el chunking de un documento parseado.

    Recibe el documento, la configuración y el estimador de tokens.
    Devuelve la lista de chunks; si el parseo falló, devuelve una lista vacía.
    """
    if not document.parse_ok:
        return []
    chunking = config["chunking"]
    max_tokens = int(chunking["chunk_size_tokens"])
    overlap = int(chunking["chunk_overlap_tokens"])
    min_tokens = int(chunking["min_chunk_tokens"])

    if document.format == "md":
        units = _markdown_units(document)
    elif document.format == "docx":
        units = _word_units(document)
    elif document.format in {"xlsx", "xls"}:
        units = _excel_units(document)
    else:
        units = [(document.text or "", "parrafo", False)]

    # Excel: no partir filas; si una fila excede el tamaño, se marca truncado pero se conserva.
    if document.format in {"xlsx", "xls"}:
        return _pack_excel_rows(units, document.relative_path, max_tokens, min_tokens, estimate)

    return _pack_units(units, document.relative_path, max_tokens, overlap, min_tokens, estimate)
