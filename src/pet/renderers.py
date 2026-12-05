"""多形象渲染器：将旧版序列帧、新版多姿态立绘与文字徽章统一抽象为相同的渲染、微动效与粒子协议。"""
import math
import os
import random
import time

from PySide6.QtCore import QEasingCurve, QObject, QPointF, QRectF, QSize, Qt, QTimer, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QFont, QImage, QMovie, QPainter, QPixmap

from pet.effects import PetParticleSystem
from pet.models import PetPackageInfo


class BasePetRenderer(QObject):
    """桌宠渲染器抽象基类。"""

    frame_updated = Signal()
    playback_finished = Signal(str)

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

    def uses_internal_peek(self) -> bool:
        return False

    def set_peek_hovered(self, hovered: bool, *, animate: bool = True) -> None:
        pass

    def get_drag_neck_ratio(self) -> tuple[float, float]:
        """返回拖拽时角色脖子（拎起点）在窗口内的归一化坐标 (nx, ny)。"""
        return (0.5, 0.5)

    def get_edge_padding_ratios(self) -> tuple[float, float, float, float]:
        """返回透明画布四边留白比例 (left, top, right, bottom)，用于拖拽贴边允许越界。"""
        return (0.0, 0.0, 0.0, 0.0)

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

    def finish_working(self, *, then_happy: bool = False) -> None:
        """结束专注敲电脑：默认直接切开心或回到静息姿态。"""
        if then_happy:
            self.set_state("happy", force=True, loop=False, return_to_idle=True, loops=1)
        else:
            self.set_state(self._default_state, force=True, loop=True, return_to_idle=False)

    def trigger_random_interaction(self) -> str | None:
        """右键或点击互动触发动作，可选返回一条台词。"""
        return None

    def on_drag_delta(self, dx: int) -> None:
        pass

    def on_drag_end(self, *, snapped_to_edge: bool = False) -> None:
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


class LiveWebPRenderer(BasePetRenderer):
    """V1 灵动桌宠渲染器：原生 QMovie 透明动态 WebP 播放 + 随机动作池 + 拎起拖拽 + 双层固定小手边缘探头。"""

    BASE_WIDTH = 176
    BASE_HEIGHT = 132
    REF_WIDTH = 480.0
    REF_HEIGHT = 360.0

    STATE_ALIASES = {
        "idle_cheek": "idle_random",
        "waving": "idle_random",
        "jumping": "happy",
        "failed": "remind",
        "waiting": "sleeping",
        "running": "working",
        "review": "working",
        "poke": "shy",
    }

    def __init__(self, package: PetPackageInfo, parent=None):
        super().__init__(package, parent)
        self._manifest = package.manifest_data or {}
        self._root_dir = package.root_dir
        self._state_configs: dict[str, dict] = {}
        self._webp_paths: dict[str, list[str]] = {}
        self._static_pixmaps: dict[str, QPixmap] = {}
        self._peek_body_pixmaps: dict[str, QPixmap] = {}
        self._peek_hands_pixmaps: dict[str, QPixmap] = {}
        self._quotes: dict[str, list[str]] = {}
        self._aligns: dict[str, str] = {}
        self._tuck_px: dict[str, float] = {}
        self._last_variant: dict[str, str] = {}
        self._last_click_action: str | None = None

        self._state = "idle"
        self._default_state = "idle"
        self._loop = True
        self._remaining_loops = 1
        self._return_to_idle = False
        self._active_webp: str | None = None
        self._is_dragging_pose = False
        self._is_running = False
        self._peek_reveal: float = 0.0
        self._last_frame_no: int = -1
        self._speed_percent: int = 100
        self._state_chain: list[tuple[str, bool, bool, int]] = []
        self._playback_gen: int = 0

        self.particles = PetParticleSystem()

        self._movie = QMovie(self)
        self._movie.setCacheMode(QMovie.CacheNone)
        self._movie.frameChanged.connect(self._on_movie_frame_changed)

        self._peek_anim = QVariantAnimation(self)
        self._peek_anim.setDuration(220)
        self._peek_anim.setEasingCurve(QEasingCurve.OutCubic)
        self._peek_anim.valueChanged.connect(self._on_peek_anim_value)

        self._idle_random_timer = QTimer(self)
        self._idle_random_timer.setSingleShot(True)
        self._idle_random_timer.timeout.connect(self._trigger_idle_random_if_resting)

        self._particle_timer = QTimer(self)
        self._particle_timer.setInterval(40)
        self._particle_timer.timeout.connect(self._on_particle_tick)

        self._load_assets()

    @property
    def is_valid(self) -> bool:
        return bool(self._webp_paths or self._static_pixmaps)

    @property
    def peek_reveal(self) -> float:
        return self._peek_reveal

    def supports_edge_peek(self) -> bool:
        return ("peek" in self._peek_body_pixmaps or "peek" in self._static_pixmaps)

    def uses_internal_peek(self) -> bool:
        return "peek" in self._peek_body_pixmaps and "peek" in self._peek_hands_pixmaps

    def get_drag_neck_ratio(self) -> tuple[float, float]:
        # 480x360 画布中角色颈部衣领位于 (240, 190) -> (0.50, 0.53)
        return (0.50, 0.53)

    def get_edge_padding_ratios(self) -> tuple[float, float, float, float]:
        # 480x360 画布中站立人物主体位于 x=[148..331], y=[73..304]
        return (0.29, 0.18, 0.29, 0.14)

    def target_size(self, scale_percent: int) -> QSize:
        scale = max(0.6, min(1.8, scale_percent / 100.0))
        return QSize(max(84, round(self.BASE_WIDTH * scale)), max(64, round(self.BASE_HEIGHT * scale)))

    def _resolve_asset(self, rel_path: str | None) -> str | None:
        if not rel_path:
            return None
        full = os.path.join(self._root_dir, rel_path)
        return full if os.path.isfile(full) else None

    def _load_assets(self) -> None:
        states = self._manifest.get("states", [])
        if not isinstance(states, list):
            return
        default_tuck = float(self._manifest.get("peekTuckPx", 82) or 82)
        for item in states:
            if not isinstance(item, dict):
                continue
            sid = item.get("id")
            if not sid:
                continue
            self._state_configs[sid] = item
            self._aligns[sid] = item.get("align", "center")
            self._tuck_px[sid] = float(item.get("tuck_px", default_tuck) or default_tuck)
            raw_quotes = item.get("quotes")
            if isinstance(raw_quotes, list):
                self._quotes[sid] = [str(q) for q in raw_quotes if str(q).strip()]

            # 1) 动态 WebP 路径列表（支持单文件与多变体随机池）
            variants: list[str] = []
            raw_variants = item.get("variants")
            if isinstance(raw_variants, list):
                for rel in raw_variants:
                    full = self._resolve_asset(rel)
                    if full:
                        variants.append(full)
            single_webp = self._resolve_asset(item.get("webp"))
            if single_webp and single_webp not in variants:
                variants.append(single_webp)
            if variants:
                self._webp_paths[sid] = variants

            # 2) 静态兜底图 / 封面图
            png_path = self._resolve_asset(item.get("png"))
            if png_path:
                pix = QPixmap(png_path)
                if not pix.isNull():
                    self._static_pixmaps[sid] = pix

            # 3) 双层固定手探头图层（body + hands）
            body_path = self._resolve_asset(item.get("body_png"))
            hands_path = self._resolve_asset(item.get("hands_png"))
            if body_path and hands_path:
                bpix = QPixmap(body_path)
                hpix = QPixmap(hands_path)
                if not bpix.isNull() and not hpix.isNull():
                    self._peek_body_pixmaps[sid] = bpix
                    self._peek_hands_pixmaps[sid] = hpix

    def _resolve_state(self, state: str) -> str:
        if state in self._webp_paths or state in self._peek_body_pixmaps or state in self._static_pixmaps:
            return state
        alias = self.STATE_ALIASES.get(state)
        if alias and (alias in self._webp_paths or alias in self._peek_body_pixmaps or alias in self._static_pixmaps):
            return alias
        return "idle" if "idle" in self._webp_paths else next(iter(self._webp_paths or self._static_pixmaps), "idle")

    def get_random_quote(self, state: str | None = None) -> str | None:
        resolved = self._resolve_state(state or self._state)
        pool = self._quotes.get(resolved) or self._quotes.get("idle") or []
        return random.choice(pool) if pool else None

    def _pick_variant_path(self, state: str) -> str | None:
        paths = self._webp_paths.get(state) or []
        if not paths:
            return None
        if len(paths) == 1:
            return paths[0]
        last = self._last_variant.get(state)
        candidates = [p for p in paths if p != last] or paths
        chosen = random.choice(candidates)
        self._last_variant[state] = chosen
        return chosen

    def _schedule_idle_random(self) -> None:
        self._idle_random_timer.stop()
        if self._is_running and self._state == "idle" and self._default_state == "idle" and "idle_random" in self._webp_paths:
            self._idle_random_timer.start(random.randint(22000, 36000))

    def _trigger_idle_random_if_resting(self) -> None:
        if not self._is_running or self._state != "idle" or self._default_state != "idle" or self._is_dragging_pose:
            return
        self.set_state("idle_random", force=True, loop=False, return_to_idle=True, loops=1)

    def _load_movie_for_state(self, state: str, *, speed_percent: int = 100) -> None:
        webp_path = self._pick_variant_path(state)
        if not webp_path:
            self._movie.stop()
            self._active_webp = None
            return
        self._movie.stop()
        self._movie.setFileName(webp_path)
        self._speed_percent = max(50, int(speed_percent))
        self._movie.setSpeed(self._speed_percent)
        self._active_webp = webp_path
        self._last_frame_no = -1
        if self._movie.isValid():
            self._movie.jumpToFrame(0)
            if self._is_running:
                self._movie.start()

    def set_peek_hovered(self, hovered: bool, *, animate: bool = True) -> None:
        target = 1.0 if hovered else 0.0
        if self._peek_anim.state() == QVariantAnimation.Running:
            self._peek_anim.stop()
        if animate and self._is_running:
            self._peek_anim.setStartValue(float(self._peek_reveal))
            self._peek_anim.setEndValue(target)
            self._peek_anim.start()
        else:
            self._peek_reveal = target
            self.frame_updated.emit()

    def _on_peek_anim_value(self, value) -> None:
        try:
            self._peek_reveal = max(0.0, min(1.0, float(value)))
        except (TypeError, ValueError):
            pass
        self.frame_updated.emit()

    def start_default(self) -> None:
        self._is_running = True
        self.set_state(self._default_state, force=True, loop=True, return_to_idle=False)

    def resume(self) -> None:
        self._is_running = True
        if self._state in ("peek", "peek_right"):
            self._movie.stop()
        else:
            if self._active_webp and self._movie.isValid():
                if self._movie.state() != QMovie.Running:
                    self._movie.start()
            else:
                self._load_movie_for_state(self._state)
            self._schedule_idle_random()
        self.frame_updated.emit()

    def stop(self) -> None:
        self._is_running = False
        self._idle_random_timer.stop()
        self._particle_timer.stop()
        if self._peek_anim.state() == QVariantAnimation.Running:
            self._peek_anim.stop()
        self._movie.stop()
        self.particles.clear()

    def _on_particle_tick(self) -> None:
        self.particles.step(0.04)
        if not self.particles.has_particles():
            self._particle_timer.stop()
        self.frame_updated.emit()

    def _on_movie_frame_changed(self, frame_number: int) -> None:
        total = self._movie.frameCount()
        wrapped = (self._last_frame_no >= 0 and frame_number < self._last_frame_no) or (
            total > 1 and frame_number >= total - 1
        )
        self._last_frame_no = frame_number
        self.frame_updated.emit()

        if not wrapped or not self._is_running:
            return

        if not self._loop:
            self._remaining_loops -= 1
            if self._remaining_loops <= 0:
                gen = self._playback_gen
                finished_state = self._state
                QTimer.singleShot(0, lambda g=gen, st=finished_state: self._on_playback_ended(g, st))
        elif self._state == "working_loop":
            # 每轮正反打字循环结束后轻微变换节奏倍率（90% ~ 114%），避免长时间番茄钟显得机械
            new_spd = random.randint(90, 114)
            self._speed_percent = new_spd
            self._movie.setSpeed(new_spd)
        elif self._state == "drag_loop":
            # 每轮正反悬空摆动循环结束后微调钟摆节奏（94% ~ 108%）
            new_spd = random.randint(94, 108)
            self._speed_percent = new_spd
            self._movie.setSpeed(new_spd)
        elif self._state == "sleeping" and len(self._webp_paths.get("sleeping", [])) > 1:
            # 打瞌睡多版本循环播放时，每次播完无缝轮换另一版（v1 <-> v3）
            QTimer.singleShot(0, self._rotate_sleeping_variant)

    def _on_playback_ended(self, gen: int, finished_state: str) -> None:
        if not self._is_running or gen != self._playback_gen or self._loop:
            return
        self.playback_finished.emit(finished_state)
        if self._state_chain:
            next_st, next_loop, next_ret, next_spd = self._state_chain.pop(0)
            self.set_state(
                next_st,
                force=True,
                loop=next_loop,
                return_to_idle=next_ret,
                loops=1,
                speed_percent=next_spd,
                _keep_chain=True,
            )
        elif self._return_to_idle:
            self.set_state(self._default_state, force=True, loop=True, return_to_idle=False)
        else:
            self._movie.stop()

    def _rotate_sleeping_variant(self) -> None:
        if self._is_running and self._state == "sleeping" and self._loop:
            self._load_movie_for_state("sleeping")

    def set_state(
        self,
        state: str,
        *,
        force: bool = False,
        loop: bool = True,
        return_to_idle: bool = False,
        loops: int = 1,
        speed_percent: int = 100,
        _keep_chain: bool = False,
    ) -> str | None:
        # 番茄钟进入专注时自动切分：working_enter（打开电脑）-> working_loop（持续敲键盘）
        if (
            state == "working"
            and loop
            and "working_enter" in self._webp_paths
            and "working_loop" in self._webp_paths
        ):
            if self._state in ("working_enter", "working_loop"):
                return self.get_random_quote("working")
            else:
                self._state_chain = [("working_loop", True, False, 100)]
                return self.set_state(
                    "working_enter",
                    force=True,
                    loop=False,
                    return_to_idle=False,
                    loops=1,
                    speed_percent=100,
                    _keep_chain=True,
                )

        resolved = self._resolve_state(state)
        prev_state = self._state
        if not force and resolved == self._state and self._active_webp is not None:
            return self.get_random_quote(resolved)

        if not _keep_chain:
            self._state_chain.clear()

        self._playback_gen += 1
        self._idle_random_timer.stop()
        self._state = resolved
        self._loop = bool(loop)
        self._return_to_idle = bool(return_to_idle)
        # 动态视频每段完整演完 1 遍即可
        single_play_states = (
            "happy", "shy", "petting", "eating", "sleeping",
            "working", "working_enter", "working_exit",
            "drag_up", "drag_down", "idle_random", "remind",
        )
        self._remaining_loops = 1 if resolved in single_play_states else max(1, int(loops))

        if resolved in ("peek", "peek_right"):
            self._movie.stop()
            self._active_webp = None
            if prev_state != resolved:
                self._peek_reveal = 0.0
            self.frame_updated.emit()
        else:
            self._load_movie_for_state(resolved, speed_percent=speed_percent)
            self._schedule_idle_random()
            self.frame_updated.emit()

        if resolved == "petting":
            self.particles.burst("heart", count=3)
            if not self._particle_timer.isActive():
                self._particle_timer.start()
        elif resolved == "happy":
            self.particles.burst("star", count=4)
            if not self._particle_timer.isActive():
                self._particle_timer.start()

        return self.get_random_quote(resolved)

    def finish_working(self, *, then_happy: bool = False) -> None:
        """先完整播放收电脑动画 (working_exit)，结束后再接开心跃动（番茄完成）或回到静息态（提前终止）。"""
        self._state_chain.clear()
        in_working = self._state in ("working", "working_enter", "working_loop")
        if in_working and "working_exit" in self._webp_paths:
            if then_happy:
                self._state_chain = [("happy", False, True, 100)]
                self.set_state(
                    "working_exit",
                    force=True,
                    loop=False,
                    return_to_idle=False,
                    loops=1,
                    speed_percent=100,
                    _keep_chain=True,
                )
            else:
                self.set_state(
                    "working_exit",
                    force=True,
                    loop=False,
                    return_to_idle=True,
                    loops=1,
                    speed_percent=100,
                )
        elif then_happy:
            self.set_state("happy", force=True, loop=False, return_to_idle=True, loops=1)
        else:
            self.set_state(self._default_state, force=True, loop=True, return_to_idle=False)

    def trigger_random_interaction(self) -> str | None:
        pool = [s for s in ("shy", "happy", "idle_random") if s in self._webp_paths]
        if not pool:
            return self.get_random_quote(self._state)
        candidates = [s for s in pool if s != self._last_click_action] or pool
        chosen = random.choice(candidates)
        self._last_click_action = chosen
        return self.set_state(chosen, force=True, loop=False, return_to_idle=True, loops=1)

    def on_drag_delta(self, dx: int) -> None:
        if not self._is_dragging_pose:
            self._is_dragging_pose = True
            if "drag_up" in self._webp_paths and "drag_loop" in self._webp_paths:
                self._state_chain = [("drag_loop", True, False, 100)]
                self.set_state(
                    "drag_up",
                    force=True,
                    loop=False,
                    return_to_idle=False,
                    loops=1,
                    speed_percent=200,
                    _keep_chain=True,
                )
            elif "drag" in self._webp_paths:
                self.set_state("drag", force=True, loop=True, return_to_idle=False)

    def on_drag_end(self, *, snapped_to_edge: bool = False) -> None:
        if self._is_dragging_pose:
            self._is_dragging_pose = False
            self._state_chain.clear()
            if snapped_to_edge:
                return
            if "drag_down" in self._webp_paths:
                self.set_state(
                    "drag_down",
                    force=True,
                    loop=False,
                    return_to_idle=True,
                    loops=1,
                    speed_percent=125,
                )
            else:
                self.set_state(self._default_state, force=True, loop=True, return_to_idle=False)

    def _paint_two_layer_peek(self, painter: QPainter, rect, state_id: str, dpr: float) -> None:
        body_pix = self._peek_body_pixmaps.get(state_id)
        hands_pix = self._peek_hands_pixmaps.get(state_id)
        if body_pix is None or hands_pix is None:
            fallback = self._static_pixmaps.get(state_id)
            if fallback is not None and not fallback.isNull():
                painter.save()
                painter.setRenderHint(QPainter.SmoothPixmapTransform, True)
                painter.drawPixmap(rect, fallback)
                painter.restore()
            return

        align = self._aligns.get(state_id, "left")
        tuck_ref = self._tuck_px.get(state_id, 82.0)

        # 按保持比例缩放至窗口高度，确保与站立态人物比例一致且边缘严格贴齐 0px
        scale_factor = min(rect.width() / self.REF_WIDTH, rect.height() / self.REF_HEIGHT)
        draw_w = self.REF_WIDTH * scale_factor
        draw_h = self.REF_HEIGHT * scale_factor
        draw_y = rect.top() + (rect.height() - draw_h) / 2.0

        edge_bleed = 1.0
        if align == "right":
            base_x = rect.left() + rect.width() - draw_w + edge_bleed
            tuck_dx = (tuck_ref * scale_factor) * (1.0 - self._peek_reveal)
        else:
            base_x = float(rect.left()) - edge_bleed
            tuck_dx = -(tuck_ref * scale_factor) * (1.0 - self._peek_reveal)

        painter.save()
        painter.setClipRect(rect)
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setRenderHint(QPainter.SmoothPixmapTransform, True)

        # 第 1 层：探出/藏入的身体（平时藏得深，悬停平滑滑出，超出屏幕边自动裁剪）
        body_rect = QRectF(base_x + tuck_dx, draw_y, draw_w, draw_h)
        painter.drawPixmap(body_rect, body_pix, QRectF(body_pix.rect()))

        # 第 2 层：固定在屏幕边缘的小手（始终钉死在 0px 屏幕边上，不随身体滑动）
        hands_rect = QRectF(base_x, draw_y, draw_w, draw_h)
        painter.drawPixmap(hands_rect, hands_pix, QRectF(hands_pix.rect()))

        painter.restore()

    def paint(self, painter: QPainter, rect, dpr: float = 1.0, scale_percent: int = 100) -> None:
        if self._state in ("peek", "peek_right") and self.uses_internal_peek():
            self._paint_two_layer_peek(painter, rect, self._state, dpr)
            self.particles.paint(painter, rect, scale_percent=scale_percent)
            return

        frame_pix = self._movie.currentPixmap() if self._movie.isValid() else QPixmap()
        if frame_pix.isNull():
            frame_pix = self._static_pixmaps.get(self._state) or self._static_pixmaps.get("idle") or QPixmap()
        if frame_pix.isNull():
            return

        scale_factor = min(rect.width() / max(1, frame_pix.width()), rect.height() / max(1, frame_pix.height()))
        draw_w = frame_pix.width() * scale_factor
        draw_h = frame_pix.height() * scale_factor
        draw_x = rect.left() + (rect.width() - draw_w) / 2.0
        draw_y = rect.top() + (rect.height() - draw_h) / 2.0

        painter.save()
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setRenderHint(QPainter.SmoothPixmapTransform, True)
        painter.drawPixmap(QRectF(draw_x, draw_y, draw_w, draw_h), frame_pix, QRectF(frame_pix.rect()))
        painter.restore()

        self.particles.paint(painter, rect, scale_percent=scale_percent)


def create_renderer_for_package(package: PetPackageInfo, parent=None) -> BasePetRenderer:
    if package.kind == "live_webp":
        renderer = LiveWebPRenderer(package, parent=parent)
        if renderer.is_valid:
            return renderer
    elif package.kind == "moe_illust":
        renderer = MoeManifestRenderer(package, parent=parent)
        if renderer.is_valid:
            return renderer
    elif package.kind == "spritesheet":
        renderer = SpritesheetPetRenderer(package, parent=parent)
        if renderer.is_valid:
            return renderer
    return JiabeiBadgeRenderer(package, parent=parent)
