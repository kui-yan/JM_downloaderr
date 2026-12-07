"""应用设置（settings.json）与 jmcomic 配置（option.yml）的读写。"""

from __future__ import annotations

import json
import re
import threading
from dataclasses import dataclass, field, asdict
from pathlib import Path

import yaml

from jm_downloader.paths import SETTINGS_FILE, OPTION_YML

_lock = threading.Lock()

DEFAULT_DOWNLOAD_DIR = str(Path("E:/download/Comic"))


@dataclass
class AppSettings:
    """持久化到 data/settings.json 的应用设置。"""

    # 搜索记录（最近搜索的在最前面，只保存车牌号）
    search_history: list[str] = field(default_factory=list)
    # 主窗口几何信息（base64 编码的 QByteArray）
    window_geometry: str | None = None
    window_maximized: bool = False
    # 搜索记录面板是否展开
    history_expanded: bool = False
    # 上次使用的导出目录
    last_export_dir: str | None = None

    def add_search_history(self, album_id: str, limit: int = 50) -> None:
        if album_id in self.search_history:
            self.search_history.remove(album_id)
        self.search_history.insert(0, album_id)
        self.search_history = self.search_history[:limit]


def load_settings() -> AppSettings:
    """读取设置；文件不存在或损坏时返回默认值。"""
    with _lock:
        if not SETTINGS_FILE.is_file():
            return AppSettings()
        try:
            data = json.loads(SETTINGS_FILE.read_text("utf-8"))
        except (OSError, ValueError):
            return AppSettings()
    known = {f for f in AppSettings.__dataclass_fields__}
    data = {k: v for k, v in data.items() if k in known}
    try:
        settings = AppSettings(**data)
    except TypeError:
        return AppSettings()
    if not isinstance(settings.search_history, list):
        settings.search_history = [str(x) for x in settings.search_history]
    return settings


def save_settings(settings: AppSettings) -> None:
    with _lock:
        SETTINGS_FILE.parent.mkdir(parents=True, exist_ok=True)
        tmp = SETTINGS_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(asdict(settings), ensure_ascii=False, indent=2), "utf-8")
        tmp.replace(SETTINGS_FILE)


# ---------------- option.yml（下载配置） ----------------

_BASE_DIR_RE = re.compile(r"^(\s*)base_dir:\s*(.*)$", re.MULTILINE)


def _load_option_data() -> dict:
    with open(OPTION_YML, "r", encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    return data


def get_download_dir() -> Path:
    """读取 option.yml 里配置的下载根目录。"""
    with _lock:
        data = _load_option_data()
    raw = (data.get("dir_rule") or {}).get("base_dir") or DEFAULT_DOWNLOAD_DIR
    return Path(str(raw).replace("\\", "/"))


def set_download_dir(new_dir: Path) -> None:
    """
    修改 option.yml 里的下载根目录。

    只替换 ``base_dir:`` 这一行，其余内容（尤其是注释）原样保留。
    """
    new_dir = Path(new_dir)
    with _lock:
        text = OPTION_YML.read_text("utf-8")
        line = f"base_dir: {new_dir.as_posix()}"
        if _BASE_DIR_RE.search(text):
            text = _BASE_DIR_RE.sub(lambda m: f"{m.group(1)}{line}", text, count=1)
        else:
            if not text.endswith("\n"):
                text += "\n"
            text += f"\ndir_rule:\n  {line}\n"
        OPTION_YML.write_text(text, "utf-8")
