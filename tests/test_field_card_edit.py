"""Ticket 06 RED gates: editing a field card's display title and reader question.

Frozen json_render.section_label_map and prompts.compose_prompt are NOT changed:
these gates assert their real behavior on the edited data — the result-page
title follows 【】, placeholders are filtered, and only the pure writing
requirement reaches the model (no 【】 / 注释 wrapper).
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

from clipllm02 import Settings, load_defaults  # noqa: E402
from clipllm02.prompts import compose_prompt  # noqa: E402
from clipllm02.studio.config import config_path  # noqa: E402
from clipllm02.studio.json_render import section_label_map  # noqa: E402
from clipllm02.studio.settings_dialog import SettingsDialog  # noqa: E402


ROUTE = "中文词语"
FIELD = "definition"
CLEAN = "【旧标题ZZ】读者问：旧问题ZZ？"
NEW_TITLE = "它是什么"
NEW_QUESTION = "读者问：它到底是什么ZZ？"
PLACEHOLDER = "（填写显示标题，如：它是什么）"


def setUpModule():
    global _APP
    _APP = QApplication.instance() or QApplication([])


class TestFieldCardEdit(unittest.TestCase):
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

    def _inject_section(self, text):
        self.dlg.data["routes"][ROUTE]["sections"][FIELD] = text
        self.dlg._rebuild_field_cards()

    def _cards(self):
        return self.dlg.findChildren(QWidget, "fieldCard")

    def _card_for(self, fid):
        matches = [card for card in self._cards()
                   if card.property("fieldId") == fid]
        self.assertTrue(matches, f"no field card for {fid}")
        return matches[0]

    def _edit_button(self, fid=FIELD):
        button = self._card_for(fid).findChild(QPushButton, "fieldCardEdit")
        self.assertIsNotNone(button, f"no 编辑 button on field card {fid}")
        return button

    def _panel(self):
        panel = self.dlg.findChild(QWidget, "fieldEditEditor")
        self.assertIsNotNone(panel, "missing field edit editor")
        return panel

    def _field(self, name):
        field = self.dlg.findChild(QLineEdit, name)
        self.assertIsNotNone(field, f"missing field: {name}")
        return field

    def _warning(self):
        label = self.dlg.findChild(QLabel, "fieldWarning")
        self.assertIsNotNone(label, "missing field warning label")
        return label

    def _open_edit(self, fid=FIELD):
        self._edit_button(fid).click()

    def _confirm_edit(self, title, question):
        self._field("fieldEditTitle").setText(title)
        self._field("fieldEditQuestion").setText(question)
        self.dlg.findChild(QPushButton, "fieldEditOk").click()

    def _guidance_line(self, fid=FIELD):
        settings = Settings(self.dlg.data)
        intent = next(i for i in settings.intents if i.id == "zh.legacy")
        self.assertEqual(intent.prompt_override, "")
        prompt = compose_prompt(intent, settings).prompt
        marker = "【字段写作要求（按此顺序）】\n"
        self.assertIn(marker, prompt)
        lines = prompt.split(marker, 1)[1].splitlines()
        return next((line for line in lines if line.startswith(f"{fid}：")), "")

    def test_every_field_card_has_edit_button(self):
        expected = self.dlg.data["routes"][ROUTE]["fields"]
        self.assertEqual(len(self._cards()), len(expected))
        for card in self._cards():
            button = card.findChild(QPushButton, "fieldCardEdit")
            self.assertIsNotNone(button, "field card is missing 编辑 button")
            self.assertEqual(button.text(), "编辑")
            self.assertIn("编辑字段", button.accessibleName())

    def test_edit_button_prefills_title_and_reader_question(self):
        self._inject_section(CLEAN)
        self._open_edit()
        self.assertEqual(self._field("fieldEditTitle").text(), "旧标题ZZ")
        self.assertEqual(self._field("fieldEditQuestion").text(),
                         "读者问：旧问题ZZ？")
        self.assertFalse(self._panel().isHidden())
        ok = self.dlg.findChild(QPushButton, "fieldEditOk")
        self.assertTrue(ok.isEnabled())
        self.assertEqual(ok.text(), "确定")

    def test_confirm_updates_section_card_and_keeps_order(self):
        self._inject_section(CLEAN)
        before = copy.deepcopy(self.dlg.data)
        self._open_edit()
        self._confirm_edit(NEW_TITLE, NEW_QUESTION)
        pack = self.dlg.data["routes"][ROUTE]
        self.assertEqual(pack["sections"][FIELD],
                         f"【{NEW_TITLE}】{NEW_QUESTION}")
        self.assertEqual(list(pack["sections"]), pack["fields"])
        self.assertEqual(pack["fields"], before["routes"][ROUTE]["fields"])
        for other in before["routes"][ROUTE]["sections"]:
            if other != FIELD:
                self.assertEqual(pack["sections"][other],
                                 before["routes"][ROUTE]["sections"][other])
        texts = [label.text() for label in self._card_for(FIELD).findChildren(QLabel)]
        self.assertIn(f"【{NEW_TITLE}】", texts[1])
        self.assertIn(NEW_QUESTION, texts[1])
        self.assertTrue(self._panel().isHidden())

    def test_cancel_is_zero_change(self):
        self._inject_section(CLEAN)
        before = copy.deepcopy(self.dlg.data)
        self._open_edit()
        self._field("fieldEditTitle").setText("ZZ不会保存ZZ")
        self._field("fieldEditQuestion").setText("读者问：ZZ不会保存ZZ？")
        self.dlg.findChild(QPushButton, "fieldEditCancel").click()
        self.assertEqual(self.dlg.data, before)
        self.assertTrue(self._panel().isHidden())

    def test_empty_title_is_blocked(self):
        self._inject_section(CLEAN)
        before = copy.deepcopy(self.dlg.data)
        self._open_edit()
        self._confirm_edit("", NEW_QUESTION)
        self.assertIn("显示标题不能为空", self._warning().text())
        self.assertEqual(self.dlg.data, before)

    def test_result_page_title_follows_new_bracket_title(self):
        self._inject_section(CLEAN)
        self._open_edit()
        self._confirm_edit(NEW_TITLE, NEW_QUESTION)
        labels = section_label_map(self.dlg.data["routes"][ROUTE]["sections"])
        self.assertEqual(labels[FIELD], NEW_TITLE)

    def test_placeholder_title_is_filtered_out(self):
        self._inject_section(CLEAN)
        self._open_edit()
        self._confirm_edit(PLACEHOLDER, NEW_QUESTION)
        labels = section_label_map(self.dlg.data["routes"][ROUTE]["sections"])
        self.assertNotIn(FIELD, labels)

    def test_request_sends_pure_reader_question_without_wrappers(self):
        self._inject_section(CLEAN)
        self._open_edit()
        self._confirm_edit(NEW_TITLE, NEW_QUESTION)
        line = self._guidance_line()
        self.assertEqual(line, f"{FIELD}：{NEW_QUESTION}")
        self.assertNotIn("【", line)
        self.assertNotIn("注释：", line)
        self.assertNotIn(NEW_TITLE, line)

    def test_old_comment_format_stays_editable_and_reaches_request(self):
        self._inject_section("【旧标题ZZ】（注释：旧说明ZZ）")
        self._open_edit()
        self.assertEqual(self._field("fieldEditTitle").text(), "旧标题ZZ")
        self.assertEqual(self._field("fieldEditQuestion").text(),
                         "（注释：旧说明ZZ）")
        self._confirm_edit("新标题ZZ", "读者问：新说明ZZ？")
        pack = self.dlg.data["routes"][ROUTE]
        self.assertEqual(pack["sections"][FIELD],
                         "【新标题ZZ】读者问：新说明ZZ？")
        line = self._guidance_line()
        self.assertEqual(line, f"{FIELD}：读者问：新说明ZZ？")
        self.assertNotIn("注释：", line)

    def test_edit_reaches_disk_only_on_global_ok(self):
        self._inject_section(CLEAN)
        self._open_edit()
        self._confirm_edit(NEW_TITLE, NEW_QUESTION)
        self.assertFalse(config_path().exists())
        buttons = self.dlg.findChild(QDialogButtonBox)
        buttons.button(QDialogButtonBox.Ok).click()
        disk = json.loads(config_path().read_text(encoding="utf-8"))
        self.assertEqual(disk["routes"][ROUTE]["sections"][FIELD],
                         f"【{NEW_TITLE}】{NEW_QUESTION}")
