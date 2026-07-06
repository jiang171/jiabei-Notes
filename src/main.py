import sys
import os
from PySide6.QtWidgets import QApplication

# 处理 PyInstaller 打包后的路径问题
if getattr(sys, 'frozen', False):
    # 打包后的 exe 环境，添加 exe 所在目录
    application_path = os.path.dirname(sys.executable)
    if application_path not in sys.path:
        sys.path.insert(0, application_path)

from ui.main_window import MainWindow

if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False) # Keep running when window is closed (minimized to tray)
    window = MainWindow()
    window.show()
    sys.exit(app.exec())
