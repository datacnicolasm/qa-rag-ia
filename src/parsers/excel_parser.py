"""Parser de libros Excel .xlsx y .xls."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from src.models import FileCandidate, ParsedDocument
from src.parsers.common import OLE_MAGIC, ZIP_MAGIC, read_magic


EXCEL_ERROR_TOKENS = ("#REF!", "#N/A", "#VALUE!", "#DIV/0!", "#NAME?", "#NULL!", "#NUM!")


def _cell_text(value: Any) -> str:
    if value is None:
        return ""
    return str(value).strip()


def _contains_excel_error(*parts: str) -> bool:
    haystack = " ".join(part.upper() for part in parts if part)
    return any(token in haystack for token in EXCEL_ERROR_TOKENS)


def _looks_encrypted_office(path: Path) -> bool:
    magic = read_magic(path)
    return magic.startswith(OLE_MAGIC)


def _password_document(candidate: FileCandidate, digest: str, fmt: str) -> ParsedDocument:
    return ParsedDocument(
        relative_path=candidate.relative_path,
        absolute_path=candidate.path,
        format=fmt,
        size_bytes=candidate.size_bytes,
        sha256=digest,
        text="",
        parse_ok=False,
        password_protected=True,
        error_code="PASSWORD",
        error_message="El libro parece protegido o cifrado.",
        ctime=candidate.ctime,
        mtime=candidate.mtime,
    )


def _corrupt_document(candidate: FileCandidate, digest: str, fmt: str, message: str) -> ParsedDocument:
    return ParsedDocument(
        relative_path=candidate.relative_path,
        absolute_path=candidate.path,
        format=fmt,
        size_bytes=candidate.size_bytes,
        sha256=digest,
        text="",
        parse_ok=False,
        error_code="CORRUPT",
        error_message=message,
        ctime=candidate.ctime,
        mtime=candidate.mtime,
    )


def _xlsx_properties(workbook: Any) -> dict[str, Any]:
    props = workbook.properties
    custom: dict[str, Any] = {}
    try:
        if workbook.custom_doc_props:
            for prop in workbook.custom_doc_props.props:
                custom[str(prop.name).strip().lower()] = prop.value
    except Exception:  # noqa: BLE001
        custom = {}
    modified = props.modified.isoformat() if getattr(props, "modified", None) else None
    created = props.created.isoformat() if getattr(props, "created", None) else None
    return {
        "autor": props.creator or custom.get("autor") or custom.get("author"),
        "area": custom.get("area"),
        "fecha_actualizacion": custom.get("fecha_actualizacion") or modified,
        "vigencia": custom.get("vigencia"),
        "created": created,
        "modified": modified,
        "title": props.title,
        "custom": custom,
    }


def _open_xlsx_formula_book(path: Path, candidate: FileCandidate, digest: str) -> Any:
    """Abre el libro con fórmulas. Devuelve el workbook o un ParsedDocument de error."""
    from openpyxl import load_workbook
    from openpyxl.utils.exceptions import InvalidFileException

    magic = read_magic(path)
    if _looks_encrypted_office(path) and not magic.startswith(ZIP_MAGIC):
        return _password_document(candidate, digest, "xlsx")
    if not magic.startswith(ZIP_MAGIC):
        return _corrupt_document(candidate, digest, "xlsx", "El archivo .xlsx no es un ZIP válido.")

    try:
        return load_workbook(path, data_only=False, read_only=False)
    except InvalidFileException as exc:
        return _corrupt_document(candidate, digest, "xlsx", str(exc))
    except Exception as exc:  # noqa: BLE001
        message = str(exc).lower()
        if "password" in message or "encrypted" in message or "encrypt" in message:
            return _password_document(candidate, digest, "xlsx")
        return _corrupt_document(candidate, digest, "xlsx", str(exc))


def _read_xlsx_cached_values(path: Path) -> tuple[dict[str, dict[str, Any]], bool]:
    """Lee valores cacheados de fórmulas con una segunda apertura `data_only=True`."""
    from openpyxl import load_workbook

    cached_values: dict[str, dict[str, Any]] = {}
    cached_read_ok = True
    cached_book = None
    try:
        cached_book = load_workbook(path, data_only=True, read_only=False)
        for cached_sheet in cached_book.worksheets:
            cached_values[cached_sheet.title] = {}
            max_row = cached_sheet.max_row or 0
            max_col = cached_sheet.max_column or 0
            for row in cached_sheet.iter_rows(min_row=1, max_row=max_row, max_col=max_col):
                for cell in row:
                    cached_values[cached_sheet.title][cell.coordinate] = cell.value
    except Exception:  # noqa: BLE001
        cached_read_ok = False
        cached_values = {}
    finally:
        if cached_book is not None:
            cached_book.close()
    return cached_values, cached_read_ok


def _xlsx_sheet_payload(sheet: Any, sheet_cached: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    """Extrae filas, errores de fórmula y texto de una hoja .xlsx."""
    rows: list[list[str]] = []
    formula_errors: list[dict[str, Any]] = []
    nonempty = 0
    max_row = sheet.max_row or 0
    max_col = sheet.max_column or 0
    for row in sheet.iter_rows(min_row=1, max_row=max_row, max_col=max_col):
        values: list[str] = []
        for cell in row:
            raw = cell.value
            cached = sheet_cached.get(cell.coordinate)
            formula = raw if isinstance(raw, str) and raw.startswith("=") else None
            formula_text = _cell_text(formula)
            raw_text = _cell_text(raw)
            cached_text = _cell_text(cached)
            display = cached_text or (raw_text if formula is None else formula_text)
            values.append(display)
            if display:
                nonempty += 1
            visible_error = cached_text or raw_text
            if _contains_excel_error(visible_error, formula_text):
                formula_errors.append(
                    {
                        "cell": cell.coordinate,
                        "formula": formula,
                        "value": cached_text or raw_text,
                        "cached_value": cached_text or None,
                    }
                )
        rows.append(values)

    merged = list(sheet.merged_cells.ranges) if sheet.merged_cells else []
    used_cells = max(max_row * max_col, 1)
    header = rows[0] if rows else []
    payload = {
        "name": sheet.title,
        "n_rows": max_row,
        "n_cols": max_col,
        "n_nonempty": nonempty,
        "merged_ranges": len(merged),
        "merged_cells": sum(item.size["cells"] if hasattr(item, "size") else 1 for item in _merged_sizes(merged)),
        "used_cells": used_cells,
        "header": header,
        "rows": rows,
        "formula_errors": formula_errors,
        "empty": nonempty == 0,
    }
    text_parts = [f"# Hoja: {sheet.title}"]
    if header:
        text_parts.append(" | ".join(header))
    for row in rows[1:]:
        if any(row):
            text_parts.append(" | ".join(row))
    return payload, text_parts


def _parse_xlsx(path: Path, candidate: FileCandidate, digest: str) -> ParsedDocument:
    """Parsea un .xlsx con doble lectura: fórmulas y valores cacheados."""
    opened = _open_xlsx_formula_book(path, candidate, digest)
    if isinstance(opened, ParsedDocument):
        return opened
    formula_book = opened

    # Segunda lectura: openpyxl no entrega a la vez la fórmula y el valor calculado.
    cached_values, cached_read_ok = _read_xlsx_cached_values(path)

    sheets: list[dict[str, Any]] = []
    text_parts: list[str] = []
    metadata: dict[str, Any] = {}
    try:
        metadata = _xlsx_properties(formula_book)
        for sheet in formula_book.worksheets:
            payload, sheet_text = _xlsx_sheet_payload(sheet, cached_values.get(sheet.title, {}))
            sheets.append(payload)
            text_parts.extend(sheet_text)
    finally:
        formula_book.close()

    return ParsedDocument(
        relative_path=candidate.relative_path,
        absolute_path=candidate.path,
        format="xlsx",
        size_bytes=candidate.size_bytes,
        sha256=digest,
        text="\n".join(text_parts).strip(),
        metadata=metadata,
        structure={"sheets": sheets, "cached_read_ok": cached_read_ok},
        parse_ok=True,
        encoding=None,
        ctime=candidate.ctime,
        mtime=candidate.mtime,
    )


def _merged_sizes(ranges: list[Any]) -> list[Any]:
    sized = []
    for item in ranges:
        cells = (item.max_row - item.min_row + 1) * (item.max_col - item.min_col + 1)
        sized.append(type("Merged", (), {"size": {"cells": cells}})())
    return sized


def _xls_sheet_payload(sheet: Any) -> tuple[dict[str, Any], list[str]]:
    """Extrae filas, errores visibles y texto de una hoja .xls."""
    rows: list[list[str]] = []
    formula_errors: list[dict[str, Any]] = []
    nonempty = 0
    for row_idx in range(sheet.nrows):
        values: list[str] = []
        for col_idx in range(sheet.ncols):
            cell = sheet.cell(row_idx, col_idx)
            text = _cell_text(cell.value)
            values.append(text)
            if text:
                nonempty += 1
            if text.startswith("#"):
                formula_errors.append(
                    {"cell": f"R{row_idx + 1}C{col_idx + 1}", "formula": None, "value": text}
                )
        rows.append(values)
    merged = getattr(sheet, "merged_cells", []) or []
    merged_cells = 0
    for rlo, rhi, clo, chi in merged:
        merged_cells += max(rhi - rlo, 0) * max(chi - clo, 0)
    header = rows[0] if rows else []
    used_cells = max(sheet.nrows * sheet.ncols, 1)
    payload = {
        "name": sheet.name,
        "n_rows": sheet.nrows,
        "n_cols": sheet.ncols,
        "n_nonempty": nonempty,
        "merged_ranges": len(merged),
        "merged_cells": merged_cells,
        "used_cells": used_cells,
        "header": header,
        "rows": rows,
        "formula_errors": formula_errors,
        "empty": nonempty == 0,
    }
    text_parts = [f"# Hoja: {sheet.name}"]
    if header:
        text_parts.append(" | ".join(header))
    for row in rows[1:]:
        if any(row):
            text_parts.append(" | ".join(row))
    return payload, text_parts


def _parse_xls(path: Path, candidate: FileCandidate, digest: str) -> ParsedDocument:
    import xlrd

    try:
        book = xlrd.open_workbook(path, formatting_info=False)
    except xlrd.XLRDError as exc:
        message = str(exc).lower()
        if "encrypt" in message or "password" in message:
            return _password_document(candidate, digest, "xls")
        return _corrupt_document(candidate, digest, "xls", str(exc))
    except Exception as exc:  # noqa: BLE001
        return _corrupt_document(candidate, digest, "xls", str(exc))

    sheets: list[dict[str, Any]] = []
    text_parts: list[str] = []
    for sheet in book.sheets():
        payload, sheet_text = _xls_sheet_payload(sheet)
        sheets.append(payload)
        text_parts.extend(sheet_text)

    metadata = {
        "autor": getattr(book, "user_name", None) or None,
        "area": None,
        "fecha_actualizacion": None,
        "vigencia": None,
    }
    return ParsedDocument(
        relative_path=candidate.relative_path,
        absolute_path=candidate.path,
        format="xls",
        size_bytes=candidate.size_bytes,
        sha256=digest,
        text="\n".join(text_parts).strip(),
        metadata=metadata,
        structure={"sheets": sheets},
        parse_ok=True,
        ctime=candidate.ctime,
        mtime=candidate.mtime,
    )


def parse_excel(path: Path, candidate: FileCandidate, digest: str) -> ParsedDocument:
    """Parsea un libro Excel.

    Recibe la ruta, el candidato descubierto y el hash SHA-256.
    Devuelve un `ParsedDocument` con hojas, texto extraído y errores de parseo.
    """
    if candidate.extension == ".xls":
        return _parse_xls(path, candidate, digest)
    return _parse_xlsx(path, candidate, digest)
