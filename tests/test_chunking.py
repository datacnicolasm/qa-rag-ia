from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.chunking.metrics import compute_chunk_stats
from src.chunking.splitter import chunk_document, resolve_token_estimator
from src.config import load_config
from src.models import FileCandidate
from src.parsers.base import parse_file


class ChunkingTests(unittest.TestCase):
    def setUp(self) -> None:
        self.config = load_config(ROOT / "config.yaml")
        self.config["chunking"]["token_estimator"] = "heuristic"
        self.config["chunking"]["chunk_size_tokens"] = 40
        self.config["chunking"]["chunk_overlap_tokens"] = 5
        self.config["chunking"]["min_chunk_tokens"] = 8

    def test_markdown_chunks_respect_content(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "largo.md"
            paragraphs = "\n\n".join(
                [f"Parrafo {index} con texto suficiente para estimar tokens de forma estable." for index in range(8)]
            )
            path.write_text(f"# Titulo\n\n{paragraphs}\n", encoding="utf-8")
            stat = path.stat()
            candidate = FileCandidate(
                path=str(path),
                relative_path=path.name,
                extension=".md",
                size_bytes=stat.st_size,
                ctime=stat.st_ctime,
                mtime=stat.st_mtime,
                supported=True,
            )
            document = parse_file(candidate)
            estimate, name = resolve_token_estimator(self.config)
            self.assertTrue(name.startswith("heuristic"))
            chunks = chunk_document(document, self.config, estimate)
            stats = compute_chunk_stats(chunks)
            self.assertGreaterEqual(stats.n_chunks, 2)
            self.assertEqual(stats.n_vacios, 0)
            self.assertTrue(all(chunk.n_tokens_aprox > 0 for chunk in chunks))


if __name__ == "__main__":
    unittest.main()
