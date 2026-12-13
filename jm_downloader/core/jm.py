"""
jmcomic（下载逻辑）封装层。

职责：
1. 注册自定义的文件夹规则字段 ``Pchapter``，让多章本子的每一章各有一个子文件夹；
2. 按车牌号查询本子信息，并只下载第一页图片（供搜索页做封面缓存）；
3. 下载整本，向外界回报进度，并支持取消；
4. 下载完成后生成本子文件夹结构信息与封面缩略图，交给仓库入库。

这一层不依赖任何界面代码，可以单独用脚本调用测试。
"""

from __future__ import annotations

import logging
import re
import tempfile
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import jmcomic
from jmcomic import DownloadControl, JmDownloader, JmModuleConfig

from jm_downloader.core import library
from jm_downloader.core.files import list_images, make_thumbnail
from jm_downloader.core.settings import get_download_dir
from jm_downloader.paths import COVERS_DIR, OPTION_YML

log = logging.getLogger("jm")

ProgressCallback = Callable[["DownloadProgress"], None]

_ID_RE = re.compile(r"\d+")

MAX_ATTEMPTS = 3   # 网络抖动导致部分图片失败时，自动重试的轮数（已下载的图片会被跳过）


class JmServiceError(Exception):
    """把 jmcomic 的各种异常转换成适合直接展示给用户的错误。"""


@dataclass
class AlbumMeta:
    """从网站查询到的本子信息（不涉及本地文件）。"""
    album_id: str
    name: str      # 本子文件夹名（与下载后的文件夹名一致）
    title: str     # 网站原始标题
    chapter_count: int = 1
    page_count: int = 0


@dataclass
class DownloadProgress:
    done: int = 0          # 已下载图片数
    total: int = 0         # 图片总数（章节信息全部拿到前可能逐步增大）
    photo_done: int = 0    # 已完成章节数
    photo_total: int = 0   # 章节总数
    attempt: int = 1       # 第几轮尝试（>1 表示正在自动重试）
    retrying: bool = False # 为 True 表示这一轮有图片失败、准备重试

    @property
    def percent(self) -> int:
        if self.total <= 0:
            return 0
        return min(100, round(self.done * 100 / self.total))


# ---------------- 车牌号解析 ----------------

def normalize_album_id(text: str) -> str | None:
    """把 'JM1493634' / '1493634' / ' jm1493634 ' 统一成 '1493634'；不合法返回 None。"""
    digits = _ID_RE.findall(text or "")
    if len(digits) != 1:
        return None
    album_id = digits[0].lstrip("0")
    return album_id or None


def extract_album_ids(text: str) -> list[str]:
    """从一段文本里提取所有车牌号（支持空格、逗号、换行分隔），去重且保持顺序。"""
    ids: list[str] = []
    for token in re.split(r"[\s,，;；、]+", text or ""):
        album_id = normalize_album_id(token)
        if album_id and album_id not in ids:
            ids.append(album_id)
    return ids


# ---------------- 文件夹规则：自定义字段 Pchapter ----------------

def _chapter_dirname(photo) -> str:
    """
    dir_rule 里的 Pchapter 字段：
    单章本子返回空串（图片直接放在本子文件夹里，与原来的目录结构一致）；
    多章本子返回「第N话 章节名」，每一章一个子文件夹。
    """
    album = photo.from_album
    if album is None or len(album.episode_list) <= 1:
        return ""
    title = ""
    for episode in album.episode_list:
        # ('212214', '81', '94 突然打來', '2020-08-29')
        if len(episode) >= 3 and int(episode[1]) == photo.album_index:
            title = str(episode[2])
            break
    return jmcomic.fix_windir_name(f"第{photo.album_index}话 {title}").strip()


def register_dir_fields() -> None:
    JmModuleConfig.PFIELD_ADVICE["chapter"] = _chapter_dirname


register_dir_fields()


# ---------------- jmcomic 日志重定向到文件 ----------------

def _jm_log_to_file(topic, msg, e=None):
    if isinstance(msg, BaseException):
        e = msg
        msg = str(msg)
    if e is not None:
        log.debug("[jm:%s] %s\n%s", topic, msg, e)
    else:
        log.debug("[jm:%s] %s", topic, msg)


def _install_jm_logging() -> None:
    if getattr(JmModuleConfig, "EXECUTOR_LOG", None) is not _jm_log_to_file:
        JmModuleConfig.EXECUTOR_LOG = _jm_log_to_file


_install_jm_logging()


# ---------------- option / client ----------------

def build_option() -> "jmcomic.JmOption":
    """读取 option.yml 生成下载配置（每次都重新读取，保证修改下载位置后立即生效）。"""
    if not OPTION_YML.is_file():
        from jm_downloader.option_template import ensure_option_file
        ensure_option_file()
    register_dir_fields()
    option = jmcomic.create_option_by_file(str(OPTION_YML))
    # option.yml 里的 base_dir 可能是相对路径（默认 downloads）。jmcomic 会按
    # 当前工作目录把它变成绝对路径，这里统一覆盖成「相对项目根目录」解析后的
    # 绝对路径，保证无论从哪个目录启动，下载都落在项目文件夹里。
    option.dir_rule.base_dir = str(get_download_dir())
    return option


def _new_client(option):
    return option.new_jm_client()


def _friendly_error(e: BaseException) -> str:
    text = str(e).strip()
    msg = text.splitlines()[0] if text else type(e).__name__
    return msg[:160]


# ---------------- 查询元信息 / 下载第一页 ----------------

def _sanitize_name(name: str) -> str:
    """与 jmcomic 生成文件夹名的方式保持一致。"""
    return jmcomic.fix_windir_name(str(name or "").strip()).strip()


def _meta_from_album(album, album_id: str) -> AlbumMeta:
    return AlbumMeta(
        album_id=str(album_id),
        name=_sanitize_name(album.name) or str(album_id),
        title=str(album.name),
        chapter_count=max(1, len(album)),
        page_count=int(album.page_count or 0),
    )


def fetch_first_page(client, album, dest: Path) -> bool:
    """通过下载逻辑下载本子的第一页图片到 dest；失败返回 False。"""
    photo = album[0]
    client.check_photo(photo)
    if len(photo) == 0:
        return False
    image = photo[0]
    dest.parent.mkdir(parents=True, exist_ok=True)
    client.download_by_image_detail(image, str(dest), decode_image=True)
    return dest.is_file()


def fetch_album_meta(album_id: str) -> AlbumMeta:
    """只查询本子信息（名字、章节数），不下载任何图片。"""
    option = build_option()
    client = _new_client(option)
    album = client.get_album_detail(album_id)
    return _meta_from_album(album, album_id)


def search_album(album_id: str) -> "object":
    """搜索页使用：查询本子名 + 下载第一页做封面，写入搜索缓存并返回缓存条目。"""
    from jm_downloader.core import search_cache

    option = build_option()
    client = _new_client(option)
    album = client.get_album_detail(album_id)
    meta = _meta_from_album(album, album_id)

    try:
        with tempfile.TemporaryDirectory(prefix="jm_cover_") as tmp:
            cover_src = Path(tmp) / "cover.png"
            ok = fetch_first_page(client, album, cover_src)
            return search_cache.put(
                album_id, meta.name, meta.title, cover_src if ok else None,
                chapter_count=meta.chapter_count, page_count=meta.page_count,
            )
    except Exception as e:  # 封面失败不影响搜索结果，只缓存文字
        log.warning("下载封面失败 [%s]: %s", album_id, e)
        return search_cache.put(
            album_id, meta.name, meta.title, None,
            chapter_count=meta.chapter_count, page_count=meta.page_count,
        )


# ---------------- 下载整本 ----------------

class ProgressDownloader(JmDownloader):
    """带进度回调的下载器。"""

    def __init__(self, option, on_progress: ProgressCallback | None = None):
        super().__init__(option)
        self.on_progress = on_progress
        self._state_lock = threading.Lock()
        self.progress = DownloadProgress()
        self._photo_index: dict[int, str] = {}

    def _emit(self) -> None:
        if self.on_progress is None:
            return
        with self._state_lock:
            snapshot = DownloadProgress(**self.progress.__dict__)
        self.on_progress(snapshot)

    def before_album(self, album) -> None:
        with self._state_lock:
            self.progress.photo_total = len(album)
        super().before_album(album)
        self._emit()

    def before_photo(self, photo) -> None:
        super().before_photo(photo)
        with self._state_lock:
            self.progress.total += len(photo)
        self._emit()

    def after_photo(self, photo) -> None:
        super().after_photo(photo)
        save_dir = self.option.decide_image_save_dir(photo, ensure_exists=False)
        with self._state_lock:
            self._photo_index[photo.album_index] = save_dir
            self.progress.photo_done += 1
        self._emit()

    def after_image(self, image, img_save_path) -> None:
        super().after_image(image, img_save_path)
        with self._state_lock:
            self.progress.done += 1
        self._emit()

    def ordered_photo_dirs(self) -> list[str]:
        """按章节顺序返回各章图片的实际保存目录。"""
        with self._state_lock:
            items = sorted(self._photo_index.items())
        dirs: list[str] = []
        for _, d in items:
            if d not in dirs:
                dirs.append(d)
        return dirs


def download_album(album_id: str, on_progress: ProgressCallback | None = None,
                   control: DownloadControl | None = None) -> library.Album:
    """
    下载整本并入库，返回仓库条目。

    个别图片因网络问题失败时会自动重试（最多 MAX_ATTEMPTS 轮），仍然失败才报错。

    :param on_progress: 进度回调（在工作线程里被调用，界面层需要自行切回主线程）
    :param control: 取消控制器，control.cancel() 会中断下载并抛出 JmServiceError
    """
    album_id = str(album_id)
    base_dir = Path(get_download_dir())
    base_dir.mkdir(parents=True, exist_ok=True)

    result = None
    for attempt in range(1, MAX_ATTEMPTS + 1):
        if control is not None and control.is_cancelled:
            raise JmServiceError("下载已取消")
        option = build_option()

        def _progress(p: DownloadProgress, _attempt: int = attempt) -> None:
            p.attempt = _attempt
            if on_progress is not None:
                on_progress(p)

        try:
            result = _run_download(album_id, option, _progress, control)
            break
        except jmcomic.DownloadCancelledException as e:
            raise JmServiceError("下载已取消") from e
        except jmcomic.PartialDownloadFailedException as e:
            dler = e.context.get("downloader") if hasattr(e, "context") else None
            failed = len(dler.download_failed_image) + len(dler.download_failed_photo) if dler else 0
            if attempt >= MAX_ATTEMPTS:
                raise JmServiceError(
                    f"重试 {MAX_ATTEMPTS} 次后仍有 {failed} 项下载失败，请检查网络后再试"
                    "（已下载的部分不会重复下载）"
                ) from e
            log.warning("第 %d 轮下载有 %d 项失败，自动重试", attempt, failed)
            if on_progress is not None:
                on_progress(DownloadProgress(attempt=attempt + 1, retrying=True))
        except Exception as e:
            raise JmServiceError(_friendly_error(e)) from e

    album = result.detail
    dler = result.downloader
    option = dler.option

    # ---- 计算本子文件夹与章节结构 ----
    album_dir = Path(option.dir_rule.decide_album_root_dir(album))
    chapter_dirs = [Path(d) for d in dler.ordered_photo_dirs()]

    def rel(p: Path) -> str:
        try:
            return p.resolve().relative_to(base_dir.resolve()).as_posix()
        except (ValueError, OSError):
            return str(p)

    if album_dir.resolve() == base_dir.resolve():
        album_rel = "."
        name = _sanitize_name(album.name) or album_id
        chapters = [rel(d) for d in chapter_dirs]
    else:
        album_rel = rel(album_dir)
        name = album_dir.name.strip() or _sanitize_name(album.name) or album_id
        chapters = []
        for d in chapter_dirs:
            try:
                chapters.append(d.resolve().relative_to(album_dir.resolve()).as_posix())
            except ValueError:
                chapters.append(rel(d))
    chapters = [c for c in chapters if c and c != "."]
    if len(chapters) <= 1:
        chapters = []

    # ---- 统计页数、生成封面缩略图 ----
    page_count = 0
    first_page: Path | None = None
    chapter_roots = [album_dir / c for c in chapters] if chapters else [album_dir]
    for root in chapter_roots:
        images = list_images(root)
        page_count += len(images)
        if first_page is None and images:
            first_page = images[0]

    cover_path: Path | None = COVERS_DIR / f"{album_id}.jpg"
    if first_page is None or not make_thumbnail(first_page, cover_path):
        cover_path = None

    record = library.Album(
        id=album_id,
        name=name,
        title=str(album.name),
        dir=album_rel,
        chapters=chapters,
        chapter_count=max(1, len(chapters) or len(chapter_dirs) or 1),
        page_count=page_count,
        cover_path=str(cover_path) if cover_path else None,
    )
    library.upsert_album(record)
    # 在本子文件夹里写一份元数据，这样把下载目录拷到手机 / 换电脑后，
    # 仅凭文件夹本身就能重建仓库（车牌号、标题、章节结构都不会丢）。
    try:
        library.write_album_meta(album_dir, record)
    except OSError as e:
        log.warning("写入本子元数据失败 [%s]: %s", album_dir, e)
    return record


def _run_download(album_id: str, option, on_progress, control):
    """用带进度回调的下载器执行 jmcomic 的整本下载。"""
    class _Factory(ProgressDownloader):
        def __init__(self, opt):
            super().__init__(opt, on_progress=on_progress)

    return jmcomic.download_album(album_id, option, downloader=_Factory, control=control)
