from __future__ import annotations

import csv
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.models import Finding, RunReport
from src.reporting.evidence import write_evidence


def _minimal_report(run_id: str) -> RunReport:
    return RunReport(
        run_id=run_id,
        started_at="2026-12-22T11:00:00",
        finished_at="2026-12-22T11:00:01",
        timezone="UTC",
        hostname="test",
        python_version="3.12.3",
        tool_version="1.0.0",
        input_dir="ejemplo_archivos",
        n_files_discovered=0,
        n_files_supported=0,
        n_files_skipped=0,
        token_estimator="heuristic:chars_div_4",
        config_snapshot={},
        summary={
            "estado_global": "Aprobado",
            "estado_por_archivo": {},
            "aprobado": 0,
            "alerta": 0,
            "rechazado": 0,
            "PASS": 0,
            "WARN": 0,
            "FAIL": 0,
            "INFO": 0,
        },
        documents=[],
        findings=[],
        duplicates={"hash_groups": [], "boilerplate_groups": []},
        chunking_global={"por_documento": {}},
    )


class ReportingTests(unittest.TestCase):
    def test_markdown_report_contains_traceability_tables(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            report = _minimal_report("20261222_130000")
            report.summary["estado_por_archivo"] = {"doc.md": "Alerta"}
            report.chunking_global = {
                "n_chunks": 2,
                "tokens_min": 10,
                "tokens_max": 40,
                "tokens_avg": 25,
                "tokens_p90": 40,
                "n_huerfanos": 0,
                "n_vacios": 0,
                "n_truncados": 0,
                "por_documento": {
                    "doc.md": {
                        "n_chunks": 2,
                        "tokens_min": 10,
                        "tokens_max": 40,
                        "tokens_avg": 25,
                        "tokens_p90": 40,
                        "n_huerfanos": 0,
                        "n_vacios": 0,
                        "n_truncados": 0,
                    }
                },
            }
            findings = [
                Finding(
                    check_id="GOV_FRESHNESS",
                    bloque="gobierno",
                    severidad="WARN",
                    archivo="doc.md",
                    mensaje="El archivo supera el umbral de días sin modificarse.",
                    detalle="dias=400.0; umbral=365",
                )
            ]
            report.findings = [finding.to_dict() for finding in findings]
            run_dir = write_evidence(Path(tmp), report, [], findings, [])
            markdown = (run_dir / "reporte.md").read_text(encoding="utf-8")
            self.assertIn("Fecha/hora de inicio", markdown)
            self.assertIn("| ID de prueba | Archivo | Estado | Hallazgo | Detalle |", markdown)
            self.assertIn("GOV_FRESHNESS", markdown)
            self.assertIn("## Resumen de chunking", markdown)
            self.assertIn("| Archivo | Chunks | Min | Max | Promedio | P90 | Huérfanos | Vacíos | Truncados |", markdown)

    def test_run_dir_collision_and_csv_sanitization(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp)
            first = write_evidence(output, _minimal_report("20261222_120000"), [], [], [])
            second_report = _minimal_report("20261222_120000")
            findings = [
                Finding(
                    check_id="TEST",
                    bloque="gobierno",
                    severidad="WARN",
                    archivo="doc.md",
                    mensaje="preview",
                    detalle="=CMD()",
                    evidencia_redactada="+SUM(1,1)",
                )
            ]
            second = write_evidence(output, second_report, [], findings, [])
            self.assertEqual(first.name, "run_20261222_120000")
            self.assertEqual(second.name, "run_20261222_120000_01")
            self.assertEqual(second_report.run_id, "20261222_120000_01")
            self.assertTrue((first / "report.json").exists())
            self.assertTrue((second / "report.json").exists())

            with (second / "hallazgos.csv").open(encoding="utf-8", newline="") as handle:
                rows = list(csv.DictReader(handle))
            self.assertEqual(rows[0]["detalle"], "'=CMD()")
            self.assertEqual(rows[0]["evidencia_redactada"], "'+SUM(1,1)")


if __name__ == "__main__":
    unittest.main()
