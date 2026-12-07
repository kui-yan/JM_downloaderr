"""
JM Downloader 启动入口。

    python main.py              启动图形界面
    python -m jm_downloader.cli 下载 / 列出仓库（命令行）

首次运行请先安装依赖：
    pip install -r requirements.txt
"""

from __future__ import annotations

import sys


def main() -> int:
    try:
        from jm_downloader.gui.app import run
    except ImportError as e:
        print("缺少依赖，请先执行: pip install -r requirements.txt")
        print(f"详细信息: {e}")
        return 1
    return run()


if __name__ == "__main__":
    sys.exit(main())
