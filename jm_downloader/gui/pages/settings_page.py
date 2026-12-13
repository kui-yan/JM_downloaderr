"""设置页：下载位置、导出漫画架 / 导出本子、清除缓存。"""

from __future__ import annotations

import logging
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QFileDialog, QFrame, QHBoxLayout, QLabel, QListWidget,
                               QListWidgetItem, QMessageBox, QProgressDialog, QPushButton,
                               QRadioButton, QVBoxLayout, QWidget)

from jm_downloader.core import exporter, library, storage
from jm_downloader.core.settings import AppSettings, get_download_dir
from jm_downloader.gui import theme
from jm_downloader.gui.workers import Task
from jm_downloader.paths import APP_NAME, APP_VERSION

log = logging.getLogger("settings")


def _fmt_size(n: int) -> str:
    value = float(n)
    for unit in ("B", "KB", "MB", "GB"):
        if value < 1024 or unit == "GB":
            return f"{value:.1f} {unit}" if unit != "B" else f"{int(value)} B"
        value /= 1024
    return f"{value:.1f} GB"


def _card(title: str, description: str, buttons: list[tuple[str, object]], parent: QWidget) -> QFrame:
    """标题 + 说明 + 右侧按钮 组成的设置卡片。"""
    frame = QFrame()
    frame.setObjectName("Card")
    layout = QHBoxLayout(frame)
    layout.setContentsMargins(24, 18, 24, 18)
    layout.setSpacing(16)
    text_col = QVBoxLayout()
    text_col.setSpacing(6)
    title_label = QLabel(title)
    title_label.setObjectName("SectionTitle")
    desc_label = QLabel(description)
    desc_label.setObjectName("Muted")
    desc_label.setWordWrap(True)
    text_col.addWidget(title_label)
    text_col.addWidget(desc_label)
    layout.addLayout(text_col, 1)
    for text, callback in buttons:
        btn = QPushButton(text)
        btn.setCursor(Qt.PointingHandCursor)
        btn.clicked.connect(callback)
        layout.addWidget(btn, 0, Qt.AlignVCenter)
    return frame


class ExportAlbumsDialog:
    """导出本子的选项对话框：全部导出 / 自定义选择、是否压缩、输出目录。"""

    @staticmethod
    def run(albums: list[library.Album], last_dir: str | None, parent=None):
        """弹出选择对话框；返回 (要导出的本子, 是否压缩, 输出目录)，取消返回 None。"""
        from PySide6.QtWidgets import QDialog, QDialogButtonBox

        dlg = QDialog(parent)
        dlg.setWindowTitle("导出本子")
        dlg.setMinimumWidth(560)
        dlg.setStyleSheet(f"QDialog {{ background: {theme.BG}; }}")
        layout = QVBoxLayout(dlg)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(12)

        all_radio = QRadioButton("全部导出")
        pick_radio = QRadioButton("选择要导出的本子")
        all_radio.setChecked(True)
        layout.addWidget(all_radio)
        layout.addWidget(pick_radio)

        list_widget = QListWidget()
        list_widget.setMinimumHeight(260)
        list_widget.setStyleSheet(f"QListWidget {{ background: {theme.SURFACE}; border: 1px solid {theme.BORDER}; border-radius: 10px; padding: 6px; }}")
        for album in albums:
            item = QListWidgetItem(f"{album.name}    （{album.jm_id}，{album.page_count} 页）")
            item.setData(Qt.UserRole, album)
            item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
            item.setCheckState(Qt.Unchecked)
            list_widget.addItem(item)
        list_widget.setEnabled(False)
        layout.addWidget(list_widget, 1)
        pick_radio.toggled.connect(list_widget.setEnabled)

        layout.addWidget(QLabel("压缩方式："))
        copy_radio = QRadioButton("仅打包，不压缩（速度最快；图片本身已是压缩格式，体积几乎不变）")
        lzma_radio = QRadioButton("LZMA2 压缩（速度慢，体积略小）")
        copy_radio.setChecked(True)
        layout.addWidget(copy_radio)
        layout.addWidget(lzma_radio)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Ok).setText("选择保存位置并导出")
        buttons.button(QDialogButtonBox.Cancel).setText("取消")
        buttons.accepted.connect(dlg.accept)
        buttons.rejected.connect(dlg.reject)
        layout.addWidget(buttons)

        if dlg.exec() != QDialog.Accepted:
            return None
        if all_radio.isChecked():
            chosen = list(albums)
        else:
            chosen = []
            for i in range(list_widget.count()):
                item = list_widget.item(i)
                if item.checkState() == Qt.Checked:
                    chosen.append(item.data(Qt.UserRole))
        if not chosen:
            return None
        compress = lzma_radio.isChecked()
        out_dir = QFileDialog.getExistingDirectory(parent, "选择导出位置（每个本子生成一个 .7z 文件）", last_dir or "")
        if not out_dir:
            return None
        return chosen, compress, Path(out_dir)


class SettingsPage(QWidget):
    toast = Signal(str, str)          # 文字, 类型
    cache_cleared = Signal()
    location_changed = Signal()
    library_changed = Signal()

    def __init__(self, settings: AppSettings, parent=None):
        super().__init__(parent)
        self.setObjectName("PageRoot")
        self.settings = settings
        self._tasks: list[Task] = []
        self._busy = False

        self.title = QLabel("设置")
        self.title.setObjectName("PageTitle")

        # ---- 下载位置 ----
        self.path_label = QLabel("")
        self.path_label.setObjectName("Muted")
        self.path_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.change_btn = QPushButton("修改位置…")
        self.change_btn.setCursor(Qt.PointingHandCursor)
        self.change_btn.clicked.connect(self._change_location)
        self.open_folder_btn = QPushButton("打开文件夹")
        self.open_folder_btn.setCursor(Qt.PointingHandCursor)
        self.open_folder_btn.clicked.connect(self._open_download_folder)
        location_card = QFrame()
        location_card.setObjectName("Card")
        loc_layout = QHBoxLayout(location_card)
        loc_layout.setContentsMargins(24, 18, 24, 18)
        loc_layout.setSpacing(16)
        loc_text = QVBoxLayout()
        loc_text.setSpacing(6)
        loc_title = QLabel("下载位置")
        loc_title.setObjectName("SectionTitle")
        loc_text.addWidget(loc_title)
        loc_text.addWidget(self.path_label)
        loc_layout.addLayout(loc_text, 1)
        loc_layout.addWidget(self.open_folder_btn, 0, Qt.AlignVCenter)
        loc_layout.addWidget(self.change_btn, 0, Qt.AlignVCenter)

        # ---- 导出 ----
        export_card = _card(
            "导出",
            "导出漫画架：导出本子名单与车牌号（一一对应，不含封面）。\n"
            "导出本子：把本子打包为 .7z 压缩文件，可全部导出或自选。",
            [("导出漫画架…", self._export_shelf), ("导出本子…", self._export_albums)],
            self,
        )

        # ---- 仓库 ----
        self.library_label = QLabel("")
        self.library_label.setObjectName("Muted")
        rebuild_btn = QPushButton("从下载目录重建仓库")
        rebuild_btn.setCursor(Qt.PointingHandCursor)
        rebuild_btn.clicked.connect(self._rebuild_library)
        clear_lib_btn = QPushButton("清空仓库")
        clear_lib_btn.setObjectName("Danger")
        clear_lib_btn.setCursor(Qt.PointingHandCursor)
        clear_lib_btn.clicked.connect(self._clear_library)
        library_card = QFrame()
        library_card.setObjectName("Card")
        library_layout = QHBoxLayout(library_card)
        library_layout.setContentsMargins(24, 18, 24, 18)
        library_layout.setSpacing(16)
        library_text = QVBoxLayout()
        library_text.setSpacing(6)
        library_title = QLabel("仓库")
        library_title.setObjectName("SectionTitle")
        library_desc = QLabel(
            "扫描下载目录，把里面的每个本子文件夹重新登记到仓库（优先读取文件夹里的 "
            "album.json，没有则按文件夹名记为「本地」）。清空仓库只删记录，不删文件。"
        )
        library_desc.setObjectName("Muted")
        library_desc.setWordWrap(True)
        library_text.addWidget(library_title)
        library_text.addWidget(library_desc)
        library_text.addWidget(self.library_label)
        library_layout.addLayout(library_text, 1)
        library_layout.addWidget(rebuild_btn, 0, Qt.AlignVCenter)
        library_layout.addWidget(clear_lib_btn, 0, Qt.AlignVCenter)

        # ---- 缓存 ----
        self.cache_label = QLabel("")
        self.cache_label.setObjectName("Muted")
        clear_btn = QPushButton("清除缓存")
        clear_btn.setObjectName("Danger")
        clear_btn.setCursor(Qt.PointingHandCursor)
        clear_btn.clicked.connect(self._clear_cache)
        cache_card = QFrame()
        cache_card.setObjectName("Card")
        cache_layout = QHBoxLayout(cache_card)
        cache_layout.setContentsMargins(24, 18, 24, 18)
        cache_layout.setSpacing(16)
        cache_text = QVBoxLayout()
        cache_text.setSpacing(6)
        cache_title = QLabel("缓存")
        cache_title.setObjectName("SectionTitle")
        cache_desc = QLabel("只清除软件自己产生的缓存（搜索页缓存的封面与本子名），不会影响已下载的本子。")
        cache_desc.setObjectName("Muted")
        cache_desc.setWordWrap(True)
        cache_text.addWidget(cache_title)
        cache_text.addWidget(cache_desc)
        cache_text.addWidget(self.cache_label)
        cache_layout.addLayout(cache_text, 1)
        cache_layout.addWidget(clear_btn, 0, Qt.AlignVCenter)

        about = QLabel(f"{APP_NAME}  v{APP_VERSION}    基于 jmcomic")
        about.setObjectName("Faint")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 20, 28, 16)
        layout.setSpacing(14)
        layout.addWidget(self.title)
        layout.addWidget(location_card)
        layout.addWidget(library_card)
        layout.addWidget(export_card)
        layout.addWidget(cache_card)
        layout.addStretch(1)
        layout.addWidget(about)
        self.refresh()

    # ---------------- 刷新 ----------------
    def refresh(self) -> None:
        self.path_label.setText(str(get_download_dir()))
        self.library_label.setText(f"当前仓库：{len(library.list_albums())} 本")
        self.cache_label.setText(f"当前缓存大小：{_fmt_size(library_size())}")

    # ---------------- 下载位置 ----------------
    def _open_download_folder(self) -> None:
        folder = get_download_dir()
        folder.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))

    def _change_location(self) -> None:
        if self._busy:
            return
        old = get_download_dir()
        new = QFileDialog.getExistingDirectory(self, "选择新的下载位置", str(old))
        if not new:
            return
        new_path = Path(new)
        if new_path.resolve() == old.resolve():
            return
        albums = library.list_albums()
        answer = QMessageBox.question(
            self, "修改下载位置",
            f"新的下载位置：\n{new_path}\n\n"
            f"已下载的 {len(albums)} 本本子的文件夹会一起移动到新位置，是否继续？",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No,
        )
        if answer != QMessageBox.Yes:
            return
        self._run_task(
            f"正在移动 {len(albums)} 本本子到新位置…",
            lambda report: storage.move_download_dir(new_path, albums, on_progress=lambda name, text: report(text)),
            on_done=lambda problems: self._location_moved(problems),
        )

    def _location_moved(self, problems: list[str]) -> None:
        self.refresh()
        self.location_changed.emit()
        if problems:
            self.toast.emit(f"部分文件夹移动失败（{len(problems)} 项），详情见日志", "error")
        else:
            self.toast.emit("下载位置已修改，已下载的本子已一起移动", "success")

    # ---------------- 仓库 ----------------
    def rebuild_library(self) -> None:
        """扫描下载目录，把磁盘上的本子重新登记进仓库。可从设置页或仓库页触发。"""
        self._rebuild_library()

    def _rebuild_library(self) -> None:
        if self._busy:
            return
        base = get_download_dir()
        answer = QMessageBox.question(
            self, "重建仓库",
            f"将扫描下载目录：\n{base}\n\n"
            "把里面的每个本子文件夹重新加入仓库（同名会更新）。是否继续？",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.Yes,
        )
        if answer != QMessageBox.Yes:
            return

        def work(report):
            report("正在扫描下载目录…")
            return library.rebuild_from_disk(base)

        self._run_task("正在扫描下载目录…", work, on_done=self._library_rebuilt)

    def _library_rebuilt(self, count: int) -> None:
        self.refresh()
        self.library_changed.emit()
        if count:
            self.toast.emit(f"已从下载目录登记 {count} 本本子", "success")
        else:
            self.toast.emit("下载目录里没有找到本子", "error")

    def _clear_library(self) -> None:
        count = len(library.list_albums())
        if count == 0:
            self.toast.emit("仓库已经是空的", "info")
            return
        answer = QMessageBox.question(
            self, "清空仓库",
            f"将删除仓库里的 {count} 条记录（下载目录里的图片文件会保留）。是否继续？",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No,
        )
        if answer != QMessageBox.Yes:
            return
        removed = library.clear_albums()
        self.refresh()
        self.library_changed.emit()
        self.toast.emit(f"已清空仓库（{removed} 条记录，文件保留）", "success")

    # ---------------- 导出 ----------------
    def _export_shelf(self) -> None:
        albums = library.list_albums()
        if not albums:
            self.toast.emit("仓库是空的，没有可导出的内容", "error")
            return
        default = f"漫画架_{datetime.now().strftime('%Y%m%d')}.json"
        path, _ = QFileDialog.getSaveFileName(
            self, "导出漫画架", str(Path(self.settings.last_export_dir or "") / default),
            "JSON 文件 (*.json);;CSV 文件 (*.csv);;文本文件 (*.txt)",
        )
        if not path:
            return
        if not Path(path).suffix:
            path += ".json"
        try:
            target = exporter.export_shelf(albums, Path(path))
        except OSError as e:
            self.toast.emit(f"导出失败：{e}", "error")
            return
        self.settings.last_export_dir = str(target.parent)
        self._remember_dir(target.parent)
        self.toast.emit(f"已导出 {len(albums)} 本的名单到 {target.name}", "success")
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(target.parent)))

    def _export_albums(self) -> None:
        albums = library.list_albums()
        if not albums:
            self.toast.emit("仓库是空的，没有可导出的内容", "error")
            return
        result = ExportAlbumsDialog.run(albums, self.settings.last_export_dir, self)
        if result is None:
            return
        chosen, compress, out_dir = result
        self._remember_dir(out_dir)
        base_dir = get_download_dir()
        self._run_task(
            f"正在导出 {len(chosen)} 本…",
            lambda report: exporter.export_albums(
                chosen, base_dir, out_dir, compress=compress, on_progress=lambda text: report(text),
            ),
            on_done=lambda produced: self.toast.emit(f"已导出 {len(produced)} 个 .7z 文件", "success"),
        )

    def _remember_dir(self, path: Path) -> None:
        from jm_downloader.core.settings import save_settings

        self.settings.last_export_dir = str(path)
        save_settings(self.settings)

    # ---------------- 缓存 ----------------
    def _clear_cache(self) -> None:
        size = library_size()
        answer = QMessageBox.question(
            self, "清除缓存",
            f"将删除搜索页缓存的封面与本子名（{_fmt_size(size)}）。\n已下载的本子不受影响。是否继续？",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No,
        )
        if answer != QMessageBox.Yes:
            return
        removed = storage.clear_cache()
        self.refresh()
        self.toast.emit(f"已清除 {removed} 个缓存文件", "success")
        self.cache_cleared.emit()

    # ---------------- 后台任务 ----------------
    def _run_task(self, title: str, fn, on_done=None) -> None:
        if self._busy:
            return
        self._busy = True
        progress = QProgressDialog(title, None, 0, 100, self.window())
        progress.setWindowTitle("请稍候")
        progress.setWindowModality(Qt.WindowModal)
        progress.setMinimumDuration(0)
        progress.setCancelButton(None)
        progress.setRange(0, 0)
        progress.setStyleSheet(f"QProgressDialog {{ background: {theme.BG}; color: {theme.TEXT}; }}")
        task = Task(fn, self)

        def on_progress(text: str) -> None:
            progress.setLabelText(text)

        def on_success(result) -> None:
            progress.close()
            self._busy = False
            if on_done is not None:
                on_done(result)

        def on_failed(message: str) -> None:
            progress.close()
            self._busy = False
            self.toast.emit(f"操作失败：{message}", "error")

        task.progress.connect(on_progress)
        task.succeeded.connect(on_success)
        task.failed.connect(on_failed)
        self._tasks.append(task)
        task.start()


def library_size() -> int:
    from jm_downloader.core.files import dir_size_bytes
    from jm_downloader.paths import CACHE_DIR

    return dir_size_bytes(CACHE_DIR)
