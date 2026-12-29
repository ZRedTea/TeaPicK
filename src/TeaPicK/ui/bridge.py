from __future__ import annotations

import collections
import json
import os
import subprocess
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

from TeaPicK import __codename__, __version__
from TeaPicK.managers.LogManager import LogManager
from TeaPicK.models.CourseModel import CourseModel
from TeaPicK.models.SelectionTypes import SelectionStatus
from TeaPicK.ui.webview_bootstrap import get_webview2_status
from TeaPicK.ui.window_frame import WindowFrameController
from TeaPicK.utils.ConfigUtil import ConfigUtil
from TeaPicK.utils.PathUtil import PathUtil


def _short_error(error: Exception) -> str:
    """将异常压缩为适合前端日志面板展示的单行简明信息。"""
    text = str(error)
    for sep in ("Stacktrace:", "; For documentation on this error"):
        if sep in text:
            text = text.split(sep, 1)[0]
    first_line = next((line.strip() for line in text.splitlines() if line.strip()), "")
    if not first_line:
        return "未知异常"
    if len(first_line) > 160:
        return first_line[:157] + "..."
    return first_line


class TeaPicKController:
    """线程安全的桌面端编排控制器，隔离业务运行态与 PyWebView 桥接对象。"""

    def __init__(self, subscribe_logs: bool = True):
        self._lock = threading.Lock()
        self._logger = LogManager("桌面控制台")
        self._window = None
        self._session = None
        self._login_module = None
        self._detected_profile_id: str | None = None
        self._session_valid: bool | None = None

        self._login_module_cls = None
        self._course_module_cls = None
        self._select_module_cls = None
        self._course_id_util_cls = None
        self._preload_started = False
        self._preload_done = False
        self._task_progress: dict | None = None

        self._courses: list[CourseModel] = []
        self._course_states: dict[str, dict[str, str]] = {}
        self._course_pool: list[dict] = []
        self._course_data_raw: str | None = None

        self._stop_event: threading.Event | None = None
        self._login_running = False
        self._fetching_courses = False
        self._selection_running = False
        self._schedule_timer: threading.Timer | None = None
        self._scheduled_at: str | None = None
        self._scheduled_params: dict | None = None

        self._recent_logs: collections.deque[dict] = collections.deque(maxlen=300)
        self._last_summary: dict = {
            "total": 0,
            "valid": 0,
            "skipped": 0,
            "succeeded": 0,
            "failed": 0,
            "session_expired": False,
            "stopped": False,
        }

        self._subscribed = False
        if subscribe_logs:
            LogManager.add_listener(self._on_log_event)
            self._subscribed = True

        self._frame = WindowFrameController(
            min_width=960,
            min_height=640,
            on_state_change=lambda st: self._emit("teapick:window_state", st),
            on_anim_change=lambda st: self._emit("teapick:window_anim", st),
        )
        self._reload_courses_locked()

    def attach_window(self, window) -> None:
        with self._lock:
            self._window = window
        self._frame.attach(window)

    def configure_window_frame(self, theme: str = "light") -> None:
        self._frame.configure_native_frame(theme=theme)

    def window_minimize(self) -> dict:
        return self._frame.minimize()

    def window_toggle_maximize(self) -> dict:
        return self._frame.toggle_maximize()

    def window_close(self) -> dict:
        return self._frame.close()

    def window_start_drag(self) -> dict:
        return self._frame.start_drag()

    def window_start_resize(self, edge: str) -> dict:
        return self._frame.start_resize(edge)

    def window_set_theme(self, theme: str) -> dict:
        return self._frame.apply_theme(theme)

    def on_window_restored(self) -> None:
        self._frame.on_restored()

    def shutdown(self) -> None:
        """优雅停止任务、取消定时、解绑日志监听器。"""
        with self._lock:
            timer = self._schedule_timer
            self._schedule_timer = None
            self._scheduled_at = None
            self._scheduled_params = None
            stop_event = self._stop_event
            self._window = None
            subscribed = self._subscribed
            self._subscribed = False

        if timer is not None:
            timer.cancel()
        if stop_event is not None:
            stop_event.set()
        if subscribed:
            LogManager.remove_listener(self._on_log_event)

    def _on_log_event(self, event: dict) -> None:
        with self._lock:
            self._recent_logs.append(event)
        self._emit("teapick:log", event)

    def _import_login_module(self):
        if self._login_module_cls is None:
            from TeaPicK.modules.LoginModule import LoginModule
            self._login_module_cls = LoginModule
        return self._login_module_cls

    def _import_course_module(self):
        if self._course_module_cls is None:
            from TeaPicK.modules.CourseModule import CourseModule
            self._course_module_cls = CourseModule
        return self._course_module_cls

    def _import_select_module(self):
        if self._select_module_cls is None:
            from TeaPicK.modules.SelectModule import SelectModule
            self._select_module_cls = SelectModule
        return self._select_module_cls

    def _import_course_id_util(self):
        if self._course_id_util_cls is None:
            from TeaPicK.utils.CourseIdUtil import CourseIdUtil
            self._course_id_util_cls = CourseIdUtil
        return self._course_id_util_cls

    def _report_task_progress(
        self,
        task_id: str,
        label: str,
        percent: int | None,
        status: str = "running",
        detail: str = "",
    ) -> dict:
        payload = {
            "taskId": task_id,
            "label": label,
            "percent": None if percent is None else max(0, min(100, int(percent))),
            "status": status,
            "detail": detail,
        }
        with self._lock:
            self._task_progress = payload
        self._emit("teapick:task_progress", payload)
        return payload

    def dismiss_task_progress(self) -> dict:
        with self._lock:
            self._task_progress = None
        self._emit("teapick:task_progress", None)
        return {"ok": True}

    def start_preload(self) -> dict:
        with self._lock:
            if self._preload_started:
                return {"ok": True, "alreadyStarted": True}
            self._preload_started = True

        def _worker():
            t0 = time.perf_counter()
            try:
                self._report_task_progress("preload", "正在预加载网络与选课模块...", 15, "running")
                self._import_course_module()
                self._import_select_module()
                self._import_course_id_util()

                self._report_task_progress("preload", "正在预加载浏览器登录模块...", 55, "running")
                self._import_login_module()

                self._report_task_progress("preload", "正在预热本地课程池缓存...", 85, "running")
                self._ensure_course_pool_loaded()

                elapsed = time.perf_counter() - t0
                with self._lock:
                    self._preload_done = True
                self._report_task_progress("preload", "核心模块预加载完成", 100, "done", f"{elapsed:.2f}s")
            except Exception as error:
                short_err = _short_error(error)
                self._logger.warn(f"后台预加载异常: {short_err}")
                self._logger.debug(f"详细异常: {error}")
                self._report_task_progress("preload", f"模块预加载异常：{short_err}", 100, "error")

        threading.Thread(target=_worker, daemon=True, name="TeaPicK-Preload").start()
        return {"ok": True}

    def _emit(self, event_name: str, payload: dict | None) -> None:
        with self._lock:
            window = self._window
        if window is None:
            return
        try:
            js_code = (
                "window.__teapickDispatch && "
                f"window.__teapickDispatch({json.dumps(event_name)}, "
                f"{json.dumps(payload, ensure_ascii=False)});"
            )
            window.evaluate_js(js_code)
        except Exception:
            pass

    def _read_website_config_safe(self) -> dict:
        try:
            return ConfigUtil.readConfigFile(ConfigUtil.CONFIG_FILENAME, "website")
        except Exception:
            return {
                "loginurl": "",
                "coursedataurl": "",
                "courseselecturl": "",
                "profile": "",
            }

    def _read_last_seen_version_safe(self) -> str:
        try:
            return str(ConfigUtil.get_ui_config().get("last_seen_version", "") or "").strip()
        except Exception:
            return ""

    def acknowledge_version(self, version: str | None = None) -> dict:
        target = str(version or __version__).strip() or __version__
        try:
            ConfigUtil.save_ui_config({"last_seen_version": target})
            return {"ok": True, "lastSeenVersion": target}
        except Exception as error:
            return {"ok": False, "error": str(error)}

    def _reload_courses_locked(self) -> list[CourseModel]:
        try:
            loaded = ConfigUtil.load_courses()
        except Exception as error:
            self._logger.warn(f"读取课程列表失败: {error}")
            loaded = []

        old_by_no = {c.getCourseNo(): c for c in self._courses}
        for course in loaded:
            prev = old_by_no.get(course.getCourseNo())
            if prev is not None and prev.getCourseId():
                course.setCourseId(prev.getCourseId())
            if prev is not None and prev.isSelected():
                course.Selected()
            self._course_states.setdefault(
                course.getCourseNo(),
                {"status": str(SelectionStatus.IDLE), "detail": ""},
            )
        self._courses = loaded
        return loaded

    def _serialize_courses_locked(self) -> list[dict]:
        items = []
        for course in self._courses:
            no = course.getCourseNo()
            state = self._course_states.get(no, {"status": str(SelectionStatus.IDLE), "detail": ""})
            items.append(
                {
                    "courseName": course.getCourseName(),
                    "courseNo": no,
                    "courseId": course.getCourseId(),
                    "groupId": course.getGroupId(),
                    "selected": course.isSelected(),
                    "status": state["status"],
                    "detail": state["detail"],
                }
            )
        return items

    def _ensure_course_pool_loaded(self) -> list[dict]:
        with self._lock:
            if self._course_pool:
                return list(self._course_pool)
            raw = self._course_data_raw

        if not raw:
            cache_candidates = [
                PathUtil.get_course_data_cache_path(),
                PathUtil.get_app_dir() / "course_data.action",
            ]
            for path in cache_candidates:
                if path.is_file():
                    try:
                        raw = path.read_text(encoding="utf-8")
                        break
                    except OSError:
                        continue

        if not raw:
            return []

        try:
            CourseIdUtil = self._import_course_id_util()
            pool = CourseIdUtil.parse_course_pool(raw)
        except Exception as error:
            self._logger.warn(f"解析课程池缓存失败: {error}")
            return []

        with self._lock:
            self._course_data_raw = raw
            self._course_pool = pool
            return list(pool)

    def get_about_info(self) -> dict:
        return {
            "version": __version__,
            "codename": __codename__,
            "license": "MITNC-1.0",
            "pythonVersion": f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}",
            "webview2": get_webview2_status(),
            "paths": {
                "config": str(PathUtil.get_config_dir()),
                "logs": str(PathUtil.get_logs_dir()),
                "cache": str(PathUtil.get_cache_dir()),
                "profiles": str(PathUtil.get_profiles_dir()),
            },
        }

    def get_initial_state(self) -> dict:
        cfg = self._read_website_config_safe()
        last_seen = self._read_last_seen_version_safe()
        with self._lock:
            self._reload_courses_locked()
            courses = self._serialize_courses_locked()
            data = {
                "websiteConfig": cfg,
                "courses": courses,
                "loggedIn": self._session is not None,
                "sessionValid": self._session_valid,
                "detectedProfileId": self._detected_profile_id,
                "loginRunning": self._login_running,
                "fetchingCourses": self._fetching_courses,
                "selectionRunning": self._selection_running,
                "scheduledAt": self._scheduled_at,
                "summary": dict(self._last_summary),
                "recentLogs": list(self._recent_logs),
                "taskProgress": dict(self._task_progress) if self._task_progress else None,
                "frameless": True,
                "maximized": self._frame.is_maximized,
                "lastSeenVersion": last_seen,
                "showWhatsNew": last_seen != __version__,
                "about": self.get_about_info(),
            }
        return {"ok": True, "data": data}

    def save_profile_id(self, profile_id: str) -> dict:
        try:
            saved = ConfigUtil.update_profile_id(profile_id)
            self._logger.info(f"已保存 profileId: {saved}")
            return {"ok": True, "profile": saved}
        except Exception as error:
            return {"ok": False, "error": str(error)}

    def save_website_config(self, updates: dict) -> dict:
        try:
            if not isinstance(updates, dict):
                raise ValueError("配置参数必须为对象")
            saved = ConfigUtil.save_website_config(updates)
            self._logger.info("站点配置已保存")
            return {"ok": True, "websiteConfig": saved}
        except Exception as error:
            return {"ok": False, "error": str(error)}

    def get_courses(self) -> dict:
        with self._lock:
            self._reload_courses_locked()
            return {"ok": True, "courses": self._serialize_courses_locked()}

    def add_or_update_course(
        self,
        course_name: str,
        course_no: str,
        group_id: str | None = None,
        original_course_no: str | None = None,
    ) -> dict:
        name = str(course_name or "").strip()
        no = str(course_no or "").strip()
        gid = str(group_id).strip() if group_id not in (None, "") else None
        orig = str(original_course_no or "").strip()
        if not no:
            return {"ok": False, "error": "课程编号不能为空"}
        if not name:
            name = no

        try:
            with self._lock:
                if orig and orig != no:
                    orig_idx = next((i for i, c in enumerate(self._courses) if c.getCourseNo() == orig), -1)
                    target = next((c for c in self._courses if c.getCourseNo() == no), None)
                    if target is not None:
                        if orig_idx != -1:
                            self._courses.pop(orig_idx)
                            self._course_states.pop(orig, None)
                        target.setCourseName(name)
                        target.setGroupId(gid)
                    elif orig_idx != -1:
                        orig_course = self._courses[orig_idx]
                        orig_course.setCourseName(name)
                        orig_course.setCourseNo(no)
                        orig_course.setGroupId(gid)
                        orig_course.setCourseId(None)
                        orig_course.setSelected(False)
                        self._course_states.pop(orig, None)
                        self._course_states[no] = {"status": str(SelectionStatus.IDLE), "detail": ""}
                    else:
                        self._courses.append(CourseModel(courseName=name, courseNo=no, groupId=gid))
                        self._course_states[no] = {"status": str(SelectionStatus.IDLE), "detail": ""}
                else:
                    updated = False
                    for course in self._courses:
                        if course.getCourseNo() == no:
                            course.setCourseName(name)
                            course.setGroupId(gid)
                            updated = True
                            break
                    if not updated:
                        self._courses.append(CourseModel(courseName=name, courseNo=no, groupId=gid))
                        self._course_states[no] = {"status": str(SelectionStatus.IDLE), "detail": ""}
                ConfigUtil.save_course_list(self._courses)
                courses = self._serialize_courses_locked()
            self._emit("teapick:courses_updated", {"courses": courses})
            return {"ok": True, "courses": courses}
        except Exception as error:
            return {"ok": False, "error": str(error)}

    def delete_course(self, course_no: str) -> dict:
        target = str(course_no or "").strip()
        try:
            with self._lock:
                self._courses = [c for c in self._courses if c.getCourseNo() != target]
                self._course_states.pop(target, None)
                ConfigUtil.save_course_list(self._courses)
                courses = self._serialize_courses_locked()
            self._emit("teapick:courses_updated", {"courses": courses})
            return {"ok": True, "courses": courses}
        except Exception as error:
            return {"ok": False, "error": str(error)}

    def import_courses_text(self, raw_text: str) -> dict:
        parsed = ConfigUtil.parse_courses_text(str(raw_text or ""))
        if not parsed:
            return {"ok": False, "error": "未识别到有效的课程行"}

        try:
            added = 0
            updated = 0
            with self._lock:
                existing_by_no = {c.getCourseNo(): c for c in self._courses}
                for item in parsed:
                    no = item.getCourseNo()
                    if no in existing_by_no:
                        target = existing_by_no[no]
                        target.setCourseName(item.getCourseName())
                        target.setGroupId(item.getGroupId())
                        updated += 1
                    else:
                        self._courses.append(item)
                        existing_by_no[no] = item
                        self._course_states[no] = {"status": str(SelectionStatus.IDLE), "detail": ""}
                        added += 1
                ConfigUtil.save_course_list(self._courses)
                courses = self._serialize_courses_locked()
            self._logger.info(f"批量导入完成：新增 {added} 门，更新 {updated} 门")
            self._emit("teapick:courses_updated", {"courses": courses})
            return {"ok": True, "added": added, "updated": updated, "courses": courses}
        except Exception as error:
            short_err = _short_error(error)
            self._logger.error(f"批量导入课程失败: {short_err}")
            self._logger.debug(f"详细异常: {error}")
            return {"ok": False, "error": short_err}

    def start_login(
        self,
        browser_type: str = "chrome",
        keep_open: bool = True,
        auto_update_profile: bool = True,
    ) -> dict:
        with self._lock:
            if self._login_running:
                return {"ok": False, "error": "登录流程正在进行中"}
            self._login_running = True

        self._emit("teapick:login_state", {"running": True, "loggedIn": False})

        def _worker():
            try:
                LoginModule = self._import_login_module()
                module = LoginModule(
                    str(browser_type or "chrome").lower(),
                    progress_callback=lambda pct, label, status="running", detail="": self._report_task_progress(
                        "driver_download", label, pct, status, detail
                    ),
                )
                with self._lock:
                    self._login_module = module
                session = module.login(
                    timeout=300,
                    keep_open=bool(keep_open),
                    wait_for_course_page=True,
                    auto_update_profile=bool(auto_update_profile),
                )
                detected = module.detected_profile_id
                with self._lock:
                    self._session = session
                    self._detected_profile_id = detected
                    self._session_valid = True
                    self._login_running = False
                self._emit(
                    "teapick:login_state",
                    {
                        "running": False,
                        "loggedIn": True,
                        "sessionValid": True,
                        "detectedProfileId": detected,
                        "cookieCount": len(session.cookies) if session is not None else 0,
                    },
                )
            except Exception as error:
                with self._lock:
                    self._login_running = False
                    self._session_valid = False
                short_err = _short_error(error)
                self._logger.error(f"模拟登录失败: {short_err}")
                self._logger.debug(f"详细异常: {error}")
                self._emit(
                    "teapick:login_state",
                    {"running": False, "loggedIn": False, "error": short_err},
                )

        threading.Thread(target=_worker, daemon=True, name="TeaPicK-Login").start()
        return {"ok": True}

    def check_session(self) -> dict:
        with self._lock:
            session = self._session
            module = self._login_module
        if session is None:
            return {"ok": True, "loggedIn": False, "valid": False}
        if module is None:
            try:
                LoginModule = self._import_login_module()
                module = LoginModule("chrome")
            except Exception as error:
                return {"ok": False, "error": str(error)}
        valid = bool(module.is_session_valid(session))
        with self._lock:
            self._session_valid = valid
        self._emit(
            "teapick:login_state",
            {
                "running": False,
                "loggedIn": True,
                "sessionValid": valid,
                "detectedProfileId": self._detected_profile_id,
            },
        )
        return {"ok": True, "loggedIn": True, "valid": valid}

    def close_browser(self) -> dict:
        with self._lock:
            module = self._login_module
        if module is not None:
            module.close()
        return {"ok": True}

    def fetch_course_ids(self) -> dict:
        with self._lock:
            if self._fetching_courses:
                return {"ok": False, "error": "正在获取课程序号中"}
            if self._session is None:
                return {"ok": False, "error": "请先完成模拟登录并进入选课页面"}
            session = self._session
            self._fetching_courses = True

        self._emit("teapick:course_progress", {"running": True, "message": "正在下载课程数据..."})
        self._report_task_progress("course_fetch", "正在下载课程数据...", 15, "running")

        def _worker():
            try:
                CourseModule = self._import_course_module()
                CourseIdUtil = self._import_course_id_util()
                module = CourseModule(session)
                def _on_progress(msg: str):
                    self._emit("teapick:course_progress", {"running": True, "message": msg})
                    if "匹配" in msg:
                        self._report_task_progress("course_fetch", msg, 65, "running")

                updated = module.getCourseList(progress_callback=_on_progress)
                cache_path = PathUtil.get_course_data_cache_path()
                raw = cache_path.read_text(encoding="utf-8") if cache_path.is_file() else None
                pool = CourseIdUtil.parse_course_pool(raw) if raw else []
                with self._lock:
                    self._courses = updated
                    self._course_data_raw = raw
                    self._course_pool = pool
                    for c in updated:
                        self._course_states[c.getCourseNo()] = {
                            "status": str(SelectionStatus.IDLE),
                            "detail": "已匹配" if c.getCourseId() else "未找到课号",
                        }
                    self._fetching_courses = False
                    serialized = self._serialize_courses_locked()
                self._emit(
                    "teapick:courses_updated",
                    {"courses": serialized, "poolSize": len(pool)},
                )
                self._emit("teapick:course_progress", {"running": False, "message": "课程序号获取完成"})
                self._report_task_progress("course_fetch", "课程序号获取完成", 100, "done", f"课程池 {len(pool)} 条")
            except Exception as error:
                with self._lock:
                    self._fetching_courses = False
                short_err = _short_error(error)
                self._logger.error(f"获取课程序号失败: {short_err}")
                self._logger.debug(f"详细异常: {error}")
                self._emit(
                    "teapick:course_progress",
                    {"running": False, "error": short_err, "message": f"获取失败：{short_err}"},
                )
                self._report_task_progress("course_fetch", f"获取课程序号失败：{short_err}", 100, "error")

        threading.Thread(target=_worker, daemon=True, name="TeaPicK-Courses").start()
        return {"ok": True}

    def search_course_pool(self, keyword: str = "", limit: int = 60) -> dict:
        pool = self._ensure_course_pool_loaded()
        if not pool:
            return {"ok": True, "items": [], "poolLoaded": False}
        CourseIdUtil = self._import_course_id_util()
        matched = CourseIdUtil.search_courses(pool, keyword)
        capped = matched[: max(1, int(limit))]
        slim = [
            {
                "id": item.get("id"),
                "no": item.get("no"),
                "name": item.get("name"),
                "credits": item.get("credits"),
                "teachers": item.get("teachers"),
                "courseTypeName": item.get("courseTypeName"),
                "campusName": item.get("campusName"),
                "schLessonGroups": item.get("schLessonGroups") or [],
            }
            for item in capped
        ]
        return {"ok": True, "items": slim, "total": len(matched), "poolLoaded": True}

    def start_selection(
        self,
        interval: float = 1.0,
        stop_on_permanent_failure: bool = True,
    ) -> dict:
        with self._lock:
            if self._selection_running:
                return {"ok": False, "error": "抢课任务正在运行中"}
            if self._session is None:
                return {"ok": False, "error": "请先完成模拟登录"}
            if not self._courses or all(not c.getCourseId() for c in self._courses):
                return {"ok": False, "error": "请先获取课程序号"}

            if self._schedule_timer is not None:
                self._schedule_timer.cancel()
                self._schedule_timer = None
                self._scheduled_at = None
                self._scheduled_params = None

            session = self._session
            courses = list(self._courses)
            stop_event = threading.Event()
            self._stop_event = stop_event
            self._selection_running = True
            safe_interval = max(0.5, float(interval))

        self._emit("teapick:selection_state", {"running": True, "scheduledAt": None})

        def _on_status(course: CourseModel, status, detail: str = ""):
            st = str(status)
            with self._lock:
                self._course_states[course.getCourseNo()] = {"status": st, "detail": detail or ""}
            self._emit(
                "teapick:course_status",
                {"courseNo": course.getCourseNo(), "status": st, "detail": detail or ""},
            )

        def _worker():
            try:
                SelectModule = self._import_select_module()
                module = SelectModule(
                    session=session,
                    courseList=courses,
                    interval=safe_interval,
                    stop_event=stop_event,
                    status_callback=_on_status,
                    stop_on_permanent_failure=bool(stop_on_permanent_failure),
                )
                module.selectStart()
                summary = module.get_summary()
                with self._lock:
                    self._last_summary = summary
                    self._selection_running = False
                    self._stop_event = None
                self._emit(
                    "teapick:selection_state",
                    {"running": False, "scheduledAt": None, "summary": summary},
                )
            except Exception as error:
                with self._lock:
                    self._selection_running = False
                    self._stop_event = None
                short_err = _short_error(error)
                self._logger.error(f"抢课任务异常: {short_err}")
                self._logger.debug(f"详细异常: {error}")
                self._emit(
                    "teapick:selection_state",
                    {"running": False, "scheduledAt": None, "error": short_err},
                )

        threading.Thread(target=_worker, daemon=True, name="TeaPicK-Select").start()
        return {"ok": True}

    def schedule_selection(
        self,
        target_iso: str,
        interval: float = 1.0,
        stop_on_permanent_failure: bool = True,
    ) -> dict:
        try:
            target_dt = datetime.fromisoformat(str(target_iso).strip())
        except ValueError:
            return {"ok": False, "error": "定时时间格式无效"}

        delay = (target_dt - datetime.now()).total_seconds()
        if delay <= 0:
            return {"ok": False, "error": "定时时间必须晚于当前时间"}

        with self._lock:
            if self._selection_running:
                return {"ok": False, "error": "抢课任务正在运行中"}
            if self._schedule_timer is not None:
                self._schedule_timer.cancel()
            iso_str = target_dt.isoformat(timespec="seconds")
            self._scheduled_at = iso_str
            self._scheduled_params = {
                "interval": max(0.5, float(interval)),
                "stop_on_permanent_failure": bool(stop_on_permanent_failure),
            }
            timer = threading.Timer(delay, self._on_schedule_fired)
            timer.daemon = True
            self._schedule_timer = timer
            timer.start()

        self._logger.info(f"已预约定时抢课：{iso_str}")
        self._emit("teapick:selection_state", {"running": False, "scheduledAt": iso_str})
        return {"ok": True, "scheduledAt": iso_str}

    def _on_schedule_fired(self) -> None:
        with self._lock:
            params = self._scheduled_params or {"interval": 1.0, "stop_on_permanent_failure": True}
            self._schedule_timer = None
            self._scheduled_at = None
            self._scheduled_params = None
        result = self.start_selection(
            interval=params["interval"],
            stop_on_permanent_failure=params["stop_on_permanent_failure"],
        )
        if not result.get("ok"):
            self._logger.error(f"定时抢课启动失败：{result.get('error')}")
            self._emit(
                "teapick:selection_state",
                {"running": False, "scheduledAt": None, "error": result.get("error")},
            )

    def cancel_schedule(self) -> dict:
        with self._lock:
            timer = self._schedule_timer
            self._schedule_timer = None
            self._scheduled_at = None
            self._scheduled_params = None
        if timer is not None:
            timer.cancel()
        self._logger.info("已取消定时抢课")
        self._emit("teapick:selection_state", {"running": False, "scheduledAt": None})
        return {"ok": True}

    def stop_selection(self) -> dict:
        with self._lock:
            timer = self._schedule_timer
            self._schedule_timer = None
            self._scheduled_at = None
            self._scheduled_params = None
            stop_event = self._stop_event
        if timer is not None:
            timer.cancel()
            self._logger.info("已取消定时抢课")
            self._emit("teapick:selection_state", {"running": False, "scheduledAt": None})
        if stop_event is not None:
            stop_event.set()
            self._logger.info("已发送停止抢课信号")
        return {"ok": True}

    def open_directory(self, kind: str) -> dict:
        mapping = {
            "config": PathUtil.get_config_dir(),
            "logs": PathUtil.get_logs_dir(),
            "cache": PathUtil.get_cache_dir(),
            "profiles": PathUtil.get_profiles_dir(),
        }
        target = mapping.get(str(kind).strip().lower())
        if target is None:
            return {"ok": False, "error": f"未知目录类型: {kind}"}
        try:
            target.mkdir(parents=True, exist_ok=True)
            if sys.platform == "win32":
                os.startfile(str(target))  # type: ignore[attr-defined]
            elif sys.platform == "darwin":
                subprocess.Popen(["open", str(target)])
            else:
                subprocess.Popen(["xdg-open", str(target)])
            return {"ok": True, "path": str(target)}
        except Exception as error:
            return {"ok": False, "error": str(error)}


class BridgeApi:
    """暴露给 PyWebView `window.pywebview.api` 的轻量 JSON 门面。"""

    def __init__(self, controller: TeaPicKController):
        self._controller = controller

    def get_initial_state(self) -> dict:
        return self._controller.get_initial_state()

    def save_profile_id(self, profile_id: str) -> dict:
        return self._controller.save_profile_id(profile_id)

    def save_website_config(self, updates: dict) -> dict:
        return self._controller.save_website_config(updates)

    def get_courses(self) -> dict:
        return self._controller.get_courses()

    def add_or_update_course(
        self,
        course_name: str,
        course_no: str,
        group_id: str | None = None,
        original_course_no: str | None = None,
    ) -> dict:
        return self._controller.add_or_update_course(course_name, course_no, group_id, original_course_no)

    def delete_course(self, course_no: str) -> dict:
        return self._controller.delete_course(course_no)

    def import_courses_text(self, raw_text: str) -> dict:
        return self._controller.import_courses_text(raw_text)

    def start_login(self, browser_type: str = "chrome", keep_open: bool = True, auto_update_profile: bool = True) -> dict:
        return self._controller.start_login(browser_type, keep_open, auto_update_profile)

    def check_session(self) -> dict:
        return self._controller.check_session()

    def close_browser(self) -> dict:
        return self._controller.close_browser()

    def fetch_course_ids(self) -> dict:
        return self._controller.fetch_course_ids()

    def search_course_pool(self, keyword: str = "", limit: int = 60) -> dict:
        return self._controller.search_course_pool(keyword, limit)

    def start_selection(self, interval: float = 1.0, stop_on_permanent_failure: bool = True) -> dict:
        return self._controller.start_selection(interval, stop_on_permanent_failure)

    def schedule_selection(self, target_iso: str, interval: float = 1.0, stop_on_permanent_failure: bool = True) -> dict:
        return self._controller.schedule_selection(target_iso, interval, stop_on_permanent_failure)

    def cancel_schedule(self) -> dict:
        return self._controller.cancel_schedule()

    def stop_selection(self) -> dict:
        return self._controller.stop_selection()

    def open_directory(self, kind: str) -> dict:
        return self._controller.open_directory(kind)

    def get_about_info(self) -> dict:
        return {"ok": True, "data": self._controller.get_about_info()}

    def start_preload(self) -> dict:
        return self._controller.start_preload()

    def dismiss_task_progress(self) -> dict:
        return self._controller.dismiss_task_progress()

    def window_minimize(self) -> dict:
        return self._controller.window_minimize()

    def window_toggle_maximize(self) -> dict:
        return self._controller.window_toggle_maximize()

    def window_close(self) -> dict:
        return self._controller.window_close()

    def window_start_drag(self) -> dict:
        return self._controller.window_start_drag()

    def window_start_resize(self, edge: str) -> dict:
        return self._controller.window_start_resize(edge)

    def window_set_theme(self, theme: str) -> dict:
        return self._controller.window_set_theme(theme)

    def acknowledge_version(self, version: str | None = None) -> dict:
        return self._controller.acknowledge_version(version)
