import shutil
import sys
import tempfile
import time
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import requests
from requests.cookies import RequestsCookieJar
from selenium import webdriver
from selenium.common.exceptions import (
    NoSuchWindowException,
    TimeoutException,
    WebDriverException,
)
from selenium.webdriver.chrome.options import Options as ChromeOptions
from selenium.webdriver.chrome.service import Service as ChromeService
from selenium.webdriver.common.by import By
from selenium.webdriver.edge.options import Options as EdgeOptions
from selenium.webdriver.edge.service import Service as EdgeService
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait
from webdriver_manager.chrome import ChromeDriverManager
from webdriver_manager.microsoft import EdgeChromiumDriverManager

from src.TeaPicK.managers.LogManager import LogManager
from src.TeaPicK.utils.PathUtil import PathUtil

class LoginHandler:
    def __init__(self, login_url, browser_type="chrome"):
        self.logger = LogManager("登录处理")
        self.login_url = login_url
        self.browser_type = browser_type.lower()
        self.driver = None
        self.session = None
        self.user_data_dir = None
        self.detected_profile_id = None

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

    @staticmethod
    def extract_profile_id(url: str) -> str | None:
        """从选课页 URL 中解析 electionProfile.id 或 profileId。"""
        if not url:
            return None
        query = parse_qs(urlparse(url).query)
        for key in ("electionProfile.id", "profileId"):
            values = query.get(key)
            if values and values[0].strip():
                return values[0].strip()
        return None

    @staticmethod
    def _get_profile_root() -> Path:
        """获取浏览器隔离配置目录，兼容源码环境和打包环境。"""
        return PathUtil.get_profiles_dir()

    @staticmethod
    def _mask_value(value: str) -> str:
        """对敏感值做脱敏摘要，避免日志泄露完整会话凭证。"""
        if not value:
            return ""
        text = str(value)
        if len(text) <= 8:
            return f"<{len(text)} chars>"
        return f"{text[:4]}...{text[-4:]}({len(text)})"

    @staticmethod
    def _cleanup_stale_profiles(profile_root: Path) -> int:
        """尝试清理未被占用的历史临时浏览器配置目录，返回成功清理的数量。"""
        removed = 0
        for entry in profile_root.glob("TeaPicK-browser-*"):
            if entry.is_dir():
                try:
                    shutil.rmtree(entry)
                    removed += 1
                except OSError:
                    continue
        return removed

    def _add_isolated_profile(self, options):
        """为自动化浏览器创建独立配置，避免占用用户正在使用的浏览器配置。"""
        if self.user_data_dir is None:
            profile_root = self._get_profile_root()
            cleaned = self._cleanup_stale_profiles(profile_root)
            if cleaned > 0:
                self.logger.debug(f"已清理 {cleaned} 个历史临时浏览器配置目录: {profile_root}")
            self.user_data_dir = tempfile.mkdtemp(
                prefix="TeaPicK-browser-",
                dir=profile_root,
            )
            self.logger.debug(f"已创建隔离浏览器配置目录: {self.user_data_dir}")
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
            self.logger.debug("未找到本地 chromedriver.exe，回退到 webdriver-manager 自动获取")
            service = ChromeService(ChromeDriverManager().install())
        else:
            self.logger.debug(f"使用本地 Chrome 驱动: {driver_path}")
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
            self.logger.debug("未找到本地 msedgedriver.exe，回退到 webdriver-manager 自动获取")
            service = EdgeService(EdgeChromiumDriverManager().install())
        else:
            self.logger.debug(f"使用本地 Edge 驱动: {driver_path}")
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
            start = time.monotonic()
            self.logger.debug(f"等待登录跳转，初始URL: {initial_url}, timeout={timeout}s")

            # 等待URL发生变化（表示登录成功跳转）
            WebDriverWait(self.driver, timeout).until(
                lambda driver: driver.current_url != initial_url
            )

            elapsed_ms = int((time.monotonic() - start) * 1000)
            self.logger.debug(f"登录跳转完成: {initial_url} -> {self.driver.current_url} (耗时 {elapsed_ms}ms)")
            self.logger.info("检测到页面跳转，登录可能已完成！")
            return True

        except TimeoutException as e:
            msg = "等待登录超时，请重新尝试登录"
            self.logger.error(f"{msg}：{e}")
            raise RuntimeError(msg) from e
        except (NoSuchWindowException, WebDriverException) as e:
            msg = f"等待登录过程中浏览器异常或已关闭：{e}"
            self.logger.error(msg)
            raise RuntimeError(msg) from e
        except Exception as e:
            msg = f"等待登录失败：{e}"
            self.logger.error(msg)
            raise RuntimeError(msg) from e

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
        user_agent = self.driver.execute_script("return navigator.userAgent;")
        current_url = self.driver.current_url
        self.session.headers.update({
            "User-Agent": user_agent,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9",
            "Referer": current_url,
        })

        cookie_summary = ", ".join(
            f"{c['name']}={self._mask_value(c.get('value', ''))}@{c.get('domain', '')}"
            for c in selenium_cookies
        )
        self.logger.debug(
            f"已导出 {len(selenium_cookies)} 个 cookie: [{cookie_summary}]; "
            f"User-Agent={user_agent}; Referer={current_url}"
        )
        self.logger.info(f"成功导出cookies")
        return self.session

    def wait_for_course_selection_page(self, timeout=300):
        """等待用户手动进入最终的选课页面，以完成选课会话初始化。"""
        self.logger.info("请在浏览器中手动进入选课页面，程序会在页面打开后继续。")
        start = time.monotonic()
        last_logged_urls = None
        matched_url = None

        def find_course_selection_tab(driver):
            nonlocal last_logged_urls, matched_url
            handles = list(driver.window_handles)
            if not handles:
                raise NoSuchWindowException("所有浏览器窗口已关闭")
            try:
                original_handle = driver.current_window_handle
            except NoSuchWindowException:
                original_handle = None

            scanned_urls = []
            for handle in handles:
                try:
                    driver.switch_to.window(handle)
                    url = driver.current_url
                    scanned_urls.append(url)
                    if "stdElectCourse!defaultPage.action" in url:
                        matched_url = url
                        return True
                except NoSuchWindowException:
                    continue

            url_tuple = tuple(scanned_urls)
            if url_tuple != last_logged_urls:
                last_logged_urls = url_tuple
                self.logger.debug(f"扫描到 {len(scanned_urls)} 个标签页，尚未匹配选课页: {scanned_urls}")

            try:
                if original_handle and original_handle in driver.window_handles:
                    driver.switch_to.window(original_handle)
            except NoSuchWindowException:
                pass
            return False

        try:
            WebDriverWait(self.driver, timeout).until(
                find_course_selection_tab
            )
            elapsed_ms = int((time.monotonic() - start) * 1000)
            self.detected_profile_id = self.extract_profile_id(matched_url)
            self.logger.debug(
                f"命中选课页面 URL: {matched_url}, detected_profile_id={self.detected_profile_id} (耗时 {elapsed_ms}ms)"
            )
            self.logger.info("检测到选课页面，选课会话已初始化")
            return True
        except TimeoutException as error:
            msg = "等待进入选课页面超时，请重新尝试登录"
            self.logger.error(f"{msg}：{error}")
            raise RuntimeError(msg) from error
        except (NoSuchWindowException, WebDriverException) as error:
            msg = f"等待选课页面过程中浏览器异常或已关闭：{error}"
            self.logger.error(msg)
            raise RuntimeError(msg) from error
        except Exception as error:
            msg = f"等待选课页面出错：{error}"
            self.logger.error(msg)
            raise RuntimeError(msg) from error

    def run(self, timeout=300, keep_open=None, wait_for_course_page=False):
        """
        运行完整的登录和导出流程

        Args:
            timeout: 等待登录的超时时间（秒）

        Returns:
            requests.Session: 导出的Session对象
        """
        succeeded = False
        try:
            # 1. 设置浏览器驱动
            self.logger.info("正在设置浏览器驱动...")
            self.setup_driver()

            # 2. 打开登录页面
            self.logger.info(f"正在打开登录页面: {self.login_url}")
            self.driver.get(self.login_url)

            # 3. 等待用户手动登录
            self.wait_for_login(timeout)

            # 4. 等待用户进入选课页面（GUI 流程使用）
            if wait_for_course_page:
                self.wait_for_course_selection_page(timeout)

            # 5. 导出Session
            self.logger.info("正在导出Session...")
            session = self.export_session()
            succeeded = True
            return session

        except RuntimeError:
            raise
        except Exception as e:
            msg = f"模拟登录失败：{e}"
            self.logger.error(msg)
            raise RuntimeError(msg) from e
        finally:
            if not succeeded:
                self.close()
            elif self.driver:
                if keep_open is None:
                    keep_open = input("\n是否保持浏览器窗口打开？(y/n): ").lower() == 'y'
                if not keep_open:
                    self.close()

    def close(self):
        """关闭浏览器并清理临时配置目录（幂等）。"""
        driver = self.driver
        profile_dir = self.user_data_dir
        self.driver = None
        self.logger.debug(f"准备关闭浏览器资源: has_driver={driver is not None}, user_data_dir={profile_dir}")
        if driver is not None:
            try:
                driver.quit()
                self.logger.info("浏览器已关闭")
            except Exception as error:
                self.logger.warn(f"关闭浏览器时出现异常：{error}")
        self._cleanup_profile()
        if profile_dir:
            self.logger.debug(f"已尝试清理临时配置目录: {profile_dir}")

