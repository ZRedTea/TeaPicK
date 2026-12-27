<h1 align="center">TeaPicK 学生便利工具</h1>
<p align="center">轻巧、顺手、免折腾的高校教务系统选课助手</p>
<div align="center">

<img src="https://img.shields.io/badge/Python-3.12+-blue" />
<img src="https://img.shields.io/badge/Platform-Windows-yellow" />
<img src="https://img.shields.io/badge/License-MITNC--1.0-red" />
<img src="https://img.shields.io/badge/Version-2.0.0%20Darjeeling-purple" />

</div>

---

## 📋 项目简介

TeaPicK 是一款基于 Python 的学生效率工具，帮助你省去反复手动刷课和折腾 Cookie 的时间，把精力留给更重要的事情。

只需在弹出的浏览器窗口里正常登录一次，剩下的课程匹配与并发抢课都可以交给 TeaPicK 自动完成。

**👥 开发人员**
- 🍵 **红茶ZRedTea**：项目发起、初代开发与需求验收
- 🧠 **Gemini Neon**：架构设计、问题诊断与文档规划
- ⚡ **Gemini Helium**：代码重构、功能实现与测试验证

---

## ✨ 核心特色

### 🔌 免手动配置 Cookie 的模拟登录
- 支持 **Chrome / Edge** 两种浏览器，使用独立临时配置目录，不会干扰你日常正在使用的浏览器。
- 本地驱动缺失或版本过旧时，**自动获取匹配版本的新驱动**，开箱即用。
- 自动忽略登录过程中的网页提示弹窗，进入选课页面后可自动识别本轮选课 ID。

### 🔗 课程自动匹配与分组支持
- 只需在配置文件中填写课程名与课程编号，程序会自动拉取课程数据并匹配系统内部序号。
- 支持带实验/分组的课程，可按需指定目标分组编号。

### 🧮 多线程限速并发与智能避坑
- 支持最多 **8 线程并发**，配合可自定义最小请求间隔，兼顾效率与稳定性。
- 自动识别「人数已满」等临时情况并持续重试；遇到「时间冲突」「学分上限」等硬性冲突时自动跳过该课程，不拖累其他课程。
- 自动检测登录会话失效并及时中止，避免无效请求刷屏。

### 📝 清爽彩色日志与隐私保护
- 终端仅对日志级别标签上色，关键状态一眼看清。
- 详细调试日志自动按天归档、按体积轮转并定期清理过期文件，方便排查问题。
- 日志中的 Cookie 等敏感会话信息自动脱敏，分享排错日志更安心。

---

## 🚧 开发路线

- [x] 浏览器模拟登录与驱动自动匹配
- [x] 课程自动解析、检索与分组支持
- [x] 多线程限速抢课与冲突自动识别
- [x] 彩色日志、轮转清理与脱敏保护
- [x] 全新桌面控制台界面（浅蓝清透现代风，内置 WebView2 自动检测安装）
- [x] 定时开抢倒计时与可视化课程池搜索添加
- [x] 浅色/深色主题与中/英文界面切换

---

## 🚀 快速开始

### 💿 环境要求
- Windows 10 / 11（或 Linux 任意发行版，命令行模式）
- Python 3.12+
- uv 0.8+

### 📦 克隆与安装
```powershell
git clone git@github.com:ZRedTea/TeaPicK.git
cd TeaPicK
uv sync
```

### ⚙️ 修改配置
首次运行会自动生成默认配置文件，位于 `src/TeaPicK/config/`（若检测到旧版 `websiteConfig.ini` / `LogConfig.ini` / `courseList.json` 会自动平滑迁移）：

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

---

## 🤝 参与开发

如果你打算贡献代码或二次开发，可以先阅读以下文档了解项目结构与设计约定：
- [工程规范与架构文档](PROJECT_SPEC.md)
- [新版前端设计规范](FRONTEND_SPEC.md)

提交改动前请运行本地测试：
```powershell
uv run python -m unittest discover -s tests -v
```

---

## 📄 许可协议

本项目采用 **MIT + NO CLAUDE License (MITNC-1.0)**（`LicenseRef-MITNC-1.0`），详情请参阅 [LICENSE](../LICENSE)。

---
<div align="center">

如果这个项目帮到了你，请点一下⭐Star!

</div>
