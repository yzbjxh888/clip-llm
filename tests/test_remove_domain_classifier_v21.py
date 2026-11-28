"""票据 37 / 变更 v21：移除「领域分类」第三套分类器的验收门禁。

每条验收准则一个具名 gate；另有 3 条 RED 阶段即绿的守卫
（建议路由、图片链路、本地分类器），用于证明删除领域这套没有误伤保留的两套分类器。
其中 suggested_route 一条在原始 HEAD 上是巧合绿，已加 assertIsNotNone 加固并做临时反证。
"""
import json
import os

os.environ["QT_QPA_PLATFORM"] = "offscreen"

import tempfile  # noqa: E402
import unittest  # noqa: E402
from dataclasses import replace as dc_replace  # noqa: E402
from pathlib import Path  # noqa: E402
from unittest.mock import patch  # noqa: E402

from PySide6.QtWidgets import QApplication, QLabel  # noqa: E402

from clipllm02 import (  # noqa: E402
    AssetRef, InputEnvelope, build_menu, load_defaults, preflight, suggest,
)
from clipllm02.suggest import (  # noqa: E402
    auto_followup_intent, suggest_with_short_source, vision_category,
    vision_default_intent,
)
from clipllm02.studio.app import StudioApp  # noqa: E402
from clipllm02.studio.config import CONFIG_VERSION, load_config  # noqa: E402
from clipllm02.studio.query_tab import QueryTab  # noqa: E402
from clipllm02.studio.settings_dialog import SettingsDialog  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src" / "clipllm02"
SPEC = ROOT / "spec"
RETIRED_DOMAIN_IDS = {"math", "physics", "chem", "code", "en", "zh", "image"}
IMAGE_WAY_IDS = {"image.ocr", "image.table", "image.annotate", "image.explain"}


def setUpModule():
    global _APP
    _APP = QApplication.instance() or QApplication([])


def _source(rel: str) -> str:
    return (SRC / rel).read_text(encoding="utf-8")


def _context(text="NaCl"):
    settings = load_defaults()
    env = InputEnvelope.for_text(text, source="test")
    policy = preflight(env, settings)
    s = suggest(env, policy, settings)
    return settings, env, policy, s, build_menu(s, settings, prefs())


def prefs():
    from clipllm02 import Preferences
    return Preferences()


class TestFactorySpecHasNoDomains(unittest.TestCase):
    def test_builtin_settings_has_no_domain_config(self):
        data = json.loads((SPEC / "builtin_settings.json").read_text(encoding="utf-8"))
        self.assertNotIn("domains", data)
        self.assertNotIn("detection", data)
        self.assertNotIn("feature_switches", data)
        self.assertNotIn("show_other_domains", data.get("menu", {}))
        self.assertNotIn("other_per_domain", data.get("menu", {}))
        for view in (data.get("other_views") or {}).get("items") or ():
            self.assertNotIn("domains", view)

    def test_builtin_intents_have_no_domain_field_and_image_ways_survive(self):
        data = json.loads((SPEC / "builtin_intents.json").read_text(encoding="utf-8"))
        intents = data["intents"]
        self.assertEqual(len(intents), 41)
        for item in intents:
            self.assertNotIn("domains", item)
        image_ways = [i for i in intents
                      if i.get("primary_route") == "图片识别"]
        self.assertEqual({i["id"] for i in image_ways}, IMAGE_WAY_IDS)
        routes = json.loads(
            (SPEC / "builtin_settings.json").read_text(encoding="utf-8"))["routes"]
        self.assertTrue(routes["图片识别"].get("vision"))

    def test_code_schemas_have_no_domain_fields(self):
        settings_schema = (SPEC / "settings.schema.json").read_text(encoding="utf-8")
        intent_schema = (SPEC / "intent.schema.json").read_text(encoding="utf-8")
        for blob, name in ((settings_schema, "settings.schema.json"),
                           (intent_schema, "intent.schema.json")):
            self.assertNotIn('"domains"', blob, name)
            self.assertNotIn('"detection"', blob, name)
        self.assertNotIn('"show_other_domains"', settings_schema)
        self.assertNotIn('"other_per_domain"', settings_schema)


class TestConfigVersionAndMigration(unittest.TestCase):
    def test_config_version_bumped_to_14(self):
        self.assertEqual(CONFIG_VERSION, 14)

    def test_legacy_domains_dropped_from_disk_and_idempotent(self):
        defaults = load_defaults().as_dict()
        legacy = json.loads(json.dumps(defaults))  # deep copy
        legacy["config_version"] = 13
        legacy["domains"] = [{"id": "chem", "label": "化学", "score": 0.9}]
        legacy["detection"] = {"high": 0.8, "mid": 0.5}
        legacy["menu"]["show_other_domains"] = True
        legacy["menu"]["other_per_domain"] = 3
        legacy["feature_switches"] = {"chem_query": True}
        for item in legacy["intents"]:
            item["domains"] = ["chem"]
        legacy["intents"].append({
            "id": "custom.zz", "label": "我的查询方式", "domains": ["chem"],
            "primary_route": "化学物质", "custom": True, "enabled": True,
        })
        intent_ids = {i["id"] for i in legacy["intents"]}
        vision_float = 12345  # 与领域无关的用户值必须保留
        legacy["vision_float"] = vision_float

        with tempfile.TemporaryDirectory() as tmp:
            old_xdg = os.environ.get("XDG_CONFIG_HOME")
            os.environ["XDG_CONFIG_HOME"] = tmp
            try:
                path = Path(tmp) / "clip-llm02" / "settings.json"
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(json.dumps(legacy, ensure_ascii=False, indent=2),
                                encoding="utf-8")
                first = load_config()
                disk = json.loads(path.read_text(encoding="utf-8"))

                for key in ("domains", "detection", "feature_switches"):
                    self.assertNotIn(key, disk)
                for key in ("show_other_domains", "other_per_domain"):
                    self.assertNotIn(key, disk["menu"])
                for item in disk["intents"]:
                    self.assertNotIn("domains", item)
                self.assertEqual({i["id"] for i in disk["intents"]}, intent_ids)
                self.assertEqual(disk["config_version"], 14)
                self.assertEqual(disk["vision_float"], vision_float)
                self.assertEqual(first.data["vision_float"], vision_float)
                self.assertTrue(any(i.id == "custom.zz" for i in first.intents))
                self.assertTrue(any(i["id"] == "custom.zz"
                                    for i in disk["intents"]))

                mtime = path.stat().st_mtime_ns
                load_config()                      # 二次加载：幂等
                self.assertEqual(path.stat().st_mtime_ns, mtime,
                                 "领域迁移必须幂等，重启不得再次写盘")
            finally:
                if old_xdg is None:
                    os.environ.pop("XDG_CONFIG_HOME", None)
                else:
                    os.environ["XDG_CONFIG_HOME"] = old_xdg


class TestDecisionChainCategorySemantics(unittest.TestCase):
    def test_suggest_level_is_high_or_low_only(self):
        settings, env, policy, s, _ = _context("NaCl")
        self.assertIn(s.level, ("HIGH", "LOW"))
        self.assertEqual(s.level, "HIGH")
        blank = InputEnvelope.for_text("   ", source="test")
        s2 = suggest(blank, preflight(blank, settings), settings)
        self.assertIn(s2.level, ("HIGH", "LOW"))
        self.assertEqual(s2.level, "LOW")

    def test_domain_candidates_are_fixed_empty(self):
        settings, env, policy, s, menu = _context("NaCl")
        self.assertEqual(s.domain_candidates, ())
        self.assertEqual(menu.domain_chips, ())

    def test_suggested_route_comes_from_classification(self):
        settings, env, policy, s, menu = _context("NaCl")
        self.assertIsNotNone(s.classification)
        self.assertEqual(s.suggested_route, s.classification.category)
        self.assertNotIn(s.suggested_route, RETIRED_DOMAIN_IDS)

    def test_decision_model_no_result_falls_back_to_local(self):
        """v22：无结果分支改为回退本地分类，不再置 None / LOW。"""
        settings = load_defaults()
        settings.data["short_classifier_source"] = "decision_model"
        env = InputEnvelope.for_text("NaCl", source="test")
        policy = preflight(env, settings)
        base = suggest(env, policy, settings)
        with patch("clipllm02.suggest.short_tier_classification",
                   return_value=None):
            s = suggest_with_short_source(env, policy, settings)
        self.assertIsNotNone(s.classification)
        self.assertEqual(s.classification.category,
                         base.classification.category)
        self.assertEqual(s.classification.category, "化学物质")
        self.assertEqual(s.classification.reason, "chem")
        self.assertEqual(s.suggested_route, s.classification.category)
        self.assertEqual(s.level, "HIGH")
        self.assertTrue(any("已用本地分类" in w for w in s.warnings))
        self.assertFalse(any("请手动选择查询方式" in w for w in s.warnings))

    def test_low_level_still_auto_shows_category_menu(self):
        settings = load_defaults()
        env = InputEnvelope.for_text("   ", source="test")
        policy = preflight(env, settings)
        s = suggest(env, policy, settings)
        menu = build_menu(s, settings)
        self.assertEqual(s.level, "LOW")
        self.assertTrue(menu.recommended)
        self.assertIsNotNone(menu.default_intent)
        self.assertEqual(menu.domain_chips, ())


class TestSourceHasNoDomainClassifier(unittest.TestCase):
    def test_core_source_has_no_domain_classifier_symbols(self):
        src = _source("suggest.py")
        for token in ("resolve_domains", "disabled_domains", "NEAR_DOMAINS",
                      "settings.domains", "intent.domains", ".domains",
                      "top_domain"):
            self.assertNotIn(token, src, token)
        serve = _source("serve.py")
        for token in ("domain_chips", "domain_candidates", "先选领域"):
            self.assertNotIn(token, serve, token)
        cli = _source("cli.py")
        self.assertNotIn('"--domain"', cli)
        package = _source("__init__.py")
        self.assertNotIn("resolve_domains", package)
        self.assertNotIn("disabled_domains", package)

    def test_settings_source_has_no_domain_validation(self):
        src = _source("settings.py")
        # 迁移函数必须识别旧键；其余生产代码不得再有领域概念
        start = src.index("def migrate_drop_domains(")
        end = src.index("\ndef is_vision_intent(", start)
        src = src[:start] + src[end:]
        for token in ("known_domains", "settings.domains", "settings.detection",
                      "未定义的领域", '"domains"', '"detection"',
                      '"show_other_domains"', '"other_per_domain"',
                      '"feature_switches"'):
            self.assertNotIn(token, src, token)

    def test_ui_source_has_no_domain_editors_or_switch_signal(self):
        tab = _source("studio/query_tab.py")
        for token in ("domain_changed", "domain_chips", "_chip_kind"):
            self.assertNotIn(token, tab, token)
        app = _source("studio/app.py")
        for token in ("on_domain", "domain_changed", "DomainCandidate",
                      "settings.domains", "domain_chips", "i.domains"):
            self.assertNotIn(token, app, token)
        dlg = _source("studio/settings_dialog.py")
        for token in ("intent_domain_combo", "other_domains_edit",
                      "所属领域", "适用领域", "DOMAIN_ORDER", '"domains"'):
            self.assertNotIn(token, dlg, token)


class TestDropdownAndDialogsOffscreen(unittest.TestCase):
    def test_text_dropdown_lists_categories_never_domain_names(self):
        settings, env, policy, s, menu = _context("NaCl")
        tab = QueryTab(settings)
        tab.set_context(env, policy, s, menu)
        chip_ids = set(tab._chip_ids)
        enabled_routes = {rid for rid, pack in settings.routes.items()
                          if pack.get("enabled", True)}
        self.assertTrue(chip_ids)
        self.assertTrue(chip_ids.issubset(enabled_routes))
        self.assertFalse(chip_ids & RETIRED_DOMAIN_IDS)

        plain = dc_replace(s, classification=None)
        plain_menu = build_menu(plain, settings)
        tab.set_context(env, policy, plain, plain_menu)
        plain_ids = set(tab._chip_ids)
        self.assertTrue(plain_ids)
        self.assertTrue(plain_ids.issubset(enabled_routes))
        self.assertFalse(plain_ids & RETIRED_DOMAIN_IDS)
        self.assertFalse(hasattr(QueryTab, "domain_changed"))

    def test_settings_dialog_has_no_domain_editors(self):
        dlg = SettingsDialog(load_defaults())
        self.assertFalse(hasattr(dlg, "intent_domain_combo"))
        self.assertFalse(hasattr(dlg, "other_domains_edit"))
        labels = [label.text() for label in dlg.findChildren(QLabel)]
        self.assertFalse(any("所属领域" in text for text in labels))
        self.assertFalse(any("适用领域" in text for text in labels))
        image_ways = {wid for wid, _label in dlg._image_intents()}
        self.assertEqual(image_ways, IMAGE_WAY_IDS)

    def test_studio_app_has_no_domain_slot(self):
        self.assertFalse(hasattr(StudioApp, "on_domain"))


class TestImageChainRegressionGuards(unittest.TestCase):
    """RED 阶段即绿：图片链路是 v21 明确保留的行为，误删即失败。"""

    def test_vision_category_is_route_based(self):
        settings = load_defaults()
        self.assertEqual(vision_category(settings), "图片识别")
        self.assertTrue(settings.routes["图片识别"].get("vision"))

    def test_four_image_ways_stay_usable_after_label_removal(self):
        settings = load_defaults()
        image_ways = [i for i in settings.intents
                      if i.primary_route == "图片识别" and i.enabled]
        self.assertEqual({i.id for i in image_ways}, IMAGE_WAY_IDS)
        self.assertTrue(all(i.domains == () for i in image_ways))
        self.assertEqual(vision_default_intent(settings), "image.ocr")
        asset = AssetRef("a" * 16, "image/png", "a" * 16, "memory://a")
        env = InputEnvelope.for_image(asset)
        s = suggest(env, preflight(env, settings), settings)
        menu = build_menu(s, settings, prefs())
        self.assertEqual(menu.category, "图片识别")
        ids = {o.intent.id for o in menu.recommended}
        self.assertTrue(ids & IMAGE_WAY_IDS)
        self.assertIsNone(auto_followup_intent(menu, settings))

    def test_local_classifier_still_works(self):
        settings = load_defaults()
        env = InputEnvelope.for_text("NaCl", source="test")
        s = suggest(env, preflight(env, settings), settings)
        self.assertIsNotNone(s.classification)
        self.assertTrue(s.classification.category)


class TestCliDiagnostics(unittest.TestCase):
    def test_render_menu_reports_category_not_domain(self):
        from clipllm02 import serve
        settings, env, policy, s, menu = _context("NaCl")
        out = serve.render_menu(env, policy, s, menu)
        diagnosis = out.split("[初判]", 1)[1].split("\n", 1)[0]
        self.assertIn(s.classification.label, diagnosis)
        self.assertNotIn("/", diagnosis)   # 旧实现把领域 chips 拼成 a / b
        self.assertNotIn("先选领域", out)


if __name__ == "__main__":
    unittest.main()
