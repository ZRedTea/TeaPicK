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
    SessionNotCreatedException,
    TimeoutException,
    UnexpectedAlertPresentException,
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

from TeaPicK.managers.LogManager import LogManager
from TeaPicK.utils.PathUtil import PathUtil

class LoginHandler:
    def __init__(self, login_url, browser_type="chrome", progress_callback=None):
        self.logger = LogManager("登录处理")
        self.login_url = login_url
        self.browser_type = browser_type.lower()
        self.driver = None
        self.session = None
        self.user_data_dir = None
        self.detected_profile_id = None
        self.progress_callback = progress_callback

    def _notify_progress(self, percent: int | None, label: str, status: str = "running", detail: str = "") -> None:
        if self.progress_callback is None:
            return
        try:
            self.progress_callback(percent, label, status, detail)
        except Exception:
            pass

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
    def _summarize_webdriver_error(error: Exception) -> str:
        """提取单行简明异常摘要，完整 Stacktrace 仅写入 DEBUG 日志。"""
        raw = getattr(error, "msg", None) or str(error)
        raw_lower = raw.lower()
        closed_markers = (
            "invalid session id",
            "browser has closed",
            "target window already closed",
            "no such window",
            "not connected to devtools",
            "window was already closed",
        )
        if any(marker in raw_lower for marker in closed_markers):
            return "浏览器窗口已关闭"

        cleaned = raw
        for sep in ("Stacktrace:", "; For documentation on this error"):
            if sep in cleaned:
                cleaned = cleaned.split(sep, 1)[0]
        first_line = next((line.strip() for line in cleaned.splitlines() if line.strip()), "")
        if not first_line:
            return "未知浏览器异常"
        if len(first_line) > 160:
            return first_line[:157] + "..."
        return first_line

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

    def _create_driver(
        self,
        browser_name: str,
        driver_filename: str,
        options,
        driver_cls,
        service_cls,
        wdm_manager_cls,
    ):
        """优先使用本地驱动；缺失或版本不匹配时自动回退至 Selenium Manager 与 webdriver-manager。"""
        driver_path = self._find_local_driver(driver_filename)
        if driver_path is not None:
            self.logger.debug(f"使用本地 {browser_name} 驱动: {driver_path}")
            try:
                return driver_cls(service=service_cls(executable_path=driver_path), options=options)
            except (SessionNotCreatedException, WebDriverException) as local_err:
                self.logger.warn(f"本地 {browser_name} 驱动启动失败或版本不匹配，正在自动获取新版驱动")
                self.logger.debug(f"本地驱动失败详情 ({driver_path}): {local_err}")
        else:
            self.logger.debug(f"未找到本地 {driver_filename}，准备自动获取匹配版本驱动")

        self.logger.info(f"正在自动获取匹配版本的 {browser_name} 驱动...")
        self._notify_progress(25, f"正在自动获取匹配版本的 {browser_name} 驱动...", "running")
        try:
            driver = driver_cls(options=options)
            self.logger.debug(f"已通过 Selenium Manager 启动 {browser_name} 驱动")
            self._notify_progress(100, f"{browser_name} 驱动已自动匹配并就绪", "done")
            return driver
        except Exception as sm_err:
            self.logger.warn(f"Selenium Manager 获取 {browser_name} 驱动失败，尝试回退到 webdriver-manager")
            self.logger.debug(f"Selenium Manager 失败详情: {sm_err}")

        self._notify_progress(60, f"正在通过 webdriver-manager 下载匹配版本 {browser_name} 驱动...", "running")
        try:
            installed_path = wdm_manager_cls().install()
            self.logger.debug(f"webdriver-manager 已下载 {browser_name} 驱动: {installed_path}")
            driver = driver_cls(service=service_cls(executable_path=installed_path), options=options)
            self._notify_progress(100, f"{browser_name} 驱动已下载并就绪", "done")
            return driver
        except Exception as wdm_err:
            self._notify_progress(
                100,
                f"{browser_name} 驱动获取失败",
                "error",
                self._summarize_webdriver_error(wdm_err),
            )
            raise

    def _setup_chrome_driver(self):
        """设置Chrome浏览器驱动"""
        options = ChromeOptions()

        # 添加一些常用选项
        options.add_argument('--no-sandbox')
        options.add_argument('--disable-dev-shm-usage')
        options.add_argument('--disable-blink-features=AutomationControlled')
        options.add_experimental_option("excludeSwitches", ["enable-automation"])
        options.add_experimental_option('useAutomationExtension', False)
        options.add_experimental_option("detach", True)
        options.set_capability("unhandledPromptBehavior", "ignore")
        self._add_isolated_profile(options)

        self.driver = self._create_driver(
            browser_name="Chrome",
            driver_filename="chromedriver.exe",
            options=options,
            driver_cls=webdriver.Chrome,
            service_cls=ChromeService,
            wdm_manager_cls=ChromeDriverManager,
        )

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
        options.add_experimental_option("detach", True)
        options.set_capability("unhandledPromptBehavior", "ignore")
        self._add_isolated_profile(options)

        self.driver = self._create_driver(
            browser_name="Edge",
            driver_filename="msedgedriver.exe",
            options=options,
            driver_cls=webdriver.Edge,
            service_cls=EdgeService,
            wdm_manager_cls=EdgeChromiumDriverManager,
        )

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

            # 等待URL发生变化（表示登录成功跳转）；忽略登录过程中的 JS alert 弹窗
            last_alert_text = None

            def has_url_changed(driver):
                nonlocal last_alert_text
                try:
                    return driver.current_url != initial_url
                except UnexpectedAlertPresentException as alert_err:
                    alert_text = getattr(alert_err, "alert_text", None) or str(alert_err)
                    if alert_text != last_alert_text:
                        last_alert_text = alert_text
                        self.logger.debug(f"检测到网页弹窗，继续等待用户处理并登录: {alert_text}")
                    return False

            WebDriverWait(self.driver, timeout).until(has_url_changed)

            elapsed_ms = int((time.monotonic() - start) * 1000)
            self.logger.debug(f"登录跳转完成: {initial_url} -> {self.driver.current_url} (耗时 {elapsed_ms}ms)")
            self.logger.info("检测到页面跳转，登录可能已完成！")
            return True

        except TimeoutException as e:
            msg = "等待登录超时，请重新尝试登录"
            self.logger.error(msg)
            self.logger.debug(f"详细异常堆栈: {e}")
            raise RuntimeError(msg) from e
        except (NoSuchWindowException, WebDriverException) as e:
            summary = self._summarize_webdriver_error(e)
            msg = f"等待登录过程中浏览器异常或已关闭：{summary}"
            self.logger.error(msg)
            self.logger.debug(f"详细异常堆栈: {e}")
            raise RuntimeError(msg) from e
        except Exception as e:
            summary = self._summarize_webdriver_error(e)
            msg = f"等待登录失败：{summary}"
            self.logger.error(msg)
            self.logger.debug(f"详细异常堆栈: {e}")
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
        last_alert_text = None
        matched_url = None

        def find_course_selection_tab(driver):
            nonlocal last_logged_urls, last_alert_text, matched_url
            try:
                handles = list(driver.window_handles)
            except UnexpectedAlertPresentException as alert_err:
                alert_text = getattr(alert_err, "alert_text", None) or str(alert_err)
                if alert_text != last_alert_text:
                    last_alert_text = alert_text
                    self.logger.debug(f"等待选课页时检测到网页弹窗，继续等待: {alert_text}")
                return False

            if not handles:
                raise NoSuchWindowException("所有浏览器窗口已关闭")
            try:
                original_handle = driver.current_window_handle
            except (NoSuchWindowException, UnexpectedAlertPresentException):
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
                except UnexpectedAlertPresentException as alert_err:
                    alert_text = getattr(alert_err, "alert_text", None) or str(alert_err)
                    if alert_text != last_alert_text:
                        last_alert_text = alert_text
                        self.logger.debug(f"扫描标签页时检测到网页弹窗，继续等待: {alert_text}")
                    return False

            url_tuple = tuple(scanned_urls)
            if url_tuple != last_logged_urls:
                last_logged_urls = url_tuple
                self.logger.debug(f"扫描到 {len(scanned_urls)} 个标签页，尚未匹配选课页: {scanned_urls}")

            try:
                if original_handle and original_handle in driver.window_handles:
                    driver.switch_to.window(original_handle)
            except (NoSuchWindowException, UnexpectedAlertPresentException):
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
            self.logger.error(msg)
            self.logger.debug(f"详细异常堆栈: {error}")
            raise RuntimeError(msg) from error
        except (NoSuchWindowException, WebDriverException) as error:
            summary = self._summarize_webdriver_error(error)
            msg = f"等待选课页面过程中浏览器异常或已关闭：{summary}"
            self.logger.error(msg)
            self.logger.debug(f"详细异常堆栈: {error}")
            raise RuntimeError(msg) from error
        except Exception as error:
            summary = self._summarize_webdriver_error(error)
            msg = f"等待选课页面出错：{summary}"
            self.logger.error(msg)
            self.logger.debug(f"详细异常堆栈: {error}")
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
            summary = self._summarize_webdriver_error(e)
            msg = f"模拟登录失败：{summary}"
            self.logger.error(msg)
            self.logger.debug(f"详细异常堆栈: {e}")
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

