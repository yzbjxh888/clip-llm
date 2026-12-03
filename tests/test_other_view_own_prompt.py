"""「其他视角」按自己的提示词走，不套用通用模板的字段与 JSON 契约。

用户 2026-12-03 拍板：其他视角（历史背景与起源等）自带独立提示词，
只要 title+answer；不应被强制附加「通用解析」的 7 字段写作要求和
query_type=general 的输出契约（否则模型按 7 字段输出，视角失效）。

从 id 前缀 `view.` 识别其他视角（与 settings.intent / app.py 一致）。
"""
import os
import json
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from clipllm02 import Settings, load_defaults
from clipllm02.models import IntentOption, UserSelection
from clipllm02.prompts import build_request_prompt


def _settings_with_views():
    """从仓库内出厂数据构造，补一个 view.* 意图做夹具，不读本机用户配置。"""
    cfg = load_defaults().as_dict()
    cfg["other_views"] = {
        "items": [{
            "id": "origin",
            "label": "历史背景与起源",
            "prompt": "请介绍历史背景与起源，严格按 JSON 输出，至少包含 title 与 answer。",
        }],
    }
    return Settings(cfg)


class TestOtherViewUsesOwnPrompt(unittest.TestCase):
    def test_view_prompt_has_no_generic_template_fields_or_contract(self):
        """其他视角请求：只有自己的提示词，不含通用字段要求/契约。"""
        s = _settings_with_views()
        view = next(v for v in s.get("other_views", {}).get("items", [])
                    if v.get("id") == "origin")
        it = IntentOption.from_other_view(view)
        sel = UserSelection(request_id="r", envelope_id="e",
                            domain_id="通用解析", intent_id=it.id,
                            format_id="static", allowed_route_ids=("通用解析",))
        composed = build_request_prompt(sel, s, content="数据链路层")
        p = composed.prompt

        # 保留视角自己的提示词（核心意图）
        self.assertIn("历史背景与起源", p)
        self.assertIn("title 与 answer", p)
        # 不附加通用解析的字段写作要求
        self.assertNotIn("【字段写作要求", p)
        for generic_field in ("what_is_it", "summary", "perspectives",
                              "key_points", "examples", "caveats"):
            self.assertNotIn(f"{generic_field}：", p)
        # 不附加 query_type=general 的输出契约
        self.assertNotIn("【输出契约", p)
        self.assertNotIn('"query_type"', p)

    def test_view_still_parses_to_title_answer(self):
        """结果页可按 title/answer 显示（模拟模型按视角提示词返回的 JSON）。"""
        from clipllm02.studio.json_render import render_json_result, section_label_map
        raw = json.dumps({"title": "数据链路层", "answer": "最早出现在ARPANET…"},
                         ensure_ascii=False)
        html = render_json_result(raw, section_labels=section_label_map({}))
        self.assertIn("数据链路层", html)
        self.assertIn("最早出现在ARPANET", html)
        self.assertIn("回答", html)  # answer 的中文标签


if __name__ == "__main__":
    unittest.main()
