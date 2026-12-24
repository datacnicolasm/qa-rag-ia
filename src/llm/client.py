"""Cliente del model service de Unity Gateway.

El recurso de la app es un MODEL_SERVICE (`system.ai...`), no un serving endpoint
clásico. Por eso se consulta `/ai-gateway/mlflow/v1/chat/completions` y no
`serving_endpoints.query()`. La autenticación la resuelve el SDK con el
Service Principal de la app o el perfil local; no se queman tokens.
"""

from __future__ import annotations

import logging
from typing import Any


LOGGER = logging.getLogger("qa_rag.llm")
CHAT_PATH = "/ai-gateway/mlflow/v1/chat/completions"
REQUEST_TIMEOUT_SECONDS = 45
MAX_TOKENS = 700
TEMPERATURE = 0.2


class LlmError(RuntimeError):
    """Error controlado al consultar el modelo de Databricks."""


def resolve_model_name(config: dict[str, Any]) -> str | None:
    """Devuelve el nombre del model service o `None` si no está configurado."""
    model = str((config.get("llm") or {}).get("model") or "").strip()
    return model or None


def query_chat(
    model: str,
    system_prompt: str,
    user_prompt: str,
    workspace: Any | None = None,
) -> str:
    """Envía un chat completion al model service y devuelve el texto generado.

    Recibe el nombre del modelo y los prompts. Lanza `LlmError` con un mensaje
    en español si falta autenticación, hay timeout o la respuesta viene vacía.
    """
    client = workspace or _workspace_client()
    body = {
        "model": model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "max_tokens": MAX_TOKENS,
        "temperature": TEMPERATURE,
    }
    try:
        payload = client.api_client.do("POST", CHAT_PATH, body=body)
    except LlmError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise LlmError(_friendly_error(exc)) from exc

    content = _extract_content(payload)
    if not content:
        raise LlmError("El modelo respondió sin texto. Intente regenerar el resumen.")
    return content


def _workspace_client() -> Any:
    """Crea el cliente del workspace con timeout explícito."""
    try:
        from databricks.sdk import WorkspaceClient
        from databricks.sdk.core import Config
    except ImportError as exc:
        raise LlmError(
            "Falta databricks-sdk. Esa librería es necesaria para consultar el modelo."
        ) from exc
    try:
        return WorkspaceClient(config=Config(http_timeout_seconds=REQUEST_TIMEOUT_SECONDS))
    except Exception as exc:  # noqa: BLE001
        raise LlmError(f"No se pudo autenticar contra Databricks: {exc}") from exc


def _extract_content(payload: Any) -> str:
    """Obtiene el texto del primer choice de una respuesta OpenAI-compatible."""
    if not isinstance(payload, dict):
        return ""
    choices = payload.get("choices") or []
    if not choices or not isinstance(choices[0], dict):
        return ""
    message = choices[0].get("message") or {}
    if not isinstance(message, dict):
        return ""
    return _content_to_text(message.get("content"))


def _content_to_text(content: Any) -> str:
    """Normaliza `content` cuando viene como texto o como lista de partes.

    Unity Gateway puede devolver bloques `reasoning` y `text`. Solo se usa el
    texto final para no mostrar el razonamiento interno en el resumen.
    """
    if content is None:
        return ""
    if isinstance(content, str):
        return content.strip()
    if not isinstance(content, list):
        return str(content).strip()

    parts: list[str] = []
    for item in content:
        if isinstance(item, str) and item.strip():
            parts.append(item.strip())
            continue
        if not isinstance(item, dict):
            continue
        item_type = str(item.get("type") or "")
        if item_type in {"", "text", "output_text"}:
            text = str(item.get("text") or "").strip()
            if text:
                parts.append(text)
    return "\n".join(parts).strip()


def _friendly_error(exc: Exception) -> str:
    """Traduce fallos de red, timeout o permisos a un mensaje para el usuario."""
    text = str(exc).lower()
    name = type(exc).__name__.lower()
    if any(marker in text or marker in name for marker in ("permission", "unauthorized", "forbidden", "403", "401")):
        return (
            "No hay permiso para consultar el modelo. "
            "Confirme el recurso `model` y el permiso EXECUTE en la app."
        )
    if "timeout" in name or "timed out" in text or "read timeout" in text:
        return (
            f"El modelo no respondió en {REQUEST_TIMEOUT_SECONDS} segundos. "
            "Intente de nuevo más tarde."
        )
    LOGGER.warning("Fallo al consultar el modelo: %s", exc)
    return f"No se pudo generar el resumen ejecutivo: {exc}"
