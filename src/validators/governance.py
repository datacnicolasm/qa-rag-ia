"""Pruebas de frescura de documentos."""

from __future__ import annotations

from datetime import datetime

from src.models import (
    BLOCK_GOVERNANCE,
    SEVERITY_PASS,
    SEVERITY_WARN,
    Finding,
    ParsedDocument,
)


def validate_governance(document: ParsedDocument, config: dict) -> list[Finding]:
    """Evalúa la frescura de un documento.

    Recibe el documento parseado y la configuración.
    Devuelve hallazgos `GOV_FRESHNESS`; una lista vacía si el parseo falló.
    """
    findings: list[Finding] = []
    if not document.parse_ok:
        return findings

    max_days = int(config["governance"]["freshness_max_days"])
    if document.mtime:
        age_days = (datetime.now().timestamp() - document.mtime) / 86400.0
        if age_days > max_days:
            findings.append(
                Finding(
                    check_id="GOV_FRESHNESS",
                    bloque=BLOCK_GOVERNANCE,
                    severidad=SEVERITY_WARN,
                    archivo=document.relative_path,
                    mensaje="El archivo supera el umbral de días sin modificarse.",
                    detalle=f"dias={age_days:.1f}; umbral={max_days}",
                )
            )
        else:
            findings.append(
                Finding(
                    check_id="GOV_FRESHNESS",
                    bloque=BLOCK_GOVERNANCE,
                    severidad=SEVERITY_PASS,
                    archivo=document.relative_path,
                    mensaje="El archivo está dentro del umbral de frescura.",
                    detalle=f"dias={age_days:.1f}; umbral={max_days}",
                )
            )
    return findings
