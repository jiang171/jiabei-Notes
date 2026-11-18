import hashlib
import json
import os
import shutil
import sys
import tempfile
import unittest
from datetime import datetime, timedelta

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC_DIR = os.path.join(PROJECT_ROOT, "src")
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from PySide6.QtCore import QCoreApplication

from core.data_manager import DEFAULT_CATEGORY_MAP, DataManager
from core.events import AppEventBus
from core.reminder import ReminderService


def _ensure_qapp():
    app = QCoreApplication.instance()
    if app is None:
        app = QCoreApplication([])
    return app


class GoldenInvariantMixin:
    """复用断言：验证双视图连续序号与同分类黄金不变量。"""

    def assert_golden_invariant(self, dm: DataManager) -> None:
        active = [t for t in dm.tasks if not t.get("completed", False)]

        for pinned_val in (True, False):
            part = [t for t in active if bool(t.get("pinned", False)) == pinned_val]
            all_orders = sorted(t["all_order"] for t in part)
            self.assertEqual(
                all_orders,
                list(range(len(part))),
                f"pinned={pinned_val} 分区的 all_order 必须为连续 0..N-1，实际: {all_orders}",
            )

            by_cat: dict[str, list[dict]] = {}
            for t in part:
                cid = t["category_id"]
                self.assertNotEqual(cid, "default", "活动任务的 category_id 不可为 'default'")
                by_cat.setdefault(cid, []).append(t)

            for cid, cat_tasks in by_cat.items():
                orders = sorted(t["order"] for t in cat_tasks)
                self.assertEqual(
                    orders,
                    list(range(len(cat_tasks))),
                    f"分类 {cid} (pinned={pinned_val}) 的 order 必须为连续 0..M-1，实际: {orders}",
                )
                for i in range(len(cat_tasks)):
                    for j in range(i + 1, len(cat_tasks)):
                        a, b = cat_tasks[i], cat_tasks[j]
                        self.assertEqual(
                            a["order"] < b["order"],
                            a["all_order"] < b["all_order"],
                            f"黄金不变量被破坏！分类 {cid} 中任务 {a['id']} 与 {b['id']} 顺序倒挂: "
                            f"order=({a['order']}, {b['order']}), all_order=({a['all_order']}, {b['all_order']})",
                        )

        # 同时核对手动模式下视图输出顺序：置顶永远在前，且子分类相对顺序与全部视图完全一致
        all_view = dm.get_active_tasks("default", sort_mode="manual")
        pinned_flags = [bool(t.get("pinned", False)) for t in all_view]
        self.assertEqual(
            pinned_flags,
            sorted(pinned_flags, reverse=True),
            "任何视图下 pinned=True 必须全部排在 pinned=False 之前",
        )
        all_pos = {t["id"]: idx for idx, t in enumerate(all_view)}
        for cat in dm.get_categories():
            cid = cat["id"]
            if cid == "default":
                continue
            cat_view = dm.get_active_tasks(cid, sort_mode="manual")
            cat_pinned = [bool(t.get("pinned", False)) for t in cat_view]
            self.assertEqual(cat_pinned, sorted(cat_pinned, reverse=True))
            positions_in_all = [all_pos[t["id"]] for t in cat_view]
            self.assertEqual(
                positions_in_all,
                sorted(positions_in_all),
                f"分类 {cid} 视图顺序在「全部」视图中出现倒挂: {positions_in_all}",
            )


class TestSortingAndDataEngine(unittest.TestCase, GoldenInvariantMixin):
    @classmethod
    def setUpClass(cls):
        cls._app = _ensure_qapp()

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.data_file = os.path.join(self.temp_dir.name, "tasks_test.json")
        self.events = AppEventBus()
        self.dm = DataManager(events=self.events, data_file=self.data_file)

    def tearDown(self):
        self.temp_dir.cleanup()

    # ==================== 1. 新建任务头插与 URL 提取 ====================
    def test_01_head_insertion_and_url_extraction(self):
        # 兼容旧关键字参数 tail_in_all，且自动提取文本内 URL
        t1 = self.dm.add_task("阅读文档 https://docs.python.org/3/library/unittest.html，明早看", category_id="todo", tail_in_all=True)
        self.assertEqual(t1["link"], "https://docs.python.org/3/library/unittest.html")
        self.assertFalse(t1["pinned"])
        self.assertEqual(t1["order"], 0)
        self.assertEqual(t1["all_order"], 0)

        # 中文紧邻 URL 与括号包裹 URL 提取
        t2 = self.dm.add_task("看看(https://github.com/example/project?tab=readme)吧", category_id="work")
        self.assertEqual(t2["link"], "https://github.com/example/project?tab=readme")

        # 显式传入 link 时保留原 link
        t3 = self.dm.add_task(
            "文本内有 http://ignored.example.com 但显式指定链接",
            link="https://explicit.example.com/path",
            category_id="todo",
        )
        self.assertEqual(t3["link"], "https://explicit.example.com/path")

        # 所见即所得头插：最新创建的非置顶任务排在第 0 位
        all_ids = [t["id"] for t in self.dm.get_active_tasks("default")]
        self.assertEqual(all_ids, [t3["id"], t2["id"], t1["id"]])

        # 先置顶 t1，再新建普通任务 t4 -> t4 必须排在置顶区正下方（即非置顶第 0 位，全局第 1 位）
        self.assertTrue(self.dm.set_task_pinned(t1["id"], True))
        t4 = self.dm.add_task("新普通任务应在置顶卡片下方第一位", category_id="todo")
        all_after = self.dm.get_active_tasks("default")
        self.assertEqual([t["id"] for t in all_after], [t1["id"], t4["id"], t3["id"], t2["id"]])
        self.assertEqual(t4["order"], 0)
        self.assertEqual(t4["all_order"], 0)

        # 直接新建 pinned=True 的任务 t5 -> 进入置顶区第 0 位
        t5 = self.dm.add_task("直接置顶的新任务", category_id="todo", pinned=True)
        self.assertEqual([t["id"] for t in self.dm.get_active_tasks("default")][:3], [t5["id"], t1["id"], t4["id"]])
        self.assert_golden_invariant(self.dm)

    # ==================== 2. 栈式置顶、取消置顶与双击置顶交互 ====================
    def test_02_stack_pinning_unpinning_and_double_click(self):
        a = self.dm.add_task("A", category_id="todo")
        b = self.dm.add_task("B", category_id="work")
        c = self.dm.add_task("C", category_id="todo")
        d = self.dm.add_task("D", category_id="todo")
        # 当前全部顺序: [D, C, B, A]，todo 顺序: [D, C, A]

        # 多次置顶呈栈式：先置顶 A，再置顶 C，再置顶 B -> 置顶区应为 [B, C, A]
        self.assertTrue(self.dm.toggle_pin_task(a["id"]))
        self.assertTrue(self.dm.toggle_pin_task(c["id"]))
        self.assertTrue(self.dm.toggle_pin_task(b["id"]))

        all_tasks = self.dm.get_active_tasks("default")
        self.assertEqual([t["id"] for t in all_tasks], [b["id"], c["id"], a["id"], d["id"]])
        todo_tasks = self.dm.get_active_tasks("todo")
        self.assertEqual([t["id"] for t in todo_tasks], [c["id"], a["id"], d["id"]])
        self.assert_golden_invariant(self.dm)

        # 取消置顶 C -> C 回到非置顶区第 0 位（紧贴置顶区 [B, A] 正下方，排在 D 前面）
        self.assertTrue(self.dm.set_task_pinned(c["id"], False))
        self.assertEqual(
            [t["id"] for t in self.dm.get_active_tasks("default")],
            [b["id"], a["id"], c["id"], d["id"]],
        )
        self.assertEqual(
            [t["id"] for t in self.dm.get_active_tasks("todo")],
            [a["id"], c["id"], d["id"]],
        )
        self.assert_golden_invariant(self.dm)

        # 测试子分类双击 move_task_to_top(pin_in_all_first=False) 的三段式体验：
        # D 当前在 todo 非置顶区第 1 位（C 在第 0 位）：
        # 1) 第一次双击 D -> 移至 todo 非置顶区第 0 位（仍为 pinned=False），且同步更新 all_order
        self.assertTrue(self.dm.move_task_to_top(d["id"], pin_in_all_first=False))
        self.assertFalse(self.dm.get_task_by_id(d["id"])["pinned"])
        self.assertEqual([t["id"] for t in self.dm.get_active_tasks("todo")], [a["id"], d["id"], c["id"]])
        self.assert_golden_invariant(self.dm)

        # 2) 第二次双击 D（此时已在 todo 非置顶第 0 位）-> 升级为置顶 pinned=True 并排最前
        self.assertTrue(self.dm.move_task_to_top(d["id"], pin_in_all_first=False))
        self.assertTrue(self.dm.get_task_by_id(d["id"])["pinned"])
        self.assertEqual(self.dm.get_active_tasks("default")[0]["id"], d["id"])
        self.assert_golden_invariant(self.dm)

        # 3) 第三次双击 D（已置顶）-> 取消置顶回到非置顶第 0 位
        self.assertTrue(self.dm.move_task_to_top(d["id"], pin_in_all_first=False))
        self.assertFalse(self.dm.get_task_by_id(d["id"])["pinned"])
        self.assert_golden_invariant(self.dm)

        # 在「全部」双击 (pin_in_all_first=True) -> 直接翻转置顶状态
        self.assertTrue(self.dm.move_task_to_top(c["id"], pin_in_all_first=True))
        self.assertTrue(self.dm.get_task_by_id(c["id"])["pinned"])
        self.assert_golden_invariant(self.dm)

    # ==================== 3. 全部/子分类拖拽重排与搜索子集槽位同步 ====================
    def test_03_drag_reorder_dual_view_and_subset_slots(self):
        w1 = self.dm.add_task("工作 alpha", category_id="work")
        t1 = self.dm.add_task("待办 alpha", category_id="todo")
        w2 = self.dm.add_task("工作 beta", category_id="work")
        n1 = self.dm.add_task("便签 gamma", category_id="note")
        w3 = self.dm.add_task("工作 alpha 进阶", category_id="work")
        p1 = self.dm.add_task("置顶 1", category_id="work", pinned=True)
        p2 = self.dm.add_task("置顶 2", category_id="todo", pinned=True)
        # 当前置顶区: [p2, p1]；非置顶区: [w3(0), n1(1), w2(2), t1(3), w1(4)]
        # work 非置顶原本在全部中的槽位: {0, 2, 4}，顺序为 [w3, w2, w1]

        # 3.1 子分类拖拽重排：在 work 中把非置顶排成 [w1, w3, w2]，同时置顶保持 p1
        self.assertTrue(self.dm.reorder_tasks_in_view([p1["id"], w1["id"], w3["id"], w2["id"]], view_category_id="work"))
        work_ids = [t["id"] for t in self.dm.get_active_tasks("work")]
        self.assertEqual(work_ids, [p1["id"], w1["id"], w3["id"], w2["id"]])

        # 验证其它分类（n1 在槽位 1，t1 在槽位 3）在「全部」中的位置纹丝不动！
        all_unpinned = [t["id"] for t in self.dm.get_active_tasks("default") if not t["pinned"]]
        self.assertEqual(all_unpinned, [w1["id"], n1["id"], w3["id"], t1["id"], w2["id"]])
        self.assert_golden_invariant(self.dm)

        # 3.2 搜索过滤状态下的局部子集重排：搜 "alpha" 命中 [w1, w3, t1]，拖拽为 [t1, w3, w1]
        # 未命中的 n1(槽位 1)、w2(槽位 4) 必须保持原位！
        self.assertTrue(self.dm.reorder_tasks_in_view([t1["id"], w3["id"], w1["id"]], view_category_id="default"))
        all_unpinned_after_search = [t["id"] for t in self.dm.get_active_tasks("default") if not t["pinned"]]
        self.assertEqual(all_unpinned_after_search, [t1["id"], n1["id"], w3["id"], w1["id"], w2["id"]])
        self.assert_golden_invariant(self.dm)

        # 3.3 混合 pinned=True 与 pinned=False 顺序传入时，严防打乱置顶边界
        mixed_input = [w2["id"], p1["id"], n1["id"], p2["id"], t1["id"], w1["id"], w3["id"]]
        self.assertTrue(self.dm.reorder_tasks_in_view(mixed_input, view_category_id="default"))
        all_after_mixed = self.dm.get_active_tasks("default")
        self.assertEqual(
            [t["id"] for t in all_after_mixed],
            [p1["id"], p2["id"], w2["id"], n1["id"], t1["id"], w1["id"], w3["id"]],
        )
        self.assert_golden_invariant(self.dm)

    # ==================== 4. 多排序模式与实时搜索过滤 ====================
    def test_04_sort_modes_and_search_query(self):
        t_no_due = self.dm.add_task("整理书架", due_date=None, category_id="life")
        t_late = self.dm.add_task("提交周报", due_date="2026-08-10 18:00:00", category_id="work")
        t_early = self.dm.add_task("买牛奶", due_date="2026-08-01 09:00", category_id="life")
        t_pinned = self.dm.add_task("核心置顶无截止日期", due_date=None, category_id="todo", pinned=True)

        # 手动设定 created_at 以便精确验证 newest 倒序
        t_no_due["created_at"] = "2026-07-01T10:00:00"
        t_late["created_at"] = "2026-07-03T10:00:00"
        t_early["created_at"] = "2026-07-02T10:00:00"
        t_pinned["created_at"] = "2026-06-01T10:00:00"
        self.dm.save_tasks()

        # 非法排序模式拒绝
        self.assertFalse(self.dm.set_sort_mode("invalid_mode"))
        self.assertEqual(self.dm.get_sort_mode(), "manual")

        # due_date 模式：置顶始终第一；非置顶中有截止时间按到期升序，无截止时间排最后
        self.assertTrue(self.dm.set_sort_mode("due_date"))
        self.assertEqual(self.dm.get_sort_mode(), "due_date")
        due_sorted = self.dm.get_active_tasks("default")
        self.assertEqual(
            [t["id"] for t in due_sorted],
            [t_pinned["id"], t_early["id"], t_late["id"], t_no_due["id"]],
        )

        # newest 模式：置顶始终第一；非置顶按 created_at 倒序
        self.assertTrue(self.dm.set_sort_mode("newest"))
        newest_sorted = self.dm.get_active_tasks("default")
        self.assertEqual(
            [t["id"] for t in newest_sorted],
            [t_pinned["id"], t_late["id"], t_early["id"], t_no_due["id"]],
        )

        # 搜索关键词：支持忽略大小写匹配内容，也支持匹配分类中文名（如“生活”匹配 life 下的两条）
        life_matched = self.dm.get_active_tasks("default", search_query="生活", sort_mode="due_date")
        self.assertEqual([t["id"] for t in life_matched], [t_early["id"], t_no_due["id"]])

        content_matched = self.dm.get_active_tasks("default", search_query="周报")
        self.assertEqual([t["id"] for t in content_matched], [t_late["id"]])

    # ==================== 5. 分类移动、跨分类转移与删除分类迁移 ====================
    def test_05_category_management_and_cross_category_moves(self):
        cat_signals = []
        updated_signals = []
        self.events.categories_changed.connect(lambda: cat_signals.append(True))
        self.events.task_updated.connect(lambda t: updated_signals.append(t["id"]))

        # "default" 固定在索引 0，不可移动；索引 1 不可继续上移到 0
        self.assertFalse(self.dm.move_category("default", 1))
        self.assertFalse(self.dm.move_category("default", -1))
        first_sub = self.dm.get_categories()[1]["id"]
        self.assertFalse(self.dm.move_category(first_sub, -1))

        # 将 todo(索引 1) 下移到索引 2
        self.assertTrue(self.dm.move_category("todo", 1))
        self.assertEqual(self.dm.get_categories()[0]["id"], "default")
        self.assertEqual(self.dm.get_categories()[2]["id"], "todo")
        self.assertGreaterEqual(len(cat_signals), 1)

        # 新增自定义分类并测试末尾越界拦截
        custom = self.dm.add_category("灵感", color="#6B8E55", icon="💡")
        self.assertFalse(self.dm.move_category(custom["id"], 1))
        self.assertTrue(self.dm.move_category(custom["id"], -1))
        self.assertEqual(self.dm.get_categories()[0]["id"], "default")

        # 创建任务并验证分类计数
        n1 = self.dm.add_task("便签旧 1", category_id="note")
        n2 = self.dm.add_task("便签旧 2", category_id="note")
        c1 = self.dm.add_task("灵感卡片 1", category_id=custom["id"])
        c2 = self.dm.add_task("灵感卡片 2", category_id=custom["id"])
        t1 = self.dm.add_task("待办待转移", category_id="todo")

        counts = self.dm.get_category_counts()
        self.assertEqual(counts["default"], 5)
        self.assertEqual(counts["note"], 2)
        self.assertEqual(counts[custom["id"]], 2)
        self.assertEqual(counts["todo"], 1)

        # 跨分类移动：将 t1 移入 custom 分类首位
        self.assertTrue(self.dm.move_task_to_category(t1["id"], custom["id"]))
        self.assertIn(t1["id"], updated_signals)
        self.assertEqual([t["id"] for t in self.dm.get_active_tasks(custom["id"])], [t1["id"], c2["id"], c1["id"]])
        self.assert_golden_invariant(self.dm)

        # 兼容 UI 层先就地修改 task["category_id"] 引用再调用 update_task 的场景
        n2["category_id"] = "work"
        self.assertTrue(self.dm.update_task(n2["id"], content="便签转工作", category_id="work"))
        self.assertEqual(self.dm.get_active_tasks("work")[0]["id"], n2["id"])
        self.assert_golden_invariant(self.dm)

        # 内置分类不可删除；删除自定义分类将其未完成任务平滑追加到 note 末尾且不撞号
        for builtin_id in ("default", "todo", "note", "work", "life"):
            self.assertFalse(self.dm.delete_category(builtin_id))

        self.assertTrue(self.dm.delete_category(custom["id"]))
        note_after = self.dm.get_active_tasks("note")
        self.assertEqual(
            [t["id"] for t in note_after],
            [n1["id"], t1["id"], c2["id"], c1["id"]],
        )
        self.assert_golden_invariant(self.dm)

    # ==================== 6. 回收站倒序、24h 清理、恢复与一键清空 ====================
    def test_06_recycle_bin_lifecycle(self):
        custom = self.dm.add_category("临时分类")
        t_active = self.dm.add_task("仍在活动中的任务", category_id="note")
        t_pinned = self.dm.add_task("置顶保护任务", category_id="note", pinned=True)
        t_old = self.dm.add_task("超过24小时的任务", category_id="todo")
        t_mid = self.dm.add_task("较早完成的任务", category_id=custom["id"])
        t_recent = self.dm.add_task("刚刚完成的任务", category_id="todo")

        self.dm.complete_task(t_old["id"])
        self.dm.complete_task(t_mid["id"])
        self.dm.complete_task(t_recent["id"])

        now = datetime.now()
        t_old["completed_at"] = (now - timedelta(hours=25)).isoformat()
        t_mid["completed_at"] = (now - timedelta(hours=2)).isoformat()
        t_recent["completed_at"] = (now - timedelta(minutes=5)).isoformat()
        # 注意此处故意先不手动 save，验证 get_recycle_bin_tasks 不会盲目 load_tasks 冲掉内存修改！
        recycle_list = self.dm.get_recycle_bin_tasks()
        self.assertEqual([t["id"] for t in recycle_list], [t_recent["id"], t_mid["id"]])
        self.assertIsNone(self.dm.get_task_by_id(t_old["id"]))

        # 删除原分类 custom 后恢复 t_mid -> 自动归入 note，且头插到非置顶区首位（置顶任务 t_pinned 之下）
        self.dm.delete_category(custom["id"])
        restored_signals = []
        self.events.task_restored.connect(lambda t: restored_signals.append(t["id"]))

        self.assertTrue(self.dm.restore_task(t_mid["id"]))
        self.assertEqual(restored_signals, [t_mid["id"]])
        self.assertEqual(t_mid["category_id"], "note")
        self.assertFalse(t_mid["pinned"])
        self.assertEqual(
            [t["id"] for t in self.dm.get_active_tasks("note")],
            [t_pinned["id"], t_mid["id"], t_active["id"]],
        )
        self.assert_golden_invariant(self.dm)

        # 一键清空回收站
        deleted_signals = []
        self.events.task_deleted.connect(lambda tid: deleted_signals.append(tid))
        removed_count = self.dm.clear_recycle_bin()
        self.assertEqual(removed_count, 1)
        self.assertEqual(deleted_signals, [t_recent["id"]])
        self.assertEqual(self.dm.get_recycle_bin_tasks(), [])
        self.assertEqual(self.dm.clear_recycle_bin(), 0)

    # ==================== 7. 真实历史数据 (release/tasks.json) 无损迁移验证 ====================
    def test_07_real_release_tasks_migration_zero_loss_zero_inversion(self):
        release_path = os.path.join(PROJECT_ROOT, "release", "tasks.json")
        self.assertTrue(os.path.exists(release_path), f"未找到真实历史数据文件: {release_path}")

        with open(release_path, "rb") as f:
            original_bytes = f.read()
        original_sha256 = hashlib.sha256(original_bytes).hexdigest()
        raw_data = json.loads(original_bytes.decode("utf-8-sig"))
        raw_tasks = raw_data["tasks"]
        raw_active_ids = {t["id"] for t in raw_tasks if not t.get("completed", False)}
        self.assertGreaterEqual(len(raw_tasks), 40, "真实历史备忘录应不少于 40 条")

        # 只读拷贝到临时文件测试迁移
        migrated_path = os.path.join(self.temp_dir.name, "release_migrated.json")
        shutil.copyfile(release_path, migrated_path)

        migrated_dm = DataManager(data_file=migrated_path)

        # 1) 0 丢失校验
        self.assertEqual(len(migrated_dm.tasks), len(raw_tasks))
        self.assertEqual({t["id"] for t in migrated_dm.get_active_tasks("default")}, raw_active_ids)

        # 2) 原 pin_all_first=True 的任务 (7fd36c85...) 必须迁移为 pinned=True 且排在「全部」与「待办」第 0 位
        pinned_id = "7fd36c85-46cf-4f19-bdb0-b55d189128f2"
        pinned_task = migrated_dm.get_task_by_id(pinned_id)
        self.assertIsNotNone(pinned_task)
        self.assertTrue(pinned_task["pinned"])
        self.assertEqual(migrated_dm.get_active_tasks("default")[0]["id"], pinned_id)
        self.assertEqual(migrated_dm.get_active_tasks("todo")[0]["id"], pinned_id)

        # 3) 历史倒挂修复校验（如 life 下 order=0 的 a3a696dd 必须在全部视图排在其它 life 任务之前）
        life_tasks = migrated_dm.get_active_tasks("life")
        self.assertEqual(life_tasks[0]["id"], "a3a696dd-9cdf-4ff9-bf56-8864fbcf918a")
        self.assert_golden_invariant(migrated_dm)

        # 4) 验证旧版全棕配色自动升级且保留自定义分类能力
        legacy_file = os.path.join(self.temp_dir.name, "legacy_palette.json")
        with open(legacy_file, "w", encoding="utf-8") as f:
            json.dump(
                {
                    "tasks": [{"id": "t-1", "content": "旧任务", "order": None, "all_order": None}],
                    "categories": [
                        {"id": "default", "name": "全部", "type": "all", "color": "#8B5A2B", "icon": "📋"},
                        {"id": "todo", "name": "待办", "type": "todo", "color": "#B87333", "icon": "☑️"},
                        {"id": "custom_x", "name": "自定义", "type": "note", "color": "#123456", "icon": "⭐"},
                    ],
                    "settings": {},
                },
                f,
                ensure_ascii=False,
            )
        legacy_dm = DataManager(data_file=legacy_file)
        self.assertEqual(legacy_dm.get_category_by_id("default")["color"], DEFAULT_CATEGORY_MAP["default"]["color"])
        self.assertEqual(legacy_dm.get_category_by_id("todo")["color"], DEFAULT_CATEGORY_MAP["todo"]["color"])
        self.assertEqual(legacy_dm.get_category_by_id("custom_x")["color"], "#123456")
        self.assert_golden_invariant(legacy_dm)

        # 5) 严格确保原 release/tasks.json 字节级零改动
        with open(release_path, "rb") as f:
            after_sha256 = hashlib.sha256(f.read()).hexdigest()
        self.assertEqual(original_sha256, after_sha256, "严禁改动原始 release/tasks.json！")

    def test_07b_category_palette_upgrade_preserves_user_choices(self):
        """升级旧默认色一次，保留自定义色、任务顺序和升级后的主动选色。"""
        self.dm.add_task("第一条", category_id="todo")
        self.dm.add_task("第二条", category_id="work")
        expected_ids = [t["id"] for t in self.dm.get_active_tasks()]
        old_colors = {"todo": "#B87333", "note": "#A66A3F", "life": "#C28A45"}
        for category in self.dm.categories:
            if category["id"] in old_colors:
                category["color"] = old_colors[category["id"]]
            elif category["id"] == "work":
                category["color"] = "#123456"
        custom = self.dm.add_category("自选", color="#FF6B6B")
        self.dm.settings.pop("category_palette_version", None)
        self.dm.save_tasks()

        upgraded = DataManager(data_file=self.data_file)
        for cid in old_colors:
            self.assertEqual(upgraded.get_category_by_id(cid)["color"], DEFAULT_CATEGORY_MAP[cid]["color"])
        self.assertEqual(upgraded.get_category_by_id("work")["color"], "#123456")
        self.assertEqual(upgraded.get_category_by_id(custom["id"])["color"], "#FF6B6B")
        self.assertEqual([t["id"] for t in upgraded.get_active_tasks()], expected_ids)

        # 用户仍可主动选回历史色，重新加载后也不应被默认色覆盖。
        upgraded.update_category("todo", color="#B87333")
        reloaded = DataManager(data_file=self.data_file)
        self.assertEqual(reloaded.get_category_by_id("todo")["color"], "#B87333")
        self.assert_golden_invariant(reloaded)

    def test_07c_previous_category_palette_upgrade_is_idempotent(self):
        """已使用上一版默认色的用户会升级配色，主动选色在后续加载中保持。"""
        self.dm.add_task("保留顺序", category_id="todo")
        expected_tasks = [dict(t) for t in self.dm.tasks]
        previous_colors = {
            "default": "#8B5A2B", "todo": "#527D70", "note": "#A57935",
            "work": "#5F7FA0", "life": "#A66578",
        }
        for category in self.dm.categories:
            category["color"] = previous_colors[category["id"]]
        self.dm.settings["category_palette_version"] = 1
        self.dm.save_tasks()

        upgraded = DataManager(data_file=self.data_file)
        for cid in previous_colors:
            self.assertEqual(upgraded.get_category_by_id(cid)["color"], DEFAULT_CATEGORY_MAP[cid]["color"])
        self.assertEqual(upgraded.settings["category_palette_version"], 2)
        self.assertEqual(upgraded.tasks, expected_tasks)

        upgraded.update_category("note", color=previous_colors["note"])
        reloaded = DataManager(data_file=self.data_file)
        self.assertEqual(reloaded.get_category_by_id("note")["color"], previous_colors["note"])
        self.assertEqual(reloaded.tasks, expected_tasks)

    # ==================== 8. ReminderService 到期检测、冷却防轰炸与重置 ====================
    def test_08_reminder_service_cooldown_and_resets(self):
        overdue_batches: list[list[dict]] = []
        self.events.task_overdue.connect(lambda batch: overdue_batches.append(batch))

        service = ReminderService(self.dm, self.events, interval_ms=0, cooldown_seconds=900)
        try:
            t1 = self.dm.add_task("格式1空格带秒", due_date="2026-07-07 18:00:00", category_id="todo")
            t2 = self.dm.add_task("格式2 ISO带T", due_date="2026-07-07T18:00:00", category_id="todo")
            t3 = self.dm.add_task("格式3无秒", due_date="2026-07-07 18:00", category_id="todo")
            t_future = self.dm.add_task("未来任务", due_date="2026-07-08 09:00", category_id="todo")

            base_now = datetime(2026, 7, 7, 18, 5, 0)

            # 首次检查：3 条到期任务触发提醒，未来任务不触发
            first = service.check_now(now=base_now)
            self.assertEqual({t["id"] for t in first}, {t1["id"], t2["id"], t3["id"]})
            self.assertNotIn(t_future["id"], {t["id"] for t in first})
            self.assertEqual(len(overdue_batches), 1)

            # 30 秒与 10 分钟后再次巡检：处于 15 分钟冷却期内，0 重复轰炸！
            self.assertEqual(service.check_now(now=base_now + timedelta(seconds=30)), [])
            self.assertEqual(service.check_now(now=base_now + timedelta(minutes=10)), [])
            self.assertEqual(len(overdue_batches), 1)

            # 用户修改 t1 的 due_date（仍已到期但时间变了）-> 自动重置冷却并立即再次提醒 t1
            self.dm.update_task(t1["id"], due_date="2026-07-07 18:05:00")
            after_edit = service.check_now(now=base_now + timedelta(minutes=11))
            self.assertEqual([t["id"] for t in after_edit], [t1["id"]])
            self.assertEqual(len(overdue_batches), 2)

            # 超过 15 分钟冷却期（距首次 16 分钟，距 t1 修改仅 5 分钟）-> t2, t3 再次提醒，t1 仍在冷却
            after_cooldown = service.check_now(now=base_now + timedelta(minutes=16))
            self.assertEqual({t["id"] for t in after_cooldown}, {t2["id"], t3["id"]})

            # 完成并恢复 t1 -> 自动清除冷却记录，立即可再次提醒
            self.dm.complete_task(t1["id"])
            self.dm.restore_task(t1["id"])
            after_restore = service.check_now(now=base_now + timedelta(minutes=17))
            self.assertEqual([t["id"] for t in after_restore], [t1["id"]])

            # 手动 reset_cooldown() 全部重置
            service.reset_cooldown()
            all_again = service.check_now(now=base_now + timedelta(minutes=17, seconds=10))
            self.assertEqual({t["id"] for t in all_again}, {t1["id"], t2["id"], t3["id"]})
        finally:
            service.stop()

        # 验证默认构造参数（interval_ms=30000, cooldown_seconds=900）及定时器启停
        default_service = ReminderService(self.dm, self.events, parent=self.events)
        try:
            self.assertEqual(default_service.cooldown_seconds, 900.0)
            self.assertTrue(default_service.timer.isActive())
        finally:
            default_service.stop()
            self.assertFalse(default_service.timer.isActive())

    # ==================== 9. tasks.example.json 与极端脏数据修复测试 ====================
    def test_09_example_json_and_corrupted_v1_migration(self):
        example_path = os.path.join(PROJECT_ROOT, "tasks.example.json")
        copied_example = os.path.join(self.temp_dir.name, "example_copy.json")
        shutil.copyfile(example_path, copied_example)

        example_dm = DataManager(data_file=copied_example)
        self.assertGreaterEqual(len(example_dm.get_active_tasks()), 3)
        self.assert_golden_invariant(example_dm)

        # 构造 v1 纯列表脏数据：撞号、缺失字段、倒挂、已完成却带 pin_all_first
        dirty_path = os.path.join(self.temp_dir.name, "dirty_v1.json")
        with open(dirty_path, "w", encoding="utf-8") as f:
            json.dump(
                [
                    {"id": "dup", "content": "A", "category_id": None, "order": 2, "all_order": 5},
                    {"id": "dup", "content": "B", "category_id": "default", "order": 0, "all_order": 5},
                    {"id": "c1", "content": "C", "category_id": "work", "order": 0, "all_order": 9, "pin_all_first": True},
                    {"id": "d1", "content": "D", "category_id": "note", "order": 0, "all_order": 1},
                    {"id": "done1", "content": "Done", "completed": True, "pin_all_first": True},
                ],
                f,
                ensure_ascii=False,
            )
        dirty_dm = DataManager(data_file=dirty_path)
        self.assertEqual(len(dirty_dm.tasks), 5)
        self.assertEqual(len({t["id"] for t in dirty_dm.tasks}), 5)
        self.assertFalse(dirty_dm.get_task_by_id("done1")["pinned"])
        self.assertTrue(dirty_dm.get_task_by_id("c1")["pinned"])
        self.assert_golden_invariant(dirty_dm)

    # ==================== 10. 300 步随机操作压力测试（每步强校验黄金不变量） ====================
    def test_10_randomized_300_ops_fuzz_golden_invariant(self):
        import random

        rng = random.Random(20261117)
        for step in range(300):
            op = rng.choice(
                [
                    "add",
                    "add",
                    "toggle_pin",
                    "double_click_sub",
                    "double_click_all",
                    "reorder_all",
                    "reorder_sub",
                    "move_cat_task",
                    "complete",
                    "restore",
                    "delete_perm",
                    "cat_add_or_del",
                    "cat_move",
                    "reload",
                ]
            )
            non_default_cats = [c["id"] for c in self.dm.get_categories() if c["id"] != "default"]
            active_tasks = self.dm.get_active_tasks("default")
            completed_tasks = [t for t in self.dm.tasks if t.get("completed", False)]

            if op == "add" or not active_tasks:
                cid = rng.choice(non_default_cats)
                pinned = rng.random() < 0.25
                self.dm.add_task(f"Task-{step}", category_id=cid, pinned=pinned)
            elif op == "toggle_pin":
                self.dm.toggle_pin_task(rng.choice(active_tasks)["id"])
            elif op == "double_click_sub":
                self.dm.move_task_to_top(rng.choice(active_tasks)["id"], pin_in_all_first=False)
            elif op == "double_click_all":
                self.dm.move_task_to_top(rng.choice(active_tasks)["id"], pin_in_all_first=True)
            elif op == "reorder_all":
                k = rng.randint(1, len(active_tasks))
                sample_ids = [t["id"] for t in rng.sample(active_tasks, k)]
                rng.shuffle(sample_ids)
                self.dm.reorder_tasks_in_view(sample_ids, "default")
            elif op == "reorder_sub":
                cid = rng.choice(non_default_cats)
                sub_tasks = self.dm.get_active_tasks(cid)
                if sub_tasks:
                    k = rng.randint(1, len(sub_tasks))
                    sample_ids = [t["id"] for t in rng.sample(sub_tasks, k)]
                    rng.shuffle(sample_ids)
                    self.dm.reorder_tasks_in_view(sample_ids, cid)
            elif op == "move_cat_task":
                self.dm.move_task_to_category(rng.choice(active_tasks)["id"], rng.choice(non_default_cats))
            elif op == "complete":
                self.dm.complete_task(rng.choice(active_tasks)["id"])
            elif op == "restore" and completed_tasks:
                self.dm.restore_task(rng.choice(completed_tasks)["id"])
            elif op == "delete_perm":
                self.dm.delete_permanently(rng.choice(self.dm.tasks)["id"])
            elif op == "cat_add_or_del":
                custom_cats = [
                    c["id"]
                    for c in self.dm.get_categories()
                    if c["id"] not in ("default", "todo", "note", "work", "life")
                ]
                if custom_cats and rng.random() < 0.5:
                    self.dm.delete_category(rng.choice(custom_cats))
                else:
                    self.dm.add_category(f"Custom-{step}")
            elif op == "cat_move":
                self.dm.move_category(rng.choice(non_default_cats), rng.choice([-1, 1]))
            elif op == "reload":
                self.dm = DataManager(events=self.events, data_file=self.data_file)

            self.assert_golden_invariant(self.dm)


if __name__ == "__main__":
    unittest.main()
