"""
统一的项目路径管理。

同时兼容两种运行模式：
1. 开发模式：直接 ``python main.py`` 执行，项目根目录 = 本文件所在包的上一级目录
2. 发布模式：PyInstaller 打包后的 exe 双击执行，根目录 = exe 所在目录

所有可写文件（数据库、封面、缓存、设置）都放在根目录的 ``data/`` 下，
jmcomic 的配置文件 ``option.yml`` 放在根目录下，方便用户手动修改。
"""

from __future__ import annotations

import sys
from pathlib import Path

APP_NAME = "JM Downloader"
APP_VERSION = "1.0.0"


def get_app_dir() -> Path:
    """返回应用根目录（开发模式为项目根目录，打包后为 exe 所在目录）。"""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


APP_DIR: Path = get_app_dir()

# —— jmcomic 配置 ——
OPTION_YML: Path = APP_DIR / "option.yml"

# —— 应用自身数据（全部放在 data/ 下，删除 data/ 即可重置应用状态）——
DATA_DIR: Path = APP_DIR / "data"
DB_FILE: Path = DATA_DIR / "library.db"
COVERS_DIR: Path = DATA_DIR / "covers"            # 仓库封面缩略图
CACHE_DIR: Path = DATA_DIR / "cache"              # 软件自身缓存（搜索页封面等）
SEARCH_CACHE_DIR: Path = CACHE_DIR / "search"
SETTINGS_FILE: Path = DATA_DIR / "settings.json"
LOG_DIR: Path = DATA_DIR / "logs"


def ensure_dirs() -> None:
    """确保所有需要的目录都存在。启动时调用一次即可。"""
    for d in (DATA_DIR, COVERS_DIR, CACHE_DIR, SEARCH_CACHE_DIR, LOG_DIR):
        d.mkdir(parents=True, exist_ok=True)
