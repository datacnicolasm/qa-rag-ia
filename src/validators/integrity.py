"""Pruebas de integridad y parsing a nivel archivo."""

from __future__ import annotations

from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlparse

from src.models import (
    BLOCK_INTEGRITY,
    SEVERITY_FAIL,
    SEVERITY_INFO,
    SEVERITY_PASS,
    SEVERITY_WARN,
    Finding,
    ParsedDocument,
)


VOID_HTML = {
    "area",
    "base",
    "br",
    "col",
    "embed",
    "hr",
    "img",
    "input",
    "link",
    "meta",
    "param",
    "source",
    "track",
    "wbr",
}


class _TagBalanceParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.stack: list[str] = []
        self.orphans: list[str] = []

    def handle_starttag(self, tag: str, attrs) -> None:  # noqa: ANN001
        if tag.lower() not in VOID_HTML:
            self.stack.append(tag.lower())

    def handle_startendtag(self, tag: str, attrs) -> None:  # noqa: ANN001
        if tag.lower() in VOID_HTML:
            return
        self.handle_starttag(tag, attrs)
        self.handle_endtag(tag)

    def handle_endtag(self, tag: str) -> None:
        lowered = tag.lower()
        if lowered in VOID_HTML:
            return
        if lowered in self.stack:
            while self.stack:
                current = self.stack.pop()
                if current == lowered:
                    break
        else:
            self.orphans.append(f"</{lowered}>")

    def leftover(self) -> list[str]:
        return [f"<{tag}>" for tag in self.stack] + self.orphans


def _finding(
    check_id: str,
    severity: str,
    document: ParsedDocument,
    message: str,
    detalle: str = "",
    evidencia: str = "",
) -> Finding:
    return Finding(
        check_id=check_id,
        bloque=BLOCK_INTEGRITY,
        severidad=severity,
        archivo=document.relative_path,
        mensaje=message,
        detalle=detalle,
        evidencia_redactada=evidencia,
    )


def _density(document: ParsedDocument) -> float:
    size_kb = max(document.size_bytes / 1024.0, 0.001)
    return len(document.text or "") / size_kb


def _is_numeric_header(value: str) -> bool:
    if not value:
        return False
    try:
        float(value.replace(",", "."))
        return True
    except ValueError:
        return False


def _excel_formula_hits(sheets: list[dict], error_tokens: list[str]) -> list[str]:
    """Recolecta celdas con errores de fórmula configurados."""
    formula_hits: list[str] = []
    for sheet in sheets:
        for item in sheet.get("formula_errors") or []:
            value = str(item.get("value") or "").upper()
            formula = str(item.get("formula") or "").upper()
            haystack = f"{value} {formula}"
            if any(token in haystack for token in error_tokens) or value in error_tokens:
                formula_hits.append(f"{sheet['name']}!{item.get('cell')}={item.get('value') or item.get('formula')}")
    return formula_hits


def _excel_header_findings(document: ParsedDocument, sheet: dict, integrity: dict) -> list[Finding]:
    """Evalúa si la primera fila de una hoja parece un encabezado claro."""
    if not integrity.get("xlsx_require_header_row") or sheet.get("empty"):
        return []
    header = [str(cell).strip() for cell in (sheet.get("header") or [])]
    if not header or not any(header):
        return [
            _finding(
                "XLS_HEADERS",
                SEVERITY_WARN,
                document,
                f"La hoja '{sheet['name']}' no tiene encabezados en la primera fila.",
            )
        ]
    empty_ratio = sum(1 for cell in header if not cell) / max(len(header), 1)
    numeric_ratio = sum(1 for cell in header if _is_numeric_header(cell)) / max(len(header), 1)
    if empty_ratio > float(integrity["xlsx_empty_header_cell_ratio_warn"]) or numeric_ratio >= 0.5:
        return [
            _finding(
                "XLS_HEADERS",
                SEVERITY_WARN,
                document,
                f"La hoja '{sheet['name']}' no tiene encabezados claros en la primera fila.",
                detalle=f"vacios={empty_ratio:.2f}; numericos={numeric_ratio:.2f}",
            )
        ]
    return []


def _excel_sheet_findings(document: ParsedDocument, sheet: dict, integrity: dict) -> list[Finding]:
    """Revisa hojas vacías, celdas combinadas y encabezados de una hoja."""
    findings: list[Finding] = []
    if sheet.get("empty"):
        findings.append(
            _finding(
                "XLS_EMPTY_SHEET",
                SEVERITY_WARN,
                document,
                f"La hoja '{sheet['name']}' está vacía.",
            )
        )
    used = max(int(sheet.get("used_cells") or 1), 1)
    merged_ratio = float(sheet.get("merged_cells") or 0) / used
    if merged_ratio > float(integrity["xlsx_max_merged_ratio"]):
        findings.append(
            _finding(
                "XLS_MERGED_CELLS",
                SEVERITY_WARN,
                document,
                f"La hoja '{sheet['name']}' supera el umbral de celdas combinadas.",
                detalle=f"ratio={merged_ratio:.3f}",
            )
        )
    findings.extend(_excel_header_findings(document, sheet, integrity))
    return findings


def _validate_excel(document: ParsedDocument, config: dict) -> list[Finding]:
    findings: list[Finding] = []
    integrity = config["integrity"]
    error_tokens = [token.upper() for token in integrity["xlsx_formula_errors"]]
    sheets = document.structure.get("sheets") or []

    for sheet in sheets:
        findings.extend(_excel_sheet_findings(document, sheet, integrity))

    formula_hits = _excel_formula_hits(sheets, error_tokens)
    if formula_hits:
        findings.append(
            _finding(
                "XLS_FORMULA_ERROR",
                SEVERITY_FAIL,
                document,
                "Se detectaron errores de fórmula en el libro.",
                detalle="; ".join(formula_hits[:20]),
                evidencia="; ".join(formula_hits[:20]),
            )
        )
    elif sheets:
        findings.append(
            _finding(
                "XLS_FORMULA_ERROR",
                SEVERITY_PASS,
                document,
                "No se detectaron errores de fórmula.",
            )
        )
    return findings


def _validate_word(document: ParsedDocument, config: dict) -> list[Finding]:
    findings: list[Finding] = []
    n_paragraphs = int(document.structure.get("n_paragraphs") or 0)
    n_tables = int(document.structure.get("n_tables") or 0)
    n_images = int(document.structure.get("n_images") or 0)
    chars = len(document.text or "")
    findings.append(
        _finding(
            "DOC_STRUCTURE",
            SEVERITY_FAIL if n_paragraphs == 0 and n_tables == 0 else SEVERITY_PASS,
            document,
            "Estructura Word sin párrafos ni tablas."
            if n_paragraphs == 0 and n_tables == 0
            else "Estructura Word con contenido extraíble.",
            detalle=f"parrafos={n_paragraphs}; tablas={n_tables}; imagenes={n_images}",
        )
    )
    min_chars = int(config["integrity"]["min_extracted_chars"])
    if n_images > 0 and chars < max(min_chars, 40):
        findings.append(
            _finding(
                "DOC_EXTRACTABLE_TEXT",
                SEVERITY_WARN,
                document,
                "El documento tiene imágenes y muy poco texto extraíble.",
                detalle=f"imagenes={n_images}; chars={chars}",
            )
        )
    else:
        findings.append(
            _finding(
                "DOC_EXTRACTABLE_TEXT",
                SEVERITY_PASS,
                document,
                "Hay texto extraíble en el documento Word.",
                detalle=f"chars={chars}",
            )
        )
    return findings


def _heading_skips(headings: list[dict], allow_skip: bool) -> list[str]:
    if allow_skip or not headings:
        return []
    skips: list[str] = []
    previous = headings[0]["level"]
    for heading in headings[1:]:
        level = heading["level"]
        if level > previous + 1:
            skips.append(f"L{heading['line']}: H{previous} -> H{level} ({heading['text']})")
        previous = level
    return skips


def _resolve_local_target(document: ParsedDocument, target: str, input_root: Path) -> Path | None:
    parsed = urlparse(target)
    if parsed.scheme in {"http", "https", "mailto"}:
        return None
    clean = unquote(target.split("#", 1)[0].split("?", 1)[0]).strip()
    if not clean:
        return None
    candidate = (Path(document.absolute_path).parent / clean).resolve()
    if candidate.exists():
        return candidate
    alt = (input_root / clean).resolve()
    if alt.exists():
        return alt
    return candidate


def _markdown_encoding_findings(document: ParsedDocument) -> list[Finding]:
    """Reporta fallback de encoding y frontmatter YAML inválido."""
    findings: list[Finding] = []
    if document.encoding_fallback:
        findings.append(
            _finding(
                "MD_ENCODING",
                SEVERITY_WARN,
                document,
                f"El Markdown no está en UTF-8; se usó {document.encoding}.",
            )
        )
    if document.metadata.get("frontmatter_error"):
        findings.append(
            _finding(
                "MD_FRONTMATTER",
                SEVERITY_WARN,
                document,
                "El frontmatter YAML es inválido; se evaluó el resto del archivo.",
                detalle=str(document.metadata.get("frontmatter_error")),
            )
        )
    return findings


def _markdown_heading_findings(document: ParsedDocument, config: dict) -> list[Finding]:
    """Valida la jerarquía de encabezados Markdown."""
    skips = _heading_skips(
        document.structure.get("headings") or [],
        bool(config["integrity"].get("md_allow_heading_skip")),
    )
    if skips:
        return [
            _finding(
                "MD_HEADING_SKIP",
                SEVERITY_WARN,
                document,
                "Hay saltos inválidos en la jerarquía de encabezados.",
                detalle="; ".join(skips),
            )
        ]
    return [
        _finding(
            "MD_HEADING_SKIP",
            SEVERITY_PASS,
            document,
            "La jerarquía de encabezados es consistente.",
        )
    ]


def _markdown_html_findings(document: ParsedDocument) -> list[Finding]:
    """Detecta etiquetas HTML huérfanas en el Markdown."""
    parser = _TagBalanceParser()
    try:
        parser.feed(document.structure.get("raw_text") or document.text or "")
        parser.close()
        leftovers = parser.leftover()
    except Exception as exc:  # noqa: BLE001
        leftovers = [str(exc)]
    if leftovers:
        return [
            _finding(
                "MD_ORPHAN_HTML",
                SEVERITY_WARN,
                document,
                "Se detectaron etiquetas HTML huérfanas.",
                detalle=", ".join(leftovers[:20]),
            )
        ]
    return [
        _finding(
            "MD_ORPHAN_HTML",
            SEVERITY_PASS,
            document,
            "No hay etiquetas HTML huérfanas.",
        )
    ]


def _markdown_link_findings(document: ParsedDocument, input_root: Path) -> list[Finding]:
    """Valida enlaces locales y cuenta enlaces externos sin resolverlos."""
    findings: list[Finding] = []
    broken: list[str] = []
    external = 0
    for link in document.structure.get("links") or []:
        target = str(link.get("target") or "").strip()
        if not target or target.startswith("#"):
            continue
        parsed = urlparse(target)
        if parsed.scheme in {"http", "https", "mailto"}:
            external += 1
            continue
        resolved = _resolve_local_target(document, target, input_root)
        if resolved is None or not resolved.exists():
            broken.append(target)
    if broken:
        findings.append(
            _finding(
                "MD_BROKEN_LINK",
                SEVERITY_FAIL,
                document,
                "Hay enlaces locales o relativos rotos.",
                detalle="; ".join(broken[:20]),
                evidencia="; ".join(broken[:20]),
            )
        )
    else:
        findings.append(
            _finding(
                "MD_BROKEN_LINK",
                SEVERITY_PASS,
                document,
                "No hay enlaces locales rotos.",
            )
        )
    if external:
        findings.append(
            _finding(
                "MD_EXTERNAL_LINK",
                SEVERITY_INFO,
                document,
                "Hay enlaces externos; no se resolvieron porque el motor opera sin red.",
                detalle=f"n={external}",
            )
        )
    return findings


def _validate_markdown(document: ParsedDocument, config: dict, input_root: Path) -> list[Finding]:
    findings: list[Finding] = []
    findings.extend(_markdown_encoding_findings(document))
    findings.extend(_markdown_heading_findings(document, config))
    findings.extend(_markdown_html_findings(document))
    findings.extend(_markdown_link_findings(document, input_root))
    return findings


def validate_integrity(document: ParsedDocument, config: dict, input_root: str | Path) -> list[Finding]:
    """Ejecuta las pruebas de integridad y parsing de un documento.

    Recibe el documento parseado, la configuración y la carpeta raíz de entrada.
    Devuelve la lista de hallazgos de integridad.
    """
    findings: list[Finding] = []
    root = Path(input_root)

    if document.password_protected:
        findings.append(
            _finding(
                "INT_NOT_PASSWORD",
                SEVERITY_FAIL,
                document,
                "El archivo está protegido con contraseña o cifrado.",
                detalle=document.error_message or "",
            )
        )
        findings.append(
            _finding(
                "INT_READABLE",
                SEVERITY_FAIL,
                document,
                "No se pudo abrir el archivo protegido.",
            )
        )
        return findings

    if not document.parse_ok:
        findings.append(
            _finding(
                "INT_READABLE",
                SEVERITY_FAIL,
                document,
                "El archivo no se pudo abrir o está corrupto.",
                detalle=document.error_message or document.error_code or "",
            )
        )
        return findings

    findings.append(
        _finding("INT_READABLE", SEVERITY_PASS, document, "El archivo se abrió correctamente.")
    )
    findings.append(
        _finding("INT_NOT_PASSWORD", SEVERITY_PASS, document, "El archivo no está protegido con contraseña.")
    )

    min_chars = int(config["integrity"]["min_extracted_chars"])
    chars = len((document.text or "").strip())
    if document.size_bytes <= 0 or chars < min_chars:
        findings.append(
            _finding(
                "INT_NOT_EMPTY",
                SEVERITY_FAIL,
                document,
                "El archivo está vacío o no tiene texto extraíble.",
                detalle=f"bytes={document.size_bytes}; chars={chars}",
            )
        )
    else:
        findings.append(
            _finding(
                "INT_NOT_EMPTY",
                SEVERITY_PASS,
                document,
                "El archivo tiene contenido extraíble.",
                detalle=f"chars={chars}",
            )
        )

    size_kb = document.size_bytes / 1024.0
    density = _density(document)
    if size_kb >= float(config["integrity"]["density_min_file_kb"]) and density < float(
        config["integrity"]["density_min_chars_per_kb"]
    ):
        findings.append(
            _finding(
                "INT_DENSITY",
                SEVERITY_WARN,
                document,
                "Documento pesado con muy poco texto extraído.",
                detalle=f"kb={size_kb:.1f}; chars_por_kb={density:.1f}",
            )
        )
    else:
        findings.append(
            _finding(
                "INT_DENSITY",
                SEVERITY_PASS,
                document,
                "La densidad de extracción está dentro del umbral.",
                detalle=f"kb={size_kb:.1f}; chars_por_kb={density:.1f}",
            )
        )

    if document.format in {"xlsx", "xls"}:
        findings.extend(_validate_excel(document, config))
    elif document.format == "docx":
        findings.extend(_validate_word(document, config))
    elif document.format == "md":
        findings.extend(_validate_markdown(document, config, root))
    return findings
