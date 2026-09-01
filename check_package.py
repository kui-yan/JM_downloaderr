import subprocess
import sys
import jmcomic
import os
import yaml
from pathlib import Path

def check_lib(import_name):
    try:
        __import__(import_name)
        return True
    except ImportError:
        return False


def install_package(package_name):
    subprocess.check_call([sys.executable, "-m", "pip", "install", package_name])


if check_lib("jmcomic"):
    print("依赖条件已满足，可以使用了")
else:
    install_package("jmcomic")
    print("已经安装好了，可以使用这个功能了")

