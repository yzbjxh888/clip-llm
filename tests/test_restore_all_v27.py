"""Ticket 42 / v27 Phase 2+3 gates: restore-all-factory button logic,
user-override preservation, and concepts/relations rendering.
"""
import copy
import json
import os
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BUILTIN = ROOT / "spec" / "builtin_settings.json"


def _factory():
    with BUILTIN.open(encoding="utf-8") as f:
        return json.load(f)


FACTORY = _factory()
FACTORY_IDS = list(FACTORY["routes"].keys())
NON_FACTORY = "票42用户自定义路由"


def _poisoned_data():
    """Factory routes with user-edited prompt/fields/sections, plus a
    non-factory route that must never be touched."""
    data = copy.deepcopy(FACTORY)
    for rid in FACTORY_IDS:
        pack = data["routes"][rid]
        if "prompt" in pack:
            pack["prompt"] = "USER_EDIT::" + rid
        if pack.get("fields"):
            pack["fields"] = ["USER_FIELD"]
        if pack.get("sections"):
            pack["sections"] = {"USER_SECTION": "USER_TEXT"}
    data.setdefault("route_prompts", {})
    for rid in FACTORY_IDS:
        data["route_prompts"][rid] = "USER_ROUTE_PROMPT::" + rid
    data["routes"][NON_FACTORY] = {
        "prompt": "USER_NON_FACTORY_PROMPT", "fields": ["nf"],
        "sections": {"nfs": "nfv"},
    }
    data["route_prompts"][NON_FACTORY] = "USER_NON_FACTORY_ROUTE_PROMPT"
    return data


class TestRestoreAllFactoryPrompts(unittest.TestCase):
    """Button action: restore ALL factory routes (not just polluted ones)
    to their builtin prompt/fields/sections, leave non-factory routes alone,
    stay idempotent, and never wipe user edits automatically on load."""

    def setUp(self):
        from clipllm02 import settings as settings_mod
        self.mod = settings_mod

    def test_function_exists(self):
        fn = getattr(self.mod, "restore_all_factory_prompts", None)
        self.assertIsNotNone(fn, "restore_all_factory_prompts must exist")

    def test_restores_every_factory_route_prompt_fields_sections(self):
        fn = self.mod.restore_all_factory_prompts
        data = _poisoned_data()
        self.assertTrue(fn(data), "must report change on polluted data")
        for rid, source in FACTORY["routes"].items():
            pack = data["routes"][rid]
            if "prompt" in source:
                self.assertEqual(pack["prompt"], source["prompt"], f"{rid} prompt")
                self.assertEqual(data["route_prompts"].get(rid), source["prompt"],
                                 f"{rid} route_prompt")
            if "fields" in source:
                self.assertEqual(pack.get("fields"), source["fields"], f"{rid} fields")
            if "sections" in source:
                self.assertEqual(pack.get("sections"), source["sections"],
                                 f"{rid} sections")

    def test_leaves_non_factory_route_untouched(self):
        fn = self.mod.restore_all_factory_prompts
        data = _poisoned_data()
        fn(data)
        nf = data["routes"][NON_FACTORY]
        self.assertEqual(nf["prompt"], "USER_NON_FACTORY_PROMPT")
        self.assertEqual(nf["fields"], ["nf"])
        self.assertEqual(nf["sections"], {"nfs": "nfv"})
        self.assertEqual(data["route_prompts"][NON_FACTORY],
                         "USER_NON_FACTORY_ROUTE_PROMPT")

    def test_idempotent(self):
        fn = self.mod.restore_all_factory_prompts
        data = _poisoned_data()
        self.assertTrue(fn(data))
        self.assertFalse(fn(data), "second call must report no change")

    def test_preserves_user_edits_until_explicit_restore(self):
        # load_config's automatic migration must NOT call restore-all: a
        # user-edited factory route stays edited across a plain reload.
        from clipllm02.studio import config as config_mod
        old_xdg = os.environ.get("XDG_CONFIG_HOME")
        with tempfile.TemporaryDirectory() as tmp:
            os.environ["XDG_CONFIG_HOME"] = tmp
            try:
                data = _poisoned_data()
                cfg = Path(tmp) / "clip-llm02" / "settings.json"
                cfg.parent.mkdir(parents=True, exist_ok=True)
                cfg.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
                settings = config_mod.load_config()
                # settings_from_data applies route_prompts over routes[rid].prompt
                # at runtime, so the EFFECTIVE prompt is the route_prompts value.
                # Either way a plain load must not restore the factory value.
                self.assertEqual(settings.routes["英语单词"]["prompt"],
                                 "USER_ROUTE_PROMPT::英语单词",
                                 "user edit must survive a plain load_config")
                self.assertEqual(settings.route_prompts["英语单词"],
                                 "USER_ROUTE_PROMPT::英语单词")
            finally:
                if old_xdg is None:
                    os.environ.pop("XDG_CONFIG_HOME", None)
                else:
                    os.environ["XDG_CONFIG_HOME"] = old_xdg


class TestConceptsRelationsRender(unittest.TestCase):
    """Non-empty concepts/relations object arrays render as a table with
    the Chinese headers 名称/解释/关系/描述."""

    def setUp(self):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

    def test_concepts_relations_render_as_table(self):
        from clipllm02.studio.json_render import render_json_result
        payload = {
            "title": "逻辑斯谛映射",
            "meaning": "一句简单的二次函数迭代规则",
            "concepts": [
                {"name": "逻辑斯谛映射", "explanation": "离散迭代函数模型"},
                {"name": "混沌", "explanation": "对初值敏感的长期行为"},
            ],
            "relations": [
                {"name": "逻辑斯谛映射", "relation": "属于",
                 "description": "非线性动力系统经典模型"},
            ],
        }
        html = render_json_result(json.dumps(payload, ensure_ascii=False))
        self.assertIn("<table", html)
        for header in ("名称", "解释", "关系", "描述"):
            self.assertIn(header, html, f"missing Chinese table header: {header}")


class TestComposeOverrideChain(unittest.TestCase):
    """compose_prompt priority intent.prompt_override > route_prompts[rid]
    > routes[rid].prompt is unchanged: a user edit wins before restore, and
    the factory value is used after restore clears the edit."""

    def setUp(self):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

    def _composed(self, data):
        from clipllm02.models import IntentOption
        from clipllm02.prompts import compose_prompt
        from clipllm02.settings import Settings
        settings = Settings(data)
        intent = IntentOption.from_dict({
            "id": "test.english", "label": "英语", "primary_route": "英语单词",
            "prompt_override": "", "includes": [], "token_budget": 8,
        })
        return compose_prompt(intent, settings).prompt

    def test_user_edit_wins_before_restore_factory_after(self):
        from clipllm02.settings import restore_all_factory_prompts
        # Build a minimal data dict with the 英语单词 route + a user edit.
        factory = FACTORY["routes"]["英语单词"]
        data = {
            "routes": {"英语单词": copy.deepcopy(factory)},
            "route_prompts": {"英语单词": "USER_COMPOSE_OVERRIDE_v27"},
            "json_escape_rules": "",
        }
        before = self._composed(data)
        self.assertIn("USER_COMPOSE_OVERRIDE_v27", before,
                      "user route_prompt must win before restore")
        restore_all_factory_prompts(data)
        after = self._composed(data)
        self.assertIn(factory["prompt"][:40], after,
                      "factory prompt must be used after restore")
        self.assertNotIn("USER_COMPOSE_OVERRIDE_v27", after)

    def test_intent_prompt_override_still_wins(self):
        from clipllm02.models import IntentOption
        from clipllm02.prompts import compose_prompt
        from clipllm02.settings import Settings
        factory = FACTORY["routes"]["英语单词"]
        data = {
            "routes": {"英语单词": copy.deepcopy(factory)},
            "route_prompts": {"英语单词": "USER_COMPOSE_OVERRIDE_v27"},
            "json_escape_rules": "",
        }
        intent = IntentOption.from_dict({
            "id": "test.english", "label": "英语", "primary_route": "英语单词",
            "prompt_override": "INTENT_OVERRIDE_v27", "includes": [],
            "token_budget": 8,
        })
        prompt = compose_prompt(intent, Settings(data)).prompt
        self.assertTrue(prompt.startswith("INTENT_OVERRIDE_v27"),
                        "intent.prompt_override must remain top priority")


if __name__ == "__main__":
    unittest.main()
