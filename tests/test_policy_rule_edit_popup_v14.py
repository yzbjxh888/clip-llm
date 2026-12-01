"""Ticket 14 gates: rule form hidden until a card's 编辑 button is clicked.

Hand-derived from .factory/04-tickets/14-policy-rule-edit-popup.md and the
003 screenshot: the four-row 规则设置 form is a shared editor that must be
hidden by default and opened only from a rule card's 编辑 button.

Offscreen Qt, one QApplication, temporary XDG_CONFIG_HOME. No global
processEvents() (it crashes late in the full suite).
"""
import os
import tempfile
import unittest

os.environ["QT_QPA_PLATFORM"] = "offscreen"

from PySide6.QtWidgets import (  # noqa: E402
    QApplication, QLabel, QPushButton, QWidget,
)

from clipllm02 import load_defaults  # noqa: E402
from clipllm02.studio.settings_dialog import SettingsDialog  # noqa: E402

RULE = "url"                       # real factory rule, hand-picked from existing gates
PATTERN = "T14_手写正则_"           # distinctive literal the incumbent cannot produce
FIELDS = ("policy_detector", "policy_pattern", "policy_feature", "policy_desc")


def setUpModule():
    global _APP
    _APP = QApplication.instance() or QApplication([])


class _RuleCase(unittest.TestCase):
    def setUp(self):
        self._old_xdg = os.environ.get("XDG_CONFIG_HOME")
        self._tmp = tempfile.TemporaryDirectory()
        os.environ["XDG_CONFIG_HOME"] = self._tmp.name
        self.dlg = SettingsDialog(load_defaults())
        self.dlg.show()
        self.rules = self.dlg.data["policy"]["rules"]

    def tearDown(self):
        self.dlg.close()
        self._tmp.cleanup()
        if self._old_xdg is None:
            os.environ.pop("XDG_CONFIG_HOME", None)
        else:
            os.environ["XDG_CONFIG_HOME"] = self._old_xdg

    def _editor(self):
        editor = self.dlg.findChild(QWidget, "policyRuleEditor")
        self.assertIsNotNone(editor, "缺少规则编辑容器 policyRuleEditor")
        return editor

    def _edit_button(self, rid):
        card = self.dlg.policy_card_widgets[rid]
        button = card.findChild(QPushButton, "policyCardEdit")
        self.assertIsNotNone(button, f"规则卡 {rid} 缺少「编辑」按钮")
        return button


class TestEditorHiddenByDefault(_RuleCase):
    """RED gates: the four-row form is a container hidden until 编辑 is clicked."""

    def test_rule_editor_is_hidden_and_owns_all_four_fields(self):
        editor = self._editor()
        self.assertTrue(editor.isHidden(), "未点编辑时规则表单整块必须隐藏")
        titles = [w for w in editor.findChildren(QLabel)
                  if w.text().strip() == "规则设置"]
        self.assertEqual(len(titles), 1, "「规则设置」标题必须在编辑容器内")
        for name in FIELDS:
            widget = getattr(self.dlg, name, None)
            self.assertIsNotNone(widget, f"缺少字段 {name}")
            self.assertIn(widget, editor.findChildren(QWidget),
                          f"{name} 必须收进规则编辑容器")

    def test_every_rule_card_has_an_edit_button(self):
        self.assertTrue(self.dlg.policy_card_widgets, "夹具：必须有规则卡")
        for rid in self.dlg.policy_card_widgets:
            button = self._edit_button(rid)
            self.assertEqual(button.text().strip(), "编辑")

    def test_clicking_edit_opens_editor_and_loads_that_rule(self):
        editor = self._editor()
        self._edit_button(RULE).click()
        self.assertFalse(editor.isHidden(), "点卡片「编辑」后表单必须弹出")
        self.assertEqual(self.dlg._current_policy_id, RULE,
                         "点编辑必须载入被点的那条规则")
        self.assertEqual(
            self.dlg.policy_desc.text(),
            str(self.rules[RULE].get("description") or ""),
            "编辑面板必须显示该规则自己的说明",
        )

    def test_selecting_card_body_alone_does_not_open_editor(self):
        editor = self._editor()
        self.dlg.policy_card_widgets[RULE].selected.emit(RULE)
        self.assertTrue(editor.isHidden(),
                        "只有点「编辑」才弹表单；点卡片本身不得弹出")


class TestUnchangedChains(_RuleCase):
    """GREEN at RED by design; only visibility/placement changes."""

    def test_card_selection_still_loads_form_fields(self):
        self.dlg.policy_card_widgets[RULE].selected.emit(RULE)
        self.assertEqual(self.dlg._current_policy_id, RULE,
                         "原有「点选卡片载入表单」行为不变")
        self.assertEqual(
            self.dlg.policy_desc.text(),
            str(self.rules[RULE].get("description") or ""),
            "原有字段回填行为不变",
        )

    def test_flush_policy_rule_still_writes_back_to_same_rule(self):
        self.dlg._on_policy_selected(RULE)      # existing fill path, no new UI
        self.dlg.policy_pattern.setText(PATTERN)
        self.dlg._flush_policy_rule()
        self.assertEqual(self.rules[RULE]["pattern"], PATTERN,
                         "改动必须写回被编辑的那条规则")
        other = next(r for r in self.rules if r != RULE)
        self.assertNotEqual(self.rules[other].get("pattern"), PATTERN,
                            "不得写到别的规则上")


if __name__ == "__main__":
    unittest.main()
