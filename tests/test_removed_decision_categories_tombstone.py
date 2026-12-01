"""出厂类别删除墓碑：删掉后重新加载不得复活（TDD red→green）。"""
import json
import unittest

from clipllm02 import Settings, load_defaults
from clipllm02 import settings as settings_mod


class TestCategoryTombstone(unittest.TestCase):
    def _delete_and_reload(self, category):
        data = load_defaults().as_dict()
        b = dict(data["decision_model_categories"])
        b.pop(category)
        out, errors = settings_mod.apply_decision_model_json(
            data, json.dumps(b, ensure_ascii=False))
        self.assertEqual(errors, [])
        return out, settings_mod.load_settings(out).as_dict()

    def test_factory_category_does_not_resurrect(self):
        out, reloaded = self._delete_and_reload("代码")
        self.assertIn("removed_decision_categories", out,
                      "删除出厂类别必须写墓碑")
        self.assertNotIn("代码", reloaded["decision_model_categories"])
        self.assertNotIn("代码", reloaded["routes"])
        self.assertNotIn("代码", reloaded["route_prompts"])
        self.assertFalse([i for i in reloaded["intents"]
                          if isinstance(i, dict)
                          and (i.get("primary_route") == "代码"
                               or i.get("id") == "代码")])
        self.assertEqual(settings_mod.validate(Settings(reloaded)), [])

    def test_user_added_category_can_be_deleted(self):
        data = load_defaults().as_dict()
        b = dict(data["decision_model_categories"])
        b["古汉语"] = "测试描述"
        out, _ = settings_mod.apply_decision_model_json(
            data, json.dumps(b, ensure_ascii=False))
        reloaded = settings_mod.load_settings(out).as_dict()
        self.assertIn("古汉语", reloaded["decision_model_categories"])
        b2 = dict(b)
        b2.pop("古汉语")
        out2, _ = settings_mod.apply_decision_model_json(
            out, json.dumps(b2, ensure_ascii=False))
        reloaded2 = settings_mod.load_settings(out2).as_dict()
        self.assertNotIn("古汉语", reloaded2["decision_model_categories"])

    def test_readd_same_name_clears_tombstone(self):
        out, _ = self._delete_and_reload("代码")
        self.assertIn("代码", out.get("removed_decision_categories") or [])
        b = dict(load_defaults().as_dict()["decision_model_categories"])
        out2, _ = settings_mod.apply_decision_model_json(
            out, json.dumps(b, ensure_ascii=False))
        reloaded = settings_mod.load_settings(out2).as_dict()
        self.assertIn("代码", reloaded["decision_model_categories"])
        self.assertNotIn("代码", out2.get("removed_decision_categories") or [])


if __name__ == "__main__":
    unittest.main()
