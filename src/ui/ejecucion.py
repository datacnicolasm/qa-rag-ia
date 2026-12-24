"""Vista de ejecución de pruebas desde el dashboard."""

from __future__ import annotations

from pathlib import Path

import streamlit as st

from src.pipeline import PipelineError, run_pipeline
from src.ui.components import list_runs


def render_execution(example_dir: Path, real_dir: Path, output_dir: Path, config: dict) -> None:
    """Muestra el formulario para elegir carpeta y ejecutar el motor.

    Recibe las rutas de ejemplo y de documentos reales, la carpeta de evidencias y la config.
    """
    st.subheader("Ejecutar pruebas")
    source = st.radio(
        "Carpeta de entrada",
        options=["ejemplo_archivos", "archivos"],
        horizontal=True,
    )
    input_dir = example_dir if source == "ejemplo_archivos" else real_dir
    st.write(f"Ruta: `{input_dir}`")
    if st.button("Ejecutar pruebas", type="primary"):
        with st.spinner("Ejecutando motor de calidad..."):
            try:
                report, run_dir = run_pipeline(input_dir, output_dir, config)
                st.success(
                    f"Corrida {report.run_id} finalizada con estado {report.summary['estado_global']}."
                )
                st.write(f"Evidencias: `{run_dir}`")
                st.rerun()
            except (PipelineError, FileNotFoundError) as exc:
                st.error(str(exc))
    if not list_runs(output_dir):
        st.info("No hay evidencias previas. Ejecute una corrida o use ejemplo_archivos/.")
