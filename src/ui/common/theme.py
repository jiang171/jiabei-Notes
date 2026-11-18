"""暖棕书卷风配色令牌与现代精致 QSS 样式模板（保持原主色调不变，强化层次、滚动条与微交互质感）。"""

from PySide6.QtGui import QColor

COLORS = {
    "bg_cream": "#FFF8EE",
    "bg_card": "#FFFDF9",
    "bg_hover": "#FFF2DF",
    "bg_pinned": "#FFF5E4",
    "sidebar_bg": "#EFE0CC",
    "primary": "#8B5A2B",
    "primary_hover": "#6F4E37",
    "accent": "#B87333",
    "accent_gold": "#C28A45",
    "danger": "#C95B42",
    "text_dark": "#4B3326",
    "text_body": "#5A3D2B",
    "text_muted": "#7A5A42",
    "text_placeholder": "#9A7A5F",
    "border_warm": "#D7C1A8",
}

CATEGORY_PALETTE = [
    "#596780",  # 石板灰蓝 · 全部
    "#168568",  # 翡翠绿 · 待办
    "#8054B8",  # 鸢尾紫 · 便签
    "#3478C3",  # 晴空蓝 · 工作
    "#C04B78",  # 玫瑰红 · 生活
    "#008A9B",  # 孔雀青
    "#6264C6",  # 靛蓝
    "#B34D9E",  # 兰花紫红
]


def category_color(value: str | None) -> QColor:
    """验证并统一分类强调色，避免无效色值传入绘制或 QSS。"""
    color = QColor(value if isinstance(value, str) and value else "#596780")
    return color if color.isValid() else QColor("#596780")


def category_pill_qss(value: str | None, selector: str = "QLabel") -> str:
    """分类胶囊共享浅底、细边与可读字色，展示、编辑及配色预览保持一致。"""
    accent = category_color(value)
    r, g, b = accent.red(), accent.green(), accent.blue()
    text = accent.darker(112)
    # 浅色自定义标签也保留足够深的字色。
    while 0.2126 * text.red() + 0.7152 * text.green() + 0.0722 * text.blue() > 115:
        text = text.darker(110)
    return f"""
        {selector} {{
            font-size: 11px;
            color: {text.name()};
            background-color: rgba({r}, {g}, {b}, 28);
            border: 1px solid rgba({r}, {g}, {b}, 65);
            border-radius: 9px;
            padding: 0 7px;
            font-family: 'Microsoft YaHei', sans-serif;
        }}
        {selector}:hover {{
            background-color: rgba({r}, {g}, {b}, 43);
            border-color: rgba({r}, {g}, {b}, 95);
        }}
    """


SCROLLBAR_WARM_QSS = """
    QScrollBar:vertical {
        background: transparent;
        width: 6px;
        margin: 4px 1px 4px 0px;
    }
    QScrollBar::handle:vertical {
        background: rgba(139, 90, 43, 0.24);
        min-height: 28px;
        border-radius: 3px;
    }
    QScrollBar::handle:vertical:hover {
        background: rgba(139, 90, 43, 0.45);
    }
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
        height: 0px;
        background: none;
    }
    QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {
        background: none;
    }
"""


def build_main_window_qss(bg_opacity: float = 0.84) -> str:
    sidebar_opacity = min(0.96, bg_opacity * 0.82)
    return f"""
        #centralWidget {{
            background: rgba(255, 248, 238, {bg_opacity:.2f});
            border-radius: 14px;
            border: 1px solid rgba(111, 78, 55, 0.22);
        }}
        #sidebar {{
            background: rgba(238, 220, 196, {sidebar_opacity:.2f});
            border-top-left-radius: 14px;
            border-bottom-left-radius: 14px;
            border-right: 1px solid rgba(111, 78, 55, 0.10);
        }}
        #titleBar {{
            background: transparent;
            border-top-right-radius: 14px;
        }}
        #contentArea {{
            background: transparent;
        }}
        QPushButton {{
            border: none;
            background: transparent;
            font-size: 13px;
            color: #5A3D2B;
            font-family: 'Microsoft YaHei', sans-serif;
        }}
        QPushButton:hover {{
            background-color: rgba(139, 90, 43, 0.10);
            border-radius: 6px;
        }}
        QSlider::groove:horizontal {{
            height: 4px;
            background: rgba(111, 78, 55, 0.16);
            border-radius: 2px;
        }}
        QSlider::handle:horizontal {{
            width: 12px;
            height: 12px;
            margin: -4px 0;
            background: #8B5A2B;
            border-radius: 6px;
        }}
        QSlider::sub-page:horizontal {{
            background: #C28A45;
            border-radius: 2px;
        }}
        {SCROLLBAR_WARM_QSS}
    """


COLLAPSED_CENTRAL_QSS = """
    #centralWidget {
        background: transparent;
        border-radius: 14px;
        border: none;
    }
"""

ALERT_SHAKE_QSS = """
    #centralWidget {
        background-color: rgba(196, 104, 68, 0.92);
        border: 2px solid #B87333;
        border-radius: 14px;
    }
"""

SLIDER_WARM_QSS = """
    QSlider::groove:horizontal {
        height: 4px;
        background: rgba(111, 78, 55, 0.16);
        border-radius: 2px;
    }
    QSlider::handle:horizontal {
        width: 14px;
        height: 14px;
        margin: -5px 0;
        background: #8B5A2B;
        border-radius: 7px;
    }
    QSlider::sub-page:horizontal {
        background: #C28A45;
        border-radius: 2px;
    }
"""

CONTEXT_MENU_QSS = """
    QMenu {
        background-color: #FFF8EE;
        border: 1px solid #D7C1A8;
        border-radius: 8px;
        padding: 5px;
        color: #4B3326;
        font-family: 'Microsoft YaHei', sans-serif;
        font-size: 12px;
    }
    QMenu::item {
        padding: 7px 20px 7px 14px;
        border-radius: 5px;
    }
    QMenu::item:selected {
        background-color: #F3E2CC;
        color: #4B3326;
    }
    QMenu::item:disabled {
        color: #B9A58F;
    }
    QMenu::separator {
        height: 1px;
        background: rgba(111, 78, 55, 0.12);
        margin: 4px 6px;
    }
"""

PRIMARY_BUTTON_QSS = """
    QPushButton {
        background-color: #8B5A2B;
        color: white;
        border: none;
        border-radius: 7px;
        font-size: 13px;
        font-weight: bold;
        padding: 0 16px;
        font-family: 'Microsoft YaHei', sans-serif;
    }
    QPushButton:hover {
        background-color: #6F4E37;
    }
    QPushButton:pressed {
        background-color: #5A3D2B;
    }
"""

SECONDARY_BUTTON_QSS = """
    QPushButton {
        background-color: transparent;
        color: #7A5A42;
        border: 1px solid #D7C1A8;
        border-radius: 7px;
        font-size: 13px;
        padding: 0 14px;
        font-family: 'Microsoft YaHei', sans-serif;
    }
    QPushButton:hover {
        background-color: #F3E2CC;
        border-color: #C28A45;
    }
"""
