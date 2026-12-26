import inspect
import queue
import threading
import time
from urllib.parse import urljoin

from bs4 import BeautifulSoup
from requests import Session
from requests.adapters import HTTPAdapter
from requests.cookies import RequestsCookieJar

from TeaPicK.managers.LogManager import LogManager
from TeaPicK.models.CourseModel import CourseModel
from TeaPicK.models.SelectionTypes import (
    SelectionStatus,
    SelectOutcome,
    SelectResultCode,
)
from TeaPicK.utils.ConfigUtil import ConfigUtil

REQUEST_TIMEOUT_SECONDS = 15
MAX_RETRY_COUNT = 3

RETRYABLE_KEYWORDS = (
    "人数已满",
    "人数上限",
    "名额已满",
    "已满",
    "繁忙",
    "频繁",
    "请稍后",
    "超时",
)

NON_RETRYABLE_KEYWORDS = (
    "时间冲突",
    "冲突",
    "学分上限",
    "超过学分",
    "学分超出",
    "先修",
    "不满足",
    "限制年级",
    "限制专业",
    "非本专业",
    "性别限制",
    "不可选",
    "公选课门数",
    "不在选课",
)


class SelectModule:
    def __init__(
        self,
        session: Session,
        courseList: list,
        interval=1,
        stop_event=None,
        status_callback=None,
        stop_on_permanent_failure: bool = True,
    ):
        self.logger = LogManager("抢课模块")
        self.logger.info("正在初始化...")
        self.session = session
        self.courseList = list(courseList)
        website_cfg = ConfigUtil.get_website_config("websiteConfig.ini", require_profile=True)
        self.url = website_cfg["courseselecturl"]
        self.profile = website_cfg["profile"]

        self.logger.debug("获取到的抢课api链接为" + self.url)
        self.referer = urljoin(
            self.url,
            f"stdElectCourse!defaultPage.action?electionProfile.id={self.profile}",
        )
        self.session.headers["Referer"] = self.referer
        self.interval = max(0.0, float(interval))
        self.timelock = threading.Lock()
        self.lasttime = 0.0
        self.stop_event = stop_event or threading.Event()
        self.status_callback = status_callback
        self.stop_on_permanent_failure = stop_on_permanent_failure
        self._callback_accepts_detail = self._detect_callback_detail(status_callback)
        self.session_expired = False
        self._last_details = {}
        self.course_queue = queue.Queue()
        self._state_lock = threading.Lock()
        self._remaining_courses = 0
        self._thread_local = threading.local()
        self._summary = {
            "total": len(self.courseList),
            "valid": 0,
            "skipped": 0,
            "succeeded": 0,
            "failed": 0,
            "session_expired": False,
            "stopped": False,
        }

        self.logger.debug(
            f"初始化参数: url={self.url}, profile={self.profile}, referer={self.referer}, "
            f"interval={self.interval}, courses={len(self.courseList)}"
        )
        self.logger.debug(
            f"session信息: headers={self.session.headers}, "
            f"cookies=[{self._summarize_cookies(self.session.cookies)}]"
        )

        self.logger.info("初始化完成")

    @staticmethod
    def _mask_value(value) -> str:
        if not value:
            return ""
        text = str(value)
        if len(text) <= 8:
            return f"<{len(text)} chars>"
        return f"{text[:4]}...{text[-4:]}({len(text)})"

    @classmethod
    def _summarize_cookies(cls, cookies) -> str:
        if not cookies:
            return ""
        items = []
        if isinstance(cookies, dict):
            for name, val in cookies.items():
                items.append(f"{name}={cls._mask_value(val)}")
        else:
            try:
                for cookie in cookies:
                    items.append(f"{cookie.name}={cls._mask_value(cookie.value)}")
            except TypeError:
                return str(cookies)
        return ", ".join(items)

    def _get_worker_session(self):
        """为每个工作线程返回独立的 requests.Session 克隆，避免共享 CookieJar 竞态。"""
        if not isinstance(self.session, Session):
            return self.session
        worker_session = getattr(self._thread_local, "session", None)
        if worker_session is None:
            worker_session = Session()
            adapter = HTTPAdapter(pool_connections=4, pool_maxsize=4)
            worker_session.mount("http://", adapter)
            worker_session.mount("https://", adapter)
            worker_session.headers.update(self.session.headers)
            jar = RequestsCookieJar()
            for cookie in self.session.cookies:
                jar.set_cookie(cookie)
            worker_session.cookies = jar
            self._thread_local.session = worker_session
            self.logger.debug(f"[{threading.current_thread().name}] 已创建线程独立 Session")
        return worker_session

    def _close_worker_session(self):
        worker_session = getattr(self._thread_local, "session", None)
        if worker_session is not None:
            try:
                worker_session.close()
            finally:
                self._thread_local.session = None

    @staticmethod
    def _detect_callback_detail(callback) -> bool:
        if callback is None:
            return False
        try:
            sig = inspect.signature(callback)
        except (TypeError, ValueError):
            return False
        params = list(sig.parameters.values())
        if any(p.kind == inspect.Parameter.VAR_POSITIONAL for p in params):
            return True
        positional = [
            p for p in params
            if p.kind in (inspect.Parameter.POSITIONAL_ONLY, inspect.Parameter.POSITIONAL_OR_KEYWORD)
        ]
        return len(positional) >= 3

    def _update_course_status(self, course, status, detail: str = ""):
        if self.status_callback is not None:
            if self._callback_accepts_detail:
                self.status_callback(course, status, detail)
            else:
                self.status_callback(course, status)

    def get_summary(self) -> dict:
        with self._state_lock:
            return dict(self._summary)

    @staticmethod
    def _is_login_redirect(response) -> bool:
        text = response.text or ""
        if "loginForm" in text or "账号密码登录" in text:
            return True
        response_url = (getattr(response, "url", "") or "").lower()
        return "loginext.action" in response_url or "/login" in response_url

    @staticmethod
    def _is_permanent_failure(result_text: str) -> bool:
        if any(kw in result_text for kw in RETRYABLE_KEYWORDS):
            return False
        return any(kw in result_text for kw in NON_RETRYABLE_KEYWORDS)

    def parse_response(self, response) -> tuple[SelectResultCode, str]:
        if self._is_login_redirect(response):
            self.logger.debug(
                f"检测到登录页重定向: status={getattr(response, 'status_code', None)}, "
                f"url={getattr(response, 'url', '')}"
            )
            self.logger.error("抢课请求被重定向到登录页，登录会话已失效！")
            return SelectResultCode.SESSION_EXPIRED, "登录会话已失效"

        soup = BeautifulSoup(response.text, "html.parser")
        result_div = soup.find(
            'div',
            style=lambda s: s and 'width:85%' in s and 'text-align:left' in s and 'margin:auto' in s,
        )

        if not result_div:
            self.logger.warn("未找到对应消息!")
            self.logger.debug(f"未找到提示节点，响应摘要(前500字符): {(response.text or '')[:500]}")
            return SelectResultCode.NOT_FOUND, "未找到对应消息"

        result_text = result_div.get_text(strip=True)

        if "成功" in result_text:
            self.logger.debug(f"选课响应解析结果: code=200, text={result_text}")
            self.logger.compe("抢课成功!")
            return SelectResultCode.SUCCESS, result_text
        if "已经选过" in result_text:
            self.logger.debug(f"选课响应解析结果: code=201, text={result_text}")
            self.logger.info("已经选过!")
            return SelectResultCode.ALREADY_SELECTED, result_text
        if self.stop_on_permanent_failure and self._is_permanent_failure(result_text):
            self.logger.debug(f"选课响应解析结果: code=409(不可重试), text={result_text}")
            self.logger.error(f"抢课失败(不可重试): {result_text}")
            return SelectResultCode.PERMANENT_FAILED, result_text
        self.logger.debug(f"选课响应解析结果: code=400, text={result_text}")
        self.logger.info(f"抢课失败!原因:{result_text}")
        return SelectResultCode.FAILED, result_text

    def isSuccess(self, response) -> SelectResultCode:
        code, _ = self.parse_response(response)
        return code

    def _wait_for_rate_limit(self) -> bool:
        with self.timelock:
            if self.stop_event.is_set():
                return False
            if self.lasttime > 0:
                elapsed = time.time() - self.lasttime
                if elapsed < self.interval:
                    wait_time = self.interval - elapsed
                    self.logger.debug(f"[{threading.current_thread().name}] 触发限流等待 {wait_time:.3f}s")
                    if self.stop_event.wait(wait_time):
                        return False
            if self.stop_event.is_set():
                return False
            self.lasttime = time.time()
            return True

    def SelectMethod(self, course: CourseModel, max_retries: int = MAX_RETRY_COUNT) -> SelectOutcome:
        course_id = course.getCourseId()
        group_id = course.getGroupId()
        group_val = str(group_id).strip() if group_id not in (None, "") else "undefined"
        thread_name = threading.current_thread().name
        data = {
            'optype': 'true',
            'operator0': f'{course_id}:true:0',
            'lesson0': f'{course_id}',
            f'schLessonGroup_{course_id}': group_val,
        }
        params = {
            'profileId': self.profile,
        }

        for attempt in range(1, max_retries + 1):
            if self.stop_event.is_set():
                return SelectOutcome.STOPPED
            try:
                self._update_course_status(course, SelectionStatus.SELECTING)
                self.logger.info(f"第 {attempt} 次尝试选课 {course.getCourseName()}")

                if not self._wait_for_rate_limit():
                    return SelectOutcome.STOPPED

                self.logger.debug(
                    f"[{thread_name}] POST {self.url} params={params} data={data} "
                    f"(attempt {attempt}/{max_retries})"
                )
                worker_session = self._get_worker_session()
                start = time.monotonic()
                response = worker_session.post(
                    self.url,
                    data=data,
                    params=params,
                    headers={"Referer": self.referer},
                    timeout=REQUEST_TIMEOUT_SECONDS,
                )
                elapsed_ms = int((time.monotonic() - start) * 1000)
                result, detail = self.parse_response(response)
                self.logger.debug(
                    f"[{thread_name}] POST响应 status={getattr(response, 'status_code', None)}, "
                    f"url={getattr(response, 'url', '')}, result={int(result)}, detail={detail}, 耗时={elapsed_ms}ms"
                )
                if result == SelectResultCode.SUCCESS:
                    with self._state_lock:
                        self._last_details[course.getCourseNo()] = detail
                    return SelectOutcome.SUCCESS
                if result == SelectResultCode.ALREADY_SELECTED:
                    with self._state_lock:
                        self._last_details[course.getCourseNo()] = detail
                    return SelectOutcome.ALREADY_SELECTED
                if result == SelectResultCode.SESSION_EXPIRED:
                    with self._state_lock:
                        self._last_details[course.getCourseNo()] = detail
                    return SelectOutcome.SESSION_EXPIRED
                if result == SelectResultCode.PERMANENT_FAILED:
                    with self._state_lock:
                        self._last_details[course.getCourseNo()] = detail
                    return SelectOutcome.PERMANENT_FAILED
                with self._state_lock:
                    self._last_details[course.getCourseNo()] = detail
            except Exception as e:
                with self._state_lock:
                    self._last_details[course.getCourseNo()] = str(e)
                if attempt < max_retries:
                    self.logger.warn(f"选课请求异常，准备重试 ({attempt}/{max_retries}): {e}")
                else:
                    self.logger.criti(f"发生错误{e}")

        return SelectOutcome.RETRY

    def worker(self):
        thread_name = threading.current_thread().name
        self.logger.debug(f"[{thread_name}] 工作线程启动")
        exit_reason = "收到停止信号"
        try:
            while not self.stop_event.is_set():
                with self._state_lock:
                    if self._remaining_courses <= 0:
                        exit_reason = "全部课程完成"
                        break
                try:
                    course = self.course_queue.get(timeout=0.2)
                except queue.Empty:
                    continue

                self.logger.debug(f"[{thread_name}] 出队课程: {course} (id={course.getCourseId()})")
                outcome = self.SelectMethod(course)
                detail = self._last_details.get(course.getCourseNo(), "")
                if outcome in (SelectOutcome.SUCCESS, SelectOutcome.ALREADY_SELECTED):
                    course.Selected()
                    self._update_course_status(course, SelectionStatus.SUCCESS, detail)
                    self.logger.compe(f"{course} 抢课成功")
                    with self._state_lock:
                        self._remaining_courses -= 1
                        self._summary["succeeded"] += 1
                elif outcome == SelectOutcome.SESSION_EXPIRED:
                    self.session_expired = True
                    self._update_course_status(course, SelectionStatus.FAILED, detail or "登录会话已失效")
                    self.logger.error(f"{course} 抢课中止：登录会话已失效，请重新登录")
                    with self._state_lock:
                        self._summary["failed"] += 1
                        self._summary["session_expired"] = True
                        self._summary["stopped"] = True
                    self.stop_event.set()
                    exit_reason = "会话失效"
                    break
                elif outcome == SelectOutcome.PERMANENT_FAILED:
                    self._update_course_status(course, SelectionStatus.FAILED, detail or "选课条件不满足")
                    self.logger.error(f"{course} 已停止重试：{detail or '选课条件不满足'}")
                    with self._state_lock:
                        self._remaining_courses -= 1
                        self._summary["failed"] += 1
                elif outcome == SelectOutcome.STOPPED:
                    exit_reason = "收到停止信号"
                    break
                else:
                    self._update_course_status(course, SelectionStatus.RETRYING, detail)
                    self.logger.info(f"{course} 抢课失败，正在重试")
                    self.logger.debug(f"[{thread_name}] 课程 {course} 等待 {self.interval}s 后重新入队")
                    if not self.stop_event.wait(self.interval) and not self.stop_event.is_set():
                        self.course_queue.put(course)
                    else:
                        exit_reason = "收到停止信号"
                        break
        finally:
            self._close_worker_session()
            self.logger.debug(f"[{thread_name}] 工作线程退出，原因: {exit_reason}")

    def selectStart(self):
        self.session_expired = False
        self._last_details = {}
        valid_courses = []
        skipped_count = 0
        for course in self.courseList:
            course_id = course.getCourseId()
            if course_id is None or str(course_id).strip() == "":
                skipped_count += 1
                self.logger.error(f"课程 {course} 未获取到有效 courseId，已跳过")
                self._update_course_status(course, SelectionStatus.FAILED, "未获取到有效 courseId")
                continue
            valid_courses.append(course)

        with self._state_lock:
            self._summary = {
                "total": len(self.courseList),
                "valid": len(valid_courses),
                "skipped": skipped_count,
                "succeeded": 0,
                "failed": skipped_count,
                "session_expired": False,
                "stopped": False,
            }

        thread_count = min(len(valid_courses), 8)
        self.logger.debug(
            f"抢课任务启动参数: total={len(self.courseList)}, valid={len(valid_courses)}, "
            f"skipped={skipped_count}, threads={thread_count}, interval={self.interval}"
        )

        if not valid_courses:
            self.logger.warn("没有可抢的有效课程，任务已结束")
            return

        self.course_queue = queue.Queue()
        for course in valid_courses:
            self.course_queue.put(course)
        with self._state_lock:
            self._remaining_courses = len(valid_courses)

        threads = []
        for _ in range(thread_count):
            thread = threading.Thread(target=self.worker)
            thread.start()
            threads.append(thread)

        for thread in threads:
            thread.join()

        with self._state_lock:
            self._summary["session_expired"] = self.session_expired
            self._summary["stopped"] = self.stop_event.is_set()

        self.logger.debug(
            f"抢课任务结束: session_expired={self.session_expired}, stopped={self.stop_event.is_set()}"
        )
