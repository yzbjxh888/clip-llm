import os
import unittest

os.environ["QT_QPA_PLATFORM"] = "offscreen"

from PySide6.QtWidgets import QApplication  # noqa: E402

from clipllm02 import (  # noqa: E402
    InputEnvelope, Preferences, build_menu, load_defaults, load_settings,
    preflight, sha256_text, suggest,
)
from clipllm02.studio.query_tab import QueryTab  # noqa: E402


def setUpModule():
    global _APP
    _APP = QApplication.instance() or QApplication([])


def make_menu(text, settings, prefs=None):
    env = InputEnvelope.for_text(text, source="test")
    policy = preflight(env, settings)
    s = suggest(env, policy, settings)
    return s, build_menu(s, settings, prefs or Preferences())


class TestDefaultIntent(unittest.TestCase):
    """推荐区非空就必须有默认项，否则回车 / 数字键没有落点。"""

    def test_default_never_missing(self):
        settings = load_defaults()
        for text in ("serendipity", "熵", "这是什么意思？",
                     "https://arxiv.org/abs/2411.01234 这篇讲什么",
                     "第一行没有句号\n第二行也没有"):
            with self.subTest(text=text):
                _, menu = make_menu(text, settings)
                self.assertTrue(menu.recommended, text)
                self.assertIsNotNone(menu.default_intent, text)
                self.assertIn(menu.default_intent,
                              [o.intent.id for o in menu.recommended])


class TestCategoryResolver(unittest.TestCase):
    def setUp(self):
        self.settings = load_defaults()

    def test_nacl_is_chem_and_latin_word(self):
        s, menu = make_menu("NaCl", self.settings)
        self.assertEqual(s.level, "HIGH")
        cls = s.classification
        self.assertIsNotNone(cls)
        self.assertEqual(cls.category, "化学物质")
        self.assertEqual(s.suggested_route, cls.category)
        self.assertEqual(menu.category, "化学物质")
        # 旧 domain_candidates={chem,en}：主类别占首枚 chip，字母词线索留在候选里
        self.assertIn("化学物质", {c.id for c in menu.category_chips})
        self.assertIn("英语单词", {c.id for c in cls.candidates})

    def test_emc2_is_math_and_physics(self):
        s, menu = make_menu("E=mc²", self.settings)
        self.assertEqual(s.level, "HIGH")
        cls = s.classification
        self.assertIsNotNone(cls)
        self.assertEqual(cls.category, "LaTeX 公式")
        self.assertEqual(s.suggested_route, cls.category)
        # 旧 {math, physics}：同一公式类别下推荐项要跨数学与物理两种方式
        picked = {o.intent.id for o in menu.recommended}
        self.assertTrue(any(i.startswith("math.") for i in picked), picked)
        self.assertTrue(any(i.startswith("physics.") for i in picked), picked)

    def test_phrase_category_is_high(self):
        s, menu = make_menu("break the ice", self.settings)
        self.assertEqual(s.level, "HIGH")
        self.assertEqual(s.classification.category, "英语短语")
        self.assertEqual(s.suggested_route, "英语短语")
        self.assertEqual(menu.category, "英语短语")
        self.assertIn("英语短语", {c.id for c in menu.category_chips})

    def test_no_classification_is_low_with_category_selector(self):
        env = InputEnvelope.for_text("   ", source="test")
        policy = preflight(env, self.settings)
        s = suggest(env, policy, self.settings)
        menu = build_menu(s, self.settings)
        self.assertEqual(s.level, "LOW")
        self.assertIsNone(s.classification)
        self.assertTrue(menu.recommended)          # 自动出菜单，不强制两步
        self.assertIsNotNone(menu.default_intent)
        self.assertEqual(menu.domain_chips, ())    # 领域 chip 已彻底退出
        # 无初判时下拉仍由全部启用类别补齐，用户照样能选类别
        tab = QueryTab(self.settings)
        tab.set_context(env, policy, s, menu)
        chip_ids = set(tab._chip_ids)
        enabled_routes = {rid for rid, pack in self.settings.routes.items()
                          if pack.get("enabled", True)}
        self.assertGreater(len(chip_ids), 1)
        self.assertTrue(chip_ids.issubset(enabled_routes))

    def test_scores_are_heuristic_not_probability(self):
        s, _ = make_menu("NaCl", self.settings)
        self.assertTrue(all(0 < c.score <= 1 for c in s.domain_candidates))
        self.assertTrue(all(c.evidence for c in s.domain_candidates))


class TestMenuBuilder(unittest.TestCase):
    def setUp(self):
        self.settings = load_defaults()

    def test_recommended_and_other_sections(self):
        _, menu = make_menu("NaCl", self.settings)
        self.assertTrue(menu.recommended)
        self.assertEqual(len(menu.recommended),
                         sum(1 for i in self.settings.intents
                             if i.enabled and i.primary_route == "化学物质"
                             and not i.free_input_only))
        self.assertGreaterEqual(len(menu.recommended), 4)   # 领域专属选项充足
        ids = {o.intent.id for o in menu.recommended}
        self.assertIn("chem.legacy", ids)
        self.assertTrue(any(o.section == "other" for o in menu.others))
        self.assertTrue(all(o.intent.domains for o in menu.others))

    def test_labels_are_goal_language(self):
        _, menu = make_menu("NaCl", self.settings)
        for option in menu.recommended + menu.others:
            self.assertNotIn("route", option.intent.label.lower())
            self.assertTrue(option.intent.label)

    def test_disabled_domain_removes_chips_and_intents(self):
        settings = load_settings({"feature_switches": {"en_query": False}})
        s, menu = make_menu("NaCl", settings)
        self.assertNotIn("en", [c.id for c in menu.domain_chips])
        for option in menu.recommended + menu.others:
            self.assertNotIn("en", option.intent.domains)
        self.assertTrue(menu.recommended)      # 化学仍可用

    def test_disabling_phrase_route(self):
        settings = load_settings({"routes": {"英语短语": {"enabled": False}}})
        _, menu = make_menu("break the ice", settings)
        enabled_routes = {o.intent.primary_route for o in menu.recommended + menu.others}
        self.assertNotIn("英语短语", enabled_routes)
        grayed = {o.intent.id for o in menu.grayed}
        self.assertIn("en.phrase.legacy", grayed)

    def test_hidden_disabled_items(self):
        settings = load_settings({"menu": {"show_disabled_items": "hidden"}})
        _, menu = make_menu("NaCl", settings)
        self.assertEqual(menu.grayed, ())

    def test_preference_only_sets_default(self):
        text = "NaCl"
        prefs = Preferences(last={sha256_text(text): "chem.legacy"})
        _, menu = make_menu(text, self.settings, prefs)
        self.assertEqual(menu.default_intent, "chem.legacy")
        self.assertTrue(menu.recommended)       # 排序变化不影响选项集合

    def test_formats_and_tools_are_config_driven(self):
        _, menu = make_menu("NaCl", self.settings)
        self.assertIn("static", menu.formats)
        self.assertTrue(menu.tools)
        self.assertTrue(menu.free_input["enabled"])
        self.assertEqual(menu.free_input["modes"], ["instruction", "prompt"])
        self.assertTrue(menu.free_input["style_refs"])

    def test_image_menu_uses_image_intents(self):
        """截图后图片模板就是「查询方式」（推荐区），其他角度仍是通用视角。"""
        from clipllm02 import AssetRef, InputEnvelope, build_menu, preflight, suggest
        asset = AssetRef("a" * 16, "image/png", "a" * 16, "memory://a")
        env = InputEnvelope.for_image(asset)
        s = suggest(env, preflight(env, self.settings), self.settings)
        menu = build_menu(s, self.settings)
        ids = {o.intent.id for o in menu.recommended}
        self.assertTrue(ids.intersection({"image.ocr", "image.explain"}))
        self.assertIn("annotate", menu.formats)

    def test_menu_has_no_model_calls(self):
        # 纯本地对象构造：MenuModel 里不应出现任何 prompt 正文或 API 字段
        _, menu = make_menu("NaCl", self.settings)
        blob = str(menu.as_dict())
        self.assertNotIn("api_key", blob)
        self.assertNotIn("system_prompt", blob)


if __name__ == "__main__":
    unittest.main()
