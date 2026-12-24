"""Contratos serializables del motor de calidad de datos."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


SEVERITY_FAIL = "FAIL"
SEVERITY_WARN = "WARN"
SEVERITY_INFO = "INFO"
SEVERITY_PASS = "PASS"

STATUS_APPROVED = "Aprobado"
STATUS_ALERT = "Alerta"
STATUS_REJECTED = "Rechazado"

BLOCK_INTEGRITY = "integridad"
BLOCK_GOVERNANCE = "gobierno"
BLOCK_CHUNKING = "chunking"
BLOCK_DISCOVERY = "descubrimiento"


@dataclass
class FileCandidate:
    """Archivo descubierto en la carpeta de entrada, soportado u omitido."""

    path: str
    relative_path: str
    extension: str
    size_bytes: int
    ctime: float
    mtime: float
    supported: bool
    skipped_reason: str | None = None


@dataclass
class ParsedDocument:
    """Documento parseado con texto extraído, metadatos y estado de lectura."""

    relative_path: str
    absolute_path: str
    format: str
    size_bytes: int
    sha256: str
    text: str
    metadata: dict[str, Any] = field(default_factory=dict)
    structure: dict[str, Any] = field(default_factory=dict)
    parse_ok: bool = True
    password_protected: bool = False
    encoding: str | None = None
    encoding_fallback: bool = False
    error_code: str | None = None
    error_message: str | None = None
    ctime: float | None = None
    mtime: float | None = None

    def to_summary_dict(self) -> dict[str, Any]:
        """Serializa el documento para `report.json`, sin el texto completo."""
        return {
            "ruta": self.relative_path,
            "formato": self.format,
            "tamano_bytes": self.size_bytes,
            "sha256": self.sha256,
            "encoding": self.encoding,
            "parse_ok": self.parse_ok,
            "password_protected": self.password_protected,
            "error_code": self.error_code,
            "error_message": self.error_message,
            "chars_extraidos": len(self.text or ""),
            "metadata": self.metadata,
            "mtime": self.mtime,
            "ctime": self.ctime,
        }


@dataclass
class Finding:
    """Hallazgo de una prueba sobre un archivo o sobre la corrida."""

    check_id: str
    bloque: str
    severidad: str
    archivo: str
    mensaje: str
    detalle: str = ""
    evidencia_redactada: str = ""

    def to_dict(self) -> dict[str, Any]:
        """Serializa el hallazgo a un diccionario plano."""
        return asdict(self)


@dataclass
class ChunkRecord:
    """Fragmento simulado de un documento para evaluar el chunking."""

    doc_id: str
    chunk_id: str
    texto: str
    n_chars: int
    n_tokens_aprox: int
    origen: str
    huerfano: bool = False
    vacio: bool = False
    truncado: bool = False

    def to_metrics_dict(self, preview_chars: int = 160) -> dict[str, Any]:
        """Serializa métricas del chunk con un preview recortado, sin el texto completo."""
        preview = (self.texto or "").replace("\n", " ").strip()
        if len(preview) > preview_chars:
            preview = preview[: preview_chars - 3] + "..."
        return {
            "doc_id": self.doc_id,
            "chunk_id": self.chunk_id,
            "n_chars": self.n_chars,
            "n_tokens_aprox": self.n_tokens_aprox,
            "origen": self.origen,
            "huerfano": self.huerfano,
            "vacio": self.vacio,
            "truncado": self.truncado,
            "preview": preview,
        }


@dataclass
class DocumentChunkStats:
    """Métricas agregadas de chunking de un documento."""

    n_chunks: int = 0
    tokens_min: int = 0
    tokens_max: int = 0
    tokens_avg: float = 0.0
    tokens_p90: float = 0.0
    n_huerfanos: int = 0
    n_vacios: int = 0
    n_truncados: int = 0

    def to_dict(self) -> dict[str, Any]:
        """Serializa las métricas de chunking."""
        return asdict(self)


@dataclass
class RunReport:
    """Resultado completo de una corrida, listo para evidencias."""

    run_id: str
    started_at: str
    finished_at: str
    timezone: str
    hostname: str
    python_version: str
    tool_version: str
    input_dir: str
    n_files_discovered: int
    n_files_supported: int
    n_files_skipped: int
    token_estimator: str
    config_snapshot: dict[str, Any]
    summary: dict[str, Any]
    documents: list[dict[str, Any]]
    findings: list[dict[str, Any]]
    duplicates: dict[str, Any]
    chunking_global: dict[str, Any]
    skipped_files: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        """Serializa el reporte de la corrida."""
        return asdict(self)
