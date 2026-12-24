"""Pruebas de frescura y marcadores de contenido pendiente."""

from __future__ import annotations

import re
from datetime import datetime

from src.models import (
    BLOCK_GOVERNANCE,
    SEVERITY_PASS,
    SEVERITY_WARN,
    Finding,
    ParsedDocument,
)


# TODO, FIXME y XXX se buscan en mayúsculas porque "todo" es una palabra normal en español.
CASE_SENSITIVE_MARKERS = {"TODO", "FIXME", "XXX"}
SHEET_HEADER_RE = re.compile(r"^# Hoja:\s*(.+)$")
SNIPPET_CHARS = 80
MAX_EVIDENCE_HITS = 8


def validate_governance(document: ParsedDocument, config: dict) -> list[Finding]:
    """Evalúa frescura y marcadores de contenido pendiente.

    Recibe el documento parseado y la configuración.
    Devuelve hallazgos `GOV_FRESHNESS` y `GOV_PENDING_MARKERS`; una lista vacía si el parseo falló.
    """
    findings: list[Finding] = []
    if not document.parse_ok:
        return findings

    findings.extend(_freshness_findings(document, config))
    findings.extend(_pending_marker_findings(document, config))
    return findings


def _freshness_findings(document: ParsedDocument, config: dict) -> list[Finding]:
    """Arma el hallazgo de frescura cuando hay fecha de modificación."""
    max_days = int(config["governance"]["freshness_max_days"])
    if not document.mtime:
        return []

    age_days = (datetime.now().timestamp() - document.mtime) / 86400.0
    if age_days > max_days:
        return [
            Finding(
                check_id="GOV_FRESHNESS",
                bloque=BLOCK_GOVERNANCE,
                severidad=SEVERITY_WARN,
                archivo=document.relative_path,
                mensaje="El archivo supera el umbral de días sin modificarse.",
                detalle=f"dias={age_days:.1f}; umbral={max_days}",
            )
        ]
    return [
        Finding(
            check_id="GOV_FRESHNESS",
            bloque=BLOCK_GOVERNANCE,
            severidad=SEVERITY_PASS,
            archivo=document.relative_path,
            mensaje="El archivo está dentro del umbral de frescura.",
            detalle=f"dias={age_days:.1f}; umbral={max_days}",
        )
    ]


def _pending_marker_findings(document: ParsedDocument, config: dict) -> list[Finding]:
    """Busca marcadores de borrador o contenido incompleto en el texto extraído."""
    governance = config["governance"]
    if not governance.get("pending_markers_enabled", True):
        return []

    markers = [str(marker).strip() for marker in (governance.get("pending_markers") or []) if str(marker).strip()]
    if not markers:
        return []

    hits = _collect_pending_hits(document.text or "", markers)
    severity = str(governance.get("pending_markers_severity") or SEVERITY_WARN)
    if not hits:
        return [
            Finding(
                check_id="GOV_PENDING_MARKERS",
                bloque=BLOCK_GOVERNANCE,
                severidad=SEVERITY_PASS,
                archivo=document.relative_path,
                mensaje="No se encontraron marcadores de contenido pendiente.",
                detalle="n=0",
            )
        ]

    evidence = "; ".join(hits[:MAX_EVIDENCE_HITS])
    return [
        Finding(
            check_id="GOV_PENDING_MARKERS",
            bloque=BLOCK_GOVERNANCE,
            severidad=severity,
            archivo=document.relative_path,
            mensaje="El documento contiene marcadores de contenido pendiente o en borrador.",
            detalle=f"n={len(hits)}",
            evidencia_redactada=evidence,
        )
    ]


def _collect_pending_hits(text: str, markers: list[str]) -> list[str]:
    """Recorre el texto por líneas y arma evidencias con ubicación y fragmento."""
    compiled = [(marker, _marker_pattern(marker)) for marker in markers]
    hits: list[str] = []
    current_sheet = ""

    for line_number, line in enumerate(text.splitlines(), start=1):
        sheet_match = SHEET_HEADER_RE.match(line.strip())
        if sheet_match:
            current_sheet = sheet_match.group(1).strip()
            continue
        for marker, pattern in compiled:
            if not pattern.search(line):
                continue
            location = f"linea={line_number}"
            if current_sheet:
                location = f"hoja={current_sheet}; {location}"
            hits.append(f"{marker} @ {location}: {_snippet(line)}")
    return hits


def _marker_pattern(marker: str) -> re.Pattern[str]:
    """Compila un marcador con límite de palabra; TODO/FIXME/XXX distinguen mayúsculas."""
    escaped = re.escape(marker)
    flags = 0 if marker.upper() in CASE_SENSITIVE_MARKERS else re.IGNORECASE
    return re.compile(rf"\b{escaped}\b", flags)


def _snippet(line: str) -> str:
    """Devuelve un fragmento corto de la línea donde apareció el marcador."""
    compact = " ".join(line.split())
    if len(compact) <= SNIPPET_CHARS:
        return compact
    return compact[: SNIPPET_CHARS - 3] + "..."
