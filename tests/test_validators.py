from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.config import load_config
from src.models import FileCandidate
from src.parsers.base import parse_file
from src.validators.governance import validate_governance
from src.validators.integrity import validate_integrity
from src.validators.pii import mask_email, validate_pii


def _candidate(path: Path) -> FileCandidate:
    stat = path.stat()
    return FileCandidate(
        path=str(path.resolve()),
        relative_path=path.name,
        extension=path.suffix.lower(),
        size_bytes=stat.st_size,
        ctime=stat.st_ctime,
        mtime=stat.st_mtime,
        supported=True,
    )


class ValidatorTests(unittest.TestCase):
    def setUp(self) -> None:
        self.config = load_config(ROOT / "config.yaml")

    def test_heading_skip_and_broken_link(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "malo.md"
            path.write_text("# Titulo\n\n### Salto\n\n[roto](no_existe.md)\n", encoding="utf-8")
            document = parse_file(_candidate(path))
            findings = validate_integrity(document, self.config, tmp)
            by_id = {finding.check_id: finding for finding in findings}
            self.assertEqual(by_id["MD_HEADING_SKIP"].severidad, "WARN")
            self.assertEqual(by_id["MD_BROKEN_LINK"].severidad, "FAIL")

    def test_pii_mask_without_removed_governance_rules(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "pii.md"
            path.write_text(
                "---\nautor: Ana\narea: QA\nvigencia: 2027\n---\n\nTODO pendiente\nCorreo ana.perez@empresa.local\n",
                encoding="utf-8",
            )
            document = parse_file(_candidate(path))
            gov = {finding.check_id: finding for finding in validate_governance(document, self.config)}
            pii = {finding.check_id: finding for finding in validate_pii(document, self.config)}
            self.assertNotIn("GOV_REQUIRED_METADATA", gov)
            self.assertNotIn("GOV_DATE_FALLBACK", gov)
            self.assertIn("GOV_FRESHNESS", gov)
            self.assertEqual(gov["GOV_PENDING_MARKERS"].severidad, "WARN")
            self.assertIn("TODO", gov["GOV_PENDING_MARKERS"].evidencia_redactada)
            self.assertEqual(pii["GOV_PII_EMAIL"].severidad, "WARN")
            self.assertNotIn("ana.perez@empresa.local", pii["GOV_PII_EMAIL"].evidencia_redactada)
            self.assertEqual(mask_email("ana.perez@empresa.local"), "an***@***.local")

    def test_void_html_is_not_orphan(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "html.md"
            path.write_text(
                "# Titulo\n\nLinea<br>\n<hr/>\n<img src=\"x\">\n<div>ok</div>\n",
                encoding="utf-8",
            )
            document = parse_file(_candidate(path))
            findings = {finding.check_id: finding for finding in validate_integrity(document, self.config, tmp)}
            self.assertEqual(findings["MD_ORPHAN_HTML"].severidad, "PASS")

            broken = Path(tmp) / "roto.md"
            broken.write_text("# Titulo\n\n<div>sin cierre\n", encoding="utf-8")
            broken_doc = parse_file(_candidate(broken))
            broken_findings = {
                finding.check_id: finding for finding in validate_integrity(broken_doc, self.config, tmp)
            }
            self.assertEqual(broken_findings["MD_ORPHAN_HTML"].severidad, "WARN")

    def test_pii_excludes_dates_versions_and_tickets(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "ruido.md"
            path.write_text(
                "Fecha 2026-12-22 y 22/12/2026. Version v1.2.3 y 2.2.3. Ticket PROJ-4567.\n"
                "Telefono 3001234567. Cedula CC 1234567890.\n",
                encoding="utf-8",
            )
            document = parse_file(_candidate(path))
            pii = {finding.check_id: finding for finding in validate_pii(document, self.config)}
            self.assertEqual(pii["GOV_PII_PHONE"].severidad, "WARN")
            self.assertEqual(pii["GOV_PII_ID"].severidad, "WARN")
            self.assertIn("***4567", pii["GOV_PII_PHONE"].evidencia_redactada)
            self.assertIn("***7890", pii["GOV_PII_ID"].evidencia_redactada)
            self.assertNotIn("2026", pii["GOV_PII_PHONE"].evidencia_redactada)
            self.assertNotIn("PROJ-4567", pii.get("GOV_PII_ID", pii["GOV_PII_PHONE"]).evidencia_redactada)

    def test_pending_markers_detect_draft_tokens(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "borrador.md"
            path.write_text(
                "# Borrador\n\nTBD: falta el alcance.\nPENDIENTE de revisión.\nTODO: completar responsables.\n",
                encoding="utf-8",
            )
            document = parse_file(_candidate(path))
            findings = {finding.check_id: finding for finding in validate_governance(document, self.config)}
            pending = findings["GOV_PENDING_MARKERS"]
            self.assertEqual(pending.severidad, "WARN")
            self.assertIn("TBD", pending.evidencia_redactada)
            self.assertIn("PENDIENTE", pending.evidencia_redactada)
            self.assertIn("TODO", pending.evidencia_redactada)
            self.assertIn("linea=", pending.evidencia_redactada)

    def test_pending_markers_ignore_spanish_todo(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "completo.md"
            path.write_text("# Guía\n\nEste documento aplica para todo el equipo.\n", encoding="utf-8")
            document = parse_file(_candidate(path))
            findings = {finding.check_id: finding for finding in validate_governance(document, self.config)}
            self.assertEqual(findings["GOV_PENDING_MARKERS"].severidad, "PASS")

    def test_pending_markers_can_be_disabled(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "apagado.md"
            path.write_text("# Borrador\n\nTODO: completar.\n", encoding="utf-8")
            document = parse_file(_candidate(path))
            config = load_config(ROOT / "config.yaml")
            config["governance"]["pending_markers_enabled"] = False
            findings = {finding.check_id: finding for finding in validate_governance(document, config)}
            self.assertNotIn("GOV_PENDING_MARKERS", findings)


if __name__ == "__main__":
    unittest.main()
