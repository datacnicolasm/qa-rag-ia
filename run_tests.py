"""Ejecución local del motor de calidad de datos para bases de conocimiento RAG."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from src.config import ConfigError, load_config
from src.pipeline import PipelineError, run_pipeline


def build_parser() -> argparse.ArgumentParser:
    """Construye el parser de argumentos de la CLI.

    Devuelve el `ArgumentParser` con `--input`, `--output` y `--config`.
    """
    parser = argparse.ArgumentParser(
        description="Ejecuta en local pruebas determinísticas de calidad sobre una base de conocimiento RAG."
    )
    parser.add_argument("--input", dest="input_dir", help="Carpeta con documentos a evaluar.")
    parser.add_argument("--output", dest="output_dir", help="Carpeta donde se escriben las evidencias.")
    parser.add_argument("--config", dest="config_path", default="config.yaml", help="Ruta a config.yaml.")
    return parser


def _print_summary(report, run_dir: Path) -> None:
    """Imprime el resumen de la corrida y la ruta de evidencias."""
    summary = report.summary
    print(f"Corrida: {report.run_id}")
    print(f"Entrada: {report.input_dir}")
    print(f"Archivos soportados: {report.n_files_supported}")
    print(f"Estado global: {summary.get('estado_global')}")
    print(
        "Aprobado / Alerta / Rechazado: "
        f"{summary.get('aprobado')} / {summary.get('alerta')} / {summary.get('rechazado')}"
    )
    print(
        "PASS / WARN / FAIL / INFO: "
        f"{summary.get('PASS')} / {summary.get('WARN')} / {summary.get('FAIL')} / {summary.get('INFO')}"
    )
    print(f"Evidencias: {run_dir}")
    print(f"Reporte para copiar/pegar: {run_dir / 'reporte.md'}")


def main(argv: list[str] | None = None) -> int:
    """Ejecuta el motor desde la línea de comandos.

    Recibe argumentos opcionales; si son `None`, usa `sys.argv`.
    Devuelve 0 si la corrida termina bien, o 1 si hay error de config o ejecución.
    """
    args = build_parser().parse_args(argv)
    try:
        config = load_config(args.config_path)
    except ConfigError as exc:
        print(f"Error de configuración: {exc}", file=sys.stderr)
        return 1

    input_dir = Path(args.input_dir or config["paths"]["input_dir"])
    output_dir = Path(args.output_dir or config["paths"]["output_dir"])

    try:
        report, run_dir = run_pipeline(input_dir, output_dir, config)
    except (PipelineError, FileNotFoundError) as exc:
        print(f"Error de ejecución: {exc}", file=sys.stderr)
        return 1
    except Exception as exc:  # noqa: BLE001
        print(f"Error inesperado: {exc}", file=sys.stderr)
        return 1

    _print_summary(report, run_dir)
    return 0


if __name__ == "__main__":
    sys.exit(main())
