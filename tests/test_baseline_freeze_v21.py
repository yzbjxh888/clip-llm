"""Ticket 21 gates: freeze tuned config as factory baseline, keep credentials.

Credential values are never printed; they are compared by SHA-256 and scanned
by their first-8-char prefixes. Real user config is read-only here.

Offscreen Qt, one QApplication, temporary XDG_CONFIG_HOME for dialog tests.
"""
import hashlib
import json
import os
import tempfile
import unittest
from pathlib import Path

os.environ["QT_QPA_PLATFORM"] = "offscreen"

from PySide6.QtWidgets import (  # noqa: E402
    QApplication, QDialog, QDialogButtonBox, QPushButton,
)

from clipllm02 import load_defaults  # noqa: E402
from clipllm02.studio.settings_dialog import SettingsDialog  # noqa: E402

SPEC = Path(__file__).resolve().parents[1] / "spec" / "builtin_settings.json"
REAL_CFG = Path.home() / ".config" / "clip-llm02" / "settings.json"
POLLUTED = "T21_POLLUTED_PROMPT"


def setUpModule():
    global _APP
    _APP = QApplication.instance() or QApplication([])


def _digest(value):
    return hashlib.sha256(str(value or "").encode("utf-8")).hexdigest()


CREDENTIAL_FIELDS = (
    ("main_model_key", "main_model_config"),
    ("main_model_api_url", "main_model_config"),
    ("main_model_key", "decision_model_config"),
    ("main_model_api_url", "decision_model_config"),
    ("desktop_api_key", None), ("desktop_api_url", None),
    ("desktop_vision_api_key", None), ("desktop_vision_api_url", None),
)


def _credential_table():
    return CREDENTIAL_FIELDS


def _cred_value(data, key, section):
    holder = (data.get(section) or {}) if section else data
    return holder.get(key)


class TestFrozenBaseline(unittest.TestCase):
    """RED gates: new factory shape."""

    def test_factory_has_ten_categories_eleven_routes_forty_one_intents(self):
        factory = load_defaults().as_dict()
        self.assertEqual(len(factory["decision_model_categories"]), 10)
        self.assertIn("代码", factory["decision_model_categories"])
        self.assertEqual(len(factory["routes"]), 11)
        self.assertEqual(len(factory.get("intents") or []), 41)

    def test_factory_tombstone_has_no_code(self):
        factory = load_defaults().as_dict()
        self.assertNotIn("代码", factory.get("removed_decision_categories") or [])

    def test_spec_has_no_real_credential_prefix(self):
        blob = SPEC.read_text(encoding="utf-8")
        real = json.loads(REAL_CFG.read_text(encoding="utf-8"))
        for key, section in _credential_table():
            value = _cred_value(real, key, section)
            if not value or len(str(value)) < 8:
                continue
            text = str(value)
            prefix = text.split("://", 1)[1][:8] if "://" in text else text[:8]
            self.assertNotIn(prefix, blob,
                             "出厂 spec 泄漏了真实凭据前缀")


class TestResetEndToEnd(unittest.TestCase):
    def setUp(self):
        self._old_xdg = os.environ.get("XDG_CONFIG_HOME")
        self._tmp = tempfile.TemporaryDirectory()
        os.environ["XDG_CONFIG_HOME"] = self._tmp.name
        self.dlg = SettingsDialog(load_defaults())

    def tearDown(self):
        self.dlg.close()
        self._tmp.cleanup()
        if self._old_xdg is None:
            os.environ.pop("XDG_CONFIG_HOME", None)
        else:
            os.environ["XDG_CONFIG_HOME"] = self._old_xdg

    def _do_reset(self):
        button = self.dlg.findChild(QPushButton, "settingsReset")
        self.assertIsNotNone(button, "夹具：恢复初始按钮还在")
        button.click()
        dialog = self.dlg.findChild(QDialog, "cardConfirm")
        self.assertIsNotNone(dialog, "夹具：二次确认还在")
        dialog.findChild(QDialogButtonBox).button(QDialogButtonBox.Ok).click()

    def test_reset_restores_tuned_shape(self):
        """RED: old spec restores 10 classes / 0 intents, not the tuned shape."""
        self.dlg.data["routes"]["英语单词"]["prompt"] = POLLUTED
        self._do_reset()
        data = self.dlg.data
        self.assertNotEqual(data["routes"]["英语单词"]["prompt"], POLLUTED,
                            "恢复后提示词必须回到固件值")
        self.assertEqual(len(data["intents"]), 41)
        self.assertIn("代码", data["decision_model_categories"])
        self.assertEqual(len(data["decision_model_categories"]), 10)

    def test_reset_preserves_every_credential_field(self):
        # 固件里这些字段为空；先给每个字段一个可辨认的假值，避免「空==空」的虚假绿
        for key, section in _credential_table():
            holder = self.dlg.data.setdefault(section, {}) if section else self.dlg.data
            holder[key] = "T21-CRED-" + key
        expected = {k: _digest(_cred_value(self.dlg.data, k, s))
                    for k, s in _credential_table()}
        self._do_reset()
        for key, section in _credential_table():
            got = _digest(_cred_value(self.dlg.data, key, section))
            self.assertEqual(got, expected[key],
                             f"恢复初始后凭据字段 {key} 不得被清空")

    def test_credential_table_covers_all_credential_like_fields(self):
        from clipllm02.studio.settings_dialog import SettingsDialog as SD
        table = {(k, s) for k, s in SD._RESET_KEEP_CREDENTIALS}
        names = {k for k, _ in table}
        for required in ("main_model_key", "main_model_api_url",
                         "desktop_api_key", "desktop_api_url",
                         "desktop_vision_api_key", "desktop_vision_api_url"):
            self.assertIn(required, names)


if __name__ == "__main__":
    unittest.main()
