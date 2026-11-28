import unittest

from clipllm02 import (
    InputEnvelope, build_menu, load_defaults, load_settings, preflight,
    structure_signature, suggest, validate,
)


class TestDefaults(unittest.TestCase):
    def test_factory_config_is_valid(self):
        errors = validate(load_defaults())
        self.assertEqual([e.as_dict() for e in errors], [])

    def test_defaults_cover_all_five_dimensions(self):
        """v21: 领域维度已移除；其余维度齐备，且出厂配置不含领域键。"""
        s = load_defaults()
        self.assertEqual(s.trigger_policy, "menu")
        self.assertEqual(s.disabled_route_action, "hide_from_menu")
        # 领域分类器整套配置从出厂 spec 消失（默认数据里也显式断言）
        for key in ("domains", "detection", "feature_switches"):
            self.assertNotIn(key, s.data)
        self.assertTrue(all("domains" not in i for i in s.data["intents"]))
        self.assertTrue(s.intents)
        self.assertTrue(s.routes)
        self.assertTrue(s.providers)
        self.assertEqual(s.get("image_text_conflict"), "image_only")

    def test_deep_merge_keeps_sibling_keys(self):
        s = load_settings({"menu": {"recommended_limit": 3}})
        self.assertEqual(s.menu["recommended_limit"], 3)
        self.assertTrue(s.menu["free_input_enabled"])
        self.assertEqual(s.trigger_policy, "menu")


    def test_menu_mode_rejects_auto_image_recognize(self):
        errors = validate(load_settings({
            "trigger_policy": "menu",
            "image": {"auto_recognize_in_menu": True},
        }))
        self.assertTrue(any(e.tab == "image" for e in errors))

    def test_search_provider_url_validation(self):
        bad = [{"id": "google", "label": "G", "url_template": "ftp://x/{q}",
                "mode": "default_browser", "enabled": True, "order": 1,
                "contexts": ["*"]}]
        errors = validate(load_settings({"search_providers": bad}))
        self.assertTrue(any(e.tab == "search" for e in errors))

    def test_disabled_browser_not_required_on_this_machine(self):
        # 出厂的 chrome_newtab 默认关闭，不应因本机无 google-chrome 而报错
        errors = validate(load_defaults())
        self.assertFalse(any("chrome_newtab" in e.field for e in errors))

    def test_disabled_route_does_not_block_saving(self):
        settings = load_settings({"routes": {"英语短语": {"enabled": False}}})
        self.assertEqual([e.as_dict() for e in validate(settings)], [])
        env = InputEnvelope.for_text("break the ice")
        menu = build_menu(suggest(env, preflight(env, settings), settings), settings)
        enabled_routes = {o.intent.primary_route for o in menu.recommended + menu.others}
        self.assertNotIn("英语短语", enabled_routes)
        self.assertIn("en.phrase.legacy", {o.intent.id for o in menu.grayed})

    def test_closing_phrase_query_is_valid(self):
        """规格 04_SETTINGS_SPEC.md §3.2：禁 intent + 禁 route 必须能直接保存。"""
        data = load_defaults().as_dict()
        data["routes"]["英语短语"]["enabled"] = False
        for item in data["intents"]:
            if item.get("primary_route") == "英语短语":
                item["enabled"] = False
        settings = load_settings(data)
        self.assertEqual([e.as_dict() for e in validate(settings)], [])
        env = InputEnvelope.for_text("break the ice")
        menu = build_menu(suggest(env, preflight(env, settings), settings), settings)
        self.assertFalse(any(o.intent.primary_route == "英语短语"
                             for o in menu.recommended + menu.others))
        self.assertTrue(menu.recommended)     # 通用解释仍可用

    def test_unknown_feature_reported(self):
        settings = load_defaults()
        data = settings.as_dict()
        data["intents"][0]["applicable"] = {
            "feature": "not_a_feature", "op": "eq", "value": True}
        errors = validate(load_settings(data))
        self.assertTrue(any("未知特征" in e.message for e in errors))

    def test_unknown_domain_reported(self):
        """v21: 非法 primary_route 报出具名错误；旧 domains 键被静默丢弃。"""
        # 领域校验已移除，等价保证改为「无效主路由必须报字段级具名错误」
        settings = load_defaults()
        data = settings.as_dict()
        bad_id = data["intents"][0]["id"]
        data["intents"][0]["primary_route"] = "not_a_route"
        errors = validate(load_settings(data))
        self.assertTrue(any("主路由 not_a_route 不存在" in e.message
                            for e in errors))
        self.assertTrue(any(e.tab == "intents" and e.field == bad_id
                            for e in errors))

        # 第二个门：旧配置的 domains 键迁移时必须丢弃，且不得报错
        legacy = settings.as_dict()
        legacy["domains"] = [{"id": "not_a_domain", "label": "旧领域"}]
        legacy["intents"][0]["domains"] = ["not_a_domain"]
        loaded = load_settings(legacy)
        self.assertNotIn("domains", loaded.data)
        self.assertTrue(all("domains" not in i for i in loaded.data["intents"]))
        self.assertEqual([e.as_dict() for e in validate(loaded)], [])


class TestStructureSignature(unittest.TestCase):
    def test_signature_is_stable(self):
        self.assertEqual(structure_signature(load_defaults()),
                         structure_signature(load_defaults()))

    def test_policy_change_changes_signature(self):
        a = structure_signature(load_defaults())
        b = structure_signature(load_settings(
            {"policy": {"rules": {"url": {"enabled": False}}}}))
        self.assertNotEqual(a, b)

    def test_route_and_intent_changes_change_signature(self):
        a = structure_signature(load_defaults())
        b = structure_signature(load_settings(
            {"routes": {"英语单词": {"enabled": False}}}))
        c = structure_signature(load_settings(
            {"menu": {"show_disabled_items": "hidden"}}))
        self.assertNotEqual(a, b)
        self.assertNotEqual(a, c)


class TestProviders(unittest.TestCase):
    def test_context_filtering(self):
        s = load_defaults()
        ids = {p.id for p in s.enabled_search_providers(("*",))}
        self.assertEqual(len(ids), 7)
        for pid in ("baidu", "baidu_baike", "google", "google_wiki",
                    "alphaxiv", "arxiv", "scholar"):
            self.assertIn(pid, ids)

    def test_percent_s_placeholder(self):
        s = load_defaults()
        url = s.provider("baidu").build_url("NaCl & H2O")
        self.assertIn("wd=NaCl%20%26%20H2O", url)
        self.assertNotIn("%s", url)
        wiki = s.provider("google_wiki").build_url("NaCl")
        self.assertIn("site%3Aen.wikipedia.org%2Fwiki+NaCl", wiki)

    def test_url_encoding(self):
        s = load_defaults()
        url = s.provider("google").build_url("NaCl & H2O", max_chars=200)
        self.assertIn("NaCl%20%26%20H2O", url)

    def test_max_query_chars(self):
        s = load_defaults()
        url = s.provider("google").build_url("A" * 500, max_chars=10)
        self.assertIn("A" * 10, url)
        self.assertNotIn("A" * 11, url)


if __name__ == "__main__":
    unittest.main()
