"""Ticket 08 RED gates: field card reorder via up/down buttons.

No frozen code changes: gates assert route_template_json's editor order,
compose_prompt's guidance order, and render_json_result's title order all
follow the reordered `fields`.
"""

import copy
import json
import os
import tempfile
import unittest

os.environ["QT_QPA_PLATFORM"] = "offscreen"

from PySide6.QtWidgets import (  # noqa: E402
    QApplication, QDialog, QDialogButtonBox, QLabel, QPlainTextEdit,
    QPushButton, QWidget,
)

from clipllm02 import Settings, load_defaults  # noqa: E402
from clipllm02.prompts import compose_prompt  # noqa: E402
from clipllm02.studio.config import config_path  # noqa: E402
from clipllm02.studio.json_render import (  # noqa: E402
    render_json_result, section_label_map,
)
from clipllm02.studio.settings_dialog import SettingsDialog  # noqa: E402


ROUTE = "中文词语"
TARGET = "definition"


def setUpModule():
    global _APP
    _APP = QApplication.instance() or QApplication([])


class TestFieldCardReorder(unittest.TestCase):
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

    def _button(self, fid, name):
        button = self._card_for(fid).findChild(QPushButton, name)
        self.assertIsNotNone(button, f"no {name} on field card {fid}")
        return button

    def _move_up(self, fid=TARGET):
        self._button(fid, "fieldCardUp").click()

    def _move_down(self, fid=TARGET):
        self._button(fid, "fieldCardDown").click()

    def _fields(self):
        return self.dlg.data["routes"][ROUTE]["fields"]

    def _guidance_ids(self):
        settings = Settings(self.dlg.data)
        intent = next(i for i in settings.intents if i.id == "zh.legacy")
        prompt = compose_prompt(intent, settings).prompt
        marker = "【字段写作要求（按此顺序）】\n"
        self.assertIn(marker, prompt)
        lines = prompt.split(marker, 1)[1].splitlines()
        fields = self._fields()
        return [line.split("：", 1)[0] for line in lines
                if "：" in line and line.split("：", 1)[0] in fields]

    def test_every_card_has_up_down_with_boundary_disabled(self):
        cards = self._cards()
        self.assertEqual(len(cards), 10)
        for card in cards:
            for name, label in (("fieldCardUp", "上移"),
                                ("fieldCardDown", "下移")):
                button = card.findChild(QPushButton, name)
                self.assertIsNotNone(button, f"card missing {name}")
                self.assertEqual(button.text(), label)
        self.assertFalse(cards[0].findChild(QPushButton, "fieldCardUp").isEnabled())
        self.assertFalse(cards[-1].findChild(QPushButton, "fieldCardDown").isEnabled())
        self.assertTrue(cards[1].findChild(QPushButton, "fieldCardUp").isEnabled())
        self.assertTrue(cards[1].findChild(QPushButton, "fieldCardDown").isEnabled())

    def test_move_up_swaps_fields_and_card_order(self):
        before = self._fields()
        index = before.index(TARGET)
        self._move_up()
        after = self._fields()
        self.assertEqual(after[index - 1], TARGET)
        self.assertEqual(after[index], before[index - 1])
        self.assertEqual(
            [card.property("fieldId") for card in self._cards()], after)
        pack = self.dlg.data["routes"][ROUTE]
        self.assertEqual(list(pack["sections"]), after)

    def test_move_down_swaps_fields_and_card_order(self):
        before = self._fields()
        index = before.index(TARGET)
        self._move_down()
        after = self._fields()
        self.assertEqual(after[index + 1], TARGET)
        self.assertEqual(after[index], before[index + 1])
        self.assertEqual(
            [card.property("fieldId") for card in self._cards()], after)

    def test_boundary_buttons_are_noops(self):
        before = self._fields()
        self._button(before[0], "fieldCardUp").click()
        self._button(before[-1], "fieldCardDown").click()
        self.assertEqual(self._fields(), before)

    def test_editor_json_shows_sections_in_new_field_order(self):
        self._move_up()
        editor = self.dlg.findChild(QPlainTextEdit, "routePromptEditor")
        if editor is None:
            editor = self.dlg.route_prompt
        pack = json.loads(editor.toPlainText())
        self.assertEqual(list(pack["sections"]), self._fields())
        self.assertEqual(pack["fields"], self._fields())

    def test_composed_guidance_order_follows_fields(self):
        self._move_up()
        expected = [fid for fid in self._fields() if fid != "title"]
        self.assertEqual(self._guidance_ids(), expected)

    def test_result_page_title_order_follows_fields(self):
        self._move_up()
        fields = [fid for fid in self._fields() if fid != "title"]
        pack = self.dlg.data["routes"][ROUTE]
        for i, fid in enumerate(fields[:3]):
            pack["sections"][fid] = f"【顺序标记{i}】说明{i}。"
        labels = section_label_map(pack["sections"])
        response = json.dumps(
            {"title": "查询主体", **{fid: f"内容-{fid}" for fid in fields[:3]}},
            ensure_ascii=False)
        html = render_json_result(response, section_labels=labels)
        positions = [html.find(f"顺序标记{i}") for i in range(3)]
        self.assertTrue(all(p >= 0 for p in positions), positions)
        self.assertEqual(positions, sorted(positions))

    def test_reorder_does_not_write_disk_until_global_ok(self):
        before = self._fields()
        self._move_up()
        self.assertFalse(config_path().exists())
        buttons = self.dlg.findChild(QDialogButtonBox)
        buttons.button(QDialogButtonBox.Ok).click()
        disk = json.loads(config_path().read_text(encoding="utf-8"))
        self.assertEqual(disk["routes"][ROUTE]["fields"], self._fields())
        self.assertNotEqual(disk["routes"][ROUTE]["fields"], before)
