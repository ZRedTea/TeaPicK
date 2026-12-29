import json
import tempfile
import threading
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import MagicMock, patch

from TeaPicK import application
from TeaPicK.managers.MessageManager import MessageManager
from TeaPicK.models.CourseModel import CourseModel
from TeaPicK.ui.bridge import BridgeApi, TeaPicKController
from TeaPicK.ui import webview_bootstrap
from TeaPicK.utils.ConfigUtil import ConfigUtil
from TeaPicK.utils.PathUtil import PathUtil


class TestWebView2Bootstrap(unittest.TestCase):
    def test_status_on_detected_and_missing(self):
        with patch("TeaPicK.ui.webview_bootstrap.sys.platform", "win32"), patch(
            "TeaPicK.ui.webview_bootstrap.detect_webview2_version", return_value="131.0.2903.51"
        ):
            status = webview_bootstrap.get_webview2_status()
            self.assertTrue(status["available"])
            self.assertEqual(status["version"], "131.0.2903.51")
            self.assertTrue(webview_bootstrap.ensure_webview2_runtime(interactive=False))

        with patch("TeaPicK.ui.webview_bootstrap.sys.platform", "win32"), patch(
            "TeaPicK.ui.webview_bootstrap.detect_webview2_version", return_value=None
        ):
            status = webview_bootstrap.get_webview2_status()
            self.assertFalse(status["available"])
            self.assertIsNone(status["version"])
            self.assertFalse(webview_bootstrap.ensure_webview2_runtime(interactive=False))

    def test_non_windows_skips_webview2_check(self):
        with patch("TeaPicK.ui.webview_bootstrap.sys.platform", "linux"):
            self.assertTrue(webview_bootstrap.ensure_webview2_runtime(interactive=True))
            self.assertTrue(webview_bootstrap.get_webview2_status()["available"])


class TestBridgeApi(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.root = Path(self.tmpdir.name)
        self.cfg_dir = self.root / "config"
        self.cfg_dir.mkdir()
        (self.cfg_dir / "config.toml").write_text(
            "[website]\n"
            'login_url = "https://jwxt.example.edu/eams/loginExt.action"\n'
            'course_data_url = "https://jwxt.example.edu/eams/stdElectCourse!data.action"\n'
            'course_select_url = "https://jwxt.example.edu/eams/stdElectCourse!batchOperator.action"\n'
            'profile = "2026"\n\n'
            "[log]\n"
            'name = "DebugLog"\n'
            "max_bytes_mb = 10\n"
            "backup_count = 5\n"
            "retention_days = 14\n",
            encoding="utf-8",
        )
        (self.cfg_dir / "courses.txt").write_text(
            "# 选课清单\n26271.28120030-1.08 信息检索\n",
            encoding="utf-8",
        )

        self.patchers = [
            patch("TeaPicK.ui.bridge.LogManager", return_value=MagicMock()),
            patch("TeaPicK.utils.CourseIdUtil.CourseIdUtil._get_logger", return_value=MagicMock()),
            patch.object(ConfigUtil, "_get_config_dir", return_value=str(self.cfg_dir)),
            patch.object(PathUtil, "get_config_dir", return_value=self.cfg_dir),
            patch.object(PathUtil, "get_logs_dir", return_value=self.root / "logs"),
            patch.object(PathUtil, "get_cache_dir", return_value=self.root / "cache"),
            patch.object(PathUtil, "get_profiles_dir", return_value=self.root / "profiles"),
        ]
        for p in self.patchers:
            p.start()

        self.controller = TeaPicKController(subscribe_logs=False)
        self.api = BridgeApi(self.controller)
        self.fake_window = MagicMock()
        self.controller.attach_window(self.fake_window)

    def tearDown(self):
        self.controller.shutdown()
        MessageManager.clear()
        for p in reversed(self.patchers):
            p.stop()
        self.tmpdir.cleanup()

    def test_initial_state_and_config_crud(self):
        state = self.api.get_initial_state()
        self.assertTrue(state["ok"])
        self.assertEqual(state["data"]["websiteConfig"]["profile"], "2026")
        self.assertEqual(len(state["data"]["courses"]), 1)
        self.assertEqual(state["data"]["about"]["version"], "2.4.0")
        self.assertEqual(state["data"]["about"]["codename"], "Earl Grey")

        res = self.api.save_profile_id("3030")
        self.assertTrue(res["ok"])
        self.assertEqual(res["profile"], "3030")

        res_add = self.api.add_or_update_course("机器学习", "26271.CS201.01", group_id="7478")
        self.assertTrue(res_add["ok"])
        self.assertEqual(len(res_add["courses"]), 2)
        self.assertEqual(res_add["courses"][1]["groupId"], "7478")

        res_del = self.api.delete_course("26271.28120030-1.08")
        self.assertTrue(res_del["ok"])
        self.assertEqual(len(res_del["courses"]), 1)
        self.assertEqual(res_del["courses"][0]["courseNo"], "26271.CS201.01")

    def test_edit_course_in_place_when_course_no_changes(self):
        self.controller._courses[0].setCourseId("1001")
        res = self.api.add_or_update_course(
            "信息检索新版",
            "26271.NEW.01",
            group_id="99",
            original_course_no="26271.28120030-1.08",
        )
        self.assertTrue(res["ok"])
        self.assertEqual(len(res["courses"]), 1)
        edited = res["courses"][0]
        self.assertEqual(edited["courseName"], "信息检索新版")
        self.assertEqual(edited["courseNo"], "26271.NEW.01")
        self.assertEqual(edited["groupId"], "99")
        self.assertIsNone(edited["courseId"])

        txt = (self.cfg_dir / "courses.txt").read_text(encoding="utf-8")
        self.assertIn("26271.NEW.01 信息检索新版 group=99", txt)
        self.assertNotIn("26271.28120030-1.08", txt)

    def test_import_courses_text_adds_and_updates(self):
        res = self.api.import_courses_text(
            "# 注释行\n"
            "26271.28120030-1.08 信息检索（新版） group=555\n"
            "网络与信息安全\t26271.28120080-2.11\n"
        )
        self.assertTrue(res["ok"])
        self.assertEqual(res["added"], 1)
        self.assertEqual(res["updated"], 1)
        self.assertEqual(len(res["courses"]), 2)

        by_no = {c["courseNo"]: c for c in res["courses"]}
        self.assertEqual(by_no["26271.28120030-1.08"]["courseName"], "信息检索（新版）")
        self.assertEqual(by_no["26271.28120030-1.08"]["groupId"], "555")
        self.assertEqual(by_no["26271.28120080-2.11"]["courseName"], "网络与信息安全")

        txt = (self.cfg_dir / "courses.txt").read_text(encoding="utf-8")
        self.assertIn("26271.28120030-1.08 信息检索（新版） group=555", txt)
        self.assertIn("26271.28120080-2.11 网络与信息安全", txt)

        calls = [c.args[0] for c in self.fake_window.evaluate_js.call_args_list]
        self.assertTrue(any("teapick:courses_updated" in c for c in calls))

        empty_res = self.api.import_courses_text("# 只有注释\n   \n")
        self.assertFalse(empty_res["ok"])

    def test_search_course_pool_from_cache(self):
        cache_dir = self.root / "cache"
        cache_dir.mkdir(exist_ok=True)
        (cache_dir / "course_data.action").write_text(
            "var lessonJSONs = ["
            "{id:101,no:'NO-1',name:'人工智能导论',credits:2.0,teachers:'张老师',courseTypeName:'选修',campusName:'校本部',schLessonGroups:[]},"
            "{id:102,no:'NO-2',name:'数据结构',credits:3.0,teachers:'李老师',courseTypeName:'必修',campusName:'校本部',schLessonGroups:[{id:9,indexNo:1}]}"
            "];",
            encoding="utf-8",
        )
        res = self.api.search_course_pool("人工")
        self.assertTrue(res["ok"])
        self.assertTrue(res["poolLoaded"])
        self.assertEqual(len(res["items"]), 1)
        self.assertEqual(res["items"][0]["id"], "101")

    def test_selection_emits_status_and_log_forwarding(self):
        done = threading.Event()
        self.controller._session = MagicMock()
        self.controller._courses = [CourseModel("信息检索", "26271.28120030-1.08", courseId="1001")]

        def fake_select_start(self_mod):
            self_mod.status_callback(self_mod.courseList[0], "success", "选课成功")
            self_mod._summary["succeeded"] = 1
            done.set()

        with patch("TeaPicK.modules.SelectModule.SelectModule.selectStart", autospec=True, side_effect=fake_select_start), patch(
            "TeaPicK.modules.SelectModule.LogManager", return_value=MagicMock()
        ):
            res = self.api.start_selection(interval=0.5, stop_on_permanent_failure=True)
            self.assertTrue(res["ok"])
            self.assertTrue(done.wait(timeout=2.0))

        self.controller._on_log_event({"timestamp": "01:00:00", "logger": "测试", "level": "INFO", "message": "hello"})
        calls = [c.args[0] for c in self.fake_window.evaluate_js.call_args_list]
        self.assertTrue(any("teapick:course_status" in c and "选课成功" in c for c in calls))
        self.assertTrue(any("teapick:log" in c and "hello" in c for c in calls))

    def test_schedule_and_cancel(self):
        future = (datetime.now() + timedelta(minutes=5)).isoformat(timespec="seconds")
        res = self.api.schedule_selection(future, interval=0.5)
        self.assertTrue(res["ok"])
        self.assertEqual(self.controller._scheduled_at, future)

        cancel_res = self.api.cancel_schedule()
        self.assertTrue(cancel_res["ok"])
        self.assertIsNone(self.controller._scheduled_at)

    def test_application_main_cli_flag_skips_gui(self):
        with patch("TeaPicK.application.ConfigUtil.check_and_create_default_configs"), patch(
            "TeaPicK.application.run"
        ) as mock_run, patch("TeaPicK.ui.app.run_gui") as mock_gui:
            application.main(["--cli"])
            mock_run.assert_called_once()
            mock_gui.assert_not_called()

    def test_preload_emits_task_progress_and_dismiss(self):
        self.controller.start_preload()
        deadline = threading.Event()
        for _ in range(50):
            with self.controller._lock:
                tp = self.controller._task_progress
            if tp and tp.get("status") in ("done", "error"):
                break
            deadline.wait(0.05)

        state = self.api.get_initial_state()
        tp = state["data"]["taskProgress"]
        self.assertIsNotNone(tp)
        self.assertEqual(tp["taskId"], "preload")
        self.assertEqual(tp["status"], "done")
        self.assertEqual(tp["percent"], 100)

        calls = [c.args[0] for c in self.fake_window.evaluate_js.call_args_list]
        self.assertTrue(any("teapick:task_progress" in c and "核心模块预加载完成" in c for c in calls))

        dismiss = self.api.dismiss_task_progress()
        self.assertTrue(dismiss["ok"])
        self.assertIsNone(self.api.get_initial_state()["data"]["taskProgress"])

    def test_window_frame_controls_and_state_event(self):
        self.assertTrue(self.api.window_minimize()["ok"])
        self.fake_window.minimize.assert_called_once()

        res_max = self.api.window_toggle_maximize()
        self.assertTrue(res_max["ok"])
        self.assertTrue(res_max["maximized"])

        res_restore = self.api.window_toggle_maximize()
        self.assertTrue(res_restore["ok"])
        self.assertFalse(res_restore["maximized"])

        self.assertTrue(self.api.window_set_theme("dark")["ok"])
        self.assertFalse(self.api.window_start_resize("invalid")["ok"])
        self.assertTrue(self.api.window_close()["ok"])
        self.fake_window.destroy.assert_called_once()

        calls = [c.args[0] for c in self.fake_window.evaluate_js.call_args_list]
        self.assertTrue(any("teapick:window_state" in c for c in calls))

    def test_startup_progress_non_tty_lifecycle(self):
        import io
        from TeaPicK.ui.startup_progress import StartupProgress

        buf = io.StringIO()
        prog = StartupProgress(stream=buf, enabled=True)
        prog.update(20, "检查配置")
        prog.update(60, "启动窗口")
        prog.finish("已就绪")
        prog.finish("重复调用应忽略")

        out = buf.getvalue()
        self.assertIn("[TeaPicK  20%] 检查配置", out)
        self.assertIn("[TeaPicK  60%] 启动窗口", out)
        self.assertIn("[TeaPicK 100%] 已就绪", out)
        self.assertNotIn("重复调用应忽略", out)

        buf2 = io.StringIO()
        prog2 = StartupProgress(stream=buf2, enabled=True)
        prog2.fail("缺少运行时")
        self.assertIn("[TeaPicK ERR] 缺少运行时", buf2.getvalue())

    def test_login_handler_driver_fallback_reports_progress(self):
        from selenium.common.exceptions import SessionNotCreatedException
        from TeaPicK.handlers.LoginHandler import LoginHandler

        events = []
        with patch("TeaPicK.handlers.LoginHandler.LogManager", return_value=MagicMock()):
            handler = LoginHandler(
                "https://jwxt.example.edu/eams/loginExt.action",
                "chrome",
                progress_callback=lambda pct, label, status="running", detail="": events.append((pct, label, status)),
            )

        fake_driver = MagicMock()
        fake_driver_cls = MagicMock(side_effect=[SessionNotCreatedException("150 != 159"), fake_driver])
        with patch.object(handler, "_find_local_driver", return_value="C:/old/chromedriver.exe"):
            result = handler._create_driver(
                "Chrome", "chromedriver.exe", MagicMock(), fake_driver_cls, MagicMock(), MagicMock()
            )
        self.assertIs(result, fake_driver)
        self.assertTrue(any(st == "running" for _, _, st in events))
        self.assertEqual(events[-1][0], 100)
        self.assertEqual(events[-1][2], "done")

    def test_no_cache_http_server_headers_and_cache_purge(self):
        import urllib.request
        from TeaPicK.ui.http_server import build_no_cache_server_class, clear_webview_http_cache

        cache_root = self.root / "webview2"
        http_cache = cache_root / "EBWebView" / "Default" / "Cache"
        code_cache = cache_root / "EBWebView" / "Default" / "Code Cache"
        local_storage = cache_root / "EBWebView" / "Default" / "Local Storage" / "leveldb"
        http_cache.mkdir(parents=True)
        code_cache.mkdir(parents=True)
        local_storage.mkdir(parents=True)
        (http_cache / "data_0").write_bytes(b"cached")
        (code_cache / "js").write_bytes(b"compiled")
        keep_file = local_storage / "0001.ldb"
        keep_file.write_bytes(b"prefs")

        clear_webview_http_cache(cache_root)
        self.assertFalse(http_cache.exists())
        self.assertFalse(code_cache.exists())
        self.assertTrue(keep_file.exists())

        web_root = self.root / "web_test"
        web_root.mkdir()
        index_file = web_root / "index.html"
        html_body = "<!doctype html><title>no-cache-test</title>"
        index_file.write_text(html_body, encoding="utf-8")

        server_cls = build_no_cache_server_class()
        address, _, _ = server_cls.start_server([str(index_file)], http_port=None)
        with urllib.request.urlopen(f"{address}index.html", timeout=5) as resp:
            self.assertEqual(resp.status, 200)
            self.assertEqual(resp.read().decode("utf-8"), html_body)
            cc = resp.headers.get("Cache-Control", "")
            self.assertIn("no-store", cc)
            self.assertIn("no-cache", cc)
            self.assertEqual(resp.headers.get("Pragma"), "no-cache")
            self.assertEqual(resp.headers.get("Expires"), "0")
            self.assertIsNone(resp.headers.get("ETag"))

    def test_window_frame_win32_bindings_and_hwnd_cache_reset(self):
        import sys
        from ctypes import wintypes
        from TeaPicK.ui.window_frame import WindowFrameController, _get_win32_apis

        frame = WindowFrameController()
        frame._hwnd = 12345
        frame.attach(MagicMock())
        self.assertIsNone(frame._hwnd)
        self.assertFalse(frame.start_resize("invalid")["ok"])

        if sys.platform == "win32":
            apis = _get_win32_apis()
            self.assertIsNotNone(apis)
            user32, _ = apis
            self.assertEqual(user32.MonitorFromWindow.restype, wintypes.HMONITOR)

    def test_window_frame_easing_and_crt_animation_geometry(self):
        from TeaPicK.ui.window_frame import (
            compute_crt_off_frame,
            compute_crt_on_frame,
            ease_in_crt,
            ease_out_back,
            ease_out_cubic,
            interpolate_rect,
        )

        self.assertEqual(ease_in_crt(0.0), 0.0)
        self.assertEqual(ease_in_crt(1.0), 1.0)
        self.assertEqual(ease_out_cubic(0.0), 0.0)
        self.assertEqual(ease_out_cubic(1.0), 1.0)
        self.assertGreater(ease_out_back(0.65, 1.35), 1.0)
        self.assertAlmostEqual(ease_out_back(1.0, 1.35), 1.0, places=6)

        orig = (100, 100, 1100, 700)  # 1000x600, center (600, 400)
        (x0, y0, w0, h0), a0 = compute_crt_off_frame(orig, 0.0)
        self.assertEqual((x0, y0, w0, h0, a0), (100, 100, 1000, 600, 255))

        (xm, ym, wm, hm), am = compute_crt_off_frame(orig, 0.4)
        self.assertEqual(wm, 1000)
        self.assertLess(hm, 600)
        self.assertAlmostEqual(ym + hm / 2.0, 400.0, delta=2.0)
        self.assertEqual(am, 255)

        (xe, ye, we, he), ae = compute_crt_off_frame(orig, 1.0)
        self.assertLess(we, 100)
        self.assertEqual(he, 2)
        self.assertEqual(ae, 0)
        self.assertAlmostEqual(xe + we / 2.0, 600.0, delta=2.0)
        self.assertAlmostEqual(ye + he / 2.0, 400.0, delta=2.0)

        (_, _, w_on0, h_on0), a_on0 = compute_crt_on_frame(orig, 0.0)
        self.assertLess(w_on0, 1000)
        self.assertEqual(h_on0, 4)
        self.assertEqual(a_on0, 0)

        (x_on1, y_on1, w_on1, h_on1), a_on1 = compute_crt_on_frame(orig, 1.0)
        self.assertEqual((x_on1, y_on1, w_on1, h_on1, a_on1), (100, 100, 1000, 600, 255))

        work = (0, 0, 1920, 1040)
        rx, ry, rw, rh = interpolate_rect(
            (200, 120, 1200, 720), work, 1.12, clamp_rect=work, min_w=960, min_h=640
        )
        self.assertGreaterEqual(rx, 0)
        self.assertGreaterEqual(ry, 0)
        self.assertLessEqual(rx + rw, 1920)
        self.assertLessEqual(ry + rh, 1040)

        _, _, mw, mh = interpolate_rect(
            (200, 200, 300, 300), (200, 200, 310, 310), 0.5, min_w=960, min_h=640
        )
        self.assertGreaterEqual(mw, 960)
        self.assertGreaterEqual(mh, 640)

    def test_window_frame_layered_win32_bindings_and_restore_hook(self):
        import sys
        from ctypes import wintypes
        from TeaPicK.ui.window_frame import _get_win32_apis

        # No pending restore: should be a clean no-op
        self.controller.on_window_restored()
        self.assertTrue(self.api.window_set_theme("dark")["ok"])

        if sys.platform == "win32":
            apis = _get_win32_apis()
            self.assertIsNotNone(apis)
            user32, _ = apis
            self.assertEqual(user32.IsIconic.restype, wintypes.BOOL)
            self.assertEqual(user32.SetLayeredWindowAttributes.restype, wintypes.BOOL)

    def test_whats_new_flag_and_acknowledge_version_persists_in_toml(self):
        state_before = self.api.get_initial_state()
        self.assertTrue(state_before["ok"])
        self.assertTrue(state_before["data"]["showWhatsNew"])
        self.assertEqual(state_before["data"]["lastSeenVersion"], "")

        ack = self.api.acknowledge_version()
        self.assertTrue(ack["ok"])
        self.assertEqual(ack["lastSeenVersion"], "2.4.0")

        # Updating website config must preserve [ui].last_seen_version
        self.api.save_profile_id("8888")

        state_after = self.api.get_initial_state()
        self.assertFalse(state_after["data"]["showWhatsNew"])
        self.assertEqual(state_after["data"]["lastSeenVersion"], "2.4.0")

        cfg_text = (self.cfg_dir / "config.toml").read_text(encoding="utf-8")
        self.assertIn("[ui]", cfg_text)
        self.assertIn('last_seen_version = "2.4.0"', cfg_text)
        self.assertIn('profile = "8888"', cfg_text)

    def test_changelog_asset_contains_current_version_and_codename(self):
        changelog_path = PathUtil.get_web_dir() / "scripts" / "changelog.js"
        self.assertTrue(changelog_path.is_file())
        content = changelog_path.read_text(encoding="utf-8")
        self.assertIn('"2.4.0"', content)
        self.assertIn('"Earl Grey"', content)
        self.assertIn('"1.0.0"', content)


if __name__ == "__main__":
    unittest.main()
