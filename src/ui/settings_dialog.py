from PySide6.QtCore import QPoint, Qt, QSize, QTimer
from PySide6.QtGui import QColor, QFont, QPainter, QPixmap
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from ui.icons import svg_icon
from utils import check_startup, set_startup


class PetSizePreview(QWidget):
    IDLE_DURATIONS = [280, 110, 110, 140, 140, 320]

    def __init__(self, main_window, parent=None):
        super().__init__(parent)
        self.main_window = main_window
        self.scale_percent = self.main_window.get_pet_scale_percent()
        self.mode = self.main_window.get_collapse_avatar_mode()
        self.frames = []
        self.frame_index = 0
        self.setFixedSize(174, 204)
        self.setWindowFlags(Qt.Tool | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._next_frame)
        self._load_frames()

    def set_scale_percent(self, value):
        self.scale_percent = value
        self.update()

    def set_avatar_mode(self, mode):
        self.mode = mode
        self._load_frames()
        self.update()

    def _load_frames(self):
        self.frames = []
        self.frame_index = 0
        self.timer.stop()
        if self.mode != "codex_pet":
            return

        spritesheet_path = self.main_window.get_current_codex_pet_spritesheet()
        if not spritesheet_path:
            return

        sheet = QPixmap(spritesheet_path)
        if sheet.isNull():
            return

        cell_width = sheet.width() // 8
        cell_height = sheet.height() // 9
        for col in range(6):
            self.frames.append(sheet.copy(col * cell_width, 0, cell_width, cell_height))

        if self.frames:
            self.timer.start(self.IDLE_DURATIONS[0])

    def _next_frame(self):
        if not self.frames:
            self.timer.stop()
            return
        self.frame_index = (self.frame_index + 1) % len(self.frames)
        duration = self.IDLE_DURATIONS[self.frame_index % len(self.IDLE_DURATIONS)]
        self.timer.start(duration)
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)

        if self.mode == "codex_pet" and self.frames:
            frame = self.frames[self.frame_index]
            scale = self.scale_percent / 100
            target = QSize(max(1, round(96 * scale)), max(1, round(104 * scale)))
            scaled = frame.scaled(target, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            x = (self.width() - scaled.width()) // 2
            y = (self.height() - scaled.height()) // 2
            painter.drawPixmap(x, y, scaled)
        else:
            font = QFont("Microsoft YaHei", max(10, round(14 * self.scale_percent / 100)))
            font.setBold(True)
            painter.setFont(font)
            painter.setPen(QColor("#8B5A2B"))
            painter.drawText(self.rect(), Qt.AlignCenter, "加\n贝")
        painter.end()


class SettingsDialog(QDialog):
    def __init__(self, main_window, parent=None):
        super().__init__(parent)
        self.main_window = main_window
        self._drag_pos = None

        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Dialog)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.resize(360, 340)

        root_layout = QVBoxLayout(self)
        root_layout.setContentsMargins(10, 10, 10, 10)

        self.container = QWidget()
        self.container.setObjectName("settingsContainer")
        self.container.setStyleSheet("""
            #settingsContainer {
                background-color: rgba(255, 248, 238, 245);
                border: 1px solid rgba(111, 78, 55, 0.18);
                border-radius: 12px;
            }
            QLabel {
                color: #4B3326;
                font-family: 'Microsoft YaHei', sans-serif;
            }
            QCheckBox {
                color: #5A3D2B;
                font-size: 13px;
                spacing: 8px;
            }
            QCheckBox::indicator {
                width: 16px;
                height: 16px;
            }
            QCheckBox::indicator:unchecked {
                border: 1px solid #D7C1A8;
                border-radius: 4px;
                background: #FFF8EE;
            }
            QCheckBox::indicator:checked {
                border: 1px solid #8B5A2B;
                border-radius: 4px;
                background: #8B5A2B;
            }
        """)
        root_layout.addWidget(self.container)

        layout = QVBoxLayout(self.container)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        self._setup_title(layout)
        self._add_separator(layout)
        self._setup_content(layout)

    def _setup_title(self, layout):
        title_bar = QWidget()
        title_bar.setFixedHeight(48)
        title_layout = QHBoxLayout(title_bar)
        title_layout.setContentsMargins(18, 0, 12, 0)

        title = QLabel("设置")
        title.setStyleSheet("font-size: 16px; font-weight: bold;")
        title_layout.addWidget(title)
        title_layout.addStretch()

        close_btn = QPushButton()
        close_btn.setIcon(svg_icon("close", "#7A5A42", 19))
        close_btn.setIconSize(QSize(19, 19))
        close_btn.setFixedSize(28, 28)
        close_btn.setCursor(Qt.PointingHandCursor)
        close_btn.setStyleSheet("""
            QPushButton {
                background-color: transparent;
                border: none;
                border-radius: 14px;
                padding: 0;
            }
            QPushButton:hover {
                background-color: rgba(184, 115, 51, 0.18);
            }
        """)
        close_btn.clicked.connect(self.close)
        title_layout.addWidget(close_btn)

        layout.addWidget(title_bar)

    def _setup_content(self, layout):
        content = QWidget()
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(22, 18, 22, 20)
        content_layout.setSpacing(16)

        startup_title = QLabel("启动")
        startup_title.setStyleSheet("font-size: 12px; color: #7A5A42; font-weight: bold;")
        content_layout.addWidget(startup_title)

        self.startup_check = QCheckBox("开机自动启动")
        self.startup_check.setChecked(check_startup())
        self.startup_check.toggled.connect(set_startup)
        content_layout.addWidget(self.startup_check)

        avatar_title = QLabel("折叠形象")
        avatar_title.setStyleSheet("font-size: 12px; color: #7A5A42; font-weight: bold; margin-top: 6px;")
        content_layout.addWidget(avatar_title)

        self.codex_pet_radio = self._create_avatar_button("陆思妤")
        self.codex_pet_radio.setEnabled(self.main_window.get_current_codex_pet_spritesheet() is not None)
        self.jiabei_radio = self._create_avatar_button("加贝")

        mode = self.main_window.get_collapse_avatar_mode()
        self.codex_pet_radio.setChecked(mode == "codex_pet")
        self.jiabei_radio.setChecked(mode == "jiabei")
        self._sync_avatar_buttons()

        self.codex_pet_radio.clicked.connect(lambda: self._handle_avatar_changed("codex_pet"))
        self.jiabei_radio.clicked.connect(lambda: self._handle_avatar_changed("jiabei"))

        content_layout.addWidget(self.codex_pet_radio)
        content_layout.addWidget(self.jiabei_radio)

        size_title_layout = QHBoxLayout()
        size_title = QLabel("小人大小")
        size_title.setStyleSheet("font-size: 12px; color: #7A5A42; font-weight: bold; margin-top: 6px;")
        self.pet_size_value = QLabel(f"{self.main_window.get_pet_scale_percent()}%")
        self.pet_size_value.setAlignment(Qt.AlignRight)
        self.pet_size_value.setStyleSheet("font-size: 12px; color: #7A5A42; font-weight: bold;")
        size_title_layout.addWidget(size_title)
        size_title_layout.addStretch()
        size_title_layout.addWidget(self.pet_size_value)
        content_layout.addLayout(size_title_layout)

        self.pet_size_slider = QSlider(Qt.Horizontal)
        self.pet_size_slider.setRange(60, 180)
        self.pet_size_slider.setSingleStep(5)
        self.pet_size_slider.setPageStep(10)
        self.pet_size_slider.setValue(self.main_window.get_pet_scale_percent())
        self.pet_size_slider.setStyleSheet("""
            QSlider::groove:horizontal {
                height: 4px;
                background: rgba(111, 78, 55, 0.16);
                border-radius: 2px;
            }
            QSlider::handle:horizontal {
                width: 14px;
                height: 14px;
                margin: -5px 0;
                background: #8B5A2B;
                border-radius: 7px;
            }
            QSlider::sub-page:horizontal {
                background: #C28A45;
                border-radius: 2px;
            }
        """)
        self.pet_size_slider.valueChanged.connect(self._handle_pet_size_changed)
        self.pet_size_slider.sliderPressed.connect(self._show_pet_preview)
        self.pet_size_slider.sliderReleased.connect(self._hide_pet_preview)
        content_layout.addWidget(self.pet_size_slider)

        self.pet_preview = PetSizePreview(self.main_window, self)
        self.pet_preview.hide()

        content_layout.addStretch()

        layout.addWidget(content)

    def _add_separator(self, layout):
        separator = QFrame()
        separator.setFrameShape(QFrame.HLine)
        separator.setStyleSheet("background-color: rgba(111, 78, 55, 0.14); max-height: 1px;")
        layout.addWidget(separator)

    def _create_avatar_button(self, text):
        button = QPushButton(text)
        button.setCheckable(True)
        button.setCursor(Qt.PointingHandCursor)
        button.setFixedHeight(32)
        button.setIconSize(QSize(20, 20))
        button.setStyleSheet("""
            QPushButton {
                background-color: transparent;
                border: none;
                color: #5A3D2B;
                font-size: 13px;
                text-align: left;
                padding: 4px 0;
            }
            QPushButton:hover {
                color: #8B5A2B;
            }
            QPushButton:disabled {
                color: #B9A58F;
            }
        """)
        return button

    def _sync_avatar_buttons(self):
        checked_icon = svg_icon("radio-checked", "#9A6332", 20)
        unchecked_icon = svg_icon("radio-unchecked", "#D7C1A8", 20)
        self.codex_pet_radio.setIcon(checked_icon if self.codex_pet_radio.isChecked() else unchecked_icon)
        self.jiabei_radio.setIcon(checked_icon if self.jiabei_radio.isChecked() else unchecked_icon)

    def _handle_avatar_changed(self, mode):
        self.codex_pet_radio.setChecked(mode == "codex_pet")
        self.jiabei_radio.setChecked(mode == "jiabei")
        self._sync_avatar_buttons()
        self.main_window.set_collapse_avatar_mode(mode)
        self.pet_preview.set_avatar_mode(mode)

    def _handle_pet_size_changed(self, value):
        stepped = round(value / 5) * 5
        if stepped != value:
            self.pet_size_slider.blockSignals(True)
            self.pet_size_slider.setValue(stepped)
            self.pet_size_slider.blockSignals(False)
            value = stepped
        self.pet_size_value.setText(f"{value}%")
        self.pet_preview.set_scale_percent(value)
        if self.pet_size_slider.isSliderDown():
            self._show_pet_preview()
        self.main_window.set_pet_scale_percent(value)

    def _show_pet_preview(self):
        right_top = self.mapToGlobal(QPoint(self.width() + 8, 82))
        self.pet_preview.move(right_top)
        self.pet_preview.show()
        self.pet_preview.raise_()

    def _hide_pet_preview(self):
        self.pet_preview.hide()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._drag_pos = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event):
        if event.buttons() == Qt.LeftButton and self._drag_pos:
            self.move(event.globalPosition().toPoint() - self._drag_pos)
            event.accept()

    def mouseReleaseEvent(self, event):
        self._drag_pos = None
