from __future__ import annotations

import sys
import threading
import time


class StartupProgress:
    """零依赖终端启动进度条，自动兼容 TTY 单行动态刷新与非 TTY 普通文本输出。"""

    BAR_WIDTH = 20
    SPINNER_FRAMES = ("⠋", "⠙", "⠹", "⠸", "⠼", "⠴", "⠦", "⠧", "⠇", "⠏")

    def __init__(self, stream=None, enabled: bool = True, tick_interval: float = 0.2):
        self._stream = stream if stream is not None else sys.stdout
        self._enabled = bool(enabled)
        self._tick_interval = max(0.05, float(tick_interval))
        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._ticker: threading.Thread | None = None
        self._start = time.perf_counter()
        self._finished = False
        self._percent = 0
        self._message = ""
        self._frame_idx = 0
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

    def _render_tty_locked(self) -> None:
        bar = self._render_bar(self._percent)
        spinner = self.SPINNER_FRAMES[self._frame_idx % len(self.SPINNER_FRAMES)]
        elapsed = self._elapsed()
        self._write_line(
            f"\r\x1b[36mTeaPicK\x1b[0m [{bar}] {self._percent:3d}% | {spinner} {self._message} ({elapsed:.1f}s)\x1b[K",
            False,
        )

    def _ensure_ticker_locked(self) -> None:
        if not self._enabled or not self._is_tty or self._ticker is not None:
            return

        def _tick():
            while not self._stop_event.wait(self._tick_interval):
                with self._lock:
                    if self._finished:
                        return
                    self._frame_idx += 1
                    self._render_tty_locked()

        self._ticker = threading.Thread(target=_tick, daemon=True, name="TeaPicK-Progress")
        self._ticker.start()

    def update(self, percent: int, message: str) -> None:
        pct = max(0, min(100, int(percent)))
        with self._lock:
            if self._finished:
                return
            self._percent = pct
            self._message = message
            if self._is_tty:
                self._render_tty_locked()
                self._ensure_ticker_locked()
            else:
                elapsed = self._elapsed()
                self._write_line(f"[TeaPicK {pct:3d}%] {message} ({elapsed:.1f}s)", True)

    def finish(self, message: str = "桌面控制台已就绪") -> None:
        elapsed = self._elapsed()
        with self._lock:
            if self._finished:
                return
            self._finished = True
            self._stop_event.set()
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
            self._stop_event.set()
            if self._is_tty:
                self._write_line(f"\r\x1b[31mTeaPicK\x1b[0m [ERR] {message} ({elapsed:.1f}s)\x1b[K", True)
            else:
                self._write_line(f"[TeaPicK ERR] {message} ({elapsed:.1f}s)", True)
