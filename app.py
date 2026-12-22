"""Dashboard local Streamlit para ejecutar y revisar pruebas de calidad RAG."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import streamlit as st

from src.config import ConfigError, load_config
from src.pipeline import PipelineError, run_pipeline
from src.ui_help import (
    FAQ,
    GUIDE_INTRO,
    GUIDE_READING,
    HELP_BLOCKS,
    SEVERITY_HELP,
    STATUS_HELP,
    block_for,
    filter_checks,
    filter_glossary,
    get_check,
    get_glossary_term,
    help_block_for,
    threshold_for,
)


ROOT = Path(__file__).resolve().parent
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


def _list_runs(output_dir: Path) -> list[Path]:
    if not output_dir.exists():
        return []
    runs = [path for path in output_dir.iterdir() if path.is_dir() and path.name.startswith("run_")]
    return sorted(runs, key=lambda item: item.name, reverse=True)


def _load_report(run_dir: Path) -> dict | None:
    report_path = run_dir / "report.json"
    if not report_path.exists():
        return None
    return json.loads(report_path.read_text(encoding="utf-8"))


def _latest_run(output_dir: Path) -> Path | None:
    latest_path = output_dir / "latest.json"
    if latest_path.exists():
        try:
            payload = json.loads(latest_path.read_text(encoding="utf-8"))
            candidate = Path(payload.get("path", ""))
            if candidate.exists():
                return candidate
        except json.JSONDecodeError:
            pass
    runs = _list_runs(output_dir)
    return runs[0] if runs else None


def _status_badge(status: str) -> str:
    color = STATUS_COLORS.get(status, "#444444")
    return f"<span style='color:{color};font-weight:700'>{status}</span>"


def _init_nav_state() -> None:
    st.session_state.setdefault("nav_section", NAV_SECTIONS[0])
    st.session_state.setdefault("help_check_id", None)
    st.session_state.setdefault("help_block", None)
    st.session_state.setdefault("help_term", None)


def open_help(
    check_id: str | None = None,
    block: str | None = None,
    term: str | None = None,
) -> None:
    # Debe usarse como callback on_click: Streamlit no permite cambiar
    # nav_section después de instanciar el radio de navegación.
    st.session_state.nav_section = HELP_SECTION
    st.session_state.help_check_id = check_id
    st.session_state.help_block = help_block_for(block) or block_for(check_id)
    st.session_state.help_term = term


def _help_button(
    label: str,
    key: str,
    check_id: str | None = None,
    block: str | None = None,
    term: str | None = None,
    disabled: bool = False,
) -> None:
    st.button(
        label,
        key=key,
        disabled=disabled,
        on_click=open_help,
        kwargs={"check_id": check_id, "block": block, "term": term},
    )


def _header_with_help(
    title: str,
    key: str,
    check_id: str | None = None,
    block: str | None = None,
    term: str | None = None,
) -> None:
    left, right = st.columns([5, 1])
    with left:
        st.subheader(title)
    with right:
        _help_button("¿Qué significa esto?", key, check_id=check_id, block=block, term=term)


def _selected_row(event, frame: pd.DataFrame) -> pd.Series | None:
    if frame.empty or event is None:
        return None
    rows = list(getattr(getattr(event, "selection", None), "rows", []) or [])
    if not rows:
        return None
    index = int(rows[0])
    if index < 0 or index >= len(frame):
        return None
    return frame.iloc[index]


def _findings_table(frame: pd.DataFrame, key: str) -> None:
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
        _help_button(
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


def _render_check_card(check: dict, config: dict, highlighted: bool = False) -> None:
    title = f"{check['check_id']} — {check['nombre']}"
    if highlighted:
        st.info(f"Definición seleccionada: {title}")
    st.markdown(f"**{title}**")
    st.write(f"**Qué valida:** {check['que_valida']}")
    st.write(f"**Por qué importa para un RAG:** {check['por_que_rag']}")
    st.write(f"**Qué hacer si sale WARN/FAIL:** {check['accion']}")
    st.write(f"**Umbral actual:** {threshold_for(check['check_id'], config)}")


def _render_help(config: dict) -> None:
    st.subheader("Ayuda / Documentación")
    st.caption("Guía para leer el tablero sin abrir el código.")

    query = st.text_input(
        "Buscar en el catálogo",
        placeholder="ID o palabra clave, por ejemplo INT_DENSITY, PII o huérfanos",
        key="help_search",
    )

    selected_check = get_check(st.session_state.get("help_check_id"))
    selected_term = get_glossary_term(st.session_state.get("help_term"))
    if selected_check:
        with st.container(border=True):
            _render_check_card(selected_check, config, highlighted=True)
    elif selected_term:
        with st.container(border=True):
            st.info(f"Indicador seleccionado: {selected_term['nombre']}")
            st.markdown(f"**{selected_term['id']} — {selected_term['nombre']}**")
            st.write(selected_term["definicion"])

    st.markdown("### Guía rápida de lectura")
    st.write(GUIDE_INTRO)
    st.write(GUIDE_READING)
    st.markdown("**Estados**")
    for status, text in STATUS_HELP.items():
        st.markdown(f"- **{status}:** {text}")
    st.markdown("**Severidades**")
    for severity, text in SEVERITY_HELP.items():
        st.markdown(f"- **{severity}:** {text}")

    st.markdown("### Glosario de indicadores y métricas")
    glossary_items = filter_glossary(query)
    if not glossary_items:
        st.caption("Ningún indicador coincide con la búsqueda.")
    for item in glossary_items:
        highlight = selected_term is not None and item["id"] == selected_term["id"]
        label = f"{item['id']} — {item['nombre']}"
        with st.expander(label, expanded=highlight or bool(query)):
            st.write(item["definicion"])

    st.markdown("### Catálogo completo de pruebas")
    matches = filter_checks(query, config)
    focused_block = st.session_state.get("help_block")
    if query and not matches:
        st.caption("Ninguna prueba coincide con la búsqueda.")
    for block in HELP_BLOCKS:
        block_checks = [item for item in matches if item["bloque"] == block["id"]]
        if query and not block_checks:
            continue
        expanded = focused_block == block["id"] or bool(query)
        with st.expander(f"{block['titulo']} ({block['prefijos']})", expanded=expanded):
            if not block_checks:
                st.caption("No hay pruebas en este bloque.")
            for check in block_checks:
                highlighted = selected_check is not None and check["check_id"] == selected_check["check_id"]
                with st.container(border=highlighted):
                    _render_check_card(check, config, highlighted=highlighted)
                st.divider()

    st.markdown("### Preguntas frecuentes / Notas operativas")
    for item in FAQ:
        with st.expander(item["pregunta"]):
            st.write(item["respuesta"])


def _render_execution(example_dir: Path, real_dir: Path, output_dir: Path, config: dict, runs: list[Path]) -> None:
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
    if not runs:
        st.info("No hay evidencias previas. Ejecute una corrida o use ejemplo_archivos/.")


def _render_summary(report: dict, resumen: pd.DataFrame) -> None:
    _header_with_help("Resumen de cumplimiento", "help_resumen")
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
        _help_button("Ver estados en Ayuda", "help_resumen_estados")
    with help_cols[1]:
        _help_button("Ver FAIL en Ayuda", "help_resumen_fail")
    with help_cols[2]:
        _help_button("Ver WARN en Ayuda", "help_resumen_warn")
    with help_cols[3]:
        _help_button("Ver métricas en Ayuda", "help_resumen_metricas", term="densidad_chars_kb")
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
            _help_button("densidad_chars_kb", "help_metric_densidad", term="densidad_chars_kb")
        with metric_help[1]:
            _help_button("dias_sin_modificar", "help_metric_dias", term="dias_sin_modificar")
        with metric_help[2]:
            _help_button("n_chunks", "help_metric_chunks", term="n_chunks")
        with metric_help[3]:
            _help_button("chunk_tokens_p90", "help_metric_p90", term="chunk_tokens_p90")


def _render_copy_tab(run_dir: Path) -> None:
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


def _render_integrity(findings: pd.DataFrame) -> None:
    _header_with_help("Integridad y parsing", "help_integridad", block="integridad")
    block = findings[findings["bloque"].isin(["integridad", "descubrimiento"])] if not findings.empty else findings
    if block.empty:
        st.info("No hay hallazgos de integridad.")
        return
    _findings_table(block, "tabla_integridad")
    fails = block[block["severidad"] == "FAIL"]
    st.write(f"Archivos con FAIL de integridad: {fails['archivo'].nunique() if not fails.empty else 0}")


def _render_governance(findings: pd.DataFrame, report: dict) -> None:
    _header_with_help("Frescura, PII, duplicados y contenido", "help_gobierno", block="gobierno")
    block = findings[findings["bloque"] == "gobierno"] if not findings.empty else findings
    if block.empty:
        st.info("No hay hallazgos de gobierno.")
    else:
        _findings_table(block, "tabla_gobierno")
    duplicates = report.get("duplicates") or {}
    dup_left, dup_right = st.columns([5, 1])
    with dup_left:
        st.write("Duplicados por hash")
    with dup_right:
        _help_button("Ver en Ayuda", "help_dup_hash", check_id="GOV_DUP_HASH")
    st.json(duplicates.get("hash_groups") or [])
    boil_left, boil_right = st.columns([5, 1])
    with boil_left:
        st.write("Boilerplate")
    with boil_right:
        _help_button("Ver en Ayuda", "help_boilerplate", check_id="GOV_BOILERPLATE", term="boilerplate")
    st.json(duplicates.get("boilerplate_groups") or [])


def _render_chunking(report: dict, documents: pd.DataFrame, run_dir: Path) -> None:
    _header_with_help("Simulación de chunking", "help_chunking", block="chunking")
    chunking = report.get("chunking_global") or {}
    cols = st.columns(4)
    cols[0].metric("Chunks", chunking.get("n_chunks", 0))
    cols[1].metric("P90 tokens", chunking.get("tokens_p90", 0))
    cols[2].metric("Huérfanos", chunking.get("n_huerfanos", 0))
    cols[3].metric("Vacíos / truncados", f"{chunking.get('n_vacios', 0)} / {chunking.get('n_truncados', 0)}")
    help_cols = st.columns(4)
    with help_cols[0]:
        _help_button("Ver n_chunks", "help_chk_n", term="n_chunks")
    with help_cols[1]:
        _help_button("Ver P90", "help_chk_p90", check_id="CHK_OVERSIZE", term="chunk_tokens_p90")
    with help_cols[2]:
        _help_button("Ver huérfanos", "help_chk_orphan", check_id="CHK_ORPHAN", term="n_huerfanos")
    with help_cols[3]:
        _help_button("Ver truncados", "help_chk_trunc", term="truncados")
    distribution = chunking.get("distribucion_tokens") or []
    if distribution:
        st.caption("Distribución de tamaños de chunk (tokens aproximados)")
        series = pd.Series(distribution, name="tokens")
        bins = min(20, max(1, series.nunique()))
        counts = pd.cut(series, bins=bins).value_counts().sort_index()
        counts.index = [f"{interval.left:.0f}-{interval.right:.0f}" for interval in counts.index]
        st.bar_chart(counts)
    if not documents.empty:
        selected_doc = st.selectbox("Documento", options=documents["ruta"].tolist())
        chunks_path = run_dir / "chunks.csv"
        if chunks_path.exists():
            chunks_df = pd.read_csv(chunks_path)
            st.dataframe(chunks_df[chunks_df["doc_id"] == selected_doc], width="stretch")


def _render_findings(findings: pd.DataFrame) -> None:
    _header_with_help("Hallazgos", "help_hallazgos")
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
    _findings_table(filtered, "tabla_hallazgos")


def _render_evidence(run_dir: Path) -> None:
    st.subheader("Descarga de evidencias")
    artifacts = [
        "report.json",
        "resumen.csv",
        "hallazgos.csv",
        "chunks.csv",
        "duplicados.csv",
        "reporte.md",
        "config_snapshot.yaml",
    ]
    for name in artifacts:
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


def main() -> None:
    st.set_page_config(page_title="QA RAG", layout="wide")
    _init_nav_state()
    st.title("Calidad de datos para base de conocimiento RAG")
    st.caption("Motor local y determinístico. Sin LLMs, embeddings ni conexión a internet.")

    try:
        config = load_config(ROOT / "config.yaml")
    except ConfigError as exc:
        st.error(f"No se pudo cargar config.yaml: {exc}")
        return

    output_dir = ROOT / config["paths"]["output_dir"]
    example_dir = ROOT / config["paths"]["example_dir"]
    real_dir = ROOT / config["paths"]["input_dir"]

    runs = _list_runs(output_dir)
    latest = _latest_run(output_dir)
    default_run = latest.name if latest else (runs[0].name if runs else None)

    st.sidebar.markdown("### Navegación")
    st.sidebar.radio("Sección", NAV_SECTIONS, key="nav_section")
    section = st.session_state.nav_section

    col_a, col_b = st.columns([2, 1])
    with col_a:
        selected_name = st.selectbox(
            "Corrida",
            options=[path.name for path in runs],
            index=0 if runs and default_run in [path.name for path in runs] else None,
            placeholder="No hay corridas todavía",
        )
    with col_b:
        if latest and (latest / "report.json").exists():
            latest_report = _load_report(latest)
            if latest_report:
                st.markdown(
                    "Última corrida: " + _status_badge(str(latest_report["summary"]["estado_global"])),
                    unsafe_allow_html=True,
                )

    report = None
    run_dir = None
    if selected_name:
        run_dir = output_dir / selected_name
        report = _load_report(run_dir)

    if section == HELP_SECTION:
        _render_help(config)
        return

    if section == "Ejecución":
        _render_execution(example_dir, real_dir, output_dir, config, runs)
        return

    if report is None or run_dir is None:
        st.info("Seleccione o ejecute una corrida para ver resultados.")
        return

    findings = pd.DataFrame(report.get("findings") or [])
    documents = pd.DataFrame(report.get("documents") or [])
    resumen_path = run_dir / "resumen.csv"
    resumen = pd.read_csv(resumen_path) if resumen_path.exists() else pd.DataFrame()

    if section == "Resumen":
        _render_summary(report, resumen)
    elif section == "Resumen para copiar/pegar":
        _render_copy_tab(run_dir)
    elif section == "Integridad":
        _render_integrity(findings)
    elif section == "Gobierno":
        _render_governance(findings, report)
    elif section == "Chunking":
        _render_chunking(report, documents, run_dir)
    elif section == "Hallazgos":
        _render_findings(findings)
    elif section == "Evidencias":
        _render_evidence(run_dir)


if __name__ == "__main__":
    main()
