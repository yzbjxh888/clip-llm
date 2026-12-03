"""自建模板（route 非 category）的字段操作回归门。

根因：cards._require_route 先调 _require_category，要求 route_id 同时是
decision_model_categories 的键。用户「+新增模板」建的 my_route 是合法 route
但不是 category → 所有字段操作抛「类别不存在：my_route」。
"""
import copy
import unittest
from clipllm02 import cards


class CustomRouteFieldTest(unittest.TestCase):
    def setUp(self):
        self.data = {
            "decision_model_categories": {"甲类别": "判别描述"},
            "removed_decision_categories": [],
            "routes": {
                "甲类别": {"id": "甲类别", "label": "甲类别", "enabled": True,
                         "fields": ["alpha"], "sections": {"alpha": "【甲】问"}},
                "my_route": {"id": "my_route", "label": "自建", "enabled": True,
                             "fields": [], "sections": {}},
            },
            "intents": [],
        }

    def test_add_field_to_custom_route_succeeds(self):
        out = cards.add_field(self.data, "my_route", "beta", "显示标题", "读者问")
        self.assertEqual(out["routes"]["my_route"]["fields"], ["beta"])
        self.assertIn("beta", out["routes"]["my_route"]["sections"])

    def test_edit_field_on_custom_route_succeeds(self):
        seeded = copy.deepcopy(self.data)
        seeded["routes"]["my_route"] = {
            "id": "my_route", "label": "自建", "enabled": True,
            "fields": ["gamma"], "sections": {"gamma": "【旧】问"}}
        out = cards.edit_field(seeded, "my_route", "gamma", "新标题", "新问")
        self.assertEqual(out["routes"]["my_route"]["sections"]["gamma"], "【新标题】新问")

    def test_delete_field_on_custom_route_succeeds(self):
        seeded = copy.deepcopy(self.data)
        seeded["routes"]["my_route"] = {
            "id": "my_route", "label": "自建", "enabled": True,
            "fields": ["gamma"], "sections": {"gamma": "【旧】问"}}
        out = cards.delete_field(seeded, "my_route", "gamma")
        self.assertEqual(out["routes"]["my_route"]["fields"], [])
        self.assertEqual(out["routes"]["my_route"]["sections"], {})

    def test_unknown_route_still_rejected(self):
        with self.assertRaises(cards.CardValidationError):
            cards.add_field(self.data, "不存在", "beta", "标题", "问")


if __name__ == "__main__":
    unittest.main()
