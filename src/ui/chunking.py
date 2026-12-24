"""Vista de la simulación de chunking."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import streamlit as st

from src.ui.components import header_with_help, help_button


def render_chunking(report: dict, documents: pd.DataFrame, run_dir: Path) -> None:
    """Muestra métricas globales de chunks, distribución de tamaños y detalle por documento."""
    header_with_help("Simulación de chunking", "help_chunking", block="chunking")
    chunking = report.get("chunking_global") or {}
    cols = st.columns(4)
    cols[0].metric("Chunks", chunking.get("n_chunks", 0))
    cols[1].metric("P90 tokens", chunking.get("tokens_p90", 0))
    cols[2].metric("Huérfanos", chunking.get("n_huerfanos", 0))
    cols[3].metric("Vacíos / truncados", f"{chunking.get('n_vacios', 0)} / {chunking.get('n_truncados', 0)}")
    help_cols = st.columns(4)
    with help_cols[0]:
        help_button("Ver n_chunks", "help_chk_n", term="n_chunks")
    with help_cols[1]:
        help_button("Ver P90", "help_chk_p90", check_id="CHK_OVERSIZE", term="chunk_tokens_p90")
    with help_cols[2]:
        help_button("Ver huérfanos", "help_chk_orphan", check_id="CHK_ORPHAN", term="n_huerfanos")
    with help_cols[3]:
        help_button("Ver truncados", "help_chk_trunc", term="truncados")
    distribution = chunking.get("distribucion_tokens") or []
    if distribution:
        st.caption("Distribución de tamaños de chunk (tokens aproximados)")
        series = pd.Series(distribution, name="tokens")
        bins = min(20, max(1, series.nunique()))
        counts = pd.cut(series, bins=bins).value_counts().sort_index()
        counts.index = [f"{interval.left:.0f}-{interval.right:.0f}" for interval in counts.index]
        st.bar_chart(counts)
    if not documents.empty:
        selected_doc = st.selectbox("Documento", options=documents["ruta"].tolist())
        chunks_path = run_dir / "chunks.csv"
        if chunks_path.exists():
            chunks_df = pd.read_csv(chunks_path)
            st.dataframe(chunks_df[chunks_df["doc_id"] == selected_doc], width="stretch")
