import configparser
import json
import os
import re
import tempfile
import tomllib
from io import StringIO
from pathlib import Path

from TeaPicK.models.CourseModel import CourseModel
from TeaPicK.utils.PathUtil import PathUtil


class ConfigUtil:
    """
    [工具类]
    读取与保存配置文件的工具类（支持 config.toml + courses.txt，并兼容旧版 INI/JSON 迁移）
    """

    CONFIG_FILENAME = "config.toml"
    COURSES_FILENAME = "courses.txt"
    LEGACY_WEBSITE_CONFIG = "websiteConfig.ini"
    LEGACY_LOG_CONFIG = "LogConfig.ini"
    LEGACY_COURSE_LIST = "courseList.json"

    DEFAULT_WEBSITE_CONFIG = {
        "loginurl": "https://jwxt.sias.edu.cn/eams/loginExt.action",
        "coursedataurl": "https://jwxt.sias.edu.cn/eams/stdElectCourse!data.action",
        "courseselecturl": "https://jwxt.sias.edu.cn/eams/stdElectCourse!batchOperator.action",
        "profile": "",
    }
    DEFAULT_LOG_CONFIG = {
        "logname": "DebugLog",
        "maxbytesmb": 10,
        "backupcount": 5,
        "retentiondays": 14,
    }
    DEFAULT_UI_CONFIG = {
        "last_seen_version": "",
    }

    @staticmethod
    def _get_config_dir():
        """获取配置文件目录，支持打包环境"""
        return str(PathUtil.get_config_dir())

    @staticmethod
    def _atomic_write_text(path: Path, content: str) -> None:
        """使用临时文件 + os.replace 原子写入文本，避免配置写入中途损坏。"""
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", dir=str(path.parent))
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as tmp_file:
                tmp_file.write(content)
            os.replace(tmp_name, path)
        except Exception:
            if os.path.exists(tmp_name):
                os.remove(tmp_name)
            raise

    @staticmethod
    def _get_config_path(filePath: str):
        """获取配置文件的完整路径"""
        config_dir = ConfigUtil._get_config_dir()
        return os.path.join(config_dir, filePath)

    @staticmethod
    def _normalize_website_dict(raw: dict) -> dict:
        key_map = {
            "loginurl": "loginurl",
            "login_url": "loginurl",
            "coursedataurl": "coursedataurl",
            "course_data_url": "coursedataurl",
            "courseselecturl": "courseselecturl",
            "course_select_url": "courseselecturl",
            "profile": "profile",
        }
        normalized = {}
        for key, value in raw.items():
            lower_key = str(key).lower()
            target_key = key_map.get(lower_key, lower_key)
            normalized[target_key] = "" if value is None else str(value).strip()
        return normalized

    @staticmethod
    def _normalize_log_dict(raw: dict) -> dict:
        key_map = {
            "name": "logname",
            "log_name": "logname",
            "logname": "logname",
            "max_bytes_mb": "maxbytesmb",
            "maxbytesmb": "maxbytesmb",
            "backup_count": "backupcount",
            "backupcount": "backupcount",
            "retention_days": "retentiondays",
            "retentiondays": "retentiondays",
        }
        normalized = {}
        for key, value in raw.items():
            lower_key = str(key).lower()
            target_key = key_map.get(lower_key, lower_key)
            if target_key == "logname":
                normalized[target_key] = "" if value is None else str(value).strip()
            else:
                normalized[target_key] = value
        return normalized

    @classmethod
    def _to_int_or_default(cls, value, default: int, minimum: int = 0) -> int:
        if value is None or str(value).strip() == "":
            return default
        try:
            parsed = int(str(value).strip())
            return parsed if parsed >= minimum else default
        except (TypeError, ValueError):
            return default

    @staticmethod
    def _normalize_ui_dict(raw: dict) -> dict:
        key_map = {
            "last_seen_version": "last_seen_version",
            "lastseenversion": "last_seen_version",
        }
        normalized = {}
        for key, value in raw.items():
            lower_key = str(key).lower()
            target_key = key_map.get(lower_key, lower_key)
            normalized[target_key] = "" if value is None else str(value).strip()
        return normalized

    @classmethod
    def _serialize_app_config(cls, website: dict, log: dict, ui: dict | None = None) -> str:
        w = {**cls.DEFAULT_WEBSITE_CONFIG, **cls._normalize_website_dict(website)}
        l = {**cls.DEFAULT_LOG_CONFIG, **cls._normalize_log_dict(log)}
        u = {**cls.DEFAULT_UI_CONFIG, **cls._normalize_ui_dict(ui or {})}
        log_name = l.get("logname") or cls.DEFAULT_LOG_CONFIG["logname"]
        max_bytes_mb = cls._to_int_or_default(l.get("maxbytesmb"), cls.DEFAULT_LOG_CONFIG["maxbytesmb"], minimum=1)
        backup_count = cls._to_int_or_default(l.get("backupcount"), cls.DEFAULT_LOG_CONFIG["backupcount"], minimum=1)
        retention_days = cls._to_int_or_default(
            l.get("retentiondays"), cls.DEFAULT_LOG_CONFIG["retentiondays"], minimum=0
        )
        last_seen = str(u.get("last_seen_version") or "").strip()

        lines = [
            "# TeaPicK 主配置文件（TOML 格式，# 开头为注释）",
            "",
            "[website]",
            f"login_url = {json.dumps(str(w['loginurl']), ensure_ascii=False)}",
            f"course_data_url = {json.dumps(str(w['coursedataurl']), ensure_ascii=False)}",
            f"course_select_url = {json.dumps(str(w['courseselecturl']), ensure_ascii=False)}",
            "# 当前选课轮次的 profileId（模拟登录后会自动更新）",
            f"profile = {json.dumps(str(w['profile']), ensure_ascii=False)}",
            "",
            "[log]",
            f"name = {json.dumps(str(log_name), ensure_ascii=False)}",
            f"max_bytes_mb = {max_bytes_mb}",
            f"backup_count = {backup_count}",
            f"retention_days = {retention_days}",
            "",
            "[ui]",
            f"last_seen_version = {json.dumps(last_seen, ensure_ascii=False)}",
            "",
        ]
        return "\n".join(lines)

    @staticmethod
    def _read_ini_section(full_path: str, configType: str, display_name: str) -> dict:
        if not os.path.exists(full_path):
            raise FileNotFoundError(f"配置文件不存在: {full_path}")
        cfg = configparser.ConfigParser()
        cfg.read(full_path, encoding="utf-8")
        if not cfg.has_section(configType):
            raise ValueError(f"配置文件 {display_name} 缺少配置节 [{configType}]")
        return dict(cfg.items(configType))

    @classmethod
    def readConfigFile(cls, filePath: str, configType: str):
        """
        读取配置文件中的指定节并转换为字典（兼容 .toml 与 .ini）。
        当读取默认 config.toml 且文件尚未生成时，平滑回退读取旧版 INI。
        """
        full_path = cls._get_config_path(filePath)

        if filePath.lower().endswith(".ini"):
            return cls._read_ini_section(full_path, configType, filePath)

        if not os.path.exists(full_path):
            if filePath == cls.CONFIG_FILENAME:
                if configType == "website":
                    legacy_path = cls._get_config_path(cls.LEGACY_WEBSITE_CONFIG)
                    if os.path.exists(legacy_path):
                        raw = cls._read_ini_section(legacy_path, "website", cls.LEGACY_WEBSITE_CONFIG)
                        return cls._normalize_website_dict(raw)
                elif configType in ("log", "log-config"):
                    legacy_path = cls._get_config_path(cls.LEGACY_LOG_CONFIG)
                    if os.path.exists(legacy_path):
                        raw = cls._read_ini_section(legacy_path, "log-config", cls.LEGACY_LOG_CONFIG)
                        return cls._normalize_log_dict(raw)
            raise FileNotFoundError(f"配置文件不存在: {full_path}")

        with open(full_path, "rb") as f:
            data = tomllib.loads(f.read().decode("utf-8"))

        section_key = "log" if configType == "log-config" else configType
        section = data.get(section_key)
        if not isinstance(section, dict):
            raise ValueError(f"配置文件 {filePath} 缺少配置节 [{section_key}]")

        if section_key == "website":
            return cls._normalize_website_dict(section)
        if section_key == "log":
            return cls._normalize_log_dict(section)
        return dict(section)

    @classmethod
    def get_website_config(cls, filePath: str | None = None, require_profile: bool = True) -> dict:
        """读取并校验站点配置，确保必填字段存在且非空。"""
        target = filePath or cls.CONFIG_FILENAME
        cfg = cls.readConfigFile(target, "website")
        required_keys = ["loginurl", "coursedataurl", "courseselecturl"]
        if require_profile:
            required_keys.append("profile")

        missing_or_empty = []
        for key in required_keys:
            val = cfg.get(key)
            if val is None or str(val).strip() == "":
                missing_or_empty.append(key)

        if missing_or_empty:
            joined = ", ".join(missing_or_empty)
            raise ValueError(f"配置文件 {target} 的 [website] 缺少或未填写必填字段: {joined}")
        return cfg

    @classmethod
    def get_log_config(cls, filePath: str | None = None) -> dict:
        """读取日志配置节 [log]。"""
        return cls.readConfigFile(filePath or cls.CONFIG_FILENAME, "log")

    @staticmethod
    def readListConfigFile(filePath: str, configType: str):
        """
        读取配置文件中的列表内容并转换为列表
        """
        configDict = ConfigUtil.readConfigFile(filePath, configType)
        return [str(item).strip() for item in configDict.values()]

    @staticmethod
    def _looks_like_course_no(token: str) -> bool:
        """判断文本片段是否符合课程编号特征（ASCII 编号且至少含一位数字）。"""
        if not token:
            return False
        if not re.fullmatch(r"[A-Za-z0-9._-]+", token):
            return False
        return any(ch.isdigit() for ch in token)

    @classmethod
    def parse_courses_text(cls, text: str) -> list[CourseModel]:
        """
        解析纯文本课程清单（一行一门课）。
        支持：
        - 空行与 `#` / `;` / `//` 开头注释行、以及空白后的行内 `#` 注释
        - 空格 / Tab / 英文或中文逗号 / 竖线分隔
        - 仅课号、课号+课名、课名+课号（自动识别交换）
        - 可选 `group=组ID` / `groupId=组ID` / `group_id:组ID` 或 3+ 列末尾纯数字组 ID
        - 按 courseNo 自动去重（保留首条）
        """
        courses: list[CourseModel] = []
        seen: set[str] = set()

        for raw_line in (text or "").splitlines():
            line = raw_line.strip()
            if not line or line.startswith(("#", ";", "//")):
                continue
            line = re.sub(r"\s+#.*$", "", line).strip()
            if not line:
                continue

            has_delimiter = any(sep in line for sep in ("\t", ",", "，", "|"))
            if has_delimiter:
                tokens = [part.strip() for part in re.split(r"[,\uFF0C|\t]+", line) if part.strip()]
            else:
                tokens = line.split()

            if not tokens:
                continue

            group_id = None
            remaining: list[str] = []
            for tok in tokens:
                match = re.fullmatch(r"(?:group|groupid|group_id)\s*[:=]\s*(\S+)", tok, flags=re.IGNORECASE)
                if match:
                    group_id = match.group(1).strip()
                else:
                    remaining.append(tok)

            if has_delimiter and len(remaining) >= 3 and group_id is None and remaining[-1].isdigit():
                group_id = remaining.pop()

            if not remaining:
                continue

            if len(remaining) == 1:
                course_no = remaining[0]
                course_name = remaining[0]
            elif not cls._looks_like_course_no(remaining[0]) and cls._looks_like_course_no(remaining[-1]):
                course_no = remaining[-1]
                course_name = " ".join(remaining[:-1]).strip() or course_no
            else:
                course_no = remaining[0]
                course_name = " ".join(remaining[1:]).strip() or course_no

            if course_no in seen:
                continue
            seen.add(course_no)
            courses.append(CourseModel(course_name, course_no, groupId=group_id))

        return courses

    @classmethod
    def load_courses(cls, filePath: str | None = None) -> list[CourseModel]:
        """读取课程列表（默认 courses.txt，兼容显式 .json 与旧版 courseList.json 自动回退）。"""
        if filePath is not None and filePath.lower().endswith(".json"):
            return cls.readJsonCourseConfigFile(filePath)

        target_name = filePath or cls.COURSES_FILENAME
        full_path = cls._get_config_path(target_name)
        if os.path.exists(full_path):
            content = Path(full_path).read_text(encoding="utf-8")
            return cls.parse_courses_text(content)

        if filePath is None:
            legacy_path = cls._get_config_path(cls.LEGACY_COURSE_LIST)
            if os.path.exists(legacy_path):
                return cls.readJsonCourseConfigFile(cls.LEGACY_COURSE_LIST)

        raise FileNotFoundError(f"课程配置文件不存在: {full_path}")

    @staticmethod
    def readJsonCourseConfigFile(filePath: str):
        full_path = ConfigUtil._get_config_path(filePath)
        if not os.path.exists(full_path):
            raise FileNotFoundError(f"课程配置文件不存在: {full_path}")
        with open(full_path, "r", encoding="utf-8") as f:
            data = json.load(f)

        if not isinstance(data, dict) or "course" not in data or not isinstance(data["course"], dict):
            raise ValueError(f"课程配置文件 {filePath} 格式错误：缺少有效的 'course' 对象")

        courses = data["course"]
        courseList = []

        for course_key, course in courses.items():
            if not isinstance(course, dict):
                raise ValueError(f"课程配置项 {course_key} 格式错误：应为对象")
            course_name = str(course.get("courseName", "")).strip()
            course_no = str(course.get("courseNo", "")).strip()
            if not course_no:
                raise ValueError(f"课程配置项 {course_key} 缺少有效的 courseNo")
            raw_group_id = course.get("groupId")
            group_id = str(raw_group_id).strip() if raw_group_id not in (None, "") else None
            temp = CourseModel(course_name or course_no, course_no, groupId=group_id)
            courseList.append(temp)

        return courseList

    @classmethod
    def _load_existing_sections_for_toml(cls) -> tuple[dict, dict]:
        website = dict(cls.DEFAULT_WEBSITE_CONFIG)
        log = dict(cls.DEFAULT_LOG_CONFIG)

        toml_path = Path(cls._get_config_path(cls.CONFIG_FILENAME))
        if toml_path.exists():
            try:
                data = tomllib.loads(toml_path.read_text(encoding="utf-8"))
                if isinstance(data.get("website"), dict):
                    website.update(cls._normalize_website_dict(data["website"]))
                if isinstance(data.get("log"), dict):
                    log.update(cls._normalize_log_dict(data["log"]))
                return website, log
            except Exception:
                pass

        legacy_web = cls._get_config_path(cls.LEGACY_WEBSITE_CONFIG)
        if os.path.exists(legacy_web):
            try:
                website.update(
                    cls._normalize_website_dict(
                        cls._read_ini_section(legacy_web, "website", cls.LEGACY_WEBSITE_CONFIG)
                    )
                )
            except Exception:
                pass

        legacy_log = cls._get_config_path(cls.LEGACY_LOG_CONFIG)
        if os.path.exists(legacy_log):
            try:
                log.update(
                    cls._normalize_log_dict(
                        cls._read_ini_section(legacy_log, "log-config", cls.LEGACY_LOG_CONFIG)
                    )
                )
            except Exception:
                pass

        return website, log

    @classmethod
    def _load_existing_ui_for_toml(cls) -> dict:
        ui = dict(cls.DEFAULT_UI_CONFIG)
        toml_path = Path(cls._get_config_path(cls.CONFIG_FILENAME))
        if toml_path.exists():
            try:
                data = tomllib.loads(toml_path.read_text(encoding="utf-8"))
                if isinstance(data.get("ui"), dict):
                    ui.update(cls._normalize_ui_dict(data["ui"]))
            except Exception:
                pass
        return ui

    @classmethod
    def get_ui_config(cls, filePath: str | None = None) -> dict:
        """读取 [ui] 界面状态配置节；文件或配置节不存在时返回默认值。"""
        target_name = filePath or cls.CONFIG_FILENAME
        full_path = cls._get_config_path(target_name)
        ui = dict(cls.DEFAULT_UI_CONFIG)
        if not os.path.exists(full_path):
            return ui
        try:
            with open(full_path, "rb") as f:
                data = tomllib.loads(f.read().decode("utf-8"))
            if isinstance(data.get("ui"), dict):
                ui.update(cls._normalize_ui_dict(data["ui"]))
        except Exception:
            pass
        return ui

    @classmethod
    def save_ui_config(cls, updates: dict, filePath: str | None = None) -> dict:
        """更新 [ui] 界面状态配置节并保留现有 [website] 与 [log]。"""
        target_name = filePath or cls.CONFIG_FILENAME
        target = Path(cls._get_config_path(target_name))
        website, log = cls._load_existing_sections_for_toml()
        ui = cls._load_existing_ui_for_toml()
        ui.update(cls._normalize_ui_dict(updates))
        cls._atomic_write_text(target, cls._serialize_app_config(website, log, ui))
        return dict(ui)

    @classmethod
    def save_website_config(cls, updates: dict, filePath: str | None = None) -> dict:
        """保存或更新站点配置（默认写入 config.toml 并保留 [log]，亦兼容显式 .ini 路径）。"""
        target_name = filePath or cls.CONFIG_FILENAME
        target = Path(cls._get_config_path(target_name))

        if target_name.lower().endswith(".ini"):
            cfg = configparser.ConfigParser()
            cfg.optionxform = str
            if target.exists():
                cfg.read(target, encoding="utf-8")
            if not cfg.has_section("website"):
                cfg.add_section("website")

            existing_lower = {k.lower(): k for k in cfg.options("website")}
            canonical_names = {
                "loginurl": "loginURL",
                "coursedataurl": "courseDataURL",
                "courseselecturl": "courseSelectURL",
                "profile": "profile",
            }
            for key, value in updates.items():
                lower_key = key.lower()
                actual_key = existing_lower.get(lower_key, canonical_names.get(lower_key, key))
                cfg.set("website", actual_key, str(value).strip())
                existing_lower[lower_key] = actual_key

            buf = StringIO()
            cfg.write(buf)
            cls._atomic_write_text(target, buf.getvalue())
            return cls._normalize_website_dict(dict(cfg.items("website")))

        website, log = cls._load_existing_sections_for_toml()
        ui = cls._load_existing_ui_for_toml()
        website.update(cls._normalize_website_dict(updates))
        cls._atomic_write_text(target, cls._serialize_app_config(website, log, ui))
        return cls._normalize_website_dict(website)

    @classmethod
    def update_profile_id(cls, profile_id: str, filePath: str | None = None) -> str:
        """校验并更新 profileId。"""
        cleaned = str(profile_id).strip()
        if not cleaned:
            raise ValueError("profile_id 不能为空")
        cls.save_website_config({"profile": cleaned}, filePath=filePath)
        return cleaned

    @classmethod
    def save_course_list(cls, courses: list, filePath: str | None = None) -> list:
        """保存课程列表（默认写入 courses.txt，兼容显式 .json 路径），按 courseNo 去重。"""
        target_name = filePath or cls.COURSES_FILENAME
        target = Path(cls._get_config_path(target_name))
        seen = set()
        saved_items = []

        for item in courses:
            if isinstance(item, CourseModel):
                name = item.getCourseName()
                course_no = item.getCourseNo()
                group_id = item.getGroupId()
            elif isinstance(item, dict):
                name = item.get("courseName", "")
                course_no = item.get("courseNo", "")
                group_id = item.get("groupId")
            else:
                raise TypeError(f"不支持的课程项类型: {type(item).__name__}")

            course_no = str(course_no).strip()
            name = str(name).strip() or course_no
            if not course_no:
                raise ValueError("课程项缺少有效的 courseNo")
            if course_no in seen:
                continue
            seen.add(course_no)

            entry = {"courseName": name, "courseNo": course_no}
            if group_id not in (None, ""):
                entry["groupId"] = str(group_id).strip()
            saved_items.append(entry)

        if target_name.lower().endswith(".json"):
            payload = {"course": {f"course{idx}": entry for idx, entry in enumerate(saved_items, start=1)}}
            cls._atomic_write_text(target, json.dumps(payload, ensure_ascii=False, indent=4) + "\n")
            return saved_items

        lines = [
            "# TeaPicK 选课清单（一行一门课，支持空格/Tab/逗号分隔，# 开头为注释）",
            "# 格式：课号 [课程名] [group=组ID]",
        ]
        for entry in saved_items:
            course_no = entry["courseNo"]
            name = entry["courseName"]
            line = course_no if name == course_no else f"{course_no} {name}"
            if entry.get("groupId"):
                line += f" group={entry['groupId']}"
            lines.append(line)

        cls._atomic_write_text(target, "\n".join(lines) + "\n")
        return saved_items

    @classmethod
    def migrate_legacy_configs(cls) -> list[str]:
        """将旧版 websiteConfig.ini / LogConfig.ini / courseList.json 平滑迁移为 config.toml / courses.txt（保留原文件备份）。"""
        migrated: list[str] = []
        toml_path = Path(cls._get_config_path(cls.CONFIG_FILENAME))
        legacy_web = Path(cls._get_config_path(cls.LEGACY_WEBSITE_CONFIG))
        legacy_log = Path(cls._get_config_path(cls.LEGACY_LOG_CONFIG))

        if not toml_path.exists() and (legacy_web.exists() or legacy_log.exists()):
            website, log = cls._load_existing_sections_for_toml()
            ui = cls._load_existing_ui_for_toml()
            cls._atomic_write_text(toml_path, cls._serialize_app_config(website, log, ui))
            migrated.append(cls.CONFIG_FILENAME)
            print(f"已从旧版 INI 配置平滑迁移生成: {cls.CONFIG_FILENAME}")

        courses_path = Path(cls._get_config_path(cls.COURSES_FILENAME))
        legacy_courses = Path(cls._get_config_path(cls.LEGACY_COURSE_LIST))
        if not courses_path.exists() and legacy_courses.exists():
            try:
                loaded = cls.readJsonCourseConfigFile(cls.LEGACY_COURSE_LIST)
                cls.save_course_list(loaded, filePath=cls.COURSES_FILENAME)
                migrated.append(cls.COURSES_FILENAME)
                print(f"已从旧版 {cls.LEGACY_COURSE_LIST} 平滑迁移生成: {cls.COURSES_FILENAME}")
            except Exception as error:
                print(f"迁移旧版 {cls.LEGACY_COURSE_LIST} 失败: {error}")

        return migrated

    @classmethod
    def check_and_create_default_configs(cls):
        """先尝试平滑迁移旧版配置，再补齐缺失的默认 config.toml 与 courses.txt。"""
        cls.migrate_legacy_configs()

        toml_path = Path(cls._get_config_path(cls.CONFIG_FILENAME))
        if not toml_path.exists():
            cls._atomic_write_text(
                toml_path,
                cls._serialize_app_config(cls.DEFAULT_WEBSITE_CONFIG, cls.DEFAULT_LOG_CONFIG),
            )
            print(f"已创建默认配置文件: {cls.CONFIG_FILENAME}")

        courses_path = Path(cls._get_config_path(cls.COURSES_FILENAME))
        if not courses_path.exists():
            default_courses_txt = (
                "# TeaPicK 选课清单（一行一门课，支持空格/Tab/逗号分隔，# 开头为注释）\n"
                "# 格式：课号 [课程名] [group=组ID]\n"
                "# 示例：\n"
                "# 26271.28120030-1.08 信息检索\n"
                "# 25262.28120190-3.09 嵌入式系统与应用 group=7478\n"
            )
            cls._atomic_write_text(courses_path, default_courses_txt)
            print(f"已创建默认配置文件: {cls.COURSES_FILENAME}")
