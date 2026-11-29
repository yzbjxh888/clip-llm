"""恢复按钮 UI gates（2026-11-29 固化版）。

「全部恢复出厂提示词」按钮已移除；恢复统一走窗口底部的回转箭头按钮
（settingsReset）：恢复整个设置到固化的初始状态（spec/builtin_*.json），
但保留当前密钥/端点。本文件验证这一行为：

1. 提示词页不再出现「全部恢复出厂提示词」按钮。
2. 底部回转箭头（settingsReset）仍在，tooltip 说清"恢复初始设置、密钥保留"。
3. 回转箭头只重置内存草稿，不提前写盘、不碰真实用户配置。

offscreen 真实 dialog；无真实网络调用。
"""
import json
import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QDialogButtonBox, QPushButton  # noqa: E402
from clipllm02 import settings as settings_mod  # noqa: E402
from clipllm02.studio import config as config_mod  # noqa: E402
from clipllm02.studio.settings_dialog import SettingsDialog  # noqa: E402


def setUpModule():
    global _APP
    _APP = QApplication.instance() or QApplication([])


class _RestoreDialogCase(unittest.TestCase):
    def setUp(self):
        self._old_xdg = os.environ.get("XDG_CONFIG_HOME")
        self._tmp = tempfile.TemporaryDirectory()
        os.environ["XDG_CONFIG_HOME"] = self._tmp.name
        self.real_cfg = Path.home() / ".config" / "clip-llm02" / "settings.json"
        self.real_mtime = self.real_cfg.stat().st_mtime_ns if self.real_cfg.exists() else None
        data = settings_mod.load_defaults().as_dict()
        data.setdefault("route_prompts", {})["英语单词"] = "USER_ROUTE_PROMPT_v27"
        data["routes"]["英语单词"]["prompt"] = "USER_ROUTE_PROMPT_v27"
        self.dlg = SettingsDialog(settings_mod.Settings(data))

    def tearDown(self):
        self.dlg.close()
        self._tmp.cleanup()
        if self._old_xdg is None:
            os.environ.pop("XDG_CONFIG_HOME", None)
        else:
            os.environ["XDG_CONFIG_HOME"] = self._old_xdg

    def _assert_real_config_untouched(self):
        now = self.real_cfg.stat().st_mtime_ns if self.real_cfg.exists() else None
        self.assertEqual(now, self.real_mtime, "real user config was modified")


class TestRestoreButtonUi(_RestoreDialogCase):
    def test_no_factory_restore_button_on_prompts_page(self):
        """提示词页不再有「全部恢复出厂提示词」按钮。"""
        gone = self.dlg.findChild(QPushButton, "settingsRestoreFactoryPrompts")
        self.assertIsNone(gone, "「全部恢复出厂提示词」按钮应已移除")
        for btn in self.dlg.prompts_tab.widget().findChildren(QPushButton):
            self.assertNotIn("恢复出厂提示词", btn.text())

    def _reset_button(self):
        """底部回转箭头是 addButton 的自定义按钮，用 objectName 找。"""
        btn = self.dlg.findChild(QPushButton, "settingsReset")
        self.assertIsNotNone(btn, "底部回转箭头（重置）按钮应存在")
        return btn

    def test_footer_reset_button_exists_with_clear_tooltip(self):
        """底部回转箭头仍在，且 tooltip 讲清恢复初始设置、密钥保留。"""
        reset = self._reset_button()
        tip = reset.toolTip()
        self.assertIn("初始设置", tip)
        self.assertIn("密钥保留", tip)

    def test_reset_restores_draft_without_touching_real_config(self):
        """点回转箭头只重置内存草稿，不写盘、不碰真实用户配置。"""
        self._reset_button().click()
        cfg = config_mod.config_path()
        self.assertFalse(cfg.exists(), "reset 不应写盘")
        self._assert_real_config_untouched()


if __name__ == "__main__":
    unittest.main()
