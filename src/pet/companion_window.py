"""独立常驻桌面陪伴窗口：支持边缘探头校准、悬停探出、摸头杀手势、专注陪伴与右键互动菜单。"""
import weakref

from PySide6.QtCore import QEasingCurve, QPoint, QPropertyAnimation, QRect, Qt, QVariantAnimation, Signal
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
        self._edge_controller.hover_changed.connect(self._on_peek_hover_changed)
        self._headpat_detector = HeadpatGestureDetector()

        self._drag_pos: QPoint | None = None
        self._press_pos: QPoint | None = None
        self._last_drag_pos: QPoint | None = None
        self._is_dragging = False
        self._placed_initial = False
        self._menu_open = False

        self._drag_neck_anim = QVariantAnimation(self)
        self._drag_neck_anim.setDuration(110)
        self._drag_neck_anim.setEasingCurve(QEasingCurve.OutCubic)
        self._drag_neck_anim.valueChanged.connect(self._on_drag_neck_anim_value)

        self._drop_anim = QPropertyAnimation(self, b"pos", self)
        self._drop_anim.setDuration(260)
        self._drop_anim.setEasingCurve(QEasingCurve.OutQuad)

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
        self._renderer.playback_finished.connect(self.pet_manager.on_renderer_playback_finished)

        size = self._renderer.target_size(scale)
        self.setFixedSize(size)

        screen = get_available_screen_rect(self if self._placed_initial else None)
        left_edge = screen.left()
        right_edge = screen.left() + screen.width()
        top_edge = screen.top()
        bottom_edge = screen.top() + screen.height()
        pad_l, pad_t, pad_r, pad_b = self._renderer.get_edge_padding_ratios()
        pl = int(round(size.width() * pad_l))
        pt = int(round(size.height() * pad_t))
        pr = int(round(size.width() * pad_r))
        pb = int(round(size.height() * pad_b))
        min_x = left_edge - pl if pl > 0 else left_edge + 12
        max_x = right_edge - size.width() + pr if pr > 0 else right_edge - size.width() - 12
        min_y = top_edge - pt if pt > 0 else top_edge + 12
        max_y = bottom_edge - size.height() + pb if pb > 0 else bottom_edge - size.height() - 12

        if old_center is not None:
            if prev_side == "left":
                x = left_edge
            elif prev_side == "right":
                x = right_edge - size.width()
            else:
                x = max(min_x, min(old_center.x() - size.width() // 2, max_x))
            y = max(min_y, min(old_center.y() - size.height() // 2, max_y))
        else:
            saved_pos = self.pet_manager.data_manager.get_setting("companion_pos")
            if isinstance(saved_pos, list) and len(saved_pos) == 2:
                raw_x, raw_y = int(saved_pos[0]), int(saved_pos[1])
                x = max(min_x, min(raw_x, max_x))
                y = max(min_y, min(raw_y, max_y))
            else:
                # 默认安置在右下桌角柔和位置（避免初始直接贴死右边缘）
                x = right_edge - size.width() - 42
                y = bottom_edge - size.height() - 52
            self._placed_initial = True

        self.move(QPoint(x, y))
        self.apply_edge_snap(screen_rect=screen, persist=False, from_peek=prev_side in ("left", "right"))
        if not self.isVisible() and self._renderer is not None:
            self._renderer.stop()
        self.update()

    def _on_peek_hover_changed(self, hovered: bool, animate: bool) -> None:
        if self._renderer is not None:
            self._renderer.set_peek_hovered(hovered, animate=animate)

    def _clamp_drag_position(self, raw_pos: QPoint, screen: QRect) -> QPoint:
        win_w = self.width()
        win_h = self.height()
        pad_l, pad_t, pad_r, pad_b = (
            self._renderer.get_edge_padding_ratios() if self._renderer is not None else (0.0, 0.0, 0.0, 0.0)
        )
        pl = int(round(win_w * pad_l))
        pt = int(round(win_h * pad_t))
        pr = int(round(win_w * pad_r))
        pb = int(round(win_h * pad_b))
        left_edge = screen.left()
        right_edge = screen.left() + screen.width()
        top_edge = screen.top()
        bottom_edge = screen.top() + screen.height()
        min_x = left_edge - pl if pl > 0 else left_edge
        max_x = right_edge - win_w + pr if pr > 0 else right_edge - win_w
        min_y = top_edge - pt if pt > 0 else top_edge
        max_y = bottom_edge - win_h + pb if pb > 0 else bottom_edge - win_h
        return QPoint(
            max(min_x, min(raw_pos.x(), max_x)),
            max(min_y, min(raw_pos.y(), max_y)),
        )

    def _on_drag_neck_anim_value(self, value) -> None:
        if not self._is_dragging or not isinstance(value, QPoint):
            return
        self._drag_pos = value
        cur = self._last_drag_pos or QCursor.pos()
        screen = get_available_screen_rect(cur)
        self.move(self._clamp_drag_position(cur - self._drag_pos, screen))

    def apply_edge_snap(
        self,
        screen_rect: QRect | None = None,
        *,
        persist: bool = True,
        preserve_state: bool = False,
        from_peek: bool = False,
    ) -> str | None:
        can_peek = self._can_use_edge_peek()
        internal_peek = bool(self._renderer is not None and self._renderer.uses_internal_peek())
        pad = self._renderer.get_edge_padding_ratios() if self._renderer is not None else (0.0, 0.0, 0.0, 0.0)
        eff_pad = (0.0, pad[1], 0.0, pad[3]) if (from_peek or self._edge_controller.is_peeking) else pad
        side = self._edge_controller.snap_window(
            can_peek=can_peek,
            screen_rect=screen_rect,
            internal_peek=internal_peek,
            edge_padding=eff_pad,
        )
        if side in ("left", "right") and self.pet_manager.is_auto_sleeping:
            self.pet_manager.notify_user_activity(wake_quote=False)
        if self._renderer is not None:
            resting = self.pet_manager.get_resting_state(side)
            self._renderer.set_default_state(resting)
            if side in ("left", "right") and internal_peek:
                self._renderer.set_peek_hovered(False, animate=False)
            if side in ("left", "right") or not preserve_state:
                if self.pet_manager.is_auto_sleeping:
                    self._renderer.set_state("sleeping", force=True, loop=False, return_to_idle=True, loops=1)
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
        self._drag_neck_anim.stop()
        self._drop_anim.stop()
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
        self._drag_neck_anim.stop()
        self._drop_anim.stop()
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
            self._drag_neck_anim.stop()
            self._drop_anim.stop()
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
            if not (self._edge_controller.is_peeking and self._edge_controller.uses_internal_peek):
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
                was_peeking = self._edge_controller.is_peeking
                self._is_dragging = True
                self._edge_controller.clear_peek_state()
                self.pet_manager.notify_user_activity(wake_quote=False)
                if self._renderer is not None:
                    nx, ny = self._renderer.get_drag_neck_ratio()
                    neck_offset = QPoint(round(self.width() * nx), round(self.height() * ny))
                    if was_peeking:
                        # 从探头态拖出：立即以颈部对准鼠标，避免从侧边切换居中图时的瞬间位移
                        self._drag_pos = neck_offset
                    else:
                        self._drag_neck_anim.stop()
                        self._drag_neck_anim.setStartValue(QPoint(self._drag_pos))
                        self._drag_neck_anim.setEndValue(neck_offset)
                        self._drag_neck_anim.start()

            if self._is_dragging:
                if self._last_drag_pos is not None and self._renderer is not None:
                    self._renderer.on_drag_delta(current_pos.x() - self._last_drag_pos.x())
                self._last_drag_pos = current_pos

                screen = get_available_screen_rect(current_pos)
                self.move(self._clamp_drag_position(current_pos - self._drag_pos, screen))
                if self._bubble.isVisible():
                    self._bubble.close_immediately()
            event.accept()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._drag_neck_anim.stop()
            if self._is_dragging:
                side = self.apply_edge_snap(persist=False, preserve_state=True)
                if side in ("left", "right"):
                    if self._renderer is not None:
                        self._renderer.on_drag_end(snapped_to_edge=True)
                    save_x = self._edge_controller.popped_x
                    self.pet_manager.data_manager.set_setting("companion_pos", [save_x, self.y()])
                else:
                    if self._renderer is not None:
                        self._renderer.on_drag_end(snapped_to_edge=False)
                    # 松手降落：角色位置向下平滑下落一段距离
                    cur_pos = self.pos()
                    screen = get_available_screen_rect(self)
                    drop_px = max(14, round(self.height() * 0.16))
                    final_pos = self._clamp_drag_position(QPoint(cur_pos.x(), cur_pos.y() + drop_px), screen)
                    if final_pos != cur_pos and self.isVisible():
                        self._drop_anim.stop()
                        self._drop_anim.setStartValue(cur_pos)
                        self._drop_anim.setEndValue(final_pos)
                        self._drop_anim.start()
                    else:
                        self.move(final_pos)
                    self.pet_manager.data_manager.set_setting("companion_pos", [final_pos.x(), final_pos.y()])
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
