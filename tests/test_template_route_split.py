"""Ticket 24, gate 1: backward compatibility for configs without template_route.

The 12 no-override intents (11 factory + one custom.*) relied on primary_route
for their 2000-4000 char prompt. After this ticket they must resolve the exact
same bytes. The backfill gates are named RED before implementation; the
byte-identical golden comparison is an intentional GREEN-at-RED regression
guard and is counter-proven at close by breaking the production lookup.
"""
import copy
import hashlib
import json
import os
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtWidgets import QApplication, QComboBox  # noqa: E402

from clipllm02 import compose_prompt, load_defaults, load_settings, validate  # noqa: E402
from clipllm02.models import IntentOption  # noqa: E402
from clipllm02.settings import is_vision_intent  # noqa: E402
from clipllm02.studio.config import load_config  # noqa: E402
from clipllm02.studio.settings_dialog import (  # noqa: E402
    SettingsDialog, _is_image_intent,
)

from tests._template_route_golden import GOLDEN  # noqa: E402


def _old_config():
    """A pre-ticket-24 config: 11 factory no-override intents + custom.oldcfg."""
    data = load_defaults().as_dict()
    for item in data["intents"]:
        item.pop("template_route", None)
    data["intents"].append({
        "id": "custom.oldcfg",
        "label": "旧配置自定义方式",
        "primary_route": "代码",
        "prompt_override": "",
        "enabled": True,
        "custom": True,
        "modalities": ["text"],
    })
    return data


class TestGate1Compatibility(unittest.TestCase):
    def test_old_config_backfills_template_route_from_primary_route(self):
        cfg = _old_config()
        no_override = [i for i in cfg["intents"]
                       if not str(i.get("prompt_override") or "").strip()]
        self.assertEqual(len(no_override), 12,
                         "夹具必须复现用户核实的 12 个无 override 意图")

        settings = load_settings(cfg)
        raw = {i["id"]: i for i in settings.as_dict()["intents"]}
        for item in no_override:
            iid = item["id"]
            self.assertIn("template_route", raw[iid],
                          f"{iid}: 老配置升级后缺 template_route 字段")
            self.assertEqual(raw[iid]["template_route"], item["primary_route"], iid)
            intent = settings.intent(iid)
            self.assertIsNotNone(intent, iid)
            self.assertEqual(getattr(intent, "template_route", "<MISSING>"),
                             item["primary_route"], iid)

    def test_field_survives_as_dict_from_dict_roundtrip(self):
        intent = IntentOption.from_dict({
            "id": "custom.roundtrip", "label": "RT",
            "primary_route": "代码", "template_route": "化学物质",
        })
        self.assertEqual(getattr(intent, "template_route", "<MISSING>"),
                         "化学物质")
        out = intent.as_dict()
        self.assertIn("template_route", out)
        self.assertEqual(out["template_route"], "化学物质")
        again = IntentOption.from_dict(out)
        self.assertEqual(getattr(again, "template_route", "<MISSING>"),
                         "化学物质")
        self.assertEqual(again.primary_route, "代码")

    def test_config_load_persists_backfill_and_is_idempotent(self):
        # The upgrade must write template_route into an existing settings.json
        # on the real load path, and a second load must not rewrite the file.
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "clip-llm02" / "settings.json"
            env = {"XDG_CONFIG_HOME": tmp}
            with patch.dict(os.environ, env):
                data = load_config().as_dict()
            for item in data["intents"]:
                item.pop("template_route", None)
            expected = copy.deepcopy(data)
            for item in expected["intents"]:
                item["template_route"] = item.get("primary_route")
            path.parent.mkdir(parents=True)
            path.write_text(json.dumps(data, ensure_ascii=False, indent=2),
                            encoding="utf-8")

            with patch.dict(os.environ, env):
                settings = load_config()
            saved = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(saved, expected,
                             "老配置升级应只补 template_route，其余逐字不动")
            raw = {i["id"]: i for i in settings.as_dict()["intents"]}
            for iid, item in ((i["id"], i) for i in expected["intents"]):
                self.assertIn("template_route", raw[iid], iid)
                self.assertEqual(raw[iid]["template_route"],
                                 item["template_route"], iid)

            first = path.read_bytes()
            with patch.dict(os.environ, env):
                load_config()
            self.assertEqual(path.read_bytes(), first,
                             "二次加载必须幂等，不得反复写盘")

    def test_no_override_prompts_are_byte_identical_to_pre_change(self):
        # Regression guard: green at RED by design. Counter-prove by breaking
        # the prompts.py template lookup after GREEN.
        for settings in (load_defaults(), load_settings(_old_config())):
            for iid, (digest, query_type, fields) in GOLDEN.items():
                intent = settings.intent(iid)
                assert intent is not None, iid
                composed = compose_prompt(intent, settings)
                self.assertEqual(
                    hashlib.sha256(composed.prompt.encode()).hexdigest(),
                    digest, f"{iid}: 提示词字节发生回归")
                self.assertEqual(composed.query_type, query_type, iid)
                self.assertEqual(list(composed.fields), fields, iid)


def _template_combo(dlg):
    combo = getattr(dlg, "intent_template_combo", None)
    if combo is None:
        raise AssertionError("缺少「提示词模板」下拉 intent_template_combo（票据24）")
    return combo


class TestGate2Split(unittest.TestCase):
    """A 类别下的查询方式改用 B 模板：prompt/fields/query_type 全走 template_route。"""

    @staticmethod
    def _split_settings(template_route="化学物质"):
        data = load_defaults().as_dict()
        for item in data["intents"]:
            if item["id"] == "math.legacy":
                item["template_route"] = template_route
        return load_settings(data)

    def test_split_uses_template_route_for_prompt_fields_and_query_type(self):
        settings = self._split_settings()
        intent = settings.intent("math.legacy")
        assert intent is not None
        self.assertEqual(intent.primary_route, "LaTeX 公式")
        self.assertEqual(intent.template_route, "化学物质")

        result = compose_prompt(intent, settings)
        self.assertEqual(result.query_type, "chem_substance")
        self.assertEqual(list(result.fields),
                         ["title", "symbol", "micro", "macro",
                          "bridge", "safety", "uses"])
        self.assertIn("化学解析专家", result.prompt)
        self.assertNotIn("LaTeX 数学公式解析专家", result.prompt)
        self.assertIn("【字段写作要求（按此顺序）】", result.prompt)
        self.assertIn("bridge", result.prompt)
        self.assertNotIn("derivation", result.prompt)

    def test_split_uses_template_route_for_user_edited_prompt(self):
        settings = load_settings({"route_prompts": {
            "化学物质": "TEMPLATE_B_ONLY_DISTINCTIVE",
            "LaTeX 公式": "TEMPLATE_A_MUST_NOT_LEAK",
        }})
        data = settings.as_dict()
        for item in data["intents"]:
            if item["id"] == "math.legacy":
                item["template_route"] = "化学物质"
        settings = load_settings(data)
        intent = settings.intent("math.legacy")
        assert intent is not None
        result = compose_prompt(intent, settings)
        self.assertIn("TEMPLATE_B_ONLY_DISTINCTIVE", result.prompt)
        self.assertNotIn("TEMPLATE_A_MUST_NOT_LEAK", result.prompt)

    def test_validate_accepts_known_and_rejects_unknown_template_route(self):
        for route, should_error in (("化学物质", False), ("不存在的模板", True)):
            with self.subTest(route=route):
                data = load_defaults().as_dict()
                for item in data["intents"]:
                    if item["id"] == "math.legacy":
                        item["template_route"] = route
                fields = [e.field for e in validate(load_settings(data))]
                self.assertEqual("math.legacy.template_route" in fields,
                                 should_error, fields)

    def test_derived_query_method_carries_template_route(self):
        from clipllm02.settings import _derived_query_method
        item = _derived_query_method("票据24派生模板")
        self.assertEqual(item.get("template_route"), "票据24派生模板")


class TestGate2Ui(unittest.TestCase):
    """真实设置窗口：两个下拉独立、来回回填一致、菜单分组仍按 primary_route。"""

    def setUp(self):
        self.app = QApplication.instance() or QApplication([])
        self.dlg = SettingsDialog(load_defaults())

    def tearDown(self):
        self.dlg.close()

    def test_two_dropdowns_with_distinct_labels(self):
        combo = _template_combo(self.dlg)
        self.assertIsInstance(combo, QComboBox)
        primary_label = self.dlg.intent_form.labelForField(
            self.dlg.intent_route_combo)
        template_label = self.dlg.intent_form.labelForField(combo)
        self.assertIsNotNone(primary_label)
        self.assertIsNotNone(template_label)
        self.assertEqual(primary_label.text(), "类别归属")
        self.assertEqual(template_label.text(), "提示词模板")

    def test_flush_and_load_keep_two_routes_independent(self):
        combo = _template_combo(self.dlg)
        self.dlg._load_intent("math.legacy")
        self.dlg.intent_route_combo.setCurrentIndex(
            self.dlg.intent_route_combo.findData("LaTeX 公式"))
        combo.setCurrentIndex(combo.findData("化学物质"))
        self.dlg._flush_intent()
        item = self.dlg._intent_by_id("math.legacy")
        self.assertEqual(item["primary_route"], "LaTeX 公式")
        self.assertEqual(item["template_route"], "化学物质")

        self.dlg._load_intent("math.legacy")
        self.assertEqual(self.dlg.intent_route_combo.currentData(), "LaTeX 公式")
        self.assertEqual(combo.currentData(), "化学物质")

        combo.setCurrentIndex(combo.findData("中文词语"))
        self.dlg._flush_intent()
        item = self.dlg._intent_by_id("math.legacy")
        self.assertEqual(item["primary_route"], "LaTeX 公式",
                         "只改模板不得改动类别归属")
        self.assertEqual(item["template_route"], "中文词语")

    def test_tree_grouping_still_uses_primary_route(self):
        # Green-at-RED regression guard: counter-prove by making _reload_tree
        # group on template_route at close.
        item = self.dlg._intent_by_id("math.legacy")
        item["primary_route"] = "LaTeX 公式"
        item["template_route"] = "化学物质"
        self.dlg._reload_tree()
        tops = [self.dlg.prompt_tree.topLevelItem(i)
                for i in range(self.dlg.prompt_tree.topLevelItemCount())]
        tex = next((t for t in tops
                    if t.data(0, Qt.UserRole) == ("route", "LaTeX 公式")), None)
        self.assertIsNotNone(tex)
        tex_ids = [tex.child(j).data(0, Qt.UserRole)
                   for j in range(tex.childCount())]
        self.assertIn(("intent", "math.legacy"), tex_ids)
        chem = next((t for t in tops
                     if t.data(0, Qt.UserRole) == ("route", "化学物质")), None)
        if chem is not None:
            chem_ids = [chem.child(j).data(0, Qt.UserRole)
                        for j in range(chem.childCount())]
            self.assertNotIn(("intent", "math.legacy"), chem_ids)

    def test_new_intent_carries_template_route(self):
        _template_combo(self.dlg)
        top = self.dlg.prompt_tree.topLevelItem(0)
        assert top is not None
        self.dlg.prompt_tree.setCurrentItem(top)
        self.dlg._add_intent()
        new = self.dlg._intent_by_id("custom.1")
        self.assertIsNotNone(new)
        self.assertIn("template_route", new)
        self.assertEqual(new["template_route"], new["primary_route"])


class TestGate2Rename(unittest.TestCase):
    """路由改名时 template_route 必须跟着搬，否则保存校验会误拦。"""

    def test_card_rename_moves_template_route_reference(self):
        from clipllm02.cards import _rename_references
        data = load_settings({}).as_dict()   # 升级后的配置：intents 已带 template_route
        _rename_references(data, "LaTeX 公式", "票据24改名")
        moved = [i for i in data["intents"]
                 if i.get("primary_route") == "票据24改名"]
        self.assertTrue(moved)
        for item in moved:
            self.assertEqual(item.get("template_route"), "票据24改名", item["id"])
            self.assertNotEqual(item.get("template_route"), "LaTeX 公式")

    def test_settings_rename_moves_template_route_reference(self):
        from clipllm02.settings import _rename_route_references
        data = load_settings({}).as_dict()
        _rename_route_references(data, "LaTeX 公式", "票据24改名")
        moved = [i for i in data["intents"]
                 if i.get("primary_route") == "票据24改名"]
        self.assertTrue(moved)
        for item in moved:
            self.assertEqual(item.get("template_route"), "票据24改名", item["id"])

    def test_legacy_route_id_migration_moves_template_route(self):
        from clipllm02.settings import LEGACY_ROUTE_ID_MAP, migrate_legacy_route_ids
        old, new = next(iter(LEGACY_ROUTE_ID_MAP.items()))
        data = {"intents": [{"id": "custom.legacyid",
                             "primary_route": old, "template_route": old}]}
        self.assertTrue(migrate_legacy_route_ids(data))
        self.assertEqual(data["intents"][0]["template_route"], new)


IMAGE_IDS = ("image.ocr", "image.table", "image.explain", "image.annotate")


class TestGate3Image(unittest.TestCase):
    """图片方式不受影响：提示词字节、视觉判定、下拉池都仍按 primary_route。"""

    def test_old_image_intents_backfill_after_vision_route_migration(self):
        data = load_defaults().as_dict()
        for item in data["intents"]:
            if item["id"] == "image.ocr":
                item["primary_route"] = "image_ocr"   # 迁移前的旧视觉路由 id
                item.pop("template_route", None)
        settings = load_settings(data)
        intent = settings.intent("image.ocr")
        assert intent is not None
        self.assertEqual(intent.primary_route, "图片识别")
        self.assertEqual(intent.template_route, "图片识别")
        # 必须断言配置字典本身也带字段：模型层 from_dict 兜底会掩盖漏迁移
        raw = {i["id"]: i for i in settings.as_dict()["intents"]}
        self.assertIn("template_route", raw["image.ocr"])
        self.assertEqual(raw["image.ocr"]["template_route"], "图片识别")

        upgraded = load_settings(_old_config())
        raw_upgraded = {i["id"]: i for i in upgraded.as_dict()["intents"]}
        for iid in IMAGE_IDS:
            image = upgraded.intent(iid)
            assert image is not None
            self.assertEqual(image.primary_route, "图片识别", iid)
            self.assertEqual(image.template_route, image.primary_route, iid)
            self.assertIn("template_route", raw_upgraded[iid], iid)
            self.assertEqual(raw_upgraded[iid]["template_route"],
                             image.primary_route, iid)

    def test_vision_detection_ignores_template_route(self):
        settings = load_defaults()
        image = settings.intent("image.ocr")
        assert image is not None
        # id 不带 image. 前缀，逼迫判定走 primary_route 的 vision 标记
        split = replace(image, id="custom.vision",
                        template_route="LaTeX 公式")
        self.assertTrue(is_vision_intent(split, settings.routes))
        self.assertTrue(_is_image_intent(split.as_dict(), settings.routes))

    def test_image_prompt_bytes_are_unchanged(self):
        for settings in (load_defaults(), load_settings(_old_config())):
            for iid in IMAGE_IDS:
                intent = settings.intent(iid)
                assert intent is not None
                result = compose_prompt(intent, settings)
                self.assertEqual(
                    hashlib.sha256(result.prompt.encode()).hexdigest(),
                    GOLDEN[iid][0], f"{iid}: 图片提示词字节发生回归")
                self.assertEqual(result.query_type, "image", iid)

    def test_image_dropdowns_only_offer_image_templates(self):
        dlg = SettingsDialog(load_defaults())
        try:
            dlg._load_intent("image.ocr")
            vision_ids = {rid for rid, pack in dlg.data["routes"].items()
                          if pack.get("vision")}
            for combo in (dlg.intent_route_combo, _template_combo(dlg)):
                ids = {combo.itemData(i) for i in range(combo.count())
                       if combo.itemData(i)}
                self.assertEqual(ids, vision_ids)
            self.assertEqual(dlg.intent_route_combo.currentData(), "图片识别")
            self.assertEqual(_template_combo(dlg).currentData(), "图片识别")
        finally:
            dlg.close()


if __name__ == "__main__":
    unittest.main()
