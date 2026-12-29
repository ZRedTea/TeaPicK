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


class WindowFrameController:
    """管理无边框桌面窗口的 Win32/DWM 圆角、边框色、拖拽、8 向缩放与任务栏安全最大化。"""

    def __init__(self, min_width: int = 960, min_height: int = 640, on_state_change=None):
        self._min_width = int(min_width)
        self._min_height = int(min_height)
        self._on_state_change = on_state_change
        self._window = None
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

    def _emit_state(self, maximized: bool) -> None:
        if self._on_state_change is None:
            return
        try:
            self._on_state_change({"maximized": bool(maximized)})
        except Exception:
            pass

    def _get_hwnd(self) -> int | None:
        if sys.platform != "win32":
            return None
        with self._lock:
            window = self._window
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
            return value if value > 0 else None
        except Exception:
            return None

    def _get_dpi_scale(self, hwnd: int) -> float:
        try:
            dpi = ctypes.windll.user32.GetDpiForWindow(wintypes.HWND(hwnd))
            return dpi / 96.0 if dpi else 1.0
        except Exception:
            return 1.0

    def _get_window_rect(self, hwnd: int) -> tuple[int, int, int, int] | None:
        rect = _RECT()
        try:
            if ctypes.windll.user32.GetWindowRect(wintypes.HWND(hwnd), ctypes.byref(rect)):
                return (int(rect.left), int(rect.top), int(rect.right), int(rect.bottom))
        except Exception:
            pass
        return None

    def _get_work_area(self, hwnd: int) -> tuple[int, int, int, int] | None:
        try:
            hmon = ctypes.windll.user32.MonitorFromWindow(wintypes.HWND(hwnd), MONITOR_DEFAULTTONEAREST)
            if not hmon:
                return None
            info = _MONITORINFO()
            info.cbSize = ctypes.sizeof(_MONITORINFO)
            if ctypes.windll.user32.GetMonitorInfoW(hmon, ctypes.byref(info)):
                work = info.rcWork
                return (int(work.left), int(work.top), int(work.right - work.left), int(work.bottom - work.top))
        except Exception:
            pass
        return None

    def _set_dwm_attr(self, hwnd: int, attr: int, value: int) -> None:
        try:
            c_val = ctypes.c_int(value)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(
                wintypes.HWND(hwnd),
                wintypes.DWORD(attr),
                ctypes.byref(c_val),
                wintypes.DWORD(ctypes.sizeof(c_val)),
            )
        except Exception:
            pass

    def _set_window_pos(self, hwnd: int, x: int, y: int, w: int, h: int, flags: int) -> None:
        try:
            ctypes.windll.user32.SetWindowPos(
                wintypes.HWND(hwnd),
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
        hwnd = self._get_hwnd()
        if hwnd is not None:
            try:
                user32 = ctypes.windll.user32
                style = user32.GetWindowLongW(wintypes.HWND(hwnd), GWL_STYLE)
                desired = style | WS_MINIMIZEBOX | WS_SYSMENU
                if desired != style:
                    user32.SetWindowLongW(wintypes.HWND(hwnd), GWL_STYLE, desired)
                    self._set_window_pos(
                        hwnd, 0, 0, 0, 0,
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
        hwnd = self._get_hwnd()
        if hwnd is not None:
            try:
                ctypes.windll.user32.ShowWindow(wintypes.HWND(hwnd), SW_MINIMIZE)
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
        hwnd = self._get_hwnd()
        if hwnd is None:
            return {"ok": True}
        with self._lock:
            if self._interaction_active:
                return {"ok": True}
            self._interaction_active = True

        def _drag_loop():
            user32 = ctypes.windll.user32
            try:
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

                while user32.GetAsyncKeyState(VK_LBUTTON) & 0x8000:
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
        hwnd = self._get_hwnd()
        if hwnd is None:
            return {"ok": True}
        with self._lock:
            if self._maximized or self._interaction_active:
                return {"ok": True}
            self._interaction_active = True

        def _resize_loop():
            user32 = ctypes.windll.user32
            try:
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

                while user32.GetAsyncKeyState(VK_LBUTTON) & 0x8000:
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
