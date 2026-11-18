"""多行省略文本标签：支持真实换行符、搜索关键词高亮与删除线样式。"""
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QTextLayout
from PySide6.QtWidgets import QSizePolicy, QWidget


class ElidedLabel(QWidget):
    """支持多行省略号的标签 - 最多 max_lines 行，根据内容动态调整高度，鼠标事件透传给父卡片。"""

    def __init__(self, text: str = "", max_lines: int = 3, parent=None):
        super().__init__(parent)
        self._raw_text = text or ""
        self._max_lines = max(1, int(max_lines))
        self._font = QFont("Microsoft YaHei", 10)
        self._text_color = QColor("#4B3326")
        self._highlight_keyword = ""
        self._strikethrough = False

        # 让卡片上的单击、双击置顶、拖拽重排在文字区域也完全生效
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)

        fm = QFontMetrics(self._font)
        self._line_height = fm.lineSpacing() + 2

        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        self._update_height()

    def _normalized_layout_text(self) -> str:
        # QTextLayout 需要 Unicode LineSeparator (\u2028) 才能识别硬换行
        return self._raw_text.replace("\r\n", "\n").replace("\r", "\n").replace("\n", "\u2028")

    def _compute_lines(self, available_width: int) -> list[str]:
        layout_text = self._normalized_layout_text()
        if not layout_text:
            return [""]

        fm = QFontMetrics(self._font)
        layout = QTextLayout(layout_text, self._font)
        layout.beginLayout()

        lines_drawn: list[str] = []
        for i in range(self._max_lines):
            line = layout.createLine()
            if not line.isValid():
                break
            line.setLineWidth(available_width)
            start = line.textStart()
            length = line.textLength()
            # 去掉行尾的硬换行控制符，避免绘制出方块
            line_text = layout_text[start : start + length].rstrip("\u2028")

            if i == self._max_lines - 1:
                remaining_start = start + length
                if remaining_start < len(layout_text):
                    ellipsis = "..."
                    while fm.horizontalAdvance(line_text + ellipsis) > available_width and len(line_text) > 0:
                        line_text = line_text[:-1]
                    line_text = line_text + ellipsis

            lines_drawn.append(line_text)

        layout.endLayout()
        return lines_drawn or [""]

    def _update_height(self):
        available_width = max(self.width(), 210)
        lines = self._compute_lines(available_width)
        actual_lines = max(1, min(len(lines), self._max_lines))
        self.setFixedHeight(self._line_height * actual_lines)

    def set_elided_text(self, text: str):
        self._raw_text = text or ""
        self._update_height()
        self.update()

    def set_highlight_keyword(self, keyword: str):
        kw = (keyword or "").strip()
        if kw != self._highlight_keyword:
            self._highlight_keyword = kw
            self.update()

    def set_strikethrough(self, enabled: bool, muted: bool = True):
        self._strikethrough = bool(enabled)
        self._font.setStrikeOut(self._strikethrough)
        self._text_color = QColor("#9A7A5F" if (enabled and muted) else "#4B3326")
        self.update()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._update_height()

    def paintEvent(self, event):
        available_width = self.width()
        if available_width < 10:
            return

        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setFont(self._font)
        fm = QFontMetrics(self._font)

        lines_drawn = self._compute_lines(available_width)
        kw = self._highlight_keyword.lower()

        y = 0
        for line_text in lines_drawn:
            if kw and line_text:
                lower_line = line_text.lower()
                search_start = 0
                while True:
                    idx = lower_line.find(kw, search_start)
                    if idx == -1:
                        break
                    prefix_w = fm.horizontalAdvance(line_text[:idx])
                    match_w = fm.horizontalAdvance(line_text[idx : idx + len(kw)])
                    hl_rect = QRectF(prefix_w - 1, y + 1, match_w + 2, self._line_height - 2)
                    painter.save()
                    painter.setPen(Qt.NoPen)
                    painter.setBrush(QColor(243, 156, 18, 72))
                    painter.drawRoundedRect(hl_rect, 3, 3)
                    painter.restore()
                    search_start = idx + max(1, len(kw))

            painter.setPen(self._text_color)
            painter.drawText(0, y + fm.ascent() + 1, line_text)
            y += self._line_height
        painter.end()
