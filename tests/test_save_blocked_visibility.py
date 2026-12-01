"""保存被拦下时，错误提示必须醒目且可观察；不改保存链。"""
import json
import os
import tempfile
import unittest
from unittest import mock

os.environ["QT_QPA_PLATFORM"] = "offscreen"

from PySide6.QtWidgets import QApplication, QDialog, QDialogButtonBox  # noqa: E402
from clipllm02 import load_defaults  # noqa: E402
from clipllm02.studio.config import config_path  # noqa: E402
from clipllm02.studio.settings_dialog import SettingsDialog  # noqa: E402
from clipllm02.studio.settings_skin import build_settings_skin_qss  # noqa: E402


def setUpModule():
    global _APP
    _APP = QApplication.instance() or QApplication([])


class TestBlockedHintVisible(unittest.TestCase):
    def setUp(self):
        self._old = os.environ.get("XDG_CONFIG_HOME")
        self._tmp = tempfile.TemporaryDirectory()
        os.environ["XDG_CONFIG_HOME"] = self._tmp.name
        self.dlg = SettingsDialog(load_defaults())

    def tearDown(self):
        self.dlg.close()
        self._tmp.cleanup()
        if self._old is None:
            os.environ.pop("XDG_CONFIG_HOME", None)
        else:
            os.environ["XDG_CONFIG_HOME"] = self._old

    def _ok(self):
        return self.dlg.findChild(QDialogButtonBox).button(QDialogButtonBox.Ok)

    def test_invalid_category_blocks_with_visible_error_and_no_write(self):
        obj = json.loads(self.dlg.decision_model_json_edit.toPlainText())
        obj["诊断空描述"] = ""
        self.dlg.decision_model_json_edit.setPlainText(
            json.dumps(obj, ensure_ascii=False))
        self._ok().click()
        self.assertNotEqual(self.dlg.result(), QDialog.Accepted)
        self.assertIn("⚠", self.dlg.status_hint.text())
        self.assertEqual(self.dlg.status_hint.property("tone"), "error")
        self.assertFalse(self.dlg.status_hint.isHidden())
        self.assertFalse(config_path().exists())

    def test_flag_blocked_activates_window(self):
        with mock.patch.object(self.dlg, "raise_") as up, \
             mock.patch.object(self.dlg, "activateWindow") as act:
            self.dlg._flag_blocked("⚠ 测试")
        up.assert_called_once_with()
        act.assert_called_once_with()
        self.assertEqual(self.dlg.status_hint.text(), "⚠ 测试")

    def test_error_qss_is_prominent(self):
        qss = build_settings_skin_qss(False)
        self.assertIn('QLabel#statusHint[tone="error"]', qss)
        block = qss.split('QLabel#statusHint[tone="error"]', 1)[1].split('}', 1)[0]
        self.assertIn("font-weight:700", block)
        self.assertIn("min-height:34px", block)
        self.assertIn("border:2px", block)

    def test_valid_edit_still_accepts_and_clears_hint(self):
        obj = json.loads(self.dlg.decision_model_json_edit.toPlainText())
        obj["诊断新类别"] = "用于回归测试"
        self.dlg.decision_model_json_edit.setPlainText(
            json.dumps(obj, ensure_ascii=False))
        self._ok().click()
        self.assertEqual(self.dlg.result(), QDialog.Accepted)
        self.assertEqual(self.dlg.status_hint.text(), "")
        disk = json.loads(config_path().read_text(encoding="utf-8"))
        self.assertIn("诊断新类别", disk["decision_model_categories"])


    def test_apply_button_saves_without_closing(self):
        obj = json.loads(self.dlg.decision_model_json_edit.toPlainText())
        obj["应用按钮新类别"] = "软盘只保存不关窗"
        self.dlg.decision_model_json_edit.setPlainText(
            json.dumps(obj, ensure_ascii=False))
        apply = self.dlg.findChild(QDialogButtonBox).button(
            QDialogButtonBox.Apply)
        self.assertEqual(apply.toolTip(), "保存设置（不关闭）")
        apply.click()
        self.assertNotEqual(self.dlg.result(), QDialog.Accepted,
                            "软盘不得关闭窗口")
        disk = json.loads(config_path().read_text(encoding="utf-8"))
        self.assertIn("应用按钮新类别", disk["decision_model_categories"])


if __name__ == "__main__":
    unittest.main()
