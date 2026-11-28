"""票据 36 / v21 拆分保留：原 tests/test_always_on_domain_combo_v12.py 中的纯 build_menu 用例。

删除的是依赖 MenuWindow / DesktopApp 的控件与端到端用例；类别清单、判定项置顶、
未动契约三条保留。全部 offscreen；真实网络调用会被 NoNetworkCase 拦截成失败。
"""
import os

os.environ["QT_QPA_PLATFORM"] = "offscreen"

import unittest  # noqa: E402
from dataclasses import replace as dc_replace  # noqa: E402
from unittest.mock import patch  # noqa: E402

from PySide6.QtWidgets import QApplication  # noqa: E402

from clipllm02 import (  # noqa: E402
    InputEnvelope, Preferences, build_menu, load_defaults, preflight, suggest,
)
from clipllm02.classify import available_categories  # noqa: E402
from clipllm02.models import Category, Classification  # noqa: E402
from clipllm02.suggest import vision_category  # noqa: E402
from clipllm02.desktop import gateway as gateway_mod  # noqa: E402


def setUpModule():
    global _APP
    _APP = QApplication.instance() or QApplication([])


# 出厂路由顺序（图片识别是图片专用，不算文本类别下拉）。判定项故意取顺序
# 靠后的化学物质：避免"恰好本来就是第一个"的巧合绿。
ALL_TEXT_CATEGORIES = ("英语单词", "英语短语", "中文词语", "中文句解",
                       "中文答疑", "中文段落", "LaTeX 公式", "代码",
                       "通用解析", "化学物质")
EXPECTED_ALL = set(ALL_TEXT_CATEGORIES)
JUDGED_ID = "化学物质"
JUDGED_LABEL = "化学物质"
EXPECTED_JUDGED_FIRST = (JUDGED_ID, "英语单词", "英语短语", "中文词语",
                         "中文句解", "中文答疑", "中文段落", "LaTeX 公式",
                         "代码", "通用解析")


class NoNetworkCase(unittest.TestCase):
    def setUp(self):
        blocker = patch.object(
            gateway_mod.urllib.request, "urlopen",
            side_effect=AssertionError("票据 28 禁止真实网络调用"))
        blocker.start()
        self.addCleanup(blocker.stop)


def make_high_context(text="serendipity", judged_id=JUDGED_ID,
                      judged_label=JUDGED_LABEL):
    """构造 HIGH（有分类结果）上下文；判定项靠后，其余候选按路由顺序。"""
    settings = load_defaults()
    env = InputEnvelope.for_text(text, source="test")
    policy = preflight(env, settings)
    base = suggest(env, policy, settings)
    vision = vision_category(settings)
    candidates = tuple(
        Category(id=c.id, label=c.label, enabled=c.enabled,
                 evidence="候选类别：测试夹具")
        for c in available_categories(settings)
        if c.enabled and c.id != judged_id and c.id != vision
    )
    cls = Classification(category=judged_id, label=judged_label,
                         reason="测试夹具", candidates=candidates)
    s = dc_replace(base, classification=cls, level="HIGH")
    return settings, env, policy, s, build_menu(s, settings, Preferences())


class TestChipsCoverAllCategories(NoNetworkCase):
    """HIGH 有判定结果时下拉也要列出全部可用文本类别。"""

    def test_high_chips_cover_all_available_categories(self):
        _, _, _, _, menu = make_high_context()
        ids = [c.id for c in menu.category_chips]
        self.assertEqual(set(ids), EXPECTED_ALL)
        self.assertEqual(len(ids), len(ALL_TEXT_CATEGORIES))   # 不重复
        self.assertNotIn("图片识别", ids)   # 图片类别不进文本类别下拉
        self.assertEqual(menu.domain_chips, ())


class TestJudgedCategoryFirst(NoNetworkCase):
    """判定类别置顶，其余按 settings.routes 的顺序。"""

    def test_high_judged_category_first_rest_in_route_order(self):
        _, _, _, _, menu = make_high_context()
        ids = tuple(c.id for c in menu.category_chips)
        self.assertEqual(ids, EXPECTED_JUDGED_FIRST)
        self.assertEqual(ids[0], JUDGED_ID)


class TestUntouchedContracts(NoNetworkCase):
    """回归守卫：v12 明确不动的字段/链路，RED 阶段就应绿。"""

    def test_high_category_chips_still_reflect_classification(self):
        settings, env, policy, s, menu = make_high_context()
        cls = Classification(category="英语短语", label="英语短语",
                             reason="测试夹具", candidates=())
        with_cls = dc_replace(s, classification=cls)
        built = build_menu(with_cls, settings, Preferences())
        self.assertEqual(built.category_chips[0].id, "英语短语")
        self.assertEqual(built.level, "HIGH")


if __name__ == "__main__":
    unittest.main()
