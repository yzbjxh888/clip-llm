"""方案X门①②：有 override 时字段要求仍发；手动模板自动补通用字段。

① 根因：prompts.py:258 `if not intent.prompt_override.strip()` 让有专属
   提示词的意图跳过 sections_guidance，字段调了不生效。
② 根因：_add_route 建空白模板时 fields/sections=[]，而派生模板自动补通用8字段。
"""
import copy
import json
import unittest

from clipllm02 import Settings, load_defaults
from clipllm02 import settings as settings_mod
from clipllm02.prompts import compose_prompt, GENERIC_TEMPLATE


def _data_with_category():
    data = load_defaults().as_dict()
    b = dict(data["decision_model_categories"])
    b["测试类别"] = "测试类别判别描述"
    out, errors = settings_mod.apply_decision_model_json(
        data, json.dumps(b, ensure_ascii=False))
    assert errors == []
    return out


class OverrideStillSendsFields(unittest.TestCase):
    """门①：有专属提示词时，字段写作要求必须照样进请求。"""

    def test_override_intent_still_gets_section_guidance(self):
        data = _data_with_category()
        rid = "测试类别"
        intent = next(i for i in data["intents"] if i.get("id") == rid)
        # 模拟手动新建：有固定短 override（只要求 title+answer）
        intent["prompt_override"] = "请解释，严格按 JSON，至少 title 与 answer。"
        data["routes"][rid]["sections"]["what_is_it"] = "【它是什么】一句话说清输入是什么。"
        s = Settings(data)
        composed = compose_prompt(s.intent(rid), s)
        self.assertIn("what_is_it：一句话说清输入是什么", composed.prompt,
                      "有专属提示词时字段要求也必须发，否则字段调了不生效")

    def test_no_duplicate_when_override_already_has_text(self):
        """去重仍生效：override 自己写了字段文案时不重复附加。"""
        data = _data_with_category()
        rid = "测试类别"
        text = "一句话说清输入是什么。"
        intent = next(i for i in data["intents"] if i.get("id") == rid)
        intent["prompt_override"] = f"你是专家。\nwhat_is_it：{text}"
        data["routes"][rid]["sections"]["what_is_it"] = f"【它是什么】{text}"
        s = Settings(data)
        composed = compose_prompt(s.intent(rid), s)
        self.assertEqual(composed.prompt.count(text), 1,
                         "override 已含字段文案时不重复")


class ManualTemplateGetsFields(unittest.TestCase):
    """门②：手动新建空白模板应自动补通用 8 字段（与派生一致）。"""

    def test_new_template_helper_fills_generic_fields(self):
        # 用与 _add_route 相同的方式造空模板，再走补字段函数
        data = _data_with_category()
        pack = data["routes"]["测试类别"]
        pack["fields"] = []
        pack["sections"] = {}
        settings_mod._fill_generic_fields(pack)
        self.assertEqual(pack["fields"], list(GENERIC_TEMPLATE["fields"]))
        self.assertEqual(pack["sections"], GENERIC_TEMPLATE["sections"])


if __name__ == "__main__":
    unittest.main()
