"""Ticket 19 gates: remove the visible residue, keep the compat objects.

Objects stay parented/laid out (7 files, 22 gate references); only their
visibility changes. The catch-all hint renders blank but keeps one line and
its text() (an existing gate asserts a phrase in it).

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

ORPHANS = ("命中方式", "正则", "特征", "说明")
RULE = "url"


def setUpModule():
    global _APP
    _APP = QApplication.instance() or QApplication([])


class _ResidueCase(unittest.TestCase):
    def setUp(self):
        self._old_xdg = os.environ.get("XDG_CONFIG_HOME")
        self._tmp = tempfile.TemporaryDirectory()
        os.environ["XDG_CONFIG_HOME"] = self._tmp.name
        self.dlg = SettingsDialog(load_defaults())
        self.dlg.show()
        self.dlg.tabs.setCurrentWidget(self.dlg.policy_tab)
        self.dlg.resize(1200, 760)
        self.page = self.dlg.policy_tab.widget()
        titles = [w for w in self.page.findChildren(QLabel, "section")
                  if w.text().strip() == "规则设置" and w.parentWidget() is self.page]
        self.assertEqual(len(titles), 1, "夹具：兼容标题必须仍在对象树里")
        self.title = titles[0]
        self.toggle = self.dlg.findChild(QPushButton, "policyRuleToggle")
        self.compat = self.dlg.findChild(QWidget, "policyRuleEditor")
        self.hint = self.dlg.findChild(QLabel, "categoryCardDisabledHint")
        for widget in (self.toggle, self.compat, self.hint):
            self.assertIsNotNone(widget, "夹具：兼容对象不得被物理删除")

    def tearDown(self):
        self.dlg.close()
        self._tmp.cleanup()
        if self._old_xdg is None:
            os.environ.pop("XDG_CONFIG_HOME", None)
        else:
            os.environ["XDG_CONFIG_HOME"] = self._old_xdg


class TestResidueRemoved(_ResidueCase):
    """RED gates: nothing from the old bottom block is visible."""

    def test_bottom_title_and_toggle_are_not_visible(self):
        self.assertTrue(self.title.isHidden(), "底部「规则设置」标题必须从界面移除")
        self.assertFalse(self.toggle.isVisible(), "「收起规则设置」开关不得再可见")

    def test_compat_form_labels_never_resurface(self):
        # 即使兼容开关被程序触发，四个孤立标签也不能重新露出
        self.toggle.click()
        self.assertFalse(self.compat.isHidden(), "夹具：兼容容器被展开")
        labels = [w for w in self.compat.findChildren(QLabel)
                  if w.text().strip() in ORPHANS]
        self.assertEqual(len(labels), 4, "夹具：四个 QFormLayout 标签仍在对象树")
        for label in labels:
            self.assertTrue(label.isHidden(),
                            f"孤立标签「{label.text()}」不得再可见")

    def test_hint_renders_blank_and_keeps_one_line_height(self):
        text = self.hint.text()
        self.assertTrue(
            text == "" or "transparent" in self.hint.styleSheet()
            or "rgba(0, 0, 0, 0)" in self.hint.styleSheet(),
            "通用解析提示必须在界面上不可见（文字清空或透明渲染）",
        )
        self.assertFalse(self.hint.isHidden(), "QLabel 对象仍须在版面中")
        self.assertGreaterEqual(self.hint.minimumHeight(),
                                self.hint.fontMetrics().height(),
                                "必须保留一行高度，版面不跳动")
        self.assertLessEqual(self.hint.minimumHeight(), 40,
                             "只保留一行，不得撑高")


class TestGatesStillGreen(_ResidueCase):
    """GREEN at RED by design: 22 old references + ticket-18 interaction."""

    def test_ticket18_card_edit_panel_still_works(self):
        card = self.dlg.policy_card_widgets[RULE]
        button = card.findChild(QPushButton, "policyCardEdit")
        self.assertIsNotNone(button, "夹具：票18 规则卡编辑入口还在")
        button.click()
        panel = self.dlg.findChild(QWidget, "policyRuleCardEditor")
        self.assertIsNotNone(panel, "夹具：票18 面板还在")
        self.assertFalse(panel.isHidden(), "卡片就地编辑面板必须照常弹出")
        self.assertIsNotNone(panel.findChild(QPushButton, "policyRuleCardOk"))
        self.assertIsNotNone(panel.findChild(QPushButton, "policyRuleCardCancel"))

    def test_ticket17_structural_gates_still_hold(self):
        self.assertIs(self.title.parentWidget(), self.page)
        self.assertIs(self.toggle.parentWidget(), self.title)
        widgets = [self.page.layout().itemAt(i).widget()
                   for i in range(self.page.layout().count())]
        widgets = [w for w in widgets if w is not None]
        self.assertEqual(widgets.index(self.compat), widgets.index(self.title) + 1)

    def test_ticket14_compat_container_still_loads_on_card_edit(self):
        self.dlg.policy_card_widgets[RULE].findChild(
            QPushButton, "policyCardEdit").click()
        self.assertFalse(self.compat.isHidden(), "票14：兼容容器仍按门要求展开")
        self.assertEqual(self.dlg._current_policy_id, RULE)
        self.assertEqual(self.dlg.policy_desc.text(),
                         str(self.dlg.data["policy"]["rules"][RULE].get(
                             "description") or ""))

    def test_existing_hint_text_gate_still_satisfied(self):
        # test_category_card_delete.py::test_catch_all_delete_disabled_with_persistent_reason
        self.assertIn("兜底类别不可删", self.hint.text())


if __name__ == "__main__":
    unittest.main()
