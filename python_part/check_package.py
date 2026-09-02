import subprocess
import sys


def check_lib(import_name):
    try:
        __import__(import_name)
        return True
    except ImportError:
        return False


def install_package(package_name):
    try:
        subprocess.check_call([sys.executable, "-m", "pip", "install", package_name])
    except subprocess.CalledProcessError:
        print(f"❌ 安装 {package_name} 失败，请检查网络或手动安装。")
        sys.exit(1)


try:
    import jmcomic
except ModuleNotFoundError:
    install_package("jmcomic")

try:
    import yaml
except ModuleNotFoundError:
    install_package("pyyaml")

