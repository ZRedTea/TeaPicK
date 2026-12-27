import ctypes
import os
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path

WEBVIEW2_GUID = "{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"
WEBVIEW2_BOOTSTRAPPER_URL = "https://go.microsoft.com/fwlink/p/?LinkId=2124703"

_MB_OK = 0x00000000
_MB_YESNO = 0x00000004
_MB_ICONINFORMATION = 0x00000040
_MB_ICONQUESTION = 0x00000020
_MB_ICONWARNING = 0x00000030
_IDYES = 6


def _get_registry_candidates() -> list[tuple[int, str]]:
    import winreg

    return [
        (winreg.HKEY_LOCAL_MACHINE, rf"SOFTWARE\Microsoft\EdgeUpdate\Clients\{WEBVIEW2_GUID}"),
        (winreg.HKEY_LOCAL_MACHINE, rf"SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients\{WEBVIEW2_GUID}"),
        (winreg.HKEY_CURRENT_USER, rf"Software\Microsoft\EdgeUpdate\Clients\{WEBVIEW2_GUID}"),
    ]


def detect_webview2_version() -> str | None:
    """检查 Windows 注册表中是否已安装 Evergreen WebView2 Runtime。"""
    if sys.platform != "win32":
        return None
    import winreg

    for hive, subkey in _get_registry_candidates():
        try:
            with winreg.OpenKey(hive, subkey) as key:
                value, _ = winreg.QueryValueEx(key, "pv")
                version = str(value).strip()
                if version and version != "0.0.0.0":
                    return version
        except OSError:
            continue
    return None


def get_webview2_status() -> dict:
    """返回当前平台的 WebView2 运行时状态字典。"""
    if sys.platform != "win32":
        return {
            "available": True,
            "version": None,
            "platform": sys.platform,
        }
    version = detect_webview2_version()
    return {
        "available": version is not None,
        "version": version,
        "platform": sys.platform,
    }


def _message_box(text: str, title: str, flags: int) -> int:
    return ctypes.windll.user32.MessageBoxW(None, text, title, flags)


def _download_and_install_bootstrapper() -> tuple[bool, str]:
    tmp_path = None
    try:
        fd, tmp_name = tempfile.mkstemp(prefix="TeaPicK-WebView2-", suffix=".exe")
        os.close(fd)
        tmp_path = Path(tmp_name)
        urllib.request.urlretrieve(WEBVIEW2_BOOTSTRAPPER_URL, str(tmp_path))
        proc = subprocess.run([str(tmp_path)], check=False)
        if proc.returncode != 0:
            return False, f"安装程序返回异常退出码：{proc.returncode}"
        return True, ""
    except Exception as error:
        return False, str(error)
    finally:
        if tmp_path is not None:
            try:
                tmp_path.unlink(missing_ok=True)
            except OSError:
                pass


def ensure_webview2_runtime(interactive: bool = True) -> bool:
    """确保 Windows 上已安装 WebView2 Runtime；缺失时可弹窗引导下载官方安装包。"""
    if sys.platform != "win32":
        return True
    if detect_webview2_version() is not None:
        return True
    if not interactive:
        return False

    choice = _message_box(
        "检测到当前系统未安装 Microsoft Edge WebView2 Runtime，无法启动 TeaPicK 图形界面。\n\n"
        "是否立即下载并安装微软官方 WebView2 组件？（约 1.7 MB）\n"
        "选择「否」将自动切换回命令行模式。",
        "TeaPicK - 缺少 WebView2 组件",
        _MB_YESNO | _MB_ICONQUESTION,
    )
    if choice != _IDYES:
        return False

    ok, err = _download_and_install_bootstrapper()
    if not ok:
        _message_box(
            f"下载或安装 WebView2 Runtime 失败：\n{err}\n\n"
            "请检查网络连接后重试，或使用 `uv run teapick --cli` 启动命令行模式。",
            "TeaPicK - WebView2 安装失败",
            _MB_OK | _MB_ICONWARNING,
        )
        return False

    if detect_webview2_version() is not None:
        _message_box(
            "Microsoft Edge WebView2 Runtime 安装成功，即将启动 TeaPicK。",
            "TeaPicK - 安装完成",
            _MB_OK | _MB_ICONINFORMATION,
        )
        return True

    _message_box(
        "安装程序已结束，但仍未检测到 WebView2 Runtime。\n"
        "请稍后重新启动 TeaPicK，或使用 `uv run teapick --cli` 启动命令行模式。",
        "TeaPicK - 未检测到组件",
        _MB_OK | _MB_ICONWARNING,
    )
    return False
