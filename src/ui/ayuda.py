"""Vista Streamlit de Ayuda / Documentación."""

from __future__ import annotations

import streamlit as st

from src.ui_help import (
    FAQ,
    GUIDE_INTRO,
    GUIDE_READING,
    HELP_BLOCKS,
    SEVERITY_HELP,
    STATUS_HELP,
    filter_checks,
    filter_glossary,
    get_check,
    get_glossary_term,
    threshold_for,
)


def _render_check_card(check: dict, config: dict, highlighted: bool = False) -> None:
    """Dibuja la ficha de una prueba, con umbral leído de la configuración."""
    title = f"{check['check_id']} — {check['nombre']}"
    if highlighted:
        st.info(f"Definición seleccionada: {title}")
    st.markdown(f"**{title}**")
    st.write(f"**Qué valida:** {check['que_valida']}")
    st.write(f"**Por qué importa para un RAG:** {check['por_que_rag']}")
    st.write(f"**Qué hacer si sale WARN/FAIL:** {check['accion']}")
    st.write(f"**Umbral actual:** {threshold_for(check['check_id'], config)}")


def render_help(config: dict) -> None:
    """Muestra la guía, el glosario, el catálogo y las preguntas frecuentes.

    Recibe la configuración para resolver umbrales. Usa `st.session_state` para
    resaltar el check o indicador pedido desde otra vista.
    """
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
