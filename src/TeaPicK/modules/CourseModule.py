from requests import Session

from src.TeaPicK.utils.ConfigUtil import ConfigUtil
from src.TeaPicK.utils.CourseIdUtil import CourseIdUtil

from src.TeaPicK.managers.LogManager import LogManager

class CourseModule:
    """
    [模块类]
    获取课程列表的模块类
    """
    def __init__(self, session : Session):
        self.logger = LogManager("课程模块")
        self.session = session


    def getCourseList(self, progress_callback=None):
        """
        获取course列表
        :return: course_list
        """

        courseList = ConfigUtil.readJsonCourseConfigFile("courseList.json")

        if progress_callback is not None:
            progress_callback("正在下载课程数据…")
        CourseIdUtil.getCourseJson(self.session)
        if progress_callback is not None:
            progress_callback("课程数据下载完成，正在匹配课程序号…")

        for course in courseList:
            id = CourseIdUtil.getCourseId(self.session, course)
            course.setCourseId(id)
            if progress_callback is not None:
                progress_callback(f"已匹配：{course.getCourseName()}")
            self.logger.info(f"已获取: {course.getCourseName()}({course.getCourseNo()}) : {course.getCourseId()}")

        return courseList
