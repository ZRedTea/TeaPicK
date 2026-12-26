import time

from src.TeaPicK.handlers.LoginHandler import LoginHandler
from src.TeaPicK.managers.LogManager import LogManager
from src.TeaPicK.utils.ConfigUtil import ConfigUtil


class LoginModule:
    """
    [模块类]
    实现模拟登录的模块类
    """
    def __init__(self, browser_type):
        self.logger = LogManager("登录模块")
        self.session = None
        self.url = ConfigUtil.get_website_config("websiteConfig.ini", require_profile=False)["loginurl"]
        self.logger.debug(f"初始化登录模块: browser={browser_type}, login_url={self.url}")

        self.loginHandler = LoginHandler(self.url, browser_type)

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

    def close(self):
        """关闭关联的浏览器并清理临时配置目录。"""
        self.logger.debug("调用 LoginModule.close() 释放登录浏览器")
        self.loginHandler.close()
