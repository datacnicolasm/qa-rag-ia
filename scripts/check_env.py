"""Verifica el entorno local sin dependencias externas."""

from __future__ import annotations

import importlib
import os
import sys
from importlib import metadata
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
REQUIREMENTS = ROOT / "requirements.txt"
LOCKFILE = ROOT / "requirements.lock.txt"
MIN_PYTHON = (3, 10)

IMPORT_NAMES = {
    "streamlit": "streamlit",
    "pandas": "pandas",
    "openpyxl": "openpyxl",
    "xlrd": "xlrd",
    "python-docx": "docx",
    "pyyaml": "yaml",
    "pillow": "PIL",
    "databricks-sdk": "databricks.sdk",
}

CRITICAL_TRANSITIVE = {
    "numpy": "numpy",
    "lxml": "lxml",
    "pyarrow": "pyarrow",
    "pillow": "PIL",
    "tornado": "tornado",
    "altair": "altair",
}


def _parse_pins(path: Path) -> dict[str, str]:
    pins: dict[str, str] = {}
    if not path.exists():
        return pins
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if "==" in line:
            name, version = line.split("==", 1)
            pins[name.strip()] = version.strip()
        else:
            pins[line.split("[", 1)[0].strip()] = ""
    return pins


def _installed_version(dist_name: str) -> str | None:
    candidates = [dist_name, dist_name.replace("_", "-"), dist_name.replace("-", "_")]
    for candidate in candidates:
        try:
            return metadata.version(candidate)
        except metadata.PackageNotFoundError:
            continue
    return None


def _check_import(dist_name: str, module_name: str, expected: str | None) -> str | None:
    try:
        importlib.import_module(module_name)
    except Exception as exc:  # noqa: BLE001
        missing = expected or "versión desconocida"
        return f"FALTA {dist_name}=={missing} (no se pudo importar '{module_name}': {exc})"

    installed = _installed_version(dist_name)
    if installed is None:
        return f"FALTA {dist_name} (el módulo importa, pero no hay metadatos de versión)"
    if expected and installed != expected:
        return f"VERSION {dist_name}: instalada {installed}, esperada {expected}"
    print(f"OK  {dist_name}=={installed}")
    return None


def main() -> int:
    errors: list[str] = []
    print(f"Python: {sys.version.split()[0]} ({sys.executable})")
    if sys.version_info < MIN_PYTHON:
        errors.append(
            f"Python {sys.version_info.major}.{sys.version_info.minor} es inferior a {MIN_PYTHON[0]}.{MIN_PYTHON[1]}"
        )

    in_venv = sys.prefix != getattr(sys, "base_prefix", sys.prefix)
    virtual_env = os.environ.get("VIRTUAL_ENV")
    if in_venv:
        print(f"Entorno virtual: activo ({virtual_env or sys.prefix})")
    else:
        errors.append("El entorno virtual no está activo. Active .venv antes de continuar.")

    if not REQUIREMENTS.exists():
        errors.append(f"No se encontró {REQUIREMENTS}")
        pins = {}
    else:
        pins = _parse_pins(REQUIREMENTS)
        print(f"Leyendo {REQUIREMENTS.name}: {len(pins)} paquetes directos")

    lock_pins = _parse_pins(LOCKFILE)
    if lock_pins:
        print(f"Leyendo {LOCKFILE.name}: {len(lock_pins)} paquetes directos y transitivos")
    else:
        print(f"Aviso: no se encontró {LOCKFILE.name}; se validan solo requirements.txt y dependencias críticas.")

    print("\nDependencias directas")
    for dist_name, expected in pins.items():
        module_name = IMPORT_NAMES.get(dist_name.lower(), dist_name.replace("-", "_"))
        problem = _check_import(dist_name, module_name, expected or None)
        if problem:
            errors.append(problem)
            print(problem)

    print("\nSubdependencias críticas")
    for dist_name, module_name in CRITICAL_TRANSITIVE.items():
        expected = lock_pins.get(dist_name) or lock_pins.get(dist_name.capitalize()) or next(
            (version for name, version in lock_pins.items() if name.lower() == dist_name),
            None,
        )
        problem = _check_import(dist_name, module_name, expected)
        if problem:
            errors.append(problem)
            print(problem)

    if lock_pins:
        print("\nCruce con requirements.lock.txt")
        missing_lock = []
        for dist_name, expected in lock_pins.items():
            installed = _installed_version(dist_name)
            if installed is None:
                missing_lock.append(f"FALTA {dist_name}=={expected}")
            elif expected and installed != expected:
                missing_lock.append(f"VERSION {dist_name}: instalada {installed}, esperada {expected}")
        if missing_lock:
            errors.extend(missing_lock)
            for item in missing_lock:
                print(item)
        else:
            print(f"OK  {len(lock_pins)} paquetes coinciden con {LOCKFILE.name}")

    print()
    if errors:
        print("Resultado: entorno incompleto")
        for item in errors:
            print(f"- {item}")
        return 1

    print("Resultado: entorno listo para ejecución local")
    return 0


if __name__ == "__main__":
    sys.exit(main())
