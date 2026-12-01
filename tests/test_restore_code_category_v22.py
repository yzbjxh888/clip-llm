"""Ticket 22 gates: restore the 代码 category/route/intents, keep credentials.

Read-only on the real user config; credential values are compared by SHA-256 and
never printed. The pre-change snapshot lives in the scratch dir.
"""
import hashlib
import json
import os
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from clipllm02 import InputEnvelope, load_defaults  # noqa: E402
from clipllm02 import policy as policy_mod  # noqa: E402
from clipllm02.classify import classify_text, content_kind_of  # noqa: E402
from clipllm02.studio.settings_dialog import SettingsDialog  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
SPEC = ROOT / "spec" / "builtin_settings.json"
INTENTS = ROOT / "spec" / "builtin_intents.json"
CFG = Path.home() / ".config" / "clip-llm02" / "settings.json"
SNAP = Path("/home/zhang/.hermes/profiles/superpowers/cache/scratch/config-before-restore.json")
CODE_INTENTS = ("code.legacy", "code.rewrite", "code.complexity",
                "code.comments", "code.tests", "code.security")
CODE_TEXT = ("def compute_value(x):\n    if x < 0:\n        return -x\n"
             "    return x * 2\n") * 5
CODE_TEXT = CODE_TEXT[:155]
LATEX_TEXT = ("\\begin{align}\nE &= mc^2 \\\\\n"
              "\\int_0^1 x^2 \\, dx &= \\frac{1}{3}\n\\end{align}\n") * 4
LATEX_TEXT = LATEX_TEXT[:155]


def setUpModule():
    pass


def _digest(value):
    return hashlib.sha256(str(value or "").encode("utf-8")).hexdigest()


def _credential_table():
    return SettingsDialog._RESET_KEEP_CREDENTIALS


def _set_credentials_redacted(data):
    out = json.loads(json.dumps(data, ensure_ascii=False))
    for key, section in _credential_table():
        if section:
            out.setdefault(section, {})[key] = "<REDACTED>"
        else:
            out[key] = "<REDACTED>"
    return out


class TestFactoryRestored(unittest.TestCase):
    """RED gates: shipped factory has ten classes including 代码."""

    def test_factory_has_ten_classes_with_code_and_full_intents(self):
        factory = load_defaults().as_dict()
        self.assertEqual(len(factory["decision_model_categories"]), 10)
        self.assertEqual(factory["decision_model_categories"]["代码"],
                         "代码片段或程序代码")
        self.assertEqual(len(factory["routes"]), 11)
        self.assertIn("代码", factory["routes"])
        self.assertEqual(len(factory.get("intents") or []), 41)
        ids = {str(i.get("id")) for i in factory["intents"] if isinstance(i, dict)}
        for intent_id in CODE_INTENTS:
            self.assertIn(intent_id, ids)
        self.assertNotIn("代码", factory.get("removed_decision_categories") or [])

    def test_spec_credentials_still_empty_and_no_real_prefix(self):
        blob = SPEC.read_text(encoding="utf-8")
        data = json.loads(blob)
        for key, section in _credential_table():
            holder = (data.get(section) or {}) if section else data
            self.assertFalse(holder.get(key), f"{key} 出厂必须为空")
        real = json.loads(CFG.read_text(encoding="utf-8"))
        for key, section in _credential_table():
            value = ((real.get(section) or {}).get(key) if section
                     else real.get(key))
            if not value or len(str(value)) < 8:
                continue
            text = str(value)
            prefix = text.split("://", 1)[1][:8] if "://" in text else text[:8]
            self.assertNotIn(prefix, blob)


class TestRealConfigRestored(unittest.TestCase):
    """RED gates: real config restored with credentials/data untouched."""

    def setUp(self):
        self.snap = json.loads(SNAP.read_text(encoding="utf-8"))
        self.data = json.loads(CFG.read_text(encoding="utf-8"))

    def test_real_config_has_code_and_no_tombstone(self):
        self.assertEqual(len(self.data["decision_model_categories"]), 10)
        self.assertEqual(self.data["decision_model_categories"]["代码"],
                         "代码片段或程序代码")
        self.assertEqual(len(self.data["routes"]), 11)
        self.assertIn("代码", self.data["routes"])
        self.assertEqual(len(self.data.get("intents") or []), 41)
        ids = {str(i.get("id")) for i in self.data["intents"] if isinstance(i, dict)}
        for intent_id in CODE_INTENTS:
            self.assertIn(intent_id, ids)
        self.assertNotIn("代码", self.data.get("removed_decision_categories") or [])

    def test_credentials_unchanged_and_no_other_data_change(self):
        for name, expected in self.snap["credential_hashes"].items():
            section, key = name.split(".", 1)
            holder = (self.data.get(section) or {}) if section != "top" else self.data
            self.assertEqual(_digest(holder.get(key)), expected,
                             f"凭据 {name} 不得被恢复动作改写")
        # 除四类被显式恢复的字段外，其余数据必须与变更前一致
        keys = ("decision_model_categories", "routes", "intents",
                "removed_decision_categories")
        before = _set_credentials_redacted(self.snap["rest_data"])
        after = _set_credentials_redacted(self.data)
        for key in keys:
            before.pop(key, None)
            after.pop(key, None)
        self.assertEqual(after, before, "除代码类别/路由/意图/墓碑外不得改其它数据")


class TestEndToEnd(unittest.TestCase):
    """RED gates: 155-char code/latex takes the local mid-tier fast path."""

    def setUp(self):
        self.settings = load_defaults()

    def test_155_char_code_block_is_locally_allowed(self):
        self.assertEqual(len(CODE_TEXT), 155, "夹具：必须恰好 155 字符")
        classified = classify_text(CODE_TEXT, self.settings)
        self.assertEqual(classified.category, "代码")
        self.assertEqual(classified.reason, "code_block")
        self.assertEqual(content_kind_of(classified), "code_block")
        result = policy_mod.route_mid_text(
            InputEnvelope.for_text(CODE_TEXT), self.settings)
        self.assertEqual(result.length_tier, "mid_80_2000")
        self.assertEqual(result.content_kind, "code_block")
        self.assertIs(result.local_classifier_enabled_for_mid, True)
        self.assertIs(result.hard_block, False)
        self.assertIs(result.state_sent, False)

    def test_155_char_latex_is_locally_allowed(self):
        self.assertEqual(len(LATEX_TEXT), 155, "夹具：必须恰好 155 字符")
        classified = classify_text(LATEX_TEXT, self.settings)
        self.assertEqual(classified.category, "LaTeX 公式")
        self.assertEqual(content_kind_of(classified), "latex_formula")
        result = policy_mod.route_mid_text(
            InputEnvelope.for_text(LATEX_TEXT), self.settings)
        self.assertEqual(result.length_tier, "mid_80_2000")
        self.assertEqual(result.content_kind, "latex_formula")
        self.assertIs(result.local_classifier_enabled_for_mid, True)
        self.assertIs(result.hard_block, False)

    def test_classifier_switches_stay_at_ticket21_values(self):
        data = self.settings.as_dict()
        self.assertEqual(data.get("short_classifier_source"), "decision_model")
        self.assertIs(data.get("decision_model_enabled"), True)
        self.assertIs(data.get("local_classifier_enabled"), False)


if __name__ == "__main__":
    unittest.main()
