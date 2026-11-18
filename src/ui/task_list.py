"""丝滑拖拽重排任务列表容器与温润书卷风空状态组件。"""
import time
from PySide6.QtCore import QPoint, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QSizePolicy,
    QToolTip,
    QVBoxLayout,
    QWidget,
)

from ui.common.animations import fade_in_widget
from ui.common.icons import svg_icon
from ui.common.theme import SCROLLBAR_WARM_QSS
from ui.task_item import TaskItemWidget


class _SectionHeaderWidget(QWidget):
    """置顶区与非置顶区之间的极轻巧微型分组小标题与柔和分隔线。"""

    def __init__(self, title: str, is_pinned_header: bool = False, count: int = 0, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.setFixedHeight(22)

        row = QHBoxLayout(self)
        row.setContentsMargins(4, 2, 4, 0)
        row.setSpacing(5)

        if is_pinned_header:
            icon_lbl = QLabel()
            icon_lbl.setPixmap(svg_icon("pin-filled", "#C28A45", 12).pixmap(12, 12))
            icon_lbl.setStyleSheet("background: transparent;")
            row.addWidget(icon_lbl)

        text = f"{title} · {count}" if count > 0 else title
        color = "#8B5A2B" if is_pinned_header else "#9A7A5F"
        lbl = QLabel(text)
        lbl.setStyleSheet(
            f"font-size: 11px; font-weight: bold; color: {color}; background: transparent; font-family: 'Microsoft YaHei';"
        )
        row.addWidget(lbl)

        line = QWidget()
        line.setFixedHeight(1)
        line.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        line.setStyleSheet("background-color: rgba(139, 90, 43, 0.14);")
        row.addWidget(line, 1)


class _EmptyStateWidget(QWidget):
    """温润书卷风空状态展示组件（区分无任务与搜索无结果两种情境）。"""

    def __init__(self, is_search: bool = False, parent=None):
        super().__init__(parent)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setMinimumHeight(240)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 36, 20, 36)
        layout.setSpacing(10)
        layout.addStretch(1)

        # 圆形柔光图标底座
        badge = QLabel()
        badge.setFixedSize(68, 68)
        badge.setAlignment(Qt.AlignCenter)
        icon_name = "search" if is_search else "book"
        badge.setPixmap(svg_icon(icon_name, "#C28A45", 34, stroke_width=1.7).pixmap(34, 34))
        badge.setStyleSheet("""
            QLabel {
                background-color: rgba(194, 138, 69, 0.13);
                border: 1px solid rgba(194, 138, 69, 0.24);
                border-radius: 34px;
            }
        """)
        layout.addWidget(badge, 0, Qt.AlignCenter)

        layout.addSpacing(4)

        if is_search:
            main_text = "没有找到匹配的备忘录"
            sub_text = "换个关键词试试，或按 Esc 清空搜索"
        else:
            main_text = "这里空空如也～"
            sub_text = "点击下方「+ 添加备忘录」记录新的灵感"

        title_lbl = QLabel(main_text)
        title_lbl.setAlignment(Qt.AlignCenter)
        title_lbl.setStyleSheet(
            "font-size: 14px; font-weight: bold; color: #5A3D2B; background: transparent; font-family: 'Microsoft YaHei';"
        )
        layout.addWidget(title_lbl)

        sub_lbl = QLabel(sub_text)
        sub_lbl.setAlignment(Qt.AlignCenter)
        sub_lbl.setWordWrap(True)
        sub_lbl.setStyleSheet(
            "font-size: 12px; color: #9A7A5F; background: transparent; line-height: 1.5; font-family: 'Microsoft YaHei';"
        )
        layout.addWidget(sub_lbl)

        layout.addStretch(2)


class _DropIndicatorLine(QWidget):
    """目标插入间隙的暖琥珀色圆角指示线（3px 高 #8B5A2B + 两端圆点）。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.setFixedHeight(12)
        self.hide()

    def paintEvent(self, _event) -> None:
        w = self.width()
        if w <= 12:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)

        cy = self.height() / 2.0
        amber = QColor("#8B5A2B")
        halo = QColor("#FFF8EE")

        # 中央 3px 暖琥珀圆角横线
        bar_rect = QRectF(5.0, cy - 1.5, w - 10.0, 3.0)
        painter.setPen(Qt.NoPen)
        painter.setBrush(amber)
        painter.drawRoundedRect(bar_rect, 1.5, 1.5)

        # 两端圆点（带柔和浅边衬托）
        dot_r = 3.8
        for cx in (5.0, w - 5.0):
            painter.setBrush(halo)
            painter.drawEllipse(QRectF(cx - dot_r - 1.0, cy - dot_r - 1.0, (dot_r + 1.0) * 2, (dot_r + 1.0) * 2))
            painter.setBrush(amber)
            painter.drawEllipse(QRectF(cx - dot_r, cy - dot_r, dot_r * 2, dot_r * 2))

        painter.end()


class _FloatingGhostCard(QWidget):
    """拖拽期间跟随光标移动的半透明圆角浮动快照预览层（0.85 透明度 + 柔和投影）。"""

    SHADOW_PAD = 8

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self._snapshot: QPixmap | None = None
        self._card_size = QSize(200, 60)
        self.hide()

    def set_snapshot(self, pixmap: QPixmap, logical_size: QSize) -> None:
        self._snapshot = pixmap
        self._card_size = logical_size
        pad = self.SHADOW_PAD
        self.setFixedSize(logical_size.width() + pad * 2, logical_size.height() + pad * 2)
        self.update()

    def paintEvent(self, _event) -> None:
        if not self._snapshot:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setRenderHint(QPainter.SmoothPixmapTransform)

        pad = self.SHADOW_PAD
        cw, ch = self._card_size.width(), self._card_size.height()
        card_rect = QRectF(pad, pad, cw, ch)

        # 绘制多层柔和暖棕投影（避免透明顶层窗口下 QGraphicsEffect 兼容闪烁）
        for spread, alpha, y_off in ((6.0, 14, 3.0), (3.5, 24, 2.0), (1.5, 36, 1.0)):
            s_rect = card_rect.adjusted(-spread, -spread + y_off, spread, spread + y_off)
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(75, 51, 38, alpha))
            painter.drawRoundedRect(s_rect, 10.0 + spread * 0.5, 10.0 + spread * 0.5)

        # 0.85 透明度绘制卡片快照
        painter.setOpacity(0.85)
        painter.drawPixmap(int(pad), int(pad), self._snapshot)

        # 暖金高亮描边增强浮起感
        painter.setOpacity(0.92)
        painter.setBrush(Qt.NoBrush)
        painter.setPen(QPen(QColor("#C28A45"), 1.5))
        painter.drawRoundedRect(card_rect.adjusted(0.5, 0.5, -0.5, -0.5), 10.0, 10.0)
        painter.end()


class TaskListWidget(QScrollArea):
    """支持丝滑鼠标拖拽重排、置顶分区约束、边缘自动滚屏与温润空状态的任务列表容器。"""

    tasks_reordered = Signal(list)

    EDGE_SCROLL_ZONE = 36
    DRAG_THRESHOLD_BODY = 7
    DRAG_THRESHOLD_GRIP = 3

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.setStyleSheet(f"QScrollArea {{ background: transparent; border: none; }} {SCROLLBAR_WARM_QSS}")

        self.container = QWidget()
        self.container.setStyleSheet("background: transparent;")
        self.container.setMinimumWidth(1)
        self.list_layout = QVBoxLayout(self.container)
        self.list_layout.setAlignment(Qt.AlignTop)
        self.list_layout.setContentsMargins(10, 8, 10, 12)
        self.list_layout.setSpacing(8)
        self.setWidget(self.container)

        # 拖拽视觉浮层组件
        self._drop_indicator = _DropIndicatorLine(self.container)
        self._ghost_card = _FloatingGhostCard(self.viewport())

        # 渲染与拖拽状态
        self._sort_mode = "manual"
        self._search_query = ""
        self._current_category_id = "default"
        self._empty_widget: _EmptyStateWidget | None = None

        self._pressed_card: TaskItemWidget | None = None
        self._press_global_pos = QPoint()
        self._press_offset_in_card = QPoint()
        self._press_on_grip = False
        self._is_dragging_card = False
        self._cursor_overridden = False
        self._non_manual_tip_shown = False
        self._drag_initial_ids: list[str] = []
        self._last_drag_global_pos = QPoint()
        self._target_insert_index = 0
        self._last_drag_end_ts = 0.0

        self._auto_scroll_timer = QTimer(self)
        self._auto_scroll_timer.setInterval(16)
        self._auto_scroll_timer.timeout.connect(self._on_auto_scroll_tick)

    # ==================== 列表渲染与新建/编辑控制 ====================
    def render_tasks(
        self,
        tasks: list[dict],
        *,
        data_manager=None,
        current_category_id: str = "default",
        sort_mode: str = "manual",
        search_query: str = "",
        on_complete=None,
        on_edit=None,
        on_toggle_pin=None,
        on_delete=None,
        on_category_changed=None,
        on_updated=None,
        highlight_task_id: str | None = None,
        preserve_scroll: bool = True,
    ) -> None:
        if self._is_dragging_card:
            self._cancel_active_drag()

        old_scroll_val = self.verticalScrollBar().value() if preserve_scroll else 0

        self._current_category_id = current_category_id
        self._sort_mode = sort_mode or "manual"
        self._search_query = search_query or ""
        self._empty_widget = None

        while self.list_layout.count():
            item = self.list_layout.takeAt(0)
            w = item.widget()
            if w is not None and w is not self._drop_indicator:
                w.hide()
                w.setParent(None)
                w.deleteLater()

        if not tasks:
            self._show_empty_state()
            return

        pinned_tasks = [t for t in tasks if t.get("pinned") or t.get("pin_all_first")]
        unpinned_tasks = [t for t in tasks if not (t.get("pinned") or t.get("pin_all_first"))]
        show_both_headers = bool(pinned_tasks) and bool(unpinned_tasks)

        def _make_card(t: dict) -> TaskItemWidget:
            card = TaskItemWidget(
                t,
                on_complete=on_complete,
                on_edit=on_edit,
                data_manager=data_manager,
                parent=self.container,
                is_new=False,
                on_toggle_pin=on_toggle_pin,
                on_delete=on_delete,
                on_category_changed=on_category_changed,
                on_updated=on_updated,
                current_view_category_id=current_category_id,
                sort_mode=self._sort_mode,
                search_keyword=self._search_query,
            )
            card.set_drag_host(self)
            if highlight_task_id and t.get("id") == highlight_task_id:
                fade_in_widget(card, duration_ms=170)
            return card

        if show_both_headers:
            self.list_layout.addWidget(
                _SectionHeaderWidget("已置顶", is_pinned_header=True, count=len(pinned_tasks), parent=self.container)
            )
            for t in pinned_tasks:
                self.list_layout.addWidget(_make_card(t))

            self.list_layout.addWidget(
                _SectionHeaderWidget("待办事项", is_pinned_header=False, count=len(unpinned_tasks), parent=self.container)
            )
            for t in unpinned_tasks:
                self.list_layout.addWidget(_make_card(t))
        else:
            for t in tasks:
                self.list_layout.addWidget(_make_card(t))

        if preserve_scroll and old_scroll_val > 0:
            self.list_layout.activate()
            self.container.adjustSize()
            self.verticalScrollBar().setValue(old_scroll_val)
            QTimer.singleShot(0, lambda val=old_scroll_val: self.verticalScrollBar().setValue(val))

    def _show_empty_state(self) -> None:
        if self._empty_widget is not None:
            return
        self._empty_widget = _EmptyStateWidget(is_search=bool(self._search_query.strip()), parent=self.container)
        self.list_layout.addWidget(self._empty_widget)
        fade_in_widget(self._empty_widget, duration_ms=160)

    def _remove_empty_state(self) -> None:
        if self._empty_widget is not None:
            self.list_layout.removeWidget(self._empty_widget)
            self._empty_widget.hide()
            self._empty_widget.setParent(None)
            self._empty_widget.deleteLater()
            self._empty_widget = None

    def insert_new_task_editor(
        self,
        temp_task: dict,
        *,
        data_manager=None,
        current_category_id: str = "default",
        sort_mode: str = "manual",
        on_created=None,
        on_complete=None,
        on_edit=None,
    ) -> TaskItemWidget:
        # 若顶部已有未保存的新建编辑框，直接聚焦它避免重复堆叠
        for i in range(self.list_layout.count()):
            w = self.list_layout.itemAt(i).widget()
            if isinstance(w, TaskItemWidget) and w.is_new and not w.task.get("id"):
                self.verticalScrollBar().setValue(0)
                if w.content_edit:
                    w.content_edit.setFocus()
                return w

        self._remove_empty_state()
        new_item = TaskItemWidget(
            temp_task,
            on_complete=on_complete,
            on_edit=on_edit,
            data_manager=data_manager,
            parent=self.container,
            is_new=True,
            on_created=on_created,
            current_view_category_id=current_category_id,
            sort_mode=sort_mode,
        )
        new_item.set_drag_host(self)
        self.list_layout.insertWidget(0, new_item)
        self.verticalScrollBar().setValue(0)
        fade_in_widget(new_item, duration_ms=180)
        return new_item

    def on_new_editor_cancelled(self) -> None:
        if not self._get_all_task_cards():
            self._show_empty_state()

    def edit_task_by_id(self, task_id: str) -> bool:
        for card in self._get_all_task_cards():
            if card.task.get("id") == task_id:
                card.set_edit_mode()
                self.ensureWidgetVisible(card, 0, 24)
                return True
        return False

    def _get_all_task_cards(self) -> list[TaskItemWidget]:
        cards: list[TaskItemWidget] = []
        for i in range(self.list_layout.count()):
            item = self.list_layout.itemAt(i)
            w = item.widget() if item else None
            if isinstance(w, TaskItemWidget) and not w.is_new and w.task.get("id"):
                cards.append(w)
        return cards

    # ==================== 丝滑拖拽重排引擎 ====================
    def was_dragging_recently(self) -> bool:
        return self._is_dragging_card or (time.monotonic() - self._last_drag_end_ts < 0.22)

    def handle_card_press(self, card: TaskItemWidget, event) -> None:
        if card.is_new or not card.task.get("id"):
            self._pressed_card = None
            return
        self._pressed_card = card
        self._press_global_pos = event.globalPosition().toPoint()
        self._press_offset_in_card = event.position().toPoint()
        self._press_on_grip = card.is_grip_hit(self._press_offset_in_card)
        self._is_dragging_card = False
        self._non_manual_tip_shown = False

    def handle_card_move(self, card: TaskItemWidget, event) -> None:
        if self._pressed_card is not card:
            return
        if not (event.buttons() & Qt.LeftButton):
            if self._is_dragging_card:
                self._cancel_active_drag()
            self._pressed_card = None
            return

        global_pos = event.globalPosition().toPoint()
        if self._sort_mode != "manual":
            delta = global_pos - self._press_global_pos
            if not self._non_manual_tip_shown and (delta.x() * delta.x() + delta.y() * delta.y() >= 64):
                self._non_manual_tip_shown = True
                QToolTip.showText(global_pos, "当前为自动排序模式，点击右上角排序按钮切回「手动拖拽排序」即可自由调整顺序", self)
            return

        if not self._is_dragging_card:
            delta = global_pos - self._press_global_pos
            threshold = self.DRAG_THRESHOLD_GRIP if self._press_on_grip else self.DRAG_THRESHOLD_BODY
            if delta.x() * delta.x() + delta.y() * delta.y() < threshold * threshold:
                return
            self._start_card_drag(card, global_pos)

        if self._is_dragging_card:
            self._last_drag_global_pos = global_pos
            self._update_drag_visuals(global_pos)

    def handle_card_release(self, card: TaskItemWidget, event) -> None:
        if self._pressed_card is not card:
            return
        if not self._is_dragging_card:
            self._pressed_card = None
            return

        global_pos = event.globalPosition().toPoint()
        self._finish_card_drag(card, global_pos)

    def _start_card_drag(self, card: TaskItemWidget, global_pos: QPoint) -> None:
        self._is_dragging_card = True
        self._last_drag_global_pos = global_pos
        self._drag_initial_ids = [c.task["id"] for c in self._get_all_task_cards() if c.task.get("id")]

        snapshot = card.grab_card_snapshot()
        self._ghost_card.set_snapshot(snapshot, card.size())
        card.set_drag_placeholder(True)

        self._ghost_card.show()
        self._ghost_card.raise_()
        self._drop_indicator.hide()

        if not self._cursor_overridden:
            QApplication.setOverrideCursor(Qt.ClosedHandCursor)
            self._cursor_overridden = True
        self._auto_scroll_timer.start()
        self._update_drag_visuals(global_pos)

    def _update_drag_visuals(self, global_pos: QPoint) -> None:
        source_card = self._pressed_card
        if source_card is None:
            return

        # 1. 更新浮动幽灵卡片在 viewport 内的位置
        vp = self.viewport()
        vp_pos = vp.mapFromGlobal(global_pos)
        pad = _FloatingGhostCard.SHADOW_PAD
        ghost_x = source_card.x() - pad
        ghost_y = vp_pos.y() - self._press_offset_in_card.y() - pad
        ghost_y = max(-pad + 2, min(ghost_y, max(-pad + 2, vp.height() - source_card.height() - pad - 2)))
        self._ghost_card.move(ghost_x, ghost_y)
        self._ghost_card.raise_()

        # 2. 基于浮动卡片几何中心在同置顶分区内实时让位换槽（所见即所得）
        all_cards = self._get_all_task_cards()
        same_partition = [c for c in all_cards if c.is_pinned_task() == source_card.is_pinned_task()]
        if len(same_partition) <= 1 or source_card not in same_partition:
            return

        container_pos = self.container.mapFromGlobal(global_pos)
        probe_y = float(container_pos.y())

        other_cards = [c for c in same_partition if c is not source_card]
        target_idx = sum(1 for c in other_cards if (c.y() + c.height() / 2.0) < probe_y)
        self._target_insert_index = target_idx

        cur_idx = same_partition.index(source_card)
        if target_idx != cur_idx:
            self.list_layout.removeWidget(source_card)
            if target_idx >= len(other_cards):
                last_layout_idx = self.list_layout.indexOf(other_cards[-1])
                self.list_layout.insertWidget(last_layout_idx + 1, source_card)
            else:
                anchor_layout_idx = self.list_layout.indexOf(other_cards[target_idx])
                self.list_layout.insertWidget(anchor_layout_idx, source_card)
            self.list_layout.activate()
            self._ghost_card.raise_()

    def _on_auto_scroll_tick(self) -> None:
        if not self._is_dragging_card or self._pressed_card is None:
            self._auto_scroll_timer.stop()
            return

        vp = self.viewport()
        vp_pos = vp.mapFromGlobal(self._last_drag_global_pos)
        zone = self.EDGE_SCROLL_ZONE
        step = 0

        if vp_pos.y() < zone:
            ratio = min(1.6, (zone - vp_pos.y()) / float(zone))
            step = -max(3, int(10 * ratio))
        elif vp_pos.y() > vp.height() - zone:
            ratio = min(1.6, (vp_pos.y() - (vp.height() - zone)) / float(zone))
            step = max(3, int(10 * ratio))

        if step != 0:
            sb = self.verticalScrollBar()
            new_val = max(sb.minimum(), min(sb.maximum(), sb.value() + step))
            if new_val != sb.value():
                sb.setValue(new_val)
                self._update_drag_visuals(self._last_drag_global_pos)

    def _finish_card_drag(self, source_card: TaskItemWidget, global_pos: QPoint) -> None:
        self._update_drag_visuals(global_pos)

        all_cards = self._get_all_task_cards()
        new_ids = [c.task["id"] for c in all_cards if c.task.get("id")]
        old_ids = list(self._drag_initial_ids)

        self._cleanup_drag_state(source_card)
        self._last_drag_end_ts = time.monotonic()

        if old_ids and new_ids != old_ids:
            self.tasks_reordered.emit(new_ids)

    def keyPressEvent(self, event) -> None:
        if self._is_dragging_card and event.key() == Qt.Key_Escape:
            self._cancel_active_drag()
            event.accept()
            return
        super().keyPressEvent(event)

    def hideEvent(self, event) -> None:
        if self._is_dragging_card:
            self._cancel_active_drag()
        super().hideEvent(event)

    def _cancel_active_drag(self) -> None:
        card = self._pressed_card
        self._cleanup_drag_state(card)

    def _cleanup_drag_state(self, card: TaskItemWidget | None) -> None:
        self._auto_scroll_timer.stop()
        if self._cursor_overridden:
            self._cursor_overridden = False
            QApplication.restoreOverrideCursor()
        self._is_dragging_card = False
        self._pressed_card = None
        self._ghost_card.hide()
        self._drop_indicator.hide()
        if card is not None:
            card.set_drag_placeholder(False)
