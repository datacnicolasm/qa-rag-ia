from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from openpyxl import Workbook

from src.models import FileCandidate
from src.parsers.base import parse_file
from src.parsers.markdown_parser import decode_markdown


def _candidate(path: Path) -> FileCandidate:
    stat = path.stat()
    return FileCandidate(
        path=str(path),
        relative_path=path.name,
        extension=path.suffix.lower(),
        size_bytes=stat.st_size,
        ctime=stat.st_ctime,
        mtime=stat.st_mtime,
        supported=True,
    )


class ParserTests(unittest.TestCase):
    def test_markdown_frontmatter_and_headings(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "doc.md"
            path.write_text(
                "---\nautor: Ana\narea: QA\n---\n\n# Titulo\n\nPárrafo de prueba.\n",
                encoding="utf-8",
            )
            document = parse_file(_candidate(path))
            self.assertTrue(document.parse_ok)
            self.assertEqual(document.metadata["autor"], "Ana")
            self.assertEqual(document.structure["headings"][0]["text"], "Titulo")
            self.assertIn("Párrafo de prueba.", document.text)

    def test_latin1_fallback(self) -> None:
        raw = "Canción".encode("latin-1")
        text, encoding, fallback = decode_markdown(raw)
        self.assertEqual(text, "Canción")
        self.assertTrue(fallback)
        self.assertIn(encoding, {"cp1252", "latin-1"})

    def test_corrupt_docx(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "roto.docx"
            path.write_bytes(b"esto no es un zip")
            document = parse_file(_candidate(path))
            self.assertFalse(document.parse_ok)
            self.assertEqual(document.error_code, "CORRUPT")

    def test_xlsx_dual_read_detects_cached_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "errores.xlsx"
            workbook = Workbook()
            sheet = workbook.active
            sheet.title = "Datos"
            sheet.append(["codigo", "calculo"])
            sheet.append(["A1", "#REF!"])
            sheet.append(["A2", "=1/0"])
            workbook.save(path)

            document = parse_file(_candidate(path))
            self.assertTrue(document.parse_ok)
            self.assertTrue(document.structure.get("cached_read_ok"))
            errors = document.structure["sheets"][0]["formula_errors"]
            values = {item["value"] for item in errors}
            self.assertIn("#REF!", values)
            formulas = [item.get("formula") for item in errors]
            self.assertNotIn("=1/0", formulas)


if __name__ == "__main__":
    unittest.main()
