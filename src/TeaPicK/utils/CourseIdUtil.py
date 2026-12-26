import json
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

    @staticmethod
    def _js_array_to_json(js_text: str) -> str:
        """将 EAMS 返回的 JS 对象数组字面量转换为标准 JSON 字符串（零外部依赖）。"""
        out = []
        i = 0
        n = len(js_text)
        in_string = None  # "'" or '"'
        expect_key = False

        while i < n:
            ch = js_text[i]
            if in_string is not None:
                if ch == "\\":
                    if i + 1 < n:
                        nxt = js_text[i + 1]
                        if in_string == "'" and nxt == "'":
                            out.append("'")
                        elif nxt in ('"', "\\", "/", "b", "f", "n", "r", "t", "u"):
                            out.append("\\" + nxt)
                        else:
                            out.append(nxt)
                        i += 2
                        continue
                    out.append("\\\\")
                    i += 1
                    continue
                if ch == in_string:
                    out.append('"')
                    in_string = None
                    i += 1
                    continue
                if in_string == "'" and ch == '"':
                    out.append('\\"')
                    i += 1
                    continue
                if ch == "\n":
                    out.append("\\n")
                    i += 1
                    continue
                if ch == "\r":
                    out.append("\\r")
                    i += 1
                    continue
                if ch == "\t":
                    out.append("\\t")
                    i += 1
                    continue
                out.append(ch)
                i += 1
                continue

            if ch in ("'", '"'):
                in_string = ch
                out.append('"')
                expect_key = False
                i += 1
                continue

            if ch == "{":
                out.append(ch)
                expect_key = True
                i += 1
                continue

            if ch == ",":
                out.append(ch)
                expect_key = True
                i += 1
                continue

            if ch in ("}", "]"):
                out.append(ch)
                expect_key = False
                i += 1
                continue

            if expect_key and (ch.isalpha() or ch in ("_", "$")):
                start = i
                i += 1
                while i < n and (js_text[i].isalnum() or js_text[i] in ("_", "$")):
                    i += 1
                ident = js_text[start:i]
                j = i
                while j < n and js_text[j].isspace():
                    j += 1
                if j < n and js_text[j] == ":":
                    out.append(f'"{ident}"')
                    expect_key = False
                else:
                    out.append(ident)
                continue

            out.append(ch)
            i += 1

        return "".join(out)

    @classmethod
    def parse_course_pool(cls, data_string: str) -> list[dict]:
        """解析 stdElectCourse!data.action 中的 var lessonJSONs 数组为结构化字典列表。"""
        logger = cls._get_logger()
        start = time.monotonic()
        match = re.search(r"var\s+lessonJSONs\s*=\s*(\[.*\])\s*;", data_string, re.DOTALL)
        if not match:
            logger.warn("未在课程数据中找到 var lessonJSONs 数组定义")
            return []

        raw_array = match.group(1)
        json_text = cls._js_array_to_json(raw_array)
        parsed = json.loads(json_text)
        pool = []
        for item in parsed:
            if not isinstance(item, dict):
                continue
            pool.append(
                {
                    "id": str(item.get("id")) if item.get("id") is not None else None,
                    "no": item.get("no", ""),
                    "name": item.get("name", ""),
                    "code": item.get("code", ""),
                    "credits": item.get("credits"),
                    "teachers": item.get("teachers", ""),
                    "courseTypeName": item.get("courseTypeName", ""),
                    "campusName": item.get("campusName", ""),
                    "examModel": item.get("examModel", ""),
                    "teachClassName": item.get("teachClassName", ""),
                    "arrangeInfo": item.get("arrangeInfo") or [],
                    "schLessonGroups": item.get("schLessonGroups") or [],
                }
            )
        elapsed_ms = int((time.monotonic() - start) * 1000)
        logger.debug(f"课程池结构化解析完成: 共 {len(pool)} 条记录 (耗时 {elapsed_ms}ms)")
        return pool

    @staticmethod
    def search_courses(pool: list[dict], keyword: str) -> list[dict]:
        """按课程名、课号、代码、教师或课程类型忽略大小写检索课程池。"""
        kw = (keyword or "").strip().lower()
        if not kw:
            return list(pool)
        results = []
        for item in pool:
            haystack = " ".join(
                str(item.get(field, ""))
                for field in ("name", "no", "code", "teachers", "courseTypeName")
            ).lower()
            if kw in haystack:
                results.append(item)
        return results

    @classmethod
    def find_course_groups(cls, data_string: str, target_no: str) -> list[dict]:
        """提取指定课号的可选课程组（schLessonGroups）。"""
        if not data_string or not target_no:
            return []
        try:
            pool = cls.parse_course_pool(data_string)
        except Exception as error:
            cls._get_logger().warn(f"解析课程组信息失败 ({target_no}): {error}")
            return []
        for item in pool:
            if item.get("no") == target_no:
                return list(item.get("schLessonGroups") or [])
        return []
