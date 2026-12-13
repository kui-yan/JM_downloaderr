package com.jmdownloader.app.ui.reader

import android.app.Activity
import androidx.activity.compose.BackHandler
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.derivedStateOf
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.drawscope.translate
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.foundation.Image
import androidx.core.view.WindowCompat
import androidx.core.view.WindowInsetsCompat
import androidx.core.view.WindowInsetsControllerCompat
import com.jmdownloader.app.core.Album
import com.jmdownloader.app.core.Images
import com.jmdownloader.app.core.listAlbumPages
import com.jmdownloader.app.ui.LocalContainer
import com.jmdownloader.app.ui.theme.ReaderBg
import com.jmdownloader.app.ui.theme.Surface
import com.jmdownloader.app.ui.theme.TextFaint
import com.jmdownloader.app.ui.theme.TextMuted
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext

/** 整本全部解码到内存的预算：估算不超过该值时，进入阅读前先把全部页面加载完 */
private const val PRELOAD_ALL_BUDGET = 150L * 1024 * 1024

/**
 * 阅读页：全部页面纵向连续排列，上下平滑滚动；
 * 右上角固定一个书签状的半透明框显示当前页码，页面底端高过书签就算上一页。
 */
@Composable
fun ReaderScreen(albumId: String, onBack: () -> Unit) {
    val container = LocalContainer.current
    var album by remember { mutableStateOf<Album?>(null) }
    var pages by remember { mutableStateOf<List<java.io.File>>(emptyList()) }
    var sizes by remember { mutableStateOf<List<Pair<Int, Int>>?>(null) }

    LaunchedEffect(albumId) {
        val loaded = withContext(Dispatchers.IO) { container.db.get(albumId) } ?: return@LaunchedEffect
        album = loaded
        val list = withContext(Dispatchers.IO) { listAlbumPages(container.downloadBase(), loaded) }
        pages = list
        sizes = withContext(Dispatchers.IO) { list.map { Images.size(it) ?: (1 to 1) } }
    }

    // 阅读时隐藏系统状态栏 / 导航栏，返回时恢复
    val activity = LocalContext.current as? Activity
    DisposableEffect(activity) {
        val window = activity?.window
        if (window != null) {
            val controller = WindowCompat.getInsetsController(window, window.decorView)
            controller.systemBarsBehavior = WindowInsetsControllerCompat.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE
            controller.hide(WindowInsetsCompat.Type.systemBars())
        }
        onDispose {
            if (window != null) {
                WindowCompat.getInsetsController(window, window.decorView).show(WindowInsetsCompat.Type.systemBars())
            }
        }
    }

    BackHandler(onBack = onBack)

    Column(modifier = Modifier.fillMaxSize()) {
        val title = album?.let { a -> a.name + if (a.chapterCount > 1) "  ·  ${a.chapterCount} 章" else "" } ?: ""
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .background(ReaderBg)
                .padding(horizontal = 8.dp, vertical = 4.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            TextButton(onClick = onBack) { Text("← 返回") }
            Text(title, color = TextMuted, maxLines = 1, modifier = Modifier.weight(1f), fontSize = 13.sp)
            Text("上下滑动阅读 · ←→ 翻页", color = TextFaint, fontSize = 12.sp, modifier = Modifier.padding(end = 8.dp))
        }

        when {
            sizes == null -> Box(Modifier.fillMaxSize(), contentAlignment = Alignment.Center) { CircularProgressIndicator() }
            pages.isEmpty() -> Box(Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
                Text("这个本子里没有找到图片", color = TextMuted)
            }
            else -> ReaderContent(pages = pages, sizes = sizes!!)
        }
    }
}

@Composable
private fun ReaderContent(pages: List<java.io.File>, sizes: List<Pair<Int, Int>>) {
    val context = LocalContext.current
    val density = LocalDensity.current
    val listState = rememberLazyListState()
    val targetWidth = with(LocalDensity.current) { context.resources.displayMetrics.widthPixels }
    val maxBytes = (Runtime.getRuntime().maxMemory() / 6).toInt().coerceIn(48 * 1024 * 1024, 192 * 1024 * 1024)
    val loader = remember(pages, sizes) { PageImageLoader(pages, sizes, targetWidth, maxBytes) }
    DisposableEffect(loader) { onDispose { loader.close() } }

    val preloadAll = remember(loader) { loader.estimatedBytes() <= PRELOAD_ALL_BUDGET }
    val loaded by loader.loaded.collectAsState()
    var entered by remember { mutableStateOf(false) }

    // 书签尺寸：阅读线 = 书签底端
    val ribbonWidth = 64.dp
    val ribbonHeight = 112.dp
    val ribbonBottomPx = with(density) { ribbonHeight.toPx() }

    // 当前页：页面底端高过书签底端的第一个可见页；全部高过时取最后一个可见页
    val currentPage by remember {
        derivedStateOf {
            val visible = listState.layoutInfo.visibleItemsInfo
            if (visible.isEmpty()) 0 else (visible.firstOrNull { it.offset + it.size > ribbonBottomPx } ?: visible.last()).index
        }
    }
    val visibleRange by remember {
        derivedStateOf {
            val info = listState.layoutInfo.visibleItemsInfo
            if (info.isEmpty()) 0..0 else info.first().index..info.last().index
        }
    }

    // 预读：可见范围前后各几页
    LaunchedEffect(visibleRange) {
        val (first, last) = visibleRange.first to visibleRange.last
        loader.prefetch(((first - 2).coerceAtLeast(0)..(last + 3).coerceAtMost(pages.size - 1)).toList())
    }

    // 进入阅读前：小本子等全部页面解码完成，大本子等首屏完成
    LaunchedEffect(preloadAll, visibleRange, loaded) {
        val required = if (preloadAll) pages.indices.toList() else visibleRange.toList()
        if (required.all { it in loaded }) entered = true
        if (preloadAll) loader.prefetch(pages.indices.toList())
    }

    Box(modifier = Modifier.fillMaxSize()) {
        LazyColumn(
            state = listState,
            modifier = Modifier
                .fillMaxSize()
                .background(ReaderBg),
        ) {
            itemsIndexed(pages, key = { _, file -> file.absolutePath }) { index, file ->
                val bitmap by produceBitmap(loader, index)
                val (w, h) = sizes[index]
                Box(
                    modifier = Modifier
                        .fillMaxWidth()
                        .aspectRatio(w.toFloat() / h)
                        .background(Surface),
                    contentAlignment = Alignment.Center,
                ) {
                    val image = bitmap
                    if (image != null) {
                        Image(
                            bitmap = image.asImageBitmap(),
                            contentDescription = "第 ${index + 1} 页",
                            modifier = Modifier.fillMaxSize(),
                            contentScale = ContentScale.FillBounds,
                        )
                    } else {
                        Text("第 ${index + 1} 页\n加载中…", color = TextFaint, fontSize = 14.sp, textAlign = TextAlign.Center)
                    }
                }
            }
        }

        // 书签（固定在右上角）
        Ribbon(
            current = currentPage + 1,
            total = pages.size,
            modifier = Modifier
                .align(Alignment.TopEnd)
                .padding(top = 0.dp, end = 12.dp)
                .size(ribbonWidth, ribbonHeight),
        )

        // 加载遮罩
        if (!entered) {
            val required = if (preloadAll) pages.size else visibleRange.toList().size
            val done = if (preloadAll) loaded.size else visibleRange.count { it in loaded }
            Box(
                modifier = Modifier
                    .fillMaxSize()
                    .background(Color(0x66000000)),
                contentAlignment = Alignment.Center,
            ) {
                Column(horizontalAlignment = Alignment.CenterHorizontally) {
                    Text(if (preloadAll) "正在加载全部页面…" else "正在加载…", color = Color.White)
                    Spacer(Modifier.height(12.dp))
                    LinearProgressIndicator(
                        progress = { if (required <= 0) 1f else (done.toFloat() / required).coerceIn(0f, 1f) },
                        modifier = Modifier.width(240.dp),
                    )
                    Spacer(Modifier.height(8.dp))
                    Text("$done / $required 页", color = Color.White, fontSize = 12.sp)
                }
            }
        }
    }
}

/** 取某页的位图，没有时触发解码 */
@Composable
private fun produceBitmap(loader: PageImageLoader, index: Int) =
    androidx.compose.runtime.produceState<android.graphics.Bitmap?>(initialValue = loader.peek(index), key1 = index) {
        value = loader.load(index)
    }

/** 书签状的半透明框：显示当前页 / 总页数 */
@Composable
private fun Ribbon(current: Int, total: Int, modifier: Modifier = Modifier) {
    val notch = 16.dp
    Canvas(modifier = modifier) {
        val w = size.width
        val h = size.height
        val n = notch.toPx()
        val path = Path().apply {
            moveTo(0f, 0f)
            lineTo(w, 0f)
            lineTo(w, h)
            lineTo(w / 2, h - n)
            lineTo(0f, h)
            close()
        }
        // 阴影
        translate(top = 3f) { drawPath(path, Color(0x46000000)) }
        drawPath(path, Color(0xCDEF5B7A))
        drawPath(path, Color(0x5AFFFFFF), style = Stroke(width = 1.2f))
    }
    Column(
        modifier = modifier.padding(top = 14.dp),
        horizontalAlignment = Alignment.CenterHorizontally,
    ) {
        Text("$current", color = Color.White, fontSize = 26.sp, fontWeight = androidx.compose.ui.text.font.FontWeight.Bold)
        Text("/ $total", color = Color(0xD8FFFFFF), fontSize = 12.sp)
    }
}
