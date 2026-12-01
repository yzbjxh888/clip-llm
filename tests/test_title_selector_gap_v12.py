"""Ticket 12 gates: prompt-page selector row must sit at the top.

Hand-derived from the ticket .factory/04-tickets/12-title-selector-gap.md and
the 001 screenshot: the gap between the section header and the
"请选择模板 / ＋新增模板 / 删除选中" row is a layout stretching artifact.

Offscreen Qt, one QApplication. A temporary XDG_CONFIG_HOME keeps the real
user config untouched.
"""
import os
import tempfile
import unittest

os.environ["QT_QPA_PLATFORM"] = "offscreen"

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtWidgets import QApplication, QWidget  # noqa: E402

from clipllm02 import load_defaults  # noqa: E402
from clipllm02.studio.settings_dialog import SettingsDialog  # noqa: E402

ROUTE = "中文词语"          # real factory route, hand-picked from authoritative data
TOP_TOLERANCE = 12         # page top margin is 6px; allow a small safety margin


def setUpModule():
    global _APP
    _APP = QApplication.instance() or QApplication([])


def _page_and_combo(dlg):
    page = dlg.prompts_tab.widget()
    if page is None:
        raise AssertionError("夹具：提示词模板页未构建")
    return page, dlg.route_combo


def _row_item(page, combo):
    """Return (index, QLayoutItem) of the layout that holds route_combo."""
    pl = page.layout()
    for index in range(pl.count()):
        item = pl.itemAt(index)
        sub = item.layout()
        if sub is None:
            continue
        for j in range(sub.count()):
            if sub.itemAt(j).widget() is combo:
                return index, item
    raise AssertionError("夹具：找不到下拉行布局")


def _widget_item(page, widget):
    pl = page.layout()
    for index in range(pl.count()):
        item = pl.itemAt(index)
        if item.widget() is widget:
            return index, item
    raise AssertionError("夹具：目标控件不在页布局里")


class _PromptsLayoutCase(unittest.TestCase):
    def setUp(self):
        self._old_xdg = os.environ.get("XDG_CONFIG_HOME")
        self._tmp = tempfile.TemporaryDirectory()
        os.environ["XDG_CONFIG_HOME"] = self._tmp.name
        self.dlg = SettingsDialog(load_defaults())
        self.dlg.show()
        self.dlg.tabs.setCurrentWidget(self.dlg.prompts_tab)
        self.dlg.resize(1200, 760)
        # Do NOT call QApplication.processEvents() here: in the full suite it
        # delivers posted events for QObjects other modules already deleted and
        # crashes the interpreter. show()+resize() already activate this layout.

    def tearDown(self):
        self.dlg.close()
        self._tmp.cleanup()
        if self._old_xdg is None:
            os.environ.pop("XDG_CONFIG_HOME", None)
        else:
            os.environ["XDG_CONFIG_HOME"] = self._old_xdg


class TestContentSticksToTop(_PromptsLayoutCase):
    """RED gates: no selected template -> the selector row must not sink."""

    def test_selector_row_is_near_page_top_when_no_template_selected(self):
        page, combo = _page_and_combo(self.dlg)
        self.assertIsNone(combo.currentData(), "夹具：默认必须停在占位项")
        self.assertTrue(
            self.dlg.findChild(QWidget, "routeAttributePanel").isHidden(),
            "夹具：未选中时属性区必须隐藏",
        )
        _, row = _row_item(page, combo)
        y = row.geometry().y()
        self.assertLessEqual(
            y, TOP_TOLERANCE,
            f"未选中模板时下拉行必须贴顶，实测 page 内 y={y}（页高 {page.height()}）",
        )

    def test_trailing_stretch_absorbs_leftover_page_height(self):
        """Structural gate: the extra height goes to a spacer, not into the row."""
        page, _ = _page_and_combo(self.dlg)
        pl = page.layout()
        last = pl.itemAt(pl.count() - 1)
        spacer = last.spacerItem() if last is not None else None
        self.assertIsNotNone(
            spacer, "页布局末尾必须是可伸缩空白，吸走剩余高度"
        )
        self.assertTrue(
            spacer.expandingDirections() & Qt.Vertical,
            "末尾空白必须允许纵向伸展",
        )
        self.assertGreaterEqual(
            last.geometry().height(), 100,
            "末尾空白必须实际吃掉剩余高度，实测 "
            f"{last.geometry().height()}",
        )


class TestUnchangedChains(_PromptsLayoutCase):
    """GREEN at RED by design; this ticket must not alter these behaviors."""

    def test_attribute_panel_stays_below_selector_row_when_selected(self):
        page, combo = _page_and_combo(self.dlg)
        index = combo.findData(ROUTE)
        self.assertGreaterEqual(index, 0, f"夹具：下拉里没有路由 {ROUTE}")
        combo.setCurrentIndex(index)
        page.layout().activate()        # local only; no global event processing
        panel = self.dlg.findChild(QWidget, "routeAttributePanel")
        self.assertFalse(panel.isHidden(), "选中后属性区必须显示")
        _, row = _row_item(page, combo)
        _, panel_item = _widget_item(page, panel)
        self.assertGreater(
            panel_item.geometry().y(),
            row.geometry().y() + row.geometry().height(),
            "选中后属性区必须仍排在下拉行之后，内容顺序不变",
        )


if __name__ == "__main__":
    unittest.main()
