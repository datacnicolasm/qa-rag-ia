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
}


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
    try:
        raw = yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}
    except yaml.YAMLError as exc:
        raise ConfigError(f"YAML inválido en {config_path}: {exc}") from exc
    if not isinstance(raw, dict):
        raise ConfigError("La configuración raíz debe ser un mapa YAML.")
    config = _deep_merge(DEFAULT_CONFIG, raw)

    # En Databricks Apps, INPUT_DIR y OUTPUT_DIR apuntan a volúmenes de Unity Catalog.
    if os.getenv("INPUT_DIR"):
        config["paths"]["input_dir"] = os.getenv("INPUT_DIR")
    if os.getenv("OUTPUT_DIR"):
        config["paths"]["output_dir"] = os.getenv("OUTPUT_DIR")

    validate_config(config)
    config["_config_path"] = str(config_path.resolve())
    return config
