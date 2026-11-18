"""系统托盘图标与快捷菜单服务。"""
from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QAction, QIcon
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from core.paths import resolve_asset_path
from ui.common.icons import svg_icon
from ui.common.theme import CONTEXT_MENU_QSS


class SystemTrayService(QObject):
    """管理系统托盘常驻图标与右键快捷操作菜单。"""

    quick_new_task_requested = Signal()
    toggle_memo_requested = Signal()
    open_recycle_bin_requested = Signal()
    open_settings_requested = Signal()

    def __init__(self, parent_window, pet_manager=None):
        super().__init__(parent_window)
        self.parent_window = parent_window
        self.pet_manager = pet_manager
        self.tray_icon = QSystemTrayIcon(parent_window)
        self._setup()

    def _setup(self) -> None:
        icon_path = resolve_asset_path("icon.png")
        if icon_path:
            self.tray_icon.setIcon(QIcon(icon_path))
        else:
            self.tray_icon.setIcon(svg_icon("memo", "#8B5A2B", 24))
        self.tray_icon.setToolTip("加贝备忘录")

        self.menu = QMenu()
        self.menu.setStyleSheet(CONTEXT_MENU_QSS)

        quick_new_action = QAction(svg_icon("plus", "#7A5A42", 14), "快速新建备忘录", self)
        quick_new_action.triggered.connect(self.quick_new_task_requested.emit)
        self.menu.addAction(quick_new_action)

        restore_action = QAction(svg_icon("memo", "#7A5A42", 14), "显示/隐藏备忘录", self)
        restore_action.triggered.connect(self.toggle_memo_requested.emit)
        self.menu.addAction(restore_action)

        if self.pet_manager is not None and hasattr(self.pet_manager, "populate_tray_menu"):
            self.pet_manager.populate_tray_menu(self.menu)

        self.menu.addSeparator()

        recycle_action = QAction(svg_icon("trash", "#7A5A42", 14), "打开回收站", self)
        recycle_action.triggered.connect(self.open_recycle_bin_requested.emit)
        self.menu.addAction(recycle_action)

        settings_action = QAction(svg_icon("settings", "#7A5A42", 14), "设置", self)
        settings_action.triggered.connect(self.open_settings_requested.emit)
        self.menu.addAction(settings_action)

        self.menu.addSeparator()

        quit_action = QAction(svg_icon("power", "#C95B42", 14), "退出", self)
        quit_action.triggered.connect(QApplication.instance().quit)
        self.menu.addAction(quit_action)

        self.tray_icon.setContextMenu(self.menu)
        self.tray_icon.activated.connect(self._on_activated)
        self.tray_icon.show()

    def _on_activated(self, reason) -> None:
        if reason == QSystemTrayIcon.Trigger:
            self.toggle_memo_requested.emit()
