"""桌宠专属设置面板区块（供 SettingsDialog 直接挂载，隔离桌宠与主设置窗耦合）。"""
import weakref

from PySide6.QtCore import QPoint, QSize, Qt
from PySide6.QtWidgets import QCheckBox, QHBoxLayout, QLabel, QPushButton, QSlider, QVBoxLayout, QWidget

from pet.models import compute_level_info
from pet.pet_widget import PetSizePreview
from ui.common.frameless import WarmCheckBox
from ui.common.icons import svg_icon
from ui.common.theme import SLIDER_WARM_QSS


class PetSettingsPanel(QWidget):
    """封装常驻桌宠、对话气泡、边缘探头开关、形象单选、尺寸预览滑块与陪伴手账入口。"""

    def __init__(self, pet_manager, host_dialog: QWidget, parent=None):
        super().__init__(parent)
        self._pm_ref = weakref.ref(pet_manager)
        self._host_ref = weakref.ref(host_dialog) if host_dialog is not None else lambda: None
        self._avatar_buttons: dict[str, QPushButton] = {}

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        # 1) 独立常驻桌宠与互动行为开关
        companion_title = QLabel("桌面陪伴与互动")
        companion_title.setStyleSheet("font-size: 12px; color: #7A5A42; font-weight: bold; margin-top: 2px;")
        layout.addWidget(companion_title)

        self.companion_check = WarmCheckBox("最小化到托盘时显示独立桌宠陪伴（点开备忘录时自动隐藏）", circular=False, box_size=17)
        self.companion_check.setChecked(self.pet_manager.is_companion_enabled())
        self.companion_check.toggled.connect(self.pet_manager.set_companion_enabled)
        layout.addWidget(self.companion_check)

        sub_toggles_row = QHBoxLayout()
        sub_toggles_row.setContentsMargins(0, 0, 0, 0)
        sub_toggles_row.setSpacing(16)

        self.bubble_check = WarmCheckBox("开启对话气泡", circular=False, box_size=17)
        self.bubble_check.setChecked(self.pet_manager.is_bubble_enabled())
        self.bubble_check.toggled.connect(self.pet_manager.set_bubble_enabled)

        self.edge_peek_check = WarmCheckBox("开启屏幕边缘自动探头", circular=False, box_size=17)
        self.edge_peek_check.setChecked(self.pet_manager.is_edge_peek_enabled())
        self.edge_peek_check.toggled.connect(self.pet_manager.set_edge_peek_enabled)

        sub_toggles_row.addWidget(self.bubble_check)
        sub_toggles_row.addWidget(self.edge_peek_check)
        sub_toggles_row.addStretch()
        layout.addLayout(sub_toggles_row)

        # 2) 角色形象选择（同时服务于折叠化身与常驻桌宠）
        avatar_title = QLabel("桌宠 / 折叠形象")
        avatar_title.setStyleSheet("font-size: 12px; color: #7A5A42; font-weight: bold; margin-top: 4px;")
        layout.addWidget(avatar_title)

        packages = self.pet_manager.get_available_packages()
        current_mode = self.pet_manager.get_avatar_mode()

        # 展示顺序：新版元气Q版 -> 经典精灵图 -> 加贝文字 -> 其它扩展包
        preferred_order = ["lu-siyu-moe", "codex_pet", "jiabei"]
        ordered_ids = [pid for pid in preferred_order if pid in packages] + [
            pid for pid in packages if pid not in preferred_order
        ]

        avatar_list_layout = QVBoxLayout()
        avatar_list_layout.setSpacing(2)
        for mode_id in ordered_ids:
            pkg = packages[mode_id]
            btn = self._create_avatar_button(pkg.display_name)
            btn.setChecked(mode_id == current_mode)
            btn.clicked.connect(lambda checked=False, mid=mode_id: self._on_avatar_selected(mid))
            self._avatar_buttons[mode_id] = btn
            avatar_list_layout.addWidget(btn)

        self._sync_avatar_icons()
        layout.addLayout(avatar_list_layout)

        # 3) 小人大小滑块与实时预览
        size_header = QHBoxLayout()
        size_title = QLabel("小人大小")
        size_title.setStyleSheet("font-size: 12px; color: #7A5A42; font-weight: bold; margin-top: 2px;")
        self.size_value_label = QLabel(f"{self.pet_manager.get_pet_scale_percent()}%")
        self.size_value_label.setAlignment(Qt.AlignRight)
        self.size_value_label.setStyleSheet("font-size: 12px; color: #7A5A42; font-weight: bold;")
        size_header.addWidget(size_title)
        size_header.addStretch()
        size_header.addWidget(self.size_value_label)
        layout.addLayout(size_header)

        self.size_slider = QSlider(Qt.Horizontal)
        self.size_slider.setRange(60, 180)
        self.size_slider.setSingleStep(5)
        self.size_slider.setPageStep(10)
        self.size_slider.setValue(self.pet_manager.get_pet_scale_percent())
        self.size_slider.setStyleSheet(SLIDER_WARM_QSS)
        self.size_slider.valueChanged.connect(self._on_size_changed)
        self.size_slider.sliderPressed.connect(self._show_preview)
        self.size_slider.sliderReleased.connect(self._hide_preview)
        layout.addWidget(self.size_slider)

        # 4) 底部快捷入口：打开思妤陪伴手账
        self.handbook_btn = QPushButton("")
        self.handbook_btn.setIcon(svg_icon("book", "#7A4B1E", 15))
        self.handbook_btn.setIconSize(QSize(15, 15))
        self.handbook_btn.setCursor(Qt.PointingHandCursor)
        self.handbook_btn.setFixedHeight(32)
        self.handbook_btn.setStyleSheet("""
            QPushButton {
                background-color: #FFF5E4;
                color: #7A4B1E;
                border: 1px solid #DFC5A7;
                border-radius: 8px;
                font-size: 12px;
                font-weight: bold;
                padding: 0 12px;
                font-family: 'Microsoft YaHei', sans-serif;
            }
            QPushButton:hover {
                background-color: #F5E4CA;
                border-color: #C28A45;
            }
            QPushButton:pressed {
                background-color: #EBD4B3;
            }
        """)
        self.handbook_btn.clicked.connect(self._open_handbook)
        layout.addWidget(self.handbook_btn)

        self.preview_popup = PetSizePreview(self.pet_manager, self.host_dialog)
        self.preview_popup.hide()

        self.pet_manager.stats_updated.connect(self.refresh_handbook_button_text)
        self.refresh_handbook_button_text()

    @property
    def pet_manager(self):
        return self._pm_ref()

    @property
    def host_dialog(self):
        return self._host_ref()

    def refresh_handbook_button_text(self) -> None:
        stats = self.pet_manager.get_stats()
        lv_info = compute_level_info(stats.affection)
        self.handbook_btn.setText(f" 打开思妤陪伴手账（当前 Lv.{lv_info.level} · 好感度 {stats.affection}）")

    def _open_handbook(self) -> None:
        self.pet_manager.open_status_dialog(parent=self.host_dialog)
        self.refresh_handbook_button_text()

    @staticmethod
    def _create_avatar_button(text: str) -> QPushButton:
        button = QPushButton(text)
        button.setCheckable(True)
        button.setCursor(Qt.PointingHandCursor)
        button.setFixedHeight(27)
        button.setIconSize(QSize(19, 19))
        button.setStyleSheet("""
            QPushButton {
                background-color: transparent;
                border: none;
                color: #5A3D2B;
                font-size: 13px;
                text-align: left;
                padding: 2px 0;
            }
            QPushButton:hover {
                color: #8B5A2B;
            }
            QPushButton:disabled {
                color: #B9A58F;
            }
        """)
        return button

    def _sync_avatar_icons(self) -> None:
        checked_icon = svg_icon("radio-checked", "#9A6332", 19)
        unchecked_icon = svg_icon("radio-unchecked", "#D7C1A8", 19)
        for btn in self._avatar_buttons.values():
            btn.setIcon(checked_icon if btn.isChecked() else unchecked_icon)

    def _on_avatar_selected(self, mode_id: str) -> None:
        for mid, btn in self._avatar_buttons.items():
            btn.setChecked(mid == mode_id)
        self._sync_avatar_icons()
        self.pet_manager.set_avatar_mode(mode_id)
        self.preview_popup.reload_renderer()

    def _on_size_changed(self, value: int) -> None:
        stepped = round(value / 5) * 5
        if stepped != value:
            self.size_slider.blockSignals(True)
            self.size_slider.setValue(stepped)
            self.size_slider.blockSignals(False)
            value = stepped
        self.size_value_label.setText(f"{value}%")
        self.preview_popup.set_scale_percent(value)
        if self.size_slider.isSliderDown():
            self._show_preview()
        self.pet_manager.set_pet_scale_percent(value)

    def _show_preview(self) -> None:
        if self.host_dialog is not None:
            anchor = self.host_dialog.mapToGlobal(QPoint(self.host_dialog.width() + 8, 80))
            self.preview_popup.move(anchor)
        self.preview_popup.show()
        self.preview_popup.raise_()

    def _hide_preview(self) -> None:
        self.preview_popup.hide()

    def hideEvent(self, event):
        self._hide_preview()
        super().hideEvent(event)
