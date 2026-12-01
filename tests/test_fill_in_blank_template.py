"""新增类别的通用模板是填空骨架；占位标题不进结果页（TDD red→green）。"""
import json
import unittest

from clipllm02 import Settings, load_defaults
from clipllm02 import settings as settings_mod
from clipllm02.prompts import GENERIC_TEMPLATE
from clipllm02.studio.json_render import section_label_map


class TestFillInTheBlankTemplate(unittest.TestCase):
    def test_generic_sections_are_fill_in_blank_with_reader_question(self):
        for key in GENERIC_TEMPLATE["fields"]:
            if key == "title":
                continue
            text = GENERIC_TEMPLATE["sections"][key]
            self.assertIn("【（填写显示标题", text, f"{key} 应保留填空标题位")
            self.assertIn("】读者问：", text, f"{key} 应带读者问式说明")
            self.assertLess(text.index("【"), text.index("】读者问："))

    def test_placeholder_titles_are_filtered(self):
        labels = section_label_map(GENERIC_TEMPLATE["sections"])
        self.assertEqual(labels, {},
                         f"占位【】不得当标题，实际：{labels}")

    def test_filled_title_is_extracted(self):
        sections = dict(GENERIC_TEMPLATE["sections"])
        sections["structure"] = "【现状】（注释：写下当前主流观点）"
        labels = section_label_map(sections)
        self.assertEqual(labels, {"structure": "现状"})

    def test_new_category_gets_fill_in_blank_template(self):
        data = load_defaults().as_dict()
        b = dict(data["decision_model_categories"])
        b["测试新类"] = "测试类别"
        out, errors = settings_mod.apply_decision_model_json(
            data, json.dumps(b, ensure_ascii=False))
        self.assertEqual(errors, [])
        pack = out["routes"]["测试新类"]
        self.assertEqual(pack["fields"], GENERIC_TEMPLATE["fields"])
        self.assertEqual(pack["sections"], GENERIC_TEMPLATE["sections"])
        self.assertEqual(section_label_map(pack["sections"]), {})
        self.assertEqual(settings_mod.validate(Settings(out)), [])


if __name__ == "__main__":
    unittest.main()
