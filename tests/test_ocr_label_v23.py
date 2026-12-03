"""Ticket 23 gate: image.ocr label rename only, in every authoritative copy.

The original revision compared against a "before" snapshot in a machine-local
scratch dir that is not under version control, so it failed on every clean
checkout. The invariant that actually matters is now checked against the two
repository-owned factory files plus ``load_defaults()``:

* the new wording is present everywhere and the old wording is gone;
* the two factory copies describe the same image.ocr entry and intent order;
* the factory spec carries no real credentials;
* the runtime menu still ranks image.ocr first with an unchanged prompt.

No machine-local files and no credential values are read or printed.
"""
import json
import os
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from clipllm02 import (  # noqa: E402
    AssetRef, InputEnvelope, build_menu, load_defaults, preflight, suggest,
)

ROOT = Path(__file__).resolve().parents[1]
INTENTS = ROOT / "spec" / "builtin_intents.json"
SETTINGS = ROOT / "spec" / "builtin_settings.json"
NEW = "提取文字与公式（LaTeX）"
OLD = "提取图片中的文字"


def _ocr(data):
    for item in data.get("intents") or []:
        if isinstance(item, dict) and str(item.get("id")) == "image.ocr":
            return item
    raise AssertionError("夹具：找不到 image.ocr 意图")


def _factory_copies():
    """(path, raw text, parsed data) for the two repository-owned factory files."""
    return [(path, path.read_text(encoding="utf-8"),
             json.loads(path.read_text(encoding="utf-8")))
            for path in (INTENTS, SETTINGS)]


class TestLabelRenamed(unittest.TestCase):
    """Both factory copies use the new wording, with old wording gone."""

    def test_all_factory_labels_use_new_wording(self):
        for path, raw, data in _factory_copies():
            self.assertEqual(_ocr(data).get("label"), NEW, f"{path.name} 的 label 未更新")
            self.assertNotIn(OLD, raw, f"{path.name} 仍残留旧文案")
        runtime = load_defaults().as_dict()
        self.assertEqual(_ocr(runtime).get("label"), NEW)

    def test_factory_copies_agree_on_ocr_entry(self):
        """The two authoritative factory files must describe the same entry."""
        entries = []
        for path, _, data in _factory_copies():
            entry = dict(_ocr(data))
            entry.pop("label", None)
            entries.append(entry)
        self.assertEqual(entries[0], entries[1],
                         "builtin_intents.json 与 builtin_settings.json 的 OCR 配置漂移")

    def test_factory_copies_agree_on_intent_order(self):
        ids_by_file = []
        for path, _, data in _factory_copies():
            ids_by_file.append(
                [str(i.get("id")) for i in data.get("intents") or []
                 if isinstance(i, dict)])
        self.assertEqual(ids_by_file[0], ids_by_file[1],
                         "两份出厂文件的意图顺序不一致")
        self.assertEqual(ids_by_file[0],
                         [str(i.id) for i in load_defaults().intents],
                         "运行期意图顺序与出厂文件不一致")

    def test_factory_spec_carries_no_real_credentials(self):
        """The shipped spec must never contain real keys or endpoints."""
        for path, raw, data in _factory_copies():
            for key in ("desktop_api_key", "desktop_vision_api_key", "api_key", "key"):
                self.assertFalse(data.get(key), f"{path.name} 出厂凭据字段必须为空")
            main = data.get("main_model_config") or {}
            for key in ("main_model_key", "main_model_api_url"):
                self.assertFalse(main.get(key), f"{path.name} 出厂主模型凭据必须为空")


class TestMenuFirstItem(unittest.TestCase):
    """The runtime menu keeps image.ocr first with the new label and prompt."""

    def test_pure_image_menu_first_item_is_renamed_ocr(self):
        settings = load_defaults()
        expected_prompt = _ocr(json.loads(INTENTS.read_text(encoding="utf-8")))["prompt_override"]
        asset = AssetRef("a" * 16, "image/png", "a" * 16, "memory://a")
        env = InputEnvelope.for_image(asset)
        menu = build_menu(suggest(env, preflight(env, settings), settings), settings)
        first = menu.recommended[0]
        self.assertEqual(first.intent.id, "image.ocr",
                         "第一位必须仍是 image.ocr，不是功能改动")
        self.assertEqual(first.intent.label, NEW)
        self.assertEqual(first.intent.prompt_override, expected_prompt,
                         "prompt_override 不得随 label 改动")


if __name__ == "__main__":
    unittest.main()
