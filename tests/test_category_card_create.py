"""Ticket 02 RED gates: intercept-page category card creation.

Contract .factory/02-contract/category-field-cards.md §1/§3/§5:
a visible ＋新增类别 button, local gates before any write, ⚠ kept visible on
Blocked, cancel is zero-change, and only the global 确定 writes disk.
"""

import copy
import json
import os
import tempfile
import unittest

os.environ["QT_QPA_PLATFORM"] = "offscreen"

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtWidgets import (  # noqa: E402
    QApplication, QDialog, QDialogButtonBox, QLabel, QLineEdit, QPushButton, QWidget,
)

from clipllm02 import load_defaults  # noqa: E402
from clipllm02.studio.config import config_path  # noqa: E402
from clipllm02.studio.settings_dialog import SettingsDialog  # noqa: E402


NEW_NAME = "zz类别卡ZZ"
NEW_DESC = "zz判别描述ZZ"


def setUpModule():
    global _APP
    _APP = QApplication.instance() or QApplication([])


class TestCategoryCardCreate(unittest.TestCase):
    def setUp(self):
        self._old_config_home = os.environ.get("XDG_CONFIG_HOME")
        self._tmp = tempfile.TemporaryDirectory()
        os.environ["XDG_CONFIG_HOME"] = self._tmp.name
        self.dlg = SettingsDialog(load_defaults())
        self.snapshot = copy.deepcopy(self.dlg.data)

    def tearDown(self):
        self.dlg.close()
        self._tmp.cleanup()
        if self._old_config_home is None:
            os.environ.pop("XDG_CONFIG_HOME", None)
        else:
            os.environ["XDG_CONFIG_HOME"] = self._old_config_home

    def _button(self, object_name):
        button = self.dlg.findChild(QPushButton, object_name)
        self.assertIsNotNone(button, f"missing button: {object_name}")
        return button

    def _field(self, object_name):
        field = self.dlg.findChild(QLineEdit, object_name)
        self.assertIsNotNone(field, f"missing field: {object_name}")
        return field

    def _warning(self):
        label = self.dlg.findChild(QLabel, "categoryCardWarning")
        self.assertIsNotNone(label, "missing persistent category-card warning")
        return label

    def _cards(self):
        return self.dlg.findChildren(QWidget, "categoryCard")

    def _open_editor(self):
        self._button("addCategoryButton").click()
        return self._button("categoryCardOk")

    def _fill(self, name, description):
        self._field("categoryNameEdit").setText(name)
        self._field("categoryDescriptionEdit").setText(description)

    def _counts(self):
        return {
            "categories": len(self.dlg.data["decision_model_categories"]),
            "routes": len(self.dlg.data["routes"]),
            "prompts": len(self.dlg.data["route_prompts"]),
            "intents": len(self.dlg.data["intents"]),
        }

    def test_add_button_visible_and_enabled_in_default_state(self):
        button = self._button("addCategoryButton")
        self.assertEqual(button.text(), "＋ 新增类别")
        self.assertTrue(button.isEnabled())
        self.assertFalse(button.isHidden())

    def test_existing_categories_render_as_cards(self):
        expected = len(self.dlg.data["decision_model_categories"])
        self.assertEqual(len(self._cards()), expected)
        self.assertEqual(expected, 10, "factory spec has ten categories")

    def test_empty_name_shows_warning_without_writing(self):
        ok = self._open_editor()
        self._fill("", "描述")
        ok.click()
        self.assertIn("⚠", self._warning().text())
        self.assertIn("类别名不能为空", self._warning().text())
        self.assertFalse(self._warning().isHidden())
        self.assertEqual(self.dlg.data, self.snapshot)
        self.assertEqual(len(self._cards()), 10)
        self.assertFalse(config_path().exists())

    def test_duplicate_name_shows_warning_without_writing(self):
        ok = self._open_editor()
        self._fill("英语单词", "重复名")
        ok.click()
        self.assertIn("类别名重复", self._warning().text())
        self.assertEqual(self.dlg.data, self.snapshot)

    def test_empty_description_shows_warning_without_writing(self):
        ok = self._open_editor()
        self._fill("zz别名字段ZZ", "   ")
        ok.click()
        self.assertIn("判别描述不能为空", self._warning().text())
        self.assertEqual(self.dlg.data, self.snapshot)

    def test_text_typing_alone_never_changes_data(self):
        self._open_editor()
        self._fill(NEW_NAME, NEW_DESC)
        self.assertEqual(self.dlg.data, self.snapshot,
                         "textChanged must only mark dirty, never mutate data")

    def test_cancel_is_zero_change(self):
        self._open_editor()
        self._fill(NEW_NAME, NEW_DESC)
        self._button("categoryCardCancel").click()
        self.assertEqual(self.dlg.data, self.snapshot)
        self.assertEqual(len(self._cards()), 10)
        self.assertTrue(self._field("categoryNameEdit").text() == "")

    def test_confirm_updates_memory_and_derives_all_four_counts(self):
        before = self._counts()
        ok = self._open_editor()
        self._fill(NEW_NAME, NEW_DESC)
        ok.click()
        after = self._counts()
        for key in ("categories", "routes", "prompts", "intents"):
            self.assertEqual(after[key], before[key] + 1,
                             f"{key} did not derive +1 card")
        self.assertEqual(
            self.dlg.data["decision_model_categories"][NEW_NAME], NEW_DESC)
        cards = self._cards()
        self.assertEqual(len(cards), 11)
        texts = [label.text() for card in cards
                 for label in card.findChildren(QLabel)]
        self.assertIn(NEW_NAME, texts)
        self.assertIn(NEW_DESC, texts)
        self.assertEqual(self._warning().text(), "")

    def test_confirm_does_not_write_disk_until_global_ok(self):
        ok = self._open_editor()
        self._fill(NEW_NAME, NEW_DESC)
        ok.click()
        self.assertFalse(config_path().exists(),
                         "card 确定 only updates the in-memory draft")
        buttons = self.dlg.findChild(QDialogButtonBox)
        buttons.button(QDialogButtonBox.Ok).click()
        self.assertEqual(self.dlg.result(), QDialog.Accepted)
        disk = json.loads(config_path().read_text(encoding="utf-8"))
        self.assertEqual(disk["decision_model_categories"][NEW_NAME], NEW_DESC)
        self.assertEqual(len(disk["routes"]), len(self.snapshot["routes"]) + 1)
        self.assertEqual(len(disk["route_prompts"]),
                         len(self.snapshot["route_prompts"]) + 1)
        self.assertEqual(len(disk["intents"]), len(self.snapshot["intents"]) + 1)

    def test_card_is_tab_focusable(self):
        cards = self._cards()
        self.assertTrue(cards, "no category cards rendered")
        card = cards[0]
        self.assertTrue(card.focusPolicy() & Qt.StrongFocus
                        or card.focusPolicy() & Qt.TabFocus,
                        "category card must be keyboard reachable")
