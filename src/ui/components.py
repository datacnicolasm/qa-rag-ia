"""Componentes compartidos del dashboard: navegación, corridas y saltos a Ayuda."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path

import pandas as pd
import streamlit as st

from src.ui_help import block_for, help_block_for


STATUS_COLORS = {"Aprobado": "#1f7a4d", "Alerta": "#b58100", "Rechazado": "#b42318"}
NAV_SECTIONS = [
    "Ejecución",
    "Resumen",
    "Resumen para copiar/pegar",
    "Integridad",
    "Gobierno",
    "Chunking",
    "Hallazgos",
    "Evidencias",
    "Ayuda / Documentación",
]
HELP_SECTION = "Ayuda / Documentación"


def list_runs(output_dir: Path) -> list[Path]:
    """Lista las carpetas de corrida, de la más reciente a la más antigua.

    Recibe la carpeta de evidencias y devuelve las rutas `run_*`.
    """
    try:
        if not output_dir.exists():
            return []
        runs = [path for path in output_dir.iterdir() if path.is_dir() and path.name.startswith("run_")]
    except OSError:
        return []
    return sorted(runs, key=lambda item: item.name, reverse=True)


def load_report(run_dir: Path) -> dict | None:
    """Carga `report.json` de una corrida.

    Recibe la carpeta de la corrida. Devuelve el diccionario del reporte o `None` si no existe.
    """
    report_path = run_dir / "report.json"
    if not report_path.exists():
        return None
    return json.loads(report_path.read_text(encoding="utf-8"))


def latest_run(output_dir: Path) -> Path | None:
    """Obtiene la última corrida disponible.

    Recibe la carpeta de evidencias. Usa `latest.json` si apunta a una carpeta existente;
    si no, devuelve la corrida más reciente o `None`.
    """
    latest_path = output_dir / "latest.json"
    if latest_path.exists():
        try:
            payload = json.loads(latest_path.read_text(encoding="utf-8"))
            run_id = str(payload.get("run_id") or "").strip()
            if run_id:
                local_candidate = output_dir / f"run_{run_id}"
                if local_candidate.exists():
                    return local_candidate
            candidate = Path(payload.get("path", ""))
            if candidate.exists():
                return candidate
        except json.JSONDecodeError:
            pass
    runs = list_runs(output_dir)
    return runs[0] if runs else None


def status_badge(status: str) -> str:
    """Devuelve HTML con el estado coloreado para mostrarlo en el dashboard."""
    color = STATUS_COLORS.get(status, "#444444")
    return f"<span style='color:{color};font-weight:700'>{status}</span>"


def init_nav_state() -> None:
    """Inicializa en `st.session_state` la sección activa y el foco de Ayuda."""
    st.session_state.setdefault("nav_section", NAV_SECTIONS[0])
    st.session_state.setdefault("help_check_id", None)
    st.session_state.setdefault("help_block", None)
    st.session_state.setdefault("help_term", None)


def open_help(
    check_id: str | None = None,
    block: str | None = None,
    term: str | None = None,
) -> None:
    """Cambia a Ayuda y deja seleccionado un check, bloque o indicador.

    Debe usarse como callback `on_click`: Streamlit no permite cambiar
    `nav_section` después de instanciar el radio de navegación.
    """
    st.session_state.nav_section = HELP_SECTION
    st.session_state.help_check_id = check_id
    st.session_state.help_block = help_block_for(block) or block_for(check_id)
    st.session_state.help_term = term


def help_button(
    label: str,
    key: str,
    check_id: str | None = None,
    block: str | None = None,
    term: str | None = None,
    disabled: bool = False,
) -> None:
    """Dibuja un botón que abre Ayuda con el foco indicado."""
    st.button(
        label,
        key=key,
        disabled=disabled,
        on_click=open_help,
        kwargs={"check_id": check_id, "block": block, "term": term},
    )


def header_with_help(
    title: str,
    key: str,
    check_id: str | None = None,
    block: str | None = None,
    term: str | None = None,
) -> None:
    """Muestra un subtítulo y el botón compacto para abrir Ayuda."""
    left, right = st.columns([5, 1])
    with left:
        st.subheader(title)
    with right:
        help_button("¿Qué significa esto?", key, check_id=check_id, block=block, term=term)


def _selected_row(event, frame: pd.DataFrame) -> pd.Series | None:
    """Devuelve la fila seleccionada de un dataframe de Streamlit, si hay una."""
    if frame.empty or event is None:
        return None
    rows = list(getattr(getattr(event, "selection", None), "rows", []) or [])
    if not rows:
        return None
    index = int(rows[0])
    if index < 0 or index >= len(frame):
        return None
    return frame.iloc[index]


def findings_table(frame: pd.DataFrame, key: str) -> None:
    """Muestra hallazgos y permite abrir en Ayuda el `check_id` de la fila elegida."""
    view = frame.reset_index(drop=True)
    event = st.dataframe(
        view,
        width="stretch",
        hide_index=True,
        on_select="rerun",
        selection_mode="single-row",
        key=key,
    )
    selected = _selected_row(event, view)
    check_id = str(selected.get("check_id") or "") or None if selected is not None else None
    block = str(selected.get("bloque") or "") or None if selected is not None else None
    action_col, hint_col = st.columns([1, 3])
    with action_col:
        help_button(
            "Ver en Ayuda",
            f"{key}_help",
            check_id=check_id,
            block=block,
            disabled=selected is None,
        )
    with hint_col:
        if selected is None:
            st.caption("Seleccione una fila para abrir la definición de su check_id.")
        else:
            st.caption(f"Fila seleccionada: `{selected.get('check_id', '')}`")


def render_run_selector(
    output_dir: Path,
    ensure_run: Callable[[str], None] | None = None,
) -> tuple[dict | None, Path | None]:
    """Dibuja el selector de corrida y el estado de la última ejecución.

    Recibe la carpeta de evidencias. Devuelve el reporte y la carpeta seleccionados,
    o `(None, None)` si todavía no hay corridas.
    `ensure_run` descarga una corrida remota solo cuando hace falta mostrarla.
    """
    runs = list_runs(output_dir)
    latest = latest_run(output_dir)
    default_run = latest.name if latest else (runs[0].name if runs else None)
    run_names = [path.name for path in runs]
    if default_run and st.session_state.get("selected_run") not in run_names:
        st.session_state["selected_run"] = default_run

    col_a, col_b = st.columns([2, 1])
    with col_a:
        selected_name = st.selectbox(
            "Corrida",
            options=run_names,
            key="selected_run",
            placeholder="No hay corridas todavía",
        )
    with col_b:
        if latest:
            if ensure_run:
                ensure_run(latest.name)
            if (latest / "report.json").exists():
                latest_report = load_report(latest)
                if latest_report:
                    st.markdown(
                        "Última corrida: " + status_badge(str(latest_report["summary"]["estado_global"])),
                        unsafe_allow_html=True,
                    )

    if not selected_name:
        return None, None
    if ensure_run:
        ensure_run(selected_name)
    run_dir = output_dir / selected_name
    return load_report(run_dir), run_dir
