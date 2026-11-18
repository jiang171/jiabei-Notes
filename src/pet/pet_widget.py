"""折叠态桌宠按钮与设置面板尺寸实时预览窗。"""
import weakref

from PySide6.QtCore import QPoint, QRect, QSize, Qt, QTimer
from PySide6.QtGui import QCursor, QPainter
from PySide6.QtWidgets import QPushButton, QWidget

from pet.bubble import PetBubble
from pet.effects import EdgePeekController, HeadpatGestureDetector, get_available_screen_rect
from pet.renderers import BasePetRenderer, create_renderer_for_package


class CollapsePetButton(QPushButton):
    """主窗口折叠态下的桌宠化身：支持自由拖拽、边缘探头校准、摸头杀手势、左键展开与右键菜单互动。"""

    def __init__(self, pet_manager, main_window):
        parent_widget = getattr(main_window, "central_widget", main_window)
        super().__init__("", parent_widget)
        self._pm_ref = weakref.ref(pet_manager)
        self._mw_ref = weakref.ref(main_window)

        self._drag_pos: QPoint | None = None
        self._is_dragging = False
        self._press_pos: QPoint | None = None
        self._last_drag_pos: QPoint | None = None
        self._edge: str | None = None
        self._menu_open = False

        self._renderer: BasePetRenderer | None = None
        self._bubble = PetBubble(enabled_checker=lambda: bool(self.pet_manager and self.pet_manager.is_bubble_enabled()))
        self._edge_controller = EdgePeekController(main_window, parent=self)
        self._headpat_detector = HeadpatGestureDetector()

        self._collapse_snap_timer = QTimer(self)
        self._collapse_snap_timer.setSingleShot(True)
        self._collapse_snap_timer.timeout.connect(self._on_deferred_collapse_snap)

        self.setMouseTracking(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setStyleSheet("QPushButton { background: transparent; border: none; padding: 0; }")
        self.setFixedSize(36, 60)

    @property
    def pet_manager(self):
        return self._pm_ref()

    @property
    def main_window(self):
        return self._mw_ref()

    @property
    def renderer(self) -> BasePetRenderer | None:
        return self._renderer

    @property
    def bubble(self) -> PetBubble:
        return self._bubble

    @property
    def edge_controller(self) -> EdgePeekController:
        return self._edge_controller

    @property
    def headpat_detector(self) -> HeadpatGestureDetector:
        return self._headpat_detector

    def global_anchor_rect(self) -> QRect:
        return QRect(self.mapToGlobal(self.rect().topLeft()), self.size())

    def show_bubble(
        self,
        text: str,
        *,
        kind: str = "normal",
        force: bool = False,
        duration_ms: int = 3600,
    ) -> bool:
        return self._bubble.show_message(
            text,
            self.global_anchor_rect(),
            duration_ms=duration_ms,
            kind=kind,
            force=force,
        )

    def apply_avatar_mode(self) -> QSize:
        if self._renderer is not None:
            self._renderer.stop()
            self._renderer.deleteLater()
            self._renderer = None

        pkg = self.pet_manager.get_active_package()
        scale = self.pet_manager.get_pet_scale_percent()
        self._renderer = create_renderer_for_package(pkg, parent=self)
        self._renderer.frame_updated.connect(self.update)

        resting = self.pet_manager.get_resting_state(
            self._edge if self._can_use_edge_peek() else None
        )
        self._renderer.set_default_state(resting)

        size = self._renderer.target_size(scale)
        self.setFixedSize(size)
        self._renderer.start_default()
        self.update()
        return size

    def _can_use_edge_peek(self) -> bool:
        return (
            self.pet_manager.is_edge_peek_enabled()
            and self._renderer is not None
            and self._renderer.supports_edge_peek()
        )

    def stop_animations(self) -> None:
        self._collapse_snap_timer.stop()
        self._edge_controller.clear_peek_state()
        self._headpat_detector.reset()
        self._bubble.close_immediately()
        if self._renderer is not None:
            self._renderer.stop()

    def dispose(self) -> None:
        self.stop_animations()
        if self._renderer is not None:
            self._renderer.deleteLater()
            self._renderer = None
        self._bubble.dispose()

    def sync_resting_pose(self) -> None:
        if self._renderer is None:
            return
        side = self._edge_controller.peek_side if self._can_use_edge_peek() else None
        resting = self.pet_manager.get_resting_state(side)
        self._renderer.set_default_state(resting)
        if not self.pet_manager.is_auto_sleeping:
            self._renderer.set_state(resting, force=True, loop=True, return_to_idle=False)

    def trigger_state(
        self,
        state: str,
        *,
        loop: bool = False,
        return_to_idle: bool = True,
        loops: int = 2,
        custom_quote: str | None = None,
        bubble_kind: str = "normal",
        force_bubble: bool = False,
        suppress_quote: bool = False,
    ) -> str | None:
        if self._renderer is None:
            return None
        quote = self._renderer.set_state(
            state,
            force=True,
            loop=loop,
            return_to_idle=return_to_idle,
            loops=loops,
        )
        shown_text = custom_quote if custom_quote is not None else quote
        if shown_text and not suppress_quote and self.isVisible():
            self.show_bubble(shown_text, kind=bubble_kind, force=force_bubble)
        return shown_text

    def trigger_event_state(self, state: str, loops: int = 2) -> None:
        if self._renderer is None or not self.isVisible():
            return
        self.trigger_state(state, loop=False, return_to_idle=True, loops=loops)

    def set_edge(self, edge: str | None) -> None:
        self._edge = edge
        if self._can_use_edge_peek() and edge in ("left", "right"):
            resting = "peek" if edge == "left" else "peek_right"
            self._renderer.set_default_state(resting)
            self._renderer.set_state(resting, force=True, loop=True, return_to_idle=False)
            self._collapse_snap_timer.start(270)
        else:
            self._collapse_snap_timer.stop()
            self._edge_controller.clear_peek_state()
            if self._renderer is not None:
                resting = self.pet_manager.get_resting_state(None)
                self._renderer.set_default_state(resting)
                self._renderer.set_state(resting, force=True, loop=True, return_to_idle=False)

    def _on_deferred_collapse_snap(self) -> None:
        if getattr(self.main_window, "is_collapsed", False) and self.isVisible():
            self.apply_edge_snap()

    def apply_edge_snap(self, screen_rect: QRect | None = None) -> str | None:
        can_peek = self._can_use_edge_peek()
        side = self._edge_controller.snap_window(can_peek=can_peek, screen_rect=screen_rect)
        self._edge = side
        if self._renderer is not None:
            resting = self.pet_manager.get_resting_state(side)
            self._renderer.set_default_state(resting)
            self._renderer.set_state(resting, force=True, loop=True, return_to_idle=False)
        return side

    def showEvent(self, event):
        super().showEvent(event)
        if self._renderer is not None:
            self._renderer.resume()

    def hideEvent(self, event):
        super().hideEvent(event)
        self._collapse_snap_timer.stop()
        self._bubble.close_immediately()
        if self._renderer is not None:
            self._renderer.stop()

    def enterEvent(self, event):
        super().enterEvent(event)
        if self._edge_controller.is_peeking and not self._is_dragging:
            newly_popped = self._edge_controller.set_hovered(True, animate=True)
            if newly_popped and self._edge_controller.should_emit_hover_quote() and self._renderer is not None:
                if hasattr(self._renderer, "get_random_quote"):
                    quote = self._renderer.get_random_quote(self._renderer.state)
                    if quote:
                        self.show_bubble(quote)

    def leaveEvent(self, event):
        super().leaveEvent(event)
        self._headpat_detector.reset()
        if self._edge_controller.is_peeking and not self._is_dragging and not self._menu_open:
            self._edge_controller.set_hovered(False, animate=True)

    def paintEvent(self, event):
        if self._renderer is not None:
            painter = QPainter(self)
            self._renderer.paint(
                painter,
                self.rect(),
                dpr=self.devicePixelRatioF(),
                scale_percent=self.pet_manager.get_pet_scale_percent(),
            )
            painter.end()
            return
        super().paintEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._collapse_snap_timer.stop()
            self._edge_controller.stop()
            self._drag_pos = event.globalPosition().toPoint() - self.main_window.frameGeometry().topLeft()
            self._press_pos = event.globalPosition().toPoint()
            self._last_drag_pos = self._press_pos
            self._is_dragging = False
            event.accept()
        elif event.button() == Qt.RightButton:
            event.accept()

    def mouseMoveEvent(self, event):
        if event.buttons() == Qt.NoButton:
            local_pt = event.position()
            if self._headpat_detector.feed_move(
                local_pt.x(),
                local_pt.y(),
                self.width(),
                self.height(),
                buttons_pressed=False,
            ):
                self.pet_manager.handle_headpat(from_menu=False, host=self)
            event.accept()
            return

        if event.buttons() == Qt.LeftButton and self._drag_pos is not None:
            current_pos = event.globalPosition().toPoint()
            if not self._is_dragging:
                dist = (current_pos - self._press_pos).manhattanLength()
                if dist > 5:
                    self._is_dragging = True
                    self._edge_controller.clear_peek_state()
                    self.pet_manager.notify_user_activity(wake_quote=False)

            if self._is_dragging:
                if self._last_drag_pos is not None and self._renderer is not None:
                    dx = current_pos.x() - self._last_drag_pos.x()
                    self._renderer.on_drag_delta(dx)
                self._last_drag_pos = current_pos

                target_pos = current_pos - self._drag_pos
                screen = get_available_screen_rect(current_pos)
                margin_x = 0 if self._can_use_edge_peek() else 5
                margin_y = 5
                win_w = self.main_window.width()
                win_h = self.main_window.height()

                left_edge = screen.left()
                right_edge = screen.left() + screen.width()
                top_edge = screen.top()
                bottom_edge = screen.top() + screen.height()

                target_x = max(left_edge + margin_x, min(target_pos.x(), right_edge - win_w - margin_x))
                target_y = max(top_edge + margin_y, min(target_pos.y(), bottom_edge - win_h - margin_y))
                self.main_window.move(target_x, target_y)
                if self._bubble.isVisible():
                    self._bubble.close_immediately()
            event.accept()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.RightButton:
            event.accept()
            return

        if event.button() == Qt.LeftButton:
            if not self._is_dragging:
                self.pet_manager.notify_user_activity(wake_quote=False)
                self._edge_controller.clear_peek_state()
                self._bubble.close_immediately()
                self.clicked.emit()
            else:
                if self._renderer is not None:
                    self._renderer.on_drag_end()
                self.apply_edge_snap()

            self._drag_pos = None
            self._last_drag_pos = None
            self._is_dragging = False
            event.accept()

    def contextMenuEvent(self, event):
        self._menu_open = True
        try:
            menu = self.pet_manager.build_context_menu(self, is_companion=False)
            menu.exec(event.globalPos())
        finally:
            self._menu_open = False
            if self._edge_controller.is_peeking:
                inside = self.rect().contains(self.mapFromGlobal(QCursor.pos()))
                if not inside:
                    self._edge_controller.set_hovered(False, animate=True)
        event.accept()


class PetSizePreview(QWidget):
    """设置面板拖动大小滑块时的浮动实时预览窗（隐藏时自动暂停动效零开销）。"""

    def __init__(self, pet_manager, parent=None):
        super().__init__(parent)
        self._pm_ref = weakref.ref(pet_manager)
        self.scale_percent = pet_manager.get_pet_scale_percent()
        self._renderer: BasePetRenderer | None = None

        self.setFixedSize(200, 220)
        self.setWindowFlags(Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.reload_renderer()

    @property
    def pet_manager(self):
        return self._pm_ref()

    def reload_renderer(self) -> None:
        if self._renderer is not None:
            self._renderer.stop()
            self._renderer.deleteLater()
            self._renderer = None

        pkg = self.pet_manager.get_active_package()
        self._renderer = create_renderer_for_package(pkg, parent=self)
        self._renderer.frame_updated.connect(self.update)
        self._renderer.start_default()
        if not self.isVisible():
            self._renderer.stop()
        self.update()

    def set_scale_percent(self, value: int) -> None:
        self.scale_percent = value
        self.update()

    def showEvent(self, event):
        super().showEvent(event)
        if self._renderer is not None:
            self._renderer.resume()

    def hideEvent(self, event):
        super().hideEvent(event)
        if self._renderer is not None:
            self._renderer.stop()

    def paintEvent(self, event):
        if self._renderer is None:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        target = self._renderer.target_size(self.scale_percent)
        x = (self.width() - target.width()) // 2
        y = (self.height() - target.height()) // 2
        target_rect = QRect(x, y, target.width(), target.height())
        self._renderer.paint(
            painter,
            target_rect,
            dpr=self.devicePixelRatioF(),
            scale_percent=self.scale_percent,
        )
        painter.end()
