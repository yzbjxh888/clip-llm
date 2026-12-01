"""设置窗口视觉改造的回归测试：中文目录、顶部通栏、皮肤与旧逻辑兼容。"""
import os
import unittest
from unittest.mock import patch

os.environ["QT_QPA_PLATFORM"] = "offscreen"

from PySide6.QtCore import QEvent, Qt  # noqa: E402
from PySide6.QtWidgets import (  # noqa: E402
    QApplication, QDialog, QDialogButtonBox, QFormLayout, QFrame, QLabel,
    QPushButton, QScrollArea, QSplitter, QWidget,
)

from clipllm02 import load_defaults  # noqa: E402
from clipllm02.studio.settings_dialog import (  # noqa: E402
    SettingsDialog, settings_qss,
)
from clipllm02.studio.settings_skin import (  # noqa: E402
    SECTIONS, build_section_badges, build_settings_skin_qss,
)


def setUpModule():
    global _APP
    _APP = QApplication.instance() or QApplication([])


class TestSettingsSkin(unittest.TestCase):
    def setUp(self):
        self.dlg = SettingsDialog(load_defaults())

    def tearDown(self):
        self.dlg.close()

    def test_nav_is_chinese_and_matches_tabs(self):
        self.assertEqual(self.dlg.section_nav.count(), 9)
        self.assertEqual(self.dlg.tabs.count(), 9)
        self.assertTrue(self.dlg.tabs.tabBar().isHidden())
        labels = []
        for row in range(self.dlg.section_nav.count()):
            item = self.dlg.section_nav.item(row)
            widget = self.dlg.section_nav.itemWidget(item)
            self.assertIsNotNone(widget.icon)
            labels.append(widget.label.text())
        self.assertEqual(labels, [title for title, _ in SECTIONS])
        self.assertTrue(all(len(text) > 0 and not text.isascii() for text in labels))
        # 旧页签名保持原样，未被中文目录改写
        self.assertEqual(self.dlg.tabs.tabText(3), "查询方式")

    def test_nav_and_tabs_stay_in_sync(self):
        self.dlg.section_nav.setCurrentRow(5)
        self.assertEqual(self.dlg.tabs.currentIndex(), 5)
        self.dlg.tabs.setCurrentIndex(2)
        self.assertEqual(self.dlg.section_nav.currentRow(), 2)
        active = self.dlg.section_nav.itemWidget(self.dlg.section_nav.item(2))
        self.assertEqual(active.label.property("active"), "true")

    def test_badges_follow_live_draft(self):
        badges = build_section_badges(self.dlg.data)
        self.assertEqual(len(badges), 9)
        self.assertEqual(badges[3], str(len(self.dlg.data["intents"])))
        self.assertEqual(badges[5], str(len(self.dlg.data["search_providers"])))

    def test_empty_badges_are_hidden(self):
        for row in (0, 6, 7, 8):
            widget = self.dlg.section_nav.itemWidget(self.dlg.section_nav.item(row))
            self.assertTrue(widget.badge.isHidden(), row)
        self.assertNotIn("v5", build_section_badges(self.dlg.data))

    def test_section_header_cards_present(self):
        tabs = (self.dlg.look_tab, self.dlg.policy_tab, self.dlg.prompts_tab,
                self.dlg.intents_tab, self.dlg.other_tab, self.dlg.search_tab,
                self.dlg.model_tab, self.dlg.library_tab, self.dlg.behavior_tab)
        for index, tab in enumerate(tabs):
            title = tab.findChild(QLabel, "settingsSectionTitle")
            self.assertIsNotNone(title, index)
            self.assertEqual(title.text(), SECTIONS[index][0])

    def test_page_scrolls_vertically_without_draggable_splitters(self):
        self.assertEqual(self.dlg.findChildren(QSplitter), [])
        tabs = (self.dlg.look_tab, self.dlg.policy_tab, self.dlg.prompts_tab,
                self.dlg.intents_tab, self.dlg.other_tab, self.dlg.search_tab,
                self.dlg.model_tab, self.dlg.library_tab, self.dlg.behavior_tab)
        for tab in tabs:
            self.assertIsInstance(tab, QScrollArea)
            self.assertEqual(tab.verticalScrollBarPolicy(),
                             Qt.ScrollBarAsNeeded)
            self.assertEqual(tab.horizontalScrollBarPolicy(),
                             Qt.ScrollBarAlwaysOff)
            content = tab.findChild(QWidget, "settingsSectionCard")
            self.assertIsNotNone(content)
            self.assertGreater(content.minimumHeight(), 0)

    def test_window_fits_screen_and_can_shrink(self):
        screen = QApplication.primaryScreen()
        area = screen.availableGeometry() if screen is not None else None
        if area is not None:
            self.assertLessEqual(self.dlg.minimumHeight(), area.height() - 20)
            self.assertLessEqual(self.dlg.height(), area.height())
        for tab in (self.dlg.look_tab, self.dlg.policy_tab,
                    self.dlg.intents_tab, self.dlg.behavior_tab):
            self.assertLessEqual(tab.minimumSizeHint().height(), 120)
        self.assertLessEqual(self.dlg.section_nav.minimumSizeHint().height(), 120)
        self.assertEqual(self.dlg.section_nav.verticalScrollBarPolicy(),
                         Qt.ScrollBarAlwaysOff)

    def test_form_labels_are_left_aligned(self):
        form = self.dlg.look_tab.widget().findChildren(QFormLayout)[0]
        self.assertTrue(form.labelAlignment() & Qt.AlignLeft)

    def test_repeated_maximize_is_idempotent(self):
        self.dlg.show()
        QApplication.instance().processEvents()
        self.dlg.showMaximized()
        QApplication.instance().processEvents()
        first = (self.dlg.windowState(), self.dlg.prompt_tree.height(),
                 self.dlg.intent_prompt.height(), self.dlg.section_nav.height())
        self.dlg.showMaximized()
        QApplication.instance().processEvents()
        second = (self.dlg.windowState(), self.dlg.prompt_tree.height(),
                  self.dlg.intent_prompt.height(), self.dlg.section_nav.height())
        self.assertEqual(first, second)

    def test_wheel_does_not_change_selectors_but_scrolls_lists(self):
        event = QEvent(QEvent.Type.Wheel)
        self.assertTrue(
            self.dlg._wheel_blocker.eventFilter(self.dlg.font_spin, event))
        self.assertTrue(
            self.dlg._wheel_blocker.eventFilter(self.dlg.route_combo, event))
        self.assertFalse(
            self.dlg._wheel_blocker.eventFilter(self.dlg.prompt_tree, event))

    def test_header_search_jumps_to_matching_page(self):
        self.assertEqual(self.dlg.header.title.text(), "clip-llm02 设置")
        self.assertTrue(self.dlg.header.version.text().startswith("意图 v"))
        self.assertTrue(self.dlg.header.meta.isHidden())
        self.assertIn("密钥已打码", self.dlg.header.title.toolTip())
        self.dlg.header.search.setText("快捷键")
        self.assertEqual(self.dlg.tabs.currentIndex(), 8)
        self.assertFalse(self.dlg.header.clear_button.isHidden())
        self.dlg.header.search.clear()
        self.assertTrue(self.dlg.header.clear_button.isHidden())

    def test_footer_buttons_are_visible(self):
        footer = self.dlg.findChild(QFrame, "settingsFooter")
        self.assertIsNotNone(footer)
        self.assertFalse(footer.isHidden())
        self.dlg.resize(800, 600)
        QApplication.instance().processEvents()
        self.assertGreaterEqual(footer.height(), 50)
        self.assertLessEqual(footer.geometry().bottom(), self.dlg.height())
        box = self.dlg.findChild(QDialogButtonBox)
        expected = {
            QDialogButtonBox.Ok: "保存设置",
            QDialogButtonBox.Cancel: "取消设置",
            QDialogButtonBox.Apply: "保存设置（不关闭）",
        }
        for role, tip in expected.items():
            button = box.button(role)
            self.assertFalse(button.isHidden())
            self.assertEqual(button.text(), "")
            self.assertEqual(button.toolTip(), tip)
            self.assertLessEqual(button.width(), 40)
            self.assertTrue(button.isFlat())
            self.assertFalse(button.icon().isNull())
        reset = self.dlg.findChild(QPushButton, "settingsReset")
        self.assertIsNotNone(reset)
        self.assertEqual(reset.text(), "")
        self.assertEqual(reset.toolTip(), "恢复初始设置（提示词等回到初始状态，密钥保留）")
        self.assertTrue(reset.isFlat())
        self.assertFalse(reset.icon().isNull())

    def test_reset_restores_saved_values(self):
        self.dlg.font_spin.setValue(26)
        self.assertEqual(self.dlg.data["desktop_font_size"], 26)
        with patch("clipllm02.studio.settings_dialog.load_config",
                   return_value=load_defaults()):
            reset = self.dlg.findChild(QPushButton, "settingsReset")
            reset.click()
            confirm = self.dlg.findChild(QDialog, "cardConfirm")
            self.assertIsNotNone(confirm, "reset must ask for confirmation")
            confirm.findChild(QDialogButtonBox).button(
                QDialogButtonBox.Ok).click()
        self.assertEqual(self.dlg.font_spin.value(), 14)
        self.assertIn("已恢复", self.dlg.status_hint.text())

    def test_policy_cards_are_single_line(self):
        card = self.dlg.policy_card_widgets["empty"]
        self.assertTrue(card.detail.isHidden())
        self.assertGreaterEqual(card.minimumHeight(), 30)
        self.assertLessEqual(card.minimumHeight(), 40)
        self.assertIn("没有任何可解释", card.toolTip())

    def test_status_hint_hides_when_empty(self):
        self.dlg.status_hint.setText("配置校验失败")
        self.assertFalse(self.dlg.status_hint.isHidden())
        self.dlg.status_hint.setText("")
        self.assertTrue(self.dlg.status_hint.isHidden())

    def test_status_hint_tone_is_neutral_unless_error(self):
        self.dlg.status_hint.setText("已恢复到当前已保存的设置。")
        self.assertEqual(self.dlg.status_hint.property("tone"), "info")
        self.dlg.status_hint.setText("⚠ 配置校验失败")
        self.assertEqual(self.dlg.status_hint.property("tone"), "error")

    def test_secondary_hints_are_hidden(self):
        for page in (self.dlg.search_tab.widget(), self.dlg.model_tab.widget(),
                     self.dlg.behavior_tab.widget()):
            for label in page.findChildren(QLabel):
                if label.objectName() == "sectionHint":
                    self.assertTrue(label.isHidden())
        self.assertTrue(self.dlg.library_actual.isHidden())

    def test_skin_qss_reuses_main_window_palette(self):
        light = build_settings_skin_qss(False)
        dark = build_settings_skin_qss(True)
        # 与初判界面 theme_tokens 的浅 / 深主题一致
        self.assertIn("#fafafa", light)
        self.assertIn("#bc4520", light)
        self.assertIn("#181b22", dark)
        self.assertIn("#7aa7ff", dark)
        self.assertIn("border:none;", light.split("QLabel#settingsNavBadge")[1][:160])
        self.assertIn("QWidget#settingsSectionCard { background:transparent; border:none; }", light)
        self.assertIn(
            "QDialogButtonBox QPushButton { background:transparent; border:none;",
            light)
        for dead_rule in ("QLabel#badgeTrue", "QLabel#settingsSectionIndex"):
            self.assertNotIn(dead_rule, light)
        self.assertIn("QFrame#policyCard[selected=\"true\"]", light)
        self.assertIn("QFrame#policyCard:focus", light)
        self.assertIn("QFrame#policyCardLocked:hover", light)
        # 原有 settings_qss 的契约没有被皮肤替换掉
        self.assertIn("QFrame#policyCard:focus", settings_qss(False))
        self.assertIn("#fafafa", self.dlg.styleSheet())

    def test_existing_widgets_and_save_flow_survive(self):
        for name in ("font_spin", "dark_check", "decision_model_json_edit",
                     "prompt_tree", "route_combo", "provider_table",
                     "library_dir_edit", "hotkey_edits", "status_hint"):
            self.assertTrue(hasattr(self.dlg, name), name)
        ok = self.dlg.findChild(QDialogButtonBox).button(QDialogButtonBox.Ok)
        self.assertEqual(ok.objectName(), "settingsOk")
        self.dlg.font_spin.setValue(18)
        with patch("clipllm02.studio.settings_dialog.save_config") as save:
            ok.click()
        self.assertEqual(self.dlg.result(), QDialog.Accepted)
        self.assertEqual(save.call_args[0][0]["desktop_font_size"], 18)

    def test_model_labels_are_chinese(self):
        labels = [w.text() for w in self.dlg.model_tab.widget().findChildren(QLabel)]
        self.assertIn("主模型密钥", labels)
        self.assertIn("决策模型接口地址", labels)
        self.assertIn("上下文长度", labels)
        self.assertFalse(any("API Key" in text or "max_tokens" in text
                             for text in labels))


if __name__ == "__main__":
    unittest.main()
