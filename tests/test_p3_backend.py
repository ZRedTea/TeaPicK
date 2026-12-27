import importlib.metadata as metadata
import os
import tempfile
import time
import tomllib
import unittest
from logging.handlers import RotatingFileHandler
from pathlib import Path
from unittest.mock import MagicMock, patch

import TeaPicK
from TeaPicK.managers import LogManager as log_manager_mod
from TeaPicK.models import (
    CourseModel,
    SelectionStatus,
    SelectOutcome,
    SelectResultCode,
)
from TeaPicK.modules.SelectModule import SelectModule
from TeaPicK.utils.PathUtil import PathUtil


SUCCESS_HTML = '<div style="width:85%;text-align:left;margin:auto">选课成功</div>'


def _default_website_cfg():
    return {
        "loginurl": "https://jwxt.example.edu/eams/loginExt.action",
        "coursedataurl": "https://jwxt.example.edu/eams/stdElectCourse!data.action",
        "courseselecturl": "https://jwxt.example.edu/eams/stdElectCourse!batchOperator.action",
        "profile": "2026",
    }


class TestModelsAndEnumsP3(unittest.TestCase):
    def test_course_model_dataclass_serialization_and_equality(self):
        c1 = CourseModel(courseName="信息检索", courseNo="26271.28120030-1.08", groupId="7478")
        c2 = CourseModel.from_dict(c1.to_dict())
        self.assertEqual(c1, c2)
        self.assertEqual(c2.getCourseName(), "信息检索")
        self.assertEqual(c2.getCourseNo(), "26271.28120030-1.08")
        self.assertEqual(c2.getGroupId(), "7478")
        self.assertFalse(c2.isSelected())

        with self.assertRaises(ValueError):
            CourseModel.from_dict({"courseName": "缺少课号"})

    def test_selection_enums_backward_compatible_and_used_by_select_module(self):
        self.assertEqual(SelectionStatus.SUCCESS, "success")
        self.assertEqual(SelectOutcome.PERMANENT_FAILED, "permanent_failed")
        self.assertEqual(SelectResultCode.SUCCESS, 200)
        self.assertEqual(SelectResultCode.PERMANENT_FAILED, 409)

        session = MagicMock()
        session.headers = {}
        session.cookies = {}
        with patch("TeaPicK.modules.SelectModule.LogManager", return_value=MagicMock()), patch(
            "TeaPicK.modules.SelectModule.ConfigUtil.readConfigFile", return_value=_default_website_cfg()
        ):
            module = SelectModule(session, [], interval=0.0)
            code, _ = module.parse_response(MagicMock(text=SUCCESS_HTML, url="", status_code=200))
        self.assertIsInstance(code, SelectResultCode)
        self.assertEqual(code, SelectResultCode.SUCCESS)


class TestLogRotationAndRetentionP3(unittest.TestCase):
    def test_rotating_file_handler_and_cleanup_old_logs(self):
        logger_name = "p3-test-rotating-logger"
        with tempfile.TemporaryDirectory() as tmpdir:
            logs_dir = Path(tmpdir)
            old_log = logs_dir / "RotLog 2020-01-01.log"
            recent_log = logs_dir / "RotLog 2026-12-27.log"
            unrelated_file = logs_dir / "notes.txt"
            old_log.write_text("old", encoding="utf-8")
            recent_log.write_text("recent", encoding="utf-8")
            unrelated_file.write_text("keep", encoding="utf-8")
            old_mtime = time.time() - (30 * 86400)
            os.utime(old_log, (old_mtime, old_mtime))

            with patch(
                "TeaPicK.managers.LogManager.ConfigUtil.readConfigFile",
                return_value={
                    "logname": "RotLog",
                    "maxbytesmb": "2",
                    "backupcount": "3",
                    "retentiondays": "14",
                },
            ), patch.object(PathUtil, "get_logs_dir", return_value=logs_dir):
                mgr = log_manager_mod.LogManager(logger_name)
                try:
                    rfh = next(h for h in mgr.logger.handlers if isinstance(h, RotatingFileHandler))
                    self.assertEqual(rfh.maxBytes, 2 * 1024 * 1024)
                    self.assertEqual(rfh.backupCount, 3)
                    self.assertEqual(rfh.encoding.lower(), "utf-8")
                finally:
                    for h in list(mgr.logger.handlers):
                        h.flush()
                        h.close()
                        mgr.logger.removeHandler(h)

            self.assertFalse(old_log.exists())
            self.assertTrue(recent_log.exists())
            self.assertTrue(unrelated_file.exists())


class TestPackagingP3(unittest.TestCase):
    def test_package_version_and_console_script_entry_point(self):
        pyproject_path = Path(__file__).resolve().parents[1] / "pyproject.toml"
        pyproject = tomllib.loads(pyproject_path.read_text(encoding="utf-8"))
        self.assertEqual(TeaPicK.__version__, pyproject["project"]["version"])
        self.assertEqual(TeaPicK.__version__, "2.1.0")
        self.assertEqual(TeaPicK.__codename__, "Darjeeling")
        eps = [e for e in metadata.entry_points(group="console_scripts") if e.name == "teapick"]
        self.assertEqual(len(eps), 1)
        self.assertEqual(eps[0].value, "TeaPicK.application:main")


if __name__ == "__main__":
    unittest.main()
