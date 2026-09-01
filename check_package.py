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
except ModuleNotFoundError:
    install_package("jmcomic")

try:
    import yaml
except ModuleNotFoundError:
    install_package("pyyaml")

