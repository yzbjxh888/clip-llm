"""空模板守卫：模板正文与查询方式提示词不能同时为空（TDD red→green）。"""
import json
import unittest

from clipllm02 import Settings, load_defaults, validate
from clipllm02 import settings as settings_mod


def _empty_template_data():
    data = load_defaults().as_dict()
    b = dict(data["decision_model_categories"])
    b["哲学术语"] = "哲学术语判别描述"
    out, errors = settings_mod.apply_decision_model_json(
        data, json.dumps(b, ensure_ascii=False))
    assert errors == []
    out["route_prompts"]["哲学术语"] = ""
    out["routes"]["哲学术语"]["prompt"] = ""
    return out


class TestEmptyTemplateGuard(unittest.TestCase):
    def test_empty_template_and_empty_override_is_rejected(self):
        errors = validate(Settings(_empty_template_data()))
        self.assertTrue(any("同时为空" in e.message for e in errors),
                        f"空模板应被拦下，实际错误：{[e.message for e in errors]}")

    def test_query_override_present_is_ok(self):
        data = _empty_template_data()
        for item in data["intents"]:
            if isinstance(item, dict) and item.get("id") == "哲学术语":
                item["prompt_override"] = "你是哲学术语专家，请解释概念。"
        self.assertEqual(validate(Settings(data)), [])

    def test_route_prompt_present_is_ok(self):
        data = _empty_template_data()
        data["routes"]["哲学术语"]["prompt"] = "路由自带的出厂正文"
        self.assertEqual(validate(Settings(data)), [])

    def test_factory_config_has_no_false_positive(self):
        # 出厂配置里 route_prompts 多为空，但路由自带 prompt，不得误报
        self.assertEqual(validate(load_defaults()), [])


if __name__ == "__main__":
    unittest.main()
