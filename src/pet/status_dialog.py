"""思妤陪伴手账弹窗：无边框暖棕书卷风角色成长卡片、互动统计与成就徽章解锁墙。"""
import weakref

from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from pet.models import ACHIEVEMENTS, compute_level_info
from pet.renderers import BasePetRenderer, create_renderer_for_package
from ui.common.frameless import FramelessDialogBase
from ui.common.icons import svg_icon
from ui.common.theme import SCROLLBAR_WARM_QSS


class PortraitPreviewWidget(QWidget):
    """手账顶部的可互动实时立绘展示框（点击可轻抚摸头触发害羞与爱心粒子）。"""

    def __init__(self, pet_manager, parent=None):
        super().__init__(parent)
        self._pm_ref = weakref.ref(pet_manager)
        self._renderer: BasePetRenderer | None = None
        self.setFixedSize(92, 98)
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip("点我摸摸头～")
        self.reload_avatar()

    @property
    def pet_manager(self):
        return self._pm_ref()

    @property
    def renderer(self) -> BasePetRenderer | None:
        return self._renderer

    def reload_avatar(self) -> None:
        if self._renderer is not None:
            self._renderer.stop()
            self._renderer.deleteLater()
            self._renderer = None

        pkg = self.pet_manager.get_companion_package()
        self._renderer = create_renderer_for_package(pkg, parent=self)
        self._renderer.frame_updated.connect(self.update)
        self._renderer.start_default()
        if not self.isVisible():
            self._renderer.stop()
        self.update()

    def play_state(self, state: str) -> None:
        if self._renderer is not None:
            self._renderer.set_state(state, force=True, loop=False, return_to_idle=True, loops=2)

    def stop(self) -> None:
        if self._renderer is not None:
            self._renderer.stop()

    def showEvent(self, event):
        super().showEvent(event)
        if self._renderer is not None:
            self._renderer.resume()

    def hideEvent(self, event):
        super().hideEvent(event)
        if self._renderer is not None:
            self._renderer.stop()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.pet_manager.handle_headpat(from_menu=True)
            self.play_state("petting")
            event.accept()
            return
        super().mousePressEvent(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        # 柔和米白底衬圆角框
        painter.setBrush(Qt.NoBrush)
        painter.setPen(Qt.NoPen)
        if self._renderer is not None:
            inner = QRect(2, 2, self.width() - 4, self.height() - 4)
            self._renderer.paint(painter, inner, dpr=self.devicePixelRatioF(), scale_percent=90)
        painter.end()


class PetStatusDialog(FramelessDialogBase):
    """思妤陪伴手账主弹窗。"""

    def __init__(self, pet_manager, parent=None):
        super().__init__(title_text="思妤陪伴手账", width=446, height=556, enable_acrylic=False, parent=parent)
        self._pm_ref = weakref.ref(pet_manager)

        body = QWidget(self.container)
        body_layout = QVBoxLayout(body)
        body_layout.setContentsMargins(18, 14, 18, 16)
        body_layout.setSpacing(12)

        # 1) 顶部角色立绘与好感度等级卡片
        self.hero_card = QFrame()
        self.hero_card.setObjectName("heroCard")
        self.hero_card.setStyleSheet("""
            #heroCard {
                background-color: #FFFDF9;
                border: 1px solid #E3D0B9;
                border-radius: 12px;
            }
        """)
        hero_layout = QHBoxLayout(self.hero_card)
        hero_layout.setContentsMargins(12, 10, 14, 10)
        hero_layout.setSpacing(12)

        portrait_frame = QFrame()
        portrait_frame.setFixedSize(96, 102)
        portrait_frame.setStyleSheet("""
            QFrame {
                background-color: #FFF5E6;
                border: 1px solid #E7D4BC;
                border-radius: 10px;
            }
        """)
        p_layout = QVBoxLayout(portrait_frame)
        p_layout.setContentsMargins(2, 2, 2, 2)
        self.portrait_widget = PortraitPreviewWidget(self.pet_manager, portrait_frame)
        p_layout.addWidget(self.portrait_widget)
        hero_layout.addWidget(portrait_frame)

        info_col = QVBoxLayout()
        info_col.setSpacing(5)

        name_row = QHBoxLayout()
        name_row.setSpacing(8)
        self.char_name_label = QLabel("陆思妤")
        self.char_name_label.setStyleSheet("font-size: 16px; font-weight: bold; color: #4B3326;")
        self.level_badge_label = QLabel("Lv.1 初识书友")
        self.level_badge_label.setStyleSheet("""
            QLabel {
                background-color: #F5E2C4;
                color: #7A4B1E;
                border: 1px solid #DFB982;
                border-radius: 9px;
                padding: 2px 9px;
                font-size: 11px;
                font-weight: bold;
            }
        """)
        name_row.addWidget(self.char_name_label)
        name_row.addWidget(self.level_badge_label)
        name_row.addStretch()
        info_col.addLayout(name_row)

        self.companion_days_label = QLabel("")
        self.companion_days_label.setStyleSheet("font-size: 11px; color: #8A6A50;")
        info_col.addWidget(self.companion_days_label)

        self.affection_bar = QProgressBar()
        self.affection_bar.setRange(0, 100)
        self.affection_bar.setTextVisible(False)
        self.affection_bar.setFixedHeight(9)
        self.affection_bar.setStyleSheet("""
            QProgressBar {
                background-color: #EFE0CC;
                border: none;
                border-radius: 4px;
            }
            QProgressBar::chunk {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                    stop:0 #B87333, stop:1 #E0A64E);
                border-radius: 4px;
            }
        """)
        info_col.addWidget(self.affection_bar)

        self.affection_detail_label = QLabel("")
        self.affection_detail_label.setStyleSheet("font-size: 11px; color: #6F4E37;")
        info_col.addWidget(self.affection_detail_label)

        hero_layout.addLayout(info_col, 1)
        body_layout.addWidget(self.hero_card)

        # 2) 四项互动统计卡片
        stats_row = QHBoxLayout()
        stats_row.setSpacing(8)
        self._stat_value_labels: dict[str, QLabel] = {}
        stat_defs = [
            ("headpats", "摸头互动"),
            ("feeds", "投喂甜点"),
            ("tasks_cheered", "见证完成"),
            ("focus_sessions", "番茄专注"),
        ]
        for key, caption in stat_defs:
            card = QFrame()
            card.setObjectName("statCard")
            card.setStyleSheet("""
                #statCard {
                    background-color: #FFFDF9;
                    border: 1px solid #E6D5C1;
                    border-radius: 10px;
                }
            """)
            c_layout = QVBoxLayout(card)
            c_layout.setContentsMargins(6, 7, 6, 7)
            c_layout.setSpacing(2)

            val_lbl = QLabel("0")
            val_lbl.setAlignment(Qt.AlignCenter)
            val_lbl.setStyleSheet("font-size: 15px; font-weight: bold; color: #8B5A2B; background: transparent; border: none;")
            cap_lbl = QLabel(caption)
            cap_lbl.setAlignment(Qt.AlignCenter)
            cap_lbl.setStyleSheet("font-size: 11px; color: #7A5A42; background: transparent; border: none;")

            c_layout.addWidget(val_lbl)
            c_layout.addWidget(cap_lbl)
            self._stat_value_labels[key] = val_lbl
            stats_row.addWidget(card, 1)

        body_layout.addLayout(stats_row)

        # 3) 成就徽章解锁墙标题
        ach_header = QHBoxLayout()
        self.ach_title_label = QLabel("成就徽章墙")
        self.ach_title_label.setStyleSheet("font-size: 13px; font-weight: bold; color: #4B3326;")
        self.ach_count_label = QLabel("已解锁 0 / 12")
        self.ach_count_label.setStyleSheet("font-size: 11px; color: #8B5A2B; font-weight: bold;")
        ach_header.addWidget(self.ach_title_label)
        ach_header.addStretch()
        ach_header.addWidget(self.ach_count_label)
        body_layout.addLayout(ach_header)

        # 4) 成就徽章滚动网格
        self.scroll_area = QScrollArea()
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.scroll_area.setStyleSheet(f"QScrollArea {{ background: transparent; border: none; }} {SCROLLBAR_WARM_QSS}")

        self.ach_container = QWidget()
        self.ach_container.setStyleSheet("background: transparent;")
        self.ach_grid = QGridLayout(self.ach_container)
        self.ach_grid.setContentsMargins(0, 2, 4, 4)
        self.ach_grid.setHorizontalSpacing(8)
        self.ach_grid.setVerticalSpacing(8)
        self.scroll_area.setWidget(self.ach_container)
        body_layout.addWidget(self.scroll_area, 1)

        self.container_layout.addWidget(body, 1)

        self.pet_manager.stats_updated.connect(self.refresh_view)
        self.refresh_view()

    @property
    def pet_manager(self):
        return self._pm_ref()

    def refresh_view(self) -> None:
        stats = self.pet_manager.get_stats()
        lv_info = compute_level_info(stats.affection)

        pkg = self.pet_manager.get_companion_package()
        base_name = pkg.display_name.split("（")[0] if pkg.display_name else "陆思妤"
        self.char_name_label.setText(base_name)
        self.level_badge_label.setText(lv_info.badge_text)
        self.companion_days_label.setText(
            f"初遇于 {stats.first_met_date} · 已温暖陪伴 {stats.days_accompanied()} 天"
        )

        self.affection_bar.setValue(round(lv_info.progress_ratio * 100))
        if lv_info.next_affection is not None:
            remain = max(0, lv_info.next_affection - stats.affection)
            self.affection_detail_label.setText(
                f"好感度 {stats.affection} / {lv_info.next_affection}（再互动 +{remain} 升至下一阶）"
            )
        else:
            self.affection_detail_label.setText(f"好感度 {stats.affection} · 已达成满级专属守护羁绊")

        self._stat_value_labels["headpats"].setText(f"{stats.headpats} 次")
        self._stat_value_labels["feeds"].setText(f"{stats.feeds} 次")
        self._stat_value_labels["tasks_cheered"].setText(f"{stats.tasks_cheered} 项")
        self._stat_value_labels["focus_sessions"].setText(f"{stats.focus_sessions} 次")

        unlocked_set = set(stats.unlocked_achievements)
        self.ach_count_label.setText(f"已解锁 {len(unlocked_set)} / {len(ACHIEVEMENTS)}")

        while self.ach_grid.count():
            item = self.ach_grid.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        for idx, ach in enumerate(ACHIEVEMENTS):
            is_unlocked = ach.id in unlocked_set
            badge_card = self._build_achievement_card(ach, is_unlocked)
            self.ach_grid.addWidget(badge_card, idx // 2, idx % 2)

    @staticmethod
    def _build_achievement_card(ach, is_unlocked: bool) -> QFrame:
        card = QFrame()
        card.setObjectName("achBadgeCard")
        if is_unlocked:
            card.setStyleSheet("""
                #achBadgeCard {
                    background-color: #FFF7E6;
                    border: 1px solid #DFBE8A;
                    border-radius: 10px;
                }
            """)
        else:
            card.setStyleSheet("""
                #achBadgeCard {
                    background-color: rgba(239, 224, 204, 0.38);
                    border: 1px solid rgba(215, 193, 168, 0.68);
                    border-radius: 10px;
                }
            """)

        layout = QHBoxLayout(card)
        layout.setContentsMargins(9, 8, 9, 8)
        layout.setSpacing(8)

        icon_lbl = QLabel()
        icon_lbl.setFixedSize(28, 28)
        icon_lbl.setAlignment(Qt.AlignCenter)
        if is_unlocked:
            icon_lbl.setPixmap(svg_icon(ach.icon, "#B87333", 16).pixmap(16, 16))
        else:
            icon_lbl.setPixmap(svg_icon("lock", "#A38A73", 15).pixmap(15, 15))
        icon_lbl.setStyleSheet(
            "background: rgba(255, 253, 249, 0.82); border-radius: 14px; border: none;"
        )
        layout.addWidget(icon_lbl)

        text_col = QVBoxLayout()
        text_col.setSpacing(2)
        title_color = "#4B3326" if is_unlocked else "#8F745C"
        desc_color = "#7A5A42" if is_unlocked else "#A38A73"

        title_lbl = QLabel(ach.title)
        title_lbl.setStyleSheet(
            f"font-size: 12px; font-weight: bold; color: {title_color}; background: transparent; border: none;"
        )

        desc_lbl = QLabel(ach.desc)
        desc_lbl.setWordWrap(True)
        desc_lbl.setStyleSheet(f"font-size: 10px; color: {desc_color}; background: transparent; border: none;")

        text_col.addWidget(title_lbl)
        text_col.addWidget(desc_lbl)
        layout.addLayout(text_col, 1)
        return card

    def closeEvent(self, event):
        self.portrait_widget.stop()
        try:
            self.pet_manager.stats_updated.disconnect(self.refresh_view)
        except (RuntimeError, TypeError):
            pass
        super().closeEvent(event)
