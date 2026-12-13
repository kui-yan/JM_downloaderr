package com.jmdownloader.app.ui.detail

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import coil.compose.AsyncImage
import com.jmdownloader.app.core.Album
import com.jmdownloader.app.core.SearchEntry
import com.jmdownloader.app.download.DownloadState
import com.jmdownloader.app.ui.LocalContainer
import com.jmdownloader.app.LocalToast
import com.jmdownloader.app.ui.theme.Danger
import com.jmdownloader.app.ui.theme.SurfaceActive
import com.jmdownloader.app.ui.theme.TextMuted
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.io.File

/**
 * 详情页：显示封面、车牌号、名字。
 * 仓库里的本子（mode = library）提供「开始阅读」；搜索页进来的本子（mode = search）提供「下载」。
 */
@Composable
fun DetailScreen(albumId: String, mode: String, onBack: () -> Unit, onRead: (String) -> Unit) {
    val container = LocalContainer.current
    val toast = LocalToast.current
    var album by remember { mutableStateOf<Album?>(null) }
    var entry by remember { mutableStateOf<SearchEntry?>(null) }
    var loading by remember { mutableStateOf(true) }
    var confirmRemove by remember { mutableStateOf(false) }
    val scope = rememberCoroutineScope()
    val downloadStates by container.downloads.states.collectAsState()

    LaunchedEffect(albumId, downloadStates) {
        val loaded = withContext(Dispatchers.IO) { container.db.get(albumId) }
        album = loaded
        if (mode == "search") {
            val cached = withContext(Dispatchers.IO) { container.searchCache.get(albumId) }
            entry = cached ?: loaded?.let {
                SearchEntry(albumId = it.id, name = it.name, title = it.title, chapterCount = it.chapterCount, pageCount = it.pageCount)
            }
        }
        loading = false
    }

    val currentAlbum = album
    val baseDir = container.downloadBase()
    val state = downloadStates[albumId]
    val running = state as? DownloadState.Running
    val name = entry?.name ?: currentAlbum?.name ?: "JM$albumId"
    val coverPath = currentAlbum?.coverPath?.takeIf { File(it).isFile }
        ?: entry?.takeIf { it.hasCover }?.let { container.searchCache.coverPath(albumId) }

    Column(
        modifier = Modifier
            .fillMaxSize()
            .verticalScroll(rememberScrollState())
            .padding(16.dp),
    ) {
        TextButton(onClick = onBack) { Text("← 返回") }

        if (loading) {
            Box(Modifier.fillMaxWidth().height(200.dp), contentAlignment = Alignment.Center) {
                CircularProgressIndicator()
            }
            return@Column
        }

        Row(modifier = Modifier.fillMaxWidth()) {
            Box(
                modifier = Modifier
                    .size(width = 150.dp, height = 204.dp)
                    .clip(RoundedCornerShape(14.dp))
                    .background(SurfaceActive),
                contentAlignment = Alignment.Center,
            ) {
                if (coverPath != null) {
                    AsyncImage(model = File(coverPath), contentDescription = name, contentScale = ContentScale.Fit, modifier = Modifier.fillMaxSize())
                } else {
                    Text("无封面", color = TextMuted)
                }
            }
            Spacer(Modifier.width(16.dp))
            Column(modifier = Modifier.fillMaxWidth()) {
                Text(name, style = MaterialTheme.typography.titleLarge)
                Spacer(Modifier.height(8.dp))
                Text("JM$albumId", color = MaterialTheme.colorScheme.primary, fontSize = 16.sp)
                Spacer(Modifier.height(8.dp))
                val meta = currentAlbum?.let {
                    "${if (it.chapterCount > 1) "${it.chapterCount} 章 · " else ""}${it.pageCount} 页"
                } ?: entry?.let { e ->
                    listOfNotNull(if (e.chapterCount > 1) "${e.chapterCount} 章" else null, if (e.pageCount > 0) "${e.pageCount} 页" else null)
                        .joinToString(" · ").ifEmpty { "尚未下载" }
                } ?: ""
                Text(meta, color = TextMuted, fontSize = 13.sp)
            }
        }

        Spacer(Modifier.height(24.dp))

        val missing = currentAlbum != null && !currentAlbum.albumDir(baseDir).isDirectory
        if (missing) {
            Text(
                "找不到这个本子的文件夹，可能已被移动或删除。可以重新下载，或把它移出仓库。",
                color = Danger,
                fontSize = 13.sp,
                modifier = Modifier.padding(bottom = 12.dp),
            )
        }

        Row(horizontalArrangement = Arrangement.spacedBy(10.dp), verticalAlignment = Alignment.CenterVertically) {
            when {
                // 正在下载：显示进度 + 取消
                running != null || state is DownloadState.Queued -> {
                    OutlinedButton(onClick = { container.downloads.cancel(albumId) }) { Text("取消下载") }
                    val p = running?.progress
                    Text(
                        if (p == null) "等待中…" else if (p.retrying) "第 ${p.attempt} 轮有图片失败，正在重试…" else "下载中 ${p.percent}%（${p.done}/${p.total} 页）",
                        color = TextMuted,
                        fontSize = 13.sp,
                    )
                }
                mode == "library" && currentAlbum != null -> {
                    Button(onClick = { onRead(albumId) }, enabled = !missing) { Text("开始阅读") }
                    OutlinedButton(onClick = { confirmRemove = true }) { Text("移出仓库") }
                }
                else -> {
                    Button(onClick = { container.downloads.start(albumId) }) {
                        Text(if (currentAlbum != null) "重新下载" else "下载")
                    }
                    if (currentAlbum != null) {
                        OutlinedButton(onClick = { confirmRemove = true }) { Text("移出仓库") }
                    }
                }
            }
        }

        // 下载结束后的提示
        when (state) {
            is DownloadState.Failed -> Text("下载失败：${state.message}", color = Danger, fontSize = 13.sp, modifier = Modifier.padding(top = 12.dp))
            is DownloadState.Done -> Text("已加入仓库", color = MaterialTheme.colorScheme.primary, fontSize = 13.sp, modifier = Modifier.padding(top = 12.dp))
            else -> Unit
        }
    }

    if (confirmRemove) {
        AlertDialog(
            onDismissRequest = { confirmRemove = false },
            title = { Text("移出仓库") },
            text = { Text("只移除仓库里的记录，已下载的文件会保留。是否继续？") },
            confirmButton = {
                TextButton(onClick = {
                    confirmRemove = false
                    scope.launch(Dispatchers.IO) { container.db.remove(albumId) }
                    toast("JM$albumId 已移出仓库（文件保留）")
                    onBack()
                }) { Text("移出") }
            },
            dismissButton = { TextButton(onClick = { confirmRemove = false }) { Text("取消") } },
        )
    }
}
