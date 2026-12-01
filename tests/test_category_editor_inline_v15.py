"""Ticket 15 gates: category editor opens inline below the clicked card.

Hand-derived from .factory/04-tickets/15-category-editor-inline.md: the editor
must leave the intercept page's bottom and live in the cards container, inserted
right after whichever card's 编辑 button was clicked (first and last included).

Offscreen Qt, one QApplication, temporary XDG_CONFIG_HOME. No global
processEvents() (it crashes late in the full suite).
"""
import os
import tempfile
import unittest

os.environ["QT_QPA_PLATFORM"] = "offscreen"

from PySide6.QtWidgets import QApplication, QPushButton, QWidget  # noqa: E402

from clipllm02 import load_defaults  # noqa: E402
from clipllm02.studio.settings_dialog import SettingsDialog  # noqa: E402

CATEGORY = "英语单词"          # real factory category, hand-picked from existing gates
RULE = "url"                   # real rule, hand-picked from the ticket-14 gates


def setUpModule():
    global _APP
    _APP = QApplication.instance() or QApplication([])


class _InlineCase(unittest.TestCase):
    def setUp(self):
        self._old_xdg = os.environ.get("XDG_CONFIG_HOME")
        self._tmp = tempfile.TemporaryDirectory()
        os.environ["XDG_CONFIG_HOME"] = self._tmp.name
        self.dlg = SettingsDialog(load_defaults())
        self.dlg.show()
        self.dlg.tabs.setCurrentWidget(self.dlg.policy_tab)
        self.cards = self.dlg.category_cards
        self.editor = self.dlg.category_editor
        self.ids = list(self.dlg.data["decision_model_categories"])

    def tearDown(self):
        self.dlg.close()
        self._tmp.cleanup()
        if self._old_xdg is None:
            os.environ.pop("XDG_CONFIG_HOME", None)
        else:
            os.environ["XDG_CONFIG_HOME"] = self._old_xdg

    def _card(self, cid):
        hits = [w for w in self.cards.findChildren(QWidget, "categoryCard")
                if w.property("categoryId") == str(cid)]
        self.assertEqual(len(hits), 1, f"夹具：类别卡 {cid} 不唯一")
        return hits[0]

    def _card_index(self, cid):
        card = self._card(cid)
        layout = self.cards.layout()
        for i in range(layout.count()):
            if layout.itemAt(i).widget() is card:
                return i
        raise AssertionError(f"夹具：类别卡 {cid} 不在卡片容器布局里")

    def _click_edit(self, cid):
        button = self._card(cid).findChild(QPushButton, "categoryCardEdit")
        self.assertIsNotNone(button, f"夹具：类别卡 {cid} 无编辑按钮")
        button.click()


class TestEditorInline(_InlineCase):
    """RED gates: editor lives in the cards container, right below the clicked card."""

    def test_editor_parent_is_the_cards_container(self):
        self.assertIs(
            self.editor.parentWidget(), self.cards,
            "编辑面板必须挂在类别卡容器内，而不是整页末尾",
        )

    def test_edit_first_card_opens_editor_directly_below_it(self):
        cid = self.ids[0]
        self._click_edit(cid)
        index = self._card_index(cid)
        layout = self.cards.layout()
        self.assertFalse(self.editor.isHidden(), "点编辑后面板必须可见")
        self.assertIs(
            layout.itemAt(index + 1).widget(), self.editor,
            "编辑面板必须紧跟在被点卡片正下方",
        )

    def test_edit_last_card_opens_editor_directly_below_it(self):
        cid = self.ids[-1]
        self._click_edit(cid)
        index = self._card_index(cid)
        layout = self.cards.layout()
        self.assertFalse(self.editor.isHidden(), "点最后一张卡也必须展开面板")
        self.assertLess(index + 1, layout.count(),
                        "最后一张卡正下方必须有就地展开的面板")
        self.assertIs(
            layout.itemAt(index + 1).widget(), self.editor,
            "最后一张卡的面板也必须紧随其后，不得留在页尾",
        )
        self.assertEqual(index + 1, layout.count() - 1,
                         "面板必须是卡片容器内最后一项（就地展开）")


class TestUnchangedChains(_InlineCase):
    """GREEN at RED by design: only the editor's parent/placement changes."""

    def test_editor_hidden_by_default(self):
        self.assertTrue(self.editor.isHidden(), "默认不得展开类别编辑面板")

    def test_start_edit_category_still_fills_fields(self):
        self.dlg._start_edit_category(CATEGORY)
        self.assertEqual(self.dlg.category_name_edit.text(), CATEGORY)
        self.assertEqual(
            self.dlg.category_description_edit.text(),
            str(self.dlg.data["decision_model_categories"][CATEGORY]),
        )
        self.assertFalse(self.editor.isHidden())

    def test_ticket14_rule_card_edit_still_works(self):
        card = self.dlg.policy_card_widgets[RULE]
        button = card.findChild(QPushButton, "policyCardEdit")
        self.assertIsNotNone(button, "夹具：票 14 的规则卡编辑按钮还在")
        button.click()
        rule_editor = self.dlg.findChild(QWidget, "policyRuleEditor")
        self.assertIsNotNone(rule_editor, "夹具：票 14 的规则编辑容器还在")
        self.assertFalse(rule_editor.isHidden(),
                         "票 15 不得破坏票 14 的规则卡编辑弹出")


if __name__ == "__main__":
    unittest.main()
