import configparser
import json
import os
import sys

from src.TeaPicK.models.CourseModel import CourseModel


class ConfigUtil:
    """
    [工具类]
    读取配置文件使用的工具类
    """

    @staticmethod
    def _get_config_dir():
        """获取配置文件目录，支持打包环境"""
        if getattr(sys, 'frozen', False):
            # 打包后的可执行文件
            # 配置文件在可执行文件同级的 config 目录
            base_dir = os.path.dirname(sys.executable)
            config_dir = os.path.join(base_dir, 'config')
        else:
            # 开发环境
            current_dir = os.path.dirname(os.path.abspath(__file__))
            parent_dir = os.path.dirname(current_dir)
            config_dir = os.path.join(parent_dir, 'config')

        # 如果 config 目录不存在，则创建
        if not os.path.exists(config_dir):
            os.makedirs(config_dir)
        return config_dir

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
