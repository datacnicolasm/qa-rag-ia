"""Pruebas del resumen ejecutivo con IA, sin llamar al modelo real."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.llm.client import LlmError, _extract_content
from src.llm.service import MISSING_MODEL_MESSAGE, build_compact_payload, generate_executive_summary


def _sample_report() -> dict:
    """Arma un reporte mínimo con un documento que incluye texto crudo de prueba."""
    return {
        "run_id": "20261224_000001",
        "n_files_supported": 2,
        "summary": {
            "estado_global": "Rechazado",
            "aprobado": 1,
            "alerta": 0,
            "rechazado": 1,
            "FAIL": 2,
            "WARN": 1,
            "PASS": 10,
        },
        "documents": [
            {
                "ruta": "politicas/borrador.md",
                "estado": "Rechazado",
                "formato": "md",
                "text": "TEXTO_COMPLETO_DEL_DOCUMENTO_QUE_NO_DEBE_VIAJAR " * 20,
                "chars_extraidos": 800,
            }
        ],
        "findings": [
            {
                "check_id": "MD_BROKEN_LINK",
                "severidad": "FAIL",
                "archivo": "politicas/borrador.md",
                "mensaje": "Hay un enlace roto.",
                "detalle": "anexo_faltante.md",
                "evidencia_redactada": "",
            },
            {
                "check_id": "GOV_PII_EMAIL",
                "severidad": "WARN",
                "archivo": "politicas/borrador.md",
                "mensaje": "Posible correo.",
                "detalle": "n=1",
                "evidencia_redactada": "an***@***.local",
            },
            {
                "check_id": "GOV_FRESHNESS",
                "severidad": "PASS",
                "archivo": "politicas/guia.md",
                "mensaje": "Frescura ok.",
                "detalle": "dias=1",
            },
        ],
    }


class LlmServiceTests(unittest.TestCase):
    def test_payload_is_compact_and_omits_raw_document_text(self) -> None:
        payload = build_compact_payload(_sample_report())
        serialized = str(payload)
        self.assertNotIn("TEXTO_COMPLETO_DEL_DOCUMENTO_QUE_NO_DEBE_VIAJAR", serialized)
        self.assertNotIn("text", payload["documentos"][0])
        self.assertEqual(payload["estado_global"], "Rechazado")
        self.assertEqual(payload["hallazgos_prioritarios"][0]["check_id"], "MD_BROKEN_LINK")
        self.assertEqual(payload["hallazgos_prioritarios"][1]["ejemplos"][0]["detalle"], "n=1")

    def test_cache_reuses_summary_without_second_call(self) -> None:
        report = _sample_report()
        config = {"llm": {"model": "system.ai.openjev-qwen35-4b"}}
        with tempfile.TemporaryDirectory() as tmp:
            run_dir = Path(tmp)
            with patch("src.llm.service.query_chat", return_value="Resumen cacheado") as mocked:
                first = generate_executive_summary(report, config, run_dir=run_dir)
                second = generate_executive_summary(report, config, run_dir=run_dir)
            self.assertEqual(first, "Resumen cacheado")
            self.assertEqual(second, "Resumen cacheado")
            self.assertEqual(mocked.call_count, 1)
            self.assertTrue((run_dir / "llm_summary.md").is_file())

    def test_force_refresh_calls_model_again(self) -> None:
        report = _sample_report()
        config = {"llm": {"model": "system.ai.openjev-qwen35-4b"}}
        with tempfile.TemporaryDirectory() as tmp:
            run_dir = Path(tmp)
            with patch(
                "src.llm.service.query_chat",
                side_effect=["Primera versión", "Segunda versión"],
            ) as mocked:
                generate_executive_summary(report, config, run_dir=run_dir)
                refreshed = generate_executive_summary(
                    report,
                    config,
                    run_dir=run_dir,
                    force_refresh=True,
                )
            self.assertEqual(refreshed, "Segunda versión")
            self.assertEqual(mocked.call_count, 2)
            self.assertEqual((run_dir / "llm_summary.md").read_text(encoding="utf-8").strip(), "Segunda versión")

    def test_missing_model_returns_controlled_message(self) -> None:
        summary = generate_executive_summary(_sample_report(), {"llm": {"model": None}})
        self.assertEqual(summary, MISSING_MODEL_MESSAGE)

    def test_client_exception_returns_controlled_message(self) -> None:
        config = {"llm": {"model": "system.ai.openjev-qwen35-4b"}}
        with patch("src.llm.service.query_chat", side_effect=LlmError("El modelo no respondió a tiempo.")):
            summary = generate_executive_summary(_sample_report(), config)
        self.assertEqual(summary, "El modelo no respondió a tiempo.")

    def test_extract_content_reads_text_parts_and_skips_reasoning(self) -> None:
        payload = {
            "choices": [
                {
                    "message": {
                        "content": [
                            {"type": "reasoning", "summary": [{"type": "summary_text", "text": "pensar"}]},
                            {"type": "text", "text": "Resumen listo."},
                        ]
                    }
                }
            ]
        }
        self.assertEqual(_extract_content(payload), "Resumen listo.")
        self.assertEqual(
            _extract_content({"choices": [{"message": {"content": "Texto plano"}}]}),
            "Texto plano",
        )


if __name__ == "__main__":
    unittest.main()
