"""Ticket 07 RED gates: deleting a field card with second confirmation.

The confirm is the shared cardConfirm from ticket 04. Frozen compose_prompt
must stop listing the deleted field in both its output contract and its
writing-requirement block; no production prompt/render code changes here.
"""

import copy
import json
import os
import tempfile
import unittest

os.environ["QT_QPA_PLATFORM"] = "offscreen"

from PySide6.QtWidgets import (  # noqa: E402
    QApplication, QDialog, QDialogButtonBox, QLabel, QPushButton, QWidget,
)

from clipllm02 import Settings, load_defaults  # noqa: E402
from clipllm02.prompts import compose_prompt  # noqa: E402
from clipllm02.studio.config import config_path  # noqa: E402
from clipllm02.studio.settings_dialog import SettingsDialog  # noqa: E402


ROUTE = "中文词语"
FIELD = "definition"


def setUpModule():
    global _APP
    _APP = QApplication.instance() or QApplication([])


class TestFieldCardDelete(unittest.TestCase):
    def setUp(self):
        self._old_config_home = os.environ.get("XDG_CONFIG_HOME")
        self._tmp = tempfile.TemporaryDirectory()
        os.environ["XDG_CONFIG_HOME"] = self._tmp.name
        self.dlg = SettingsDialog(load_defaults())
        idx = self.dlg.route_combo.findData(ROUTE)
        self.assertGreaterEqual(idx, 0)
        self.dlg.route_combo.setCurrentIndex(idx)
        self.snapshot = copy.deepcopy(self.dlg.data)

    def tearDown(self):
        self.dlg.close()
        self._tmp.cleanup()
        if self._old_config_home is None:
            os.environ.pop("XDG_CONFIG_HOME", None)
        else:
            os.environ["XDG_CONFIG_HOME"] = self._old_config_home

    def _cards(self):
        return self.dlg.findChildren(QWidget, "fieldCard")

    def _card_for(self, fid):
        matches = [card for card in self._cards()
                   if card.property("fieldId") == fid]
        self.assertTrue(matches, f"no field card for {fid}")
        return matches[0]

    def _delete_button(self, fid=FIELD):
        button = self._card_for(fid).findChild(QPushButton, "fieldCardDelete")
        self.assertIsNotNone(button, f"no 删除 button on field card {fid}")
        return button

    def _open_confirm(self, fid=FIELD):
        self._delete_button(fid).click()
        dialog = self.dlg.findChild(QDialog, "cardConfirm")
        self.assertIsNotNone(dialog, "no shared second-confirmation dialog")
        return dialog

    def _confirm_button(self, dialog, which):
        buttons = dialog.findChild(QDialogButtonBox)
        self.assertIsNotNone(buttons, "confirm dialog has no button box")
        return buttons.button(which)

    def _composed(self):
        settings = Settings(self.dlg.data)
        intent = next(i for i in settings.intents if i.id == "zh.legacy")
        self.assertEqual(intent.prompt_override, "")
        return compose_prompt(intent, settings)

    def _scope_line(self, prompt, prefix):
        return next((line for line in prompt.splitlines()
                     if line.startswith(prefix)), "")

    def test_every_field_card_has_delete_button(self):
        expected = self.dlg.data["routes"][ROUTE]["fields"]
        self.assertEqual(len(self._cards()), len(expected))
        for card in self._cards():
            button = card.findChild(QPushButton, "fieldCardDelete")
            self.assertIsNotNone(button, "field card missing 删除 button")
            self.assertEqual(button.text(), "删除")
            self.assertIn("删除字段", button.accessibleName())

    def test_last_field_delete_disabled_with_persistent_reason(self):
        pack = self.dlg.data["routes"][ROUTE]
        pack["fields"] = [FIELD]
        pack["sections"] = {FIELD: pack["sections"][FIELD]}
        self.dlg._rebuild_field_cards()
        cards = self._cards()
        self.assertEqual(len(cards), 1)
        button = cards[0].findChild(QPushButton, "fieldCardDelete")
        self.assertIsNotNone(button)
        self.assertFalse(button.isEnabled())
        self.assertIn("至少保留 1 个", button.toolTip())
        reason = self.dlg.findChild(QLabel, "fieldCardDisabledHint")
        self.assertIsNotNone(
            reason, "missing persistent field-disabled reason")
        self.assertFalse(reason.isHidden())
        self.assertIn("至少保留 1 个", reason.text())
        button.click()
        self.assertIsNone(self.dlg.findChild(QDialog, "cardConfirm"))

    def test_confirm_lists_field_and_disables_cards_until_cancel(self):
        dialog = self._open_confirm()
        body = dialog.findChild(QLabel, "cardConfirmText")
        self.assertIsNotNone(body, "confirm dialog has no body text")
        self.assertIn("将删除字段", body.text())
        self.assertIn(FIELD, body.text())
        self.assertFalse(self.dlg.field_cards.isEnabled())
        self._confirm_button(dialog, QDialogButtonBox.Cancel).click()
        self.assertTrue(self.dlg.field_cards.isEnabled())
        self.assertEqual(self.dlg.data, self.snapshot)
        self.assertFalse(config_path().exists())

    def test_confirm_removes_field_from_fields_and_sections(self):
        before = copy.deepcopy(self.dlg.data)
        dialog = self._open_confirm()
        self._confirm_button(dialog, QDialogButtonBox.Ok).click()
        pack = self.dlg.data["routes"][ROUTE]
        self.assertNotIn(FIELD, pack["fields"])
        self.assertNotIn(FIELD, pack["sections"])
        self.assertEqual(list(pack["sections"]), pack["fields"])
        self.assertEqual(len(pack["fields"]),
                         len(before["routes"][ROUTE]["fields"]) - 1)
        for fid in pack["fields"]:
            expected = before["routes"][ROUTE]["sections"].get(fid)
            if expected is None:
                self.assertTrue(pack["sections"][fid].startswith("【"),
                                f"{fid} lost its section text")
            else:
                self.assertEqual(pack["sections"][fid], expected)
        self.assertNotIn(FIELD, [card.property("fieldId")
                                 for card in self._cards()])

    def test_request_contract_drops_deleted_field(self):
        dialog = self._open_confirm()
        self._confirm_button(dialog, QDialogButtonBox.Ok).click()
        composed = self._composed()
        self.assertNotIn(FIELD, composed.fields)
        scope = self._scope_line(composed.prompt, "3. 字段范围：")
        self.assertTrue(scope, "output-contract field range missing")
        self.assertNotIn(FIELD, scope)

    def test_request_guidance_drops_deleted_field(self):
        dialog = self._open_confirm()
        self._confirm_button(dialog, QDialogButtonBox.Ok).click()
        prompt = self._composed().prompt
        marker = "【字段写作要求（按此顺序）】\n"
        self.assertIn(marker, prompt)
        lines = prompt.split(marker, 1)[1].splitlines()
        self.assertFalse([line for line in lines
                          if line.startswith(f"{FIELD}：")])

    def test_other_routes_and_fields_untouched(self):
        before = copy.deepcopy(self.dlg.data)
        dialog = self._open_confirm()
        self._confirm_button(dialog, QDialogButtonBox.Ok).click()
        after = self.dlg.data
        self.assertEqual(after["routes"]["英语单词"],
                         before["routes"]["英语单词"])
        other = "type"
        self.assertEqual(
            after["routes"][ROUTE]["sections"][other],
            before["routes"][ROUTE]["sections"][other])

    def test_delete_reaches_disk_only_on_global_ok(self):
        dialog = self._open_confirm()
        self._confirm_button(dialog, QDialogButtonBox.Ok).click()
        self.assertFalse(config_path().exists())
        buttons = self.dlg.findChild(QDialogButtonBox)
        buttons.button(QDialogButtonBox.Ok).click()
        self.assertEqual(self.dlg.result(), QDialog.Accepted)
        disk = json.loads(config_path().read_text(encoding="utf-8"))
        self.assertNotIn(FIELD, disk["routes"][ROUTE]["fields"])
        self.assertNotIn(FIELD, disk["routes"][ROUTE]["sections"])
