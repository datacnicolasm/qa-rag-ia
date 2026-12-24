"""Pruebas del diagnóstico de carpetas de entrada y salida."""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.storage_diagnostics import (
    check_input_access,
    check_output_access,
    environment_snapshot,
    inspect_path,
    inspect_path_chain,
    path_detail,
)


class StorageDiagnosticsTests(unittest.TestCase):
    def test_existing_folder_is_readable(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "archivos"
            folder.mkdir()
            (folder / "nota.md").write_text("# Hola\n", encoding="utf-8")
            info = inspect_path(folder)
            ok, message = check_input_access(folder)
            self.assertTrue(info["exists"])
            self.assertTrue(info["listable"])
            self.assertIn("nota.md", info["entries"])
            self.assertTrue(ok)
            self.assertEqual(message, "Lectura disponible.")

    def test_missing_folder_is_not_found(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            missing = Path(tmp) / "archivos"
            info = inspect_path(missing)
            ok, message = check_input_access(missing)
            self.assertFalse(info["exists"])
            self.assertEqual(info["error_type"], "not_found")
            self.assertFalse(ok)
            self.assertIn("no existe", message)
            self.assertIn("padre sí es visible", message)

    def test_missing_parent_is_reported_in_chain(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            missing = Path(tmp) / "volume" / "archivos"
            chain = inspect_path_chain(missing)
            statuses = {item["path"]: item["error_type"] for item in chain}
            self.assertEqual(statuses[str(missing)], "not_found")
            self.assertEqual(statuses[str(missing.parent)], "not_found")
            ok, message = check_input_access(missing)
            self.assertFalse(ok)
            self.assertIn("carpeta padre", message)

    def test_output_can_be_created_when_parent_is_writable(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "evidencias"
            ok, message = check_output_access(output)
            self.assertTrue(ok)
            self.assertIn("aún no existe", message)

    def test_empty_folder_detail_says_empty(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "archivos"
            folder.mkdir()
            detail = path_detail(inspect_path(folder))
            self.assertEqual(detail, "vacía (0 archivos)")

    def test_snapshot_derives_input_output_from_volume_path(self) -> None:
        original = {
            key: os.environ.get(key)
            for key in ("VOLUME_PATH", "INPUT_DIR", "OUTPUT_DIR", "APP_ENV", "DATABRICKS_HOST")
        }
        try:
            os.environ["VOLUME_PATH"] = "/Volumes/catalogo/esquema/volumen"
            os.environ.pop("INPUT_DIR", None)
            os.environ.pop("OUTPUT_DIR", None)
            os.environ.pop("APP_ENV", None)
            os.environ["DATABRICKS_HOST"] = "https://example.databricks.com"
            snapshot = environment_snapshot()
            self.assertEqual(snapshot["INPUT_DIR"], "/Volumes/catalogo/esquema/volumen/archivos")
            self.assertEqual(snapshot["OUTPUT_DIR"], "/Volumes/catalogo/esquema/volumen/evidencias")
            self.assertEqual(snapshot["APP_ENV"], "databricks (detectado)")
        finally:
            for key, value in original.items():
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value


if __name__ == "__main__":
    unittest.main()
