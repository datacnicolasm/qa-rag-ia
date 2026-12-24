"""Vistas de resumen de cumplimiento y de reporte para copiar o pegar."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import streamlit as st

from src.ui.components import header_with_help, help_button


def render_summary(report: dict, resumen: pd.DataFrame) -> None:
    """Muestra métricas globales, tabla por archivo y distribución de estados."""
    header_with_help("Resumen de cumplimiento", "help_resumen")
    summary = report["summary"]
    metric_cols = st.columns(4)
    metric_cols[0].metric("Estado global", summary.get("estado_global"))
    metric_cols[1].metric("Aprobado", summary.get("aprobado"))
    metric_cols[2].metric("Alerta", summary.get("alerta"))
    metric_cols[3].metric("Rechazado", summary.get("rechazado"))
    extra = st.columns(4)
    extra[0].metric("Archivos", report.get("n_files_supported"))
    extra[1].metric("FAIL", summary.get("FAIL"))
    extra[2].metric("WARN", summary.get("WARN"))
    extra[3].metric("PASS", summary.get("PASS"))
    help_cols = st.columns(4)
    with help_cols[0]:
        help_button("Ver estados en Ayuda", "help_resumen_estados")
    with help_cols[1]:
        help_button("Ver FAIL en Ayuda", "help_resumen_fail")
    with help_cols[2]:
        help_button("Ver WARN en Ayuda", "help_resumen_warn")
    with help_cols[3]:
        help_button("Ver métricas en Ayuda", "help_resumen_metricas", term="densidad_chars_kb")
    if not resumen.empty:
        estados = st.multiselect(
            "Filtrar por estado",
            options=sorted(resumen["estado"].dropna().unique()),
            default=sorted(resumen["estado"].dropna().unique()),
        )
        st.dataframe(resumen[resumen["estado"].isin(estados)], width="stretch")
        st.caption("Distribución de estados por archivo")
        st.bar_chart(resumen["estado"].value_counts())
        metric_help = st.columns(4)
        with metric_help[0]:
            help_button("densidad_chars_kb", "help_metric_densidad", term="densidad_chars_kb")
        with metric_help[1]:
            help_button("dias_sin_modificar", "help_metric_dias", term="dias_sin_modificar")
        with metric_help[2]:
            help_button("n_chunks", "help_metric_chunks", term="n_chunks")
        with metric_help[3]:
            help_button("chunk_tokens_p90", "help_metric_p90", term="chunk_tokens_p90")


def render_copy_report(run_dir: Path) -> None:
    """Muestra `reporte.md` renderizado y en texto plano para copiar o descargar."""
    st.subheader("Resumen para copiar/pegar")
    report_md_path = run_dir / "reporte.md"
    if not report_md_path.exists():
        st.warning("Esta corrida no tiene reporte.md.")
        return
    report_md = report_md_path.read_text(encoding="utf-8")
    st.caption("Vista renderizada del reporte. Debajo está el Markdown listo para copiar.")
    st.markdown(report_md)
    st.code(report_md, language="markdown")
    st.download_button(
        label="Descargar reporte.md",
        data=report_md.encode("utf-8"),
        file_name=f"{run_dir.name}_reporte.md",
        mime="text/markdown",
        key="download_reporte_md_copy_tab",
    )
