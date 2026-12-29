<div align="center">

[简体中文](README.md) | **English**

<br />
<img src="assets/icon.png" width="110" alt="TeaPicK Icon" />

# TeaPicK

A lightweight, clean, zero-hassle course selection assistant for university EAMS portals

[![Python](https://badgen.net/badge/Python/3.12+/blue)](#quick-start)
[![Platform](https://badgen.net/badge/Platform/Windows/yellow)](#quick-start)
[![License](https://badgen.net/badge/License/MITNC-1.0/red)](../LICENSE)
[![Version](https://badgen.net/badge/Version/2.4.0/purple)](#roadmap)
[![Codename](https://badgen.net/badge/Codename/Earl%20Grey/0ea5e9)](#roadmap)

[Quick Start](#quick-start) · [Safety & Disclaimer](#safety-guidelines--disclaimer) · [Project Spec](PROJECT_SPEC.md) · [Frontend Spec](FRONTEND_SPEC.md) · [License](../LICENSE)

</div>

---

## Table of Contents

- [Safety Guidelines & Disclaimer](#safety-guidelines--disclaimer)
- [Overview](#overview)
- [Core Features](#core-features)
- [Repository Layout](#repository-layout)
- [Quick Start](#quick-start)
- [Roadmap](#roadmap)
- [Third-Party Dependencies](#third-party-dependencies)
- [Documentation & Contributing](#documentation--contributing)
- [License](#license)

---

## Safety Guidelines & Disclaimer

> Current version: **`2.4.0 Earl Grey`** (PyWebView frameless sky-blue desktop console + streamlined `config.toml` / `courses.txt` configuration + release notes & post-update dialog). Login flow, course pool parsing, and 63 unit tests are verified; end-to-end live POST selection will be further validated during the next open course selection window.

1. This project is strictly intended for educational research and personal productivity, and has **no official affiliation** with any university academic office or EAMS vendor.
2. This project **does not** bypass authentication or CAPTCHAs, and does not collect, store in plaintext, or upload credentials. Users sign in personally inside the launched browser window; session cookies stay in local memory only and are masked in logs.
3. Built-in rate limiting enforces a minimum request interval (`>= 0.5s`), caps concurrency at 8 worker threads, skips permanently conflicted courses, and aborts immediately on session expiration. Please choose a respectful interval and comply with your institution's policies — users assume all account and network risks.
4. This repository **contains no** personal credentials, student data, or proprietary third-party browser driver binaries.

---

## Overview

**TeaPicK** is a dual-mode (PyWebView desktop console + CLI) course selection helper built on Python 3.12+. Sign in once through the launched browser window and enter the course selection page — TeaPicK handles course ID resolution, scheduled countdowns, and rate-limited concurrent selection requests from there.

**👥 Contributors**
- 🍵 **红茶ZRedTea**: Project initiator, original implementation & acceptance testing
- 🧠 **Gemini Neon**: Architecture design, diagnostics & documentation planning
- ⚡ **Gemini Helium**: Refactoring, feature implementation & test verification

---

## Core Features

### 🪟 Sky-Blue Desktop Console (with CLI Fallback)
- Zero-build 2-page PyWebView interface (**Workbench** / **Settings**) with Light/Dark themes (circular orb ripple reveal), instant Chinese/English switching, and sliding pill indicators.
- **Frameless integrated titlebar** with Win11 DWM rounded corners, theme-synced border color, Win32 high-refresh drag, 8-way edge resizing, and taskbar-safe maximize.
- Custom window & startup experience: **CRT vertical collapse animation** for minimize/close (with reverse TV-on restore), **4-edge spring maximize/restore**, live CLI startup progress bar, background module preloading, and a reusable top task progress banner.
- Built-in **bilingual Changelog timeline modal** over a dimmed, blurred backdrop, plus an automatic first-launch-after-update **What's New** popup.
- Course cards with **vertical status light bars**, standalone scheduled start bar with countdown, custom decimal interval stepper (converts Chinese punctuation automatically), and a live color-coded log terminal; automatically checks and prompts to install **WebView2** on Windows (`--cli` for terminal mode).

### 🔌 Zero-Config Browser Sign-In
- Supports **Chrome / Edge** using isolated temporary user profiles so your daily browser stays untouched.
- Three-tier driver fallback: **local driver → Selenium Manager → `webdriver-manager`**.
- Tolerates JS alert dialogs during sign-in and automatically extracts the current `profileId` once you open the selection page.

### 📋 Simple Config & Batch Paste Import
- Single **`config.toml`** manages EAMS endpoints, `profileId`, and log retention — replacing scattered `.ini` files with automatic migration from legacy configs.
- Plain-text **`courses.txt`** (one course per line) supports space/tab/comma delimiters, `#` comments, automatic name/code order detection, and optional `group=<id>`.
- The **+ Add** modal supports **Manual Entry**, **Batch Paste Import**, and **Course Pool Search**.

### 🧮 Rate-Limited Concurrency & Smart Error Handling
- Up to **8 worker threads** with thread-local `requests.Session` instances and enforced `>= 0.5s` pacing.
- Retries transient failures (e.g., full class) while skipping hard conflicts (time clash, credit cap).
- Stops immediately on expired sessions (`401` / login redirects) to avoid spamming invalid requests.

### 📝 Clean Colored Logs & Privacy Protection
- Colors only the log level tag; verbose WebDriver stacktraces go strictly to `DEBUG` logs while the UI displays concise single-line errors.
- Rotating UTF-8 debug logs with automatic 14-day cleanup and masked cookie values.

---

## Repository Layout

```text
TeaPicK/
├── .github/workflows/
│   └── test.yml                  # GitHub Actions CI (compileall + unittest)
├── docs/
│   ├── assets/
│   │   └── icon.png              # Project icon (transparent rounded PNG)
│   ├── README.md                 # Simplified Chinese README
│   ├── README_EN.md              # English README (this file)
│   ├── PROJECT_SPEC.md           # Engineering spec, architecture & versioning policy
│   └── FRONTEND_SPEC.md          # PyWebView desktop console design spec
├── src/TeaPicK/
│   ├── __init__.py               # Package version & tea codename (2.4.0 Earl Grey)
│   ├── application.py            # Dual-mode entrypoint: GUI by default, --cli for terminal
│   ├── config/
│   │   ├── config.toml           # Unified config (endpoints + profileId + log policy + UI state)
│   │   └── courses.txt           # Line-based plain-text course list
│   ├── handlers/                 # Selenium login & 3-tier driver fallback (LoginHandler.py)
│   ├── managers/                 # Log rotation, masking, listeners & event bus
│   ├── models/                   # CourseModel dataclass & SelectionTypes enums
│   ├── modules/                  # Login, course matching & concurrent selection modules
│   ├── ui/                       # Frameless DWM/CRT frame, no-cache server, CLI progress, controller & BridgeApi
│   ├── utils/                    # PathUtil, TOML/TXT ConfigUtil & course pool parser
│   └── web/                      # Zero-build frontend assets (HTML / CSS / JS / i18n / changelog)
├── tests/
│   ├── test_p0_backend.py        # Concurrency, login resilience & logging tests
│   ├── test_p1_backend.py        # Paths, config migration/parsing, bus & callback tests
│   ├── test_p2_backend.py        # Course pool parser, groupId & session probe tests
│   ├── test_p3_backend.py        # Models, log rotation & version drift guard tests
│   └── test_ui_bridge.py         # WebView2 bootstrap, window motion, no-cache server, bridge API & update notice tests
├── build.py                      # PyInstaller packaging script
├── pyproject.toml                # Project metadata, dependencies & teapick entrypoint
├── uv.lock                       # uv lockfile
└── LICENSE                       # MITNC-1.0 license
```

---

## Quick Start

### 💿 Requirements
- **OS**: Windows 10 / 11 (Desktop Console + CLI); Linux (CLI mode)
- **Python**: 3.12+
- **Package Manager**: uv 0.8+
- **Runtime**: Microsoft Edge WebView2 on Windows (auto-detected and optionally installed at launch)

### 📦 Clone & Install
```powershell
git clone git@github.com:ZRedTea/TeaPicK.git
cd TeaPicK
uv sync
```

### ⚙️ Configuration
Default config files are created automatically under `src/TeaPicK/config/` on first launch (legacy `websiteConfig.ini`, `LogConfig.ini`, and `courseList.json` are migrated non-destructively):

- **`config.toml`**: EAMS endpoint URLs, current `profile` (`profileId`), and log rotation/retention settings
- **`courses.txt`**: One course per line, supporting space/tab/comma delimiters, `#` comments, and optional `group=<id>`

```text
# Format: courseNo [courseName] [group=groupId]
26271.28120030-1.08 Info Retrieval
26271.28120080-2.11 Network Security group=7478
```

### 🔧 Run
Launch the desktop console (default):
```powershell
uv run teapick
```
Run in CLI mode:
```powershell
uv run teapick --cli
```
Or execute the module script directly:
```powershell
uv run python src/TeaPicK/application.py
```

### 📦 Optional Packaging
```powershell
uv sync --extra build
uv run python build.py
```

---

## Roadmap

- [x] Browser sign-in automation with 3-tier driver fallback
- [x] Course pool parsing, search & group selection support
- [x] Multi-threaded rate-limited selection & conflict classification
- [x] Colored rotating logs with cookie masking
- [x] Modern sky-blue desktop console with WebView2 auto-detection/install
- [x] Scheduled start countdown & visual course pool picker
- [x] Light/Dark themes & Chinese/English UI switching
- [x] Unified `config.toml` + `courses.txt` config & batch paste import
- [x] Frameless Win11 DWM rounded titlebar, CRT minimize/close/restore & 4-edge spring maximize animations
- [x] CLI startup progress bar, background module preloading & top task progress banner
- [x] Built-in bilingual Changelog timeline modal & post-update What's New dialog
- [ ] Live end-to-end POST verification during an open course selection window (`2.4.x` polish)

---

## Third-Party Dependencies

Runtime dependencies (exact locked versions in [`uv.lock`](../uv.lock) and [`pyproject.toml`](../pyproject.toml)):

- **[Beautiful Soup 4 (`bs4`)](https://www.crummy.com/software/BeautifulSoup/)** (`MIT`) — HTML parsing and selection response extraction
- **[colorlog](https://github.com/borntyping/python-colorlog)** (`MIT`) — Level-colored terminal log formatting
- **[pywebview](https://pywebview.flowrl.com/)** (`BSD-3-Clause`) — Native WebView desktop window wrapper (WebView2 on Windows)
- **[Requests](https://requests.readthedocs.io/)** (`Apache-2.0`) — HTTP session handling and concurrent requests
- **[Selenium](https://www.selenium.dev/)** (`Apache-2.0`) — Browser login guidance, alert handling & cookie export
- **[webdriver-manager](https://github.com/SergeyPirogov/webdriver_manager)** (`Apache-2.0`) — Fallback driver download helper

Optional build dependency (`build` extra):

- **[PyInstaller](https://pyinstaller.org/)** (`GPL-2.0-or-later WITH Bootloader-exception`) — Used only for packaging standalone executables

---

## Documentation & Contributing

- **Docs**: [Engineering Spec & Architecture](PROJECT_SPEC.md) · [Frontend Design Spec](FRONTEND_SPEC.md) · [简体中文 README](README.md)
- **Local Checks**: Run syntax checks and the test suite before submitting changes (baseline: **63/63 passing**):

```powershell
uv run python -m compileall -q src/TeaPicK tests
uv run python -m unittest discover -s tests -v
```

---

## License

This project is licensed under **MIT + NO CLAUDE License (MITNC-1.0)** (`LicenseRef-MITNC-1.0`). See [LICENSE](../LICENSE) for details.

---

<div align="center">

If this project helped you, please give it a ⭐Star!

</div>
