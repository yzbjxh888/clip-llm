"""Ticket 05 RED gates: field library + self-built field cards on the prompts page.

Contract .factory/02-contract/category-field-cards.md §1/§8: the library is
the union of factory fields (54), labels come from FIELD_LABELS, source
categories come from the factory spec, and every add rewrites fields/sections
in the same order. Frozen compose_prompt must actually see the new guidance.
"""

import copy
import importlib
import json
import os
import tempfile
import unittest

os.environ["QT_QPA_PLATFORM"] = "offscreen"

from PySide6.QtWidgets import (  # noqa: E402
    QApplication, QDialog, QDialogButtonBox, QLabel, QLineEdit, QListWidget,
    QPushButton, QWidget,
)

from clipllm02 import Settings, load_defaults  # noqa: E402
from clipllm02.prompts import compose_prompt  # noqa: E402
from clipllm02.studio.config import config_path  # noqa: E402
from clipllm02.studio.json_render import FIELD_LABELS  # noqa: E402
from clipllm02.studio.settings_dialog import SettingsDialog  # noqa: E402


ROUTE = "中文词语"
LIB_FIELD = "phonetic"       # factory field from 英语单词, not in 中文词语
LIB_LABEL = "读音"
LIB_SOURCE = "英语单词"
CUSTOM_ID = "zz_custom_field"
CUSTOM_TITLE = "ZZ自定义标题"
CUSTOM_QUESTION = "读者问：ZZ自定义问题？"


def setUpModule():
    global _APP
    _APP = QApplication.instance() or QApplication([])


def _library_module():
    try:
        return importlib.import_module("clipllm02.studio.field_library")
    except ModuleNotFoundError:
        return None


def _factory_union():
    data = load_defaults().as_dict()
    union = set()
    for pack in (data.get("routes") or {}).values():
        union.update(str(f) for f in (pack.get("fields") or []))
    return union


class TestFieldLibraryData(unittest.TestCase):
    def setUp(self):
        self.module = _library_module()
        self.assertIsNotNone(
            self.module, "clipllm02.studio.field_library must exist")
        self.assertIsNotNone(
            getattr(self.module, "factory_field_library", None),
            "factory_field_library() must exist")
        self.items = self.module.factory_field_library()

    def test_library_lists_all_54_factory_fields(self):
        self.assertEqual(len(self.items), 54)
        self.assertEqual({item["id"] for item in self.items}, _factory_union())

    def test_library_labels_and_sources_come_from_real_data(self):
        by_id = {item["id"]: item for item in self.items}
        self.assertEqual(by_id["neighbors"]["label"], "邻近概念")
        self.assertIn("中文词语", by_id["neighbors"]["sources"])
        self.assertEqual(by_id[LIB_FIELD]["label"], LIB_LABEL)
        self.assertIn(LIB_SOURCE, by_id[LIB_FIELD]["sources"])
        for item in self.items:
            self.assertEqual(item["label"], FIELD_LABELS[item["id"]])

    def test_library_ids_are_unique_and_deterministically_sorted(self):
        ids = [item["id"] for item in self.items]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(ids, sorted(ids))


class TestFieldCardCreate(unittest.TestCase):
    def setUp(self):
        self._old_config_home = os.environ.get("XDG_CONFIG_HOME")
        self._tmp = tempfile.TemporaryDirectory()
        os.environ["XDG_CONFIG_HOME"] = self._tmp.name
        self.dlg = SettingsDialog(load_defaults())
        self.snapshot = copy.deepcopy(self.dlg.data)
        idx = self.dlg.route_combo.findData(ROUTE)
        self.assertGreaterEqual(idx, 0)
        self.dlg.route_combo.setCurrentIndex(idx)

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

    def _panel(self, name):
        panel = self.dlg.findChild(QWidget, name)
        self.assertIsNotNone(panel, f"missing panel: {name}")
        return panel

    def _warning(self):
        label = self.dlg.findChild(QLabel, "fieldWarning")
        self.assertIsNotNone(label, "missing field warning label")
        return label

    def _cards(self):
        return self.dlg.findChildren(QWidget, "fieldCard")

    def _open_library(self):
        self._button("addFieldButton").click()
        return self._panel("fieldLibrary")

    def _open_custom(self):
        self._button("customFieldButton").click()
        return self._panel("customFieldEditor")

    def _confirm_custom(self, fid, title, question):
        self._field("customFieldId").setText(fid)
        self._field("customFieldTitle").setText(title)
        self._field("customFieldQuestion").setText(question)
        self._button("customFieldOk").click()

    def _assert_same_order(self):
        pack = self.dlg.data["routes"][ROUTE]
        self.assertEqual(list(pack["sections"]), pack["fields"],
                         "sections keys/order differ from fields")

    def test_add_field_button_visible_and_cards_follow_selected_route(self):
        button = self._button("addFieldButton")
        self.assertEqual(button.text(), "＋ 新增字段")
        expected = self.dlg.data["routes"][ROUTE]["fields"]
        self.assertEqual(len(self._cards()), len(expected))
        self.assertTrue(self._panel("fieldLibrary").isHidden())
        self.assertTrue(self._panel("customFieldEditor").isHidden())

    def test_library_lists_54_items_with_labels_and_sources(self):
        panel = self._open_library()
        self.assertFalse(panel.isHidden())
        listing = panel.findChild(QListWidget, "fieldLibraryList")
        self.assertIsNotNone(listing, "missing field library list")
        texts = [listing.item(i).text() for i in range(listing.count())]
        self.assertEqual(len(texts), 54)
        self.assertTrue(any("neighbors" in t and "邻近概念" in t
                            and "中文词语" in t for t in texts))

    def test_library_filter_shows_only_matching_field(self):
        panel = self._open_library()
        panel.findChild(QLineEdit, "fieldLibraryFilter").setText(LIB_FIELD)
        listing = panel.findChild(QListWidget, "fieldLibraryList")
        visible = [listing.item(i).text() for i in range(listing.count())
                   if not listing.item(i).isHidden()]
        self.assertEqual(len(visible), 1)
        self.assertIn(LIB_LABEL, visible[0])
        self.assertIn(LIB_SOURCE, visible[0])

    def test_library_cancel_is_zero_change(self):
        panel = self._open_library()
        panel.findChild(QLineEdit, "fieldLibraryFilter").setText(LIB_FIELD)
        panel.findChild(QPushButton, "fieldLibraryCancel").click()
        self.assertEqual(self.dlg.data, self.snapshot)
        self.assertEqual(len(self._cards()),
                         len(self.snapshot["routes"][ROUTE]["fields"]))
        self.assertFalse(config_path().exists())

    def test_library_pick_adds_field_and_rewrites_both_lists(self):
        panel = self._open_library()
        panel.findChild(QLineEdit, "fieldLibraryFilter").setText(LIB_FIELD)
        listing = panel.findChild(QListWidget, "fieldLibraryList")
        items = [listing.item(i) for i in range(listing.count())
                 if not listing.item(i).isHidden()]
        self.assertEqual(len(items), 1)
        listing.itemClicked.emit(items[0])
        pack = self.dlg.data["routes"][ROUTE]
        self.assertEqual(pack["fields"][-1], LIB_FIELD)
        self.assertEqual(pack["sections"][LIB_FIELD], f"【{LIB_LABEL}】")
        self._assert_same_order()
        self.assertEqual(len(self._cards()), len(pack["fields"]))

    def test_custom_empty_field_name_is_blocked(self):
        self._open_custom()
        self._confirm_custom("", CUSTOM_TITLE, CUSTOM_QUESTION)
        self.assertIn("字段名不能为空", self._warning().text())
        self.assertEqual(self.dlg.data, self.snapshot)

    def test_custom_duplicate_field_name_is_blocked(self):
        self._open_custom()
        self._confirm_custom("definition", CUSTOM_TITLE, CUSTOM_QUESTION)
        self.assertIn("字段重复", self._warning().text())
        self.assertEqual(self.dlg.data, self.snapshot)

    def test_custom_cancel_is_zero_change(self):
        panel = self._open_custom()
        self._field("customFieldId").setText(CUSTOM_ID)
        self._field("customFieldTitle").setText(CUSTOM_TITLE)
        self._field("customFieldQuestion").setText(CUSTOM_QUESTION)
        panel.findChild(QPushButton, "customFieldCancel").click()
        self.assertEqual(self.dlg.data, self.snapshot)
        self.assertEqual(len(self._cards()),
                         len(self.snapshot["routes"][ROUTE]["fields"]))

    def test_custom_field_adds_and_compose_prompt_sends_its_guidance(self):
        self._open_custom()
        self._confirm_custom(CUSTOM_ID, CUSTOM_TITLE, CUSTOM_QUESTION)
        pack = self.dlg.data["routes"][ROUTE]
        self.assertEqual(pack["fields"][-1], CUSTOM_ID)
        self.assertEqual(pack["sections"][CUSTOM_ID],
                         f"【{CUSTOM_TITLE}】{CUSTOM_QUESTION}")
        self._assert_same_order()

        settings = Settings(self.dlg.data)
        intent = next(i for i in settings.intents if i.id == "zh.legacy")
        self.assertEqual(intent.prompt_override, "")
        composed = compose_prompt(intent, settings)
        self.assertIn("【字段写作要求（按此顺序）】", composed.prompt)
        self.assertIn(f"{CUSTOM_ID}：", composed.prompt)
        self.assertIn(CUSTOM_QUESTION, composed.prompt)
        self.assertIn(CUSTOM_ID, composed.fields)

    def test_added_field_reaches_disk_only_on_global_ok(self):
        self._open_custom()
        self._confirm_custom(CUSTOM_ID, CUSTOM_TITLE, CUSTOM_QUESTION)
        self.assertFalse(config_path().exists())
        buttons = self.dlg.findChild(QDialogButtonBox)
        buttons.button(QDialogButtonBox.Ok).click()
        self.assertEqual(self.dlg.result(), QDialog.Accepted)
        disk = json.loads(config_path().read_text(encoding="utf-8"))
        self.assertEqual(disk["routes"][ROUTE]["fields"][-1], CUSTOM_ID)
        self.assertEqual(list(disk["routes"][ROUTE]["sections"]),
                         disk["routes"][ROUTE]["fields"])
