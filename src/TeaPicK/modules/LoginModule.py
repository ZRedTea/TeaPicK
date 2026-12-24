import hashlib

from requests import Session
from src.TeaPicK.utils.ConfigUtil import ConfigUtil

from src.TeaPicK.managers.LogManager import LogManager

from src.TeaPicK.handlers.LoginHandler import LoginHandler

class LoginModule:
    """
    [模块类]
    实现模拟登录的模块类
    """
    def __init__(self, browser_type):
        self.logger = LogManager("登录模块")
        self.session = Session
        self.url = ConfigUtil.readConfigFile("websiteConfig.ini", "website")["loginurl"]

        self.loginHandler = LoginHandler(self.url, browser_type)

    def login(self, timeout=300, keep_open=None, wait_for_course_page=False):
        """
        实现模拟登录的方法
        :return: session
        """
        self.logger.info("正在准备模拟登录")
        self.logger.info("正在调用登录处理器")

        self.session = self.loginHandler.run(
            timeout=timeout,
            keep_open=keep_open,
            wait_for_course_page=wait_for_course_page,
        )

        self.logger.info("模拟登录完成")
        return self.session
