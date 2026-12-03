"""删除模板时保留查询方式，只清除引用并降级。

用户 2026-12-03 拍板（最终）：
- 自由模板（非决策模型绑定）可任意删除
- 删模板时**查询方式本身一律保留**，不连带删除
- 引用处理：template_route 清掉→回落主路由；主路由若指向被删模板→改指「通用解析」；
  includes 里的子项清掉
- 出厂绑定 / 图片识别模板仍不可删
"""
import os
import copy
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from clipllm02 import Settings, load_defaults
from clipllm02.studio.settings_dialog import SettingsDialog


def _make_dialog():
    app = QApplication.instance() or QApplication([])
    cfg = load_defaults().as_dict()
    rid = "测试自建模板"
    cfg["routes"][rid] = copy.deepcopy(cfg["routes"]["通用解析"])
    cfg["routes"][rid].pop("source_from_decision_model", None)
    cfg["routes"][rid]["label"] = rid
    cfg["intents"] = [
        {"id": "test.primary_ref", "label": "主路由引用", "primary_route": rid,
         "template_route": rid, "prompt_override": "", "includes": []},
        {"id": "test.template_ref", "label": "模板路由引用", "primary_route": "通用解析",
         "template_route": rid, "prompt_override": "", "includes": []},
        {"id": "test.include_ref", "label": "仅附加引用", "primary_route": "通用解析",
         "template_route": "通用解析", "prompt_override": "",
         "includes": [{"route_id": rid, "label": "附加"},
                      {"route_id": "英语单词", "label": "保留"}]},
        {"id": "test.unrelated", "label": "无关", "primary_route": "通用解析",
         "template_route": "通用解析", "prompt_override": "", "includes": []},
    ]
    dlg = SettingsDialog(Settings(cfg))
    return app, dlg, rid


class TestDeleteRouteKeepsIntents(unittest.TestCase):
    def test_all_intents_kept_and_refs_cleaned(self):
        """删模板后所有查询方式都保留，引用被清/降级。"""
        app, dlg, rid = _make_dialog()
        idx = dlg.route_combo.findData(rid)
        dlg.route_combo.setCurrentIndex(idx)
        dlg._delete_route()

        self.assertNotIn(rid, dlg.data.get("routes", {}))
        by_id = {i["id"]: i for i in dlg.data["intents"]}
        # 所有查询方式都保留
        for iid in ("test.primary_ref", "test.template_ref",
                    "test.include_ref", "test.unrelated"):
            self.assertIn(iid, by_id, f"{iid} 不该被连带删除")

        # 主路由指向被删模板 → 改指通用解析；template_route 也清/降级
        p = by_id["test.primary_ref"]
        self.assertEqual(p["primary_route"], "通用解析")
        self.assertNotEqual(p.get("template_route"), rid)

        # 只有 template_route 指向 → 清掉（回落主路由）
        t = by_id["test.template_ref"]
        self.assertNotEqual(t.get("template_route"), rid)
        self.assertEqual(t["primary_route"], "通用解析")

        # includes 子项：只清被删模板那项，保留其它
        inc = by_id["test.include_ref"]["includes"]
        self.assertFalse(any(x.get("route_id") == rid for x in inc))
        self.assertTrue(any(x.get("route_id") == "英语单词" for x in inc))

    def test_no_reference_allows_delete(self):
        """无任何引用时删除应成功，意图不变。"""
        app, dlg, rid = _make_dialog()
        dlg.data["intents"] = [{"id": "free", "label": "无关", "primary_route": "通用解析",
                                "template_route": "通用解析", "includes": []}]
        idx = dlg.route_combo.findData(rid)
        dlg.route_combo.setCurrentIndex(idx)
        dlg._delete_route()
        self.assertNotIn(rid, dlg.data.get("routes", {}))
        self.assertEqual([i["id"] for i in dlg.data["intents"]], ["free"])

    def test_builtin_template_still_guarded(self):
        """出厂绑定模板仍不可删。"""
        app, dlg, _ = _make_dialog()
        idx = dlg.route_combo.findData("英语单词")
        dlg.route_combo.setCurrentIndex(idx)
        dlg._delete_route()
        self.assertIn("英语单词", dlg.data.get("routes", {}))
        self.assertIn("不可删除", dlg.legacy_hint.text())


if __name__ == "__main__":
    unittest.main()
