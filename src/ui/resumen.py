"""Vistas de resumen de cumplimiento y de reporte para copiar o pegar."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import streamlit as st

from src.llm.client import resolve_model_name
from src.llm.service import MISSING_MODEL_MESSAGE, SUMMARY_FILENAME, generate_executive_summary
from src.storage.runtime import RuntimePathError, publish_run
from src.ui.components import header_with_help, help_button


def render_summary(report: dict, resumen: pd.DataFrame, config: dict, run_dir: Path) -> None:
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

    _render_executive_summary(report, config, run_dir)


def _render_executive_summary(report: dict, config: dict, run_dir: Path) -> None:
    """Muestra el resumen IA bajo demanda y reutiliza `llm_summary.md` si ya existe."""
    st.subheader("Resumen ejecutivo (IA)")
    cache_path = run_dir / SUMMARY_FILENAME
    cached = cache_path.read_text(encoding="utf-8").strip() if cache_path.is_file() else ""
    model_ready = bool(resolve_model_name(config))

    if not model_ready:
        st.info(MISSING_MODEL_MESSAGE)

    if cached:
        st.markdown(cached)
        regenerate = st.button("Regenerar", disabled=not model_ready, key="regen_llm_summary")
        if regenerate:
            _generate_and_store(report, config, run_dir, force_refresh=True)
        return

    generate = st.button(
        "Generar resumen ejecutivo con IA",
        type="primary",
        disabled=not model_ready,
        key="generate_llm_summary",
    )
    if generate:
        _generate_and_store(report, config, run_dir, force_refresh=False)


def _generate_and_store(report: dict, config: dict, run_dir: Path, force_refresh: bool) -> None:
    """Llama al servicio LLM, muestra el resultado y persiste la caché si hubo éxito."""
    with st.spinner("Generando resumen ejecutivo..."):
        summary = generate_executive_summary(
            report,
            config,
            run_dir=run_dir,
            force_refresh=force_refresh,
        )
    cache_path = run_dir / SUMMARY_FILENAME
    if cache_path.is_file() and summary.strip() == cache_path.read_text(encoding="utf-8").strip():
        if config.get("_uses_files_api"):
            try:
                publish_run(run_dir, run_dir.parent, config["_volume_output_dir"])
            except RuntimePathError as exc:
                st.warning(str(exc))
        st.markdown(summary)
        st.rerun()
        return
    st.error(summary)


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
