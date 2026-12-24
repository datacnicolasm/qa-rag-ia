"""Pruebas de prioridad de entorno y detección Local vs Databricks."""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.config import ConfigError, is_databricks_env, load_config, resolve_app_path


ENV_KEYS = (
    "APP_ENV",
    "INPUT_DIR",
    "OUTPUT_DIR",
    "VOLUME_PATH",
    "LLM_MODEL",
    "DATABRICKS_RUNTIME_VERSION",
    "DATABRICKS_HOST",
)


class ConfigEnvTests(unittest.TestCase):
    def setUp(self) -> None:
        self._original = {key: os.environ.get(key) for key in ENV_KEYS}
        for key in ENV_KEYS:
            os.environ.pop(key, None)

    def tearDown(self) -> None:
        for key in ENV_KEYS:
            original = self._original[key]
            if original is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = original

    def _project(self, tmp: str, dotenv: str | None = None) -> Path:
        root = Path(tmp)
        config_path = root / "config.yaml"
        config_path.write_text((ROOT / "config.yaml").read_text(encoding="utf-8"), encoding="utf-8")
        if dotenv is not None:
            (root / ".env").write_text(dotenv, encoding="utf-8")
        return config_path

    def test_os_env_overrides_dotenv_and_yaml(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            config_path = self._project(
                tmp,
                "APP_ENV=local\nINPUT_DIR=desde_dotenv\nOUTPUT_DIR=salida_dotenv\n",
            )
            os.environ["INPUT_DIR"] = "desde_sistema"
            os.environ["OUTPUT_DIR"] = "salida_sistema"
            config = load_config(config_path)
            self.assertEqual(config["paths"]["input_dir"], "desde_sistema")
            self.assertEqual(config["paths"]["output_dir"], "salida_sistema")

    def test_dotenv_overrides_yaml_when_os_is_empty(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            config_path = self._project(
                tmp,
                "APP_ENV=local\nINPUT_DIR=desde_dotenv\nOUTPUT_DIR=salida_dotenv\n",
            )
            config = load_config(config_path)
            self.assertEqual(config["paths"]["input_dir"], "desde_dotenv")
            self.assertEqual(config["paths"]["output_dir"], "salida_dotenv")
            self.assertFalse(is_databricks_env(config))

    def test_yaml_defaults_when_no_env(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            config = load_config(self._project(tmp))
            self.assertEqual(config["paths"]["input_dir"], "archivos")
            self.assertEqual(config["paths"]["output_dir"], "evidencias")
            self.assertFalse(config["_input_dir_from_env"])
            self.assertFalse(config["_output_dir_from_env"])
            self.assertIsNone(config["llm"]["model"])

    def test_dotenv_does_not_override_existing_os_var(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            config_path = self._project(tmp, "INPUT_DIR=desde_dotenv\n")
            os.environ["INPUT_DIR"] = "desde_sistema"
            load_config(config_path)
            self.assertEqual(os.environ["INPUT_DIR"], "desde_sistema")

    def test_app_env_overrides_autodetection(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            config_path = self._project(tmp)
            os.environ["APP_ENV"] = "local"
            os.environ["INPUT_DIR"] = "/Volumes/catalogo/esquema/volumen/archivos"
            local_config = load_config(config_path)
            self.assertFalse(is_databricks_env(local_config))

            os.environ["APP_ENV"] = "databricks"
            os.environ["INPUT_DIR"] = "archivos"
            databricks_config = load_config(config_path)
            self.assertTrue(is_databricks_env(databricks_config))

    def test_detects_databricks_from_runtime_or_volumes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            config_path = self._project(tmp)
            os.environ["DATABRICKS_RUNTIME_VERSION"] = "15.4"
            runtime_config = load_config(config_path)
            self.assertTrue(is_databricks_env(runtime_config))

        os.environ.pop("DATABRICKS_RUNTIME_VERSION", None)
        with tempfile.TemporaryDirectory() as tmp:
            config_path = self._project(tmp)
            os.environ["INPUT_DIR"] = "/Volumes/catalogo/esquema/volumen/archivos"
            volumes_config = load_config(config_path)
            self.assertTrue(is_databricks_env(volumes_config))
            self.assertTrue(volumes_config["_input_dir_from_env"])

    def test_databricks_does_not_load_dotenv(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            config_path = self._project(tmp, "INPUT_DIR=desde_dotenv\n")
            os.environ["APP_ENV"] = "databricks"
            config = load_config(config_path)
            self.assertEqual(config["paths"]["input_dir"], "archivos")
            self.assertFalse(config["_input_dir_from_env"])

    def test_invalid_app_env_raises(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            os.environ["APP_ENV"] = "staging"
            with self.assertRaises(ConfigError):
                load_config(self._project(tmp))

    def test_volume_path_builds_input_and_output_subdirs(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            os.environ["VOLUME_PATH"] = "/Volumes/catalogo/esquema/volumen"
            config = load_config(self._project(tmp))
            self.assertEqual(config["paths"]["input_dir"], "/Volumes/catalogo/esquema/volumen/archivos")
            self.assertEqual(config["paths"]["output_dir"], "/Volumes/catalogo/esquema/volumen/evidencias")
            self.assertEqual(config["_volume_path"], "/Volumes/catalogo/esquema/volumen")
            self.assertTrue(is_databricks_env(config))

    def test_llm_model_from_os_env(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            os.environ["LLM_MODEL"] = "catalogo.esquema.openjev"
            config = load_config(self._project(tmp))
            self.assertEqual(config["llm"]["model"], "catalogo.esquema.openjev")

    def test_llm_model_from_dotenv_when_os_is_empty(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            config_path = self._project(tmp, "APP_ENV=local\nLLM_MODEL=modelo_local\n")
            config = load_config(config_path)
            self.assertEqual(config["llm"]["model"], "modelo_local")

    def test_blank_llm_model_stays_none(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            os.environ["LLM_MODEL"] = "   "
            config = load_config(self._project(tmp))
            self.assertIsNone(config["llm"]["model"])

    def test_resolve_app_path_keeps_volumes_absolute(self) -> None:
        root = Path("/tmp/proyecto")
        absolute = resolve_app_path("/Volumes/catalogo/esquema/in", root)
        relative = resolve_app_path("archivos", root)
        self.assertEqual(absolute, Path("/Volumes/catalogo/esquema/in"))
        self.assertEqual(relative, root / "archivos")


if __name__ == "__main__":
    unittest.main()
