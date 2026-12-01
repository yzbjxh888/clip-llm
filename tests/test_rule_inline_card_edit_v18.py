"""Ticket 18 gates: rule card edit opens an inline panel with 取消/确定.

Hand-derived from .factory/00-decisions/CHANGE-2026-12-01-rule-inline-card-edit.md:
copy the decision-model category editor (ticket 15), not ticket 17's toggle.
Earlier gates (14/15/16/17) are kept GREEN at RED and never rewritten.

Offscreen Qt, one QApplication, temporary XDG_CONFIG_HOME. No global
processEvents() (it crashes late in the full suite).
"""
import os
import tempfile
import unittest

os.environ["QT_QPA_PLATFORM"] = "offscreen"

from PySide6.QtWidgets import (  # noqa: E402
    QApplication, QFormLayout, QFrame, QHBoxLayout, QLabel, QPushButton,
    QLineEdit, QComboBox, QWidget,
)

from clipllm02 import load_defaults  # noqa: E402
from clipllm02.studio.settings_dialog import SettingsDialog  # noqa: E402

RULE = "url"
PATTERN_OK = "T18_确定才写_"
PATTERN_CANCEL = "T18_取消不写_"
FIELDS = ("命中方式", "正则", "特征", "说明")


def setUpModule():
    global _APP
    _APP = QApplication.instance() or QApplication([])


class _RuleCardEditCase(unittest.TestCase):
    def setUp(self):
        self._old_xdg = os.environ.get("XDG_CONFIG_HOME")
        self._tmp = tempfile.TemporaryDirectory()
        os.environ["XDG_CONFIG_HOME"] = self._tmp.name
        self.dlg = SettingsDialog(load_defaults())
        self.dlg.show()
        self.dlg.tabs.setCurrentWidget(self.dlg.policy_tab)
        self.dlg.resize(1200, 760)
        self.rules = self.dlg.data["policy"]["rules"]
        self.other = next(r for r in self.rules
                          if r != RULE and r not in ("empty", "too_long"))

    def tearDown(self):
        self.dlg.close()
        self._tmp.cleanup()
        if self._old_xdg is None:
            os.environ.pop("XDG_CONFIG_HOME", None)
        else:
            os.environ["XDG_CONFIG_HOME"] = self._old_xdg

    def _panel(self):
        panel = self.dlg.findChild(QWidget, "policyRuleCardEditor")
        self.assertIsNotNone(panel, "缺少卡片就地面板 policyRuleCardEditor")
        return panel

    def _card_index(self, rid):
        card = self.dlg.policy_card_widgets[rid]
        layout = self.dlg.policy_cards.layout()
        for i in range(layout.count()):
            if layout.itemAt(i).widget() is card:
                return i
        raise AssertionError(f"夹具：规则卡 {rid} 不在卡片容器里")

    def _click_edit(self, rid):
        button = self.dlg.policy_card_widgets[rid].findChild(
            QPushButton, "policyCardEdit")
        self.assertIsNotNone(button, f"夹具：规则卡 {rid} 无编辑按钮")
        button.click()

    def _panel_button(self, object_name, text):
        button = self._panel().findChild(QPushButton, object_name)
        self.assertIsNotNone(button, f"面板缺少按钮 {object_name}")
        self.assertEqual(button.text(), text)
        return button


class TestInlineCardEdit(_RuleCardEditCase):
    """RED gates: card-local panel with 取消/确定 and deferred writes."""

    def test_edit_opens_panel_directly_below_that_card(self):
        panel = self._panel()
        self.assertTrue(panel.isHidden(), "未点编辑时面板必须隐藏")
        self._click_edit(RULE)
        index = self._card_index(RULE)
        layout = self.dlg.policy_cards.layout()
        self.assertFalse(panel.isHidden(), "点卡编辑必须就地展开面板")
        self.assertIs(layout.itemAt(index + 1).widget(), panel,
                      "面板必须插在被点规则卡正下方")
        self.assertEqual(panel.frameShape(), QFrame.NoFrame,
                         "面板不得有独立卡片边框")

    def test_panel_has_four_rows_and_right_aligned_cancel_ok(self):
        panel = self._panel()
        form = panel.findChild(QFormLayout)
        self.assertIsNotNone(form, "面板必须有四行表单布局")
        labels = []
        for i in range(form.rowCount()):
            item = form.itemAt(i, QFormLayout.LabelRole)
            if item is not None and item.widget() is not None:
                labels.append(item.widget().text().strip())
        for expected in FIELDS:
            self.assertIn(expected, labels, f"面板缺少字段行 {expected}")
        cancel = self._panel_button("policyRuleCardCancel", "取消")
        ok = self._panel_button("policyRuleCardOk", "确定")
        row = next((panel.layout().itemAt(i).layout()
                    for i in range(panel.layout().count())
                    if panel.layout().itemAt(i).layout() is not None
                    and any(panel.layout().itemAt(i).layout().itemAt(j).widget()
                            is ok for j in range(
                                panel.layout().itemAt(i).layout().count()))),
                   None)
        self.assertIsNotNone(row, "取消/确定必须同处一行")
        self.assertIsNotNone(row.itemAt(0).spacerItem(),
                             "按钮行前置 stretch，才能右下对齐")
        self.assertIn(cancel, [row.itemAt(j).widget()
                               for j in range(row.count())])
        self.assertIn(ok, [row.itemAt(j).widget() for j in range(row.count())])

    def test_field_changes_do_not_write_until_ok(self):
        panel = self._panel()
        self._click_edit(RULE)
        before = dict(self.rules[RULE])
        field = panel.findChild(QLineEdit, "policyRuleCardPattern")
        self.assertIsNotNone(field, "面板缺少正则输入框")
        field.setText(PATTERN_OK)
        self.assertEqual(self.rules[RULE], before, "改字段不得立刻写草稿")
        self._panel_button("policyRuleCardOk", "确定").click()
        self.assertEqual(self.rules[RULE]["pattern"], PATTERN_OK,
                         "点确定才写回该规则")

    def test_cancel_discards_and_hides_the_panel(self):
        panel = self._panel()
        self._click_edit(RULE)
        before = dict(self.rules[RULE])
        panel.findChild(QLineEdit, "policyRuleCardPattern").setText(
            PATTERN_CANCEL)
        self._panel_button("policyRuleCardCancel", "取消").click()
        self.assertEqual(self.rules[RULE], before, "取消不得写草稿")
        self.assertTrue(panel.isHidden(), "取消只收起面板")

    def test_edit_another_card_moves_the_panel(self):
        panel = self._panel()
        self._click_edit(RULE)
        first_index = self._card_index(RULE) + 1
        self._click_edit(self.other)
        second_index = self._card_index(self.other) + 1
        layout = self.dlg.policy_cards.layout()
        self.assertIs(layout.itemAt(second_index).widget(), panel,
                      "点另一张卡编辑，面板必须移到那张卡下方")
        self.assertNotEqual(first_index, second_index)
        self.assertEqual(self.dlg._policy_card_edit_id, self.other,
                         "旧编辑必须取消，当前编辑目标切换到新卡")


class TestUnchangedChains(_RuleCardEditCase):
    """GREEN at RED by design: tickets 14/15/16/17 and the save chain stay."""

    def test_ticket14_compat_editor_still_loads_on_card_edit(self):
        compat = self.dlg.findChild(QWidget, "policyRuleEditor")
        self.assertIsNotNone(compat, "夹具：票14 容器还在")
        self.assertTrue(compat.isHidden())
        self._click_edit(RULE)
        self.assertFalse(compat.isHidden(), "票14：点卡编辑仍须展开兼容容器")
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
        self.assertIs(layout.itemAt(index + 1).widget(), self.dlg.category_editor)

    def test_ticket16_decision_title_row_still_intact(self):
        page = self.dlg.policy_tab.widget()
        titles = [w for w in page.findChildren(QLabel, "section")
                  if w.text().strip() == "决策模型配置" and w.parentWidget() is page]
        self.assertEqual(len(titles), 1)
        self.assertIs(self.dlg.policy_advanced_toggle.parentWidget(), titles[0])

    def test_ticket17_toggle_still_expands_compat_editor(self):
        toggle = self.dlg.findChild(QPushButton, "policyRuleToggle")
        self.assertIsNotNone(toggle, "夹具：票17 同行开关还在")
        compat = self.dlg.findChild(QWidget, "policyRuleEditor")
        compat.setVisible(False)
        toggle.click()
        self.assertFalse(compat.isHidden(), "票17：点开关仍须展开兼容编辑器")
        self.assertTrue(toggle.text().startswith("收起规则设置"))
        toggle.click()
        self.assertTrue(compat.isHidden())

    def test_explicit_flush_still_writes_to_the_same_rule(self):
        self.dlg._on_policy_selected(RULE)
        self.dlg.policy_pattern.setText(PATTERN_OK)
        self.dlg._flush_policy_rule()
        self.assertEqual(self.rules[RULE]["pattern"], PATTERN_OK)


if __name__ == "__main__":
    unittest.main()
