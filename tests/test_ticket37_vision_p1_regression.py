"""票据 37 / v21 审计发现的反回归 gate。

审计发现 studio/app.py::_pinned_intent 把运行期 IntentOption 传给只接受 dict 的
is_vision_intent，AttributeError 被 _auto_submit 吞掉，导致「图片 → 指定文本模板」
一键续跑静默什么都不做。生产已修为两种形态共用同一判定；本文件把该契约钉死。
"""
import os

os.environ["QT_QPA_PLATFORM"] = "offscreen"  # noqa: E402

import unittest  # noqa: E402

from PySide6.QtWidgets import QApplication  # noqa: E402

from clipllm02 import load_defaults  # noqa: E402
from clipllm02.settings import is_vision_intent  # noqa: E402
from tests.test_studio_hardening import make_app, stop  # noqa: E402


def setUpModule():
    global _APP
    _APP = QApplication.instance() or QApplication([])


class TestVisionIntentAcceptsRuntimeOption(unittest.TestCase):
    def test_dict_and_intent_option_agree_for_every_intent(self):
        settings = load_defaults()
        for intent in settings.intents:
            as_dict = {"id": intent.id, "primary_route": intent.primary_route}
            self.assertEqual(
                is_vision_intent(intent, settings.routes),
                is_vision_intent(as_dict, settings.routes),
                intent.id)

    def test_image_way_is_vision_and_text_template_is_not(self):
        settings = load_defaults()
        by_id = {i.id: i for i in settings.intents}
        self.assertTrue(is_vision_intent(by_id["image.ocr"], settings.routes))
        self.assertFalse(is_vision_intent(by_id["math.legacy"], settings.routes))


class TestPinnedIntentOneClick(unittest.TestCase):
    def setUp(self):
        self.app = make_app()

    def tearDown(self):
        stop(self.app)

    def test_pinned_latex_template_resolves_to_math_legacy(self):
        self.assertEqual(self.app._pinned_intent("LaTeX 公式"), "math.legacy")

    def test_pinned_image_route_has_no_text_template(self):
        self.assertIsNone(self.app._pinned_intent("图片识别"))


if __name__ == "__main__":
    unittest.main()
