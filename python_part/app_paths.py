"""
统一的项目路径管理。
同时兼容两种运行模式：
1. 开发模式：直接 python xxx.py 执行
2. 发布模式：PyInstaller 打包后的 exe 双击执行
路径永远基于 脚本 / exe 所在的目录，避免"双击启动目录不同导致找不到文件"的坑。
"""

import sys
from pathlib import Path


def get_app_dir() -> Path:
    # PyInstaller 会把 sys.frozen 设为 True，sys.executable 指向生成的 exe
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    # 开发模式：以本文件（app_paths.py）所在目录作为 app 根目录
    return Path(__file__).resolve().parent


APP_DIR: Path = get_app_dir()

# —— 项目中所有需要读写的外部文件都在这里集中声明 ——

DB_FILE: Path = APP_DIR / "library.db"                 # SQLite 数据库文件
OPTION_YML: Path = APP_DIR / "option.yml"              # jmcomic 配置文件
COVER_DIR: Path = APP_DIR / "covers"                   # 封面图片保存目录


def ensure_dirs() -> None:
    """确保所有需要的目录都存在。启动时调一次即可。"""
    COVER_DIR.mkdir(parents=True, exist_ok=True)
