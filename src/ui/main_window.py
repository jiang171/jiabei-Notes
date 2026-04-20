import os
import sys
from datetime import datetime
from PySide6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QPushButton, QScrollArea, QSystemTrayIcon, QMenu, QMessageBox, QSlider,
    QApplication, QFrame,
)
from PySide6.QtCore import Qt, QTimer, QPoint, QPropertyAnimation, QRect, QEasingCurve, Signal
from PySide6.QtGui import QIcon, QAction, QRegion, QBitmap, QPainter

from data_manager import BASE_DIR, DataManager
from ui.task_item import TaskItemWidget
from utils import set_startup, check_startup
import keyboard


class CategoryButton(QPushButton):
    """分类按钮组件"""
    def __init__(self, category, parent=None, on_delete=None):
        super().__init__(parent)
        self.category = category
        self.on_delete = on_delete
        self.setup_ui()
    
    def setup_ui(self):
        self.setFixedHeight(36)
        self.setCursor(Qt.PointingHandCursor)
        self.setText(self.category['name'])
        self.update_style(False)
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.customContextMenuRequested.connect(self.show_context_menu)
    
    def show_context_menu(self, pos):
        # 默认分类不能删除
        if self.category['id'] in ["default", "todo", "note", "work", "life"]:
            return
        
        menu = QMenu(self)
        menu.setStyleSheet("""
            QMenu {
                background-color: white;
                border: 1px solid #ddd;
                border-radius: 6px;
                padding: 5px;
            }
            QMenu::item {
                padding: 8px 20px;
                border-radius: 4px;
            }
            QMenu::item:selected {
                background-color: #f0f0f0;
            }
        """)
        
        delete_action = menu.addAction("删除分类")
        delete_action.triggered.connect(self.handle_delete)
        menu.exec(self.mapToGlobal(pos))
    
    def handle_delete(self):
        if self.on_delete:
            self.on_delete(self.category)
    
    def update_style(self, selected=False):
        color = self.category.get('color', '#4A90D9')
        if selected:
            self.setStyleSheet(f"""
                QPushButton {{
                    background-color: {color};
                    color: white;
                    border: none;
                    border-radius: 8px;
                    padding: 5px 10px;
                    text-align: left;
                    font-size: 13px;
                    font-weight: bold;
                }}
            """)
        else:
            self.setStyleSheet(f"""
                QPushButton {{
                    background-color: transparent;
                    color: #333;
                    border: none;
                    border-radius: 8px;
                    padding: 5px 10px;
                    text-align: left;
                    font-size: 13px;
                }}
                QPushButton:hover {{
                    background-color: rgba(0, 0, 0, 0.05);
                }}
            """)


class CollapseIconBtn(QPushButton):
    """折叠状态图标按钮，支持沿屏幕边缘拖动和点击展开"""
    def __init__(self, main_window):
        super().__init__("加\n贝", main_window.central_widget)
        self.main_window = main_window
        self._drag_pos = None
        self._is_dragging = False
        self._press_pos = None
        self._edge = None  # 记录当前吸附的边缘 ('left' 或 'right')
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedSize(36, 60)
    
    def set_edge(self, edge):
        """设置当前吸附的边缘"""
        self._edge = edge
    
    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._drag_pos = event.globalPosition().toPoint() - self.main_window.frameGeometry().topLeft()
            self._press_pos = event.globalPosition().toPoint()
            self._is_dragging = False
            event.accept()
    
    def mouseMoveEvent(self, event):
        if event.buttons() == Qt.LeftButton and self._drag_pos:
            # 检测是否移动了足够距离才算拖动
            if not self._is_dragging:
                move_distance = (event.globalPosition().toPoint() - self._press_pos).manhattanLength()
                if move_distance > 5:
                    self._is_dragging = True
            
            if self._is_dragging:
                # 计算目标位置
                target_pos = event.globalPosition().toPoint() - self._drag_pos
                
                # 获取屏幕边界
                screen = QApplication.primaryScreen().availableGeometry()
                margin = 5
                win_width = self.main_window.width()
                win_height = self.main_window.height()
                
                # 限制Y轴在屏幕范围内
                target_y = max(screen.top() + margin, min(target_pos.y(), screen.bottom() - win_height - margin))
                
                # 根据当前边缘限制X轴
                if self._edge == 'left':
                    target_x = screen.left() + margin
                else:  # right
                    target_x = screen.right() - win_width - margin
                
                self.main_window.move(target_x, target_y)
            event.accept()
    
    def mouseReleaseEvent(self, event):
        if not self._is_dragging:
            # 没有拖动，触发点击
            self.clicked.emit()
        self._drag_pos = None
        self._is_dragging = False


class MainWindow(QMainWindow):
    toggle_signal = Signal()

    def __init__(self):
        super().__init__()
        self.data_manager = DataManager()
        self.is_collapsed = False
        self.animation = None
        self._drag_pos = None
        self.current_category_id = "default"
        
        self.init_ui()
        self.load_tasks()
        
        # Timer for reminders
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.check_reminders)
        self.timer.start(30000) # Check every 30 seconds
        
        # System Tray
        self.setup_tray()
        
        # Hotkey
        self.toggle_signal.connect(self.toggle_collapse)
        try:
            keyboard.add_hotkey('ctrl+alt+m', self.toggle_signal.emit)
            QApplication.instance().aboutToQuit.connect(self._remove_global_hotkey)
        except Exception as e:
            print(f"Hotkey Error: {e}")

    def _remove_global_hotkey(self):
        try:
            keyboard.remove_hotkey("ctrl+alt+m")
        except Exception:
            pass

    def init_ui(self):
        self.setWindowTitle("桌面备忘录")
        self.resize(380, 550)
        
        # Frameless & Transparent
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground)
        
        # Central Widget - 使用毛玻璃背景
        self.central_widget = QWidget()
        self.central_widget.setObjectName("centralWidget")
        self.setCentralWidget(self.central_widget)
        
        self.main_layout = QHBoxLayout(self.central_widget)
        self.main_layout.setContentsMargins(0, 0, 0, 0)
        self.main_layout.setSpacing(0)
        
        # ==================== 左侧分类栏 ====================
        self.sidebar = QWidget()
        self.sidebar.setObjectName("sidebar")
        self.sidebar.setFixedWidth(70)
        self.sidebar_layout = QVBoxLayout(self.sidebar)
        self.sidebar_layout.setContentsMargins(5, 10, 5, 10)
        self.sidebar_layout.setSpacing(2)
        
        # Logo/标题
        self.logo_label = QLabel("📋")
        self.logo_label.setAlignment(Qt.AlignCenter)
        self.logo_label.setStyleSheet("font-size: 24px; padding: 10px 0;")
        self.sidebar_layout.addWidget(self.logo_label)
        
        # 分隔线
        self.add_separator(self.sidebar_layout)
        
        # 分类列表
        self.category_scroll = QScrollArea()
        self.category_scroll.setWidgetResizable(True)
        self.category_scroll.setStyleSheet("background: transparent; border: none;")
        self.category_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.category_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        
        self.category_widget = QWidget()
        self.category_layout = QVBoxLayout(self.category_widget)
        self.category_layout.setAlignment(Qt.AlignTop)
        self.category_layout.setContentsMargins(0, 0, 0, 0)
        self.category_layout.setSpacing(2)
        self.category_scroll.setWidget(self.category_widget)
        
        self.sidebar_layout.addWidget(self.category_scroll)
        
        # 底部按钮
        self.sidebar_layout.addStretch()
        
        # 设置按钮
        self.settings_btn = QPushButton("⚙")
        self.settings_btn.setFixedSize(50, 36)
        self.settings_btn.setCursor(Qt.PointingHandCursor)
        self.settings_btn.setStyleSheet("""
            QPushButton {
                background-color: transparent;
                color: #666;
                border: none;
                border-radius: 8px;
                font-size: 16px;
            }
            QPushButton:hover {
                background-color: rgba(0, 0, 0, 0.05);
            }
        """)
        self.settings_btn.clicked.connect(self.show_settings_menu)
        self.sidebar_layout.addWidget(self.settings_btn, alignment=Qt.AlignCenter)
        
        self.main_layout.addWidget(self.sidebar)
        
        # ==================== 右侧内容区 ====================
        self.content_area = QWidget()
        self.content_area.setObjectName("contentArea")
        self.content_layout = QVBoxLayout(self.content_area)
        self.content_layout.setContentsMargins(0, 0, 0, 0)
        self.content_layout.setSpacing(0)
        
        # 标题栏
        self.title_bar = QWidget()
        self.title_bar.setObjectName("titleBar")
        self.title_bar.setFixedHeight(45)
        self.title_layout = QHBoxLayout(self.title_bar)
        self.title_layout.setContentsMargins(15, 0, 10, 0)
        
        self.title_label = QLabel("全部")
        self.title_label.setStyleSheet("font-weight: bold; color: #333; font-size: 16px; font-family: 'Microsoft YaHei', sans-serif;")
        
        # 透明度滑动条
        self.opacity_slider = QSlider(Qt.Horizontal)
        self.opacity_slider.setRange(1, 80)
        self.opacity_slider.setValue(60)
        self.opacity_slider.setFixedWidth(80)
        self.opacity_slider.valueChanged.connect(self.change_opacity)
        
        self.collapse_btn = QPushButton("—")
        self.collapse_btn.setFixedSize(28, 28)
        self.collapse_btn.setCursor(Qt.PointingHandCursor)
        self.collapse_btn.clicked.connect(self.toggle_collapse)
        
        self.close_btn = QPushButton("×")
        self.close_btn.setFixedSize(28, 28)
        self.close_btn.setCursor(Qt.PointingHandCursor)
        self.close_btn.clicked.connect(self.hide_to_tray)
        
        self.title_layout.addWidget(self.title_label)
        self.title_layout.addStretch()
        self.title_layout.addWidget(self.opacity_slider)
        self.title_layout.addWidget(self.collapse_btn)
        self.title_layout.addWidget(self.close_btn)
        
        self.content_layout.addWidget(self.title_bar)
        
        # 分隔线
        separator = QFrame()
        separator.setFrameShape(QFrame.HLine)
        separator.setStyleSheet("background-color: rgba(0, 0, 0, 0.08); max-height: 1px;")
        self.content_layout.addWidget(separator)
        
        # 任务列表区域
        self.scroll_area = QScrollArea()
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setStyleSheet("background: transparent; border: none;")
        self.scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.scroll_area.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.scroll_content = QWidget()
        self.scroll_content.setMinimumWidth(1)  # 确保内容能收缩
        self.scroll_layout = QVBoxLayout(self.scroll_content)
        self.scroll_layout.setAlignment(Qt.AlignTop)
        self.scroll_layout.setContentsMargins(10, 10, 10, 10)
        self.scroll_layout.setSpacing(8)
        self.scroll_area.setWidget(self.scroll_content)
        
        self.content_layout.addWidget(self.scroll_area)
        
        # 底部按钮区
        self.bottom_bar = QWidget()
        self.bottom_bar.setFixedHeight(50)
        self.bottom_layout = QHBoxLayout(self.bottom_bar)
        self.bottom_layout.setContentsMargins(15, 5, 15, 10)
        
        self.add_btn = QPushButton("  + 添加备忘录")
        self.add_btn.setCursor(Qt.PointingHandCursor)
        self.add_btn.setStyleSheet("""
            QPushButton {
                background-color: #4A90D9;
                color: white;
                border-radius: 20px;
                padding: 8px 20px;
                font-size: 13px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #357ABD;
            }
        """)
        self.add_btn.clicked.connect(self.add_new_task)
        
        self.recycle_btn = QPushButton("🗑")
        self.recycle_btn.setFixedSize(36, 36)
        self.recycle_btn.setCursor(Qt.PointingHandCursor)
        self.recycle_btn.setStyleSheet("""
            QPushButton {
                background-color: transparent;
                border-radius: 18px;
                font-size: 16px;
            }
            QPushButton:hover {
                background-color: rgba(0, 0, 0, 0.05);
            }
        """)
        self.recycle_btn.clicked.connect(self.open_recycle_bin)
        
        self.bottom_layout.addWidget(self.add_btn)
        self.bottom_layout.addStretch()
        self.bottom_layout.addWidget(self.recycle_btn)
        
        self.content_layout.addWidget(self.bottom_bar)
        
        self.main_layout.addWidget(self.content_area)
        
        # 加载分类
        self.load_categories()
        
        # Styles
        self.update_style()

    def add_separator(self, layout):
        separator = QFrame()
        separator.setFrameShape(QFrame.HLine)
        separator.setStyleSheet("background-color: rgba(0, 0, 0, 0.08); max-height: 1px; margin: 5px 0;")
        layout.addWidget(separator)

    def update_style(self):
        self.central_widget.setStyleSheet("""
            #centralWidget {
                background: rgba(255, 255, 255, 0.65);
                border-radius: 12px;
                border: 1px solid rgba(0, 0, 0, 0.08);
            }
            #sidebar {
                background: rgba(245, 245, 245, 0.55);
                border-top-left-radius: 12px;
                border-bottom-left-radius: 12px;
            }
            #titleBar {
                background: transparent;
                border-top-right-radius: 12px;
            }
            #contentArea {
                background: transparent;
            }
            QPushButton {
                border: none;
                background: transparent;
                font-size: 14px;
                color: #555;
            }
            QPushButton:hover {
                background-color: rgba(0, 0, 0, 0.05);
                border-radius: 4px;
            }
            QSlider::groove:horizontal {
                height: 4px;
                background: rgba(0, 0, 0, 0.1);
                border-radius: 2px;
            }
            QSlider::handle:horizontal {
                width: 12px;
                height: 12px;
                margin: -4px 0;
                background: #4A90D9;
                border-radius: 6px;
            }
        """)

    def load_categories(self):
        # 清空现有分类按钮
        while self.category_layout.count():
            item = self.category_layout.takeAt(0)
            widget = item.widget()
            if widget:
                widget.deleteLater()
        
        categories = self.data_manager.get_categories()
        self.category_buttons = {}
        
        for category in categories:
            btn = CategoryButton(category, on_delete=self.delete_category)
            btn.clicked.connect(lambda checked, c=category: self.select_category(c))
            self.category_buttons[category['id']] = btn
            self.category_layout.addWidget(btn)
        
        # 设置当前选中
        if self.current_category_id in self.category_buttons:
            self.category_buttons[self.current_category_id].update_style(True)

    def select_category(self, category):
        # 更新选中状态
        for btn in self.category_buttons.values():
            btn.update_style(False)
        
        self.current_category_id = category['id']
        self.category_buttons[category['id']].update_style(True)
        
        # 更新标题
        self.title_label.setText(category['name'])
        
        # 重新加载任务
        self.load_tasks()

    def delete_category(self, category):
        """删除分类"""
        reply = QMessageBox.question(
            self, '删除分类', f"确定删除分类「{category['name']}」吗？\n该分类下的任务将移至「便签」分类。",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No
        )
        if reply == QMessageBox.Yes:
            self.data_manager.delete_category(category['id'])
            # 如果当前选中的是被删除的分类，切换到全部
            if self.current_category_id == category['id']:
                self.current_category_id = "default"
            self.load_categories()
            self.load_tasks()

    def load_tasks(self):
        # 清空现有任务项
        while self.scroll_layout.count():
            item = self.scroll_layout.takeAt(0)
            widget = item.widget()
            if widget:
                widget.deleteLater()
        
        # 获取任务
        category_id = None if self.current_category_id == "default" else self.current_category_id
        tasks = self.data_manager.get_active_tasks(category_id)
        
        for i, task in enumerate(tasks):
            item = TaskItemWidget(
                task, 
                self.complete_task, 
                self.edit_task, 
                self.data_manager,
                on_move_to_top=self._move_task_to_top
            )
            self.scroll_layout.addWidget(item)
            # 添加分隔线（最后一个任务除外）
            if i < len(tasks) - 1:
                separator = QFrame()
                separator.setFrameShape(QFrame.HLine)
                separator.setStyleSheet("background-color: rgba(0, 0, 0, 0.06); max-height: 1px; margin: 2px 5px;")
                self.scroll_layout.addWidget(separator)
    
    def _move_task_to_top(self, task):
        """
        便签联动置顶规则：
        - 在「全部」双击：置为整表第一行，并同步其所属分类内第一条。
        - 在「便签」双击：同样同步置为「全部」第一行。
        - 在其它分类双击：仅分类内重排，不影响「全部」全局首位。
        """
        pin = self.current_category_id == "default" or self.current_category_id == "note"
        if self.data_manager.move_task_to_top(task["id"], pin_in_all_first=pin):
            self.load_tasks()

    def show_settings_menu(self):
        menu = QMenu(self)
        menu.setStyleSheet("""
            QMenu {
                background-color: white;
                border: 1px solid #ddd;
                border-radius: 6px;
                padding: 5px;
            }
            QMenu::item {
                padding: 8px 25px;
                border-radius: 4px;
            }
            QMenu::item:selected {
                background-color: #f0f0f0;
            }
        """)
        
        startup_action = QAction("开机自启", self)
        startup_action.setCheckable(True)
        startup_action.setChecked(check_startup())
        startup_action.triggered.connect(lambda checked: set_startup(checked))
        menu.addAction(startup_action)
        
        menu.addSeparator()
        
        quit_action = QAction("退出", self)
        quit_action.triggered.connect(QApplication.instance().quit)
        menu.addAction(quit_action)
        
        menu.exec(self.settings_btn.mapToGlobal(QPoint(0, self.settings_btn.height())))

    def add_new_task(self):
        """在列表顶部添加一个新的可编辑任务项"""
        # 创建一个临时的空任务
        temp_task = {
            "id": None,
            "content": "",
            # 「全部」下未选具体分类时，新建任务归入待办
            "category_id": "todo" if self.current_category_id == "default" else self.current_category_id,
            # 子标签下新建的条目在「全部」列表中排在后面
            "tail_in_all": self.current_category_id != "default",
        }
        
        # 移除空提示标签
        self._remove_empty_label()
        
        # 在顶部插入新任务项
        new_item = TaskItemWidget(
            temp_task, 
            self.complete_task, 
            self.edit_task, 
            self.data_manager,
            is_new=True,
            on_created=self.save_new_task
        )
        self.scroll_layout.insertWidget(0, new_item)

    def _remove_empty_label(self):
        """移除空提示标签"""
        for i in range(self.scroll_layout.count()):
            item = self.scroll_layout.itemAt(i)
            if item and item.widget():
                widget = item.widget()
                if isinstance(widget, QLabel) and "暂无备忘录" in widget.text():
                    widget.deleteLater()
                    break

    def save_new_task(self, content, temp_task):
        """保存新任务"""
        category_id = temp_task.get("category_id") or "todo"
        tail_in_all = bool(temp_task.get("tail_in_all"))
        self.data_manager.add_task(content=content, category_id=category_id, tail_in_all=tail_in_all)
        self.load_tasks()

    def edit_task_inline(self, task, new_content):
        """内联编辑任务"""
        if new_content.strip():
            self.data_manager.update_task(task["id"], content=new_content.strip())
        self.load_tasks()

    def edit_task(self, task):
        """编辑任务 - 在列表中直接编辑"""
        # 找到对应的任务项并切换到编辑模式
        for i in range(self.scroll_layout.count()):
            item = self.scroll_layout.itemAt(i)
            if item and item.widget() and isinstance(item.widget(), TaskItemWidget):
                widget = item.widget()
                if widget.task.get("id") == task.get("id"):
                    widget.set_edit_mode()
                    break

    def complete_task(self, task):
        self.data_manager.complete_task(task["id"])
        self.load_tasks()

    def open_recycle_bin(self):
        from ui.recycle_bin import RecycleBinDialog
        dialog = RecycleBinDialog(self.data_manager, self)
        dialog.exec()
        self.load_tasks()

    def change_opacity(self, value):
        # 滑动条值控制背景透明度 (0.1 ~ 0.9)
        bg_opacity = 0.1 + (value - 1) / (80 - 1) * 0.8
        
        self.central_widget.setStyleSheet(f"""
            #centralWidget {{
                background: rgba(255, 255, 255, {bg_opacity:.2f});
                border-radius: 12px;
                border: 1px solid rgba(0, 0, 0, 0.08);
            }}
            #sidebar {{
                background: rgba(245, 245, 245, {bg_opacity * 0.85:.2f});
                border-top-left-radius: 12px;
                border-bottom-left-radius: 12px;
            }}
            #titleBar {{
                background: transparent;
                border-top-right-radius: 12px;
            }}
            #contentArea {{
                background: transparent;
            }}
            QPushButton {{
                border: none;
                background: transparent;
                font-size: 14px;
                color: #555;
            }}
            QPushButton:hover {{
                background-color: rgba(0, 0, 0, 0.05);
                border-radius: 4px;
            }}
            QSlider::groove:horizontal {{
                height: 4px;
                background: rgba(0, 0, 0, 0.1);
                border-radius: 2px;
            }}
            QSlider::handle:horizontal {{
                width: 12px;
                height: 12px;
                margin: -4px 0;
                background: #4A90D9;
                border-radius: 6px;
            }}
        """)
        self.update()

    def toggle_collapse(self):
        if not self.is_collapsed:
            # 保存当前状态
            self.old_size = self.size()
            self.old_pos = self.pos()
            self.old_acrylic = self.opacity_slider.value()
            
            # 目标尺寸：小长方形（竖排文字）
            icon_width = 36
            icon_height = 60
            
            # 计算目标位置（吸附到屏幕边缘）
            screen = QApplication.primaryScreen().availableGeometry()
            center_x = self.x() + self.width() / 2
            center_y = self.y() + self.height() / 2
            
            # 吸附到最近的边缘
            margin = 5
            current_edge = 'left'
            if center_x < screen.width() / 2:
                # 左边缘
                target_x = screen.left() + margin
                current_edge = 'left'
            else:
                # 右边缘
                target_x = screen.right() - icon_width - margin
                current_edge = 'right'
            
            target_y = int(center_y - icon_height / 2)
            target_y = max(screen.top() + margin, min(target_y, screen.bottom() - icon_height - margin))
            
            # 隐藏内容区
            self.sidebar.hide()
            self.content_area.hide()
            
            # 创建折叠状态的小图标（竖排"加贝"）
            if not hasattr(self, 'collapse_icon_btn'):
                self.collapse_icon_btn = CollapseIconBtn(self)
                self.collapse_icon_btn.clicked.connect(self.toggle_collapse)
            
            # 设置当前边缘，用于限制拖动
            self.collapse_icon_btn.set_edge(current_edge)
            
            # 圆角样式，契合长方形比例
            self.collapse_icon_btn.setStyleSheet("""
                QPushButton {
                    background-color: rgba(255, 255, 255, 0.92);
                    border: 2px solid rgba(74, 144, 217, 0.5);
                    border-radius: 12px;
                    font-size: 14px;
                    font-weight: bold;
                    color: #4A90D9;
                    line-height: 1.5;
                }
                QPushButton:hover {
                    background-color: rgba(74, 144, 217, 0.18);
                    border-color: #4A90D9;
                }
            """)
            self.collapse_icon_btn.setFixedSize(icon_width, icon_height)
            self.collapse_icon_btn.show()
            
            # 更新窗口样式为圆角长方形
            self.central_widget.setStyleSheet("""
                #centralWidget {
                    background: transparent;
                    border-radius: 12px;
                    border: none;
                }
            """)
            
            # 使用动画过渡
            self.collapse_animation = QPropertyAnimation(self, b"geometry")
            self.collapse_animation.setDuration(250)
            self.collapse_animation.setEasingCurve(QEasingCurve.OutCubic)
            self.collapse_animation.setStartValue(QRect(self.pos(), self.size()))
            self.collapse_animation.setEndValue(QRect(target_x, target_y, icon_width, icon_height))
            self.collapse_animation.start()
            
            # 动画结束后更新圆角遮罩
            QTimer.singleShot(260, self.apply_rounded_mask)
            
            self.is_collapsed = True
        else:
            # 展开：恢复原始大小
            self.collapse_icon_btn.hide()
            
            # 恢复窗口样式
            self.update_style()
            
            # 显示内容
            self.sidebar.show()
            self.content_area.show()
            
            # 使用动画过渡
            self.expand_animation = QPropertyAnimation(self, b"geometry")
            self.expand_animation.setDuration(250)
            self.expand_animation.setEasingCurve(QEasingCurve.OutCubic)
            self.expand_animation.setStartValue(QRect(self.pos(), self.size()))
            self.expand_animation.setEndValue(QRect(self.old_pos, self.old_size))
            self.expand_animation.start()
            
            # 动画结束后更新圆角遮罩
            QTimer.singleShot(260, self.apply_rounded_mask)
            
            self.is_collapsed = False

    def check_reminders(self):
        if getattr(self, 'is_dragging', False):
            return

        tasks = self.data_manager.get_active_tasks()
        now = datetime.now()
        should_shake = False
        
        for task in tasks:
            if task.get("due_date"):
                due = datetime.fromisoformat(task["due_date"])
                if due <= now:
                    should_shake = True
                    break
        
        if should_shake:
            self.shake_window()

    def shake_window(self):
        if self.animation and self.animation.state() == QPropertyAnimation.Running:
            return

        self.animation = QPropertyAnimation(self, b"pos")
        self.animation.setDuration(500)
        self.animation.setLoopCount(3)
        self.animation.setEasingCurve(QEasingCurve.InOutSine)
        
        p = self.pos()
        self.animation.setKeyValueAt(0, p)
        self.animation.setKeyValueAt(0.25, p + QPoint(5, 0))
        self.animation.setKeyValueAt(0.5, p + QPoint(-5, 0))
        self.animation.setKeyValueAt(0.75, p + QPoint(5, 0))
        self.animation.setKeyValueAt(1, p)
        
        self.animation.start()
        
        self.original_style = self.central_widget.styleSheet()
        self.central_widget.setStyleSheet("""
            #centralWidget {
                background-color: rgba(255, 100, 100, 0.95);
                border: 2px solid #FF6B6B;
                border-radius: 12px;
            }
        """)
        QTimer.singleShot(1500, lambda: self.central_widget.setStyleSheet(self.original_style))

    def setup_tray(self):
        self.tray_icon = QSystemTrayIcon(self)
        icon_path = os.path.join(BASE_DIR, "icon.png")
        if os.path.isfile(icon_path):
            self.tray_icon.setIcon(QIcon(icon_path))
        
        menu = QMenu()
        restore_action = QAction("显示/隐藏", self)
        restore_action.triggered.connect(self.toggle_visibility)
        quit_action = QAction("退出", self)
        quit_action.triggered.connect(QApplication.instance().quit)
        
        menu.addAction(restore_action)
        menu.addAction(quit_action)
        self.tray_icon.setContextMenu(menu)
        self.tray_icon.show()
        
        self.tray_icon.activated.connect(self.tray_activated)

    def tray_activated(self, reason):
        if reason == QSystemTrayIcon.Trigger:
            self.toggle_visibility()

    def toggle_visibility(self):
        if self.isVisible():
            self.hide()
        else:
            self.showNormal()
            self.activateWindow()

    def hide_to_tray(self):
        self.hide()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._drag_pos = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            self.is_dragging = True
            event.accept()

    def mouseMoveEvent(self, event):
        if event.buttons() == Qt.LeftButton and self._drag_pos:
            self.move(event.globalPosition().toPoint() - self._drag_pos)
            event.accept()

    def mouseReleaseEvent(self, event):
        self._drag_pos = None
        self.is_dragging = False

    def showEvent(self, event):
        super().showEvent(event)
        # 设置圆角遮罩
        QTimer.singleShot(50, self.apply_rounded_mask)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        # 更新圆角遮罩
        self.apply_rounded_mask()

    def apply_rounded_mask(self):
        """应用圆角遮罩"""
        radius = 12
        rect = self.rect()
        
        # 创建圆角矩形遮罩
        bitmap = QBitmap(rect.width(), rect.height())
        bitmap.fill(Qt.color0)  # 填充透明
        
        painter = QPainter(bitmap)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setBrush(Qt.color1)  # 填充不透明区域
        painter.setPen(Qt.NoPen)
        painter.drawRoundedRect(rect, radius, radius)
        painter.end()
        
        self.setMask(QRegion(bitmap))

if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    sys.exit(app.exec())