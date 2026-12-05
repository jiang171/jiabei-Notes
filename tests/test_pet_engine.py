"""独立桌宠引擎与互动体验全链路单元测试套件。"""
from datetime import datetime
import gc
import os
import sys
import tempfile
import unittest

from PySide6.QtCore import QEasingCurve, QPoint, QRect, Qt
from PySide6.QtWidgets import QApplication, QDialog, QMainWindow, QMenu, QWidget

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_SRC_DIR = os.path.join(_REPO_ROOT, "src")
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from core.data_manager import DataManager
from core.events import AppEventBus
from pet.effects import HeadpatGestureDetector, PetParticleSystem
from pet.manager import PetManager
from pet.models import ACHIEVEMENTS, compute_level_info, discover_pet_packages, get_time_greeting
from pet.renderers import (
    JiabeiBadgeRenderer,
    LiveWebPRenderer,
    MoeManifestRenderer,
    SpritesheetPetRenderer,
    create_renderer_for_package,
)


def _ensure_qapp() -> QApplication:
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


class DummyHostMainWindow(QMainWindow):
    """隔离主窗口桩对象：完全模拟 MainWindow 对 PetManager 的折叠/展开宿主契约，不触碰真实 UI 模块。"""

    def __init__(self, events: AppEventBus):
        super().__init__()
        self.events = events
        self.is_collapsed = False
        self.central_widget = QWidget(self)
        self.setCentralWidget(self.central_widget)
        self.resize(380, 550)
        self.move(400, 220)
        self.mask_applied_count = 0

    def apply_rounded_mask(self) -> None:
        self.mask_applied_count += 1

    def toggle_collapse(self) -> None:
        self.is_collapsed = not self.is_collapsed
        self.events.memo_collapsed_changed.emit(self.is_collapsed)


class TestPetEngine(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = _ensure_qapp()

    def setUp(self):
        self._tmp_dir = tempfile.TemporaryDirectory()
        self.data_file = os.path.join(self._tmp_dir.name, "test_tasks.json")
        self.events = AppEventBus()
        self.data_manager = DataManager(events=self.events, data_file=self.data_file)
        self.host_window = DummyHostMainWindow(self.events)
        self.host_window.show()
        self.pet_manager = PetManager(self.host_window, self.data_manager, self.events)

    def tearDown(self):
        self.pet_manager.shutdown()
        self.pet_manager.deleteLater()
        self.host_window.close()
        self.host_window.deleteLater()
        self.events.deleteLater()
        self.app.processEvents()
        self._tmp_dir.cleanup()

    # ==================== 1. 包发现（仅保留当前版与加贝）、双渲染器与离屏渲染 ====================
    def test_01_package_discovery_and_three_renderers_offscreen_grab(self):
        packages = discover_pet_packages()
        self.assertEqual(set(packages.keys()), {"lu-siyu-live", "jiabei"})

        # 未保存旧配置时，默认优先选用 lu-siyu-live
        self.assertEqual(self.pet_manager.get_avatar_mode(), "lu-siyu-live")

        # 1) LiveWebPRenderer (透明动态 WebP + 双层固定小手探头 + 拖拽悬空)
        live_renderer = create_renderer_for_package(packages["lu-siyu-live"])
        self.assertIsInstance(live_renderer, LiveWebPRenderer)
        self.assertTrue(live_renderer.is_valid)
        self.assertTrue(live_renderer.supports_edge_peek())
        self.assertTrue(live_renderer.uses_internal_peek())
        live_renderer.start_default()
        self.assertEqual(live_renderer.state, "idle")
        live_renderer.on_drag_delta(10)
        self.assertEqual(live_renderer.state, "drag_up")
        self.assertEqual(live_renderer._movie.speed(), 200)
        live_renderer.on_drag_end()
        self.assertEqual(live_renderer.state, "drag_down")

        # 离屏渲染无异常（主窗口最小化到托盘时常驻窗显示）
        self.host_window.hide()
        self.pet_manager.set_companion_enabled(True)
        comp = self.pet_manager.companion_window
        self.assertIsNotNone(comp)
        comp.trigger_state("happy", loops=1)
        grabbed_live = comp.grab()
        self.assertFalse(grabbed_live.isNull())
        self.assertGreater(grabbed_live.width(), 80)

        # stop() 后零定时器开销
        live_renderer.stop()
        self.assertFalse(live_renderer._idle_random_timer.isActive())
        self.assertFalse(live_renderer._particle_timer.isActive())
        self.assertFalse(live_renderer.particles.has_particles())

        # 2) JiabeiBadgeRenderer (加贝文字徽章)
        badge_renderer = create_renderer_for_package(packages["jiabei"])
        self.assertIsInstance(badge_renderer, JiabeiBadgeRenderer)
        btn = self.pet_manager.ensure_collapse_button()
        self.pet_manager.set_avatar_mode("jiabei")
        btn.apply_avatar_mode()
        btn.show()
        grabbed_badge = btn.grab()
        self.assertFalse(grabbed_badge.isNull())

        # 3) 设置面板仅展示当前版本与加贝两个选项
        host_dlg = QDialog()
        panel = self.pet_manager.create_settings_panel(host_dlg)
        self.assertEqual(list(panel._avatar_buttons.keys()), ["lu-siyu-live", "jiabei"])
        host_dlg.close()
        host_dlg.deleteLater()

    # ==================== 2. 双宿主协同（点开备忘录时隐藏虚拟形象，折叠/最小化时显示） ====================
    def test_02_dual_host_coordination_no_duplicate_clones(self):
        self.pet_manager.set_companion_enabled(True)
        self.app.processEvents()
        # 备忘录处于展开且可见状态时，虚拟形象必须隐藏
        self.assertFalse(self.host_window.is_collapsed)
        self.assertTrue(self.host_window.isVisible())
        if self.pet_manager.companion_window is not None:
            self.assertFalse(self.pet_manager.companion_window.isVisible())

        # 备忘录最小化隐藏到托盘：常驻桌宠显示
        self.host_window.hide()
        self.pet_manager.on_memo_visibility_changed()
        self.app.processEvents()
        self.assertIsNotNone(self.pet_manager.companion_window)
        self.assertTrue(self.pet_manager.companion_window.isVisible())

        # 重新点开备忘录：常驻桌宠立即自动隐藏
        self.host_window.show()
        self.pet_manager.on_memo_visibility_changed()
        self.app.processEvents()
        self.assertFalse(self.pet_manager.companion_window.isVisible())

        # 备忘录进入折叠态：折叠按钮显示，常驻窗保持隐藏
        btn = self.pet_manager.ensure_collapse_button()
        btn.apply_avatar_mode()
        btn.show()
        self.host_window.toggle_collapse()
        self.app.processEvents()

        self.assertTrue(self.host_window.is_collapsed)
        self.assertFalse(self.pet_manager.companion_window.isVisible())

        # 备忘录从折叠态重新点开/展开：虚拟形象隐藏
        self.host_window.toggle_collapse()
        self.app.processEvents()

        self.assertFalse(self.host_window.is_collapsed)
        self.assertFalse(btn.isVisible())
        self.assertFalse(self.pet_manager.companion_window.isVisible())

    # ==================== 3. 屏幕边缘吸附探头校准与悬停平滑弹出 ====================
    def test_03_edge_peek_snap_calibration_and_hover_popout(self):
        self.host_window.hide()
        self.pet_manager.set_avatar_mode("lu-siyu-live")
        self.pet_manager.set_edge_peek_enabled(True)
        self.pet_manager.set_companion_enabled(True)
        comp = self.pet_manager.companion_window
        self.assertIsNotNone(comp)

        fake_screen = QRect(0, 0, 1920, 1040)
        win_w = comp.width()
        pad_l = round(win_w * comp.renderer.get_edge_padding_ratios()[0])
        pad_r = round(win_w * comp.renderer.get_edge_padding_ratios()[2])

        # 1) 拖到左边缘（可见角色距离左边缘 <= 28px）：自动吸附左边缘并切 peek
        comp.move(QPoint(-pad_l + 10, 320))
        side_left = comp.apply_edge_snap(screen_rect=fake_screen)
        self.assertEqual(side_left, "left")
        self.assertEqual(comp.renderer.state, "peek")
        self.assertEqual(comp.x(), 0)
        self.assertEqual(comp.edge_controller.popped_x, 0)

        # 悬停探出 & 移出缩回
        newly_popped = comp.edge_controller.set_hovered(True, animate=False)
        self.assertTrue(newly_popped)
        self.assertAlmostEqual(comp.renderer.peek_reveal, 1.0, places=3)

        comp.edge_controller.set_hovered(False, animate=False)
        self.assertAlmostEqual(comp.renderer.peek_reveal, 0.0, places=3)

        # 2) 拖到右边缘（可见角色距离右边缘 <= 28px）：自动吸附右边缘并切 peek_right
        comp.move(QPoint(1920 - win_w + pad_r - 12, 360))
        side_right = comp.apply_edge_snap(screen_rect=fake_screen)
        self.assertEqual(side_right, "right")
        self.assertEqual(comp.renderer.state, "peek_right")
        self.assertEqual(comp.x(), 1920 - win_w)
        self.assertEqual(comp.edge_controller.popped_x, 1920 - win_w)

        # 3) 拖回桌面中央：自动恢复全身 idle（开启番茄专注时恢复 working）
        comp.move(QPoint(760, 400))
        side_center = comp.apply_edge_snap(screen_rect=fake_screen)
        self.assertIsNone(side_center)
        self.assertEqual(comp.renderer.state, "idle")

        # 4) 折叠态 CollapsePetButton 同样支持边缘探头吸附
        btn = self.pet_manager.ensure_collapse_button()
        size = btn.apply_avatar_mode()
        self.host_window.resize(size)
        self.host_window.move(QPoint(-pad_l + 8, 300))
        self.assertEqual(btn.apply_edge_snap(screen_rect=fake_screen), "left")
        self.assertEqual(btn.renderer.state, "peek")

        # 5) 关闭「开启屏幕边缘自动探头」时，不再藏入屏幕边缘，保持全身常规姿态，且允许贴齐可见边缘
        self.pet_manager.set_edge_peek_enabled(False)
        self.assertIsNone(btn.apply_edge_snap(screen_rect=fake_screen))
        self.assertEqual(btn.renderer.state, "idle")
        self.assertGreaterEqual(self.host_window.x(), -pad_l)
        self.pet_manager.set_edge_peek_enabled(True)

    # ==================== 4. 摸头手势、投喂、等级晋升、成就去重、番茄钟与自动打瞌睡 ====================
    def test_04_headpat_feed_levels_achievements_pomodoro_and_sleep(self):
        self.host_window.hide()
        self.host_window.hide()
        self.pet_manager.set_companion_enabled(True)
        comp = self.pet_manager.companion_window

        # 1) 摸头手势检测器：下半身不触发，按住左键拖拽不触发，头部上半 45% 往返 >=3 次触发
        detector = HeadpatGestureDetector()
        for x in (20, 60, 20, 60, 20):
            self.assertFalse(detector.feed_move(x, 80, 100, 100, buttons_pressed=False, now=1.0))
        for x in (20, 60, 20, 60, 20):
            self.assertFalse(detector.feed_move(x, 20, 100, 100, buttons_pressed=True, now=2.0))

        triggered = False
        stroke_seq = [(20, 3.00), (55, 3.12), (20, 3.25), (55, 3.38), (20, 3.52)]
        for x, ts in stroke_seq:
            if detector.feed_move(x, 22, 100, 100, buttons_pressed=False, now=ts):
                triggered = True
                break
        self.assertTrue(triggered)

        # 2) 摸头好感度 +2 与 8 秒防刷冷却
        unlocked_events: list[str] = []
        self.pet_manager.achievement_unlocked.connect(lambda ach: unlocked_events.append(ach.id))

        gained_1 = self.pet_manager.handle_headpat(from_menu=False, host=comp, now=100.0)
        self.assertEqual(gained_1, 2)
        self.assertEqual(comp.renderer.state, "petting")
        self.assertIn("first_pat", self.pet_manager.get_stats().unlocked_achievements)

        # 冷却期内再次手势抚摸不重复加分
        gained_cooldown = self.pet_manager.handle_headpat(from_menu=False, host=comp, now=103.0)
        self.assertEqual(gained_cooldown, 0)
        # 超过 8 秒恢复加分
        gained_after = self.pet_manager.handle_headpat(from_menu=False, host=comp, now=109.0)
        self.assertEqual(gained_after, 2)

        # 累计摸头到 10 次解锁 pat_10，且成就不重复解锁
        for i in range(8):
            self.pet_manager.handle_headpat(from_menu=True, host=comp, now=200.0 + i * 10)
        stats = self.pet_manager.get_stats()
        self.assertGreaterEqual(stats.headpats, 10)
        self.assertIn("pat_10", stats.unlocked_achievements)
        self.assertEqual(len(stats.unlocked_achievements), len(set(stats.unlocked_achievements)))
        self.assertEqual(unlocked_events.count("pat_10"), 1)

        # 3) 投喂栗子蛋糕 (+3) 与等级体系验证
        for i in range(10):
            gained_feed = self.pet_manager.handle_feed(host=comp, now=300.0 + i * 2.0)
            self.assertEqual(gained_feed, 3)
        self.assertEqual(comp.renderer.state, "eating")
        self.assertIn("first_feed", stats.unlocked_achievements)
        self.assertIn("feed_10", stats.unlocked_achievements)
        self.assertGreaterEqual(stats.affection, 30)
        self.assertEqual(compute_level_info(0).title, "初识书友")
        self.assertEqual(compute_level_info(30).title, "桌角常客")
        self.assertEqual(compute_level_info(100).title, "默契搭档")
        self.assertEqual(compute_level_info(250).title, "灵感知己")
        self.assertEqual(compute_level_info(500).title, "专属守护")

        # 4) 关闭普通气泡开关时，普通台词静默，但番茄钟完成与成就通知照常弹出
        self.pet_manager.set_bubble_enabled(False)
        self.assertFalse(comp.show_bubble("普通闲聊气泡测试"))

        affection_before_pomo = self.pet_manager.get_stats().affection
        self.pet_manager.start_pomodoro(duration_seconds=2)
        self.assertTrue(self.pet_manager.is_pomodoro_active())
        self.assertEqual(comp.renderer.state, "working_enter")
        # 模拟开电脑播完自动进入敲键盘循环
        comp.renderer._on_playback_ended(comp.renderer._playback_gen, "working_enter")
        self.assertEqual(comp.renderer.state, "working_loop")

        menu = self.pet_manager.build_context_menu(comp, is_companion=True)
        action_texts = [a.text() for a in menu.actions() if not a.isSeparator()]
        self.assertTrue(any("取消番茄专注" in t for t in action_texts))

        # 推进倒计时完成：先播完收电脑 (working_exit)，再自动衔接 happy
        self.pet_manager._on_pomodoro_tick()
        self.assertTrue(self.pet_manager.is_pomodoro_active())
        self.pet_manager._on_pomodoro_tick()
        self.assertFalse(self.pet_manager.is_pomodoro_active())
        self.assertEqual(self.pet_manager.get_stats().focus_sessions, 1)
        self.assertEqual(self.pet_manager.get_stats().affection, affection_before_pomo + 10)
        self.assertIn("focus_1", self.pet_manager.get_stats().unlocked_achievements)
        self.assertEqual(comp.renderer.state, "working_exit")
        comp.renderer._on_playback_ended(comp.renderer._playback_gen, "working_exit")
        self.assertEqual(comp.renderer.state, "happy")
        self.assertTrue(comp.bubble.isVisible())

        # 5) 时间段问候与闲置自动打瞌睡（白天 10 分钟 / 深夜 5 分钟，仅播一次）
        self.pet_manager.set_bubble_enabled(True)
        self.assertEqual(get_time_greeting(datetime(2026, 5, 1, 8, 0))[0], "morning")
        self.assertEqual(get_time_greeting(datetime(2026, 5, 1, 12, 30))[0], "noon")
        self.assertEqual(get_time_greeting(datetime(2026, 5, 1, 15, 30))[0], "afternoon")
        self.assertEqual(get_time_greeting(datetime(2026, 5, 1, 20, 0))[0], "evening")
        self.assertEqual(get_time_greeting(datetime(2026, 5, 1, 1, 0))[0], "late_night")

        # 白天 500s 不睡，满 600s 入睡；深夜 240s 不睡，满 300s 入睡
        self.assertFalse(self.pet_manager.check_idle_sleep(now_dt=datetime(2026, 5, 1, 14, 0), idle_seconds=500))
        self.assertFalse(self.pet_manager.check_idle_sleep(now_dt=datetime(2026, 5, 1, 2, 0), idle_seconds=240))
        self.assertTrue(self.pet_manager.check_idle_sleep(now_dt=datetime(2026, 5, 1, 2, 0), idle_seconds=305))
        self.assertTrue(self.pet_manager.is_auto_sleeping)
        self.assertEqual(comp.renderer.state, "sleeping")
        self.assertFalse(comp.renderer._loop)

        # 播完一次自动醒来回 idle
        comp.renderer._on_playback_ended(comp.renderer._playback_gen, "sleeping")
        self.assertFalse(self.pet_manager.is_auto_sleeping)
        self.assertEqual(comp.renderer.state, "idle")

    # ==================== 5. AppEventBus 全信号联动及手账/设置面板挂载渲染 ====================
    def test_05_event_bus_signals_and_status_dialog_settings_panel_ui(self):
        self.host_window.hide()
        self.host_window.hide()
        self.pet_manager.set_companion_enabled(True)
        comp = self.pet_manager.companion_window
        base_aff = self.pet_manager.get_stats().affection

        # 1) task_created -> 好感度 +1，不触发专注敲电脑
        self.events.task_created.emit({"id": "t-1", "content": "准备比赛路演材料"})
        self.assertEqual(comp.renderer.state, "idle")
        self.assertEqual(self.pet_manager.get_stats().affection, base_aff + 1)

        # 2) task_completed -> happy + 好感度 +5 + 解锁 task_1
        self.events.task_completed.emit({"id": "t-1", "content": "准备比赛路演材料"})
        self.assertEqual(comp.renderer.state, "happy")
        self.assertEqual(self.pet_manager.get_stats().tasks_cheered, 1)
        self.assertEqual(self.pet_manager.get_stats().affection, base_aff + 6)
        self.assertIn("task_1", self.pet_manager.get_stats().unlocked_achievements)

        # 3) task_overdue -> remind
        self.events.task_overdue.emit([{"id": "t-2", "content": "逾期提醒测试"}])
        self.assertEqual(comp.renderer.state, "remind")

        # 4) 右键菜单「➕ 快速新建备忘录」信号发射
        quick_new_called = []
        self.events.quick_new_task_requested.connect(lambda: quick_new_called.append(True))
        menu = self.pet_manager.build_context_menu(comp, is_companion=True)
        quick_action = next(a for a in menu.actions() if "快速新建备忘录" in a.text())
        quick_action.trigger()
        self.assertEqual(len(quick_new_called), 1)

        # 5) 挂载 PetSettingsPanel 与打开 PetStatusDialog 并离屏渲染验证
        host_dlg = QDialog()
        panel = self.pet_manager.create_settings_panel(host_dlg)
        panel.show()
        self.assertIn("打开思妤陪伴手账", panel.handbook_btn.text())
        self.assertFalse(panel.grab().isNull())

        status_dlg = self.pet_manager.open_status_dialog(parent=host_dlg)
        self.app.processEvents()
        self.assertTrue(status_dlg.isVisible())
        self.assertEqual(status_dlg.ach_grid.count(), len(ACHIEVEMENTS))
        self.assertFalse(status_dlg.grab().isNull())

        tray_menu = QMenu()
        self.pet_manager.populate_tray_menu(tray_menu)
        self.assertGreaterEqual(len(tray_menu.actions()), 2)

        status_dlg.close()
        status_dlg.deleteLater()
        host_dlg.close()
        host_dlg.deleteLater()
        tray_menu.deleteLater()
        menu.deleteLater()

    # ==================== 6. 旧版失效配置自动回退、菜单完整性与循环引用 GC 安全回归 ====================
    def test_06_legacy_avatar_compatibility_and_gc_safety(self):
        # 已移除的旧版形象配置自动回退至当前版本 lu-siyu-live；jiabei 严格保留
        for removed_id in ("codex_pet", "lu-siyu-moe"):
            self.data_manager.set_setting("collapse_avatar", removed_id)
            self.assertEqual(self.pet_manager.get_avatar_mode(), "lu-siyu-live")
        self.data_manager.set_setting("collapse_avatar", "jiabei")
        self.assertEqual(self.pet_manager.get_avatar_mode(), "jiabei")

        # 折叠态右键菜单不含「隐藏常驻桌宠」，常驻窗右键菜单包含「隐藏常驻桌宠」
        btn = self.pet_manager.ensure_collapse_button()
        collapse_menu = self.pet_manager.build_context_menu(btn, is_companion=False)
        collapse_texts = [a.text() for a in collapse_menu.actions() if not a.isSeparator()]
        self.assertTrue(any("摸摸头" in t for t in collapse_texts))
        self.assertTrue(any(t == "投喂蛋糕" for t in collapse_texts))
        self.assertFalse(any("专注陪伴模式" in t for t in collapse_texts))
        self.assertTrue(any("思妤陪伴手账" in t for t in collapse_texts))
        self.assertFalse(any("隐藏常驻桌宠" in t for t in collapse_texts))

        self.host_window.hide()
        self.pet_manager.set_companion_enabled(True)
        comp = self.pet_manager.companion_window
        comp_menu = self.pet_manager.build_context_menu(comp, is_companion=True)
        comp_texts = [a.text() for a in comp_menu.actions() if not a.isSeparator()]
        self.assertTrue(any("隐藏常驻桌宠" in t for t in comp_texts))

        # 反复开闭手账与设置面板后强制触发 GC，验证零悬空指针崩溃
        for _ in range(3):
            dlg = self.pet_manager.open_status_dialog()
            self.app.processEvents()
            dlg.close()
            host = QDialog()
            panel = self.pet_manager.create_settings_panel(host)
            self.assertFalse(panel.preview_popup.grab().isNull())
            host.close()
            host.deleteLater()
            self.app.processEvents()
            gc.collect()

        collapse_menu.deleteLater()
        comp_menu.deleteLater()
        self.pet_manager.shutdown()
        self.pet_manager.shutdown()  # 验证 shutdown 幂等安全

    def test_07_peeking_blocks_sleep_for_both_hosts_and_wakes_on_snap(self):
        self.pet_manager.set_avatar_mode("lu-siyu-live")
        self.host_window.hide()
        self.pet_manager.set_companion_enabled(True)
        companion = self.pet_manager.companion_window
        screen = QRect(0, 0, 1920, 1040)
        daytime = datetime(2026, 5, 1, 14, 0)
        nighttime = datetime(2026, 5, 1, 2, 0)

        collapse = self.pet_manager.ensure_collapse_button()
        self.host_window.resize(collapse.apply_avatar_mode())
        for host, window in ((companion, companion), (collapse, self.host_window)):
            if host is collapse:
                self.host_window.toggle_collapse()
                self.host_window.show()
                collapse.show()
            for side, state in (("left", "peek"), ("right", "peek_right")):
                with self.subTest(host=type(host).__name__, side=side):
                    window.move(760, 320)
                    host.apply_edge_snap(screen_rect=screen)
                    self.assertTrue(self.pet_manager.check_idle_sleep(now_dt=daytime, idle_seconds=600))
                    self.assertEqual(host.renderer.state, "sleeping")

                    pad_l = round(window.width() * host.renderer.get_edge_padding_ratios()[0])
                    pad_r = round(window.width() * host.renderer.get_edge_padding_ratios()[2])
                    x = -pad_l + 8 if side == "left" else screen.width() - window.width() + pad_r - 8
                    window.move(x, 320)
                    self.assertEqual(host.apply_edge_snap(screen_rect=screen), side)
                    self.assertFalse(self.pet_manager.is_auto_sleeping)
                    self.assertEqual(host.renderer.state, state)
                    self.assertFalse(any(p.kind == "zzz" for p in host.renderer.particles.particles))

                    for now_dt in (daytime, nighttime):
                        self.assertFalse(self.pet_manager.check_idle_sleep(now_dt=now_dt, idle_seconds=3600))
                    self.pet_manager.handle_headpat(host=host)
                    self.assertEqual(host.renderer.state, "petting")
                    self.assertFalse(self.pet_manager.check_idle_sleep(now_dt=nighttime, idle_seconds=3600))
                    self.assertFalse(self.pet_manager.is_auto_sleeping)

    def test_08_sleep_particles_have_quiet_gaps_and_do_not_stack(self):
        particles = PetParticleSystem()
        particles.set_state_mode("sleeping")
        first = particles.particles[0]
        for _ in range(26):
            particles.step(0.1)
        self.assertFalse(particles.has_particles())
        for _ in range(5):
            particles.step(0.1)
        self.assertEqual(len(particles.particles), 1)
        self.assertIsNot(particles.particles[0], first)

        particles.burst("zzz", count=5)
        self.assertEqual(len(particles.particles), 1)
        for _ in range(90):
            particles.step(0.1)
            self.assertLessEqual(len(particles.particles), 1)

    def test_09_pomodoro_popup_appears_with_memo_and_pet_hidden_and_muted(self):
        self.host_window.hide()
        self.pet_manager.set_companion_enabled(False)
        self.pet_manager.set_bubble_enabled(False)
        before = self.pet_manager.get_stats().focus_sessions

        self.pet_manager.start_pomodoro(duration_seconds=2)
        self.pet_manager._on_pomodoro_tick()
        self.assertIsNone(self.pet_manager._pomodoro_dialog)
        self.pet_manager._on_pomodoro_tick()
        self.app.processEvents()

        popup = self.pet_manager._pomodoro_dialog
        self.assertIsNotNone(popup)
        self.assertTrue(popup.isVisible())
        self.assertIsNone(popup.parentWidget())
        self.assertTrue(popup.windowFlags() & Qt.WindowStaysOnTopHint)
        self.assertEqual(popup.windowModality(), Qt.NonModal)
        self.assertIn("25 分钟", popup.message_label.text())
        self.assertFalse(self.host_window.isVisible())
        self.assertEqual(self.pet_manager.get_stats().focus_sessions, before + 1)

        # 迟到的定时器回调不会重复弹窗或重复发放奖励。
        self.pet_manager._on_pomodoro_tick()
        self.pet_manager._complete_pomodoro()
        self.assertIs(self.pet_manager._pomodoro_dialog, popup)
        self.assertEqual(self.pet_manager.get_stats().focus_sessions, before + 1)
        popup.confirm_button.click()
        self.assertFalse(popup.isVisible())

        # 再次完成时复用同一个窗口，退出时正常释放。
        self.pet_manager.start_pomodoro(duration_seconds=1)
        self.pet_manager._on_pomodoro_tick()
        self.assertIs(self.pet_manager._pomodoro_dialog, popup)
        self.assertTrue(popup.isVisible())
        self.pet_manager.shutdown()
        self.assertFalse(popup.isVisible())
        self.assertIsNone(self.pet_manager._pomodoro_dialog)

    def test_10_cancelled_pomodoro_does_not_show_completion_popup(self):
        before = self.pet_manager.get_stats().focus_sessions
        self.pet_manager.start_pomodoro()
        self.assertEqual(self.pet_manager.get_pomodoro_remaining_seconds(), 25 * 60)
        self.pet_manager.cancel_pomodoro()
        self.pet_manager._on_pomodoro_tick()
        self.pet_manager._complete_pomodoro()
        self.assertIsNone(self.pet_manager._pomodoro_dialog)
        self.assertEqual(self.pet_manager.get_stats().focus_sessions, before)

    def test_11_live_webp_two_layer_fixed_hands_internal_edge_peek(self):
        self.host_window.hide()
        self.pet_manager.set_avatar_mode("lu-siyu-live")
        self.pet_manager.set_edge_peek_enabled(True)
        self.pet_manager.set_companion_enabled(True)
        comp = self.pet_manager.companion_window
        self.assertIsNotNone(comp)
        self.assertIsInstance(comp.renderer, LiveWebPRenderer)
        self.assertTrue(comp.renderer.uses_internal_peek())

        fake_screen = QRect(0, 0, 1920, 1040)
        win_w = comp.width()
        pad_l = round(win_w * comp.renderer.get_edge_padding_ratios()[0])
        pad_r = round(win_w * comp.renderer.get_edge_padding_ratios()[2])

        # 左边缘吸附：窗口本身死死贴在 x=0（小手钉在屏幕边），身体藏得更深 (peek_reveal == 0.0)
        comp.move(QPoint(-pad_l + 8, 320))
        self.assertEqual(comp.apply_edge_snap(screen_rect=fake_screen), "left")
        self.assertEqual(comp.renderer.state, "peek")
        self.assertTrue(comp.edge_controller.uses_internal_peek)
        self.assertEqual(comp.x(), 0)
        self.assertAlmostEqual(comp.renderer.peek_reveal, 0.0, places=3)
        self.assertFalse(comp.grab().isNull())

        # 鼠标悬停：窗口仍保持 x=0，仅内部身体层探出 (peek_reveal -> 1.0)，且贴边 x=0 列存在不透明像素（零缝隙）
        comp.edge_controller.set_hovered(True, animate=False)
        self.assertEqual(comp.x(), 0)
        self.assertAlmostEqual(comp.renderer.peek_reveal, 1.0, places=3)
        img_left = comp.grab().toImage()
        self.assertGreater(sum(1 for y in range(img_left.height()) if img_left.pixelColor(0, y).alpha() > 200), 40)

        # 鼠标移开：身体层缩回 (peek_reveal -> 0.0)，小手不动且贴边零缝隙
        comp.edge_controller.set_hovered(False, animate=False)
        self.assertEqual(comp.x(), 0)
        self.assertAlmostEqual(comp.renderer.peek_reveal, 0.0, places=3)
        img_left_tucked = comp.grab().toImage()
        self.assertGreater(sum(1 for y in range(img_left_tucked.height()) if img_left_tucked.pixelColor(0, y).alpha() > 200), 40)

        # 右边缘吸附：窗口贴紧右边缘 right_edge - win_w，切 peek_right，且右边界列零缝隙
        comp.move(QPoint(1920 - win_w + pad_r - 10, 340))
        self.assertEqual(comp.apply_edge_snap(screen_rect=fake_screen), "right")
        self.assertEqual(comp.renderer.state, "peek_right")
        self.assertEqual(comp.x(), 1920 - win_w)
        self.assertAlmostEqual(comp.renderer.peek_reveal, 0.0, places=3)
        comp.edge_controller.set_hovered(True, animate=False)
        self.assertAlmostEqual(comp.renderer.peek_reveal, 1.0, places=3)
        img_right = comp.grab().toImage()
        self.assertGreater(sum(1 for y in range(img_right.height()) if img_right.pixelColor(img_right.width() - 1, y).alpha() > 200), 40)

        # 拖回桌面中央：恢复 idle
        comp.move(QPoint(760, 400))
        self.assertIsNone(comp.apply_edge_snap(screen_rect=fake_screen))
        self.assertEqual(comp.renderer.state, "idle")

    def test_12_deferred_task_happy_pomodoro_cancel_and_flush_drag_clamp(self):
        # 1) 展开备忘录勾选完成任务时桌宠隐藏，最小化显身时立即补播开心跃动
        self.pet_manager.set_companion_enabled(True)
        self.assertTrue(self.host_window.isVisible())
        self.events.task_completed.emit({"id": "t-defer", "content": "展开态勾选任务"})
        self.assertEqual(self.pet_manager._pending_task_happy_count, 1)

        self.host_window.hide()
        self.pet_manager.on_memo_visibility_changed()
        self.assertTrue(self.pet_manager.consume_pending_celebration())
        comp = self.pet_manager.companion_window
        self.assertEqual(comp.renderer.state, "happy")
        self.assertEqual(self.pet_manager._pending_task_happy_count, 0)

        # 2) 番茄钟提前终止：正常播完收电脑 (working_exit) 后回 idle（不接 happy）
        self.pet_manager.start_pomodoro(duration_seconds=60)
        comp.renderer._on_playback_ended(comp.renderer._playback_gen, "working_enter")
        self.assertEqual(comp.renderer.state, "working_loop")
        self.pet_manager.cancel_pomodoro()
        self.assertEqual(comp.renderer.state, "working_exit")
        comp.renderer._on_playback_ended(comp.renderer._playback_gen, "working_exit")
        self.assertEqual(comp.renderer.state, "idle")

        # 3) 拖拽贴边夹紧：允许按透明留白紧贴四边（负 x/y），避免可见角色离屏边太远
        fake_screen = QRect(0, 0, 1920, 1040)
        clamped_tl = comp._clamp_drag_position(QPoint(-200, -200), fake_screen)
        self.assertLess(clamped_tl.x(), 0)
        self.assertLess(clamped_tl.y(), 0)
        clamped_br = comp._clamp_drag_position(QPoint(2500, 1500), fake_screen)
        self.assertGreater(clamped_br.x(), 1920 - comp.width())
        self.assertGreater(clamped_br.y(), 1040 - comp.height())


if __name__ == "__main__":
    unittest.main()
