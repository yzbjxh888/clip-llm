"""v30 render gates: 结果页回归 README 式干净样式。

三个真实 bug（用户 2026-11-29 实测截图）：
1. query_type 英文标签（latex/english_word/chinese/code）直接画成 chip，未走中文映射。
2. 模型在 JSON 前写的引导文字（fringes）与 title 重复，仍被当 note 贴一遍。
3. 代码类结果里的整段源码挤在普通段落，没有 <pre> 代码块。

RED first: these gates fail on current renderer; fix in _render_data / render_json_result.
No real network. Pure rendering, no Qt event loop needed.
"""
import json
import unittest

from clipllm02.studio.json_render import render_json_result


class TestCleanRenderV30(unittest.TestCase):
    def test_no_english_query_type_label(self):
        """结果里不该出现 latex/english_word/chinese/code 这类英文标签。"""
        cases = [
            {"query_type": "latex", "title": "E=mc²", "meaning": "质能方程"},
            {"query_type": "english_word", "title": "release", "phonetic": "/rɪˈliːs/"},
            {"query_type": "chinese", "title": "渲染", "definition": "把数据绘成图像"},
            {"query_type": "code", "title": "快速排序", "purpose": "升序排序"},
        ]
        for data in cases:
            html = render_json_result(json.dumps(data, ensure_ascii=False))
            self.assertNotIn(data["query_type"], html,
                             f"{data['query_type']} 英文标签不应出现在结果里")

    def test_title_not_repeated_from_fringes(self):
        """模型在 JSON 前写一遍查询主体时，fringes 不应再贴一遍。"""
        raw = 'release\n{"query_type":"english_word","title":"release","phonetic":"/r/"}'
        html = render_json_result(raw)
        self.assertEqual(html.count("release"), 1,
                         "查询主体只应显示一次（title），fringes 重复须丢弃")
        # 用 json.dumps 保证 title 里的 ^{...} 被正确转义为合法 JSON
        payload = json.dumps({"query_type": "latex", "title": "yₖ=ΣPₖⱼ(x)e^{λⱼx}",
                              "meaning": "求和公式"}, ensure_ascii=False)
        raw2 = '这是公式 yₖ=ΣPₖⱼ(x)e^{λⱼx}\n' + payload
        html2 = render_json_result(raw2)
        self.assertLessEqual(html2.count("yₖ"), 1,
                             "公式主体只应显示一次")

    def test_code_block_uses_pre(self):
        """代码类结果的源码段落应渲染成 <pre> 代码块。"""
        data = {
            "query_type": "code",
            "title": "快速排序",
            "purpose": "def quick_sort(nums):\n    return sorted(nums)\n\n返回升序新列表，不修改原列表。",
        }
        html = render_json_result(json.dumps(data, ensure_ascii=False))
        # 渲染器给 <pre> 内联了 style，断言标签名而非精确匹配
        self.assertIn("<pre", html, "多行源码应渲染为 <pre> 代码块")

    def test_bare_keys_in_json_repaired(self):
        """模型漏写键名引号（description: "..."）时仍能解析成结构化结果。"""
        from pathlib import Path
        raw = Path(__file__).with_name("_quark_raw_v30.txt").read_text(encoding="utf-8")
        html = render_json_result(raw)
        self.assertNotIn("不是完整 JSON", html,
                         "真实模型返回（裸键 description:）应被修复并结构化渲染")
        self.assertIn("夸克模型", html)
        self.assertIn("重子", html)
        # relations 两行都要渲染成表格，不能按原文贴
        self.assertGreaterEqual(html.count("<table"), 2,
                                "concepts/relations 应各渲染成表格")

    def test_title_hidden_when_equals_query_text(self):
        """右上查询气泡(用户消息)已显示所查内容 → 结果页不再显示同样的 title。"""
        data = {"query_type": "chinese_sentence", "title": "微扰量子色动力学与渐近自由。",
                "meaning": "一种强子结构模型", "style": "粒子物理"}
        html = render_json_result(json.dumps(data, ensure_ascii=False),
                                  query_text="微扰量子色动力学与渐近自由。")
        self.assertNotIn("<h3>微扰量子色动力学与渐近自由。</h3>", html,
                         "title 与查询框相同时不重复显示（去掉左下大标题）")
        self.assertNotIn("解释结果", html,
                         "不要出现「解释结果」占位标题")
        self.assertIn("一种强子结构模型", html, "正文仍要显示")

    def test_title_shown_when_differs_from_query(self):
        """title 与查询内容不同时（如代码简述），仍显示标题。"""
        data = {"query_type": "code", "title": "快速排序的实现", "purpose": "升序排序"}
        html = render_json_result(json.dumps(data, ensure_ascii=False),
                                  query_text="def quick_sort(arr)")
        self.assertIn("<h3>快速排序的实现</h3>", html)

    def test_structure_plain_string_with_circled_numbers_splits(self):
        """纯字符串 structure 里的 ①②③④ 要自动拆成多行，不挤成一段。"""
        data = {"query_type": "chinese_sentence", "title": "夸克模型",
                "meaning": "定义",
                "structure": "① 断言了量子色动力学的理论归属及其数学自治性。 ② 靠非阿贝尔规范场的渐近自由机理成立，这由β函数负值保证。 ③ 适用前提是高动量转移。 ④ 由此可推出高能下可用微扰展开。"}
        html = render_json_result(json.dumps(data, ensure_ascii=False))
        # 应该拆成 4 个块（<li> 或 <p>），而不是一整段连写
        li_count = html.count("<li>")
        self.assertGreaterEqual(li_count, 4,
                                "纯字符串里的①②③④应拆成4行，实际< li>数=%d" % li_count)
        self.assertNotIn("① 断言了量子色动力学的理论归属及其数学自治性。 ②", html,
                         "不应保留①和②连在同一行的原样")

    def test_structure_short_array_still_renders_as_list(self):
        """A1：structure 是字符串数组时，即使每项短也要逐条分行，不做 chip。"""
        data = {"query_type": "chinese_sentence", "title": "夸克模型",
                "meaning": "定义",
                "structure": ["① 断言了什么：强子由夸克组成。",
                              "② 靠什么成立：SU(3) 对称性。",
                              "③ 前提：标准模型。",
                              "④ 推出：两种组合模式。"],
                "style": "物理"}
        html = render_json_result(json.dumps(data, ensure_ascii=False))
        self.assertGreaterEqual(html.count("<li>"), 4,
                                "structure 每条要独立成 <li> 分行，不能挤成 chip")

    def test_no_placeholder_when_title_missing(self):
        """没有 title 字段时也不显示"解释结果"占位，直接是正文。"""
        data = {"query_type": "general", "answer": "直接给答案"}
        html = render_json_result(json.dumps(data, ensure_ascii=False))
        self.assertNotIn("解释结果", html, "无 title 时不应有占位标题")

    def test_formula_title_dedup_with_dollar_delimiters(self):
        """查询气泡里是 $$公式$$，结果 title 是 plain 公式 → 也要去重（只显示一行）。"""
        formula = 'y_k = \\sum_{j=1}^r P_{kj}(x)e^{\\lambda_j x}, (k = 1, 2, ..., n).'
        data = {"query_type": "latex", "title": formula,
                "meaning": "常系数线性微分方程组的通解"}
        # 查询气泡传的是原始输入（带 $$）
        html = render_json_result(json.dumps(data, ensure_ascii=False),
                                  query_text='$$' + formula + '$$')
        # 结果里的公式 title 应被去重隐藏（查询气泡已显示）
        self.assertNotIn("<h3>", html.replace("<h3 style='margin:0;'></h3>", ""),
                         "公式 title 与查询(去$$后)相同时不应再显示大标题")

    def test_user_bubble_is_left_aligned(self):
        """右上查询气泡改为左对齐（用户要求，不再靠右）。"""
        from clipllm02.studio.query_tab import QueryTab
        bubble = QueryTab._user_bubble("渲染器")
        self.assertIn("align='left'", bubble,
                      "查询气泡应左对齐，不应再是 align='right'")
        self.assertNotIn("align='right'", bubble)

    def test_user_bubble_shows_full_multiline_text(self):
        """B方案：气泡完整显示、保留换行缩进、不改代码下划线。"""
        from clipllm02.studio.query_tab import QueryTab
        code = ("def main(argv: List[str] | None = None) -> int:\n"
                "    parser = build_parser()\n"
                "    args = parser.parse_args(argv)\n"
                "    try:\n"
                "        args.func(args)\n"
                "    except Exception as exc:\n"
                "        return 1\n"
                "    return 0")
        bubble = QueryTab._user_bubble(code)
        self.assertIn("return 0", bubble, "长文本不应被截断（去掉[:300]）")
        self.assertIn("build_parser", bubble)
        self.assertIn("<br>", bubble, "多行应逐行折行，不用不折行的 <pre>")
        self.assertEqual(bubble.count("<br>"), code.count("\n"),
                         "换行数应等于输入的换行数（逐行保留）")
        self.assertIn("&nbsp;", bubble, "行首缩进应转成 &nbsp; 保留")
        self.assertNotIn("_(s)", bubble, "代码下划线不应被误判为 LaTeX 下标")

    def test_code_gets_syntax_highlight(self):
        """代码块/单行代码用 pygments 上色（内联 style，QTextBrowser 兼容）。"""
        data = {"query_type": "code", "title": "快速排序",
                "purpose": "def quick_sort(nums):\n    return sorted(nums)"}
        html = render_json_result(json.dumps(data, ensure_ascii=False))
        self.assertIn("color:", html, "代码关键字/函数应有内联颜色")
        self.assertIn("quick_sort", html, "代码标识符保持原样")
        self.assertNotIn("quick_(s)ort", html, "下划线不应被改成下标")

    def test_inline_code_in_table_keeps_underscore(self):
        """表格单元格里的单行代码（如 subgoals.code）下划线不被误判。"""
        data = {"query_type": "code", "title": "快速排序",
                "subgoals": [{"goal": "分区", "code": "pivot = quick_sort(nums)", "note": "递归"}]}
        html = render_json_result(json.dumps(data, ensure_ascii=False))
        self.assertIn("quick_sort", html)
        self.assertNotIn("quick_(s)ort", html)


    def test_user_bubble_fits_within_view(self):
        """气泡不能撑出界面：不用 QTextBrowser 不支持的 CSS，多行用可折行的 <br>。"""
        from clipllm02.studio.query_tab import QueryTab
        long_code = ("def main(argv: List[str] | None = None) -> int:\n"
                     "    parser = build_parser()\n"
                     "    args = parser.parse_args(argv)")
        bubble = QueryTab._user_bubble(long_code)
        self.assertNotIn("display:inline-block", bubble,
                         "QTextBrowser 不支持 inline-block，气泡宽度会失控")
        self.assertNotIn("max-width", bubble, "QTextBrowser 不支持 max-width")
        self.assertNotIn("<pre", bubble, "<pre> 不折行，长代码会溢出界面")
        self.assertIn("<br>", bubble, "多行应转成可折行的 <br>")
        self.assertIn("return 0", QueryTab._user_bubble("x\n    return 0"),
                      "缩进内容仍要完整保留")


if __name__ == "__main__":
    unittest.main()
