"""Pruebas de metadatos, frescura y marcadores pendientes."""

from __future__ import annotations

import re
from datetime import datetime, timezone

from src.models import (
    BLOCK_GOVERNANCE,
    SEVERITY_INFO,
    SEVERITY_PASS,
    SEVERITY_WARN,
    Finding,
    ParsedDocument,
)


def _present(value: object) -> bool:
    if value is None:
        return False
    if isinstance(value, str) and not value.strip():
        return False
    return True


def _metadata_value(document: ParsedDocument, field: str) -> tuple[object, str]:
    metadata = document.metadata or {}
    if field == "autor":
        return metadata.get("autor"), "contenido"
    if field == "area":
        return metadata.get("area"), "contenido"
    if field == "vigencia":
        return metadata.get("vigencia"), "contenido"
    if field == "fecha_actualizacion":
        if _present(metadata.get("fecha_actualizacion")):
            return metadata.get("fecha_actualizacion"), "contenido"
        if document.mtime:
            iso = datetime.fromtimestamp(document.mtime, tz=timezone.utc).date().isoformat()
            return iso, "mtime"
    return metadata.get(field), "contenido"


def validate_governance(document: ParsedDocument, config: dict) -> list[Finding]:
    findings: list[Finding] = []
    if not document.parse_ok:
        return findings

    missing: list[str] = []
    fallback_date = False
    for field in config["governance"]["required_fields"]:
        value, source = _metadata_value(document, field)
        if field == "fecha_actualizacion" and source == "mtime" and _present(value):
            fallback_date = True
            continue
        if not _present(value):
            missing.append(field)

    if missing:
        findings.append(
            Finding(
                check_id="GOV_REQUIRED_METADATA",
                bloque=BLOCK_GOVERNANCE,
                severidad=SEVERITY_WARN,
                archivo=document.relative_path,
                mensaje="Faltan campos de metadatos obligatorios.",
                detalle=", ".join(missing),
            )
        )
    else:
        findings.append(
            Finding(
                check_id="GOV_REQUIRED_METADATA",
                bloque=BLOCK_GOVERNANCE,
                severidad=SEVERITY_PASS,
                archivo=document.relative_path,
                mensaje="Los metadatos obligatorios están presentes.",
            )
        )
    if fallback_date:
        findings.append(
            Finding(
                check_id="GOV_DATE_FALLBACK",
                bloque=BLOCK_GOVERNANCE,
                severidad=SEVERITY_INFO,
                archivo=document.relative_path,
                mensaje="La fecha de actualización se tomó del mtime del sistema de archivos.",
            )
        )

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

    markers = config["governance"].get("pending_markers") or []
    hits: list[str] = []
    text = document.text or ""
    for marker in markers:
        pattern = re.compile(rf"(?<!\w){re.escape(marker)}(?!\w)", re.IGNORECASE)
        found = pattern.findall(text)
        if found:
            hits.append(f"{marker} x{len(found)}")
    if hits:
        findings.append(
            Finding(
                check_id="GOV_PENDING_MARKERS",
                bloque=BLOCK_GOVERNANCE,
                severidad=SEVERITY_WARN,
                archivo=document.relative_path,
                mensaje="Se detectaron marcadores de contenido pendiente.",
                detalle="; ".join(hits),
                evidencia_redactada="; ".join(hits),
            )
        )
    else:
        findings.append(
            Finding(
                check_id="GOV_PENDING_MARKERS",
                bloque=BLOCK_GOVERNANCE,
                severidad=SEVERITY_PASS,
                archivo=document.relative_path,
                mensaje="No hay marcadores de contenido pendiente.",
            )
        )
    return findings
