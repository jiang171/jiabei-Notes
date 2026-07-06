from PySide6.QtWidgets import QWidget, QHBoxLayout, QVBoxLayout, QLabel, QCheckBox, QPushButton, QTextEdit
from PySide6.QtCore import Qt, QTimer, QSize

from ui.icons import svg_icon
from ui.elided_label import ElidedLabel


class TaskItemWidget(QWidget):
    def __init__(self, task, on_complete, on_edit, data_manager=None, parent=None, is_new=False, on_created=None, on_move_to_top=None):
        super().__init__(parent)
        self.task = task
        self.on_complete = on_complete
        self.on_edit = on_edit
        self.data_manager = data_manager
        self.is_new = is_new
        self.on_created = on_created
        self.on_move_to_top = on_move_to_top
        self.content_edit = None
        self.content_label = None
        self.edit_btn = None
        self.save_btn = None
        self.cancel_btn = None
        
        self.setup_ui()
    
    def setup_ui(self):
        # 主布局
        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(10)
        
        # 复选框区域
        self.checkbox = QCheckBox()
        self.checkbox.setStyleSheet("""
            QCheckBox::indicator {
                width: 20px;
                height: 20px;
                border-radius: 10px;
                border: 2px solid #D7C1A8;
                background: transparent;
            }
            QCheckBox::indicator:hover {
                border-color: #8B5A2B;
            }
            QCheckBox::indicator:checked {
                background-color: #8B5A2B;
                border-color: #8B5A2B;
                image: url(data:image/svg+xml;base64,PHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHdpZHRoPSIxMiIgaGVpZ2h0PSIxMiIgdmlld0JveD0iMCAwIDI0IDI0IiBmaWxsPSJub25lIiBzdHJva2U9IndoaXRlIiBzdHJva2Utd2lkdGg9IjMiIHN0cm9rZS1saW5lY2FwPSJyb3VuZCIgc3Ryb2tlLWxpbmVqb2luPSJyb3VuZCI+PHBvbHlsaW5lIHBvaW50cz0iMjAgNiA5IDE3IDQgMTIiPjwvcG9seWxpbmU+PC9zdmc+);
            }
        """)
        self.checkbox.stateChanged.connect(self.handle_complete)
        layout.addWidget(self.checkbox)
        
        # 内容区域
        self.content_layout = QVBoxLayout()
        self.content_layout.setSpacing(6)
        self.content_layout.setContentsMargins(0, 0, 0, 0)
        
        if self.is_new:
            self._setup_edit_mode()
        else:
            self._setup_display_mode()
        
        layout.addLayout(self.content_layout, 1)
        
        # 整体样式
        self.setStyleSheet("""
            TaskItemWidget {
                background-color: #FFF8EE;
                border-radius: 10px;
                border: 1px solid rgba(111, 78, 55, 0.12);
            }
            TaskItemWidget:hover {
                background-color: #FFF2DF;
                border: 1px solid rgba(139, 90, 43, 0.28);
            }
        """)
        
        # 如果是新建模式，自动聚焦
        if self.is_new and self.content_edit:
            QTimer.singleShot(100, self.content_edit.setFocus)

    def _setup_edit_mode(self):
        """设置编辑模式UI"""
        # 文本编辑框
        self.content_edit = QTextEdit()
        self.content_edit.setPlaceholderText("输入备忘录内容...")
        self.content_edit.setPlainText(self.task.get("content", ""))
        self.content_edit.setStyleSheet("""
            QTextEdit {
                font-size: 14px;
                color: #4B3326;
                background: transparent;
                border: 1px solid #D7C1A8;
                border-radius: 6px;
                padding: 8px;
            }
            QTextEdit:focus {
                border-color: #8B5A2B;
            }
        """)
        # 设置初始高度为三行
        self.content_edit.setMinimumHeight(72)
        self.content_edit.setMaximumHeight(120)
        self.content_edit.setAcceptRichText(False)
        self.content_edit.textChanged.connect(self.auto_resize)
        self.content_layout.addWidget(self.content_edit)
        
        # 保存和取消按钮
        btn_layout = QHBoxLayout()
        btn_layout.setSpacing(8)
        
        self.save_btn = QPushButton("保存")
        self.save_btn.setFixedHeight(32)
        self.save_btn.setCursor(Qt.PointingHandCursor)
        self.save_btn.setStyleSheet("""
            QPushButton {
                background-color: #8B5A2B;
                color: white;
                border: none;
                border-radius: 6px;
                font-size: 13px;
                padding: 0 20px;
            }
            QPushButton:hover {
                background-color: #6F4E37;
            }
        """)
        self.save_btn.clicked.connect(self.save_task)
        
        self.cancel_btn = QPushButton("取消")
        self.cancel_btn.setFixedHeight(32)
        self.cancel_btn.setCursor(Qt.PointingHandCursor)
        self.cancel_btn.setStyleSheet("""
            QPushButton {
                background-color: transparent;
                color: #7A5A42;
                border: 1px solid #D7C1A8;
                border-radius: 6px;
                font-size: 13px;
                padding: 0 20px;
            }
            QPushButton:hover {
                background-color: #F3E2CC;
            }
        """)
        self.cancel_btn.clicked.connect(self.cancel_task)
        
        btn_layout.addStretch()
        btn_layout.addWidget(self.cancel_btn)
        btn_layout.addWidget(self.save_btn)
        self.content_layout.addLayout(btn_layout)

    def _setup_display_mode(self):
        """设置显示模式UI"""
        # 内容标签 - 固定三行高度
        content = self.task.get("content", "")
        self.content_label = ElidedLabel(content, max_lines=3)
        self.content_layout.addWidget(self.content_label)
        
        # 底部信息栏：分类标签
        info_layout = QHBoxLayout()
        info_layout.setSpacing(8)
        
        # 分类标签
        if self.data_manager and self.task.get("category_id"):
            category = self.data_manager.get_category_by_id(self.task["category_id"])
            if category:
                category_label = QLabel(category['name'])
                category_label.setStyleSheet(f"""
                    font-size: 11px;
                    color: white;
                    background-color: {category.get('color', '#8B5A2B')};
                    border-radius: 10px;
                    padding: 2px 10px;
                """)
                category_label.setFixedHeight(20)
                info_layout.addWidget(category_label)
        
        info_layout.addStretch()
        self.content_layout.addLayout(info_layout)
        
        # 编辑按钮 - 蓝色圆形按钮带清晰的编辑图标
        self.edit_btn = QPushButton()
        self.edit_btn.setIcon(svg_icon("edit", "#FFF8EE", 16))
        self.edit_btn.setIconSize(QSize(16, 16))
        self.edit_btn.setFixedSize(28, 28)
        self.edit_btn.setCursor(Qt.PointingHandCursor)
        self.edit_btn.setToolTip("编辑")
        self.edit_btn.setStyleSheet("""
            QPushButton {
                background-color: #8B5A2B;
                border: none;
                border-radius: 14px;
                color: white;
                font-size: 14px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #6F4E37;
            }
        """)
        self.edit_btn.clicked.connect(lambda: self.on_edit(self.task))
        
        # 将编辑按钮添加到主布局
        self.layout().addWidget(self.edit_btn)

    def auto_resize(self):
        """自动调整文本框高度"""
        if self.content_edit:
            doc = self.content_edit.document()
            doc.setTextWidth(max(self.content_edit.width() - 20, 100))
            height = doc.size().height() + 20
            height = max(72, min(height, 120))
            self.content_edit.setFixedHeight(int(height))

    def save_task(self):
        """保存任务"""
        if not self.content_edit:
            return
        
        content = self.content_edit.toPlainText().strip()
        if content:
            self.task["content"] = content
            if self.task.get("id"):
                # 编辑现有任务
                if self.data_manager:
                    self.data_manager.update_task(self.task["id"], content=content)
                self._switch_to_display_mode()
            else:
                # 新建任务：分类由主窗口传入的 task（如当前选中的分类）决定
                if self.on_created:
                    self.on_created(content, self.task)
        else:
            self.cancel_task()

    def cancel_task(self):
        """取消编辑"""
        if self.task.get("id"):
            # 编辑模式取消，切换回显示模式
            self._switch_to_display_mode()
        else:
            # 新建模式取消，删除组件
            self.deleteLater()

    def _clear_content_layout(self):
        """清除内容布局中的所有项"""
        while self.content_layout.count() > 0:
            item = self.content_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
            elif item.layout():
                sub_layout = item.layout()
                while sub_layout.count() > 0:
                    sub_item = sub_layout.takeAt(0)
                    if sub_item.widget():
                        sub_item.widget().deleteLater()

    def _switch_to_display_mode(self):
        """切换到显示模式"""
        # 清除编辑模式的内容
        self._clear_content_layout()
        self.content_edit = None
        self.save_btn = None
        self.cancel_btn = None
        
        self.is_new = False
        
        # 创建显示模式UI
        content = self.task.get("content", "")
        self.content_label = ElidedLabel(content, max_lines=3)
        self.content_layout.addWidget(self.content_label)
        
        # 分类标签行
        info_layout = QHBoxLayout()
        info_layout.setSpacing(8)
        
        if self.data_manager and self.task.get("category_id"):
            category = self.data_manager.get_category_by_id(self.task["category_id"])
            if category:
                category_label = QLabel(category['name'])
                category_label.setStyleSheet(f"""
                    font-size: 11px;
                    color: white;
                    background-color: {category.get('color', '#8B5A2B')};
                    border-radius: 10px;
                    padding: 2px 10px;
                """)
                category_label.setFixedHeight(20)
                info_layout.addWidget(category_label)
        
        info_layout.addStretch()
        self.content_layout.addLayout(info_layout)
        
        # 显示编辑按钮
        if self.edit_btn:
            self.edit_btn.show()

    def set_edit_mode(self):
        """切换到编辑模式"""
        if self.is_new:
            return
        
        self.is_new = True
        
        # 隐藏编辑按钮
        if self.edit_btn:
            self.edit_btn.hide()
        
        # 清除内容布局
        self._clear_content_layout()
        
        # 创建编辑模式UI
        self._setup_edit_mode()
        
        if self.content_edit:
            self.content_edit.setFocus()

    def handle_complete(self, state):
        if state == 2 and not self.is_new:  # Qt.Checked
            QTimer.singleShot(300, lambda: self.on_complete(self.task))
    
    def mouseDoubleClickEvent(self, event):
        """双击将任务移到最前面"""
        if event.button() == Qt.LeftButton and not self.is_new:
            if self.on_move_to_top:
                self.on_move_to_top(self.task)
        super().mouseDoubleClickEvent(event)
