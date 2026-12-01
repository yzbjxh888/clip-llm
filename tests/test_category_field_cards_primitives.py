"""Ticket 01 RED gates: category/field card data primitives.

Hand-derived from .factory/02-contract/category-field-cards.md §1/§3/§4:
categories and fields live in one config dict; every field edit rewrites the
route's ``fields`` and ``sections`` in the same order; local gates reject empty
or duplicate names, and the catch-all category cannot be deleted.

No production code is imported before the gate exists: the missing module is
reported as a named assertion failure (not a collection error).
"""

import copy
import importlib
import unittest
from typing import Any

from clipllm02.settings import DECISION_MODEL_CATCH_ALL_ID


CATCH_ALL = DECISION_MODEL_CATCH_ALL_ID
PROBE_FIELD = "zz_probe_field"
PROBE_TITLE = "探针标题ZZ"
PROBE_QUESTION = "读者问：探针问题ZZ？"


def _cards():
    try:
        return importlib.import_module("clipllm02.cards")
    except ModuleNotFoundError:
        return None


def _fixture():
    """Small hand-built config; no expectation is computed from builtin spec."""
    return {
        "decision_model_categories": {
            "甲类别": "甲类别判别描述",
            CATCH_ALL: "兜底类别判别描述",
        },
        "removed_decision_categories": [],
        "routes": {
            "甲类别": {
                "id": "甲类别", "label": "甲类别", "enabled": True,
                "query_type": "free", "kind": "route", "prompt": "甲类别系统提示词",
                "fields": ["alpha", "beta", "gamma"],
                "sections": {
                    "alpha": "【甲字】读者问：甲问题？",
                    "beta": "【乙字】读者问：乙问题？",
                    "gamma": "【丙字】读者问：丙问题？",
                },
            },
            CATCH_ALL: {
                "id": CATCH_ALL, "label": CATCH_ALL, "enabled": True,
                "query_type": "general", "kind": "composite", "prompt": "兜底提示词",
                "fields": ["title"],
                "sections": {"title": "【标题】读者问：查什么？"},
            },
        },
        "route_prompts": {},
        "intents": [
            {
                "id": "zz_intent", "primary_route": "甲类别",
                "followup_route": "甲类别",
                "includes": [{"route_id": "甲类别"}],
            },
        ],
    }


class _GateBase(unittest.TestCase):
    def setUp(self):
        self.cards: Any = _cards()
        self.assertIsNotNone(
            self.cards, "clipllm02.cards must exist for ticket 01 primitives")
        for name in ("CardValidationError", "add_category", "edit_category",
                     "delete_category", "add_field", "edit_field",
                     "delete_field", "move_field"):
            self.assertTrue(
                hasattr(self.cards, name), f"cards.py missing primitive: {name}")
        self.data = _fixture()
        self.result: Any = self.data

    def assertPristine(self, original):
        self.assertEqual(self.data, original, "pure primitive mutated its input")

    def assertFieldOrder(self, category, expected_fields):
        pack = self.result["routes"][category]
        self.assertEqual(pack["fields"], expected_fields, "fields order drifted")
        self.assertEqual(list(pack["sections"]), expected_fields,
                         "sections keys/order differ from fields")
        self.assertIsNot(pack, self.data["routes"][category],
                         "primitive returned an aliased route pack")


class TestCategoryPrimitives(_GateBase):
    def test_add_category_creates_category_and_derived_route(self):
        original = copy.deepcopy(self.data)
        self.result = self.cards.add_category(
            self.data, "zz新类别", "zz新类别判别描述")
        self.assertEqual(
            self.result["decision_model_categories"]["zz新类别"],
            "zz新类别判别描述")
        pack = self.result["routes"]["zz新类别"]
        self.assertTrue(pack["fields"], "derived route has no fields")
        self.assertTrue(pack["sections"], "derived route has no sections")
        self.assertTrue(set(pack["sections"]) <= set(pack["fields"]),
                        "derived sections must not reference unknown fields")
        self.assertPristine(original)

    def test_add_category_rejects_empty_id(self):
        with self.assertRaises(self.cards.CardValidationError) as ctx:
            self.cards.add_category(self.data, "   ", "描述")
        self.assertIn("类别名不能为空", str(ctx.exception))

    def test_add_category_rejects_duplicate_id(self):
        with self.assertRaises(self.cards.CardValidationError) as ctx:
            self.cards.add_category(self.data, "甲类别", "另一个描述")
        self.assertIn("类别名重复", str(ctx.exception))

    def test_add_category_rejects_empty_description(self):
        with self.assertRaises(self.cards.CardValidationError) as ctx:
            self.cards.add_category(self.data, "zz新类别", "  ")
        self.assertIn("判别描述不能为空", str(ctx.exception))

    def test_add_category_clears_old_tombstone(self):
        self.data["removed_decision_categories"] = ["英语单词"]
        self.result = self.cards.add_category(self.data, "英语单词", "重新加回")
        self.assertNotIn(
            "英语单词", self.result["removed_decision_categories"])

    def test_edit_category_renames_key_description_and_references(self):
        original = copy.deepcopy(self.data)
        self.result = self.cards.edit_category(
            self.data, "甲类别", "zz改类别", "改后判别描述")
        b = self.result["decision_model_categories"]
        self.assertNotIn("甲类别", b)
        self.assertEqual(b["zz改类别"], "改后判别描述")
        self.assertIn("zz改类别", self.result["routes"])
        pack = self.result["routes"]["zz改类别"]
        self.assertEqual(pack["id"], "zz改类别")
        self.assertEqual(pack["label"], "zz改类别")
        intent = self.result["intents"][0]
        self.assertEqual(intent["primary_route"], "zz改类别")
        self.assertEqual(intent["followup_route"], "zz改类别")
        self.assertEqual(intent["includes"][0]["route_id"], "zz改类别")
        self.assertPristine(original)

    def test_edit_category_rejects_unknown_source(self):
        with self.assertRaises(self.cards.CardValidationError) as ctx:
            self.cards.edit_category(self.data, "不存在", "zz新名", "描述")
        self.assertIn("类别不存在", str(ctx.exception))

    def test_edit_category_rejects_duplicate_target(self):
        with self.assertRaises(self.cards.CardValidationError) as ctx:
            self.cards.edit_category(
                self.data, "甲类别", CATCH_ALL, "试图覆盖兜底类别")
        self.assertIn("类别名重复", str(ctx.exception))

    def test_edit_category_rejects_empty_description(self):
        with self.assertRaises(self.cards.CardValidationError) as ctx:
            self.cards.edit_category(self.data, "甲类别", "zz改类别", "")
        self.assertIn("判别描述不能为空", str(ctx.exception))

    def test_delete_category_removes_route_and_references(self):
        original = copy.deepcopy(self.data)
        self.result = self.cards.delete_category(self.data, "甲类别")
        self.assertNotIn("甲类别", self.result["decision_model_categories"])
        self.assertNotIn("甲类别", self.result["routes"])
        self.assertEqual(self.result["intents"], [])
        self.assertNotIn("甲类别", self.result["removed_decision_categories"])
        self.assertPristine(original)

    def test_delete_category_marks_factory_category_with_tombstone(self):
        self.data["decision_model_categories"]["英语单词"] = "出厂类别判别"
        self.data["routes"]["英语单词"] = copy.deepcopy(
            self.data["routes"]["甲类别"])
        self.result = self.cards.delete_category(self.data, "英语单词")
        self.assertIn(
            "英语单词", self.result["removed_decision_categories"],
            "factory category must be tombstoned against deep_merge resurrection")

    def test_delete_category_refuses_catch_all(self):
        with self.assertRaises(self.cards.CardValidationError) as ctx:
            self.cards.delete_category(self.data, CATCH_ALL)
        self.assertIn("兜底类别不可删", str(ctx.exception))

    def test_delete_category_rejects_unknown(self):
        with self.assertRaises(self.cards.CardValidationError) as ctx:
            self.cards.delete_category(self.data, "不存在")
        self.assertIn("类别不存在", str(ctx.exception))


class TestFieldPrimitives(_GateBase):
    def test_add_field_appends_and_rewrites_sections_in_order(self):
        original = copy.deepcopy(self.data)
        self.result = self.cards.add_field(
            self.data, "甲类别", PROBE_FIELD, PROBE_TITLE, PROBE_QUESTION)
        self.assertFieldOrder("甲类别", ["alpha", "beta", "gamma", PROBE_FIELD])
        self.assertEqual(
            self.result["routes"]["甲类别"]["sections"][PROBE_FIELD],
            f"【{PROBE_TITLE}】{PROBE_QUESTION}")
        self.assertPristine(original)

    def test_add_field_rejects_duplicate(self):
        with self.assertRaises(self.cards.CardValidationError) as ctx:
            self.cards.add_field(self.data, "甲类别", "beta", "乙字", "问")
        self.assertIn("字段重复", str(ctx.exception))

    def test_add_field_rejects_empty_id(self):
        with self.assertRaises(self.cards.CardValidationError) as ctx:
            self.cards.add_field(self.data, "甲类别", "  ", "标题", "问")
        self.assertIn("字段名不能为空", str(ctx.exception))

    def test_add_field_allows_empty_reader_question(self):
        self.result = self.cards.add_field(
            self.data, "甲类别", PROBE_FIELD, "单标题ZZ", "")
        self.assertEqual(
            self.result["routes"]["甲类别"]["sections"][PROBE_FIELD],
            "【单标题ZZ】")
        self.assertFieldOrder("甲类别", ["alpha", "beta", "gamma", PROBE_FIELD])

    def test_add_field_rejects_unknown_category(self):
        with self.assertRaises(self.cards.CardValidationError) as ctx:
            self.cards.add_field(self.data, "不存在", PROBE_FIELD, "标题", "问")
        self.assertIn("类别不存在", str(ctx.exception))

    def test_edit_field_updates_only_target_section(self):
        original = copy.deepcopy(self.data)
        self.result = self.cards.edit_field(
            self.data, "甲类别", "beta", "新标题ZZ", "读者问：新问题ZZ？")
        sections = self.result["routes"]["甲类别"]["sections"]
        self.assertEqual(sections["beta"], "【新标题ZZ】读者问：新问题ZZ？")
        self.assertEqual(sections["alpha"], "【甲字】读者问：甲问题？")
        self.assertEqual(sections["gamma"], "【丙字】读者问：丙问题？")
        self.assertFieldOrder("甲类别", ["alpha", "beta", "gamma"])
        self.assertPristine(original)

    def test_edit_field_rejects_unknown_field(self):
        with self.assertRaises(self.cards.CardValidationError) as ctx:
            self.cards.edit_field(self.data, "甲类别", "不存在", "标题", "问")
        self.assertIn("字段不存在", str(ctx.exception))

    def test_delete_field_removes_field_and_section(self):
        original = copy.deepcopy(self.data)
        self.result = self.cards.delete_field(self.data, "甲类别", "beta")
        self.assertFieldOrder("甲类别", ["alpha", "gamma"])
        sections = self.result["routes"]["甲类别"]["sections"]
        self.assertNotIn("beta", sections)
        self.assertPristine(original)

    def test_delete_field_rejects_unknown_field(self):
        with self.assertRaises(self.cards.CardValidationError) as ctx:
            self.cards.delete_field(self.data, "甲类别", "不存在")
        self.assertIn("字段不存在", str(ctx.exception))

    def test_move_field_up_reorders_both_lists(self):
        original = copy.deepcopy(self.data)
        self.result = self.cards.move_field(self.data, "甲类别", "gamma", -1)
        self.assertFieldOrder("甲类别", ["alpha", "gamma", "beta"])
        sections = self.result["routes"]["甲类别"]["sections"]
        self.assertEqual(sections["gamma"], "【丙字】读者问：丙问题？")
        self.assertEqual(sections["beta"], "【乙字】读者问：乙问题？")
        self.assertPristine(original)

    def test_move_field_down_reorders_both_lists(self):
        self.result = self.cards.move_field(self.data, "甲类别", "alpha", 1)
        self.assertFieldOrder("甲类别", ["beta", "alpha", "gamma"])

    def test_move_field_at_boundary_is_noop(self):
        self.result = self.cards.move_field(self.data, "甲类别", "alpha", -1)
        self.assertFieldOrder("甲类别", ["alpha", "beta", "gamma"])
        self.assertEqual(
            self.result["routes"]["甲类别"]["sections"]["alpha"],
            "【甲字】读者问：甲问题？")

    def test_move_field_rejects_unknown_field(self):
        with self.assertRaises(self.cards.CardValidationError) as ctx:
            self.cards.move_field(self.data, "甲类别", "不存在", -1)
        self.assertIn("字段不存在", str(ctx.exception))
