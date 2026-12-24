"""Dashboard local Streamlit para ejecutar y revisar pruebas de calidad RAG."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import streamlit as st

from src.config import ConfigError, load_config, resolve_app_path
from src.storage.runtime import RuntimePathError, prepare_runtime_paths
from src.ui.ayuda import render_help
from src.ui.chunking import render_chunking
from src.ui.components import HELP_SECTION, NAV_SECTIONS, init_nav_state, render_run_selector
from src.ui.ejecucion import render_execution
from src.ui.evidencias import render_evidence
from src.ui.gobierno import render_governance
from src.ui.hallazgos import render_findings
from src.ui.integridad import render_integrity
from src.ui.resumen import render_copy_report, render_summary


ROOT = Path(__file__).resolve().parent


def main() -> None:
    """Orquesta la página, la navegación y el despacho a cada vista."""
    st.set_page_config(page_title="QA RAG", layout="wide")
    init_nav_state()
    st.title("Calidad de datos para base de conocimiento RAG")
    st.caption("Motor local y determinístico. Sin LLMs, embeddings ni conexión a internet.")

    try:
        config = load_config(ROOT / "config.yaml")
    except ConfigError as exc:
        st.error(f"No se pudo cargar config.yaml: {exc}")
        return

    example_dir = resolve_app_path(config["paths"]["example_dir"], ROOT)
    try:
        runtime = prepare_runtime_paths(config, ROOT)
    except RuntimePathError as exc:
        st.error(f"No se pudieron preparar las carpetas de la aplicación: {exc}")
        return

    output_dir = runtime.output_dir
    real_dir = runtime.input_dir
    config["_uses_files_api"] = runtime.uses_files_api
    config["_volume_input_dir"] = str(runtime.volume_input_dir)
    config["_volume_output_dir"] = str(runtime.volume_output_dir)

    st.sidebar.markdown("### Navegación")
    st.sidebar.radio("Sección", NAV_SECTIONS, key="nav_section")
    section = st.session_state.nav_section

    report, run_dir = render_run_selector(output_dir)

    if section == HELP_SECTION:
        render_help(config)
        return
    if section == "Ejecución":
        render_execution(example_dir, real_dir, output_dir, config)
        return
    if report is None or run_dir is None:
        st.info("Seleccione o ejecute una corrida para ver resultados.")
        return

    findings = pd.DataFrame(report.get("findings") or [])
    documents = pd.DataFrame(report.get("documents") or [])
    resumen_path = run_dir / "resumen.csv"
    resumen = pd.read_csv(resumen_path) if resumen_path.exists() else pd.DataFrame()

    if section == "Resumen":
        render_summary(report, resumen)
    elif section == "Resumen para copiar/pegar":
        render_copy_report(run_dir)
    elif section == "Integridad":
        render_integrity(findings)
    elif section == "Gobierno":
        render_governance(findings, report)
    elif section == "Chunking":
        render_chunking(report, documents, run_dir)
    elif section == "Hallazgos":
        render_findings(findings)
    elif section == "Evidencias":
        render_evidence(run_dir)


if __name__ == "__main__":
    main()
