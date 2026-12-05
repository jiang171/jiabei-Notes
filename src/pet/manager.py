"""桌宠总控管理器（Facade）：统一协调双宿主窗口、边缘探头、摸头投喂、番茄专注、时间感知、好感度手账与事件总线联动。"""
from datetime import datetime
import math
import time

from PySide6.QtCore import QObject, QPoint, QRect, QTimer, Signal
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QMenu, QWidget

from pet.bubble import PetBubble
from pet.companion_window import PetCompanionWindow
from pet.effects import get_available_screen_rect
from pet.models import (
    AchievementDef,
    LevelInfo,
    PetPackageInfo,
    PetStats,
    compute_level_info,
    discover_pet_packages,
    evaluate_new_achievements,
    get_time_greeting,
    is_late_night_sleep_window,
)
from pet.pet_widget import CollapsePetButton
from pet.pomodoro_dialog import PomodoroCompleteDialog
from pet.settings_panel import PetSettingsPanel
from pet.status_dialog import PetStatusDialog
from ui.common.icons import svg_icon
from ui.common.theme import CONTEXT_MENU_QSS


class PetManager(QObject):
    """对外提供稳定的单一接口，隔离主窗口与桌宠内部实现。"""

    stats_updated = Signal()
    achievement_unlocked = Signal(object)

    PAT_AFFECTION_COOLDOWN_SEC = 8.0
    IDLE_SLEEP_NORMAL_SEC = 600.0
    IDLE_SLEEP_LATE_NIGHT_SEC = 300.0

    def __init__(self, main_window, data_manager, events):
        super().__init__(main_window)
        self.main_window = main_window
        self.data_manager = data_manager
        self.events = events

        self.packages: dict[str, PetPackageInfo] = discover_pet_packages()
        self.collapse_button: CollapsePetButton | None = None
        self.companion_window: PetCompanionWindow | None = None
        self._status_dialog: PetStatusDialog | None = None
        self._tray_companion_action: QAction | None = None
        self._fallback_bubble: PetBubble | None = None
        self._pomodoro_dialog: PomodoroCompleteDialog | None = None

        # 成长数据与冷却时间戳
        raw_stats = self.data_manager.get_setting("pet_stats", None)
        self._stats: PetStats = PetStats.from_dict(raw_stats)
        self._last_pat_affection_ts: float = -100.0
        self._recent_feed_times: list[float] = []
        self._last_interaction_ts: float = time.monotonic()
        self._has_greeted_session: bool = False
        self._last_time_greeting_ts: float = -600.0
        self._is_auto_sleeping: bool = False
        self._pending_task_happy_count: int = 0

        # 25 分钟专注番茄钟
        self._pomodoro_remaining_sec: int = 0
        self._pomodoro_timer = QTimer(self)
        self._pomodoro_timer.setInterval(1000)
        self._pomodoro_timer.timeout.connect(self._on_pomodoro_tick)

        # 闲置自动打瞌睡巡检定时器（轻量 15 秒轮询）
        self._idle_check_timer = QTimer(self)
        self._idle_check_timer.setInterval(15000)
        self._idle_check_timer.timeout.connect(self._on_idle_check_tick)
        self._idle_check_timer.start()

        # 初次解锁初见与深夜守候成就（初始化不强弹气泡，待角色现身后再温柔问候）
        initial_unlocked = evaluate_new_achievements(self._stats, include_first_meet=True, check_night_owl=True)
        if raw_stats is None or initial_unlocked:
            self._save_stats()

        self._bind_events()

        # 初始化时若主窗口未处于展开显示状态且已开启常驻桌宠，才显示常驻陪伴窗
        self.on_memo_visibility_changed()

    def _bind_events(self) -> None:
        if not self.events:
            return
        self.events.task_created.connect(self._on_task_created)
        self.events.task_completed.connect(self._on_task_completed)
        self.events.task_overdue.connect(self._on_task_overdue)
        self.events.memo_collapsed_changed.connect(self._on_memo_collapsed_changed)

    # ==================== 角色包与基础配置接口 ====================
    def reload_packages(self) -> dict[str, PetPackageInfo]:
        self.packages = discover_pet_packages()
        return self.packages

    def get_available_packages(self) -> dict[str, PetPackageInfo]:
        return self.packages

    def get_avatar_mode(self) -> str:
        """默认优先使用 lu-siyu-live；若已保存有效配置（如 jiabei）则尊重该设置，旧版失效 ID 自动回退至当前版本。"""
        default_mode = "lu-siyu-live" if "lu-siyu-live" in self.packages else "jiabei"
        saved = self.data_manager.get_setting("collapse_avatar", None)
        if isinstance(saved, str) and saved in self.packages:
            return saved
        return default_mode

    def get_active_package(self) -> PetPackageInfo:
        mode = self.get_avatar_mode()
        return self.packages.get(mode) or self.packages["jiabei"]

    def get_companion_package(self) -> PetPackageInfo:
        """常驻陪伴窗优先使用当前选中的形象；若当前选的是纯文字徽章，则自动选用动态桌宠包。"""
        pkg = self.get_active_package()
        if pkg.kind != "badge":
            return pkg
        if "lu-siyu-live" in self.packages:
            return self.packages["lu-siyu-live"]
        return pkg

    def set_avatar_mode(self, mode: str) -> None:
        if mode not in self.packages:
            mode = "jiabei"
        self.data_manager.set_setting("collapse_avatar", mode)
        if getattr(self.main_window, "is_collapsed", False) and self.collapse_button is not None:
            self.refresh_collapsed_window_geometry()
        if self.companion_window is not None:
            self.companion_window.refresh_avatar()
        if self._status_dialog is not None and self._status_dialog.isVisible():
            self._status_dialog.portrait_widget.reload_avatar()
            self._status_dialog.refresh_view()

    def get_pet_scale_percent(self) -> int:
        value = self.data_manager.get_setting("pet_scale_percent", 100)
        try:
            return max(60, min(180, int(value)))
        except (TypeError, ValueError):
            return 100

    def set_pet_scale_percent(self, percent: int) -> None:
        clamped = max(60, min(180, int(percent)))
        self.data_manager.set_setting("pet_scale_percent", clamped)
        if getattr(self.main_window, "is_collapsed", False) and self.collapse_button is not None:
            self.refresh_collapsed_window_geometry()
        if self.companion_window is not None:
            self.companion_window.refresh_avatar()

    # ==================== 互动开关配置 ====================
    def is_bubble_enabled(self) -> bool:
        return bool(self.data_manager.get_setting("pet_bubble_enabled", True))

    def set_bubble_enabled(self, enabled: bool) -> None:
        enabled = bool(enabled)
        self.data_manager.set_setting("pet_bubble_enabled", enabled)
        if not enabled:
            if self.companion_window is not None and self.companion_window.bubble.current_kind == "normal":
                self.companion_window.bubble.close_immediately()
            if self.collapse_button is not None and self.collapse_button.bubble.current_kind == "normal":
                self.collapse_button.bubble.close_immediately()

    def is_edge_peek_enabled(self) -> bool:
        return bool(self.data_manager.get_setting("pet_edge_peek_enabled", True))

    def set_edge_peek_enabled(self, enabled: bool) -> None:
        enabled = bool(enabled)
        self.data_manager.set_setting("pet_edge_peek_enabled", enabled)
        if self.companion_window is not None:
            self.companion_window.apply_edge_snap(persist=False)
        if getattr(self.main_window, "is_collapsed", False) and self.collapse_button is not None:
            self.collapse_button.apply_edge_snap()

    def get_resting_state(self, edge_side: str | None = None) -> str:
        if self.is_edge_peek_enabled():
            if edge_side == "left":
                return "peek"
            if edge_side == "right":
                return "peek_right"
        if self.is_pomodoro_active():
            return "working"
        return "idle"

    def _sync_all_resting_poses(self) -> None:
        if self.companion_window is not None:
            self.companion_window.sync_resting_pose()
        if self.collapse_button is not None and getattr(self.main_window, "is_collapsed", False):
            self.collapse_button.sync_resting_pose()

    # ==================== 独立常驻陪伴窗控制 ====================
    def _is_memo_expanded_and_visible(self) -> bool:
        """判断备忘录主面板当前是否正处于展开且可见状态（此时虚拟形象应当隐藏）。"""
        mw = self.main_window
        if mw is None:
            return False
        is_vis = bool(mw.isVisible()) if hasattr(mw, "isVisible") else False
        is_col = bool(getattr(mw, "is_collapsed", False))
        return is_vis and not is_col

    def is_companion_enabled(self) -> bool:
        return bool(self.data_manager.get_setting("pet_companion_enabled", False))

    def set_companion_enabled(self, enabled: bool) -> None:
        enabled = bool(enabled)
        self.data_manager.set_setting("pet_companion_enabled", enabled)
        if self._tray_companion_action is not None:
            self._tray_companion_action.blockSignals(True)
            self._tray_companion_action.setChecked(enabled)
            self._tray_companion_action.blockSignals(False)
        self.on_memo_visibility_changed()

    def on_memo_visibility_changed(self) -> None:
        """
        根据备忘录主窗口状态同步虚拟形象显隐：
        - 当备忘录处于「展开且显示」状态时，隐藏虚拟形象（不与展开的备忘录同时出现）。
        - 当备忘录处于「折叠」状态时，由主窗口自身的 collapse_button 展示虚拟形象，隐藏 companion_window。
        - 当备忘录「最小化隐藏到托盘」且开启了常驻桌宠时，显示 companion_window。
        """
        is_collapsed = bool(getattr(self.main_window, "is_collapsed", False))
        is_expanded_visible = self._is_memo_expanded_and_visible()
        should_show_companion = self.is_companion_enabled() and not is_collapsed and not is_expanded_visible
        self._ensure_companion_visible(should_show_companion)
        if should_show_companion:
            if self._pending_task_happy_count > 0:
                QTimer.singleShot(120, self.consume_pending_celebration)
            elif not self._has_greeted_session:
                QTimer.singleShot(280, self._deliver_initial_greeting_if_visible)

    def _ensure_companion_visible(self, visible: bool) -> None:
        if visible:
            if self.companion_window is None:
                self.companion_window = PetCompanionWindow(self)
                self.companion_window.summon_memo_requested.connect(self._summon_memo_window)
                self.companion_window.hide_companion_requested.connect(lambda: self.set_companion_enabled(False))
            else:
                self.companion_window.refresh_avatar()
            self.companion_window.show()
            self.companion_window.raise_()
        else:
            if self.companion_window is not None:
                self.companion_window.stop_animations()
                self.companion_window.hide()

    def _summon_memo_window(self) -> None:
        if self.events is not None and hasattr(self.main_window, "summon_window"):
            self.events.memo_summon_requested.emit()
            return
        if hasattr(self.main_window, "isVisible") and not self.main_window.isVisible():
            if hasattr(self.main_window, "showNormal"):
                self.main_window.showNormal()
            else:
                self.main_window.show()
        if getattr(self.main_window, "is_collapsed", False) and hasattr(self.main_window, "toggle_collapse"):
            self.main_window.toggle_collapse()
        if hasattr(self.main_window, "activateWindow"):
            self.main_window.activateWindow()
        if hasattr(self.main_window, "raise_"):
            self.main_window.raise_()
        if self.events is not None:
            self.events.memo_summon_requested.emit()

    def _request_quick_new_task(self) -> None:
        if self.events is not None and hasattr(self.main_window, "summon_and_quick_new"):
            self.events.quick_new_task_requested.emit()
            return
        self._summon_memo_window()
        if self.events is not None:
            self.events.quick_new_task_requested.emit()

    # ==================== 折叠化身宿主桥接 ====================
    def ensure_collapse_button(self) -> CollapsePetButton:
        if self.collapse_button is None:
            self.collapse_button = CollapsePetButton(self, self.main_window)
            if hasattr(self.main_window, "toggle_collapse"):
                self.collapse_button.clicked.connect(self.main_window.toggle_collapse)
        return self.collapse_button

    def refresh_collapsed_window_geometry(self) -> None:
        if self.collapse_button is None:
            return
        old_center = self.main_window.geometry().center()
        size = self.collapse_button.apply_avatar_mode()
        self.main_window.resize(size)
        screen = get_available_screen_rect(self.main_window)
        margin = 5
        left_edge = screen.left()
        right_edge = screen.left() + screen.width()
        top_edge = screen.top()
        bottom_edge = screen.top() + screen.height()
        x = max(left_edge + margin, min(old_center.x() - size.width() // 2, right_edge - size.width() - margin))
        y = max(top_edge + margin, min(old_center.y() - size.height() // 2, bottom_edge - size.height() - margin))
        self.main_window.move(x, y)
        if self.is_edge_peek_enabled():
            self.collapse_button.apply_edge_snap(screen_rect=screen)
        if hasattr(self.main_window, "apply_rounded_mask"):
            self.main_window.apply_rounded_mask()

    # ==================== 好感度、成长手账与互动动作 ====================
    def get_stats(self) -> PetStats:
        return self._stats

    def get_level_info(self) -> LevelInfo:
        return compute_level_info(self._stats.affection)

    def _save_stats(self) -> None:
        self.data_manager.set_setting("pet_stats", self._stats.to_dict())
        self.stats_updated.emit()

    def _get_visible_host(self, preferred=None):
        if preferred is not None and hasattr(preferred, "trigger_state") and preferred.isVisible():
            return preferred
        if getattr(self.main_window, "is_collapsed", False) and self.collapse_button is not None and self.collapse_button.isVisible():
            return self.collapse_button
        if self.companion_window is not None and self.companion_window.isVisible():
            return self.companion_window
        if preferred is not None and hasattr(preferred, "trigger_state"):
            return preferred
        return None

    def _show_important_bubble(self, text: str, *, kind: str = "achievement", host=None) -> None:
        target = self._get_visible_host(host)
        if target is not None and target.isVisible():
            target.show_bubble(text, kind=kind, force=True, duration_ms=4500)
            return

        if self._fallback_bubble is None:
            self._fallback_bubble = PetBubble(enabled_checker=self.is_bubble_enabled)
        if hasattr(self.main_window, "frameGeometry") and self.main_window.isVisible():
            anchor = self.main_window.frameGeometry()
        else:
            screen = get_available_screen_rect()
            anchor = QRect(screen.left() + screen.width() - 160, screen.top() + screen.height() - 160, 108, 112)
        self._fallback_bubble.show_message(text, anchor, duration_ms=4500, kind=kind, force=True)

    def _check_and_announce_achievements(
        self,
        *,
        host=None,
        now_dt: datetime | None = None,
        announce: bool = True,
    ) -> list[AchievementDef]:
        newly = evaluate_new_achievements(
            self._stats,
            now_dt=now_dt,
            include_first_meet=True,
            check_night_owl=True,
        )
        if newly:
            self._save_stats()
            for ach in newly:
                self.achievement_unlocked.emit(ach)
            if announce:
                titles = "、".join(f"「{a.title}」" for a in newly)
                desc = newly[-1].desc
                msg = f"成就解锁：{titles}\n{desc}"
                self._show_important_bubble(msg, kind="achievement", host=host)
        return newly

    def handle_headpat(
        self,
        *,
        from_menu: bool = False,
        host=None,
        now: float | None = None,
    ) -> int:
        """触发摸头互动：切换害羞姿态 + 爱心粒子 + 好感度 +2（手势抚摸带 8 秒加分冷却防刷）。返回本次增加好感度。"""
        ts = time.monotonic() if now is None else float(now)
        self.notify_user_activity(wake_quote=False)

        self._stats.headpats += 1
        gained = 0
        if from_menu or (ts - self._last_pat_affection_ts) >= self.PAT_AFFECTION_COOLDOWN_SEC:
            gained = 2
            self._stats.affection += gained
            self._last_pat_affection_ts = ts

        self._save_stats()
        target = self._get_visible_host(host)

        # 先展示摸头害羞动画与台词，若有新成就则紧接着高亮提示
        unlocked = self._check_and_announce_achievements(host=target, announce=False)
        if target is not None:
            quote = None
            if target.renderer is not None and hasattr(target.renderer, "get_random_quote"):
                quote = target.renderer.get_random_quote("petting")
            if not quote:
                quote = "唔……头发要被揉乱啦，不过好温暖呀～"
            if gained > 0 and "好感度" not in quote:
                quote = f"{quote}（好感度 +{gained}）"
            target.trigger_state(
                "petting",
                loop=False,
                return_to_idle=True,
                loops=2,
                custom_quote=quote,
                suppress_quote=bool(unlocked),
            )
        if unlocked:
            titles = "、".join(f"「{a.title}」" for a in unlocked)
            self._show_important_bubble(f"成就解锁：{titles}\n{unlocked[-1].desc}", kind="achievement", host=target)
        return gained

    def handle_feed(self, *, host=None, now: float | None = None) -> int:
        """触发投喂蛋糕：切换 eating 姿态 + 音符粒子 + 好感度 +3，连续投喂带饱腹趣味反馈。"""
        ts = time.monotonic() if now is None else float(now)
        self.notify_user_activity(wake_quote=False)

        self._recent_feed_times = [t for t in self._recent_feed_times if (ts - t) <= 45.0]
        self._recent_feed_times.append(ts)
        is_stuffed = len(self._recent_feed_times) >= 3

        gained = 3
        self._stats.feeds += 1
        self._stats.affection += gained
        self._save_stats()

        target = self._get_visible_host(host)
        unlocked = self._check_and_announce_achievements(host=target, announce=False)

        if target is not None:
            if is_stuffed:
                quote = f"唔姆～脸颊已经塞得圆滚滚啦，不过你喂的小蛋糕永远吃不腻！（好感度 +{gained}）"
            else:
                raw_q = None
                if target.renderer is not None and hasattr(target.renderer, "get_random_quote"):
                    raw_q = target.renderer.get_random_quote("eating")
                base = raw_q or "哇！是我最喜欢的小蛋糕，谢谢投喂～"
                quote = f"{base}（好感度 +{gained}）"

            target.trigger_state(
                "eating",
                loop=False,
                return_to_idle=True,
                loops=2,
                custom_quote=quote,
                suppress_quote=bool(unlocked),
            )

        if unlocked:
            titles = "、".join(f"「{a.title}」" for a in unlocked)
            self._show_important_bubble(f"成就解锁：{titles}\n{unlocked[-1].desc}", kind="achievement", host=target)
        return gained

    def handle_click_interaction(self, *, host=None, now_dt: datetime | None = None) -> None:
        """左键单击轻互动：若正打瞌睡则温柔醒来，否则结合时间段问候或触发随机互动动作。"""
        target = self._get_visible_host(host)
        was_sleeping = self._is_auto_sleeping
        wake_line = self.notify_user_activity(wake_quote=True)

        if was_sleeping and target is not None:
            resting = self.get_resting_state(target.edge_controller.peek_side)
            target.trigger_state(resting, loop=True, return_to_idle=False, custom_quote=wake_line)
            return

        self._check_and_announce_achievements(host=target, now_dt=now_dt, announce=True)
        if target is None or target.renderer is None:
            return

        now_ts = time.monotonic()
        if (now_ts - self._last_time_greeting_ts) >= 240.0:
            self._last_time_greeting_ts = now_ts
            self._has_greeted_session = True
            _period, greeting = get_time_greeting(now_dt)
            target.renderer.trigger_random_interaction()
            target.show_bubble(greeting)
            return

        quote = target.renderer.trigger_random_interaction()
        if quote:
            target.show_bubble(quote)

    # ==================== 25 分钟番茄专注 ====================
    def is_pomodoro_active(self) -> bool:
        return self._pomodoro_remaining_sec > 0 and self._pomodoro_timer.isActive()

    def get_pomodoro_remaining_seconds(self) -> int:
        return max(0, int(self._pomodoro_remaining_sec))

    def start_pomodoro(self, duration_seconds: int = 25 * 60) -> None:
        self.notify_user_activity(wake_quote=False)
        self._pomodoro_remaining_sec = max(1, int(duration_seconds))
        self._pomodoro_timer.start()
        self._sync_all_resting_poses()

        mins = max(1, round(self._pomodoro_remaining_sec / 60))
        target = self._get_visible_host()
        if target is not None:
            target.trigger_state(
                "working",
                loop=True,
                return_to_idle=False,
                custom_quote=f"{mins} 分钟番茄专注开启！思妤陪你一起全神贯注～",
            )

    def cancel_pomodoro(self) -> None:
        self._pomodoro_timer.stop()
        self._pomodoro_remaining_sec = 0
        target = self._get_visible_host()
        if target is not None and target.renderer is not None:
            resting = self.get_resting_state(target.edge_controller.peek_side)
            target.renderer.set_default_state(resting)
            target.renderer.finish_working(then_happy=False)
            if target.isVisible():
                target.show_bubble("本次番茄专注已结束，先收好电脑休息一下吧～")
        else:
            self._sync_all_resting_poses()

    def _on_pomodoro_tick(self) -> None:
        if not self.is_pomodoro_active():
            return
        if self._pomodoro_remaining_sec <= 1:
            self._complete_pomodoro()
            return
        self._pomodoro_remaining_sec -= 1

    def _complete_pomodoro(self) -> None:
        if not self.is_pomodoro_active():
            return
        self._pomodoro_timer.stop()
        self._pomodoro_remaining_sec = 0
        self.notify_user_activity(wake_quote=False)

        self._stats.focus_sessions += 1
        self._stats.affection += 10
        self._save_stats()

        target = self._get_visible_host()
        finish_msg = "25 分钟番茄专注圆满完成！好感度 +10，快起身喝口水、远眺放松一下吧～"
        if target is not None and target.renderer is not None:
            resting = self.get_resting_state(target.edge_controller.peek_side)
            target.renderer.set_default_state(resting)
            # 先完整演完收电脑动画（working_exit），再衔接开心跃动（happy），不打断收电脑动作
            target.renderer.finish_working(then_happy=True)
            if target.isVisible():
                target.show_bubble(finish_msg, kind="pomodoro", force=True)
        else:
            self._sync_all_resting_poses()
            self._show_important_bubble(finish_msg, kind="pomodoro")

        # 检查专注与等级成就（若同时解锁成就，稍后或合并提示）
        unlocked = evaluate_new_achievements(self._stats, include_first_meet=True, check_night_owl=True)
        if unlocked:
            self._save_stats()
            for ach in unlocked:
                self.achievement_unlocked.emit(ach)
            titles = "、".join(f"「{a.title}」" for a in unlocked)
            self._show_important_bubble(
                f"{finish_msg}\n同时解锁成就：{titles}",
                kind="achievement",
                host=target,
            )

        if self._pomodoro_dialog is None:
            self._pomodoro_dialog = PomodoroCompleteDialog()
        self._pomodoro_dialog.show_reminder()

    # ==================== 时间感知问候与闲置打瞌睡 ====================
    @property
    def is_auto_sleeping(self) -> bool:
        return self._is_auto_sleeping

    def _deliver_initial_greeting_if_visible(self, now_dt: datetime | None = None) -> bool:
        if self._has_greeted_session:
            return False
        target = self._get_visible_host()
        if target is None or not target.isVisible():
            return False
        self._has_greeted_session = True
        self._last_time_greeting_ts = time.monotonic()
        self._check_and_announce_achievements(host=target, now_dt=now_dt, announce=False)
        _period, greeting = get_time_greeting(now_dt)
        return target.show_bubble(greeting)

    def notify_user_activity(self, *, wake_quote: bool = False) -> str | None:
        self._last_interaction_ts = time.monotonic()
        if not self._is_auto_sleeping:
            return None

        self._is_auto_sleeping = False
        self._sync_all_resting_poses()
        if wake_quote:
            return "唔……揉揉眼睛，思妤醒啦！有什么新的待办要记下来吗？"
        return None

    def _on_idle_check_tick(self) -> None:
        self.check_idle_sleep()

    def on_renderer_playback_finished(self, state: str) -> None:
        """一次性动作播完后的状态同步（如打瞌睡播完 1 遍自动醒来并重新计闲置时长）。"""
        if state == "sleeping" and self._is_auto_sleeping:
            self._is_auto_sleeping = False
            self._last_interaction_ts = time.monotonic()

    def check_idle_sleep(
        self,
        *,
        now_dt: datetime | None = None,
        idle_seconds: float | None = None,
    ) -> bool:
        """检查闲置时长并在满足条件时自动播放一次 sleeping 打瞌睡动画（白天 10 分钟 / 深夜 5 分钟）。"""
        if self._is_auto_sleeping or self.is_pomodoro_active():
            return False

        elapsed = (
            (time.monotonic() - self._last_interaction_ts)
            if idle_seconds is None
            else float(idle_seconds)
        )
        threshold = (
            self.IDLE_SLEEP_LATE_NIGHT_SEC
            if is_late_night_sleep_window(now_dt)
            else self.IDLE_SLEEP_NORMAL_SEC
        )
        if elapsed < threshold:
            return False

        target = self._get_visible_host()
        if target is None:
            return False
        renderer = target.renderer
        if renderer is not None and (
            renderer.state in ("peek", "peek_right")
            or renderer.default_state in ("peek", "peek_right")
        ):
            return False

        self._is_auto_sleeping = True
        self._last_interaction_ts = time.monotonic()
        target.trigger_state(
            "sleeping",
            loop=False,
            return_to_idle=True,
            loops=1,
        )
        return True

    # ==================== 右键互动菜单、手账弹窗、设置面板与托盘 ====================
    def open_status_dialog(self, parent: QWidget | None = None) -> PetStatusDialog:
        if self._status_dialog is not None:
            try:
                self._status_dialog.close()
                self._status_dialog.deleteLater()
            except RuntimeError:
                pass
            self._status_dialog = None

        dlg = PetStatusDialog(self, parent=parent)
        self._status_dialog = dlg
        dlg.show()
        dlg.raise_()
        dlg.activateWindow()
        return dlg

    def build_context_menu(self, parent_widget: QWidget, *, is_companion: bool = True) -> QMenu:
        menu = QMenu(parent_widget)
        menu.setStyleSheet(CONTEXT_MENU_QSS)

        pat_action = menu.addAction(svg_icon("heart", "#8B5A2B", 14), "摸摸头")
        pat_action.triggered.connect(lambda: self.handle_headpat(from_menu=True, host=parent_widget))

        feed_action = menu.addAction(svg_icon("coffee", "#8B5A2B", 14), "投喂蛋糕")
        feed_action.triggered.connect(lambda: self.handle_feed(host=parent_widget))

        if self.is_pomodoro_active():
            rem_min = max(1, math.ceil(self._pomodoro_remaining_sec / 60.0))
            pomo_action = menu.addAction(svg_icon("clock", "#C28A45", 14), f"取消番茄专注（剩余 {rem_min} 分钟）")
            pomo_action.triggered.connect(self.cancel_pomodoro)
        else:
            pomo_action = menu.addAction(svg_icon("clock", "#7A5A42", 14), "开启 25 分钟番茄专注")
            pomo_action.triggered.connect(lambda: self.start_pomodoro(25 * 60))

        lv_info = self.get_level_info()
        book_action = menu.addAction(svg_icon("book", "#8B5A2B", 14), f"思妤陪伴手账 (Lv.{lv_info.level})")
        book_action.triggered.connect(lambda: self.open_status_dialog())

        menu.addSeparator()

        summon_action = menu.addAction(svg_icon("memo", "#7A5A42", 14), "唤醒备忘录")
        summon_action.triggered.connect(self._summon_memo_window)

        quick_new_action = menu.addAction(svg_icon("plus", "#7A5A42", 14), "快速新建备忘录")
        quick_new_action.triggered.connect(self._request_quick_new_task)

        if is_companion:
            hide_action = menu.addAction(svg_icon("eye-off", "#7A5A42", 14), "隐藏常驻桌宠")
            hide_action.triggered.connect(lambda: self.set_companion_enabled(False))

        return menu

    def create_settings_panel(self, host_dialog) -> PetSettingsPanel:
        self.reload_packages()
        return PetSettingsPanel(self, host_dialog=host_dialog, parent=host_dialog)

    def populate_tray_menu(self, menu) -> None:
        action = QAction(svg_icon("pet", "#7A5A42", 14), "开启常驻桌宠", menu)
        action.setCheckable(True)
        action.setChecked(self.is_companion_enabled())
        action.toggled.connect(self.set_companion_enabled)
        menu.addAction(action)
        self._tray_companion_action = action

        handbook_action = QAction(svg_icon("book", "#8B5A2B", 14), "思妤陪伴手账", menu)
        handbook_action.triggered.connect(lambda: self.open_status_dialog())
        menu.addAction(handbook_action)

    def consume_pending_celebration(self, host=None) -> bool:
        """若用户在展开备忘录时勾选完成了任务，在折叠或最小化显现桌宠时补播一次开心跃动。"""
        if self._pending_task_happy_count <= 0:
            return False
        target = self._get_visible_host(host)
        if target is None or not target.isVisible():
            return False
        count = self._pending_task_happy_count
        self._pending_task_happy_count = 0
        custom = None
        if count > 1:
            custom = f"耶！刚刚一口气完成了 {count} 项待办，你超棒的！"
        target.trigger_state(
            "happy",
            loop=False,
            return_to_idle=True,
            loops=1,
            custom_quote=custom,
        )
        return True

    # ==================== 领域事件联动响应 ====================
    def _on_memo_collapsed_changed(self, is_collapsed: bool) -> None:
        if is_collapsed:
            # 折叠时主窗口自己已化身为桌宠，隐藏常驻窗避免双分身重叠
            if self.companion_window is not None and self.companion_window.isVisible():
                self.companion_window.stop_animations()
                self.companion_window.hide()
            if self._pending_task_happy_count > 0:
                QTimer.singleShot(300, self.consume_pending_celebration)
            elif not self._has_greeted_session:
                QTimer.singleShot(320, self._deliver_initial_greeting_if_visible)
        else:
            # 点开/展开备忘录时，虚拟形象隐藏
            if self.collapse_button is not None:
                self.collapse_button.stop_animations()
                self.collapse_button.hide()
            self.on_memo_visibility_changed()

    def _on_task_created(self, _task: dict) -> None:
        self.notify_user_activity(wake_quote=False)
        self._stats.affection += 1
        self._save_stats()
        self._check_and_announce_achievements(announce=True)

    def _on_task_completed(self, _task: dict) -> None:
        self.notify_user_activity(wake_quote=False)
        self._stats.tasks_cheered += 1
        self._stats.affection += 5
        self._save_stats()

        target = self._get_visible_host()
        unlocked = self._check_and_announce_achievements(host=target, announce=False)
        if target is not None and target.isVisible():
            if unlocked:
                target.trigger_state("happy", loop=False, return_to_idle=True, loops=1, suppress_quote=True)
            else:
                target.trigger_event_state("happy", loops=1)
        else:
            # 展开备忘录勾选完成任务时桌宠隐藏，待最小化或折叠显身时立即补播开心跃动
            self._pending_task_happy_count += 1

        if unlocked:
            titles = "、".join(f"「{a.title}」" for a in unlocked)
            self._show_important_bubble(f"成就解锁：{titles}\n{unlocked[-1].desc}", kind="achievement", host=target)

    def _on_task_overdue(self, overdue_tasks: list) -> None:
        if not overdue_tasks:
            return
        self.notify_user_activity(wake_quote=False)
        target = self._get_visible_host()
        if target is not None and target.isVisible():
            target.trigger_event_state("remind", loops=2)

    def shutdown(self) -> None:
        """优雅释放所有定时器与独立窗口资源。"""
        self._pomodoro_timer.stop()
        self._idle_check_timer.stop()

        if self.collapse_button is not None:
            self.collapse_button.dispose()
            self.collapse_button = None

        if self.companion_window is not None:
            self.companion_window.dispose()
            self.companion_window = None

        if self._status_dialog is not None:
            try:
                self._status_dialog.close()
                self._status_dialog.deleteLater()
            except RuntimeError:
                pass
            self._status_dialog = None

        if self._fallback_bubble is not None:
            self._fallback_bubble.dispose()
            self._fallback_bubble = None

        if self._pomodoro_dialog is not None:
            self._pomodoro_dialog.close()
            self._pomodoro_dialog.deleteLater()
            self._pomodoro_dialog = None
