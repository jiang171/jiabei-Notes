import copy
import json
import os
import re
import uuid
from datetime import datetime, timedelta

from core.paths import BASE_DIR, DATA_FILE

# 默认分类：与暖棕主题拉开色相差异的分类强调色，无 Emoji 矢量标识
DEFAULT_CATEGORIES = [
    {"id": "default", "name": "全部", "type": "all", "color": "#596780", "icon": "memo"},
    {"id": "todo", "name": "待办", "type": "todo", "color": "#168568", "icon": "check"},
    {"id": "note", "name": "便签", "type": "note", "color": "#8054B8", "icon": "book"},
    {"id": "work", "name": "工作", "type": "work", "color": "#3478C3", "icon": "laptop"},
    {"id": "life", "name": "生活", "type": "life", "color": "#C04B78", "icon": "heart"},
]

BUILTIN_CATEGORY_IDS = tuple(c["id"] for c in DEFAULT_CATEGORIES)
DEFAULT_CATEGORY_MAP = {c["id"]: c for c in DEFAULT_CATEGORIES}

# 按色卡版本升级历史默认色，后续保留用户主动选色。
LEGACY_CATEGORY_COLORS = {
    "default": {"#4A90D9"},
    "todo": {"#B87333", "#FF6B6B"},
    "note": {"#A66A3F", "#4ECDC4"},
    "work": {"#6F4E37", "#9B59B6"},
    "life": {"#C28A45", "#F39C12"},
}

PREVIOUS_CATEGORY_COLORS = {
    "default": "#8B5A2B",
    "todo": "#527D70",
    "note": "#A57935",
    "work": "#5F7FA0",
    "life": "#A66578",
}

CATEGORY_PALETTE_VERSION = 2

VALID_SORT_MODES = ("manual", "due_date", "newest")

_EPOCH = datetime(1970, 1, 1)
_URL_PATTERN = re.compile(r"https?://[A-Za-z0-9\-._~:/?#\[\]@!$&'()*+,;=%]+")


def _is_int(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def parse_flexible_datetime(value: str | None) -> datetime | None:
    """兼容解析常见 ISO / 空格分隔 / 无秒日期时间字符串，统一返回无时区本地时间。"""
    if not value or not isinstance(value, str):
        return None
    text = value.strip()
    if not text:
        return None

    if text.endswith("Z"):
        text = text[:-1] + "+00:00"

    try:
        dt = datetime.fromisoformat(text)
        if dt.tzinfo is not None:
            dt = dt.astimezone().replace(tzinfo=None)
        return dt
    except ValueError:
        pass

    for fmt in (
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%d %H:%M",
        "%Y-%m-%d",
        "%Y/%m/%d %H:%M:%S",
        "%Y/%m/%d %H:%M",
        "%Y/%m/%d",
    ):
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            continue
    return None


def extract_first_url(text: str | None) -> str | None:
    """从文本中提取首个 http:// 或 https:// 链接，自动剥离句尾标点与不配对右括号。"""
    if not text or not isinstance(text, str):
        return None
    match = _URL_PATTERN.search(text)
    if not match:
        return None
    url = match.group(0).rstrip(".,;:!?'\"")
    while url.endswith(")") and url.count(")") > url.count("("):
        url = url[:-1].rstrip(".,;:!?'\"")
    while url.endswith("]") and url.count("]") > url.count("["):
        url = url[:-1].rstrip(".,;:!?'\"")
    return url if url not in ("http://", "https://") else None


class DataManager:
    def __init__(self, events=None, data_file=None):
        self.events = events
        self.data_file = data_file or DATA_FILE
        self.tasks: list[dict] = []
        self.categories: list[dict] = []
        self.settings: dict = {}
        self.load_tasks()

    # ==================== 持久化与历史数据迁移 ====================
    def load_tasks(self):
        loaded_from_disk = False
        if os.path.exists(self.data_file):
            try:
                with open(self.data_file, "r", encoding="utf-8-sig") as f:
                    data = json.load(f)
                loaded_from_disk = True
                if isinstance(data, list):
                    self.tasks = data
                    self.categories = [c.copy() for c in DEFAULT_CATEGORIES]
                    self.settings = {}
                elif isinstance(data, dict):
                    self.tasks = data.get("tasks", [])
                    self.categories = data.get("categories", [c.copy() for c in DEFAULT_CATEGORIES])
                    self.settings = data.get("settings", {})
                else:
                    self.tasks = []
                    self.categories = [c.copy() for c in DEFAULT_CATEGORIES]
                    self.settings = {}
            except (json.JSONDecodeError, OSError):
                self.tasks = []
                self.categories = [c.copy() for c in DEFAULT_CATEGORIES]
                self.settings = {}
        else:
            self.tasks = []
            self.categories = [c.copy() for c in DEFAULT_CATEGORIES]
            self.settings = {}

        if not isinstance(self.tasks, list):
            self.tasks = []
        if not isinstance(self.categories, list):
            self.categories = [c.copy() for c in DEFAULT_CATEGORIES]
        if not isinstance(self.settings, dict):
            self.settings = {}

        snapshot = copy.deepcopy((self.tasks, self.categories, self.settings)) if loaded_from_disk else None
        self._migrate_and_normalize()

        if loaded_from_disk and (self.tasks, self.categories, self.settings) != snapshot:
            self.save_tasks()

    def _migrate_and_normalize(self) -> None:
        """无损迁移旧版字段/色卡，并基于槽位重映射修复序号，确保黄金不变量成立。"""
        # 1. 归一化分类列表：确保内置分类完整、"default" 固定在第 0 位、升级旧版全棕配色并保留自定义分类
        palette_version = self.settings.get("category_palette_version")
        if not _is_int(palette_version):
            palette_version = 0
        upgrade_palette = palette_version < CATEGORY_PALETTE_VERSION
        seen_cat_ids: set[str] = set()
        cleaned_categories: list[dict] = []
        default_cat: dict | None = None

        for raw_cat in self.categories:
            if not isinstance(raw_cat, dict):
                continue
            cid = str(raw_cat.get("id") or "").strip()
            if not cid or cid in seen_cat_ids:
                continue
            seen_cat_ids.add(cid)

            cat = dict(raw_cat)
            if cid in DEFAULT_CATEGORY_MAP:
                tmpl = DEFAULT_CATEGORY_MAP[cid]
                cat.setdefault("name", tmpl["name"])
                cat.setdefault("type", tmpl["type"])
                cat["icon"] = tmpl["icon"]
                color_val = str(cat.get("color") or "").strip().upper()
                is_previous_default = color_val == PREVIOUS_CATEGORY_COLORS[cid]
                is_legacy_default = palette_version < 1 and color_val in LEGACY_CATEGORY_COLORS.get(cid, ())
                if not color_val or (upgrade_palette and (is_previous_default or is_legacy_default)):
                    cat["color"] = tmpl["color"]
            else:
                cat.setdefault("name", "未命名")
                cat.setdefault("type", "note")
                cat.setdefault("color", "#7A8B62")
                cat["icon"] = "tag"

            if cid == "default":
                default_cat = cat
            else:
                cleaned_categories.append(cat)

        if default_cat is None:
            default_cat = DEFAULT_CATEGORY_MAP["default"].copy()

        present_non_default = {c["id"] for c in cleaned_categories}
        for builtin in DEFAULT_CATEGORIES[1:]:
            if builtin["id"] not in present_non_default:
                cleaned_categories.append(builtin.copy())

        self.categories = [default_cat] + cleaned_categories
        if upgrade_palette:
            self.settings["category_palette_version"] = CATEGORY_PALETTE_VERSION
        valid_cat_ids = {c["id"] for c in self.categories if c["id"] != "default"}
        cat_rank = {c["id"]: idx for idx, c in enumerate(self.categories)}

        # 2. 归一化任务基础字段与旧版置顶标记
        normalized_tasks: list[dict] = []
        legacy_tails: dict[str, int] = {}
        seen_task_ids: set[str] = set()

        for task in self.tasks:
            if not isinstance(task, dict):
                continue
            tid = str(task.get("id") or "").strip()
            if not tid or tid in seen_task_ids:
                tid = str(uuid.uuid4())
            seen_task_ids.add(tid)
            task["id"] = tid

            task["content"] = str(task.get("content") or "")
            task.setdefault("due_date", None)
            task.setdefault("link", None)
            task.setdefault("image_path", None)
            task.setdefault("created_at", datetime.now().isoformat())

            completed = bool(task.get("completed", False))
            task["completed"] = completed
            if not completed:
                task["completed_at"] = None
            else:
                task.setdefault("completed_at", None)

            cid = task.get("category_id")
            if not cid or cid == "default" or cid not in valid_cat_ids:
                task["category_id"] = "note"

            if "pinned" in task and task["pinned"] is not None:
                pinned = bool(task["pinned"])
            else:
                pinned = bool(task.get("pin_all_first", False))
            if completed:
                pinned = False
            task["pinned"] = pinned

            legacy_tails[tid] = 1 if task.get("tail_in_all") else 0
            task.pop("pin_all_first", None)
            task.pop("tail_in_all", None)

            if completed:
                if not _is_int(task.get("order")):
                    task["order"] = 0
                if not _is_int(task.get("all_order")):
                    task["all_order"] = 0

            normalized_tasks.append(task)

        self.tasks = normalized_tasks

        # 3. 修复未完成任务的 order 与 all_order（按子分类现有 order 重排 + 槽位重映射修正倒挂）
        file_pos = {t["id"]: idx for idx, t in enumerate(self.tasks)}

        for pinned_val in (True, False):
            group = [
                t
                for t in self.tasks
                if not t.get("completed", False) and bool(t.get("pinned", False)) == pinned_val
            ]
            if not group:
                continue

            def _global_init_key(t: dict):
                tid = t["id"]
                cid = t["category_id"]
                ord_key = (0, t["order"]) if _is_int(t.get("order")) else (1, 0)
                if _is_int(t.get("all_order")):
                    return (
                        0,
                        t["all_order"],
                        cat_rank.get(cid, 10**9),
                        ord_key,
                        str(t.get("created_at") or ""),
                        file_pos[tid],
                    )
                return (
                    1,
                    legacy_tails.get(tid, 0),
                    cat_rank.get(cid, 10**9),
                    ord_key,
                    str(t.get("created_at") or ""),
                    file_pos[tid],
                )

            globally_sorted = sorted(group, key=_global_init_key)
            init_slot = {t["id"]: idx for idx, t in enumerate(globally_sorted)}

            by_cat: dict[str, list[dict]] = {}
            for t in globally_sorted:
                by_cat.setdefault(t["category_id"], []).append(t)

            remapped_global: list[dict | None] = [None] * len(globally_sorted)
            for cid, cat_tasks in by_cat.items():
                slots = sorted(init_slot[t["id"]] for t in cat_tasks)
                cat_sorted = sorted(
                    cat_tasks,
                    key=lambda t: (
                        0 if _is_int(t.get("order")) else 1,
                        t["order"] if _is_int(t.get("order")) else 0,
                        init_slot[t["id"]],
                        str(t.get("created_at") or ""),
                        file_pos[t["id"]],
                    ),
                )
                for slot_idx, task in zip(slots, cat_sorted):
                    remapped_global[slot_idx] = task

            final_list = [t for t in remapped_global if t is not None]
            self._assign_orders_for_partition(final_list)

    @staticmethod
    def _assign_orders_for_partition(ordered_partition: list[dict]) -> None:
        """根据全局同一 pinned 分区的有序列表，一次性赋连续 all_order 与各分类连续 order。"""
        cat_counters: dict[str, int] = {}
        for all_idx, task in enumerate(ordered_partition):
            task["all_order"] = all_idx
            cid = task.get("category_id") or "note"
            cat_idx = cat_counters.get(cid, 0)
            task["order"] = cat_idx
            cat_counters[cid] = cat_idx + 1

    def _get_partition_lists(self, exclude_task_id: str | None = None) -> tuple[list[dict], list[dict]]:
        """返回按 all_order 升序排列的 (pinned_list, unpinned_list) 两个未完成任务分区列表。"""
        pinned_list: list[dict] = []
        unpinned_list: list[dict] = []
        for t in self.tasks:
            if t.get("completed", False) or t.get("id") == exclude_task_id:
                continue
            if t.get("pinned", False):
                pinned_list.append(t)
            else:
                unpinned_list.append(t)

        pinned_list.sort(key=lambda t: t.get("all_order", 0) if _is_int(t.get("all_order")) else 10**9)
        unpinned_list.sort(key=lambda t: t.get("all_order", 0) if _is_int(t.get("all_order")) else 10**9)
        return pinned_list, unpinned_list

    def _renormalize_active_orders(self) -> None:
        pinned_list, unpinned_list = self._get_partition_lists()
        self._assign_orders_for_partition(pinned_list)
        self._assign_orders_for_partition(unpinned_list)

    def save_tasks(self):
        data = {
            "tasks": self.tasks,
            "categories": self.categories,
            "settings": self.settings,
        }
        parent_dir = os.path.dirname(os.path.abspath(self.data_file))
        if parent_dir:
            os.makedirs(parent_dir, exist_ok=True)
        tmp_path = self.data_file + ".tmp"
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_path, self.data_file)

    # ==================== 设置与排序模式管理 ====================
    def get_setting(self, key, default=None):
        return self.settings.get(key, default)

    def set_setting(self, key, value):
        self.settings[key] = value
        try:
            self.save_tasks()
            if self.events:
                self.events.setting_changed.emit(key, value)
            return True
        except OSError as e:
            print(f"Error saving setting {key}: {e}")
            return False

    def get_sort_mode(self) -> str:
        mode = self.settings.get("sort_mode", "manual")
        return mode if mode in VALID_SORT_MODES else "manual"

    def set_sort_mode(self, mode: str) -> bool:
        if mode not in VALID_SORT_MODES:
            return False
        return self.set_setting("sort_mode", mode)

    # ==================== 分类管理 ====================
    def get_categories(self) -> list[dict]:
        return self.categories

    def get_category_by_id(self, category_id: str) -> dict | None:
        for category in self.categories:
            if category["id"] == category_id:
                return category
        return None

    def get_category_counts(self) -> dict[str, int]:
        counts = {c["id"]: 0 for c in self.categories}
        counts.setdefault("default", 0)
        for task in self.tasks:
            if task.get("completed", False):
                continue
            counts["default"] += 1
            cid = task.get("category_id")
            if cid and cid != "default":
                counts[cid] = counts.get(cid, 0) + 1
        return counts

    def add_category(self, name: str, type_name: str = "note", color: str = "#596780", icon: str = "tag") -> dict:
        category = {
            "id": str(uuid.uuid4()),
            "name": name,
            "type": type_name,
            "color": color,
            "icon": icon,
        }
        self.categories.append(category)
        self.save_tasks()
        if self.events:
            self.events.categories_changed.emit()
        return category

    def update_category(self, category_id: str, **kwargs) -> bool:
        for category in self.categories:
            if category["id"] == category_id:
                for key, value in kwargs.items():
                    if key != "id" and key in category:
                        category[key] = value
                self.save_tasks()
                if self.events:
                    self.events.categories_changed.emit()
                return True
        return False

    def move_category(self, category_id: str, direction: int) -> bool:
        """移动侧边栏分类顺序：direction 为 -1（上移）或 +1（下移），'default' 永远固定在索引 0。"""
        if not category_id or category_id == "default" or direction == 0:
            return False
        step = -1 if direction < 0 else 1

        idx = -1
        for i, cat in enumerate(self.categories):
            if cat["id"] == category_id:
                idx = i
                break
        if idx <= 0:
            return False

        new_idx = idx + step
        if new_idx < 1 or new_idx >= len(self.categories):
            return False

        self.categories[idx], self.categories[new_idx] = self.categories[new_idx], self.categories[idx]
        self.save_tasks()
        if self.events:
            self.events.categories_changed.emit()
        return True

    def delete_category(self, category_id: str) -> bool:
        """删除自定义分类，将其下未完成任务平滑追加到 'note' 末尾并重新归一化序号。"""
        if category_id in BUILTIN_CATEGORY_IDS:
            return False
        original_len = len(self.categories)
        self.categories = [c for c in self.categories if c["id"] != category_id]
        if len(self.categories) == original_len:
            return False

        # 已完成任务直接归入 note
        for task in self.tasks:
            if task.get("completed", False) and task.get("category_id") == category_id:
                task["category_id"] = "note"

        # 未完成任务：在各自 pinned 分区内，平滑追加到 note 原有任务末尾，利用合并槽位保持黄金不变量
        pinned_list, unpinned_list = self._get_partition_lists()
        for part_list in (pinned_list, unpinned_list):
            note_tasks = [t for t in part_list if t.get("category_id") == "note"]
            moved_tasks = [t for t in part_list if t.get("category_id") == category_id]
            if moved_tasks:
                combined_ids = {t["id"] for t in note_tasks} | {t["id"] for t in moved_tasks}
                slot_indices = [i for i, t in enumerate(part_list) if t["id"] in combined_ids]
                for t in moved_tasks:
                    t["category_id"] = "note"
                merged = note_tasks + moved_tasks
                for slot_idx, task in zip(slot_indices, merged):
                    part_list[slot_idx] = task
            self._assign_orders_for_partition(part_list)

        self.save_tasks()
        if self.events:
            self.events.categories_changed.emit()
        return True

    # ==================== 任务管理与置顶/排序核心引擎 ====================
    def get_task_by_id(self, task_id: str) -> dict | None:
        for task in self.tasks:
            if task.get("id") == task_id:
                return task
        return None

    def add_task(
        self,
        content: str,
        due_date: str | None = None,
        link: str | None = None,
        image_path: str | None = None,
        category_id: str = "todo",
        pinned: bool = False,
        **_legacy_kwargs,
    ) -> dict:
        valid_cat_ids = {c["id"] for c in self.categories if c["id"] != "default"}
        if not category_id or category_id == "default" or category_id not in valid_cat_ids:
            category_id = "todo" if "todo" in valid_cat_ids else "note"

        resolved_link = link.strip() if isinstance(link, str) and link.strip() else None
        if resolved_link is None:
            resolved_link = extract_first_url(content)

        pinned = bool(pinned)
        task = {
            "id": str(uuid.uuid4()),
            "content": content,
            "due_date": due_date,
            "link": resolved_link,
            "image_path": image_path,
            "category_id": category_id,
            "completed": False,
            "completed_at": None,
            "created_at": datetime.now().isoformat(),
            "pinned": pinned,
            "order": 0,
            "all_order": 0,
        }

        pinned_list, unpinned_list = self._get_partition_lists()
        if pinned:
            pinned_list.insert(0, task)
            self._assign_orders_for_partition(pinned_list)
        else:
            unpinned_list.insert(0, task)
            self._assign_orders_for_partition(unpinned_list)

        self.tasks.insert(0, task)
        self.save_tasks()
        if self.events:
            self.events.task_created.emit(task)
        return task

    def set_task_pinned(self, task_id: str, pinned: bool) -> bool:
        target = self.get_task_by_id(task_id)
        if not target or target.get("completed", False):
            return False

        target_pinned = bool(pinned)
        pinned_list, unpinned_list = self._get_partition_lists(exclude_task_id=task_id)
        target["pinned"] = target_pinned

        if target_pinned:
            pinned_list.insert(0, target)
        else:
            unpinned_list.insert(0, target)

        self._assign_orders_for_partition(pinned_list)
        self._assign_orders_for_partition(unpinned_list)

        self.save_tasks()
        if self.events:
            self.events.tasks_reordered.emit()
        return True

    def toggle_pin_task(self, task_id: str) -> bool:
        target = self.get_task_by_id(task_id)
        if not target or target.get("completed", False):
            return False
        return self.set_task_pinned(task_id, not bool(target.get("pinned", False)))

    def move_task_to_top(self, task_id: str, pin_in_all_first: bool = False) -> bool:
        """
        兼容并增强双击卡片交互：
        - 在「全部」视图双击或 pin_in_all_first=True：直接切换置顶状态 (toggle_pin_task)。
        - 在子分类视图双击 (pin_in_all_first=False)：
          * 若已置顶 -> 取消置顶；
          * 若未置顶且已在子分类非置顶区第 0 位 -> 升级为置顶 (pinned=True)；
          * 若未置顶且不在第 0 位 -> 移至本分类非置顶区第 0 位并通过槽位同步更新 all_order。
        """
        target = self.get_task_by_id(task_id)
        if not target or target.get("completed", False):
            return False

        if pin_in_all_first:
            return self.toggle_pin_task(task_id)

        if target.get("pinned", False):
            return self.set_task_pinned(task_id, False)

        cid = target.get("category_id") or "todo"
        _, unpinned_list = self._get_partition_lists()
        cat_unpinned = [t for t in unpinned_list if t.get("category_id") == cid]
        if not cat_unpinned or cat_unpinned[0]["id"] == task_id:
            return self.set_task_pinned(task_id, True)

        new_cat_order_ids = [task_id] + [t["id"] for t in cat_unpinned if t["id"] != task_id]
        return self.reorder_tasks_in_view(new_cat_order_ids, view_category_id=cid)

    def reorder_tasks_in_view(self, ordered_task_ids: list[str], view_category_id: str = "default") -> bool:
        """
        在「全部」或子分类视图下拖拽重排（支持搜索子集局部槽位替换与置顶边界保护）：
        - 同属 pinned=True 与 pinned=False 分组内分别按传入相对顺序做原槽位替换；
        - 未出现在 ordered_task_ids 中的任务保持原槽位不变；
        - 重写连续 all_order 与各分类连续 order，严格保证黄金不变量。
        """
        if not ordered_task_ids:
            return False

        seen: set[str] = set()
        dedup_ids: list[str] = []
        for tid in ordered_task_ids:
            if isinstance(tid, str) and tid not in seen:
                seen.add(tid)
                dedup_ids.append(tid)

        is_all_view = view_category_id is None or view_category_id == "" or view_category_id == "default"
        active_by_id = {
            t["id"]: t for t in self.tasks if not t.get("completed", False) and "id" in t
        }

        if is_all_view:
            valid_ids = [tid for tid in dedup_ids if tid in active_by_id]
        else:
            valid_ids = [
                tid
                for tid in dedup_ids
                if tid in active_by_id and active_by_id[tid].get("category_id") == view_category_id
            ]

        if not valid_ids:
            return False

        pinned_list, unpinned_list = self._get_partition_lists()

        for pinned_val, part_list in ((True, pinned_list), (False, unpinned_list)):
            subset_ids = [
                tid for tid in valid_ids if bool(active_by_id[tid].get("pinned", False)) == pinned_val
            ]
            if len(subset_ids) >= 2:
                subset_set = set(subset_ids)
                slot_indices = [idx for idx, t in enumerate(part_list) if t["id"] in subset_set]
                for slot_idx, tid in zip(slot_indices, subset_ids):
                    part_list[slot_idx] = active_by_id[tid]
            self._assign_orders_for_partition(part_list)

        self.save_tasks()
        if self.events:
            self.events.tasks_reordered.emit()
        return True

    def reorder_tasks(self, task_ids: list[str], _category_id: str | None = None) -> bool:
        """向后兼容旧版重排接口，委托给双视图槽位同步引擎。"""
        return self.reorder_tasks_in_view(task_ids, view_category_id=_category_id or "default")

    def move_task_to_category(self, task_id: str, new_category_id: str) -> bool:
        """将任务跨分类移入目标分类对应 pinned 分区的首位，重算连续序号并发出 task_updated。"""
        if not new_category_id or new_category_id == "default":
            return False
        valid_cat_ids = {c["id"] for c in self.categories if c["id"] != "default"}
        if new_category_id not in valid_cat_ids:
            return False

        target = self.get_task_by_id(task_id)
        if not target:
            return False

        if target.get("completed", False):
            target["category_id"] = new_category_id
            self.save_tasks()
            if self.events:
                self.events.task_updated.emit(target)
            return True

        pinned_list, unpinned_list = self._get_partition_lists(exclude_task_id=task_id)
        target["category_id"] = new_category_id
        if target.get("pinned", False):
            pinned_list.insert(0, target)
        else:
            unpinned_list.insert(0, target)

        self._assign_orders_for_partition(pinned_list)
        self._assign_orders_for_partition(unpinned_list)

        self.save_tasks()
        if self.events:
            self.events.task_updated.emit(target)
        return True

    def get_active_tasks(
        self,
        category_id: str | None = None,
        search_query: str = "",
        sort_mode: str | None = None,
    ) -> list[dict]:
        active = [t for t in self.tasks if not t.get("completed", False)]

        is_all_view = category_id is None or category_id == "" or category_id == "default"
        if not is_all_view:
            active = [t for t in active if t.get("category_id") == category_id]

        query = (search_query or "").strip().lower()
        if query:
            cat_names = {c["id"]: str(c.get("name") or "").lower() for c in self.categories}
            active = [
                t
                for t in active
                if query in str(t.get("content") or "").lower()
                or query in cat_names.get(t.get("category_id") or "", "")
            ]

        effective_mode = sort_mode if sort_mode in VALID_SORT_MODES else self.get_sort_mode()

        def _manual_rank(task: dict) -> int:
            key = "all_order" if is_all_view else "order"
            val = task.get(key)
            return val if _is_int(val) else 10**9

        def _sort_key(task: dict):
            pin_rank = 0 if task.get("pinned", False) else 1
            m_rank = _manual_rank(task)

            if effective_mode == "due_date":
                due_dt = parse_flexible_datetime(task.get("due_date"))
                if due_dt is not None:
                    return (pin_rank, 0, (due_dt - _EPOCH).total_seconds(), m_rank)
                return (pin_rank, 1, float("inf"), m_rank)

            if effective_mode == "newest":
                created_dt = parse_flexible_datetime(task.get("created_at"))
                created_sec = (created_dt - _EPOCH).total_seconds() if created_dt is not None else float("-inf")
                return (pin_rank, -created_sec, m_rank)

            return (pin_rank, m_rank)

        active.sort(key=_sort_key)
        return active

    def _are_all_partitions_consistent(self) -> bool:
        """检查全局及所有分类的 (category_id, pinned) 序号是否完全连续且无倒挂。"""
        active = [t for t in self.tasks if not t.get("completed", False)]
        for pinned_val in (True, False):
            part = [t for t in active if bool(t.get("pinned", False)) == pinned_val]
            if any(not _is_int(t.get("order")) or not _is_int(t.get("all_order")) for t in part):
                return False
            by_all = sorted(part, key=lambda t: t["all_order"])
            if [t["all_order"] for t in by_all] != list(range(len(by_all))):
                return False
            seen_per_cat: dict[str, int] = {}
            for t in by_all:
                cid = t.get("category_id") or "note"
                expected_ord = seen_per_cat.get(cid, 0)
                if t["order"] != expected_ord:
                    return False
                seen_per_cat[cid] = expected_ord + 1
        return True

    def update_task(self, task_id: str, **kwargs) -> bool:
        target = self.get_task_by_id(task_id)
        if not target:
            return False

        valid_cat_ids = {c["id"] for c in self.categories if c["id"] != "default"}
        new_cat = kwargs.pop("category_id", None)
        new_pinned = kwargs.pop("pinned", None)
        kwargs.pop("pin_all_first", None)
        kwargs.pop("tail_in_all", None)

        for key, value in kwargs.items():
            if key != "id":
                target[key] = value

        if "content" in kwargs and "link" not in kwargs and not target.get("link"):
            extracted = extract_first_url(target.get("content"))
            if extracted:
                target["link"] = extracted

        current_pinned = bool(target.get("pinned", False))
        partitions_valid = self._are_all_partitions_consistent()
        cat_changed = False
        if new_cat and new_cat != "default" and new_cat in valid_cat_ids:
            if new_cat != target.get("category_id"):
                target["category_id"] = new_cat
                cat_changed = True
            elif not target.get("completed", False) and not partitions_valid:
                # 兼容调用方先就地修改 task["category_id"] 再调用 update_task 的场景
                cat_changed = True

        pin_changed = False
        if new_pinned is not None and not target.get("completed", False):
            desired_pin = bool(new_pinned)
            if desired_pin != current_pinned:
                target["pinned"] = desired_pin
                pin_changed = True
            elif not partitions_valid:
                pin_changed = True

        if not target.get("completed", False):
            if cat_changed or pin_changed:
                pinned_list, unpinned_list = self._get_partition_lists(exclude_task_id=task_id)
                if target.get("pinned", False):
                    pinned_list.insert(0, target)
                else:
                    unpinned_list.insert(0, target)
                self._assign_orders_for_partition(pinned_list)
                self._assign_orders_for_partition(unpinned_list)
            else:
                self._renormalize_active_orders()

        self.save_tasks()
        if self.events:
            self.events.task_updated.emit(target)
        return True

    # ==================== 完成与回收站管理 ====================
    def complete_task(self, task_id: str) -> bool:
        target = self.get_task_by_id(task_id)
        if not target:
            return False

        target["completed"] = True
        target["completed_at"] = datetime.now().isoformat()
        target["pinned"] = False
        target.pop("pin_all_first", None)
        target.pop("tail_in_all", None)

        self._renormalize_active_orders()
        self.save_tasks()
        if self.events:
            self.events.task_completed.emit(target)
        return True

    def restore_task(self, task_id: str) -> bool:
        """从回收站恢复任务：若原分类不存在则归入 'note'，头插到非置顶区首位并重算连续序号。"""
        target = self.get_task_by_id(task_id)
        if not target or not target.get("completed", False):
            return False

        valid_cat_ids = {c["id"] for c in self.categories if c["id"] != "default"}
        if target.get("category_id") not in valid_cat_ids:
            target["category_id"] = "note"

        pinned_list, unpinned_list = self._get_partition_lists(exclude_task_id=task_id)
        target["completed"] = False
        target["completed_at"] = None
        target["pinned"] = False

        unpinned_list.insert(0, target)
        self._assign_orders_for_partition(pinned_list)
        self._assign_orders_for_partition(unpinned_list)

        self.save_tasks()
        if self.events:
            self.events.task_restored.emit(target)
        return True

    def get_recycle_bin_tasks(self) -> list[dict]:
        """清理超过 24 小时的已完成任务后，按 completed_at 倒序（最新完成在最前）返回。"""
        now = datetime.now()
        valid_completed: list[dict] = []
        kept_tasks: list[dict] = []
        needs_save = False

        for task in self.tasks:
            if not task.get("completed", False):
                kept_tasks.append(task)
                continue

            completed_at_dt = parse_flexible_datetime(task.get("completed_at"))
            if completed_at_dt is None:
                task["completed_at"] = now.isoformat()
                completed_at_dt = now
                needs_save = True

            if now - completed_at_dt < timedelta(hours=24):
                valid_completed.append(task)
                kept_tasks.append(task)
            else:
                needs_save = True

        if needs_save:
            self.tasks = kept_tasks
            self.save_tasks()

        valid_completed.sort(
            key=lambda t: (
                (parse_flexible_datetime(t.get("completed_at")) - _EPOCH).total_seconds()
                if parse_flexible_datetime(t.get("completed_at")) is not None
                else float("-inf")
            ),
            reverse=True,
        )
        return valid_completed

    def delete_permanently(self, task_id: str) -> bool:
        target = self.get_task_by_id(task_id)
        if not target:
            return False
        was_active = not target.get("completed", False)
        self.tasks = [t for t in self.tasks if t.get("id") != task_id]
        if was_active:
            self._renormalize_active_orders()
        self.save_tasks()
        if self.events:
            self.events.task_deleted.emit(task_id)
        return True

    def clear_recycle_bin(self) -> int:
        """一键永久清空所有 completed=True 的回收站任务，保存并发出 task_deleted 信号，返回清理条数。"""
        removed_ids = [t["id"] for t in self.tasks if t.get("completed", False) and "id" in t]
        if not removed_ids:
            return 0

        self.tasks = [t for t in self.tasks if not t.get("completed", False)]
        self.save_tasks()
        if self.events:
            for tid in removed_ids:
                self.events.task_deleted.emit(tid)
        return len(removed_ids)
