import logging
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from src.TeaPicK.handlers.LoginHandler import LoginHandler
from src.TeaPicK.managers import LogManager as log_manager_mod
from src.TeaPicK.managers.MessageManager import MessageManager
from src.TeaPicK.models.CourseModel import CourseModel
from src.TeaPicK.modules.CourseModule import CourseModule
from src.TeaPicK.modules.LoginModule import LoginModule
from src.TeaPicK.modules.SelectModule import SelectModule
from src.TeaPicK.utils.ConfigUtil import ConfigUtil
from src.TeaPicK.utils.CourseIdUtil import CourseIdUtil
from src.TeaPicK.utils.PathUtil import PathUtil


SUCCESS_HTML = '<div style="width:85%;text-align:left;margin:auto">选课成功</div>'


def _default_website_cfg():
    return {
        "loginurl": "https://jwxt.example.edu/eams/loginExt.action",
        "coursedataurl": "https://jwxt.example.edu/eams/stdElectCourse!data.action",
        "courseselecturl": "https://jwxt.example.edu/eams/stdElectCourse!batchOperator.action",
        "profile": "2026",
    }


class TestPathUtilP1(unittest.TestCase):
    def test_frozen_and_dev_paths(self):
        dev_app = PathUtil.get_app_dir()
        self.assertEqual(dev_app, Path(__file__).resolve().parents[1] / "src" / "TeaPicK")

        with tempfile.TemporaryDirectory() as tmpdir:
            fake_exe = Path(tmpdir) / "TeaPicK.exe"
            with patch.object(sys, "frozen", True, create=True), patch.object(sys, "executable", str(fake_exe)):
                self.assertEqual(PathUtil.get_app_dir(), Path(tmpdir).resolve())
                self.assertEqual(PathUtil.get_config_dir(), Path(tmpdir).resolve() / "config")
                self.assertEqual(PathUtil.get_logs_dir(), Path(tmpdir).resolve() / "logs")
                self.assertEqual(PathUtil.get_cache_dir(), Path(tmpdir).resolve() / "cache")
                self.assertEqual(PathUtil.get_profiles_dir(), Path(tmpdir).resolve() / "browser-profiles")
                self.assertEqual(
                    PathUtil.get_course_data_cache_path(),
                    Path(tmpdir).resolve() / "cache" / "course_data.action",
                )
                self.assertTrue((Path(tmpdir).resolve() / "logs").is_dir())
                self.assertTrue((Path(tmpdir).resolve() / "cache").is_dir())


class TestConfigPersistenceP1(unittest.TestCase):
    def test_save_website_config_and_update_profile_id(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            with patch.object(ConfigUtil, "_get_config_dir", return_value=tmpdir):
                saved = ConfigUtil.save_website_config(
                    {
                        "loginURL": "https://jwxt.example.edu/eams/loginExt.action",
                        "courseDataURL": "https://jwxt.example.edu/eams/stdElectCourse!data.action",
                        "courseSelectURL": "https://jwxt.example.edu/eams/stdElectCourse!batchOperator.action",
                        "profile": "1001",
                    }
                )
                self.assertEqual(saved["profile"], "1001")

                updated = ConfigUtil.update_profile_id("2026")
                self.assertEqual(updated, "2026")

                loaded = ConfigUtil.get_website_config()
                self.assertEqual(loaded["profile"], "2026")
                self.assertEqual(loaded["loginurl"], "https://jwxt.example.edu/eams/loginExt.action")

                with self.assertRaises(ValueError):
                    ConfigUtil.update_profile_id("   ")

    def test_save_course_list_deduplicates_and_round_trips_group_id(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            with patch.object(ConfigUtil, "_get_config_dir", return_value=tmpdir):
                courses = [
                    CourseModel("课A", "NO-001", groupId="7478"),
                    CourseModel("课A重复", "NO-001"),
                    {"courseName": "课B", "courseNo": "NO-002"},
                ]
                saved = ConfigUtil.save_course_list(courses)
                self.assertEqual(len(saved), 2)

                loaded = ConfigUtil.readJsonCourseConfigFile("courseList.json")
                self.assertEqual(len(loaded), 2)
                self.assertEqual(loaded[0].getCourseName(), "课A")
                self.assertEqual(loaded[0].getGroupId(), "7478")
                self.assertEqual(loaded[1].getCourseNo(), "NO-002")
                self.assertIsNone(loaded[1].getGroupId())


class TestProfileIdExtractionP1(unittest.TestCase):
    def test_extract_profile_id_variants(self):
        self.assertEqual(
            LoginHandler.extract_profile_id(
                "https://jwxt.example.edu/eams/stdElectCourse!defaultPage.action?electionProfile.id=2026"
            ),
            "2026",
        )
        self.assertEqual(
            LoginHandler.extract_profile_id(
                "https://jwxt.example.edu/eams/stdElectCourse!data.action?profileId=3344"
            ),
            "3344",
        )
        self.assertIsNone(LoginHandler.extract_profile_id("https://jwxt.example.edu/eams/home.action"))
        self.assertIsNone(LoginHandler.extract_profile_id(""))

    def test_login_module_auto_update_profile(self):
        mock_logger = MagicMock()
        with patch("src.TeaPicK.modules.LoginModule.LogManager", return_value=mock_logger), patch(
            "src.TeaPicK.modules.LoginModule.ConfigUtil.readConfigFile", return_value=_default_website_cfg()
        ), patch("src.TeaPicK.handlers.LoginHandler.LogManager", return_value=mock_logger):
            module = LoginModule("chrome")
            module.loginHandler.detected_profile_id = "8888"

            fake_session = MagicMock()
            fake_session.cookies = {"JSESSIONID": "123"}
            with patch.object(module.loginHandler, "run", return_value=fake_session), patch(
                "src.TeaPicK.modules.LoginModule.ConfigUtil.update_profile_id"
            ) as mock_update:
                module.login(wait_for_course_page=True, auto_update_profile=True)
                mock_update.assert_called_once_with("8888")


class TestMessageBusAndLogListenerP1(unittest.TestCase):
    def tearDown(self):
        MessageManager.clear()

    def test_message_manager_isolates_bad_listener(self):
        received = []

        def bad_listener(event):
            raise RuntimeError("boom")

        def good_listener(event):
            received.append(event)

        MessageManager.subscribe(bad_listener)
        MessageManager.subscribe(good_listener)
        MessageManager.publish({"level": "INFO", "message": "hello"})

        self.assertEqual(len(received), 1)
        self.assertEqual(received[0]["message"], "hello")

    def test_log_manager_pushes_events_to_listener(self):
        received = []
        logger_name = "p1-test-bus-logger"
        with tempfile.TemporaryDirectory() as tmpdir:
            with patch(
                "src.TeaPicK.managers.LogManager.ConfigUtil.readConfigFile",
                return_value={"logname": "BusTestLog"},
            ), patch.object(PathUtil, "get_logs_dir", return_value=Path(tmpdir)):
                LogManager_obj = log_manager_mod.LogManager(logger_name)
                log_manager_mod.LogManager.add_listener(received.append)
                try:
                    LogManager_obj.info("测试推送消息")
                    LogManager_obj.debug("不应推送的调试消息")
                finally:
                    log_manager_mod.LogManager.remove_listener(received.append)
                    for h in list(LogManager_obj.logger.handlers):
                        h.flush()
                        h.close()
                        LogManager_obj.logger.removeHandler(h)

        self.assertEqual(len(received), 1)
        self.assertEqual(received[0]["level"], "INFO")
        self.assertEqual(received[0]["message"], "测试推送消息")
        self.assertEqual(received[0]["logger"], logger_name)


class TestSelectModuleCallbacksAndInMemoryCoursesP1(unittest.TestCase):
    def test_status_callback_supports_2_and_3_args_and_summary(self):
        events_2 = []
        events_3 = []
        session = MagicMock()
        session.headers = {}
        session.cookies = {}
        session.post.return_value = MagicMock(
            text=SUCCESS_HTML,
            url="https://jwxt.example.edu/eams/stdElectCourse!batchOperator.action",
            status_code=200,
        )

        valid = CourseModel("有效课", "NO-1")
        valid.setCourseId("1001")
        invalid = CourseModel("无效课", "NO-2")

        with patch("src.TeaPicK.modules.SelectModule.LogManager", return_value=MagicMock()), patch(
            "src.TeaPicK.modules.SelectModule.ConfigUtil.readConfigFile", return_value=_default_website_cfg()
        ):
            m2 = SelectModule(
                session,
                [valid, invalid],
                interval=0.0,
                status_callback=lambda c, s: events_2.append((c.getCourseNo(), s)),
            )
            m2.selectStart()
            self.assertIn(("NO-2", "failed"), events_2)
            self.assertIn(("NO-1", "success"), events_2)

            valid2 = CourseModel("有效课2", "NO-3")
            valid2.setCourseId("1003")
            m3 = SelectModule(
                session,
                [valid2],
                interval=0.0,
                status_callback=lambda c, s, d: events_3.append((c.getCourseNo(), s, d)),
            )
            m3.selectStart()
            summary = m3.get_summary()

        self.assertTrue(any(no == "NO-3" and st == "success" and "成功" in det for no, st, det in events_3))
        self.assertEqual(summary["succeeded"], 1)
        self.assertEqual(summary["failed"], 0)
        self.assertFalse(summary["session_expired"])

    def test_course_module_matches_in_memory_without_rereading_disk(self):
        sample_data = (
            "var lessonJSONs = ["
            "{id:101,no:'NO-1',name:'课1',schLessonGroups:[]},"
            "{id:102,no:'NO-2',name:'课2',schLessonGroups:[]}"
            "];"
        )
        courses = [CourseModel("课1", "NO-1"), CourseModel("课2", "NO-2")]
        with patch("src.TeaPicK.modules.CourseModule.LogManager", return_value=MagicMock()), patch(
            "src.TeaPicK.modules.CourseModule.ConfigUtil.readJsonCourseConfigFile", return_value=courses
        ), patch("src.TeaPicK.utils.CourseIdUtil.CourseIdUtil.getCourseJson", return_value=sample_data), patch(
            "src.TeaPicK.utils.CourseIdUtil.CourseIdUtil._get_logger", return_value=MagicMock()
        ), patch("builtins.open", side_effect=AssertionError("should not read disk inside loop")):
            result = CourseModule(MagicMock()).getCourseList()

        self.assertEqual(result[0].getCourseId(), "101")
        self.assertEqual(result[1].getCourseId(), "102")


if __name__ == "__main__":
    unittest.main()
