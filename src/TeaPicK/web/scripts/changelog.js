export const CHANGELOG = [
  {
    version: "2.4.0",
    codename: "Earl Grey",
    date: "2026-12-30",
    highlight: true,
    title: {
      "zh-CN": "更新日志时间线与升级提醒",
      en: "Release Notes & Update Notice",
    },
    changes: [
      {
        type: "feat",
        text: {
          "zh-CN": "设置页版本旁新增「更新日志」按钮，支持在暗化虚化小窗中按时间线浏览全部历史版本。",
          en: "Added a Changelog button beside the version in Settings with a dimmed, blurred timeline modal.",
        },
      },
      {
        type: "feat",
        text: {
          "zh-CN": "新增版本更新后首次启动提醒弹窗，自动展示本版本核心变更，并在 config.toml 持久化已读版本记录。",
          en: "Added a first-launch-after-update What's New dialog backed by config.toml [ui].last_seen_version.",
        },
      },
      {
        type: "improve",
        text: {
          "zh-CN": "启用全新茶韵里程碑代号 Earl Grey，同步完善中英双语界面与发版日志规范。",
          en: "Introduced the new milestone codename Earl Grey with full bilingual copy and release checklist updates.",
        },
      },
    ],
  },
  {
    version: "2.3.2",
    codename: "Darjeeling",
    date: "2026-12-30",
    highlight: false,
    title: {
      "zh-CN": "老电视开关机与四边弹性窗口动效",
      en: "CRT Collapse & 4-Edge Spring Window Motion",
    },
    changes: [
      {
        type: "feat",
        text: {
          "zh-CN": "最小化与关闭新增老电视 CRT 垂向收束动画，任务栏点回支持反向开机展开动画。",
          en: "Added real-window CRT vertical collapse animations for minimize/close and reverse TV-on restore.",
        },
      },
      {
        type: "feat",
        text: {
          "zh-CN": "最大化与还原升级为四边同步弹性动画，并同步深色模式窗口底色防止边缘闪白。",
          en: "Upgraded maximize/restore to 4-edge spring interpolation with theme-synced WinForms background color.",
        },
      },
    ],
  },
  {
    version: "2.3.1",
    codename: "Darjeeling",
    date: "2026-12-30",
    highlight: false,
    title: {
      "zh-CN": "禁用 WebView2 旧缓存并加固窗口交互",
      en: "WebView2 No-Cache Server & Win32 Hardening",
    },
    changes: [
      {
        type: "fix",
        text: {
          "zh-CN": "新增 NoCacheBottleServer 与启动 HTTP 缓存清理，彻底解决 WebView2 缓存旧版前端页面的问题。",
          en: "Added NoCacheBottleServer and startup HTTP cache purge so WebView2 never serves stale frontend assets.",
        },
      },
      {
        type: "improve",
        text: {
          "zh-CN": "加固 64 位 Win32 API 签名与 HWND 缓存，修复最大化状态下还原图标被隐藏的 CSS 问题。",
          en: "Hardened 64-bit Win32 signatures and HWND caching; fixed the CSS selector hiding the restore icon.",
        },
      },
    ],
  },
  {
    version: "2.3.0",
    codename: "Darjeeling",
    date: "2026-12-30",
    highlight: false,
    title: {
      "zh-CN": "无边框一体化顶栏与 Win11 圆角",
      en: "Frameless Integrated Titlebar & Win11 Corners",
    },
    changes: [
      {
        type: "feat",
        text: {
          "zh-CN": "全新无边框一体化顶栏，原生支持 Win11 DWM 圆角与主题联动边框色。",
          en: "Introduced a frameless integrated titlebar with Win11 DWM rounded corners and theme-synced border color.",
        },
      },
      {
        type: "feat",
        text: {
          "zh-CN": "实现 Win32 高帧率顶栏拖拽、8 向边缘缩放与不遮挡任务栏的工作区最大化。",
          en: "Implemented Win32 drag, 8-way edge resizing, and taskbar-safe work-area maximize.",
        },
      },
    ],
  },
  {
    version: "2.2.2",
    codename: "Darjeeling",
    date: "2026-12-29",
    highlight: false,
    title: {
      "zh-CN": "页面滑动过渡修复",
      en: "Directional Page Slide Fix",
    },
    changes: [
      {
        type: "fix",
        text: {
          "zh-CN": "修复工作台/设置页面水平滑动切换被 CSS 优先级覆盖的问题，过渡更顺滑自然。",
          en: "Fixed CSS specificity on the Workbench/Settings horizontal slide transition.",
        },
      },
    ],
  },
  {
    version: "2.2.1",
    codename: "Darjeeling",
    date: "2026-12-28",
    highlight: false,
    title: {
      "zh-CN": "桌面控制台交互细节打磨",
      en: "Desktop Console UX Polish",
    },
    changes: [
      {
        type: "improve",
        text: {
          "zh-CN": "补齐日志贴底智能滚动、课程原位修改编号、参数本地记忆、弹窗 Esc/Enter 快捷键与删除二次确认。",
          en: "Added smart log auto-scroll, in-place course editing, control persistence, Esc/Enter shortcuts, and 2-step delete confirm.",
        },
      },
    ],
  },
  {
    version: "2.2.0",
    codename: "Darjeeling",
    date: "2026-12-28",
    highlight: false,
    title: {
      "zh-CN": "启动提速与任务进度条",
      en: "Faster Startup & Task Progress Banner",
    },
    changes: [
      {
        type: "feat",
        text: {
          "zh-CN": "新增 CLI 终端实时启动进度条、核心模块后台预加载与顶部通用任务进度条横幅。",
          en: "Added live CLI startup progress, background module preloading, and a reusable top task progress banner.",
        },
      },
    ],
  },
  {
    version: "2.1.0–2.1.5",
    codename: "Darjeeling",
    date: "2026-12-27",
    highlight: false,
    title: {
      "zh-CN": "品牌图标与主题动效",
      en: "Brand Icon & Theme Ripple Motion",
    },
    changes: [
      {
        type: "feat",
        text: {
          "zh-CN": "接入 TeaPicK 透明圆角品牌图标、顶栏/弹窗蓝色胶囊滑块切换、主题色球圆形扩散切换动效与轻盈微弹交互反馈。",
          en: "Added the TeaPicK rounded icon, sliding pill indicators, flat theme orb circular ripple reveal, and subtle spring feedback.",
        },
      },
    ],
  },
  {
    version: "2.0.0",
    codename: "Darjeeling",
    date: "2026-12-27",
    highlight: true,
    title: {
      "zh-CN": "PyWebView 桌面控制台正式发布",
      en: "PyWebView Desktop Console Launch",
    },
    changes: [
      {
        type: "feat",
        text: {
          "zh-CN": "全新 PyWebView 浅蓝清透现代风双页面桌面控制台正式发布，支持深浅主题、中英双语与状态灯光条课程卡片。",
          en: "Launched the sky-blue translucent PyWebView 2-page console with Light/Dark themes, bilingual UI, and status light bars.",
        },
      },
    ],
  },
  {
    version: "1.2.0–1.2.1",
    codename: "Ceylon",
    date: "2026-12-27",
    highlight: false,
    title: {
      "zh-CN": "极简配置重构与批量导入",
      en: "Config Simplification & Batch Import",
    },
    changes: [
      {
        type: "feat",
        text: {
          "zh-CN": "配置文件重构为 config.toml + courses.txt，支持旧版自动平滑迁移与批量粘贴导入课程。",
          en: "Unified legacy INI/JSON files into config.toml and courses.txt with auto-migration and batch paste import.",
        },
      },
      {
        type: "improve",
        text: {
          "zh-CN": "新增自定义小数步进器（兼容中文小数点）与独立定时开抢栏。",
          en: "Added a custom decimal interval stepper (IME-friendly) and a standalone scheduled start bar.",
        },
      },
    ],
  },
  {
    version: "1.1.0",
    codename: "Ceylon",
    date: "2026-12-27",
    highlight: true,
    title: {
      "zh-CN": "后端并发加固与工程规范化",
      en: "Backend Hardening & Engineering Standards",
    },
    changes: [
      {
        type: "feat",
        text: {
          "zh-CN": "后端多线程限速并发加固、WebDriver 三级自动回退、日志轮转脱敏与完整单元测试覆盖，协议升级为 MITNC-1.0。",
          en: "Hardened concurrent selection, added 3-tier WebDriver fallback, log rotation/masking, unit tests, and upgraded license to MITNC-1.0.",
        },
      },
    ],
  },
  {
    version: "1.0.0",
    codename: "Assam",
    date: "2026-12-26",
    highlight: false,
    title: {
      "zh-CN": "初代 CLI 选课助手",
      en: "Initial CLI Release",
    },
    changes: [
      {
        type: "feat",
        text: {
          "zh-CN": "初代 TeaPicK 命令行自动模拟登录与教务系统选课助手。",
          en: "Initial TeaPicK command-line tool for browser sign-in and automated EAMS course selection.",
        },
      },
    ],
  },
];
