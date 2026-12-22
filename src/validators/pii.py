"""Detección regex de PII y secretos, con enmascarado para evidencias."""

from __future__ import annotations

import re

from src.models import BLOCK_GOVERNANCE, SEVERITY_PASS, Finding, ParsedDocument


EMAIL_RE = re.compile(r"\b[A-Z0-9._%+\-]+@[A-Z0-9.\-]+\.[A-Z]{2,}\b", re.IGNORECASE)
PHONE_RE = re.compile(
    r"(?<!\d)(?:(?:\+|00)57[\s\-]?)?3\d{2}[\s\-]?\d{3}[\s\-]?\d{4}(?!\d)"
    r"|(?<!\d)(?:\+|00)57[\s\-]?\d{7,10}(?!\d)"
    r"|(?<!\d)\d{3}[\s\-]\d{4}(?!\d)"
)
ID_RE = re.compile(
    r"\b(?:c\.?c\.?|cédula|cedula|nit)\s*[:#\-]?\s*\d{6,12}\b|\b\d{1,3}(?:\.\d{3}){2,3}\b",
    re.IGNORECASE,
)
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
    local, _, domain = value.partition("@")
    prefix = local[:2] if len(local) >= 2 else local[:1]
    return f"{prefix}***@***.{domain.split('.')[-1] if domain else '***'}"


def mask_generic(value: str) -> str:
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


def validate_pii(document: ParsedDocument, config: dict) -> list[Finding]:
    governance = config["governance"]
    if not governance.get("pii_enabled", True) or not document.parse_ok:
        return []

    text = document.text or ""
    severity = governance.get("pii_severity", "WARN")
    findings: list[Finding] = []

    emails = []
    for match in EMAIL_RE.findall(text):
        if not _excluded_email(match, governance.get("pii_exclude_email_domains") or []):
            emails.append(mask_email(match) if governance.get("pii_mask_in_evidence", True) else match)
    if emails:
        findings.append(
            Finding(
                check_id="GOV_PII_EMAIL",
                bloque=BLOCK_GOVERNANCE,
                severidad=severity,
                archivo=document.relative_path,
                mensaje="Se detectaron posibles correos electrónicos.",
                detalle=f"n={len(emails)}",
                evidencia_redactada="; ".join(sorted(set(emails))[:20]),
            )
        )

    noise = _noise_spans(text)
    phone_raw = [
        match
        for match in _collect_matches(PHONE_RE, text, noise)
        if len(re.sub(r"\D", "", match)) >= 7
    ]
    phones = [mask_generic(match) for match in phone_raw]
    if phones:
        findings.append(
            Finding(
                check_id="GOV_PII_PHONE",
                bloque=BLOCK_GOVERNANCE,
                severidad=severity,
                archivo=document.relative_path,
                mensaje="Se detectaron posibles números de teléfono.",
                detalle=f"n={len(phones)}",
                evidencia_redactada="; ".join(phones[:20]),
            )
        )

    ids = [mask_generic(match) for match in _collect_matches(ID_RE, text, noise)]
    if ids:
        findings.append(
            Finding(
                check_id="GOV_PII_ID",
                bloque=BLOCK_GOVERNANCE,
                severidad=severity,
                archivo=document.relative_path,
                mensaje="Se detectaron posibles cédulas, NIT o identificadores.",
                detalle=f"n={len(ids)}",
                evidencia_redactada="; ".join(ids[:20]),
            )
        )

    secrets = [mask_generic(match) for match in SECRET_RE.findall(text)]
    if secrets:
        findings.append(
            Finding(
                check_id="GOV_PII_SECRET",
                bloque=BLOCK_GOVERNANCE,
                severidad=severity,
                archivo=document.relative_path,
                mensaje="Se detectaron posibles secretos, tokens o contraseñas.",
                detalle=f"n={len(secrets)}",
                evidencia_redactada="; ".join(secrets[:20]),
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
