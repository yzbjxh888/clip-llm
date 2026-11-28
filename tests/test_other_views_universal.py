"""Ticket 15 gate tests: other_views are universal, independent of confidence.

v21: build_menu 的 LOW（无分类结果）分支同样读取 other_views，底部
"其他视角"不再随内容切换成类别专属方式；未配置时回退到启用类别的代表方式。
These tests exercise the real menu builder; no network/UI.
"""
import unittest

from clipllm02 import (
    InputEnvelope, Preferences, build_menu, load_defaults, load_settings,
    preflight, suggest,
)

VIEW_IDS = (
    "view.origin", "view.development", "view.interpretation",
    "view.debate", "view.application", "view.comparison",
)


def menu_for(text, settings, prefs=None):
    env = InputEnvelope.for_text(text, source="test")
    s = suggest(env, preflight(env, settings), settings)
    return s, build_menu(s, settings, prefs or Preferences())


def other_ids(menu):
    return tuple(o.intent.id for o in menu.others)


class TestOtherViewsAreUniversal(unittest.TestCase):
    def setUp(self):
        self.settings = load_defaults()

    def test_low_confidence_shows_configured_views_not_domain_templates(self):
        s, menu = menu_for("   ", self.settings)   # 无分类结果 → LOW
        self.assertEqual(s.level, "LOW")
        self.assertEqual(other_ids(menu), VIEW_IDS)
        # 其他视角来自 other_views 配置，而不是任何类别专属查询方式
        self.assertTrue(all(o.intent.primary_route == "通用解析"
                            for o in menu.others))

    def test_views_identical_across_low_high_and_mixed(self):
        low = menu_for("   ", self.settings)[1]      # LOW（无分类结果）
        high = menu_for("break the ice", self.settings)[1]
        mixed = menu_for("NaCl", self.settings)[1]
        self.assertEqual(other_ids(low), VIEW_IDS)
        self.assertEqual(other_ids(high), VIEW_IDS)
        self.assertEqual(other_ids(mixed), VIEW_IDS)

    def test_low_confidence_uses_custom_view_not_hardcoded_six(self):
        """A distinct config must reach the LOW branch, not just the default six."""
        settings = load_settings({"other_views": {"items": [
            {"id": "custom_angle", "label": "专属解读角度",
             "prompt": "自定义提示词"},
        ]}})
        s, menu = menu_for("   ", settings)   # 无分类结果 → LOW
        self.assertEqual(s.level, "LOW")
        self.assertEqual(other_ids(menu), ("view.custom_angle",))
        self.assertEqual(menu.others[0].intent.label, "专属解读角度")

    def test_changing_decision_model_does_not_change_views(self):
        """B is independent from other_views (user Q1=C)."""
        data = self.settings.as_dict()
        data["decision_model_categories"]["my_test_category"] = "测试判别描述"
        edited = load_settings(data)
        s, menu = menu_for("   ", edited)   # 无分类结果 → LOW
        self.assertEqual(s.level, "LOW")
        self.assertEqual(other_ids(menu), VIEW_IDS)
        self.assertEqual(edited.data["other_views"], self.settings.data["other_views"])

    def test_domain_affinity_fallback_when_views_not_configured(self):
        settings = load_settings({"other_views": {"items": []}})
        self.assertEqual(settings.data["other_views"]["items"], [])
        low = menu_for("   ", settings)[1]      # 无分类结果 → LOW
        high = menu_for("break the ice", settings)[1]
        self.assertTrue(low.others)
        self.assertTrue(high.others)
        # 未配置其他视角时，底部回退到启用类别的代表方式（仍非 view.*）
        self.assertFalse(any(i.startswith("view.") for i in other_ids(low)))
        self.assertFalse(any(i.startswith("view.") for i in other_ids(high)))
        self.assertTrue(all(o.intent.primary_route in settings.routes
                            for o in low.others))
        self.assertTrue(all(o.intent.primary_route in settings.routes
                            for o in high.others))


if __name__ == "__main__":
    unittest.main()
