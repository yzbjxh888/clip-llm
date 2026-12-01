"""Ticket 17 gates: rule form opens inline below a fixed 规则设置 title row.

Hand-derived from .factory/00-decisions/CHANGE-2026-12-01-rule-editor-inline.md:
mirror the decision-model structure (ticket 16's QHBoxLayout(title) trick) while
keeping ticket 14's policyRuleEditor container/entry untouched.

Offscreen Qt, one QApplication, temporary XDG_CONFIG_HOME. No global
processEvents() (it crashes late in the full suite).
"""
import os
import tempfile
import unittest

os.environ["QT_QPA_PLATFORM"] = "offscreen"

from PySide6.QtWidgets import (  # noqa: E402
    QApplication, QFrame, QLabel, QPushButton, QWidget,
)

from clipllm02 import load_defaults  # noqa: E402
from clipllm02.studio.settings_dialog import SettingsDialog  # noqa: E402

TITLE = "规则设置"
RULE = "url"
PATTERN = "T17_手写正则_"


def setUpModule():
    global _APP
    _APP = QApplication.instance() or QApplication([])


def _page(dlg):
    return dlg.policy_tab.widget()


def _page_widgets(dlg):
    page = _page(dlg)
    layout = page.layout()
    return [layout.itemAt(i).widget() for i in range(layout.count())
            if layout.itemAt(i).widget() is not None]


def _fixed_title(dlg):
    page = _page(dlg)
    return [w for w in page.findChildren(QLabel, "section")
            if w.text().strip() == TITLE and w.parentWidget() is page]


class _RuleInlineCase(unittest.TestCase):
    def setUp(self):
        self._old_xdg = os.environ.get("XDG_CONFIG_HOME")
        self._tmp = tempfile.TemporaryDirectory()
        os.environ["XDG_CONFIG_HOME"] = self._tmp.name
        self.dlg = SettingsDialog(load_defaults())
        self.dlg.show()
        self.dlg.tabs.setCurrentWidget(self.dlg.policy_tab)
        self.dlg.resize(1200, 760)
        self.page = _page(self.dlg)
        self.editor = self.dlg.findChild(QWidget, "policyRuleEditor")

    def tearDown(self):
        self.dlg.close()
        self._tmp.cleanup()
        if self._old_xdg is None:
            os.environ.pop("XDG_CONFIG_HOME", None)
        else:
            os.environ["XDG_CONFIG_HOME"] = self._old_xdg

    def _toggle(self):
        toggle = self.dlg.findChild(QPushButton, "policyRuleToggle")
        self.assertIsNotNone(toggle, "缺少同行开关 policyRuleToggle")
        return toggle


class TestInlineTitle(_RuleInlineCase):
    """RED gates: fixed title row + toggle + form immediately below it."""

    def test_rule_title_is_direct_page_child_hosting_the_toggle(self):
        titles = _fixed_title(self.dlg)
        self.assertEqual(len(titles), 1,
                         "「规则设置」标题必须是页面直接子控件，不再埋在表单容器里")
        title = titles[0]
        toggle = self._toggle()
        self.assertIs(toggle.parentWidget(), title,
                      "开关必须挂在标题自己的 QHBoxLayout 里")

    def test_title_and_toggle_are_on_the_same_row(self):
        titles = _fixed_title(self.dlg)
        self.assertEqual(len(titles), 1, "夹具：固定标题不存在")
        title = titles[0]
        toggle = self._toggle()
        self.assertGreaterEqual(toggle.y(), 0)
        self.assertLessEqual(toggle.y() + toggle.height(), title.height() + 4,
                             "开关必须落在标题这一行内")
        self.assertGreater(toggle.x(), title.width() // 2,
                           "开关必须在标题右侧")

    def test_editor_sits_directly_below_the_title_without_a_card_frame(self):
        titles = _fixed_title(self.dlg)
        self.assertEqual(len(titles), 1, "夹具：固定标题不存在")
        self.assertIsNotNone(self.editor, "夹具：policyRuleEditor 不存在")
        widgets = _page_widgets(self.dlg)
        self.assertEqual(
            widgets.index(self.editor), widgets.index(titles[0]) + 1,
            "表单容器必须紧跟在标题下方，而不是页面底部",
        )
        self.assertNotIsInstance(self.editor, QFrame,
                                 "表单容器不得是带边框的 QFrame 卡片")

    def test_toggle_expands_and_collapses_the_form_in_place(self):
        toggle = self._toggle()
        self.assertIsNotNone(self.editor, "夹具：policyRuleEditor 不存在")
        self.assertTrue(self.editor.isHidden(), "未展开时表单不可见")
        toggle.click()
        self.assertFalse(self.editor.isHidden(), "点开关必须在标题下就地展开表单")
        self.assertTrue(toggle.text().startswith("收起规则设置"))
        toggle.click()
        self.assertTrue(self.editor.isHidden(), "再点必须收起")
        self.assertTrue(toggle.text().startswith("展开规则设置"))


class TestUnchangedChains(_RuleInlineCase):
    """GREEN at RED by design: tickets 14/15/16 and the save chain stay intact."""

    def test_ticket14_card_edit_still_opens_and_loads_the_same_editor(self):
        self.assertIsNotNone(self.editor, "夹具：票14 容器还在")
        card = self.dlg.policy_card_widgets[RULE]
        button = card.findChild(QPushButton, "policyCardEdit")
        self.assertIsNotNone(button, "夹具：票14 规则卡编辑按钮还在")
        button.click()
        self.assertFalse(self.editor.isHidden(), "点规则卡编辑仍必须展开同一表单")
        self.assertEqual(self.dlg._current_policy_id, RULE)
        self.assertEqual(self.dlg.policy_desc.text(),
                         str(self.rules[RULE].get("description") or ""))

    def test_ticket15_inline_category_editor_still_works(self):
        card = next(w for w in self.dlg.category_cards.findChildren(QWidget, "categoryCard")
                    if w.property("categoryId") == "英语单词")
        button = card.findChild(QPushButton, "categoryCardEdit")
        self.assertIsNotNone(button, "夹具：票15 类别卡编辑按钮还在")
        button.click()
        layout = self.dlg.category_cards.layout()
        index = next(i for i in range(layout.count())
                     if layout.itemAt(i).widget() is card)
        self.assertIs(layout.itemAt(index + 1).widget(), self.dlg.category_editor,
                      "票17 不得破坏票15 的就地展开")

    def test_ticket16_decision_title_row_still_intact(self):
        page = _page(self.dlg)
        titles = [w for w in page.findChildren(QLabel, "section")
                  if w.text().strip() == "决策模型配置" and w.parentWidget() is page]
        self.assertEqual(len(titles), 1, "票16 的决策模型标题仍是页面直接子控件")
        self.assertIs(self.dlg.policy_advanced_toggle.parentWidget(), titles[0])

    def test_flush_still_writes_back_to_the_same_rule(self):
        self.dlg._on_policy_selected(RULE)
        self.dlg.policy_pattern.setText(PATTERN)
        self.dlg._flush_policy_rule()
        self.assertEqual(self.dlg.data["policy"]["rules"][RULE]["pattern"], PATTERN)
        other = next(r for r in self.dlg.data["policy"]["rules"] if r != RULE)
        self.assertNotEqual(self.dlg.data["policy"]["rules"][other].get("pattern"),
                            PATTERN)

    @property
    def rules(self):
        return self.dlg.data["policy"]["rules"]


if __name__ == "__main__":
    unittest.main()
