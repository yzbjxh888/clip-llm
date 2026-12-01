"""结果页标题跟随模板 sections 的【】文字（TDD red→green）。"""
import json
import unittest

from clipllm02.studio.json_render import (
    render_json_result,
    section_label_map,
)


RAW = json.dumps({
    "title": "生活世界殖民化",
    "what_is_it": "哈贝马斯提出的概念。",
    "structure": "当下主流观点认为……",
    "examples": "主要争论集中在……",
    "background": "该概念由哈贝马斯提出。",
}, ensure_ascii=False)


class TestSectionTitleInResult(unittest.TestCase):
    def test_extracts_bracket_title_from_sections(self):
        labels = section_label_map({
            "structure": "【现状】当下最主流的观点是什么。",
            "examples": "【争论内容】主要争论了什么。",
            "background": "没有方括号的普通说明",
        })
        self.assertEqual(labels.get("structure"), "现状")
        self.assertEqual(labels.get("examples"), "争论内容")
        self.assertNotIn("background", labels)

    def test_result_uses_section_titles(self):
        labels = {"structure": "现状", "examples": "争论内容",
                  "background": "谁说的", "what_is_it": "它是什么"}
        html = render_json_result(RAW, section_labels=labels)
        self.assertIn("现状", html)
        self.assertIn("争论内容", html)
        self.assertIn("谁说的", html)
        self.assertNotIn(">结构<", html)
        self.assertNotIn(">例句<", html)

    def test_without_labels_keeps_factory_titles(self):
        html = render_json_result(RAW)
        self.assertIn("结构", html)
        self.assertIn("例句", html)


if __name__ == "__main__":
    unittest.main()
