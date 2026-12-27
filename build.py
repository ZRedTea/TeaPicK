# build.py
import os
import shutil

import PyInstaller.__main__

# 清理之前的构建文件
if os.path.exists("build"):
    shutil.rmtree("build")
if os.path.exists("dist"):
    shutil.rmtree("dist")

# PyInstaller 配置
args = [
    "src/TeaPicK/application.py",  # 主程序入口
    "--name=TeaPicK",              # 可执行文件名
    "--paths=src",                 # 标准 src 包布局搜索路径
    "--icon=src/TeaPicK/web/assets/icon.ico",  # 可执行文件图标
    "--onefile",                   # 打包成单个文件
    "--console",                   # 开发调试保留控制台；正式 GUI 发布可切换为 --windowed
    # "--windowed",
    "--add-data", "src/TeaPicK/config;config",  # 默认配置文件
    "--add-data", "src/TeaPicK/web;web",        # 零构建 Web 前端资源
    "--hidden-import=bs4",
    "--hidden-import=colorlog",
    "--hidden-import=requests",
    "--hidden-import=selenium",
    "--hidden-import=webdriver_manager",
    "--hidden-import=webview",
    "--collect-all=webview",
    "--collect-all=selenium",
    "--collect-all=webdriver_manager",
    "--clean",                     # 清理临时文件
]

# 运行打包
PyInstaller.__main__.run(args)

print("打包完成！可执行文件在 dist/ 目录下")

# 复制配置文件到 dist 目录（运行时 PathUtil 优先读取可执行文件同级 config/）
config_src = "src/TeaPicK/config"
config_dst = "dist/config"
if os.path.exists(config_src):
    if os.path.exists(config_dst):
        shutil.rmtree(config_dst)
    shutil.copytree(config_src, config_dst)
    print("配置文件已复制到 dist/config/")
