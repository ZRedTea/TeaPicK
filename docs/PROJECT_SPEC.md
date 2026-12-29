# TeaPicK 项目工程规范与架构文档

> 最后更新：2026-12-28（对应 `develop` 分支 P0–P3 后端重构完成状态）
> 本文档用于项目长期维护与新会话/压缩上下文后的快速无缝接续。

---

## 1. 项目概览与协议约束

- **项目名称**：TeaPicK（作者：红茶RedTea）
- **定位**：基于 Python 3.12+ 的树维/EAMS 教务系统（默认 `jwxt.sias.edu.cn`）选课效率工具。
- **核心架构**：Selenium 浏览器手动过登录（初始化选课态） -> 导出 Cookies/Headers -> `requests.Session` 多线程限速并发 POST 抢课。
- **许可协议**：**MIT + NO CLAUDE License (`MITNC-1.0`)**
  - SPDX：`LicenseRef-MITNC-1.0`，`Copyright (c) 2025-2026 红茶RedTea`。
  - **重要**：属于自定义 source-available 协议（非 OSI 认证开源协议）。
  - **依赖选型约束**：严禁引入 GPLv3 传染性依赖（例如 `PyQt6`、`PySide6-Fluent-Widgets` 开源版）；优先选用 **MIT / BSD / LGPL** 协议依赖（如 `pywebview` BSD-3-Clause、纯 `PySide6` LGPLv3）。

---

## 2. Git 分支模型与回滚节点

- **`main`**：稳定基线分支，已同步 `MITNC-1.0` 协议（`f508bc3`，已推送 `origin/main`）。
- **`develop`**：后端主开发分支，已完成 P0–P3 全部后端优化、CI 与协议更新（`254131f`，已推送 `origin/develop`）。
- **`develop-frontend`**：新前端开发分支（已 fast-forward 同步至 `develop`，后续 F1–F3 前端开发在此分支进行）。
- **本地回滚标签（未推送远端）**：
  - `checkpoint-pre-p0-p2`（`4e37541`）：P0–P2 深度重构前基线
  - `checkpoint-p0-complete`（`c5c7ac1`）：剩余 P0 硬伤清零
  - `checkpoint-p1-complete`（`2a30a9e`）：P1 前端对接核心能力完成
  - `checkpoint-p2-complete`（`59c62e0`）：P2 业务增强与仓库清理完成
  - `checkpoint-pre-p3`（`189f624`）：真机登录三连修完成、P3 规范化前基线
  - `checkpoint-p3-packaging`（`b12bee6`）：标准 `src` 布局与 `teapick` 入口完成
  - `checkpoint-p3-models`（`b9f1e72`）：`SelectionTypes` 枚举与 `@dataclass` `CourseModel` 完成
  - `checkpoint-p3-complete`（`3913b8a`）：日志轮转、CI 工作流与 P3 测试完成
- **开发纪律**：重大改动前打本地回滚 tag，完成后先跑全量语法检查与 `unittest` 回归，再原子提交；未经用户确认不擅自 push 到远端。

---

## 3. 标准包结构与模块职责（`src/TeaPicK/`）

仓库采用标准 `src` 布局，`[tool.setuptools.packages.find] where = ["src"]`，内部统一使用 **`from TeaPicK.*`** 导入（严禁再写 `src.TeaPicK.*`）。

```text
src/TeaPicK/
├─ __init__.py                   暴露 __version__ 与 __codename__
├─ application.py                CLI 入口：main() / run()，保留脚本直跑 sys.path 引导
├─ handlers/
│  └─ LoginHandler.py            Selenium 驱动三级回退、隔离 profile、弹窗容错、Cookie 导出、profileId 提取
├─ managers/
│  ├─ LogManager.py              UTF-8 RotatingFileHandler、超期清理、仅级别标签着色、stacklevel、订阅总线
│  └─ MessageManager.py          线程安全轻量事件总线（subscribe / unsubscribe / publish / clear）
├─ models/
│  ├─ __init__.py                统一导出 CourseModel 与 SelectionTypes 枚举
│  ├─ CourseModel.py             @dataclass，支持 to_dict / from_dict 与旧版 get/set/isSelected 兼容
│  └─ SelectionTypes.py          StrEnum / IntEnum：SelectionStatus / SelectResultCode / SelectOutcome
├─ modules/
│  ├─ LoginModule.py             登录封装、detected_profile_id、auto_update_profile、is_session_valid、close
│  ├─ CourseModule.py            协调拉取课程数据、内存匹配、多课程组 WARN 提示、progress_callback
│  └─ SelectModule.py            queue.Queue + 线程独立 Session、限流、401/409 分类、2/3 参回调、get_summary
└─ utils/
   ├─ PathUtil.py                统一管理开发/打包环境路径：config / logs / cache / browser-profiles
   ├─ ConfigUtil.py              INI/JSON 校验读取与原子写回（save_website_config / update_profile_id / save_course_list）
   └─ CourseIdUtil.py            课程数据下载缓存、内存正则匹配、零依赖 JS 数组解析课程池与检索
```

其余重要文件：
- `pyproject.toml`：定义 `teapick = "TeaPicK.application:main"` 入口与可选依赖 `build`。
- `build.py`：PyInstaller 打包脚本（已加 `--paths=src`，预留 GUI 切换 `--windowed` 与携带 `web/` 资源）。
- `.github/workflows/test.yml`：GitHub Actions CI（Python 3.12 + `uv sync --locked` + `compileall` + `unittest`）。
- `tests/`：
  - `test_p0_backend.py`（21 项）：并发抢课、无效 ID 跳过、即时停止、401 中止、动态 Referer、驱动回退、`detach`、弹窗容错、配置校验、模型、线程独立 Session、日志脱敏/截断/着色/文件名、`application` 双模式导入。
  - `test_p1_backend.py`（9 项）：`PathUtil` 打包/开发路径、配置原子读写与去重、`profileId` 自动提取与回填、`MessageManager` 异常隔离、日志订阅、2/3 参回调与 `get_summary()`、内存直解。
  - `test_p2_backend.py`（6 项）：合成与真实 `course_data.action` 课程池解析/检索/课程组提取、`groupId` 提交、永久冲突 vs 可重试分类、`is_session_valid()` 探活。
  - `test_p3_backend.py`（4 项）：`CourseModel` dataclass 序列化、枚举兼容性、`RotatingFileHandler` 与过期清理、`__version__` 与 `teapick` 入口注册。
- 已清理/废弃：`src/TeaPicK/utils/SessionUtil.py` 已删除；根 `.gitignore` 已忽略 `__pycache__/`、`*.pyc`、`chromedriver.exe`、`msedgedriver.exe`；`src/TeaPicK/.gitignore` 已忽略 `logs`、`*.log`、`*.action`、`browser-profiles/`、`cache/`。

---

## 4. 关键真机排错经验与业务约束

1. **必须进入选课页才能初始化选课态**：
   - 真机实测表明，仅完成 `loginExt.action -> homeExt.action` 后直接请求 `stdElectCourse!data.action?profileId=...` 会返回 **`HTTP 403`**。
   - 必须开启 `wait_for_course_page=True`，等待用户手动点进 `stdElectCourse!defaultPage.action` 后再导出 Session。
2. **本地驱动版本过旧自动回退**：
   - 仓库本地曾留存只支持 Chrome 150 的 `chromedriver.exe`，而系统 Chrome 已为 159。
   - `LoginHandler._create_driver()` 现按 **本地驱动 -> Selenium Manager -> `webdriver-manager`** 三级回退（注意：不要向 `stdout`/日志打印未脱敏 Cookie）。
3. **登录弹窗容错**：
   - 登录页弹出普通 JS `alert()`（如“用户名称不能为空”）时，Selenium 轮询 `current_url` 会抛 `UnexpectedAlertPresentException`（继承自 `WebDriverException`）。
   - 已配置 `unhandledPromptBehavior = "ignore"` 并在 `wait_for_login()` / `wait_for_course_selection_page()` 轮询中忽略弹窗、去重记录 `DEBUG`。
4. **保持浏览器窗口（`detach=True`）**：
   - 已在 Chrome / Edge Options 中添加 `options.add_experimental_option("detach", True)`。
   - 注意：在 Agent 沙箱终端中，短脚本退出时会触发 Windows Job Object 回收子进程树导致 Chrome 被关掉；在用户自己的本地 PowerShell 中运行 `uv run teapick` 时窗口会正常保留。
5. **日志约定**：
   - 控制台格式：`[%(asctime)s] %(name)-6s > %(log_color)s%(levelname)-5s%(reset)s | %(message)s`（**仅级别标签上色**）。
   - 文件日志使用 `RotatingFileHandler`（默认 `10 MB` x `5` 份，UTF-8，自动清理 `14` 天前日志），并通过 `stacklevel` 记录真实调用文件名。
   - Cookie 日志统一脱敏（4 前缀 + 4 后缀 + 长度，短值仅记录 `<N chars>`）；`404` 响应 HTML 仅在 `DEBUG` 记录前 500 字符摘要。
6. **真实课程池数据结构**：
   - `src/TeaPicK/course_data.action` 约 2.95 MB，格式为 `var lessonJSONs = [{id:...,no:'...',name:'...',schLessonGroups:[{id:...,indexNo:...,stdCount:...,getStdCountLimit:...}]}, ...];`。
   - `CourseIdUtil._js_array_to_json()` 已通过零依赖状态机完整解析该真实文件；多课程组选课时 `schLessonGroup_{courseId}` 需传对应 `groupId`（未分组传 `'undefined'`）。

---

## 5. 开发环境与常用命令（Windows PowerShell 5.1）

> 注意：PowerShell 5.1 不支持 `&&` / `||`，链式命令使用 `;` 并检查 `$LASTEXITCODE`。

```powershell
# 同步依赖（离线优先）
uv sync --offline

# 启动 CLI（任意目录）
uv run teapick

# 全量语法检查
uv run --offline python -m compileall -q src/TeaPicK tests

# 全量单元测试（当前基线：40/40 通过）
uv run --offline python -m unittest discover -s tests -v
```

- **本地代理与 GitHub CLI**：用户代理常驻 `http://127.0.0.1:7897`；已安装官方 GitHub 插件（登录账号 `ZRedTea`），调用 `gh` 时使用 `C:\Users\15824\.gemini\config\plugins\github\skills\github\scripts\gh.cmd` 并临时设置 `HTTP_PROXY` / `HTTPS_PROXY` 环境变量。
- **Git 远程**：`origin` 为 `git@github.com:ZRedTea/TeaPicK.git`（SSH 已配置可用）。

---

## 6. 项目版本与代号更新规范

### 6.1 语义化版本号（SemVer 2.0.0）
格式：`MAJOR.MINOR.PATCH`（预发布可附加 `-alpha.N` / `-beta.N` / `-rc.N`）。

- **MAJOR（主版本）**：重大架构或交互形态跃迁（例如接入全新桌面控制台 GUI 正式发布时升至 `2.0.0`），或不兼容的重大接口变更。
- **MINOR（次版本）**：向后兼容的重要功能新增或成体系的后端重构（例如当前后端加固与工程规范化升至 `1.1.0`）。
- **PATCH（修订号）**：向后兼容的 Bug 修复、小幅体验优化或安全/驱动兼容修补。
- **预发布后缀**：开发内测用 `-alpha.N`，公开测试/等选课窗口实测用 `-beta.N`，发布候选版用 `-rc.N`。

### 6.2 茶韵系列版本代号（Codename）
呼应项目名 `TeaPicK` 与作者 `RedTea`，按**重大里程碑或主版本线**按英文字母顺序启用一个经典茶名作为版本代号（同一版本线内的常规 `MINOR`/`PATCH` 与预发布版本可沿用同一代号）：

| 版本线 | 代号 | 代表里程碑 |
| --- | --- | --- |
| `1.0.x` | **Assam** | 初代 CLI 选课工具版本 |
| `1.1.x–1.2.x` | **Ceylon** | 后端并发加固、工程规范化、`config.toml` + `courses.txt` 配置体系重构与桌面控制台预览 |
| `2.0.x–2.3.x` | **Darjeeling** | PyWebView 浅蓝清透无边框桌面控制台、`config.toml`/`courses.txt` 配置体系、品牌图标、启动加速、任务进度条与 CRT/四边弹性窗口动效 |
| `2.4.x` | **Earl Grey** | 更新日志时间线小窗与版本更新后首次启动提醒（当前：`2.4.0`） |

后续代号按字母序延续：`Formosa` -> `Gyokuro` -> ...

### 6.3 每次发版/升版同步更新清单（必检项）
1. `pyproject.toml` 中的 `[project].version`。
2. `src/TeaPicK/__init__.py` 中的 `__version__` 与 `__codename__`。
3. 运行 `uv sync --offline` 刷新 `uv.lock`（否则 CI 中 `uv sync --locked` 会校验失败）。
4. `docs/README.md` 顶部 `Version` 与 `Codename` 徽章。
5. `src/TeaPicK/web/scripts/changelog.js` 新增本版本的双语更新日志条目。
6. `tests/test_p3_backend.py` 中的版本一致性断言（用 `tomllib` 校验 `pyproject.toml` 与 `TeaPicK.__version__` / `__codename__` 同步）。
7. 正式合入 `main` 发布时，在 `main` 上打发布标签 `vX.Y.Z`（如 `v1.1.0`）。
