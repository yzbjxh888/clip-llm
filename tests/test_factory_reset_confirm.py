"""Ticket 09 RED gates: factory reset with second confirmation.

The shared cardConfirm dialog from ticket 04 is reused. Credential values are
compared by hash only — they are never printed. Frozen spec/loader untouched.
"""

import copy
import hashlib
import json
import os
import tempfile
import unittest

os.environ["QT_QPA_PLATFORM"] = "offscreen"

from PySide6.QtWidgets import (  # noqa: E402
    QApplication, QDialog, QDialogButtonBox, QLabel, QPushButton, QWidget,
)

from clipllm02 import load_defaults  # noqa: E402
from clipllm02.studio.config import config_path  # noqa: E402
from clipllm02.studio.settings_dialog import SettingsDialog  # noqa: E402


CUSTOM_CATEGORY = "zz自定义类别"
CUSTOM_FIELD = "zz_custom_field"
SECRET = "zz-key-do-not-print-12345"
ENDPOINT = "https://zz-endpoint.invalid/v1"


def setUpModule():
    global _APP
    _APP = QApplication.instance() or QApplication([])


class TestFactoryResetConfirm(unittest.TestCase):
    def setUp(self):
        self._old_config_home = os.environ.get("XDG_CONFIG_HOME")
        self._tmp = tempfile.TemporaryDirectory()
        os.environ["XDG_CONFIG_HOME"] = self._tmp.name
        self.dlg = SettingsDialog(load_defaults())
        self.factory = load_defaults().as_dict()
        self.dlg.data["decision_model_categories"][CUSTOM_CATEGORY] = "自定义判别"
        self.dlg.data["routes"][CUSTOM_CATEGORY] = copy.deepcopy(
            self.dlg.data["routes"]["中文词语"])
        self.dlg.data["routes"]["中文词语"]["fields"].append(CUSTOM_FIELD)
        self.dlg.data["routes"]["中文词语"]["sections"][CUSTOM_FIELD] = (
            "【自定义字段】读者问：自定义问题？")
        self.dlg.data["removed_decision_categories"] = ["英语单词"]
        self.dlg.data["main_model_config"]["main_model_key"] = SECRET
        self.dlg.data["main_model_config"]["main_model_api_url"] = ENDPOINT
        self.snapshot = copy.deepcopy(self.dlg.data)

    def tearDown(self):
        self.dlg.close()
        self._tmp.cleanup()
        if self._old_config_home is None:
            os.environ.pop("XDG_CONFIG_HOME", None)
        else:
            os.environ["XDG_CONFIG_HOME"] = self._old_config_home

    def _reset_button(self):
        button = self.dlg.findChild(QPushButton, "settingsReset")
        self.assertIsNotNone(button, "missing bottom reset button")
        return button

    def _open_confirm(self):
        self._reset_button().click()
        dialog = self.dlg.findChild(QDialog, "cardConfirm")
        self.assertIsNotNone(dialog, "factory reset has no second confirmation")
        return dialog

    def _confirm_button(self, dialog, which):
        buttons = dialog.findChild(QDialogButtonBox)
        self.assertIsNotNone(buttons, "confirm dialog has no button box")
        return buttons.button(which)

    def _digest(self, value):
        return hashlib.sha256(str(value).encode("utf-8")).hexdigest()

    def test_confirm_lists_factory_scope_and_custom_counts(self):
        dialog = self._open_confirm()
        body = dialog.findChild(QLabel, "cardConfirmText")
        self.assertIsNotNone(body, "confirm dialog has no body text")
        text = body.text()
        self.assertIn("将清除全部自定义类别与字段，回到出厂 10 类", text)
        self.assertIn("模型密钥与接口地址保留", text)
        self.assertIn("自定义类别 1 个", text)
        self.assertIn("自定义字段 1 个", text)

    def test_cancel_is_zero_change_and_restores_cards(self):
        dialog = self._open_confirm()
        self.assertFalse(self.dlg.category_cards.isEnabled())
        self.assertFalse(self.dlg.field_cards.isEnabled())
        self._confirm_button(dialog, QDialogButtonBox.Cancel).click()
        self.assertTrue(self.dlg.category_cards.isEnabled())
        self.assertTrue(self.dlg.field_cards.isEnabled())
        self.assertEqual(self.dlg.data, self.snapshot)
        self.assertFalse(config_path().exists())

    def test_confirm_restores_factory_categories_and_clears_custom_data(self):
        dialog = self._open_confirm()
        self._confirm_button(dialog, QDialogButtonBox.Ok).click()
        data = self.dlg.data
        self.assertEqual(len(data["decision_model_categories"]), 10)
        self.assertEqual(set(data["decision_model_categories"]),
                         set(self.factory["decision_model_categories"]))
        self.assertNotIn(CUSTOM_CATEGORY, data["routes"])
        fields = data["routes"]["中文词语"]["fields"]
        self.assertNotIn(CUSTOM_FIELD, fields)
        self.assertNotIn(CUSTOM_FIELD, data["routes"]["中文词语"]["sections"])
        self.assertNotIn("英语单词", data.get("removed_decision_categories") or [])

    def test_confirm_preserves_credentials_by_hash(self):
        key_hash = self._digest(SECRET)
        endpoint_hash = self._digest(ENDPOINT)
        dialog = self._open_confirm()
        self._confirm_button(dialog, QDialogButtonBox.Ok).click()
        cfg = self.dlg.data["main_model_config"]
        self.assertEqual(self._digest(cfg.get("main_model_key")), key_hash)
        self.assertEqual(self._digest(cfg.get("main_model_api_url")),
                         endpoint_hash)

    def test_confirm_rebuilds_ui_to_default_state(self):
        dialog = self._open_confirm()
        self._confirm_button(dialog, QDialogButtonBox.Ok).click()
        cards = self.dlg.findChildren(QWidget, "categoryCard")
        self.assertEqual(len(cards), 10)
        self.assertEqual(
            sorted(card.property("categoryId") for card in cards),
            sorted(self.factory["decision_model_categories"]))
        idx = self.dlg.route_combo.findData("中文词语")
        self.assertGreaterEqual(idx, 0)
        self.dlg.route_combo.setCurrentIndex(idx)
        field_cards = self.dlg.findChildren(QWidget, "fieldCard")
        self.assertEqual(len(field_cards),
                         len(self.dlg.data["routes"]["中文词语"]["fields"]))
        warning = self.dlg.findChild(QLabel, "categoryCardWarning")
        self.assertEqual(warning.text(), "")
        field_warning = self.dlg.findChild(QLabel, "fieldWarning")
        self.assertEqual(field_warning.text(), "")
        self.assertNotIn("⚠", self.dlg.status_hint.text())

    def test_reset_does_not_write_disk_until_global_ok(self):
        dialog = self._open_confirm()
        self._confirm_button(dialog, QDialogButtonBox.Ok).click()
        self.assertFalse(config_path().exists())
        buttons = self.dlg.findChild(QDialogButtonBox)
        buttons.button(QDialogButtonBox.Ok).click()
        disk = json.loads(config_path().read_text(encoding="utf-8"))
        self.assertNotIn(CUSTOM_CATEGORY, disk["decision_model_categories"])
        self.assertNotIn(CUSTOM_FIELD, disk["routes"]["中文词语"]["fields"])
        self.assertEqual(self._digest(
            disk["main_model_config"].get("main_model_key")),
            self._digest(SECRET))
