"""Vista filtrable de todos los hallazgos de una corrida."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from src.ui.components import findings_table, header_with_help


def render_findings(findings: pd.DataFrame) -> None:
    """Muestra hallazgos con filtros de bloque, severidad y archivo."""
    header_with_help("Hallazgos", "help_hallazgos")
    if findings.empty:
        st.info("No hay hallazgos.")
        return
    bloques = st.multiselect("Bloque", sorted(findings["bloque"].unique()), default=sorted(findings["bloque"].unique()))
    severidades = st.multiselect(
        "Severidad",
        sorted(findings["severidad"].unique()),
        default=sorted(findings["severidad"].unique()),
    )
    archivos = st.multiselect("Archivo", sorted(findings["archivo"].unique()))
    filtered = findings[findings["bloque"].isin(bloques) & findings["severidad"].isin(severidades)]
    if archivos:
        filtered = filtered[filtered["archivo"].isin(archivos)]
    findings_table(filtered, "tabla_hallazgos")
