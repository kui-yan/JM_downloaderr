package com.jmdownloader.app.ui.reader

import android.content.Context
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Deferred
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.async
import kotlinx.coroutines.cancel
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import java.io.File
import java.util.concurrent.ConcurrentHashMap

/**
 * 阅读页的图片解码器：
 *  - 按屏幕宽度解码（过大的图片会先降采样，节省内存）
 *  - 带内存缓存（LRU），同一页只解码一次
 *  - 后台线程解码，界面线程只负责显示
 */
class PageImageLoader(
    private val pages: List<File>,
    private val sizes: List<Pair<Int, Int>>,
    private val targetWidth: Int,
    maxBytes: Int,
) {
    private val cache = object : android.util.LruCache<Int, Bitmap>(maxBytes) {
        override fun sizeOf(key: Int, value: Bitmap): Int = value.byteCount
    }
    private val inFlight = ConcurrentHashMap<Int, Deferred<Bitmap?>>()
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.IO.limitedParallelism(2))
    private val lock = Any()

    /** 已解码完成的页序号 */
    val loaded = MutableStateFlow<Set<Int>>(emptySet())

    fun peek(index: Int): Bitmap? = cache.get(index)

    /** 取某页的位图；没有缓存时在后台解码 */
    suspend fun load(index: Int): Bitmap? {
        peek(index)?.let { return it }
        val deferred = synchronized(lock) {
            inFlight.getOrPut(index) {
                scope.async {
                    val bitmap = decode(index)
                    if (bitmap != null) {
                        cache.put(index, bitmap)
                        loaded.update { it + index }
                    }
                    inFlight.remove(index)
                    bitmap
                }
            }
        }
        return deferred.await()
    }

    /** 预先解码一批页面（不阻塞） */
    fun prefetch(indices: Collection<Int>) {
        for (index in indices) {
            if (index in pages.indices && peek(index) == null) {
                scope.launch { load(index) }
            }
        }
    }

    /** 整本需要解码的像素总字节数（估算） */
    fun estimatedBytes(): Long = sizes.sumOf { (w, h) ->
        val scaledHeight = h.toLong() * targetWidth / w.coerceAtLeast(1)
        scaledHeight * minOf(targetWidth, w) * 4
    }

    private fun decode(index: Int): Bitmap? {
        val (w, _) = sizes[index]
        var sample = 1
        while (w / (sample * 2) >= targetWidth) sample *= 2
        val options = BitmapFactory.Options().apply {
            inSampleSize = sample
            inPreferredConfig = Bitmap.Config.ARGB_8888
        }
        return BitmapFactory.decodeFile(pages[index].absolutePath, options)
    }

    fun close() {
        scope.cancel()
        cache.evictAll()
    }
}
