"""字段写作要求：只发纯要求给模型；sections 按 fields 顺序显示（TDD red→green）。"""
import json
import unittest

from clipllm02 import Settings, load_defaults
from clipllm02 import settings as settings_mod
from clipllm02.prompts import compose_prompt


def _data():
    data = load_defaults().as_dict()
    b = dict(data["decision_model_categories"])
    b["测试类别"] = "测试类别判别描述"
    out, errors = settings_mod.apply_decision_model_json(
        data, json.dumps(b, ensure_ascii=False))
    assert errors == []
    return out


class PromptGuidanceClean(unittest.TestCase):
    def test_no_bracket_or_note_wrapper_sent_to_model(self):
        data = _data()
        data["routes"]["测试类别"]["sections"]["what_is_it"] = (
            "【它是什么】（注释：一句话说清这是什么、属于哪个领域。）")
        settings = Settings(data)
        prompt = compose_prompt(settings.intent("测试类别"), settings).prompt
        self.assertIn("what_is_it：一句话说清这是什么、属于哪个领域。", prompt)
        self.assertNotIn("【它是什么】", prompt)
        self.assertNotIn("（注释：", prompt)

    def test_placeholder_title_stripped(self):
        data = _data()
        data["routes"]["测试类别"]["sections"]["structure"] = (
            "【（填写显示标题，如：内部结构）】（注释：分点列出组成部分及相互关系）")
        settings = Settings(data)
        prompt = compose_prompt(settings.intent("测试类别"), settings).prompt
        self.assertIn("structure：分点列出组成部分及相互关系", prompt)
        self.assertNotIn("填写显示标题", prompt)

    def test_empty_section_skipped(self):
        data = _data()
        data["routes"]["测试类别"]["sections"]["examples"] = ""
        settings = Settings(data)
        prompt = compose_prompt(settings.intent("测试类别"), settings).prompt
        self.assertNotIn("examples：", prompt)


class SectionsFollowFieldOrder(unittest.TestCase):
    def test_route_template_json_orders_sections_by_fields(self):
        data = _data()
        pack = data["routes"]["测试类别"]
        pack["sections"] = {k: f"【{k}】说明" for k in reversed(pack["fields"][1:])}
        text = settings_mod.route_template_json(data, "测试类别")
        out = json.loads(text)
        self.assertEqual(list(out["sections"]), pack["fields"][1:])


if __name__ == "__main__":
    unittest.main()
