"""Vista de hallazgos de integridad y parsing."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from src.ui.components import findings_table, header_with_help


def render_integrity(findings: pd.DataFrame) -> None:
    """Muestra los hallazgos de integridad, incluido el bloque de descubrimiento."""
    header_with_help("Integridad y parsing", "help_integridad", block="integridad")
    block = findings[findings["bloque"].isin(["integridad", "descubrimiento"])] if not findings.empty else findings
    if block.empty:
        st.info("No hay hallazgos de integridad.")
        return
    findings_table(block, "tabla_integridad")
    fails = block[block["severidad"] == "FAIL"]
    st.write(f"Archivos con FAIL de integridad: {fails['archivo'].nunique() if not fails.empty else 0}")
