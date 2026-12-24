"""Vista de ejecución de pruebas desde el dashboard."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import streamlit as st

from src.config import is_databricks_env
from src.pipeline import PipelineError, run_pipeline
from src.storage.runtime import RuntimePathError, publish_run, sync_input_cache
from src.storage_diagnostics import (
    check_input_access,
    check_output_access,
    environment_snapshot,
    format_path_status,
    inspect_path_chain,
    log_storage_diagnostics,
    path_detail,
)
from src.ui.components import list_runs


def _volume_paths(real_dir: Path, output_dir: Path, config: dict) -> tuple[Path, Path]:
    """Devuelve las rutas originales del Volume cuando el motor usa caché local."""
    volume_input = Path(config.get("_volume_input_dir") or real_dir)
    volume_output = Path(config.get("_volume_output_dir") or output_dir)
    return volume_input, volume_output


def _run_engine(input_dir: Path, output_dir: Path, config: dict) -> None:
    """Ejecuta el motor y muestra el resultado o el error controlado."""
    with st.spinner("Ejecutando motor de calidad..."):
        try:
            working_input = input_dir
            working_output = output_dir
            if config.get("_uses_files_api"):
                working_input = sync_input_cache(config, Path.cwd())
                working_output = output_dir
            report, run_dir = run_pipeline(working_input, working_output, config)
            evidence_label = str(run_dir)
            if config.get("_uses_files_api"):
                volume_output = Path(config["_volume_output_dir"])
                publish_run(run_dir, working_output, volume_output)
                evidence_label = f"{volume_output}/{run_dir.name}"
            st.success(
                f"Corrida {report.run_id} finalizada con estado {report.summary['estado_global']}."
            )
            st.write(f"Evidencias: `{evidence_label}`")
            st.session_state["pending_selected_run"] = run_dir.name
            st.rerun()
        except (PipelineError, RuntimePathError, FileNotFoundError, PermissionError, OSError) as exc:
            st.error(str(exc))


def _render_storage_diagnostics(input_dir: Path, output_dir: Path) -> None:
    """Muestra el entorno y la cadena de carpetas para diagnosticar Volumes."""
    with st.expander("Diagnóstico de rutas", expanded=False):
        if not st.checkbox("Cargar diagnóstico de rutas", value=False, key="load_storage_diagnostics"):
            st.caption("El diagnóstico consulta el Volume. Ábralo solo si necesita revisar rutas o permisos.")
            return
        log_storage_diagnostics(input_dir, output_dir)
        st.caption(
            "Databricks Apps no monta `/Volumes` en el contenedor. Si el Volume está "
            "agregado como recurso, la app lo lee y escribe con la Files API. "
            "`INPUT_DIR` y `OUTPUT_DIR` se calculan desde `VOLUME_PATH` cuando no vienen definidas."
        )
        st.write("Variables de entorno")
        st.dataframe(pd.DataFrame([environment_snapshot()]), width="stretch", hide_index=True)
        rows = []
        for label, path in (("entrada", input_dir), ("salida", output_dir)):
            for info in inspect_path_chain(path):
                rows.append(
                    {
                        "uso": label,
                        "ruta": info["path"],
                        "existe": "Sí" if info["exists"] else "No",
                        "carpeta": "Sí" if info["is_dir"] else "No",
                        "lectura": "Sí" if info["readable"] else "No",
                        "escritura": "Sí" if info["writable"] else "No",
                        "listado": "Sí" if info["listable"] else "No",
                        "detalle": path_detail(info),
                    }
                )
        st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)
        st.caption("Las mismas líneas quedan en los logs de la aplicación.")
        for label, path in (("entrada", input_dir), ("salida", output_dir)):
            st.text(f"{label}: {format_path_status(inspect_path_chain(path)[-1])}")


def _render_local_execution(
    example_dir: Path,
    real_dir: Path,
    output_dir: Path,
    config: dict,
) -> None:
    """Muestra el selector local de carpetas y el botón de ejecución."""
    real_label = real_dir.name or str(real_dir)
    source = st.radio(
        "Carpeta de entrada",
        options=["ejemplo_archivos", real_label],
        horizontal=True,
    )
    input_dir = example_dir if source == "ejemplo_archivos" else real_dir
    st.write(f"Entrada: `{input_dir}`")
    st.write(f"Salida: `{output_dir}`")
    if st.button("Ejecutar pruebas", type="primary"):
        _run_engine(input_dir, output_dir, config)
    if not list_runs(output_dir):
        st.info("No hay evidencias previas. Ejecute una corrida o use ejemplo_archivos/.")


def _render_databricks_execution(real_dir: Path, output_dir: Path, config: dict) -> None:
    """Muestra las rutas de Volume, su accesibilidad y el botón de ejecución."""
    missing = []
    if not config.get("_volume_path") and not config.get("_input_dir_from_env"):
        missing.append("VOLUME_PATH")
    if not config.get("_volume_path") and not config.get("_output_dir_from_env"):
        missing.append("VOLUME_PATH")
    missing = list(dict.fromkeys(missing))
    if missing:
        st.error(
            "Falta VOLUME_PATH. En app.yaml debe existir `valueFrom: volume`, "
            "y en la app el recurso UC volume con resource key `volume`."
        )
        _render_storage_diagnostics(real_dir, output_dir)
        st.button("Ejecutar pruebas", type="primary", disabled=True)
        return

    volume_input, volume_output = _volume_paths(real_dir, output_dir, config)
    st.write(f"Volume de entrada (`INPUT_DIR`): `{volume_input}`")
    st.write(f"Volume de salida (`OUTPUT_DIR`): `{volume_output}`")
    if config.get("_uses_files_api"):
        st.caption(
            "La app no ve `/Volumes` como disco local. Descarga los documentos a una "
            "caché temporal, ejecuta el motor y vuelve a subir las evidencias al Volume."
        )
        if st.button("Actualizar desde Volume"):
            st.session_state["force_volume_sync"] = True
            st.session_state["volume_cache_ready"] = False
            st.rerun()

    # Tras sincronizar, la caché local basta para validar lectura y escritura.
    input_ok, input_message = check_input_access(real_dir if config.get("_uses_files_api") else volume_input)
    output_ok, output_message = check_output_access(output_dir if config.get("_uses_files_api") else volume_output)
    if input_ok:
        st.success(f"Entrada: {input_message}")
    else:
        st.error(input_message)
    if output_ok:
        st.success(f"Salida: {output_message}")
    else:
        st.error(output_message)

    _render_storage_diagnostics(volume_input, volume_output)

    can_run = input_ok and output_ok
    if st.button("Ejecutar pruebas", type="primary", disabled=not can_run):
        _run_engine(real_dir, output_dir, config)
    if can_run and not list_runs(output_dir):
        st.info("No hay evidencias previas. Ejecute una corrida para generar reportes.")


def render_execution(example_dir: Path, real_dir: Path, output_dir: Path, config: dict) -> None:
    """Muestra el formulario para elegir carpeta y ejecutar el motor.

    Recibe las rutas de ejemplo y de documentos reales, la carpeta de evidencias y la config.
    En Databricks oculta el selector local y usa las rutas de los Volumes.
    """
    st.subheader("Ejecutar pruebas")
    if is_databricks_env(config):
        _render_databricks_execution(real_dir, output_dir, config)
        return
    _render_local_execution(example_dir, real_dir, output_dir, config)
