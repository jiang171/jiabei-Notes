"""桌宠角色包协议、好感度等级体系、成就徽章定义与时间问候模型。"""
from dataclasses import dataclass, field
from datetime import date, datetime
import json
import os
import random

from core.paths import get_pet_search_roots


@dataclass
class PetPackageInfo:
    mode_id: str                # 设置存储标识，兼容旧版 "codex_pet"、"jiabei" 以及新版 "lu-siyu-moe"
    display_name: str           # UI 显示名称
    kind: str                   # "badge" | "spritesheet" | "moe_illust"
    root_dir: str = ""
    spritesheet_path: str = ""
    manifest_path: str = ""
    manifest_data: dict = field(default_factory=dict)


@dataclass(frozen=True)
class LevelInfo:
    level: int
    title: str
    affection: int
    floor_affection: int
    next_affection: int | None
    progress_ratio: float

    @property
    def badge_text(self) -> str:
        return f"Lv.{self.level} {self.title}"


@dataclass(frozen=True)
class AchievementDef:
    id: str
    title: str
    desc: str
    icon: str


LEVEL_THRESHOLDS: list[tuple[int, str, int]] = [
    (1, "初识书友", 0),
    (2, "桌角常客", 30),
    (3, "默契搭档", 100),
    (4, "灵感知己", 250),
    (5, "专属守护", 500),
]

ACHIEVEMENTS: list[AchievementDef] = [
    AchievementDef("first_meet", "初见思妤", "初次在桌面书角与陆思妤相遇", "sparkle"),
    AchievementDef("first_pat", "温暖摸头", "第一次轻抚思妤的脑袋", "heart"),
    AchievementDef("pat_10", "揉乱发丝", "累计摸头互动达到 10 次", "heart"),
    AchievementDef("first_feed", "栗子甜香", "第一次投喂思妤最爱的栗子蛋糕", "coffee"),
    AchievementDef("feed_10", "专属投喂官", "累计投喂下午茶甜点达到 10 次", "coffee"),
    AchievementDef("task_1", "第一张勾掉的便签", "思妤见证你完成第 1 项备忘录任务", "check"),
    AchievementDef("task_10", "行动派达人", "思妤见证你累计完成 10 项备忘录任务", "award"),
    AchievementDef("focus_1", "并肩专注", "与思妤一起完成第 1 个专注番茄钟", "clock"),
    AchievementDef("focus_5", "心流时光", "累计完成 5 个专注番茄钟", "laptop"),
    AchievementDef("night_owl", "深夜守候", "在深夜时分依然有思妤静静陪伴桌角", "moon"),
    AchievementDef("level_3", "默契搭档", "好感度达到 100，晋升至 Lv.3 默契搭档", "book"),
    AchievementDef("level_5", "专属守护", "好感度达到 500，达成满级专属守护羁绊", "crown"),
]

ACHIEVEMENT_MAP: dict[str, AchievementDef] = {item.id: item for item in ACHIEVEMENTS}

TIME_GREETINGS: dict[str, list[str]] = {
    "morning": [
        "早安呀，新的一天开始啦，把今天最重要的事记在备忘录里吧～",
        "早上好～思妤已经整理好小本本，今天也一起元气满满哦！",
        "晨光真好呀，喝杯温水开启今天的计划吧～",
    ],
    "noon": [
        "午安，忙了一上午辛苦啦，记得按时吃午饭、小憩片刻哦～",
        "中午好呀！先放下手头的活歇一歇，下午才更有精神呢～",
        "叮～午间休息时间！吃饱饭再继续推进待办吧～",
    ],
    "afternoon": [
        "下午好，来杯暖茶配块栗子蛋糕吧，剩下的待办我们慢慢清掉～",
        "午后容易犯困的话，伸个懒腰，我陪你把小目标一个个勾掉！",
        "下午茶时光到啦～看看备忘录，今天进度很稳哦！",
    ],
    "evening": [
        "晚上好，今天的计划完成得怎么样啦？随时交给我整理吧～",
        "夜幕降临啦，辛苦一天的你超棒的，剩下的收尾工作有我陪着呢～",
        "晚上好呀～有明天怕忘的事，现在记在备忘录里最安心啦！",
    ],
    "late_night": [
        "夜深啦，还在努力呀？思妤陪你收个尾就早点休息哦～",
        "悄悄提醒：已经很晚啦，忙完手头这一小段就去睡个好觉吧～",
        "深夜的书桌很安静呢，别太熬夜，身体也是头等大事哦。",
    ],
}


@dataclass
class PetStats:
    affection: int = 0
    headpats: int = 0
    feeds: int = 0
    tasks_cheered: int = 0
    focus_sessions: int = 0
    unlocked_achievements: list[str] = field(default_factory=list)
    first_met_date: str = ""

    @classmethod
    def from_dict(cls, raw: dict | None, today: date | None = None) -> "PetStats":
        today_str = (today or datetime.now().date()).isoformat()
        if not isinstance(raw, dict):
            return cls(first_met_date=today_str)

        def _safe_int(val, default: int = 0) -> int:
            try:
                return max(0, int(val))
            except (TypeError, ValueError):
                return default

        unlocked_raw = raw.get("unlocked_achievements")
        unlocked: list[str] = []
        if isinstance(unlocked_raw, list):
            for item in unlocked_raw:
                if isinstance(item, str) and item in ACHIEVEMENT_MAP and item not in unlocked:
                    unlocked.append(item)

        first_met = raw.get("first_met_date")
        if not isinstance(first_met, str) or not first_met.strip():
            first_met = today_str

        return cls(
            affection=_safe_int(raw.get("affection", 0)),
            headpats=_safe_int(raw.get("headpats", 0)),
            feeds=_safe_int(raw.get("feeds", 0)),
            tasks_cheered=_safe_int(raw.get("tasks_cheered", 0)),
            focus_sessions=_safe_int(raw.get("focus_sessions", 0)),
            unlocked_achievements=unlocked,
            first_met_date=first_met,
        )

    def to_dict(self) -> dict:
        return {
            "affection": int(self.affection),
            "headpats": int(self.headpats),
            "feeds": int(self.feeds),
            "tasks_cheered": int(self.tasks_cheered),
            "focus_sessions": int(self.focus_sessions),
            "unlocked_achievements": list(self.unlocked_achievements),
            "first_met_date": self.first_met_date,
        }

    def days_accompanied(self, today: date | None = None) -> int:
        ref = today or datetime.now().date()
        try:
            start = date.fromisoformat(self.first_met_date[:10])
            return max(1, (ref - start).days + 1)
        except (TypeError, ValueError):
            return 1


def compute_level_info(affection: int) -> LevelInfo:
    pts = max(0, int(affection))
    current_idx = 0
    for idx, (_lv, _title, threshold) in enumerate(LEVEL_THRESHOLDS):
        if pts >= threshold:
            current_idx = idx
        else:
            break

    lv, title, floor_pts = LEVEL_THRESHOLDS[current_idx]
    if current_idx + 1 < len(LEVEL_THRESHOLDS):
        next_pts = LEVEL_THRESHOLDS[current_idx + 1][2]
        span = max(1, next_pts - floor_pts)
        ratio = max(0.0, min(1.0, (pts - floor_pts) / span))
    else:
        next_pts = None
        ratio = 1.0

    return LevelInfo(
        level=lv,
        title=title,
        affection=pts,
        floor_affection=floor_pts,
        next_affection=next_pts,
        progress_ratio=ratio,
    )


def evaluate_new_achievements(
    stats: PetStats,
    *,
    now_dt: datetime | None = None,
    include_first_meet: bool = True,
    check_night_owl: bool = True,
) -> list[AchievementDef]:
    """检查并将新满足条件的成就写入 stats.unlocked_achievements（严格去重），返回本次新解锁列表。"""
    dt = now_dt or datetime.now()
    newly_unlocked: list[AchievementDef] = []

    conditions: dict[str, bool] = {
        "first_meet": include_first_meet,
        "first_pat": stats.headpats >= 1,
        "pat_10": stats.headpats >= 10,
        "first_feed": stats.feeds >= 1,
        "feed_10": stats.feeds >= 10,
        "task_1": stats.tasks_cheered >= 1,
        "task_10": stats.tasks_cheered >= 10,
        "focus_1": stats.focus_sessions >= 1,
        "focus_5": stats.focus_sessions >= 5,
        "night_owl": check_night_owl and (dt.hour >= 23 or dt.hour < 5),
        "level_3": stats.affection >= 100,
        "level_5": stats.affection >= 500,
    }

    for ach in ACHIEVEMENTS:
        if conditions.get(ach.id, False) and ach.id not in stats.unlocked_achievements:
            stats.unlocked_achievements.append(ach.id)
            newly_unlocked.append(ach)

    return newly_unlocked


def get_time_period(now_dt: datetime | None = None) -> str:
    hour = (now_dt or datetime.now()).hour
    if 6 <= hour < 11:
        return "morning"
    if 11 <= hour < 14:
        return "noon"
    if 14 <= hour < 18:
        return "afternoon"
    if 18 <= hour < 23:
        return "evening"
    return "late_night"


def get_time_greeting(now_dt: datetime | None = None) -> tuple[str, str]:
    period = get_time_period(now_dt)
    quotes = TIME_GREETINGS.get(period, TIME_GREETINGS["morning"])
    return period, random.choice(quotes)


def is_late_night_sleep_window(now_dt: datetime | None = None) -> bool:
    """是否为深夜易困时段（00:00 - 05:30）。"""
    dt = now_dt or datetime.now()
    return dt.hour < 5 or (dt.hour == 5 and dt.minute < 30)


def discover_pet_packages() -> dict[str, PetPackageInfo]:
    """扫描 pets/ 目录，统一发现旧版精灵图角色包、新版多姿态立绘包，并附带内置加贝文字形象。"""
    packages: dict[str, PetPackageInfo] = {}

    for search_root in get_pet_search_roots():
        try:
            entries = sorted(os.listdir(search_root))
        except OSError:
            continue

        for folder_name in entries:
            pet_dir = os.path.join(search_root, folder_name)
            if not os.path.isdir(pet_dir):
                continue

            # 1) 新版 dsh-whale-musume 风格多姿态立绘包 (pet_manifest.json)
            manifest_file = os.path.join(pet_dir, "pet_manifest.json")
            if os.path.isfile(manifest_file):
                try:
                    with open(manifest_file, "r", encoding="utf-8") as f:
                        manifest = json.load(f)
                    mode_id = manifest.get("id") or folder_name
                    if mode_id not in packages:
                        packages[mode_id] = PetPackageInfo(
                            mode_id=mode_id,
                            display_name=manifest.get("displayName", folder_name),
                            kind="moe_illust",
                            root_dir=pet_dir,
                            manifest_path=manifest_file,
                            manifest_data=manifest,
                        )
                    continue
                except (OSError, json.JSONDecodeError, TypeError):
                    pass

            # 2) 旧版 Codex Pet 8×9 精灵表角色包 (pet.json)
            legacy_json = os.path.join(pet_dir, "pet.json")
            if os.path.isfile(legacy_json):
                try:
                    with open(legacy_json, "r", encoding="utf-8") as f:
                        meta = json.load(f)
                    sheet_rel = meta.get("spritesheetPath", "spritesheet.webp")
                    sheet_path = os.path.join(pet_dir, sheet_rel)
                    if os.path.isfile(sheet_path):
                        # 对 lu-siyu 保持与历史配置键 "codex_pet" 的向后兼容
                        mode_id = "codex_pet" if folder_name == "lu-siyu" else folder_name
                        display_name = meta.get("displayName", folder_name)
                        if folder_name == "lu-siyu" and "lu-siyu-moe" in packages:
                            display_name = f"{display_name}（经典精灵图）"
                        if mode_id not in packages:
                            packages[mode_id] = PetPackageInfo(
                                mode_id=mode_id,
                                display_name=display_name,
                                kind="spritesheet",
                                root_dir=pet_dir,
                                spritesheet_path=sheet_path,
                                manifest_data=meta,
                            )
                except (OSError, json.JSONDecodeError, TypeError):
                    pass

    # 若扫描顺序先遇到 lu-siyu 后遇到 lu-siyu-moe，区分两者的显示名方便用户识别
    if "codex_pet" in packages and "lu-siyu-moe" in packages:
        if packages["codex_pet"].display_name == "陆思妤":
            packages["codex_pet"].display_name = "陆思妤（经典精灵图）"

    # 3) 内置极简「加贝」文字徽章形象
    packages["jiabei"] = PetPackageInfo(
        mode_id="jiabei",
        display_name="加贝（文字徽章）",
        kind="badge",
    )

    return packages
