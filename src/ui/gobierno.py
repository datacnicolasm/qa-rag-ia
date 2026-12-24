"""Vista de frescura, PII, duplicados y boilerplate."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from src.ui.components import findings_table, header_with_help, help_button


def render_governance(findings: pd.DataFrame, report: dict) -> None:
    """Muestra hallazgos de gobierno y los grupos de duplicados o boilerplate."""
    header_with_help("Frescura, PII, duplicados y contenido", "help_gobierno", block="gobierno")
    block = findings[findings["bloque"] == "gobierno"] if not findings.empty else findings
    if block.empty:
        st.info("No hay hallazgos de gobierno.")
    else:
        findings_table(block, "tabla_gobierno")
    duplicates = report.get("duplicates") or {}
    dup_left, dup_right = st.columns([5, 1])
    with dup_left:
        st.write("Duplicados por hash")
    with dup_right:
        help_button("Ver en Ayuda", "help_dup_hash", check_id="GOV_DUP_HASH")
    st.json(duplicates.get("hash_groups") or [])
    boil_left, boil_right = st.columns([5, 1])
    with boil_left:
        st.write("Boilerplate")
    with boil_right:
        help_button("Ver en Ayuda", "help_boilerplate", check_id="GOV_BOILERPLATE", term="boilerplate")
    st.json(duplicates.get("boilerplate_groups") or [])
