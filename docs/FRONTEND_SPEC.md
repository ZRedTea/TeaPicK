# TeaPicK 新版前端设计规范

> 状态：已与用户确认方案，待在 `develop-frontend` 分支实施（F1 -> F2 -> F3）。
> 最后更新：2026-12-28

---

## 1. 技术选型与协议兼容

- **桌面壳**：`pywebview`（**BSD-3-Clause**，Windows 10/11 直接调用系统 Edge WebView2 Runtime，不打包 Chromium，体积轻量且与 **`MITNC-1.0`** 完全兼容）。
- **Web 前端形态**：**零构建纯原生现代 Web 前端**（`HTML5` + 模块化 `CSS` + `ES Module JS`）。
  - 无需 Node.js / npm / Vite，保持纯 Python 仓库，`uv run teapick`、GitHub Actions CI 和 PyInstaller 打包零额外构建步骤。
- **严禁引入**：`PyQt6`、`PySide6-Fluent-Widgets` 等 GPLv3 依赖。

---

## 2. WebView2 前置检测与自动安装规范

文件：`src/TeaPicK/ui/webview_bootstrap.py`（仅依赖 Python 标准库 `winreg` / `ctypes` / `urllib.request` / `subprocess` / `tempfile`）。

1. **启动前注册表检测**（Windows）：
   - 检测官方 Evergreen WebView2 Runtime GUID：`{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}`。
   - 依次检查：
     - `HKLM\SOFTWARE\Microsoft\EdgeUpdate\Clients\{...}`
     - `HKLM\SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients\{...}`
     - `HKCU\SOFTWARE\Microsoft\EdgeUpdate\Clients\{...}`
   - 存在有效非空 `pv` 版本号即视为已安装（跳过安装，零耗时）。
2. **缺失时前置引导安装**：
   - 使用 `ctypes.windll.user32.MessageBoxW` 弹窗询问用户是否自动下载安装 Microsoft Edge WebView2 Runtime。
   - 用户确认后下载官方 Evergreen Bootstrapper（`https://go.microsoft.com/fwlink/p/?LinkId=2124703`）至临时目录并运行安装，安装结束后重新检测注册表。
   - 用户取消或离线下载失败时给出清晰提示并**优雅降级为 `--cli` 命令行模式**，不直接崩溃。
3. **提供状态查询函数** `get_webview2_status() -> dict`（`available`, `version`, `platform`），供「设置 -> 关于」展示。

---

## 3. 视觉设计：浅蓝色 / 天蓝色清透现代风

- **默认主题（浅色）**：
  - 外层背景：极浅雾蓝清透渐变（如 `#eef6fc` -> `#e3f0fa`），衬托中央悬浮大圆角工作台主卡片（`#ffffff` 或微透明冰白 + 柔和边框与轻阴影），明显区分背景与工作台主体。
  - 主强调色：天蓝 / 蔚蓝（`#0ea5e9` -> `#0284c7`）。
  - 语义色（状态灯光条与日志级别标签）：
    - `idle`（待命）：灰蓝 `#94a3b8`
    - `selecting`（抢课中）：天蓝 `#0ea5e9`（呼吸脉冲动画）
    - `retrying`（重试中）：琥珀橙 `#f59e0b`
    - `success`（已选成功）：翠绿 `#10b981`
    - `failed`（失败/冲突）：珊瑚红 `#ef4444`
- **深色主题（可一键切换）**：深空暗蓝背景 + 柔和半透卡片 + 天蓝高光点缀，偏好保存在前端 `localStorage`。
- **日志区风格**：终端等宽字体风格，延续后端**仅级别标签上色**原则（`INFO` / `COMPE` / `WARN` / `ERROR` / `CRITI`）。

---

## 4. 已确认的双页面布局

顶栏常驻：`TeaPicK` 标志 + 页面切换 `[ 抢课工作台 | 设置 ]` + 全局登录态胶囊（未登录 / 会话有效 / 已失效）与 `[探活]` 按钮。

### 页面 1：抢课工作台（主体一块大圆角悬浮卡片）

```text
╭────────────────────────── 工作台主体大卡片 ────────────────────────╮
│ ┌────────────────────┐  ┌────────────────────────────────────────┐ │
│ │ 课程列表  [+][刷新] │  │ profileId [2026]  间隔 [0.5s] 浏览器[v]│ │
│ ├────────────────────┤  │ [✓] 定时开抢 [2026-12-28 12:00:00]     │ │
│ │▌信息检索     #370441│  │ [✓] 硬性冲突自动停止该课程             │ │
│ │▌26271.28120030-1.08│  │ [模拟登录] [获取课号] [开始抢课] [停止]│ │
│ ├────────────────────┤  ├────────────────────────────────────────┤ │
│ │▌网络与信息安全 待获取│  │ 实时日志     [全部|成功|警告|错误][清空]│ │
│ │▌26271.28120080-2.11│  │ [07:43:14] 登录处理 > INFO  | ...      │ │
│ └────────────────────┘  │ [07:43:15] 抢课模块 > COMPE | 抢课成功 │ │
│                         └────────────────────────────────────────┘ │
╰────────────────────────────────────────────────────────────────────╯
```

- **左侧课程卡片列**：
  - 每张卡片**最左侧有竖向状态灯光条**反映 `SelectionStatus`。
  - 展示字段：**课程名称**、**长课程编号（`courseNo`）**、**短数字课程序号（`courseId`，未获取显示“待获取”）**；有分组课时显示 `groupId` 标签，有最新服务端提示时显示简短详情（如“人数已满”“时间冲突”）。
  - 支持删除/编辑课程；顶部 `[+]` 弹出轻量添加弹窗（支持**手动添加**、**批量粘贴导入**多行课号，以及在已拉取课程数据后**搜索全校课程池一键加入并选择 `groupId`**），`[刷新]` 重新读取 `courses.txt`。
- **右侧上半区（参数与控制）**：
  - `profileId` 输入框（登录进选课页自动回填，手动修改自动保存）、抢课间隔（`>= 0.5s`）、浏览器选择（Chrome / Edge）、定时开抢开关与时间选择器（开启后显示实时倒计时，开抢前可自动探活提示）、硬性冲突自动停止开关。
  - 操作按钮：`模拟登录`、`获取课程序号`、`开始抢课`（天蓝主按钮）、`停止`，以及 `get_summary()` 汇总计数（总计/成功/失败）。
- **右侧下半区（实时日志区域）**：
  - 实时展示 terminal/后端通过 `LogManager.add_listener()` 推送的日志，支持按级别过滤（全部 / 成功 / 警告 / 错误）、清空、自动滚动与一键打开 `logs/` 目录。

### 页面 2：设置

- **外观主题**：浅色（默认天蓝清透风）/ 深色（深空暗蓝风）。
- **界面语言**：简体中文 / English（轻量 `scripts/i18n.js` 字典即时切换）。
- **站点与运行时目录**：编辑保存 `config.toml` 的 3 个教务接口 URL；展示 `PathUtil` 统一目录（`config` / `logs` / `cache` / `browser-profiles`）与打开按钮；提供手动关闭已保持打开的登录浏览器按钮。
- **关于**：动态读取 `TeaPicK.__version__` 与 `TeaPicK.__codename__`（当前版本为 `2.4.0 Earl Grey`）、协议（`MITNC-1.0`）、Python 版本与 WebView2 运行时状态、项目链接；版本旁提供「更新日志」按钮弹出暗化虚化历史小窗，并在版本更新后的首次启动自动弹出「本次更新内容」提醒。

---

## 5. 目录结构与前后端桥接契约

```text
src/TeaPicK/
├─ application.py               默认启动 GUI（uv run teapick），传 --cli 走原命令行模式
├─ ui/
│  ├─ __init__.py
│  ├─ webview_bootstrap.py      WebView2 检测与前置安装引导
│  ├─ bridge.py                 PyWebView JS API 桥接类（线程安全调度后端模块）
│  └─ app.py                    创建 WebView 窗口、绑定生命周期与事件推送
└─ web/
   ├─ index.html                双页面结构 + 添加/搜索课程弹窗
   ├─ styles/
   │  ├─ tokens.css             浅蓝清透风 / 深色主题变量
   │  └─ main.css               大卡片布局、灯光条卡片、控制区、日志区、动效
   └─ scripts/
      ├─ i18n.js                简体中文 / English 词典
      ├─ api.js                 封装 window.pywebview.api 调用与事件接收
      └─ app.js                 状态管理、双页面渲染、定时器与交互逻辑
```

### `BridgeApi` 核心方法（暴露给 `window.pywebview.api`）
- **初始化与配置**：`get_initial_state()`、`save_profile_id(profile_id)`、`save_website_config(updates)`、`get_courses()`、`save_courses(courses)`、`delete_course(course_no)`、`open_directory(kind)`。
- **登录与会话**：`start_login(browser_type, keep_open, auto_update_profile)`、`check_session()`、`close_browser()`。
- **课程池与 ID**：`fetch_course_ids()`、`search_course_pool(keyword)`、`get_course_groups(course_no)`。
- **抢课控制**：`start_selection(interval, stop_on_permanent_failure)`、`stop_selection()`、`get_summary()`。
- **系统信息**：`get_about_info()`。

### Python -> JS 实时事件推送（经 `window.evaluate_js(...)` 投递）
- `teapick:log`：结构化日志事件（来自 `MessageManager` / `LogManager`）
- `teapick:login_state`：登录状态、Cookie 数、自动识别的 `profileId`、错误信息
- `teapick:course_progress`：课程数据拉取与匹配进度
- `teapick:courses_updated`：课程列表或 `courseId` 更新
- `teapick:course_status`：`{courseNo, status, detail}`（实时驱动灯光条与提示）
- `teapick:selection_state`：任务运行态与 `get_summary()` 汇总

---

## 6. 分阶段实施路线（`develop-frontend` 分支）

1. **F1：启动器、依赖与桥接层**
   - 在 `pyproject.toml` 新增 `pywebview` 依赖（BSD-3-Clause）并同步 `uv.lock`。
   - 实现 `webview_bootstrap.py`、`bridge.py`、`app.py`，更新 `application.py`（默认 GUI、`--cli` 保留命令行）。
   - 补充 `tests/test_ui_bridge.py` 离线单元测试（无需启动真实 WebView2 窗口，保证 Linux CI 绿灯）。
2. **F2：浅蓝清透风双页面 Web 界面**
   - 完成 `index.html`、`tokens.css`、`main.css`、`i18n.js`、`api.js`、`app.js`。
   - 打通全部工作台交互、灯光条、课程池搜索弹窗、定时倒计时、实时分级日志与设置页。
3. **F3：回归测试、打包适配与真机验收**
   - 更新 `build.py`（包含 `src/TeaPicK/web;web` 数据目录与 `pywebview` 依赖，支持 `--windowed`）。
   - 跑通全量 `compileall` + `unittest`，并拉起真机窗口交由用户验收微调。
