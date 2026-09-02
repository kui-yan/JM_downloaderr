"""
Python 端 FastAPI 服务：提供下载、进度查询、书库查询等接口，供 Java 端 HTTP 调用。

运行方式（开发）:
    cd python_part
    .venv\\Scripts\\python.exe -m uvicorn downloader:app --host 127.0.0.1 --port 8000 --reload

接口：
    GET  /health                健康检查
    POST /download              启动下载任务 {"album_id": "123456"} → {"task_id": "..."}
    GET  /status/{task_id}      查询下载任务状态
    GET  /library/list          列出所有已入库的本子
    GET  /library/search        按标题模糊搜索 ?keyword=xxx
"""

import logging
import shutil
import threading
import traceback
import uuid
from pathlib import Path
from typing import Any

import jmcomic
import yaml
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

import check_option  # noqa: F401  —— import 时自动写 option.yml（若不存在）
import database
from app_paths import COVER_DIR, OPTION_YML, ensure_dirs

# ---------------- 初始化 ----------------

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("jm-service")

ensure_dirs()  # 确保 covers/ 等目录存在

app = FastAPI(title="JM Downloader Service", version="1.0.0")

# 允许跨域：Java 端、浏览器 Swagger UI 都能直接调用
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# 内存中的任务状态表（进程级：程序重启会丢失，单机场景够用）
_tasks: dict[str, dict[str, Any]] = {}
_tasks_lock = threading.Lock()


def _read_base_dir() -> Path:
    """从 option.yml 里读配置的下载根目录，供封面提取时定位文件。"""
    with open(OPTION_YML, "r", encoding="utf-8") as f:
        cfg = yaml.safe_load(f)
    return Path(cfg["dir_rule"]["base_dir"])


_DOWNLOAD_BASE_DIR: Path = _read_base_dir()


# ---------------- 请求数据模型 ----------------

class DownloadReq(BaseModel):
    album_id: str


# ---------------- 封面提取工具函数 ----------------

def _find_first_image(album_name: str) -> Path | None:
    """
    按 dir_rule = Bd_Ptitle 的约定，从下载根目录里定位该本子的第一张图片。
    规则：优先找"目录名匹配 album_name"的子目录；否则取最近修改的 3 个目录兜底。
    找不到时返回 None（功能降级，不影响下载成功标记）。
    """
    try:
        candidates: list[Path] = []
        if not _DOWNLOAD_BASE_DIR.is_dir():
            return None

        for entry in _DOWNLOAD_BASE_DIR.iterdir():
            if not entry.is_dir():
                continue
            name = entry.name
            # album_name 与目录名模糊匹配（容忍 jmcomic 去掉非法字符导致的微小差异）
            if name == album_name or (album_name[:10] and album_name[:10] in name):
                candidates.append(entry)

        # 没匹配到就用最近修改的几个目录兜底（最近下载的一定是 mtime 最新的）
        if not candidates:
            try:
                all_dirs = sorted(
                    [d for d in _DOWNLOAD_BASE_DIR.iterdir() if d.is_dir()],
                    key=lambda d: d.stat().st_mtime,
                    reverse=True,
                )
                candidates = all_dirs[:3]
            except OSError:
                return None

        for folder in candidates:
            imgs = sorted(
                [
                    p
                    for p in folder.iterdir()
                    if p.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp")
                ],
                key=lambda p: p.name,
            )
            if imgs:
                return imgs[0]
    except Exception as e:
        logger.warning("找封面失败（album=%s）: %s", album_name, e)
    return None


def _save_as_cover(src_img: Path, album_id: str) -> str | None:
    """把下载到的第一张图统一复制/转成 covers/{album_id}.png，返回绝对路径。"""
    try:
        target = COVER_DIR / f"{album_id}.png"
        if src_img.suffix.lower() == ".png":
            shutil.copy2(src_img, target)
        else:
            # jpg/webp 统一转 PNG，避免 Java 端多格式处理
            from PIL import Image

            with Image.open(src_img) as im:
                im.convert("RGB").save(target, format="PNG")
        return str(target)
    except Exception as e:
        logger.warning("保存封面失败（album_id=%s）: %s", album_id, e)
        return None


# ---------------- 后台下载线程 ----------------

def _run_download_task(task_id: str, album_id: str) -> None:
    """后台线程：获取详情 → 下载 → 提取封面 → 入库 → 更新任务状态。"""
    try:
        option = jmcomic.create_option_by_file(str(OPTION_YML))
        client = option.new_jm_client()

        # 1) 先拿本子元信息（标题）
        album_detail = client.get_album_detail(album_id)
        album_name = getattr(album_detail, "name", str(album_id))

        with _tasks_lock:
            _tasks[task_id].update({"status": "downloading", "name": album_name})
        logger.info("开始下载 [%s] %s", album_id, album_name)

        # 2) 真正执行下载（长任务，jmcomic 内部有多线程 + 网络 IO）
        jmcomic.download_album(album_id, option)

        # 3) 下载完成后：取第一张图做封面 + 入库
        first_img = _find_first_image(album_name)
        cover_path = _save_as_cover(first_img, album_id) if first_img else None
        database.add_album(album_id, album_name, cover_path)

        with _tasks_lock:
            _tasks[task_id].update(
                {
                    "status": "done",
                    "name": album_name,
                    "cover_path": cover_path,
                }
            )
        logger.info("下载完成 [%s] %s", album_id, album_name)

    except Exception as e:
        err_msg = f"{type(e).__name__}: {e}"
        logger.error("下载失败 [%s]: %s\n%s", album_id, err_msg, traceback.format_exc())
        with _tasks_lock:
            _tasks[task_id].update({"status": "error", "error": err_msg[:500]})


# ---------------- HTTP 接口 ----------------

@app.get("/health")
def health() -> dict:
    return {"status": "ok", "service": "jm-downloader"}


@app.post("/download")
def start_download(req: DownloadReq) -> dict:
    album_id = str(req.album_id).strip()
    if not album_id:
        raise HTTPException(status_code=400, detail="album_id 不能为空")

    task_id = str(uuid.uuid4())
    with _tasks_lock:
        _tasks[task_id] = {
            "task_id": task_id,
            "album_id": album_id,
            "status": "queued",
            "name": None,
            "error": None,
            "cover_path": None,
        }

    t = threading.Thread(
        target=_run_download_task, args=(task_id, album_id), daemon=True
    )
    t.start()

    return {"task_id": task_id}


@app.get("/status/{task_id}")
def get_status(task_id: str) -> dict:
    with _tasks_lock:
        task = _tasks.get(task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="任务不存在（可能因服务重启已丢失）")
    return task


@app.get("/library/list")
def library_list() -> dict:
    return {"items": database.list_all()}


@app.get("/library/search")
def library_search(keyword: str) -> dict:
    kw = keyword.strip()
    if not kw:
        raise HTTPException(status_code=400, detail="keyword 不能为空")
    return {"items": database.search(kw)}


# ---------------- 直接 python downloader.py 也能启动 ----------------

if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=8000)
