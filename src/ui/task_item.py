"""现代任务卡片与增强型内联编辑器组件（支持置顶质感、悬停快捷栏、元信息胶囊、右键菜单与到期时间快捷设定）。"""
from datetime import datetime, timedelta
import re

from PySide6.QtCore import QDateTime, QEvent, QPoint, QRectF, QSize, Qt, QTimer, QUrl
from PySide6.QtGui import QColor, QDesktopServices, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QDateTimeEdit,
    QHBoxLayout,
    QLabel,
    QMenu,
    QPushButton,
    QSizePolicy,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from ui.common.animations import fade_out_and_call
from ui.common.elided_label import ElidedLabel
from ui.common.frameless import FramelessDialogBase, WarmCheckBox
from ui.common.icons import svg_icon
from ui.common.theme import (
    CONTEXT_MENU_QSS, PRIMARY_BUTTON_QSS, SECONDARY_BUTTON_QSS,
    category_color, category_pill_qss,
)

_URL_REGEX = re.compile(r"https?://[^\s<>\"')\]）]+")


def extract_task_url(task: dict) -> str | None:
    """优先读取显式 link 字段，否则从正文中自动提取首个 HTTP(S) 链接。"""
    explicit = (task.get("link") or "").strip()
    if explicit.startswith(("http://", "https://")):
        return explicit
    content = task.get("content") or ""
    match = _URL_REGEX.search(content)
    if match:
        return match.group(0).rstrip(".,;!?，。；！？")
    return None


def format_due_date_smart(due_str: str | None) -> tuple[str, bool] | None:
    """将 ISO 截止时间格式化为人性化短文案，并返回 (文案, 是否已逾期)。"""
    if not due_str:
        return None
    try:
        due_dt = datetime.fromisoformat(str(due_str))
    except (TypeError, ValueError):
        return None

    now = datetime.now(due_dt.tzinfo) if due_dt.tzinfo else datetime.now()
    is_overdue = due_dt < now

    today = now.date()
    due_day = due_dt.date()
    day_diff = (due_day - today).days
    hm = due_dt.strftime("%H:%M")

    if day_diff == 0:
        date_label = f"今天 {hm}"
    elif day_diff == 1:
        date_label = f"明天 {hm}"
    elif day_diff == 2:
        date_label = f"后天 {hm}"
    elif day_diff == -1:
        date_label = f"昨天 {hm}"
    elif due_dt.year == now.year:
        date_label = f"{due_dt.strftime('%m-%d')} {hm}"
    else:
        date_label = f"{due_dt.strftime('%Y-%m-%d')} {hm}"

    if is_overdue:
        return (f"已逾期 · {date_label}", True)
    return (date_label, False)


class _CustomDateTimeDialog(FramelessDialogBase):
    """小巧的暖棕风自定义截止日期时间选择弹窗。"""

    def __init__(self, initial_iso: str | None = None, parent=None):
        super().__init__(title_text="设定截止提醒时间", width=310, height=195, enable_acrylic=False, parent=parent)
        self._selected_iso: str | None = None

        body = QWidget()
        layout = QVBoxLayout(body)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(14)

        hint = QLabel("选择日期与具体提醒时间：")
        hint.setStyleSheet("font-size: 12px; color: #7A5A42;")
        layout.addWidget(hint)

        self.dt_edit = QDateTimeEdit()
        self.dt_edit.setCalendarPopup(True)
        self.dt_edit.setDisplayFormat("yyyy-MM-dd HH:mm")
        self.dt_edit.setFixedHeight(36)

        init_dt = datetime.now().replace(second=0, microsecond=0) + timedelta(hours=2)
        if initial_iso:
            try:
                parsed = datetime.fromisoformat(str(initial_iso))
                init_dt = parsed.replace(tzinfo=None) if parsed.tzinfo else parsed
            except (TypeError, ValueError):
                pass
        self.dt_edit.setDateTime(
            QDateTime(init_dt.year, init_dt.month, init_dt.day, init_dt.hour, init_dt.minute, 0)
        )
        self.dt_edit.setStyleSheet("""
            QDateTimeEdit {
                background-color: #FFFDF9;
                color: #4B3326;
                border: 1px solid #D7C1A8;
                border-radius: 8px;
                padding: 0 10px;
                font-size: 13px;
                font-family: 'Microsoft YaHei', sans-serif;
            }
            QDateTimeEdit:focus {
                border: 1.5px solid #8B5A2B;
            }
            QDateTimeEdit::drop-down {
                border: none;
                width: 24px;
            }
        """)
        layout.addWidget(self.dt_edit)
        layout.addStretch()

        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)
        btn_row.addStretch()

        cancel_btn = QPushButton("取消")
        cancel_btn.setFixedHeight(30)
        cancel_btn.setCursor(Qt.PointingHandCursor)
        cancel_btn.setStyleSheet(SECONDARY_BUTTON_QSS)
        cancel_btn.clicked.connect(self.reject)

        ok_btn = QPushButton("确定")
        ok_btn.setFixedHeight(30)
        ok_btn.setCursor(Qt.PointingHandCursor)
        ok_btn.setStyleSheet(PRIMARY_BUTTON_QSS)
        ok_btn.clicked.connect(self._on_accept)

        btn_row.addWidget(cancel_btn)
        btn_row.addWidget(ok_btn)
        layout.addLayout(btn_row)

        self.container_layout.addWidget(body)

    def _on_accept(self) -> None:
        qdt = self.dt_edit.dateTime()
        py_dt = datetime(
            qdt.date().year(),
            qdt.date().month(),
            qdt.date().day(),
            qdt.time().hour(),
            qdt.time().minute(),
            0,
        )
        self._selected_iso = py_dt.isoformat()
        self.accept()

    def get_selected_iso(self) -> str | None:
        return self._selected_iso


class _DuePillWidget(QWidget):
    """截止时间胶囊组件（透明鼠标事件，不阻断卡片拖拽与双击）。"""

    def __init__(self, text: str, is_overdue: bool, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setFixedHeight(20)

        fg = "#C95B42" if is_overdue else "#7A5A42"
        icon_color = "#C95B42" if is_overdue else "#8B5A2B"
        bg = "#FDF0ED" if is_overdue else "#F6EADF"
        border = "rgba(201, 91, 66, 0.45)" if is_overdue else "rgba(139, 90, 43, 0.20)"

        self.setStyleSheet(f"""
            _DuePillWidget {{
                background-color: {bg};
                border: 1px solid {border};
                border-radius: 10px;
            }}
        """)

        row = QHBoxLayout(self)
        row.setContentsMargins(6, 0, 7, 0)
        row.setSpacing(3)

        icon_lbl = QLabel()
        icon_lbl.setPixmap(svg_icon("clock", icon_color, 12, stroke_width=2.0).pixmap(12, 12))
        icon_lbl.setStyleSheet("background: transparent; border: none;")
        row.addWidget(icon_lbl)

        txt_lbl = QLabel(text)
        txt_lbl.setStyleSheet(
            f"font-size: 11px; color: {fg}; background: transparent; border: none; font-family: 'Microsoft YaHei';"
        )
        row.addWidget(txt_lbl)


class TaskItemWidget(QWidget):
    """单条备忘录卡片组件（支持展示态微交互、内联编辑、快捷提醒设置与拖拽重排协作）。"""

    def __init__(
        self,
        task: dict,
        on_complete=None,
        on_edit=None,
        data_manager=None,
        parent=None,
        is_new: bool = False,
        on_created=None,
        on_move_to_top=None,
        on_toggle_pin=None,
        on_delete=None,
        on_category_changed=None,
        on_updated=None,
        current_view_category_id: str = "default",
        sort_mode: str = "manual",
        search_keyword: str = "",
    ):
        super().__init__(parent)
        self.task = task
        self.on_complete = on_complete
        self.on_edit = on_edit
        self.data_manager = data_manager
        self.is_new = bool(is_new)
        self.on_created = on_created
        self.on_move_to_top = on_move_to_top
        self.on_toggle_pin = on_toggle_pin or on_move_to_top
        self.on_delete = on_delete
        self.on_category_changed = on_category_changed
        self.on_updated = on_updated
        self.current_view_category_id = current_view_category_id
        self.sort_mode = sort_mode or "manual"
        self.search_keyword = search_keyword or ""

        self._hovered = False
        self._completing = False
        self._is_drag_placeholder = False
        self._drag_host = None

        # 内联编辑态草稿字段
        self._draft_category_id = self.task.get("category_id") or "todo"
        if self._draft_category_id == "default":
            self._draft_category_id = "todo"
        self._draft_due_date: str | None = self.task.get("due_date")

        # 子控件引用
        self.content_edit: QTextEdit | None = None
        self.content_label: ElidedLabel | None = None
        self._meta_widgets: list[QWidget] = []
        self.save_btn: QPushButton | None = None
        self.cancel_btn: QPushButton | None = None
        self.cat_picker_btn: QPushButton | None = None
        self.due_status_chip: QWidget | None = None
        self.due_status_label: QLabel | None = None
        self._hover_bar: QWidget | None = None
        self._pinned_badge_btn: QPushButton | None = None
        self.grip_label: QLabel | None = None

        self.setMouseTracking(True)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Minimum)
        self.setup_ui()

    def is_pinned_task(self) -> bool:
        return bool(self.task.get("pinned") or self.task.get("pin_all_first"))

    def set_drag_host(self, host) -> None:
        self._drag_host = host

    def is_grip_hit(self, local_pos: QPoint) -> bool:
        return self.sort_mode == "manual" and not self.is_new and 0 <= local_pos.x() <= 22

    def grab_card_snapshot(self) -> QPixmap:
        """抓取干净的圆角卡片快照，用于拖拽浮动预览层。"""
        was_hover_visible = bool(self._hover_bar and self._hover_bar.isVisible())
        if self._hover_bar:
            self._hover_bar.hide()
        if self._pinned_badge_btn and self.is_pinned_task():
            self._pinned_badge_btn.show()

        raw_pix = self.grab()

        if was_hover_visible and self._hover_bar and not self.is_new:
            self._hover_bar.show()
            if self._pinned_badge_btn:
                self._pinned_badge_btn.hide()

        dpr = raw_pix.devicePixelRatio()
        rounded = QPixmap(raw_pix.size())
        rounded.setDevicePixelRatio(dpr)
        rounded.fill(Qt.transparent)

        logical_w = raw_pix.width() / dpr
        logical_h = raw_pix.height() / dpr
        painter = QPainter(rounded)
        painter.setRenderHint(QPainter.Antialiasing)
        clip = QPainterPath()
        clip.addRoundedRect(QRectF(0, 0, logical_w, logical_h), 10.0, 10.0)
        painter.setClipPath(clip)
        painter.drawPixmap(0, 0, raw_pix)
        painter.end()
        return rounded

    def set_drag_placeholder(self, active: bool) -> None:
        if self._is_drag_placeholder == active:
            return
        self._is_drag_placeholder = active
        if active:
            self.setFixedHeight(self.height())
            self.checkbox.hide()
            if self.content_label:
                self.content_label.hide()
            for w in self._meta_widgets:
                w.hide()
            if self.grip_label:
                self.grip_label.clear()
            if self._hover_bar:
                self._hover_bar.hide()
            if self._pinned_badge_btn:
                self._pinned_badge_btn.hide()
        else:
            self.setMinimumHeight(0)
            self.setMaximumHeight(16777215)
            if not self.is_new:
                self.checkbox.show()
                if self.content_label:
                    self.content_label.show()
                for w in self._meta_widgets:
                    w.show()
            self._sync_overlay_visibility()
        self.update()

    # ==================== UI 构建 ====================
    def setup_ui(self) -> None:
        # 直接将布局挂载在 TaskItemWidget 自身（消除中间透明容器吞噬双击或隐藏时打断 Qt 鼠标捕获的问题）
        layout = QHBoxLayout(self)
        left_pad = 13 if (self.sort_mode == "manual" and not self.is_new) else 12
        layout.setContentsMargins(left_pad, 11, 11, 11)
        layout.setSpacing(8)

        # 左侧轻量拖拽手柄提示（悬浮于左缘，不挤占正文有效宽度）
        self.grip_label = QLabel(self)
        self.grip_label.setFixedSize(11, 18)
        self.grip_label.setAlignment(Qt.AlignCenter)
        self.grip_label.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.grip_label.setStyleSheet("background: transparent;")
        if not (self.sort_mode == "manual" and not self.is_new):
            self.grip_label.hide()

        # 圆形勾选复选框（自绘抗锯齿矢量圆框与对勾）
        self.checkbox = WarmCheckBox(circular=True, box_size=19, parent=self)
        self.checkbox.stateChanged.connect(self.handle_complete)
        layout.addWidget(self.checkbox, 0, Qt.AlignTop)

        # 中央正文与元信息区
        self.content_layout = QVBoxLayout()
        self.content_layout.setSpacing(6)
        self.content_layout.setContentsMargins(2, 0, 0, 0)
        layout.addLayout(self.content_layout, 1)

        # 右上角悬浮快捷操作栏（不影响正文排版的轻量浮层）
        self._setup_floating_actions()

        if self.is_new:
            self.checkbox.hide()
            self.grip_label.hide()
            self._setup_edit_mode()
            if self.content_edit:
                QTimer.singleShot(60, self.content_edit.setFocus)
        else:
            self._setup_display_mode()

        self._sync_overlay_visibility()

    def _setup_floating_actions(self) -> None:
        # 1. 已置顶卡片在非悬停态常驻展示的小巧实心图钉按钮
        self._pinned_badge_btn = QPushButton(self)
        self._pinned_badge_btn.setIcon(svg_icon("pin-filled", "#C28A45", 14))
        self._pinned_badge_btn.setIconSize(QSize(14, 14))
        self._pinned_badge_btn.setFixedSize(22, 22)
        self._pinned_badge_btn.setCursor(Qt.PointingHandCursor)
        self._pinned_badge_btn.setToolTip("已置顶（点击取消置顶）")
        self._pinned_badge_btn.setStyleSheet("""
            QPushButton {
                background: transparent;
                border: none;
                border-radius: 11px;
                padding: 0;
            }
            QPushButton:hover {
                background: rgba(194, 138, 69, 0.18);
            }
        """)
        self._pinned_badge_btn.clicked.connect(self._handle_toggle_pin)

        # 2. 悬停时显现的轻量圆形快捷按钮组（置顶/取消置顶 + 编辑）
        self._hover_bar = QWidget(self)
        self._hover_bar.setObjectName("hoverActionBar")
        self._hover_bar.setAttribute(Qt.WA_StyledBackground, True)
        self._hover_bar.setStyleSheet("""
            #hoverActionBar {
                background-color: rgba(255, 248, 238, 0.96);
                border: 1px solid rgba(139, 90, 43, 0.22);
                border-radius: 13px;
            }
        """)
        hb_layout = QHBoxLayout(self._hover_bar)
        hb_layout.setContentsMargins(3, 2, 3, 2)
        hb_layout.setSpacing(2)

        self.pin_action_btn = QPushButton()
        self.pin_action_btn.setFixedSize(22, 22)
        self.pin_action_btn.setIconSize(QSize(14, 14))
        self.pin_action_btn.setCursor(Qt.PointingHandCursor)
        self.pin_action_btn.setStyleSheet("""
            QPushButton {
                background: transparent;
                border: none;
                border-radius: 11px;
                padding: 0;
            }
            QPushButton:hover {
                background-color: rgba(139, 90, 43, 0.15);
            }
        """)
        self.pin_action_btn.clicked.connect(self._handle_toggle_pin)
        hb_layout.addWidget(self.pin_action_btn)

        self.edit_btn = QPushButton()
        self.edit_btn.setIcon(svg_icon("edit", "#7A5A42", 14))
        self.edit_btn.setIconSize(QSize(14, 14))
        self.edit_btn.setFixedSize(22, 22)
        self.edit_btn.setCursor(Qt.PointingHandCursor)
        self.edit_btn.setToolTip("编辑备忘录")
        self.edit_btn.setStyleSheet("""
            QPushButton {
                background: transparent;
                border: none;
                border-radius: 11px;
                padding: 0;
            }
            QPushButton:hover {
                background-color: rgba(139, 90, 43, 0.15);
            }
        """)
        self.edit_btn.clicked.connect(self._handle_edit_clicked)
        hb_layout.addWidget(self.edit_btn)
        self._hover_bar.adjustSize()

        self._refresh_pin_icons()

    def _refresh_pin_icons(self) -> None:
        pinned = self.is_pinned_task()
        if pinned:
            self.pin_action_btn.setIcon(svg_icon("pin-filled", "#C28A45", 14))
            self.pin_action_btn.setToolTip("取消置顶")
        else:
            self.pin_action_btn.setIcon(svg_icon("pin", "#7A5A42", 14))
            self.pin_action_btn.setToolTip("置顶备忘录")

    def _position_floating_actions(self) -> None:
        if self.grip_label:
            self.grip_label.move(2, 12)
            self.grip_label.raise_()
        if self._pinned_badge_btn:
            self._pinned_badge_btn.move(self.width() - self._pinned_badge_btn.width() - 6, 6)
            self._pinned_badge_btn.raise_()
        if self._hover_bar:
            self._hover_bar.adjustSize()
            self._hover_bar.move(self.width() - self._hover_bar.width() - 6, 5)
            self._hover_bar.raise_()

    def _sync_overlay_visibility(self) -> None:
        if self.is_new or self._is_drag_placeholder:
            if self._hover_bar:
                self._hover_bar.hide()
            if self._pinned_badge_btn:
                self._pinned_badge_btn.hide()
            if self.grip_label:
                self.grip_label.clear()
            return

        if self.grip_label and self.sort_mode == "manual":
            if self._hovered:
                self.grip_label.setPixmap(svg_icon("grip", "#B08D6A", 14).pixmap(12, 16))
            else:
                self.grip_label.clear()

        if self._hovered:
            if self._pinned_badge_btn:
                self._pinned_badge_btn.hide()
            if self._hover_bar:
                self._hover_bar.show()
                self._hover_bar.raise_()
        else:
            if self._hover_bar:
                self._hover_bar.hide()
            if self._pinned_badge_btn:
                self._pinned_badge_btn.setVisible(self.is_pinned_task())
                if self.is_pinned_task():
                    self._pinned_badge_btn.raise_()

    # ==================== 展示态构建 ====================
    def _setup_display_mode(self) -> None:
        self._meta_widgets = []
        content = self.task.get("content", "")
        text_row = QHBoxLayout()
        # 为右上角常驻小图钉预留微量边距，防止首行文字被压住
        right_pad = 16 if self.is_pinned_task() else 2
        text_row.setContentsMargins(0, 0, right_pad, 2)
        text_row.setSpacing(0)

        self.content_label = ElidedLabel(content, max_lines=4, parent=self)
        self.content_label.set_highlight_keyword(self.search_keyword)
        text_row.addWidget(self.content_label, 1)
        self.content_layout.addLayout(text_row)

        self._render_meta_pills()

    def _render_meta_pills(self) -> None:
        category = None
        cid = self.task.get("category_id")
        if self.data_manager and cid:
            getter = getattr(self.data_manager, "get_category_by_id", None)
            if callable(getter):
                category = getter(cid)

        due_info = format_due_date_smart(self.task.get("due_date"))
        url = extract_task_url(self.task)

        if not category and not due_info and not url:
            return

        meta_row = QHBoxLayout()
        meta_row.setContentsMargins(0, 2, 0, 0)
        meta_row.setSpacing(5)

        # 分类色与侧栏一致，采用浅色底衬和彩色细边。
        if category:
            cat_label = QLabel(category.get("name", ""))
            cat_label.setAttribute(Qt.WA_TransparentForMouseEvents, True)
            cat_label.setFixedHeight(20)
            cat_label.setStyleSheet(category_pill_qss(category.get("color")))
            meta_row.addWidget(cat_label)
            self._meta_widgets.append(cat_label)

        # 2. 截止时间胶囊（逾期珊瑚红警示 / 未逾期暖褐胶囊）
        if due_info:
            due_text, is_overdue = due_info
            due_pill = _DuePillWidget(due_text, is_overdue, self)
            meta_row.addWidget(due_pill)
            self._meta_widgets.append(due_pill)

        # 3. 外链一键跳转胶囊
        if url:
            link_btn = QPushButton(" 打开链接")
            link_btn.setIcon(svg_icon("link", "#8B5A2B", 12, stroke_width=2.0))
            link_btn.setIconSize(QSize(12, 12))
            link_btn.setFixedHeight(20)
            link_btn.setCursor(Qt.PointingHandCursor)
            link_btn.setToolTip(f"点击打开：{url}")
            link_btn.setStyleSheet("""
                QPushButton {
                    background-color: rgba(139, 90, 43, 0.10);
                    color: #6F4E37;
                    border: 1px solid rgba(139, 90, 43, 0.22);
                    border-radius: 10px;
                    padding: 0 7px;
                    font-size: 11px;
                    font-family: 'Microsoft YaHei', sans-serif;
                }
                QPushButton:hover {
                    background-color: #EFE0CC;
                    border-color: #8B5A2B;
                    color: #4B3326;
                }
            """)
            link_btn.clicked.connect(lambda _checked=False, target=url: QDesktopServices.openUrl(QUrl(target)))
            meta_row.addWidget(link_btn)
            self._meta_widgets.append(link_btn)

        meta_row.addStretch()
        self.content_layout.addLayout(meta_row)

    # ==================== 内联编辑/新建态构建 ====================
    def _setup_edit_mode(self) -> None:
        self._draft_category_id = self.task.get("category_id") or "todo"
        if self._draft_category_id == "default":
            self._draft_category_id = "todo"
        self._draft_due_date = self.task.get("due_date")

        self.content_edit = QTextEdit()
        self.content_edit.setPlaceholderText("输入备忘录内容...")
        self.content_edit.setPlainText(self.task.get("content", ""))
        self.content_edit.setStyleSheet("""
            QTextEdit {
                font-size: 13px;
                color: #4B3326;
                background-color: #FFFDF9;
                border: 1px solid #D7C1A8;
                border-radius: 8px;
                padding: 7px 8px;
                font-family: 'Microsoft YaHei', sans-serif;
            }
            QTextEdit:focus {
                border: 1.5px solid #8B5A2B;
                background-color: #FFFFFF;
            }
        """)
        self.content_edit.setMinimumHeight(68)
        self.content_edit.setMaximumHeight(132)
        self.content_edit.setAcceptRichText(False)
        self.content_edit.textChanged.connect(self.auto_resize)
        self.content_edit.installEventFilter(self)
        self.content_layout.addWidget(self.content_edit)

        # 第一行快捷栏：分类选择胶囊 + 已设定截止时间胶囊（带 × 清除）
        meta_bar = QHBoxLayout()
        meta_bar.setContentsMargins(0, 1, 0, 0)
        meta_bar.setSpacing(6)

        self.cat_picker_btn = QPushButton()
        self.cat_picker_btn.setFixedHeight(23)
        self.cat_picker_btn.setCursor(Qt.PointingHandCursor)
        self.cat_picker_btn.setToolTip("点击切换所属分类")
        self.cat_picker_btn.clicked.connect(self._open_category_picker_menu)
        meta_bar.addWidget(self.cat_picker_btn)

        self.due_status_chip = QWidget()
        self.due_status_chip.setAttribute(Qt.WA_StyledBackground, True)
        self.due_status_chip.setFixedHeight(23)
        self.due_status_chip.setStyleSheet("""
            QWidget {
                background-color: #FFF2DF;
                border: 1px solid rgba(194, 138, 69, 0.50);
                border-radius: 11px;
            }
        """)
        due_chip_layout = QHBoxLayout(self.due_status_chip)
        due_chip_layout.setContentsMargins(7, 0, 4, 0)
        due_chip_layout.setSpacing(3)

        due_icon = QLabel()
        due_icon.setPixmap(svg_icon("clock", "#8B5A2B", 12, stroke_width=2.0).pixmap(12, 12))
        due_icon.setStyleSheet("background: transparent; border: none;")
        due_chip_layout.addWidget(due_icon)

        self.due_status_label = QLabel()
        self.due_status_label.setStyleSheet(
            "font-size: 11px; color: #6F4E37; background: transparent; border: none; font-weight: bold;"
        )
        due_chip_layout.addWidget(self.due_status_label)

        clear_due_btn = QPushButton()
        clear_due_btn.setIcon(svg_icon("close", "#8B5A2B", 11, stroke_width=2.2))
        clear_due_btn.setIconSize(QSize(11, 11))
        clear_due_btn.setFixedSize(16, 16)
        clear_due_btn.setCursor(Qt.PointingHandCursor)
        clear_due_btn.setToolTip("清除截止提醒")
        clear_due_btn.setStyleSheet("""
            QPushButton {
                background: transparent;
                border: none;
                border-radius: 8px;
                padding: 0;
            }
            QPushButton:hover {
                background-color: rgba(139, 90, 43, 0.18);
            }
        """)
        clear_due_btn.clicked.connect(self._clear_draft_due_date)
        due_chip_layout.addWidget(clear_due_btn)

        meta_bar.addWidget(self.due_status_chip)
        meta_bar.addStretch()
        self.content_layout.addLayout(meta_bar)

        # 第二行快捷栏：截止时间快捷胶囊组
        preset_row = QHBoxLayout()
        preset_row.setContentsMargins(0, 0, 0, 0)
        preset_row.setSpacing(4)

        now = datetime.now()
        tonight_label = "今晚 20:00" if now.hour < 20 else "明天 09:00"
        presets = [
            ("1小时后", "1h"),
            (tonight_label, "tonight_or_morning"),
            ("明天 18:00", "tomorrow_18"),
            ("自定义", "custom"),
        ]
        chip_qss = """
            QPushButton {
                background-color: rgba(239, 224, 204, 0.55);
                color: #6F4E37;
                border: 1px solid rgba(139, 90, 43, 0.18);
                border-radius: 10px;
                padding: 0 8px;
                font-size: 11px;
                font-family: 'Microsoft YaHei', sans-serif;
            }
            QPushButton:hover {
                background-color: #EFE0CC;
                border-color: #C28A45;
                color: #4B3326;
            }
        """
        for label, key in presets:
            chip_btn = QPushButton(label)
            chip_btn.setFixedHeight(21)
            chip_btn.setMinimumWidth(0)
            chip_btn.setCursor(Qt.PointingHandCursor)
            chip_btn.setStyleSheet(chip_qss)
            chip_btn.clicked.connect(lambda _checked=False, k=key: self._apply_due_preset(k))
            preset_row.addWidget(chip_btn)
        preset_row.addStretch()
        self.content_layout.addLayout(preset_row)

        # 底部操作行：快捷键轻提示 + 取消/保存
        btn_layout = QHBoxLayout()
        btn_layout.setContentsMargins(0, 2, 0, 0)
        btn_layout.setSpacing(6)

        shortcut_hint = QLabel("Ctrl+Enter 保存")
        shortcut_hint.setStyleSheet("font-size: 11px; color: #9A7A5F; background: transparent;")
        btn_layout.addWidget(shortcut_hint)
        btn_layout.addStretch()

        self.cancel_btn = QPushButton("取消")
        self.cancel_btn.setFixedHeight(28)
        self.cancel_btn.setCursor(Qt.PointingHandCursor)
        self.cancel_btn.setStyleSheet(SECONDARY_BUTTON_QSS)
        self.cancel_btn.clicked.connect(self.cancel_task)

        self.save_btn = QPushButton("保存")
        self.save_btn.setFixedHeight(28)
        self.save_btn.setCursor(Qt.PointingHandCursor)
        self.save_btn.setStyleSheet(PRIMARY_BUTTON_QSS)
        self.save_btn.clicked.connect(self.save_task)

        btn_layout.addWidget(self.cancel_btn)
        btn_layout.addWidget(self.save_btn)
        self.content_layout.addLayout(btn_layout)

        self._refresh_draft_category_pill()
        self._refresh_draft_due_chip()

    def _refresh_draft_category_pill(self) -> None:
        if not self.cat_picker_btn:
            return
        cat_name = "待办"
        cat_color = "#596780"
        if self.data_manager:
            getter = getattr(self.data_manager, "get_category_by_id", None)
            cat = getter(self._draft_category_id) if callable(getter) else None
            if cat:
                cat_name = cat.get("name", "待办")
                cat_color = cat.get("color", "#596780")
        self.cat_picker_btn.setIcon(svg_icon("tag", category_color(cat_color).name(), 11))
        self.cat_picker_btn.setIconSize(QSize(11, 11))
        self.cat_picker_btn.setText(f" {cat_name}")
        self.cat_picker_btn.setStyleSheet(category_pill_qss(cat_color, "QPushButton"))

    def _open_category_picker_menu(self) -> None:
        if not self.data_manager or not self.cat_picker_btn:
            return
        menu = QMenu(self)
        menu.setStyleSheet(CONTEXT_MENU_QSS)
        for cat in self.data_manager.get_categories():
            cid = cat.get("id")
            if cid == "default":
                continue
            is_cur = cid == self._draft_category_id
            icon = svg_icon("check" if is_cur else "tag", category_color(cat.get("color")).name(), 13)
            action = menu.addAction(icon, cat.get("name", ""))
            action.triggered.connect(lambda _checked=False, target_id=cid: self._set_draft_category(target_id))
        menu.exec(self.cat_picker_btn.mapToGlobal(QPoint(0, self.cat_picker_btn.height() + 3)))

    def _set_draft_category(self, category_id: str) -> None:
        self._draft_category_id = category_id
        self._refresh_draft_category_pill()

    def _refresh_draft_due_chip(self) -> None:
        if not self.due_status_chip or not self.due_status_label:
            return
        formatted = format_due_date_smart(self._draft_due_date)
        if formatted:
            text, _overdue = formatted
            clean_text = text.replace("已逾期 · ", "")
            self.due_status_label.setText(clean_text)
            self.due_status_chip.show()
        else:
            self.due_status_chip.hide()

    def _clear_draft_due_date(self) -> None:
        self._draft_due_date = None
        self._refresh_draft_due_chip()

    def _apply_due_preset(self, preset_key: str) -> None:
        now = datetime.now().replace(second=0, microsecond=0)
        if preset_key == "1h":
            target = now + timedelta(hours=1)
            self._draft_due_date = target.isoformat()
        elif preset_key == "tonight_or_morning":
            if now.hour < 20:
                target = now.replace(hour=20, minute=0)
            else:
                target = (now + timedelta(days=1)).replace(hour=9, minute=0)
            self._draft_due_date = target.isoformat()
        elif preset_key == "tomorrow_18":
            target = (now + timedelta(days=1)).replace(hour=18, minute=0)
            self._draft_due_date = target.isoformat()
        elif preset_key == "custom":
            dlg = _CustomDateTimeDialog(initial_iso=self._draft_due_date, parent=self.window())
            if dlg.exec():
                chosen = dlg.get_selected_iso()
                if chosen:
                    self._draft_due_date = chosen
        self._refresh_draft_due_chip()

    def eventFilter(self, watched, event) -> bool:
        if watched is self.content_edit and event.type() == QEvent.KeyPress:
            key = event.key()
            mods = event.modifiers()
            if key in (Qt.Key_Return, Qt.Key_Enter) and (mods & Qt.ControlModifier):
                self.save_task()
                return True
            if key == Qt.Key_Escape:
                self.cancel_task()
                return True
        return super().eventFilter(watched, event)

    # ==================== 交互与动作处理 ====================
    def auto_resize(self) -> None:
        if self.content_edit:
            doc = self.content_edit.document()
            doc.setTextWidth(max(self.content_edit.width() - 20, 120))
            height = doc.size().height() + 18
            height = max(68, min(height, 132))
            self.content_edit.setFixedHeight(int(height))

    def save_task(self) -> None:
        if not self.content_edit:
            return
        content = self.content_edit.toPlainText().strip()
        if not content:
            self.cancel_task()
            return

        old_due = self.task.get("due_date")
        old_cat = self.task.get("category_id")
        self.task["content"] = content
        self.task["category_id"] = self._draft_category_id
        self.task["due_date"] = self._draft_due_date

        # 若正文中包含新链接而未显式设置 link，则同步记录
        detected_url = extract_task_url({"content": content, "link": self.task.get("link")})
        if detected_url and not self.task.get("link"):
            self.task["link"] = detected_url

        if self.task.get("id"):
            if self.data_manager:
                update_kwargs = {
                    "content": content,
                    "category_id": self._draft_category_id,
                    "due_date": self._draft_due_date,
                }
                if detected_url:
                    update_kwargs["link"] = detected_url
                if old_due != self._draft_due_date:
                    update_kwargs["reminded"] = False
                self.data_manager.update_task(self.task["id"], **update_kwargs)
            self._switch_to_display_mode()
            if self.on_updated:
                self.on_updated(self.task, old_cat != self._draft_category_id or old_due != self._draft_due_date)
        else:
            if self.on_created:
                self.on_created(content, self.task)

    def cancel_task(self) -> None:
        if self.task.get("id"):
            self._switch_to_display_mode()
        else:
            parent_list = self._drag_host
            self.deleteLater()
            if parent_list is not None and hasattr(parent_list, "on_new_editor_cancelled"):
                QTimer.singleShot(0, parent_list.on_new_editor_cancelled)

    def _clear_layout_recursive(self, target_layout) -> None:
        self._meta_widgets = []
        self.content_label = None
        while target_layout.count() > 0:
            item = target_layout.takeAt(0)
            w = item.widget()
            if w is not None:
                w.hide()
                w.setParent(None)
                w.deleteLater()
            elif item.layout():
                self._clear_layout_recursive(item.layout())

    def _switch_to_display_mode(self) -> None:
        self._clear_layout_recursive(self.content_layout)
        self.content_edit = None
        self.save_btn = None
        self.cancel_btn = None
        self.cat_picker_btn = None
        self.due_status_chip = None
        self.due_status_label = None
        self.is_new = False

        self.checkbox.show()
        if self.sort_mode == "manual" and self.grip_label:
            self.grip_label.show()

        self._setup_display_mode()
        self._refresh_pin_icons()
        self._position_floating_actions()
        self._sync_overlay_visibility()
        self.update()

    def set_edit_mode(self) -> None:
        if self.is_new:
            return
        self.is_new = True
        self.checkbox.hide()
        if self.grip_label:
            self.grip_label.clear()
        self._sync_overlay_visibility()
        self._clear_layout_recursive(self.content_layout)
        self._setup_edit_mode()
        if self.content_edit:
            self.content_edit.setFocus()
            cursor = self.content_edit.textCursor()
            cursor.movePosition(cursor.MoveOperation.End)
            self.content_edit.setTextCursor(cursor)
        self.update()

    def _handle_edit_clicked(self) -> None:
        if self.on_edit:
            self.on_edit(self.task)
        else:
            self.set_edit_mode()

    def _handle_toggle_pin(self) -> None:
        if self.is_new:
            return
        if self.on_toggle_pin:
            self.on_toggle_pin(self.task)

    def handle_complete(self, state: int) -> None:
        if self._completing or self.is_new:
            return
        if state == Qt.Checked.value or state == 2:
            self._completing = True
            self.checkbox.setEnabled(False)
            if self.content_label:
                self.content_label.set_strikethrough(True, muted=True)
            if self._hover_bar:
                self._hover_bar.hide()
            fade_out_and_call(
                self,
                lambda: self.on_complete and self.on_complete(self.task),
                duration_ms=220,
            )

    def _trigger_complete_from_menu(self) -> None:
        if not self._completing and not self.is_new:
            self.checkbox.setChecked(True)

    def _move_to_category(self, new_category_id: str) -> None:
        tid = self.task.get("id")
        if not tid or not self.data_manager:
            return
        mover = getattr(self.data_manager, "move_task_to_category", None)
        if callable(mover):
            mover(tid, new_category_id)
        else:
            self.data_manager.update_task(tid, category_id=new_category_id)
        self.task["category_id"] = new_category_id
        if self.on_category_changed:
            self.on_category_changed(self.task, new_category_id)

    def _delete_permanently_action(self) -> None:
        if self.on_delete:
            self.on_delete(self.task)
        elif self.data_manager and self.task.get("id"):
            self.data_manager.delete_permanently(self.task["id"])

    # ==================== 事件重写（悬停、右键菜单、双击、拖拽透传、自绘背景） ====================
    def contextMenuEvent(self, event) -> None:
        if self.is_new:
            return

        menu = QMenu(self)
        menu.setStyleSheet(CONTEXT_MENU_QSS)

        pinned = self.is_pinned_task()
        pin_label = "取消置顶" if pinned else "置顶备忘录"
        pin_icon = svg_icon("pin-filled" if pinned else "pin", "#C28A45" if pinned else "#7A5A42", 14)
        pin_act = menu.addAction(pin_icon, pin_label)
        pin_act.triggered.connect(self._handle_toggle_pin)

        edit_act = menu.addAction(svg_icon("edit", "#7A5A42", 14), "编辑内容")
        edit_act.triggered.connect(self.set_edit_mode)

        if self.data_manager:
            move_menu = menu.addMenu(svg_icon("folder", "#7A5A42", 14), "移动到分类")
            move_menu.setStyleSheet(CONTEXT_MENU_QSS)
            current_cid = self.task.get("category_id")
            for cat in self.data_manager.get_categories():
                cid = cat.get("id")
                if cid == "default":
                    continue
                is_cur = cid == current_cid
                icon = svg_icon("check" if is_cur else "tag", category_color(cat.get("color")).name(), 13)
                act = move_menu.addAction(icon, cat.get("name", ""))
                act.setEnabled(not is_cur)
                act.triggered.connect(lambda _checked=False, target_cid=cid: self._move_to_category(target_cid))

        copy_act = menu.addAction(svg_icon("copy", "#7A5A42", 14), "复制内容")
        copy_act.triggered.connect(lambda: QApplication.clipboard().setText(self.task.get("content", "")))

        menu.addSeparator()

        done_act = menu.addAction(svg_icon("check", "#7A5A42", 14), "标记完成")
        done_act.triggered.connect(self._trigger_complete_from_menu)

        del_act = menu.addAction(svg_icon("trash", "#C95B42", 14), "彻底删除")
        del_act.triggered.connect(self._delete_permanently_action)

        menu.exec(event.globalPos())

    def enterEvent(self, event) -> None:
        super().enterEvent(event)
        self._hovered = True
        self._position_floating_actions()
        self._sync_overlay_visibility()
        self.update()

    def leaveEvent(self, event) -> None:
        super().leaveEvent(event)
        self._hovered = False
        self.unsetCursor()
        self._sync_overlay_visibility()
        self.update()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._position_floating_actions()

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.LeftButton:
            if not self.is_new and self._drag_host is not None:
                self._drag_host.handle_card_press(self, event)
            # 拦截左键按下事件并持有鼠标捕获，防止冒泡至 MainWindow 导致拖动整窗而非拖动卡片
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        if not self.is_new and event.buttons() == Qt.NoButton:
            if self.is_grip_hit(event.position().toPoint()):
                self.setCursor(Qt.OpenHandCursor)
            else:
                self.unsetCursor()
        if not self.is_new and (event.buttons() & Qt.LeftButton) and self._drag_host is not None:
            self._drag_host.handle_card_move(self, event)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.LeftButton:
            if not self.is_new and self._drag_host is not None:
                self._drag_host.handle_card_release(self, event)
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event) -> None:
        if event.button() == Qt.LeftButton and not self.is_new:
            if self._drag_host is not None and self._drag_host.was_dragging_recently():
                return
            self._handle_toggle_pin()
        super().mouseDoubleClickEvent(event)

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)

        rect = QRectF(self.rect()).adjusted(0.75, 0.75, -0.75, -0.75)
        radius = 10.0

        if self._is_drag_placeholder:
            painter.setBrush(QColor(239, 224, 204, 130))
            pen = QPen(QColor("#C28A45"), 1.4, Qt.DashLine)
            painter.setPen(pen)
            painter.drawRoundedRect(rect, radius, radius)
            painter.end()
            return

        pinned = self.is_pinned_task()
        if self.is_new:
            bg_color = QColor("#FFFDF9")
            border_color = QColor(139, 90, 43, 95)
            border_w = 1.2
        elif pinned:
            bg_color = QColor("#FDEFD8") if self._hovered else QColor("#FFF5E4")
            border_color = QColor(194, 138, 69, 115 if self._hovered else 82)
            border_w = 1.1
        else:
            bg_color = QColor("#FFF2DF") if self._hovered else QColor("#FFF8EE")
            border_color = QColor(139, 90, 43, 76 if self._hovered else 34)
            border_w = 1.0

        card_path = QPainterPath()
        card_path.addRoundedRect(rect, radius, radius)

        painter.setPen(Qt.NoPen)
        painter.setBrush(bg_color)
        painter.drawPath(card_path)

        # 置顶卡片左侧专属暖金竖条修饰（裁剪于圆角路径内，严丝合缝）
        if pinned and not self.is_new:
            painter.save()
            painter.setClipPath(card_path)
            painter.setBrush(QColor("#C28A45"))
            painter.drawRect(QRectF(rect.left(), rect.top(), 4.0, rect.height()))
            painter.restore()

        painter.setBrush(Qt.NoBrush)
        painter.setPen(QPen(border_color, border_w))
        painter.drawPath(card_path)
        painter.end()
