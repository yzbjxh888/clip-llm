"""Ticket 20 gates: 软盘 saves without closing; 勾 saves and closes.

The critical assertion is that the 软盘 path emits `applied` with a payload that
matches what `save_config` wrote to disk — the "保存没生效" regression guard.

Offscreen Qt, one QApplication, temporary XDG_CONFIG_HOME.
"""
import json
import os
import tempfile
import unittest

os.environ["QT_QPA_PLATFORM"] = "offscreen"

from PySide6.QtWidgets import QApplication, QDialog, QDialogButtonBox  # noqa: E402

from clipllm02 import load_defaults  # noqa: E402
from clipllm02.studio import config as config_mod  # noqa: E402
from clipllm02.studio.settings_dialog import SettingsDialog  # noqa: E402

LABEL = "T20_软盘专属标签"


def setUpModule():
    global _APP
    _APP = QApplication.instance() or QApplication([])


class _ButtonCase(unittest.TestCase):
    def setUp(self):
        self._old_xdg = os.environ.get("XDG_CONFIG_HOME")
        self._tmp = tempfile.TemporaryDirectory()
        os.environ["XDG_CONFIG_HOME"] = self._tmp.name
        self.dlg = SettingsDialog(load_defaults())
        self.dlg.show()
        self.box = self.dlg.findChild(QDialogButtonBox)
        self.route_id = next(iter(self.dlg.data["routes"]))
        self.dlg.data["routes"][self.route_id]["label"] = LABEL

    def tearDown(self):
        self.dlg.close()
        self._tmp.cleanup()
        if self._old_xdg is None:
            os.environ.pop("XDG_CONFIG_HOME", None)
        else:
            os.environ["XDG_CONFIG_HOME"] = self._old_xdg

    def _apply_button(self):
        return self.box.button(QDialogButtonBox.Apply)

    def _ok_button(self):
        return self.box.button(QDialogButtonBox.Ok)

    def _disk(self):
        path = config_mod.config_path()
        self.assertTrue(path.exists(), "软盘必须写盘")
        return json.loads(path.read_text(encoding="utf-8"))


class TestApplySavesWithoutClosing(_ButtonCase):
    """RED gates: new 软盘 contract."""

    def test_apply_tooltip_reflects_no_close_behavior(self):
        self.assertEqual(self._apply_button().toolTip(), "保存设置（不关闭）")

    def test_apply_saves_emits_snapshot_and_keeps_window_open(self):
        captured = []
        self.dlg.applied.connect(lambda payload: captured.append(payload))
        self._apply_button().click()

        self.assertNotEqual(self.dlg.result(), QDialog.Accepted,
                            "软盘点后窗口不得关闭")
        self.assertEqual(len(captured), 1, "软盘必须发出 applied 一次")
        disk = self._disk()
        self.assertEqual(disk["routes"][self.route_id]["label"], LABEL,
                         "磁盘必须拿到软盘保存的值")
        # save_config 会补 config_version 等元数据；回传快照必须是磁盘内容的子集
        for key, value in captured[0].items():
            self.assertEqual(disk.get(key), value,
                             f"applied 回传的 {key} 与磁盘不一致")
        self.assertEqual(captured[0]["routes"][self.route_id]["label"], LABEL)


class TestUnchangedChains(_ButtonCase):
    """GREEN at RED by design."""

    def test_ok_button_still_saves_and_closes(self):
        captured = []
        self.dlg.applied.connect(lambda payload: captured.append(payload))
        self._ok_button().click()
        self.assertEqual(self.dlg.result(), QDialog.Accepted)
        self.assertEqual(len(captured), 1)
        disk = self._disk()
        self.assertEqual(disk["routes"][self.route_id]["label"], LABEL)
        for key, value in captured[0].items():
            self.assertEqual(disk.get(key), value,
                             f"applied 回传的 {key} 与磁盘不一致")

    def test_invalid_json_blocks_apply_without_emit_or_disk(self):
        self.dlg.decision_model_json_edit.setPlainText("{ 这不是合法 JSON")
        captured = []
        self.dlg.applied.connect(lambda payload: captured.append(payload))
        self._apply_button().click()
        self.assertFalse(config_mod.config_path().exists(),
                         "校验失败时软盘也不得写盘")
        self.assertEqual(captured, [], "校验失败时不得发 applied")
        self.assertIn("⚠", self.dlg.status_hint.text())

    def test_ok_tooltip_unchanged(self):
        self.assertEqual(self._ok_button().toolTip(), "保存设置")


if __name__ == "__main__":
    unittest.main()
