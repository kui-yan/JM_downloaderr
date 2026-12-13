package com.jmdownloader.app.core

import android.graphics.Bitmap
import android.graphics.BitmapFactory
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.Json
import java.io.File

/** 搜索缓存条目：车牌号 → 本子名 + 封面 */
@Serializable
data class SearchEntry(
    val albumId: String,
    val name: String,
    val title: String,
    val chapterCount: Int = 1,
    val pageCount: Int = 0,
    val hasCover: Boolean = false,
) {
    val jmId: String get() = "JM$albumId"
}

/** 搜索页缓存：第一次查某个车牌时通过下载逻辑获取本子名和第一页，之后直接使用 */
class SearchCache(private val dir: File) {
    private val json = Json { ignoreUnknownKeys = true; encodeDefaults = true }

    init {
        dir.mkdirs()
    }

    private fun metaFile(albumId: String) = File(dir, "$albumId.json")
    private fun coverFile(albumId: String) = File(dir, "$albumId.jpg")

    /** 封面文件路径（不一定存在） */
    fun coverPath(albumId: String): String = coverFile(albumId).absolutePath

    fun get(albumId: String): SearchEntry? {
        val file = metaFile(albumId)
        if (!file.isFile) return null
        val entry = runCatching { json.decodeFromString(SearchEntry.serializer(), file.readText()) }.getOrNull() ?: return null
        return entry.copy(hasCover = coverFile(albumId).isFile)
    }

    fun put(entry: SearchEntry, cover: Bitmap?): SearchEntry {
        dir.mkdirs()
        var hasCover = false
        if (cover != null) {
            hasCover = Images.saveJpeg(cover, coverFile(entry.albumId), quality = 85)
        }
        val stored = entry.copy(hasCover = hasCover)
        metaFile(entry.albumId).writeText(json.encodeToString(SearchEntry.serializer(), stored))
        return stored
    }

    fun cacheSizeBytes(): Long = dir.listFiles()?.sumOf { it.length() } ?: 0

    /** 清除全部搜索缓存，返回删除的文件数 */
    fun clear(): Int {
        var removed = 0
        dir.listFiles()?.forEach { if (it.isFile && it.delete()) removed++ }
        return removed
    }
}

/** 图片读写工具 */
object Images {
    fun decode(bytes: ByteArray): Bitmap? =
        BitmapFactory.decodeByteArray(bytes, 0, bytes.size, BitmapFactory.Options().apply { inPreferredConfig = Bitmap.Config.ARGB_8888 })

    /** 只读取尺寸 */
    fun size(file: File): Pair<Int, Int>? {
        val options = BitmapFactory.Options().apply { inJustDecodeBounds = true }
        BitmapFactory.decodeFile(file.absolutePath, options)
        val w = options.outWidth
        val h = options.outHeight
        return if (w > 0 && h > 0) w to h else null
    }

    fun saveJpeg(bitmap: Bitmap, target: File, quality: Int = 90): Boolean {
        target.parentFile?.mkdirs()
        val tmp = File(target.parentFile, target.name + ".tmp")
        val ok = tmp.outputStream().use { bitmap.compress(Bitmap.CompressFormat.JPEG, quality, it) }
        if (ok) {
            if (target.exists()) target.delete()
            tmp.renameTo(target)
        } else {
            tmp.delete()
        }
        return ok
    }

    fun savePng(bitmap: Bitmap, target: File): Boolean {
        target.parentFile?.mkdirs()
        val tmp = File(target.parentFile, target.name + ".tmp")
        val ok = tmp.outputStream().use { bitmap.compress(Bitmap.CompressFormat.PNG, 100, it) }
        if (ok) {
            if (target.exists()) target.delete()
            tmp.renameTo(target)
        } else {
            tmp.delete()
        }
        return ok
    }

    /** 按指定格式保存页面图片 */
    fun savePage(bitmap: Bitmap, target: File, format: String): Boolean =
        if (format == "jpg") saveJpeg(bitmap, target, 92) else savePng(bitmap, target)

    /** 生成缩略图（限制最大宽度），失败返回 false */
    fun makeThumbnail(source: Bitmap, target: File, maxWidth: Int = 480): Boolean {
        val w = source.width
        val h = source.height
        val scaled = if (w > maxWidth) {
            val nh = maxOf(1, Math.round(h.toFloat() * maxWidth / w))
            Bitmap.createScaledBitmap(source, maxWidth, nh, true)
        } else {
            source
        }
        val ok = saveJpeg(scaled, target, 85)
        if (scaled !== source) scaled.recycle()
        return ok
    }

    fun makeThumbnail(sourceFile: File, target: File, maxWidth: Int = 480): Boolean {
        val options = BitmapFactory.Options().apply { inSampleSize = 2 }
        val bitmap = BitmapFactory.decodeFile(sourceFile.absolutePath, options) ?: return false
        try {
            return makeThumbnail(bitmap, target, maxWidth)
        } finally {
            bitmap.recycle()
        }
    }
}
