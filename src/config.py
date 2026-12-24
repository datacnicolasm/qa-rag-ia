"""Carga, defaults y validación de config.yaml."""

from __future__ import annotations

import os
from copy import deepcopy
from pathlib import Path
from typing import Any

import yaml


DEFAULT_CONFIG: dict[str, Any] = {
    "paths": {
        "input_dir": "archivos",
        "output_dir": "evidencias",
        "example_dir": "ejemplo_archivos",
    },
    "discovery": {
        "extensions": [".md", ".xlsx", ".xls", ".docx"],
        "ignore_globs": ["~$*", ".*", "Thumbs.db", ".DS_Store", "desktop.ini"],
    },
    "integrity": {
        "min_extracted_chars": 1,
        "density_min_file_kb": 100,
        "density_min_chars_per_kb": 50,
        "xlsx_formula_errors": [
            "#REF!",
            "#N/A",
            "#VALUE!",
            "#DIV/0!",
            "#NAME?",
            "#NULL!",
            "#NUM!",
        ],
        "xlsx_max_merged_ratio": 0.15,
        "xlsx_require_header_row": True,
        "xlsx_empty_header_cell_ratio_warn": 0.30,
        "md_allow_heading_skip": False,
    },
    "governance": {
        "freshness_max_days": 365,
        "pii_enabled": True,
        "pii_mask_in_evidence": True,
        "pii_severity": "WARN",
        "pii_exclude_email_domains": ["example.com", "ejemplo.com", "example.org"],
        "boilerplate_min_chars": 80,
        "boilerplate_min_docs": 2,
        "pending_markers_enabled": True,
        "pending_markers_severity": "WARN",
        "pending_markers": ["TODO", "TBD", "PENDIENTE", "POR DEFINIR", "FIXME", "XXX"],
    },
    "chunking": {
        "chunk_size_tokens": 500,
        "chunk_overlap_tokens": 50,
        "min_chunk_tokens": 50,
        "token_estimator": "auto",
        "heuristic": "chars_div_4",
        "max_chunk_tokens_warn": 800,
        "orphan_ratio_warn": 0.20,
        "preview_chars": 160,
    },
    "scoring": {
        "fail_severities": ["FAIL"],
        "warn_severities": ["WARN"],
    },
    "llm": {
        "model": None,
    },
}

VALID_APP_ENVS = {"local", "databricks"}
VOLUMES_PREFIX = "/Volumes/"


class ConfigError(ValueError):
    """Error de configuración controlado."""


def _deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    merged = deepcopy(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = _deep_merge(merged[key], value)
        else:
            merged[key] = value
    return merged


def _require_number(section: dict[str, Any], key: str, minimum: float | None = None) -> None:
    value = section.get(key)
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        raise ConfigError(f"El umbral '{key}' debe ser numérico.")
    if minimum is not None and value < minimum:
        raise ConfigError(f"El umbral '{key}' debe ser >= {minimum}.")


def _strip_env_value(raw: str) -> str:
    value = raw.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
        return value[1:-1]
    return value


def _load_dotenv(path: Path) -> None:
    """Carga un archivo `.env` sin pisar variables que ya existan en el sistema.

    Recibe la ruta del archivo. Si no existe, no hace nada.
    """
    if not path.is_file():
        return
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError as exc:
        raise ConfigError(f"No se pudo leer el archivo .env: {exc}") from exc

    for line in lines:
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key, _, raw_value = stripped.partition("=")
        name = key.strip()
        if not name or name in os.environ:
            continue
        os.environ[name] = _strip_env_value(raw_value)


def _normalized_app_env(config: dict[str, Any] | None = None) -> str:
    if config:
        stored = str(config.get("_app_env") or "").strip().lower()
        if stored:
            return stored
    return (os.getenv("APP_ENV") or "").strip().lower()


def _detect_databricks_runtime(input_dir: str | None = None) -> bool:
    if os.getenv("DATABRICKS_RUNTIME_VERSION") or os.getenv("DATABRICKS_HOST"):
        return True
    volume_path = os.getenv("VOLUME_PATH") or ""
    if volume_path.startswith(VOLUMES_PREFIX):
        return True
    candidate = input_dir if input_dir is not None else (os.getenv("INPUT_DIR") or "")
    return str(candidate).startswith(VOLUMES_PREFIX)


def _should_load_dotenv() -> bool:
    """Indica si corresponde leer `.env`. En Databricks Apps las rutas salen de `app.yaml`."""
    app_env = (os.getenv("APP_ENV") or "").strip().lower()
    if app_env == "databricks":
        return False
    if app_env == "local":
        return True
    return not _detect_databricks_runtime()


def is_databricks_env(config: dict[str, Any] | None = None) -> bool:
    """Determina si la aplicación corre en Databricks Apps.

    Recibe la configuración opcional. Si `APP_ENV` está definido, respeta ese valor;
    si no, detecta Databricks por variables de runtime o por rutas en `/Volumes/`.
    """
    app_env = _normalized_app_env(config)
    if app_env == "databricks":
        return True
    if app_env == "local":
        return False
    input_dir = None
    if config:
        input_dir = str((config.get("paths") or {}).get("input_dir") or "")
    return _detect_databricks_runtime(input_dir)


def resolve_app_path(value: str | Path, root: str | Path) -> Path:
    """Resuelve una ruta de configuración respecto a la raíz del proyecto.

    Recibe la ruta configurada y la raíz. Las rutas absolutas, como `/Volumes/...`,
    se devuelven sin modificar; las relativas se unen a la raíz.
    """
    path = Path(value)
    if path.is_absolute():
        return path
    return Path(root) / path


def validate_config(config: dict[str, Any]) -> None:
    """Valida secciones y umbrales de la configuración.

    Recibe el mapa ya fusionado con defaults. Lanza `ConfigError` si hay un valor inválido.
    """
    if not isinstance(config.get("paths"), dict):
        raise ConfigError("Falta la sección 'paths' en la configuración.")
    if not isinstance(config.get("discovery"), dict):
        raise ConfigError("Falta la sección 'discovery' en la configuración.")

    extensions = config["discovery"].get("extensions")
    if not isinstance(extensions, list) or not extensions:
        raise ConfigError("discovery.extensions debe ser una lista no vacía.")

    integrity = config["integrity"]
    _require_number(integrity, "min_extracted_chars", 0)
    _require_number(integrity, "density_min_file_kb", 0)
    _require_number(integrity, "density_min_chars_per_kb", 0)
    _require_number(integrity, "xlsx_max_merged_ratio", 0)
    _require_number(integrity, "xlsx_empty_header_cell_ratio_warn", 0)

    governance = config["governance"]
    _require_number(governance, "freshness_max_days", 0)
    _require_number(governance, "boilerplate_min_chars", 1)
    _require_number(governance, "boilerplate_min_docs", 2)
    if governance.get("pii_severity") not in {"FAIL", "WARN", "INFO"}:
        raise ConfigError("governance.pii_severity debe ser FAIL, WARN o INFO.")
    if governance.get("pending_markers_severity") not in {"FAIL", "WARN", "INFO"}:
        raise ConfigError("governance.pending_markers_severity debe ser FAIL, WARN o INFO.")
    pending_markers = governance.get("pending_markers")
    if governance.get("pending_markers_enabled", True):
        if not isinstance(pending_markers, list) or not pending_markers:
            raise ConfigError("governance.pending_markers debe ser una lista no vacía si la regla está habilitada.")
        if any(not str(marker).strip() for marker in pending_markers):
            raise ConfigError("governance.pending_markers no puede incluir valores vacíos.")

    chunking = config["chunking"]
    _require_number(chunking, "chunk_size_tokens", 1)
    _require_number(chunking, "chunk_overlap_tokens", 0)
    _require_number(chunking, "min_chunk_tokens", 0)
    _require_number(chunking, "max_chunk_tokens_warn", 1)
    _require_number(chunking, "orphan_ratio_warn", 0)
    if chunking["chunk_overlap_tokens"] >= chunking["chunk_size_tokens"]:
        raise ConfigError("chunking.chunk_overlap_tokens debe ser menor que chunk_size_tokens.")
    if chunking.get("heuristic") not in {"chars_div_4", "words_x_1_3"}:
        raise ConfigError("chunking.heuristic debe ser chars_div_4 o words_x_1_3.")
    if chunking.get("token_estimator") not in {"auto", "tiktoken", "heuristic"}:
        raise ConfigError("chunking.token_estimator debe ser auto, tiktoken o heuristic.")


def load_config(path: str | Path | None = None) -> dict[str, Any]:
    """Carga `config.yaml`, aplica defaults y variables de entorno.

    Recibe la ruta opcional del YAML. Devuelve el mapa de configuración validado.
    """
    config_path = Path(path) if path else Path("config.yaml")
    if not config_path.exists():
        raise ConfigError(f"No se encontró el archivo de configuración: {config_path}")

    # En local se admite `.env`. En Databricks Apps, VOLUME_PATH sale del resource key `volume`.
    if _should_load_dotenv():
        _load_dotenv(config_path.resolve().parent / ".env")

    app_env = (os.getenv("APP_ENV") or "").strip().lower()
    if app_env and app_env not in VALID_APP_ENVS:
        raise ConfigError("APP_ENV debe ser local o databricks.")

    try:
        raw = yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}
    except yaml.YAMLError as exc:
        raise ConfigError(f"YAML inválido en {config_path}: {exc}") from exc
    if not isinstance(raw, dict):
        raise ConfigError("La configuración raíz debe ser un mapa YAML.")
    config = _deep_merge(DEFAULT_CONFIG, raw)

    # VOLUME_PATH llega desde valueFrom: volume. INPUT_DIR y OUTPUT_DIR pueden sobreescribir las subcarpetas.
    volume_path = (os.getenv("VOLUME_PATH") or "").rstrip("/")
    input_dir = os.getenv("INPUT_DIR")
    output_dir = os.getenv("OUTPUT_DIR")
    if not input_dir and volume_path:
        input_dir = f"{volume_path}/archivos"
    if not output_dir and volume_path:
        output_dir = f"{volume_path}/evidencias"
    if input_dir:
        config["paths"]["input_dir"] = input_dir
    if output_dir:
        config["paths"]["output_dir"] = output_dir

    # LLM_MODEL es opcional: en Apps sale de valueFrom: model; en local puede venir de .env.
    llm_model = (os.getenv("LLM_MODEL") or "").strip()
    config["llm"]["model"] = llm_model or None

    validate_config(config)
    config["_config_path"] = str(config_path.resolve())
    config["_app_env"] = app_env
    config["_volume_path"] = volume_path
    config["_input_dir_from_env"] = bool(input_dir)
    config["_output_dir_from_env"] = bool(output_dir)
    return config
