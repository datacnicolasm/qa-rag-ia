"""Cliente de Unity Catalog Volumes mediante Files API.

Databricks Apps no monta `/Volumes` en el contenedor. Este módulo lista,
descarga y sube archivos con el SDK, usando las credenciales de la app.
"""

from __future__ import annotations

import logging
import shutil
from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterator, Protocol, TypeVar


LOGGER = logging.getLogger("qa_rag.storage")
VOLUMES_PREFIX = "/Volumes/"
MAX_IO_WORKERS = 8
T = TypeVar("T")
R = TypeVar("R")


def _map_parallel(func: Callable[[T], R], items: Sequence[T]) -> list[R]:
    """Ejecuta `func` sobre `items` en paralelo y conserva el orden de entrada."""
    if not items:
        return []
    if len(items) == 1:
        return [func(items[0])]
    workers = min(MAX_IO_WORKERS, len(items))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        return list(pool.map(func, items))


class UcVolumeError(RuntimeError):
    """Error controlado al acceder a un Volume por Files API."""


@dataclass(frozen=True)
class VolumeEntry:
    """Entrada de un directorio remoto en un Volume."""

    path: str
    name: str
    is_directory: bool
    size_bytes: int = 0


class FilesApi(Protocol):
    """Contrato mínimo de `WorkspaceClient.files` para pruebas y runtime."""

    def list_directory_contents(self, directory_path: str) -> Iterator[Any]:
        ...

    def download(self, file_path: str) -> Any:
        ...

    def upload(self, file_path: str, contents: Any, *, overwrite: bool | None = None) -> None:
        ...

    def create_directory(self, directory_path: str) -> None:
        ...

    def get_directory_metadata(self, directory_path: str) -> Any:
        ...


def normalize_volume_path(path: str | Path) -> str:
    """Devuelve la ruta del Volume sin barra final."""
    return str(path).replace("\\", "/").rstrip("/")


def is_volume_path(path: str | Path) -> bool:
    """Indica si la ruta apunta a un Unity Catalog Volume."""
    return str(path).startswith(VOLUMES_PREFIX)


def volumes_mount_available() -> bool:
    """Indica si el proceso ve `/Volumes` como carpeta local."""
    return Path("/Volumes").is_dir()


def needs_files_api(*paths: str | Path) -> bool:
    """Usa Files API cuando hay rutas `/Volumes` y el contenedor no las monta."""
    if volumes_mount_available():
        return False
    return any(is_volume_path(path) for path in paths)


def _is_not_found(exc: Exception) -> bool:
    """Detecta errores de recurso inexistente del SDK o del sistema de archivos."""
    name = type(exc).__name__.lower()
    text = str(exc).lower()
    markers = ("notfound", "not_found", "does not exist", "no such", "resource_does_not_exist")
    return "notfound" in name or any(marker in text for marker in markers)


def _is_permission_error(exc: Exception) -> bool:
    """Detecta errores de autorización al llamar la Files API."""
    name = type(exc).__name__.lower()
    text = str(exc).lower()
    markers = ("permission", "unauthorized", "forbidden", "access denied")
    return any(marker in name or marker in text for marker in markers)


class UcFilesClient:
    """Lista, descarga y sube archivos de un UC Volume."""

    def __init__(self, files_api: FilesApi | None = None) -> None:
        self._files_api = files_api

    def _api(self) -> FilesApi:
        if self._files_api is not None:
            return self._files_api
        try:
            from databricks.sdk import WorkspaceClient
        except ImportError as exc:
            raise UcVolumeError(
                "Falta databricks-sdk. En Databricks Apps esa librería es necesaria "
                "para leer y escribir el Volume."
            ) from exc
        try:
            workspace = WorkspaceClient()
        except Exception as exc:  # noqa: BLE001
            raise UcVolumeError(f"No se pudo autenticar contra Databricks: {exc}") from exc
        self._files_api = workspace.files
        return self._files_api

    def directory_exists(self, path: str | Path) -> bool:
        """Indica si el directorio remoto existe y es accesible."""
        remote = normalize_volume_path(path)
        try:
            self._api().get_directory_metadata(remote)
            return True
        except Exception as exc:  # noqa: BLE001
            if _is_not_found(exc):
                return False
            if _is_permission_error(exc):
                raise UcVolumeError(
                    f"No hay permiso para ver el Volume: {remote}. "
                    "Confirme READ/WRITE VOLUME y el recurso de la app."
                ) from exc
            raise UcVolumeError(f"No se pudo consultar el Volume {remote}: {exc}") from exc

    def list_directory(self, path: str | Path) -> list[VolumeEntry]:
        """Lista un directorio remoto. Devuelve una lista vacía si no hay entradas."""
        remote = normalize_volume_path(path)
        try:
            raw_entries = list(self._api().list_directory_contents(remote))
        except Exception as exc:  # noqa: BLE001
            if _is_not_found(exc):
                raise UcVolumeError(f"La carpeta del Volume no existe: {remote}") from exc
            if _is_permission_error(exc):
                raise UcVolumeError(
                    f"No hay permiso para listar el Volume: {remote}."
                ) from exc
            raise UcVolumeError(f"No se pudo listar {remote}: {exc}") from exc

        entries: list[VolumeEntry] = []
        for item in raw_entries:
            item_path = normalize_volume_path(getattr(item, "path", "") or "")
            name = str(getattr(item, "name", "") or Path(item_path).name)
            is_directory = bool(getattr(item, "is_directory", False))
            size_bytes = int(getattr(item, "file_size", 0) or 0)
            entries.append(
                VolumeEntry(
                    path=item_path,
                    name=name,
                    is_directory=is_directory,
                    size_bytes=size_bytes,
                )
            )
        entries.sort(key=lambda entry: entry.name.lower())
        return entries

    def walk(self, path: str | Path) -> list[VolumeEntry]:
        """Recorre un directorio remoto y devuelve archivos y subcarpetas."""
        pending = [normalize_volume_path(path)]
        found: list[VolumeEntry] = []
        while pending:
            current_batch = pending
            pending = []
            listed = _map_parallel(self.list_directory, current_batch)
            for entries in listed:
                for entry in entries:
                    found.append(entry)
                    if entry.is_directory:
                        pending.append(entry.path)
        found.sort(key=lambda entry: entry.path.lower())
        return found

    def ensure_directory(self, path: str | Path) -> None:
        """Crea el directorio remoto si todavía no existe."""
        remote = normalize_volume_path(path)
        if self.directory_exists(remote):
            return
        try:
            self._api().create_directory(remote)
        except Exception as exc:  # noqa: BLE001
            if self.directory_exists(remote):
                return
            raise UcVolumeError(f"No se pudo crear la carpeta del Volume: {remote}: {exc}") from exc

    def download_file(self, remote_path: str | Path, local_path: Path) -> None:
        """Descarga un archivo remoto hacia una ruta local."""
        remote = normalize_volume_path(remote_path)
        local_path.parent.mkdir(parents=True, exist_ok=True)
        try:
            response = self._api().download(remote)
            with local_path.open("wb") as handle:
                shutil.copyfileobj(response.contents, handle)
        except Exception as exc:  # noqa: BLE001
            raise UcVolumeError(f"No se pudo descargar {remote}: {exc}") from exc

    def upload_file(self, local_path: Path, remote_path: str | Path) -> None:
        """Sube un archivo local hacia el Volume, sobrescribiendo si ya existe."""
        remote = normalize_volume_path(remote_path)
        parent = str(Path(remote).parent).replace("\\", "/")
        if parent and parent != "/":
            self.ensure_directory(parent)
        try:
            with local_path.open("rb") as handle:
                self._api().upload(remote, handle, overwrite=True)
        except Exception as exc:  # noqa: BLE001
            raise UcVolumeError(f"No se pudo subir {local_path.name} a {remote}: {exc}") from exc
