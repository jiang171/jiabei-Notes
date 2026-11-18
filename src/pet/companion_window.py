"""独立常驻桌面陪伴窗口：支持边缘探头校准、悬停探出、摸头杀手势、专注陪伴与右键互动菜单。"""
import weakref

from PySide6.QtCore import QPoint, QRect, Qt, Signal
from PySide6.QtGui import QCursor, QPainter
from PySide6.QtWidgets import QWidget

from pet.bubble import PetBubble
from pet.effects import EdgePeekController, HeadpatGestureDetector, get_available_screen_rect
from pet.renderers import BasePetRenderer, create_renderer_for_package


class PetCompanionWindow(QWidget):
    """独立常驻桌宠顶层窗口。"""

    summon_memo_requested = Signal()
    hide_companion_requested = Signal()

    def __init__(self, pet_manager):
        super().__init__(None)
        self._pm_ref = weakref.ref(pet_manager)
        self._renderer: BasePetRenderer | None = None
        self._bubble = PetBubble(enabled_checker=lambda: bool(self.pet_manager and self.pet_manager.is_bubble_enabled()))
        self._edge_controller = EdgePeekController(self, parent=self)
        self._headpat_detector = HeadpatGestureDetector()

        self._drag_pos: QPoint | None = None
        self._press_pos: QPoint | None = None
        self._last_drag_pos: QPoint | None = None
        self._is_dragging = False
        self._placed_initial = False
        self._menu_open = False

        self.setWindowTitle("加贝桌宠")
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setMouseTracking(True)
        self.setCursor(Qt.PointingHandCursor)

        self.refresh_avatar()

    @property
    def pet_manager(self):
        return self._pm_ref()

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
        return self.frameGeometry()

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

    def _can_use_edge_peek(self) -> bool:
        return (
            self.pet_manager.is_edge_peek_enabled()
            and self._renderer is not None
            and self._renderer.supports_edge_peek()
        )

    def refresh_avatar(self) -> None:
        prev_side = self._edge_controller.peek_side if self._placed_initial else None
        old_pos = self.pos() if self._placed_initial else None
        old_center = self.geometry().center() if self._placed_initial else None

        self._edge_controller.clear_peek_state()
        if self._renderer is not None:
            self._renderer.stop()
            self._renderer.deleteLater()
            self._renderer = None

        pkg = self.pet_manager.get_companion_package()
        scale = self.pet_manager.get_pet_scale_percent()
        self._renderer = create_renderer_for_package(pkg, parent=self)
        self._renderer.frame_updated.connect(self.update)

        size = self._renderer.target_size(scale)
        self.setFixedSize(size)

        screen = get_available_screen_rect(self if self._placed_initial else None)
        left_edge = screen.left()
        right_edge = screen.left() + screen.width()
        top_edge = screen.top()
        bottom_edge = screen.top() + screen.height()
        margin = 12

        if old_center is not None:
            if prev_side == "left":
                x = left_edge
            elif prev_side == "right":
                x = right_edge - size.width()
            else:
                x = max(left_edge + margin, min(old_center.x() - size.width() // 2, right_edge - size.width() - margin))
            y = max(top_edge + margin, min(old_center.y() - size.height() // 2, bottom_edge - size.height() - margin))
        else:
            saved_pos = self.pet_manager.data_manager.get_setting("companion_pos")
            if isinstance(saved_pos, list) and len(saved_pos) == 2:
                raw_x, raw_y = int(saved_pos[0]), int(saved_pos[1])
                if self._can_use_edge_peek():
                    x = max(left_edge - size.width() // 2, min(raw_x, right_edge - size.width() // 2))
                else:
                    x = max(left_edge + margin, min(raw_x, right_edge - size.width() - margin))
                y = max(top_edge + margin, min(raw_y, bottom_edge - size.height() - margin))
            else:
                # 默认安置在右下桌角柔和位置（避免初始直接贴死右边缘）
                x = right_edge - size.width() - 42
                y = bottom_edge - size.height() - 52
            self._placed_initial = True

        self.move(QPoint(x, y))
        self.apply_edge_snap(screen_rect=screen, persist=False)
        if not self.isVisible() and self._renderer is not None:
            self._renderer.stop()
        self.update()

    def apply_edge_snap(self, screen_rect: QRect | None = None, *, persist: bool = True) -> str | None:
        can_peek = self._can_use_edge_peek()
        side = self._edge_controller.snap_window(can_peek=can_peek, screen_rect=screen_rect)
        if self._renderer is not None:
            resting = self.pet_manager.get_resting_state(side)
            self._renderer.set_default_state(resting)
            if self.pet_manager.is_auto_sleeping:
                self._renderer.set_state("sleeping", force=True, loop=True, return_to_idle=False)
            else:
                self._renderer.set_state(resting, force=True, loop=True, return_to_idle=False)

        if persist:
            save_x = self._edge_controller.popped_x if side in ("left", "right") else self.x()
            self.pet_manager.data_manager.set_setting("companion_pos", [save_x, self.y()])
        return side

    def sync_resting_pose(self) -> None:
        if self._renderer is None:
            return
        side = self._edge_controller.peek_side if self._can_use_edge_peek() else None
        resting = self.pet_manager.get_resting_state(side)
        self._renderer.set_default_state(resting)
        if not self.pet_manager.is_auto_sleeping:
            self._renderer.set_state(resting, force=True, loop=True, return_to_idle=False)
        if not self.isVisible():
            self._renderer.stop()

    def stop_animations(self) -> None:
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
        self.close()
        self.deleteLater()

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

    def showEvent(self, event):
        super().showEvent(event)
        if self._renderer is not None:
            self._renderer.resume()

    def hideEvent(self, event):
        super().hideEvent(event)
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
        if self._renderer is None:
            return
        painter = QPainter(self)
        self._renderer.paint(
            painter,
            self.rect(),
            dpr=self.devicePixelRatioF(),
            scale_percent=self.pet_manager.get_pet_scale_percent(),
        )
        painter.end()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._edge_controller.stop()
            self._drag_pos = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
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
            if not self._is_dragging and (current_pos - self._press_pos).manhattanLength() > 5:
                self._is_dragging = True
                self._edge_controller.clear_peek_state()
                self.pet_manager.notify_user_activity(wake_quote=False)

            if self._is_dragging:
                if self._last_drag_pos is not None and self._renderer is not None:
                    self._renderer.on_drag_delta(current_pos.x() - self._last_drag_pos.x())
                self._last_drag_pos = current_pos

                target = current_pos - self._drag_pos
                screen = get_available_screen_rect(current_pos)
                margin_x = 0 if self._can_use_edge_peek() else 4
                margin_y = 4
                left_edge = screen.left()
                right_edge = screen.left() + screen.width()
                top_edge = screen.top()
                bottom_edge = screen.top() + screen.height()

                x = max(left_edge + margin_x, min(target.x(), right_edge - self.width() - margin_x))
                y = max(top_edge + margin_y, min(target.y(), bottom_edge - self.height() - margin_y))
                self.move(x, y)
                if self._bubble.isVisible():
                    self._bubble.close_immediately()
            event.accept()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton:
            if self._is_dragging:
                if self._renderer is not None:
                    self._renderer.on_drag_end()
                self.apply_edge_snap(persist=True)
            else:
                self.pet_manager.handle_click_interaction(host=self)

            self._drag_pos = None
            self._last_drag_pos = None
            self._is_dragging = False
            event.accept()

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.pet_manager.notify_user_activity(wake_quote=False)
            self.summon_memo_requested.emit()
            event.accept()
            return
        super().mouseDoubleClickEvent(event)

    def contextMenuEvent(self, event):
        self._menu_open = True
        try:
            menu = self.pet_manager.build_context_menu(self, is_companion=True)
            menu.exec(event.globalPos())
        finally:
            self._menu_open = False
            if self._edge_controller.is_peeking:
                inside = self.rect().contains(self.mapFromGlobal(QCursor.pos()))
                if not inside:
                    self._edge_controller.set_hovered(False, animate=True)
        event.accept()
