package com.jmdownloader.app.ui.settings

import android.content.Intent
import android.net.Uri
import android.os.Environment
import android.provider.DocumentsContract
import android.provider.Settings
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.selection.selectable
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.Checkbox
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.RadioButton
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateMapOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.jmdownloader.app.core.Album
import com.jmdownloader.app.core.Exporter
import com.jmdownloader.app.core.Storage
import com.jmdownloader.app.core.rebuildFromDisk
import com.jmdownloader.app.ui.LocalContainer
import com.jmdownloader.app.LocalToast
import com.jmdownloader.app.ui.components.SettingsCard
import com.jmdownloader.app.ui.theme.TextMuted
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.io.File
import java.text.SimpleDateFormat
import java.util.Date

/** 设置：下载位置、导出、缓存 */
@Composable
fun SettingsScreen() {
    val container = LocalContainer.current
    val toast = LocalToast.current
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    val downloadStates by container.downloads.states.collectAsState()

    var allFilesAccess by remember { mutableStateOf(com.jmdownloader.app.core.AppSettings.hasAllFilesAccess()) }
    var downloadDir by remember { mutableStateOf(container.downloadBase()) }
    var albums by remember { mutableStateOf<List<Album>>(emptyList()) }
    var cacheSize by remember { mutableStateOf(0L) }
    var busy by remember { mutableStateOf<String?>(null) }
    var busyText by remember { mutableStateOf("") }
    var showShelfDialog by remember { mutableStateOf(false) }
    var showAlbumsDialog by remember { mutableStateOf(false) }
    var showClearCache by remember { mutableStateOf(false) }
    var showRebuild by remember { mutableStateOf(false) }
    var showClearLibrary by remember { mutableStateOf(false) }

    fun refreshLibrary() {
        scope.launch { albums = withContext(Dispatchers.IO) { container.db.list() } }
    }

    // 权限、下载状态变化时刷新
    LaunchedEffect(allFilesAccess, downloadStates) {
        downloadDir = container.downloadBase()
        albums = withContext(Dispatchers.IO) { container.db.list() }
        cacheSize = withContext(Dispatchers.IO) { Storage.dirSize(com.jmdownloader.app.core.AppSettings.searchCacheDir(context)) }
    }

    val exportDir = File(Environment.getExternalStoragePublicDirectory(Environment.DIRECTORY_DOWNLOADS), "JMDownloader/exports")

    Column(
        modifier = Modifier
            .fillMaxWidth()
            .verticalScroll(rememberScrollState())
            .padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(14.dp),
    ) {
        Text("设置", style = MaterialTheme.typography.titleLarge)

        // ---- 下载位置 ----
        SettingsCard(title = "下载位置", description = if (allFilesAccess) "" else "尚未授予「所有文件访问权限」，当前使用应用专属目录。") {
            Spacer(Modifier.height(8.dp))
            Text(downloadDir.absolutePath, color = TextMuted, fontSize = 12.sp, maxLines = 3, overflow = TextOverflow.Ellipsis)
            if (!allFilesAccess) {
                Spacer(Modifier.height(8.dp))
                Button(onClick = {
                    allFilesAccess = com.jmdownloader.app.core.AppSettings.hasAllFilesAccess()
                    context.startActivity(Intent(Settings.ACTION_MANAGE_APP_ALL_FILES_ACCESS_PERMISSION, Uri.parse("package:${context.packageName}")))
                }) { Text("授予所有文件访问权限") }
            }
            val picker = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocumentTree()) { uri ->
                if (uri != null) {
                    val path = treeUriToPath(uri)
                    if (path == null) {
                        toast("无法识别这个位置，请选择手机存储里的文件夹")
                        return@rememberLauncherForActivityResult
                    }
                    scope.launch {
                        val old = container.downloadBase()
                        val new = File(path)
                        if (new.canonicalFile == old.canonicalFile) return@launch
                        busy = "move"; busyText = "正在移动 ${albums.size} 本本子到新位置…"
                        try {
                            val problems = withContext(Dispatchers.IO) {
                                val result = Storage.moveDownloadDir(old, new, albums) { text -> busyText = text }
                                container.settings.downloadDir = new.absolutePath
                                result
                            }
                            allFilesAccess = com.jmdownloader.app.core.AppSettings.hasAllFilesAccess()
                            downloadDir = container.downloadBase()
                            toast(if (problems.isEmpty()) "下载位置已修改，已下载的本子已一起移动" else "部分文件夹移动失败（${problems.size} 项）")
                        } catch (e: Exception) {
                            toast("修改失败：${e.message}")
                        } finally {
                            busy = null
                        }
                    }
                }
            }
            Row(horizontalArrangement = Arrangement.spacedBy(10.dp), modifier = Modifier.padding(top = 10.dp)) {
                Button(onClick = { picker.launch(null) }) { Text("修改位置…") }
            }
        }

        // ---- 图片保存格式 ----
        SettingsCard(title = "图片保存格式", description = "PNG 无损但体积大；JPG 有损但体积小。桌面版默认保存为 PNG。") {
            Spacer(Modifier.height(6.dp))
            Row(verticalAlignment = Alignment.CenterVertically) {
                for ((value, label) in listOf("png" to "PNG", "jpg" to "JPG")) {
                    Row(
                        verticalAlignment = Alignment.CenterVertically,
                        modifier = Modifier
                            .selectable(selected = container.settings.saveFormat == value, onClick = { container.settings.saveFormat = value })
                            .padding(end = 16.dp),
                    ) {
                        RadioButton(selected = container.settings.saveFormat == value, onClick = { container.settings.saveFormat = value })
                        Text(label)
                    }
                }
            }
        }

        // ---- 仓库 ----
        SettingsCard(
            title = "仓库",
            description = "从下载目录重建仓库：扫描下载目录，把每个本子文件夹重新加入仓库（优先读取文件夹里的 album.json，没有则按文件夹名记为「本地」本子）。清空仓库只删记录，不删文件。",
        ) {
            Spacer(Modifier.height(6.dp))
            Text("当前仓库：${albums.size} 本", color = TextMuted, fontSize = 13.sp)
            Row(horizontalArrangement = Arrangement.spacedBy(10.dp), modifier = Modifier.padding(top = 10.dp)) {
                Button(onClick = { showRebuild = true }, enabled = busy == null) { Text("从下载目录重建仓库") }
                OutlinedButton(onClick = { showClearLibrary = true }, enabled = busy == null) { Text("清空仓库") }
            }
        }

        // ---- 导出 ----
        SettingsCard(
            title = "导出",
            description = "导出漫画架：导出本子名单与车牌号（一一对应，不含封面）。\n导出本子：把本子打包为 .7z 压缩文件，可全部导出或自选。\n导出的文件保存在：${exportDir.absolutePath}",
        ) {
            Row(horizontalArrangement = Arrangement.spacedBy(10.dp), modifier = Modifier.padding(top = 10.dp)) {
                Button(onClick = { showShelfDialog = true }) { Text("导出漫画架…") }
                OutlinedButton(onClick = { showAlbumsDialog = true }) { Text("导出本子…") }
            }
        }

        // ---- 缓存 ----
        SettingsCard(
            title = "缓存",
            description = "只清除软件自己产生的缓存（搜索页缓存的封面与本子名），不会影响已下载的本子。",
        ) {
            Spacer(Modifier.height(6.dp))
            Text("当前缓存大小：${formatSize(cacheSize)}", color = TextMuted, fontSize = 13.sp)
            OutlinedButton(onClick = { showClearCache = true }, modifier = Modifier.padding(top = 8.dp)) { Text("清除缓存") }
        }

        Text("JM Downloader  v1.0.0    基于 jmcomic 协议", color = TextMuted, fontSize = 12.sp)
    }

    // ---- 导出漫画架对话框 ----
    if (showShelfDialog) {
        AlertDialog(
            onDismissRequest = { showShelfDialog = false },
            title = { Text("导出漫画架") },
            text = {
                Column {
                    if (albums.isEmpty()) {
                        Text("仓库是空的，没有可导出的内容")
                    } else {
                        Text("将导出 ${albums.size} 本的名单与车牌号，选择文件格式：")
                        Spacer(Modifier.height(8.dp))
                        for ((ext, label) in listOf("json" to "JSON 文件（.json）", "csv" to "CSV 表格（.csv）", "txt" to "文本文件（.txt）")) {
                            TextButton(onClick = {
                                showShelfDialog = false
                                scope.launch {
                                    busy = "shelf"; busyText = "正在导出…"
                                    try {
                                        val target = withContext(Dispatchers.IO) {
                                            val name = "漫画架_${SimpleDateFormat("yyyyMMdd").format(Date())}.$ext"
                                            Exporter.exportShelf(albums, File(exportDir, name))
                                        }
                                        toast("已导出 ${albums.size} 本的名单：${target.name}")
                                    } catch (e: Exception) {
                                        toast("导出失败：${e.message}")
                                    } finally {
                                        busy = null
                                    }
                                }
                            }) { Text(label) }
                        }
                    }
                }
            },
            confirmButton = {},
            dismissButton = { TextButton(onClick = { showShelfDialog = false }) { Text("取消") } },
        )
    }

    // ---- 导出本子对话框 ----
    if (showAlbumsDialog) {
        ExportAlbumsDialog(
            albums = albums,
            onDismiss = { showAlbumsDialog = false },
            onConfirm = { chosen, compress ->
                showAlbumsDialog = false
                scope.launch {
                    busy = "albums"; busyText = "正在导出 ${chosen.size} 本…"
                    try {
                        val produced = withContext(Dispatchers.IO) {
                            Exporter.exportAlbums(chosen, container.downloadBase(), exportDir, compress) { text -> busyText = text }
                        }
                        toast("已导出 ${produced.size} 个 .7z 文件到 ${exportDir.absolutePath}")
                    } catch (e: Exception) {
                        toast("导出失败：${e.message}")
                    } finally {
                        busy = null
                    }
                }
            },
        )
    }

    // ---- 清除缓存确认 ----
    if (showClearCache) {
        AlertDialog(
            onDismissRequest = { showClearCache = false },
            title = { Text("清除缓存") },
            text = { Text("将删除搜索页缓存的封面与本子名（${formatSize(cacheSize)}）。已下载的本子不受影响。是否继续？") },
            confirmButton = {
                TextButton(onClick = {
                    showClearCache = false
                    scope.launch {
                        val removed = withContext(Dispatchers.IO) { container.searchCache.clear() }
                        cacheSize = withContext(Dispatchers.IO) { Storage.dirSize(com.jmdownloader.app.core.AppSettings.searchCacheDir(context)) }
                        toast("已清除 $removed 个缓存文件")
                    }
                }) { Text("清除") }
            },
            dismissButton = { TextButton(onClick = { showClearCache = false }) { Text("取消") } },
        )
    }

    // ---- 重建仓库确认 ----
    if (showRebuild) {
        AlertDialog(
            onDismissRequest = { showRebuild = false },
            title = { Text("重建仓库") },
            text = { Text("将扫描下载目录：\n${downloadDir.absolutePath}\n\n把里面的每个本子文件夹重新加入仓库（同名会更新）。是否继续？") },
            confirmButton = {
                TextButton(onClick = {
                    showRebuild = false
                    scope.launch {
                        busy = "rebuild"; busyText = "正在扫描下载目录…"
                        try {
                            val count = withContext(Dispatchers.IO) {
                                rebuildFromDisk(container.downloadBase(), container.db, container.coversDir()) { done, total ->
                                    busyText = "正在扫描下载目录…（$done/$total）"
                                }
                            }
                            refreshLibrary()
                            toast(if (count > 0) "已从下载目录登记 $count 本本子" else "下载目录里没有找到本子")
                        } catch (e: Exception) {
                            toast("重建失败：${e.message}")
                        } finally {
                            busy = null
                        }
                    }
                }) { Text("重建") }
            },
            dismissButton = { TextButton(onClick = { showRebuild = false }) { Text("取消") } },
        )
    }

    // ---- 清空仓库确认 ----
    if (showClearLibrary) {
        AlertDialog(
            onDismissRequest = { showClearLibrary = false },
            title = { Text("清空仓库") },
            text = { Text("将删除仓库里的 ${albums.size} 条记录（下载目录里的图片文件会保留）。是否继续？") },
            confirmButton = {
                TextButton(onClick = {
                    showClearLibrary = false
                    scope.launch {
                        val removed = withContext(Dispatchers.IO) { container.db.clearAll() }
                        refreshLibrary()
                        toast("已清空仓库（$removed 条记录，文件保留）")
                    }
                }) { Text("清空") }
            },
            dismissButton = { TextButton(onClick = { showClearLibrary = false }) { Text("取消") } },
        )
    }

    // ---- 进行中的操作 ----
    if (busy != null) {
        AlertDialog(
            onDismissRequest = {},
            title = { Text("请稍候") },
            text = {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    CircularProgressIndicator(Modifier.height(24.dp).padding(end = 16.dp))
                    Text(busyText)
                }
            },
            confirmButton = {},
        )
    }
}

private fun formatSize(bytes: Long): String {
    var value = bytes.toDouble()
    for (unit in listOf("B", "KB", "MB", "GB")) {
        if (value < 1024 || unit == "GB") return if (unit == "B") "${value.toInt()} B" else String.format("%.1f %s", value, unit)
        value /= 1024
    }
    return String.format("%.1f GB", value)
}

/** 把 SAF 文件夹选择器返回的 URI 换成真实路径（仅支持主存储和 SD 卡） */
private fun treeUriToPath(uri: Uri): String? {
    val docId = try {
        DocumentsContract.getTreeDocumentId(uri)
    } catch (e: Exception) {
        return null
    }
    val parts = docId.split(":")
    val volume = parts.firstOrNull() ?: return null
    val relative = parts.getOrNull(1)
    val base = when {
        volume == "primary" -> Environment.getExternalStorageDirectory().absolutePath
        Regex("\\w{4}-\\w{4}").matches(volume) -> "/storage/$volume"
        else -> return null
    }
    return if (relative.isNullOrEmpty()) base else "$base/$relative"
}

/** 导出本子：全部 / 自选 + 是否压缩 */
@Composable
private fun ExportAlbumsDialog(albums: List<Album>, onDismiss: () -> Unit, onConfirm: (List<Album>, Boolean) -> Unit) {
    var all by remember { mutableStateOf(true) }
    var compress by remember { mutableStateOf(false) }
    val checked = remember { mutableStateMapOf<String, Boolean>() }

    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text("导出本子") },
        text = {
            Column {
                Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.selectable(selected = all, onClick = { all = true })) {
                    RadioButton(selected = all, onClick = { all = true })
                    Text("全部导出（${albums.size} 本）")
                }
                Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.selectable(selected = !all, onClick = { all = false })) {
                    RadioButton(selected = !all, onClick = { all = false })
                    Text("选择要导出的本子")
                }
                if (!all) {
                    LazyColumn(modifier = Modifier.heightIn(max = 260.dp)) {
                        items(albums) { album ->
                            Row(
                                verticalAlignment = Alignment.CenterVertically,
                                modifier = Modifier
                                    .fillMaxWidth()
                                    .clickable { checked[album.id] = !(checked[album.id] ?: false) },
                            ) {
                                Checkbox(checked = checked[album.id] ?: false, onCheckedChange = { checked[album.id] = it })
                                Text("${album.name}（${album.jmId}，${album.pageCount} 页）", maxLines = 2, overflow = TextOverflow.Ellipsis, fontSize = 13.sp)
                            }
                        }
                    }
                }
                Spacer(Modifier.height(8.dp))
                Text("压缩方式：", color = TextMuted, fontSize = 13.sp)
                Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.selectable(selected = !compress, onClick = { compress = false })) {
                    RadioButton(selected = !compress, onClick = { compress = false })
                    Text("仅打包，不压缩（最快；图片本身已是压缩格式）", fontSize = 13.sp)
                }
                Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.selectable(selected = compress, onClick = { compress = true })) {
                    RadioButton(selected = compress, onClick = { compress = true })
                    Text("LZMA2 压缩（速度慢，体积略小）", fontSize = 13.sp)
                }
            }
        },
        confirmButton = {
            TextButton(onClick = {
                val chosen = if (all) albums else albums.filter { checked[it.id] == true }
                if (chosen.isNotEmpty()) onConfirm(chosen, compress)
            }) { Text("导出") }
        },
        dismissButton = { TextButton(onClick = onDismiss) { Text("取消") } },
    )
}
