"""自由模板（非决策模型路由）不得进入类别体系。

用户 2026-12-03 拍板（最彻底方案）：
- 初判界面的类别切换项、查询方式树的顶层分组 → 只显示决策模型路由
- 分类器 available_categories → 只返回决策模型路由，自由模板不被自动判中
- 提示词模板页本身仍能编辑自由模板（route_combo 不动）
"""
import os
import copy
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from clipllm02 import Settings, load_defaults
from clipllm02.classify import available_categories
from clipllm02.studio.settings_dialog import SettingsDialog

FREE = "命令行命令"   # 用户自建的自由模板（无 source_from_decision_model）


def _cfg_with_free_template():
    cfg = load_defaults().as_dict()
    cfg["routes"][FREE] = copy.deepcopy(cfg["routes"]["通用解析"])
    cfg["routes"][FREE].pop("source_from_decision_model", None)
    cfg["routes"][FREE]["label"] = FREE
    return cfg


class TestFreeTemplateOutOfCategories(unittest.TestCase):
    def test_available_categories_excludes_free_template(self):
        """分类器可选类别不含自由模板。"""
        s = Settings(_cfg_with_free_template())
        ids = [c.id for c in available_categories(s)]
        self.assertIn("中文词语", ids)
        self.assertNotIn(FREE, ids, "自由模板不应进入分类器可选类别")

    def test_classify_never_picks_free_template(self):
        """纯文本判定不会落到自由模板上。"""
        from clipllm02.classify import classify_text
        s = Settings(_cfg_with_free_template())
        result = classify_text("这是一段普通中文文本用于测试", s)
        self.assertNotEqual(result.category, FREE)
        self.assertNotIn(FREE, [c.id for c in result.candidates])

    def test_prompt_tree_excludes_free_template(self):
        """设置窗口查询方式树的顶层分组不含自由模板。"""
        app = QApplication.instance() or QApplication([])
        dlg = SettingsDialog(Settings(_cfg_with_free_template()))
        tops = [dlg.prompt_tree.topLevelItem(i).text(0)
                for i in range(dlg.prompt_tree.topLevelItemCount())]
        self.assertTrue(any("中文词语" in t for t in tops))
        self.assertFalse(any(FREE in t for t in tops),
                         f"查询方式树不应显示自由模板 {FREE}: {tops}")


if __name__ == "__main__":
    unittest.main()
