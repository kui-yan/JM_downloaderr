package com.jmdownloader.app.ui.library

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.grid.GridCells
import androidx.compose.foundation.lazy.grid.LazyVerticalGrid
import androidx.compose.material3.Button
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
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
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.jmdownloader.app.LocalToast
import com.jmdownloader.app.core.Album
import com.jmdownloader.app.core.rebuildFromDisk
import com.jmdownloader.app.download.DownloadState
import com.jmdownloader.app.ui.LocalContainer
import com.jmdownloader.app.ui.components.CoverItem
import com.jmdownloader.app.ui.components.coverGridItems
import com.jmdownloader.app.ui.components.EmptyState
import com.jmdownloader.app.ui.theme.TextMuted
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

/** 仓库（首页）：封面 = 本子第一页，名字 = 本子文件夹名 */
@Composable
fun LibraryScreen(onOpenAlbum: (String) -> Unit, onGoSearch: () -> Unit, onRebuild: () -> Unit = {}) {
    val container = LocalContainer.current
    val toast = LocalToast.current
    val scope = rememberCoroutineScope()
    var albums by remember { mutableStateOf<List<Album>>(emptyList()) }
    var filter by remember { mutableStateOf("") }
    var refreshing by remember { mutableStateOf(false) }
    val downloadStates by container.downloads.states.collectAsState()

    // 仓库内容或下载状态变化时刷新
    LaunchedEffect(downloadStates) {
        albums = withContext(Dispatchers.IO) { container.db.list() }
    }

    // 从下载目录重建仓库（扫描可能较慢，放在后台线程，完成后刷新列表）
    fun rebuild() {
        if (refreshing) return
        refreshing = true
        scope.launch {
            try {
                val base = container.downloadBase()
                val count = withContext(Dispatchers.IO) { rebuildFromDisk(base, container.db, container.coversDir()) }
                albums = withContext(Dispatchers.IO) { container.db.list() }
                toast(if (count > 0) "已从下载目录登记 $count 本本子" else "下载目录里没有找到本子")
            } catch (e: Exception) {
                toast("重建失败：${e.message}")
            } finally {
                refreshing = false
            }
        }
    }

    val baseDir = container.downloadBase()
    val needle = filter.trim().lowercase()
    val items = albums.filter { album ->
        needle.isEmpty() || album.name.lowercase().contains(needle) || album.title.lowercase().contains(needle) ||
            album.id.contains(needle) || album.jmId.lowercase().contains(needle)
    }.map { album ->
        val missing = !album.albumDir(baseDir).isDirectory
        CoverItem(
            key = album.id,
            title = album.name,
            coverPath = album.coverPath?.takeIf { java.io.File(it).isFile },
            badge = if (missing) "文件夹缺失" else "${if (album.chapterCount > 1) "${album.chapterCount} 章 · " else ""}${album.pageCount} 页",
            warning = missing,
        )
    }

    Column(modifier = Modifier.fillMaxSize()) {
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .padding(horizontal = 16.dp, vertical = 10.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Text("仓库", style = MaterialTheme.typography.titleLarge)
            Spacer(Modifier.width(10.dp))
            Text("${albums.size} 本", color = TextMuted)
            Spacer(Modifier.weight(1f))
            OutlinedTextField(
                value = filter,
                onValueChange = { filter = it },
                placeholder = { Text("筛选名字 / 车牌号") },
                singleLine = true,
                modifier = Modifier.width(200.dp),
            )
        }

        // 正在进行的下载
        val active = downloadStates.filterValues { it.isActive }
        if (active.isNotEmpty()) {
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(horizontal = 16.dp, vertical = 4.dp),
                horizontalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                Text("正在下载 ${active.size} 本", color = TextMuted, modifier = Modifier.align(Alignment.CenterVertically))
                for ((id, state) in active) {
                    val percent = (state as? DownloadState.Running)?.progress?.percent ?: 0
                    TextButton(onClick = { container.downloads.cancel(id) }) {
                        Text("JM$id $percent%  取消", maxLines = 1, overflow = TextOverflow.Ellipsis)
                    }
                }
            }
        }

        if (albums.isEmpty()) {
            EmptyState(
                text = "仓库还是空的\n去搜索页输入车牌号，下载第一本吧",
                modifier = Modifier.weight(1f),
                action = {
                    Column(horizontalAlignment = Alignment.CenterHorizontally) {
                        Button(onClick = onGoSearch) { Text("去搜索") }
                        Spacer(Modifier.height(8.dp))
                        TextButton(onClick = { rebuild() }, enabled = !refreshing) { Text("从下载目录恢复") }
                    }
                },
            )
        } else {
            LazyVerticalGrid(
                columns = GridCells.Adaptive(minSize = 140.dp),
                contentPadding = PaddingValues(horizontal = 12.dp, vertical = 8.dp),
                horizontalArrangement = Arrangement.spacedBy(4.dp),
                modifier = Modifier.fillMaxSize(),
            ) {
                coverGridItems(items) { onOpenAlbum(it.key) }
            }
        }
    }
}
