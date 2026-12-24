"""Escritura de evidencias JSON, CSV y Markdown."""

from __future__ import annotations

import csv
import json
from datetime import datetime
from pathlib import Path
from typing import Any

import yaml

from src.models import ChunkRecord, Finding, ParsedDocument, RunReport


RESUMEN_COLUMNS = [
    "archivo",
    "formato",
    "estado",
    "n_fail",
    "n_warn",
    "chars_extraidos",
    "densidad_chars_kb",
    "mtime",
    "dias_sin_modificar",
    "n_chunks",
    "chunk_tokens_p90",
    "n_huerfanos",
    "pii_hits",
]


def _mtime_iso(timestamp: float | None) -> str:
    if not timestamp:
        return ""
    return datetime.fromtimestamp(timestamp).isoformat(timespec="seconds")


def _days_since(timestamp: float | None) -> str:
    if not timestamp:
        return ""
    days = (datetime.now().timestamp() - timestamp) / 86400.0
    return f"{days:.1f}"


def build_summary_rows(
    documents: list[ParsedDocument],
    findings: list[Finding],
    summary: dict[str, Any],
    chunk_stats: dict[str, Any],
) -> list[dict[str, Any]]:
    """Arma las filas de `resumen.csv` a partir de documentos, hallazgos y métricas."""
    findings_by_file: dict[str, list[Finding]] = {}
    for finding in findings:
        findings_by_file.setdefault(finding.archivo, []).append(finding)

    rows: list[dict[str, Any]] = []
    for document in documents:
        file_findings = findings_by_file.get(document.relative_path, [])
        stats = (chunk_stats.get("por_documento") or {}).get(document.relative_path, {})
        size_kb = max(document.size_bytes / 1024.0, 0.001)
        pii_hits = sum(
            1
            for finding in file_findings
            if finding.check_id.startswith("GOV_PII_") and finding.severidad in {"FAIL", "WARN"}
        )
        rows.append(
            {
                "archivo": document.relative_path,
                "formato": document.format,
                "estado": summary["estado_por_archivo"].get(document.relative_path, ""),
                "n_fail": sum(1 for finding in file_findings if finding.severidad == "FAIL"),
                "n_warn": sum(1 for finding in file_findings if finding.severidad == "WARN"),
                "chars_extraidos": len(document.text or ""),
                "densidad_chars_kb": round(len(document.text or "") / size_kb, 2),
                "mtime": _mtime_iso(document.mtime),
                "dias_sin_modificar": _days_since(document.mtime),
                "n_chunks": stats.get("n_chunks", 0),
                "chunk_tokens_p90": stats.get("tokens_p90", 0),
                "n_huerfanos": stats.get("n_huerfanos", 0),
                "pii_hits": pii_hits,
            }
        )
    return rows


CSV_FORMULA_PREFIXES = ("=", "+", "-", "@")


def _sanitize_csv_value(value: Any) -> Any:
    """Evita inyección de fórmulas al abrir el CSV en Excel."""
    if not isinstance(value, str):
        return value
    stripped = value.lstrip()
    if stripped[:1] in CSV_FORMULA_PREFIXES:
        return "'" + value
    return value


def _allocate_run_dir(root: Path, run_id: str) -> tuple[str, Path]:
    """Crea una carpeta `run_*` única para no sobrescribir corridas previas."""
    candidate_id = run_id
    run_dir = root / f"run_{candidate_id}"
    if not run_dir.exists():
        run_dir.mkdir(parents=True, exist_ok=False)
        return candidate_id, run_dir
    for index in range(1, 1000):
        candidate_id = f"{run_id}_{index:02d}"
        run_dir = root / f"run_{candidate_id}"
        if not run_dir.exists():
            run_dir.mkdir(parents=True, exist_ok=False)
            return candidate_id, run_dir
    raise RuntimeError(f"No se pudo asignar una carpeta única para la corrida {run_id}.")


def _write_csv(path: Path, rows: list[dict[str, Any]], columns: list[str] | None = None) -> None:
    fieldnames = columns or (list(rows[0].keys()) if rows else ["sin_datos"])
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            # Prefija comilla si el valor parece una fórmula de Excel.
            writer.writerow({key: _sanitize_csv_value(row.get(key, "")) for key in fieldnames})


def _md_cell(value: Any) -> str:
    text = "" if value is None else str(value)
    return text.replace("|", "\\|").replace("\n", " ").strip()


def _md_header(report: RunReport) -> list[str]:
    """Arma la identificación y los totales de la corrida."""
    return [
        f"# Reporte de calidad RAG — {report.run_id}",
        "",
        "Documento de evidencia para adjuntar o pegar en documentación interna.",
        "",
        "## Identificación de la corrida",
        "",
        "| Campo | Valor |",
        "| --- | --- |",
        f"| ID de corrida | `{_md_cell(report.run_id)}` |",
        f"| Fecha/hora de inicio | {_md_cell(report.started_at)} |",
        f"| Fecha/hora de fin | {_md_cell(report.finished_at)} |",
        f"| Zona horaria | {_md_cell(report.timezone)} |",
        f"| Equipo | {_md_cell(report.hostname)} |",
        f"| Python | {_md_cell(report.python_version)} |",
        f"| Herramienta | {_md_cell(report.tool_version)} |",
        f"| Carpeta de entrada | `{_md_cell(report.input_dir)}` |",
        f"| Estimador de tokens | {_md_cell(report.token_estimator)} |",
        f"| Estado global | **{_md_cell(report.summary.get('estado_global'))}** |",
        "",
        "## Totales",
        "",
        "| Indicador | Valor |",
        "| --- | --- |",
        f"| Archivos descubiertos | {report.n_files_discovered} |",
        f"| Archivos soportados | {report.n_files_supported} |",
        f"| Archivos omitidos | {report.n_files_skipped} |",
        f"| Aprobado | {report.summary.get('aprobado')} |",
        f"| Alerta | {report.summary.get('alerta')} |",
        f"| Rechazado | {report.summary.get('rechazado')} |",
        f"| PASS | {report.summary.get('PASS')} |",
        f"| WARN | {report.summary.get('WARN')} |",
        f"| FAIL | {report.summary.get('FAIL')} |",
        f"| INFO | {report.summary.get('INFO')} |",
    ]


def _md_file_status(summary_rows: list[dict[str, Any]]) -> list[str]:
    """Arma la tabla de estado por archivo."""
    lines = [
        "",
        "## Estado por archivo",
        "",
        "| Archivo | Formato | Estado | FAIL | WARN | Caracteres |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for row in summary_rows:
        lines.append(
            "| "
            + " | ".join(
                [
                    _md_cell(row["archivo"]),
                    _md_cell(row["formato"]),
                    _md_cell(row["estado"]),
                    _md_cell(row["n_fail"]),
                    _md_cell(row["n_warn"]),
                    _md_cell(row["chars_extraidos"]),
                ]
            )
            + " |"
        )
    return lines


def _md_findings(report: RunReport) -> list[str]:
    """Arma la tabla de hallazgos FAIL y WARN."""
    lines = [
        "",
        "## Hallazgos",
        "",
        "| ID de prueba | Archivo | Estado | Hallazgo | Detalle |",
        "| --- | --- | --- | --- | --- |",
    ]
    relevant = [item for item in report.findings if item.get("severidad") in {"FAIL", "WARN"}]
    if not relevant:
        lines.append("| — | — | PASS | No hay hallazgos FAIL ni WARN. |  |")
        return lines
    for item in relevant:
        lines.append(
            "| "
            + " | ".join(
                [
                    _md_cell(item.get("check_id")),
                    _md_cell(item.get("archivo")),
                    _md_cell(item.get("severidad")),
                    _md_cell(item.get("mensaje")),
                    _md_cell(item.get("detalle") or item.get("evidencia_redactada") or ""),
                ]
            )
            + " |"
        )
    return lines


def _md_chunking(report: RunReport) -> list[str]:
    """Arma el resumen global y por documento de la simulación de chunking."""
    chunking = report.chunking_global or {}
    per_doc = chunking.get("por_documento") or {}
    lines = [
        "",
        "## Resumen de chunking",
        "",
        "| Indicador | Valor |",
        "| --- | --- |",
        f"| Total de chunks | {chunking.get('n_chunks', 0)} |",
        f"| Tokens mínimo | {chunking.get('tokens_min', 0)} |",
        f"| Tokens máximo | {chunking.get('tokens_max', 0)} |",
        f"| Tokens promedio | {chunking.get('tokens_avg', 0)} |",
        f"| Tokens p90 | {chunking.get('tokens_p90', 0)} |",
        f"| Chunks huérfanos | {chunking.get('n_huerfanos', 0)} |",
        f"| Chunks vacíos | {chunking.get('n_vacios', 0)} |",
        f"| Chunks truncados | {chunking.get('n_truncados', 0)} |",
        "",
        "| Archivo | Chunks | Min | Max | Promedio | P90 | Huérfanos | Vacíos | Truncados |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    if not per_doc:
        lines.append("| — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |")
        return lines
    for doc_id, stats in per_doc.items():
        lines.append(
            "| "
            + " | ".join(
                [
                    _md_cell(doc_id),
                    _md_cell(stats.get("n_chunks", 0)),
                    _md_cell(stats.get("tokens_min", 0)),
                    _md_cell(stats.get("tokens_max", 0)),
                    _md_cell(stats.get("tokens_avg", 0)),
                    _md_cell(stats.get("tokens_p90", 0)),
                    _md_cell(stats.get("n_huerfanos", 0)),
                    _md_cell(stats.get("n_vacios", 0)),
                    _md_cell(stats.get("n_truncados", 0)),
                ]
            )
            + " |"
        )
    return lines


def _md_duplicates(report: RunReport) -> list[str]:
    """Arma la sección de duplicados exactos y boilerplate."""
    lines = ["", "## Duplicados", ""]
    hash_groups = report.duplicates.get("hash_groups") or []
    boilerplate = report.duplicates.get("boilerplate_groups") or []
    if not hash_groups and not boilerplate:
        lines.append("No se detectaron duplicados.")
        return lines
    lines.extend(
        [
            "| Tipo | Archivos | Detalle |",
            "| --- | --- | --- |",
        ]
    )
    for group in hash_groups:
        lines.append(
            f"| Hash exacto | {_md_cell(', '.join(group['archivos']))} | `{_md_cell(group['sha256'][:12])}…` |"
        )
    for group in boilerplate:
        lines.append(
            f"| Párrafo repetido | {_md_cell(', '.join(group['archivos']))} | {_md_cell(group['preview'])} |"
        )
    return lines


def _md_footer(report: RunReport) -> list[str]:
    """Arma umbrales usados y la nota de privacidad."""
    config = report.config_snapshot
    return [
        "",
        "## Umbrales usados",
        "",
        "| Umbral | Valor |",
        "| --- | --- |",
        f"| Frescura máxima (días) | {config.get('governance', {}).get('freshness_max_days')} |",
        f"| Densidad mínima (chars/KB) | {config.get('integrity', {}).get('density_min_chars_per_kb')} |",
        f"| Tamaño de chunk (tokens) | {config.get('chunking', {}).get('chunk_size_tokens')} |",
        f"| Overlap (tokens) | {config.get('chunking', {}).get('chunk_overlap_tokens')} |",
        "",
        "## Nota de privacidad",
        "",
        "Los posibles datos personales o secretos se reportan enmascarados. El valor original no se escribe en estas evidencias.",
        "",
    ]


def _markdown_report(report: RunReport, summary_rows: list[dict[str, Any]]) -> str:
    """Construye `reporte.md` concatenando las secciones de evidencia."""
    lines = _md_header(report)
    lines.extend(_md_file_status(summary_rows))
    lines.extend(_md_findings(report))
    lines.extend(_md_chunking(report))
    lines.extend(_md_duplicates(report))
    lines.extend(_md_footer(report))
    return "\n".join(lines)


def write_evidence(
    output_dir: str | Path,
    report: RunReport,
    documents: list[ParsedDocument],
    findings: list[Finding],
    chunks: list[ChunkRecord],
    preview_chars: int = 160,
) -> Path:
    """Escribe JSON, CSV, Markdown y snapshot de config en una carpeta `run_*` nueva."""
    root = Path(output_dir)
    root.mkdir(parents=True, exist_ok=True)
    final_run_id, run_dir = _allocate_run_dir(root, report.run_id)
    report.run_id = final_run_id
    if findings and not report.findings:
        report.findings = [finding.to_dict() for finding in findings]

    summary_rows = build_summary_rows(documents, findings, report.summary, report.chunking_global)
    (run_dir / "report.json").write_text(
        json.dumps(report.to_dict(), ensure_ascii=False, indent=2, default=str),
        encoding="utf-8",
    )
    _write_csv(run_dir / "resumen.csv", summary_rows, RESUMEN_COLUMNS)
    _write_csv(run_dir / "hallazgos.csv", [finding.to_dict() for finding in findings])
    _write_csv(
        run_dir / "chunks.csv",
        [chunk.to_metrics_dict(preview_chars) for chunk in chunks],
        [
            "doc_id",
            "chunk_id",
            "n_chars",
            "n_tokens_aprox",
            "origen",
            "huerfano",
            "vacio",
            "truncado",
            "preview",
        ],
    )

    duplicate_rows: list[dict[str, Any]] = []
    for group in report.duplicates.get("hash_groups") or []:
        duplicate_rows.append(
            {
                "tipo": "hash",
                "clave": group["sha256"],
                "archivos": "; ".join(group["archivos"]),
                "preview": "",
            }
        )
    for group in report.duplicates.get("boilerplate_groups") or []:
        duplicate_rows.append(
            {
                "tipo": "boilerplate",
                "clave": "",
                "archivos": "; ".join(group["archivos"]),
                "preview": group["preview"],
            }
        )
    _write_csv(run_dir / "duplicados.csv", duplicate_rows, ["tipo", "clave", "archivos", "preview"])
    (run_dir / "reporte.md").write_text(_markdown_report(report, summary_rows), encoding="utf-8")

    snapshot = {key: value for key, value in report.config_snapshot.items() if not str(key).startswith("_")}
    (run_dir / "config_snapshot.yaml").write_text(
        yaml.safe_dump(snapshot, allow_unicode=True, sort_keys=False),
        encoding="utf-8",
    )

    latest = {"run_id": report.run_id, "path": str(run_dir), "estado_global": report.summary.get("estado_global")}
    (root / "latest.json").write_text(json.dumps(latest, ensure_ascii=False, indent=2), encoding="utf-8")
    return run_dir
