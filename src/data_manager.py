import json
import os
import sys
import uuid
from datetime import datetime, timedelta

# 处理 PyInstaller 打包后的路径问题
if getattr(sys, 'frozen', False):
    # 打包后的 exe 环境，数据文件在 exe 同目录下
    BASE_DIR = os.path.dirname(sys.executable)
else:
    # 普通 Python 环境
    BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

DATA_FILE = os.path.join(BASE_DIR, "tasks.json")

# 默认分类
DEFAULT_CATEGORIES = [
    {"id": "default", "name": "全部", "type": "all", "color": "#8B5A2B", "icon": "📋"},
    {"id": "todo", "name": "待办", "type": "todo", "color": "#B87333", "icon": "☑️"},
    {"id": "note", "name": "便签", "type": "note", "color": "#A66A3F", "icon": "📝"},
    {"id": "work", "name": "工作", "type": "work", "color": "#6F4E37", "icon": "💼"},
    {"id": "life", "name": "生活", "type": "life", "color": "#C28A45", "icon": "🏠"},
]

class DataManager:
    def __init__(self):
        self.tasks = []
        self.categories = []
        self.settings = {}
        self.load_tasks()

    def load_tasks(self):
        if os.path.exists(DATA_FILE):
            try:
                with open(DATA_FILE, "r", encoding="utf-8-sig") as f:
                    data = json.load(f)
                    # 兼容旧版本数据格式
                    if isinstance(data, list):
                        self.tasks = data
                        self.categories = DEFAULT_CATEGORIES.copy()
                        self.settings = {}
                    else:
                        self.tasks = data.get("tasks", [])
                        self.categories = data.get("categories", DEFAULT_CATEGORIES)
                        self.settings = data.get("settings", {})
            except json.JSONDecodeError:
                self.tasks = []
                self.categories = DEFAULT_CATEGORIES.copy()
                self.settings = {}
        else:
            self.tasks = []
            self.categories = DEFAULT_CATEGORIES.copy()
            self.settings = {}
        
        # 确保分类存在
        if not self.categories:
            self.categories = DEFAULT_CATEGORIES.copy()
        
        # 为旧任务添加默认分类
        needs_save = False
        for task in self.tasks:
            if 'category_id' not in task or task['category_id'] is None:
                task['category_id'] = 'note'
                needs_save = True
        
        if needs_save:
            self.save_tasks()

    def save_tasks(self):
        data = {
            "tasks": self.tasks,
            "categories": self.categories,
            "settings": self.settings
        }
        tmp_path = DATA_FILE + ".tmp"
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_path, DATA_FILE)

    # ==================== 设置管理 ====================
    def get_setting(self, key, default=None):
        return self.settings.get(key, default)

    def set_setting(self, key, value):
        self.settings[key] = value
        try:
            self.save_tasks()
            return True
        except OSError as e:
            print(f"Error saving setting {key}: {e}")
            return False

    # ==================== 分类管理 ====================
    def get_categories(self):
        return self.categories

    def add_category(self, name, type_name="note", color="#A66A3F", icon="📝"):
        category = {
            "id": str(uuid.uuid4()),
            "name": name,
            "type": type_name,
            "color": color,
            "icon": icon
        }
        self.categories.append(category)
        self.save_tasks()
        return category

    def update_category(self, category_id, **kwargs):
        for category in self.categories:
            if category["id"] == category_id:
                for key, value in kwargs.items():
                    if key in category:
                        category[key] = value
                self.save_tasks()
                return True
        return False

    def delete_category(self, category_id):
        # 不能删除默认分类
        if category_id in ["default", "todo", "note", "work", "life"]:
            return False
        original_len = len(self.categories)
        self.categories = [c for c in self.categories if c["id"] != category_id]
        if len(self.categories) != original_len:
            # 将该分类下的任务移到默认分类
            for task in self.tasks:
                if task.get("category_id") == category_id:
                    task["category_id"] = "note"
            self.save_tasks()
            return True
        return False

    # ==================== 任务管理 ====================
    def add_task(self, content, due_date=None, link=None, image_path=None, category_id="todo", tail_in_all=False):
        # 获取当前分类下的最大 order 值，新任务排在该分类列表末尾
        max_order = -1
        for task in self.tasks:
            if task.get("category_id") == category_id and not task.get("completed"):
                if task.get("order", 0) > max_order:
                    max_order = task.get("order", 0)
        
        task = {
            "id": str(uuid.uuid4()),
            "content": content,
            "due_date": due_date,
            "link": link,
            "image_path": image_path,
            "category_id": category_id,
            "completed": False,
            "completed_at": None,
            "created_at": datetime.now().isoformat(),
            "order": max_order + 1,
            # 在子分类标签下新建时置 True，「全部」视图中排在未标记项之后
            "tail_in_all": bool(tail_in_all),
        }
        existing_all_orders = [t.get("all_order") for t in self.tasks if isinstance(t.get("all_order"), int)]
        task["all_order"] = (max(existing_all_orders) + 1) if existing_all_orders else None
        self.tasks.append(task)
        self.save_tasks()
        return task

    def complete_task(self, task_id):
        for task in self.tasks:
            if task["id"] == task_id:
                task["completed"] = True
                task["completed_at"] = datetime.now().isoformat()
                task["pin_all_first"] = False
                self.save_tasks()
                return True
        return False

    def get_active_tasks(self, category_id=None):
        active = [t for t in self.tasks if not t.get("completed", False)]
        
        # 按分类过滤
        if category_id and category_id != "default":
            active = [t for t in active if t.get("category_id") == category_id]
        
        # 「全部」：先排非 tail_in_all，再排其它标签下新建的项（同组内按 order / 创建时间）
        is_all_view = category_id is None or category_id == "default"

        # 「全部」：按侧边栏分类顺序分块，块内按 order；仅改某一分类的 order 时不影响其它分类
        cat_rank = {c["id"]: i for i, c in enumerate(self.categories)} if is_all_view else {}

        def sort_key(task):
            if is_all_view:
                # 「全部」里被置顶的那一条：整表第一行（同时已在其分类内置为 order 最小）
                if task.get("pin_all_first"):
                    return (-1, 0, 0, 0, task.get("created_at", ""))
                all_order = task.get("all_order")
                if isinstance(all_order, int):
                    return (0, 0, 0, 0, all_order)
                tail = 1 if task.get("tail_in_all") else 0
                cid = task.get("category_id") or "todo"
                rank = cat_rank.get(cid, 10**9)
                order = task.get("order")
                if order is not None:
                    return (0, tail, rank, 0, order, task.get("created_at", ""))
                return (0, tail, rank, 1, task.get("created_at", ""))
            order = task.get("order")
            if order is not None:
                return (0, order)
            return (1, task.get("created_at", ""))
        
        active.sort(key=sort_key)
        return active
    
    def move_task_to_top(self, task_id, pin_in_all_first=False):
        """
        将任务排到所属分类未完成任务的第一位；只重写该分类内的 order，其它分类的 order 不动。

        pin_in_all_first=True（当前在「全部」标签页置顶）：该条在「全部」列表中为整表第一行，
        且在其对应分类标签里也是第一条。        pin_in_all_first=False（在某一分类标签页置顶）：
        仅重排该分类，并清除「全部」全局置顶标记。
        若置顶前本条在「全部」属置底区（tail_in_all），原分类第一条会继承该标记，实现与主区那条互换位置。
        """
        target = None
        for t in self.tasks:
            if t.get("id") == task_id:
                target = t
                break
        if not target or target.get("completed"):
            return False
        cat = target.get("category_id") or "todo"
        ordered = self.get_active_tasks(cat)
        task_ids = [t["id"] for t in ordered]
        if task_id not in task_ids:
            return False
        idx = task_ids.index(task_id)
        # 置顶前：原分类列表的第一条（与「全部」里该分类主区/尾区的分工有关）
        prev_head = ordered[0] if idx > 0 else None
        old_tail_moved = bool(target.get("tail_in_all"))

        if idx > 0:
            task_ids.pop(idx)
            task_ids.insert(0, task_id)
            for i, tid in enumerate(task_ids):
                for task in self.tasks:
                    if task["id"] == tid:
                        task["order"] = i
                        break

        # 移到分类内第一条：本条进入「全部」主序；从子标签置顶时，原第一条继承本条原先的 tail 标记
        target["tail_in_all"] = False

        if pin_in_all_first:
            # 「全部/便签」联动置顶：仅把目标前移到「全部」首位，其余保持当前「全部」相对顺序
            active_all = self.get_active_tasks("default")
            all_ids = [t["id"] for t in active_all]
            if task_id in all_ids:
                all_ids = [tid for tid in all_ids if tid != task_id]
                all_ids.insert(0, task_id)
                id_to_rank = {tid: i for i, tid in enumerate(all_ids)}
                for t in self.tasks:
                    tid = t.get("id")
                    if tid in id_to_rank:
                        t["all_order"] = id_to_rank[tid]

            changed = idx > 0 or old_tail_moved
            for t in self.tasks:
                should_pin = t.get("id") == task_id
                if bool(t.get("pin_all_first")) != should_pin:
                    changed = True
                t["pin_all_first"] = should_pin
            if changed:
                self.save_tasks()
                return True
            return False

        if (
            idx > 0
            and prev_head is not None
            and prev_head.get("id") != task_id
        ):
            prev_head["tail_in_all"] = old_tail_moved

        had_any_pin = any(t.get("pin_all_first") for t in self.tasks)
        for t in self.tasks:
            t["pin_all_first"] = False

        if idx > 0 or had_any_pin or old_tail_moved:
            self.save_tasks()
            return True
        return False

    def reorder_tasks(self, task_ids, _category_id=None):
        """按 task_ids 顺序写入 order（通常为同一分类下的列表）。"""
        for i, task_id in enumerate(task_ids):
            for task in self.tasks:
                if task["id"] == task_id:
                    task["order"] = i
                    break
        self.save_tasks()
    
    def get_category_by_id(self, category_id):
        for category in self.categories:
            if category["id"] == category_id:
                return category
        return None

    def get_recycle_bin_tasks(self):
        # 先加载最新的
        self.load_tasks()
        completed = [t for t in self.tasks if t.get("completed", False)]
        
        # 清理超过24小时的
        now = datetime.now()
        valid_completed = []
        needs_save = False
        
        all_kept_tasks = [t for t in self.tasks if not t.get("completed", False)]

        for t in completed:
            if t.get("completed_at"):
                completed_at = datetime.fromisoformat(t["completed_at"])
                if now - completed_at < timedelta(hours=24):
                    valid_completed.append(t)
                    all_kept_tasks.append(t)
                else:
                    needs_save = True
            else:
                # 如果没有 completed_at，默认为现在完成
                t["completed_at"] = now.isoformat()
                valid_completed.append(t)
                all_kept_tasks.append(t)
                needs_save = True
        
        if needs_save:
            self.tasks = all_kept_tasks
            self.save_tasks()
            
        return valid_completed
    
    def update_task(self, task_id, **kwargs):
        for task in self.tasks:
            if task["id"] == task_id:
                for key, value in kwargs.items():
                    task[key] = value
                self.save_tasks()
                return True
        return False

    def delete_permanently(self, task_id):
        original_len = len(self.tasks)
        self.tasks = [t for t in self.tasks if t["id"] != task_id]
        if len(self.tasks) != original_len:
            self.save_tasks()
            return True
        return False
