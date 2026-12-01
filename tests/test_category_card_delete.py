"""Ticket 04 RED gates: deleting a category card with second confirmation.

Contract .factory/02-contract/category-field-cards.md §5/§7:
the confirm lists what will be deleted, cancel is a no-op, delete writes a
tombstone, the catch-all delete is disabled with a persistent reason, and the
underlying cards are disabled while the confirm is open.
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


SEED_NAME = "zz待删除ZZ"
SEED_DESC = "zz待删除判别ZZ"
CATCH_ALL = "通用解析"


def setUpModule():
    global _APP
    _APP = QApplication.instance() or QApplication([])


class TestCategoryCardDelete(unittest.TestCase):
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

    def _cards(self):
        return self.dlg.findChildren(QWidget, "categoryCard")

    def _card_for(self, category_id):
        matches = [card for card in self._cards()
                   if card.property("categoryId") == category_id]
        self.assertTrue(matches, f"no card for {category_id}")
        return matches[0]

    def _delete_button(self, category_id):
        button = self._card_for(category_id).findChild(
            QPushButton, "categoryCardDelete")
        self.assertIsNotNone(button, f"no 删除 button on card {category_id}")
        return button

    def _seed_category(self):
        self.dlg.findChild(QPushButton, "addCategoryButton").click()
        self.dlg.findChild(QWidget, "categoryCardEditor").findChild(
            QLineEdit, "categoryNameEdit").setText(SEED_NAME)
        self.dlg.findChild(QWidget, "categoryCardEditor").findChild(
            QLineEdit, "categoryDescriptionEdit").setText(SEED_DESC)
        self.dlg.findChild(QPushButton, "categoryCardOk").click()

    def _open_confirm(self, category_id):
        self._delete_button(category_id).click()
        dialog = self.dlg.findChild(QDialog, "cardConfirm")
        self.assertIsNotNone(dialog, "no second-confirmation dialog")
        return dialog

    def _confirm_button(self, dialog, which):
        buttons = dialog.findChild(QDialogButtonBox)
        self.assertIsNotNone(buttons, "confirm dialog has no button box")
        return buttons.button(which)

    def _global_ok(self):
        buttons = self.dlg.findChild(QDialogButtonBox)
        buttons.button(QDialogButtonBox.Ok).click()

    def test_every_card_has_delete_button_with_accessible_name(self):
        cards = self._cards()
        self.assertEqual(len(cards), 10)
        for card in cards:
            button = card.findChild(QPushButton, "categoryCardDelete")
            self.assertIsNotNone(button, "card is missing its 删除 button")
            self.assertEqual(button.text(), "删除")
            self.assertIn("删除类别", button.accessibleName())

    def test_catch_all_delete_disabled_with_persistent_reason(self):
        button = self._delete_button(CATCH_ALL)
        self.assertFalse(button.isEnabled())
        self.assertIn("兜底类别不可删", button.toolTip())
        reason = self.dlg.findChild(QLabel, "categoryCardDisabledHint")
        self.assertIsNotNone(reason, "missing persistent disabled-reason label")
        self.assertFalse(reason.isHidden())
        self.assertIn("兜底类别不可删", reason.text())

    def test_clicking_disabled_catch_all_button_opens_nothing(self):
        self._delete_button(CATCH_ALL).click()
        self.assertIsNone(self.dlg.findChild(QDialog, "cardConfirm"))
        self.assertEqual(self.dlg.data, self.snapshot)

    def test_confirm_lists_category_and_downstream_deletions(self):
        dialog = self._open_confirm("中文词语")
        body = dialog.findChild(QLabel, "cardConfirmText")
        self.assertIsNotNone(body, "confirm dialog has no body text")
        self.assertIn("中文词语", body.text())
        self.assertIn("将同时删除该类别的模板、查询方式", body.text())

    def test_opening_confirm_disables_cards_and_cancel_restores(self):
        dialog = self._open_confirm("中文词语")
        self.assertFalse(self.dlg.category_cards.isEnabled())
        self.assertFalse(self._card_for("中文词语").isEnabled())
        self._confirm_button(dialog, QDialogButtonBox.Cancel).click()
        self.assertTrue(self.dlg.category_cards.isEnabled())
        self.assertTrue(self._card_for("中文词语").isEnabled())
        self.assertEqual(self.dlg.data, self.snapshot)
        self.assertFalse(config_path().exists())

    def test_cancel_writes_no_tombstone_and_keeps_all_counts(self):
        dialog = self._open_confirm("英语单词")
        self._confirm_button(dialog, QDialogButtonBox.Cancel).click()
        self.assertEqual(self.dlg.data, self.snapshot)
        self.assertEqual(len(self.dlg.data["routes"]),
                         len(self.snapshot["routes"]))
        self.assertEqual(len(self.dlg.data["intents"]),
                         len(self.snapshot["intents"]))
        self.assertNotIn("英语单词",
                         self.dlg.data.get("removed_decision_categories") or [])

    def test_confirm_removes_category_template_query_and_dangling_refs(self):
        self._seed_category()
        self.dlg.data["intents"][0]["followup_route"] = SEED_NAME
        self.dlg.data["intents"][0]["includes"] = [
            {"route_id": SEED_NAME}, {"route_id": "英语单词"}]
        before_counts = (len(self.dlg.data["routes"]),
                         len(self.dlg.data["route_prompts"]),
                         len(self.dlg.data["intents"]))
        dialog = self._open_confirm(SEED_NAME)
        self._confirm_button(dialog, QDialogButtonBox.Ok).click()

        data = self.dlg.data
        self.assertNotIn(SEED_NAME, data["decision_model_categories"])
        self.assertNotIn(SEED_NAME, data["routes"])
        self.assertNotIn(SEED_NAME, data["route_prompts"])
        self.assertEqual(
            (len(data["routes"]), len(data["route_prompts"]),
             len(data["intents"])),
            tuple(n - 1 for n in before_counts))
        for intent in data["intents"]:
            self.assertNotEqual(intent.get("primary_route"), SEED_NAME)
            self.assertNotEqual(intent.get("id"), SEED_NAME)
            self.assertNotEqual(intent.get("followup_route"), SEED_NAME)
            self.assertNotIn(SEED_NAME,
                             [inc.get("route_id") for inc in intent.get("includes") or []])
        self.assertEqual(
            [inc.get("route_id") for inc in data["intents"][0]["includes"]],
            ["英语单词"])
        self.assertNotIn(SEED_NAME, [card.property("categoryId")
                                     for card in self._cards()])

    def test_factory_delete_tombstones_and_survives_reload(self):
        dialog = self._open_confirm("英语单词")
        self._confirm_button(dialog, QDialogButtonBox.Ok).click()
        self.assertIn("英语单词",
                      self.dlg.data["removed_decision_categories"])
        self._global_ok()
        self.assertEqual(self.dlg.result(), QDialog.Accepted)
        disk = json.loads(config_path().read_text(encoding="utf-8"))
        self.assertIn("英语单词", disk["removed_decision_categories"])
        reloaded = load_settings(disk).as_dict()
        self.assertNotIn("英语单词", reloaded["decision_model_categories"])
        self.assertNotIn("英语单词", reloaded["routes"])

    def test_confirm_does_not_write_disk_until_global_ok(self):
        dialog = self._open_confirm("中文词语")
        self._confirm_button(dialog, QDialogButtonBox.Ok).click()
        self.assertFalse(config_path().exists(),
                         "confirm only changes the in-memory draft")
        self._global_ok()
        disk = json.loads(config_path().read_text(encoding="utf-8"))
        self.assertNotIn("中文词语", disk["decision_model_categories"])

    def test_delete_does_not_touch_other_categories(self):
        dialog = self._open_confirm("中文词语")
        self._confirm_button(dialog, QDialogButtonBox.Ok).click()
        after = self.dlg.data
        for cid in ("英语单词", "通用解析"):
            self.assertEqual(after["decision_model_categories"][cid],
                             self.snapshot["decision_model_categories"][cid])
            self.assertEqual(after["routes"][cid], self.snapshot["routes"][cid])

    def test_confirm_can_be_reused_for_a_second_delete(self):
        first = self._open_confirm("中文词语")
        self._confirm_button(first, QDialogButtonBox.Cancel).click()
        second = self._open_confirm("英语单词")
        self.assertIsNotNone(second.findChild(QLabel, "cardConfirmText"))
        self._confirm_button(second, QDialogButtonBox.Ok).click()
        self.assertNotIn("英语单词", self.dlg.data["decision_model_categories"])
        self.assertTrue(self.dlg.category_cards.isEnabled())
