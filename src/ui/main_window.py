"""主窗口模块：集成现代顶栏、平滑搜索、多维排序、丝滑拖拽任务列表、无边框四边缩放与折叠化身动画。"""
import sys
from PySide6.QtCore import QEasingCurve, QEvent, QPoint, QPropertyAnimation, QRect, QSize, Qt, QTimer
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMenu,
    QPushButton,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from core.data_manager import DataManager
from core.events import AppEventBus
from core.reminder import ReminderService
from pet.manager import PetManager
from platform_win.hotkey import GlobalHotkeyService
from platform_win.tray import SystemTrayService
from ui.category_dialog import CategoryDialog
from ui.common.frameless import FramelessDialogBase, apply_rounded_bitmap_mask, create_horizontal_separator
from ui.common.icons import svg_icon
from ui.common.theme import (
    ALERT_SHAKE_QSS,
    COLLAPSED_CENTRAL_QSS,
    CONTEXT_MENU_QSS,
    PRIMARY_BUTTON_QSS,
    SECONDARY_BUTTON_QSS,
    build_main_window_qss,
)
from ui.sidebar import CategorySidebar
from ui.task_list import TaskListWidget


class _ConfirmDeleteDialog(FramelessDialogBase):
    """暖棕书卷风轻量确认对话框（用于分类删除等二次确认）。"""

    def __init__(self, title: str, message: str, confirm_text: str = "确定删除", parent=None):
        super().__init__(title_text=title, width=324, height=188, enable_acrylic=False, parent=parent)

        body = QWidget()
        layout = QVBoxLayout(body)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(12)

        lbl = QLabel(message)
        lbl.setWordWrap(True)
        lbl.setStyleSheet("font-size: 13px; color: #5A3D2B; line-height: 1.5;")
        layout.addWidget(lbl)
        layout.addStretch()

        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)
        btn_row.addStretch()

        cancel_btn = QPushButton("取消")
        cancel_btn.setFixedHeight(30)
        cancel_btn.setCursor(Qt.PointingHandCursor)
        cancel_btn.setStyleSheet(SECONDARY_BUTTON_QSS)
        cancel_btn.clicked.connect(self.reject)

        ok_btn = QPushButton(confirm_text)
        ok_btn.setFixedHeight(30)
        ok_btn.setCursor(Qt.PointingHandCursor)
        ok_btn.setStyleSheet(
            PRIMARY_BUTTON_QSS.replace("#8B5A2B", "#C95B42").replace("#6F4E37", "#B24B34")
        )
        ok_btn.clicked.connect(self.accept)

        btn_row.addWidget(cancel_btn)
        btn_row.addWidget(ok_btn)
        layout.addLayout(btn_row)

        self.container_layout.addWidget(body)


class MainWindow(QMainWindow):
    """加贝备忘录主窗口。"""

    MIN_EXPANDED_WIDTH = 350
    MIN_EXPANDED_HEIGHT = 440
    DEFAULT_WIDTH = 396
    DEFAULT_HEIGHT = 560
    RESIZE_MARGIN = 6

    def __init__(self, data_manager=None, events=None):
        super().__init__()
        self.events = events or AppEventBus(self)
        self.data_manager = data_manager or DataManager(events=self.events)

        self.is_collapsed = False
        self._in_collapse_transition = False
        self.is_dragging = False
        self.animation = None
        self.collapse_animation = None
        self.expand_animation = None
        self._search_anim = None

        self._drag_pos: QPoint | None = None
        self._resizing_edges = ""
        self._resize_start_mouse = QPoint()
        self._resize_start_geom = QRect()
        self._edge_cursor_active = False

        self.current_category_id = "default"
        self.search_query = ""
        self._search_expanded = False

        saved_slider = self._safe_get_setting("bg_opacity_slider", 60)
        try:
            self._initial_slider_val = max(1, min(80, int(saved_slider)))
        except (TypeError, ValueError):
            self._initial_slider_val = 60
        self._current_bg_opacity = 0.1 + (self._initial_slider_val - 1) / (80 - 1) * 0.8

        self.old_size = QSize(self.DEFAULT_WIDTH, self.DEFAULT_HEIGHT)
        self.old_pos = QPoint(120, 120)

        # 窗口尺寸/位置与透明度防抖持久化计时器
        self._geom_save_timer = QTimer(self)
        self._geom_save_timer.setSingleShot(True)
        self._geom_save_timer.setInterval(420)
        self._geom_save_timer.timeout.connect(self._persist_window_state)

        self.init_ui()
        self._restore_window_geometry()
        self.load_tasks()

        # 独立桌宠总控管理器（接管折叠化身与桌面常驻陪伴窗）
        self.pet_manager = PetManager(self, self.data_manager, self.events)

        # 到期提醒服务
        self.reminder_service = ReminderService(self.data_manager, self.events, interval_ms=30000, parent=self)
        self.events.task_overdue.connect(self.on_tasks_overdue)
        self.events.memo_summon_requested.connect(self.summon_window)
        self.events.quick_new_task_requested.connect(self.summon_and_quick_new)

        # 系统托盘与全局快捷键服务
        self.tray_service = SystemTrayService(self, pet_manager=self.pet_manager)
        self.tray_service.quick_new_task_requested.connect(self.summon_and_quick_new)
        self.tray_service.toggle_memo_requested.connect(self.toggle_visibility)
        self.tray_service.open_recycle_bin_requested.connect(self.open_recycle_bin)
        self.tray_service.open_settings_requested.connect(self.open_settings_dialog)

        self.hotkey_service = GlobalHotkeyService("ctrl+alt+m", parent=self)
        self.hotkey_service.triggered.connect(self.toggle_collapse)
        self.hotkey_service.register()

        # 安装应用级边缘鼠标侦测过滤器，实现无边框四边/四角平滑缩放，并注册退出清理钩子
        app = QApplication.instance()
        if app is not None:
            app.installEventFilter(self)
            app.aboutToQuit.connect(self._on_app_about_to_quit)

    # ==================== DataManager 安全调用契约封装 ====================
    def _safe_get_setting(self, key: str, default=None):
        getter = getattr(self.data_manager, "get_setting", None)
        return getter(key, default) if callable(getter) else default

    def _safe_set_setting(self, key: str, value) -> None:
        setter = getattr(self.data_manager, "set_setting", None)
        if callable(setter):
            setter(key, value)

    def _dm_get_sort_mode(self) -> str:
        fn = getattr(self.data_manager, "get_sort_mode", None)
        if callable(fn):
            mode = fn()
            if mode in ("manual", "due_date", "newest"):
                return mode
        saved = self._safe_get_setting("sort_mode", "manual")
        return saved if saved in ("manual", "due_date", "newest") else "manual"

    def _dm_set_sort_mode(self, mode: str) -> None:
        fn = getattr(self.data_manager, "set_sort_mode", None)
        if callable(fn):
            fn(mode)
        else:
            self._safe_set_setting("sort_mode", mode)

    def _dm_get_category_counts(self) -> dict[str, int]:
        fn = getattr(self.data_manager, "get_category_counts", None)
        if callable(fn):
            try:
                res = fn()
                if isinstance(res, dict):
                    return res
            except TypeError:
                pass

        # 安全兜底统计
        raw_tasks = getattr(self.data_manager, "tasks", [])
        active = [t for t in raw_tasks if not t.get("completed", False)]
        counts: dict[str, int] = {"default": len(active)}
        for t in active:
            cid = t.get("category_id") or "todo"
            counts[cid] = counts.get(cid, 0) + 1
        return counts

    def _dm_get_active_tasks(self) -> list[dict]:
        category_id = None if self.current_category_id == "default" else self.current_category_id
        sort_mode = self._dm_get_sort_mode()
        query = self.search_query.strip()

        try:
            return self.data_manager.get_active_tasks(
                category_id=category_id,
                search_query=query,
                sort_mode=sort_mode,
            )
        except TypeError:
            tasks = list(self.data_manager.get_active_tasks(category_id))
            if query:
                kw = query.lower()
                tasks = [t for t in tasks if kw in (t.get("content") or "").lower()]
            if sort_mode == "due_date":
                tasks.sort(
                    key=lambda t: (
                        0 if (t.get("pinned") or t.get("pin_all_first")) else 1,
                        0 if t.get("due_date") else 1,
                        t.get("due_date") or "9999",
                    )
                )
            elif sort_mode == "newest":
                tasks.sort(
                    key=lambda t: (
                        0 if (t.get("pinned") or t.get("pin_all_first")) else 1,
                        t.get("created_at") or "",
                    ),
                    reverse=False,
                )
                pinned_part = [t for t in tasks if (t.get("pinned") or t.get("pin_all_first"))]
                unpinned_part = [t for t in tasks if not (t.get("pinned") or t.get("pin_all_first"))]
                pinned_part.sort(key=lambda t: t.get("created_at") or "", reverse=True)
                unpinned_part.sort(key=lambda t: t.get("created_at") or "", reverse=True)
                tasks = pinned_part + unpinned_part
            else:
                pinned_part = [t for t in tasks if (t.get("pinned") or t.get("pin_all_first"))]
                unpinned_part = [t for t in tasks if not (t.get("pinned") or t.get("pin_all_first"))]
                tasks = pinned_part + unpinned_part
            return tasks

    def _dm_toggle_pin(self, task: dict) -> bool:
        tid = task.get("id")
        if not tid:
            return False
        toggle_fn = getattr(self.data_manager, "toggle_pin_task", None)
        if callable(toggle_fn):
            return bool(toggle_fn(tid))
        set_fn = getattr(self.data_manager, "set_task_pinned", None)
        new_state = not bool(task.get("pinned") or task.get("pin_all_first"))
        if callable(set_fn):
            return bool(set_fn(tid, new_state))
        return bool(self.data_manager.update_task(tid, pinned=new_state, pin_all_first=False))

    def _dm_reorder_in_view(self, ordered_ids: list[str]) -> None:
        reorder_view_fn = getattr(self.data_manager, "reorder_tasks_in_view", None)
        if callable(reorder_view_fn):
            reorder_view_fn(ordered_ids, self.current_category_id)
            return
        fallback_fn = getattr(self.data_manager, "reorder_tasks", None)
        if callable(fallback_fn):
            fallback_fn(ordered_ids, self.current_category_id)

    def _dm_move_category(self, category_id: str, direction: int) -> bool:
        if category_id == "default":
            return False
        move_fn = getattr(self.data_manager, "move_category", None)
        if callable(move_fn):
            return bool(move_fn(category_id, direction))

        cats = self.data_manager.get_categories()
        idx = next((i for i, c in enumerate(cats) if c.get("id") == category_id), -1)
        if idx <= 0:
            return False
        new_idx = idx + (-1 if direction < 0 else 1)
        if new_idx < 1 or new_idx >= len(cats):
            return False
        cats[idx], cats[new_idx] = cats[new_idx], cats[idx]
        if hasattr(self.data_manager, "save_tasks"):
            self.data_manager.save_tasks()
        return True

    # ==================== UI 初始化 ====================
    def init_ui(self) -> None:
        self.setWindowTitle("加贝备忘录")
        self.resize(self.DEFAULT_WIDTH, self.DEFAULT_HEIGHT)
        self.setMinimumSize(self.MIN_EXPANDED_WIDTH, self.MIN_EXPANDED_HEIGHT)

        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setMouseTracking(True)

        self.central_widget = QWidget()
        self.central_widget.setObjectName("centralWidget")
        self.central_widget.setMouseTracking(True)
        self.setCentralWidget(self.central_widget)

        self.main_layout = QHBoxLayout(self.central_widget)
        self.main_layout.setContentsMargins(0, 0, 0, 0)
        self.main_layout.setSpacing(0)

        # ==================== 左侧分类栏 ====================
        self.sidebar = CategorySidebar(self.central_widget)
        self.sidebar.category_selected.connect(self.select_category)
        self.sidebar.category_create_requested.connect(self.create_category)
        self.sidebar.category_edit_requested.connect(self.edit_category)
        self.sidebar.category_move_requested.connect(self.move_category)
        self.sidebar.category_delete_requested.connect(self.delete_category)
        self.sidebar.settings_requested.connect(self.open_settings_dialog)
        self.main_layout.addWidget(self.sidebar)

        # ==================== 右侧内容区 ====================
        self.content_area = QWidget()
        self.content_area.setObjectName("contentArea")
        self.content_area.setMouseTracking(True)
        self.content_layout = QVBoxLayout(self.content_area)
        self.content_layout.setContentsMargins(0, 0, 0, 0)
        self.content_layout.setSpacing(0)

        # 顶部工具栏
        self.title_bar = QWidget()
        self.title_bar.setObjectName("titleBar")
        self.title_bar.setFixedHeight(46)
        self.title_bar.setMouseTracking(True)
        self.title_layout = QHBoxLayout(self.title_bar)
        self.title_layout.setContentsMargins(12, 0, 8, 0)
        self.title_layout.setSpacing(4)

        self.title_label = QLabel("全部")
        self.title_label.setStyleSheet(
            "font-weight: bold; color: #4B3326; font-size: 15px; font-family: 'Microsoft YaHei', sans-serif;"
        )

        self.title_count_badge = QLabel("0")
        self.title_count_badge.setFixedHeight(18)
        self.title_count_badge.setAlignment(Qt.AlignCenter)
        self.title_count_badge.setStyleSheet("""
            QLabel {
                background-color: rgba(139, 90, 43, 0.14);
                color: #7A5A42;
                border-radius: 9px;
                padding: 0 7px;
                font-size: 11px;
                font-weight: bold;
                font-family: 'Microsoft YaHei', sans-serif;
            }
        """)

        self.search_btn = QPushButton()
        self.search_btn.setIcon(svg_icon("search", "#7A5A42", 16))
        self.search_btn.setIconSize(QSize(16, 16))
        self.search_btn.setFixedSize(26, 26)
        self.search_btn.setCursor(Qt.PointingHandCursor)
        self.search_btn.setToolTip("搜索备忘录 (Ctrl+F)")
        self.search_btn.clicked.connect(self.toggle_search_bar)

        self.sort_btn = QPushButton()
        self.sort_btn.setFixedSize(26, 26)
        self.sort_btn.setIconSize(QSize(16, 16))
        self.sort_btn.setCursor(Qt.PointingHandCursor)
        self.sort_btn.setToolTip("切换排序方式")
        self.sort_btn.clicked.connect(self.open_sort_menu)
        self._refresh_sort_button_visual()

        self.opacity_slider = QSlider(Qt.Horizontal)
        self.opacity_slider.setRange(1, 80)
        self.opacity_slider.setValue(self._initial_slider_val)
        self.opacity_slider.setFixedWidth(52)
        self.opacity_slider.setToolTip("调节背景透明度")
        self.opacity_slider.valueChanged.connect(self.change_opacity)

        self.collapse_btn = QPushButton()
        self.collapse_btn.setIcon(svg_icon("minus", "#7A5A42", 18))
        self.collapse_btn.setIconSize(QSize(18, 18))
        self.collapse_btn.setFixedSize(26, 26)
        self.collapse_btn.setCursor(Qt.PointingHandCursor)
        self.collapse_btn.setToolTip("折叠为桌面化身 (Ctrl+Alt+M)")
        self.collapse_btn.clicked.connect(self.toggle_collapse)

        self.close_btn = QPushButton()
        self.close_btn.setIcon(svg_icon("close", "#7A5A42", 17))
        self.close_btn.setIconSize(QSize(17, 17))
        self.close_btn.setFixedSize(26, 26)
        self.close_btn.setCursor(Qt.PointingHandCursor)
        self.close_btn.setToolTip("最小化到系统托盘")
        self.close_btn.clicked.connect(self.hide_to_tray)

        self.title_layout.addWidget(self.title_label)
        self.title_layout.addWidget(self.title_count_badge)
        self.title_layout.addStretch()
        self.title_layout.addWidget(self.search_btn)
        self.title_layout.addWidget(self.sort_btn)
        self.title_layout.addWidget(self.opacity_slider)
        self.title_layout.addWidget(self.collapse_btn)
        self.title_layout.addWidget(self.close_btn)

        self.content_layout.addWidget(self.title_bar)
        self.content_layout.addWidget(create_horizontal_separator())

        # 可平滑展开/收起的顶部紧凑搜索过滤栏
        self.search_panel = QWidget()
        self.search_panel.setMaximumHeight(0)
        self.search_panel.setStyleSheet("background: transparent;")
        sp_layout = QHBoxLayout(self.search_panel)
        sp_layout.setContentsMargins(10, 6, 10, 4)
        sp_layout.setSpacing(6)

        search_box = QWidget()
        search_box.setObjectName("searchInputBox")
        search_box.setAttribute(Qt.WA_StyledBackground, True)
        search_box.setFixedHeight(30)
        search_box.setStyleSheet("""
            #searchInputBox {
                background-color: rgba(255, 253, 249, 0.92);
                border: 1px solid #D7C1A8;
                border-radius: 8px;
            }
        """)
        sb_layout = QHBoxLayout(search_box)
        sb_layout.setContentsMargins(8, 0, 5, 0)
        sb_layout.setSpacing(5)

        s_icon = QLabel()
        s_icon.setPixmap(svg_icon("search", "#9A7A5F", 14).pixmap(14, 14))
        s_icon.setStyleSheet("background: transparent;")
        sb_layout.addWidget(s_icon)

        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("搜索备忘录关键词... (Esc 关闭)")
        self.search_input.setStyleSheet("""
            QLineEdit {
                background: transparent;
                border: none;
                color: #4B3326;
                font-size: 12px;
                font-family: 'Microsoft YaHei', sans-serif;
            }
        """)
        self.search_input.textChanged.connect(self._on_search_text_changed)
        self.search_input.installEventFilter(self)
        sb_layout.addWidget(self.search_input, 1)

        self.search_clear_btn = QPushButton()
        self.search_clear_btn.setIcon(svg_icon("close", "#8B5A2B", 13))
        self.search_clear_btn.setIconSize(QSize(13, 13))
        self.search_clear_btn.setFixedSize(20, 20)
        self.search_clear_btn.setCursor(Qt.PointingHandCursor)
        self.search_clear_btn.setToolTip("清空并关闭搜索")
        self.search_clear_btn.setStyleSheet("""
            QPushButton {
                background: transparent;
                border: none;
                border-radius: 10px;
                padding: 0;
            }
            QPushButton:hover {
                background: rgba(139, 90, 43, 0.14);
            }
        """)
        self.search_clear_btn.clicked.connect(self.close_search_bar)
        sb_layout.addWidget(self.search_clear_btn)

        sp_layout.addWidget(search_box)
        self.content_layout.addWidget(self.search_panel)

        # 丝滑拖拽任务列表容器
        self.task_list = TaskListWidget(self.content_area)
        self.task_list.tasks_reordered.connect(self._on_tasks_drag_reordered)
        self.content_layout.addWidget(self.task_list, 1)

        # 底部操作栏
        self.bottom_bar = QWidget()
        self.bottom_bar.setFixedHeight(52)
        self.bottom_bar.setMouseTracking(True)
        self.bottom_layout = QHBoxLayout(self.bottom_bar)
        self.bottom_layout.setContentsMargins(14, 4, 14, 10)

        self.add_btn = QPushButton("  + 添加备忘录")
        self.add_btn.setFixedHeight(36)
        self.add_btn.setCursor(Qt.PointingHandCursor)
        self.add_btn.setToolTip("快速新建备忘录 (Ctrl+N)")
        self.add_btn.setStyleSheet("""
            QPushButton {
                background-color: #8B5A2B;
                color: white;
                border: none;
                border-radius: 18px;
                padding: 0 22px;
                font-size: 13px;
                font-weight: bold;
                font-family: 'Microsoft YaHei', sans-serif;
            }
            QPushButton:hover {
                background-color: #6F4E37;
                border-radius: 18px;
            }
            QPushButton:pressed {
                background-color: #5A3D2B;
                border-radius: 18px;
            }
        """)
        self.add_btn.clicked.connect(self.add_new_task)

        self.recycle_btn = QPushButton()
        self.recycle_btn.setIcon(svg_icon("trash", "#8B5A2B", 20))
        self.recycle_btn.setIconSize(QSize(20, 20))
        self.recycle_btn.setFixedSize(36, 36)
        self.recycle_btn.setCursor(Qt.PointingHandCursor)
        self.recycle_btn.setToolTip("打开回收站")
        self.recycle_btn.setStyleSheet("""
            QPushButton {
                background-color: transparent;
                border-radius: 18px;
                padding: 0;
            }
            QPushButton:hover {
                background-color: rgba(139, 90, 43, 0.12);
            }
        """)
        self.recycle_btn.clicked.connect(self.open_recycle_bin)

        self.bottom_layout.addWidget(self.add_btn)
        self.bottom_layout.addStretch()
        self.bottom_layout.addWidget(self.recycle_btn)
        self.content_layout.addWidget(self.bottom_bar)

        self.main_layout.addWidget(self.content_area, 1)

        # 窗口内键盘快捷键绑定
        self._shortcut_new = QShortcut(QKeySequence("Ctrl+N"), self)
        self._shortcut_new.activated.connect(self.add_new_task)

        self._shortcut_find = QShortcut(QKeySequence("Ctrl+F"), self)
        self._shortcut_find.activated.connect(self.toggle_search_bar)

        self.load_categories()
        self.update_style()

    def update_style(self) -> None:
        self.central_widget.setStyleSheet(build_main_window_qss(self._current_bg_opacity))

    def change_opacity(self, value: int) -> None:
        self._current_bg_opacity = 0.1 + (value - 1) / (80 - 1) * 0.8
        if not self.is_collapsed:
            self.update_style()
            self.update()
        self._schedule_window_state_save()

    # ==================== 搜索过滤与排序切换 ====================
    def toggle_search_bar(self) -> None:
        if self.is_collapsed:
            return
        if self._search_expanded:
            if not self.search_input.hasFocus():
                self.search_input.setFocus()
                self.search_input.selectAll()
            else:
                self.close_search_bar()
        else:
            self.open_search_bar()

    def open_search_bar(self) -> None:
        self._search_expanded = True
        self.search_btn.setIcon(svg_icon("search", "#C28A45", 16))
        self.search_btn.setStyleSheet("background-color: rgba(194, 138, 69, 0.16); border-radius: 6px;")

        anim = QPropertyAnimation(self.search_panel, b"maximumHeight", self)
        anim.setDuration(160)
        anim.setStartValue(self.search_panel.maximumHeight())
        anim.setEndValue(40)
        anim.setEasingCurve(QEasingCurve.OutCubic)
        self._search_anim = anim
        anim.start()
        QTimer.singleShot(40, self.search_input.setFocus)

    def close_search_bar(self) -> None:
        if not self._search_expanded and not self.search_query:
            return
        self._search_expanded = False
        self.search_btn.setIcon(svg_icon("search", "#7A5A42", 16))
        self.search_btn.setStyleSheet("")

        if self.search_input.text():
            self.search_input.clear()
        elif self.search_query:
            self.search_query = ""
            self.load_tasks()

        anim = QPropertyAnimation(self.search_panel, b"maximumHeight", self)
        anim.setDuration(150)
        anim.setStartValue(self.search_panel.maximumHeight())
        anim.setEndValue(0)
        anim.setEasingCurve(QEasingCurve.OutCubic)
        self._search_anim = anim
        anim.start()

    def _on_search_text_changed(self, text: str) -> None:
        self.search_query = text
        self.load_tasks()

    def _refresh_sort_button_visual(self) -> None:
        mode = self._dm_get_sort_mode()
        color = "#C28A45" if mode != "manual" else "#7A5A42"
        self.sort_btn.setIcon(svg_icon("sort", color, 16))
        names = {
            "manual": "手动拖拽排序",
            "due_date": "按截止时间优先",
            "newest": "按最新创建优先",
        }
        self.sort_btn.setToolTip(f"当前排序：{names.get(mode, '手动拖拽排序')}")

    def open_sort_menu(self) -> None:
        current_mode = self._dm_get_sort_mode()
        menu = QMenu(self)
        menu.setStyleSheet(CONTEXT_MENU_QSS)

        options = [
            ("manual", "grip", "手动拖拽排序"),
            ("due_date", "clock", "按截止时间优先"),
            ("newest", "calendar", "按最新创建优先"),
        ]
        for key, icon_name, label in options:
            is_cur = key == current_mode
            icon = svg_icon("check" if is_cur else icon_name, "#8B5A2B" if is_cur else "#7A5A42", 14)
            act = menu.addAction(icon, label)
            act.triggered.connect(lambda _checked=False, m=key: self.set_sort_mode(m))

        menu.exec(self.sort_btn.mapToGlobal(QPoint(0, self.sort_btn.height() + 4)))

    def set_sort_mode(self, mode: str) -> None:
        if mode not in ("manual", "due_date", "newest"):
            return
        self._dm_set_sort_mode(mode)
        self._refresh_sort_button_visual()
        self.load_tasks()

    # ==================== 分类管理 ====================
    def load_categories(self) -> None:
        categories = self.data_manager.get_categories()
        counts = self._dm_get_category_counts()
        self.sidebar.render_categories(categories, self.current_category_id, counts=counts)

    def refresh_counts_and_header(self, visible_count: int | None = None) -> None:
        counts = self._dm_get_category_counts()
        self.sidebar.update_counts(counts)
        if visible_count is None:
            visible_count = counts.get(self.current_category_id, 0)
        self.title_count_badge.setText(str(visible_count))

    def select_category(self, category: dict) -> None:
        self.current_category_id = category["id"]
        self.sidebar.set_selected(category["id"])
        self.title_label.setText(category["name"])
        self.load_tasks(preserve_scroll=False)

    def create_category(self) -> None:
        dlg = CategoryDialog(parent=self)
        if dlg.exec():
            res = dlg.get_result()
            if res:
                new_cat = self.data_manager.add_category(
                    name=res["name"],
                    type_name="custom",
                    color=res["color"],
                    icon=res.get("icon", "tag"),
                )
                if new_cat and isinstance(new_cat, dict):
                    self.current_category_id = new_cat["id"]
                    self.title_label.setText(new_cat["name"])
                self.load_categories()
                self.load_tasks(preserve_scroll=False)

    def edit_category(self, category: dict) -> None:
        dlg = CategoryDialog(parent=self, category=category)
        if dlg.exec():
            res = dlg.get_result()
            if res:
                self.data_manager.update_category(
                    category["id"],
                    name=res["name"],
                    color=res["color"],
                )
                if self.current_category_id == category["id"]:
                    self.title_label.setText(res["name"])
                self.load_categories()
                self.load_tasks()

    def move_category(self, category: dict, direction: int) -> None:
        if self._dm_move_category(category["id"], direction):
            self.load_categories()
            if self.current_category_id == "default":
                self.load_tasks()

    def delete_category(self, category: dict) -> None:
        dlg = _ConfirmDeleteDialog(
            title="删除分类",
            message=f"确定删除分类「{category['name']}」吗？\n该分类下的未完成备忘录将自动移入「便签」。",
            confirm_text="删除分类",
            parent=self,
        )
        if dlg.exec():
            self.data_manager.delete_category(category["id"])
            if self.current_category_id == category["id"]:
                self.current_category_id = "default"
                self.title_label.setText("全部")
            self.load_categories()
            self.load_tasks()

    # ==================== 任务 CRUD 与拖拽重排联动 ====================
    def load_tasks(self, highlight_task_id: str | None = None, *, preserve_scroll: bool = True) -> None:
        tasks = self._dm_get_active_tasks()
        sort_mode = self._dm_get_sort_mode()
        self.task_list.render_tasks(
            tasks,
            data_manager=self.data_manager,
            current_category_id=self.current_category_id,
            sort_mode=sort_mode,
            search_query=self.search_query,
            on_complete=self.complete_task,
            on_edit=self.edit_task,
            on_toggle_pin=self.toggle_pin_task,
            on_delete=self.delete_task_permanently,
            on_category_changed=self._on_task_category_changed,
            on_updated=self._on_task_inline_updated,
            highlight_task_id=highlight_task_id,
            preserve_scroll=preserve_scroll,
        )
        self.refresh_counts_and_header(visible_count=len(tasks))

    def add_new_task(self) -> None:
        if self.is_collapsed:
            self.summon_and_quick_new()
            return
        temp_task = {
            "id": None,
            "content": "",
            "due_date": None,
            "link": None,
            "category_id": "todo" if self.current_category_id == "default" else self.current_category_id,
            "tail_in_all": self.current_category_id != "default",
        }
        self.task_list.insert_new_task_editor(
            temp_task,
            data_manager=self.data_manager,
            current_category_id=self.current_category_id,
            sort_mode=self._dm_get_sort_mode(),
            on_created=self.save_new_task,
            on_complete=self.complete_task,
            on_edit=self.edit_task,
        )

    def save_new_task(self, content: str, temp_task: dict) -> None:
        category_id = temp_task.get("category_id") or "todo"
        due_date = temp_task.get("due_date")
        link = temp_task.get("link")
        created = None
        try:
            created = self.data_manager.add_task(
                content=content,
                due_date=due_date,
                link=link,
                category_id=category_id,
                pinned=bool(temp_task.get("pinned", False)),
            )
        except TypeError:
            created = self.data_manager.add_task(
                content=content,
                due_date=due_date,
                link=link,
                category_id=category_id,
                tail_in_all=bool(temp_task.get("tail_in_all")),
            )

        # 若在特定分类下新建了一条属于其它分类的备忘录，自动切换到对应分类或保持清晰反馈
        new_id = created.get("id") if isinstance(created, dict) else None
        self.load_categories()
        self.load_tasks(highlight_task_id=new_id)

    def edit_task(self, task: dict) -> None:
        tid = task.get("id")
        if tid:
            self.task_list.edit_task_by_id(tid)

    def toggle_pin_task(self, task: dict) -> None:
        tid = task.get("id")
        if self._dm_toggle_pin(task):
            self.load_tasks(highlight_task_id=tid)

    def complete_task(self, task: dict) -> None:
        tid = task.get("id")
        if tid:
            self.data_manager.complete_task(tid)
            self.load_categories()
            self.load_tasks()

    def delete_task_permanently(self, task: dict) -> None:
        tid = task.get("id")
        if not tid:
            return
        self.data_manager.delete_permanently(tid)
        self.load_categories()
        self.load_tasks()

    def _on_task_category_changed(self, task: dict, _new_cid: str) -> None:
        self.load_categories()
        self.load_tasks(highlight_task_id=task.get("id"))

    def _on_task_inline_updated(self, task: dict, structural_change: bool) -> None:
        self.load_categories()
        if structural_change or self.search_query.strip() or self._dm_get_sort_mode() != "manual":
            self.load_tasks(highlight_task_id=task.get("id"))

    def _on_tasks_drag_reordered(self, ordered_ids: list[str]) -> None:
        self._dm_reorder_in_view(ordered_ids)
        self.load_tasks()

    # ==================== 弹窗、唤醒与折叠状态切换 ====================
    def open_settings_dialog(self) -> None:
        from ui.settings_dialog import SettingsDialog

        dialog = SettingsDialog(self, self)
        if self.isVisible() and not self.is_collapsed:
            btn = self.sidebar.settings_btn
            button_pos = btn.mapToGlobal(QPoint(btn.width() + 6, -dialog.height() + btn.height()))
            screen = QApplication.primaryScreen().availableGeometry()
            x = max(screen.left() + 8, min(button_pos.x(), screen.right() - dialog.width() - 8))
            y = max(screen.top() + 8, min(button_pos.y(), screen.bottom() - dialog.height() - 8))
            dialog.move(x, y)
        dialog.exec()

    def open_recycle_bin(self) -> None:
        from ui.recycle_bin import RecycleBinDialog

        dialog = RecycleBinDialog(self.data_manager, self)
        dialog.exec()
        self.load_categories()
        self.load_tasks()

    def summon_window(self) -> None:
        if not self.isVisible():
            self.showNormal()
        if self.is_collapsed:
            self.toggle_collapse()
        if hasattr(self, "pet_manager") and self.pet_manager is not None:
            self.pet_manager.on_memo_visibility_changed()
        self.raise_()
        self.activateWindow()

    def summon_and_quick_new(self) -> None:
        was_collapsed = self.is_collapsed
        self.summon_window()
        if was_collapsed:
            QTimer.singleShot(260, self.add_new_task)
        else:
            self.add_new_task()

    def save_collapsed_pet_pos(self, pos: QPoint, edge: str | None = None) -> None:
        self._last_collapsed_pos = QPoint(pos)
        if edge is None and self.pet_manager.collapse_button is not None:
            edge = self.pet_manager.collapse_button.edge_controller.peek_side
        self._last_collapsed_edge = edge
        self._safe_set_setting("collapsed_pet_pos", [int(pos.x()), int(pos.y())])
        self._safe_set_setting("collapsed_pet_edge", edge)

    def toggle_collapse(self) -> None:
        if not self.is_collapsed:
            self.old_size = self.size()
            self.old_pos = self.pos()
            self._in_collapse_transition = True
            self._clear_resize_cursor()

            # 折叠前临时放开最小尺寸约束，允许平滑缩小至桌宠图标尺寸
            self.setMinimumSize(1, 1)

            collapse_btn_widget = self.pet_manager.ensure_collapse_button()
            icon_size = collapse_btn_widget.apply_avatar_mode()
            icon_width, icon_height = icon_size.width(), icon_size.height()

            screen_obj = QApplication.screenAt(self.geometry().center()) or QApplication.primaryScreen()
            screen = screen_obj.availableGeometry()
            left_edge = screen.left()
            right_edge = screen.left() + screen.width()
            top_edge = screen.top()
            bottom_edge = screen.top() + screen.height()

            pad_l, pad_t, pad_r, pad_b = (
                collapse_btn_widget.renderer.get_edge_padding_ratios()
                if collapse_btn_widget.renderer is not None
                else (0.0, 0.0, 0.0, 0.0)
            )
            pl = int(round(icon_width * pad_l))
            pt = int(round(icon_height * pad_t))
            pr = int(round(icon_width * pad_r))
            pb = int(round(icon_height * pad_b))
            min_x = left_edge - pl if pl > 0 else left_edge
            max_x = right_edge - icon_width + pr if pr > 0 else right_edge - icon_width
            min_y = top_edge - pt if pt > 0 else top_edge
            max_y = bottom_edge - icon_height + pb if pb > 0 else bottom_edge - icon_height

            saved_pos = getattr(self, "_last_collapsed_pos", None)
            saved_edge = getattr(self, "_last_collapsed_edge", None)
            if saved_pos is None:
                raw_pos = self._safe_get_setting("collapsed_pet_pos", None)
                if isinstance(raw_pos, list) and len(raw_pos) == 2:
                    saved_pos = QPoint(int(raw_pos[0]), int(raw_pos[1]))
                    saved_edge = self._safe_get_setting("collapsed_pet_edge", None)

            if saved_pos is not None:
                if saved_edge == "left" and self.pet_manager.is_edge_peek_enabled():
                    current_edge = "left"
                    target_x = left_edge
                    target_y = max(top_edge + 4, min(saved_pos.y(), bottom_edge - icon_height - 4))
                elif saved_edge == "right" and self.pet_manager.is_edge_peek_enabled():
                    current_edge = "right"
                    target_x = right_edge - icon_width
                    target_y = max(top_edge + 4, min(saved_pos.y(), bottom_edge - icon_height - 4))
                else:
                    current_edge = None
                    target_x = max(min_x, min(saved_pos.x(), max_x))
                    target_y = max(min_y, min(saved_pos.y(), max_y))
            else:
                # 首次折叠且尚无历史位置：停留在当前备忘录中心附近，不强制贴边探头
                center_x = self.x() + self.width() / 2
                center_y = self.y() + self.height() / 2
                current_edge = None
                target_x = max(min_x, min(int(center_x - icon_width / 2), max_x))
                target_y = max(min_y, min(int(center_y - icon_height / 2), max_y))

            self.sidebar.hide()
            self.content_area.hide()

            collapse_btn_widget.set_edge(current_edge)
            collapse_btn_widget.show()
            self.central_widget.setStyleSheet(COLLAPSED_CENTRAL_QSS)

            self.collapse_animation = QPropertyAnimation(self, b"geometry", self)
            self.collapse_animation.setDuration(240)
            self.collapse_animation.setEasingCurve(QEasingCurve.OutCubic)
            self.collapse_animation.setStartValue(QRect(self.pos(), self.size()))
            self.collapse_animation.setEndValue(QRect(target_x, target_y, icon_width, icon_height))
            self.collapse_animation.finished.connect(self._on_collapse_anim_finished)
            self.collapse_animation.start()

            self.is_collapsed = True
            self.events.memo_collapsed_changed.emit(True)
        else:
            # 展开前先记住当前桌宠位置与是否贴边，下次折叠时精准回到此处
            cb = self.pet_manager.collapse_button
            cur_edge = None
            if cb is not None:
                cur_edge = cb.edge_controller.peek_side or getattr(cb, "_edge", None)
            self.save_collapsed_pet_pos(self.pos(), edge=cur_edge)

            self._in_collapse_transition = True
            if self.pet_manager.collapse_button is not None:
                self.pet_manager.collapse_button.stop_animations()
                self.pet_manager.collapse_button.hide()

            self.update_style()
            self.sidebar.show()
            self.content_area.show()

            target_rect = self._clamp_rect_to_screen(QRect(self.old_pos, self.old_size))

            self.expand_animation = QPropertyAnimation(self, b"geometry", self)
            self.expand_animation.setDuration(240)
            self.expand_animation.setEasingCurve(QEasingCurve.OutCubic)
            self.expand_animation.setStartValue(QRect(self.pos(), self.size()))
            self.expand_animation.setEndValue(target_rect)
            self.expand_animation.finished.connect(self._on_expand_anim_finished)
            self.expand_animation.start()

            self.is_collapsed = False
            self.events.memo_collapsed_changed.emit(False)

    def _on_collapse_anim_finished(self) -> None:
        self._in_collapse_transition = False
        self.apply_rounded_mask()

    def _on_expand_anim_finished(self) -> None:
        self._in_collapse_transition = False
        self.setMinimumSize(self.MIN_EXPANDED_WIDTH, self.MIN_EXPANDED_HEIGHT)
        self.apply_rounded_mask()
        self._schedule_window_state_save()

    # ==================== 窗口尺寸位置记忆与防越界保护 ====================
    def _clamp_rect_to_screen(self, rect: QRect) -> QRect:
        w = max(self.MIN_EXPANDED_WIDTH, rect.width())
        h = max(self.MIN_EXPANDED_HEIGHT, rect.height())

        screen_obj = QApplication.screenAt(rect.center()) or QApplication.primaryScreen()
        if screen_obj is None:
            return QRect(rect.x(), rect.y(), w, h)

        avail = screen_obj.availableGeometry()
        w = min(w, max(self.MIN_EXPANDED_WIDTH, avail.width() - 16))
        h = min(h, max(self.MIN_EXPANDED_HEIGHT, avail.height() - 16))
        x = max(avail.left() + 4, min(rect.x(), avail.right() - w - 4))
        y = max(avail.top() + 4, min(rect.y(), avail.bottom() - h - 4))
        return QRect(x, y, w, h)

    def _restore_window_geometry(self) -> None:
        geom = self._safe_get_setting("window_geometry", None)
        if isinstance(geom, dict):
            try:
                raw_rect = QRect(
                    int(geom.get("x", 120)),
                    int(geom.get("y", 120)),
                    int(geom.get("width", self.DEFAULT_WIDTH)),
                    int(geom.get("height", self.DEFAULT_HEIGHT)),
                )
                safe_rect = self._clamp_rect_to_screen(raw_rect)
                self.setGeometry(safe_rect)
                self.old_pos = safe_rect.topLeft()
                self.old_size = safe_rect.size()
                return
            except (TypeError, ValueError):
                pass

        screen = QApplication.primaryScreen()
        if screen is not None:
            avail = screen.availableGeometry()
            x = avail.right() - self.DEFAULT_WIDTH - 48
            y = avail.top() + max(48, (avail.height() - self.DEFAULT_HEIGHT) // 4)
            self.setGeometry(x, y, self.DEFAULT_WIDTH, self.DEFAULT_HEIGHT)
            self.old_pos = self.pos()
            self.old_size = self.size()

    def _schedule_window_state_save(self) -> None:
        if self.is_collapsed or self._in_collapse_transition or not self.isVisible():
            return
        self._geom_save_timer.start()

    def _persist_window_state(self) -> None:
        if self.is_collapsed or self._in_collapse_transition:
            return
        g = self.geometry()
        if g.width() >= self.MIN_EXPANDED_WIDTH and g.height() >= self.MIN_EXPANDED_HEIGHT:
            self._safe_set_setting(
                "window_geometry",
                {
                    "x": g.x(),
                    "y": g.y(),
                    "width": g.width(),
                    "height": g.height(),
                },
            )
        self._safe_set_setting("bg_opacity_slider", int(self.opacity_slider.value()))

    # ==================== 无边框四边/四角拖拽调整大小 ====================
    def _hit_test_resize_edges(self, win_pos: QPoint) -> str:
        if self.is_collapsed or self._in_collapse_transition:
            return ""
        r = self.rect()
        m = self.RESIZE_MARGIN
        x, y, w, h = win_pos.x(), win_pos.y(), r.width(), r.height()
        if x < 0 or y < 0 or x > w or y > h:
            return ""

        edges = ""
        if y <= m:
            edges += "T"
        elif y >= h - m:
            edges += "B"
        if x <= m:
            edges += "L"
        elif x >= w - m:
            edges += "R"
        return edges

    @staticmethod
    def _cursor_for_edges(edges: str):
        if edges in ("TL", "BR"):
            return Qt.SizeFDiagCursor
        if edges in ("TR", "BL"):
            return Qt.SizeBDiagCursor
        if edges in ("L", "R"):
            return Qt.SizeHorCursor
        if edges in ("T", "B"):
            return Qt.SizeVerCursor
        return None

    def _set_resize_cursor(self, cursor_shape) -> None:
        if not self._edge_cursor_active:
            QApplication.setOverrideCursor(cursor_shape)
            self._edge_cursor_active = True
        else:
            QApplication.changeOverrideCursor(cursor_shape)

    def _clear_resize_cursor(self) -> None:
        if self._edge_cursor_active:
            QApplication.restoreOverrideCursor()
            self._edge_cursor_active = False

    def _apply_edge_resize(self, global_pos: QPoint) -> None:
        delta = global_pos - self._resize_start_mouse
        start = QRect(self._resize_start_geom)
        left, top, right, bottom = start.left(), start.top(), start.right(), start.bottom()

        if "L" in self._resizing_edges:
            max_left = right - self.MIN_EXPANDED_WIDTH + 1
            left = min(max_left, left + delta.x())
        elif "R" in self._resizing_edges:
            min_right = left + self.MIN_EXPANDED_WIDTH - 1
            right = max(min_right, right + delta.x())

        if "T" in self._resizing_edges:
            max_top = bottom - self.MIN_EXPANDED_HEIGHT + 1
            top = min(max_top, top + delta.y())
        elif "B" in self._resizing_edges:
            min_bottom = top + self.MIN_EXPANDED_HEIGHT - 1
            bottom = max(min_bottom, bottom + delta.y())

        new_rect = QRect(QPoint(left, top), QPoint(right, bottom))
        if new_rect != self.geometry():
            self.setGeometry(new_rect)

    def eventFilter(self, watched, event) -> bool:
        # 1. 搜索输入框 Esc 关闭并清空
        if watched is self.search_input and event.type() == QEvent.KeyPress:
            if event.key() == Qt.Key_Escape:
                self.close_search_bar()
                return True

        # 2. 主窗口四边/四角拖拽缩放拦截（卡片正在拖拽重排时绝不拦截）
        task_list = getattr(self, "task_list", None)
        if task_list is not None and getattr(task_list, "_is_dragging_card", False):
            return super().eventFilter(watched, event)

        if isinstance(watched, QWidget) and watched.window() is self and not self.is_collapsed:
            etype = event.type()
            if etype == QEvent.MouseMove:
                global_pos = event.globalPosition().toPoint()
                if self._resizing_edges:
                    self._apply_edge_resize(global_pos)
                    return True
                if event.buttons() == Qt.NoButton:
                    win_pos = self.mapFromGlobal(global_pos)
                    edges = self._hit_test_resize_edges(win_pos)
                    cursor_shape = self._cursor_for_edges(edges)
                    if cursor_shape is not None:
                        self._set_resize_cursor(cursor_shape)
                    else:
                        self._clear_resize_cursor()
            elif etype == QEvent.MouseButtonPress and event.button() == Qt.LeftButton:
                global_pos = event.globalPosition().toPoint()
                win_pos = self.mapFromGlobal(global_pos)
                edges = self._hit_test_resize_edges(win_pos)
                if edges:
                    self._resizing_edges = edges
                    self._resize_start_mouse = global_pos
                    self._resize_start_geom = self.geometry()
                    self.is_dragging = True
                    cursor_shape = self._cursor_for_edges(edges)
                    if cursor_shape is not None:
                        self._set_resize_cursor(cursor_shape)
                    return True
            elif etype == QEvent.MouseButtonRelease and event.button() == Qt.LeftButton:
                if self._resizing_edges:
                    self._resizing_edges = ""
                    self.is_dragging = False
                    self.old_size = self.size()
                    self.old_pos = self.pos()
                    self._clear_resize_cursor()
                    self._schedule_window_state_save()
                    return True
            elif etype == QEvent.Leave and watched is self and not self._resizing_edges:
                self._clear_resize_cursor()

        return super().eventFilter(watched, event)

    # ==================== 提醒、显隐与窗口移动事件 ====================
    def on_tasks_overdue(self, _overdue_tasks: list) -> None:
        if self.is_dragging or not self.isVisible():
            return
        self.load_tasks()
        self.shake_window()

    def shake_window(self) -> None:
        if self.animation and self.animation.state() == QPropertyAnimation.Running:
            return

        self.animation = QPropertyAnimation(self, b"pos", self)
        self.animation.setDuration(500)
        self.animation.setLoopCount(3)
        self.animation.setEasingCurve(QEasingCurve.InOutSine)

        p = self.pos()
        self.animation.setKeyValueAt(0, p)
        self.animation.setKeyValueAt(0.25, p + QPoint(5, 0))
        self.animation.setKeyValueAt(0.5, p + QPoint(-5, 0))
        self.animation.setKeyValueAt(0.75, p + QPoint(5, 0))
        self.animation.setKeyValueAt(1, p)
        self.animation.start()

        if not self.is_collapsed:
            original_style = self.central_widget.styleSheet()
            self.central_widget.setStyleSheet(ALERT_SHAKE_QSS)
            QTimer.singleShot(
                1500,
                lambda: not self.is_collapsed and self.central_widget.setStyleSheet(original_style),
            )

    def toggle_visibility(self) -> None:
        if self.isVisible():
            self.hide()
        else:
            self.showNormal()
            self.raise_()
            self.activateWindow()
        if hasattr(self, "pet_manager") and self.pet_manager is not None:
            self.pet_manager.on_memo_visibility_changed()

    def hide_to_tray(self) -> None:
        self._clear_resize_cursor()
        self.hide()
        if hasattr(self, "pet_manager") and self.pet_manager is not None:
            self.pet_manager.on_memo_visibility_changed()

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.LeftButton and not self._resizing_edges:
            # 若点击位置处于任务卡片上，绝不触发主窗口拖动
            if not self.is_collapsed and hasattr(self, "task_list"):
                global_pt = event.globalPosition().toPoint()
                target_w = QApplication.widgetAt(global_pt)
                curr = target_w
                while curr is not None and curr is not self:
                    if curr.__class__.__name__ == "TaskItemWidget":
                        return
                    curr = curr.parentWidget()
            self._drag_pos = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            self.is_dragging = True
            event.accept()

    def mouseMoveEvent(self, event) -> None:
        if event.buttons() == Qt.LeftButton and self._drag_pos and not self._resizing_edges:
            self.move(event.globalPosition().toPoint() - self._drag_pos)
            event.accept()

    def mouseReleaseEvent(self, event) -> None:
        if self._drag_pos is not None:
            self._drag_pos = None
            self.is_dragging = False
            if not self.is_collapsed:
                self.old_pos = self.pos()
                self._schedule_window_state_save()

    def moveEvent(self, event) -> None:
        super().moveEvent(event)
        self._schedule_window_state_save()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if hasattr(self, "pet_manager") and self.pet_manager is not None:
            self.pet_manager.on_memo_visibility_changed()
        QTimer.singleShot(30, self.apply_rounded_mask)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self.apply_rounded_mask()
        self._schedule_window_state_save()

    def _on_app_about_to_quit(self) -> None:
        if self._geom_save_timer.isActive():
            self._geom_save_timer.stop()
            self._persist_window_state()
        self.reminder_service.stop()
        self.pet_manager.shutdown()
        self.hotkey_service.unregister()

    def closeEvent(self, event) -> None:
        self._clear_resize_cursor()
        app = QApplication.instance()
        if app is not None:
            app.removeEventFilter(self)
        super().closeEvent(event)

    def apply_rounded_mask(self) -> None:
        if self.is_collapsed:
            btn = getattr(self, "pet_manager", None)
            cb = btn.collapse_button if btn is not None else None
            if cb is not None and cb.renderer is not None and cb.renderer.uses_internal_peek():
                self.clearMask()
                return
        radius = 12 if self.is_collapsed else 14
        apply_rounded_bitmap_mask(self, radius=radius)


if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    sys.exit(app.exec())
