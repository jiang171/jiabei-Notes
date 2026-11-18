"""多形象渲染器：将旧版序列帧、新版多姿态立绘与文字徽章统一抽象为相同的渲染、微动效与粒子协议。"""
import math
import os
import random
import time

from PySide6.QtCore import QObject, QPointF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPixmap

from pet.effects import PetParticleSystem
from pet.models import PetPackageInfo


class BasePetRenderer(QObject):
    """桌宠渲染器抽象基类。"""

    frame_updated = Signal()

    def __init__(self, package: PetPackageInfo, parent=None):
        super().__init__(parent)
        self.package = package
        self._state = "idle"
        self._default_state = "idle"

    @property
    def state(self) -> str:
        return self._state

    @property
    def default_state(self) -> str:
        return self._default_state

    def set_default_state(self, state: str) -> None:
        self._default_state = state or "idle"

    def supports_edge_peek(self) -> bool:
        return False

    def target_size(self, scale_percent: int) -> QSize:
        return QSize(36, 60)

    def start_default(self) -> None:
        pass

    def resume(self) -> None:
        pass

    def stop(self) -> None:
        pass

    def set_state(
        self,
        state: str,
        *,
        force: bool = False,
        loop: bool = True,
        return_to_idle: bool = False,
        loops: int = 1,
    ) -> str | None:
        """切换姿态，可选返回一条关联气泡台词。"""
        return None

    def trigger_random_interaction(self) -> str | None:
        """右键或点击互动触发动作，可选返回一条台词。"""
        return None

    def on_drag_delta(self, dx: int) -> None:
        pass

    def on_drag_end(self) -> None:
        pass

    def paint(self, painter: QPainter, rect, dpr: float = 1.0, scale_percent: int = 100) -> None:
        raise NotImplementedError


class JiabeiBadgeRenderer(BasePetRenderer):
    """内置极简「加贝」文字圆角徽章渲染器。"""

    def target_size(self, scale_percent: int) -> QSize:
        scale = max(0.6, scale_percent / 100.0)
        return QSize(max(32, round(36 * scale)), max(52, round(60 * scale)))

    def start_default(self) -> None:
        self._state = self._default_state
        self.frame_updated.emit()

    def paint(self, painter: QPainter, rect, dpr: float = 1.0, scale_percent: int = 100) -> None:
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setBrush(QColor(255, 248, 238, 242))
        painter.setPen(QColor(139, 90, 43, 138))
        adjusted = rect.adjusted(1, 1, -1, -1)
        painter.drawRoundedRect(adjusted, 12, 12)

        font = QFont("Microsoft YaHei", max(10, round(13 * scale_percent / 100)))
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(QColor("#8B5A2B"))
        painter.drawText(rect, Qt.AlignCenter, "加\n贝")
        painter.restore()


class SpritesheetPetRenderer(BasePetRenderer):
    """旧版 Codex Pet 8×9 精灵表逐帧动画渲染器（100% 保留原陆思妤精灵帧动画行为）。"""

    STATE_ROWS = {
        "idle": 0,
        "running-right": 1,
        "running-left": 2,
        "waving": 3,
        "jumping": 4,
        "failed": 5,
        "waiting": 6,
        "running": 7,
        "review": 8,
    }
    STATE_DURATIONS = {
        "idle": [280, 110, 110, 140, 140, 320],
        "running-right": [120, 120, 120, 120, 120, 120, 120, 220],
        "running-left": [120, 120, 120, 120, 120, 120, 120, 220],
        "waving": [140, 140, 140, 280],
        "jumping": [140, 140, 140, 140, 280],
        "failed": [210, 210, 210, 210, 210, 210, 210, 360],
        "waiting": [150, 150, 150, 150, 150, 260],
        "running": [170, 170, 170, 170, 170, 300],
        "review": [150, 150, 150, 150, 150, 280],
    }
    ACTION_LOOPS = {
        "waving": 2,
        "jumping": 2,
        "failed": 1,
        "waiting": 2,
        "running": 1,
        "review": 2,
    }
    STATE_ALIASES = {
        "happy": "jumping",
        "eating": "jumping",
        "remind": "failed",
        "working": "review",
        "petting": "waving",
        "sleeping": "waiting",
        "peek": "waving",
        "peek_right": "waving",
    }

    def __init__(self, package: PetPackageInfo, parent=None):
        super().__init__(package, parent)
        self._states: dict[str, list[QPixmap]] = {}
        self._state = "idle"
        self._frames: list[QPixmap] = []
        self._frame_index = 0
        self._loop = False
        self._remaining_loops = 1
        self._return_to_idle = True
        self._last_random_action = None

        self._frame_timer = QTimer(self)
        self._frame_timer.timeout.connect(self._advance_frame)
        self._idle_delay_timer = QTimer(self)
        self._idle_delay_timer.setSingleShot(True)
        self._idle_delay_timer.timeout.connect(self._play_periodic_idle)

        self._load_spritesheet()

    @property
    def is_valid(self) -> bool:
        return "idle" in self._states

    def _load_spritesheet(self) -> None:
        path = self.package.spritesheet_path
        if not path or not os.path.isfile(path):
            return
        sheet = QPixmap(path)
        if sheet.isNull():
            return
        cell_w = sheet.width() // 8
        cell_h = sheet.height() // 9
        if cell_w <= 0 or cell_h <= 0:
            return

        states = {}
        for state, row in self.STATE_ROWS.items():
            frames = []
            for col in range(8):
                frame = sheet.copy(col * cell_w, row * cell_h, cell_w, cell_h)
                if self._has_visible_pixels(frame):
                    frames.append(frame)
            if frames:
                states[state] = frames
        self._states = states
        self._frames = self._states.get("idle", [])

    @staticmethod
    def _has_visible_pixels(pixmap: QPixmap) -> bool:
        image = pixmap.toImage()
        step_x = max(1, image.width() // 24)
        step_y = max(1, image.height() // 24)
        for y in range(0, image.height(), step_y):
            for x in range(0, image.width(), step_x):
                if image.pixelColor(x, y).alpha() > 12:
                    return True
        return False

    def target_size(self, scale_percent: int) -> QSize:
        scale = scale_percent / 100.0
        return QSize(max(58, round(96 * scale)), max(62, round(104 * scale)))

    def start_default(self) -> None:
        if self._default_state != "idle":
            self.set_state(self._default_state, force=True, loop=True, return_to_idle=False)
        else:
            self.show_idle_static(schedule=True)

    def resume(self) -> None:
        if not self._frame_timer.isActive() and not self._idle_delay_timer.isActive():
            self.start_default()

    def stop(self) -> None:
        self._frame_timer.stop()
        self._idle_delay_timer.stop()

    def show_idle_static(self, schedule: bool = False) -> None:
        base_key = self.STATE_ALIASES.get(self._default_state, self._default_state)
        frames = self._states.get(base_key) or self._states.get("idle", [])
        if not frames:
            return
        self._frame_timer.stop()
        self._state = base_key if base_key in self._states else "idle"
        self._frames = frames
        self._frame_index = 0
        self._loop = False
        self._remaining_loops = 1
        self._return_to_idle = True
        self.frame_updated.emit()
        if schedule:
            self._idle_delay_timer.start(3000)

    def _play_periodic_idle(self) -> None:
        target = self._default_state if self._default_state != "idle" else "idle"
        self.set_state(target, force=True, loop=False, return_to_idle=True)

    def _advance_frame(self) -> None:
        if not self._frames:
            self._frame_timer.stop()
            return
        nxt = self._frame_index + 1
        if nxt >= len(self._frames):
            if self._loop:
                nxt = 0
            elif self._remaining_loops > 1:
                self._remaining_loops -= 1
                nxt = 0
            elif self._return_to_idle:
                self.show_idle_static(schedule=True)
                return
            else:
                self._frame_timer.stop()
                return
        self._frame_index = nxt
        self.frame_updated.emit()
        durations = self.STATE_DURATIONS.get(self._state, self.STATE_DURATIONS["idle"])
        self._frame_timer.start(durations[self._frame_index % len(durations)])

    def set_state(
        self,
        state: str,
        *,
        force: bool = False,
        loop: bool = True,
        return_to_idle: bool = False,
        loops: int = 1,
    ) -> str | None:
        mapped = self.STATE_ALIASES.get(state, state)
        if mapped == self._state and not force:
            return None
        frames = self._states.get(mapped) or self._states.get("idle", [])
        if not frames:
            return None
        self._idle_delay_timer.stop()
        self._state = mapped
        self._frames = frames
        self._frame_index = 0
        self._loop = loop
        self._remaining_loops = max(1, int(loops))
        self._return_to_idle = return_to_idle
        self.frame_updated.emit()
        durations = self.STATE_DURATIONS.get(mapped, self.STATE_DURATIONS["idle"])
        self._frame_timer.start(durations[0])
        return None

    def trigger_random_interaction(self) -> str | None:
        choices = [s for s in self.ACTION_LOOPS if s in self._states]
        if not choices:
            return None
        if len(choices) > 1 and self._last_random_action in choices:
            choices = [s for s in choices if s != self._last_random_action]
        chosen = random.choice(choices)
        self._last_random_action = chosen
        self.set_state(chosen, force=True, loop=False, return_to_idle=True, loops=self.ACTION_LOOPS.get(chosen, 1))
        return None

    def on_drag_delta(self, dx: int) -> None:
        if dx > 2:
            self.set_state("running-right", loop=True)
        elif dx < -2:
            self.set_state("running-left", loop=True)

    def on_drag_end(self) -> None:
        self.show_idle_static(schedule=True)

    def paint(self, painter: QPainter, rect, dpr: float = 1.0, scale_percent: int = 100) -> None:
        if not self._frames:
            return
        frame = self._frames[self._frame_index % len(self._frames)]
        phys_w = max(1, int(rect.width() * dpr))
        phys_h = max(1, int(rect.height() * dpr))
        scaled = frame.scaled(QSize(phys_w, phys_h), Qt.KeepAspectRatio, Qt.SmoothTransformation)
        scaled.setDevicePixelRatio(dpr)
        logical_w = scaled.width() / dpr
        logical_h = scaled.height() / dpr
        x = rect.x() + (rect.width() - logical_w) / 2
        y = rect.y() + (rect.height() - logical_h) / 2
        painter.drawPixmap(int(x), int(y), scaled)


class MoeManifestRenderer(BasePetRenderer):
    """新版多姿态高清立绘渲染器：支持脚底锚点呼吸/弹跳/轻晃微动效、150ms 双图交叉淡入淡出与画布矢量粒子。"""

    INTERACTIVE_STATES = ["petting", "working", "eating", "happy"]
    ANIM_INTERVAL_MS = 33           # ~30fps 轻量帧驱动
    CROSSFADE_DURATION_SEC = 0.15   # 150ms 姿态切换交叉淡入淡出

    def __init__(self, package: PetPackageInfo, parent=None):
        super().__init__(package, parent)
        self._pixmaps: dict[str, QPixmap] = {}
        self._quotes: dict[str, list[str]] = {}
        self._aligns: dict[str, str] = {}
        self._scaled_cache: dict[tuple[str, int, int], QPixmap] = {}
        self.peek_calibration: dict = dict(package.manifest_data.get("peekCalibration") or {})

        self._state = "idle"
        self._prev_state: str | None = None
        self._fade_progress: float = 1.0
        self._phase: float = 0.0
        self._last_tick_ts: float | None = None
        self._last_action: str | None = None

        self.particles = PetParticleSystem()

        self._anim_timer = QTimer(self)
        self._anim_timer.setInterval(self.ANIM_INTERVAL_MS)
        self._anim_timer.timeout.connect(self._on_anim_tick)

        self._revert_timer = QTimer(self)
        self._revert_timer.setSingleShot(True)
        self._revert_timer.timeout.connect(self._revert_to_default)

        self._load_manifest()

    @property
    def is_valid(self) -> bool:
        return bool(self._pixmaps)

    @property
    def is_crossfading(self) -> bool:
        return self._prev_state is not None and self._fade_progress < 1.0

    @property
    def fade_progress(self) -> float:
        return self._fade_progress

    @property
    def phase(self) -> float:
        return self._phase

    def supports_edge_peek(self) -> bool:
        return "peek" in self._pixmaps or "peek_right" in self._pixmaps

    def _load_manifest(self) -> None:
        states = self.package.manifest_data.get("states", [])
        for item in states:
            sid = item.get("id")
            if not sid:
                continue
            rel_webp = item.get("webp") or item.get("png")
            rel_png = item.get("png")
            loaded_pix: QPixmap | None = None
            for rel in (rel_webp, rel_png):
                if not rel:
                    continue
                full = os.path.join(self.package.root_dir, rel)
                if os.path.isfile(full):
                    pix = QPixmap(full)
                    if not pix.isNull():
                        loaded_pix = pix
                        break

            # 若配置了 flip_x 但未提供单独镜像文件，则从 raw_file 或 peek 镜像兜底生成
            if loaded_pix is None and item.get("flip_x") and "peek" in self._pixmaps:
                mirrored_img = self._pixmaps["peek"].toImage().mirrored(True, False)
                loaded_pix = QPixmap.fromImage(mirrored_img)

            if loaded_pix is not None and not loaded_pix.isNull():
                self._pixmaps[sid] = loaded_pix
            self._quotes[sid] = list(item.get("quotes") or [])
            self._aligns[sid] = str(item.get("align") or "center")

    def target_size(self, scale_percent: int) -> QSize:
        scale = scale_percent / 100.0
        return QSize(max(64, round(108 * scale)), max(68, round(114 * scale)))

    def start_default(self) -> None:
        target = self._default_state if self._default_state in self._pixmaps else (
            "idle" if "idle" in self._pixmaps else next(iter(self._pixmaps), "idle")
        )
        self._prev_state = None
        self._fade_progress = 1.0
        self._state = target
        self.particles.set_state_mode(target, initial_burst=False)
        self._start_anim_loop()
        self.frame_updated.emit()

    def resume(self) -> None:
        if self.is_valid and not self._anim_timer.isActive():
            self._start_anim_loop()

    def stop(self) -> None:
        self._anim_timer.stop()
        self._revert_timer.stop()
        self._last_tick_ts = None
        self._prev_state = None
        self._fade_progress = 1.0
        self.particles.clear()

    def _start_anim_loop(self) -> None:
        self._last_tick_ts = time.monotonic()
        if not self._anim_timer.isActive():
            self._anim_timer.start()

    def _revert_to_default(self) -> None:
        fallback = self._default_state if self._default_state in self._pixmaps else "idle"
        self.set_state(fallback, force=True, loop=True, return_to_idle=False)

    def _on_anim_tick(self) -> None:
        now = time.monotonic()
        if self._last_tick_ts is None:
            dt = self.ANIM_INTERVAL_MS / 1000.0
        else:
            dt = max(0.016, min(0.10, now - self._last_tick_ts))
        self._last_tick_ts = now
        self.step_animation(dt)

    def step_animation(self, dt: float = 0.033) -> None:
        """推进相位角、交叉淡入淡出与粒子生命周期（可供定时器或单元测试直接调用）。"""
        dt = max(0.005, min(0.20, float(dt)))
        self._phase = (self._phase + dt) % (math.tau * 120.0)

        if self._prev_state is not None:
            self._fade_progress = min(1.0, self._fade_progress + dt / self.CROSSFADE_DURATION_SEC)
            if self._fade_progress >= 1.0:
                self._prev_state = None

        self.particles.step(dt)
        self.frame_updated.emit()

    def get_random_quote(self, state: str | None = None) -> str | None:
        key = state or self._state
        pool = self._quotes.get(key) or self._quotes.get("idle") or []
        return random.choice(pool) if pool else None

    def set_state(
        self,
        state: str,
        *,
        force: bool = False,
        loop: bool = True,
        return_to_idle: bool = False,
        loops: int = 1,
    ) -> str | None:
        fallback = self._default_state if self._default_state in self._pixmaps else "idle"
        target = state if state in self._pixmaps else fallback
        if target not in self._pixmaps:
            if not self._pixmaps:
                return None
            target = next(iter(self._pixmaps))

        if target != self._state:
            self._prev_state = self._state
            self._fade_progress = 0.0
            self._state = target
            self.particles.set_state_mode(target, initial_burst=True)
            self._start_anim_loop()
            self.frame_updated.emit()
        elif force:
            self.particles.set_state_mode(target, initial_burst=True)
            self._start_anim_loop()
            self.frame_updated.emit()

        if return_to_idle and target != fallback:
            self._revert_timer.start(max(2600, 2200 * max(1, int(loops))))
        else:
            self._revert_timer.stop()

        return self.get_random_quote(target)

    def trigger_random_interaction(self) -> str | None:
        choices = [s for s in self.INTERACTIVE_STATES if s in self._pixmaps]
        if not choices:
            return self.get_random_quote("idle")
        if len(choices) > 1 and self._last_action in choices:
            choices = [s for s in choices if s != self._last_action]
        chosen = random.choice(choices)
        self._last_action = chosen
        return self.set_state(chosen, force=True, loop=False, return_to_idle=True, loops=2)

    def on_drag_end(self) -> None:
        fallback = self._default_state if self._default_state in self._pixmaps else "idle"
        if self._state != fallback:
            self.set_state(fallback, force=True)

    @staticmethod
    def _compute_pose_transform(state: str, phase: float) -> tuple[float, float, float, float, float]:
        """计算指定姿态在当前相位下的微动效参数: (dx, dy, sx, sy, angle_deg)。"""
        if state == "working":
            breath = 0.5 * (1.0 - math.cos(phase * 2.6))
            sy = 1.0 + 0.018 * breath
            sx = 1.0 - 0.004 * breath
            dy = 1.5 * math.sin(phase * 2.6)
            angle = 0.55 * math.sin(phase * 5.2)
            return 0.0, dy, sx, sy, angle

        if state in ("happy", "eating"):
            freq = 6.0 if state == "happy" else 5.2
            amp_y = 3.8 if state == "happy" else 2.8
            bounce = abs(math.sin(phase * freq))
            dy = -amp_y * bounce
            sy = 1.0 + 0.022 * bounce
            sx = 1.0 - 0.010 * bounce
            angle = 2.0 * math.sin(phase * (freq * 0.5))
            return 0.0, dy, sx, sy, angle

        if state == "petting":
            sway = math.sin(phase * 5.0)
            squish = 0.5 + 0.5 * math.cos(phase * 10.0)
            dx = 1.8 * sway
            dy = 0.8 * abs(sway)
            sy = 0.990 + 0.016 * squish
            sx = 1.006 - 0.008 * squish
            angle = 2.8 * sway
            return dx, dy, sx, sy, angle

        if state == "remind":
            tremble = math.sin(phase * 21.0) * (0.65 + 0.35 * math.sin(phase * 3.6))
            dx = 1.7 * tremble
            dy = -1.0 * abs(math.sin(phase * 4.2))
            sy = 1.0 + 0.010 * abs(math.sin(phase * 4.2))
            angle = 1.2 * tremble
            return dx, dy, 1.0, sy, angle

        if state == "sleeping":
            breath = 0.5 * (1.0 - math.cos(phase * 1.25))
            sy = 0.992 + 0.022 * breath
            sx = 1.007 - 0.009 * breath
            dy = 1.1 * (1.0 - breath)
            return 0.0, dy, sx, sy, 0.0

        if state in ("peek", "peek_right", "peek_closeup"):
            breath = 0.5 * (1.0 - math.cos(phase * 2.1))
            sy = 1.0 + 0.014 * breath
            dy = 1.0 * math.sin(phase * 2.1)
            return 0.0, dy, 1.0, sy, 0.0

        # 默认 idle: 柔和脚底锚点微呼吸 (1.0 ~ 1.018) + 上下微浮动 (±1.5px)
        breath = 0.5 * (1.0 - math.cos(phase * 2.2))
        sy = 1.0 + 0.018 * breath
        sx = 1.0 - 0.004 * breath
        dy = 1.5 * math.sin(phase * 2.2)
        return 0.0, dy, sx, sy, 0.0

    def _get_scaled_pixmap(self, state_id: str, phys_w: int, phys_h: int, dpr: float) -> QPixmap | None:
        pix = self._pixmaps.get(state_id)
        if pix is None or pix.isNull():
            return None
        key = (state_id, phys_w, phys_h)
        cached = self._scaled_cache.get(key)
        if cached is not None:
            cached.setDevicePixelRatio(dpr)
            return cached

        if len(self._scaled_cache) >= 36:
            self._scaled_cache.clear()
        scaled = pix.scaled(QSize(phys_w, phys_h), Qt.KeepAspectRatio, Qt.SmoothTransformation)
        scaled.setDevicePixelRatio(dpr)
        self._scaled_cache[key] = scaled
        return scaled

    def _draw_pose_layer(
        self,
        painter: QPainter,
        rect,
        state_id: str,
        dpr: float,
        opacity: float,
        pop_boost: float = 0.0,
    ) -> None:
        if opacity <= 0.01:
            return

        align = self._aligns.get(state_id, "center")
        if align in ("left", "left_bottom"):
            draw_area = rect.adjusted(0, 5, 0, -2)
        elif align == "right":
            draw_area = rect.adjusted(0, 5, 0, -2)
        else:
            draw_area = rect.adjusted(2, 6, -2, -2)

        if draw_area.width() <= 4 or draw_area.height() <= 4:
            draw_area = rect

        phys_w = max(1, int(draw_area.width() * dpr))
        phys_h = max(1, int(draw_area.height() * dpr))
        scaled = self._get_scaled_pixmap(state_id, phys_w, phys_h, dpr)
        if scaled is None:
            return

        logical_w = scaled.width() / dpr
        logical_h = scaled.height() / dpr

        if align in ("left", "left_bottom"):
            base_x = float(draw_area.left())
        elif align == "right":
            base_x = float(draw_area.left() + draw_area.width() - logical_w)
        else:
            base_x = float(draw_area.left() + (draw_area.width() - logical_w) / 2.0)

        base_bottom_y = float(draw_area.top() + draw_area.height())
        dx, dy, sx, sy, angle_deg = self._compute_pose_transform(state_id, self._phase)
        if pop_boost > 0.001:
            sx *= 1.0 - 0.024 * pop_boost
            sy *= 1.0 + 0.042 * pop_boost
            dy -= 2.2 * pop_boost

        anchor_x = base_x + logical_w / 2.0 + dx
        anchor_y = base_bottom_y + dy

        painter.save()
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setRenderHint(QPainter.SmoothPixmapTransform, True)
        painter.setOpacity(max(0.0, min(1.0, opacity)))
        painter.translate(anchor_x, anchor_y)
        if abs(angle_deg) > 0.01:
            painter.rotate(angle_deg)
        painter.scale(sx, sy)
        painter.drawPixmap(QPointF(-logical_w / 2.0, -logical_h), scaled)
        painter.restore()

    def paint(self, painter: QPainter, rect, dpr: float = 1.0, scale_percent: int = 100) -> None:
        if not self._pixmaps:
            return

        current = self._state if self._state in self._pixmaps else next(iter(self._pixmaps))
        pop_boost = 0.0
        if self._prev_state is not None and self._fade_progress < 1.0:
            t = max(0.0, min(1.0, self._fade_progress))
            pop_boost = math.sin(math.pi * t)

        self._draw_pose_layer(painter, rect, current, dpr, 1.0, pop_boost=pop_boost)

        # 叠加轻量矢量浮动粒子（♥ / ✦ / ♪ / Zzz）
        self.particles.paint(painter, rect, scale_percent=scale_percent)


def create_renderer_for_package(package: PetPackageInfo, parent=None) -> BasePetRenderer:
    if package.kind == "moe_illust":
        renderer = MoeManifestRenderer(package, parent=parent)
        if renderer.is_valid:
            return renderer
    elif package.kind == "spritesheet":
        renderer = SpritesheetPetRenderer(package, parent=parent)
        if renderer.is_valid:
            return renderer
    return JiabeiBadgeRenderer(package, parent=parent)
