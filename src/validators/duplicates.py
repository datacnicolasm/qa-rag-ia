"""Detección de duplicados exactos y boilerplate repetido."""

from __future__ import annotations

import re
from collections import defaultdict

from src.models import BLOCK_GOVERNANCE, SEVERITY_INFO, SEVERITY_WARN, Finding, ParsedDocument


def _normalize_paragraph(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip().lower()


def validate_duplicates(
    documents: list[ParsedDocument],
    config: dict,
) -> tuple[list[Finding], dict]:
    """Detecta duplicados exactos por hash y párrafos repetidos entre documentos.

    Recibe la lista de documentos y la configuración.
    Devuelve los hallazgos y el reporte de grupos de duplicados.
    """
    findings: list[Finding] = []
    by_hash: dict[str, list[str]] = defaultdict(list)
    for document in documents:
        if document.sha256:
            by_hash[document.sha256].append(document.relative_path)

    hash_groups = []
    for digest, paths in sorted(by_hash.items()):
        unique_paths = sorted(set(paths))
        if len(unique_paths) < 2:
            continue
        hash_groups.append({"sha256": digest, "archivos": unique_paths})
        for path in unique_paths:
            findings.append(
                Finding(
                    check_id="GOV_DUP_HASH",
                    bloque=BLOCK_GOVERNANCE,
                    severidad=SEVERITY_WARN,
                    archivo=path,
                    mensaje="Archivo duplicado exacto (SHA-256).",
                    detalle="; ".join(unique_paths),
                    evidencia_redactada=digest,
                )
            )

    min_chars = int(config["governance"]["boilerplate_min_chars"])
    min_docs = int(config["governance"]["boilerplate_min_docs"])
    paragraph_docs: dict[str, set[str]] = defaultdict(set)
    paragraph_sample: dict[str, str] = {}
    for document in documents:
        if not document.parse_ok:
            continue
        paragraphs = document.structure.get("paragraphs") or []
        if not paragraphs and document.text:
            paragraphs = [part.strip() for part in re.split(r"\n\s*\n", document.text) if part.strip()]
        seen_in_doc: set[str] = set()
        for paragraph in paragraphs:
            normalized = _normalize_paragraph(paragraph)
            if len(normalized) < min_chars or normalized in seen_in_doc:
                continue
            seen_in_doc.add(normalized)
            paragraph_docs[normalized].add(document.relative_path)
            paragraph_sample.setdefault(normalized, paragraph.strip()[:160])

    boilerplate_groups = []
    for normalized, paths in paragraph_docs.items():
        if len(paths) < min_docs:
            continue
        ordered = sorted(paths)
        sample = paragraph_sample[normalized]
        boilerplate_groups.append({"preview": sample, "archivos": ordered, "n_docs": len(ordered)})
        for path in ordered:
            findings.append(
                Finding(
                    check_id="GOV_BOILERPLATE",
                    bloque=BLOCK_GOVERNANCE,
                    severidad=SEVERITY_WARN,
                    archivo=path,
                    mensaje="Párrafo repetido de forma exacta en varios documentos.",
                    detalle=f"docs={len(ordered)}",
                    evidencia_redactada=sample,
                )
            )

    if not hash_groups and not boilerplate_groups:
        findings.append(
            Finding(
                check_id="GOV_DUP_HASH",
                bloque=BLOCK_GOVERNANCE,
                severidad=SEVERITY_INFO,
                archivo="*",
                mensaje="No se detectaron duplicados exactos ni boilerplate repetido.",
            )
        )

    report = {"hash_groups": hash_groups, "boilerplate_groups": boilerplate_groups}
    return findings, report
