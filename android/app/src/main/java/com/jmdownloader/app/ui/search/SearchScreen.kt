package com.jmdownloader.app.ui.search

import android.graphics.Bitmap
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.grid.GridCells
import androidx.compose.foundation.lazy.grid.LazyVerticalGrid
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.material3.AssistChip
import androidx.compose.material3.Button
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateMapOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardCapitalization
import androidx.compose.ui.unit.dp
import androidx.compose.foundation.text.KeyboardOptions
import com.jmdownloader.app.core.Album
import com.jmdownloader.app.core.JmApi
import com.jmdownloader.app.core.Images
import com.jmdownloader.app.core.Naming
import com.jmdownloader.app.core.Scramble
import com.jmdownloader.app.core.SearchEntry
import com.jmdownloader.app.core.descramble
import com.jmdownloader.app.download.DownloadState
import com.jmdownloader.app.ui.LocalContainer
import com.jmdownloader.app.LocalToast
import com.jmdownloader.app.ui.components.CoverItem
import com.jmdownloader.app.ui.components.coverGridItems
import com.jmdownloader.app.ui.theme.TextFaint
import com.jmdownloader.app.ui.theme.TextMuted
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.io.File

/**
 * 搜索页：不连接官网搜索，只按车牌号查询。
 * 第一次查询某个车牌时通过下载逻辑获取本子名和第一页（封面）并缓存，之后直接使用缓存。
 */
@OptIn(ExperimentalLayoutApi::class)
@Composable
fun SearchScreen(onOpenEntry: (String) -> Unit) {
    val container = LocalContainer.current
    val toast = LocalToast.current
    val scope = rememberCoroutineScope()
    var query by remember { mutableStateOf("") }
    var expanded by remember { mutableStateOf(container.settings.historyExpanded) }
    var history by remember { mutableStateOf(container.settings.searchHistory) }
    var searching by remember { mutableStateOf(false) }
    var status by remember { mutableStateOf<String?>(null) }
    val entries = remember { mutableStateMapOf<String, SearchEntry>() }
    val order = remember { mutableStateListOf<String>() }
    val downloadStates by container.downloads.states.collectAsState()
    // 仓库条目的内存快照（避免在界面线程里查数据库）
    var libraryAlbums by remember { mutableStateOf<Map<String, Album>>(emptyMap()) }
    androidx.compose.runtime.LaunchedEffect(downloadStates) {
        libraryAlbums = withContext(Dispatchers.IO) { container.db.list().associateBy { it.id } }
    }

    fun addEntry(entry: SearchEntry) {
        if (entry.albumId !in entries) order.add(entry.albumId)
        entries[entry.albumId] = entry
    }

    fun runSearch(ids: List<String>) {
        if (ids.isEmpty()) {
            status = "请输入有效的车牌号，例如 JM1493634"
            return
        }
        if (searching) {
            toast("正在查询中，请稍候")
            return
        }
        entries.clear()
        order.clear()
        searching = true
        query = ids.joinToString("  ") { "JM$it" }
        status = "正在查询 ${ids.size} 个车牌号…"
        for (id in ids) if (id !in history) history = listOf(id) + history
        container.settings.searchHistory = history
        scope.launch {
            for (id in ids) {
                ensureActive()
                val cached = withContext(Dispatchers.IO) {
                    container.db.get(id)?.let { album -> searchEntryOf(album) } ?: container.searchCache.get(id)
                }
                if (cached != null) addEntry(cached)
            }
            var failed = 0
            for (id in ids) {
                if (id in entries) continue
                try {
                    val entry = withContext(Dispatchers.IO) { fetchEntry(container, id) }
                    addEntry(entry)
                } catch (e: kotlinx.coroutines.CancellationException) {
                    throw e
                } catch (e: Exception) {
                    failed += 1
                    status = "JM$id 查询失败：${e.message ?: "网络错误"}"
                }
            }
            searching = false
            status = when {
                entries.isEmpty() -> if (failed > 0) "没有查询到任何本子" else null
                failed > 0 -> "有 $failed 个车牌号查询失败，其余已显示在下方"
                else -> null
            }
        }
    }

    Column(modifier = Modifier.fillMaxSize()) {
        // ---- 搜索框 ----
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .padding(horizontal = 16.dp, vertical = 10.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            OutlinedTextField(
                value = query,
                onValueChange = { query = it },
                placeholder = { Text("输入车牌号，例如 JM1493634；多个用空格分隔") },
                singleLine = true,
                keyboardOptions = KeyboardOptions(capitalization = KeyboardCapitalization.None, imeAction = ImeAction.Search),
                modifier = Modifier.weight(1f),
            )
            Spacer(Modifier.width(10.dp))
            Button(onClick = { runSearch(Naming.extractAlbumIds(query)) }, enabled = !searching) {
                Text(if (searching) "查询中" else "搜索")
            }
        }

        // ---- 搜索记录（可展开） ----
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .padding(horizontal = 8.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            TextButton(onClick = {
                expanded = !expanded
                container.settings.historyExpanded = expanded
            }) {
                Text("${if (expanded) "▾" else "▸"} 搜索记录 (${history.size})")
            }
            Spacer(Modifier.weight(1f))
            if (expanded && history.isNotEmpty()) {
                TextButton(onClick = {
                    history = emptyList()
                    container.settings.clearSearchHistory()
                }) { Text("清空记录") }
            }
        }
        if (expanded) {
            FlowRow(
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(horizontal = 16.dp, vertical = 4.dp),
                horizontalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                for (id in history) {
                    AssistChip(onClick = { runSearch(listOf(id)) }, label = { Text("JM$id") })
                }
                if (history.isEmpty()) Text("暂无搜索记录", color = TextFaint)
            }
        }

        // ---- 状态行 ----
        status?.let {
            Text(
                it,
                color = TextMuted,
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(horizontal = 16.dp, vertical = 6.dp),
            )
        }

        // ---- 结果（搜索框 / 搜索记录下面） ----
        if (order.isEmpty()) {
            Text(
                "输入车牌号后搜索即可查询。第一次查询会联网获取本子名和第一页封面并缓存，之后不再联网。",
                color = TextFaint,
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(16.dp),
            )
        } else {
            val baseDir = container.downloadBase()
            val items = order.mapNotNull { id ->
                val entry = entries[id] ?: return@mapNotNull null
                val album = libraryAlbums[id]
                val state = downloadStates[id]
                val progress = (state as? DownloadState.Running)?.progress
                CoverItem(
                    key = id,
                    title = entry.name.ifEmpty { entry.title.ifEmpty { "JM$id" } },
                    coverPath = album?.coverPath?.takeIf { File(it).isFile }
                        ?: container.searchCache.coverPath(id).takeIf { entry.hasCover },
                    badge = when {
                        album != null -> "已在仓库 · ${if (album.chapterCount > 1) "${album.chapterCount} 章 · " else ""}${album.pageCount} 页"
                        progress != null -> "下载中 ${progress.percent}%  ${progress.done}/${progress.total} 页"
                        state is DownloadState.Done -> "下载完成"
                        else -> listOfNotNull(
                            if (entry.chapterCount > 1) "${entry.chapterCount} 章" else null,
                            if (entry.pageCount > 0) "${entry.pageCount} 页" else null,
                        ).joinToString(" · ")
                    },
                    progress = if (progress != null) progress.percent else null,
                )
            }
            LazyVerticalGrid(
                columns = GridCells.Adaptive(minSize = 140.dp),
                contentPadding = PaddingValues(horizontal = 12.dp, vertical = 8.dp),
                modifier = Modifier.fillMaxSize(),
            ) {
                coverGridItems(items) { onOpenEntry(it.key) }
            }
        }
    }
}

/** 把仓库条目转换成搜索结果条目 */
private fun searchEntryOf(album: Album) = SearchEntry(
    albumId = album.id,
    name = album.name,
    title = album.title,
    chapterCount = album.chapterCount,
    pageCount = album.pageCount,
    hasCover = album.coverPath != null,
)

/** 联网查询某个车牌号：本子名 + 第一页封面，写入搜索缓存 */
private suspend fun fetchEntry(container: com.jmdownloader.app.Container, albumId: String): SearchEntry {
    val api = container.api
    val album = api.getAlbum(albumId)
    val entry = SearchEntry(
        albumId = album.id,
        name = Naming.sanitize(album.name).ifEmpty { album.id },
        title = album.name,
        chapterCount = maxOf(1, album.chapters.size),
        pageCount = album.totalPhotos,
    )
    val cover: Bitmap? = runCatching {
        val chapter = api.getChapter(album.chapters.first().id)
        val fileName = chapter.images.firstOrNull() ?: return@runCatching null
        val bytes = api.fetchImage(api.imagePath(chapter.id, fileName))
        val bitmap = Images.decode(bytes) ?: return@runCatching null
        val scrambleId = runCatching { api.fetchScrambleId(chapter.id) }.getOrDefault(JmApi.DEFAULT_SCRAMBLE_ID)
        val num = Scramble.stripCount(scrambleId, chapter.id.toLongOrNull() ?: 0L, Naming.stem(fileName))
        if (num > 0) bitmap.descramble(num).also { bitmap.recycle() } else bitmap
    }.getOrElse { e ->
        if (e is kotlinx.coroutines.CancellationException) throw e
        null
    }
    return container.searchCache.put(entry, cover)
}
