"""Ticket 13 gates: image-default combo lives only on the model-and-image tab.

Hand-derived from .factory/04-tickets/13-image-default-combo-move.md and the
002 screenshot: the "图片默认排最前" label + combo must move out of the prompt
template page and sit directly below "启用图片识别" on 模型与图片.

Offscreen Qt, one QApplication, temporary XDG_CONFIG_HOME so the real config
is never touched. No global processEvents() (it crashes late in the full suite).
"""
import os
import tempfile
import unittest

os.environ["QT_QPA_PLATFORM"] = "offscreen"

from PySide6.QtWidgets import (  # noqa: E402
    QApplication, QComboBox, QFormLayout, QLabel, QWidget,
)

from clipllm02 import load_defaults  # noqa: E402
from clipllm02.studio.settings_dialog import SettingsDialog  # noqa: E402

LABEL = "图片默认排最前"
OCR_ID = "image.ocr"                 # hand-picked from authoritative intents
OCR_LABEL = "提取文字与公式（LaTeX）"    # 票23：image.ocr 显示名，功能/prompt 未变
OTHER_ID = "image.table"             # a second real intent for the save gate
ROUTE = "中文词语"

def setUpModule():
    global _APP
    _APP = QApplication.instance() or QApplication([])


def _chain(widget):
    out = []
    p = widget
    while p is not None:
        out.append(p)
        p = p.parentWidget()
    return out


def _model_form(dlg):
    page = dlg.model_tab.widget()
    for form in page.findChildren(QFormLayout):
        for i in range(form.rowCount()):
            item = form.itemAt(i, QFormLayout.SpanningRole)
            if item is not None and item.widget() is dlg.vision_enabled_check:
                return form, i
    raise AssertionError("夹具：模型页找不到含「启用图片识别」的 form 行")


def _label_in(dlg, tab):
    hits = [w for w in tab.findChildren(QLabel) if w.text().strip() == LABEL]
    return hits


class _ComboMoveCase(unittest.TestCase):
    def setUp(self):
        self._old_xdg = os.environ.get("XDG_CONFIG_HOME")
        self._tmp = tempfile.TemporaryDirectory()
        os.environ["XDG_CONFIG_HOME"] = self._tmp.name
        self.dlg = SettingsDialog(load_defaults())
        self.dlg.show()
        self.dlg.tabs.setCurrentWidget(self.dlg.model_tab)

    def tearDown(self):
        self.dlg.close()
        self._tmp.cleanup()
        if self._old_xdg is None:
            os.environ.pop("XDG_CONFIG_HOME", None)
        else:
            os.environ["XDG_CONFIG_HOME"] = self._old_xdg


class TestComboMoved(_ComboMoveCase):
    """RED gates: location changes; the data source and wiring do not."""

    def test_combo_and_label_live_on_model_tab_not_prompts_page(self):
        combo = self.dlg.image_default_combo
        chain = _chain(combo)
        self.assertIn(self.dlg.model_tab, chain,
                      "「图片默认排最前」下拉必须挂在模型与图片页")
        self.assertNotIn(self.dlg.prompts_tab, chain,
                         "提示词模板页不得再容纳该下拉")
        labels = _label_in(self.dlg, self.dlg.model_tab)
        self.assertEqual(len(labels), 1, "模型页必须恰有一个该标签")

    def test_combo_is_form_row_directly_below_vision_enabled_check(self):
        form, chk_row = _model_form(self.dlg)
        self.assertLess(chk_row + 1, form.rowCount(),
                        "「启用图片识别」下必须还有一行")
        label_item = form.itemAt(chk_row + 1, QFormLayout.LabelRole)
        field_item = form.itemAt(chk_row + 1, QFormLayout.FieldRole)
        label = label_item.widget() if label_item is not None else None
        self.assertIsNotNone(label, "新行必须有标签")
        self.assertEqual(label.text().strip(), LABEL,
                         "紧跟「启用图片识别」的必须是「图片默认排最前」行")
        self.assertIsNotNone(field_item, "新行必须有字段控件")
        self.assertIs(field_item.widget(), self.dlg.image_default_combo,
                      "该行的字段必须就是 image_default_combo")

    def test_prompts_page_has_no_image_default_control_at_all(self):
        self.assertEqual(_label_in(self.dlg, self.dlg.prompts_tab), [],
                         "提示词模板页不得再出现「图片默认排最前」标签")
        self.assertNotIn(
            self.dlg.image_default_combo,
            self.dlg.prompts_tab.findChildren(QWidget),
            "提示词模板页不得再出现该下拉；全软件只保留一处",
        )


class TestUnchangedChains(_ComboMoveCase):
    """GREEN at RED by design; this ticket only moves the parent layout."""

    def test_options_and_save_wiring_untouched(self):
        combo = self.dlg.image_default_combo
        idx = combo.findData(OCR_ID)
        self.assertGreaterEqual(idx, 0, f"夹具：缺少 {OCR_ID}")
        self.assertEqual(combo.itemText(idx), OCR_LABEL,
                         f"{OCR_ID} 的显示文字必须是「{OCR_LABEL}」")
        other = combo.findData(OTHER_ID)
        self.assertGreaterEqual(other, 0, f"夹具：缺少 {OTHER_ID}")
        combo.setCurrentIndex(other)
        self.assertEqual(
            self.dlg.data.get("desktop_vision_intent"), OTHER_ID,
            "选中图片方式仍必须写回 desktop_vision_intent 同一键",
        )

    def test_options_stay_correct_after_template_select_and_rebuild(self):
        combo = self.dlg.image_default_combo
        before = [(combo.itemText(i), combo.itemData(i))
                  for i in range(combo.count())]
        current = combo.currentData()
        route_index = self.dlg.route_combo.findData(ROUTE)
        self.assertGreaterEqual(route_index, 0, f"夹具：没有路由 {ROUTE}")
        self.dlg.route_combo.setCurrentIndex(route_index)
        self.dlg._rebuild_route_combo()
        after = [(combo.itemText(i), combo.itemData(i))
                 for i in range(combo.count())]
        self.assertEqual(after, before,
                         "选中模板/重建下拉后，图片方式选项不得变化")
        self.assertEqual(combo.currentData(), current,
                         "刷新不得改动当前默认图片方式")


if __name__ == "__main__":
    unittest.main()
