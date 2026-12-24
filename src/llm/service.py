"""Orquesta el resumen ejecutivo: payload compacto, caché y fallback."""

from __future__ import annotations

import logging
from collections import defaultdict
from pathlib import Path
from typing import Any

from src.llm.client import LlmError, query_chat, resolve_model_name
from src.llm.prompts import SYSTEM_PROMPT, build_user_prompt


LOGGER = logging.getLogger("qa_rag.llm")
SUMMARY_FILENAME = "llm_summary.md"
MAX_GROUPS = 8
MAX_EXAMPLES_PER_GROUP = 3
MAX_DETAIL_CHARS = 160
MISSING_MODEL_MESSAGE = (
    "No hay un modelo LLM configurado (`LLM_MODEL`). "
    "En Databricks Apps debe inyectarse desde el recurso `model`. "
    "El resto de la aplicación sigue disponible."
)


def generate_executive_summary(
    report_data: dict[str, Any],
    config: dict[str, Any],
    run_dir: str | Path | None = None,
    force_refresh: bool = False,
) -> str:
    """Genera o reutiliza el resumen ejecutivo de una corrida.

    Recibe el `report.json` ya cargado, la configuración y la carpeta opcional
    de la corrida. Devuelve el Markdown del resumen o un mensaje de error
    controlado en español. No lanza excepciones hacia la interfaz.
    """
    cache_path = Path(run_dir) / SUMMARY_FILENAME if run_dir else None
    if cache_path and cache_path.is_file() and not force_refresh:
        try:
            cached = cache_path.read_text(encoding="utf-8").strip()
        except OSError as exc:
            LOGGER.warning("No se pudo leer la caché del resumen: %s", exc)
        else:
            if cached:
                return cached

    model = resolve_model_name(config)
    if not model:
        return MISSING_MODEL_MESSAGE

    payload = build_compact_payload(report_data)
    try:
        summary = query_chat(model, SYSTEM_PROMPT, build_user_prompt(payload))
    except LlmError as exc:
        return str(exc)
    except Exception as exc:  # noqa: BLE001
        LOGGER.warning("Error inesperado al generar el resumen: %s", exc)
        return f"No se pudo generar el resumen ejecutivo: {exc}"

    if cache_path:
        try:
            cache_path.write_text(summary.rstrip() + "\n", encoding="utf-8")
        except OSError as exc:
            LOGGER.warning("El resumen se generó, pero no se pudo guardar: %s", exc)
    return summary


def build_compact_payload(report_data: dict[str, Any]) -> dict[str, Any]:
    """Arma un JSON reducido con métricas y hallazgos ya enmascarados.

    Recibe el reporte de la corrida. Omite texto completo de documentos y
    cualquier campo voluminoso que no haga falta para el resumen.
    """
    summary = report_data.get("summary") or {}
    findings = report_data.get("findings") or []
    grouped: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for item in findings:
        severity = str(item.get("severidad") or "")
        if severity not in {"FAIL", "WARN"}:
            continue
        check_id = str(item.get("check_id") or "SIN_ID")
        grouped[(severity, check_id)].append(item)

    ranked = sorted(
        grouped.items(),
        key=lambda pair: (0 if pair[0][0] == "FAIL" else 1, -len(pair[1]), pair[0][1]),
    )
    top_findings = []
    for (severity, check_id), items in ranked[:MAX_GROUPS]:
        examples = []
        for item in items[:MAX_EXAMPLES_PER_GROUP]:
            examples.append(
                {
                    "archivo": item.get("archivo"),
                    "mensaje": item.get("mensaje"),
                    "detalle": _short_detail(item),
                }
            )
        top_findings.append(
            {
                "severidad": severity,
                "check_id": check_id,
                "n": len(items),
                "ejemplos": examples,
            }
        )

    documents = []
    for item in report_data.get("documents") or []:
        documents.append(
            {
                "archivo": item.get("ruta") or item.get("archivo"),
                "estado": item.get("estado"),
                "formato": item.get("formato"),
            }
        )

    return {
        "run_id": report_data.get("run_id"),
        "estado_global": summary.get("estado_global"),
        "conteos": {
            "archivos": report_data.get("n_files_supported"),
            "aprobado": summary.get("aprobado"),
            "alerta": summary.get("alerta"),
            "rechazado": summary.get("rechazado"),
            "FAIL": summary.get("FAIL"),
            "WARN": summary.get("WARN"),
            "PASS": summary.get("PASS"),
        },
        "documentos": documents[:30],
        "hallazgos_prioritarios": top_findings,
    }


def _short_detail(item: dict[str, Any]) -> str:
    """Recorta detalle o evidencia ya enmascarada para no inflar el prompt."""
    raw = str(item.get("detalle") or item.get("evidencia_redactada") or "").strip()
    if len(raw) <= MAX_DETAIL_CHARS:
        return raw
    return raw[: MAX_DETAIL_CHARS - 3] + "..."
