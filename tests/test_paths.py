"""统一路径解析：XDG 变量与空值回退的单一事实源。"""
from __future__ import annotations

import os
import unittest
from pathlib import Path
from unittest.mock import patch

from clipllm02.paths import APP_DIR, cache_root, config_root, data_root
from clipllm02.studio.config import config_path
from clipllm02.studio.library import library_root


class TestPaths(unittest.TestCase):
    def test_xdg_roots(self) -> None:
        env = {
            "XDG_CONFIG_HOME": "/tmp/clip-cfg",
            "XDG_DATA_HOME": "/tmp/clip-data",
            "XDG_CACHE_HOME": "/tmp/clip-cache",
        }
        with patch.dict(os.environ, env):
            self.assertEqual(config_root(), Path("/tmp/clip-cfg") / APP_DIR)
            self.assertEqual(data_root(), Path("/tmp/clip-data") / APP_DIR)
            self.assertEqual(cache_root(), Path("/tmp/clip-cache") / APP_DIR)

    def test_empty_xdg_value_falls_back(self) -> None:
        with patch.dict(os.environ, {"XDG_CACHE_HOME": ""}):
            self.assertEqual(cache_root(), Path.home() / ".cache" / APP_DIR)

    def test_config_path_delegates_to_config_root(self) -> None:
        with patch.dict(os.environ, {"XDG_CONFIG_HOME": "/tmp/clip-cfg2"}):
            self.assertEqual(config_path(), config_root() / "settings.json")

    def test_library_root_uses_data_root(self) -> None:
        with patch.dict(os.environ, {"XDG_DATA_HOME": "/tmp/clip-data2"}):
            self.assertEqual(library_root({}), data_root() / "library")
        self.assertEqual(
            library_root({"desktop_library_dir": " ~/notes "}),
            Path("~/notes").expanduser(),
        )


if __name__ == "__main__":
    unittest.main()
