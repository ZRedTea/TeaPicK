import time

from requests import Session

from src.TeaPicK.managers.LogManager import LogManager
from src.TeaPicK.utils.ConfigUtil import ConfigUtil
from src.TeaPicK.utils.CourseIdUtil import CourseIdUtil


class CourseModule:
    """
    [模块类]
    获取课程列表的模块类
    """
    def __init__(self, session: Session):
        self.logger = LogManager("课程模块")
        self.session = session

    def getCourseList(self, progress_callback=None):
        """
        获取course列表
        :return: course_list
        """
        start = time.monotonic()
        courseList = ConfigUtil.readJsonCourseConfigFile("courseList.json")
        self.logger.debug(f"从 courseList.json 读取到 {len(courseList)} 门课程")

        if progress_callback is not None:
            progress_callback("正在下载课程数据…")
        course_data = CourseIdUtil.getCourseJson(self.session)
        if progress_callback is not None:
            progress_callback("课程数据下载完成，正在匹配课程序号…")

        matched = 0
        unmatched = 0
        for course in courseList:
            id = CourseIdUtil.getCourseId(self.session, course, course_data=course_data)
            course.setCourseId(id)
            if id is not None:
                matched += 1
                if not course.getGroupId():
                    groups = CourseIdUtil.find_course_groups(course_data, course.getCourseNo())
                    if groups:
                        options = ", ".join(
                            f"groupId={g.get('id')}(indexNo={g.get('indexNo')})"
                            for g in groups
                        )
                        self.logger.warn(
                            f"课程 {course} 包含多个课程组，可在 courseList.json 中指定 groupId: {options}"
                        )
            else:
                unmatched += 1
            if progress_callback is not None:
                progress_callback(f"已匹配：{course.getCourseName()}")
            self.logger.info(f"已获取: {course.getCourseName()}({course.getCourseNo()}) : {course.getCourseId()}")

        elapsed_ms = int((time.monotonic() - start) * 1000)
        self.logger.debug(f"课程匹配汇总: 总数={len(courseList)}, 成功={matched}, 未匹配={unmatched}, 耗时={elapsed_ms}ms")
        return courseList
