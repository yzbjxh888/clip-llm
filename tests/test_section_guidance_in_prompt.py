"""模板 sections 必须进入实际请求正文（TDD red→green）。"""
import json
import unittest

from clipllm02 import Settings, load_defaults
from clipllm02 import settings as settings_mod
from clipllm02.prompts import compose_prompt


def _data_with_category():
    data = load_defaults().as_dict()
    b = dict(data["decision_model_categories"])
    b["测试类别"] = "测试类别判别描述"
    out, errors = settings_mod.apply_decision_model_json(
        data, json.dumps(b, ensure_ascii=False))
    assert errors == []
    return out


class TestSectionGuidanceInPrompt(unittest.TestCase):
    def test_edited_section_text_reaches_request(self):
        data = _data_with_category()
        data["routes"]["测试类别"]["sections"]["what_is_it"] = (
            "【作者是谁】给出哲学家名称。")
        settings = Settings(data)
        composed = compose_prompt(settings.intent("测试类别"), settings)
        self.assertIn("what_is_it：给出哲学家名称。", composed.prompt,
                      "字段写作要求（纯文案，不带【】包装）必须发给模型")
        self.assertNotIn("【作者是谁】", composed.prompt)

    def test_all_edited_sections_reach_request_in_field_order(self):
        data = _data_with_category()
        data["routes"]["测试类别"]["sections"]["what_is_it"] = "【A】作者是谁"
        data["routes"]["测试类别"]["sections"]["background"] = "【B】给出哲学家名称"
        settings = Settings(data)
        composed = compose_prompt(settings.intent("测试类别"), settings)
        self.assertIn("what_is_it：作者是谁", composed.prompt)
        self.assertIn("background：给出哲学家名称", composed.prompt)
        self.assertLess(composed.prompt.index("what_is_it："),
                        composed.prompt.index("background："))

    def test_no_duplicate_when_main_prompt_already_has_text(self):
        data = _data_with_category()
        text = "【作者是谁】给出哲学家名称。"
        data["routes"]["测试类别"]["sections"]["what_is_it"] = text
        data["route_prompts"]["测试类别"] = "你是专家。\n" + text
        settings = Settings(data)
        composed = compose_prompt(settings.intent("测试类别"), settings)
        self.assertEqual(composed.prompt.count(text), 1)


if __name__ == "__main__":
    unittest.main()
