import configparser
import json
import os
import sys
import tempfile
from pathlib import Path

from src.TeaPicK.models.CourseModel import CourseModel
from src.TeaPicK.utils.PathUtil import PathUtil


class ConfigUtil:
    """
    [工具类]
    读取配置文件使用的工具类
    """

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
    def readConfigFile(filePath: str, configType: str):
        """
        读取配置文件中的内容并转换为字典
        :param filePath:
        :param configType:
        :return: configToDict
        """
        full_path = ConfigUtil._get_config_path(filePath)
        if not os.path.exists(full_path):
            raise FileNotFoundError(f"配置文件不存在: {full_path}")
        cfg = configparser.ConfigParser()
        cfg.read(full_path, encoding='utf-8')
        if not cfg.has_section(configType):
            raise ValueError(f"配置文件 {filePath} 缺少配置节 [{configType}]")
        return dict(cfg.items(configType))

    @classmethod
    def get_website_config(cls, filePath: str = "websiteConfig.ini", require_profile: bool = True) -> dict:
        """读取并校验站点配置，确保必填字段存在且非空。"""
        cfg = cls.readConfigFile(filePath, "website")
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
            raise ValueError(f"配置文件 {filePath} 的 [website] 缺少或未填写必填字段: {joined}")
        return cfg

    @staticmethod
    def readListConfigFile(filePath: str, configType: str):
        """
        读取配置文件中的列表内容并转换为列表
        :param filePath:
        :param configType:
        :return: configToList
        """
        configDict = ConfigUtil.readConfigFile(filePath, configType)
        return [item.strip() for item in configDict.values()]

    @staticmethod
    def readJsonCourseConfigFile(filePath: str):
        full_path = ConfigUtil._get_config_path(filePath)
        if not os.path.exists(full_path):
            raise FileNotFoundError(f"课程配置文件不存在: {full_path}")
        with open(full_path, 'r', encoding='utf-8') as f:
            data = json.load(f)

        if not isinstance(data, dict) or "course" not in data or not isinstance(data["course"], dict):
            raise ValueError(f"课程配置文件 {filePath} 格式错误：缺少有效的 'course' 对象")

        courses = data['course']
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
    def save_website_config(cls, updates: dict, filePath: str = "websiteConfig.ini") -> dict:
        """保存或更新 websiteConfig.ini 的 [website] 配置节，保留未修改字段。"""
        target = Path(cls._get_config_path(filePath))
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

        from io import StringIO
        buf = StringIO()
        cfg.write(buf)
        cls._atomic_write_text(target, buf.getvalue())
        return {k.lower(): v for k, v in cfg.items("website")}

    @classmethod
    def update_profile_id(cls, profile_id: str, filePath: str = "websiteConfig.ini") -> str:
        """校验并更新 websiteConfig.ini 中的 profileId。"""
        cleaned = str(profile_id).strip()
        if not cleaned:
            raise ValueError("profile_id 不能为空")
        cls.save_website_config({"profile": cleaned}, filePath=filePath)
        return cleaned

    @classmethod
    def save_course_list(cls, courses: list, filePath: str = "courseList.json") -> list:
        """保存课程列表到 courseList.json，按 courseNo 去重。"""
        target = Path(cls._get_config_path(filePath))
        seen = set()
        payload = {"course": {}}
        saved_items = []
        idx = 1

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
            payload["course"][f"course{idx}"] = entry
            saved_items.append(entry)
            idx += 1

        cls._atomic_write_text(target, json.dumps(payload, ensure_ascii=False, indent=4) + "\n")
        return saved_items

    @staticmethod
    def check_and_create_default_configs():
        """检查并创建默认配置文件"""
        config_dir = ConfigUtil._get_config_dir()

        # 默认配置文件内容
        default_configs = {
            'LogConfig.ini': """[log-config]
LogName = DebugLog
""",
            'sessionConfig.ini': """[index-headers]
Connection = keep-alive
User-Agent = Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/139.0.0.0 Safari/537.36
Referer = https://jwxt.sias.edu.cn/eams/loginExt.action
""",
            'websiteConfig.ini': """[website]
loginURL=https://jwxt.sias.edu.cn/eams/loginExt.action
courseDataURL=https://jwxt.sias.edu.cn/eams/stdElectCourse!data.action
courseSelectURL=https://jwxt.sias.edu.cn/eams/stdElectCourse!batchOperator.action

; 需要改为自己的profileId
profile=
""",
            'courseList.json': """{
    "course": {
        "course1": {
            "courseName": "嵌入式系统与应用",
            "courseNo": "25262.28120190-3.09"
        },
        "course2": {
            "courseName": "你的课程名",
            "courseNo": "课程代码"
        }
    }
}
"""
        }

        # 检查并创建配置文件
        for filename, content in default_configs.items():
            file_path = os.path.join(config_dir, filename)
            if not os.path.exists(file_path):
                with open(file_path, 'w', encoding='utf-8') as f:
                    f.write(content)
                print(f"已创建默认配置文件: {filename}")
