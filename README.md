<div align="center">

![banner](images/banner.png)

# 📝 加贝备忘录 Jiabei Notes

**练手自用的桌面备忘录工具 — A personal memo app built with PySide6**

[![Python](https://img.shields.io/badge/Python-3.12-blue.svg)]()
[![PySide6](https://img.shields.io/badge/PySide6-6.10-green.svg)]()
[![Platform](https://img.shields.io/badge/Platform-Windows-purple.svg)]()
[![License](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

</div>

---

## 📖 项目简介 | Introduction

**中文** | 加贝备忘录是一款基于 Python 和 PySide6 开发的练手自用工具。它采用透明无边框窗口设计，支持任务分类管理、时间提醒、系统托盘、全局快捷键等功能，帮助你高效管理日常事务。

**English** | Jiabei Notes is a personal practice tool built with Python and PySide6. It features a transparent borderless window, task categorization, time reminders, system tray integration, and global hotkeys to help you manage daily tasks efficiently.

---

## ✨ 功能特性 | Features

| 功能 | 说明 |
|------|------|
| 🪟 **透明无边框窗口** | 极简界面，Windows 毛玻璃效果，透明度滑动条可调 |
| 🐾 **动态折叠宠物** | 窗口折叠为小图标吸附边缘，支持**加贝**角色动画或 **Codex Pet** 精灵表 |
| 📂 **任务分类管理** | 全部 / 待办 / 便签 / 工作 / 生活，支持自定义分类 |
| ⏰ **到期抖动提醒** | 设置截止时间，到期窗口抖动 + 背景色变化提醒 |
| ♻️ **回收站机制** | 完成任务进入回收站，24 小时自动清除 |
| 📌 **任务置顶** | 双击任务卡片即可置顶到列表首位 |
| ✏️ **内联编辑** | 点击编辑按钮直接在卡片内修改内容，支持自动换行 |
| 🎯 **全局快捷键** | `Ctrl+Alt+M` 快速折叠 / 展开窗口 |
| 🔄 **开机自启** | 设置面板一键开关开机自启动 |
| 🖼️ **宠物大小调节** | 设置面板拖动滑块调节折叠宠物大小（60%–180%） |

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

### 打包构建 | Build Executable

```bash
pip install pyinstaller
pyinstaller 备忘录.spec
```

产物在 `dist/` 目录。

---

## 📖 使用指南 | Usage Guide

| 操作 | 说明 |
|------|------|
| 添加任务 | 点击底部 "+ 添加备忘录" 按钮 |
| 完成任务 | 点击任务左侧复选框 |
| 编辑任务 | 点击任务右侧 ✏️ 编辑按钮 |
| 折叠 / 展开 | 点击右上角 "—" 按钮 或 `Ctrl+Alt+M` |
| 调节透明度 | 拖动顶部滑动条 |
| 查看回收站 | 点击底部 🗑️ 按钮 |
| 打开设置 | 点击 ⚙️ 齿轮图标（开机自启、宠物样式与大小） |
| 任务置顶 | 双击任务卡片 |

---

## 🏗️ 项目结构 | Project Structure

```
jiabei-Notes/
├── src/
│   ├── main.py                 # 程序入口
│   ├── data_manager.py         # 数据管理 (JSON 存储)
│   ├── utils.py                # 工具函数 (开机自启注册表)
│   └── ui/
│       ├── main_window.py      # 主窗口逻辑（~1200 行）
│       ├── task_item.py        # 任务列表项组件
│       ├── elided_label.py     # 多行省略文本标签
│       ├── recycle_bin.py      # 回收站对话框
│       ├── settings_dialog.py  # 设置面板
│       ├── acrylic.py          # Windows 毛玻璃 API
│       └── icons.py            # SVG 图标渲染系统
├── images/
│   └── banner.png              # README 横板海报
├── pets/lu-siyu/               # 宠物精灵表素材
├── icon.png                    # 应用图标
├── requirements.txt            # Python 依赖
├── tasks.example.json          # 数据格式示例
├── 备忘录.spec                 # PyInstaller 打包配置
├── DesktopMemo.spec            # PyInstaller 打包配置（英文名）
├── LICENSE                     # MIT 许可证
├── .gitignore
└── .gitattributes
```

---

## 🛠️ 技术栈 | Tech Stack

| 技术 | 用途 |
|------|------|
| [Python 3.12](https://www.python.org/) | 编程语言 |
| [PySide6](https://doc.qt.io/qtforpython/) | GUI 框架 (Qt for Python) |
| [keyboard](https://github.com/boppreh/keyboard) | 全局快捷键 |
| [Pillow](https://python-pillow.org/) | 图像处理 |
| [PyInstaller](https://pyinstaller.org/) | 打包为 Windows 可执行文件 |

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
