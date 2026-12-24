"""Vista de ejecución de pruebas desde el dashboard."""

from __future__ import annotations

import os
from pathlib import Path

import streamlit as st

from src.config import is_databricks_env
from src.pipeline import PipelineError, run_pipeline
from src.ui.components import list_runs


def _check_input_access(path: Path) -> tuple[bool, str]:
    """Valida que la carpeta de entrada exista y se pueda leer."""
    try:
        if not path.exists():
            return False, f"La carpeta de entrada no existe: {path}"
        if not path.is_dir():
            return False, f"La ruta de entrada no es una carpeta: {path}"
        if not os.access(path, os.R_OK | os.X_OK):
            return False, f"No hay permiso de lectura sobre la carpeta de entrada: {path}"
        next(path.iterdir(), None)
        return True, "Lectura disponible."
    except PermissionError:
        return False, (
            "No hay permiso de lectura sobre la carpeta de entrada. "
            "Revise los permisos del Service Principal sobre el Volume."
        )
    except OSError as exc:
        return False, f"No se pudo acceder a la carpeta de entrada: {exc}"


def _check_output_access(path: Path) -> tuple[bool, str]:
    """Valida que la carpeta de salida exista o se pueda crear, y que se pueda escribir."""
    try:
        if path.exists():
            if not path.is_dir():
                return False, f"La ruta de salida no es una carpeta: {path}"
            if not os.access(path, os.W_OK | os.X_OK):
                return False, f"No hay permiso de escritura sobre la carpeta de salida: {path}"
            return True, "Escritura disponible."
        parent = path.parent
        if parent.exists() and os.access(parent, os.W_OK | os.X_OK):
            return True, "La carpeta de salida aún no existe; se podrá crear al ejecutar."
        return False, f"No se puede escribir en la carpeta de salida: {path}"
    except PermissionError:
        return False, (
            "No hay permiso de escritura sobre la carpeta de salida. "
            "Revise los permisos del Service Principal sobre el Volume."
        )
    except OSError as exc:
        return False, f"No se pudo acceder a la carpeta de salida: {exc}"


def _run_engine(input_dir: Path, output_dir: Path, config: dict) -> None:
    """Ejecuta el motor y muestra el resultado o el error controlado."""
    with st.spinner("Ejecutando motor de calidad..."):
        try:
            report, run_dir = run_pipeline(input_dir, output_dir, config)
            st.success(
                f"Corrida {report.run_id} finalizada con estado {report.summary['estado_global']}."
            )
            st.write(f"Evidencias: `{run_dir}`")
            st.rerun()
        except (PipelineError, FileNotFoundError, PermissionError, OSError) as exc:
            st.error(str(exc))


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
    if not config.get("_input_dir_from_env"):
        missing.append("INPUT_DIR")
    if not config.get("_output_dir_from_env"):
        missing.append("OUTPUT_DIR")
    if missing:
        st.error(
            "Faltan variables de entorno en Databricks Apps: "
            + ", ".join(missing)
            + ". Declárelas en app.yaml con las rutas de los Volumes."
        )
        st.button("Ejecutar pruebas", type="primary", disabled=True)
        return

    st.write(f"Volume de entrada (`INPUT_DIR`): `{real_dir}`")
    st.write(f"Volume de salida (`OUTPUT_DIR`): `{output_dir}`")

    input_ok, input_message = _check_input_access(real_dir)
    output_ok, output_message = _check_output_access(output_dir)
    if input_ok:
        st.success(f"Entrada: {input_message}")
    else:
        st.error(input_message)
    if output_ok:
        st.success(f"Salida: {output_message}")
    else:
        st.error(output_message)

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
