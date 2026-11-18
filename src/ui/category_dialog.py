"""新建与编辑自定义分类无边框对话框。"""
from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ui.common.frameless import FramelessDialogBase
from ui.common.icons import svg_icon
from ui.common.theme import CATEGORY_PALETTE, PRIMARY_BUTTON_QSS, SECONDARY_BUTTON_QSS, category_pill_qss


class _ColorSwatchButton(QPushButton):
    """圆形调色盘色卡按钮。"""

    def __init__(self, hex_color: str, parent=None):
        super().__init__(parent)
        self.hex_color = hex_color
        self._selected = False
        self.setFixedSize(28, 28)
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip(hex_color)

    def set_selected(self, selected: bool) -> None:
        if self._selected != selected:
            self._selected = selected
            self.update()

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)

        center_rect = self.rect().adjusted(3, 3, -3, -3)
        if self._selected:
            outer_pen = QPen(QColor(self.hex_color), 2.0)
            painter.setPen(outer_pen)
            painter.setBrush(Qt.NoBrush)
            painter.drawEllipse(self.rect().adjusted(1, 1, -1, -1))
            center_rect = self.rect().adjusted(4, 4, -4, -4)
        elif self.underMouse():
            hover_pen = QPen(QColor(139, 90, 43, 90), 1.5)
            painter.setPen(hover_pen)
            painter.setBrush(Qt.NoBrush)
            painter.drawEllipse(self.rect().adjusted(1, 1, -1, -1))

        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(self.hex_color))
        painter.drawEllipse(center_rect)

        if self._selected:
            icon = svg_icon("check", "#FFFFFF", 14, stroke_width=2.6)
            pix = icon.pixmap(QSize(14, 14))
            x = (self.width() - 14) // 2
            y = (self.height() - 14) // 2
            painter.drawPixmap(x, y, pix)

        painter.end()


class CategoryDialog(FramelessDialogBase):
    """用于新建或编辑分类名称与配色的暖棕书卷风弹窗。"""

    def __init__(self, parent=None, category: dict | None = None):
        self._editing_category = category
        title = "编辑分类" if category else "新建分类"
        super().__init__(title_text=title, width=352, height=300, enable_acrylic=False, parent=parent)

        initial_color = (category or {}).get("color") or CATEGORY_PALETTE[0]
        self._selected_color = initial_color
        self._palette = list(CATEGORY_PALETTE)
        if all(c.lower() != initial_color.lower() for c in self._palette):
            self._palette[0] = initial_color

        self._swatch_buttons: list[_ColorSwatchButton] = []
        self._result_data: dict | None = None

        self._build_body()
        self._refresh_preview()

    def _build_body(self) -> None:
        body = QWidget()
        layout = QVBoxLayout(body)
        layout.setContentsMargins(20, 16, 20, 18)
        layout.setSpacing(14)

        # 分类名称输入行
        name_header = QHBoxLayout()
        name_label = QLabel("分类名称")
        name_label.setStyleSheet("font-size: 12px; font-weight: bold; color: #7A5A42;")
        self.char_count_label = QLabel("0 / 6")
        self.char_count_label.setStyleSheet("font-size: 11px; color: #9A7A5F;")
        name_header.addWidget(name_label)
        name_header.addStretch()
        name_header.addWidget(self.char_count_label)
        layout.addLayout(name_header)

        self.name_input = QLineEdit()
        self.name_input.setMaxLength(6)
        self.name_input.setPlaceholderText("请输入分类名（1~6 个字）")
        if self._editing_category:
            self.name_input.setText(self._editing_category.get("name", "")[:6])
        self.name_input.setFixedHeight(36)
        self.name_input.setStyleSheet("""
            QLineEdit {
                background-color: #FFFDF9;
                color: #4B3326;
                border: 1px solid #D7C1A8;
                border-radius: 8px;
                padding: 0 12px;
                font-size: 13px;
                font-family: 'Microsoft YaHei', sans-serif;
            }
            QLineEdit:focus {
                border: 1.5px solid #8B5A2B;
                background-color: #FFFFFF;
            }
        """)
        self.name_input.textChanged.connect(self._on_name_changed)
        self.name_input.returnPressed.connect(self._on_confirm)
        layout.addWidget(self.name_input)

        # 配色选择区
        palette_label = QLabel("精选配色")
        palette_label.setStyleSheet("font-size: 12px; font-weight: bold; color: #7A5A42;")
        layout.addWidget(palette_label)

        swatch_row = QHBoxLayout()
        swatch_row.setContentsMargins(0, 0, 0, 0)
        swatch_row.setSpacing(8)
        for hex_color in self._palette:
            btn = _ColorSwatchButton(hex_color, self)
            btn.set_selected(hex_color.lower() == self._selected_color.lower())
            btn.clicked.connect(lambda _checked=False, c=hex_color: self._select_color(c))
            self._swatch_buttons.append(btn)
            swatch_row.addWidget(btn)
        swatch_row.addStretch()
        layout.addLayout(swatch_row)

        # 实时胶囊预览行
        preview_box = QWidget()
        preview_box.setStyleSheet("""
            QWidget {
                background-color: rgba(239, 224, 204, 0.45);
                border: 1px solid rgba(139, 90, 43, 0.14);
                border-radius: 9px;
            }
        """)
        preview_layout = QHBoxLayout(preview_box)
        preview_layout.setContentsMargins(12, 8, 12, 8)
        preview_layout.setSpacing(10)

        preview_hint = QLabel("胶囊预览")
        preview_hint.setStyleSheet("font-size: 12px; color: #7A5A42; background: transparent; border: none;")
        preview_layout.addWidget(preview_hint)
        preview_layout.addStretch()

        self.preview_pill = QLabel()
        self.preview_pill.setFixedHeight(22)
        self.preview_pill.setAlignment(Qt.AlignCenter)
        preview_layout.addWidget(self.preview_pill)

        layout.addWidget(preview_box)
        layout.addStretch()

        # 底部操作按钮
        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)
        btn_row.addStretch()

        self.cancel_btn = QPushButton("取消")
        self.cancel_btn.setFixedHeight(32)
        self.cancel_btn.setCursor(Qt.PointingHandCursor)
        self.cancel_btn.setStyleSheet(SECONDARY_BUTTON_QSS)
        self.cancel_btn.clicked.connect(self.reject)

        self.save_btn = QPushButton("保存")
        self.save_btn.setFixedHeight(32)
        self.save_btn.setCursor(Qt.PointingHandCursor)
        self.save_btn.setStyleSheet(
            PRIMARY_BUTTON_QSS
            + """
            QPushButton:disabled {
                background-color: #D7C1A8;
                color: rgba(255, 255, 255, 0.8);
            }
            """
        )
        self.save_btn.clicked.connect(self._on_confirm)

        btn_row.addWidget(self.cancel_btn)
        btn_row.addWidget(self.save_btn)
        layout.addLayout(btn_row)

        self.container_layout.addWidget(body)
        self._on_name_changed(self.name_input.text())
        self.name_input.setFocus()

    def _on_name_changed(self, text: str) -> None:
        clean = text.strip()
        self.char_count_label.setText(f"{len(clean)} / 6")
        self.save_btn.setEnabled(1 <= len(clean) <= 6)
        self._refresh_preview()

    def _select_color(self, hex_color: str) -> None:
        self._selected_color = hex_color
        for btn in self._swatch_buttons:
            btn.set_selected(btn.hex_color.lower() == hex_color.lower())
        self._refresh_preview()

    def _refresh_preview(self) -> None:
        display_name = self.name_input.text().strip() or "示例分类"
        self.preview_pill.setText(display_name)
        self.preview_pill.setStyleSheet(category_pill_qss(self._selected_color))

    def _on_confirm(self) -> None:
        name = self.name_input.text().strip()
        if not (1 <= len(name) <= 6):
            return
        icon = (self._editing_category or {}).get("icon") or "tag"
        self._result_data = {
            "name": name,
            "color": self._selected_color,
            "icon": icon,
        }
        self.accept()

    def get_result(self) -> dict | None:
        return self._result_data
