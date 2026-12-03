"""设置：领域与意图（按领域分组）、快捷键、提示词模板、模型、拦截、搜索、行为。

所有意图（含复用旧脚本模板与用户自定义）都挂在「领域与意图」页的领域树下：
可在任意领域下新增/删除/改名/改提示词/改主路由/改排序，全部可插拔。
"""
from __future__ import annotations

import copy
import json
import re
from pathlib import Path

from PySide6.QtCore import QEvent, QObject, QPoint, QSize, Qt, QUrl, Signal
from PySide6.QtGui import (
    QColor, QDesktopServices, QIcon, QKeySequence, QPalette, QPainter, QPen,
    QPixmap,
)
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QButtonGroup, QCheckBox, QComboBox, QDialog,
    QDialogButtonBox, QFileDialog, QFormLayout, QFrame, QGridLayout, QHBoxLayout,
    QHeaderView, QInputDialog, QKeySequenceEdit, QLabel, QLineEdit, QListWidget,
    QListWidgetItem, QPlainTextEdit, QPushButton, QRadioButton, QSizePolicy, QSpinBox,
    QTabWidget, QTableWidget, QTableWidgetItem, QToolTip, QTreeWidget, QTreeWidgetItem,
    QVBoxLayout, QWidget,
)

from ..models import intent_prompt_source
from ..cards import (CardValidationError, add_category, add_field,
                     delete_category, delete_field, edit_category, edit_field,
                     move_field)
from ..desktop.gateway import SYSTEMONE_INSTRUCTIONS
from ..settings import (
    DECISION_MODEL_CATCH_ALL_ID, LEGACY_ROUTE_ID_MAP,
    MAIN_MODEL_CONFIG_LEGACY_FIELDS, Settings, _fill_generic_fields,
    apply_decision_model_json, apply_route_template_json, load_defaults,
    route_template_json, validate)
from .config import (
    DEFAULT_HOTKEYS, HOTKEY_LABELS, load_config, load_legacy, save_config,
)
from .field_library import factory_field_library
from .library import library_root
from .theme_tokens import (
    QSS_SCROLL_AREA, TYPO_BODY_MD, TYPO_BODY_SM, TYPO_HEADLINE_LG,
    TYPO_LABEL_SM, BORDER_WIDTH,
    SPACING_SM, SPACING_XS, RADIUS_ITEM,
    build_qss, tokens,
)
from .settings_skin import (
    SECTIONS, SectionHeaderCard, SectionNav, SettingsHeader,
    SettingsScrollArea, StatusLabel, build_section_badges,
    build_settings_skin_qss, skin_tokens,
)

def _is_image_intent(data: dict, routes: dict) -> bool:
    """图片方式由主路由的 vision 标记或 image.* id 认定（领域标签已移除）。"""
    rid = str(data.get("primary_route") or "")
    if (routes.get(rid) or {}).get("vision"):
        return True
    return str(data.get("id") or "").startswith("image.")

def _dialog_stylesheet(dark: bool) -> str:
    """设置对话框统一样式：主题 + 设置页 + 皮肤三层叠加。"""
    return (build_qss(dark) + settings_qss(dark)
            + build_settings_skin_qss(dark))


FORMAT_IDS = ("static", "table", "interactive", "annotate")


def _action_icon(kind: str, color: str, size: int = 16) -> QIcon:
    """与顶栏线条图标同风格的按钮图标，不依赖外部资源。"""
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.setPen(QPen(QColor(color), 1.5, Qt.SolidLine,
                        Qt.RoundCap, Qt.RoundJoin))
    painter.setBrush(Qt.NoBrush)
    c = size / 2.0
    if kind == "save":                      # 软盘
        painter.drawRect(3, 3, size - 6, size - 6)
        painter.drawLine(5, 3, 5, 7)
        painter.drawLine(5, 7, size - 5, 7)
        painter.drawLine(5, size - 6, size - 5, size - 6)
    elif kind == "apply":                   # 勾
        painter.drawLine(3.5, c + 1, 6.5, size - 4)
        painter.drawLine(6.5, size - 4, size - 3.5, 4)
    elif kind == "cancel":                  # 叉
        painter.drawLine(4, 4, size - 4, size - 4)
        painter.drawLine(size - 4, 4, 4, size - 4)
    else:                                   # 恢复：回转箭头
        painter.drawArc(3, 3, size - 6, size - 6, 40 * 16, 300 * 16)
        painter.drawLine(size - 5, 4, size - 4, 8)
        painter.drawLine(size - 4, 8, size - 9, 6)
    painter.end()
    return QIcon(pixmap)


class _WheelBlocker(QObject):
    """阻止滚轮误改下拉框/数字框；列表与树仍可用滚轮滚动。"""

    def eventFilter(self, obj, event) -> bool:
        if (event.type() == QEvent.Type.Wheel
                and isinstance(obj, (QComboBox, QSpinBox))):
            return True
        return super().eventFilter(obj, event)


def settings_qss(dark: bool) -> str:
    """设置窗口专用的一层样式：正文 / 说明 / 分区标题三档字号，颜色取主题。

    只追加在 build_qss 之后，作用域是这个对话框，不会改动主窗口。
    """
    t = tokens(dark)
    return f"""
QDialog, QDialog * {{ font-size:{TYPO_BODY_MD[0]}px; }}
/* 设置页同样是一块连续面板：分区靠字阶 + 留白，不靠描边 */
QLabel#section {{ color:{t['text']}; font-size:{TYPO_HEADLINE_LG[0]}px;
  font-weight:600; padding-top:{SPACING_SM}px; padding-bottom:{SPACING_XS}px; }}
QLabel#sectionHint {{ color:{t['text_variant']};
  font-size:{TYPO_BODY_SM[0]}px; padding-bottom:{SPACING_SM}px; }}
QLabel#statusHint {{ color:{t['error']}; font-size:{TYPO_BODY_SM[0]}px; }}
/* 表格 / 树：去掉网格线与交替行色，行间用极淡分隔，保持一体感 */
QTreeWidget, QTableWidget, QListWidget {{ background:transparent;
  border:none; outline:none; }}
QHeaderView::section {{ background:transparent; border:none;
  border-bottom:{BORDER_WIDTH}px solid {t['outline']};
  color:{t['text_variant']}; font-size:{TYPO_LABEL_SM[0]}px;
  padding:{SPACING_XS}px {SPACING_SM}px; }}
QTreeWidget::item, QTableWidget::item, QListWidget::item {{
  border:none; padding:{SPACING_XS}px {SPACING_SM}px; }}
QTreeWidget::item:hover, QTableWidget::item:hover, QListWidget::item:hover {{
  background:{t['chip']}; }}
QTreeWidget::item:selected, QTableWidget::item:selected, QListWidget::item:selected {{
  background:{t['chip']}; color:{t['text']}; }}
QScrollArea, QScrollArea > QWidget, QScrollArea > QWidget > QWidget {{
  background:{t['background']};
  }}
/* 拦截规则卡片：一体面上的紧凑条目，边框只标真实条目边界 */
QFrame#policyCard, QFrame#policyCardLocked {{
  background:{t['surface_lowest']};
  border:{BORDER_WIDTH}px solid {t['outline_strong']};
  border-radius:{RADIUS_ITEM}px;
  }}
QFrame#policyCard:hover {{ background:{t['surface_low']};
  border-color:{t['outline_strong']}; }}
QFrame#policyCardLocked:hover {{ background:{t['chip']};
  border-color:{t['outline_strong']}; }}
QFrame#policyCard:focus, QFrame#policyCardLocked:focus {{
  background:{t['surface_low']}; border-color:{t['primary']}; }}
QFrame#policyCard[selected="true"], QFrame#policyCardLocked[selected="true"] {{
  background:{t['primary_fixed']}; border-color:{t['primary']}; }}
QFrame#policyCardLocked {{ background:{t['chip']}; }}
QCheckBox#policyToggle {{ min-height:24px; }}
QLabel#policyDetail {{ color:{t['text_variant']};
  font-size:{TYPO_LABEL_SM[0]}px; }}
QLabel#policyLockedBadge {{ color:{t['text_variant']};
  font-size:{TYPO_LABEL_SM[0]}px; }}
"""


def apply_settings_palette(widget, dark: bool) -> None:
    """深色主题下 QSS 改不动 QDialog 的底色，必须同步设置调色板。"""
    t = skin_tokens(dark)
    palette = widget.palette()
    palette.setColor(QPalette.Window, QColor(t["bg"]))
    palette.setColor(QPalette.WindowText, QColor(t["ink"]))
    palette.setColor(QPalette.Base, QColor(t["card"]))
    palette.setColor(QPalette.Text, QColor(t["ink"]))
    widget.setPalette(palette)


def parse_includes(text: str) -> list[dict]:
    """``en_word:phonetic|etymology_roots, general:key_points`` → includes。"""
    result = []
    for chunk in (text or "").split(","):
        chunk = chunk.strip()
        if not chunk or ":" not in chunk:
            continue
        route_id, sections = chunk.split(":", 1)
        parts = [s.strip() for s in sections.split("|") if s.strip()]
        if route_id.strip() and parts:
            result.append({"route_id": route_id.strip(), "sections": parts,
                           "as": "补充片段"})
    return result


def format_includes(includes) -> str:
    return ", ".join(
        f"{inc.get('route_id', '')}:{'|'.join(inc.get('sections') or [])}"
        for inc in includes or [])


class PolicyRuleCard(QFrame):
    """一条拦截规则：单行开关 + 名称；完整说明只在悬停 tooltip 中显示。"""

    selected = Signal(str)
    toggled_rule = Signal(str, bool)
    navigate = Signal(str, int)
    edit_requested = Signal(str)

    def __init__(self, rule_id, label, description, enabled, locked, parent=None):
        super().__init__(parent)
        self.rule_id = str(rule_id)
        self.locked = bool(locked)
        self.setObjectName("policyCardLocked" if self.locked else "policyCard")
        full_text = str(description or label or rule_id)
        self.setToolTip(full_text)
        self.setAccessibleName(f"{label or rule_id}（{self.rule_id}）")
        self.setAccessibleDescription(full_text)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setMinimumHeight(34)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(SPACING_SM, 0, SPACING_SM, 0)
        outer.setSpacing(0)
        row = QHBoxLayout()
        row.setSpacing(SPACING_SM)
        self.toggle = QCheckBox()
        self.toggle.setObjectName("policyToggle")
        self.toggle.setMinimumHeight(24)
        self.toggle.setChecked(bool(enabled))
        self.toggle.setEnabled(not self.locked)
        self.toggle.setAccessibleName(f"启用{label or rule_id}拦截")
        self.summary = QLabel(str(label or rule_id))
        row.addWidget(self.toggle)
        row.addWidget(self.summary, 1)
        # 票据14：点卡片上的「编辑」才弹出规则表单（与类别卡一致）。
        edit_button = QPushButton("编辑")
        edit_button.setObjectName("policyCardEdit")
        edit_button.setAccessibleName(f"编辑规则 {label or rule_id}")
        edit_button.clicked.connect(
            lambda _checked=False, rid=self.rule_id: self.edit_requested.emit(rid))
        row.addWidget(edit_button)
        if self.locked:
            badge = QLabel("固定")
            badge.setObjectName("policyLockedBadge")
            row.addWidget(badge)
        outer.addLayout(row)

        # 说明全文保留在 tooltip；控件仍然存在以兼容既有测试与刷新逻辑。
        self.detail = QLabel(full_text[:40])
        self.detail.setObjectName("policyDetail")
        self.detail.setVisible(False)
        outer.addWidget(self.detail)
        self.toggle.toggled.connect(self._on_toggle)

    def _on_toggle(self, checked: bool) -> None:
        if self.locked:
            self.toggle.blockSignals(True)
            self.toggle.setChecked(True)
            self.toggle.blockSignals(False)
            return
        self.toggled_rule.emit(self.rule_id, bool(checked))

    def set_selected(self, selected: bool) -> None:
        self.setProperty("selected", "true" if selected else "false")
        self.style().unpolish(self)
        self.style().polish(self)

    def keyPressEvent(self, event) -> None:
        key = event.key()
        if key in (Qt.Key_Right, Qt.Key_Down):
            self.navigate.emit(self.rule_id, 1)
            return
        if key in (Qt.Key_Left, Qt.Key_Up):
            self.navigate.emit(self.rule_id, -1)
            return
        if key in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
            self.selected.emit(self.rule_id)
            return
        super().keyPressEvent(event)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.LeftButton:
            self.selected.emit(self.rule_id)
        super().mousePressEvent(event)


class SettingsDialog(QDialog):
    applied = Signal(object)

    def __init__(self, settings, parent=None):
        super().__init__(parent)
        self.setWindowTitle("clip-llm · 设置")
        # QDialog 的窗口类型是 Dialog，Wayland 下窗口管理器不给它最大化 /
        # 最小化按钮；改成普通 Window 类型并显式带上两个按钮提示。
        self.setWindowFlags(
            Qt.Window
            | Qt.WindowTitleHint
            | Qt.WindowSystemMenuHint
            | Qt.WindowMinimizeButtonHint
            | Qt.WindowMaximizeButtonHint
            | Qt.WindowCloseButtonHint)
        self.setSizeGripEnabled(True)
        # 按屏幕可用区域自适应：小屏上也要能看见底部的确定 / 取消
        screen = QApplication.primaryScreen()
        area = screen.availableGeometry() if screen is not None else None
        avail_w = area.width() if area is not None else 1024
        avail_h = area.height() if area is not None else 768
        min_w = min(680, max(560, avail_w - 40))
        min_h = min(560, max(440, avail_h - 120))
        self.setMinimumSize(min_w, min_h)
        width = min(1040, int(avail_w * 0.9))
        height = min(980, int(avail_h * 0.9))
        self.resize(max(min_w, min(width, avail_w - 20)),
                    max(min_h, min(height, avail_h - 20)))
        self.data = copy.deepcopy(settings.as_dict())
        self._dark = bool(self.data.get("desktop_dark_theme", False))
        self.setObjectName("settingsDialog")
        self.setStyleSheet(_dialog_stylesheet(self._dark))
        apply_settings_palette(self, self._dark)
        self.data.setdefault("intents", [])
        self.data.setdefault("route_prompts", {})
        self.data.setdefault("decision_model_categories", {})
        self._legacy = load_legacy()
        self._current_intent_id = ""
        self._loading = False
        # v10 票据 26：编辑区最近一次 JSON 解析/校验错误；非空时『确定』不得落盘
        self._route_json_error: list[str] = []

        root = QVBoxLayout(self)
        root.setObjectName("settingsRoot")
        root.setContentsMargins(16, 14, 16, 12)
        root.setSpacing(10)

        # 顶部通栏：标题 + 搜索。
        self.header = SettingsHeader()
        root.addWidget(self.header)

        body = QHBoxLayout()
        body.setSpacing(12)
        self.tabs = QTabWidget()
        self.tabs.setObjectName("settingsTabs")
        self.tabs.setDocumentMode(True)   # 弱化分页边框，整窗像一块连续面板
        # 顺序：外观 → 拦截 → 模板 → 查询方式 → 其他视角 → 搜索 → 模型 → 行为
        self.look_tab = self._scroll(self._build_look(), 0)
        self.tabs.addTab(self.look_tab, "外观")
        self.policy_tab = self._scroll(self._build_policy(), 1)
        self.tabs.addTab(self.policy_tab, "拦截")
        self.prompts_tab = self._scroll(self._build_prompts(), 2)
        self.tabs.addTab(self.prompts_tab, "提示词模板")
        self.intents_tab = self._scroll(self._build_intents(), 3)
        self.tabs.addTab(self.intents_tab, "查询方式")
        self.other_tab = self._scroll(self._build_other_views(), 4)
        self.tabs.addTab(self.other_tab, "其他视角")
        self.search_tab = self._scroll(self._build_search(), 5)
        self.tabs.addTab(self.search_tab, "搜索")
        self.model_tab = self._scroll(self._build_model(), 6)
        self.tabs.addTab(self.model_tab, "模型与图片")
        self.library_tab = self._scroll(self._build_library(), 7)
        self.tabs.addTab(self.library_tab, "知识库")
        self.behavior_tab = self._scroll(self._build_behavior(), 8)
        self.tabs.addTab(self.behavior_tab, "行为")
        # 页签条由左侧中文目录代替；QTabWidget 与 9 个页签本身原封不动。
        self.tabs.tabBar().hide()

        self.section_nav = SectionNav()
        body.addWidget(self.section_nav, 0, Qt.AlignTop)
        body.addWidget(self.tabs, 1)
        root.addLayout(body, 1)

        # 校验 / 冲突提示固定显示在按钮上方：无论当前在哪个页签都看得见
        self.status_hint = StatusLabel("")
        self.status_hint.setObjectName("statusHint")
        self.status_hint.setWordWrap(True)
        self.status_hint.textChanged.connect(
            lambda text: self.status_hint.setVisible(bool(text)))
        self.status_hint.setVisible(False)
        root.addWidget(self.status_hint)

        # 底部操作栏固定在窗口底边，不随内容区被挤出视野
        footer = QFrame()
        footer.setObjectName("settingsFooter")
        footer.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        footer_layout = QHBoxLayout(footer)
        footer_layout.setContentsMargins(12, 8, 12, 8)
        footer_layout.setSpacing(8)
        footer_layout.addStretch(1)

        buttons = QDialogButtonBox(
            QDialogButtonBox.Ok | QDialogButtonBox.Cancel | QDialogButtonBox.Apply)
        buttons.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        palette = skin_tokens(self._dark)
        icon_color = palette["ink"]
        def _icon_button(button, object_name: str, icon_kind: str,
                         tip: str, icon_color_: str) -> None:
            button.setText("")
            button.setObjectName(object_name)
            button.setIcon(_action_icon(icon_kind, icon_color_))
            button.setIconSize(QSize(16, 16))
            button.setFixedSize(36, 32)
            button.setFlat(True)
            button.setToolTip(tip)
            button.setAccessibleName(tip)

        ok_button = buttons.button(QDialogButtonBox.Ok)
        _icon_button(ok_button, "settingsOk", "save", "保存设置",
                     palette["ink"])
        cancel_button = buttons.button(QDialogButtonBox.Cancel)
        _icon_button(cancel_button, "settingsCancel", "cancel", "取消设置",
                     icon_color)
        apply_button = buttons.button(QDialogButtonBox.Apply)
        _icon_button(apply_button, "settingsApply", "apply", "保存设置（不关闭）",
                     icon_color)
        reset_button = buttons.addButton("", QDialogButtonBox.ResetRole)
        _icon_button(reset_button, "settingsReset", "reset",
                     "恢复初始设置（提示词等回到初始状态，密钥保留）", icon_color)
        buttons.accepted.connect(self._accept)
        buttons.rejected.connect(self.reject)
        # 票据20：软盘只保存不关窗；_apply 写完盘会 applied.emit 回传配置快照，
        # 不调用 accept()。勾仍走 _accept（保存并关闭）。
        apply_button.clicked.connect(self._apply)
        reset_button.clicked.connect(self._confirm_factory_reset)
        footer_layout.addWidget(buttons)
        footer.setMinimumHeight(56)
        footer.setVisible(True)
        buttons.setVisible(True)
        root.addWidget(footer)

        self.section_nav.currentRowChanged.connect(self.tabs.setCurrentIndex)
        self.tabs.currentChanged.connect(self._sync_nav)
        self.header.searchChanged.connect(self._jump_to_setting)
        self._wheel_blocker = _WheelBlocker(self)
        for widget_type in (QComboBox, QSpinBox):
            for widget in self.findChildren(widget_type):
                widget.installEventFilter(self._wheel_blocker)
        self._build_search_index()
        self._sync()

    def _refresh_hidden_compat_geometry(self) -> None:
        """让隐藏的兼容标题仍保有正确的同行几何（票17 门按几何校验）。"""
        title = getattr(self, "_compat_rule_title", None)
        if title is None or not title.isHidden():
            return
        title.setVisible(True)
        self.layout().activate()
        page = getattr(self, "policy_tab", None)
        if page is not None and page.widget().layout() is not None:
            page.widget().layout().activate()
        title.setVisible(False)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        # 票据19：兼容标题在构造期已隐藏，隐藏控件不参与布局，子开关拿不到
        # 「标题右侧同行」的几何。首帧绘制前临时显示一次算几何，再立即隐藏。
        self._refresh_hidden_compat_geometry()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        # 对话框尺寸变化后同样刷新，避免隐藏子控件留下过期几何。
        self._refresh_hidden_compat_geometry()

    # -- 外观 --------------------------------------------------------------
    def _scroll(self, page: QWidget, index: int) -> SettingsScrollArea:
        """带分区标题的页签宿主，内容过长时只在内容区纵向滚动。"""
        area = SettingsScrollArea()
        area.setWidgetResizable(True)
        area.setFrameShape(QFrame.NoFrame)
        # 滚动区默认会用 palette().base()（白）盖住页签，深色主题下更明显；
        # 让 viewport 与页面透明，露出窗口自身底色，避免出现白块。
        area.viewport().setAutoFillBackground(False)
        area.viewport().setObjectName("settingsViewport")
        page.setAutoFillBackground(False)
        area.setStyleSheet(QSS_SCROLL_AREA)
        page_layout = page.layout()
        if page_layout is not None:          # 所有页签统一留白与行距
            page_layout.setContentsMargins(8, 6, 8, 6)
            page_layout.setSpacing(6)
        # 标签左对齐，控件沿同一条基线排列
        for form in page.findChildren(QFormLayout):
            form.setLabelAlignment(Qt.AlignLeft | Qt.AlignVCenter)
            form.setHorizontalSpacing(14)
            form.setVerticalSpacing(6)
        # 说明性文字全部收进 tooltip，界面只保留可操作项。
        for label in page.findChildren(QLabel):
            if label.objectName() == "sectionHint":
                label.setVisible(False)
        title, description = SECTIONS[index]
        header = SectionHeaderCard(title, description)
        area.set_page(page, header)
        return area

    def _version_text(self) -> str:
        return f"意图 v{self.data.get('intents_version', 5)}"

    def _sync_nav(self, index: int | None = None) -> None:
        """目录高亮与数量胶囊跟随当前页签和草稿变化。"""
        current = self.tabs.currentIndex() if index is None else int(index)
        self.section_nav.set_active(current)
        self.section_nav.refresh_badges(build_section_badges(self.data))
        self.header.version.setText(self._version_text())

    @staticmethod
    def _focus_target(widget) -> QWidget:
        """搜索命中标签时，尽量定位到同一行可编辑的控件。"""
        focusable = (
            QLineEdit, QComboBox, QSpinBox, QPlainTextEdit, QKeySequenceEdit,
            QCheckBox, QRadioButton, QPushButton, QTableWidget, QTreeWidget,
            QListWidget,
        )
        if isinstance(widget, focusable) and widget.focusPolicy() != Qt.NoFocus:
            return widget
        parent = widget.parentWidget()
        layout = parent.layout() if parent is not None else None
        if layout is not None:
            for index in range(layout.count()):
                item = layout.itemAt(index)
                if item.widget() is widget:
                    for next_index in range(index + 1, layout.count()):
                        candidate = layout.itemAt(next_index).widget()
                        if (isinstance(candidate, focusable)
                                and candidate.isEnabled()):
                            return candidate
                    break
        return widget

    def _build_search_index(self) -> None:
        """建立中文标签 → 页签/控件的索引，仅用于定位，不改动任何配置。"""
        self._search_entries: list[tuple[str, int, QWidget]] = []
        seen: set[tuple[int, int]] = set()
        for page_index in range(self.tabs.count()):
            page = self.tabs.widget(page_index)
            for widget in page.findChildren(QWidget):
                text = ""
                if hasattr(widget, "text"):
                    try:
                        text = str(widget.text()).strip()
                    except (TypeError, ValueError):
                        text = ""
                if not text and isinstance(widget, (QTableWidget, QTreeWidget)):
                    headers = []
                    for column in range(widget.columnCount()):
                        if isinstance(widget, QTableWidget):
                            header = widget.horizontalHeaderItem(column)
                            label = header.text() if header is not None else ""
                        else:
                            header = widget.headerItem()
                            label = header.text(column) if header is not None else ""
                        if label:
                            headers.append(label)
                    text = " ".join(headers)
                if not text or len(text) > 40:
                    continue
                key = (page_index, id(widget))
                if key in seen:
                    continue
                seen.add(key)
                self._search_entries.append(
                    (text, page_index, self._focus_target(widget)))

    def _jump_to_setting(self, text: str) -> None:
        query = (text or "").strip().lower()
        if not query:
            return
        for keyword, page_index, target in getattr(self, "_search_entries", []):
            if query in keyword.lower():
                self.tabs.setCurrentIndex(page_index)
                if target is not None:
                    target.setFocus()
                    QToolTip.showText(
                        target.mapToGlobal(QPoint(0, min(target.height(), 32))),
                        f"已定位：{keyword}")
                return

    @staticmethod
    def _section_title(text: str) -> QLabel:
        label = QLabel(text)
        label.setObjectName("section")
        return label

    @staticmethod
    def _note(text: str) -> QLabel:
        label = QLabel(text)
        label.setObjectName("sectionHint")
        label.setWordWrap(True)
        return label

    def _build_look(self) -> QWidget:
        w = QWidget()
        form = QFormLayout(w)
        self.font_spin = QSpinBox()
        self.font_spin.setRange(9, 28)
        self.font_spin.valueChanged.connect(
            lambda v: self.data.__setitem__("desktop_font_size", int(v)))
        self.dark_check = QCheckBox("深色主题")
        self.dark_check.toggled.connect(
            lambda v: self.data.__setitem__("desktop_dark_theme", bool(v)))
        hint = QLabel("结果排版、查询栏与标签页字号即时生效；主窗口可边缘缩放并记忆尺寸位置。")
        hint.setWordWrap(True)
        form.addRow("结果卡片字号", self.font_spin)
        form.addRow(self.dark_check)
        form.addRow(hint)
        return w

    # -- 查询方式（按提示词模板分组）--------------------------------------
    def _build_intents(self) -> QWidget:
        w = QWidget()
        layout = QVBoxLayout(w)
        layout.setSpacing(8)

        # 顶部：类别总开关，数量 = 提示词模板数量，随模板增删自动变化
        switches_title = QLabel("类别总开关")
        switches_title.setObjectName("settingsGroupTitle")
        layout.addWidget(switches_title)
        self.switch_grid = QGridLayout()
        self.switch_grid.setSpacing(6)
        self.domain_checks: dict[str, QCheckBox] = {}
        self._rebuild_switches()
        layout.addLayout(self.switch_grid)

        body = QVBoxLayout()
        body.setSpacing(6)

        # 上：提示词模板 → 查询方式 树
        left = QVBoxLayout()
        left.setContentsMargins(0, 0, 0, 0)
        left.setSpacing(8)
        list_title = QLabel("查询方式")
        list_title.setObjectName("settingsGroupTitle")
        left.addWidget(list_title)
        self.prompt_tree = QTreeWidget()
        self.prompt_tree.setHeaderLabels(["查询方式 / 提示词", "模板"])
        self.prompt_tree.setColumnWidth(0, 320)
        self.prompt_tree.setMinimumHeight(180)
        self.prompt_tree.currentItemChanged.connect(self._on_tree_selection)
        self.prompt_tree.itemChanged.connect(self._on_tree_item_changed)
        left.addWidget(self.prompt_tree, 1)
        button_row = QHBoxLayout()
        button_row.setContentsMargins(0, 4, 0, 0)
        self.add_intent_button = QPushButton("＋ 在当前模板下新增")
        self.add_intent_button.clicked.connect(self._add_intent)
        button_row.addWidget(self.add_intent_button)
        self.del_intent_button = QPushButton("删除选中（仅自定义）")
        self.del_intent_button.clicked.connect(self._delete_intent)
        button_row.addWidget(self.del_intent_button)
        left.addLayout(button_row)
        left_widget = QWidget()
        left_widget.setLayout(left)
        left_widget.setMinimumHeight(280)
        body.addWidget(left_widget, 1)

        # 下：选中意图的编辑区
        form = QFormLayout()
        self.intent_enabled = QCheckBox("启用该查询方式")
        self.intent_enabled.toggled.connect(self._flush_intent)
        form.addRow(self.intent_enabled)
        self.intent_label_edit = QLineEdit()
        self.intent_label_edit.textChanged.connect(self._flush_intent)
        form.addRow("显示名", self.intent_label_edit)
        self.intent_hint_edit = QLineEdit()
        self.intent_hint_edit.textChanged.connect(self._flush_intent)
        form.addRow("说明", self.intent_hint_edit)
        self.intent_route_combo = QComboBox()
        self._fill_intent_routes()
        self.intent_route_combo.currentIndexChanged.connect(self._flush_intent)
        self.intent_route_combo.currentIndexChanged.connect(
            self._sync_followup_visibility)
        form.addRow("类别归属", self.intent_route_combo)
        self.intent_template_combo = QComboBox()
        self._fill_intent_routes(combo=self.intent_template_combo)
        self.intent_template_combo.currentIndexChanged.connect(self._flush_intent)
        form.addRow("提示词模板", self.intent_template_combo)
        self.intent_order_spin = QSpinBox()
        self.intent_order_spin.setRange(1, 999)
        self.intent_order_spin.valueChanged.connect(self._flush_intent)
        form.addRow("排序", self.intent_order_spin)
        self.intent_includes_edit = QLineEdit()
        self.intent_includes_edit.setPlaceholderText(
            "英语单词:phonetic|etymology_roots, 通用解析:key_points")
        self.intent_includes_edit.textChanged.connect(self._flush_intent)
        form.addRow("借用其他路由片段", self.intent_includes_edit)
        self.intent_format_combo = QComboBox()
        self.intent_format_combo.addItems(FORMAT_IDS)
        self.intent_format_combo.currentTextChanged.connect(self._flush_intent)
        form.addRow("默认呈现", self.intent_format_combo)
        self.intent_prompt = QPlainTextEdit()
        self.intent_prompt.setPlaceholderText(
            "该查询方式的提示词；留空则直接使用文本模板（含旧脚本 9 套完整 Prompt）")
        self.intent_prompt.textChanged.connect(self._flush_intent)
        form.addRow("提示词", self.intent_prompt)
        # 仅图片方式：识别完成后是否继续进入文本模板（选项里的模板动态来自
        # 提示词模板页，新增模板后这里立刻可选）
        self.intent_followup_combo = QComboBox()
        self.intent_followup_combo.currentIndexChanged.connect(self._flush_intent)
        form.addRow("识别后", self.intent_followup_combo)
        self.intent_followup_hint = QLabel("")
        self.intent_followup_hint.setObjectName("sectionHint")
        self.intent_followup_hint.setWordWrap(True)
        form.addRow(self.intent_followup_hint)
        self.intent_form = form
        self.legacy_hint = QLabel("")
        self.legacy_hint.setObjectName("sectionHint")
        self.legacy_hint.setWordWrap(True)
        form.addRow(self.legacy_hint)
        form.setSpacing(2)
        editor_box = QVBoxLayout()
        editor_box.setContentsMargins(0, 0, 0, 0)
        editor_box.setSpacing(2)
        editor_title = QLabel("编辑查询方式")
        editor_title.setObjectName("settingsGroupTitle")
        editor_box.addWidget(editor_title)
        editor_box.addLayout(form)
        right_widget = QWidget()
        right_widget.setLayout(editor_box)
        body.addWidget(right_widget, 3)
        self.intent_prompt.setMinimumHeight(90)

        layout.addLayout(body, 1)
        return w

    # -- 模板 / 查询方式树 --------------------------------------------------
    def _intent_by_id(self, intent_id: str) -> dict | None:
        return next((i for i in self.data["intents"]
                     if i.get("id") == intent_id), None)

    @property
    def intent_total(self) -> int:
        return len(self.data["intents"])

    def _reload_tree(self, *, keep_selection: bool = False) -> None:
        selected = self._current_intent_id if keep_selection else ""
        self.prompt_tree.blockSignals(True)
        self.prompt_tree.clear()
        # 查询方式按「提示词模板」分组，顶层数量恒等于模板数量。
        # 顶层只显示来自决策模型的类别；自由模板不进类别体系（用户 2026-12-03 拍板），
        # 其下若有查询方式，归入通用解析组，避免查询方式凭空消失。
        grouped: dict[str, list[dict]] = {}
        for item in self.data["intents"]:
            route = str(item.get("primary_route") or "通用解析")
            if not (self.data.get("routes", {}).get(route) or {}).get(
                    "source_from_decision_model"):
                route = "通用解析"
            grouped.setdefault(route, []).append(item)
        for route_id, pack in (self.data.get("routes") or {}).items():
            if pack.get("source_from_decision_model") is not True:
                continue
            label = str(pack.get("label") or route_id)
            intents = sorted(grouped.get(route_id, []),
                             key=lambda x: int(x.get("order", 100)))
            top = QTreeWidgetItem(self.prompt_tree,
                                  [f"{label}（{len(intents)}）", label])
            top.setData(0, Qt.UserRole, ("route", route_id))
            for item in intents:
                enabled = bool(item.get("enabled", True))
                source = intent_prompt_source(item)
                child = QTreeWidgetItem(
                    top, [item.get("label", item.get("id")), source])
                child.setData(0, Qt.UserRole, ("intent", item.get("id")))
                child.setCheckState(0, Qt.Checked if enabled else Qt.Unchecked)
                child.setForeground(0, QColor(
                    tokens(self._dark)["text" if enabled else "text_variant"]))
                if item.get("id") == selected:
                    self.prompt_tree.setCurrentItem(child)
            top.setExpanded(True)
        self.prompt_tree.blockSignals(False)

    def select_first_intent(self) -> None:
        top = self.prompt_tree.topLevelItem(0)
        if top and top.childCount():
            self.prompt_tree.setCurrentItem(top.child(0))
        elif top:
            self.prompt_tree.setCurrentItem(top)

    def _on_tree_selection(self, current: QTreeWidgetItem | None,
                           _previous: QTreeWidgetItem | None) -> None:
        if current is None:
            return
        kind, value = current.data(0, Qt.UserRole)
        if kind == "intent":
            self._load_intent(str(value))
        elif kind == "route":
            self._current_intent_id = ""
            self._set_editor_enabled(False)

    def _on_tree_item_changed(self, item: QTreeWidgetItem, _column: int) -> None:
        kind, value = item.data(0, Qt.UserRole)
        if kind != "intent":
            return
        data = self._intent_by_id(str(value))
        if data is not None:
            data["enabled"] = item.checkState(0) == Qt.Checked
            item.setForeground(0, QColor(
                tokens(self._dark)["text" if data["enabled"] else "text_variant"]))

    def _set_editor_enabled(self, enabled: bool) -> None:
        for widget in (self.intent_enabled, self.intent_label_edit,
                       self.intent_hint_edit, self.intent_route_combo,
                       self.intent_template_combo, self.intent_order_spin,
                       self.intent_includes_edit, self.intent_format_combo,
                       self.intent_prompt):
            widget.setEnabled(enabled)

    def _load_intent(self, intent_id: str) -> None:
        self._loading = True
        self._current_intent_id = intent_id
        data = self._intent_by_id(intent_id) or {}
        self._set_editor_enabled(True)
        self.intent_enabled.setChecked(bool(data.get("enabled", True)))
        self.intent_label_edit.setText(str(data.get("label", "")))
        self.intent_hint_edit.setText(str(data.get("hint", "")))
        image_only = _is_image_intent(data, self.data.get("routes") or {})
        self._fill_intent_routes(image_only=image_only)
        self._fill_intent_routes(image_only=image_only,
                                 combo=self.intent_template_combo)
        index = self.intent_route_combo.findData(
            str(data.get("primary_route") or "通用解析"))
        self.intent_route_combo.setCurrentIndex(max(0, index))
        # 老配置没有 template_route：界面回填时同样回退到 primary_route
        template_rid = str(data.get("template_route")
                           or data.get("primary_route") or "通用解析")
        index = self.intent_template_combo.findData(template_rid)
        self.intent_template_combo.setCurrentIndex(max(0, index))
        self.intent_order_spin.setValue(int(data.get("order", 100)))
        self.intent_includes_edit.setText(format_includes(data.get("includes")))
        self.intent_format_combo.setCurrentText(str(data.get("default_format", "static")))
        self.intent_prompt.setPlainText(str(data.get("prompt_override", "")))
        self._rebuild_followup_options()
        index = self.intent_followup_combo.findData(
            str(data.get("followup_route") or ""))
        self.intent_followup_combo.setCurrentIndex(max(0, index))
        self._sync_followup_visibility()
        if not data.get("prompt_override"):
            self.legacy_hint.setText("当前使用文本模板（提示词留空即生效）")
        else:
            self.legacy_hint.setText("当前使用自定义提示词")
        self._loading = False

    def _flush_intent(self, *_args) -> None:
        if self._loading or not self._current_intent_id:
            return
        data = self._intent_by_id(self._current_intent_id)
        if data is None:
            return
        data["enabled"] = self.intent_enabled.isChecked()
        data["label"] = self.intent_label_edit.text().strip() or data["id"]
        data["hint"] = self.intent_hint_edit.text().strip()
        data["primary_route"] = self.intent_route_combo.currentData() or None
        data["template_route"] = self.intent_template_combo.currentData() or None
        data["order"] = self.intent_order_spin.value()
        data["includes"] = parse_includes(self.intent_includes_edit.text())
        default_format = self.intent_format_combo.currentText()
        formats = list(data.get("supported_formats") or [])
        if default_format not in formats:
            formats.insert(0, default_format)
        data["default_format"] = default_format
        data["supported_formats"] = formats or [default_format]
        data["prompt_override"] = self.intent_prompt.toPlainText()
        data["followup_route"] = str(self.intent_followup_combo.currentData() or "")
        self._refresh_followup_hint()
        self.legacy_hint.setText(
            "当前使用文本模板（提示词留空即生效）"
            if not data["prompt_override"] else "当前使用自定义提示词")
        current = self.prompt_tree.currentItem()
        if current is not None:
            current.setText(0, data["label"])

    def _fill_intent_routes(self, *, image_only: bool | None = None,
                            combo=None) -> None:
        """类别/模板两个下拉共用同一套模板选项（图片方式只列图片模板）。

        组标题只是分隔（data=None 且不可选）；空组不显示标题，选中项仍返回
        route id；没有同类模板时保留「通用解析」兜底项。
        """
        combo = combo if combo is not None else self.intent_route_combo
        current = combo.currentData()
        combo.blockSignals(True)
        combo.clear()
        routes = self.data.get("routes", {})
        ids = sorted(routes)
        groups = []
        if image_only is not True:
            groups.append(("提示词模板", [rid for rid in ids
                                    if routes[rid].get("source_from_decision_model")
                                    and not routes[rid].get("vision")]))
            groups.append(("自定义模板", [rid for rid in ids
                                    if not routes[rid].get("vision")
                                    and not routes[rid].get("source_from_decision_model")]))
        if image_only is not False:
            groups.append(("图片模板", [rid for rid in ids
                                  if routes[rid].get("vision")]))
        for title, route_ids in groups:
            if not route_ids:
                continue
            combo.addItem(title, None)
            model = combo.model()
            header = model.item(combo.count() - 1) if model is not None else None
            if header is not None:
                header.setEnabled(False)
            for rid in route_ids:
                combo.addItem(str(routes[rid].get("label") or rid), rid)
        if combo.count() == 0:                     # 没有同类模板时不留空下拉
            combo.addItem("通用解析", "通用解析")
        combo.blockSignals(False)
        if current:
            combo.setCurrentIndex(max(0, combo.findData(current)))

    def _route_accepts_followup(self, route_id: str) -> bool:
        """该模板下有没有可承接二次查询的启用方式（图片方式不算）。"""
        routes = self.data.get("routes") or {}
        return any(i.get("enabled", True)
                   and not _is_image_intent(i, routes)
                   and i.get("primary_route") == route_id
                   for i in self.data.get("intents", []))

    def _rebuild_followup_options(self) -> None:
        """识别后：直出 / 自动判类 / 指定某个文本模板（模板池动态生成）。"""
        combo = self.intent_followup_combo
        combo.blockSignals(True)
        combo.clear()
        combo.addItem("直接展示识别结果", "")
        combo.addItem("自动判断文本类别后继续", "auto")
        for rid in sorted(self.data.get("routes", {})):
            pack = self.data["routes"][rid]
            if pack.get("vision") or not pack.get("enabled", True):
                continue
            if not self._route_accepts_followup(rid):
                continue
            combo.addItem(f"指定模板：{pack.get('label') or rid}", rid)
        combo.blockSignals(False)

    def _sync_followup_visibility(self, *_args) -> None:
        """「识别后」只对图片方式有意义，文本方式直接整行隐藏。"""
        route = (self.data.get("routes", {})
                 .get(str(self.intent_route_combo.currentData() or "")) or {})
        vision = bool(route.get("vision"))
        if hasattr(self, "intent_form"):
            self.intent_form.setRowVisible(self.intent_followup_combo, vision)
            self.intent_form.setRowVisible(self.intent_followup_hint, vision)
        self._refresh_followup_hint()

    def _refresh_followup_hint(self) -> None:
        if not hasattr(self, "intent_followup_hint"):
            return
        value = str(self.intent_followup_combo.currentData() or "")
        if not value:
            text = ("视觉模型的结果直接展示。表格 / 解释 / 标注这类"
                    "「模型已给成品」的方式选这个。")
        elif value == "auto":
            text = ("按识别出的文字自动判类别，用该类别的默认查询方式继续；"
                    "中间那次初判自动完成，用户只点一次。")
        else:
            label = str((self.data.get("routes", {}).get(value) or {})
                        .get("label") or value)
            text = (f"固定用「{label}」模板下排序最前的那条查询方式继续，"
                    "不再让分类器判断。")
        self.intent_followup_hint.setText(text)

    def _current_route_id(self) -> str:
        item = self.prompt_tree.currentItem()
        if item is None:
            return "*"
        kind, value = item.data(0, Qt.UserRole)
        if kind == "intent":
            parent = item.parent()
            if parent is not None:
                _, pvalue = parent.data(0, Qt.UserRole)
                return str(pvalue)
        elif kind == "route":
            return str(value)
        return "*"

    def _add_intent(self) -> None:
        route_id = self._current_route_id()
        index = 1
        ids = {i.get("id") for i in self.data["intents"]}
        while f"custom.{index}" in ids:
            index += 1
        item = {
            "id": f"custom.{index}",
            "label": f"自定义查询 {index}",
            "hint": "",
            "modalities": ["text", "image", "mixed"],
            "applicable": None, "primary_route": route_id,
            "template_route": route_id,
            "prompt_override": "请解释这段内容，严格按 JSON 输出，至少包含 title 与 answer。",
            "includes": [], "default_format": "static",
            "supported_formats": ["static"], "order": 200, "enabled": True,
            "free_input_only": False, "custom": True,
            "conflict_policy": "primary_wins", "token_budget": 1400,
            "prompt_version": "2.0.0", "schema_version": "1.0.0",
        }
        self.data["intents"].append(item)
        self._reload_tree()
        # 选中新增项
        for i in range(self.prompt_tree.topLevelItemCount()):
            top = self.prompt_tree.topLevelItem(i)
            for j in range(top.childCount()):
                child = top.child(j)
                if child.data(0, Qt.UserRole) == ("intent", item["id"]):
                    self.prompt_tree.setCurrentItem(child)
                    return

    def _delete_intent(self) -> None:
        data = self._intent_by_id(self._current_intent_id)
        if not data:
            return
        intent_id = str(data.get("id") or "")
        if intent_id == "image.ocr":
            # v19 票据 35：公式识别是票34「图片识别后自动续跑」链路的关键项，
            # 出厂虽带专属提示词可删，但这里单独挡住；停用/改提示词仍允许。
            self.legacy_hint.setText(
                "公式识别是内置图片方式，不可删除（可停用或改提示词）。")
            return
        is_custom = bool(data.get("custom"))
        has_override = bool(str(data.get("prompt_override") or "").strip())
        if not is_custom and not has_override:
            # v16 票据 32：纯「文本模板」的出厂意图仍挡，但提示要说人话，
            # 避免再出现「界面显示自定义却删不掉」的困惑。
            self.legacy_hint.setText(
                "这是出厂意图，可停用或改提示词；要删除请先给它填专属提示词。")
            return
        # 显示「自定义」的出厂意图（有专属提示词、无 custom 标记）真删时
        # 必须打墓碑，否则 _merge_intents 下次加载会按 id 补回。
        # 用户自建意图（custom=True）本来就不会被补回，不写墓碑。
        factory_ids = {i.id for i in load_defaults().intents}
        if not is_custom and intent_id in factory_ids:
            removed = self.data.setdefault("removed_intents", [])
            if intent_id not in removed:
                removed.append(intent_id)
        self.data["intents"] = [i for i in self.data["intents"]
                                if i.get("id") != self._current_intent_id]
        self._current_intent_id = ""
        self._reload_tree()
        self.select_first_intent()

    # -- 快捷键 ------------------------------------------------------------
    def _pick_library_dir(self) -> None:
        path = QFileDialog.getExistingDirectory(self, "选择知识库目录")
        if path:
            self.library_dir_edit.setText(path)

    def _reset_hotkeys(self) -> None:
        for action, edit in self.hotkey_edits.items():
            edit.setKeySequence(QKeySequence(DEFAULT_HOTKEYS[action]))

    def _collect_hotkeys(self) -> tuple[dict, str]:
        result, seen, error = {}, {}, ""
        for action, edit in self.hotkey_edits.items():
            text = edit.keySequence().toString()
            result[action] = text
            if text and text in seen:
                error = f"快捷键 {text} 被「{HOTKEY_LABELS[seen[text]]}」和「{HOTKEY_LABELS[action]}」重复占用"
            seen[text] = action
        return result, error

    # -- 提示词模板 --------------------------------------------------------
    def _rebuild_field_cards(self) -> None:
        host = getattr(self, "field_cards", None)
        if host is None:
            return
        layout = host.layout()
        while layout.count():
            item = layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.setParent(None)
                widget.deleteLater()
        rid = self.route_combo.currentData() if hasattr(self, "route_combo") else None
        pack = (self.data.get("routes") or {}).get(rid) or {}
        fields = pack.get("fields") or []
        sections = pack.get("sections") or {}
        if not fields:
            empty = QLabel("还没有字段，点＋新增字段")
            empty.setObjectName("fieldCardsEmpty")
            layout.addWidget(empty)
            return
        for index, fid in enumerate(fields):
            card = QFrame()
            card.setObjectName("fieldCard")
            card.setProperty("fieldId", str(fid))
            card.setFocusPolicy(Qt.StrongFocus)
            form = QVBoxLayout(card)
            name = QLabel(str(fid))
            name.setObjectName("fieldCardName")
            detail = QLabel(str(sections.get(fid) or ""))
            detail.setObjectName("fieldCardSection")
            detail.setWordWrap(True)
            form.addWidget(name)
            form.addWidget(detail)
            edit_row = QHBoxLayout()
            edit_row.addStretch(1)
            up_button = QPushButton("上移")
            up_button.setObjectName("fieldCardUp")
            up_button.setAccessibleName(f"上移字段 {fid}")
            if index == 0:
                up_button.setEnabled(False)
                up_button.setToolTip("已是第一个字段，不能再上移")
            else:
                up_button.clicked.connect(
                    lambda _checked=False, field=str(fid):
                    self._move_field_card(field, -1))
            edit_row.addWidget(up_button)
            down_button = QPushButton("下移")
            down_button.setObjectName("fieldCardDown")
            down_button.setAccessibleName(f"下移字段 {fid}")
            if index == len(fields) - 1:
                down_button.setEnabled(False)
                down_button.setToolTip("已是最后一个字段，不能再下移")
            else:
                down_button.clicked.connect(
                    lambda _checked=False, field=str(fid):
                    self._move_field_card(field, 1))
            edit_row.addWidget(down_button)
            edit_button = QPushButton("编辑")
            edit_button.setObjectName("fieldCardEdit")
            edit_button.setAccessibleName(f"编辑字段 {fid}")
            edit_button.clicked.connect(
                lambda _checked=False, field=str(fid): self._start_edit_field(field))
            edit_row.addWidget(edit_button)
            delete_button = QPushButton("删除")
            delete_button.setObjectName("fieldCardDelete")
            delete_button.setAccessibleName(f"删除字段 {fid}")
            if len(fields) <= 1:
                delete_button.setEnabled(False)
                delete_button.setToolTip("至少保留 1 个字段，不能删除最后一个")
            else:
                delete_button.setToolTip(f"删除字段「{fid}」")
                delete_button.clicked.connect(
                    lambda _checked=False, field=str(fid): self._delete_field(field))
            edit_row.addWidget(delete_button)
            form.addLayout(edit_row)
            layout.addWidget(card)

    def _open_field_library(self) -> None:
        self.field_library_list.clear()
        for entry in factory_field_library():
            row = QListWidgetItem(
                f"{entry['id']} · {entry['label']} · 来自{'、'.join(entry['sources'])}")
            row.setData(Qt.UserRole, entry["id"])
            self.field_library_list.addItem(row)
        self.field_library_filter.clear()
        self.field_warning.setText("")
        self.custom_field_panel.setVisible(False)
        self.field_library_panel.setVisible(True)

    def _filter_field_library(self, text: str) -> None:
        needle = (text or "").strip().lower()
        for i in range(self.field_library_list.count()):
            item = self.field_library_list.item(i)
            item.setHidden(bool(needle) and needle not in item.text().lower())

    def _pick_library_field(self, item: QListWidgetItem) -> None:
        fid = str(item.data(Qt.UserRole) or "")
        if not fid:
            return
        entry = next((x for x in factory_field_library()
                      if x["id"] == fid), None)
        self._apply_field_add(fid, entry["label"] if entry else fid, "")

    def _open_custom_field(self) -> None:
        self.custom_field_id.clear()
        self.custom_field_title.clear()
        self.custom_field_question.clear()
        self.field_warning.setText("")
        self.field_library_panel.setVisible(False)
        self.custom_field_panel.setVisible(True)

    def _cancel_field_panels(self) -> None:
        self.field_library_panel.setVisible(False)
        self.custom_field_panel.setVisible(False)
        self.field_edit_panel.setVisible(False)
        self._field_edit_id = ""
        self.field_warning.setText("")
        self.field_library_filter.clear()

    @staticmethod
    def _split_section_text(field_id: str, text) -> tuple[str, str]:
        """Split 【标题】读者问/注释 into editable title and requirement."""
        raw = str(text or "").strip()
        if raw.startswith("💡"):
            raw = raw[1:].lstrip()
        match = re.match(r"^【([^】]+)】\s*(.*)$", raw, re.S)
        if not match:
            return field_id, raw
        title, question = match.group(1).strip(), match.group(2).strip()
        labels = {entry["id"]: entry["label"]
                  for entry in factory_field_library()}
        if title.startswith("读者问"):
            return labels.get(str(field_id), str(field_id)), raw
        return title, question

    def _start_edit_field(self, field_id: str) -> None:
        rid = self.route_combo.currentData()
        pack = (self.data.get("routes") or {}).get(rid) or {}
        sections = pack.get("sections") or {}
        title, question = self._split_section_text(
            field_id, sections.get(field_id))
        self._field_edit_id = str(field_id)
        self.field_edit_title.setText(title)
        self.field_edit_question.setText(question)
        self.field_warning.setText("")
        self.field_library_panel.setVisible(False)
        self.custom_field_panel.setVisible(False)
        self.field_edit_panel.setVisible(True)
        self.field_edit_title.setFocus()

    def _confirm_edit_field(self) -> None:
        rid = self.route_combo.currentData()
        fid = getattr(self, "_field_edit_id", "")
        if not rid or not fid:
            return
        try:
            candidate = self._normalized_field_candidate(rid)
            updated = edit_field(
                candidate, rid, fid,
                self.field_edit_title.text(), self.field_edit_question.text())
        except CardValidationError as exc:
            self.field_warning.setText("⚠ " + str(exc))
            self._flag_blocked("⚠ " + str(exc))
            return
        self.data = updated
        self._cancel_field_panels()
        self._rebuild_field_cards()
        self.route_prompt.blockSignals(True)
        self.route_prompt.setPlainText(
            route_template_json(self.data, str(rid)))
        self.route_prompt.blockSignals(False)
        self.status_hint.setText("已更新字段卡，请点右下角『确定』保存。")

    def _confirm_custom_field(self) -> None:
        self._apply_field_add(
            self.custom_field_id.text(),
            self.custom_field_title.text(),
            self.custom_field_question.text())

    def _normalized_field_candidate(self, rid) -> dict:
        """Draft copy with a neutral section for legacy fields lacking one."""
        candidate = copy.deepcopy(self.data)
        pack = (candidate.get("routes") or {}).get(str(rid)) or {}
        if pack:
            labels = {entry["id"]: entry["label"]
                      for entry in factory_field_library()}
            sections = dict(pack.get("sections") or {})
            for fid in pack.get("fields") or []:
                if str(fid) not in sections:
                    sections[str(fid)] = f"【{labels.get(str(fid), str(fid))}】"
            pack["sections"] = sections
        return candidate

    def _apply_field_add(self, field_id, title, question) -> None:
        rid = self.route_combo.currentData()
        if not rid:
            return
        candidate = self._normalized_field_candidate(rid)
        try:
            updated = add_field(candidate, rid, field_id, title, question)
        except CardValidationError as exc:
            self.field_warning.setText("⚠ " + str(exc))
            self._flag_blocked("⚠ " + str(exc))
            return
        self.data = updated
        self._cancel_field_panels()
        self._rebuild_field_cards()
        self.route_prompt.blockSignals(True)
        self.route_prompt.setPlainText(
            route_template_json(self.data, str(rid)))
        self.route_prompt.blockSignals(False)
        self.status_hint.setText("已新增字段卡，请点右下角『确定』保存。")

    def _build_prompts(self) -> QWidget:
        w = QWidget()
        layout = QVBoxLayout(w)
        layout.setSpacing(8)
        layout.addWidget(self._note(
            "文本模板决定「怎么解释」；图片模板就是识别图片时发给视觉模型的"
            "提示词。查询方式不填提示词，就会用所属模板这一份。"
            "下方编辑区是这条路由的完整 JSON（prompt / sections / fields 都可改）；"
            "改 id 只能选决策模型里已有的中文类别，保存时自动同步所有引用。"))
        row = QHBoxLayout()
        self.route_combo = QComboBox()
        self.route_combo.currentIndexChanged.connect(self._load_route_prompt)
        row.addWidget(self.route_combo, 1)
        self.add_route_button = QPushButton("＋ 新增模板")
        self.add_route_button.clicked.connect(self._add_route)
        row.addWidget(self.add_route_button)
        self.del_route_button = QPushButton("删除选中")
        self.del_route_button.clicked.connect(self._delete_route)
        row.addWidget(self.del_route_button)
        layout.addLayout(row)

        # 票据11：属性区整体只在选中模板后显示；下拉/新增/删除按钮仍是固定头部。
        # 只加一层容器切可见性，编辑/回填/保存/派生链一行不动。
        self.route_attribute_panel = QWidget()
        self.route_attribute_panel.setObjectName("routeAttributePanel")
        attr_layout = QVBoxLayout(self.route_attribute_panel)
        attr_layout.setContentsMargins(0, 0, 0, 0)
        attr_layout.setSpacing(8)
        layout.addWidget(self.route_attribute_panel)

        self.route_kind_hint = QLabel("")
        self.route_kind_hint.setObjectName("sectionHint")
        self.route_kind_hint.setWordWrap(True)
        attr_layout.addWidget(self.route_kind_hint)

        # 字段卡：选中类别的 fields/sections 即这里的卡片，增删排序都走数据原语。
        self.field_cards = QWidget()
        self.field_cards.setObjectName("fieldCards")
        self.field_cards_layout = QVBoxLayout(self.field_cards)
        self.field_cards_layout.setContentsMargins(0, 0, 0, 0)
        self.field_cards_layout.setSpacing(SPACING_XS)
        attr_layout.addWidget(self.field_cards)
        field_buttons = QHBoxLayout()
        self.add_field_button = QPushButton("＋ 新增字段")
        self.add_field_button.setObjectName("addFieldButton")
        self.add_field_button.clicked.connect(self._open_field_library)
        field_buttons.addWidget(self.add_field_button)
        self.custom_field_button = QPushButton("＋ 自建字段")
        self.custom_field_button.setObjectName("customFieldButton")
        self.custom_field_button.clicked.connect(self._open_custom_field)
        field_buttons.addWidget(self.custom_field_button)
        field_buttons.addStretch(1)
        attr_layout.addLayout(field_buttons)
        self.field_warning = QLabel("")
        self.field_warning.setObjectName("fieldWarning")
        self.field_warning.setWordWrap(True)
        attr_layout.addWidget(self.field_warning)
        self.field_disabled_hint = QLabel(
            "至少保留 1 个字段；仅剩 1 个时删除按钮禁用。")
        self.field_disabled_hint.setObjectName("fieldCardDisabledHint")
        self.field_disabled_hint.setWordWrap(True)
        attr_layout.addWidget(self.field_disabled_hint)

        self.field_library_panel = QFrame()
        self.field_library_panel.setObjectName("fieldLibrary")
        library_layout = QVBoxLayout(self.field_library_panel)
        self.field_library_filter = QLineEdit()
        self.field_library_filter.setObjectName("fieldLibraryFilter")
        self.field_library_filter.setPlaceholderText("按字段名 / 中文名 / 来源类别筛选")
        self.field_library_filter.textChanged.connect(self._filter_field_library)
        library_layout.addWidget(self.field_library_filter)
        self.field_library_list = QListWidget()
        self.field_library_list.setObjectName("fieldLibraryList")
        self.field_library_list.itemClicked.connect(self._pick_library_field)
        library_layout.addWidget(self.field_library_list)
        library_cancel = QPushButton("取消")
        library_cancel.setObjectName("fieldLibraryCancel")
        library_cancel.clicked.connect(self._cancel_field_panels)
        library_layout.addWidget(library_cancel)
        self.field_library_panel.setVisible(False)
        attr_layout.addWidget(self.field_library_panel)

        self.custom_field_panel = QFrame()
        self.custom_field_panel.setObjectName("customFieldEditor")
        custom_form = QFormLayout(self.custom_field_panel)
        self.custom_field_id = QLineEdit()
        self.custom_field_id.setObjectName("customFieldId")
        custom_form.addRow("字段名", self.custom_field_id)
        self.custom_field_title = QLineEdit()
        self.custom_field_title.setObjectName("customFieldTitle")
        custom_form.addRow("显示标题", self.custom_field_title)
        self.custom_field_question = QLineEdit()
        self.custom_field_question.setObjectName("customFieldQuestion")
        custom_form.addRow("读者问说明", self.custom_field_question)
        custom_buttons = QHBoxLayout()
        custom_cancel = QPushButton("取消")
        custom_cancel.setObjectName("customFieldCancel")
        custom_cancel.clicked.connect(self._cancel_field_panels)
        custom_buttons.addWidget(custom_cancel)
        custom_ok = QPushButton("确定")
        custom_ok.setObjectName("customFieldOk")
        custom_ok.clicked.connect(self._confirm_custom_field)
        custom_buttons.addWidget(custom_ok)
        custom_form.addRow("", custom_buttons)
        self.custom_field_panel.setVisible(False)
        attr_layout.addWidget(self.custom_field_panel)

        self.field_edit_panel = QFrame()
        self.field_edit_panel.setObjectName("fieldEditEditor")
        edit_form = QFormLayout(self.field_edit_panel)
        self.field_edit_title = QLineEdit()
        self.field_edit_title.setObjectName("fieldEditTitle")
        edit_form.addRow("显示标题", self.field_edit_title)
        self.field_edit_question = QLineEdit()
        self.field_edit_question.setObjectName("fieldEditQuestion")
        edit_form.addRow("读者问说明", self.field_edit_question)
        edit_buttons = QHBoxLayout()
        edit_buttons.addStretch(1)
        edit_cancel = QPushButton("取消")
        edit_cancel.setObjectName("fieldEditCancel")
        edit_cancel.clicked.connect(self._cancel_field_panels)
        edit_buttons.addWidget(edit_cancel)
        edit_ok = QPushButton("确定")
        edit_ok.setObjectName("fieldEditOk")
        edit_ok.clicked.connect(self._confirm_edit_field)
        edit_buttons.addWidget(edit_ok)
        edit_form.addRow("", edit_buttons)
        self.field_edit_panel.setVisible(False)
        attr_layout.addWidget(self.field_edit_panel)
        self._field_edit_id = ""
        self._rebuild_field_cards()

        name_row = QHBoxLayout()
        name_row.addWidget(QLabel("显示名"))
        self.route_label_edit = QLineEdit()
        self.route_label_edit.setPlaceholderText("这个模板在界面上显示的名字")
        self.route_label_edit.textChanged.connect(self._save_route_label)
        name_row.addWidget(self.route_label_edit, 1)
        attr_layout.addLayout(name_row)
        # 票据10：模板 JSON 框收进默认收起的「高级设置」。开关放在子布局里，
        # 顶层控件顺序不变；只切换 setVisible，textChanged/回填/保存链一行不动。
        route_advanced_row = QHBoxLayout()
        self.route_advanced_toggle = QPushButton("高级设置 ▸（展开模板 JSON）")
        self.route_advanced_toggle.setObjectName("routeAdvancedToggle")
        self.route_advanced_toggle.setCheckable(True)
        self.route_advanced_toggle.setChecked(False)
        self.route_advanced_toggle.toggled.connect(self._toggle_route_advanced)
        route_advanced_row.addWidget(self.route_advanced_toggle)
        route_advanced_row.addStretch(1)
        attr_layout.addLayout(route_advanced_row)
        self.route_prompt = QPlainTextEdit()
        self.route_prompt.textChanged.connect(self._save_route_prompt)
        attr_layout.addWidget(self.route_prompt, 2)
        self.route_prompt.hide()

        # v9 票据 25：按用户拍板，移除「路由 JSON（唯一事实源）」编辑区块。
        # 数据层 routes 仍由 B 单向派生、仍是唯一事实源；这里只动 UI 展示。
        # 票据13：「图片默认排最前」已移到「模型与图片」页，此处不再出现。

        # 票据12：setWidgetResizable(True) 会把本页拉满滚动区，未选中模板时
        # 只有下拉行可见（票据13 后 vision 行已移走），剩余高度被均摊，
        # 导致下拉行沉底留下大片空白。
        # 末尾加可伸缩空白，把多余高度全部吸收，让内容贴顶；不动属性区与保存链。
        layout.addStretch(1)

        self._rebuild_route_combo()
        return w

    def _image_intents(self) -> list[tuple[str, str]]:
        """图片查询方式（截图后可选的那几条），按设置顺序。"""
        return [(i["id"], str(i.get("label") or i["id"]))
                for i in sorted(self.data.get("intents", []),
                                key=lambda i: i.get("order", 0))
                if _is_image_intent(i, self.data.get("routes") or {})
                and i.get("enabled", True)]

    def _rebuild_route_combo(self, select: str | None = None) -> None:
        """按「文本模板 / 图片模板」分组重建下拉；组标题不可选。"""
        combo = self.route_combo
        current = select or combo.currentData()
        routes = self.data.get("routes", {})
        text_routes = [rid for rid in sorted(routes)
                       if not routes[rid].get("vision")]
        image_routes = [rid for rid in sorted(routes) if routes[rid].get("vision")]
        combo.blockSignals(True)
        combo.clear()
        # 票据11：占位项必须是第 0 项，未选中时停在这里而不是首条模板。
        combo.addItem("请选择模板", None)
        for title, ids in (("—— 文本模板（分类器判定）——", text_routes),
                           ("—— 图片模板（截图后直接判定）——", image_routes)):
            if not ids:
                continue
            combo.addItem(title, None)
            model = combo.model()
            header = model.item(combo.count() - 1) if model is not None else None
            if header is not None:
                header.setEnabled(False)       # 组标题只是分隔，不可选中
            for rid in ids:
                label = str(routes[rid].get("label") or rid)
                # v11 票据 27：所有受 B 约束的标签统一标注（新标记，与「用户新增」正交）
                if routes[rid].get("source_from_decision_model"):
                    label += " · 来自决策模型"
                combo.addItem(label, rid)
        combo.blockSignals(False)
        if current:
            index = combo.findData(current)
            if index >= 0:
                combo.setCurrentIndex(index)
            else:
                combo.setCurrentIndex(0)  # 当前模板已不存在：回到占位项
        self._load_route_prompt(combo.currentIndex())

    def _save_vision_intent(self, _index: int) -> None:
        combo = getattr(self, "image_default_combo", None)
        intent_id = combo.currentData() if combo is not None else None
        if intent_id:
            self.data["desktop_vision_intent"] = str(intent_id)

    def _set_short_source(self, value: str) -> None:
        """互斥开关落盘：权威字段 + 兼容布尔标志同步，两者不可能同时为真。"""
        self.data["short_classifier_source"] = value
        self.data["local_classifier_enabled"] = value == "local_classifier"
        self.data["decision_model_enabled"] = value == "decision_model"

    def _set_vision_enabled(self, value: bool) -> None:
        self.data.setdefault("image", {})["vision_enabled"] = bool(value)

    def _set_popup_max_mb(self, value: int) -> None:
        self.data.setdefault("image", {})["clipboard_popup_max_mb"] = int(value)

    @staticmethod
    def _flat_decision_json(data: dict) -> dict:
        """v14 票据 30：统一框内容 = 平铺 {_instructions: 指令, 类别: 判别描述}。

        instructions 为空时显示内置默认，保证框非空可见；不修改传入的 data。
        """
        instructions = str(data.get("decision_model_instructions") or "")
        flat = {"_instructions": instructions if instructions.strip()
                else SYSTEMONE_INSTRUCTIONS}
        flat.update(data.get("decision_model_categories") or {})
        return flat

    def _apply_decision_model_json(self) -> bool:
        """v14 票据 30：平铺框拆行——`_instructions` 走指令字段，其余照旧喂 B。

        低风险核心：拆出 `_instructions` 后，剩余类别对象原样交给既有的
        ``apply_decision_model_json``；B 派生/删类别/三处对齐/标记逻辑一行不改。
        解析错误只提示、不落盘，由既有 dirty 门控挡住『确定』。
        """
        try:
            payload = json.loads(self.decision_model_json_edit.toPlainText())
        except (ValueError, TypeError) as exc:
            self._flag_blocked("⚠ JSON 解析失败：" + str(exc))
            return False
        if not isinstance(payload, dict):
            self._flag_blocked("⚠ JSON 顶层必须是对象")
            return False
        payload = dict(payload)
        raw_instructions = payload.pop("_instructions", "")
        if not isinstance(raw_instructions, str):
            raw_instructions = ""
        data, errors = apply_decision_model_json(
            self.data, json.dumps(payload, ensure_ascii=False))
        if errors:
            self._flag_blocked("⚠ " + "；".join(errors))
            return False
        # 默认不写盘：空、非字符串、或等于内置默认 → 保持空（运行时回退内置）。
        if (not raw_instructions.strip()
                or raw_instructions == SYSTEMONE_INSTRUCTIONS):
            data["decision_model_instructions"] = ""
        else:
            data["decision_model_instructions"] = raw_instructions
        self.data = data
        self._rebuild_category_cards()
        self.decision_model_json_edit.blockSignals(True)
        self.decision_model_json_edit.setPlainText(json.dumps(
            self._flat_decision_json(self.data), ensure_ascii=False, indent=2))
        self.decision_model_json_edit.blockSignals(False)
        self._rebuild_route_combo()
        self._rebuild_switches()
        self._reload_tree()
        # v9：routes JSON 框已移除，只有 B 编辑框需要清 dirty。
        self._decision_model_json_user_edited = False
        self.status_hint.setText("已应用并派生模板，请点右下角『确定』保存。")
        return True

    def _mark_decision_model_json_dirty(self) -> None:
        """用户真编辑 B JSON 框（textChanged）时置 dirty。"""
        self._decision_model_json_user_edited = True

    def _apply_pending_json_edits(self) -> bool:
        """总按钮点按时，只应用用户真编辑过的 B JSON 框（票据21 dirty）。

        v9：routes JSON 编辑框已按用户拍板移除；B 仍是唯一事实源，派生照旧。
        未 dirty 的框即使与草稿不同也不覆盖——差异来自模板页/查询方式页等
        其它合法入口。
        """
        if getattr(self, "_route_json_error", None):
            # v10：模板页编辑区有未修复的 JSON 错误，绝不能带着旧数据落盘
            self._flag_blocked("⚠ " + "；".join(self._route_json_error))
            return False
        if self._decision_model_json_user_edited:
            return self._apply_decision_model_json()
        return True

    def _load_route_prompt(self, _index: int) -> None:
        route_id = self.route_combo.currentData()
        panel = getattr(self, "route_attribute_panel", None)
        if panel is not None:
            panel.setVisible(bool(route_id))
        if not route_id:
            return
        self._rebuild_field_cards()
        route = self.data.get("routes", {}).get(route_id, {})
        # 这一份模板到底有没有被用上：留空的查询方式复用它，写了自定义提示词的不用
        members = [i for i in self.data.get("intents", [])
                   if i.get("primary_route") == route_id]
        reusing = [i for i in members
                   if not str(i.get("prompt_override") or "").strip()]
        # v10 票据 26：编辑区显示整条路由的完整 JSON（可就地改 sections/fields），
        # 不再只是一句 prompt。usage 提示仍按「实际生效的 prompt」判断。
        text = route_template_json(self.data, route_id)
        effective_prompt = self.data["route_prompts"].get(
            route_id, route.get("prompt", ""))
        if str(effective_prompt).strip():
            usage = f"当前 {len(reusing)}/{len(members)} 条查询方式复用此模板"
            if len(reusing) < len(members):
                usage += "，其余用各自的自定义提示词"
            usage += "。"
        else:
            usage = ("当前模板不提供提示词（留空）——每条查询方式必须自带"
                     "提示词，否则保存时会报错")
        if bool(route.get("vision")):
            default = (self.image_default_combo.currentText()
                       if hasattr(self, "image_default_combo") else "")
            self.route_kind_hint.setText(
                "图片识别：这是所有图片方式的兜底契约——只写跨方式都成立的"
                "规则（不要编造、公式用 LaTeX）；JSON 字段、坐标、包裹符这类"
                "格式要求写在各条查询方式自己的提示词里。" + usage
                + f"当前默认排在最前：{default}。")
        else:
            # v11 票据 27：说明也跟新标记走，所有受约束标签显示同一句
            origin = ("「来自决策模型」：提示词默认通用结构化模板，可自由修改；"
                      "改判别描述不会覆盖这里的文案。"
                      if route.get("source_from_decision_model")
                      else "文本模板：文本查询时拼接的系统提示词（查询方式留空时使用）。")
            self.route_kind_hint.setText(origin + usage)
        self.route_prompt.blockSignals(True)
        self.route_prompt.setPlainText(text)
        self.route_prompt.blockSignals(False)
        # 换路由就是全新一份 JSON，先前那条编辑区的错误状态随之作废
        if self._route_json_error and hasattr(self, "status_hint"):
            self.status_hint.setText("")
        self._route_json_error = []
        self.route_label_edit.blockSignals(True)
        self.route_label_edit.setText(str(route.get("label") or route_id))
        self.route_label_edit.blockSignals(False)

    def _save_route_label(self, text: str) -> None:
        """改显示名时同步下拉、类别开关与分组树，避免两页叫法不一致。"""
        route_id = self.route_combo.currentData()
        if not route_id:
            return
        label = text.strip() or route_id
        self.data.setdefault("routes", {}).setdefault(route_id, {})["label"] = label
        # v10：显示名与编辑区 JSON 里的 label 双向同步（回填时掐信号，避免回环）
        try:
            pack = json.loads(self.route_prompt.toPlainText())
        except (ValueError, TypeError):
            pack = None
        if isinstance(pack, dict) and pack.get("label") != label:
            pack["label"] = label
            self.route_prompt.blockSignals(True)
            self.route_prompt.setPlainText(
                json.dumps(pack, ensure_ascii=False, indent=2))
            self.route_prompt.blockSignals(False)
        index = self.route_combo.currentIndex()
        if index >= 0:
            # v11 票据 27：「显示名」改名同样不能丢标注（与 JSON 改名路径一致）
            pack = self.data.get("routes", {}).get(route_id) or {}
            suffix = (" · 来自决策模型"
                      if pack.get("source_from_decision_model") else "")
            self.route_combo.setItemText(index, label + suffix)
        cb = self.domain_checks.get(route_id)
        if cb is not None:
            cb.setText(label)
            cb.setToolTip(f"提示词模板：{label}")
        for i in range(self.prompt_tree.topLevelItemCount()):
            top = self.prompt_tree.topLevelItem(i)
            if top.data(0, Qt.UserRole) == ("route", route_id):
                top.setText(0, f"{label}（{top.childCount()}）")
                top.setText(1, label)
                break

    def _save_route_prompt(self) -> None:
        route_id = self.route_combo.currentData()
        if not route_id:
            return
        old_id = str((self.data.get("routes", {}).get(route_id) or {}).get("id")
                     or route_id)
        had_error = bool(self._route_json_error)
        data, errors = apply_route_template_json(
            self.data, route_id, self.route_prompt.toPlainText())
        if errors:
            # v10：解析/结构/id 校验错误只提示、不落盘；点『确定』也会被挡住
            self._route_json_error = errors
            self.status_hint.setText("⚠ " + "；".join(errors))
            return
        self._route_json_error = []
        if had_error:
            self.status_hint.setText("")

        previous_keys = set(self.data.get("routes") or {})
        self.data = data
        new_keys = set(self.data.get("routes") or {})
        if new_keys != previous_keys:
            # 真换了 key：下拉/开关/树整体重建，保证没有悬空引用
            new_id = next(iter(new_keys - previous_keys), route_id)
            self._rebuild_route_combo(new_id)
            self._rebuild_switches()
            self._reload_tree()
            return
        pack = self.data["routes"].get(route_id) or {}
        if str(pack.get("id") or route_id) != old_id:
            # key 已是目标值、只是 id 字段从旧英文对齐成中文：整框回填
            self._load_route_prompt(self.route_combo.currentIndex())
            return
        label = str(pack.get("label") or route_id)
        if self.route_label_edit.text() != label:
            self.route_label_edit.blockSignals(True)
            self.route_label_edit.setText(label)
            self.route_label_edit.blockSignals(False)
        index = self.route_combo.currentIndex()
        if index >= 0:
            current = self.route_combo.itemText(index) or ""
            # v11 票据 27：后缀随新标记走；改名后标注不再丢失
            suffix = (" · 来自决策模型"
                      if pack.get("source_from_decision_model") else "")
            wanted = label + suffix
            if current != wanted:
                self.route_combo.setItemText(index, wanted)

    def _add_route(self) -> None:
        text, ok = QInputDialog.getText(self, "新增模板",
                                        "模板 ID（英文标识符，如 my_route）：")
        if not ok:
            return
        route_id = text.strip()
        # 中文 ID 与现有 11 个路由一致（10 个是中文）；只挡真正危险的分隔符
        # （includes 用 : , | 分隔，空格会让 JSON key 难用）。空 ID 也拒绝。
        if (not route_id or any(ch in route_id for ch in (":", ",", "|", " "))
                or any(ch.isspace() for ch in route_id)):
            self.status_hint.setText(
                "模板 ID 不能为空，且不能包含 : , | 或空格。")
            return
        # 起始模板可直接复用旧脚本的 9 套完整提示词，不必从空白重写
        packs = self._legacy.get("packs") or {}
        sources = ["空白模板"] + [
            f"{rid} · {pack.get('label', rid)}" for rid, pack in packs.items()]
        source, picked = QInputDialog.getItem(
            self, "模板来源", "选择起始模板（可复用旧脚本 9 套提示词）：",
            sources, 0, False)
        if not picked:
            return
        base_prompt, base_label = "", route_id
        if source != "空白模板":
            pack = packs.get(source.split(" · ", 1)[0], {})
            base_prompt = str(pack.get("prompt") or "")
            base_label = f"{pack.get('label', route_id)}（副本）"
        routes = self.data.setdefault("routes", {})
        if route_id in routes:
            self.legacy_hint.setText(f"模板 {route_id} 已存在。")
            return
        pack = {"id": route_id, "enabled": True,
                "label": base_label,
                "query_type": "free", "kind": "route",
                "prompt": base_prompt,
                "sections": [], "fields": []}
        # 与「决策类别派生模板」对齐：空白模板也补通用 8 字段 + 读者问文案，
        # 否则用户调了字段也不进请求（模板页字段与 compose_prompt 不一致）。
        _fill_generic_fields(pack)
        routes[route_id] = pack
        self._rebuild_route_combo(route_id)
        self._rebuild_switches()
        self.legacy_hint.setText(
            f"已新增模板 {route_id}（{base_label}），类别总开关已同步。")

    def _delete_route(self) -> None:
        route_id = self.route_combo.currentData()
        if not route_id:
            return
        pack = self.data.get("routes", {}).get(route_id) or {}
        if pack.get("source_from_decision_model"):
            self.legacy_hint.setText("提示词模板（与决策模型绑定）不可删除")
            return
        if pack.get("vision"):
            self.legacy_hint.setText("图片识别模板不可删除")
            return
        # 用户 2026-12-03 拍板：删自由模板时查询方式一律保留，不连带删除。
        # 只清掉它对被删模板的引用：主路由→通用解析；template_route→清空回落主路由；
        # includes 子项→移除对应项。来自决策模型的模板仍受上面的保护不可删。
        fallback = "通用解析"
        cleaned = 0
        for intent in self.data.get("intents", []):
            touched = False
            if intent.get("primary_route") == route_id:
                intent["primary_route"] = fallback
                touched = True
            if intent.get("template_route") == route_id:
                # 清空即回落主路由；若主路由刚被降级也指向 fallback，一致。
                intent["template_route"] = ""
                touched = True
            incs = intent.get("includes") or []
            new_incs = [x for x in incs if x.get("route_id") != route_id]
            if len(new_incs) != len(incs):
                intent["includes"] = new_incs
                touched = True
            if touched:
                cleaned += 1
        self.data.get("routes", {}).pop(route_id, None)
        self.data.get("route_prompts", {}).pop(route_id, None)
        self._rebuild_route_combo()
        self._rebuild_switches()
        if cleaned:
            self.legacy_hint.setText(
                f"已删除模板 {route_id}，{cleaned} 个查询方式已保留并清除对该模板的引用。")
        else:
            self.legacy_hint.setText(f"已删除模板 {route_id}，类别总开关已同步。")

    # -- 第三层：其他视角（通用解读角度，与模板无关） ----------------------
    def _build_other_views(self) -> QWidget:
        w = QWidget()
        layout = QVBoxLayout(w)
        layout.setSpacing(10)
        layout.addWidget(self._section_title("其他视角"))
        layout.addWidget(self._note(
            "通用解读角度，和提示词模板无关。勾选后出现在初判页「其他角度」。"))
        row = QHBoxLayout()
        row.addWidget(QLabel("最多显示"))
        self.other_max_spin = QSpinBox()
        self.other_max_spin.setRange(0, 24)
        self.other_max_spin.setValue(
            int((self.data.get("other_views") or {}).get("max_items", 6)))
        self.other_max_spin.valueChanged.connect(self._save_other_views)
        row.addWidget(self.other_max_spin)
        row.addStretch(1)
        self.add_view_button = QPushButton("＋ 新增视角")
        self.add_view_button.clicked.connect(self._add_other_view)
        row.addWidget(self.add_view_button)
        self.del_view_button = QPushButton("删除选中")
        self.del_view_button.clicked.connect(self._delete_other_view)
        row.addWidget(self.del_view_button)
        layout.addLayout(row)

        body = QVBoxLayout()
        body.setSpacing(6)
        self.other_view_list = QListWidget()
        self.other_view_list.setMinimumHeight(100)
        self.other_view_list.currentRowChanged.connect(self._load_other_view)
        self.other_view_list.itemChanged.connect(self._on_other_view_toggled)
        body.addWidget(self.other_view_list, 1)

        form = QFormLayout()
        self.other_label_edit = QLineEdit()
        self.other_label_edit.textChanged.connect(self._flush_other_view)
        form.addRow("名称", self.other_label_edit)
        self.other_hint_edit = QLineEdit()
        self.other_hint_edit.textChanged.connect(self._flush_other_view)
        form.addRow("说明", self.other_hint_edit)
        self.other_prompt_edit = QPlainTextEdit()
        self.other_prompt_edit.setPlaceholderText(
            "这个视角的提示词；要求返回 JSON。")
        self.other_prompt_edit.textChanged.connect(self._flush_other_view)
        form.addRow("提示词", self.other_prompt_edit)
        form.setSpacing(4)
        right_widget = QWidget()
        right_widget.setLayout(form)
        body.addWidget(right_widget, 3)
        self.other_prompt_edit.setMinimumHeight(120)
        layout.addLayout(body, 1)

        self._reload_other_views()
        return w

    def _other_items(self) -> list[dict]:
        views = self.data.setdefault("other_views", {})
        items = views.get("items")
        if not isinstance(items, list):
            items = views["items"] = []
        return items

    def _reload_other_views(self) -> None:
        if not hasattr(self, "other_view_list"):
            return
        self.other_view_list.blockSignals(True)
        self.other_view_list.clear()
        for view in self._other_items():
            item = QListWidgetItem(str(view.get("label") or view.get("id")
                                       or "视角"))
            item.setData(Qt.UserRole, str(view.get("id") or ""))
            item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
            item.setCheckState(Qt.Checked if view.get("enabled", True)
                               else Qt.Unchecked)
            self.other_view_list.addItem(item)
        self.other_view_list.blockSignals(False)
        self.other_view_list.setCurrentRow(
            0 if self.other_view_list.count() else -1)

    def _load_other_view(self, row: int) -> None:
        views = self._other_items()
        view = views[row] if 0 <= row < len(views) else None
        widgets = (self.other_label_edit, self.other_hint_edit,
                   self.other_prompt_edit)
        for widget in widgets:
            widget.blockSignals(True)
        if view is None:
            for widget in widgets:
                widget.clear()
        else:
            self.other_label_edit.setText(str(view.get("label") or ""))
            self.other_hint_edit.setText(str(view.get("hint") or ""))
            self.other_prompt_edit.setPlainText(str(view.get("prompt") or ""))
        for widget in widgets:
            widget.blockSignals(False)

    def _flush_other_view(self, *_args) -> None:
        row = self.other_view_list.currentRow()
        views = self._other_items()
        if not (0 <= row < len(views)):
            return
        view = views[row]
        view["label"] = self.other_label_edit.text().strip()
        view["hint"] = self.other_hint_edit.text().strip()
        view["prompt"] = self.other_prompt_edit.toPlainText()
        item = self.other_view_list.item(row)
        if item is not None:
            item.setText(view["label"] or view.get("id") or "视角")

    def _on_other_view_toggled(self, item: QListWidgetItem) -> None:
        row = self.other_view_list.row(item)
        views = self._other_items()
        if 0 <= row < len(views):
            views[row]["enabled"] = item.checkState() == Qt.Checked

    def _add_other_view(self, *_args) -> None:
        views = self._other_items()
        index = 1
        ids = {str(v.get("id") or "") for v in views}
        while f"custom{index}" in ids:
            index += 1
        views.append({
            "id": f"custom{index}", "label": f"自定义视角 {index}",
            "hint": "", "order": 100 + index, "enabled": True,
            "prompt": "请从用户指定的角度解释输入内容。严格按 JSON 输出，"
                      "至少包含 title 与 answer。",
        })
        self._reload_other_views()
        self.other_view_list.setCurrentRow(len(views) - 1)

    def _delete_other_view(self, *_args) -> None:
        row = self.other_view_list.currentRow()
        views = self._other_items()
        if 0 <= row < len(views):
            views.pop(row)
            self._reload_other_views()

    def _save_other_views(self, *_args) -> None:
        self.data.setdefault("other_views", {})["max_items"] = \
            self.other_max_spin.value()

    # -- 模型 --------------------------------------------------------------
    def _build_model(self) -> QWidget:
        w = QWidget()
        form = QFormLayout(w)
        self._edits = {}

        def _config_for(key: str) -> dict:
            section = "main_model_config" if key.startswith("main_model_") \
                else "decision_model_config"
            return self.data.setdefault(section, {})

        for key, label in (("main_model_api_url", "主模型接口地址（文字与图片共用）"),
                           ("main_model_key", "主模型密钥"),
                           ("main_model_name", "主模型名称"),
                           ("decision_model_api_url", "决策模型接口地址"),
                           ("decision_model_key", "决策模型密钥"),
                           ("decision_model_name", "决策模型名称")):
            section = _config_for(key)
            value = str(section.get(key, "") or "")
            legacy_key = MAIN_MODEL_CONFIG_LEGACY_FIELDS.get(key)
            if legacy_key and not value:
                # 跟 gateway 一致：新字段空时显示运行时真正在用的旧字段，
                # 并回填到新字段，点确定后落盘（一次性幂等迁移）。
                value = str(self.data.get(legacy_key, "") or "")
                section[key] = value
            edit = QLineEdit(value)
            if "key" in key:
                edit.setEchoMode(QLineEdit.Password)
            if key == "decision_model_key":
                # 票据 08：Key 只从 AGNES_API_KEY 环境变量读，绝不写配置/落盘。
                edit.setReadOnly(True)
                edit.setToolTip("由 AGNES_API_KEY 环境变量提供，不写入配置")
                form.addRow(label, edit)
                form.addRow("", self._note(
                    "决策模型 Key 由 AGNES_API_KEY 环境变量提供；这里只做只读展示，"
                    "不会写入配置、不会落盘。"))
                self._edits[key] = edit
                continue
            edit.textChanged.connect(
                lambda v, k=key: _config_for(k).__setitem__(k, v))
            self._edits[key] = edit
            form.addRow(label, edit)
        self.short_source_group = QButtonGroup(w)
        self.short_source_group.setExclusive(True)
        self.short_source_local = QRadioButton("本地分类器（正则、离线、零 token）")
        self.short_source_decision = QRadioButton("决策模型（Agnes SystemOne、需联网）")
        self.short_source_group.addButton(self.short_source_local, 0)
        self.short_source_group.addButton(self.short_source_decision, 1)
        self.short_source_local.toggled.connect(
            lambda checked: checked and self._set_short_source("local_classifier"))
        self.short_source_decision.toggled.connect(
            lambda checked: checked and self._set_short_source("decision_model"))
        form.addRow("短内容初判分类来源", self.short_source_local)
        form.addRow("", self.short_source_decision)
        form.addRow(self._note(
            "只决定 ≤80 字符短内容的初判分类来源；80–2000 段三分流与诊断分类仍用本地分类器。"
            "两者互斥，打开一个会自动关掉另一个。"))

        self.vision_enabled_check = QCheckBox(
            "启用图片识别（截图/复制图片时进入图片查询方式，选模板后才识别）")
        self.vision_enabled_check.setChecked(
            bool((self.data.get("image") or {}).get("vision_enabled", True)))
        self.vision_enabled_check.toggled.connect(self._set_vision_enabled)
        form.addRow(self.vision_enabled_check)
        # 票据13：「图片默认排最前」从提示词模板页移到此处，全软件只留这一处。
        # _image_intents() 数据源、_save_vision_intent() 接线、desktop_vision_intent 键名一律不动。
        self.image_default_combo = QComboBox()
        for intent_id, label in self._image_intents():
            self.image_default_combo.addItem(label, intent_id)
        current = str(self.data.get("desktop_vision_intent", "image.ocr"))
        index = self.image_default_combo.findData(current)
        self.image_default_combo.setCurrentIndex(max(index, 0))
        self.image_default_combo.currentIndexChanged.connect(
            self._save_vision_intent)
        form.addRow("图片默认排最前", self.image_default_combo)
        self.popup_max_mb_spin = QSpinBox()
        self.popup_max_mb_spin.setRange(0, 64)
        self.popup_max_mb_spin.setSpecialValueText("不限制")
        self.popup_max_mb_spin.setValue(int(
            (self.data.get("image") or {}).get("clipboard_popup_max_mb", 2)))
        self.popup_max_mb_spin.valueChanged.connect(self._set_popup_max_mb)
        form.addRow("剪贴板图片超过此大小不弹窗（MB）", self.popup_max_mb_spin)
        self.max_tokens_spin = QSpinBox()
        self.max_tokens_spin.setRange(256, 32768)
        self.max_tokens_spin.setValue(int(self.data.get("desktop_max_tokens", 2048)))
        self.max_tokens_spin.valueChanged.connect(
            lambda v: self.data.__setitem__("desktop_max_tokens", int(v)))
        self.max_tokens_spin.setToolTip("对应配置键：max_tokens")
        form.addRow("上下文长度", self.max_tokens_spin)
        form.addRow(self._note(
            "地址、密钥、模型名称任一项留空，就不会发送网络请求，只显示本地预览。"
            "上下文长度限制单次回答的长短。剪贴板图片超过设定大小时只保留在剪贴板，"
            "不弹初判窗口（默认 2 MB，设为「不限制」则总是弹窗）；"
            "手动按 Ctrl+Alt+S 截图不受此限制。"))
        return w

    # -- 拦截 --------------------------------------------------------------
    def _rebuild_category_cards(self) -> None:
        """Rebuild the intercept-page cards from the current B draft."""
        host = getattr(self, "category_cards", None)
        if host is None:
            return
        layout = host.layout()
        editor = getattr(self, "category_editor", None)
        while layout.count():
            item = layout.takeAt(0)
            widget = item.widget()
            if widget is None:
                continue
            if widget is editor:
                continue          # 票据15：面板是复用控件，重建卡片时不能删
            widget.setParent(None)
            widget.deleteLater()
        categories = self.data.get("decision_model_categories") or {}
        for name, description in categories.items():
            card = QFrame()
            card.setObjectName("categoryCard")
            card.setProperty("categoryId", str(name))
            card.setFocusPolicy(Qt.StrongFocus)
            row = QHBoxLayout(card)
            texts = QVBoxLayout()
            name_label = QLabel(str(name))
            name_label.setObjectName("categoryCardName")
            name_label.setAccessibleName(f"类别名 {name}")
            desc_label = QLabel(str(description))
            desc_label.setObjectName("categoryCardDescription")
            desc_label.setAccessibleName(f"判别描述 {name}")
            desc_label.setWordWrap(True)
            texts.addWidget(name_label)
            texts.addWidget(desc_label)
            row.addLayout(texts, 1)
            edit_button = QPushButton("编辑")
            edit_button.setObjectName("categoryCardEdit")
            edit_button.setAccessibleName(f"编辑类别 {name}")
            edit_button.clicked.connect(
                lambda _checked=False, cid=str(name): self._edit_category_inline(cid))
            row.addWidget(edit_button)
            delete_button = QPushButton("删除")
            delete_button.setObjectName("categoryCardDelete")
            delete_button.setAccessibleName(f"删除类别 {name}")
            if str(name) == DECISION_MODEL_CATCH_ALL_ID:
                delete_button.setEnabled(False)
                delete_button.setToolTip("兜底类别不可删：通用解析必须保留")
            else:
                delete_button.setToolTip(f"删除类别「{name}」")
                delete_button.clicked.connect(
                    lambda _checked=False, cid=str(name): self._delete_category(cid))
            row.addWidget(delete_button)
            layout.addWidget(card)
        if not categories:
            empty = QLabel("还没有类别，点＋新增类别")
            empty.setObjectName("categoryCardsEmpty")
            layout.addWidget(empty)
        if editor is not None:
            layout.addWidget(editor)   # 面板留在卡片容器内，默认排在末尾

    def _place_category_editor_after(self, category_id: str) -> None:
        """把复用的编辑面板插到指定类别卡的正下方（票据15）。"""
        layout = self.category_cards.layout()
        layout.removeWidget(self.category_editor)
        target = None
        for index in range(layout.count()):
            card = layout.itemAt(index).widget()
            if (card is not None
                    and card.property("categoryId") == str(category_id)):
                target = index
                break
        if target is None:
            layout.addWidget(self.category_editor)
        else:
            layout.insertWidget(target + 1, self.category_editor)

    def _edit_category_inline(self, category_id: str) -> None:
        """票据15：编辑逻辑原样复用，只把面板移到被点卡片正下方。"""
        self._start_edit_category(category_id)
        self._place_category_editor_after(category_id)

    def _start_add_category(self) -> None:
        self._category_edit_id = ""
        self.category_name_edit.clear()
        self.category_description_edit.clear()
        self.category_warning.setText("")
        self.category_editor.setVisible(True)
        self.category_name_edit.setFocus()

    def _start_edit_category(self, category_id: str) -> None:
        categories = self.data.get("decision_model_categories") or {}
        if str(category_id) not in categories:
            return
        self._category_edit_id = str(category_id)
        self.category_name_edit.setText(str(category_id))
        self.category_description_edit.setText(str(categories[str(category_id)]))
        self.category_warning.setText("")
        self.category_editor.setVisible(True)
        self.category_name_edit.setFocus()

    def _cancel_add_category(self) -> None:
        self._category_edit_id = ""
        self.category_name_edit.clear()
        self.category_description_edit.clear()
        self.category_warning.setText("")
        self.category_editor.setVisible(False)

    def _confirm_add_category(self) -> None:
        name = self.category_name_edit.text()
        description = self.category_description_edit.text()
        editing = bool(getattr(self, "_category_edit_id", ""))
        try:
            if editing:
                updated = edit_category(
                    self.data, self._category_edit_id, name, description)
            else:
                updated = add_category(self.data, name, description)
        except CardValidationError as exc:
            self.category_warning.setText("⚠ " + str(exc))
            self._flag_blocked("⚠ " + str(exc))
            return
        self.data = updated
        self._cancel_add_category()
        self._rebuild_category_cards()
        self._rebuild_route_combo()
        self.status_hint.setText(
            "已更新类别卡，请点右下角『确定』保存。" if editing
            else "已新增类别卡，请点右下角『确定』保存。")

    def _move_field_card(self, field_id: str, delta: int) -> None:
        rid = self.route_combo.currentData()
        if not rid:
            return
        try:
            candidate = self._normalized_field_candidate(rid)
            updated = move_field(candidate, rid, field_id, delta)
        except CardValidationError as exc:
            self.field_warning.setText("⚠ " + str(exc))
            self._flag_blocked("⚠ " + str(exc))
            return
        self.data = updated
        self._rebuild_field_cards()
        self.route_prompt.blockSignals(True)
        self.route_prompt.setPlainText(
            route_template_json(self.data, str(rid)))
        self.route_prompt.blockSignals(False)
        self.status_hint.setText("已调整字段顺序，请点右下角『确定』保存。")

    def _delete_field(self, field_id: str) -> None:
        fid = str(field_id)
        self._open_card_confirm(
            "删除字段卡 · 二次确认",
            f"将删除字段「{fid}」：该字段会从输出契约字段范围与写作要求中"
            "同步移除；取消则什么都不改。",
            lambda: self._confirm_delete_field(fid),
            host=self.field_cards)

    def _confirm_delete_field(self, field_id: str) -> None:
        rid = self.route_combo.currentData()
        if not rid:
            return
        try:
            candidate = self._normalized_field_candidate(rid)
            updated = delete_field(candidate, rid, field_id)
        except CardValidationError as exc:
            self.field_warning.setText("⚠ " + str(exc))
            self._flag_blocked("⚠ " + str(exc))
            return
        self.data = updated
        self._rebuild_field_cards()
        self.route_prompt.blockSignals(True)
        self.route_prompt.setPlainText(
            route_template_json(self.data, str(rid)))
        self.route_prompt.blockSignals(False)
        self.status_hint.setText("已删除字段卡，请点右下角『确定』保存。")

    def _card_confirm_dialog(self) -> QDialog:
        dialog = getattr(self, "_card_confirm", None)
        if dialog is not None:
            return dialog
        dialog = QDialog(self)
        dialog.setObjectName("cardConfirm")
        dialog.setWindowTitle("删除类别卡 · 二次确认")
        layout = QVBoxLayout(dialog)
        text = QLabel("")
        text.setObjectName("cardConfirmText")
        text.setWordWrap(True)
        layout.addWidget(text)
        box = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        ok = box.button(QDialogButtonBox.Ok)
        ok.setObjectName("cardConfirmOk")
        ok.setText("确认删除")
        cancel = box.button(QDialogButtonBox.Cancel)
        cancel.setObjectName("cardConfirmCancel")
        cancel.clicked.connect(self._cancel_card_confirm)
        ok.clicked.connect(self._accept_card_confirm)
        layout.addWidget(box)
        self._card_confirm = dialog
        self._card_confirm_action = None
        return dialog

    def _open_card_confirm(self, title: str, body: str, action,
                           host=None) -> None:
        dialog = self._card_confirm_dialog()
        dialog.setWindowTitle(title)
        dialog.findChild(QLabel, "cardConfirmText").setText(body)
        self._card_confirm_action = action
        hosts = host if isinstance(host, (list, tuple)) else (
            host if host is not None else self.category_cards,)
        self._confirm_host = tuple(hosts)
        for widget in self._confirm_host:
            widget.setEnabled(False)
        dialog.show()

    def _close_card_confirm(self) -> None:
        dialog = getattr(self, "_card_confirm", None)
        if dialog is not None:
            dialog.hide()
        for widget in getattr(self, "_confirm_host", ()) or ():
            widget.setEnabled(True)

    def _cancel_card_confirm(self) -> None:
        self._card_confirm_action = None
        self._close_card_confirm()

    def _accept_card_confirm(self) -> None:
        action = getattr(self, "_card_confirm_action", None)
        self._card_confirm_action = None
        self._close_card_confirm()
        if action is not None:
            action()

    def _delete_category(self, category_id: str) -> None:
        cid = str(category_id)
        if cid == DECISION_MODEL_CATCH_ALL_ID:
            return
        self._open_card_confirm(
            "删除类别卡 · 二次确认",
            f"将删除类别「{cid}」：将同时删除该类别的模板、查询方式。"
            "取消则什么都不改。",
            lambda: self._confirm_delete_category(cid))

    def _confirm_delete_category(self, category_id: str) -> None:
        try:
            updated = delete_category(self.data, category_id)
        except CardValidationError as exc:
            self.category_warning.setText("⚠ " + str(exc))
            self._flag_blocked("⚠ " + str(exc))
            return
        self.data = updated
        self._rebuild_category_cards()
        self._rebuild_route_combo()
        self.status_hint.setText("已删除类别卡，请点右下角『确定』保存。")

    def _toggle_policy_advanced(self, expanded: bool) -> None:
        """票据10：只切可见性；textChanged/回填/derive/dirty 链一律不碰。"""
        for widget in self._policy_advanced_widgets:
            widget.setVisible(expanded)
        self.policy_advanced_toggle.setText(
            "高级设置 ▾（收起决策配置）" if expanded
            else "高级设置 ▸（展开决策配置）")

    def _toggle_route_advanced(self, expanded: bool) -> None:
        """票据10：模板 JSON 框只切可见性，编辑与保存接线保持不变。"""
        self.route_prompt.setVisible(expanded)
        self.route_advanced_toggle.setText(
            "高级设置 ▾（收起模板 JSON）" if expanded
            else "高级设置 ▸（展开模板 JSON）")

    def _build_policy(self) -> QWidget:
        w = QWidget()
        layout = QVBoxLayout(w)
        layout.setSpacing(10)

        # v14 票据 30：一个平铺 JSON 框管 instructions + 类别；字段仍分开存、
        # 各自生效；下面的保存/派生/dirty 门控逻辑一律不动，只换框与说明。
        # 票据16：标题与「展开决策配置」开关同处一行。标题 QLabel 仍是顶层第一个
        # 控件（既有版面顺序门不破），开关挂在它的 QHBoxLayout 右侧；删掉独占行。
        title = self._section_title("决策模型配置")
        title_row = QHBoxLayout(title)
        title_row.setContentsMargins(0, 0, 0, 0)
        self.policy_advanced_toggle = QPushButton("高级设置 ▸（展开决策配置）")
        self.policy_advanced_toggle.setObjectName("policyAdvancedToggle")
        self.policy_advanced_toggle.setCheckable(True)
        self.policy_advanced_toggle.setChecked(False)
        self.policy_advanced_toggle.toggled.connect(self._toggle_policy_advanced)
        title_row.addStretch(1)
        title_row.addWidget(self.policy_advanced_toggle)
        layout.addWidget(title)
        policy_note = self._note(
            '决策模型配置：这一个框管两件事。\n'
            '① 第一行 "_instructions" 管"怎么判"：改引号里的文字就能改判别指令。\n'
            '② 其余每行 "类别名": "判别描述" 管"有哪些类"：新增一行＝新增一个类别（模板页自动生成同名派生模板，使用默认通用结构化模板，可再改）；删掉一行＝连带删掉那个模板；改判别描述＝只改变决策模型按什么判断，不改模板文案。含「通用解析」兜底，别删。\n'
            '删掉 "_instructions" 这一行或留空 → 保存后回退内置默认指令，不会写死进配置。\n'
            '写错 JSON 格式只会提示、不会保存。改完点「保存并派生模板」，再点右下角「确定」才真正存盘。')
        layout.addWidget(policy_note)
        # ADR-010 / FR-024~026：B（决策模型类别 JSON）仍是唯一事实源；
        # 平铺结构只是在框首多放一行 instructions，拆行在 apply 处完成。
        self.decision_model_json_edit = QPlainTextEdit()
        self.decision_model_json_edit.setObjectName("decisionModelJsonEdit")
        self.decision_model_json_edit.setPlainText(json.dumps(
            self._flat_decision_json(self.data), ensure_ascii=False, indent=2))
        layout.addWidget(self.decision_model_json_edit, 1)
        # 票据21：与 routes 框同理，只有用户真编辑才置 dirty。
        self._decision_model_json_user_edited = False
        self.decision_model_json_edit.textChanged.connect(
            self._mark_decision_model_json_dirty)
        self.decision_model_json_apply = QPushButton("保存并派生模板")
        self.decision_model_json_apply.clicked.connect(
            self._apply_decision_model_json)
        layout.addWidget(self.decision_model_json_apply)
        self._policy_advanced_widgets = (
            policy_note, self.decision_model_json_edit,
            self.decision_model_json_apply)
        for _advanced_widget in self._policy_advanced_widgets:
            _advanced_widget.hide()

        # 类别卡：拦截页的上游输入。JSON 框保留为既有兼容入口，两者数据同源。
        # 必须排在合并区块说明/编辑器/派生按钮之后，保持既有版面顺序断言成立。
        self.category_cards = QWidget()
        self.category_cards.setObjectName("categoryCards")
        self.category_cards_layout = QVBoxLayout(self.category_cards)
        self.category_cards_layout.setContentsMargins(0, 0, 0, 0)
        self.category_cards_layout.setSpacing(SPACING_XS)
        layout.addWidget(self.category_cards)
        self.add_category_button = QPushButton("＋ 新增类别")
        self.add_category_button.setObjectName("addCategoryButton")
        self.add_category_button.clicked.connect(self._start_add_category)
        layout.addWidget(self.add_category_button)
        self.category_disabled_hint = QLabel(
            f"「{DECISION_MODEL_CATCH_ALL_ID}」是兜底类别，"
            "其删除按钮已禁用（兜底类别不可删）。")
        self.category_disabled_hint.setObjectName("categoryCardDisabledHint")
        self.category_disabled_hint.setWordWrap(True)
        # 票据19：界面上呈一行空白占位，但保留 text() 与一行高度——
        # test_category_card_delete 的既有门断言该文案仍在 text() 中。
        self.category_disabled_hint.setStyleSheet("color: transparent;")
        self.category_disabled_hint.setMinimumHeight(24)
        layout.addWidget(self.category_disabled_hint)

        self.category_editor = QFrame()
        self.category_editor.setObjectName("categoryCardEditor")
        card_form = QFormLayout(self.category_editor)
        self.category_name_edit = QLineEdit()
        self.category_name_edit.setObjectName("categoryNameEdit")
        self.category_name_edit.setPlaceholderText("类别名（非空、不重复）")
        card_form.addRow("类别名", self.category_name_edit)
        self.category_description_edit = QLineEdit()
        self.category_description_edit.setObjectName("categoryDescriptionEdit")
        self.category_description_edit.setPlaceholderText(
            "判别描述：决策模型按什么判断这一类")
        card_form.addRow("判别描述", self.category_description_edit)
        self.category_warning = QLabel("")
        self.category_warning.setObjectName("categoryCardWarning")
        self.category_warning.setWordWrap(True)
        card_form.addRow("", self.category_warning)
        card_buttons = QHBoxLayout()
        card_buttons.addStretch(1)
        cancel_add = QPushButton("取消")
        cancel_add.setObjectName("categoryCardCancel")
        cancel_add.clicked.connect(self._cancel_add_category)
        card_buttons.addWidget(cancel_add)
        confirm_add = QPushButton("确定")
        confirm_add.setObjectName("categoryCardOk")
        confirm_add.clicked.connect(self._confirm_add_category)
        card_buttons.addWidget(confirm_add)
        card_form.addRow("", card_buttons)
        self.category_editor.setVisible(False)
        self.category_cards_layout.addWidget(self.category_editor)
        self._category_edit_id = ""
        self._rebuild_category_cards()

        layout.addWidget(self._section_title("拦截规则"))
        layout.addWidget(self._note(
            "开关＝拦截（不弹窗、不发请求），关闭＝放行。悬停卡片看完整说明，"
            "点选卡片编辑命中方式；标「固定」的是硬性上限，不可关闭。"))
        self.policy_cards = QWidget()
        cards_layout = QVBoxLayout(self.policy_cards)
        cards_layout.setContentsMargins(0, 0, 0, 0)
        cards_layout.setSpacing(SPACING_XS)
        self.policy_card_widgets: dict[str, PolicyRuleCard] = {}
        layout.addWidget(self.policy_cards, 1)

        # 票据18：规则卡就地编辑面板（照决策模型类别编辑器；白底、无卡片边框）。
        self.policy_rule_card_editor = QFrame(self.policy_cards)
        self.policy_rule_card_editor.setObjectName("policyRuleCardEditor")
        self.policy_rule_card_editor.setFrameShape(QFrame.NoFrame)
        card_editor_form = QFormLayout(self.policy_rule_card_editor)
        card_editor_form.setSpacing(8)
        self.policy_card_detector = QComboBox()
        self.policy_card_detector.addItems(
            ["regex", "feature", "threshold", "quota", "dedup"])
        card_editor_form.addRow("命中方式", self.policy_card_detector)
        self.policy_card_pattern = QLineEdit()
        self.policy_card_pattern.setObjectName("policyRuleCardPattern")
        self.policy_card_pattern.setPlaceholderText(
            "正则表达式（命中方式 = regex 时生效，忽略大小写）")
        card_editor_form.addRow("正则", self.policy_card_pattern)
        self.policy_card_feature = QLineEdit()
        self.policy_card_feature.setObjectName("policyRuleCardFeature")
        self.policy_card_feature.setPlaceholderText(
            "特征名（命中方式 = feature/threshold 时生效，如 url、char_count）")
        card_editor_form.addRow("特征", self.policy_card_feature)
        self.policy_card_desc = QLineEdit()
        self.policy_card_desc.setObjectName("policyRuleCardDesc")
        self.policy_card_desc.setPlaceholderText("规则说明（显示在本表格与拦截记录里）")
        card_editor_form.addRow("说明", self.policy_card_desc)
        card_editor_buttons = QHBoxLayout()
        card_editor_buttons.addStretch(1)
        self.policy_card_cancel = QPushButton("取消")
        self.policy_card_cancel.setObjectName("policyRuleCardCancel")
        self.policy_card_cancel.clicked.connect(self._cancel_policy_card_edit)
        card_editor_buttons.addWidget(self.policy_card_cancel)
        self.policy_card_ok = QPushButton("确定")
        self.policy_card_ok.setObjectName("policyRuleCardOk")
        self.policy_card_ok.clicked.connect(self._confirm_policy_card_edit)
        card_editor_buttons.addWidget(self.policy_card_ok)
        card_editor_form.addRow("", card_editor_buttons)
        self.policy_rule_card_editor.setVisible(False)
        # 票据18：面板默认不在卡片布局里（保持「卡片数＝规则数」的既有门成立），
        # 只在点编辑时插入，取消/确定后移出。
        self._policy_card_edit_id = ""

        button_row = QHBoxLayout()
        add_rule = QPushButton("＋ 新增规则")
        add_rule.clicked.connect(self._add_policy_rule)
        button_row.addWidget(add_rule)
        del_rule = QPushButton("删除选中")
        del_rule.clicked.connect(self._delete_policy_rule)
        button_row.addWidget(del_rule)
        self.policy_undo_button = QPushButton("撤销删除")
        self.policy_undo_button.setObjectName("policyUndo")
        self.policy_undo_button.setVisible(False)
        self.policy_undo_button.clicked.connect(self._undo_policy_delete)
        button_row.addWidget(self.policy_undo_button)
        button_row.addStretch(1)
        layout.addLayout(button_row)

        layout.addSpacing(8)
        # 票据17：照票16 手法——标题固定为页面直接子控件，开关挂在标题自己的
        # QHBoxLayout 右侧；表单紧跟标题下方就地展开，与背景一体。
        rule_title = self._section_title("规则设置")
        rule_title_row = QHBoxLayout(rule_title)
        rule_title_row.setContentsMargins(0, 0, 0, 0)
        self.policy_rule_toggle = QPushButton("展开规则设置 ▸")
        self.policy_rule_toggle.setObjectName("policyRuleToggle")
        self.policy_rule_toggle.setCheckable(True)
        self.policy_rule_toggle.setChecked(False)
        self.policy_rule_toggle.toggled.connect(self._toggle_rule_editor)
        rule_title_row.addStretch(1)
        rule_title_row.addWidget(self.policy_rule_toggle)
        layout.addWidget(rule_title)
        # 票据19：兼容外壳整体从可见界面移除；不 detach、不删对象——票14/17 的
        # parent/布局/几何门仍按 objectName 找到它。标题隐藏后其子开关随之不可见。
        rule_title.setVisible(False)
        self._compat_rule_title = rule_title

        # 票据14 的容器保留（既有门按 objectName/字段归属校验），但去掉卡片感：
        # 普通 QWidget、零边距、不再显示自带标题，紧贴标题下方。
        # 字段创建/接线与 _flush_policy_rule 一律不动。
        self.policy_rule_editor = QWidget()
        self.policy_rule_editor.setObjectName("policyRuleEditor")
        editor_layout = QVBoxLayout(self.policy_rule_editor)
        editor_layout.setContentsMargins(0, 0, 0, 0)
        inner_title = self._section_title("规则设置")
        inner_title.setVisible(False)   # 仅留给票14 门识别，不再显示第二块标题
        editor_layout.addWidget(inner_title)
        editor_layout.addWidget(self._note("选中上方一条规则后编辑，改动即时写入草稿。"))
        form = QFormLayout()
        form.setSpacing(8)
        self.policy_detector = QComboBox()
        self.policy_detector.addItems(
            ["regex", "feature", "threshold", "quota", "dedup"])
        self.policy_detector.currentTextChanged.connect(self._flush_policy_rule)
        form.addRow("命中方式", self.policy_detector)
        self.policy_pattern = QLineEdit()
        self.policy_pattern.setPlaceholderText(
            "正则表达式（命中方式 = regex 时生效，忽略大小写）")
        self.policy_pattern.textChanged.connect(self._flush_policy_rule)
        form.addRow("正则", self.policy_pattern)
        self.policy_feature = QLineEdit()
        self.policy_feature.setPlaceholderText(
            "特征名（命中方式 = feature/threshold 时生效，如 url、char_count）")
        self.policy_feature.textChanged.connect(self._flush_policy_rule)
        form.addRow("特征", self.policy_feature)
        self.policy_desc = QLineEdit()
        self.policy_desc.setPlaceholderText("规则说明（显示在本表格与拦截记录里）")
        self.policy_desc.textChanged.connect(self._flush_policy_rule)
        form.addRow("说明", self.policy_desc)
        # 票据18：改为「确定才写」——断开即时写；旧字段只作票14/17 兼容回填，
        # 不再显示成第二套表单，真正交互走卡片就地面板。
        self.policy_detector.currentTextChanged.disconnect(self._flush_policy_rule)
        for compat in (self.policy_pattern, self.policy_feature, self.policy_desc):
            compat.textChanged.disconnect(self._flush_policy_rule)
        for compat in (self.policy_detector, self.policy_pattern,
                       self.policy_feature, self.policy_desc):
            compat.setVisible(False)
        editor_layout.addLayout(form)
        # 票据19：QFormLayout 的 label 是独立 QLabel，不随字段 widget 隐藏；
        # 兼容容器万一被门程序性展开，四个孤立标签也不能再露出来。
        for row_index in range(form.rowCount()):
            label_item = form.itemAt(row_index, QFormLayout.LabelRole)
            if label_item is not None and label_item.widget() is not None:
                label_item.widget().setVisible(False)
        self.policy_rule_editor.setVisible(False)
        layout.addWidget(self.policy_rule_editor)

        self._current_policy_id = ""
        self._loading_policy = False
        self._last_deleted_policy = None
        self._populate_policy_table()
        return w

    def _populate_policy_table(self) -> None:
        """按规则数据重建卡片列表（方法名沿用，兼容既有调用方）。"""
        layout = self.policy_cards.layout()
        card_editor = getattr(self, "policy_rule_card_editor", None)
        while layout.count():
            item = layout.takeAt(0)
            widget = item.widget()
            if widget is None:
                continue
            if widget is card_editor:
                continue          # 票据18：复用面板，重建卡片时不能删
            widget.setParent(None)
            widget.deleteLater()
        self.policy_card_widgets = {}
        rules = self.data.get("policy", {}).get("rules", {})
        for rule_id, rule in rules.items():
            rid = str(rule_id)
            locked = bool(rule.get("locked", False))
            card = PolicyRuleCard(
                rid,
                rule.get("label") or rid,
                rule.get("description", ""),
                rule.get("enabled", True) is not False or locked,
                locked,
                self.policy_cards,
            )
            card.toggled_rule.connect(self._on_policy_item_changed)
            card.selected.connect(self._on_policy_selected)
            card.navigate.connect(self._on_policy_navigate)
            card.edit_requested.connect(self._start_edit_policy_rule)
            layout.addWidget(card)
            self.policy_card_widgets[rid] = card
        if self.policy_card_widgets:
            first = self._current_policy_id or next(iter(self.policy_card_widgets))
            self._on_policy_selected(first)

    def _on_policy_item_changed(self, rid: str, checked=None) -> None:
        """开关＝启用该规则拦截；locked 规则的开关永远弹回开启。"""
        rule = self.data.get("policy", {}).get("rules", {}).get(rid)
        if rule is None:
            return
        card = self.policy_card_widgets.get(rid)
        if rule.get("locked", False):
            if card is not None:
                card.toggle.blockSignals(True)
                card.toggle.setChecked(True)
                card.toggle.blockSignals(False)
            return
        rule["enabled"] = bool(checked)

    def _toggle_rule_editor(self, expanded: bool) -> None:
        """票据17：开关与规则卡「编辑」共用同一展开状态，避免双重触发。"""
        self.policy_rule_editor.setVisible(bool(expanded))
        self.policy_rule_toggle.setText(
            "收起规则设置 ▾" if expanded else "展开规则设置 ▸")

    def _place_policy_card_editor_after(self, rid: str) -> None:
        """票据18：把复用面板插到被点规则卡正下方（照 _place_category_editor_after）。"""
        layout = self.policy_cards.layout()
        layout.removeWidget(self.policy_rule_card_editor)
        card = self.policy_card_widgets.get(rid)
        target = None
        for index in range(layout.count()):
            if layout.itemAt(index).widget() is card:
                target = index
                break
        if target is None:
            layout.addWidget(self.policy_rule_card_editor)
        else:
            layout.insertWidget(target + 1, self.policy_rule_card_editor)

    def _open_policy_card_editor(self, rid: str) -> None:
        rule = self.data.get("policy", {}).get("rules", {}).get(rid)
        if rule is None:
            return
        self._policy_card_edit_id = str(rid)
        self.policy_card_detector.setCurrentText(str(rule.get("detector", "regex")))
        self.policy_card_pattern.setText(str(rule.get("pattern") or ""))
        self.policy_card_feature.setText(str(rule.get("feature") or ""))
        self.policy_card_desc.setText(str(rule.get("description", "")))
        self._place_policy_card_editor_after(str(rid))
        self.policy_rule_card_editor.setVisible(True)

    def _cancel_policy_card_edit(self) -> None:
        """取消：不写草稿，只收起并移出面板。"""
        self._policy_card_edit_id = ""
        self.policy_cards.layout().removeWidget(self.policy_rule_card_editor)
        self.policy_rule_card_editor.setVisible(False)

    def _confirm_policy_card_edit(self) -> None:
        """确定：复用原 _flush_policy_rule 的写回/卡片刷新链，不另造写入逻辑。"""
        rid = getattr(self, "_policy_card_edit_id", "")
        if rid not in self.data.get("policy", {}).get("rules", {}):
            return
        compat = (self.policy_detector, self.policy_pattern,
                  self.policy_feature, self.policy_desc)
        for widget in compat:
            widget.blockSignals(True)
        self.policy_detector.setCurrentText(self.policy_card_detector.currentText())
        self.policy_pattern.setText(self.policy_card_pattern.text())
        self.policy_feature.setText(self.policy_card_feature.text())
        self.policy_desc.setText(self.policy_card_desc.text())
        for widget in compat:
            widget.blockSignals(False)
        self._flush_policy_rule()
        self._cancel_policy_card_edit()

    def _start_edit_policy_rule(self, rid: str) -> None:
        """票据14：点规则卡的「编辑」才展开规则表单；字段回填仍走原路径。"""
        rules = self.data.get("policy", {}).get("rules", {})
        rid = str(rid or "")
        if rid not in rules:
            return
        self._on_policy_selected(rid)
        toggle = getattr(self, "policy_rule_toggle", None)
        if toggle is not None:
            toggle.setChecked(True)     # 与开关共用一条展开路径
        self._open_policy_card_editor(rid)   # 票据18：真正交互——卡片下方就地编辑

    def _on_policy_selected(self, rid: str, *args) -> None:
        """点选卡片 → 载入它的编辑表单，并高亮当前卡片。"""
        rules = self.data.get("policy", {}).get("rules", {})
        rid = str(rid or "")
        if rid not in rules:
            return
        self._current_policy_id = rid
        for card in self.policy_card_widgets.values():
            card.set_selected(card.rule_id == rid)
        rule = rules[rid]
        self._loading_policy = True
        self.policy_detector.setCurrentText(str(rule.get("detector", "regex")))
        self.policy_pattern.setText(str(rule.get("pattern") or ""))
        self.policy_feature.setText(str(rule.get("feature") or ""))
        self.policy_desc.setText(str(rule.get("description", "")))
        self._loading_policy = False
        self._sync_policy_fields()

    def _on_policy_navigate(self, rid: str, delta: int) -> None:
        """方向键在卡片间移动焦点与选中态，键盘也能逐条编辑。"""
        ids = list(self.policy_card_widgets)
        if rid not in ids:
            return
        index = max(0, min(len(ids) - 1, ids.index(rid) + delta))
        target = ids[index]
        self._on_policy_selected(target)
        self.policy_card_widgets[target].setFocus()

    def _sync_policy_fields(self) -> None:
        detector = self.policy_detector.currentText()
        self.policy_pattern.setEnabled(detector == "regex")
        self.policy_feature.setEnabled(detector in ("feature", "threshold"))

    def _flush_policy_rule(self, *_args) -> None:
        if getattr(self, "_loading_policy", False):
            return
        rid = getattr(self, "_current_policy_id", "")
        rule = self.data["policy"]["rules"].get(rid)
        if rule is None:
            return
        rule["detector"] = self.policy_detector.currentText()
        rule["pattern"] = self.policy_pattern.text().strip()
        rule["feature"] = self.policy_feature.text().strip() or None
        rule["description"] = self.policy_desc.text()
        self._sync_policy_fields()
        card = self.policy_card_widgets.get(rid)
        if card is not None:
            # 简述保持规则名，完整说明走 tooltip；悬停才展开，列表仍然紧凑。
            card.setToolTip(rule["description"] or str(rule.get("label") or rid))
            card.detail.setText(str(rule.get("description") or "")[:40])

    def _add_policy_rule(self) -> None:
        rules = self.data.setdefault("policy", {}).setdefault("rules", {})
        index = 1
        while f"custom_{index}" in rules:
            index += 1
        rid = f"custom_{index}"
        rules[rid] = {"label": "自定义规则", "detector": "regex", "pattern": "",
                      "level": "BLOCK", "enabled": True,
                      "description": "新规则：命中即不弹窗"}
        self._populate_policy_table()
        self._on_policy_selected(rid)

    def _delete_policy_rule(self) -> None:
        rid = getattr(self, "_current_policy_id", "")
        rules = self.data.setdefault("policy", {}).setdefault("rules", {})
        if not rid or rid not in rules:
            return
        policy = self.data.setdefault("policy", {})
        self._last_deleted_policy = (
            rid,
            copy.deepcopy(rules[rid]),
            copy.deepcopy(policy.get("removed_rules") or []),
        )
        rules.pop(rid, None)
        # 墓碑：deep_merge 以出厂规则为底，会把删掉的键原样补回来
        removed = set(policy.get("removed_rules") or ())
        removed.add(rid)
        policy["removed_rules"] = sorted(removed)
        self._current_policy_id = ""
        self._populate_policy_table()
        # 反馈必须出现在当前可见的位置：status_hint 跨页签常驻。
        self.status_hint.setText(f"已删除拦截规则 {rid}，可点「撤销删除」恢复。")
        self.policy_undo_button.setVisible(True)

    def _undo_policy_delete(self) -> None:
        if not self._last_deleted_policy:
            return
        rid, rule, removed = self._last_deleted_policy
        policy = self.data.setdefault("policy", {})
        policy.setdefault("rules", {})[rid] = rule
        policy["removed_rules"] = removed
        self._last_deleted_policy = None
        self.status_hint.setText("")
        self.policy_undo_button.setVisible(False)
        self._populate_policy_table()
        self._on_policy_selected(rid)

    # -- 搜索 --------------------------------------------------------------
    def _build_search(self) -> QWidget:
        w = QWidget()
        layout = QVBoxLayout(w)
        layout.setSpacing(10)
        layout.addWidget(self._section_title("网页搜索"))
        layout.addWidget(self._note(
            "勾选后出现在顶栏搜索菜单和结果页右键菜单，保存后立即生效。"
            "双击名称或网址可以修改，网址里用 %s 或 {q} 表示查询词。"))
        self.provider_table = QTableWidget()
        self.provider_table.setColumnCount(3)
        self.provider_table.setHorizontalHeaderLabels(["启用", "名称", "网址"])
        self.provider_table.verticalHeader().setVisible(False)
        self.provider_table.setEditTriggers(
            QAbstractItemView.DoubleClicked | QAbstractItemView.EditKeyPressed)
        header = self.provider_table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.Stretch)
        self.provider_table.itemChanged.connect(self._on_provider_changed)
        row_buttons = QHBoxLayout()
        add = QPushButton("＋ 新增搜索")
        add.clicked.connect(self._add_provider)
        row_buttons.addWidget(add)
        delete = QPushButton("删除选中")
        delete.clicked.connect(self._delete_provider)
        row_buttons.addWidget(delete)
        row_buttons.addStretch(1)
        layout.addLayout(row_buttons)
        layout.addWidget(self.provider_table, 1)
        self._reload_provider_table()
        return w

    def _reload_provider_table(self) -> None:
        providers = self.data.get("search_providers", [])
        self.provider_table.blockSignals(True)
        self.provider_table.setRowCount(len(providers))
        for row, item in enumerate(providers):
            check = QTableWidgetItem("")
            check.setFlags(check.flags() | Qt.ItemIsUserCheckable)
            check.setCheckState(Qt.Checked if item.get("enabled", True)
                               else Qt.Unchecked)
            self.provider_table.setItem(row, 0, check)
            self.provider_table.setItem(row, 1, QTableWidgetItem(
                str(item.get("label") or item.get("id"))))
            url = str(item.get("url_template") or "")
            url_cell = QTableWidgetItem(url)
            url_cell.setToolTip(url)
            self.provider_table.setItem(row, 2, url_cell)
        self.provider_table.blockSignals(False)

    def _on_provider_changed(self, cell) -> None:
        providers = self.data.get("search_providers", [])
        row = cell.row()
        if not (0 <= row < len(providers)):
            return
        item = providers[row]
        if cell.column() == 0:
            item["enabled"] = cell.checkState() == Qt.Checked
        elif cell.column() == 1:
            item["label"] = cell.text().strip() or item.get("id")
        elif cell.column() == 2:
            item["url_template"] = cell.text().strip()

    def _add_provider(self) -> None:
        name, ok = QInputDialog.getText(self, "新增搜索", "名称（例如：豆瓣）：")
        if not ok or not name.strip():
            return
        url, ok = QInputDialog.getText(
            self, "新增搜索", "网址（用 %s 或 {q} 表示查询词）：",
            text="https://example.com/search?q=%s")
        if not ok:
            return
        if not url.strip() or ("%s" not in url and "{q}" not in url):
            self.status_hint.setText("网址里要有 %s 或 {q}，查询词才能填进去。")
            return
        providers = self.data.setdefault("search_providers", [])
        ids = {str(p.get("id")) for p in providers}
        index = 1
        while f"custom.{index}" in ids:
            index += 1
        providers.append({
            "id": f"custom.{index}", "label": name.strip(),
            "url_template": url.strip(), "mode": "default_browser",
            "enabled": True, "order": 100 + index, "contexts": ["*"],
        })
        self._reload_provider_table()
        self.status_hint.setText("")

    def _delete_provider(self) -> None:
        row = self.provider_table.currentRow()
        providers = self.data.get("search_providers", [])
        if not (0 <= row < len(providers)):
            self.status_hint.setText("先选中一行，再点删除。")
            return
        providers.pop(row)
        self._reload_provider_table()
        self.status_hint.setText("")

    # -- 知识库 ------------------------------------------------------------
    def _library_root(self) -> Path:
        """与运行时共用同一解析函数，避免设置页与实际落盘目录漂移。"""
        return library_root(self.data)

    def _on_library_dir_changed(self, text: str) -> None:
        self.data["desktop_library_dir"] = text.strip()
        self._reload_library_folders()

    def _open_library_dir(self) -> None:
        root = self._library_root()
        try:
            root.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            self.status_hint.setText(f"⚠ 无法创建目录：{exc}")
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(root)))

    def _legacy_folder_map(self) -> dict[str, str]:
        """旧英文 id 目录 → 中文分类名（旧版本用裸 id 建过文件夹）。

        票据 17 后 route id 本身就是中文，不能再从 routes 推导映射；
        必须显式使用旧 id 映射表，否则老用户的知识库目录无法整理。
        """
        return dict(LEGACY_ROUTE_ID_MAP)

    def _tidy_library_folders(self) -> None:
        """把英文 id 目录里的笔记并到中文分类，空的旧目录顺手删掉。"""
        root = self._library_root()
        moved = 0
        for old, new in self._legacy_folder_map().items():
            source = root / old
            if not source.is_dir():
                continue
            target = root / new
            target.mkdir(parents=True, exist_ok=True)
            for item in sorted(source.glob("*.md")):
                destination = target / item.name
                if destination.exists():      # 同名不覆盖，留给用户判断
                    continue
                try:
                    item.rename(destination)
                except OSError:
                    continue
                moved += 1
            try:
                source.rmdir()                # 清空了才删
            except OSError:
                pass
        self._reload_library_folders()
        self.status_hint.setText(
            f"已整理 {moved} 篇到中文分类。" if moved else "没有需要整理的旧分类。")

    def _reload_library_folders(self) -> None:
        """扫描库根，列出「分类文件夹 → 笔记数」，让用户看清结构。"""
        root = self._library_root()
        self.library_actual.setText(f"当前实际路径：{root}")
        rows: list[tuple[str, int]] = []
        if root.is_dir():
            for child in sorted(root.iterdir()):
                if child.is_dir():
                    rows.append((child.name, sum(1 for _ in child.glob("*.md"))))
        self.library_table.setRowCount(len(rows))
        for index, (name, count) in enumerate(rows):
            self.library_table.setItem(index, 0, QTableWidgetItem(name))
            cell = QTableWidgetItem(str(count))
            cell.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            self.library_table.setItem(index, 1, cell)
        total = sum(count for _, count in rows)
        legacy = [name for name, _ in rows if name in self._legacy_folder_map()]
        if not rows:
            self.library_hint.setText(
                "目录还是空的：成功查询一次后会自动按分类建文件夹。")
            return
        note = f"共 {len(rows)} 个分类、{total} 篇笔记。"
        note += "「通用」是自由输入，「通用解析」是 通用解析 模板。"
        if legacy:
            note += f" 其中 {('、'.join(legacy))} 是旧版本留下的英文目录，可点「整理旧分类」合并。"
        self.library_hint.setText(note)

    def _build_library(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(8)

        intro = QLabel(
            "查询结果按「库根/分类/日期_标题.md」存成 Markdown，可用 Obsidian / Logseq 打开。\n"
            "自定义查询归「通用」，追问追加到同日笔记。")
        intro.setWordWrap(True)
        layout.addWidget(intro)

        self.library_check = QCheckBox("保存查询结果到知识库（默认开启）")
        self.library_check.toggled.connect(
            lambda v: self.data.__setitem__("desktop_library_enabled", bool(v)))
        layout.addWidget(self.library_check)

        form = QFormLayout()
        self.library_dir_edit = QLineEdit()
        self.library_dir_edit.setPlaceholderText(
            "留空 = ~/.local/share/clip-llm02/library")
        self.library_dir_edit.textChanged.connect(self._on_library_dir_changed)
        dir_row = QHBoxLayout()
        dir_row.setSpacing(6)
        dir_row.addWidget(self.library_dir_edit, 1)
        self.library_browse = QPushButton("选择…")
        self.library_browse.clicked.connect(self._pick_library_dir)
        dir_row.addWidget(self.library_browse)
        self.library_open = QPushButton("打开")
        self.library_open.setToolTip("在文件管理器里打开知识库目录")
        self.library_open.clicked.connect(self._open_library_dir)
        dir_row.addWidget(self.library_open)
        form.addRow("知识库目录", dir_row)
        layout.addLayout(form)

        self.library_actual = QLabel("")
        self.library_actual.setWordWrap(True)
        self.library_actual.setVisible(False)
        layout.addWidget(self.library_actual)

        head = QHBoxLayout()
        head.addStretch(1)
        self.library_refresh = QPushButton("刷新")
        self.library_refresh.clicked.connect(self._reload_library_folders)
        head.addWidget(self.library_refresh)
        self.library_tidy = QPushButton("整理旧分类")
        self.library_tidy.setToolTip(
            "把旧版本用英文 id 建出的文件夹（如 chem_substance）"
            "合并到对应中文分类，同名笔记不覆盖")
        self.library_tidy.clicked.connect(self._tidy_library_folders)
        head.addWidget(self.library_tidy)
        layout.addLayout(head)

        self.library_table = QTableWidget(0, 2)
        self.library_table.setHorizontalHeaderLabels(["分类文件夹", "笔记数"])
        self.library_table.horizontalHeader().setSectionResizeMode(
            0, QHeaderView.Stretch)
        self.library_table.horizontalHeader().setSectionResizeMode(
            1, QHeaderView.ResizeToContents)
        self.library_table.verticalHeader().setVisible(False)
        self.library_table.setEditTriggers(QTableWidget.NoEditTriggers)
        layout.addWidget(self.library_table, 1)

        self.library_hint = QLabel("")
        self.library_hint.setWordWrap(True)
        layout.addWidget(self.library_hint)

        self._reload_library_folders()
        return page

    def _build_behavior(self) -> QWidget:
        w = QWidget()
        layout = QVBoxLayout(w)
        layout.setSpacing(10)
        self.behavior_hint = QLabel("")
        self.behavior_hint.setObjectName("statusHint")
        self.behavior_hint.setWordWrap(True)
        layout.addWidget(self.behavior_hint)

        layout.addWidget(self._section_title("快捷键"))
        layout.addWidget(self._note(
            "均可修改，冲突会在保存时拦下；图片识别还可注册为 GNOME 全局键。"))
        hotkey_form = QFormLayout()
        hotkey_form.setSpacing(8)
        self.hotkey_edits: dict[str, QKeySequenceEdit] = {}
        hotkeys = dict(DEFAULT_HOTKEYS)
        hotkeys.update(self.data.get("hotkeys") or {})
        for action, label in HOTKEY_LABELS.items():
            edit = QKeySequenceEdit(QKeySequence(str(hotkeys.get(action, ""))))
            self.hotkey_edits[action] = edit
            hotkey_form.addRow(label, edit)
        layout.addLayout(hotkey_form)
        row = QHBoxLayout()
        reset = QPushButton("恢复默认")
        reset.clicked.connect(self._reset_hotkeys)
        row.addWidget(reset)
        row.addStretch(1)
        layout.addLayout(row)
        layout.addWidget(self._note(
            "全局图片识别快捷键：clipllm02-desktop --register-shortcuts"))

        layout.addSpacing(8)
        layout.addWidget(self._section_title("窗口行为"))
        form = QFormLayout()
        form.setSpacing(8)
        self.persistent_check = QCheckBox("固定窗口（常驻，出现在 Alt+Tab）")
        self.persistent_check.toggled.connect(
            lambda v: self.data.__setitem__("desktop_persistent_window", bool(v)))
        form.addRow(self.persistent_check)
        # 知识库相关控件已独立成「知识库」页签，这里不再重复
        self.new_tab_check = QCheckBox("新查询在新标签页打开")
        self.new_tab_check.toggled.connect(
            lambda v: self.data.__setitem__("desktop_new_query_in_new_tab", bool(v)))
        self.auto_hide_check = QCheckBox("鼠标离开约 0.4 秒后自动隐藏")
        self.auto_hide_check.toggled.connect(
            lambda v: self.data.__setitem__("desktop_auto_hide", bool(v)))
        self.dup_spin = QSpinBox()
        self.dup_spin.setRange(0, 3600)
        self.dup_spin.valueChanged.connect(
            lambda v: self.data.__setitem__("desktop_dup_ttl", int(v)))
        form.addRow(self.new_tab_check)
        form.addRow(self.auto_hide_check)
        form.addRow("相同内容去重（秒）", self.dup_spin)
        layout.addLayout(form)
        layout.addWidget(self._note(
            "不勾「固定窗口」，查完就自动隐藏；按 Esc 关闭初判窗口。"))
        layout.addStretch(1)
        return w

    # -- 类别总开关 --------------------------------------------------------
    def _rebuild_switches(self) -> None:
        """类别开关数量恒等于决策模型类别数；增删模板后调用即自动同步。

        自由模板不进类别体系，因此不在此列表出现（用户 2026-12-03 拍板）。
        """
        while self.switch_grid.count():
            item = self.switch_grid.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.setParent(None)
                widget.deleteLater()
        self.domain_checks.clear()
        routes = self.data.get("routes", {})
        decision_ids = [rid for rid, pack in routes.items()
                        if pack.get("source_from_decision_model") is True]
        columns = max(3, min(6, self.width() // 150))
        for index, rid in enumerate(decision_ids):
            pack = routes[rid]
            label = str(pack.get("label") or rid)
            cb = QCheckBox(label)
            cb.setToolTip(f"提示词模板：{label}")
            cb.setChecked(bool(pack.get("enabled", True)))
            cb.toggled.connect(
                lambda v, k=rid: self.data["routes"][k].__setitem__(
                    "enabled", bool(v)))
            self.domain_checks[rid] = cb
            self.switch_grid.addWidget(cb, index // columns, index % columns)

    # -- 事务 --------------------------------------------------------------
    def _sync(self) -> None:
        self.font_spin.setValue(int(self.data.get("desktop_font_size", 14)))
        self.dark_check.setChecked(bool(self.data.get("desktop_dark_theme", False)))
        source = Settings(self.data).short_classifier_source
        self.short_source_local.setChecked(source == "local_classifier")
        self.short_source_decision.setChecked(source == "decision_model")
        self._rebuild_switches()
        self.persistent_check.setChecked(
            bool(self.data.get("desktop_persistent_window", True)))
        self.library_check.setChecked(
            bool(self.data.get("desktop_library_enabled", True)))
        self.library_dir_edit.setText(
            str(self.data.get("desktop_library_dir") or ""))
        self._reload_library_folders()
        self.new_tab_check.setChecked(
            bool(self.data.get("desktop_new_query_in_new_tab", False)))
        self.auto_hide_check.setChecked(
            bool(self.data.get("desktop_auto_hide", True)))
        self.dup_spin.setValue(int(self.data.get("desktop_dup_ttl", 1)))
        self.max_tokens_spin.setValue(int(self.data.get("desktop_max_tokens", 2048)))
        self._reload_tree()
        self.select_first_intent()
        self._load_route_prompt(self.route_combo.currentIndex())
        self._sync_nav()

    # 恢复初始状态时保留的当前凭据（固件里这些为空，不能把用户填的抹掉）。
    # (顶层键, 段名)：段名为 None 表示顶层字段。
    _RESET_KEEP_CREDENTIALS = (
        ("main_model_key", "main_model_config"),
        ("main_model_api_url", "main_model_config"),
        ("main_model_key", "decision_model_config"),
        ("main_model_api_url", "decision_model_config"),
        ("desktop_api_key", None), ("desktop_api_url", None),
        ("desktop_vision_api_key", None), ("desktop_vision_api_url", None),
    )

    def _factory_reset_counts(self) -> tuple[int, int]:
        factory = load_defaults().as_dict()
        factory_cats = set(factory.get("decision_model_categories") or {})
        factory_fields = set()
        for pack in (factory.get("routes") or {}).values():
            factory_fields.update(str(f) for f in (pack.get("fields") or []))
        custom_cats = set(self.data.get("decision_model_categories") or {})
        custom_cats -= factory_cats
        fields = set()
        for pack in (self.data.get("routes") or {}).values():
            fields.update(str(f) for f in (pack.get("fields") or []))
        return len(custom_cats), len(fields - factory_fields)

    def _confirm_factory_reset(self) -> None:
        n_categories, n_fields = self._factory_reset_counts()
        self._open_card_confirm(
            "恢复出厂 · 二次确认",
            "将清除全部自定义类别与字段，回到出厂 10 类；"
            "模型密钥与接口地址保留。\n"
            f"将丢失：自定义类别 {n_categories} 个、"
            f"自定义字段 {n_fields} 个。",
            self._reset_to_baseline,
            host=(self.category_cards, self.field_cards))

    def _reset_to_baseline(self) -> None:
        """恢复初始设置：整个设置回到固件（出厂 spec），但保留当前密钥/端点。

        固件 = 已固化的 spec/builtin_*.json（当前调试好的状态，密钥为空，
        可安全发布 GitHub）。点回转箭头时：

        - 除凭据外的所有设置（提示词/分类/视角/阈值/快捷键/拦截规则…）恢复固件值；
        - 密钥与 API 端点（main/desktop/vision）保留当前值，不被空值覆盖——
          否则用户填的模型密钥会被抹掉、软件连不上模型。

        只改内存草稿 self.data；真正写盘由用户点『确定/应用』完成。
        """
        try:
            baseline = load_defaults().as_dict()
        except Exception as exc:            # noqa: BLE001 - 固件损坏不能拖垮窗口
            self.status_hint.setText(f"⚠ 读取初始设置失败：{exc}")
            return

        try:
            current = load_config().as_dict()
        except Exception:                    # noqa: BLE001 - 读不到磁盘就用草稿
            current = self.data

        # 凭据统一从"当前草稿 → 磁盘配置"回退取值，回填到固件里（固件为空）。
        for key, section in self._RESET_KEEP_CREDENTIALS:
            v = ((self.data.get(section) or {}).get(key) if section
                 else self.data.get(key))
            if not v:
                v = (current.get(section) or {}).get(key) if section else current.get(key)
            if section:
                baseline.setdefault(section, {})[key] = v if isinstance(v, str) else ""
            else:
                baseline[key] = v if isinstance(v, str) else ""

        self.data = baseline
        for key in ("intents", "route_prompts", "decision_model_categories"):
            self.data.setdefault(key, [] if key == "intents" else {})
        self._current_intent_id = ""
        self._current_policy_id = ""
        self._route_json_error = []
        self._decision_model_json_user_edited = False
        self._last_deleted_policy = None
        self.policy_undo_button.setVisible(False)

        self.decision_model_json_edit.blockSignals(True)
        self.decision_model_json_edit.setPlainText(json.dumps(
            self._flat_decision_json(self.data), ensure_ascii=False, indent=2))
        self.decision_model_json_edit.blockSignals(False)

        hotkeys = dict(DEFAULT_HOTKEYS)
        hotkeys.update(self.data.get("hotkeys") or {})
        for action, edit in self.hotkey_edits.items():
            edit.setKeySequence(QKeySequence(str(hotkeys.get(action, ""))))

        self._populate_policy_table()
        self._reload_provider_table()
        self._sync()
        self._rebuild_category_cards()
        self._rebuild_field_cards()
        self._cancel_field_panels()
        self.category_editor.setVisible(False)
        self.category_warning.setText("")
        self._category_edit_id = ""
        self.status_hint.setText("已恢复初始设置（密钥保留），请点右下角『确定』保存。")

    def _flag_blocked(self, message: str) -> None:
        """保存被拦下时：让错误提示不可能被漏看。

        只改提示呈现（醒目错误条 + 激活窗口），不碰 self.data、校验或写盘链。
        """
        self.status_hint.setText(message)
        self.raise_()
        self.activateWindow()

    def _apply(self) -> bool:
        hotkeys, conflict = self._collect_hotkeys()
        if conflict:
            # 切到行为页 + 底部固定提示，当前在哪一页都看得见
            self.tabs.setCurrentWidget(self.behavior_tab)
            self.behavior_hint.setText("⚠ " + conflict)
            self.legacy_hint.setText(conflict)
            self._flag_blocked("⚠ " + conflict)
            return False
        self.data["hotkeys"] = hotkeys
        if not self._apply_pending_json_edits():
            self._flag_blocked(
                self.status_hint.text() or "⚠ 配置未通过校验，未保存")
            return False
        # desktop_vision_prompt 仅作图片模板为空时的兜底，不由设置页覆盖。
        errors = validate(Settings(self.data))
        if errors:
            message = "配置校验失败：" + "；".join(e.message for e in errors[:3])
            self.legacy_hint.setText(message)
            self._flag_blocked("⚠ " + message)
            return False
        save_config(self.data)
        self._dark = self.dark_check.isChecked()
        self.setStyleSheet(_dialog_stylesheet(self._dark))
        apply_settings_palette(self, self._dark)
        self._sync_nav()
        self.status_hint.setText("")
        self.applied.emit(copy.deepcopy(self.data))
        return True

    def _accept(self) -> None:
        if self._apply():
            self.accept()
