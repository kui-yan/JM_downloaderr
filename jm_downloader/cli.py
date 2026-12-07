"""
命令行工具（不开界面）：

    python -m jm_downloader.cli download JM1493634 [更多车牌号 ...]
    python -m jm_downloader.cli list
"""

from __future__ import annotations

import argparse
import logging
import sys
import time

from jm_downloader.paths import ensure_dirs


def _progress_text(p) -> str:
    return f"\r  图片 {p.done}/{p.total}（{p.percent}%）  章节 {p.photo_done}/{p.photo_total}" + " " * 8


def cmd_download(ids: list[str]) -> int:
    from jm_downloader.core import jm

    for raw in ids:
        album_id = jm.normalize_album_id(raw)
        if album_id is None:
            print(f"跳过无法识别的车牌号: {raw!r}")
            continue
        print(f"开始下载 JM{album_id}")
        start = time.time()
        try:
            album = jm.download_album(album_id, on_progress=lambda p: print(_progress_text(p), end="", flush=True))
        except jm.JmServiceError as e:
            print(f"\n下载失败: {e}")
            return 1
        print(f"\n完成: {album.name}  共 {album.page_count} 页，用时 {time.time() - start:.1f}s")
    return 0


def cmd_list() -> int:
    from jm_downloader.core import library

    albums = library.list_albums()
    if not albums:
        print("仓库是空的")
        return 0
    for a in albums:
        chapters = f"  {a.chapter_count} 章" if a.chapter_count > 1 else ""
        print(f"{a.jm_id:>12}  {a.page_count:>5} 页{chapters}  {a.name}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="jm_downloader", description="JM 本子下载器（命令行）")
    sub = parser.add_subparsers(dest="command", required=True)
    p_dl = sub.add_parser("download", help="下载本子")
    p_dl.add_argument("ids", nargs="+", help="车牌号，例如 JM1493634")
    sub.add_parser("list", help="列出仓库")
    args = parser.parse_args(argv)

    ensure_dirs()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    if args.command == "download":
        return cmd_download(args.ids)
    return cmd_list()


if __name__ == "__main__":
    sys.exit(main())
