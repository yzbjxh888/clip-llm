"""Ticket 11 gates: prompt-template attribute block is hidden until a template is chosen.

Hand-derived from .factory/00-decisions/CHANGE-2026-12-01-route-attrs-show-on-select.md
and ticket .factory/04-tickets/11-route-attrs-on-select.md:

* default combo must sit on a placeholder ``请选择模板`` (data=None), not a route;
* the attribute controls listed in the CHANGE must live in one container widget,
  visible only when ``route_combo.currentData()`` is a real route id;
* switching back to the placeholder hides the block without touching the draft;
* header, editing, saving and ticket-10's default-collapsed advanced area are
  GREEN at RED by design -- this ticket must not change those chains.

Offscreen Qt, one QApplication. Persistence tests use a temporary XDG_CONFIG_HOME.
"""
import copy
import json
import os
import tempfile
import unittest
from unittest.mock import patch

os.environ["QT_QPA_PLATFORM"] = "offscreen"

from PySide6.QtWidgets import (  # noqa: E402
    QAbstractButton, QApplication, QDialogButtonBox, QLineEdit, QListWidget,
    QPushButton, QWidget,
)
from clipllm02 import load_defaults  # noqa: E402
from clipllm02.studio import config as config_mod  # noqa: E402
from clipllm02.studio.settings_dialog import SettingsDialog  # noqa: E402

PLACEHOLDER = "请选择模板"
PANEL_NAME = "routeAttributePanel"
ROUTE = "中文词语"                 # real factory route, hand-picked from authoritative data
CUSTOM_ID = "zz_t11_field"
CUSTOM_TITLE = "T11自定义标题"
CUSTOM_QUESTION = "T11专属问题：选中后才显示？"


def setUpModule():
    global _APP
    _APP = QApplication.instance() or QApplication([])


def _panel(dlg):
    panel = dlg.findChild(QWidget, PANEL_NAME)
    if panel is None:
        raise AssertionError(f"缺少属性区容器 {PANEL_NAME}（票据11）")
    return panel


def _select(dlg, rid):
    index = dlg.route_combo.findData(rid)
    if index < 0:
        raise AssertionError(f"夹具：下拉里没有路由 {rid}")
    dlg.route_combo.setCurrentIndex(index)
    if dlg.route_combo.currentData() != rid:
        raise AssertionError(f"夹具：未能选中路由 {rid}")


class _PromptsPageCase(unittest.TestCase):
    def setUp(self):
        self._old_xdg = os.environ.get("XDG_CONFIG_HOME")
        self._tmp = tempfile.TemporaryDirectory()
        os.environ["XDG_CONFIG_HOME"] = self._tmp.name
        self.dlg = SettingsDialog(load_defaults())
        self.dlg.show()
        self.dlg.tabs.setCurrentWidget(self.dlg.prompts_tab)

    def tearDown(self):
        self.dlg.close()
        self._tmp.cleanup()
        if self._old_xdg is None:
            os.environ.pop("XDG_CONFIG_HOME", None)
        else:
            os.environ["XDG_CONFIG_HOME"] = self._old_xdg


class TestPlaceholderAndContainer(_PromptsPageCase):
    """RED gates: the default-empty state and the single visibility switch."""

    def test_placeholder_is_default_selection_with_no_route_data(self):
        combo = self.dlg.route_combo
        self.assertGreaterEqual(combo.count(), 2,
                                "下拉必须同时有占位项和真实模板")
        self.assertEqual(combo.itemText(0), PLACEHOLDER,
                         "下拉首项必须是「请选择模板」占位项")
        self.assertIsNone(combo.itemData(0), "占位项 data 必须为 None")
        self.assertEqual(combo.currentIndex(), 0,
                         "打开设置页必须停在占位项，不得默认选中模板")
        self.assertIsNone(combo.currentData(), "默认不得有选中模板")
        # 分组标题仍然只是 disabled 的分隔行（CHANGE §二 的原行为不能丢）
        headers = [i for i in range(combo.count())
                   if str(combo.itemText(i)).startswith("—— ")]
        self.assertTrue(headers, "夹具：必须仍有分组标题")
        for i in headers:
            self.assertFalse(combo.model().item(i).isEnabled(),
                             f"分组标题 {i} 必须仍不可选")

    def test_all_attribute_controls_share_one_hidden_container(self):
        panel = _panel(self.dlg)
        controls = (
            "field_cards", "add_field_button", "custom_field_button",
            "field_warning", "field_disabled_hint", "route_kind_hint",
            "route_label_edit", "route_advanced_toggle", "route_prompt",
        )
        members = panel.findChildren(QWidget)
        for name in controls:
            widget = getattr(self.dlg, name, None)
            self.assertIsNotNone(widget, f"缺少属性区控件 {name}")
            self.assertIn(widget, members,
                          f"{name} 必须包进属性区容器 {PANEL_NAME}")
        self.assertTrue(panel.isHidden(), "未选中模板时属性区整块必须隐藏")
        self.assertFalse(self.dlg.field_cards.isVisible(),
                         "未选中模板时字段卡必须不可见")
        self.assertFalse(self.dlg.route_label_edit.isVisible(),
                         "未选中模板时显示名必须不可见")

    def test_header_stays_visible_while_attribute_block_is_hidden(self):
        _panel(self.dlg)
        for widget in (self.dlg.route_combo, self.dlg.add_route_button,
                       self.dlg.del_route_button):
            self.assertTrue(widget.isVisible(),
                            "模板下拉与新增/删除按钮属于固定头部，不能随属性区隐藏")


class TestSelectionRoundTrip(_PromptsPageCase):
    """RED gate: selecting shows this route's content; placeholder hides again."""

    def test_select_shows_content_then_placeholder_hides_without_draft_change(self):
        panel = _panel(self.dlg)
        snapshot = copy.deepcopy(self.dlg.data)
        dirty = self.dlg._decision_model_json_user_edited
        status = self.dlg.status_hint.text()
        errors = list(self.dlg._route_json_error)

        _select(self.dlg, ROUTE)
        self.assertFalse(panel.isHidden(), "选中模板后属性区必须显示")
        self.assertTrue(self.dlg.field_cards.isVisible(),
                        "选中模板后字段卡必须可见")
        self.assertTrue(self.dlg.add_field_button.isVisible(),
                        "选中模板后新增字段按钮必须可见")
        expected = self.dlg.data["routes"][ROUTE]["fields"]
        cards = panel.findChildren(QWidget, "fieldCard")
        self.assertEqual(len(cards), len(expected),
                         "选中后字段卡必须属于这条模板")
        self.assertEqual(self.dlg.route_label_edit.text(),
                         str(self.dlg.data["routes"][ROUTE]["label"]),
                         "选中后显示名必须属于这条模板")

        self.dlg.route_combo.setCurrentIndex(0)
        self.assertEqual(self.dlg.route_combo.currentData(), None,
                         "夹具：切回占位项")
        self.assertTrue(panel.isHidden(), "切回占位项后属性区必须再次隐藏")
        self.assertFalse(self.dlg.field_cards.isVisible(),
                         "切回占位项后字段卡必须不可见")
        self.assertEqual(self.dlg.data, snapshot,
                         "隐藏/显示不得改动数据草稿")
        self.assertEqual(self.dlg._decision_model_json_user_edited, dirty,
                         "隐藏/显示不得误 dirty")
        self.assertEqual(self.dlg.status_hint.text(), status,
                         "隐藏/显示不得新增状态提示")
        self.assertEqual(self.dlg._route_json_error, errors,
                         "隐藏/显示不得新增 JSON 错误")


class TestUnchangedChains(_PromptsPageCase):
    """GREEN at RED by design. Counter-prove each before closing the ticket."""

    def test_custom_field_and_save_still_work_when_selected(self):
        _select(self.dlg, ROUTE)
        self.dlg.findChild(QPushButton, "customFieldButton").click()
        editor = self.dlg.findChild(QWidget, "customFieldEditor")
        self.assertIsNotNone(editor)
        self.assertFalse(editor.isHidden())
        self.dlg.findChild(QLineEdit, "customFieldId").setText(CUSTOM_ID)
        self.dlg.findChild(QLineEdit, "customFieldTitle").setText(CUSTOM_TITLE)
        self.dlg.findChild(QLineEdit, "customFieldQuestion").setText(CUSTOM_QUESTION)
        self.dlg.findChild(QPushButton, "customFieldOk").click()
        self.assertEqual(self.dlg.data["routes"][ROUTE]["fields"][-1], CUSTOM_ID)

        net = patch("urllib.request.urlopen",
                    side_effect=AssertionError("no real network"))
        net.start()
        try:
            self.dlg.findChild(QDialogButtonBox).button(
                QDialogButtonBox.Ok).click()
        finally:
            net.stop()
        self.assertEqual(self.dlg.result(), 1)
        path = config_mod.config_path()
        self.assertTrue(path.exists(), "确定后必须写盘")
        disk = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(disk["routes"][ROUTE]["fields"][-1], CUSTOM_ID)

    def test_library_add_still_works_when_selected(self):
        _select(self.dlg, ROUTE)
        self.dlg.findChild(QPushButton, "addFieldButton").click()
        library = self.dlg.findChild(QWidget, "fieldLibrary")
        self.assertIsNotNone(library, "字段库面板缺失")
        self.assertFalse(library.isHidden(), "选中态下字段库必须能打开")
        library.findChild(QLineEdit, "fieldLibraryFilter").setText("phonetic")
        listing = library.findChild(QListWidget, "fieldLibraryList")
        items = [listing.item(i) for i in range(listing.count())
                 if not listing.item(i).isHidden()]
        self.assertEqual(len(items), 1, "夹具：筛选后应恰好一个字段")
        listing.itemClicked.emit(items[0])
        pack = self.dlg.data["routes"][ROUTE]
        self.assertEqual(pack["fields"][-1], "phonetic",
                         "选中态下从字段库新增字段必须照旧生效")
        self.assertIn("phonetic", pack["sections"])

    def test_label_rename_still_syncs_combo_and_editor_when_selected(self):
        _select(self.dlg, ROUTE)
        new_label = "T11改名后的显示名"
        self.dlg.route_label_edit.setText(new_label)
        self.assertEqual(self.dlg.data["routes"][ROUTE]["label"], new_label,
                         "改名必须仍写回数据")
        self.assertIn(new_label,
                      self.dlg.route_combo.itemText(self.dlg.route_combo.currentIndex()),
                      "改名必须仍同步下拉")
        self.assertIn(new_label, self.dlg.route_prompt.toPlainText(),
                      "改名必须仍同步模板 JSON 编辑区")

    def test_advanced_area_default_collapsed_still_holds(self):
        _select(self.dlg, ROUTE)
        toggle = self.dlg.route_advanced_toggle
        self.assertIsInstance(toggle, QAbstractButton)
        self.assertFalse(toggle.isChecked(), "票据10：高级设置必须默认收起")
        self.assertTrue(self.dlg.route_prompt.isHidden(),
                        "票据10：默认收起时模板 JSON 框必须隐藏")
        before = self.dlg.route_prompt.toPlainText()
        toggle.click()
        self.assertFalse(self.dlg.route_prompt.isHidden(), "点击后必须展开")
        toggle.click()
        self.assertTrue(self.dlg.route_prompt.isHidden(), "再点击必须收起")
        self.assertEqual(self.dlg.route_prompt.toPlainText(), before,
                         "折叠不得改动编辑区内容")


if __name__ == "__main__":
    unittest.main()
