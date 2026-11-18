"""全局快捷键管理服务（线程安全桥接至 Qt 主线程）。"""
import keyboard
from PySide6.QtCore import QObject, Signal
from PySide6.QtWidgets import QApplication


class GlobalHotkeyService(QObject):
    triggered = Signal()

    def __init__(self, hotkey="ctrl+alt+m", parent=None):
        super().__init__(parent)
        self.hotkey = hotkey
        self._registered = False

    def register(self):
        if self._registered:
            return
        try:
            keyboard.add_hotkey(self.hotkey, self.triggered.emit)
            self._registered = True
            app = QApplication.instance()
            if app is not None:
                app.aboutToQuit.connect(self.unregister)
        except Exception as e:
            print(f"Hotkey Error: {e}")

    def unregister(self):
        if not self._registered:
            return
        try:
            keyboard.remove_hotkey(self.hotkey)
        except Exception:
            pass
        self._registered = False
