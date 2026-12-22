from __future__ import annotations

import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.config import load_config
from src.ui_help import (
    CHECKS,
    CHECKS_BY_ID,
    FAQ,
    GLOSSARY,
    REQUIRED_CHECK_FIELDS,
    SEVERITY_HELP,
    STATUS_HELP,
    block_for,
    catalog_ids,
    filter_checks,
    threshold_for,
)


CHECK_ID_PATTERNS = (
    re.compile(r"""check_id\s*=\s*["']([A-Z][A-Z0-9_]+)["']"""),
    re.compile(r"""_finding\(\s*["']([A-Z][A-Z0-9_]+)["']"""),
)


def _engine_check_ids() -> set[str]:
    found: set[str] = set()
    for path in (ROOT / "src").rglob("*.py"):
        if path.name == "ui_help.py":
            continue
        text = path.read_text(encoding="utf-8")
        for pattern in CHECK_ID_PATTERNS:
            found.update(pattern.findall(text))
    return found


class UiHelpTests(unittest.TestCase):
    def setUp(self) -> None:
        self.config = load_config(ROOT / "config.yaml")

    def test_catalog_covers_engine_check_ids(self) -> None:
        engine_ids = _engine_check_ids()
        self.assertTrue(engine_ids)
        missing = sorted(engine_ids - catalog_ids())
        extra = sorted(catalog_ids() - engine_ids)
        self.assertEqual(missing, [], f"Faltan definiciones de ayuda para: {missing}")
        self.assertEqual(extra, [], f"El catálogo documenta IDs que el motor no emite: {extra}")

    def test_required_fields_and_thresholds(self) -> None:
        self.assertEqual(len(CHECKS), len(CHECKS_BY_ID))
        for check in CHECKS:
            for field in REQUIRED_CHECK_FIELDS:
                self.assertIn(field, check)
                if field != "umbral_fn":
                    self.assertTrue(str(check[field]).strip(), f"{check['check_id']} tiene {field} vacío")
            umbral = threshold_for(check["check_id"], self.config)
            self.assertTrue(umbral.strip(), f"{check['check_id']} no resolvió umbral")
            self.assertEqual(block_for(check["check_id"]), check["bloque"])

    def test_guide_glossary_and_faq(self) -> None:
        self.assertEqual(set(STATUS_HELP), {"Aprobado", "Alerta", "Rechazado"})
        self.assertEqual(set(SEVERITY_HELP), {"PASS", "INFO", "WARN", "FAIL"})
        glossary_ids = {item["id"] for item in GLOSSARY}
        for required in (
            "densidad_chars_kb",
            "dias_sin_modificar",
            "n_chunks",
            "chunk_tokens_p90",
            "n_huerfanos",
            "truncados",
            "encoding",
            "boilerplate",
        ):
            self.assertIn(required, glossary_ids)
        self.assertGreaterEqual(len(FAQ), 4)
        pii = filter_checks("PII", self.config)
        self.assertTrue(any(item["check_id"].startswith("GOV_PII") for item in pii))
        density = filter_checks("INT_DENSITY", self.config)
        self.assertEqual([item["check_id"] for item in density], ["INT_DENSITY"])
        self.assertIn("50", threshold_for("INT_DENSITY", self.config))
        self.assertIn("365", threshold_for("GOV_FRESHNESS", self.config))


if __name__ == "__main__":
    unittest.main()
