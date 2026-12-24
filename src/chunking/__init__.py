"""Simulación de chunking y métricas asociadas."""

from __future__ import annotations

from src.chunking.metrics import compute_chunk_stats, validate_chunking
from src.chunking.splitter import chunk_document, resolve_token_estimator

__all__ = [
    "chunk_document",
    "compute_chunk_stats",
    "resolve_token_estimator",
    "validate_chunking",
]
