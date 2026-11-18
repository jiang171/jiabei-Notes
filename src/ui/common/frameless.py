"""无边框圆角可拖拽弹窗基类与窗口圆角遮罩工具。"""
from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QBitmap, QColor, QFontMetrics, QPainter, QPainterPath, QPen, QRegion
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QFrame,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ui.common.icons import svg_icon
from ui.common.theme import SCROLLBAR_WARM_QSS


def apply_rounded_bitmap_mask(widget: QWidget, radius: int = 14) -> None:
    """为无边框窗口生成圆角遮罩。"""
    rect = widget.rect()
    if rect.width() <= 0 or rect.height() <= 0:
        return

    bitmap = QBitmap(rect.width(), rect.height())
    bitmap.fill(Qt.color0)

    painter = QPainter(bitmap)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.setBrush(Qt.color1)
    painter.setPen(Qt.NoPen)
    painter.drawRoundedRect(rect, radius, radius)
    painter.end()

    widget.setMask(QRegion(bitmap))


def create_horizontal_separator(margin_qss: str = "") -> QWidget:
    separator = QWidget()
    separator.setAttribute(Qt.WA_StyledBackground, True)
    separator.setFixedHeight(1)
    extra = f" margin: {margin_qss};" if margin_qss else ""
    separator.setStyleSheet(f"background-color: rgba(111, 78, 55, 0.14); border: none;{extra}")
    return separator


class WarmCheckBox(QCheckBox):
    """自绘抗锯齿暖棕复选框（彻底规避 Qt QSS 在中文路径/高分屏下 indicator 图片失效问题）。"""

    def __init__(self, text: str = "", *, circular: bool = False, box_size: int = 18, parent=None):
        super().__init__(text, parent)
        self._circular = bool(circular)
        self._box_size = int(box_size)
        self.setCursor(Qt.PointingHandCursor)
        self.setMouseTracking(True)
        if not text:
            self.setFixedSize(self._box_size + 4, self._box_size + 4)

    def sizeHint(self) -> QSize:
        text = self.text()
        if not text:
            return QSize(self._box_size + 4, self._box_size + 4)
        fm = QFontMetrics(self.font())
        w = self._box_size + 8 + fm.horizontalAdvance(text) + 4
        h = max(self._box_size + 4, fm.height() + 4)
        return QSize(w, h)

    def hitButton(self, pos) -> bool:
        return self.rect().contains(pos)

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)

        bs = float(self._box_size)
        text = self.text()
        x = 2.0 if not text else 1.0
        y = (self.height() - bs) / 2.0
        box_rect = QRectF(x, y, bs, bs)
        radius = bs / 2.0 if self._circular else 4.5

        checked = self.isChecked()
        hovered = self.underMouse() and self.isEnabled()

        if checked:
            fill = QColor("#6F4E37") if hovered else QColor("#8B5A2B")
            painter.setPen(QPen(fill, 1.6))
            painter.setBrush(fill)
            painter.drawRoundedRect(box_rect, radius, radius)

            # 绘制清晰圆润的白色对勾
            check_path = QPainterPath()
            check_path.moveTo(Point := QPointF(x + bs * 0.24, y + bs * 0.52))
            _ = Point
            check_path.lineTo(QPointF(x + bs * 0.43, y + bs * 0.71))
            check_path.lineTo(QPointF(x + bs * 0.77, y + bs * 0.31))
            pen = QPen(QColor("#FFFFFF"), 2.1, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
            painter.setPen(pen)
            painter.setBrush(Qt.NoBrush)
            painter.drawPath(check_path)
        else:
            border_c = QColor("#8B5A2B") if hovered else QColor("#CBB296")
            bg_c = QColor("#FFF8EE") if hovered else QColor(255, 253, 249, 215)
            painter.setPen(QPen(border_c, 1.6))
            painter.setBrush(bg_c)
            painter.drawRoundedRect(box_rect, radius, radius)

        if text:
            painter.setFont(self.font())
            fg = QColor("#5A3D2B") if self.isEnabled() else QColor("#B9A58F")
            painter.setPen(fg)
            text_rect = QRectF(x + bs + 8.0, 0.0, max(10.0, self.width() - (x + bs + 8.0)), float(self.height()))
            painter.drawText(text_rect, Qt.AlignVCenter | Qt.AlignLeft, text)

        painter.end()


class FramelessDialogBase(QDialog):
    """统一的暖棕书卷风无边框可拖拽对话框基类（带柔和投影与统一标题栏）。"""

    def __init__(self, title_text: str, width: int = 380, height: int = 420, enable_acrylic: bool = False, parent=None):
        super().__init__(parent)
        self._drag_pos = None

        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Dialog)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.resize(width, height)

        root_layout = QVBoxLayout(self)
        root_layout.setContentsMargins(12, 12, 12, 12)

        self.container = QWidget(self)
        self.container.setObjectName("dialogContainer")
        self.container.setStyleSheet(f"""
            #dialogContainer {{
                background-color: rgba(255, 248, 238, 248);
                border: 1px solid rgba(111, 78, 55, 0.22);
                border-radius: 14px;
            }}
            QLabel {{
                color: #4B3326;
                font-family: 'Microsoft YaHei', sans-serif;
            }}
            {SCROLLBAR_WARM_QSS}
        """)

        shadow = QGraphicsDropShadowEffect(self.container)
        shadow.setBlurRadius(22)
        shadow.setXOffset(0)
        shadow.setYOffset(4)
        shadow.setColor(QColor(75, 51, 38, 48))
        self.container.setGraphicsEffect(shadow)

        root_layout.addWidget(self.container)

        self.container_layout = QVBoxLayout(self.container)
        self.container_layout.setContentsMargins(0, 0, 0, 0)
        self.container_layout.setSpacing(0)

        self._setup_header(title_text)
        self.container_layout.addWidget(create_horizontal_separator())

        if enable_acrylic:
            self._apply_acrylic()

    def _setup_header(self, title_text: str):
        title_bar = QWidget()
        title_bar.setFixedHeight(46)
        title_bar.setStyleSheet("background: transparent;")

        title_layout = QHBoxLayout(title_bar)
        title_layout.setContentsMargins(20, 0, 14, 0)
        title_layout.setSpacing(10)

        self.header_title_label = QLabel(title_text)
        self.header_title_label.setStyleSheet(
            "font-size: 15px; font-weight: bold; color: #4B3326; background: transparent;"
        )
        title_layout.addWidget(self.header_title_label)
        title_layout.addStretch()

        self.header_extra_layout = QHBoxLayout()
        self.header_extra_layout.setSpacing(6)
        title_layout.addLayout(self.header_extra_layout)

        close_btn = QPushButton()
        close_btn.setIcon(svg_icon("close", "#7A5A42", 18))
        close_btn.setIconSize(QSize(18, 18))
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
                background-color: rgba(184, 115, 51, 0.22);
            }
        """)
        close_btn.clicked.connect(self.close)
        title_layout.addWidget(close_btn)

        self.container_layout.addWidget(title_bar)

    def _apply_acrylic(self):
        try:
            from platform_win.acrylic import set_acrylic_effect

            set_acrylic_effect(int(self.container.winId()))
        except (OSError, AttributeError, TypeError, ValueError):
            pass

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
