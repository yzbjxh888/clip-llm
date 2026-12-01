"""Ticket 16 gates: policy title and 展开决策配置 toggle share one row.

Hand-derived from .factory/04-tickets/16-policy-advance-inline-title.md and the
005 screenshot: title left, toggle right, no dedicated toggle row; the cards
below move up by the removed row. The toggle/fold/save chains stay unchanged.

Offscreen Qt, one QApplication, temporary XDG_CONFIG_HOME. No global
processEvents() (it crashes late in the full suite).
"""
import os
import tempfile
import unittest

os.environ["QT_QPA_PLATFORM"] = "offscreen"

from PySide6.QtWidgets import QApplication, QLabel, QPushButton, QWidget  # noqa: E402

from clipllm02 import load_defaults  # noqa: E402
from clipllm02.studio.settings_dialog import SettingsDialog  # noqa: E402

TITLE = "决策模型配置"
CATEGORY = "英语单词"


def setUpModule():
    global _APP
    _APP = QApplication.instance() or QApplication([])


def _title(dlg):
    page = dlg.policy_tab.widget()
    hits = [w for w in page.findChildren(QLabel, "section")
            if w.text().strip() == TITLE]
    if len(hits) != 1:
        raise AssertionError(f"夹具：{TITLE} 标题不唯一")
    return hits[0]


def _toggle_rows(page, toggle):
    pl = page.layout()
    rows = []
    for i in range(pl.count()):
        sub = pl.itemAt(i).layout()
        if sub is None:
            continue
        if any(sub.itemAt(j).widget() is toggle for j in range(sub.count())):
            rows.append(i)
    return rows


class _PolicyCase(unittest.TestCase):
    def setUp(self):
        self._old_xdg = os.environ.get("XDG_CONFIG_HOME")
        self._tmp = tempfile.TemporaryDirectory()
        os.environ["XDG_CONFIG_HOME"] = self._tmp.name
        self.dlg = SettingsDialog(load_defaults())
        self.dlg.show()
        self.dlg.tabs.setCurrentWidget(self.dlg.policy_tab)
        self.dlg.resize(1200, 760)
        self.page = self.dlg.policy_tab.widget()
        self.title = _title(self.dlg)
        self.toggle = self.dlg.policy_advanced_toggle

    def tearDown(self):
        self.dlg.close()
        self._tmp.cleanup()
        if self._old_xdg is None:
            os.environ.pop("XDG_CONFIG_HOME", None)
        else:
            os.environ["XDG_CONFIG_HOME"] = self._old_xdg


class TestTitleRow(_PolicyCase):
    """RED gates: the toggle is hosted by the title, not by its own page row."""

    def test_toggle_is_hosted_by_the_title_label(self):
        self.assertIs(
            self.toggle.parentWidget(), self.title,
            "开关必须放进标题所在的同一行（挂到标题 QLabel 的子布局）",
        )

    def test_title_and_toggle_are_on_the_same_visual_row(self):
        self.assertGreaterEqual(self.toggle.y(), 0)
        self.assertLessEqual(
            self.toggle.y() + self.toggle.height(), self.title.height() + 4,
            "开关必须落在标题这一行的高度范围内",
        )
        self.assertGreater(self.toggle.x(), self.title.width() // 2,
                           "开关必须在标题右侧")

    def test_toggle_no_longer_owns_a_page_row(self):
        self.assertEqual(_toggle_rows(self.page, self.toggle), [],
                         "开关不得再独占页面的一行")


class TestUnchangedChains(_PolicyCase):
    """GREEN at RED by design; only the title row layout changes."""

    def test_title_is_still_the_first_direct_page_widget(self):
        widgets = [self.page.layout().itemAt(i).widget()
                   for i in range(self.page.layout().count())]
        widgets = [w for w in widgets if w is not None]
        self.assertIs(widgets[0], self.title)
        self.assertEqual(widgets[0].objectName(), "section")
        self.assertEqual(widgets[0].text(), TITLE)

    def test_advanced_fold_still_toggles_and_relabels(self):
        before = self.toggle.text()
        self.assertFalse(self.toggle.isChecked(), "票据10：默认收起")
        self.assertTrue(self.dlg.decision_model_json_edit.isHidden(),
                        "票据10：默认收起时 JSON 框隐藏")
        self.toggle.click()
        self.assertTrue(self.toggle.isChecked())
        self.assertNotEqual(self.toggle.text(), before, "展开后文字应变化")
        self.assertFalse(self.dlg.decision_model_json_edit.isHidden(),
                         "展开后 JSON 框必须可见")
        self.toggle.click()
        self.assertFalse(self.toggle.isChecked())
        self.assertEqual(self.toggle.text(), before, "收起后文字应复原")
        self.assertTrue(self.dlg.decision_model_json_edit.isHidden(),
                        "再次收起后 JSON 框必须隐藏")

    def test_ticket15_inline_category_editor_still_works(self):
        card = next(w for w in self.dlg.category_cards.findChildren(QWidget, "categoryCard")
                    if w.property("categoryId") == CATEGORY)
        button = card.findChild(QPushButton, "categoryCardEdit")
        self.assertIsNotNone(button, "夹具：票15 的类别卡编辑按钮还在")
        button.click()
        layout = self.dlg.category_cards.layout()
        index = next(i for i in range(layout.count())
                     if layout.itemAt(i).widget() is card)
        self.assertIs(layout.itemAt(index + 1).widget(), self.dlg.category_editor,
                      "票16 不得破坏票15 的就地展开")


if __name__ == "__main__":
    unittest.main()
