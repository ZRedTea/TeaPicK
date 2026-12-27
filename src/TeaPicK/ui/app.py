from __future__ import annotations

import ctypes
import sys

from TeaPicK import __codename__, __version__
from TeaPicK.managers.LogManager import LogManager
from TeaPicK.ui.bridge import BridgeApi, TeaPicKController
from TeaPicK.ui.webview_bootstrap import ensure_webview2_runtime
from TeaPicK.utils.PathUtil import PathUtil


def run_gui() -> int:
    """启动 TeaPicK PyWebView 桌面控制台。返回 2 表示缺少 WebView2 运行时。"""
    logger = LogManager("桌面启动")

    if not ensure_webview2_runtime(interactive=True):
        logger.warn("未检测到可用的 WebView2 Runtime，已放弃启动图形界面")
        return 2

    web_dir = PathUtil.get_web_dir()
    index_path = web_dir / "index.html"
    if not index_path.is_file():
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

    import webview

    controller = TeaPicKController(subscribe_logs=True)
    api = BridgeApi(controller)
    window = webview.create_window(
        title=f"TeaPicK {__version__} ({__codename__})",
        url=str(index_path),
        js_api=api,
        width=1180,
        height=760,
        min_size=(960, 640),
        background_color="#eef6fc",
    )
    controller.attach_window(window)

    def _on_closing():
        controller.shutdown()

    window.events.closing += _on_closing
    logger.info(f"正在启动 TeaPicK {__version__} ({__codename__}) 图形界面")
    try:
        webview.start(http_server=True, debug=False, icon=icon_arg)
        return 0
    finally:
        controller.shutdown()
