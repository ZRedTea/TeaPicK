import sys
from pathlib import Path

if __package__ in (None, ""):
    _src_root = str(Path(__file__).resolve().parents[1])
    if _src_root not in sys.path:
        sys.path.insert(0, _src_root)

from TeaPicK.managers.LogManager import LogManager
from TeaPicK.utils.ConfigUtil import ConfigUtil


def _prompt_interval(logger, min_interval: float = 0.5, default_interval: float = 0.5) -> float:
    """安全读取用户输入的抢课间隔，避免非法输入导致崩溃。"""
    while True:
        raw = input(
            f"请输入一个抢课间隔(秒，回车默认{default_interval}s，若小于{min_interval}s则自动设为{min_interval}s): "
        ).strip()
        if raw == "":
            logger.debug(f"抢课间隔使用默认值: {default_interval}s")
            return max(min_interval, default_interval)
        try:
            value = float(raw)
        except ValueError:
            logger.warn(f"无效的抢课间隔输入: {raw!r}，请输入数字")
            continue
        effective = max(min_interval, value)
        logger.debug(f"抢课间隔配置: raw_input={value}, effective_interval={effective}")
        return effective


def run():
    from TeaPicK.modules.CourseModule import CourseModule
    from TeaPicK.modules.LoginModule import LoginModule
    from TeaPicK.modules.SelectModule import SelectModule

    logger = LogManager("中央控件")

    try:
        logger.info("正在准备模拟登录")
        userInput = input("请选择使用Chrome或是Edge(输入1选择Chrome, 2选择Edge):").strip()
        if userInput == "1":
            browser_type = "chrome"
        else:
            browser_type = "edge"
        logger.debug(f"用户选择浏览器: raw_input={userInput!r}, browser_type={browser_type}")
        LoginModuleObject = LoginModule(browser_type)
        try:
            session = LoginModuleObject.login(wait_for_course_page=True)
        except Exception as error:
            logger.error(f"模拟登录失败: {error}")
            return
        if session is None:
            logger.error("模拟登录未获得有效会话")
            return
        logger.info("模拟登录完成")
        logger.debug("登录阶段结束，进入课程获取阶段")

        logger.info("正在准备获取课程序号")
        CourseModuleObject = CourseModule(session)
        try:
            courseList = CourseModuleObject.getCourseList()
        except Exception as error:
            logger.error(f"获取课程序号失败: {error}")
            return
        logger.info("课程序号获取完成")
        logger.debug(f"课程获取阶段结束，共返回 {len(courseList)} 门课程")

        effective_interval = _prompt_interval(logger)
        SelectModuleObject = SelectModule(session, courseList, effective_interval)
        SelectModuleObject.selectStart()
        logger.debug("抢课阶段结束")
    except KeyboardInterrupt:
        logger.warn("用户中断执行，程序已退出")


def main(argv: list[str] | None = None) -> None:
    """TeaPicK 主入口：默认启动图形控制台，传入 --cli 使用命令行模式。"""
    args = sys.argv[1:] if argv is None else list(argv)
    ConfigUtil.check_and_create_default_configs()
    if "--cli" in args:
        run()
        return

    from TeaPicK import __codename__, __version__
    from TeaPicK.ui.app import run_gui
    from TeaPicK.ui.startup_progress import StartupProgress

    logger = LogManager("桌面启动")
    logger.info(f"正在启动 TeaPicK {__version__} ({__codename__}) 图形界面")
    try:
        sys.stderr.flush()
        sys.stdout.flush()
    except Exception:
        pass

    progress = StartupProgress(enabled=True)
    progress.update(15, "配置文件就绪，准备启动桌面控制台...")

    code = run_gui(progress=progress)
    if code == 2:
        progress.fail("WebView2 不可用，已切换命令行模式")
        logger = LogManager("中央控件")
        logger.warn("已自动回退到命令行模式")
        run()


if __name__ == '__main__':
    main()