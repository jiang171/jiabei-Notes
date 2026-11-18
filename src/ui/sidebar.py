"""左侧分类侧边栏组件（支持未完成计数微标、新建入口与完整右键分类管理菜单）。"""
from PySide6.QtCore import QEasingCurve, QRectF, QSize, Qt, Signal, QVariantAnimation
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter
from PySide6.QtWidgets import QLabel, QMenu, QPushButton, QScrollArea, QVBoxLayout, QWidget

from ui.common.frameless import create_horizontal_separator
from ui.common.icons import svg_icon
from ui.common.theme import CONTEXT_MENU_QSS, SCROLLBAR_WARM_QSS, category_color

BUILTIN_CATEGORY_IDS = frozenset({"default", "todo", "note", "work", "life"})


class CategoryButton(QPushButton):
    """单个分类导航按钮（自绘选中高亮态与右侧未完成任务计数微标）。"""

    def __init__(
        self,
        category: dict,
        count: int = 0,
        can_move_up: bool = True,
        can_move_down: bool = True,
        parent=None,
        on_edit=None,
        on_move=None,
        on_delete=None,
    ):
        super().__init__(parent)
        self.category = category
        self._count = max(0, int(count or 0))
        self._selected = False
        self._selection_progress = 0.0
        self._selection_animation = QVariantAnimation(self)
        self._selection_animation.setDuration(160)
        self._selection_animation.setEasingCurve(QEasingCurve.OutCubic)
        self._selection_animation.valueChanged.connect(self._set_selection_progress)
        self._can_move_up = can_move_up
        self._can_move_down = can_move_down
        self.on_edit = on_edit
        self.on_move = on_move
        self.on_delete = on_delete
        self._setup_ui()

    def _setup_ui(self) -> None:
        self.setFixedHeight(36)
        self.setCursor(Qt.PointingHandCursor)
        name = self.category.get("name", "")
        self.setText(name)
        if len(name) > 4:
            self.setToolTip(name)
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.customContextMenuRequested.connect(self._show_context_menu)

    def set_count(self, count: int) -> None:
        new_count = max(0, int(count or 0))
        if self._count != new_count:
            self._count = new_count
            self.update()

    def update_style(self, selected: bool = False) -> None:
        selected = bool(selected)
        if self._selected == selected:
            return
        self._selected = selected
        self._selection_animation.stop()
        end = 1.0 if selected else 0.0
        if self.isVisible():
            self._selection_animation.setStartValue(self._selection_progress)
            self._selection_animation.setEndValue(end)
            self._selection_animation.start()
        else:
            self._set_selection_progress(end)

    def _set_selection_progress(self, value: float) -> None:
        self._selection_progress = float(value)
        self.update()

    def enterEvent(self, event):
        super().enterEvent(event)
        self.update()

    def leaveEvent(self, event):
        super().leaveEvent(event)
        self.update()

    def _show_context_menu(self, pos) -> None:
        cid = self.category.get("id")
        if cid == "default":
            return

        menu = QMenu(self)
        menu.setStyleSheet(CONTEXT_MENU_QSS)

        up_action = menu.addAction(svg_icon("arrow-up", "#7A5A42", 14), "上移")
        up_action.setEnabled(self._can_move_up)
        up_action.triggered.connect(lambda: self.on_move and self.on_move(self.category, -1))

        down_action = menu.addAction(svg_icon("arrow-down", "#7A5A42", 14), "下移")
        down_action.setEnabled(self._can_move_down)
        down_action.triggered.connect(lambda: self.on_move and self.on_move(self.category, 1))

        menu.addSeparator()

        edit_action = menu.addAction(svg_icon("edit", "#7A5A42", 14), "编辑分类")
        edit_action.triggered.connect(lambda: self.on_edit and self.on_edit(self.category))

        if cid not in BUILTIN_CATEGORY_IDS:
            menu.addSeparator()
            delete_action = menu.addAction(svg_icon("trash", "#C95B42", 14), "删除分类")
            delete_action.triggered.connect(lambda: self.on_delete and self.on_delete(self.category))

        menu.exec(self.mapToGlobal(pos))

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)

        rect = QRectF(self.rect()).adjusted(1.0, 1.0, -1.0, -1.0)
        accent = category_color(self.category.get("color"))
        progress = self._selection_progress

        # 选中底色使用独立的较高不透明度，与侧栏背景拉开层次。
        if progress > 0.0 or self.underMouse():
            fill = QColor(accent)
            fill.setAlpha(round(72 * progress) + (10 if self.underMouse() else 0))
            painter.setPen(Qt.NoPen)
            painter.setBrush(fill)
            painter.drawRoundedRect(rect, 8.0, 8.0)

        left_x = 9
        badge_reserve = 0
        if self._count > 0:
            count_text = "99+" if self._count > 99 else str(self._count)
            badge_font = QFont("Microsoft YaHei")
            badge_font.setPixelSize(10)
            badge_font.setBold(True)
            badge_w = max(16, QFontMetrics(badge_font).horizontalAdvance(count_text) + 6)
            badge_rect = QRectF(self.width() - badge_w - 5, 6, badge_w, 17)
            painter.setFont(badge_font)
            if progress > 0.0:
                badge_fill = QColor(accent)
                badge_fill.setAlpha(round(28 * progress))
                painter.setPen(Qt.NoPen)
                painter.setBrush(badge_fill)
                painter.drawRoundedRect(badge_rect, 7.5, 7.5)
            painter.setPen(accent.darker(120) if self._selected else QColor("#9A7A5F"))
            painter.drawText(badge_rect, Qt.AlignCenter, count_text)
            badge_reserve = int(badge_w) + 4

        # 固定文字和计数位置，切换选中态不引发布局跳动。
        text_font = QFont("Microsoft YaHei")
        text_font.setPixelSize(13)
        text_font.setBold(self._selected)
        painter.setFont(text_font)
        painter.setPen(QColor("#4B3326"))
        avail_w = max(0, self.width() - left_x - 5 - badge_reserve)
        metrics = QFontMetrics(text_font)
        elided_name = metrics.elidedText(self.category.get("name", ""), Qt.ElideRight, avail_w)
        text_rect = QRectF(left_x, 2, avail_w, self.height() - 10)
        painter.drawText(text_rect, Qt.AlignVCenter | Qt.AlignLeft, elided_name)

        # 细短线 12 × 2 px；选中后平滑延伸至文字宽度并增厚为 4 px。
        line_max_w = min(avail_w, max(12, metrics.horizontalAdvance(elided_name)))
        line_w = min(avail_w, 12 + (line_max_w - 12) * progress)
        line_h = 2 + 2 * progress
        line_color = QColor(accent)
        line_color.setAlpha(round(170 + 85 * progress))
        painter.setPen(Qt.NoPen)
        painter.setBrush(line_color)
        painter.drawRoundedRect(
            QRectF(left_x, self.height() - 7 - line_h / 2, line_w, line_h),
            line_h / 2,
            line_h / 2,
        )

        painter.end()


class CategorySidebar(QWidget):
    """主窗口左侧分类导航栏（82px 紧凑宽幅，支持计数微标、排序编辑与快速新建）。"""

    category_selected = Signal(dict)
    category_create_requested = Signal()
    category_edit_requested = Signal(dict)
    category_move_requested = Signal(dict, int)
    category_delete_requested = Signal(dict)
    settings_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("sidebar")
        self.setFixedWidth(78)
        self.category_buttons: dict[str, CategoryButton] = {}
        self.add_category_btn: QPushButton | None = None
        self._setup_ui()

    def _setup_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(5, 10, 5, 10)
        layout.setSpacing(3)

        self.logo_label = QLabel()
        self.logo_label.setPixmap(svg_icon("memo", "#8B5A2B", 26).pixmap(26, 26))
        self.logo_label.setAlignment(Qt.AlignCenter)
        self.logo_label.setStyleSheet("padding: 8px 0; background: transparent;")
        self.logo_label.setToolTip("加贝备忘录")
        layout.addWidget(self.logo_label)

        layout.addWidget(create_horizontal_separator("4px 2px"))

        self.category_scroll = QScrollArea()
        self.category_scroll.setWidgetResizable(True)
        self.category_scroll.setStyleSheet(f"QScrollArea {{ background: transparent; border: none; }} {SCROLLBAR_WARM_QSS}")
        self.category_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.category_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)

        self.category_widget = QWidget()
        self.category_widget.setStyleSheet("background: transparent;")
        self.category_layout = QVBoxLayout(self.category_widget)
        self.category_layout.setAlignment(Qt.AlignTop)
        self.category_layout.setContentsMargins(0, 2, 0, 4)
        self.category_layout.setSpacing(3)
        self.category_scroll.setWidget(self.category_widget)
        layout.addWidget(self.category_scroll, 1)

        layout.addWidget(create_horizontal_separator("2px 2px"))

        self.settings_btn = QPushButton()
        self.settings_btn.setIcon(svg_icon("settings", "#7A5A42", 20))
        self.settings_btn.setIconSize(QSize(20, 20))
        self.settings_btn.setFixedSize(56, 34)
        self.settings_btn.setCursor(Qt.PointingHandCursor)
        self.settings_btn.setToolTip("设置")
        self.settings_btn.setStyleSheet("""
            QPushButton {
                background-color: transparent;
                color: #6F4E37;
                border: none;
                border-radius: 8px;
                padding: 0;
            }
            QPushButton:hover {
                background-color: rgba(139, 90, 43, 0.12);
            }
        """)
        self.settings_btn.clicked.connect(self.settings_requested.emit)
        layout.addWidget(self.settings_btn, alignment=Qt.AlignCenter)

    def render_categories(
        self,
        categories: list[dict],
        current_category_id: str,
        counts: dict[str, int] | None = None,
    ) -> None:
        while self.category_layout.count():
            item = self.category_layout.takeAt(0)
            w = item.widget()
            if w is not None:
                w.hide()
                w.setParent(None)
                w.deleteLater()

        counts_map = counts or {}
        self.category_buttons = {}

        non_default_indices = [i for i, c in enumerate(categories) if c.get("id") != "default"]
        first_movable_idx = non_default_indices[0] if non_default_indices else -1
        last_movable_idx = non_default_indices[-1] if non_default_indices else -1

        for idx, category in enumerate(categories):
            cid = category.get("id", "")
            can_up = cid != "default" and idx > first_movable_idx
            can_down = cid != "default" and idx < last_movable_idx
            btn = CategoryButton(
                category,
                count=counts_map.get(cid, 0),
                can_move_up=can_up,
                can_move_down=can_down,
                on_edit=self.category_edit_requested.emit,
                on_move=self.category_move_requested.emit,
                on_delete=self.category_delete_requested.emit,
            )
            btn.clicked.connect(lambda _checked=False, c=category: self.category_selected.emit(c))
            self.category_buttons[cid] = btn
            self.category_layout.addWidget(btn)

        # 末尾轻巧「+ 新建」虚线柔色按钮
        self.add_category_btn = QPushButton("+ 新建")
        self.add_category_btn.setFixedHeight(31)
        self.add_category_btn.setCursor(Qt.PointingHandCursor)
        self.add_category_btn.setToolTip("新建自定义分类")
        self.add_category_btn.setStyleSheet("""
            QPushButton {
                background-color: rgba(255, 253, 249, 0.36);
                color: #7A5A42;
                border: 1px dashed rgba(139, 90, 43, 0.35);
                border-radius: 8px;
                font-size: 12px;
                padding: 2px 4px;
                margin-top: 3px;
                font-family: 'Microsoft YaHei', sans-serif;
            }
            QPushButton:hover {
                background-color: rgba(139, 90, 43, 0.12);
                border: 1px solid #8B5A2B;
                color: #4B3326;
            }
        """)
        self.add_category_btn.clicked.connect(self.category_create_requested.emit)
        self.category_layout.addWidget(self.add_category_btn)

        self.set_selected(current_category_id)

    def update_counts(self, counts: dict[str, int]) -> None:
        counts_map = counts or {}
        for cid, btn in self.category_buttons.items():
            btn.set_count(counts_map.get(cid, 0))

    def set_selected(self, category_id: str) -> None:
        for cid, btn in self.category_buttons.items():
            btn.update_style(cid == category_id)
