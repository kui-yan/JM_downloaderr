"""导出功能：导出漫画架（名单 + 车牌号）、导出本子（.7z 压缩包）。"""

from __future__ import annotations

import csv
import json
import logging
import re
from pathlib import Path
from typing import Callable

from jm_downloader.core.library import Album

log = logging.getLogger("export")

ExportCallback = Callable[[str], None]   # 进度文本


class ExportError(Exception):
    pass


# ---------------- 导出漫画架 ----------------

def export_shelf(albums: list[Album], dest: Path) -> Path:
    """
    导出本子名单与车牌号（一一对应，不含封面）。

    按扩展名决定格式：.json / .csv / 其它（.txt，制表符分隔）。
    """
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    suffix = dest.suffix.lower()
    rows = [(a.id, a.jm_id, a.name) for a in albums]

    if suffix == ".json":
        payload = [{"id": i, "jm_id": j, "name": n} for i, j, n in rows]
        dest.write_text(json.dumps(payload, ensure_ascii=False, indent=2), "utf-8")
    elif suffix == ".csv":
        # 带 BOM，方便用 Excel 直接打开
        with open(dest, "w", encoding="utf-8-sig", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(["车牌号", "名字"])
            for _, jm_id, name in rows:
                writer.writerow([jm_id, name])
    else:
        lines = [f"{jm_id}\t{name}" for _, jm_id, name in rows]
        dest.write_text("\n".join(lines) + ("\n" if lines else ""), "utf-8")
    return dest


# ---------------- 导出本子（7z） ----------------

_INVALID_FS_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def safe_filename(name: str, fallback: str = "album") -> str:
    cleaned = _INVALID_FS_CHARS.sub("_", name).strip(" .")
    if not cleaned:
        cleaned = fallback
    return cleaned[:150]


def export_albums(albums: list[Album], base_dir: Path, out_dir: Path,
                   compress: bool = False, on_progress: ExportCallback | None = None,
                   should_cancel: Callable[[], bool] | None = None) -> list[Path]:
    """
    把每个本子打包成一个独立的 .7z 文件，输出到 out_dir。

    :param compress: True 使用 LZMA2 压缩（慢、体积略小）；
                     False 仅打包不压缩（很快，图片本身已是压缩格式，体积几乎一样）
    :returns: 成功生成的文件列表
    """
    import py7zr

    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    filters = ([{"id": py7zr.FILTER_LZMA2, "preset": 1}] if compress
               else [{"id": py7zr.FILTER_COPY}])

    produced: list[Path] = []
    used_names: set[str] = set()
    total = len(albums)
    for index, album in enumerate(albums, start=1):
        if should_cancel and should_cancel():
            break
        folder = album.album_dir(base_dir)
        if not folder.is_dir():
            log.warning("导出跳过（文件夹不存在）: %s", folder)
            continue

        stem = safe_filename(album.name, fallback=f"JM{album.id}")
        if stem in used_names:
            stem = f"{stem} (JM{album.id})"
        used_names.add(stem)
        target = out_dir / f"{stem}.7z"

        if on_progress:
            on_progress(f"({index}/{total}) {album.name}")
        tmp = target.with_suffix(".7z.tmp")
        try:
            with py7zr.SevenZipFile(tmp, mode="w", filters=filters) as archive:
                # 多章本子（旧规则下章节是平级文件夹）时把各章一起打进同一个包
                roots = _archive_roots(album, base_dir)
                for root in roots:
                    archive.writeall(root, arcname=root.name)
            tmp.replace(target)
            produced.append(target)
        except Exception as e:
            tmp.unlink(missing_ok=True)
            raise ExportError(f"导出「{album.name}」失败: {e}") from e
    return produced


def _archive_roots(album: Album, base_dir: Path) -> list[Path]:
    from jm_downloader.core.storage import album_root_dirs

    if album.dir in ("", "."):
        return [base_dir / rel for rel in album_root_dirs(album)]
    return [album.album_dir(base_dir)]
