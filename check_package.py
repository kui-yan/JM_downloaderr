import subprocess
import sys


def check_lib(import_name):
    try:
        __import__(import_name)
        return True
    except ImportError:
        return False


def install_package(package_name):
    subprocess.check_call([sys.executable, "-m", "pip", "install", package_name])


try:
    import jmcomic
    print("依赖条件已满足，可以使用了")
except ModuleNotFoundError:
    install_package("jmcomic")
    print("已经安装好了，可以使用这个功能了")

try:
    import yaml
    print("依赖条件已满足，可以使用了")
except ModuleNotFoundError:
    install_package("pyyaml")
    print("已经安装好了，可以使用这个功能了")

