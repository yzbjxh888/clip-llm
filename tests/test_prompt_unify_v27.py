"""Ticket 42 / v27 gates (single fact source + restore-all button + render).

Hand-derived expectations from CHANGE-prompt-unify-v27.md and the recon
per-route field-diff table. These are NOT computed from the artifact under
test, so a drift in builtin_settings.json is caught, not absorbed.
"""
import json
import os
import re
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
BUILTIN = ROOT / "spec" / "builtin_settings.json"
LEGACY = ROOT / "spec" / "legacy_assets.json"

# Exact rid strings (byte-identical in builtin.routes and legacy.packs).
NINE = [
    "英语单词", "英语短语", "中文词语", "中文句解", "中文答疑",
    "中文段落", "LaTeX 公式", "代码", "通用解析",
]

# Hand-derived from the builtin `fields` list per route (the authoritative
# target) and the legacy-only fields that must disappear from the rewrite.
EXPECTED = {
    "英语单词": {
        "fields": ['title', 'phonetic', 'definitions', 'etymology_roots', 'phrases', 'examples', 'memory_tip'],
        "retired": [],
        "opening": "你是一位英语词汇专家，服务于",
        "reader_q": False,
    },
    "英语短语": {
        "fields": ['title', 'literal_meaning', 'meaning', 'chinese_equivalent', 'usage', 'similar', 'opposite', 'common_mistakes', 'examples'],
        "retired": [],
        "opening": "你是一位英语习语与短语专家，服务于",
        "reader_q": False,
    },
    "中文词语": {
        "fields": ['title', 'type', 'identification', 'definition', 'usage_criteria', 'failure_conditions', 'neighbors', 'operations', 'examples', 'anchors'],
        "retired": [],
        "opening": "你是一位中文解析专家，服务于",
        "reader_q": False,
    },
    "中文句解": {
        "fields": ['title', 'meaning', 'concepts', 'relations', 'structure', 'style', 'pitfalls'],
        "retired": ["rhetoric", "rewrite", "usage_tips", "terms"],
        "opening": "你是一位跨学科的句子解读专家，服务于",
        "reader_q": True,
    },
    "中文答疑": {
        "fields": ['title', 'answer', 'evidence', 'key_points', 'caveats'],
        "retired": ["subtype", "direct_answer", "key_concepts", "reasoning",
                    "followups"],
        "opening": "你是一位中文答疑专家，服务于",
        "reader_q": True,
    },
    "中文段落": {
        "fields": ['title', 'thesis', 'conclusion', 'structure', 'premises', 'assumptions', 'key_points'],
        "retired": ["subtype", "gist", "sentence_map", "takeaways"],
        "opening": "你是一位中文段落解析专家，服务于",
        "reader_q": True,
    },
    "LaTeX 公式": {
        "fields": ['title', 'read_aloud', 'structure', 'meaning', 'derivation', 'behavior', 'applications', 'symbols'],
        "retired": ["read_as"],
        "opening": "你是一位 LaTeX 数学公式解析专家，服务于",
        "reader_q": False,
    },
    "代码": {
        "fields": ['title', 'purpose', 'io', 'subgoals', 'trace', 'pitfalls', 'example'],
        "retired": [],
        "opening": "你是一位代码解析专家，服务于",
        "reader_q": False,
    },
    "通用解析": {
        "fields": ['title', 'what_is_it', 'summary', 'perspectives', 'key_points', 'examples', 'caveats'],
        "retired": ["pitfalls"],
        "opening": "你是一位技术讲解专家，服务于",
        "reader_q": False,
    },
}


def _has_token(text, token):
    return re.search(r"\b" + re.escape(token) + r"\b", text) is not None


def _builtin():
    with BUILTIN.open(encoding="utf-8") as f:
        return json.load(f)


def _legacy():
    with LEGACY.open(encoding="utf-8") as f:
        return json.load(f)


class TestNinePromptsRewritten(unittest.TestCase):
    """The 9 builtin route prompts must be the rewritten long prompts, not
    the old 55-146 char placeholders and not a mechanical copy of legacy."""

    def setUp(self):
        self.data = _builtin()
        self.routes = self.data["routes"]

    def test_all_nine_rids_present(self):
        for rid in NINE:
            self.assertIn(rid, self.routes, rid)

    def test_each_prompt_is_long(self):
        for rid in NINE:
            prompt = str(self.routes[rid].get("prompt") or "")
            self.assertGreater(len(prompt), 1000,
                               f"{rid} prompt too short ({len(prompt)}): not the rewritten long prompt")

    def test_each_prompt_mentions_all_current_fields(self):
        for rid in NINE:
            prompt = str(self.routes[rid].get("prompt") or "")
            missing = [f for f in EXPECTED[rid]["fields"] if not _has_token(prompt, f)]
            self.assertEqual(missing, [], f"{rid} prompt missing builtin fields: {missing}")

    def test_each_prompt_drops_retired_fields(self):
        for rid in NINE:
            prompt = str(self.routes[rid].get("prompt") or "")
            present = [f for f in EXPECTED[rid]["retired"] if _has_token(prompt, f)]
            self.assertEqual(present, [], f"{rid} prompt still instructs retired fields: {present}")

    def test_each_prompt_keeps_persona_opening(self):
        for rid in NINE:
            prompt = str(self.routes[rid].get("prompt") or "")
            self.assertTrue(prompt.startswith(EXPECTED[rid]["opening"]),
                            f"{rid} lost persona opening: {prompt[:40]!r}")

    def test_reader_question_teaching_kept_where_present(self):
        for rid in NINE:
            if not EXPECTED[rid]["reader_q"]:
                continue
            prompt = str(self.routes[rid].get("prompt") or "")
            self.assertIn("读者问", prompt, f"{rid} lost 读者问 teaching framing")

    def test_examples_and_prohibition_and_json_kept(self):
        for rid in NINE:
            prompt = str(self.routes[rid].get("prompt") or "")
            self.assertIn("JSON", prompt, f"{rid} lost JSON-output instruction")
            self.assertIn("禁止", prompt, f"{rid} lost prohibition list")
            # A worked example is written either as an explicit "JSON 示例" or
            # as a full skeleton under "【输出字段】" (中文词语 legacy form).
            self.assertTrue("示例" in prompt or "输出字段" in prompt,
                            f"{rid} lost worked JSON example")

    def test_cognitive_order_marker_kept(self):
        for rid in NINE:
            prompt = str(self.routes[rid].get("prompt") or "")
            self.assertTrue("输出顺序" in prompt or "认知顺序" in prompt,
                            f"{rid} lost cognitive-order guidance")


SENTINEL = "INJECTED_LEGACY_SENTINEL_v27"


class TestSingleFactSource(unittest.TestCase):
    """load_defaults / load_config must return the builtin long prompt, not
    the legacy-assets long prompt, with no injection at any of the three
    sites (settings.py load_defaults, config.py load_config/settings_from_data).

    Uses a distinctive sentinel in a temp legacy asset so the gate bites even
    where a rewritten builtin prompt happens to equal the legacy text.
    """

    def setUp(self):
        self.data = _builtin()
        self.buildin_prompts = {rid: str(self.data["routes"][rid]["prompt"])
                                for rid in NINE}
        self._old_spec = os.environ.get("CLIPLLM02_SPEC_DIR")
        self._old_xdg = os.environ.get("XDG_CONFIG_HOME")
        self._tmp = tempfile.TemporaryDirectory()
        self.spec = Path(self._tmp.name) / "spec"
        shutil.copytree(ROOT / "spec", self.spec)
        # Poison the temp legacy asset with a sentinel for all 9 packs.
        lp = self.spec / "legacy_assets.json"
        data = json.loads(lp.read_text(encoding="utf-8"))
        for rid in NINE:
            if rid in data.get("packs", {}):
                data["packs"][rid]["prompt"] = SENTINEL + rid
        lp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n",
                      encoding="utf-8")
        self.sentinel_data = data

    def tearDown(self):
        self._tmp.cleanup()
        for key, val in (("CLIPLLM02_SPEC_DIR", self._old_spec),
                         ("XDG_CONFIG_HOME", self._old_xdg)):
            if val is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = val

    def test_load_defaults_ignores_legacy_prompt(self):
        from clipllm02.settings import load_defaults
        settings = load_defaults(spec_dir=self.spec)
        for rid in NINE:
            got = str(settings.routes[rid]["prompt"])
            self.assertEqual(got, self.buildin_prompts[rid],
                             f"load_defaults {rid} not the builtin prompt")
            self.assertNotIn(SENTINEL, got,
                             f"load_defaults {rid} still injected legacy prompt")

    def test_load_config_ignores_legacy_prompt(self):
        from clipllm02.studio import config as config_mod
        os.environ["CLIPLLM02_SPEC_DIR"] = str(self.spec)
        os.environ["XDG_CONFIG_HOME"] = str(Path(self._tmp.name) / "xdg")
        # config.py's legacy_path() ignores CLIPLLM02_SPEC_DIR, so patch the
        # loader itself to hand back the poisoned legacy asset.
        with patch.object(config_mod, "load_legacy",
                          return_value=self.sentinel_data):
            settings = config_mod.load_config()
        for rid in NINE:
            got = str(settings.routes[rid]["prompt"])
            self.assertEqual(got, self.buildin_prompts[rid],
                             f"load_config {rid} not the builtin prompt")
            self.assertNotIn(SENTINEL, got,
                             f"load_config {rid} still injected legacy prompt")

    def test_rewritten_routes_differ_from_legacy(self):
        # The 6 drifted routes were genuinely rewritten; the 3 aligned routes
        # reuse legacy verbatim by design, so only the drifted ones must differ.
        legacy = _legacy()
        drifted = ["中文句解", "中文答疑", "中文段落", "LaTeX 公式", "代码", "通用解析"]
        for rid in drifted:
            self.assertNotEqual(self.buildin_prompts[rid],
                                str(legacy["packs"][rid]["prompt"]),
                                f"{rid}: rewritten prompt must differ from legacy")


if __name__ == "__main__":
    unittest.main()
