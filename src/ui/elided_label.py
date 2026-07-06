"""多行省略文本标签，供任务列表与回收站等复用。"""
from PySide6.QtWidgets import QWidget, QSizePolicy
from PySide6.QtGui import QFont, QFontMetrics, QTextLayout, QPainter, QColor


class ElidedLabel(QWidget):
    """支持多行省略号的标签 - 最多 max_lines 行，根据内容动态调整高度"""

    def __init__(self, text="", max_lines=3, parent=None):
        super().__init__(parent)
        self._text = text
        self._max_lines = max_lines
        self._font = QFont("Microsoft YaHei", 10)

        fm = QFontMetrics(self._font)
        self._line_height = fm.lineSpacing()

        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        self._update_height()

    def _update_height(self):
        fm = QFontMetrics(self._font)
        available_width = max(self.width(), 200)

        layout = QTextLayout(self._text, self._font)
        layout.beginLayout()

        line_count = 0
        for _ in range(self._max_lines):
            line = layout.createLine()
            if not line.isValid():
                break
            line.setLineWidth(available_width)
            line_count += 1

        layout.endLayout()

        actual_lines = min(line_count, self._max_lines)
        actual_lines = max(actual_lines, 1)
        self.setFixedHeight(self._line_height * actual_lines)

    def set_elided_text(self, text):
        self._text = text
        self._update_height()
        self.update()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._update_height()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setFont(self._font)
        painter.setPen(QColor("#4B3326"))

        fm = QFontMetrics(self._font)
        available_width = self.width()

        if available_width < 10:
            return

        layout = QTextLayout(self._text, self._font)
        layout.beginLayout()

        lines_drawn = []

        for i in range(self._max_lines):
            line = layout.createLine()
            if not line.isValid():
                break

            line.setLineWidth(available_width)

            start = line.textStart()
            length = line.textLength()
            line_text = self._text[start : start + length]

            if i == self._max_lines - 1:
                remaining_start = start + length
                if remaining_start < len(self._text):
                    ellipsis = "..."
                    while fm.horizontalAdvance(line_text + ellipsis) > available_width and len(line_text) > 0:
                        line_text = line_text[:-1]
                    line_text = line_text + ellipsis

            lines_drawn.append(line_text)

        layout.endLayout()

        y = 0
        for line_text in lines_drawn:
            painter.drawText(0, y + fm.ascent(), line_text)
            y += self._line_height
