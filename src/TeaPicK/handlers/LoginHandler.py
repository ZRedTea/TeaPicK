import time
from webbrowser import Chrome

from requests.cookies import RequestsCookieJar
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC

from webdriver_manager.chrome import ChromeDriverManager
from selenium.webdriver.chrome.service import Service as ChromeService
from selenium.webdriver.chrome.options import Options as ChromeOptions

from webdriver_manager.microsoft import EdgeChromiumDriverManager
from selenium.webdriver.edge.service import Service as EdgeService
from selenium.webdriver.edge.options import Options as EdgeOptions

import requests
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

from src.TeaPicK.managers.LogManager import LogManager

class LoginHandler:
    def __init__(self, login_url, browser_type="chrome"):
        self.logger = LogManager("登录处理")
        self.login_url = login_url
        self.browser_type = browser_type.lower()
        self.driver = None
        self.session = None
        self.user_data_dir = None

        self.path = os.path.dirname(sys.executable)

    @staticmethod
    def _find_local_driver(driver_name):
        """查找开发环境和打包环境中的本地浏览器驱动。"""
        candidates = [
            Path.cwd() / driver_name,
            Path(__file__).resolve().parents[1] / driver_name,
            Path(sys.executable).resolve().parent / driver_name,
        ]
        if hasattr(sys, "_MEIPASS"):
            candidates.append(Path(sys._MEIPASS) / driver_name)

        for candidate in candidates:
            if candidate.is_file():
                return str(candidate)
        return None

    def setup_driver(self):
        if self.browser_type == "chrome":
            self._setup_chrome_driver()
        elif self.browser_type == "edge":
            self._setup_edge_driver()
        else:
            raise ValueError(f"不支持的浏览器类型: {self.browser_type}")

    def _add_isolated_profile(self, options):
        """为自动化浏览器创建独立配置，避免占用用户正在使用的浏览器配置。"""
        if self.user_data_dir is None:
            profile_root = Path(__file__).resolve().parents[1] / "browser-profiles"
            profile_root.mkdir(exist_ok=True)
            self.user_data_dir = tempfile.mkdtemp(
                prefix="TeaPicK-browser-",
                dir=profile_root,
            )
        options.add_argument(f"--user-data-dir={self.user_data_dir}")

    def _cleanup_profile(self):
        if self.user_data_dir:
            shutil.rmtree(self.user_data_dir, ignore_errors=True)
            self.user_data_dir = None

    def _setup_chrome_driver(self):
        """设置Chrome浏览器驱动"""
        options = ChromeOptions()

        # 添加一些常用选项
        options.add_argument('--no-sandbox')
        options.add_argument('--disable-dev-shm-usage')
        options.add_argument('--disable-blink-features=AutomationControlled')
        options.add_experimental_option("excludeSwitches", ["enable-automation"])
        options.add_experimental_option('useAutomationExtension', False)
        self._add_isolated_profile(options)

        # 使用webdriver-manager自动管理驱动
        driver_path = self._find_local_driver("chromedriver.exe")
        if driver_path is None:
            service = ChromeService(ChromeDriverManager().install())
        else:
            service = ChromeService(executable_path=driver_path)
        self.driver = webdriver.Chrome(service=service, options=options)

        # 修改webdriver属性，避免被检测
        self.driver.execute_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")

        self.logger.info("Chrome浏览器驱动已设置")

    def _setup_edge_driver(self):
        """设置Edge浏览器驱动"""
        options = EdgeOptions()

        # 添加一些常用选项
        options.add_argument('--no-sandbox')
        options.add_argument('--disable-dev-shm-usage')
        options.add_argument('--disable-blink-features=AutomationControlled')
        options.add_experimental_option("excludeSwitches", ["enable-automation"])
        options.add_experimental_option('useAutomationExtension', False)
        self._add_isolated_profile(options)

        # 使用webdriver-manager自动管理驱动
        driver_path = self._find_local_driver("msedgedriver.exe")
        if driver_path is None:
            service = EdgeService(EdgeChromiumDriverManager().install())
        else:
            service = EdgeService(executable_path=driver_path)
        self.driver = webdriver.Edge(service=service, options=options)

        # 修改webdriver属性，避免被检测
        self.driver.execute_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")

        self.logger.info("Edge浏览器驱动已设置")

    def wait_for_login(self, timeout=300):
        """
        等待用户手动登录

        Args:
            timeout: 超时时间（秒），默认5分钟

        Returns:
            bool: 是否成功等待用户登录
        """

        self.logger.info("请在打开的网页中登录网站")
        self.logger.info("脚本会自动捕捉你的COOKIES")
        self.logger.info("登录后请打开一次选课界面")

        try:
            # 等待页面加载完成
            WebDriverWait(self.driver, 30).until(
                EC.presence_of_element_located((By.TAG_NAME, "body"))
            )

            # 获取当前URL，用于判断是否已跳转
            initial_url = self.driver.current_url

            # 等待URL发生变化（表示登录成功跳转）
            WebDriverWait(self.driver, timeout).until(
                lambda driver: driver.current_url != initial_url
            )

            self.logger.info("检测到页面跳转，登录可能已完成！")
            return True

        except Exception as e:
            print(f"等待登录超时或出错: {e}")
            return False

    def export_session(self):
        """
        将浏览器cookies导出为requests.Session对象

        Returns:
            requests.Session: 包含登录会话的requests Session对象
        """
        if not self.driver:
            raise RuntimeError("浏览器未启动，请先调用setup_driver()")

        # 创建新的requests Session
        self.session = requests.Session()

        # 获取浏览器中的所有cookies
        selenium_cookies = self.driver.get_cookies()
        # print(selenium_cookies)

        jar = RequestsCookieJar()
        for cookie in selenium_cookies:
            jar.set(
                cookie["name"],
                cookie["value"],
                domain=cookie.get("domain") or None,
                path=cookie.get("path") or "/",
                secure=cookie.get("secure", False),
                expires=cookie.get("expiry"),
            )
        self.session.cookies = jar
        self.session.headers.update({
            "User-Agent": self.driver.execute_script("return navigator.userAgent;"),
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9",
            "Referer": self.driver.current_url,
        })

        self.logger.info(f"成功导出cookies")
        return self.session

    def wait_for_course_selection_page(self, timeout=300):
        """等待用户手动进入最终的选课页面，以完成选课会话初始化。"""
        self.logger.info("请在浏览器中手动进入选课页面，程序会在页面打开后继续。")

        def find_course_selection_tab(driver):
            original_handle = driver.current_window_handle
            for handle in driver.window_handles:
                driver.switch_to.window(handle)
                if "stdElectCourse!defaultPage.action" in driver.current_url:
                    return True
            driver.switch_to.window(original_handle)
            return False

        try:
            WebDriverWait(self.driver, timeout).until(
                find_course_selection_tab
            )
            self.logger.info("检测到选课页面，选课会话已初始化")
            return True
        except Exception as error:
            self.logger.error(f"等待选课页面超时或出错：{error}")
            return False

    def run(self, timeout=300, keep_open=None, wait_for_course_page=False):
        """
        运行完整的登录和导出流程

        Args:
            timeout: 等待登录的超时时间（秒）

        Returns:
            requests.Session: 导出的Session对象，失败时返回None
        """
        try:
            # 1. 设置浏览器驱动
            self.logger.info("正在设置浏览器驱动...")
            self.setup_driver()

            # 2. 打开登录页面
            self.logger.info(f"正在打开登录页面: {self.login_url}")
            self.driver.get(self.login_url)

            # 3. 等待用户手动登录
            if not self.wait_for_login(timeout):
                print("等待登录超时，程序退出")
                return None

            # 4. 等待用户进入选课页面（GUI 流程使用）
            if wait_for_course_page and not self.wait_for_course_selection_page(timeout):
                return None

            # 5. 导出Session
            self.logger.info("正在导出Session...")
            session = self.export_session()

            return session

        except Exception as e:
            print(f"运行过程中出错: {e}")
            return None
        finally:
            if self.driver:
                if keep_open is None:
                    keep_open = input("\n是否保持浏览器窗口打开？(y/n): ").lower() == 'y'
                if not keep_open:
                    self.driver.quit()
                    self._cleanup_profile()
                    self.logger.info("浏览器已关闭")

    def close(self):
        """关闭浏览器"""
        if self.driver:
            self.driver.quit()
        self._cleanup_profile()
        print("浏览器已关闭")

