"""全局轻量事件总线：解耦数据层、备忘录视图与独立桌宠模块。"""
from PySide6.QtCore import QObject, Signal


class AppEventBus(QObject):
    """应用级领域与交互信号中心。"""

    # 任务生命周期信号
    task_created = Signal(dict)
    task_completed = Signal(dict)
    task_restored = Signal(dict)
    task_updated = Signal(dict)
    task_deleted = Signal(str)
    tasks_reordered = Signal()

    # 分类与配置变更信号
    categories_changed = Signal()
    setting_changed = Signal(str, object)

    # 提醒与窗口宿主交互信号
    task_overdue = Signal(list)           # list[dict]: 当前需要提醒的已到期任务列表
    memo_collapsed_changed = Signal(bool)
    memo_summon_requested = Signal()      # 唤醒并展开备忘录主窗口
    quick_new_task_requested = Signal()   # 唤醒主窗口并立即打开顶部新建输入框
