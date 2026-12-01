"""Ticket 03 RED gates: editing a category card's name and description.

Contract .factory/02-contract/category-field-cards.md §2/§3/§7:
edit goes through local gates before any write, cancel is zero-change, and a
rename must not leave the old id in the derived route/query-method labels.
"""

import copy
import json
import os
import tempfile
import unittest

os.environ["QT_QPA_PLATFORM"] = "offscreen"

from PySide6.QtWidgets import (  # noqa: E402
    QApplication, QDialog, QDialogButtonBox, QLabel, QLineEdit, QPushButton,
    QWidget,
)

from clipllm02 import load_defaults, load_settings  # noqa: E402
from clipllm02.studio.config import config_path  # noqa: E402
from clipllm02.studio.settings_dialog import SettingsDialog  # noqa: E402


NEW_NAME = "zz改名后ZZ"
NEW_DESC = "zz改后判别ZZ"
SEED_NAME = "zz待改名ZZ"
SEED_DESC = "zz原始判别ZZ"


def setUpModule():
    global _APP
    _APP = QApplication.instance() or QApplication([])


class TestCategoryCardEdit(unittest.TestCase):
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

    def _button(self, name):
        button = self.dlg.findChild(QPushButton, name)
        self.assertIsNotNone(button, f"missing button: {name}")
        return button

    def _field(self, name):
        field = self.dlg.findChild(QLineEdit, name)
        self.assertIsNotNone(field, f"missing field: {name}")
        return field

    def _warning(self):
        label = self.dlg.findChild(QLabel, "categoryCardWarning")
        self.assertIsNotNone(label, "missing category warning label")
        return label

    def _cards(self):
        return self.dlg.findChildren(QWidget, "categoryCard")

    def _card_for(self, category_id):
        matches = [card for card in self._cards()
                   if card.property("categoryId") == category_id]
        self.assertTrue(matches, f"no card for {category_id}")
        return matches[0]

    def _edit_button(self, category_id):
        button = self._card_for(category_id).findChild(
            QPushButton, "categoryCardEdit")
        self.assertIsNotNone(button, f"no 编辑 button on card {category_id}")
        return button

    def _open_edit(self, category_id):
        self._edit_button(category_id).click()

    def _confirm(self, name, description):
        self._field("categoryNameEdit").setText(name)
        self._field("categoryDescriptionEdit").setText(description)
        self._button("categoryCardOk").click()

    def _seed_category(self):
        self._button("addCategoryButton").click()
        self._confirm(SEED_NAME, SEED_DESC)

    def _global_ok(self):
        buttons = self.dlg.findChild(QDialogButtonBox)
        buttons.button(QDialogButtonBox.Ok).click()

    def test_every_card_has_an_edit_button(self):
        cards = self._cards()
        self.assertEqual(len(cards), 10)
        for card in cards:
            button = card.findChild(QPushButton, "categoryCardEdit")
            self.assertIsNotNone(button, "card is missing its 编辑 button")
            self.assertEqual(button.text(), "编辑")
            self.assertIn("编辑类别", button.accessibleName())

    def test_edit_button_opens_prefilled_editor_with_ok_enabled(self):
        self._open_edit("英语单词")
        self.assertEqual(self._field("categoryNameEdit").text(), "英语单词")
        self.assertEqual(self._field("categoryDescriptionEdit").text(),
                         "英语单词，单个词")
        self.assertFalse(self.dlg.category_editor.isHidden())
        ok = self._button("categoryCardOk")
        self.assertTrue(ok.isEnabled())
        self.assertEqual(ok.text(), "确定")

    def test_empty_name_blocks_with_warning_and_no_change(self):
        before = copy.deepcopy(self.dlg.data)
        self._open_edit("英语单词")
        self._confirm("", "新描述")
        self.assertIn("类别名不能为空", self._warning().text())
        self.assertEqual(self.dlg.data, before)
        self.assertFalse(config_path().exists())

    def test_duplicate_name_blocks_with_warning_and_no_change(self):
        before = copy.deepcopy(self.dlg.data)
        self._open_edit("英语单词")
        self._confirm("中文词语", "新描述")
        self.assertIn("类别名重复", self._warning().text())
        self.assertEqual(self.dlg.data, before)

    def test_empty_description_blocks_with_warning_and_no_change(self):
        before = copy.deepcopy(self.dlg.data)
        self._open_edit("英语单词")
        self._confirm("zz新名ZZ", "  ")
        self.assertIn("判别描述不能为空", self._warning().text())
        self.assertEqual(self.dlg.data, before)

    def test_cancel_is_zero_change(self):
        before = copy.deepcopy(self.dlg.data)
        self._open_edit("英语单词")
        self._field("categoryNameEdit").setText("zz不会保存ZZ")
        self._field("categoryDescriptionEdit").setText("zz不会保存描述ZZ")
        self._button("categoryCardCancel").click()
        self.assertEqual(self.dlg.data, before)
        self.assertEqual(
            [label.text() for label in self._card_for("英语单词").findChildren(QLabel)],
            ["英语单词", "英语单词，单个词"])
        self.assertTrue(self.dlg.category_editor.isHidden())

    def test_rename_syncs_route_and_query_method_without_old_name(self):
        self._seed_category()
        self._open_edit(SEED_NAME)
        self._confirm(NEW_NAME, NEW_DESC)

        data = self.dlg.data
        self.assertNotIn(SEED_NAME, data["decision_model_categories"])
        self.assertEqual(data["decision_model_categories"][NEW_NAME], NEW_DESC)
        self.assertNotIn(SEED_NAME, data["routes"])
        route = data["routes"][NEW_NAME]
        self.assertEqual(route["label"], NEW_NAME)
        derived = [item for item in data["intents"]
                   if item.get("primary_route") == NEW_NAME]
        self.assertTrue(derived, "renamed category lost its query method")
        self.assertEqual(derived[0]["id"], NEW_NAME)
        self.assertEqual(derived[0]["label"], NEW_NAME)
        self.assertEqual(derived[0]["hint"], f"复用「{NEW_NAME}」模板")
        residue = [item for item in data["intents"]
                   if SEED_NAME in (str(item.get("id") or ""),
                                    str(item.get("label") or ""),
                                    str(item.get("hint") or ""))]
        self.assertFalse(residue, "derived query method still carries the old name")
        texts = [label.text() for card in self._cards()
                 for label in card.findChildren(QLabel)]
        self.assertIn(NEW_NAME, texts)
        self.assertIn(NEW_DESC, texts)
        self.assertNotIn(SEED_NAME, texts)

    def test_edit_does_not_touch_other_categories(self):
        self._seed_category()
        before = copy.deepcopy(self.dlg.data)
        self._open_edit(SEED_NAME)
        self._confirm(NEW_NAME, NEW_DESC)
        after = self.dlg.data
        for cid in ("英语单词", "中文词语", "通用解析"):
            self.assertEqual(after["decision_model_categories"][cid],
                             before["decision_model_categories"][cid])
            self.assertEqual(after["routes"][cid], before["routes"][cid])
        kinds = {item.get("id"): item for item in after["intents"]}
        before_kinds = {item.get("id"): item for item in before["intents"]}
        for cid in ("general.freeform",):
            self.assertEqual(kinds[cid], before_kinds[cid])

    def test_factory_rename_tombstones_old_id_and_survives_reload(self):
        self._open_edit("英语单词")
        self._confirm("zz工厂改名ZZ", "zz工厂改后判别ZZ")
        self.assertIn("英语单词", self.dlg.data["removed_decision_categories"])
        self._global_ok()
        self.assertEqual(self.dlg.result(), QDialog.Accepted)
        disk = json.loads(config_path().read_text(encoding="utf-8"))
        reloaded = load_settings(disk).as_dict()
        self.assertNotIn("英语单词", reloaded["decision_model_categories"])
        self.assertIn("zz工厂改名ZZ", reloaded["decision_model_categories"])
        self.assertNotIn("英语单词", reloaded["routes"])
        self.assertIn("zz工厂改名ZZ", reloaded["routes"])

    def test_rename_does_not_write_disk_until_global_ok(self):
        self._seed_category()
        self._open_edit(SEED_NAME)
        self._confirm(NEW_NAME, NEW_DESC)
        self.assertFalse(config_path().exists(),
                         "card 确定 only updates the in-memory draft")
        self._global_ok()
        self.assertEqual(self.dlg.result(), QDialog.Accepted)
        disk = json.loads(config_path().read_text(encoding="utf-8"))
        self.assertNotIn(SEED_NAME, disk["decision_model_categories"])
        self.assertEqual(disk["decision_model_categories"][NEW_NAME], NEW_DESC)
