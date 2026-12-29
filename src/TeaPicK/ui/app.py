from __future__ import annotations

import ctypes
import sys

from TeaPicK import __codename__, __version__
from TeaPicK.managers.LogManager import LogManager
from TeaPicK.ui.bridge import BridgeApi, TeaPicKController
from TeaPicK.ui.http_server import build_no_cache_server_class, clear_webview_http_cache
from TeaPicK.ui.startup_progress import StartupProgress
from TeaPicK.ui.webview_bootstrap import ensure_webview2_runtime
from TeaPicK.utils.PathUtil import PathUtil


def run_gui(progress: StartupProgress | None = None) -> int:
    """启动 TeaPicK PyWebView 桌面控制台。返回 2 表示缺少 WebView2 运行时。"""
    logger = LogManager("桌面启动")
    if progress is None:
        logger.info(f"正在启动 TeaPicK {__version__} ({__codename__}) 图形界面")
        try:
            sys.stderr.flush()
            sys.stdout.flush()
        except Exception:
            pass
        prog = StartupProgress(enabled=True)
    else:
        prog = progress

    prog.update(35, "正在检测 WebView2 运行时...")
    if not ensure_webview2_runtime(interactive=True):
        prog.fail("未检测到可用的 WebView2 运行时")
        logger.warn("未检测到可用的 WebView2 Runtime，已放弃启动图形界面")
        return 2

    web_dir = PathUtil.get_web_dir()
    index_path = web_dir / "index.html"
    if not index_path.is_file():
        prog.fail(f"未找到前端入口文件：{index_path}")
        logger.error(f"未找到前端入口文件：{index_path}")
        return 1

    icon_name = "icon.ico" if sys.platform == "win32" else "icon.png"
    icon_path = web_dir / "assets" / icon_name
    icon_arg = str(icon_path) if icon_path.is_file() else None

    if sys.platform == "win32":
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("ZRedTea.TeaPicK")
        except Exception:
            pass

    prog.update(55, "正在初始化桌面控制器与桥接接口...")
    controller = TeaPicKController(subscribe_logs=True)
    api = BridgeApi(controller)

    prog.update(75, "正在启动 .NET / WebView2 图形窗口...")
    import webview

    no_cache_server = build_no_cache_server_class()

    window = webview.create_window(
        title=f"TeaPicK {__version__} ({__codename__})",
        url=str(index_path),
        js_api=api,
        width=1180,
        height=760,
        min_size=(960, 640),
        background_color="#eef6fc",
        frameless=True,
        easy_drag=False,
        shadow=True,
        server=no_cache_server,
    )
    controller.attach_window(window)

    def _on_loaded():
        controller.configure_window_frame()
        prog.finish("桌面控制台已就绪，正在后台预加载核心模块")
        controller.start_preload()

    def _on_closing():
        controller.shutdown()

    window.events.loaded += _on_loaded
    window.events.closing += _on_closing
    window.events.restored += controller.on_window_restored

    webview_cache_dir = PathUtil.get_cache_dir() / "webview2"
    webview_cache_dir.mkdir(parents=True, exist_ok=True)
    clear_webview_http_cache(webview_cache_dir)

    try:
        webview.start(
            http_server=True,
            debug=False,
            icon=icon_arg,
            private_mode=False,
            storage_path=str(webview_cache_dir),
            server=no_cache_server,
        )
        prog.finish("桌面控制台已关闭")
        return 0
    finally:
        controller.shutdown()
