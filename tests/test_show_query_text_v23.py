"""票据 39 / 变更 v23 验收门禁：查词后顶部查询框显示所查内容（仅文本）。

串扰守卫是重点：显示串被截断/折叠后不再等于完整原文，旧精确相等守卫会失效，
必须既显示内容又不让上一段文本进入视觉请求体。
"""
import json
import os

os.environ["QT_QPA_PLATFORM"] = "offscreen"

import unittest  # noqa: E402
from importlib import import_module  # noqa: E402
from pathlib import Path  # noqa: E402
from unittest.mock import patch  # noqa: E402

from PySide6.QtWidgets import QApplication  # noqa: E402

from clipllm02.studio.vision import intent_vision_prompt, recognize  # noqa: E402
from tests.test_studio_hardening import make_app, stop  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]

studio_app_mod = import_module("clipllm02.studio.app")
PNG = b"\x89PNG" + b"0" * 64
PRIOR = "上一次查询的唯一暗号ABCXYZ789"
LEAK = "唯一暗号ABCXYZ789"
LONG = "第一行\n第二行 " + "字" * 160


def setUpModule():
    global _APP
    _APP = QApplication.instance() or QApplication([])


class TestQueryBoxDisplay(unittest.TestCase):
    def setUp(self):
        self.app = make_app()

    def tearDown(self):
        stop(self.app)

    def _text_query(self, text):
        self.app.process_text(text, source="clipboard",
                              force_dedup_bypass=True)
        return self.app.window.query_edit.text()

    def _image_query(self):
        self.app.clip_monitor.take_image = lambda: None
        with patch.object(studio_app_mod, "read_clipboard_image",
                          lambda max_bytes=0: (PNG, "image/png")), \
                patch.object(studio_app_mod, "capture_screenshot",
                             lambda max_bytes=0: (PNG, "image/png")):
            self.app.on_vision()

    def test_text_query_shows_normalized_content_at_most_140(self):
        shown = self._text_query(LONG)
        self.assertTrue(shown, "查询框必须显示所查内容")
        self.assertNotIn("\n", shown)
        self.assertNotIn("\r", shown)
        self.assertLessEqual(len(shown), 140)
        self.assertEqual(shown, LONG.replace("\n", " ").strip()[:140])

    def test_full_text_is_still_remembered_for_residual_guard(self):
        self._text_query(LONG)
        self.assertEqual(self.app._last_query_text, LONG.strip())

    def test_image_input_suppresses_prior_query_text(self):
        self._text_query(PRIOR)
        self.assertEqual(self.app.window.query_edit.text(), PRIOR,
                         "前置条件：文本查询后查询框必须有内容")
        self._image_query()
        shown = self.app.window.query_edit.text()
        self.assertNotIn(PRIOR, shown)
        self.assertEqual(shown, "")
        tab = self.app.window.current_tab()
        self.assertIsNone(tab.env.text)
        self.assertEqual(tab.env.modality, "image")

    def test_residual_guard_fires_for_normalized_display_text(self):
        with patch.object(self.app, "_diag") as diag:
            shown = self._text_query(LONG)
            self._image_query()
        names = [c.args[0] for c in diag.call_args_list]
        self.assertIn("vision-drop-residual-text", names)
        event = [c for c in diag.call_args_list
                 if c.args[0] == "vision-drop-residual-text"][-1]
        self.assertEqual(event.kwargs["chars"], len(shown))

    def test_vision_request_body_has_no_prior_query_text(self):
        """真实序列「查完文本→立刻截图」后，视觉请求体不得带上一段文本。

        用超长+换行样本：显示串被截断/折叠后与完整原文不同，旧精确相等守卫
        必然漏判，只有归一化比对才能拦住。
        """
        prior = LEAK + "\n第二行 " + "字" * 160
        self._text_query(prior)
        shown = self.app.window.query_edit.text()
        self.assertTrue(shown)
        self.assertNotEqual(shown, prior, "必须真的触发截断/折叠")
        self.assertIn(LEAK, shown, "敏感片段必须在显示串里（否则反证无效）")
        self._image_query()
        tab = self.app.window.current_tab()
        extra = tab.env.text or ""
        prompt = intent_vision_prompt(self.app.settings, "图片识别",
                                      user_text=extra, mode="instruction")
        self.assertTrue(prompt)
        self.settings_for_vision()
        bodies = []

        class Resp:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def read(self):
                return json.dumps({"choices": [
                    {"message": {"content": "ok"}}]}).encode("utf-8")

        def fake_urlopen(request, timeout=0):
            bodies.append(json.loads(request.data.decode("utf-8")))
            return Resp()

        with patch("clipllm02.studio.vision.urllib.request.urlopen",
                   fake_urlopen):
            recognize(PNG, "image/png", prompt, self.app.settings)
        self.assertEqual(len(bodies), 1, "必须真的发出了视觉请求")
        sent = bodies[0]["messages"][0]["content"][0]["text"]
        self.assertTrue(sent)
        self.assertNotIn(LEAK, sent)
        self.assertNotIn(LEAK, json.dumps(bodies[0], ensure_ascii=False))

    def settings_for_vision(self):
        # vision_profile 以 main_model_config 优先、desktop_* 兜底；make_app 把它们清空了。
        self.app.settings.data["desktop_api_url"] = "http://x/v1"
        self.app.settings.data["desktop_api_key"] = "k"
        self.app.settings.data["desktop_model"] = "m"

    def test_display_text_does_not_emit_new_query(self):
        self._text_query(PRIOR)
        captured = []
        self.app.window.query_submitted.connect(captured.append)
        with patch.object(self.app, "process_text") as proc:
            self.app.window.query_edit.setText(
                self.app.window.query_edit.text())
            proc.assert_not_called()
        self.assertEqual(captured, [])
        # 正向对照：真正的 Enter 仍能发起查询（不破坏键盘流程）
        self.app.window.query_edit.returnPressed.emit()
        self.assertEqual(captured, [self.app.window.query_edit.text()])

    def test_fresh_user_requirement_is_still_attached(self):
        """守卫不得误伤用户新写的要求（票34/35 双模态契约）。"""
        self._text_query(PRIOR)
        fresh = "这张图有几个符号"
        self.app.window.query_edit.setText(fresh)
        self._image_query()
        tab = self.app.window.current_tab()
        self.assertEqual(tab.env.text, fresh)
        self.assertNotEqual(tab.env.text, PRIOR)


class TestDocsSynced(unittest.TestCase):
    def test_docs_describe_text_display_and_image_clear(self):
        d11 = (ROOT / "docs" / "11_IMAGE_PIPELINE.md").read_text("utf-8")
        d7 = (ROOT / "docs" / "07_DECISIONS.md").read_text("utf-8")
        self.assertIn("文本查询后查询框显示所查文本", d11)
        self.assertNotIn("process_text 也清空查询框", d11)
        self.assertIn("图片输入仍清空查询框", d11)
        self.assertNotIn("现在两处入口都清空查询框", d7)
        self.assertIn("按残留丢弃（只认用户新写的要求）", d7)


if __name__ == "__main__":
    unittest.main()
