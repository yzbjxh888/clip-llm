"""设置窗口的视觉皮肤：顶部通栏、左侧中文目录与 HTML 参考图的配色。

本模块只负责 UI 外观与导航控件，不读写配置、不触碰任何设置页的业务逻辑。
原有 ``SettingsDialog`` 的 9 个页签、控件名、信号、校验与保存链路全部保留。
"""
from __future__ import annotations

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPalette, QPen
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem,
    QScrollArea, QSizePolicy, QToolButton, QVBoxLayout, QWidget,
)

from .theme_tokens import (
    _CHECK_OFF, _CHECK_ON, _qss_url, FONT_BODY, TYPO_BODY_MD, TYPO_BODY_SM,
    TYPO_HEADLINE_LG, TYPO_HEADLINE_MD, TYPO_LABEL_SM, tokens,
)

# 9 个页签的中文显示名与说明，顺序与 SettingsDialog 的 tabs 一致。
SECTIONS: tuple[tuple[str, str], ...] = (
    ("外观", "主题、字号、窗口行为与菜单显示"),
    ("拦截", "硬拦截规则与决策模型配置"),
    ("提示词模板", "文本模板与图片模板"),
    ("查询方式", "按模板分组的查询方式"),
    ("其他视角", "通用解读角度"),
    ("搜索", "搜索源与搜索行为"),
    ("模型与图片", "文本模型、决策模型与视觉模型"),
    ("知识库", "本地笔记存储"),
    ("行为", "快捷键、阈值与派生规则"),
)


def skin_tokens(dark: bool = False) -> dict[str, str]:
    """直接复用初判界面的主题 token，保证设置窗口与主视觉一致。"""
    t = tokens(dark)
    return {
        "bg": t["background"],
        "card": t["surface"],
        "subtle": t["surface_low"],
        "hover": t["chip"],
        "ink": t["text"],
        "ink2": t["text"],
        "muted": t["text_variant"],
        "line": t["outline"],
        "line_subtle": t["outline"],
        "accent": t["primary"],
        "accent_soft": t["primary_fixed"],
        "accent_border": t["outline_strong"],
        "redact_bg": t["error_container"],
        "redact_text": t["error"],
        "redact_border": t["outline"],
        "font_sans": FONT_BODY,
        "font_mono": '"JetBrains Mono", Menlo, Consolas, monospace',
    }


def build_section_badges(data: dict) -> list[str]:
    """按当前草稿计算左侧目录的数量胶囊，全部使用中文分区顺序。"""
    rules = (data.get("policy") or {}).get("rules") or {}
    routes = data.get("routes") or {}
    intents = data.get("intents") or []
    views = (data.get("other_views") or {}).get("items") or []
    providers = data.get("search_providers") or []
    return [
        "",
        str(len(rules)),
        str(len(routes)),
        str(len(intents)),
        str(len(views)),
        str(len(providers)),
        "",
        "",
        "",
    ]


def build_settings_skin_qss(dark: bool = False) -> str:
    """生成叠加在原有 build_qss/settings_qss 之上的设置专用 QSS。"""
    s = skin_tokens(dark)
    return f"""
/* 设置窗口专用皮肤：直接复用初判界面的主题色与字阶。 */
QDialog#settingsDialog {{ background:{s['bg']}; color:{s['ink']};
  font-family:{s['font_sans']}; font-size:{TYPO_BODY_MD[0]}px; }}
QWidget#settingsRoot {{ background:{s['bg']}; }}
/* 除大标题外，界面文字统一使用同一字阶 */
QLabel, QCheckBox, QRadioButton, QPushButton, QToolButton, QLineEdit,
QComboBox, QSpinBox, QPlainTextEdit, QKeySequenceEdit, QTreeWidget,
QTableWidget, QListWidget {{ font-size:{TYPO_BODY_SM[0]}px; }}

/* 顶部通栏：与内容同一连续表面，只用一条分隔线 */
QFrame#settingsHeader {{ background:transparent; border-bottom:none; }}
QLabel#settingsTitle {{ color:{s['ink']}; font-size:{TYPO_HEADLINE_LG[0]}px;
  font-weight:600; }}
QLabel#settingsVersion {{ color:{s['accent']};
  background:{s['accent_soft']}; border:1px solid {s['accent_border']};
  border-radius:999px; padding:2px 9px;
  font-family:{s['font_mono']}; font-size:{TYPO_LABEL_SM[0]}px;
  font-weight:600; }}
QLabel#settingsMeta {{ color:{s['muted']}; font-size:{TYPO_BODY_SM[0]}px; }}
QFrame#settingsSearchBox {{ background:{s['subtle']};
  border:none; border-radius:8px; }}
QFrame#settingsSearchBox:focus-within {{ background:{s['card']};
  border:1px solid {s['line']}; }}
QLineEdit#settingsSearch {{ background:transparent; border:none;
  padding:0; min-height:28px; color:{s['ink']};
  font-size:{TYPO_BODY_SM[0]}px; }}
QToolButton#settingsSearchClear {{ background:transparent; border:none;
  color:{s['muted']}; font-size:16px; padding:0 6px; }}
QToolButton#settingsSearchClear:hover {{ color:{s['ink']};
  background:{s['hover']}; border-radius:4px; }}

/* 左侧中文目录：无外框，选中态只换底色 */
QListWidget#settingsNav {{ background:{s['subtle']}; border:none;
  border-radius:10px; padding:6px; }}
QListWidget#settingsNav::item {{ border:none; border-radius:6px; padding:0; }}
QListWidget#settingsNav::item:selected {{ background:{s['hover']}; }}
QListWidget#settingsNav::item:hover {{ background:{s['hover']}; }}
QWidget#settingsNavItem {{ background:transparent; }}
QLabel#settingsNavLabel {{ color:{s['ink2']};
  font-size:{TYPO_BODY_SM[0]}px; font-weight:500; padding:7px 9px; }}
QLabel#settingsNavLabel[active="true"] {{ color:{s['ink']};
  font-weight:700; }}
QLabel#settingsNavBadge {{ color:{s['muted']}; background:transparent;
  border:none; padding:1px 6px;
  font-family:{s['font_mono']}; font-size:{TYPO_BODY_SM[0]}px; }}
QLabel#settingsNavBadge[active="true"] {{ color:{s['muted']};
  background:transparent; border:none; }}

/* 内容区：页签条隐藏，只显示当前页 */
QTabWidget#settingsTabs {{ background:transparent; border:none; }}
QTabWidget#settingsTabs::pane {{ background:transparent; border:none; }}
QScrollArea {{ background:transparent; border:none; }}
QWidget#settingsViewport {{ background:transparent; }}
QWidget#settingsSectionCard {{ background:transparent; border:none; }}
QFrame#settingsSectionHeader {{ background:transparent; border:none; }}
QLabel#settingsSectionTitle {{ color:{s['ink']};
  font-size:{TYPO_HEADLINE_LG[0]}px; font-weight:700; }}
QLabel#settingsSectionDesc {{ color:{s['muted']};
  font-size:{TYPO_BODY_SM[0]}px; }}
QLabel#settingsGroupTitle {{ color:{s['muted']};
  font-size:{TYPO_BODY_SM[0]}px; font-weight:600;
  padding-top:6px; }}

/* 分区标题与说明 */
QLabel#section {{ color:{s['ink']};
  font-size:{TYPO_HEADLINE_MD[0]}px; font-weight:700; }}
QLabel#sectionHint {{ color:{s['muted']}; font-size:{TYPO_BODY_SM[0]}px; }}
QLabel#statusHint {{ color:{s['muted']}; background:transparent;
  border:none; padding:0; font-size:{TYPO_BODY_SM[0]}px; }}
QLabel#statusHint[tone="error"] {{ color:{s['redact_text']};
  background:{s['redact_bg']}; border:2px solid {s['redact_border']};
  border-radius:8px; padding:8px 12px;
  font-size:{TYPO_BODY_MD[0]}px; font-weight:700;
  min-height:34px; }}

/* 输入控件：细边框浅底卡片，聚焦显示蓝色强调 */
QLineEdit, QComboBox, QSpinBox, QKeySequenceEdit {{
  background:{s['subtle']}; border:1px solid transparent;
  border-radius:6px; color:{s['ink']}; padding:3px 8px;
  min-height:26px; max-height:28px;
  selection-background-color:{s['accent_soft']}; }}
QPlainTextEdit {{ background:{s['subtle']}; border:1px solid transparent;
  border-radius:6px; color:{s['ink']}; padding:6px 8px;
  selection-background-color:{s['accent_soft']}; }}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QPlainTextEdit:focus,
QKeySequenceEdit:focus {{ border-color:{s['accent']}; background:{s['card']}; }}
QSpinBox::up-button, QSpinBox::down-button {{ width:0; height:0;
  border:none; background:transparent; }}
QComboBox::drop-down {{ border:none; width:20px; }}

/* 勾选框继续使用项目自带的对钩图标，保证原生状态可辨 */
QCheckBox {{ background:transparent; border:none; color:{s['ink']};
  min-height:22px; }}
QCheckBox::indicator {{ width:16px; height:16px; border-radius:4px; }}
QCheckBox::indicator:unchecked {{ image:url({_qss_url(_CHECK_OFF)}); }}
QCheckBox::indicator:checked {{ image:url({_qss_url(_CHECK_ON)}); }}
QListWidget::indicator, QTreeWidget::indicator, QTableWidget::indicator {{
  width:16px; height:16px; }}
QListWidget::indicator:unchecked, QTreeWidget::indicator:unchecked,
QTableWidget::indicator:unchecked {{ image:url({_qss_url(_CHECK_OFF)}); }}
QListWidget::indicator:checked, QTreeWidget::indicator:checked,
QTableWidget::indicator:checked {{ image:url({_qss_url(_CHECK_ON)}); }}

/* 通用按钮：普通文字按钮，只有悬停才出现底色 */
QPushButton {{ background:transparent; border:none;
  border-radius:6px; padding:6px 10px; color:{s['ink2']}; }}
QPushButton:hover {{ background:{s['hover']}; color:{s['ink']}; }}

/* 底部操作栏：四枚纯图标按钮，无边框、无底色，靠 tooltip 说明 */
QFrame#settingsFooter {{ background:{s['card']};
  border-top:1px solid {s['line']}; }}
QDialogButtonBox QPushButton {{ background:transparent; border:none;
  border-radius:6px; padding:0; min-width:36px; min-height:32px;
  color:{s['ink']}; }}
QDialogButtonBox QPushButton:hover {{ background:transparent;
  border:none; }}
QDialogButtonBox QPushButton#settingsOk {{ background:transparent;
  border:none; color:{s['ink']}; }}
QDialogButtonBox QPushButton#settingsOk:hover {{ background:transparent; }}

/* 表格 / 树：淡分隔线、hover 浅蓝底、选中蓝底 */
QHeaderView::section {{ background:{s['subtle']}; color:{s['muted']};
  border:none; border-bottom:1px solid {s['line']};
  padding:7px 10px; font-size:{TYPO_LABEL_SM[0]}px; font-weight:600; }}
QTreeWidget, QTableWidget {{ background:transparent; border:none; outline:none; }}
QTreeWidget::item, QTableWidget::item {{ border:none;
  border-bottom:1px solid {s['line_subtle']}; padding:6px 10px; }}
QTreeWidget::item:hover, QTableWidget::item:hover,
QListWidget::item:hover {{ background:{s['hover']}; }}
QTreeWidget::item:selected, QTableWidget::item:selected,
QListWidget::item:selected {{ background:{s['accent_soft']}; color:{s['ink']}; }}

/* 拦截规则：连续表面的列表行，锁定态仍带「固定」标签 */
QFrame#policyCard, QFrame#policyCardLocked {{ background:transparent;
  border:none; border-bottom:1px solid {s['line_subtle']}; }}
QFrame#policyCard:hover {{ background:{s['hover']}; }}
QFrame#policyCardLocked:hover {{ background:{s['hover']}; }}
QFrame#policyCard:focus {{ background:{s['hover']}; }}
QFrame#policyCard[selected="true"], QFrame#policyCardLocked[selected="true"] {{
  background:{s['accent_soft']}; }}
QFrame#policyCardLocked {{ background:transparent; }}
QLabel#policyDetail {{ color:{s['muted']}; font-size:{TYPO_LABEL_SM[0]}px; }}
QLabel#policyLockedBadge {{ color:{s['muted']};
  font-size:{TYPO_LABEL_SM[0]}px; }}
QCheckBox#policyToggle {{ min-height:24px; }}

"""


class SearchIcon(QWidget):
    """顶部搜索框的放大镜图标：线条风格与主窗口工具栏图标一致。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("settingsSearchIcon")
        self.setFixedSize(18, 18)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        color = self.palette().color(QPalette.Text)
        painter.setPen(QPen(color, 1.8, Qt.SolidLine, Qt.RoundCap))
        painter.setBrush(Qt.NoBrush)
        painter.drawEllipse(2, 2, 10, 10)
        painter.drawLine(10, 10, 16, 16)
        painter.end()


class NavIcon(QWidget):
    """侧栏的线性小图标：只表达分区含义，不用颜色装饰。"""

    def __init__(self, kind: int, parent=None):
        super().__init__(parent)
        self.kind = int(kind)
        self.setFixedSize(18, 18)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(QPen(
            QColor(self.palette().color(QPalette.Text)), 1.4,
            Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        painter.setBrush(Qt.NoBrush)
        k = self.kind
        if k == 0:                      # 外观：太阳
            painter.drawEllipse(6, 6, 6, 6)
            for x1, y1, x2, y2 in ((9, 1, 9, 3), (9, 15, 9, 17),
                                   (1, 9, 3, 9), (15, 9, 17, 9),
                                   (3.4, 3.4, 4.8, 4.8),
                                   (13.2, 13.2, 14.6, 14.6),
                                   (14.6, 3.4, 13.2, 4.8),
                                   (4.8, 13.2, 3.4, 14.6)):
                painter.drawLine(x1, y1, x2, y2)
        elif k == 1:                    # 拦截：盾牌
            painter.drawLine(9, 2, 15, 4.5)
            painter.drawLine(15, 4.5, 15, 10)
            painter.drawLine(15, 10, 9, 16)
            painter.drawLine(9, 16, 3, 10)
            painter.drawLine(3, 10, 3, 4.5)
            painter.drawLine(3, 4.5, 9, 2)
        elif k == 2:                    # 模板：文档
            painter.drawRect(4, 2, 10, 14)
            for y in (6, 9, 12):
                painter.drawLine(6.5, y, 11.5, y)
        elif k == 3:                    # 查询方式：列表
            for y in (4, 9, 14):
                painter.drawEllipse(2, y - 1, 2, 2)
                painter.drawLine(6, y, 16, y)
        elif k == 4:                    # 其他视角：眼睛
            painter.drawEllipse(1, 5, 16, 8)
            painter.drawEllipse(6.5, 7, 5, 5)
        elif k == 5:                    # 搜索：放大镜
            painter.drawEllipse(2, 2, 10, 10)
            painter.drawLine(10, 10, 16, 16)
        elif k == 6:                    # 模型：芯片
            painter.drawRect(5, 5, 8, 8)
            for offset in (7, 11):
                painter.drawLine(offset, 1, offset, 5)
                painter.drawLine(offset, 13, offset, 17)
                painter.drawLine(1, offset, 5, offset)
                painter.drawLine(13, offset, 17, offset)
        elif k == 7:                    # 知识库：书
            painter.drawLine(9, 4, 9, 16)
            painter.drawLine(2, 4, 7, 5)
            painter.drawLine(7, 5, 7, 16)
            painter.drawLine(2, 4, 2, 14)
            painter.drawLine(2, 14, 7, 16)
            painter.drawLine(16, 4, 11, 5)
            painter.drawLine(11, 5, 11, 16)
            painter.drawLine(16, 4, 16, 14)
            painter.drawLine(16, 14, 11, 16)
        else:                           # 行为：滑杆
            for y, x in ((5, 12), (9, 6), (13, 14)):
                painter.drawLine(2, y, 16, y)
                painter.drawEllipse(x - 2, y - 2, 4, 4)
        painter.end()


class _NavItemWidget(QWidget):
    """目录项：图标 + 中文名称 + 右侧数量。"""

    def __init__(self, title: str, badge: str, kind: int = 0, parent=None):
        super().__init__(parent)
        self.setObjectName("settingsNavItem")
        layout = QHBoxLayout(self)
        layout.setContentsMargins(6, 0, 4, 0)
        layout.setSpacing(6)
        self.setFixedHeight(34)
        self.icon = NavIcon(kind)
        self.label = QLabel(title)
        self.label.setObjectName("settingsNavLabel")
        self.label.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        self.badge = QLabel(badge)
        self.badge.setObjectName("settingsNavBadge")
        self.badge.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.badge.setMinimumWidth(22)
        self.badge.setVisible(bool(badge))
        layout.addWidget(self.icon, 0)
        layout.addWidget(self.label, 1)
        layout.addWidget(self.badge, 0)
        self.set_active(False)

    def set_active(self, active: bool) -> None:
        value = "true" if active else "false"
        for widget in (self, self.label, self.badge):
            widget.setProperty("active", value)
            widget.style().unpolish(widget)
            widget.style().polish(widget)


class SectionNav(QListWidget):
    """左侧固定目录：点击切换页签，数量随草稿变化。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("settingsNav")
        self.setFixedWidth(200)
        self.setFrameShape(QFrame.NoFrame)
        self.setSelectionMode(QListWidget.SingleSelection)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setSpacing(2)
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        self.set_sections(SECTIONS, [""] * len(SECTIONS))

    def set_sections(self, sections, badges) -> None:
        self.blockSignals(True)
        self.clear()
        for index, (title, _) in enumerate(sections):
            widget = _NavItemWidget(
                title, badges[index] if index < len(badges) else "", index)
            item = QListWidgetItem()
            hint = widget.sizeHint()
            item.setSizeHint(QSize(max(180, hint.width()), 34))
            item.setData(Qt.UserRole, index)
            self.addItem(item)
            self.setItemWidget(item, widget)
        self.blockSignals(False)
        self.setFixedHeight(
            self.count() * 34 + max(0, self.count() - 1) * 2 + 30)

    def minimumSizeHint(self) -> QSize:
        return QSize(180, 120)

    def refresh_badges(self, badges) -> None:
        for index in range(self.count()):
            item = self.item(index)
            widget = self.itemWidget(item)
            if isinstance(widget, _NavItemWidget):
                text = badges[index] if index < len(badges) else ""
                widget.badge.setText(text)
                widget.badge.setVisible(bool(text))

    def set_active(self, index: int) -> None:
        if not 0 <= index < self.count():
            return
        self.blockSignals(True)
        self.setCurrentRow(index)
        self.blockSignals(False)
        for row in range(self.count()):
            widget = self.itemWidget(self.item(row))
            if isinstance(widget, _NavItemWidget):
                widget.set_active(row == index)


class SectionHeaderCard(QFrame):
    """分区标题行：序号 + 中文标题 + 说明，不包卡片。"""

    def __init__(self, title: str, description: str, parent=None):
        super().__init__(parent)
        self.setObjectName("settingsSectionHeader")
        layout = QHBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 4)
        layout.setSpacing(8)
        title_label = QLabel(title)
        title_label.setObjectName("settingsSectionTitle")
        desc_label = QLabel(description)
        desc_label.setObjectName("settingsSectionDesc")
        desc_label.setWordWrap(True)
        layout.addWidget(title_label)
        layout.addWidget(desc_label, 1)


class SettingsScrollArea(QScrollArea):
    """页签宿主：外层放标题行，内容过长时只在内容区纵向滚动。

    对外 ``widget()`` 返回原设置页，既有测试读取页内 layout 不受影响。
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self._page = None

    def set_page(self, page: QWidget, header: QWidget) -> None:
        self._page = page
        container = QWidget()
        container.setObjectName("settingsSectionCard")
        layout = QVBoxLayout(container)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(header)
        layout.addWidget(page, 1)
        # 让容器至少能容纳页内控件，否则 widgetResizable 会把内容压扁而不滚动。
        container.setMinimumHeight(
            header.sizeHint().height() + max(
                page.sizeHint().height(), page.minimumSizeHint().height()) + 12)
        super().setWidget(container)

    def widget(self) -> QWidget:
        return self._page if self._page is not None else super().widget()

    def minimumSizeHint(self) -> QSize:
        # 内容再长也允许滚动区收缩，避免把整个对话框撑得比屏幕还大。
        return QSize(160, 80)


class StatusLabel(QLabel):
    """状态标签：无内容隐藏；错误才用红色，普通提示保持中性。"""

    textChanged = Signal(str)

    def setText(self, text: str) -> None:
        super().setText(text)
        tone = "error" if str(text).startswith("⚠") else "info"
        self.setProperty("tone", tone)
        self.style().unpolish(self)
        self.style().polish(self)
        self.textChanged.emit(text)


class SettingsHeader(QFrame):
    """顶部通栏：标题、版本、说明与搜索框。"""

    searchChanged = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("settingsHeader")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(16, 10, 16, 8)
        outer.setSpacing(6)

        row = QHBoxLayout()
        row.setSpacing(16)
        title_box = QVBoxLayout()
        title_box.setSpacing(4)
        title_row = QHBoxLayout()
        title_row.setSpacing(10)
        self.title = QLabel("clip-llm02 设置")
        self.title.setObjectName("settingsTitle")
        self.title.setToolTip("配置仅在本地保存，密钥已打码")
        self.version = QLabel("意图 v5")
        self.version.setObjectName("settingsVersion")
        self.version.setVisible(False)
        title_row.addWidget(self.title)
        title_row.addWidget(self.version)
        title_row.addStretch(1)
        title_box.addLayout(title_row)
        self.meta = QLabel("配置仅在本地保存，密钥已打码")
        self.meta.setObjectName("settingsMeta")
        self.meta.setVisible(False)
        row.addLayout(title_box, 1)

        search_box = QFrame()
        search_box.setObjectName("settingsSearchBox")
        search_layout = QHBoxLayout(search_box)
        search_layout.setContentsMargins(9, 4, 4, 4)
        search_layout.setSpacing(4)
        search_layout.addWidget(SearchIcon())
        self.search = QLineEdit()
        self.search.setObjectName("settingsSearch")
        self.search.setPlaceholderText("搜索设置项…")
        self.search.setClearButtonEnabled(False)
        self.clear_button = QToolButton()
        self.clear_button.setObjectName("settingsSearchClear")
        self.clear_button.setText("×")
        self.clear_button.setToolTip("清空搜索")
        self.clear_button.setVisible(False)
        search_layout.addWidget(self.search, 1)
        search_layout.addWidget(self.clear_button)
        row.addWidget(search_box, 0)
        outer.addLayout(row)

        self.search.textChanged.connect(self._on_search)
        self.clear_button.clicked.connect(self._clear_search)

    def _on_search(self, text: str) -> None:
        self.clear_button.setVisible(bool(text))
        self.searchChanged.emit(text)

    def _clear_search(self) -> None:
        self.search.clear()
        self.search.setFocus()
