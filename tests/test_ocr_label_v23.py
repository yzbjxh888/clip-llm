"""Ticket 23 gates: image.ocr label rename only, everywhere, no functional drift.

Credential values are compared by SHA-256 and never printed. The pre-change
snapshot (label redacted) lives in the scratch dir.
"""
import hashlib
import json
import os
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from clipllm02 import (  # noqa: E402
    AssetRef, InputEnvelope, build_menu, load_defaults, preflight, suggest,
)

ROOT = Path(__file__).resolve().parents[1]
FILES = (ROOT / "spec" / "builtin_intents.json",
         ROOT / "spec" / "builtin_settings.json",
         Path.home() / ".config" / "clip-llm02" / "settings.json")
SNAP = Path("/home/zhang/.hermes/profiles/superpowers/cache/scratch/ocr-label-before.json")
NEW = "提取文字与公式（LaTeX）"
OLD = "提取图片中的文字"


def setUpModule():
    pass


def _digest(value):
    return hashlib.sha256(str(value or "").encode("utf-8")).hexdigest()


def _ocr(data):
    for item in data.get("intents") or []:
        if isinstance(item, dict) and str(item.get("id")) == "image.ocr":
            return item
    raise AssertionError("夹具：找不到 image.ocr 意图")


class _LabelCase(unittest.TestCase):
    def setUp(self):
        self.snap = json.loads(SNAP.read_text(encoding="utf-8"))
        self.docs = [(p, p.read_text(encoding="utf-8"),
                      json.loads(p.read_text(encoding="utf-8"))) for p in FILES]

    def tearDown(self):
        pass


class TestLabelRenamed(_LabelCase):
    """RED gates: text-only rename in all three authoritative copies."""

    def test_all_three_labels_use_new_wording(self):
        for path, _, data in self.docs:
            self.assertEqual(_ocr(data).get("label"), NEW, f"{path.name} 的 label 未更新")
            self.assertNotIn(OLD, path.read_text(encoding="utf-8"),
                             f"{path.name} 仍残留旧文案")

    def test_ocr_entry_unchanged_except_label(self):
        for path, _, data in self.docs:
            red = json.loads(json.dumps(_ocr(data), ensure_ascii=False))
            red["label"] = "<REDACTED>"
            base = ("builtin_intents.json" if path.name == "builtin_intents.json"
                    else "builtin_settings.json" if path.name == "builtin_settings.json"
                    else None)
            key = base + "_ocr_entry" if base else "real_ocr_entry"
            self.assertEqual(red, self.snap[key],
                             f"{path.name} 的 image.ocr 除 label 外不得改动")

    def test_intent_order_unchanged(self):
        for path, _, data in self.docs:
            ids = [str(i.get("id")) for i in data.get("intents") or []
                   if isinstance(i, dict)]
            base = ("builtin_intents.json" if path.name == "builtin_intents.json"
                    else "builtin_settings.json" if path.name == "builtin_settings.json"
                    else None)
            key = base + "_intent_ids" if base else "real_intent_ids"
            self.assertEqual(ids, self.snap[key], f"{path.name} 的意图顺序不得改变")

    def test_credentials_unchanged(self):
        real = self.docs[-1][2]
        for name, expected in self.snap["credential_hashes"].items():
            section, key = name.split(".", 1)
            holder = (real.get(section) or {}) if section != "top" else real
            self.assertEqual(_digest(holder.get(key)), expected,
                             f"凭据 {name} 不得变化")


class TestMenuFirstItem(unittest.TestCase):
    """RED gate: real menu keeps image.ocr first with the new label."""

    def test_pure_image_menu_first_item_is_renamed_ocr(self):
        snap = json.loads(SNAP.read_text(encoding="utf-8"))
        settings = load_defaults()
        asset = AssetRef("a" * 16, "image/png", "a" * 16, "memory://a")
        env = InputEnvelope.for_image(asset)
        menu = build_menu(suggest(env, preflight(env, settings), settings), settings)
        first = menu.recommended[0]
        self.assertEqual(first.intent.id, "image.ocr",
                         "第一位必须仍是 image.ocr，不是功能改动")
        self.assertEqual(first.intent.label, NEW)
        self.assertEqual(first.intent.prompt_override,
                         snap["real_ocr_entry"]["prompt_override"],
                         "prompt_override 不得随 label 改动")


if __name__ == "__main__":
    unittest.main()
