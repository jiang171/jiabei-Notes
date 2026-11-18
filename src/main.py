"""加贝备忘录应用入口（内置 QLocalServer/QLocalSocket 单实例防多开与主窗口唤醒守护）。"""
import os
import sys

from PySide6.QtGui import QIcon
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication

# 确保源码与 PyInstaller 打包环境下 src 目录均在导入路径中
_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

if getattr(sys, "frozen", False):
    _APP_DIR = os.path.dirname(sys.executable)
    if _APP_DIR not in sys.path:
        sys.path.insert(0, _APP_DIR)

from core.paths import resolve_asset_path
from ui.main_window import MainWindow

SINGLE_INSTANCE_SERVER_NAME = "JiabeiDesktopMemo_SingleInstance"


def _notify_existing_instance(server_name: str = SINGLE_INSTANCE_SERVER_NAME) -> bool:
    """探测是否已有运行中的实例；若有则发送 SUMMON 指令唤醒原窗口并返回 True。"""
    socket = QLocalSocket()
    socket.connectToServer(server_name)
    if socket.waitForConnected(400):
        socket.write(b"SUMMON\n")
        socket.flush()
        socket.waitForBytesWritten(400)
        socket.disconnectFromServer()
        return True
    return False


def _create_single_instance_server(window: MainWindow, app: QApplication, server_name: str = SINGLE_INSTANCE_SERVER_NAME) -> QLocalServer:
    """创建单实例本地监听服务，收到新进程 SUMMON 信号时自动唤醒并展开备忘录主窗口。"""
    QLocalServer.removeServer(server_name)
    server = QLocalServer(app)

    def _on_new_connection():
        while server.hasPendingConnections():
            conn = server.nextPendingConnection()
            if conn is None:
                continue
            conn.waitForReadyRead(200)
            payload = bytes(conn.readAll()).decode("utf-8", errors="ignore").strip().upper()
            conn.disconnectFromServer()
            conn.deleteLater()
            if not payload or "SUMMON" in payload:
                window.events.memo_summon_requested.emit()

    server.newConnection.connect(_on_new_connection)
    server.listen(server_name)
    app.aboutToQuit.connect(server.close)
    return server


def main() -> None:
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)  # 关闭主窗口后仍常驻系统托盘 / 桌面桌宠

    # 单实例防多开保护：防止双开抢占全局热键或并发覆盖 tasks.json
    if _notify_existing_instance():
        sys.exit(0)

    icon_path = resolve_asset_path("icon.png")
    if icon_path:
        app.setWindowIcon(QIcon(icon_path))

    window = MainWindow()
    _single_server = _create_single_instance_server(window, app)
    window._single_instance_server = _single_server
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
