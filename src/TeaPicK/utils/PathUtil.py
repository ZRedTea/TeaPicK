import sys
from pathlib import Path


class PathUtil:
    """统一管理开发与打包环境下的运行时目录路径。"""

    @staticmethod
    def get_app_dir() -> Path:
        if getattr(sys, "frozen", False):
            return Path(sys.executable).resolve().parent
        return Path(__file__).resolve().parents[1]

    @classmethod
    def get_config_dir(cls) -> Path:
        path = cls.get_app_dir() / "config"
        path.mkdir(parents=True, exist_ok=True)
        return path

    @classmethod
    def get_logs_dir(cls) -> Path:
        path = cls.get_app_dir() / "logs"
        path.mkdir(parents=True, exist_ok=True)
        return path

    @classmethod
    def get_cache_dir(cls) -> Path:
        path = cls.get_app_dir() / "cache"
        path.mkdir(parents=True, exist_ok=True)
        return path

    @classmethod
    def get_profiles_dir(cls) -> Path:
        path = cls.get_app_dir() / "browser-profiles"
        path.mkdir(parents=True, exist_ok=True)
        return path

    @classmethod
    def get_course_data_cache_path(cls) -> Path:
        return cls.get_cache_dir() / "course_data.action"

    @classmethod
    def get_web_dir(cls) -> Path:
        if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
            bundled = Path(sys._MEIPASS) / "web"
            if bundled.exists():
                return bundled
        return cls.get_app_dir() / "web"
