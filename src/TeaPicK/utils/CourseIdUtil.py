import os
import re
import time

from requests import Session

from src.TeaPicK.managers.LogManager import LogManager
from src.TeaPicK.models.CourseModel import CourseModel
from src.TeaPicK.utils.ConfigUtil import ConfigUtil
from src.TeaPicK.utils.PathUtil import PathUtil

REQUEST_TIMEOUT_SECONDS = (5, 15)


class CourseIdUtil:

    @staticmethod
    def _get_logger():
        return LogManager("课程解析")

    # AI太好用了你们知道吗 正则表达式太好用了你们知道吗
    @staticmethod
    def find_id_by_no(data_string, target_no):
        """
        从类似JSON的字符串中根据no字段查找对应的id值

        Args:
            data_string: 包含多个对象的字符串
            target_no: 要查找的no值，如 '25262.02120004-1.05'

        Returns:
            str: 找到的id值，如果没找到返回None
        """
        logger = CourseIdUtil._get_logger()
        start = time.monotonic()

        # 方法1：使用正则表达式直接匹配
        # 匹配模式：id:数字,no:'目标编号'
        pattern = r"id:(\d+),no:'" + re.escape(target_no) + r"'"
        match = re.search(pattern, data_string)

        if match:
            elapsed_ms = int((time.monotonic() - start) * 1000)
            logger.debug(f"精确正则命中课号 {target_no} -> id={match.group(1)} (耗时 {elapsed_ms}ms)")
            return match.group(1)

        # 方法2：如果方法1没找到，尝试更灵活的匹配
        # 匹配模式：id:数字,no:'任意字符'，然后检查no是否匹配目标
        pattern2 = r"id:(\d+),no:'([^']+)'"
        matches = re.findall(pattern2, data_string)

        for id_val, no_val in matches:
            if no_val == target_no:
                elapsed_ms = int((time.monotonic() - start) * 1000)
                logger.debug(
                    f"兜底遍历命中课号 {target_no} -> id={id_val} "
                    f"(扫描 {len(matches)} 条, 耗时 {elapsed_ms}ms)"
                )
                return id_val

        elapsed_ms = int((time.monotonic() - start) * 1000)
        logger.debug(f"未匹配到课号 {target_no} (共扫描 {len(matches)} 条, 耗时 {elapsed_ms}ms)")
        return None

    @staticmethod
    def getCourseJson(session: Session):
        logger = CourseIdUtil._get_logger()
        website_cfg = ConfigUtil.get_website_config("websiteConfig.ini", require_profile=True)
        url = website_cfg["coursedataurl"]
        profileId = website_cfg["profile"]

        params = {
            "profileId": profileId,
        }
        start = time.monotonic()
        logger.debug(f"准备请求课程数据: url={url}, params={params}, Referer={session.headers.get('Referer')}")
        response = session.get(url, params=params, timeout=REQUEST_TIMEOUT_SECONDS)
        elapsed_ms = int((time.monotonic() - start) * 1000)
        logger.debug(
            f"课程数据响应: status={getattr(response, 'status_code', None)}, "
            f"final_url={getattr(response, 'url', '')}, length={len(response.text)}, 耗时={elapsed_ms}ms"
        )
        if "loginForm" in response.text or "账号密码登录" in response.text:
            logger.error("课程数据请求被重定向到登录页，请重新完成模拟登录")
            raise RuntimeError("课程数据请求被重定向到登录页，请重新完成模拟登录")
        response.raise_for_status()
        cache_path = PathUtil.get_course_data_cache_path()
        cache_path.write_text(response.text, encoding="utf-8")
        logger.debug(f"已写入课程数据缓存文件: {cache_path}")
        return response.text

    @staticmethod
    def getCourseIdFromData(course_data: str, course: CourseModel):
        logger = CourseIdUtil._get_logger()
        courseNo = course.getCourseNo()
        logger.debug(f"开始解析课程 {course}，文本长度={len(course_data)}")
        id = CourseIdUtil.find_id_by_no(course_data, courseNo)
        if id is None:
            logger.warn(f"未在课程数据中找到课号 {courseNo} ({course.getCourseName()})")
        return id

    @staticmethod
    def getCourseId(session: Session, course: CourseModel, course_data: str | None = None, cache_path=None):
        if course_data is not None:
            return CourseIdUtil.getCourseIdFromData(course_data, course)

        logger = CourseIdUtil._get_logger()
        target_path = cache_path or PathUtil.get_course_data_cache_path()
        if not os.path.exists(target_path):
            logger.error(f"未找到课程数据缓存文件 {target_path}")
            raise FileNotFoundError(f"未找到课程数据缓存文件: {target_path}")

        with open(target_path, "r", encoding="utf-8") as f:
            courseData = f.read()

        return CourseIdUtil.getCourseIdFromData(courseData, course)


















    # @staticmethod
    # def parse_javascript_json(response_text):
    #     """
    #     从JavaScript变量声明中提取JSON数据
    #     """
    #     try:
    #         # 使用正则表达式提取JSON数组部分
    #         # 匹配 var lessonJSONs = [{...}]; 模式
    #         pattern = r'var lessonJSONs\s*=\s*(\[.*?\]);'
    #         match = re.search(pattern, response_text, re.DOTALL)
    #
    #         if match:
    #             json_str = match.group(1)
    #             # 解析JSON
    #             data = json.loads(json_str)
    #             return data
    #         else:
    #             print("未找到 lessonJSONs 变量定义")
    #             return None
