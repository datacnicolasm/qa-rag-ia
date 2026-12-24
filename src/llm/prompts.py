"""Prompts en español para el resumen ejecutivo de una corrida de QA."""

from __future__ import annotations

import json
from typing import Any


SYSTEM_PROMPT = (
    "Eres un analista de calidad de bases de conocimiento para RAG. "
    "Redacta un resumen ejecutivo claro, breve y accionable en español. "
    "Usa solo los datos del reporte JSON. No inventes archivos, conteos ni hallazgos. "
    "No menciones datos personales en claro. "
    "Estructura la respuesta en Markdown con: estado general, conteos por severidad, "
    "principales hallazgos agrupados y 3 a 5 pasos priorizados de corrección."
)


def build_user_prompt(payload: dict[str, Any]) -> str:
    """Arma el mensaje de usuario con el payload compacto de la corrida.

    Recibe el diccionario ya filtrado. Devuelve el texto que se envía al modelo.
    """
    serialized = json.dumps(payload, ensure_ascii=False, indent=2)
    return (
        "Genera el resumen ejecutivo de esta corrida de calidad RAG. "
        "Si un dato no aparece en el JSON, omítelo.\n\n"
        f"{serialized}"
    )
