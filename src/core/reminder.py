"""到期提醒定时巡检服务（支持冷却防打扰、日期多格式解析与任务状态联动重置）。"""
from datetime import datetime
from PySide6.QtCore import QCoreApplication, QObject, QTimer

from core.data_manager import parse_flexible_datetime


class ReminderService(QObject):
    """定期扫描未完成任务的截止时间，并通过事件总线发出提醒信号。"""

    def __init__(
        self,
        data_manager,
        events,
        interval_ms: int = 30000,
        cooldown_seconds: float = 900,
        parent=None,
    ):
        if isinstance(cooldown_seconds, QObject) and parent is None:
            parent = cooldown_seconds
            cooldown_seconds = 900

        super().__init__(parent)
        self.data_manager = data_manager
        self.events = events
        self.cooldown_seconds = max(0.0, float(cooldown_seconds))

        # 记录最近一次触发提醒的时间戳与当时的截止时间文本
        self._notified_at: dict[str, datetime] = {}
        self._notified_due_date: dict[str, str] = {}

        self._bind_events()

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.check_now)
        if interval_ms and interval_ms > 0 and QCoreApplication.instance() is not None:
            self.timer.start(int(interval_ms))

    def _bind_events(self) -> None:
        if not self.events:
            return
        if hasattr(self.events, "task_completed"):
            self.events.task_completed.connect(self._on_task_lifecycle_reset)
        if hasattr(self.events, "task_restored"):
            self.events.task_restored.connect(self._on_task_lifecycle_reset)
        if hasattr(self.events, "task_deleted"):
            self.events.task_deleted.connect(self.reset_cooldown)
        if hasattr(self.events, "task_updated"):
            self.events.task_updated.connect(self._on_task_updated)

    def _on_task_lifecycle_reset(self, task: dict) -> None:
        if isinstance(task, dict) and task.get("id"):
            self.reset_cooldown(task["id"])

    def _on_task_updated(self, task: dict) -> None:
        if not isinstance(task, dict):
            return
        tid = task.get("id")
        if not tid:
            return
        new_due = str(task.get("due_date") or "").strip()
        prev_due = self._notified_due_date.get(tid)
        if prev_due is not None and new_due != prev_due:
            self.reset_cooldown(tid)
        elif not new_due:
            self.reset_cooldown(tid)

    def reset_cooldown(self, task_id: str | None = None) -> None:
        """重置指定任务（或全部任务）的提醒冷却状态。"""
        if task_id is None:
            self._notified_at.clear()
            self._notified_due_date.clear()
        else:
            self._notified_at.pop(task_id, None)
            self._notified_due_date.pop(task_id, None)

    @staticmethod
    def parse_due_date(due_str: str | None) -> datetime | None:
        """解析多种常见截止时间格式。"""
        return parse_flexible_datetime(due_str)

    def stop(self) -> None:
        self.timer.stop()

    def check_now(self, now: datetime | None = None) -> list[dict]:
        tasks = self.data_manager.get_active_tasks()
        current_now = now if isinstance(now, datetime) else datetime.now()
        overdue: list[dict] = []

        active_ids = {t.get("id") for t in tasks if isinstance(t, dict) and t.get("id")}
        for tracked_id in list(self._notified_at.keys()):
            if tracked_id not in active_ids:
                self.reset_cooldown(tracked_id)

        for task in tasks:
            tid = task.get("id")
            due_raw = task.get("due_date")
            if not due_raw:
                if tid:
                    self.reset_cooldown(tid)
                continue

            due_text = str(due_raw).strip()
            due_dt = self.parse_due_date(due_text)
            if due_dt is None:
                continue

            if tid and tid in self._notified_due_date and self._notified_due_date[tid] != due_text:
                self.reset_cooldown(tid)

            if due_dt > current_now:
                if tid:
                    self.reset_cooldown(tid)
                continue

            if tid and tid in self._notified_at:
                elapsed = (current_now - self._notified_at[tid]).total_seconds()
                if elapsed < self.cooldown_seconds:
                    continue

            overdue.append(task)
            if tid:
                self._notified_at[tid] = current_now
                self._notified_due_date[tid] = due_text

        if overdue and self.events:
            self.events.task_overdue.emit(overdue)
        return overdue
