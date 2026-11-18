"""设置中心无边框弹窗（内置暖棕滚动区、开机自启、数据目录快捷入口、桌宠面板与快捷键说明卡）。"""
import os

from PySide6.QtCore import QSize, Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from core.paths import BASE_DIR
from platform_win.startup import check_startup, set_startup
from ui.common.frameless import FramelessDialogBase, WarmCheckBox, create_horizontal_separator
from ui.common.icons import svg_icon
from ui.common.theme import SCROLLBAR_WARM_QSS, SECONDARY_BUTTON_QSS


class SettingsDialog(FramelessDialogBase):
    """主设置中心对话框。"""

    def __init__(self, main_window, parent=None):
        screen = QApplication.primaryScreen()
        avail_h = screen.availableGeometry().height() if screen else 900
        dialog_h = min(676, max(540, avail_h - 56))
        super().__init__(title_text="设置", width=436, height=dialog_h, enable_acrylic=False, parent=parent)
        self.main_window = main_window

        # 内部包裹 QScrollArea，防止桌宠面板扩展后超出小分辨率屏幕高度
        self.scroll_area = QScrollArea()
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.scroll_area.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.scroll_area.setStyleSheet(f"QScrollArea {{ background: transparent; border: none; }} {SCROLLBAR_WARM_QSS}")

        content = QWidget()
        content.setStyleSheet("background: transparent;")
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(16, 12, 16, 14)
        content_layout.setSpacing(12)

        # ==================== 1. 启动与数据管理 ====================
        general_title = QLabel("常规与数据")
        general_title.setStyleSheet("font-size: 12px; color: #7A5A42; font-weight: bold;")
        content_layout.addWidget(general_title)

        general_row = QHBoxLayout()
        general_row.setSpacing(10)

        self.startup_check = WarmCheckBox("开机自动启动", circular=False, box_size=17)
        self.startup_check.setCursor(Qt.PointingHandCursor)
        self.startup_check.setChecked(check_startup())
        self.startup_check.toggled.connect(set_startup)
        general_row.addWidget(self.startup_check)
        general_row.addStretch()

        self.open_data_dir_btn = QPushButton(" 打开数据目录")
        self.open_data_dir_btn.setIcon(svg_icon("folder", "#7A5A42", 14))
        self.open_data_dir_btn.setIconSize(QSize(14, 14))
        self.open_data_dir_btn.setFixedHeight(28)
        self.open_data_dir_btn.setCursor(Qt.PointingHandCursor)
        self.open_data_dir_btn.setToolTip("在资源管理器中打开备忘录数据与桌宠目录")
        self.open_data_dir_btn.setStyleSheet(
            SECONDARY_BUTTON_QSS.replace("font-size: 13px;", "font-size: 12px;").replace("padding: 0 14px;", "padding: 0 10px;")
        )
        self.open_data_dir_btn.clicked.connect(self._open_data_directory)
        general_row.addWidget(self.open_data_dir_btn)
        content_layout.addLayout(general_row)

        content_layout.addWidget(create_horizontal_separator())

        # ==================== 2. 独立桌宠设置区块 ====================
        pet_mgr = getattr(self.main_window, "pet_manager", None)
        if pet_mgr is not None and hasattr(pet_mgr, "create_settings_panel"):
            self.pet_settings_panel = pet_mgr.create_settings_panel(self)
            content_layout.addWidget(self.pet_settings_panel)
            content_layout.addWidget(create_horizontal_separator())
        else:
            self.pet_settings_panel = None

        # ==================== 3. 快捷键说明小卡片 ====================
        shortcut_title = QLabel("效率快捷键")
        shortcut_title.setStyleSheet("font-size: 12px; color: #7A5A42; font-weight: bold;")
        content_layout.addWidget(shortcut_title)

        shortcut_card = QWidget()
        shortcut_card.setObjectName("shortcutCard")
        shortcut_card.setAttribute(Qt.WA_StyledBackground, True)
        shortcut_card.setStyleSheet("""
            #shortcutCard {
                background-color: rgba(239, 224, 204, 0.45);
                border: 1px solid rgba(139, 90, 43, 0.16);
                border-radius: 10px;
            }
        """)
        sc_layout = QVBoxLayout(shortcut_card)
        sc_layout.setContentsMargins(12, 10, 12, 10)
        sc_layout.setSpacing(7)

        shortcuts = [
            ("Ctrl + Alt + M", "全局折叠 / 展开备忘录"),
            ("Ctrl + N", "快速新建一条备忘录"),
            ("Ctrl + F", "展开 / 收起搜索过滤栏"),
            ("Ctrl + Enter", "编辑状态下快速保存"),
            ("双击卡片", "快速置顶 / 取消置顶"),
        ]
        for key_text, desc_text in shortcuts:
            row = QHBoxLayout()
            row.setContentsMargins(0, 0, 0, 0)
            row.setSpacing(8)

            key_badge = QLabel(key_text)
            key_badge.setStyleSheet("""
                QLabel {
                    background-color: #FFFDF9;
                    color: #6F4E37;
                    border: 1px solid #D7C1A8;
                    border-radius: 5px;
                    padding: 2px 7px;
                    font-size: 11px;
                    font-weight: bold;
                    font-family: 'Consolas', 'Microsoft YaHei', monospace;
                }
            """)
            row.addWidget(key_badge)
            row.addStretch()

            desc_lbl = QLabel(desc_text)
            desc_lbl.setStyleSheet("font-size: 12px; color: #5A3D2B; background: transparent;")
            row.addWidget(desc_lbl)
            sc_layout.addLayout(row)

        content_layout.addWidget(shortcut_card)
        content_layout.addStretch()

        self.scroll_area.setWidget(content)
        self.container_layout.addWidget(self.scroll_area, 1)

    def _open_data_directory(self) -> None:
        target_dir = BASE_DIR
        dm = getattr(self.main_window, "data_manager", None)
        data_file = getattr(dm, "data_file", None) if dm is not None else None
        if data_file:
            candidate = os.path.dirname(os.path.abspath(str(data_file)))
            if os.path.isdir(candidate):
                target_dir = candidate
        QDesktopServices.openUrl(QUrl.fromLocalFile(target_dir))
