"""Detección regex de PII y secretos, con enmascarado para evidencias."""

from __future__ import annotations

import re

from src.models import BLOCK_GOVERNANCE, SEVERITY_PASS, Finding, ParsedDocument


# Correos: local@dominio con TLD de al menos dos letras.
EMAIL_RE = re.compile(r"\b[A-Z0-9._%+\-]+@[A-Z0-9.\-]+\.[A-Z]{2,}\b", re.IGNORECASE)
# Teléfonos: celular colombiano, fijo con +57/0057, o patrón local 3+4 dígitos.
PHONE_RE = re.compile(
    r"(?<!\d)(?:(?:\+|00)57[\s\-]?)?3\d{2}[\s\-]?\d{3}[\s\-]?\d{4}(?!\d)"
    r"|(?<!\d)(?:\+|00)57[\s\-]?\d{7,10}(?!\d)"
    r"|(?<!\d)\d{3}[\s\-]\d{4}(?!\d)"
)
# Cédula/NIT con prefijo, o número con puntos de miles.
ID_RE = re.compile(
    r"\b(?:c\.?c\.?|cédula|cedula|nit)\s*[:#\-]?\s*\d{6,12}\b|\b\d{1,3}(?:\.\d{3}){2,3}\b",
    re.IGNORECASE,
)
# Secretos: asignaciones tipo api_key/password, Bearer, claves AWS y sk-.
SECRET_RE = re.compile(
    r"(?i)(?:api[_-]?key|secret|password|passwd|token)\s*[:=]\s*['\"]?[^\s'\"]{6,}"
    r"|Bearer\s+[A-Za-z0-9\-\._~\+\/]+=*"
    r"|AKIA[0-9A-Z]{16}"
    r"|sk-[A-Za-z0-9]{16,}"
)
DATE_RE = re.compile(r"\b(?:\d{4}-\d{2}-\d{2}|\d{2}/\d{2}/\d{4}|\d{2}-\d{2}-\d{4})\b")
VERSION_RE = re.compile(r"\bv?\d+\.\d+(?:\.\d+)+\b", re.IGNORECASE)
JIRA_RE = re.compile(r"\b[A-Z][A-Z0-9]+-\d+\b")
CEDULA_DOTS_RE = re.compile(r"\b\d{1,3}(?:\.\d{3}){2,3}\b")


def mask_email(value: str) -> str:
    """Enmascara un correo dejando prefijo y TLD.

    Recibe el correo original. Devuelve una versión segura para evidencias.
    """
    local, _, domain = value.partition("@")
    prefix = local[:2] if len(local) >= 2 else local[:1]
    return f"{prefix}***@***.{domain.split('.')[-1] if domain else '***'}"


def mask_generic(value: str) -> str:
    """Enmascara un valor dejando solo los últimos cuatro caracteres compactos.

    Recibe el texto original. Devuelve `***` o `***` más el sufijo visible.
    """
    compact = re.sub(r"\s+", "", value)
    if len(compact) <= 4:
        return "***"
    return f"***{compact[-4:]}"


def _excluded_email(email: str, domains: list[str]) -> bool:
    domain = email.split("@")[-1].lower()
    return domain in {item.lower() for item in domains}


def _noise_spans(text: str) -> list[tuple[int, int]]:
    spans: list[tuple[int, int]] = []
    for match in DATE_RE.finditer(text):
        spans.append((match.start(), match.end()))
    for match in JIRA_RE.finditer(text):
        spans.append((match.start(), match.end()))
    for match in VERSION_RE.finditer(text):
        token = match.group(0)
        if CEDULA_DOTS_RE.fullmatch(token):
            continue
        spans.append((match.start(), match.end()))
    return spans


def _inside_noise(start: int, end: int, spans: list[tuple[int, int]]) -> bool:
    return any(start >= span_start and end <= span_end for span_start, span_end in spans)


def _collect_matches(pattern: re.Pattern[str], text: str, spans: list[tuple[int, int]]) -> list[str]:
    hits: list[str] = []
    for match in pattern.finditer(text):
        raw = match.group(0)
        if _inside_noise(match.start(), match.end(), spans):
            continue
        if DATE_RE.fullmatch(raw.strip()) or JIRA_RE.fullmatch(raw.strip()):
            continue
        if VERSION_RE.fullmatch(raw.strip()) and not CEDULA_DOTS_RE.fullmatch(raw.strip()):
            continue
        hits.append(raw)
    return hits


def _pii_finding(
    document: ParsedDocument,
    check_id: str,
    severity: str,
    message: str,
    hits: list[str],
) -> Finding:
    """Arma un hallazgo de PII con evidencia ya enmascarada."""
    return Finding(
        check_id=check_id,
        bloque=BLOCK_GOVERNANCE,
        severidad=severity,
        archivo=document.relative_path,
        mensaje=message,
        detalle=f"n={len(hits)}",
        evidencia_redactada="; ".join(hits[:20]),
    )


def _email_hits(text: str, governance: dict) -> list[str]:
    emails = []
    for match in EMAIL_RE.findall(text):
        if not _excluded_email(match, governance.get("pii_exclude_email_domains") or []):
            emails.append(mask_email(match) if governance.get("pii_mask_in_evidence", True) else match)
    return emails


def _phone_hits(text: str, noise: list[tuple[int, int]]) -> list[str]:
    phone_raw = [
        match
        for match in _collect_matches(PHONE_RE, text, noise)
        if len(re.sub(r"\D", "", match)) >= 7
    ]
    return [mask_generic(match) for match in phone_raw]


def validate_pii(document: ParsedDocument, config: dict) -> list[Finding]:
    """Detecta posibles PII o secretos y los reporta enmascarados.

    Recibe el documento parseado y la configuración.
    Devuelve hallazgos de gobierno; una lista vacía si PII está desactivado o el parseo falló.
    """
    governance = config["governance"]
    if not governance.get("pii_enabled", True) or not document.parse_ok:
        return []

    text = document.text or ""
    severity = governance.get("pii_severity", "WARN")
    findings: list[Finding] = []

    emails = _email_hits(text, governance)
    if emails:
        findings.append(
            _pii_finding(
                document,
                check_id="GOV_PII_EMAIL",
                severity=severity,
                message="Se detectaron posibles correos electrónicos.",
                hits=sorted(set(emails)),
            )
        )

    noise = _noise_spans(text)
    phones = _phone_hits(text, noise)
    if phones:
        findings.append(
            _pii_finding(
                document,
                check_id="GOV_PII_PHONE",
                severity=severity,
                message="Se detectaron posibles números de teléfono.",
                hits=phones,
            )
        )

    ids = [mask_generic(match) for match in _collect_matches(ID_RE, text, noise)]
    if ids:
        findings.append(
            _pii_finding(
                document,
                check_id="GOV_PII_ID",
                severity=severity,
                message="Se detectaron posibles cédulas, NIT o identificadores.",
                hits=ids,
            )
        )

    secrets = [mask_generic(match) for match in SECRET_RE.findall(text)]
    if secrets:
        findings.append(
            _pii_finding(
                document,
                check_id="GOV_PII_SECRET",
                severity=severity,
                message="Se detectaron posibles secretos, tokens o contraseñas.",
                hits=secrets,
            )
        )

    if not findings:
        findings.append(
            Finding(
                check_id="GOV_PII",
                bloque=BLOCK_GOVERNANCE,
                severidad=SEVERITY_PASS,
                archivo=document.relative_path,
                mensaje="No se detectaron patrones básicos de PII o secretos.",
            )
        )
    return findings
