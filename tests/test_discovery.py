from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.config import load_config
from src.discovery import discover_files


class DiscoveryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.config = load_config(ROOT / "config.yaml")

    def test_ignores_office_temp_and_nested_supported_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            nested = root / "sub carpeta"
            nested.mkdir()
            (nested / "nota.md").write_text("# Hola\n\nContenido", encoding="utf-8")
            (root / "~$temporal.docx").write_bytes(b"temp")
            (root / "Thumbs.db").write_bytes(b"db")
            (root / "readme.txt").write_text("no soportado", encoding="utf-8")

            supported, skipped = discover_files(root, self.config)
            supported_paths = [item.relative_path for item in supported]
            skipped_reasons = {item.relative_path: item.skipped_reason for item in skipped}

            self.assertEqual(supported_paths, ["sub carpeta/nota.md"])
            self.assertEqual(skipped_reasons["~$temporal.docx"], "ignorado")
            self.assertEqual(skipped_reasons["Thumbs.db"], "ignorado")
            self.assertEqual(skipped_reasons["readme.txt"], "extension_no_soportada")


if __name__ == "__main__":
    unittest.main()
