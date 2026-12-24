"""Pruebas de materialización de Volumes mediante Files API."""

from __future__ import annotations

import io
import os
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.storage.runtime import (
    download_tree,
    ensure_run_cached,
    prepare_runtime_paths,
    publish_run,
    sync_output_index,
)
from src.storage.uc_files import UcFilesClient, needs_files_api, volumes_mount_available
from src.storage_diagnostics import inspect_path


class FakeDownload:
    def __init__(self, payload: bytes) -> None:
        self.contents = io.BytesIO(payload)


class FakeFilesApi:
    """Files API en memoria para no llamar a Databricks en las pruebas."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.download_count = 0
        self.directories = {
            "/Volumes/catalogo/esquema/volumen",
            "/Volumes/catalogo/esquema/volumen/archivos",
            "/Volumes/catalogo/esquema/volumen/evidencias",
            "/Volumes/catalogo/esquema/volumen/evidencias/run_20261224_010101",
        }
        self.files = {
            "/Volumes/catalogo/esquema/volumen/archivos/nota.md": b"# Nota\n",
            "/Volumes/catalogo/esquema/volumen/evidencias/latest.json": (
                b'{"run_id": "20261224_010101", "path": "/Volumes/catalogo/esquema/volumen/evidencias/run_20261224_010101"}'
            ),
            "/Volumes/catalogo/esquema/volumen/evidencias/run_20261224_010101/report.json": b"{}",
            "/Volumes/catalogo/esquema/volumen/evidencias/run_20261224_010101/reporte.md": b"# reporte\n",
        }

    def _normalize(self, path: str) -> str:
        return path.rstrip("/")

    def get_directory_metadata(self, directory_path: str):
        with self._lock:
            remote = self._normalize(directory_path)
            if remote not in self.directories:
                raise FileNotFoundError(f"NOT_FOUND: {remote}")
            return None

    def list_directory_contents(self, directory_path: str):
        with self._lock:
            return self._list_directory_contents_unlocked(directory_path)

    def _list_directory_contents_unlocked(self, directory_path: str):
        remote = self._normalize(directory_path)
        if remote not in self.directories:
            raise FileNotFoundError(f"NOT_FOUND: {remote}")
        prefix = remote + "/"
        seen: set[str] = set()
        entries = []
        for directory in sorted(self.directories):
            if directory.startswith(prefix) and "/" not in directory[len(prefix) :]:
                name = directory[len(prefix) :]
                if name and name not in seen:
                    seen.add(name)
                    entries.append(
                        SimpleNamespace(path=directory + "/", name=name, is_directory=True, file_size=None)
                    )
        for file_path, payload in sorted(self.files.items()):
            if file_path.startswith(prefix) and "/" not in file_path[len(prefix) :]:
                name = file_path[len(prefix) :]
                entries.append(
                    SimpleNamespace(
                        path=file_path,
                        name=name,
                        is_directory=False,
                        file_size=len(payload),
                    )
                )
        return entries

    def download(self, file_path: str) -> FakeDownload:
        with self._lock:
            remote = self._normalize(file_path)
            if remote not in self.files:
                raise FileNotFoundError(f"NOT_FOUND: {remote}")
            self.download_count += 1
            return FakeDownload(self.files[remote])

    def upload(self, file_path: str, contents, *, overwrite: bool | None = None) -> None:
        with self._lock:
            remote = self._normalize(file_path)
            parent = str(Path(remote).parent).replace("\\", "/")
            self.directories.add(parent)
            self.files[remote] = contents.read()

    def create_directory(self, directory_path: str) -> None:
        with self._lock:
            self.directories.add(self._normalize(directory_path))


class UcRuntimeTests(unittest.TestCase):
    def setUp(self) -> None:
        self._cache = os.environ.get("QA_RAG_CACHE_DIR")
        self._volume = os.environ.get("VOLUME_PATH")

    def tearDown(self) -> None:
        if self._cache is None:
            os.environ.pop("QA_RAG_CACHE_DIR", None)
        else:
            os.environ["QA_RAG_CACHE_DIR"] = self._cache
        if self._volume is None:
            os.environ.pop("VOLUME_PATH", None)
        else:
            os.environ["VOLUME_PATH"] = self._volume

    def test_needs_files_api_when_volumes_are_not_mounted(self) -> None:
        if volumes_mount_available():
            self.skipTest("Este entorno sí monta /Volumes.")
        self.assertTrue(needs_files_api("/Volumes/catalogo/esquema/volumen/archivos"))
        self.assertFalse(needs_files_api("archivos"))

    def test_download_tree_copies_remote_files(self) -> None:
        client = UcFilesClient(FakeFilesApi())
        with tempfile.TemporaryDirectory() as tmp:
            local_dir = Path(tmp) / "archivos"
            download_tree(client, "/Volumes/catalogo/esquema/volumen/archivos", local_dir)
            self.assertEqual((local_dir / "nota.md").read_text(encoding="utf-8"), "# Nota\n")

    def test_prepare_runtime_paths_uses_local_cache(self) -> None:
        if volumes_mount_available():
            self.skipTest("Este entorno sí monta /Volumes.")
        client = UcFilesClient(FakeFilesApi())
        with tempfile.TemporaryDirectory() as tmp:
            os.environ["QA_RAG_CACHE_DIR"] = tmp
            config = {
                "paths": {
                    "input_dir": "/Volumes/catalogo/esquema/volumen/archivos",
                    "output_dir": "/Volumes/catalogo/esquema/volumen/evidencias",
                }
            }
            runtime = prepare_runtime_paths(config, ROOT, client=client)
            self.assertTrue(runtime.uses_files_api)
            self.assertEqual(runtime.input_dir, Path(tmp) / "archivos")
            self.assertTrue((runtime.input_dir / "nota.md").is_file())
            self.assertTrue(runtime.output_dir.is_dir())
            self.assertTrue((runtime.output_dir / "run_20261224_010101").is_dir())
            self.assertFalse((runtime.output_dir / "run_20261224_010101" / "report.json").exists())

    def test_publish_run_uploads_evidence(self) -> None:
        api = FakeFilesApi()
        client = UcFilesClient(api)
        with tempfile.TemporaryDirectory() as tmp:
            local_output = Path(tmp) / "evidencias"
            run_dir = local_output / "run_20261224_010101"
            run_dir.mkdir(parents=True)
            (run_dir / "report.json").write_text("{}", encoding="utf-8")
            (local_output / "latest.json").write_text(
                '{"run_id": "20261224_010101", "path": "local"}',
                encoding="utf-8",
            )
            publish_run(
                run_dir,
                local_output,
                "/Volumes/catalogo/esquema/volumen/evidencias",
                client=client,
            )
            remote = "/Volumes/catalogo/esquema/volumen/evidencias/run_20261224_010101/report.json"
            self.assertEqual(api.files[remote], b"{}")
            self.assertIn("/Volumes/catalogo/esquema/volumen/evidencias/latest.json", api.files)

    def test_uc_diagnostics_see_remote_input(self) -> None:
        if volumes_mount_available():
            self.skipTest("Este entorno sí monta /Volumes.")
        client = UcFilesClient(FakeFilesApi())
        path = Path("/Volumes/catalogo/esquema/volumen/archivos")
        info = inspect_path(path, client=client)
        self.assertTrue(info["exists"])
        self.assertEqual(info["access"], "files_api")
        self.assertIn("nota.md", info["entries"])
        self.assertTrue(info["listable"])

    def test_second_prepare_reuses_cache_without_download(self) -> None:
        if volumes_mount_available():
            self.skipTest("Este entorno sí monta /Volumes.")
        api = FakeFilesApi()
        client = UcFilesClient(api)
        with tempfile.TemporaryDirectory() as tmp:
            os.environ["QA_RAG_CACHE_DIR"] = tmp
            config = {
                "paths": {
                    "input_dir": "/Volumes/catalogo/esquema/volumen/archivos",
                    "output_dir": "/Volumes/catalogo/esquema/volumen/evidencias",
                }
            }
            runtime = prepare_runtime_paths(config, ROOT, client=client, force_sync=True)
            downloads_after_first = api.download_count
            prepare_runtime_paths(config, ROOT, client=client, force_sync=False)
            self.assertEqual(api.download_count, downloads_after_first)
            self.assertTrue((runtime.output_dir / "run_20261224_010101").is_dir())
            self.assertFalse((runtime.output_dir / "run_20261224_010101" / "report.json").exists())

    def test_output_index_does_not_download_run_files(self) -> None:
        api = FakeFilesApi()
        client = UcFilesClient(api)
        with tempfile.TemporaryDirectory() as tmp:
            local_dir = Path(tmp) / "evidencias"
            sync_output_index(client, "/Volumes/catalogo/esquema/volumen/evidencias", local_dir)
            self.assertTrue((local_dir / "latest.json").is_file())
            self.assertTrue((local_dir / "run_20261224_010101").is_dir())
            self.assertFalse((local_dir / "run_20261224_010101" / "report.json").exists())

    def test_ensure_run_cached_downloads_selected_run(self) -> None:
        client = UcFilesClient(FakeFilesApi())
        with tempfile.TemporaryDirectory() as tmp:
            local_output = Path(tmp) / "evidencias"
            local_output.mkdir()
            run_dir = ensure_run_cached(
                local_output,
                "/Volumes/catalogo/esquema/volumen/evidencias",
                "run_20261224_010101",
                client=client,
            )
            self.assertTrue((run_dir / "report.json").is_file())
            self.assertTrue((run_dir / "reporte.md").is_file())

    def test_incremental_download_skips_unchanged_file(self) -> None:
        api = FakeFilesApi()
        client = UcFilesClient(api)
        with tempfile.TemporaryDirectory() as tmp:
            local_dir = Path(tmp) / "archivos"
            download_tree(client, "/Volumes/catalogo/esquema/volumen/archivos", local_dir)
            first_count = api.download_count
            download_tree(client, "/Volumes/catalogo/esquema/volumen/archivos", local_dir)
            self.assertEqual(api.download_count, first_count)


if __name__ == "__main__":
    unittest.main()
