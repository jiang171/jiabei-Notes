<div align="center">

![banner](images/banner.png)

# 📝 加贝备忘录 Jiabei Notes

**暖棕书卷风桌面备忘录与元气桌宠陪伴工具 — A warm desktop memo & mascot companion app built with PySide6**

[![Python](https://img.shields.io/badge/Python-3.12-blue.svg)]()
[![PySide6](https://img.shields.io/badge/PySide6-6.10-green.svg)]()
[![Platform](https://img.shields.io/badge/Platform-Windows-purple.svg)]()
[![License](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

</div>

---

## 📖 项目简介 | Introduction

**中文** | 加贝备忘录是一款基于 Python 与 PySide6 开发的轻量级桌面效率与陪伴应用。延续温润的**暖棕书卷风（栗木棕 + 奶油宣纸）**视觉基调，融合无边框毛玻璃便签、主流双视图防冲突排序引擎、丝滑卡片拖拽重排、自定义分类与到期提醒，以及双宿主元气 Q 版桌宠陪伴系统，让日常待办管理既高效又治愈。

**English** | Jiabei Notes is a lightweight desktop memo and mascot companion built with Python and PySide6. Featuring a signature warm chestnut-and-cream-paper aesthetic, borderless acrylic windowing, conflict-free dual-view sorting & drag-and-drop reordering, custom categories, due-date reminders, and an interactive chibi desktop pet engine.

---

## ✨ 功能特性 | Features

| 功能 | 说明 |
|------|------|
| 🪟 **暖棕无边框毛玻璃窗口** | 栗木棕与宣纸暖白主色调，支持 Windows 毛玻璃合成、透明度调节与八方向边缘自由缩放 |
| 📌 **主流双视图防冲突排序引擎** | 支持「已置顶 + 待办事项」双分区、顶插新建、顺滑幽灵卡片拖拽重排，保证「全部」与子分类相对顺序零冲突，并支持**手动排序 / 到期优先 / 最新创建**三种模式 |
| 🐾 **双宿主元气桌宠引擎** | 内置 **陆思妤（元气 Q 版多姿态动画，`lu-siyu-live` WebP 立绘包）**，渲染层完整兼容 **Live WebP 动画 / Moe 立绘 / 经典 8×9 精灵图 / 加贝文字徽章** 多种角色包；支持「独立常驻陪伴窗口 + 折叠化身」双宿主智能防分身协同 |
| 💖 **桌宠互动与陪伴手账** | 支持摸头手势飘心、投喂小零食、屏幕边缘自动半身探头、随桌面拖拽移动的自由跟随、25 分钟番茄钟专注陪伴、深夜自动困倦入睡，以及 5 阶好感度等级与 12 枚成就徽章手账 |
| 📂 **自定义分类管理** | 内置全部 / 待办 / 便签 / 工作 / 生活，支持新建分类、8 色暖系色板挑选、重命名、上下调序及安全归并删除，实时展示未完成计数徽标 |
| ⏰ **预设到期提醒与智能冷却** | 内置「1 小时后 / 今晚 20:00 / 明天 09:00 / 自定义时间」快捷预设，到期触发卡片高亮、窗口轻抖、桌宠提醒姿态与 15 分钟防打扰冷却 |
| 🔍 **实时搜索与链接识别** | `Ctrl+F` 展开搜索栏实时高亮匹配关键词；自动提取文本内 `http(s)://` 链接并生成一键跳转胶囊按钮 |
| ♻️ **24 小时回收站机制** | 勾选完成的任务平滑淡出并移入回收站，显示剩余清理倒计时，支持一键恢复或清空确认 |
| 🛡️ **单实例唤醒与开机自启** | 基于 `QLocalServer` 防止多开冲突，二次启动自动唤醒已有窗口；支持系统托盘常驻与注册表开机自启 |

---

## 🚀 快速开始 | Quick Start

### 前置要求 | Prerequisites

- Python 3.12+
- Windows 10 / 11（毛玻璃效果需 Windows 10 1803+）

### 安装运行 | Install & Run

```bash
git clone https://github.com/jiang171/jiabei-Notes.git
cd jiabei-Notes
pip install -r requirements.txt
python src/main.py
```

### 运行自动化测试 | Run Tests

```bash
python -m unittest discover -s tests -p "test_*.py" -v
```

### 打包构建 | Build Executable

```powershell
py -3.12 -m pip install pyinstaller
py -3.12 -m PyInstaller --noconfirm --clean DesktopMemo.spec
# 或生成中文名可执行文件：
py -3.12 -m PyInstaller --noconfirm --clean 备忘录.spec
```

构建产物位于 `dist/` 目录。

---

## 📖 使用指南与快捷键 | Usage & Shortcuts

| 操作 / 快捷键 | 说明 |
|------|------|
| `Ctrl + Alt + M` | 全局快捷键：一键折叠为桌宠化身 / 展开备忘录主窗口 |
| `Ctrl + N` | 快速在列表顶部新建一条备忘录并进入内联编辑 |
| `Ctrl + F` | 展开 / 收起实时关键词搜索过滤栏（`Esc` 清空收起） |
| `Ctrl + Enter` | 内联编辑状态下快速保存修改（`Esc` 取消编辑） |
| **拖拽任务卡片** | 在「手动排序」模式下按住卡片上下拖动，实时预览落点并重排 |
| **双击任务卡片** | 快速切换「置顶 / 取消置顶」（也可点击悬浮 📌 按钮或右键菜单） |
| **右键任务卡片** | 置顶、编辑、移动到指定分类、复制全文、打开链接或彻底删除 |
| **右键左侧分类** | 新建、编辑颜色与名称、上移 / 下移分类顺序或安全删除分类 |
| **桌宠互动** | 在桌宠头部来回轻抚触发摸头反馈；右键桌宠呼出投喂、25 分钟番茄钟、专注免打扰与陪伴手账菜单 |

---

## 🏗️ 项目结构 | Project Structure

```text
jiabei-Notes/
├── src/
│   ├── main.py                      # 程序启动入口（单实例守护、信号协同与生命周期管理）
│   ├── core/                        # 核心数据与领域服务层
│   │   ├── paths.py                 # 开发 / PyInstaller 打包环境统一路径寻址
│   │   ├── events.py                # 全局轻量事件总线 (AppEventBus Qt Signals)
│   │   ├── data_manager.py          # 双视图防冲突排序引擎、分类管理与 JSON 持久化仓储
│   │   └── reminder.py              # 到期巡检与 15 分钟冷却防抖提醒服务
│   ├── pet/                         # 独立桌宠引擎模块（双宿主防分身 + 多形象兼容）
│   │   ├── models.py                # 角色包自动发现、好感度等级、12 枚成就与时段问候语库
│   │   ├── effects.py               # 零额外句柄粒子特效、摸头手势检测与屏幕边缘探头控制
│   │   ├── renderers.py             # Live WebP 动画 / Moe 立绘 / 8×9 精灵图 / 文字徽章 多姿态脚底锚定呼吸渲染器
│   │   ├── bubble.py                # 暖奶油色自适应对话气泡组件
│   │   ├── pet_widget.py            # 折叠态桌宠化身控件与尺寸实时预览
│   │   ├── companion_window.py      # 独立桌面常驻陪伴窗口与右键互动菜单
│   │   ├── pomodoro_dialog.py        # 番茄钟专注完成弹窗组件
│   │   ├── status_dialog.py         # 「思妤陪伴手账」好感度进度与成就画廊弹窗
│   │   ├── settings_panel.py        # 嵌入设置中心的桌宠配置面板
│   │   └── manager.py               # 桌宠总控管理器 (Facade + 番茄钟 + 闲置睡眠状态机)
│   ├── ui/                          # 备忘录现代视图层
│   │   ├── main_window.py           # 主窗口骨架、搜索/排序工具栏、八向缩放与折叠动画
│   │   ├── sidebar.py               # 左侧分类导航栏（未完成计数徽标、新建与右键管理）
│   │   ├── category_dialog.py       # 新建 / 编辑分类暖色色板弹窗
│   │   ├── task_list.py             # 分区任务列表与幽灵卡片丝滑拖拽重排容器
│   │   ├── task_item.py             # 任务卡片、悬浮操作栏、到期时间预设芯片与内联编辑器
│   │   ├── recycle_bin.py           # 回收站弹窗（24h 倒计时徽标、恢复与清空确认）
│   │   ├── settings_dialog.py       # 设置中心弹窗（开机自启、数据目录、桌宠与快捷键卡）
│   │   └── common/                  # 通用 UI 主题与基础组件库
│   │       ├── theme.py             # 暖棕书卷风设计令牌与全局公共 QSS
│   │       ├── frameless.py         # 无边框圆角阴影弹窗基类、矢量复选框与柔和分割线
│   │       ├── icons.py             # 高清 2x DPI SVG 矢量图标动态渲染引擎
│   │       ├── animations.py        # 控件淡入淡出与平滑高度过渡动画工具
│   │       └── elided_label.py      # 支持真实换行、关键词高亮与删除线的多行省略标签
│   └── platform_win/                # Windows 系统平台集成层
│       ├── acrylic.py               # Win32 毛玻璃合成 API
│       ├── startup.py               # 注册表开机自启管理
│       ├── hotkey.py                # 全局快捷键守护服务
│       └── tray.py                  # 系统托盘图标与快捷菜单服务
├── pets/
│   └── lu-siyu-live/                # 陆思妤 Live WebP 多姿态动画角色包 (pet_manifest.json，v3.0.0)
├── tests/                           # 自动化回归测试套件
│   ├── test_sorting_and_data.py     # 双视图排序不变量、置顶、拖拽重排与老数据迁移测试
│   ├── test_pet_engine.py           # 桌宠渲染器、双宿主互斥、边缘探头、摸头与番茄钟测试
│   └── test_ui_workflows.py         # 主窗口、分类弹窗、内联编辑、回收站与端到端 UI 测试
├── images/
│   └── banner.png                   # README 横版海报
├── icon.png                         # 应用图标
├── requirements.txt                 # Python 依赖清单
├── tasks.example.json               # 数据结构示例
├── DesktopMemo.spec                 # PyInstaller 打包配置（英文名）
├── 备忘录.spec                      # PyInstaller 打包配置（中文名）
└── LICENSE                          # MIT 许可证
```

---

## 🛠️ 技术栈 | Tech Stack

| 技术 | 用途 |
|------|------|
| [Python 3.12](https://www.python.org/) | 核心开发语言 |
| [PySide6](https://doc.qt.io/qtforpython/) | Qt6 跨模块响应式 GUI、自定义绘制与属性动画 |
| [keyboard](https://github.com/boppreh/keyboard) | Windows 全局热键监听 |
| [Pillow](https://python-pillow.org/) | 桌宠透明立绘与精灵帧图像处理 |
| [PyInstaller](https://pyinstaller.org/) | 独立单文件 Windows 可执行程序封装 |

---

## 🤝 贡献指南 | Contributing

1. Fork 本仓库
2. 创建特性分支 (`git checkout -b feature/your-feature`)
3. 提交改动 (`git commit -m "feat: add your feature"`)
4. 推送到分支 (`git push origin feature/your-feature`)
5. 创建 Pull Request

> `tasks.json` 已被 `.gitignore` 排除，首次运行程序会自动创建。数据格式参考 `tasks.example.json`。

---

## 📄 许可证 | License

本项目基于 [MIT License](LICENSE) 开源。

---

<div align="center">

**Made with ❤️ by [江加贝](https://github.com/jiang171)**

</div>
