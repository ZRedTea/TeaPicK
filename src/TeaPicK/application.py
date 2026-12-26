import time

from src.TeaPicK.utils.SessionUtil import SessionUtil

from modules.SelectModule import SelectModule
from modules.LoginModule import LoginModule
from modules.CourseModule import CourseModule

from managers.LogManager import LogManager
from utils.ConfigUtil import ConfigUtil

def run():
    logger = LogManager("中央控件")

    logger.info("正在准备模拟登录")
    userInput = input("请选择使用Chrome或是Edge(输入1选择Chrome, 2选择Edge):")
    if userInput == "1":
        browser_type = "chrome"
    else:
        browser_type = "edge"
    logger.debug(f"用户选择浏览器: raw_input={userInput!r}, browser_type={browser_type}")
    LoginModuleObject = LoginModule(browser_type)
    try:
        session = LoginModuleObject.login()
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
    courseList = CourseModuleObject.getCourseList()
    logger.info("课程序号获取完成")
    logger.debug(f"课程获取阶段结束，共返回 {len(courseList)} 门课程")

    userInput = float(input("请输入一个抢课间隔(若输入过小则默认为0.5s):"))
    effective_interval = max(0.5, userInput)
    logger.debug(f"抢课间隔配置: raw_input={userInput}, effective_interval={effective_interval}")
    SelectModuleObject = SelectModule(session, courseList, effective_interval)
    SelectModuleObject.selectStart()
    logger.debug("抢课阶段结束")

if __name__ == '__main__':
    ConfigUtil.check_and_create_default_configs()
    run()