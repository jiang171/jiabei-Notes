"""回收站对话框组件（支持剩余清除倒计时展示与一键二次确认清空）。"""
from datetime import datetime, timedelta
import math

from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from ui.common.animations import fade_out_and_call
from ui.common.elided_label import ElidedLabel
from ui.common.frameless import FramelessDialogBase
from ui.common.icons import svg_icon
from ui.common.theme import PRIMARY_BUTTON_QSS, SCROLLBAR_WARM_QSS, SECONDARY_BUTTON_QSS


class _ConfirmClearDialog(FramelessDialogBase):
    """暖棕书卷风二次确认弹窗。"""

    def __init__(self, task_count: int, parent=None):
        super().__init__(title_text="清空回收站", width=320, height=185, enable_acrylic=False, parent=parent)

        body = QWidget()
        layout = QVBoxLayout(body)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(12)

        msg = QLabel(f"确定要彻底清空回收站中的 {task_count} 条已完成记录吗？\n清空后将无法恢复。")
        msg.setWordWrap(True)
        msg.setStyleSheet("font-size: 13px; color: #5A3D2B; line-height: 1.5;")
        layout.addWidget(msg)
        layout.addStretch()

        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)
        btn_row.addStretch()

        cancel_btn = QPushButton("取消")
        cancel_btn.setFixedHeight(30)
        cancel_btn.setCursor(Qt.PointingHandCursor)
        cancel_btn.setStyleSheet(SECONDARY_BUTTON_QSS)
        cancel_btn.clicked.connect(self.reject)

        confirm_btn = QPushButton("彻底清空")
        confirm_btn.setFixedHeight(30)
        confirm_btn.setCursor(Qt.PointingHandCursor)
        confirm_btn.setStyleSheet(
            PRIMARY_BUTTON_QSS.replace("#8B5A2B", "#C95B42").replace("#6F4E37", "#B24B34")
        )
        confirm_btn.clicked.connect(self.accept)

        btn_row.addWidget(cancel_btn)
        btn_row.addWidget(confirm_btn)
        layout.addLayout(btn_row)

        self.container_layout.addWidget(body)


class RecycleBinDialog(FramelessDialogBase):
    """回收站管理弹窗（展示已完成记录、剩余保留时长、单条恢复/删除与一键清空）。"""

    def __init__(self, data_manager, parent=None):
        super().__init__(title_text="回收站", width=448, height=540, enable_acrylic=True, parent=parent)
        self.data_manager = data_manager

        # 标题栏右侧轻量「清空回收站」按钮（有任务时显示）
        self.clear_all_btn = QPushButton(" 清空回收站")
        self.clear_all_btn.setIcon(svg_icon("trash", "#C95B42", 14))
        self.clear_all_btn.setIconSize(QSize(14, 14))
        self.clear_all_btn.setFixedHeight(26)
        self.clear_all_btn.setCursor(Qt.PointingHandCursor)
        self.clear_all_btn.setStyleSheet("""
            QPushButton {
                background-color: rgba(201, 91, 66, 0.08);
                color: #C95B42;
                border: 1px solid rgba(201, 91, 66, 0.35);
                border-radius: 6px;
                padding: 0 10px;
                font-size: 12px;
                font-family: 'Microsoft YaHei', sans-serif;
            }
            QPushButton:hover {
                background-color: #FDF0ED;
                border-color: #C95B42;
            }
        """)
        self.clear_all_btn.clicked.connect(self._on_clear_all_clicked)
        self.header_extra_layout.addWidget(self.clear_all_btn)

        body_widget = QWidget()
        body_layout = QVBoxLayout(body_widget)
        body_layout.setContentsMargins(18, 12, 18, 18)
        body_layout.setSpacing(10)

        tip_row = QHBoxLayout()
        tip_label = QLabel("已完成的备忘录将在 24 小时后自动清理")
        tip_label.setStyleSheet("font-size: 12px; color: #7A5A42;")
        self.count_label = QLabel("")
        self.count_label.setStyleSheet("font-size: 12px; color: #9A7A5F;")
        tip_row.addWidget(tip_label)
        tip_row.addStretch()
        tip_row.addWidget(self.count_label)
        body_layout.addLayout(tip_row)

        self.scroll_area = QScrollArea()
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setStyleSheet(f"QScrollArea {{ background: transparent; border: none; }} {SCROLLBAR_WARM_QSS}")
        self.scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)

        self.content_widget = QWidget()
        self.content_widget.setStyleSheet("background: transparent;")
        self.content_layout = QVBoxLayout(self.content_widget)
        self.content_layout.setAlignment(Qt.AlignTop)
        self.content_layout.setContentsMargins(0, 0, 2, 0)
        self.content_layout.setSpacing(8)
        self.scroll_area.setWidget(self.content_widget)

        body_layout.addWidget(self.scroll_area, 1)
        self.container_layout.addWidget(body_widget, 1)

        self.load_tasks()

    @staticmethod
    def _format_completed_meta(completed_iso: str | None) -> str:
        if not completed_iso:
            return "已完成 · 剩余 24 小时自动清除"
        try:
            completed_at = datetime.fromisoformat(str(completed_iso))
            now = datetime.now(completed_at.tzinfo) if completed_at.tzinfo else datetime.now()
            expire_at = completed_at + timedelta(hours=24)
            rem_secs = max(0.0, (expire_at - now).total_seconds())
            hours_left = max(1, math.ceil(rem_secs / 3600.0))
            time_str = completed_at.strftime("%m-%d %H:%M")
            return f"完成于 {time_str}  ·  剩余 {hours_left} 小时自动清除"
        except (TypeError, ValueError):
            return "已完成 · 剩余 24 小时自动清除"

    def load_tasks(self) -> None:
        while self.content_layout.count():
            item = self.content_layout.takeAt(0)
            w = item.widget()
            if w is not None:
                w.hide()
                w.setParent(None)
                w.deleteLater()

        tasks = self.data_manager.get_recycle_bin_tasks()
        self.clear_all_btn.setVisible(bool(tasks))
        self.count_label.setText(f"共 {len(tasks)} 条" if tasks else "")

        if not tasks:
            empty_box = QWidget()
            empty_layout = QVBoxLayout(empty_box)
            empty_layout.setContentsMargins(20, 60, 20, 60)
            empty_layout.setSpacing(10)

            icon_badge = QLabel()
            icon_badge.setFixedSize(62, 62)
            icon_badge.setAlignment(Qt.AlignCenter)
            icon_badge.setPixmap(svg_icon("trash", "#C28A45", 30, stroke_width=1.7).pixmap(30, 30))
            icon_badge.setStyleSheet("""
                QLabel {
                    background-color: rgba(194, 138, 69, 0.12);
                    border: 1px solid rgba(194, 138, 69, 0.22);
                    border-radius: 31px;
                }
            """)
            empty_layout.addWidget(icon_badge, 0, Qt.AlignCenter)

            empty_title = QLabel("回收站空空如也")
            empty_title.setAlignment(Qt.AlignCenter)
            empty_title.setStyleSheet("color: #5A3D2B; font-size: 14px; font-weight: bold;")
            empty_layout.addWidget(empty_title)

            empty_sub = QLabel("勾选完成的备忘录会在此暂存 24 小时，方便随时找回")
            empty_sub.setAlignment(Qt.AlignCenter)
            empty_sub.setWordWrap(True)
            empty_sub.setStyleSheet("color: #9A7A5F; font-size: 12px;")
            empty_layout.addWidget(empty_sub)

            self.content_layout.addWidget(empty_box)
            return

        for task in tasks:
            item_widget = QWidget()
            item_widget.setObjectName("recycleCard")
            item_widget.setAttribute(Qt.WA_StyledBackground, True)
            item_widget.setStyleSheet("""
                #recycleCard {
                    background-color: #FFFDF9;
                    border-radius: 10px;
                    border: 1px solid rgba(111, 78, 55, 0.14);
                }
                #recycleCard:hover {
                    background-color: #FFF2DF;
                    border: 1px solid rgba(139, 90, 43, 0.28);
                }
            """)

            h_layout = QHBoxLayout(item_widget)
            h_layout.setContentsMargins(14, 11, 12, 11)
            h_layout.setSpacing(10)

            info_layout = QVBoxLayout()
            info_layout.setSpacing(5)
            info_layout.setContentsMargins(0, 0, 0, 0)

            content_label = ElidedLabel(task.get("content", ""), max_lines=3)
            content_label.set_strikethrough(True, muted=False)
            info_layout.addWidget(content_label)

            meta_text = self._format_completed_meta(task.get("completed_at"))
            time_label = QLabel(meta_text)
            time_label.setWordWrap(True)
            time_label.setStyleSheet("font-size: 11px; color: #8A6A4F; background: transparent; border: none;")
            info_layout.addWidget(time_label)

            h_layout.addLayout(info_layout, 1)

            btn_layout = QVBoxLayout()
            btn_layout.setSpacing(5)
            btn_layout.setAlignment(Qt.AlignVCenter)

            restore_btn = QPushButton("恢复")
            restore_btn.setFixedSize(52, 24)
            restore_btn.setCursor(Qt.PointingHandCursor)
            restore_btn.setStyleSheet("""
                QPushButton {
                    background-color: #8B5A2B;
                    color: white;
                    border: none;
                    border-radius: 5px;
                    font-size: 12px;
                }
                QPushButton:hover {
                    background-color: #6F4E37;
                }
            """)
            restore_btn.clicked.connect(lambda _checked=False, t=task, w=item_widget: self.restore_task(t, w))
            btn_layout.addWidget(restore_btn)

            delete_btn = QPushButton("删除")
            delete_btn.setFixedSize(52, 24)
            delete_btn.setCursor(Qt.PointingHandCursor)
            delete_btn.setStyleSheet("""
                QPushButton {
                    background-color: transparent;
                    color: #B87333;
                    border: 1px solid rgba(184, 115, 51, 0.55);
                    border-radius: 5px;
                    font-size: 12px;
                }
                QPushButton:hover {
                    background-color: #C95B42;
                    border-color: #C95B42;
                    color: white;
                }
            """)
            delete_btn.clicked.connect(lambda _checked=False, t=task, w=item_widget: self.delete_task(t, w))
            btn_layout.addWidget(delete_btn)

            h_layout.addLayout(btn_layout)
            self.content_layout.addWidget(item_widget)

    def _on_clear_all_clicked(self) -> None:
        tasks = self.data_manager.get_recycle_bin_tasks()
        if not tasks:
            return
        confirm_dlg = _ConfirmClearDialog(len(tasks), parent=self)
        if confirm_dlg.exec():
            clear_fn = getattr(self.data_manager, "clear_recycle_bin", None)
            if callable(clear_fn):
                clear_fn()
            else:
                for t in list(tasks):
                    self.data_manager.delete_permanently(t["id"])
            self.load_tasks()

    def restore_task(self, task: dict, card_widget: QWidget | None = None) -> None:
        def _do_restore():
            self.data_manager.restore_task(task["id"])
            self.load_tasks()

        if card_widget is not None:
            fade_out_and_call(card_widget, _do_restore, duration_ms=160)
        else:
            _do_restore()

    def delete_task(self, task: dict, card_widget: QWidget | None = None) -> None:
        def _do_delete():
            self.data_manager.delete_permanently(task["id"])
            self.load_tasks()

        if card_widget is not None:
            fade_out_and_call(card_widget, _do_delete, duration_ms=160)
        else:
            _do_delete()
