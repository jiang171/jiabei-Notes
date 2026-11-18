"""桌宠浮动对话气泡控件：支持平滑淡入淡出过渡、暖棕米白书卷卡片与成就解锁金辉高亮样式。"""
from typing import Callable

from PySide6.QtCore import QEasingCurve, QPoint, QPropertyAnimation, QRect, Qt, QTimer
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget

from pet.effects import get_available_screen_rect


NORMAL_BUBBLE_QSS = """
    QLabel {
        background-color: rgba(255, 248, 238, 248);
        color: #4B3326;
        border: 1px solid rgba(139, 90, 43, 0.38);
        border-radius: 11px;
        padding: 8px 13px;
        font-size: 12px;
        font-family: 'Microsoft YaHei', sans-serif;
    }
"""

ACHIEVEMENT_BUBBLE_QSS = """
    QLabel {
        background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
            stop:0 rgba(255, 252, 242, 252),
            stop:1 rgba(252, 236, 200, 250));
        color: #5A3616;
        border: 1.5px solid #CFA04B;
        border-radius: 11px;
        padding: 9px 14px;
        font-size: 12px;
        font-weight: bold;
        font-family: 'Microsoft YaHei', sans-serif;
    }
"""

POMODORO_BUBBLE_QSS = """
    QLabel {
        background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
            stop:0 rgba(255, 250, 242, 252),
            stop:1 rgba(249, 230, 206, 250));
        color: #4B3326;
        border: 1.5px solid #B87333;
        border-radius: 11px;
        padding: 9px 14px;
        font-size: 12px;
        font-weight: bold;
        font-family: 'Microsoft YaHei', sans-serif;
    }
"""


class PetBubble(QWidget):
    """显示在桌宠头顶或侧边的暖棕书卷风对话气泡（自绘柔和投影，零 QGraphicsEffect 句柄开销）。"""

    def __init__(self, parent=None, enabled_checker: Callable[[], bool] | None = None):
        super().__init__(parent)
        self._enabled_checker = enabled_checker
        self._current_kind = "normal"

        self.setWindowFlags(
            Qt.Tool
            | Qt.FramelessWindowHint
            | Qt.WindowStaysOnTopHint
            | Qt.WindowDoesNotAcceptFocus
        )
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 5, 6, 8)

        self.label = QLabel("", self)
        self.label.setWordWrap(True)
        self.label.setMaximumWidth(226)
        self.label.setStyleSheet(NORMAL_BUBBLE_QSS)
        layout.addWidget(self.label)

        self._hide_timer = QTimer(self)
        self._hide_timer.setSingleShot(True)
        self._hide_timer.timeout.connect(self._start_fade_out)

        self._fade_anim = QPropertyAnimation(self, b"windowOpacity", self)
        self._fade_anim.setEasingCurve(QEasingCurve.OutCubic)
        self._fade_anim.finished.connect(self._on_fade_finished)
        self._fading_out = False

    @property
    def current_kind(self) -> str:
        return self._current_kind

    def set_enabled_checker(self, checker: Callable[[], bool] | None) -> None:
        self._enabled_checker = checker

    def _apply_style(self, kind: str) -> None:
        self._current_kind = kind
        if kind == "achievement":
            self.label.setStyleSheet(ACHIEVEMENT_BUBBLE_QSS)
        elif kind == "pomodoro":
            self.label.setStyleSheet(POMODORO_BUBBLE_QSS)
        else:
            self.label.setStyleSheet(NORMAL_BUBBLE_QSS)

    def paintEvent(self, event):
        # 绘制轻量柔和底影，避免在透明分层窗口上使用 QGraphicsDropShadowEffect 引发平台闪烁或句柄泄漏
        rect = self.label.geometry()
        if rect.width() > 4 and rect.height() > 4:
            painter = QPainter(self)
            painter.setRenderHint(QPainter.Antialiasing, True)
            painter.setPen(Qt.NoPen)
            for expand, alpha in ((3, 12), (2, 20), (1, 28)):
                shadow_rect = rect.adjusted(-expand, -expand + 2, expand, expand + 2)
                painter.setBrush(QColor(75, 51, 38, alpha))
                painter.drawRoundedRect(shadow_rect, 12 + expand, 12 + expand)
            painter.end()
        super().paintEvent(event)

    def show_message(
        self,
        text: str,
        anchor_global_rect: QRect,
        duration_ms: int = 3600,
        *,
        kind: str = "normal",
        force: bool = False,
    ) -> bool:
        """显示气泡消息；若普通气泡被用户关闭则静默跳过（成就解锁与番茄钟完成除外）。"""
        if not text:
            return False

        bypass_mute = force or kind in ("achievement", "pomodoro")
        if not bypass_mute and self._enabled_checker is not None:
            if not self._enabled_checker():
                return False

        self._hide_timer.stop()
        if self._fade_anim.state() == QPropertyAnimation.Running:
            self._fade_anim.stop()
        self._fading_out = False

        self._apply_style(kind)
        self.label.setText(text)
        self.label.adjustSize()
        self.adjustSize()

        screen = get_available_screen_rect(anchor_global_rect.center())
        bw, bh = self.width(), self.height()

        anchor_cx = max(screen.left() + 24, min(anchor_global_rect.center().x(), screen.right() - 24))
        x = anchor_cx - bw // 2
        y = anchor_global_rect.top() - bh - 4

        if y < screen.top() + 8:
            y = max(screen.top() + 8, anchor_global_rect.top() + 6)
            if anchor_global_rect.center().x() > screen.center().x():
                x = anchor_global_rect.left() - bw - 6
            else:
                x = anchor_global_rect.right() + 6

        x = max(screen.left() + 8, min(x, screen.left() + screen.width() - bw - 8))
        y = max(screen.top() + 8, min(y, screen.top() + screen.height() - bh - 8))

        self.move(QPoint(x, y))
        if not self.isVisible():
            self.setWindowOpacity(0.0)
            self.show()
        self.raise_()

        self._fade_anim.setDuration(160)
        self._fade_anim.setStartValue(self.windowOpacity())
        self._fade_anim.setEndValue(1.0)
        self._fade_anim.start()

        hold_ms = max(600, int(duration_ms))
        if kind in ("achievement", "pomodoro") and duration_ms == 3600:
            hold_ms = 4500
        self._hide_timer.start(hold_ms)
        return True

    def _start_fade_out(self) -> None:
        if not self.isVisible():
            return
        if self._fade_anim.state() == QPropertyAnimation.Running:
            self._fade_anim.stop()
        self._fading_out = True
        self._fade_anim.setDuration(190)
        self._fade_anim.setStartValue(self.windowOpacity())
        self._fade_anim.setEndValue(0.0)
        self._fade_anim.start()

    def _on_fade_finished(self) -> None:
        if self._fading_out:
            self._fading_out = False
            super().hide()
            self.setWindowOpacity(1.0)

    def close_immediately(self) -> None:
        self._hide_timer.stop()
        if self._fade_anim.state() == QPropertyAnimation.Running:
            self._fade_anim.stop()
        self._fading_out = False
        super().hide()
        self.setWindowOpacity(1.0)

    def dispose(self) -> None:
        self._enabled_checker = None
        self.close_immediately()
        self.close()
        self.deleteLater()

    def hide(self) -> None:
        self.close_immediately()
