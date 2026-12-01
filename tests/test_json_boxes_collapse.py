"""Ticket 10 gates: two JSON boxes collapse into default-closed 高级设置 areas.

RED first: no collapse controls exist, so the structure/visual gates below fail
with a named "缺少折叠控件" assertion. Behavior guards (derive, save, dirty,
error and disabled paths) are green at RED by design: the ticket must NOT change
those chains. Every guard is counter-provable at close.

Offscreen Qt with one QApplication. Persistence gates write a real settings.json
under a temporary XDG_CONFIG_HOME and patch urlopen (no network).
"""
import hashlib
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ["QT_QPA_PLATFORM"] = "offscreen"

from PySide6.QtWidgets import (  # noqa: E402
    QAbstractButton, QApplication, QDialogButtonBox, QLabel, QPushButton,
)
from clipllm02 import load_defaults  # noqa: E402
from clipllm02.studio import config as config_mod  # noqa: E402
from clipllm02.studio.settings_dialog import SettingsDialog  # noqa: E402
from tests._json_editor_v10 import editor_json, set_editor_prompt  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]

# Hand-derived from CHANGE-2026-12-01-advanced-settings-collapse.md / ticket 10.
DEFAULT_INSTRUCTIONS = "从候选类别中选择与输入最匹配的一个；无法确定时选 通用解析。"
CUSTOM_INSTRUCTIONS = "折叠票据专属指令：只按能否直接解释输入判类，其余一律选通用解析。"
CUSTOM_PROMPT = "折叠票据专属提示词：请用跨学科、多角度的方式解释输入。"
CUSTOM_QUERY_TYPE = "structured"
DERIVE_CATEGORY = "折叠票据专属类别"
DERIVE_DESCRIPTION = "折叠票据专属判别描述：按笔画数分层解释"
GENERAL_NOTE_V14 = (
    '决策模型配置：这一个框管两件事。\n'
    '① 第一行 "_instructions" 管"怎么判"：改引号里的文字就能改判别指令。\n'
    '② 其余每行 "类别名": "判别描述" 管"有哪些类"：新增一行＝新增一个类别（模板页自动生成同名派生模板，使用默认通用结构化模板，可再改）；删掉一行＝连带删掉那个模板；改判别描述＝只改变决策模型按什么判断，不改模板文案。含「通用解析」兜底，别删。\n'
    '删掉 "_instructions" 这一行或留空 → 保存后回退内置默认指令，不会写死进配置。\n'
    '写错 JSON 格式只会提示、不会保存。改完点「保存并派生模板」，再点右下角「确定」才真正存盘。'
)

# Captured pre-flight (before any edit). Frozen by handoff §4 / CHANGE §四.6.
FROZEN_HASHES = {
    "src/clipllm02/settings.py":
        "18e64755aeffa38f6b2a38420193e1ef9e8ca515134bf5d30cb0589a392168eb",
    "src/clipllm02/prompts.py":
        "c73e7a344306b821f253418d070234c2bbd1a7a2cd667ba6bde08977149eaff9",
    "src/clipllm02/studio/json_render.py":
        "2c400357089701aab0b76742f4cb2c48a0e54a63ae68114feb981d619b50ef72",
    "src/clipllm02/studio/app.py":
        "d0fbd6d24a79b302d4db5192c043d8b059fd7b522c4a6481f2ef703f5b7c5221",
    "pyproject.toml":
        "2d948f05558f9119c0e2fcc241655cbb6a555d4d6a7f93c4fd54e6e1b9ded973",
    "src/clipllm02/__init__.py":
        "220e1e2e30fa869c159b1d5531b39c1ef276fff2af14182cf77b1024a030d35c",
}


def setUpModule():
    global _APP
    _APP = QApplication.instance() or QApplication([])


def _need(dlg, attr):
    """Named RED instead of an opaque AttributeError when a control is absent."""
    widget = getattr(dlg, attr, None)
    if widget is None:
        raise AssertionError(f"缺少折叠控件 {attr}（票据10 高级设置）")
    return widget


def _policy_widgets(dlg):
    page = dlg.policy_tab.widget()
    layout = page.layout()
    return [layout.itemAt(i).widget() for i in range(layout.count())
            if layout.itemAt(i).widget() is not None]


def _note_widget(dlg):
    return next((w for w in _policy_widgets(dlg)
                 if isinstance(w, QLabel) and w.text() == GENERAL_NOTE_V14), None)


def _select_first_route(dlg):
    """The combo starts with no selection; drive the real widget to select one."""
    rid = None
    for i in range(dlg.route_combo.count()):
        candidate = dlg.route_combo.itemData(i)
        if candidate:
            rid = candidate
            break
    if rid is None:
        raise AssertionError("夹具必须能在下拉里找到一条真实路由")
    idx = dlg.route_combo.findData(rid)
    dlg.route_combo.setCurrentIndex(idx)
    if dlg.route_combo.currentData() != rid:
        raise AssertionError("夹具未能选中路由")
    return rid


def _flat(dlg):
    return json.loads(dlg.decision_model_json_edit.toPlainText())


def _set_flat(dlg, pack):
    dlg.decision_model_json_edit.setPlainText(
        json.dumps(pack, ensure_ascii=False, indent=2))


def _pack(dlg, *, instructions=DEFAULT_INSTRUCTIONS, add=None, drop=()):
    pack = {"_instructions": instructions}
    for key, value in (dlg.data.get("decision_model_categories") or {}).items():
        if key not in drop:
            pack[key] = value
    if add:
        pack.update(add)
    return pack


class TestAdvancedSectionStructure(unittest.TestCase):
    """RED gates: real collapse controls, default collapsed, anchors intact."""

    def setUp(self):
        self.dlg = SettingsDialog(load_defaults())

    def tearDown(self):
        self.dlg.close()

    def test_toggles_are_real_widgets_in_the_right_pages(self):
        pt = _need(self.dlg, "policy_advanced_toggle")
        rt = _need(self.dlg, "route_advanced_toggle")
        self.assertIsInstance(pt, QAbstractButton)
        self.assertIsInstance(rt, QAbstractButton)
        self.assertIn("高级设置", pt.text())
        self.assertIn("高级设置", rt.text())
        page = self.dlg.policy_tab.widget()
        rpage = self.dlg.prompts_tab.widget()
        self.assertEqual(len(page.findChildren(QAbstractButton,
                                               "policyAdvancedToggle")), 1,
                         "拦截页必须恰有一个高级设置开关且已进布局")
        self.assertEqual(len(rpage.findChildren(QAbstractButton,
                                                "routeAdvancedToggle")), 1,
                         "模板页必须恰有一个高级设置开关且已进布局")

    def test_default_is_collapsed_and_content_is_hidden(self):
        pt = _need(self.dlg, "policy_advanced_toggle")
        rt = _need(self.dlg, "route_advanced_toggle")
        self.assertFalse(pt.isChecked(), "决策页高级设置默认必须收起")
        self.assertFalse(rt.isChecked(), "模板页高级设置默认必须收起")
        note = _note_widget(self.dlg)
        self.assertIsNotNone(note, "拦截页缺少 v14 逐字说明")
        for name, widget in (("说明文字", note),
                             ("JSON 框", self.dlg.decision_model_json_edit),
                             ("派生按钮", self.dlg.decision_model_json_apply)):
            self.assertTrue(widget.isHidden(), f"默认收起时{name}必须隐藏")
        self.assertTrue(self.dlg.route_prompt.isHidden(),
                        "默认收起时模板 JSON 框必须隐藏")

    def test_anchors_stay_visible_while_content_is_collapsed(self):
        _need(self.dlg, "policy_advanced_toggle")
        _need(self.dlg, "route_advanced_toggle")
        widgets = _policy_widgets(self.dlg)
        self.assertTrue(widgets, "拦截页顶层布局为空")
        title = widgets[0]
        self.assertEqual(title.text(), "决策模型配置")
        self.assertFalse(title.isHidden(), "『决策模型配置』标题必须常显")
        self.assertFalse(self.dlg.category_cards.isHidden(), "类别卡必须常显")
        self.assertFalse(self.dlg.route_label_edit.isHidden(), "显示名必须常显")
        self.assertFalse(self.dlg.field_cards.isHidden(), "字段卡必须常显")

    def test_click_expands_then_collapses_both_sections(self):
        pt = _need(self.dlg, "policy_advanced_toggle")
        rt = _need(self.dlg, "route_advanced_toggle")
        pt_text, rt_text = pt.text(), rt.text()
        pt.click()
        rt.click()
        self.assertTrue(pt.isChecked())
        self.assertTrue(rt.isChecked())
        self.assertFalse(self.dlg.decision_model_json_edit.isHidden(),
                         "点击后决策 JSON 框必须展开")
        self.assertFalse(self.dlg.route_prompt.isHidden(),
                         "点击后模板 JSON 框必须展开")
        self.assertNotEqual(pt.text(), pt_text, "展开态必须有可见的状态提示")
        self.assertNotEqual(rt.text(), rt_text, "展开态必须有可见的状态提示")
        pt.click()
        rt.click()
        self.assertTrue(self.dlg.decision_model_json_edit.isHidden())
        self.assertTrue(self.dlg.route_prompt.isHidden())
        self.assertEqual(pt.text(), pt_text)
        self.assertEqual(rt.text(), rt_text)

    def test_expanded_state_matches_before_screenshot(self):
        pt = _need(self.dlg, "policy_advanced_toggle")
        rt = _need(self.dlg, "route_advanced_toggle")
        pt.click()
        rt.click()
        note = _note_widget(self.dlg)
        self.assertIsNotNone(note)
        self.assertFalse(note.isHidden())
        self.assertEqual(note.text(), GENERAL_NOTE_V14,
                         "展开后说明文字必须与现状逐字一致")
        pack = _flat(self.dlg)
        self.assertEqual(next(iter(pack)), "_instructions")
        self.assertEqual(pack["_instructions"], DEFAULT_INSTRUCTIONS)
        apply_buttons = [b for b in self.dlg.policy_tab.widget().findChildren(
            QPushButton) if b.text() == "保存并派生模板"]
        self.assertEqual(len(apply_buttons), 1)
        self.assertFalse(apply_buttons[0].isHidden())
        _select_first_route(self.dlg)
        route_pack = editor_json(self.dlg)
        self.assertIn("prompt", route_pack)
        self.assertIn("query_type", route_pack,
                      "展开后必须仍能看到 query_type 编辑入口")

    # --- GREEN-at-RED regression guards: original layout order is untouched --
    def test_original_policy_order_is_preserved(self):
        widgets = _policy_widgets(self.dlg)
        self.assertEqual(widgets[0].objectName(), "section")
        self.assertEqual(widgets[0].text(), "决策模型配置")
        note = _note_widget(self.dlg)
        self.assertIsNotNone(note)
        self.assertEqual(widgets.index(note), 1, "总说明必须紧贴总标题")
        self.assertEqual(widgets.index(note) + 1,
                         widgets.index(self.dlg.decision_model_json_edit))
        rules_idx = next(i for i, w in enumerate(widgets)
                         if isinstance(w, QLabel) and w.text() == "拦截规则")
        self.assertLess(widgets.index(self.dlg.decision_model_json_apply),
                        rules_idx)
        self.assertEqual(len(self.dlg.policy_tab.widget().findChildren(
            QPushButton, "decisionModelJsonApply")), 0)  # no duplicate by name


class _TempConfigHome(unittest.TestCase):
    def setUp(self):
        self._old_xdg = os.environ.get("XDG_CONFIG_HOME")
        self._tmp = tempfile.TemporaryDirectory()
        os.environ["XDG_CONFIG_HOME"] = self._tmp.name
        self.dlg = None

    def tearDown(self):
        if self.dlg is not None:
            self.dlg.close()
        self._tmp.cleanup()
        if self._old_xdg is None:
            os.environ.pop("XDG_CONFIG_HOME", None)
        else:
            os.environ["XDG_CONFIG_HOME"] = self._old_xdg

    def _disk(self):
        path = config_mod.config_path()
        self.assertTrue(path.exists(), f"save_config 未写盘：{path}")
        return json.loads(path.read_text(encoding="utf-8"))

    def _ok(self):
        self.dlg.findChild(QDialogButtonBox).button(QDialogButtonBox.Ok).click()


class TestAdvancedSectionBehavior(_TempConfigHome):
    """Drive the real widgets; never call a save/apply handler directly."""

    def setUp(self):
        super().setUp()
        self._net = patch("urllib.request.urlopen",
                          side_effect=AssertionError("no real network"))
        self._net.start()
        self.dlg = SettingsDialog(load_defaults())

    def tearDown(self):
        self._net.stop()
        super().tearDown()

    def test_toggling_never_mutates_data_dirty_or_editor_text(self):
        pt = _need(self.dlg, "policy_advanced_toggle")
        rt = _need(self.dlg, "route_advanced_toggle")
        before = json.dumps(self.dlg.data, ensure_ascii=False, sort_keys=True)
        dirty_before = self.dlg._decision_model_json_user_edited
        policy_text = self.dlg.decision_model_json_edit.toPlainText()
        route_text = self.dlg.route_prompt.toPlainText()
        status_before = self.dlg.status_hint.text()
        for _ in range(2):
            pt.click()
            rt.click()
        self.assertEqual(json.dumps(self.dlg.data, ensure_ascii=False,
                                    sort_keys=True), before)
        self.assertEqual(self.dlg._decision_model_json_user_edited, dirty_before,
                         "折叠/展开不得触发误 dirty")
        self.assertEqual(self.dlg.decision_model_json_edit.toPlainText(),
                         policy_text)
        self.assertEqual(self.dlg.route_prompt.toPlainText(), route_text)
        self.assertEqual(self.dlg.status_hint.text(), status_before)

    # --- GREEN-at-RED regression guards: save/derive/error/disabled unchanged -
    def test_derive_still_works_with_box_collapsed(self):
        self.assertNotIn(CUSTOM_INSTRUCTIONS,
                         str(self.dlg.data.get("decision_model_instructions") or ""))
        self.assertNotIn(DERIVE_CATEGORY,
                         self.dlg.data.get("decision_model_categories") or {})
        _set_flat(self.dlg, _pack(self.dlg, instructions=CUSTOM_INSTRUCTIONS,
                                 add={DERIVE_CATEGORY: DERIVE_DESCRIPTION}))
        # 隐藏按钮仍必须自己接线；下面的断言在『确定』之前，排除 dirty 兜底路径。
        self.dlg.decision_model_json_apply.click()
        self.assertIn("已应用并派生模板", self.dlg.status_hint.text(),
                      "派生按钮必须仍接线，不能只靠右下角确定兜底")
        self.assertEqual(self.dlg.data["decision_model_instructions"],
                         CUSTOM_INSTRUCTIONS)
        self.assertIn(DERIVE_CATEGORY, self.dlg.data["routes"])
        self.assertIn(DERIVE_CATEGORY, self.dlg.data["route_prompts"])
        self.assertFalse(self.dlg._decision_model_json_user_edited)
        self._ok()
        self.assertEqual(self.dlg.result(), 1)
        disk = self._disk()
        self.assertEqual(disk["decision_model_instructions"], CUSTOM_INSTRUCTIONS)
        self.assertIn(DERIVE_CATEGORY, disk["routes"])

    def test_prompt_and_query_type_persist_with_box_hidden(self):
        rid = _select_first_route(self.dlg)
        pack = editor_json(self.dlg)
        pack["prompt"] = CUSTOM_PROMPT
        pack["query_type"] = CUSTOM_QUERY_TYPE
        self.dlg.route_prompt.setPlainText(
            json.dumps(pack, ensure_ascii=False, indent=2))
        self._ok()
        self.assertEqual(self.dlg.result(), 1)
        disk = self._disk()
        self.assertEqual(disk["route_prompts"][rid], CUSTOM_PROMPT)
        self.assertEqual(disk["routes"][rid]["query_type"], CUSTOM_QUERY_TYPE)

    def test_error_state_stays_persistent_and_blocks_ok(self):
        self.dlg.decision_model_json_edit.setPlainText("{ 这不是合法 JSON")
        self._ok()
        self.assertNotEqual(self.dlg.result(), 1, "解析错误时确定不得接受")
        self.assertIn("⚠", self.dlg.status_hint.text(),
                      "失败不弹错，用常驻 ⚠ 提示")
        self.assertFalse(config_mod.config_path().exists(), "错误时绝不写盘")

    def test_disabled_guards_unchanged_after_toggling(self):
        pt = _need(self.dlg, "policy_advanced_toggle")
        rt = _need(self.dlg, "route_advanced_toggle")
        self.assertTrue(self.dlg.route_prompt.isEnabled(),
                        "隐藏不得等于禁用：模板 JSON 框仍需可用")
        derive = self.dlg.decision_model_json_apply
        self.assertTrue(derive.isEnabled(), "派生按钮不得被折叠禁用")
        pt.click()
        rt.click()
        self.assertTrue(self.dlg.route_prompt.isEnabled())
        self.assertTrue(derive.isEnabled())

    def test_empty_editor_content_survives_toggle_without_new_error(self):
        rt = _need(self.dlg, "route_advanced_toggle")
        _select_first_route(self.dlg)
        self.dlg.route_prompt.setPlainText("")
        warning = self.dlg.status_hint.text()
        self.assertIn("⚠", warning, "夹具：空 JSON 触发既有解析错误提示")
        rt.click()
        self.assertFalse(self.dlg.route_prompt.isHidden())
        self.assertEqual(self.dlg.route_prompt.toPlainText(), "")
        self.assertEqual(self.dlg.status_hint.text(), warning,
                         "展开动作本身不得新增或清除错误提示")


class TestFrozenArtifacts(unittest.TestCase):
    def test_frozen_file_hashes_match_baseline(self):
        for rel, expected in FROZEN_HASHES.items():
            with self.subTest(path=rel):
                actual = hashlib.sha256((ROOT / rel).read_bytes()).hexdigest()
                self.assertEqual(actual, expected, f"冻结文件被改动：{rel}")


if __name__ == "__main__":
    unittest.main()
