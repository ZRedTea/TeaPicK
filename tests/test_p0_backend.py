import io
import logging
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

import requests
from selenium.common.exceptions import (
    NoSuchWindowException,
    SessionNotCreatedException,
    TimeoutException,
    UnexpectedAlertPresentException,
    WebDriverException,
)

from TeaPicK.handlers.LoginHandler import LoginHandler
from TeaPicK.managers import LogManager as log_manager_mod
from TeaPicK.models.CourseModel import CourseModel
from TeaPicK.modules.LoginModule import LoginModule
from TeaPicK.modules.SelectModule import SelectModule
from TeaPicK.utils.ConfigUtil import ConfigUtil
from TeaPicK.utils.CourseIdUtil import CourseIdUtil
from TeaPicK.utils.PathUtil import PathUtil


SUCCESS_HTML = '<div style="width:85%;text-align:left;margin:auto">选课成功</div>'
FAIL_HTML = '<div style="width:85%;text-align:left;margin:auto">人数已满</div>'
LOGIN_HTML = '<form id="loginForm">账号密码登录</form>'


def _make_course(name: str, course_no: str, course_id):
    course = CourseModel(name, course_no)
    course.setCourseId(course_id)
    return course


def _make_response(text: str, url: str = "https://jwxt.example.edu/eams/stdElectCourse!batchOperator.action"):
    resp = MagicMock()
    resp.text = text
    resp.url = url
    return resp


def _make_mock_logger():
    logger = MagicMock()
    return logger


def _default_website_cfg(url="https://jwxt.example.edu/eams/stdElectCourse!batchOperator.action", profile="2026"):
    return {
        "loginurl": "https://jwxt.example.edu/eams/loginExt.action",
        "coursedataurl": "https://jwxt.example.edu/eams/stdElectCourse!data.action",
        "courseselecturl": url,
        "profile": profile,
    }


class TestSelectModuleP0(unittest.TestCase):
    def _create_module(self, courses, interval=0.0, session=None, website_cfg=None, stop_event=None, status_callback=None):
        session = session or MagicMock()
        if not hasattr(session, "headers") or not isinstance(session.headers, dict):
            session.headers = {}
        session.cookies = {}
        cfg = website_cfg or _default_website_cfg()
        with patch("TeaPicK.modules.SelectModule.LogManager", return_value=_make_mock_logger()), patch(
            "TeaPicK.modules.SelectModule.ConfigUtil.readConfigFile", return_value=cfg
        ):
            module = SelectModule(
                session,
                courses,
                interval=interval,
                stop_event=stop_event,
                status_callback=status_callback,
            )
        return module, session

    def test_concurrent_selection_20_courses_with_transient_failures(self):
        courses = [_make_course(f"课程{i}", f"NO-{i}", str(1000 + i)) for i in range(20)]
        attempts = {}
        attempts_lock = threading.Lock()
        statuses = {}
        statuses_lock = threading.Lock()

        def fake_post(url, data=None, params=None, headers=None, timeout=None):
            cid = data["lesson0"]
            with attempts_lock:
                count = attempts.get(cid, 0) + 1
                attempts[cid] = count
            # Fail the first attempt for every even course id, then succeed
            if int(cid) % 2 == 0 and count == 1:
                return _make_response(FAIL_HTML)
            return _make_response(SUCCESS_HTML)

        def on_status(course, status):
            with statuses_lock:
                statuses[course.getCourseId()] = status

        session = MagicMock()
        session.headers = {}
        session.post.side_effect = fake_post

        module, _ = self._create_module(courses, interval=0.0, session=session, status_callback=on_status)
        module.selectStart()

        self.assertEqual(len(statuses), 20)
        self.assertTrue(all(st == "success" for st in statuses.values()))
        self.assertFalse(module.session_expired)

    def test_invalid_course_id_is_skipped(self):
        valid = _make_course("有效课", "NO-VALID", "1001")
        none_course = _make_course("空ID课", "NO-NONE", None)
        empty_course = _make_course("空串ID课", "NO-EMPTY", "   ")
        statuses = {}

        session = MagicMock()
        session.headers = {}
        session.post.return_value = _make_response(SUCCESS_HTML)

        module, _ = self._create_module(
            [none_course, empty_course, valid],
            interval=0.0,
            session=session,
            status_callback=lambda c, s: statuses.__setitem__(c.getCourseNo(), s),
        )
        module.selectStart()

        self.assertEqual(statuses["NO-NONE"], "failed")
        self.assertEqual(statuses["NO-EMPTY"], "failed")
        self.assertEqual(statuses["NO-VALID"], "success")
        self.assertEqual(session.post.call_count, 1)

    def test_stop_event_interrupts_large_interval(self):
        courses = [_make_course("课程A", "NO-A", "1001")]
        stop_event = threading.Event()
        session = MagicMock()
        session.headers = {}
        session.post.return_value = _make_response(FAIL_HTML)

        module, _ = self._create_module(courses, interval=10.0, session=session, stop_event=stop_event)

        timer = threading.Timer(0.1, stop_event.set)
        start = time.monotonic()
        timer.start()
        try:
            module.selectStart()
        finally:
            timer.cancel()
        elapsed = time.monotonic() - start

        self.assertLess(elapsed, 1.5)

    def test_login_redirect_stops_immediately_with_401(self):
        courses = [_make_course("课程A", "NO-A", "1001"), _make_course("课程B", "NO-B", "1002")]
        stop_event = threading.Event()
        session = MagicMock()
        session.headers = {}
        session.post.return_value = _make_response(LOGIN_HTML)

        module, _ = self._create_module(courses, interval=0.0, session=session, stop_event=stop_event)

        self.assertEqual(module.isSuccess(_make_response(LOGIN_HTML)), 401)
        self.assertEqual(
            module.isSuccess(_make_response("<html></html>", url="https://jwxt.example.edu/eams/loginExt.action")),
            401,
        )

        # Single course check: no 3x retry loop on 401
        single_session = MagicMock()
        single_session.headers = {}
        single_session.post.return_value = _make_response(LOGIN_HTML)
        single_module, _ = self._create_module([courses[0]], interval=0.0, session=single_session)
        single_module.selectStart()

        self.assertTrue(single_module.session_expired)
        self.assertTrue(single_module.stop_event.is_set())
        self.assertEqual(single_session.post.call_count, 1)

    def test_dynamic_referer_uses_configured_domain(self):
        cfg = _default_website_cfg(
            url="https://jw.custom-uni.edu.cn/eams/stdElectCourse!batchOperator.action",
            profile="9999",
        )
        session = MagicMock()
        session.headers = {}
        session.post.return_value = _make_response(SUCCESS_HTML)

        module, _ = self._create_module([_make_course("测试课", "NO-1", "1001")], session=session, website_cfg=cfg)
        module.selectStart()

        expected_referer = "https://jw.custom-uni.edu.cn/eams/stdElectCourse!defaultPage.action?electionProfile.id=9999"
        self.assertEqual(module.referer, expected_referer)
        self.assertNotIn("jwxt.sias.edu.cn", module.referer)
        _, kwargs = session.post.call_args
        self.assertEqual(kwargs["headers"]["Referer"], expected_referer)


class TestLoginP0(unittest.TestCase):
    def test_login_module_init_and_idempotent_close(self):
        with patch("TeaPicK.modules.LoginModule.LogManager", return_value=_make_mock_logger()), patch(
            "TeaPicK.modules.LoginModule.ConfigUtil.readConfigFile", return_value=_default_website_cfg()
        ), patch("TeaPicK.handlers.LoginHandler.LogManager", return_value=_make_mock_logger()):
            module = LoginModule("chrome")
            self.assertIsNone(module.session)

            fake_driver = MagicMock()
            module.loginHandler.driver = fake_driver
            module.close()
            module.close()

            self.assertEqual(fake_driver.quit.call_count, 1)
            self.assertIsNone(module.loginHandler.driver)

    def test_wait_for_course_selection_page_survives_closed_original_handle(self):
        with patch("TeaPicK.handlers.LoginHandler.LogManager", return_value=_make_mock_logger()):
            handler = LoginHandler("https://jwxt.example.edu/eams/loginExt.action", "chrome")

        driver = MagicMock()
        driver.window_handles = ["tab-closed", "tab-select"]
        state = {"current": "tab-closed"}

        def get_current_handle():
            if state["current"] == "tab-closed":
                raise NoSuchWindowException("original tab closed")
            return state["current"]

        def switch_to_window(handle):
            if handle == "tab-closed":
                raise NoSuchWindowException("tab already closed")
            state["current"] = handle

        type(driver).current_window_handle = property(lambda self: get_current_handle())
        driver.switch_to.window.side_effect = switch_to_window
        type(driver).current_url = property(
            lambda self: "https://jwxt.example.edu/eams/stdElectCourse!defaultPage.action?electionProfile.id=2026"
            if state["current"] == "tab-select"
            else "about:blank"
        )
        handler.driver = driver

        self.assertTrue(handler.wait_for_course_selection_page(timeout=2))

    def test_run_failure_with_keep_open_cleans_up_driver_and_profile(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            profile_dir = Path(tmpdir) / "TeaPicK-browser-test"
            profile_dir.mkdir()
            fake_driver = MagicMock()

            with patch("TeaPicK.handlers.LoginHandler.LogManager", return_value=_make_mock_logger()):
                handler = LoginHandler("https://jwxt.example.edu/eams/loginExt.action", "chrome")

            def fake_setup():
                handler.driver = fake_driver
                handler.user_data_dir = str(profile_dir)

            with patch.object(handler, "setup_driver", side_effect=fake_setup), patch.object(
                handler, "wait_for_login", side_effect=RuntimeError("等待登录超时")
            ):
                with self.assertRaises(RuntimeError):
                    handler.run(timeout=1, keep_open=True)

            self.assertEqual(fake_driver.quit.call_count, 1)
            self.assertIsNone(handler.driver)
            self.assertFalse(profile_dir.exists())

    def test_cleanup_stale_profiles_removes_unlocked_dirs(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            stale_1 = root / "TeaPicK-browser-old1"
            stale_2 = root / "TeaPicK-browser-old2"
            unrelated = root / "keep-me"
            stale_1.mkdir()
            stale_2.mkdir()
            unrelated.mkdir()
            (stale_1 / "dummy.txt").write_text("x", encoding="utf-8")

            LoginHandler._cleanup_stale_profiles(root)

            self.assertFalse(stale_1.exists())
            self.assertFalse(stale_2.exists())
            self.assertTrue(unrelated.exists())

    def test_create_driver_falls_back_to_selenium_manager(self):
        mock_logger = _make_mock_logger()
        with patch("TeaPicK.handlers.LoginHandler.LogManager", return_value=mock_logger):
            handler = LoginHandler("https://jwxt.example.edu/eams/loginExt.action", "chrome")

        fake_driver = MagicMock()
        fake_driver_cls = MagicMock(side_effect=[SessionNotCreatedException("version 150 != 159"), fake_driver])
        fake_service_cls = MagicMock()
        fake_wdm_cls = MagicMock()

        with patch.object(handler, "_find_local_driver", return_value="C:/old/chromedriver.exe"):
            result = handler._create_driver(
                "Chrome", "chromedriver.exe", MagicMock(), fake_driver_cls, fake_service_cls, fake_wdm_cls
            )

        self.assertIs(result, fake_driver)
        self.assertEqual(fake_driver_cls.call_count, 2)
        fake_wdm_cls.assert_not_called()

    def test_create_driver_falls_back_to_webdriver_manager(self):
        mock_logger = _make_mock_logger()
        with patch("TeaPicK.handlers.LoginHandler.LogManager", return_value=mock_logger):
            handler = LoginHandler("https://jwxt.example.edu/eams/loginExt.action", "chrome")

        fake_driver = MagicMock()
        fake_driver_cls = MagicMock(
            side_effect=[
                SessionNotCreatedException("version 150 != 159"),
                RuntimeError("selenium manager failed"),
                fake_driver,
            ]
        )
        fake_service_cls = MagicMock()
        fake_wdm_instance = MagicMock()
        fake_wdm_instance.install.return_value = "C:/new/chromedriver.exe"
        fake_wdm_cls = MagicMock(return_value=fake_wdm_instance)

        with patch.object(handler, "_find_local_driver", return_value="C:/old/chromedriver.exe"):
            result = handler._create_driver(
                "Chrome", "chromedriver.exe", MagicMock(), fake_driver_cls, fake_service_cls, fake_wdm_cls
            )

        self.assertIs(result, fake_driver)
        self.assertEqual(fake_driver_cls.call_count, 3)
        fake_wdm_instance.install.assert_called_once()
        fake_service_cls.assert_called_with(executable_path="C:/new/chromedriver.exe")

    def test_setup_drivers_enable_detach_option(self):
        captured = {}
        with patch("TeaPicK.handlers.LoginHandler.LogManager", return_value=_make_mock_logger()):
            handler = LoginHandler("https://jwxt.example.edu/eams/loginExt.action", "chrome")

        def fake_create(browser_name, driver_filename, options, driver_cls, service_cls, wdm_manager_cls):
            captured[browser_name] = options
            return MagicMock()

        with patch.object(handler, "_add_isolated_profile"), patch.object(
            handler, "_create_driver", side_effect=fake_create
        ):
            handler._setup_chrome_driver()
            handler._setup_edge_driver()

        self.assertTrue(captured["Chrome"].experimental_options.get("detach"))
        self.assertTrue(captured["Edge"].experimental_options.get("detach"))
        self.assertEqual(captured["Chrome"].capabilities.get("unhandledPromptBehavior"), "ignore")
        self.assertEqual(captured["Edge"].capabilities.get("unhandledPromptBehavior"), "ignore")

    def test_wait_for_login_ignores_unexpected_alert_then_succeeds(self):
        mock_logger = _make_mock_logger()
        with patch("TeaPicK.handlers.LoginHandler.LogManager", return_value=mock_logger):
            handler = LoginHandler("https://jwxt.example.edu/eams/loginExt.action", "chrome")

        driver = MagicMock()
        driver.find_element.return_value = MagicMock()
        urls = iter([
            "https://jwxt.example.edu/eams/loginExt.action",
            UnexpectedAlertPresentException(alert_text="用户名称不能为空"),
            "https://jwxt.example.edu/eams/homeExt.action",
            "https://jwxt.example.edu/eams/homeExt.action",
        ])

        def next_url(self_driver):
            val = next(urls)
            if isinstance(val, Exception):
                raise val
            return val

        type(driver).current_url = property(next_url)
        handler.driver = driver

        self.assertTrue(handler.wait_for_login(timeout=5))

    def test_wait_for_course_selection_page_summarizes_webdriver_stacktrace(self):
        mock_logger = _make_mock_logger()
        with patch("TeaPicK.handlers.LoginHandler.LogManager", return_value=mock_logger):
            handler = LoginHandler("https://jwxt.example.edu/eams/loginExt.action", "chrome")

        raw_msg = (
            "invalid session id: session deleted as the browser has closed the connection\n"
            "from disconnected: not connected to DevTools\n"
            "(Session info: chrome=159.0.8154.113); For documentation on this error, please visit: "
            "https://www.selenium.dev/documentation/webdriver/troubleshooting/errors#invalidsessionidexception\n"
            "Stacktrace:\n"
            "Symbols not available. Dumping unresolved backtrace:\n"
            "    (No symbol) [0x7ff6e961e485]"
        )
        driver = MagicMock()
        type(driver).window_handles = property(lambda self: (_ for _ in ()).throw(WebDriverException(raw_msg)))
        handler.driver = driver

        with self.assertRaises(RuntimeError) as ctx:
            handler.wait_for_course_selection_page(timeout=1)

        err_text = str(ctx.exception)
        self.assertIn("浏览器窗口已关闭", err_text)
        self.assertNotIn("Stacktrace", err_text)

        error_logs = [call.args[0] for call in mock_logger.error.call_args_list]
        debug_logs = [call.args[0] for call in mock_logger.debug.call_args_list]
        self.assertEqual(len(error_logs), 1)
        self.assertIn("浏览器窗口已关闭", error_logs[0])
        self.assertNotIn("Stacktrace", error_logs[0])
        self.assertTrue(any("Stacktrace" in msg for msg in debug_logs))


class TestLogManagerP0(unittest.TestCase):
    def test_utf8_file_logging_propagate_and_custom_colors(self):
        logger_name = "p0-test-log-manager"
        old_cwd = os.getcwd()
        with tempfile.TemporaryDirectory() as tmpdir:
            os.chdir(tmpdir)
            try:
                with patch(
                    "TeaPicK.managers.LogManager.ConfigUtil.readConfigFile",
                    return_value={"logname": "TestDebugLog"},
                ), patch.object(PathUtil, "get_logs_dir", return_value=Path(tmpdir)):
                    mgr = log_manager_mod.LogManager(logger_name)
                    self.assertFalse(mgr.logger.propagate)

                    stream_handler = next(
                        h for h in mgr.logger.handlers if isinstance(h, logging.StreamHandler) and not isinstance(h, logging.FileHandler)
                    )
                    colors = stream_handler.formatter.log_colors
                    self.assertIn("COMPE", colors)
                    self.assertIn("WARN", colors)
                    self.assertIn("CRITI", colors)

                    buf = io.StringIO()
                    orig_stream = stream_handler.stream
                    stream_handler.stream = buf
                    try:
                        mgr.compe("抢课完成 中文✓")
                        mgr.warn("警告信息 ⚠")
                        mgr.criti("严重错误 ✖")
                    finally:
                        stream_handler.stream = orig_stream

                    console_output = buf.getvalue()
                    self.assertIn("\x1b[32mCOMPE\x1b[0m | 抢课完成 中文✓", console_output)
                    self.assertIn("\x1b[33mWARN \x1b[0m | 警告信息 ⚠", console_output)
                    self.assertIn("\x1b[1;31mCRITI\x1b[0m | 严重错误 ✖", console_output)

                    file_handler = next(h for h in mgr.logger.handlers if isinstance(h, logging.FileHandler))
                    self.assertEqual(file_handler.encoding.lower(), "utf-8")
                    log_path = Path(file_handler.baseFilename)
                    for h in list(mgr.logger.handlers):
                        h.flush()
                        h.close()
                        mgr.logger.removeHandler(h)

                    content = log_path.read_text(encoding="utf-8")
                    self.assertIn("抢课完成 中文✓", content)
                    self.assertIn("警告信息 ⚠", content)
                    self.assertIn("严重错误 ✖", content)
                    self.assertIn("tes..end.py", content)
                    self.assertNotIn("Log..ger.py", content)
            finally:
                os.chdir(old_cwd)


class TestDebugLogs(unittest.TestCase):
    def test_login_handler_mask_value(self):
        self.assertEqual(LoginHandler._mask_value(""), "")
        self.assertEqual(LoginHandler._mask_value("abc123"), "<6 chars>")
        self.assertNotIn("abc123", LoginHandler._mask_value("abc123"))
        masked = LoginHandler._mask_value("JSESSIONID_SECRET_TOKEN_9876")
        self.assertTrue(masked.startswith("JSES...9876"))
        self.assertNotIn("SECRET_TOKEN", masked)

    def test_select_module_masks_cookies_and_truncates_404_html(self):
        mock_logger = _make_mock_logger()
        session = MagicMock()
        session.headers = {}
        session.cookies = {"JSESSIONID": "VERY_SECRET_COOKIE_VALUE_123456"}
        huge_html = "<html>" + ("X" * 1000) + "</html>"

        with patch("TeaPicK.modules.SelectModule.LogManager", return_value=mock_logger), patch(
            "TeaPicK.modules.SelectModule.ConfigUtil.readConfigFile", return_value=_default_website_cfg()
        ):
            module = SelectModule(session, [_make_course("测试课", "NO-1", "1001")], interval=0.0)

        debug_msgs = [call.args[0] for call in mock_logger.debug.call_args_list]
        self.assertTrue(any("VERY...3456" in m for m in debug_msgs))
        self.assertFalse(any("VERY_SECRET_COOKIE_VALUE_123456" in m for m in debug_msgs))

        mock_logger.reset_mock()
        result = module.isSuccess(_make_response(huge_html))
        self.assertEqual(result, 404)
        warn_msgs = [call.args[0] for call in mock_logger.warn.call_args_list]
        debug_404_msgs = [call.args[0] for call in mock_logger.debug.call_args_list]
        self.assertEqual(warn_msgs, ["未找到对应消息!"])
        self.assertTrue(any("响应摘要(前500字符)" in m and len(m) < 600 for m in debug_404_msgs))

        session.post.return_value = _make_response(SUCCESS_HTML)
        mock_logger.reset_mock()
        module.selectStart()
        run_debug_msgs = [call.args[0] for call in mock_logger.debug.call_args_list]
        self.assertTrue(any("抢课任务启动参数" in m for m in run_debug_msgs))
        self.assertTrue(any("POST " in m for m in run_debug_msgs))
        self.assertTrue(any("POST响应" in m for m in run_debug_msgs))
        self.assertTrue(any("工作线程退出" in m for m in run_debug_msgs))

    def test_course_id_util_emits_debug_logs(self):
        mock_logger = _make_mock_logger()
        sample_data = "var lessonJSONs = [{id:12345,no:'26271.28120030-1.08'}];"
        old_cwd = os.getcwd()
        with tempfile.TemporaryDirectory() as tmpdir:
            os.chdir(tmpdir)
            try:
                with patch.object(CourseIdUtil, "_get_logger", return_value=mock_logger):
                    self.assertEqual(CourseIdUtil.find_id_by_no(sample_data, "26271.28120030-1.08"), "12345")
                    self.assertIsNone(CourseIdUtil.find_id_by_no(sample_data, "NO-MISSING"))

                    fake_session = MagicMock()
                    fake_session.headers = {"Referer": "https://jwxt.example.edu/eams/stdElectCourse!defaultPage.action"}
                    fake_resp = _make_response(sample_data, url="https://jwxt.example.edu/eams/stdElectCourse!data.action")
                    fake_resp.status_code = 200
                    fake_resp.raise_for_status = MagicMock()
                    fake_session.get.return_value = fake_resp

                    with patch(
                        "TeaPicK.utils.CourseIdUtil.ConfigUtil.readConfigFile",
                        return_value=_default_website_cfg(),
                    ), patch.object(
                        PathUtil,
                        "get_course_data_cache_path",
                        return_value=Path(tmpdir) / "course_data.action",
                    ):
                        CourseIdUtil.getCourseJson(fake_session)
            finally:
                os.chdir(old_cwd)

        debug_msgs = [call.args[0] for call in mock_logger.debug.call_args_list]
        self.assertTrue(any("精确正则命中" in m for m in debug_msgs))
        self.assertTrue(any("未匹配到课号" in m for m in debug_msgs))
        self.assertTrue(any("准备请求课程数据" in m for m in debug_msgs))
        self.assertTrue(any("课程数据响应" in m for m in debug_msgs))
        self.assertTrue(any("已写入课程数据缓存文件" in m for m in debug_msgs))


class TestRemainingP0(unittest.TestCase):
    def test_course_model_is_selected_callable_and_updated(self):
        course = CourseModel("测试课", "NO-1", groupId="7478")
        self.assertFalse(course.isSelected())
        self.assertEqual(course.getGroupId(), "7478")
        course.Selected()
        self.assertTrue(course.isSelected())
        course.setSelected(False)
        self.assertFalse(course.isSelected())

        session = MagicMock()
        session.headers = {}
        session.cookies = {}
        session.post.return_value = _make_response(SUCCESS_HTML)
        course.setCourseId("1001")
        with patch("TeaPicK.modules.SelectModule.LogManager", return_value=_make_mock_logger()), patch(
            "TeaPicK.modules.SelectModule.ConfigUtil.readConfigFile", return_value=_default_website_cfg()
        ):
            SelectModule(session, [course], interval=0.0).selectStart()
        self.assertTrue(course.isSelected())

    def test_config_util_website_config_validation(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            with patch.object(ConfigUtil, "_get_config_dir", return_value=tmpdir):
                with self.assertRaises(FileNotFoundError):
                    ConfigUtil.get_website_config("websiteConfig.ini")

                ini_path = Path(tmpdir) / "websiteConfig.ini"
                ini_path.write_text(
                    "[website]\n"
                    "loginURL=https://jwxt.example.edu/eams/loginExt.action\n"
                    "courseDataURL=https://jwxt.example.edu/eams/stdElectCourse!data.action\n"
                    "courseSelectURL=https://jwxt.example.edu/eams/stdElectCourse!batchOperator.action\n"
                    "profile=\n",
                    encoding="utf-8",
                )
                with self.assertRaises(ValueError):
                    ConfigUtil.get_website_config("websiteConfig.ini", require_profile=True)
                cfg = ConfigUtil.get_website_config("websiteConfig.ini", require_profile=False)
                self.assertEqual(cfg["loginurl"], "https://jwxt.example.edu/eams/loginExt.action")

                ini_path.write_text("[other]\nkey=val\n", encoding="utf-8")
                with self.assertRaises(ValueError):
                    ConfigUtil.get_website_config("websiteConfig.ini", require_profile=False)

    def test_select_module_uses_distinct_thread_local_real_sessions(self):
        base_session = requests.Session()
        base_session.cookies.set("JSESSIONID", "BASE_COOKIE_123456", domain="jwxt.example.edu")
        seen_session_ids = []
        seen_lock = threading.Lock()
        barrier = threading.Barrier(2)

        def fake_session_post(self_sess, url, data=None, params=None, headers=None, timeout=None):
            with seen_lock:
                seen_session_ids.append(id(self_sess))
            try:
                barrier.wait(timeout=1.0)
            except threading.BrokenBarrierError:
                pass
            return _make_response(SUCCESS_HTML)

        courses = [_make_course("课1", "NO-1", "1001"), _make_course("课2", "NO-2", "1002")]
        with patch("TeaPicK.modules.SelectModule.LogManager", return_value=_make_mock_logger()), patch(
            "TeaPicK.modules.SelectModule.ConfigUtil.readConfigFile", return_value=_default_website_cfg()
        ), patch.object(requests.Session, "post", autospec=True, side_effect=fake_session_post):
            module = SelectModule(base_session, courses, interval=0.0)
            module.selectStart()
        base_session.close()

        self.assertEqual(len(seen_session_ids), 2)
        self.assertEqual(len(set(seen_session_ids)), 2)
        self.assertNotIn(id(base_session), seen_session_ids)

    def test_dual_mode_application_import_smoke(self):
        repo_root = Path(__file__).resolve().parents[1]
        proc_mod = subprocess.run(
            [sys.executable, "-c", "import TeaPicK.application as app; assert callable(app.run)"],
            cwd=str(repo_root),
            capture_output=True,
            text=True,
            timeout=10,
        )
        self.assertEqual(proc_mod.returncode, 0, msg=proc_mod.stderr)

        script_check = (
            "import runpy, sys; "
            f"sys.path.remove({str(repo_root)!r}) if {str(repo_root)!r} in sys.path else None; "
            "ns = runpy.run_path('src/TeaPicK/application.py', run_name='not_main'); "
            "assert callable(ns['run'])"
        )
        proc_script = subprocess.run(
            [sys.executable, "-c", script_check],
            cwd=str(repo_root),
            capture_output=True,
            text=True,
            timeout=10,
        )
        self.assertEqual(proc_script.returncode, 0, msg=proc_script.stderr)


if __name__ == "__main__":
    unittest.main()
