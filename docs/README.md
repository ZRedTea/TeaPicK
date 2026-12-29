<div align="center">

**简体中文** | [English](README_EN.md)

<br />
<img src="assets/icon.png" width="110" alt="TeaPicK Icon" />

# TeaPicK 学生便利工具

轻巧、顺手、免折腾的高校教务系统选课助手

[![Python](https://badgen.net/badge/Python/3.12+/blue)](#快速开始)
[![Platform](https://badgen.net/badge/Platform/Windows/yellow)](#快速开始)
[![License](https://badgen.net/badge/License/MITNC-1.0/red)](../LICENSE)
[![Version](https://badgen.net/badge/Version/2.4.0/purple)](#开发路线)
[![Codename](https://badgen.net/badge/Codename/Earl%20Grey/0ea5e9)](#开发路线)

[快速开始](#快速开始) · [安全准则](#安全准则与免责声明) · [工程规范](PROJECT_SPEC.md) · [前端设计](FRONTEND_SPEC.md) · [许可协议](../LICENSE)

</div>

---

## 目录

- [安全准则与免责声明](#安全准则与免责声明)
- [项目简介](#项目简介)
- [核心特色](#核心特色)
- [仓库目录结构](#仓库目录结构)
- [快速开始](#快速开始)
- [开发路线](#开发路线)
- [第三方依赖](#第三方依赖)
- [文档导航与参与开发](#文档导航与参与开发)
- [许可协议](#许可协议)

---

## 安全准则与免责声明

> 当前版本为 **`2.4.0 Earl Grey`**（全新 PyWebView 浅蓝清透现代风无边框桌面控制台 + `config.toml` / `courses.txt` 极简配置体系 + 更新日志时间线与升级提醒）。模拟登录、课程数据解析与 63 项单元测试已验证；真实选课窗口期的 POST 选课流程将在下次选课开放后进一步实机验证。

1. 本项目仅用于学习研究与个人选课效率辅助，与任何高校教务处或树维（EAMS）教务系统开发商无任何官方关联。
2. 本项目**不提供**任何绕过身份认证或验证码的功能，也不收集、明文存储或上传账号密码；用户需在弹出的浏览器中亲自完成登录，会话 Cookie 仅保留在本地内存并在日志中自动脱敏。
3. 内置安全限流保护（强制最小请求间隔 `>= 0.5s`、最大 8 线程并发、硬性冲突自动跳过、会话失效即时中止）。请合理设置请求间隔并遵守所在学校的网络与教务管理规定，因违规或高频请求造成的账号或网络风险由使用者自行承担。
4. 本仓库**不包含**任何个人账号凭据、学生隐私数据或第三方专有浏览器驱动二进制文件。

---

## 项目简介

TeaPicK 是一款基于 Python 3.12+ 的双模式（PyWebView 桌面控制台 + CLI）选课效率工具，帮助你省去反复手动刷课和折腾 Cookie 的时间。只需在弹出的浏览器窗口里正常登录一次并进入选课页面，剩下的课程匹配、定时倒计时与限速并发选课都可以交给 TeaPicK 自动完成。

**👥 开发人员**
- 🍵 **红茶ZRedTea**：项目发起、初代开发与需求验收
- 🧠 **Gemini Neon**：架构设计、问题诊断与文档规划
- ⚡ **Gemini Helium**：代码重构、功能实现与测试验证

---

## 核心特色

### 🪟 浅蓝清透桌面控制台（支持 CLI 回退）
- 基于 PyWebView 的零构建双页面控制台（**抢课工作台** / **设置**），支持浅色天蓝与深色暗蓝主题（色球圆形扩散切换）、简体中文 / English 即时切换与胶囊滑块过渡。
- 采用**无边框一体化顶栏**（Win11 DWM 原生圆角与主题联动边框），支持 Win32 高帧率拖拽、8 向边缘缩放与不遮挡任务栏的工作区最大化。
- 定制窗口与启动体验：最小化/关闭采用**老电视 CRT 垂向收束动画**（任务栏点回反向展开），最大化/还原采用**四边弹性动画**；启动配备 CLI 实时进度条、后台模块预加载与顶部通用任务进度横幅。
- 内置暗化虚化小窗的**双语更新日志时间线**，并在版本更新后的首次启动自动弹出「本次更新内容」提醒。
- 左侧课程卡片配备**竖向状态灯光条**，右侧整合独立定时开抢栏、自定义小数步进器（支持中文小数点自动转换）与实时彩色日志终端；Windows 下自动检测 **WebView2** 运行时并引导一键安装，传入 `--cli` 可切换纯命令行模式。

### 🔌 免手动配置 Cookie 的模拟登录
- 支持 **Chrome / Edge** 两种浏览器，使用独立临时配置目录，不会干扰你日常正在使用的浏览器。
- 本地驱动缺失或版本过旧时，按 **本地驱动 → Selenium Manager → `webdriver-manager`** 三级自动回退获取匹配驱动。
- 自动忽略登录过程中的网页提示弹窗，进入选课页面后自动提取本轮 `profileId`。

### 📋 极简配置与批量粘贴导入
- 使用 **`config.toml`** 统一管理站点接口与日志策略，彻底告别繁琐的多个 `.ini` 文件；旧版配置启动时自动平滑迁移。
- 使用 **`courses.txt`** 一行一门课，支持空格 / Tab / 逗号分隔、`#` 注释、课名与课号自动识别以及 `group=组ID`。
- 桌面端「+ 添加」弹窗支持 **手动添加 / 批量粘贴导入 / 课程池检索** 三种方式。

### 🧮 多线程限速并发与智能避坑
- 支持最多 **8 线程并发**与线程独立 `requests.Session`，配合 `>= 0.5s` 限流保护兼顾效率与稳定性。
- 自动识别「人数已满」等临时状态持续重试；遇到「时间冲突」「学分上限」等硬性冲突自动跳过该课程。
- 检测到登录会话失效（`401` / 登录页重定向）时立即中止，避免无效请求刷屏。

### 📝 清爽彩色日志与隐私保护
- 终端与桌面日志仅对级别标签上色；WebDriver 长 `Stacktrace` 仅写入 `DEBUG` 日志，前端 `ERROR` 保持清爽单行摘要。
- 调试日志按天归档、按体积轮转并自动清理 14 天前历史文件，且自动对 Cookie 等敏感会话信息脱敏。

---

## 仓库目录结构

```text
TeaPicK/
├── .github/workflows/
│   └── test.yml                  # GitHub Actions CI（compileall + unittest）
├── docs/
│   ├── assets/
│   │   └── icon.png              # 项目图标（透明圆角 PNG）
│   ├── README.md                 # 简体中文项目说明（本文档）
│   ├── README_EN.md              # 英文项目说明
│   ├── PROJECT_SPEC.md           # 工程规范、架构设计与版本代号规范
│   └── FRONTEND_SPEC.md          # PyWebView 桌面控制台前端设计规范
├── src/TeaPicK/
│   ├── __init__.py               # 包版本与茶韵代号（2.4.0 Earl Grey）
│   ├── application.py            # 双模式入口：默认启动 GUI，--cli 启动命令行
│   ├── config/
│   │   ├── config.toml           # 统一主配置（站点接口 + profileId + 日志策略 + UI 状态）
│   │   └── courses.txt           # 一行一门课的纯文本选课清单
│   ├── handlers/                 # Selenium 登录与驱动自动回退（LoginHandler.py）
│   ├── managers/                 # 日志轮转/脱敏/订阅与轻量事件总线
│   ├── models/                   # CourseModel 数据类与 SelectionTypes 状态枚举
│   ├── modules/                  # 登录、课程匹配、多线程并发选课核心模块
│   ├── ui/                       # 无边框 DWM/CRT 窗体、禁缓存服务、终端进度条、控制器与 BridgeApi
│   ├── utils/                    # 路径管理、TOML/TXT 配置工具、课程池解析器
│   └── web/                      # 零构建前端资源（HTML / CSS / JS / i18n / 更新日志）
├── tests/
│   ├── test_p0_backend.py        # 核心并发、登录容错与日志测试
│   ├── test_p1_backend.py        # 路径、配置迁移/解析、事件总线与回调测试
│   ├── test_p2_backend.py        # 课程池解析、分组提交与会话探活测试
│   ├── test_p3_backend.py        # 数据模型、日志轮转与版本一致性测试
│   └── test_ui_bridge.py         # WebView2 引导、窗体动效、禁缓存服务、桥接 API 与更新提醒测试
├── build.py                      # PyInstaller 打包脚本
├── pyproject.toml                # 项目元数据、依赖与 teapick 入口脚本
├── uv.lock                       # uv 锁定依赖文件
└── LICENSE                       # MITNC-1.0 许可协议
```

---

## 快速开始

### 💿 环境要求
- **操作系统**：Windows 10 / 11（桌面控制台 + CLI）；Linux（CLI 模式）
- **Python**：3.12+
- **包管理工具**：uv 0.8+
- **运行时**：Windows 桌面端需要 Microsoft Edge WebView2（缺失时启动器会自动提示并安装）

### 📦 克隆与安装
```powershell
git clone git@github.com:ZRedTea/TeaPicK.git
cd TeaPicK
uv sync
```

### ⚙️ 修改配置
首次运行会自动生成默认配置文件，位于 `src/TeaPicK/config/`（若检测到旧版 `websiteConfig.ini` / `LogConfig.ini` / `courseList.json` 会自动平滑迁移并保留原文件备份）：

- **`config.toml`**：集中管理教务系统地址、当前选课轮次 `profile`（`profileId`）以及日志轮转与保留策略
- **`courses.txt`**：一行一门课，支持空格 / Tab / 逗号分隔、`#` 注释，分组课可追加 `group=组ID`

```text
# 格式：课号 [课程名] [group=组ID]
26271.28120030-1.08 信息检索
26271.28120080-2.11 网络与信息安全 group=7478
```

### 🔧 启动运行
默认启动桌面控制台：
```powershell
uv run teapick
```
也可以传入 `--cli` 使用命令行模式：
```powershell
uv run teapick --cli
```
或者直接运行入口脚本：
```powershell
uv run python src/TeaPicK/application.py
```

### 📦 可选打包
```powershell
uv sync --extra build
uv run python build.py
```

---

## 开发路线

- [x] 浏览器模拟登录与驱动三级自动匹配
- [x] 课程自动解析、检索与分组支持
- [x] 多线程限速抢课与冲突自动识别
- [x] 彩色日志、轮转清理与脱敏保护
- [x] 全新桌面控制台界面（浅蓝清透现代风，内置 WebView2 自动检测安装）
- [x] 定时开抢倒计时与可视化课程池搜索添加
- [x] 浅色/深色主题与中/英文界面切换
- [x] 统一 `config.toml` + `courses.txt` 配置体系与批量粘贴导入
- [x] 无边框 Win11 DWM 圆角顶栏、老电视 CRT 开关机与四边弹性窗口动效
- [x] CLI 启动进度条、后台模块预加载与顶部通用任务进度横幅
- [x] 内置双语更新日志时间线小窗与版本更新后首次启动提醒
- [ ] 选课窗口期真实选课 POST 端到端实机验证与 `2.4.x` 稳定性打磨

---

## 第三方依赖

运行时依赖（完整锁版本见 [`uv.lock`](../uv.lock) 与 [`pyproject.toml`](../pyproject.toml)）：

- **[Beautiful Soup 4 (`bs4`)](https://www.crummy.com/software/BeautifulSoup/)** (`MIT`) — HTML 响应解析与选课结果消息提取
- **[colorlog](https://github.com/borntyping/python-colorlog)** (`MIT`) — 终端分级彩色日志输出
- **[pywebview](https://pywebview.flowrl.com/)** (`BSD-3-Clause`) — 轻量级原生 WebView 桌面窗口容器（Windows 基于 WebView2）
- **[Requests](https://requests.readthedocs.io/)** (`Apache-2.0`) — HTTP 会话保持与多线程选课请求
- **[Selenium](https://www.selenium.dev/)** (`Apache-2.0`) — 浏览器登录引导、弹窗容错与 Cookie 导出
- **[webdriver-manager](https://github.com/SergeyPirogov/webdriver_manager)** (`Apache-2.0`) — 浏览器驱动三级回退的自动下载兜底

可选构建依赖（`build` 分组）：

- **[PyInstaller](https://pyinstaller.org/)** (`GPL-2.0-or-later WITH Bootloader-exception`) — 仅用于本地打包独立可执行文件

---

## 文档导航与参与开发

- **项目文档**：[工程规范与架构文档](PROJECT_SPEC.md) · [新版前端设计规范](FRONTEND_SPEC.md) · [English README](README_EN.md)
- **本地验证**：提交改动前请先运行语法检查与全量单元测试（当前基线 **63/63 通过**）：

```powershell
uv run python -m compileall -q src/TeaPicK tests
uv run python -m unittest discover -s tests -v
```

---

## 许可协议

本项目采用 **MIT + NO CLAUDE License (MITNC-1.0)**（`LicenseRef-MITNC-1.0`），详情请参阅 [LICENSE](../LICENSE)。

---

<div align="center">

如果这个项目帮到了你，请点一下⭐Star!

</div>
