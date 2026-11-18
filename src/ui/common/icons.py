"""SVG 矢量图标渲染系统（统一暖棕书卷风线条图标库）。"""
from PySide6.QtCore import QByteArray, QSize, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer


ICON_PATHS = {
    "memo": """
        <path d="M7 3.5h10a2 2 0 0 1 2 2v13a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2v-13a2 2 0 0 1 2-2Z"/>
        <path d="M9 7h6"/>
        <path d="M9 11h6"/>
        <path d="M9 15h4"/>
    """,
    "settings": """
        <path d="M12 8.5a3.5 3.5 0 1 0 0 7 3.5 3.5 0 0 0 0-7Z"/>
        <path d="M19.4 15a1.7 1.7 0 0 0 .34 1.88l.05.05a2 2 0 0 1-2.83 2.83l-.05-.05A1.7 1.7 0 0 0 15 19.4a1.7 1.7 0 0 0-1 1.55V21a2 2 0 0 1-4 0v-.07A1.7 1.7 0 0 0 9 19.38a1.7 1.7 0 0 0-1.88.34l-.05.05a2 2 0 0 1-2.83-2.83l.05-.05A1.7 1.7 0 0 0 4.6 15a1.7 1.7 0 0 0-1.55-1H3a2 2 0 0 1 0-4h.07A1.7 1.7 0 0 0 4.62 9a1.7 1.7 0 0 0-.34-1.88l-.05-.05a2 2 0 0 1 2.83-2.83l.05.05A1.7 1.7 0 0 0 9 4.6a1.7 1.7 0 0 0 1-1.55V3a2 2 0 0 1 4 0v.07A1.7 1.7 0 0 0 15 4.62a1.7 1.7 0 0 0 1.88-.34l.05-.05a2 2 0 0 1 2.83 2.83l-.05.05A1.7 1.7 0 0 0 19.4 9c.2.43.63.86 1.55 1H21a2 2 0 0 1 0 4h-.07A1.7 1.7 0 0 0 19.4 15Z"/>
    """,
    "trash": """
        <path d="M5 7h14"/>
        <path d="M10 11v6"/>
        <path d="M14 11v6"/>
        <path d="M9 7V5a1.5 1.5 0 0 1 1.5-1.5h3A1.5 1.5 0 0 1 15 5v2"/>
        <path d="M7 7l1 13h8l1-13"/>
    """,
    "minus": """
        <path d="M6 12h12"/>
    """,
    "close": """
        <path d="M7 7l10 10"/>
        <path d="M17 7 7 17"/>
    """,
    "edit": """
        <path d="M12 20h9"/>
        <path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L8 18l-4 1 1-4 11.5-11.5Z"/>
    """,
    "plus": """
        <path d="M12 5v14"/>
        <path d="M5 12h14"/>
    """,
    "search": """
        <circle cx="11" cy="11" r="6.5"/>
        <path d="m16 16 4.2 4.2"/>
    """,
    "sort": """
        <path d="M4 7h10"/>
        <path d="M4 12h7"/>
        <path d="M4 17h4"/>
        <path d="m15 14 3 3 3-3"/>
        <path d="M18 6v11"/>
    """,
    "pin": """
        <path d="M9 4h6l-1 6 3 3v2H7v-2l3-3-1-6Z"/>
        <path d="M12 15v6"/>
    """,
    "pin-filled": """
        <path fill="currentColor" d="M9 4h6l-1 6 3 3v2H7v-2l3-3-1-6Z"/>
        <path d="M12 15v6"/>
    """,
    "grip": """
        <circle cx="9" cy="6" r="1.2" fill="currentColor" stroke="none"/>
        <circle cx="15" cy="6" r="1.2" fill="currentColor" stroke="none"/>
        <circle cx="9" cy="12" r="1.2" fill="currentColor" stroke="none"/>
        <circle cx="15" cy="12" r="1.2" fill="currentColor" stroke="none"/>
        <circle cx="9" cy="18" r="1.2" fill="currentColor" stroke="none"/>
        <circle cx="15" cy="18" r="1.2" fill="currentColor" stroke="none"/>
    """,
    "clock": """
        <circle cx="12" cy="12" r="8.5"/>
        <path d="M12 7.5V12l3 2"/>
    """,
    "link": """
        <path d="M10 13a5 5 0 0 0 7.07 0l2.12-2.12a5 5 0 0 0-7.07-7.07L10.7 5.2"/>
        <path d="M14 11a5 5 0 0 0-7.07 0L4.8 13.12a5 5 0 0 0 7.07 7.07l1.41-1.41"/>
    """,
    "heart": """
        <path d="M12 20.5s-7-4.35-7-10a4.2 4.2 0 0 1 7-3.1 4.2 4.2 0 0 1 7 3.1c0 5.65-7 10-7 10Z"/>
    """,
    "sparkle": """
        <path d="m12 3 1.9 5.1L19 10l-5.1 1.9L12 17l-1.9-5.1L5 10l5.1-1.9L12 3Z"/>
    """,
    "book": """
        <path d="M5 4.5A2.5 2.5 0 0 1 7.5 2H19v18H7.5A2.5 2.5 0 0 0 5 22V4.5Z"/>
        <path d="M5 19.5A2.5 2.5 0 0 1 7.5 17H19"/>
    """,
    "check": """
        <path d="m5 12.5 4.5 4.5L19 7.5"/>
    """,
    "radio-unchecked": """
        <circle cx="12" cy="12" r="8"/>
    """,
    "radio-checked": """
        <circle cx="12" cy="12" r="8"/>
        <circle cx="12" cy="12" r="3.2" stroke-width="6"/>
    """,
    "folder": """
        <path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7Z"/>
    """,
    "copy": """
        <rect x="9" y="9" width="11" height="11" rx="2"/>
        <path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/>
    """,
    "arrow-up": """
        <path d="M12 19V5"/>
        <path d="m6 11 6-6 6 6"/>
    """,
    "arrow-down": """
        <path d="M12 5v14"/>
        <path d="m6 13 6 6 6-6"/>
    """,
    "tag": """
        <path d="M20.59 13.41 13.42 20.58a2 2 0 0 1-2.83 0L2 12V2h10l8.59 8.59a2 2 0 0 1 0 2.82Z"/>
        <circle cx="7" cy="7" r="1.4" fill="currentColor" stroke="none"/>
    """,
    "calendar": """
        <rect x="3" y="4" width="18" height="17" rx="2"/>
        <path d="M16 2v4"/>
        <path d="M8 2v4"/>
        <path d="M3 10h18"/>
    """,
    "laptop": """
        <rect x="4" y="5" width="16" height="11" rx="1.5"/>
        <path d="M2 19h20"/>
    """,
    "coffee": """
        <path d="M17 8h1a3 3 0 0 1 0 6h-1"/>
        <path d="M5 8h12v6a4 4 0 0 1-4 4H9a4 4 0 0 1-4-4V8Z"/>
        <path d="M8 3.5v2"/>
        <path d="M12 3.5v2"/>
    """,
    "moon": """
        <path d="M20 14.5A7.5 7.5 0 0 1 9.5 4a7.5 7.5 0 1 0 10.5 10.5Z"/>
    """,
    "award": """
        <circle cx="12" cy="8.5" r="5.5"/>
        <path d="m8.5 13-1.5 8 5-2.5 5 2.5-1.5-8"/>
    """,
    "lock": """
        <rect x="5" y="11" width="14" height="10" rx="2"/>
        <path d="M8 11V7a4 4 0 0 1 8 0v4"/>
    """,
    "eye-off": """
        <path d="M17.94 17.94A10.07 10.07 0 0 1 12 19c-6 0-9.5-7-9.5-7a17.6 17.6 0 0 1 4.56-5.44"/>
        <path d="M9.9 4.24A9.12 9.12 0 0 1 12 4c6 0 9.5 7 9.5 7a17.8 17.8 0 0 1-2.06 3.06"/>
        <path d="m3 3 18 18"/>
    """,
    "power": """
        <path d="M12 3v9"/>
        <path d="M18.36 6.64a9 9 0 1 1-12.73 0"/>
    """,
    "pet": """
        <circle cx="6.5" cy="9.5" r="1.8"/>
        <circle cx="17.5" cy="9.5" r="1.8"/>
        <circle cx="10" cy="6" r="1.7"/>
        <circle cx="14" cy="6" r="1.7"/>
        <path d="M8 16.2c0-2.2 1.8-4 4-4s4 1.8 4 4c0 1.6-1.3 2.5-4 2.5s-4-.9-4-2.5Z"/>
    """,
    "crown": """
        <path d="m3 7 4.5 5L12 5l4.5 7L21 7v11H3V7Z"/>
    """,
}


def svg_icon(name: str, color: str = "#8B5A2B", size: int = 24, stroke_width: float = 1.9) -> QIcon:
    paths = ICON_PATHS.get(name, ICON_PATHS["memo"]).replace("currentColor", color)
    svg = f"""
    <svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}" viewBox="0 0 24 24"
         fill="none" stroke="{color}" stroke-width="{stroke_width}" stroke-linecap="round" stroke-linejoin="round">
        {paths}
    </svg>
    """
    renderer = QSvgRenderer(QByteArray(svg.encode("utf-8")))
    dpr = 2.0
    phys_size = int(size * dpr)
    pixmap = QPixmap(QSize(phys_size, phys_size))
    pixmap.fill(Qt.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing)
    renderer.render(painter)
    painter.end()
    pixmap.setDevicePixelRatio(dpr)
    return QIcon(pixmap)
