from __future__ import annotations

import sys
import threading
import time


class StartupProgress:
    """零依赖终端启动进度条，自动兼容 TTY 单行刷新与非 TTY 普通文本输出。"""

    BAR_WIDTH = 20

    def __init__(self, stream=None, enabled: bool = True):
        self._stream = stream if stream is not None else sys.stdout
        self._enabled = bool(enabled)
        self._lock = threading.Lock()
        self._start = time.perf_counter()
        self._finished = False
        self._is_tty = bool(getattr(self._stream, "isatty", lambda: False)())

    def _elapsed(self) -> float:
        return max(0.0, time.perf_counter() - self._start)

    def _render_bar(self, percent: int) -> str:
        filled = int(round((percent / 100.0) * self.BAR_WIDTH))
        filled = max(0, min(self.BAR_WIDTH, filled))
        return ("█" * filled) + ("░" * (self.BAR_WIDTH - filled))

    def _write_line(self, text: str, newline: bool) -> None:
        if not self._enabled:
            return
        try:
            self._stream.write(text + ("\n" if newline else ""))
            self._stream.flush()
        except Exception:
            pass

    def update(self, percent: int, message: str) -> None:
        pct = max(0, min(100, int(percent)))
        elapsed = self._elapsed()
        with self._lock:
            if self._finished:
                return
            if self._is_tty:
                bar = self._render_bar(pct)
                self._write_line(f"\r\x1b[36mTeaPicK\x1b[0m [{bar}] {pct:3d}% | {message} ({elapsed:.1f}s)\x1b[K", False)
            else:
                self._write_line(f"[TeaPicK {pct:3d}%] {message} ({elapsed:.1f}s)", True)

    def finish(self, message: str = "桌面控制台已就绪") -> None:
        elapsed = self._elapsed()
        with self._lock:
            if self._finished:
                return
            self._finished = True
            if self._is_tty:
                bar = self._render_bar(100)
                self._write_line(f"\r\x1b[32mTeaPicK\x1b[0m [{bar}] 100% | {message} ({elapsed:.1f}s)\x1b[K", True)
            else:
                self._write_line(f"[TeaPicK 100%] {message} ({elapsed:.1f}s)", True)

    def fail(self, message: str) -> None:
        elapsed = self._elapsed()
        with self._lock:
            if self._finished:
                return
            self._finished = True
            if self._is_tty:
                self._write_line(f"\r\x1b[31mTeaPicK\x1b[0m [ERR] {message} ({elapsed:.1f}s)\x1b[K", True)
            else:
                self._write_line(f"[TeaPicK ERR] {message} ({elapsed:.1f}s)", True)
