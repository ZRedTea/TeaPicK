import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

import requests

from src.TeaPicK.models.CourseModel import CourseModel
from src.TeaPicK.modules.LoginModule import LoginModule
from src.TeaPicK.modules.SelectModule import SelectModule
from src.TeaPicK.utils.CourseIdUtil import CourseIdUtil


REAL_CACHE = Path(__file__).resolve().parents[1] / "src" / "TeaPicK" / "course_data.action"
SUCCESS_HTML = '<div style="width:85%;text-align:left;margin:auto">选课成功</div>'
CONFLICT_HTML = '<div style="width:85%;text-align:left;margin:auto">上课时间冲突，无法选课</div>'
FULL_HTML = '<div style="width:85%;text-align:left;margin:auto">人数已满</div>'
LOGIN_HTML = '<form id="loginForm">账号密码登录</form>'


def _default_website_cfg():
    return {
        "loginurl": "https://jwxt.example.edu/eams/loginExt.action",
        "coursedataurl": "https://jwxt.example.edu/eams/stdElectCourse!data.action",
        "courseselecturl": "https://jwxt.example.edu/eams/stdElectCourse!batchOperator.action",
        "profile": "2026",
    }


class TestCoursePoolParserP2(unittest.TestCase):
    def test_synthetic_js_array_parsing_search_and_groups(self):
        sample = (
            "var lessonJSONs = ["
            "{id:101,no:'26271.CS101.01',name:'\"AI\"导论',code:'CS101',credits:2.0,"
            "teachers:'张三',courseTypeName:'专业选修课',campusName:'校本部',examModel:'考查',"
            "teachClassName:'2024计科1班',arrangeInfo:[],schLessonGroups:[]},"
            "{id:102,no:'26271.PE102.02',name:'单片机原理与应用',code:'PE102',credits:4.0,"
            "teachers:'李四',courseTypeName:'专业必修课',campusName:'校本部',examModel:'考试',"
            "teachClassName:'2024电子1班',arrangeInfo:[{weekDay:1,schLessonGroup:7478,schLessonGroupNo:1}],"
            "schLessonGroups:[{id:7478,indexNo:1,stdCount:23,getStdCountLimit:23},"
            "{id:7479,indexNo:2,stdCount:23,getStdCountLimit:23}]}"
            "];"
        )
        with patch.object(CourseIdUtil, "_get_logger", return_value=MagicMock()):
            pool = CourseIdUtil.parse_course_pool(sample)
            self.assertEqual(len(pool), 2)
            self.assertEqual(pool[0]["id"], "101")
            self.assertEqual(pool[0]["name"], '"AI"导论')
            self.assertEqual(len(CourseIdUtil.search_courses(pool, "cs101")), 1)
            self.assertEqual(len(CourseIdUtil.search_courses(pool, "李四")), 1)
            groups = CourseIdUtil.find_course_groups(sample, "26271.PE102.02")
            self.assertEqual([g["id"] for g in groups], [7478, 7479])
            self.assertEqual(CourseIdUtil.find_course_groups(sample, "26271.CS101.01"), [])

    @unittest.skipUnless(REAL_CACHE.exists(), "real course_data.action cache not present")
    def test_parse_real_course_data_action(self):
        raw = REAL_CACHE.read_text(encoding="utf-8")
        with patch.object(CourseIdUtil, "_get_logger", return_value=MagicMock()):
            pool = CourseIdUtil.parse_course_pool(raw)
        self.assertGreater(len(pool), 100)
        grouped = [c for c in pool if c.get("schLessonGroups")]
        self.assertGreater(len(grouped), 0)
        first_group_course = grouped[0]
        self.assertTrue(all("id" in g for g in first_group_course["schLessonGroups"]))


class TestSelectModuleP2(unittest.TestCase):
    def test_group_id_sent_in_form_data(self):
        c_with_group = CourseModel("单片机", "NO-G", groupId="7478")
        c_with_group.setCourseId("366525")
        c_no_group = CourseModel("普通课", "NO-N")
        c_no_group.setCourseId("366526")

        captured = {}

        def fake_post(url, data=None, params=None, headers=None, timeout=None):
            captured[data["lesson0"]] = data
            return MagicMock(text=SUCCESS_HTML, url=url, status_code=200)

        session = MagicMock()
        session.headers = {}
        session.cookies = {}
        session.post.side_effect = fake_post

        with patch("src.TeaPicK.modules.SelectModule.LogManager", return_value=MagicMock()), patch(
            "src.TeaPicK.modules.SelectModule.ConfigUtil.readConfigFile", return_value=_default_website_cfg()
        ):
            SelectModule(session, [c_with_group, c_no_group], interval=0.0).selectStart()

        self.assertEqual(captured["366525"]["schLessonGroup_366525"], "7478")
        self.assertEqual(captured["366526"]["schLessonGroup_366526"], "undefined")

    def test_permanent_failure_stops_only_that_course_while_retryable_continues(self):
        conflict_course = CourseModel("冲突课", "NO-CONF")
        conflict_course.setCourseId("2001")
        full_course = CourseModel("已满课", "NO-FULL")
        full_course.setCourseId("2002")

        counts = {"2001": 0, "2002": 0}
        events = []

        def fake_post(url, data=None, params=None, headers=None, timeout=None):
            cid = data["lesson0"]
            counts[cid] += 1
            if cid == "2001":
                return MagicMock(text=CONFLICT_HTML, url=url, status_code=200)
            if counts[cid] == 1:
                return MagicMock(text=FULL_HTML, url=url, status_code=200)
            return MagicMock(text=SUCCESS_HTML, url=url, status_code=200)

        session = MagicMock()
        session.headers = {}
        session.cookies = {}
        session.post.side_effect = fake_post

        with patch("src.TeaPicK.modules.SelectModule.LogManager", return_value=MagicMock()), patch(
            "src.TeaPicK.modules.SelectModule.ConfigUtil.readConfigFile", return_value=_default_website_cfg()
        ):
            module = SelectModule(
                session,
                [conflict_course, full_course],
                interval=0.0,
                status_callback=lambda c, s, d: events.append((c.getCourseNo(), s, d)),
            )
            module.selectStart()
            summary = module.get_summary()

        # Permanent conflict tried only once; full course retried and succeeded
        self.assertEqual(counts["2001"], 1)
        self.assertEqual(counts["2002"], 2)
        self.assertTrue(any(no == "NO-CONF" and st == "failed" and "冲突" in det for no, st, det in events))
        self.assertTrue(any(no == "NO-FULL" and st == "success" for no, st, _ in events))
        self.assertEqual(summary["succeeded"], 1)
        self.assertEqual(summary["failed"], 1)

    def test_stop_on_permanent_failure_can_be_disabled(self):
        session = MagicMock()
        session.headers = {}
        session.cookies = {}
        with patch("src.TeaPicK.modules.SelectModule.LogManager", return_value=MagicMock()), patch(
            "src.TeaPicK.modules.SelectModule.ConfigUtil.readConfigFile", return_value=_default_website_cfg()
        ):
            module = SelectModule(session, [], interval=0.0, stop_on_permanent_failure=False)
            code, _ = module.parse_response(MagicMock(text=CONFLICT_HTML, url="", status_code=200))
        self.assertEqual(code, 400)


class TestLoginModuleSessionCheckP2(unittest.TestCase):
    def test_is_session_valid_cases(self):
        with patch("src.TeaPicK.modules.LoginModule.LogManager", return_value=MagicMock()), patch(
            "src.TeaPicK.modules.LoginModule.ConfigUtil.readConfigFile", return_value=_default_website_cfg()
        ), patch("src.TeaPicK.handlers.LoginHandler.LogManager", return_value=MagicMock()):
            module = LoginModule("chrome")
            self.assertFalse(module.is_session_valid())

            ok_sess = MagicMock()
            ok_sess.get.return_value = MagicMock(
                status_code=200,
                text="var lessonJSONs = [];",
                url="https://jwxt.example.edu/eams/stdElectCourse!data.action",
            )
            self.assertTrue(module.is_session_valid(ok_sess))

            expired_sess = MagicMock()
            expired_sess.get.return_value = MagicMock(
                status_code=200,
                text=LOGIN_HTML,
                url="https://jwxt.example.edu/eams/loginExt.action",
            )
            self.assertFalse(module.is_session_valid(expired_sess))

            err_sess = MagicMock()
            err_sess.get.return_value = MagicMock(status_code=500, text="server error", url="")
            self.assertFalse(module.is_session_valid(err_sess))

            net_sess = MagicMock()
            net_sess.get.side_effect = requests.RequestException("timeout")
            self.assertFalse(module.is_session_valid(net_sess))


if __name__ == "__main__":
    unittest.main()
