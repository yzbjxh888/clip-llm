"""Ticket 44 / v29 gates: return to original narrative structure + optimizations.

Hand-derived from CHANGE-return-to-original-v29.md §3/§4/§5 and
ORIGINAL-9-PROMPTS.md — NOT computed from the artifact under test, so builtin
drift is caught. This file repurposes the v28 gate in place: the v28
all-object-array contract is deliberately reversed for narrative fields, while
confirmed increments (句解 concepts/relations, LaTeX read_aloud+link, 代码
io/subgoals/trace) and the ①②③ renderer gate are kept.
"""
import json
import os
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BUILTIN = ROOT / "spec" / "builtin_settings.json"

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def _builtin():
    with BUILTIN.open(encoding="utf-8") as f:
        return json.load(f)


# Hand-derived targets from CHANGE §4 table ("原基底 + 优化要点") with the
# three confirmed increments overriding where they conflict. "restore" = a
# field/requirement the original had that v28 dropped and v29 must bring back.
EXPECTED_V29 = {
    "英语单词": {
        "fields": ["title", "phonetic", "definitions", "etymology_roots",
                 "phrases", "examples", "memory_tip"],
        "opening": '你是一位英语词汇专家，服务于"桌面词典弹窗"',
        "narrative": ["etymology_roots", "memory_tip"],
        "table": ["definitions"],
        "restore": ["etymology_roots", "memory_tip"],
        "retired": ["morphology", "semantic"],
    },
    "英语短语": {
        "fields": ["title", "literal_meaning", "meaning", "chinese_equivalent",
                 "usage", "similar", "opposite", "common_mistakes", "examples"],
        "opening": '你是一位英语习语与短语专家，服务于"桌面词典弹窗"',
        "narrative": ["literal_meaning", "meaning", "chinese_equivalent"],
        "table": [],
        "restore": [],
        "retired": [],
    },
    "中文词语": {
        "fields": ["title", "type", "identification", "definition",
                 "usage_criteria", "failure_conditions", "neighbors",
                 "operations", "examples", "anchors"],
        "opening": '你是一位中文解析专家，服务于"桌面词典弹窗"',
        "narrative": ["definition", "failure_conditions"],
        "table": [],
        "restore": ["anchors"],
        "retired": [],
    },
    "中文句解": {
        "fields": ["title", "meaning", "concepts", "relations", "structure",
                 "style", "pitfalls"],
        "opening": '你是一位跨学科的句子解读专家，服务于"桌面词典弹窗"',
        "narrative": ["meaning", "structure", "style", "pitfalls"],
        "table": ["concepts", "relations"],
        "restore": ["concepts", "relations"],
        "retired": ["rhetoric", "rewrite", "usage_tips"],
    },
    "中文答疑": {
        "fields": ["title", "answer", "evidence", "key_points", "caveats"],
        "opening": '你是一位中文答疑专家，服务于"桌面词典弹窗"',
        "narrative": ["answer", "caveats"],
        "table": ["evidence"],
        "restore": ["evidence"],
        "retired": [],
    },
    "中文段落": {
        "fields": ["title", "thesis", "conclusion", "structure", "premises",
                   "assumptions", "key_points", "anchors"],
        "opening": '你是一位中文段落解析专家，服务于"桌面词典弹窗"',
        "narrative": ["thesis", "conclusion", "structure"],
        "table": ["premises", "assumptions"],
        "chips": ["anchors"],
        "restore": ["premises", "assumptions"],
        "retired": [],
    },
    "LaTeX 公式": {
        "fields": ["title", "read_aloud", "structure", "meaning", "derivation",
                 "behavior", "applications", "symbols"],
        "opening": '你是一位 LaTeX 数学公式解析专家，服务于"桌面词典弹窗"',
        "narrative": ["read_aloud", "meaning"],
        "table": ["structure", "derivation", "behavior", "applications", "symbols"],
        "restore": ["symbols"],
        "retired": [],
    },
    "代码": {
        "fields": ["title", "purpose", "io", "subgoals", "trace", "pitfalls",
                 "example", "anchors"],
        "opening": '你是一位代码解析专家，服务于"桌面词典弹窗"',
        "narrative": ["purpose"],
        "table": ["io", "subgoals", "trace", "example"],
        "chips": ["anchors"],
        "restore": ["io", "subgoals", "trace"],
        "retired": [],
    },
    "通用解析": {
        "fields": ["title", "what_is_it", "summary", "perspectives",
                 "key_points", "examples", "caveats"],
        "opening": '你是一位技术讲解专家，服务于"桌面词典弹窗"',
        "narrative": ["what_is_it", "summary"],
        "table": ["perspectives", "examples"],
        "chips": ["key_points", "caveats"],
        "restore": ["key_points"],
        "retired": [],
    },
}

FROZEN_FIELDS = {
    "中文词语": ["title", "type", "identification", "definition",
             "usage_criteria", "failure_conditions", "neighbors",
             "operations", "examples", "anchors"],
    # 化学物质 is outside the CHANGE §4 nine-template table — keep v28 verbatim.
    "化学物质": ["title", "symbol", "micro", "macro", "bridge", "safety", "uses"],
}

# v29 original-structure labels still absent from FIELD_LABELS. The 7 default
# keys (basis/supports/boundary/demonstrates/field/perspectives/scenario) are
# already present and must NOT be re-added.
# 17 keys added in ticket 44 — exact Chinese labels hand-derived from the
# v29 field semantics.
NEW_LABELS_V29 = {
    "details": "详情", "gist": "主旨", "sentences": "句子", "terms": "术语",
    "cn": "中文", "sentence_map": "逐句解析", "logic": "句间逻辑",
    "takeaways": "要点", "key_concepts": "关键概念", "reasoning": "论断依据",
    "followups": "追问", "subtype": "问句类型", "direct_answer": "直接答案",
    "term": "术语", "point": "要点", "sense": "义项", "usage_tips": "易错提示",
}
# These already had Chinese labels before v29 (wording not specified by CHANGE) —
# assert only that they map to Chinese, not my invented exact string.
PREEXISTING_CN_LABELS = [
    "expression", "steps", "notes", "read_as", "kind",
    "conditions", "application", "usage", "related",
]

LENGTH_BAND = {rid: (1500, 2500) for rid in EXPECTED_V29}
LENGTH_BAND["中文词语"] = (2500, 3000)
# 2026-11-29 固化：LaTeX 读法强化（讲所指+谱解范例）后 2638 字
LENGTH_BAND["LaTeX 公式"] = (1500, 2700)


class TestReturnToOriginal(unittest.TestCase):
    """Stage 1: 9 templates on original narrative structure + optimizations."""

    def setUp(self):
        self.routes = _builtin()["routes"]

    def test_fields_match_v29_target(self):
        for rid, spec in EXPECTED_V29.items():
            self.assertEqual(list(self.routes[rid].get("fields") or []), spec["fields"],
                             f"{rid} fields not the v29 target")

    def test_frozen_routes_unchanged(self):
        for rid, fields in FROZEN_FIELDS.items():
            self.assertEqual(list(self.routes[rid].get("fields") or []), fields,
                             f"{rid} fields must stay frozen")

    def test_restored_fields_present(self):
        for rid, spec in EXPECTED_V29.items():
            prompt = str(self.routes[rid].get("prompt") or "")
            for f in spec["restore"]:
                self.assertIn(f, prompt, f"{rid} lost restored field {f}")
                self.assertIn(f, (self.routes[rid].get("sections") or {}),
                              f"{rid}.{f} has no guidance")

    def test_retired_v28_fields_removed(self):
        for rid, spec in EXPECTED_V29.items():
            fields = self.routes[rid].get("fields") or []
            for f in spec["retired"]:
                self.assertNotIn(f, fields, f"{rid} still has retired field {f}")

    def test_paired_fields_declare_object_array(self):
        for rid, spec in EXPECTED_V29.items():
            for f in spec["table"]:
                guidance = (self.routes[rid].get("sections") or {}).get(f, "")
                # Scope to THIS field's guidance, not the whole prompt — a whole
                # prompt contains 对象数组 for other fields and passes vacuously.
                self.assertIn("对象数组", guidance,
                              f"{rid}.{f} guidance must declare object array")

    def test_chip_fields_declare_short_array(self):
        for rid, spec in EXPECTED_V29.items():
            for f in spec.get("chips", []):
                guidance = (self.routes[rid].get("sections") or {}).get(f, "")
                self.assertTrue("短数组" in guidance or "标签" in guidance,
                                f"{rid}.{f} guidance must declare short-array/chips")

    def test_narrative_fields_declare_string_paragraph(self):
        for rid, spec in EXPECTED_V29.items():
            for f in spec["narrative"]:
                guidance = (self.routes[rid].get("sections") or {}).get(f, "")
                # Scope to THIS field's guidance (see paired-fields note).
                self.assertTrue("字符串" in guidance or "段落" in guidance,
                                f"{rid}.{f} guidance must declare string paragraph")

    def test_persona_opening_kept(self):
        for rid, spec in EXPECTED_V29.items():
            prompt = str(self.routes[rid].get("prompt") or "")
            self.assertTrue(prompt.startswith(spec["opening"]),
                            f"{rid} lost persona opening: {prompt[:40]!r}")

    def test_reader_question_and_cognitive_order_kept(self):
        for rid in EXPECTED_V29:
            prompt = str(self.routes[rid].get("prompt") or "")
            self.assertIn("读者问", prompt, f"{rid} lost reader-question guidance")
            self.assertTrue("输出顺序" in prompt or "认知顺序" in prompt,
                            f"{rid} lost cognitive-order marker")

    def test_anti_repetition_rule(self):
        for rid in EXPECTED_V29:
            prompt = str(self.routes[rid].get("prompt") or "")
            self.assertTrue("复述" in prompt or "重复" in prompt,
                            f"{rid} missing anti-repetition rule (opt 1)")

    def test_verifiable_anchors_explicit(self):
        for rid in ("中文答疑", "中文段落", "中文词语"):
            prompt = str(self.routes[rid].get("prompt") or "")
            self.assertIn("锚点", prompt, f"{rid} lost explicit 可核验锚点 (opt 2)")

    def test_original_specific_requirements_restored(self):
        latex = str(self.routes["LaTeX 公式"].get("prompt") or "")
        self.assertIn("symbols", latex, "LaTeX lost symbols essence")
        self.assertIn("link", latex, "LaTeX lost cross-representation link")
        code = str(self.routes["代码"].get("prompt") or "")
        self.assertTrue("不确定" in code or "宁可留空" in code,
                        "code lost uncertainty marking")
        general = str(self.routes["通用解析"].get("prompt") or "")
        self.assertIn("英文全称", general, "general lost 缩写→英文全称→中文释义")

    def test_length_band(self):
        for rid, (lo, hi) in LENGTH_BAND.items():
            n = len(str(self.routes[rid].get("prompt") or ""))
            self.assertTrue(lo <= n <= hi,
                            f"{rid} prompt length {n} outside [{lo},{hi}]")

    def test_json_and_prohibition_kept(self):
        for rid in EXPECTED_V29:
            prompt = str(self.routes[rid].get("prompt") or "")
            self.assertIn("JSON", prompt, f"{rid} lost JSON rule")
            self.assertIn("禁止", prompt, f"{rid} lost prohibition list")


class TestRendererV29(unittest.TestCase):
    """Stage 2: Chinese labels for original fields + keep ①②③."""

    def setUp(self):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

    def test_new_field_labels_present(self):
        from clipllm02.studio.json_render import FIELD_LABELS
        for key, label in NEW_LABELS_V29.items():
            self.assertEqual(FIELD_LABELS.get(key), label,
                             f"FIELD_LABELS[{key}] must be {label}")
        for key in PREEXISTING_CN_LABELS:
            val = FIELD_LABELS.get(key)
            self.assertIsNotNone(val, f"FIELD_LABELS[{key}] missing")
            self.assertFalse(str(val).isascii(),
                             f"FIELD_LABELS[{key}] must be Chinese, got {val!r}")

    def test_cognitive_numbering_in_field_heads(self):
        from clipllm02.studio.json_render import render_json_result
        payload = {"title": "x", "query_type": "demo",
                   "summary": "总览", "key_points": ["甲", "乙"], "caveats": "小心"}
        html = render_json_result(json.dumps(payload, ensure_ascii=False))
        self.assertIn("①", html, "first field head must carry ①")
        self.assertIn("②", html, "second field head must carry ②")

    def test_object_array_renders_chinese_headers(self):
        from clipllm02.studio.json_render import render_json_result
        payload = {"title": "definitions", "query_type": "english_word",
                   "definitions": [{"pos": "v.", "meaning": "建造", "cue": "提示"}]}
        html = render_json_result(json.dumps(payload, ensure_ascii=False))
        self.assertIn("<table", html)
        for h in ("义项", "词性", "含义", "提示"):
            self.assertIn(h, html, f"missing Chinese header: {h}")

    def test_short_array_renders_as_chips(self):
        from clipllm02.studio.json_render import render_json_result
        payload = {"title": "chips", "query_type": "english_word",
                   "phrases": ["construct", "build", "form"]}
        html = render_json_result(json.dumps(payload, ensure_ascii=False))
        self.assertIn("background-color:", html)
        self.assertIn("construct", html)
        self.assertIn("&nbsp;", html, "chips must use &nbsp; padding")

    def test_no_forbidden_decorations_in_emitted_html(self):
        from clipllm02.studio.json_render import render_json_result
        payload = {"title": "x", "definitions": [{"pos": "v.", "meaning": "建造"}],
                   "key_points": ["甲"]}
        html = render_json_result(json.dumps(payload, ensure_ascii=False))
        for forbidden in ("border-radius", "display:flex", "display: inline-block",
                          "linear-gradient", "flex-direction"):
            self.assertNotIn(forbidden, html, f"forbidden decoration: {forbidden}")


if __name__ == "__main__":
    unittest.main()
