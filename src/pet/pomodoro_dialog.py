"""番茄钟结束提醒：独立置顶弹窗，确认后关闭。"""
from PySide6.QtCore import Qt
from PySide6.QtGui import QCursor
from PySide6.QtWidgets import QLabel, QPushButton, QVBoxLayout, QWidget

from pet.effects import get_available_screen_rect
from ui.common.frameless import FramelessDialogBase
from ui.common.icons import svg_icon


class PomodoroCompleteDialog(FramelessDialogBase):
    def __init__(self):
        # 无主窗口父级，备忘录隐藏到托盘后仍可独立显示。
        super().__init__(title_text="番茄钟提醒", width=420, height=310)
        self.setWindowTitle("番茄钟提醒")
        self.setWindowFlag(Qt.WindowStaysOnTopHint, True)
        self.setFixedWidth(420)

        body = QWidget(self.container)
        layout = QVBoxLayout(body)
        layout.setContentsMargins(24, 20, 24, 22)
        layout.setSpacing(12)

        clock = QLabel()
        clock.setPixmap(svg_icon("clock", "#8B5A2B", 38).pixmap(38, 38))
        clock.setAlignment(Qt.AlignCenter)
        layout.addWidget(clock)

        self.message_label = QLabel("25 分钟专注完成")
        self.message_label.setAlignment(Qt.AlignCenter)
        self.message_label.setStyleSheet("font-size: 22px; font-weight: bold; color: #4B3326;")
        layout.addWidget(self.message_label)

        self.detail_label = QLabel("辛苦啦，起来喝口水、活动一下吧。\n思妤会在这里等你回来～")
        self.detail_label.setAlignment(Qt.AlignCenter)
        self.detail_label.setWordWrap(True)
        self.detail_label.setStyleSheet("font-size: 13px; color: #7A5A42;")
        layout.addWidget(self.detail_label)

        self.confirm_button = QPushButton("知道了，休息一下")
        self.confirm_button.setMinimumHeight(38)
        self.confirm_button.setCursor(Qt.PointingHandCursor)
        self.confirm_button.setDefault(True)
        self.confirm_button.setStyleSheet("""
            QPushButton {
                background: #8B5A2B; color: #FFF8EE; border: none;
                border-radius: 9px; font-size: 14px; padding: 8px 20px;
                font-family: 'Microsoft YaHei', sans-serif;
            }
            QPushButton:hover { background: #6F4E37; }
            QPushButton:pressed { background: #5A3D2B; }
        """)
        self.confirm_button.clicked.connect(self.accept)
        layout.addWidget(self.confirm_button)
        self.container_layout.addWidget(body)

    def show_reminder(self) -> None:
        self.adjustSize()
        screen = get_available_screen_rect(QCursor.pos())
        self.move(screen.center() - self.rect().center())
        self.showNormal()
        self.raise_()
        self.activateWindow()
