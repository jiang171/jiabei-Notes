"""端到端跨模块 UI 工作流与集成验收测试（Core + UI + Pet + Platform 全链路）。"""
import os
import shutil
import sys
import tempfile
import unittest
import uuid

REPO_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC_DIR = os.path.join(REPO_DIR, "src")
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from PySide6.QtCore import QEvent, QPoint, QPointF, Qt
from PySide6.QtGui import QKeyEvent, QMouseEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

import platform_win.hotkey as hk_mod
from core.data_manager import DataManager
from core.events import AppEventBus
from main import _create_single_instance_server, _notify_existing_instance
from ui.category_dialog import CategoryDialog
from ui.main_window import MainWindow
from ui.recycle_bin import RecycleBinDialog
from ui.settings_dialog import SettingsDialog


class TestEndToEndUIWorkflows(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        # 测试期间屏蔽操作系统级全局热键钩子，避免干扰宿主环境
        cls._orig_hk_register = hk_mod.GlobalHotkeyService.register
        hk_mod.GlobalHotkeyService.register = lambda self: None

    @classmethod
    def tearDownClass(cls):
        hk_mod.GlobalHotkeyService.register = cls._orig_hk_register

    def setUp(self):
        self.tmp_dir = tempfile.mkdtemp(prefix="jiabei_e2e_")
        self.data_file = os.path.join(self.tmp_dir, "tasks.json")
        self.events = AppEventBus()
        self.dm = DataManager(events=self.events, data_file=self.data_file)
        self.win = MainWindow(data_manager=self.dm, events=self.events)
        self.win.show()
        self.app.processEvents()

    def tearDown(self):
        self.win._on_app_about_to_quit()
        self.win.tray_service.tray_icon.hide()
        self.win.close()
        self.app.processEvents()
        shutil.rmtree(self.tmp_dir, ignore_errors=True)

    def test_01_inline_creation_ctrl_enter_and_pet_sync(self):
        """测试点击新建、选择截止时间预设、切换分类并通过 Ctrl+Enter 保存及桌宠好感联动。"""
        self.win.pet_manager.set_companion_enabled(True)
        self.app.processEvents()
        initial_affection = self.win.pet_manager.get_stats().affection

        self.win.add_new_task()
        self.app.processEvents()

        # 找到顶部新建编辑器
        editor_card = self.win.task_list.list_layout.itemAt(0).widget()
        self.assertTrue(editor_card.is_new)
        editor_card.content_edit.setPlainText("准备架构评审演示 https://github.com/jiang171/jiabei-Notes")
        editor_card._set_draft_category("work")
        editor_card._apply_due_preset("1h")

        # 模拟 Ctrl+Enter 保存
        key_press = QKeyEvent(QEvent.KeyPress, Qt.Key_Return, Qt.ControlModifier, "\r")
        self.app.sendEvent(editor_card.content_edit, key_press)
        self.app.processEvents()

        tasks = self.dm.get_active_tasks()
        self.assertEqual(len(tasks), 1)
        self.assertEqual(tasks[0]["category_id"], "work")
        self.assertIsNotNone(tasks[0]["due_date"])
        self.assertEqual(tasks[0]["link"], "https://github.com/jiang171/jiabei-Notes")
        self.assertGreater(self.win.pet_manager.get_stats().affection, initial_affection)

    def test_02_pin_partition_headers_and_drag_reorder(self):
        """测试置顶分组标题渲染以及鼠标拖拽卡片重排的分区保护与槽位同步。"""
        t_a = self.dm.add_task("任务 A", category_id="todo")
        t_b = self.dm.add_task("任务 B", category_id="work")
        t_c = self.dm.add_task("任务 C", category_id="life")
        t_pin = self.dm.add_task("核心置顶目标", category_id="todo", pinned=True)
        self.win.load_categories()
        self.win.load_tasks()
        self.app.processEvents()

        # 当前顺序应为: [t_pin] (pinned), [t_c, t_b, t_a] (unpinned 头插栈序)
        cards = self.win.task_list._get_all_task_cards()
        self.assertEqual([c.task["id"] for c in cards], [t_pin["id"], t_c["id"], t_b["id"], t_a["id"]])

        # 通过顶层 windowHandle() 模拟真实系统级逐帧鼠标拖拽（向下拖到底再向上拖回首位 + 双击置顶）
        wh = self.win.windowHandle()
        win_pos_before = self.win.pos()
        card_c = cards[1]
        card_a = cards[3]
        start_win_pt = self.win.mapFromGlobal(card_c.mapToGlobal(QPoint(60, 18)))
        end_win_pt = self.win.mapFromGlobal(card_a.mapToGlobal(QPoint(60, card_a.height() - 4)))

        QTest.mousePress(wh, Qt.LeftButton, Qt.NoModifier, start_win_pt)
        self.app.processEvents()
        self.assertIsNone(self.win._drag_pos)

        for step in range(1, 17):
            y = start_win_pt.y() + int((end_win_pt.y() - start_win_pt.y()) * step / 16)
            QTest.mouseMove(wh, QPoint(start_win_pt.x(), y))
            self.app.processEvents()

        self.assertTrue(self.win.task_list._is_dragging_card)
        self.assertTrue(self.win.task_list._ghost_card.isVisible())
        self.assertEqual(self.win.pos(), win_pos_before)
        _ = self.win.grab()

        QTest.mouseRelease(wh, Qt.LeftButton, Qt.NoModifier, end_win_pt)
        self.app.processEvents()

        after_down_ids = [t["id"] for t in self.dm.get_active_tasks("default")]
        self.assertEqual(after_down_ids, [t_pin["id"], t_b["id"], t_a["id"], t_c["id"]])
        self.assertFalse(self.win.task_list._ghost_card.isVisible())
        self.assertEqual(self.win.pos(), win_pos_before)

        # 再从底部逐帧向上拖回未置顶区首位 (t_b 上方)
        cards2 = self.win.task_list._get_all_task_cards()
        up_from = self.win.mapFromGlobal(cards2[3].mapToGlobal(QPoint(60, 18)))
        up_to = self.win.mapFromGlobal(cards2[1].mapToGlobal(QPoint(60, 6)))
        QTest.mousePress(wh, Qt.LeftButton, Qt.NoModifier, up_from)
        for step in range(1, 17):
            y = up_from.y() + int((up_to.y() - up_from.y()) * step / 16)
            QTest.mouseMove(wh, QPoint(up_from.x(), y))
            self.app.processEvents()
        QTest.mouseRelease(wh, Qt.LeftButton, Qt.NoModifier, up_to)
        self.app.processEvents()

        after_up_ids = [t["id"] for t in self.dm.get_active_tasks("default")]
        self.assertEqual(after_up_ids, [t_pin["id"], t_c["id"], t_b["id"], t_a["id"]])
        self.assertTrue(self.dm._are_all_partitions_consistent())

        # 验证真实窗口双击卡片置顶
        QTest.qWait(250)
        cards3 = self.win.task_list._get_all_task_cards()
        dc_pt = self.win.mapFromGlobal(cards3[1].mapToGlobal(QPoint(60, 18)))
        QTest.mouseDClick(wh, Qt.LeftButton, Qt.NoModifier, dc_pt)
        self.app.processEvents()
        self.assertTrue(self.dm.get_task_by_id(t_c["id"]).get("pinned"))

    def test_03_search_highlight_sort_modes_and_esc_clear(self):
        """测试搜索栏展开、关键词高亮过滤、无结果空状态、Esc 收起与多排序模式切换。"""
        self.dm.add_task("准备周报材料", due_date="2026-12-02T10:00:00", category_id="work")
        self.dm.add_task("买栗子蒙布朗蛋糕", due_date="2026-12-01T15:00:00", category_id="life")
        self.win.load_tasks()
        self.app.processEvents()

        self.win.open_search_bar()
        self.win.search_input.setText("栗子")
        self.app.processEvents()
        cards = self.win.task_list._get_all_task_cards()
        self.assertEqual(len(cards), 1)
        _ = cards[0].grab()

        # 无匹配结果展示搜索空状态
        self.win.search_input.setText("不存在的关键词XYZ")
        self.app.processEvents()
        self.assertIsNotNone(self.win.task_list._empty_widget)
        _ = self.win.grab()

        # 按 Esc 关闭搜索并恢复全量列表
        esc_ev = QKeyEvent(QEvent.KeyPress, Qt.Key_Escape, Qt.NoModifier, "")
        self.app.sendEvent(self.win.search_input, esc_ev)
        self.app.processEvents()
        self.assertEqual(self.win.search_query, "")
        self.assertEqual(len(self.win.task_list._get_all_task_cards()), 2)

        # 切换按截止时间优先排序：12-01 应排在 12-02 前面
        self.win.set_sort_mode("due_date")
        self.app.processEvents()
        ordered = self.win.task_list._get_all_task_cards()
        self.assertIn("栗子", ordered[0].task["content"])

    def test_04_custom_categories_complete_recycle_and_dialogs(self):
        """测试自定义分类管理、勾选退场、回收站恢复与清空、设置弹窗及手账弹窗渲染。"""
        cat_dlg = CategoryDialog(parent=self.win)
        cat_dlg.name_input.setText("灵感库")
        cat_dlg._select_color("#6B8E55")
        cat_dlg._on_confirm()
        res = cat_dlg.get_result()
        self.assertEqual(res["name"], "灵感库")

        new_cat = self.dm.add_category(res["name"], color=res["color"])
        t_idea = self.dm.add_task("写一个超可爱的桌宠系统", category_id=new_cat["id"])
        self.win.load_categories()
        self.win.load_tasks()
        self.app.processEvents()

        # 勾选完成（等待 240ms 退场淡出完成）
        cards = self.win.task_list._get_all_task_cards()
        cards[0].checkbox.setChecked(True)
        QTest.qWait(270)
        self.app.processEvents()

        self.assertEqual(len(self.dm.get_active_tasks()), 0)
        self.assertEqual(len(self.dm.get_recycle_bin_tasks()), 1)

        # 打开回收站并恢复
        rb = RecycleBinDialog(self.dm, self.win)
        rb.show()
        self.app.processEvents()
        _ = rb.grab()
        rb.restore_task(t_idea)
        self.app.processEvents()
        self.assertEqual(len(self.dm.get_active_tasks()), 1)
        rb.close()

        # 打开设置中心与桌宠陪伴手账验证渲染无异常
        settings_dlg = SettingsDialog(self.win, self.win)
        settings_dlg.show()
        self.app.processEvents()
        _ = settings_dlg.grab()

        status_dlg = self.win.pet_manager.open_status_dialog(parent=settings_dlg)
        self.app.processEvents()
        _ = status_dlg.grab()
        status_dlg.close()
        settings_dlg.close()

    def test_05_collapse_quick_new_and_single_instance_summon(self):
        """测试折叠态从桌宠触发快速新建，以及 QLocalServer/QLocalSocket 单实例唤醒。"""
        self.win.toggle_collapse()
        QTest.qWait(260)
        self.app.processEvents()
        self.assertTrue(self.win.is_collapsed)

        # 从桌宠触发快速新建 -> 自动展开并插入新建编辑器
        self.win.pet_manager._request_quick_new_task()
        QTest.qWait(300)
        self.app.processEvents()
        self.assertFalse(self.win.is_collapsed)
        first_widget = self.win.task_list.list_layout.itemAt(0).widget()
        self.assertTrue(getattr(first_widget, "is_new", False))

        # 隐藏主窗口并通过单实例管道发送 SUMMON 唤醒
        pipe_name = f"JiabeiMemoTest_{uuid.uuid4().hex[:10]}"
        server = _create_single_instance_server(self.win, self.app, server_name=pipe_name)
        try:
            self.win.hide()
            self.app.processEvents()
            self.assertFalse(self.win.isVisible())

            notified = _notify_existing_instance(server_name=pipe_name)
            QTest.qWait(60)
            self.app.processEvents()
            self.assertTrue(notified)
            self.assertTrue(self.win.isVisible())
        finally:
            server.close()


if __name__ == "__main__":
    unittest.main()
