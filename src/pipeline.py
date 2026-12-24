"""Orquestación del motor: discovery, parseo, validación, chunking y evidencia."""

from __future__ import annotations

import platform
import socket
from datetime import datetime
from pathlib import Path
from typing import Any

from src import __version__
from src.chunking.metrics import aggregate_chunk_stats, compute_chunk_stats, validate_chunking
from src.chunking.splitter import chunk_document, resolve_token_estimator
from src.discovery import discover_files
from src.models import (
    BLOCK_DISCOVERY,
    SEVERITY_INFO,
    ChunkRecord,
    Finding,
    ParsedDocument,
    RunReport,
)
from src.parsers.base import parse_file
from src.reporting.evidence import write_evidence
from src.reporting.scoring import score_run
from src.validators.duplicates import validate_duplicates
from src.validators.governance import validate_governance
from src.validators.integrity import validate_integrity
from src.validators.pii import validate_pii


class PipelineError(RuntimeError):
    """Error controlado de ejecución."""


def _now_iso() -> str:
    """Devuelve la fecha y hora local en ISO-8601."""
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _skipped_findings(skipped: list) -> list[Finding]:
    """Convierte archivos omitidos relevantes en hallazgos INFO de descubrimiento."""
    findings: list[Finding] = []
    for candidate in skipped:
        if candidate.skipped_reason == "ignorado":
            continue
        findings.append(
            Finding(
                check_id="DISC_SKIPPED",
                bloque=BLOCK_DISCOVERY,
                severidad=SEVERITY_INFO,
                archivo=candidate.relative_path,
                mensaje="Archivo omitido.",
                detalle=candidate.skipped_reason or "",
            )
        )
    return findings


def _evaluate_document(
    candidate,
    root: Path,
    config: dict[str, Any],
    estimate,
) -> tuple[ParsedDocument, list[Finding], list[ChunkRecord], Any]:
    """Parsea un documento y ejecuta integridad, gobierno, PII y chunking."""
    document = parse_file(candidate)
    findings: list[Finding] = []
    findings.extend(validate_integrity(document, config, root))
    findings.extend(validate_governance(document, config))
    findings.extend(validate_pii(document, config))
    doc_chunks = chunk_document(document, config, estimate)
    stats = compute_chunk_stats(doc_chunks)
    findings.extend(validate_chunking(document, doc_chunks, stats, config))
    return document, findings, doc_chunks, stats


def _documents_payload(
    documents: list[ParsedDocument],
    summary: dict[str, Any],
    stats_by_doc: dict[str, Any],
) -> list[dict[str, Any]]:
    """Arma el resumen serializable de cada documento, sin filas crudas."""
    documents_payload = []
    for document in documents:
        payload = document.to_summary_dict()
        payload["estado"] = summary["estado_por_archivo"].get(document.relative_path)
        payload["estructura"] = {
            key: value
            for key, value in document.structure.items()
            if key not in {"rows", "raw_text", "paragraphs", "table_rows"}
        }
        if document.format in {"xlsx", "xls"}:
            payload["estructura"]["sheets"] = [
                {
                    key: value
                    for key, value in sheet.items()
                    if key not in {"rows"}
                }
                for sheet in document.structure.get("sheets") or []
            ]
        payload["chunking"] = stats_by_doc[document.relative_path].to_dict()
        documents_payload.append(payload)
    return documents_payload


def run_pipeline(
    input_dir: str | Path,
    output_dir: str | Path,
    config: dict[str, Any],
) -> tuple[RunReport, Path]:
    """Ejecuta el motor completo sobre una carpeta y escribe evidencias.

    Recibe la carpeta de entrada, la de salida y la configuración.
    Devuelve el reporte de la corrida y la ruta de la carpeta `evidencias/run_*`.
    """
    started = datetime.now().astimezone()
    run_id = started.strftime("%Y%m%d_%H%M%S")
    root = Path(input_dir)
    if not root.exists() or not root.is_dir():
        raise PipelineError(f"La carpeta de entrada no existe: {root}")

    supported, skipped = discover_files(root, config)
    if not supported:
        raise PipelineError(
            f"No hay documentos soportados en {root}. "
            "En desarrollo use --input ejemplo_archivos."
        )

    estimate, estimator_name = resolve_token_estimator(config)
    documents: list[ParsedDocument] = []
    findings: list[Finding] = _skipped_findings(skipped)
    chunks: list[ChunkRecord] = []
    stats_by_doc = {}

    for candidate in supported:
        document, doc_findings, doc_chunks, stats = _evaluate_document(
            candidate, root, config, estimate
        )
        documents.append(document)
        findings.extend(doc_findings)
        stats_by_doc[document.relative_path] = stats
        chunks.extend(doc_chunks)

    dup_findings, duplicates = validate_duplicates(documents, config)
    findings.extend(dup_findings)

    summary = score_run(documents, findings, config)
    chunking_global = aggregate_chunk_stats(stats_by_doc, chunks)
    finished = datetime.now().astimezone()
    snapshot = {key: value for key, value in config.items() if not str(key).startswith("_")}
    report = RunReport(
        run_id=run_id,
        started_at=started.isoformat(timespec="seconds"),
        finished_at=finished.isoformat(timespec="seconds"),
        timezone=str(started.tzinfo),
        hostname=socket.gethostname(),
        python_version=platform.python_version(),
        tool_version=__version__,
        input_dir=str(root),
        n_files_discovered=len(supported) + len(skipped),
        n_files_supported=len(supported),
        n_files_skipped=len([item for item in skipped if item.skipped_reason != "ignorado"]),
        token_estimator=estimator_name,
        config_snapshot=snapshot,
        summary=summary,
        documents=_documents_payload(documents, summary, stats_by_doc),
        findings=[finding.to_dict() for finding in findings],
        duplicates=duplicates,
        chunking_global=chunking_global,
        skipped_files=[
            {
                "archivo": item.relative_path,
                "motivo": item.skipped_reason,
            }
            for item in skipped
            if item.skipped_reason != "ignorado"
        ],
    )
    run_dir = write_evidence(
        output_dir,
        report,
        documents,
        findings,
        chunks,
        preview_chars=int(config["chunking"].get("preview_chars", 160)),
    )
    return report, run_dir
