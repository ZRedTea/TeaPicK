import threading
from typing import Callable


class MessageManager:
    """线程安全的轻量发布/订阅事件总线，用于向前端实时推送日志与状态事件。"""

    _lock = threading.Lock()
    _listeners: list[Callable[[dict], None]] = []

    @classmethod
    def subscribe(cls, callback: Callable[[dict], None]) -> None:
        if not callable(callback):
            raise TypeError("callback 必须是可调用对象")
        with cls._lock:
            if callback not in cls._listeners:
                cls._listeners.append(callback)

    @classmethod
    def unsubscribe(cls, callback: Callable[[dict], None]) -> None:
        with cls._lock:
            if callback in cls._listeners:
                cls._listeners.remove(callback)

    @classmethod
    def clear(cls) -> None:
        with cls._lock:
            cls._listeners.clear()

    @classmethod
    def publish(cls, event: dict) -> None:
        with cls._lock:
            listeners = list(cls._listeners)
        for listener in listeners:
            try:
                listener(event)
            except Exception:
                # 单个订阅者异常不应影响其他监听器或业务主流程
                continue
