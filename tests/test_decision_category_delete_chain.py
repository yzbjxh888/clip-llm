"""决策模型类别增删 → 模板/查询方式四环同步（含出厂类别）。"""
import json
import unittest

from clipllm02 import Settings, load_defaults
from clipllm02 import settings as settings_mod


def _factory():
    data = load_defaults().as_dict()
    settings_mod.mark_decision_model_source_routes(data)
    return data


class TestDeleteFactoryCategoryChain(unittest.TestCase):
    def setUp(self):
        self.data = _factory()
        self.assertIn("代码", self.data["decision_model_categories"])
        self.assertTrue(self.data["routes"]["代码"][
            settings_mod.DECISION_MODEL_SOURCE_TAG])

    def test_delete_factory_category_removes_route_prompt_and_intents(self):
        b = dict(self.data["decision_model_categories"])
        b.pop("代码")
        out, errors = settings_mod.apply_decision_model_json(
            self.data, json.dumps(b, ensure_ascii=False))
        self.assertEqual(errors, [])
        self.assertNotIn("代码", out["decision_model_categories"])
        self.assertNotIn("代码", out["routes"])
        self.assertNotIn("代码", out["route_prompts"])
        self.assertFalse([i for i in out["intents"]
                          if isinstance(i, dict)
                          and (i.get("primary_route") == "代码"
                               or i.get("id") == "代码")])
        self.assertEqual(settings_mod.validate(Settings(out)), [])

    def test_unrelated_intents_survive(self):
        b = dict(self.data["decision_model_categories"])
        b.pop("代码")
        out, errors = settings_mod.apply_decision_model_json(
            self.data, json.dumps(b, ensure_ascii=False))
        self.assertEqual(errors, [])
        self.assertTrue([i for i in out["intents"]
                         if isinstance(i, dict)
                         and i.get("primary_route") == "英语单词"])

    def test_add_category_still_creates_all_four_rings(self):
        b = dict(self.data["decision_model_categories"])
        b["新增诊断类"] = "诊断描述"
        out, errors = settings_mod.apply_decision_model_json(
            self.data, json.dumps(b, ensure_ascii=False))
        self.assertEqual(errors, [])
        self.assertIn("新增诊断类", out["decision_model_categories"])
        self.assertIn("新增诊断类", out["routes"])
        self.assertIn("新增诊断类", out["route_prompts"])
        self.assertTrue([i for i in out["intents"]
                         if isinstance(i, dict) and i.get("id") == "新增诊断类"])
        self.assertEqual(settings_mod.validate(Settings(out)), [])

    def test_stale_references_are_cleaned(self):
        data = self.data
        data["intents"].append({
            "id": "custom.stale", "label": "自定义", "primary_route": "英语单词",
            "followup_route": "代码",
            "includes": [{"route_id": "代码", "section": "x"}],
        })
        b = dict(data["decision_model_categories"])
        b.pop("代码")
        out, errors = settings_mod.apply_decision_model_json(
            self.data, json.dumps(b, ensure_ascii=False))
        self.assertEqual(errors, [])
        stale = next(i for i in out["intents"] if i.get("id") == "custom.stale")
        self.assertNotEqual(stale.get("followup_route"), "代码")
        self.assertFalse([inc for inc in stale.get("includes", [])
                          if inc.get("route_id") == "代码"])
        self.assertEqual(settings_mod.validate(Settings(out)), [])


if __name__ == "__main__":
    unittest.main()
