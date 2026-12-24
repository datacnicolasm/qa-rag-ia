"""Cálculo de estado Aprobado / Alerta / Rechazado."""

from __future__ import annotations

from collections import Counter

from src.models import (
    STATUS_ALERT,
    STATUS_APPROVED,
    STATUS_REJECTED,
    Finding,
    ParsedDocument,
)


def status_from_findings(findings: list[Finding], config: dict) -> str:
    """Calcula Aprobado, Alerta o Rechazado a partir de las severidades.

    Recibe los hallazgos y la configuración de scoring. Devuelve el estado.
    """
    fail_set = set(config["scoring"]["fail_severities"])
    warn_set = set(config["scoring"]["warn_severities"])
    severities = {finding.severidad for finding in findings}
    if severities & fail_set:
        return STATUS_REJECTED
    if severities & warn_set:
        return STATUS_ALERT
    return STATUS_APPROVED


def score_run(
    documents: list[ParsedDocument],
    findings: list[Finding],
    config: dict,
) -> dict:
    """Arma el resumen de scoring de la corrida.

    Recibe documentos, hallazgos y configuración.
    Devuelve estado global, conteos y estado por archivo.
    """
    by_file: dict[str, list[Finding]] = {}
    for finding in findings:
        by_file.setdefault(finding.archivo, []).append(finding)

    document_status: dict[str, str] = {}
    for document in documents:
        document_status[document.relative_path] = status_from_findings(
            by_file.get(document.relative_path, []),
            config,
        )

    counts = Counter(document_status.values())
    severity_counts = Counter(finding.severidad for finding in findings)
    by_block: dict[str, dict[str, int]] = {}
    for finding in findings:
        block = by_block.setdefault(finding.bloque, {"FAIL": 0, "WARN": 0, "INFO": 0, "PASS": 0})
        block[finding.severidad] = block.get(finding.severidad, 0) + 1

    global_status = status_from_findings(findings, config)
    return {
        "estado_global": global_status,
        "aprobado": counts.get(STATUS_APPROVED, 0),
        "alerta": counts.get(STATUS_ALERT, 0),
        "rechazado": counts.get(STATUS_REJECTED, 0),
        "PASS": severity_counts.get("PASS", 0),
        "WARN": severity_counts.get("WARN", 0),
        "FAIL": severity_counts.get("FAIL", 0),
        "INFO": severity_counts.get("INFO", 0),
        "por_bloque": by_block,
        "estado_por_archivo": document_status,
    }
