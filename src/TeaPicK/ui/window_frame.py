from __future__ import annotations

import ctypes
import sys
import threading
import time
from ctypes import wintypes

GWL_STYLE = -16
WS_MINIMIZEBOX = 0x00020000
WS_SYSMENU = 0x00080000

DWMWA_USE_IMMERSIVE_DARK_MODE = 20
DWMWA_WINDOW_CORNER_PREFERENCE = 33
DWMWA_BORDER_COLOR = 34
DWMWCP_DONOTROUND = 1
DWMWCP_ROUND = 2

VK_LBUTTON = 0x01
VK_RBUTTON = 0x02
SM_SWAPBUTTON = 23
SW_MINIMIZE = 6
SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_NOZORDER = 0x0004
SWP_NOACTIVATE = 0x0010
SWP_FRAMECHANGED = 0x0020

MONITOR_DEFAULTTONEAREST = 2
VALID_RESIZE_EDGES = frozenset({"n", "s", "e", "w", "ne", "nw", "se", "sw"})

# BGR COLORREF (0x00BBGGRR)
BORDER_COLOR_LIGHT = 0x00F7E0BA  # #bae0f7
BORDER_COLOR_DARK = 0x006D4625   # #25466d

_WIN32_APIS = None


class _POINT(ctypes.Structure):
    _fields_ = [("x", wintypes.LONG), ("y", wintypes.LONG)]


class _RECT(ctypes.Structure):
    _fields_ = [
        ("left", wintypes.LONG),
        ("top", wintypes.LONG),
        ("right", wintypes.LONG),
        ("bottom", wintypes.LONG),
    ]


class _MONITORINFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("rcMonitor", _RECT),
        ("rcWork", _RECT),
        ("dwFlags", wintypes.DWORD),
    ]


def _get_win32_apis():
    """懒加载并绑定 64 位安全的 Win32 user32 / dwmapi 函数签名。"""
    global _WIN32_APIS
    if sys.platform != "win32":
        return None
    if _WIN32_APIS is not None:
        return _WIN32_APIS

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    user32.IsWindow.argtypes = [wintypes.HWND]
    user32.IsWindow.restype = wintypes.BOOL
    user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
    user32.GetWindowLongW.restype = ctypes.c_long
    user32.SetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_long]
    user32.SetWindowLongW.restype = ctypes.c_long
    user32.SetWindowPos.argtypes = [
        wintypes.HWND,
        wintypes.HWND,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        wintypes.UINT,
    ]
    user32.SetWindowPos.restype = wintypes.BOOL
    user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(_RECT)]
    user32.GetWindowRect.restype = wintypes.BOOL
    user32.GetCursorPos.argtypes = [ctypes.POINTER(_POINT)]
    user32.GetCursorPos.restype = wintypes.BOOL
    user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
    user32.GetAsyncKeyState.restype = ctypes.c_short
    user32.GetSystemMetrics.argtypes = [ctypes.c_int]
    user32.GetSystemMetrics.restype = ctypes.c_int
    user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
    user32.ShowWindow.restype = wintypes.BOOL
    user32.MonitorFromWindow.argtypes = [wintypes.HWND, wintypes.DWORD]
    user32.MonitorFromWindow.restype = wintypes.HMONITOR
    user32.GetMonitorInfoW.argtypes = [wintypes.HMONITOR, ctypes.POINTER(_MONITORINFO)]
    user32.GetMonitorInfoW.restype = wintypes.BOOL
    if hasattr(user32, "GetDpiForWindow"):
        user32.GetDpiForWindow.argtypes = [wintypes.HWND]
        user32.GetDpiForWindow.restype = wintypes.UINT

    dwmapi = ctypes.WinDLL("dwmapi", use_last_error=True)
    dwmapi.DwmSetWindowAttribute.argtypes = [
        wintypes.HWND,
        wintypes.DWORD,
        ctypes.c_void_p,
        wintypes.DWORD,
    ]
    dwmapi.DwmSetWindowAttribute.restype = ctypes.c_long

    _WIN32_APIS = (user32, dwmapi)
    return _WIN32_APIS


def _primary_mouse_vk(user32) -> int:
    try:
        return VK_RBUTTON if user32.GetSystemMetrics(SM_SWAPBUTTON) else VK_LBUTTON
    except Exception:
        return VK_LBUTTON


class WindowFrameController:
    """管理无边框桌面窗口的 Win32/DWM 圆角、边框色、拖拽、8 向缩放与任务栏安全最大化。"""

    def __init__(self, min_width: int = 960, min_height: int = 640, on_state_change=None):
        self._min_width = int(min_width)
        self._min_height = int(min_height)
        self._on_state_change = on_state_change
        self._window = None
        self._hwnd: int | None = None
        self._lock = threading.Lock()
        self._maximized = False
        self._normal_rect: tuple[int, int, int, int] | None = None
        self._interaction_active = False
        self._theme = "light"

    @property
    def is_maximized(self) -> bool:
        with self._lock:
            return self._maximized

    def attach(self, window) -> None:
        with self._lock:
            self._window = window
            self._hwnd = None

    def _emit_state(self, maximized: bool) -> None:
        if self._on_state_change is None:
            return
        try:
            self._on_state_change({"maximized": bool(maximized)})
        except Exception:
            pass

    def _get_hwnd(self) -> int | None:
        apis = _get_win32_apis()
        if apis is None:
            return None
        user32, _ = apis
        with self._lock:
            cached = self._hwnd
            window = self._window
        if cached is not None:
            try:
                if user32.IsWindow(cached):
                    return cached
            except Exception:
                pass
        if window is None:
            return None
        try:
            native = getattr(window, "native", None)
            if native is None:
                return None
            handle = getattr(native, "Handle", None)
            if handle is None:
                return None
            if hasattr(handle, "ToInt64"):
                value = int(handle.ToInt64())
            elif hasattr(handle, "ToInt32"):
                value = int(handle.ToInt32())
            else:
                value = int(handle)
            if value <= 0:
                return None
            if user32.IsWindow(value):
                with self._lock:
                    self._hwnd = value
                return value
            return None
        except Exception:
            return None

    def _get_dpi_scale(self, hwnd: int) -> float:
        apis = _get_win32_apis()
        if apis is None:
            return 1.0
        user32, _ = apis
        try:
            if hasattr(user32, "GetDpiForWindow"):
                dpi = user32.GetDpiForWindow(hwnd)
                return dpi / 96.0 if dpi else 1.0
        except Exception:
            pass
        return 1.0

    def _get_window_rect(self, hwnd: int) -> tuple[int, int, int, int] | None:
        apis = _get_win32_apis()
        if apis is None:
            return None
        user32, _ = apis
        rect = _RECT()
        try:
            if user32.GetWindowRect(hwnd, ctypes.byref(rect)):
                return (int(rect.left), int(rect.top), int(rect.right), int(rect.bottom))
        except Exception:
            pass
        return None

    def _get_work_area(self, hwnd: int) -> tuple[int, int, int, int] | None:
        apis = _get_win32_apis()
        if apis is None:
            return None
        user32, _ = apis
        try:
            hmon = user32.MonitorFromWindow(hwnd, MONITOR_DEFAULTTONEAREST)
            if not hmon:
                return None
            info = _MONITORINFO()
            info.cbSize = ctypes.sizeof(_MONITORINFO)
            if user32.GetMonitorInfoW(hmon, ctypes.byref(info)):
                work = info.rcWork
                return (int(work.left), int(work.top), int(work.right - work.left), int(work.bottom - work.top))
        except Exception:
            pass
        return None

    def _set_dwm_attr(self, hwnd: int, attr: int, value: int) -> None:
        apis = _get_win32_apis()
        if apis is None:
            return
        _, dwmapi = apis
        try:
            c_val = ctypes.c_int(value)
            dwmapi.DwmSetWindowAttribute(
                hwnd,
                wintypes.DWORD(attr),
                ctypes.byref(c_val),
                wintypes.DWORD(ctypes.sizeof(c_val)),
            )
        except Exception:
            pass

    def _set_window_pos(self, hwnd: int, x: int, y: int, w: int, h: int, flags: int) -> None:
        apis = _get_win32_apis()
        if apis is None:
            return
        user32, _ = apis
        try:
            user32.SetWindowPos(
                hwnd,
                None,
                int(x),
                int(y),
                int(w),
                int(h),
                int(flags),
            )
        except Exception:
            pass

    def configure_native_frame(self, theme: str = "light") -> None:
        apis = _get_win32_apis()
        hwnd = self._get_hwnd()
        if apis is not None and hwnd is not None:
            user32, _ = apis
            try:
                style = user32.GetWindowLongW(hwnd, GWL_STYLE)
                desired = style | WS_MINIMIZEBOX | WS_SYSMENU
                if desired != style:
                    user32.SetWindowLongW(hwnd, GWL_STYLE, desired)
                    self._set_window_pos(
                        hwnd,
                        0,
                        0,
                        0,
                        0,
                        SWP_NOMOVE | SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE | SWP_FRAMECHANGED,
                    )
            except Exception:
                pass
            self._set_dwm_attr(hwnd, DWMWA_WINDOW_CORNER_PREFERENCE, DWMWCP_ROUND)
        self.apply_theme(theme)

    def apply_theme(self, theme: str) -> dict:
        normalized = "dark" if str(theme).lower() == "dark" else "light"
        with self._lock:
            self._theme = normalized
        hwnd = self._get_hwnd()
        if hwnd is not None:
            if normalized == "dark":
                self._set_dwm_attr(hwnd, DWMWA_USE_IMMERSIVE_DARK_MODE, 1)
                self._set_dwm_attr(hwnd, DWMWA_BORDER_COLOR, BORDER_COLOR_DARK)
            else:
                self._set_dwm_attr(hwnd, DWMWA_USE_IMMERSIVE_DARK_MODE, 0)
                self._set_dwm_attr(hwnd, DWMWA_BORDER_COLOR, BORDER_COLOR_LIGHT)
        return {"ok": True, "theme": normalized}

    def minimize(self) -> dict:
        with self._lock:
            window = self._window
        if window is not None and hasattr(window, "minimize"):
            try:
                window.minimize()
                return {"ok": True}
            except Exception:
                pass
        apis = _get_win32_apis()
        hwnd = self._get_hwnd()
        if apis is not None and hwnd is not None:
            user32, _ = apis
            try:
                user32.ShowWindow(hwnd, SW_MINIMIZE)
            except Exception:
                pass
        return {"ok": True}

    def toggle_maximize(self) -> dict:
        hwnd = self._get_hwnd()
        if hwnd is not None:
            with self._lock:
                currently_max = self._maximized
            if not currently_max:
                rect = self._get_window_rect(hwnd)
                work = self._get_work_area(hwnd)
                if work is not None:
                    wx, wy, ww, wh = work
                    with self._lock:
                        if rect is not None:
                            self._normal_rect = rect
                        self._maximized = True
                    self._set_dwm_attr(hwnd, DWMWA_WINDOW_CORNER_PREFERENCE, DWMWCP_DONOTROUND)
                    self._set_window_pos(hwnd, wx, wy, ww, wh, SWP_NOZORDER | SWP_NOACTIVATE)
                    self._emit_state(True)
                    return {"ok": True, "maximized": True}
            else:
                with self._lock:
                    normal = self._normal_rect
                    self._maximized = False
                self._set_dwm_attr(hwnd, DWMWA_WINDOW_CORNER_PREFERENCE, DWMWCP_ROUND)
                if normal is not None:
                    l, t, r, b = normal
                    self._set_window_pos(hwnd, l, t, max(100, r - l), max(100, b - t), SWP_NOZORDER | SWP_NOACTIVATE)
                else:
                    scale = self._get_dpi_scale(hwnd)
                    work = self._get_work_area(hwnd)
                    nw = int(1180 * scale)
                    nh = int(760 * scale)
                    if work is not None:
                        wx, wy, ww, wh = work
                        nx = wx + max(0, (ww - nw) // 2)
                        ny = wy + max(0, (wh - nh) // 2)
                    else:
                        nx, ny = 80, 60
                    self._set_window_pos(hwnd, nx, ny, nw, nh, SWP_NOZORDER | SWP_NOACTIVATE)
                self._emit_state(False)
                return {"ok": True, "maximized": False}

        with self._lock:
            window = self._window
            next_state = not self._maximized
            self._maximized = next_state
        if window is not None:
            try:
                if next_state and hasattr(window, "maximize"):
                    window.maximize()
                elif not next_state and hasattr(window, "restore"):
                    window.restore()
            except Exception:
                pass
        self._emit_state(next_state)
        return {"ok": True, "maximized": next_state}

    def close(self) -> dict:
        with self._lock:
            window = self._window
        if window is not None and hasattr(window, "destroy"):
            try:
                window.destroy()
            except Exception:
                pass
        return {"ok": True}

    def start_drag(self) -> dict:
        apis = _get_win32_apis()
        hwnd = self._get_hwnd()
        if apis is None or hwnd is None:
            return {"ok": True}
        user32, _ = apis
        with self._lock:
            if self._interaction_active:
                return {"ok": True}
            self._interaction_active = True

        def _drag_loop():
            try:
                primary_vk = _primary_mouse_vk(user32)
                start_pt = _POINT()
                if not user32.GetCursorPos(ctypes.byref(start_pt)):
                    return
                rect = self._get_window_rect(hwnd)
                if rect is None:
                    return
                sx, sy = int(start_pt.x), int(start_pt.y)
                wx, wy, wr, wb = rect
                ww = max(1, wr - wx)
                moved = False
                last_x, last_y = wx, wy

                while user32.GetAsyncKeyState(primary_vk) & 0x8000:
                    pt = _POINT()
                    if not user32.GetCursorPos(ctypes.byref(pt)):
                        break
                    cx, cy = int(pt.x), int(pt.y)
                    if not moved:
                        if abs(cx - sx) + abs(cy - sy) < 4:
                            time.sleep(0.008)
                            continue
                        moved = True
                        with self._lock:
                            was_max = self._maximized
                            normal = self._normal_rect
                        if was_max:
                            scale = self._get_dpi_scale(hwnd)
                            if normal is not None:
                                nw = max(int(self._min_width * scale), normal[2] - normal[0])
                                nh = max(int(self._min_height * scale), normal[3] - normal[1])
                            else:
                                nw = int(1180 * scale)
                                nh = int(760 * scale)
                            ratio = max(0.0, min(1.0, (sx - wx) / float(ww)))
                            work = self._get_work_area(hwnd)
                            work_top = work[1] if work is not None else 0
                            wx = cx - int(nw * ratio)
                            wy = max(work_top, cy - (sy - wy))
                            sx, sy = cx, cy
                            last_x, last_y = wx, wy
                            with self._lock:
                                self._maximized = False
                            self._set_dwm_attr(hwnd, DWMWA_WINDOW_CORNER_PREFERENCE, DWMWCP_ROUND)
                            self._set_window_pos(hwnd, wx, wy, nw, nh, SWP_NOZORDER | SWP_NOACTIVATE)
                            self._emit_state(False)
                            time.sleep(0.008)
                            continue

                    nx = wx + (cx - sx)
                    ny = wy + (cy - sy)
                    if nx != last_x or ny != last_y:
                        self._set_window_pos(hwnd, nx, ny, 0, 0, SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE)
                        last_x, last_y = nx, ny
                    time.sleep(0.008)
            finally:
                with self._lock:
                    self._interaction_active = False

        threading.Thread(target=_drag_loop, daemon=True, name="TeaPicK-WindowDrag").start()
        return {"ok": True}

    def start_resize(self, edge: str) -> dict:
        target_edge = str(edge or "").strip().lower()
        if target_edge not in VALID_RESIZE_EDGES:
            return {"ok": False, "error": f"无效的缩放方向: {edge}"}
        apis = _get_win32_apis()
        hwnd = self._get_hwnd()
        if apis is None or hwnd is None:
            return {"ok": True}
        user32, _ = apis
        with self._lock:
            if self._maximized or self._interaction_active:
                return {"ok": True}
            self._interaction_active = True

        def _resize_loop():
            try:
                primary_vk = _primary_mouse_vk(user32)
                start_pt = _POINT()
                if not user32.GetCursorPos(ctypes.byref(start_pt)):
                    return
                rect = self._get_window_rect(hwnd)
                if rect is None:
                    return
                sx, sy = int(start_pt.x), int(start_pt.y)
                orig_l, orig_t, orig_r, orig_b = rect
                scale = self._get_dpi_scale(hwnd)
                min_w = max(200, int(self._min_width * scale))
                min_h = max(160, int(self._min_height * scale))
                last_rect = rect

                while user32.GetAsyncKeyState(primary_vk) & 0x8000:
                    pt = _POINT()
                    if not user32.GetCursorPos(ctypes.byref(pt)):
                        break
                    dx = int(pt.x) - sx
                    dy = int(pt.y) - sy
                    nl, nt, nr, nb = orig_l, orig_t, orig_r, orig_b

                    if "w" in target_edge:
                        nl = min(orig_r - min_w, orig_l + dx)
                    if "e" in target_edge:
                        nr = max(orig_l + min_w, orig_r + dx)
                    if "n" in target_edge:
                        nt = min(orig_b - min_h, orig_t + dy)
                    if "s" in target_edge:
                        nb = max(orig_t + min_h, orig_b + dy)

                    new_rect = (nl, nt, nr, nb)
                    if new_rect != last_rect:
                        self._set_window_pos(
                            hwnd, nl, nt, nr - nl, nb - nt, SWP_NOZORDER | SWP_NOACTIVATE
                        )
                        last_rect = new_rect
                    time.sleep(0.008)
            finally:
                with self._lock:
                    self._interaction_active = False

        threading.Thread(target=_resize_loop, daemon=True, name="TeaPicK-WindowResize").start()
        return {"ok": True}
