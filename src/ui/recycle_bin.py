from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QScrollArea, QWidget, QFrame,
)
from PySide6.QtCore import Qt, QPoint
from datetime import datetime

from ui.elided_label import ElidedLabel


class RecycleBinDialog(QDialog):
    def __init__(self, data_manager, parent=None):
        super().__init__(parent)
        self.data_manager = data_manager
        self._drag_pos = None
        
        # 无边框窗口
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Dialog)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.resize(420, 550)
        
        # 创建主容器
        self.container = QWidget(self)
        self.container.setObjectName("container")
        self.container.setStyleSheet("""
            #container {
                background-color: rgba(255, 255, 255, 240);
                border-radius: 12px;
                border: 1px solid rgba(0, 0, 0, 0.08);
            }
        """)
        
        # 主布局
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(10, 10, 10, 10)
        main_layout.addWidget(self.container)
        
        # 容器布局
        self.layout = QVBoxLayout(self.container)
        self.layout.setContentsMargins(0, 0, 0, 0)
        self.layout.setSpacing(0)
        
        # 标题栏
        self._setup_title_bar()
        
        # 分隔线
        separator = QFrame()
        separator.setFrameShape(QFrame.HLine)
        separator.setStyleSheet("background-color: rgba(0, 0, 0, 0.08); max-height: 1px;")
        self.layout.addWidget(separator)
        
        # 内容区域
        content_widget = QWidget()
        content_layout = QVBoxLayout(content_widget)
        content_layout.setContentsMargins(20, 15, 20, 20)
        content_layout.setSpacing(10)
        
        # 提示信息
        tip_label = QLabel("已完成的任务将在 24 小时后自动清除")
        tip_label.setStyleSheet("font-size: 12px; color: #888;")
        content_layout.addWidget(tip_label)
        
        # 滚动区域
        self.scroll_area = QScrollArea()
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setStyleSheet("background: transparent; border: none;")
        self.scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.content_widget = QWidget()
        self.content_widget.setStyleSheet("background: transparent;")
        self.content_layout = QVBoxLayout(self.content_widget)
        self.content_layout.setContentsMargins(0, 0, 0, 0)
        self.content_layout.setSpacing(8)
        self.scroll_area.setWidget(self.content_widget)
        
        content_layout.addWidget(self.scroll_area)
        self.layout.addWidget(content_widget)
        
        self.load_tasks()
        
        # 设置毛玻璃效果
        self._setup_acrylic()
    
    def _setup_title_bar(self):
        """设置标题栏"""
        title_bar = QWidget()
        title_bar.setFixedHeight(45)
        title_bar.setStyleSheet("background: transparent;")
        
        title_layout = QHBoxLayout(title_bar)
        title_layout.setContentsMargins(20, 0, 15, 0)
        title_layout.setSpacing(10)
        
        # 标题
        title_label = QLabel("回收站")
        title_label.setStyleSheet("""
            font-size: 16px;
            font-weight: bold;
            color: #333;
            background: transparent;
        """)
        title_layout.addWidget(title_label)
        title_layout.addStretch()
        
        # 关闭按钮
        close_btn = QPushButton("×")
        close_btn.setFixedSize(28, 28)
        close_btn.setCursor(Qt.PointingHandCursor)
        close_btn.setStyleSheet("""
            QPushButton {
                background-color: transparent;
                color: #666;
                border: none;
                border-radius: 14px;
                font-size: 18px;
            }
            QPushButton:hover {
                background-color: #FF5F57;
                color: white;
            }
        """)
        close_btn.clicked.connect(self.close)
        title_layout.addWidget(close_btn)
        
        self.layout.addWidget(title_bar)
    
    def _setup_acrylic(self):
        """设置毛玻璃效果（非 Windows 或 API 不可用时静默跳过）"""
        try:
            from ui.acrylic import set_acrylic_effect

            set_acrylic_effect(self.container.winId().__int__())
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
        
    def load_tasks(self):
        # 清空
        while self.content_layout.count():
            item = self.content_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
                
        tasks = self.data_manager.get_recycle_bin_tasks()
        
        if not tasks:
            empty_label = QLabel("回收站为空")
            empty_label.setAlignment(Qt.AlignCenter)
            empty_label.setStyleSheet("color: #999; font-size: 14px; padding: 50px;")
            self.content_layout.addWidget(empty_label)
            return
            
        for i, task in enumerate(tasks):
            item_widget = QWidget()
            item_widget.setStyleSheet("""
                QWidget {
                    background-color: white;
                    border-radius: 10px;
                    border: 1px solid rgba(0, 0, 0, 0.06);
                }
                QWidget:hover {
                    background-color: #FAFAFA;
                    border: 1px solid rgba(74, 144, 217, 0.2);
                }
            """)
            
            h_layout = QHBoxLayout(item_widget)
            h_layout.setContentsMargins(15, 12, 15, 12)
            h_layout.setSpacing(10)
            
            # 内容区
            content_layout = QVBoxLayout()
            content_layout.setSpacing(4)
            content_layout.setContentsMargins(0, 0, 0, 0)
            
            # 使用 ElidedLabel 显示内容
            content_label = ElidedLabel(task["content"], max_lines=3)
            content_layout.addWidget(content_label)
            
            # 完成时间
            if task.get("completed_at"):
                try:
                    completed_at = datetime.fromisoformat(str(task["completed_at"]))
                    time_str = completed_at.strftime("%m-%d %H:%M")
                    time_label = QLabel(f"完成于 {time_str}")
                    time_label.setStyleSheet("font-size: 11px; color: #888; background: transparent;")
                    content_layout.addWidget(time_label)
                except (ValueError, TypeError):
                    pass
            
            h_layout.addLayout(content_layout, 1)
            
            # 按钮区
            btn_layout = QHBoxLayout()
            btn_layout.setSpacing(6)
            
            restore_btn = QPushButton("恢复")
            restore_btn.setFixedSize(50, 26)
            restore_btn.setCursor(Qt.PointingHandCursor)
            restore_btn.setStyleSheet("""
                QPushButton {
                    background-color: #4A90D9;
                    color: white;
                    border: none;
                    border-radius: 4px;
                    font-size: 12px;
                }
                QPushButton:hover {
                    background-color: #357ABD;
                }
            """)
            restore_btn.clicked.connect(lambda checked=False, t=task: self.restore_task(t))
            btn_layout.addWidget(restore_btn)
            
            delete_btn = QPushButton("删除")
            delete_btn.setFixedSize(50, 26)
            delete_btn.setCursor(Qt.PointingHandCursor)
            delete_btn.setStyleSheet("""
                QPushButton {
                    background-color: transparent;
                    color: #FF6B6B;
                    border: 1px solid #FF6B6B;
                    border-radius: 4px;
                    font-size: 12px;
                }
                QPushButton:hover {
                    background-color: #FF6B6B;
                    color: white;
                }
            """)
            delete_btn.clicked.connect(lambda checked=False, t=task: self.delete_task(t))
            btn_layout.addWidget(delete_btn)
            
            h_layout.addLayout(btn_layout)
            
            self.content_layout.addWidget(item_widget)
            
            # 添加分隔线（最后一个除外）
            if i < len(tasks) - 1:
                separator = QFrame()
                separator.setFrameShape(QFrame.HLine)
                separator.setStyleSheet("background-color: rgba(0, 0, 0, 0.06); max-height: 1px; margin: 2px 5px;")
                self.content_layout.addWidget(separator)
            
        self.content_layout.addStretch()
            
    def restore_task(self, task):
        self.data_manager.update_task(task["id"], completed=False, completed_at=None)
        self.load_tasks()
        
    def delete_task(self, task):
        self.data_manager.delete_permanently(task["id"])
        self.load_tasks()
