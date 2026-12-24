from src.TeaPicK.models.CourseModel import CourseModel
from src.TeaPicK.utils.ConfigUtil import ConfigUtil

from src.TeaPicK.managers.LogManager import LogManager

from requests import Session
import time
import threading
from bs4 import BeautifulSoup

REQUEST_TIMEOUT_SECONDS = 15

class SelectModule:
    def __init__(self, session: Session, courseList: list, interval=1, stop_event=None, status_callback=None):
        self.logger = LogManager("抢课模块")
        self.logger.info("正在初始化...")
        self.session = session
        self.courseList = courseList
        self.url = ConfigUtil.readConfigFile("websiteConfig.ini", "website")["courseselecturl"]
        self.profile = ConfigUtil.readConfigFile("websiteConfig.ini", "website")["profile"]

        self.logger.debug("获取到的抢课api链接为" + self.url)
        self.session.headers["Referer"] = "https://jwxt.sias.edu.cn/eams/stdElectCourse!defaultPage.action?electionProfile.id="+self.profile
        self.interval = interval
        self.timelock = threading.Lock()
        self.lasttime = time.time()
        self.stop_event = stop_event or threading.Event()
        self.status_callback = status_callback

        self.logger.debug("session信息如下:\n" + str(self.session.headers) + "\n" + str(self.session.cookies))

        self.logger.info("初始化完成")

    def _update_course_status(self, course, status):
        if self.status_callback is not None:
            self.status_callback(course, status)


    def isSuccess(self, response):
        soup = BeautifulSoup(response.text, "html.parser")
        result_div = soup.find('div',
                               style=lambda s: s and 'width:85%' in s and 'text-align:left' in s and 'margin:auto' in s)

        if not result_div:
            self.logger.warn("未找到对应消息!")
            self.logger.warn(response.text)
            return 404

        result_text = result_div.get_text(strip=True)

        if "成功" in result_text:
            self.logger.compe(f"抢课成功!")
            return 200
        else:
            if "已经选过" in result_text:
                self.logger.info(f"已经选过!")
                return 201
            self.logger.info(f"抢课失败!原因:{result_text}")
            return 400

    def SelectMethod(self, course : CourseModel, retry_count = 1):
        data = {
            'optype': 'true',
            'operator0': f'{course.getCourseId()}:true:0',
            'lesson0': f'{course.getCourseId()}',
            f'schLessonGroup_{course.getCourseId()}': 'undefined'
        }
        params = {
            'profileId' : self.profile,
        }

        try:
            self._update_course_status(course, "selecting")
            self.logger.info(f"第 {retry_count} 次尝试选课 {course.getCourseName()}")

            with self.timelock:
                elapsed = time.time() - self.lasttime
                if elapsed < self.interval:
                    time.sleep(self.interval - elapsed)
                self.lasttime = time.time()
            response = self.session.post(
                self.url,
                data=data,
                params=params,
                timeout=REQUEST_TIMEOUT_SECONDS,
            )
            # print(response.text)
            result = self.isSuccess(response)
            if result == 400 or result == 404:
                if retry_count < 3:
                    return self.SelectMethod(course, retry_count + 1)
                else:
                    return False
            else:
                return True
        except Exception as e:
            if retry_count < 3:
                return self.SelectMethod(course, retry_count + 1)
            else:
                self.logger.criti(f"发生错误{e}")
                return False


    def worker(self):
        while not self.stop_event.is_set() and not len(self.courseList) <= 0:
            course = self.courseList.pop()
            status = self.SelectMethod(course)
            if status:
                self._update_course_status(course, "success")
                self.logger.compe(f"{course} 抢课成功")
            else:
                self._update_course_status(course, "retrying")
                self.logger.info(f"{course} 抢课失败，正在重试")
                if not self.stop_event.is_set():
                    self.courseList.append(course)
                    time.sleep(self.interval)

    def selectStart(self):
        threads = []
        for i in range(min(len(self.courseList), 8)):
            thread = threading.Thread(target=self.worker)
            thread.start()
            threads.append(thread)

        for thread in threads:
            thread.join()
