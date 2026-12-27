import datetime
import logging
import os
import time
from logging.handlers import RotatingFileHandler
from pathlib import Path

import colorlog

from TeaPicK.managers.MessageManager import MessageManager
from TeaPicK.utils.ConfigUtil import ConfigUtil
from TeaPicK.utils.PathUtil import PathUtil

DEFAULT_MAX_BYTES_MB = 10
DEFAULT_BACKUP_COUNT = 5
DEFAULT_RETENTION_DAYS = 14

CRITI = 50
ERROR = 40
WARN  = 35
COMPE = 30
INFO  = 20
DEBUG = 10

logging.addLevelName(CRITI, "CRITI")
logging.addLevelName(ERROR, "ERROR")
logging.addLevelName(WARN, "WARN")
logging.addLevelName(COMPE, "COMPE")
logging.addLevelName(INFO, "INFO")
logging.addLevelName(DEBUG, "DEBUG")

class MyLogger(logging.Logger):
    """
    自定义日志记录器
    """

    def __init__(self, name, level=logging.NOTSET):
        super().__init__(name, level)

    def criti(self, msg, *args, stacklevel=1, **kwargs):
        if self.isEnabledFor(CRITI):
            self._log(CRITI, msg, args, stacklevel=stacklevel + 1, **kwargs)

    def error(self, msg, *args, stacklevel=1, **kwargs):
        if self.isEnabledFor(ERROR):
            self._log(ERROR, msg, args, stacklevel=stacklevel + 1, **kwargs)

    def warn(self, msg, *args, stacklevel=1, **kwargs):
        if self.isEnabledFor(WARN):
            self._log(WARN, msg, args, stacklevel=stacklevel + 1, **kwargs)

    def compe(self, msg, *args, stacklevel=1, **kwargs):
        if self.isEnabledFor(COMPE):
            self._log(COMPE, msg, args, stacklevel=stacklevel + 1, **kwargs)

    def info(self, msg, *args, stacklevel=1, **kwargs):
        if self.isEnabledFor(INFO):
            self._log(INFO, msg, args, stacklevel=stacklevel + 1, **kwargs)

    def debug(self, msg, *args, stacklevel=1, **kwargs):
        if self.isEnabledFor(DEBUG):
            self._log(DEBUG, msg, args, stacklevel=stacklevel + 1, **kwargs)

class TruncateColoredFormatter(colorlog.ColoredFormatter):
    def __init__(self, fmt=None, datefmt=None, style='%', log_colors=None,
                 secondary_log_colors=None, max_filename_length=12, keep_start=3, keep_end=3):
        super().__init__(fmt, datefmt, style, log_colors, secondary_log_colors)
        self.max_filename_length = max_filename_length
        self.keep_start = keep_start
        self.keep_end = keep_end

    def format(self, record):
        # 处理文件名截断
        if hasattr(record, 'filename') and record.filename:
            filename = record.filename

            if len(filename) > self.max_filename_length:
                name, ext = os.path.splitext(filename)
                available_length = self.max_filename_length - len(ext) - 4  # 4是".."的长度

                if len(name) > (self.keep_start + self.keep_end):
                    truncated_name = name[:self.keep_start] + '..' + name[-self.keep_end:]
                else:
                    truncated_name = name[:self.max_filename_length - len(ext)]

                record.filename = truncated_name + ext

        return super().format(record)

logging.setLoggerClass(MyLogger)

class BusLogHandler(logging.Handler):
    """将结构化日志事件发布到 MessageManager，供前端实时订阅。"""

    def emit(self, record):
        try:
            event = {
                "timestamp": datetime.datetime.fromtimestamp(record.created).strftime("%Y-%m-%d %H:%M:%S"),
                "logger": record.name,
                "level": record.levelname,
                "message": record.getMessage(),
                "filename": record.filename,
            }
            MessageManager.publish(event)
        except Exception:
            self.handleError(record)


def _load_log_settings() -> tuple[str, int, int, int]:
    """从 config.toml [log] 读取日志前缀与轮转/清理策略，缺省或非法值回退至安全默认值。"""
    cfg = ConfigUtil.readConfigFile(ConfigUtil.CONFIG_FILENAME, "log")
    log_name = str(cfg.get("logname") or cfg.get("name") or "DebugLog").strip() or "DebugLog"

    def _parse_int(keys: tuple[str, ...], default: int, minimum: int = 0) -> int:
        raw = None
        for key in keys:
            if key in cfg and cfg.get(key) is not None:
                raw = cfg.get(key)
                break
        if raw is None or str(raw).strip() == "":
            return default
        try:
            value = int(str(raw).strip())
            return value if value >= minimum else default
        except ValueError:
            return default

    max_bytes_mb = _parse_int(("maxbytesmb", "max_bytes_mb"), DEFAULT_MAX_BYTES_MB, minimum=1)
    backup_count = _parse_int(("backupcount", "backup_count"), DEFAULT_BACKUP_COUNT, minimum=1)
    retention_days = _parse_int(("retentiondays", "retention_days"), DEFAULT_RETENTION_DAYS, minimum=0)
    return log_name, max_bytes_mb * 1024 * 1024, backup_count, retention_days


def cleanup_old_logs(logs_dir: Path, log_prefix: str, retention_days: int) -> int:
    """清理超过 retention_days 天的历史日志文件，返回删除数量。"""
    if retention_days <= 0 or not logs_dir.is_dir():
        return 0
    cutoff = time.time() - (retention_days * 86400)
    removed = 0
    for entry in logs_dir.glob(f"{log_prefix} *.log*"):
        if not entry.is_file():
            continue
        try:
            if entry.stat().st_mtime < cutoff:
                entry.unlink()
                removed += 1
        except OSError:
            continue
    return removed


def getLogger(name, level=DEBUG, log_format=None):
    """
    获取自定义日志记录器

    Args:
        name: 日志记录器名称
        level: 日志级别，默认DEBUG
        log_format: 日志格式

    Returns:
        MyLogger : 我去
    """
    if log_format is None:
        log_format = logging.Formatter("%(asctime)s - %(name)s - %(levelname)s - %(message)s")

    logger = logging.getLogger(name)
    logger.setLevel(level)
    logger.propagate = False

    if not logger.handlers:
        normal_handler = logging.StreamHandler()
        normal_formatter = TruncateColoredFormatter(
            fmt='[%(asctime)s] %(name)-6s > %(log_color)s%(levelname)-5s%(reset)s | %(message)s',
            datefmt='%Y-%m-%d %H:%M:%S',
            log_colors={
                'DEBUG': 'cyan',
                'INFO': 'white',
                'COMPE': 'green',
                'WARN': 'yellow',
                'WARNING': 'yellow',
                'ERROR': 'red',
                'CRITI': 'bold_red',
                'CRITICAL': 'bold_red',
            }
        )
        normal_handler.setFormatter(normal_formatter)
        normal_handler.setLevel(INFO)

        log_name, max_bytes, backup_count, retention_days = _load_log_settings()
        logs_dir = PathUtil.get_logs_dir()
        cleanup_old_logs(logs_dir, log_name, retention_days)
        log_path = logs_dir / f"{log_name} {datetime.datetime.now().strftime('%Y-%m-%d')}.log"
        debug_handler = RotatingFileHandler(
            str(log_path),
            mode='a',
            maxBytes=max_bytes,
            backupCount=backup_count,
            encoding='utf-8',
        )
        debug_formatter = TruncateColoredFormatter(
            fmt='[%(asctime)s] <%(filename)-12s>/%(name)-6s > %(levelname)-5s | %(message)s'
        )
        debug_handler.setFormatter(debug_formatter)
        debug_handler.setLevel(DEBUG)

        bus_handler = BusLogHandler()
        bus_handler.setLevel(INFO)

        logger.addHandler(normal_handler)
        logger.addHandler(debug_handler)
        logger.addHandler(bus_handler)

    return logger

class LogManager():
    def __init__(self, name : str):
        self.logger = getLogger(name)

    @staticmethod
    def add_listener(callback):
        MessageManager.subscribe(callback)

    @staticmethod
    def remove_listener(callback):
        MessageManager.unsubscribe(callback)

    def criti(self, msg, stacklevel=1):
        self.logger.criti(msg, stacklevel=stacklevel + 1)
    def error(self, msg, stacklevel=1):
        self.logger.error(msg, stacklevel=stacklevel + 1)
    def warn(self, msg, stacklevel=1):
        self.logger.warn(msg, stacklevel=stacklevel + 1)
    def compe(self, msg, stacklevel=1):
        self.logger.compe(msg, stacklevel=stacklevel + 1)
    def info(self, msg, stacklevel=1):
        self.logger.info(msg, stacklevel=stacklevel + 1)
    def debug(self, msg, stacklevel=1):
        self.logger.debug(msg, stacklevel=stacklevel + 1)
