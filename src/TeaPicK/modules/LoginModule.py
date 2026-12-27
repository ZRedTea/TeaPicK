import time

from TeaPicK.handlers.LoginHandler import LoginHandler
from TeaPicK.managers.LogManager import LogManager
from TeaPicK.utils.ConfigUtil import ConfigUtil


class LoginModule:
    """
    [模块类]
    实现模拟登录的模块类
    """
    def __init__(self, browser_type, progress_callback=None):
        self.logger = LogManager("登录模块")
        self.session = None
        self.url = ConfigUtil.get_website_config(require_profile=False)["loginurl"]
        self.logger.debug(f"初始化登录模块: browser={browser_type}, login_url={self.url}")

        self.loginHandler = LoginHandler(self.url, browser_type, progress_callback=progress_callback)

    @property
    def detected_profile_id(self) -> str | None:
        return self.loginHandler.detected_profile_id

    def login(self, timeout=300, keep_open=None, wait_for_course_page=False, auto_update_profile=False):
        """
        实现模拟登录的方法
        :return: session
        """
        self.logger.info("正在准备模拟登录")
        self.logger.info("正在调用登录处理器")
        self.logger.debug(
            f"调用登录处理器参数: timeout={timeout}, keep_open={keep_open}, "
            f"wait_for_course_page={wait_for_course_page}, auto_update_profile={auto_update_profile}"
        )

        start = time.monotonic()
        self.session = self.loginHandler.run(
            timeout=timeout,
            keep_open=keep_open,
            wait_for_course_page=wait_for_course_page,
        )
        if auto_update_profile and self.detected_profile_id:
            try:
                ConfigUtil.update_profile_id(self.detected_profile_id)
                self.logger.info(f"已自动更新 profileId 为: {self.detected_profile_id}")
            except Exception as error:
                self.logger.warn(f"自动更新 profileId 失败: {error}")

        elapsed_ms = int((time.monotonic() - start) * 1000)
        cookie_count = len(self.session.cookies) if self.session is not None and hasattr(self.session, "cookies") else 0
        self.logger.debug(f"登录流程完成，耗时 {elapsed_ms}ms，导出 cookie 数量={cookie_count}")

        self.logger.info("模拟登录完成")
        return self.session

    def is_session_valid(self, session=None, timeout=(5, 10)) -> bool:
        """轻量探活检查当前登录会话是否仍有效。"""
        target_session = session if session is not None else self.session
        if target_session is None:
            self.logger.debug("会话探活失败: session 为 None")
            return False

        try:
            website_cfg = ConfigUtil.get_website_config(require_profile=False)
        except Exception as error:
            self.logger.warn(f"会话探活读取配置失败: {error}")
            return False

        profile = (website_cfg.get("profile") or "").strip()
        if profile:
            probe_url = website_cfg["coursedataurl"]
            params = {"profileId": profile}
        else:
            probe_url = website_cfg["loginurl"]
            params = None

        try:
            response = target_session.get(probe_url, params=params, timeout=timeout)
            status_code = getattr(response, "status_code", 0)
            text = response.text or ""
            final_url = (getattr(response, "url", "") or "").lower()
            redirected_to_login = (
                "loginForm" in text
                or "账号密码登录" in text
                or "loginext.action" in final_url
                or "/login" in final_url
            )
            valid = (200 <= status_code < 400) and not redirected_to_login
            self.logger.debug(
                f"会话探活结果: valid={valid}, status={status_code}, "
                f"url={getattr(response, 'url', '')}, redirected_to_login={redirected_to_login}"
            )
            return valid
        except Exception as error:
            self.logger.debug(f"会话探活请求异常: {error}")
            return False

    def close(self):
        """关闭关联的浏览器并清理临时配置目录。"""
        self.logger.debug("调用 LoginModule.close() 释放登录浏览器")
        self.loginHandler.close()
