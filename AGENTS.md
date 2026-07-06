# 桌面备忘录 (Desktop Memo)

## 项目概述

这是一个基于 Python 和 PySide6 开发的桌面备忘录工具，提供简洁美观的用户界面，支持任务管理、分类、提醒等功能。主要特点包括透明无边框窗口、毛玻璃效果、系统托盘、全局快捷键等。

### 技术栈

- **Python 3.12**
- **PySide6** - Qt for Python，用于构建 GUI
- **keyboard** - 全局快捷键支持
- **Pillow** - 图像处理
- **PyInstaller** - 打包为 Windows 可执行文件

### 主要功能

- 透明无边框窗口，支持透明度调节
- 可折叠为小图标，吸附到屏幕边缘
- 任务分类管理（全部、待办、便签、工作、生活）
- 时间提醒功能（到期抖动提醒）
- 回收站功能（24小时自动清除已完成任务）
- 全局快捷键 `Ctrl+Alt+M` 折叠/展开
- 开机自启动支持
- Windows 毛玻璃效果 (Acrylic)

---

## 项目结构

```
备忘录/
├── src/
│   ├── main.py              # 程序入口
│   ├── data_manager.py      # 数据管理模块 (JSON 存储)
│   ├── utils.py             # 工具函数 (开机自启)
│   └── ui/
│       ├── main_window.py   # 主窗口逻辑
│       ├── task_item.py     # 任务项组件
│       ├── elided_label.py  # 多行省略文本标签（复用）
│       ├── recycle_bin.py   # 回收站对话框
│       └── acrylic.py       # Windows 毛玻璃效果
├── tasks.json               # 数据存储文件
├── icon.png                 # 应用图标
├── requirements.txt         # Python 依赖
├── 备忘录.spec              # PyInstaller 打包配置
├── build/                   # 构建中间文件
└── dist/                    # 打包输出目录
```

---

## 构建与运行

### 安装依赖

```bash
pip install -r requirements.txt
```

依赖包括：
- PySide6
- keyboard
- pillow

### 运行程序

```bash
python src/main.py
```

### 打包为可执行文件

```bash
pyinstaller 备忘录.spec
```

打包后的可执行文件位于 `dist/` 目录。

---

## 架构说明

### 数据层 (`data_manager.py`)

`DataManager` 类负责所有数据的持久化操作：

- **数据存储**: 使用 JSON 格式存储到 `tasks.json`
- **任务管理**: 添加、完成、更新、删除、重排序任务
- **分类管理**: 内置 5 个默认分类，支持自定义分类
- **回收站**: 自动清理 24 小时前完成的任务

任务数据结构：
```python
{
    "id": "uuid",
    "content": "任务内容",
    "due_date": "YYYY-MM-DD HH:MM:SS" or None,
    "link": None,
    "image_path": None,
    "category_id": "分类ID",
    "completed": False,
    "completed_at": "ISO时间" or None,
    "created_at": "ISO时间",
    "order": 0  # 排序权重
}
```

### UI 层 (`src/ui/`)

#### `main_window.py` - 主窗口

- `MainWindow`: 主窗口类，继承自 `QMainWindow`
- `CategoryButton`: 分类按钮组件
- `CollapseIconBtn`: 折叠状态图标按钮

主要功能：
- 初始化无边框透明窗口
- 加载分类和任务列表
- 处理任务完成、编辑
- 折叠/展开动画
- 系统托盘集成
- 全局快捷键绑定

#### `task_item.py` - 任务项组件

- `TaskItemWidget`: 单个任务项的 UI 组件

#### `elided_label.py` - 文本标签

- `ElidedLabel`: 支持多行省略的自定义标签（任务列表、回收站等复用）

功能：
- 显示任务内容和分类标签
- 支持编辑模式和显示模式切换
- 复选框完成任务
- 双击将任务移到顶部

#### `recycle_bin.py` - 回收站对话框

- `RecycleBinDialog`: 已完成任务的回收站界面
- 支持恢复和永久删除任务

#### `acrylic.py` - 毛玻璃效果

使用 Windows API `SetWindowCompositionAttribute` 实现毛玻璃/透明效果。

### 工具模块 (`utils.py`)

- `set_startup(enable)`: 设置/取消开机自启动
- `check_startup()`: 检查是否已设置开机自启动

使用 Windows 注册表实现开机自启动：
- 路径: `HKEY_CURRENT_USER\Software\Microsoft\Windows\CurrentVersion\Run`
- 应用名: `DesktopMemo`

---

## 开发约定

### 代码风格

- 使用中文注释和 UI 文本
- 类名使用 PascalCase
- 函数和变量使用 snake_case
- UI 组件样式使用内联 StyleSheet

### UI 设计规范

- 主色调: `#4A90D9` (蓝色)
- 窗口圆角: 12px
- 卡片圆角: 10px
- 按钮圆角: 6-8px
- 字体: Microsoft YaHei

### 信号/槽连接

使用 PySide6 的信号槽机制进行组件通信：
- `MainWindow.toggle_signal`: 用于全局快捷键触发的折叠/展开

---

## 使用说明

### 基本操作

| 操作 | 说明 |
|------|------|
| 添加任务 | 点击底部 "+ 添加备忘录" 按钮 |
| 完成任务 | 点击任务左侧的复选框 |
| 编辑任务 | 点击任务右侧的编辑按钮 |
| 折叠/展开 | 点击右上角 "—" 按钮或 `Ctrl+Alt+M` |
| 调节透明度 | 拖动顶部滑动条 |
| 查看回收站 | 点击底部回收站按钮 |
| 设置开机自启 | 点击左侧齿轮图标 |

### 分类说明

| 分类 | ID | 说明 |
|------|-----|------|
| 全部 | default | 显示所有分类的任务 |
| 待办 | todo | 默认分类 |
| 便签 | note | 便签类型 |
| 工作 | work | 工作相关 |
| 生活 | life | 生活相关 |

---

## 注意事项

1. **平台限制**: 仅支持 Windows 系统（毛玻璃效果、开机自启、注册表操作）
2. **权限要求**: 全局快捷键需要管理员权限（某些情况下）
3. **数据文件**: `tasks.json` 位于项目根目录，打包后需确保路径正确
4. **编码**: 所有文件使用 UTF-8 编码
