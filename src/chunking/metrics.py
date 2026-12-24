"""Métricas y checks de la simulación de chunking."""

from __future__ import annotations

import math
from statistics import mean

from src.models import (
    BLOCK_CHUNKING,
    SEVERITY_FAIL,
    SEVERITY_PASS,
    SEVERITY_WARN,
    ChunkRecord,
    DocumentChunkStats,
    Finding,
    ParsedDocument,
)


def _percentile(values: list[int], percentile: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    if len(ordered) == 1:
        return float(ordered[0])
    rank = (len(ordered) - 1) * percentile
    low = math.floor(rank)
    high = math.ceil(rank)
    if low == high:
        return float(ordered[low])
    weight = rank - low
    return float(ordered[low] * (1 - weight) + ordered[high] * weight)


def compute_chunk_stats(chunks: list[ChunkRecord]) -> DocumentChunkStats:
    """Calcula métricas de tamaño y calidad de una lista de chunks.

    Recibe los chunks de un documento. Devuelve `DocumentChunkStats`.
    """
    if not chunks:
        return DocumentChunkStats()
    tokens = [chunk.n_tokens_aprox for chunk in chunks]
    return DocumentChunkStats(
        n_chunks=len(chunks),
        tokens_min=min(tokens),
        tokens_max=max(tokens),
        tokens_avg=round(mean(tokens), 2),
        tokens_p90=round(_percentile(tokens, 0.90), 2),
        n_huerfanos=sum(1 for chunk in chunks if chunk.huerfano),
        n_vacios=sum(1 for chunk in chunks if chunk.vacio),
        n_truncados=sum(1 for chunk in chunks if chunk.truncado),
    )


def aggregate_chunk_stats(stats_by_doc: dict[str, DocumentChunkStats], chunks: list[ChunkRecord]) -> dict:
    """Agrega métricas globales y por documento de la simulación de chunking.

    Recibe las estadísticas por documento y todos los chunks. Devuelve el payload serializable.
    """
    global_stats = compute_chunk_stats(chunks)
    payload = global_stats.to_dict()
    payload["por_documento"] = {doc_id: stats.to_dict() for doc_id, stats in stats_by_doc.items()}
    payload["distribucion_tokens"] = [chunk.n_tokens_aprox for chunk in chunks]
    return payload


def validate_chunking(
    document: ParsedDocument,
    chunks: list[ChunkRecord],
    stats: DocumentChunkStats,
    config: dict,
) -> list[Finding]:
    """Evalúa chunks vacíos, huérfanos y sobredimensionados.

    Recibe el documento, sus chunks, las métricas y la configuración.
    Devuelve los hallazgos `CHK_*`.
    """
    findings: list[Finding] = []
    if not document.parse_ok:
        return findings

    if stats.n_vacios or stats.n_chunks == 0:
        findings.append(
            Finding(
                check_id="CHK_EMPTY",
                bloque=BLOCK_CHUNKING,
                severidad=SEVERITY_FAIL,
                archivo=document.relative_path,
                mensaje="La simulación produjo chunks vacíos o ningún chunk.",
                detalle=f"chunks={stats.n_chunks}; vacios={stats.n_vacios}",
            )
        )
    else:
        findings.append(
            Finding(
                check_id="CHK_EMPTY",
                bloque=BLOCK_CHUNKING,
                severidad=SEVERITY_PASS,
                archivo=document.relative_path,
                mensaje="No hay chunks vacíos.",
            )
        )

    ratio = (stats.n_huerfanos / stats.n_chunks) if stats.n_chunks else 0.0
    threshold = float(config["chunking"]["orphan_ratio_warn"])
    if stats.n_chunks and ratio > threshold:
        findings.append(
            Finding(
                check_id="CHK_ORPHAN",
                bloque=BLOCK_CHUNKING,
                severidad=SEVERITY_WARN,
                archivo=document.relative_path,
                mensaje="La proporción de chunks huérfanos supera el umbral.",
                detalle=f"huerfanos={stats.n_huerfanos}; ratio={ratio:.2f}; umbral={threshold:.2f}",
            )
        )
    else:
        findings.append(
            Finding(
                check_id="CHK_ORPHAN",
                bloque=BLOCK_CHUNKING,
                severidad=SEVERITY_PASS,
                archivo=document.relative_path,
                mensaje="La proporción de chunks huérfanos está dentro del umbral.",
                detalle=f"huerfanos={stats.n_huerfanos}; ratio={ratio:.2f}",
            )
        )

    max_p90 = float(config["chunking"]["max_chunk_tokens_warn"])
    if stats.tokens_p90 > max_p90:
        findings.append(
            Finding(
                check_id="CHK_OVERSIZE",
                bloque=BLOCK_CHUNKING,
                severidad=SEVERITY_WARN,
                archivo=document.relative_path,
                mensaje="El percentil 90 del tamaño de chunks supera el umbral.",
                detalle=f"p90={stats.tokens_p90}; umbral={max_p90}",
            )
        )
    else:
        findings.append(
            Finding(
                check_id="CHK_OVERSIZE",
                bloque=BLOCK_CHUNKING,
                severidad=SEVERITY_PASS,
                archivo=document.relative_path,
                mensaje="El tamaño de chunks está dentro del umbral.",
                detalle=f"p90={stats.tokens_p90}",
            )
        )
    return findings
