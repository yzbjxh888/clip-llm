"""票据 38 / 变更 v22 验收门禁：决策模型失效回退本地分类 + 顶栏不显示 fallback 首项。

每个断言都针对真实代码行为；文档 gate 断言「新增章节存在」而非「旧文案不存在」
（docs 07/08 本来就没有 FR-020 段落，那种断言是 vacuous green）。
"""
import json
import os

os.environ["QT_QPA_PLATFORM"] = "offscreen"

import unittest  # noqa: E402
from dataclasses import replace as dc_replace  # noqa: E402
from importlib import import_module  # noqa: E402
from pathlib import Path  # noqa: E402
from unittest.mock import patch  # noqa: E402

from PySide6.QtWidgets import QApplication  # noqa: E402

from clipllm02 import (  # noqa: E402
    AssetRef, InputEnvelope, build_menu, load_defaults, preflight, suggest,
)
from clipllm02.desktop import gateway as gateway_mod  # noqa: E402
from clipllm02.models import Classification  # noqa: E402
from clipllm02.studio.query_tab import QueryTab  # noqa: E402
from clipllm02 import settings as settings_mod  # noqa: E402

suggest_mod = import_module("clipllm02.suggest")
ROOT = Path(__file__).resolve().parents[1]
NEW_NOTICE = "已用本地分类"
OLD_NOTICE = "请手动选择查询方式"


def setUpModule():
    global _APP
    _APP = QApplication.instance() or QApplication([])


def _decision_settings():
    return settings_mod.load_settings({"short_classifier_source": "decision_model"})


def _out_for(text, settings=None, *, patch_model=True):
    settings = settings or _decision_settings()
    env = InputEnvelope.for_text(text)
    policy = preflight(env, settings)
    base = suggest(env, policy, settings)
    if patch_model:
        with patch("clipllm02.suggest.short_tier_classification",
                   return_value=None):
            out = suggest_mod.suggest_with_short_source(env, policy, settings)
    else:
        out = suggest_mod.suggest_with_short_source(env, policy, settings)
    return settings, env, policy, base, out


class TestFallbackBehavior(unittest.TestCase):
    def test_decision_failure_falls_back_to_local_classification(self):
        settings, env, policy, base, out = _out_for("NaCl")
        self.assertIsNotNone(out.classification,
                             "decision-model failure must fall back to local")
        self.assertEqual(out.classification.category, "化学物质")
        self.assertEqual(out.classification.reason, "chem")
        self.assertNotEqual(out.classification.reason, "decision_model")
        self.assertEqual(out.level, "HIGH")
        self.assertEqual(out.suggested_route, "化学物质")
        self.assertTrue(any(NEW_NOTICE in w for w in out.warnings))
        self.assertFalse(any(OLD_NOTICE in w for w in out.warnings))

    def test_blank_text_failure_does_not_fabricate_a_category(self):
        """本地无结果且被放行时，回退分支不得伪造 HIGH（RED 阶段即绿）。"""
        data = load_defaults().as_dict()
        data["short_classifier_source"] = "decision_model"
        for key in ("empty", "no_letters"):
            data["policy"]["rules"][key]["enabled"] = False
        settings = settings_mod.load_settings(data)
        env = InputEnvelope.for_text("   ")
        policy = preflight(env, settings)
        self.assertTrue(policy.allowed)
        base = suggest(env, policy, settings)
        self.assertIsNone(base.classification)
        with patch("clipllm02.suggest.short_tier_classification",
                   return_value=None):
            out = suggest_mod.suggest_with_short_source(env, policy, settings)
        self.assertIsNone(out.classification)
        self.assertEqual(out.level, "LOW")
        self.assertIsNone(out.suggested_route)
        self.assertTrue(any("请手动选择查询方式" in w for w in out.warnings))

    def test_fallback_notice_only_for_short_decision_failure(self):
        """边界守卫：本地来源 / 中段 / 图片都不触发回退提示（RED 阶段即绿）。"""
        # 本地来源（显式构造：固件默认已是 decision_model，这里要测的是本地分支）
        local = settings_mod.load_settings({"short_classifier_source": "local_classifier"})
        env = InputEnvelope.for_text("NaCl")
        policy = preflight(env, local)
        with patch.object(gateway_mod, "request_route",
                          side_effect=AssertionError("model must not be called")):
            out_local = suggest_mod.suggest_with_short_source(env, policy, local)
        self.assertFalse(any(NEW_NOTICE in w for w in out_local.warnings))

        # 中段（>80 字符）
        settings, env, policy, base, out_mid = _out_for("这是一段中文段落。" * 12)
        self.assertFalse(any(NEW_NOTICE in w for w in out_mid.warnings))

        # 图片输入
        s = _decision_settings()
        asset = AssetRef("a" * 16, "image/png", "a" * 16, "memory://a")
        image_env = InputEnvelope.for_image(asset)
        image_policy = preflight(image_env, s)
        with patch.object(gateway_mod, "request_route",
                          side_effect=AssertionError("model must not be called")):
            out_image = suggest_mod.suggest_with_short_source(
                image_env, image_policy, s)
        self.assertFalse(any(NEW_NOTICE in w for w in out_image.warnings))

    def test_decision_model_success_is_untouched(self):
        """回归守卫：模型有结果时仍用模型类别，不出现回退提示（RED 阶段即绿）。"""
        settings = _decision_settings()
        env = InputEnvelope.for_text("NaCl")
        policy = preflight(env, settings)
        model_result = Classification(category="中文答疑", label="中文答疑",
                                      reason="decision_model")
        with patch("clipllm02.suggest.short_tier_classification",
                   return_value=model_result):
            out = suggest_mod.suggest_with_short_source(env, policy, settings)
        self.assertEqual(out.classification.category, "中文答疑")
        self.assertEqual(out.classification.reason, "decision_model")
        self.assertFalse(any(NEW_NOTICE in w for w in out.warnings))


class TestTopBarNeverShowsFallbackFirstItem(unittest.TestCase):
    def test_no_result_caption_never_shows_fallback_first_item(self):
        """无结果场景（空白文本 + 模型失败）顶栏不得拿 fallback 首项当标题。"""
        settings, env, policy, base, out = _out_for("   ")
        self.assertIsNone(out.classification)
        menu = build_menu(out, settings)
        tab = QueryTab(settings)
        tab.set_context(env, policy, out, menu)
        caption = tab.intent_caption.text()
        self.assertIn(caption, ("未判定", "请手动选"), caption)
        self.assertNotIn("英语单词", caption)
        self.assertNotIn(caption, {c.label for c in tab._fallback_categories()})
        # 抽屉仍然列出全部类别供手动切换（票12/20 保证不变）
        self.assertEqual(tab._chip_ids, [c.id for c in tab._fallback_categories()])

    def test_no_result_drawer_does_not_claim_an_initial_judgment(self):
        settings, env, policy, base, out = _out_for("   ")
        menu = build_menu(out, settings)
        tab = QueryTab(settings)
        tab.set_context(env, policy, out, menu)
        self.assertTrue(tab._chip_options)
        self.assertNotIn("初判", tab._chip_options[0][1],
                         tab._chip_options[0][1])
        # 抽屉里保留类别名本身供切换，但必须是「普通选项」而非判定标签。
        self.assertEqual(tab._chip_options[0][1],
                         tab._fallback_categories()[0].label)

    def test_judged_caption_and_drawer_still_show_local_category(self):
        """回退后属于有判定：标题与抽屉首项都应是本地类别。"""
        settings, env, policy, base, out = _out_for("苹果")
        self.assertIsNotNone(out.classification,
                             "回退后必须有本地分类结果")
        self.assertEqual(out.classification.category, "中文词语")
        menu = build_menu(out, settings)
        tab = QueryTab(settings)
        tab.set_context(env, policy, out, menu)
        self.assertEqual(tab.intent_caption.text(), "中文词语")
        self.assertTrue(tab._chip_options[0][1].startswith("初判 · "),
                        tab._chip_options[0][1])


class TestDocsSyncedToFallback(unittest.TestCase):
    def test_docs_readme_and_spec_carry_v22_contract(self):
        d7 = (ROOT / "docs" / "07_DECISIONS.md").read_text(encoding="utf-8")
        d8 = (ROOT / "docs" / "08_DESKTOP.md").read_text(encoding="utf-8")
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn("ADR-16", d7)
        self.assertIn("已用本地分类", d7)
        self.assertIn("绝不拿 fallback 类别列表首项", d7)
        self.assertIn("v22 补充：决策模型失效回退", d8)
        self.assertIn("已用本地分类", d8)
        self.assertNotIn("按设计不回退本地规则", readme)
        self.assertIn("已用本地分类", readme)
        factory = Path("/home/zhang/.hermes/workspace/.factory")
        for rel in ("01-spec/spec.md", "03-plan/plan.md", "03-plan/tasks.md",
                    "00-decisions/ADR-007.md", "00-decisions/ADR-009.md"):
            blob = (factory / rel).read_text(encoding="utf-8")
            self.assertIn("v22 取代 FR-020", blob, rel)


if __name__ == "__main__":
    unittest.main()
