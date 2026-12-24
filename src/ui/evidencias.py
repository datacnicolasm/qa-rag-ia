"""Vista de descarga de evidencias de una corrida."""

from __future__ import annotations

from pathlib import Path

import streamlit as st


ARTIFACTS = [
    "report.json",
    "resumen.csv",
    "hallazgos.csv",
    "chunks.csv",
    "duplicados.csv",
    "reporte.md",
    "llm_summary.md",
    "config_snapshot.yaml",
]


def render_evidence(run_dir: Path) -> None:
    """Ofrece botones de descarga para los archivos de evidencia existentes."""
    st.subheader("Descarga de evidencias")
    for name in ARTIFACTS:
        path = run_dir / name
        if not path.exists():
            continue
        st.download_button(
            label=f"Descargar {name}",
            data=path.read_bytes(),
            file_name=f"{run_dir.name}_{name}",
            mime="application/octet-stream",
            key=f"download_{name}",
        )
