"""桌宠轻量矢量粒子系统、摸头杀手势检测器与屏幕边缘探头吸附校准器。"""
from dataclasses import dataclass
import math
import random
import time
import weakref

from PySide6.QtCore import QEasingCurve, QObject, QPoint, QPointF, QPropertyAnimation, QRect, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QApplication, QWidget


def get_available_screen_rect(widget_or_point=None) -> QRect:
    """安全获取目标控件或坐标所在屏幕的可用工作区矩形（兼容多屏与无头测试环境）。"""
    screen = None
    if isinstance(widget_or_point, QWidget):
        center = widget_or_point.frameGeometry().center()
        screen = QApplication.screenAt(center) or widget_or_point.screen()
    elif isinstance(widget_or_point, QPoint):
        screen = QApplication.screenAt(widget_or_point)

    if screen is None:
        screen = QApplication.primaryScreen()
    if screen is not None:
        rect = screen.availableGeometry()
        if rect.width() > 0 and rect.height() > 0:
            return rect
    return QRect(0, 0, 1920, 1080)


@dataclass
class Particle:
    kind: str           # "heart" | "star" | "note" | "zzz"
    nx: float           # 归一化水平位置 [0.0, 1.0]
    ny: float           # 归一化垂直位置 [0.0, 1.0]
    vx: float           # 归一化水平速度 / 秒
    vy: float           # 归一化垂直速度 / 秒（向上为负）
    age: float
    lifetime: float
    size: float         # 基础逻辑像素尺寸
    phase: float
    sway_amp: float
    sway_freq: float
    color: QColor
    glyph: str = ""


class PetParticleSystem:
    """画布内轻量矢量粒子层（零额外窗口句柄，随桌宠 paintEvent 一同绘制）。"""

    STATE_TO_KIND = {
        "petting": "heart",
        "happy": "star",
        "eating": "note",
        "sleeping": "zzz",
    }

    SPAWN_INTERVALS = {
        "heart": 0.24,
        "star": 0.20,
        "note": 0.26,
        "zzz": 3.0,
    }

    MAX_PARTICLES = {
        "heart": 7,
        "star": 8,
        "note": 7,
        "zzz": 1,
    }

    def __init__(self):
        self._mode: str | None = None
        self._particles: list[Particle] = []
        self._spawn_accum: float = 0.0
        self._zzz_toggle: int = 0

    @property
    def active_kind(self) -> str | None:
        return self._mode

    @property
    def particles(self) -> list[Particle]:
        return self._particles

    def has_particles(self) -> bool:
        return bool(self._particles)

    def clear(self) -> None:
        self._particles.clear()
        self._spawn_accum = 0.0
        self._mode = None

    def set_state_mode(self, state: str, *, initial_burst: bool = True) -> None:
        kind = self.STATE_TO_KIND.get(state)
        if kind == self._mode:
            if kind is not None and initial_burst and not self._particles:
                self.burst(kind, count=2 if kind != "zzz" else 1)
            return

        if self._mode == "zzz":
            self._particles = [p for p in self._particles if p.kind != "zzz"]
        self._mode = kind
        self._spawn_accum = 0.0
        if kind is not None and initial_burst:
            count = 1 if kind == "zzz" else 3
            self.burst(kind, count=count)

    def burst(self, kind: str, count: int = 3) -> None:
        limit = self.MAX_PARTICLES.get(kind, 8) + (0 if kind == "zzz" else 2)
        for i in range(count):
            if len(self._particles) >= limit:
                break
            p = self._create_particle(kind, stagger_index=i)
            self._particles.append(p)

    def step(self, dt: float) -> None:
        dt = max(0.0, min(0.12, float(dt)))
        if dt <= 0.0:
            return

        alive: list[Particle] = []
        for p in self._particles:
            p.age += dt
            if p.age < p.lifetime:
                p.nx += p.vx * dt
                p.ny += p.vy * dt
                alive.append(p)
        self._particles = alive

        if self._mode is not None:
            interval = self.SPAWN_INTERVALS.get(self._mode, 0.3)
            max_cnt = self.MAX_PARTICLES.get(self._mode, 6)
            self._spawn_accum += dt
            while self._spawn_accum >= interval:
                self._spawn_accum -= interval
                if len(self._particles) < max_cnt:
                    self._particles.append(self._create_particle(self._mode))

    def _create_particle(self, kind: str, stagger_index: int = 0) -> Particle:
        phase = random.uniform(0.0, math.tau)
        initial_age = min(0.18, stagger_index * 0.06)

        if kind == "heart":
            palette = [QColor("#F07189"), QColor("#FF8DA1"), QColor("#E8627C")]
            return Particle(
                kind="heart",
                nx=random.uniform(0.22, 0.78),
                ny=random.uniform(0.20, 0.42) - stagger_index * 0.04,
                vx=random.uniform(-0.04, 0.04),
                vy=random.uniform(-0.22, -0.15),
                age=initial_age,
                lifetime=random.uniform(1.15, 1.55),
                size=random.uniform(9.5, 13.0),
                phase=phase,
                sway_amp=0.032,
                sway_freq=4.5,
                color=random.choice(palette),
                glyph="♥",
            )

        if kind == "star":
            palette = [QColor("#E39E36"), QColor("#F5C45E"), QColor("#D4882A")]
            return Particle(
                kind="star",
                nx=random.uniform(0.16, 0.84),
                ny=random.uniform(0.16, 0.50) - stagger_index * 0.04,
                vx=random.uniform(-0.06, 0.06),
                vy=random.uniform(-0.20, -0.12),
                age=initial_age,
                lifetime=random.uniform(1.05, 1.45),
                size=random.uniform(8.5, 12.5),
                phase=phase,
                sway_amp=0.022,
                sway_freq=5.2,
                color=random.choice(palette),
                glyph="✦",
            )

        if kind == "note":
            palette = [QColor("#C87832"), QColor("#E59F42"), QColor("#DA7459")]
            glyph = random.choice(["♪", "♫", "✦"])
            return Particle(
                kind="note",
                nx=random.uniform(0.20, 0.80),
                ny=random.uniform(0.22, 0.48) - stagger_index * 0.04,
                vx=random.uniform(-0.05, 0.05),
                vy=random.uniform(-0.20, -0.13),
                age=initial_age,
                lifetime=random.uniform(1.15, 1.55),
                size=random.uniform(10.0, 13.0),
                phase=phase,
                sway_amp=0.028,
                sway_freq=4.8,
                color=random.choice(palette),
                glyph=glyph,
            )

        # "zzz": 暖棕睡眠气泡
        self._zzz_toggle = (self._zzz_toggle + 1) % 3
        glyph = "Z" if self._zzz_toggle == 0 else "z"
        base_size = 11.5 if glyph == "Z" else 9.5
        return Particle(
            kind="zzz",
            nx=random.uniform(0.56, 0.72),
            ny=random.uniform(0.26, 0.36),
            vx=random.uniform(0.03, 0.06),
            vy=random.uniform(-0.11, -0.08),
            age=initial_age,
            lifetime=random.uniform(2.0, 2.5),
            size=base_size,
            phase=phase,
            sway_amp=0.020,
            sway_freq=2.4,
            color=QColor("#8B5A2B"),
            glyph=glyph,
        )

    def paint(self, painter: QPainter, rect: QRect, scale_percent: int = 100) -> None:
        if not self._particles or rect.width() <= 0 or rect.height() <= 0:
            return

        scale = max(0.65, min(1.8, scale_percent / 100.0))
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing, True)

        for p in self._particles:
            progress = max(0.0, min(1.0, p.age / max(0.01, p.lifetime)))
            if progress < 0.18:
                alpha = progress / 0.18
            elif progress > 0.55:
                alpha = (1.0 - progress) / 0.45
            else:
                alpha = 1.0
            alpha = max(0.0, min(1.0, alpha))
            if alpha <= 0.02:
                continue

            sway_x = p.sway_amp * math.sin(p.age * p.sway_freq + p.phase)
            cx = rect.left() + (p.nx + sway_x) * rect.width()
            cy = rect.top() + p.ny * rect.height()
            sz = p.size * scale

            # 夹在画布安全可视范围内避免边缘裁切突兀
            pad = sz * 0.65
            cx = max(rect.left() + pad, min(rect.right() - pad, cx))
            cy = max(rect.top() + pad, min(rect.bottom() - pad, cy))

            if p.kind == "heart":
                self._draw_heart(painter, cx, cy, sz, p.color, alpha)
            elif p.kind == "star" or (p.kind == "note" and p.glyph == "✦"):
                twinkle = 0.78 + 0.22 * math.sin(p.age * 11.0 + p.phase)
                self._draw_sparkle_star(painter, cx, cy, sz * twinkle, p.color, alpha)
            elif p.kind == "note":
                self._draw_music_note(painter, cx, cy, sz, p.glyph, p.color, alpha)
            elif p.kind == "zzz":
                self._draw_zzz_bubble(painter, cx, cy, sz, p.glyph, p.color, alpha)

        painter.restore()

    @staticmethod
    def _draw_heart(painter: QPainter, cx: float, cy: float, size: float, color: QColor, alpha: float) -> None:
        r = size * 0.52
        path = QPainterPath()
        path.moveTo(cx, cy + r * 0.85)
        path.cubicTo(cx - r * 1.35, cy + r * 0.10, cx - r * 1.15, cy - r * 0.95, cx, cy - r * 0.32)
        path.cubicTo(cx + r * 1.15, cy - r * 0.95, cx + r * 1.35, cy + r * 0.10, cx, cy + r * 0.85)

        fill = QColor(color)
        fill.setAlphaF(alpha * 0.92)
        outline = QColor("#FFF8EE")
        outline.setAlphaF(alpha * 0.75)

        painter.setPen(QPen(outline, 1.1))
        painter.setBrush(fill)
        painter.drawPath(path)

    @staticmethod
    def _draw_sparkle_star(painter: QPainter, cx: float, cy: float, size: float, color: QColor, alpha: float) -> None:
        outer = size * 0.62
        inner = outer * 0.28
        path = QPainterPath()
        for i in range(8):
            angle = i * (math.pi / 4.0) - math.pi / 2.0
            rad = outer if i % 2 == 0 else inner
            px = cx + math.cos(angle) * rad
            py = cy + math.sin(angle) * rad
            if i == 0:
                path.moveTo(px, py)
            else:
                path.lineTo(px, py)
        path.closeSubpath()

        fill = QColor(color)
        fill.setAlphaF(alpha * 0.95)
        glow = QColor("#FFFDF7")
        glow.setAlphaF(alpha * 0.80)

        painter.setPen(QPen(glow, 0.9))
        painter.setBrush(fill)
        painter.drawPath(path)

    @staticmethod
    def _draw_music_note(
        painter: QPainter,
        cx: float,
        cy: float,
        size: float,
        glyph: str,
        color: QColor,
        alpha: float,
    ) -> None:
        font = QFont("Microsoft YaHei")
        font.setPixelSize(max(9, round(size)))
        font.setBold(True)
        painter.setFont(font)

        box = QRectF(cx - size, cy - size, size * 2.0, size * 2.0)
        halo = QColor("#FFF8EE")
        halo.setAlphaF(alpha * 0.75)
        painter.setPen(halo)
        painter.drawText(box.translated(0.8, 0.8), Qt.AlignCenter, glyph)

        fg = QColor(color)
        fg.setAlphaF(alpha * 0.95)
        painter.setPen(fg)
        painter.drawText(box, Qt.AlignCenter, glyph)

    @staticmethod
    def _draw_zzz_bubble(
        painter: QPainter,
        cx: float,
        cy: float,
        size: float,
        glyph: str,
        color: QColor,
        alpha: float,
    ) -> None:
        r = size * 0.78
        bubble_rect = QRectF(cx - r, cy - r, r * 2.0, r * 2.0)
        bg = QColor(255, 248, 238)
        bg.setAlphaF(alpha * 0.78)
        border = QColor(139, 90, 43)
        border.setAlphaF(alpha * 0.36)

        painter.setBrush(bg)
        painter.setPen(QPen(border, 1.0))
        painter.drawEllipse(bubble_rect)

        font = QFont("Microsoft YaHei")
        font.setPixelSize(max(8, round(size * 0.92)))
        font.setBold(True)
        painter.setFont(font)

        fg = QColor(color)
        fg.setAlphaF(alpha * 0.92)
        painter.setPen(fg)
        painter.drawText(bubble_rect, Qt.AlignCenter, glyph)


class HeadpatGestureDetector:
    """检测鼠标在桌宠头部区域（上半部 45%）未按键状态下的连续左右轻抚手势。"""

    def __init__(
        self,
        *,
        head_zone_ratio: float = 0.45,
        min_segment_dx: float = 6.0,
        window_sec: float = 1.2,
        required_reversals: int = 3,
        trigger_cooldown_sec: float = 2.0,
    ):
        self.head_zone_ratio = head_zone_ratio
        self.min_segment_dx = min_segment_dx
        self.window_sec = window_sec
        self.required_reversals = required_reversals
        self.trigger_cooldown_sec = trigger_cooldown_sec

        self._anchor_x: float | None = None
        self._last_dir: int = 0
        self._reversal_times: list[float] = []
        self._last_trigger_ts: float = -100.0

    def reset(self) -> None:
        self._anchor_x = None
        self._last_dir = 0
        self._reversal_times.clear()

    def feed_move(
        self,
        x: float,
        y: float,
        width: float,
        height: float,
        *,
        buttons_pressed: bool = False,
        now: float | None = None,
    ) -> bool:
        ts = time.monotonic() if now is None else float(now)
        if buttons_pressed or width <= 0 or height <= 0:
            self.reset()
            return False

        # 仅在桌宠上半部 45% 头部区域生效
        if y < 0 or y > height * self.head_zone_ratio:
            self.reset()
            return False

        cutoff = ts - self.window_sec
        self._reversal_times = [t for t in self._reversal_times if t >= cutoff]

        if self._anchor_x is None:
            self._anchor_x = float(x)
            return False

        dx = float(x) - self._anchor_x
        if abs(dx) < self.min_segment_dx:
            return False

        new_dir = 1 if dx > 0 else -1
        if self._last_dir != 0 and new_dir != self._last_dir:
            self._reversal_times.append(ts)

        self._last_dir = new_dir
        self._anchor_x = float(x)
        self._reversal_times = [t for t in self._reversal_times if t >= cutoff]

        if len(self._reversal_times) >= self.required_reversals:
            if (ts - self._last_trigger_ts) >= self.trigger_cooldown_sec:
                self._last_trigger_ts = ts
                self.reset()
                return True

        return False


class EdgePeekController(QObject):
    """屏幕左右边缘自动吸附（支持窗口整体微藏或内部双层固定手探头）与悬停平滑探出动画控制器。"""

    hover_changed = Signal(bool, bool)  # (hovered, animate)

    SNAP_THRESHOLD_PX = 28
    HIDE_WIDTH_RATIO = 0.08
    HOVER_DURATION_MS = 200
    QUOTE_COOLDOWN_SEC = 10.0

    def __init__(self, host_window: QWidget, parent: QObject | None = None):
        super().__init__(parent or host_window)
        self._host_ref = weakref.ref(host_window)
        self.peek_side: str | None = None   # "left" | "right" | None
        self.tucked_x: int = 0
        self.popped_x: int = 0
        self.is_hovered: bool = False
        self._internal_peek: bool = False
        self._last_hover_quote_ts: float = -100.0

        self.anim = QPropertyAnimation(host_window, b"pos", self)
        self.anim.setDuration(self.HOVER_DURATION_MS)
        self.anim.setEasingCurve(QEasingCurve.OutCubic)

    @property
    def host_window(self) -> QWidget | None:
        return self._host_ref()

    @property
    def is_peeking(self) -> bool:
        return self.peek_side in ("left", "right")

    @property
    def uses_internal_peek(self) -> bool:
        return self._internal_peek

    def stop(self) -> None:
        if self.anim.state() == QPropertyAnimation.Running:
            self.anim.stop()

    def clear_peek_state(self) -> None:
        self.stop()
        was_hovered = self.is_hovered
        self.peek_side = None
        self.is_hovered = False
        self._internal_peek = False
        if was_hovered:
            self.hover_changed.emit(False, False)

    def snap_window(
        self,
        *,
        can_peek: bool,
        screen_rect: QRect | None = None,
        pos_override: QPoint | None = None,
        internal_peek: bool = False,
        edge_padding: tuple[float, float, float, float] = (0.0, 0.0, 0.0, 0.0),
    ) -> str | None:
        """根据当前窗口位置判定左/右边缘吸附或桌面中央常规状态，移动窗口并返回 peek_side ('left'|'right'|None)。"""
        self.stop()
        win_w = max(1, self.host_window.width())
        win_h = max(1, self.host_window.height())
        cur_pos = pos_override if pos_override is not None else self.host_window.pos()
        screen = screen_rect if screen_rect is not None else get_available_screen_rect(self.host_window)

        left_edge = screen.left()
        right_edge = screen.left() + screen.width()
        top_edge = screen.top()
        bottom_edge = screen.top() + screen.height()

        pad_l = int(round(win_w * max(0.0, float(edge_padding[0]))))
        pad_t = int(round(win_h * max(0.0, float(edge_padding[1]))))
        pad_r = int(round(win_w * max(0.0, float(edge_padding[2]))))
        pad_b = int(round(win_h * max(0.0, float(edge_padding[3]))))

        min_y = top_edge - pad_t if pad_t > 0 else top_edge + 4
        max_y = bottom_edge - win_h + pad_b if pad_b > 0 else bottom_edge - win_h - 4
        clamped_y = max(min_y, min(cur_pos.y(), max_y))

        if can_peek:
            # 按可见人物边缘计算距离屏幕左右边的距离（探头态下已对齐 0px，调用方可传 pad_l/pad_r=0）
            dist_left = (cur_pos.x() + pad_l) - left_edge
            dist_right = right_edge - (cur_pos.x() + win_w - pad_r)
            hide_px = 0 if internal_peek else max(10, round(win_w * self.HIDE_WIDTH_RATIO))
            peek_y = max(top_edge + 4, min(cur_pos.y(), bottom_edge - win_h - 4))

            if dist_left <= self.SNAP_THRESHOLD_PX:
                self.peek_side = "left"
                self._internal_peek = bool(internal_peek)
                self.tucked_x = left_edge - hide_px
                self.popped_x = left_edge
                self.is_hovered = False
                self.host_window.move(QPoint(self.tucked_x, peek_y))
                self.hover_changed.emit(False, False)
                return "left"

            if dist_right <= self.SNAP_THRESHOLD_PX:
                self.peek_side = "right"
                self._internal_peek = bool(internal_peek)
                self.tucked_x = right_edge - win_w + hide_px
                self.popped_x = right_edge - win_w
                self.is_hovered = False
                self.host_window.move(QPoint(self.tucked_x, peek_y))
                self.hover_changed.emit(False, False)
                return "right"

        # 非边缘探头态：允许按透明画布留白贴紧四边，保证可见人物完整位于屏幕内
        self.peek_side = None
        self._internal_peek = False
        self.is_hovered = False
        min_x = left_edge - pad_l if pad_l > 0 else left_edge + 4
        max_x = right_edge - win_w + pad_r if pad_r > 0 else right_edge - win_w - 4
        clamped_x = max(min_x, min(cur_pos.x(), max_x))
        self.tucked_x = clamped_x
        self.popped_x = clamped_x
        self.host_window.move(QPoint(clamped_x, clamped_y))
        self.hover_changed.emit(False, False)
        return None

    def set_hovered(self, hovered: bool, *, animate: bool = True) -> bool:
        """在边缘探头态下执行悬停探出或移出缩回。返回值表示是否新触发了探出动作。"""
        if not self.is_peeking:
            self.is_hovered = False
            return False

        was_hovered = self.is_hovered
        self.is_hovered = hovered
        self.hover_changed.emit(hovered, animate)

        if self._internal_peek:
            # 内部双层探头模式：窗口始终紧贴屏幕边界，由渲染层驱动身体滑出而小手固定在边框
            self.host_window.move(QPoint(self.popped_x, self.host_window.y()))
            return hovered and not was_hovered

        target_x = self.popped_x if hovered else self.tucked_x
        target_pos = QPoint(target_x, self.host_window.y())

        self.stop()
        if animate and self.host_window.isVisible():
            self.anim.setDuration(self.HOVER_DURATION_MS)
            self.anim.setEasingCurve(QEasingCurve.OutCubic)
            self.anim.setStartValue(self.host_window.pos())
            self.anim.setEndValue(target_pos)
            self.anim.start()
        else:
            self.host_window.move(target_pos)

        return hovered and not was_hovered

    def should_emit_hover_quote(self, now: float | None = None) -> bool:
        ts = time.monotonic() if now is None else float(now)
        if (ts - self._last_hover_quote_ts) >= self.QUOTE_COOLDOWN_SEC:
            self._last_hover_quote_ts = ts
            return True
        return False
