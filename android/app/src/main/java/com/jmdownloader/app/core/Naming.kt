package com.jmdownloader.app.core

import java.util.Locale

/**
 * 文件 / 文件夹命名规则，与桌面版保持一致，这样电脑和手机上下载出来的目录结构完全相同。
 */
object Naming {
    private val FORBIDDEN = setOf('\t', '\n', '>', '"', '\\', '\r', '/', '?', ':', '|', '<', '*')

    val IMAGE_SUFFIXES = setOf("jpg", "jpeg", "png", "webp", "gif", "bmp")

    /** 与 jmcomic 的 fix_windir_name 一致：非法字符换成下划线，去掉结尾的点 */
    fun sanitize(name: String): String {
        var result = name.map { if (it in FORBIDDEN) '_' else it }.joinToString("")
        while (result.endsWith(".")) result = result.dropLast(1)
        return result.trim()
    }

    /** 多章本子的章节文件夹名，例如 "第2话 神力加身却失圣剑" */
    fun chapterDirName(index: Int, title: String): String = sanitize("第${index}话 $title")

    fun isImageFile(name: String): Boolean {
        val dot = name.lastIndexOf('.')
        if (dot < 0) return false
        return name.substring(dot + 1).lowercase(Locale.ROOT) in IMAGE_SUFFIXES
    }

    /**
     * 自然排序键：保证 "2.png" 排在 "10.png" 前面。
     * jmcomic 下载的文件名可能补零（00001.png）也可能不补零（1.png），直接按字符串排序会出错。
     */
    fun naturalKey(text: String): List<Any> {
        val parts = ArrayList<Any>()
        val lower = text.lowercase(Locale.ROOT)
        var i = 0
        while (i < lower.length) {
            if (lower[i].isDigit()) {
                var j = i
                while (j < lower.length && lower[j].isDigit()) j++
                parts.add(lower.substring(i, j).toLongOrNull() ?: 0L)
                i = j
            } else {
                var j = i
                while (j < lower.length && !lower[j].isDigit()) j++
                parts.add(lower.substring(i, j))
                i = j
            }
        }
        return parts
    }

    /** 与桌面版 files.natural_key 相同的比较方式：数字段比大小，其它字符按字符串比较 */
    val naturalOrder: Comparator<String> = Comparator { a, b ->
        val ka = naturalKey(a)
        val kb = naturalKey(b)
        val n = minOf(ka.size, kb.size)
        for (i in 0 until n) {
            val x = ka[i]
            val y = kb[i]
            val cmp = when {
                x is Long && y is Long -> x.compareTo(y)
                x is Long -> -1
                y is Long -> 1
                else -> x.toString().compareTo(y.toString())
            }
            if (cmp != 0) return@Comparator cmp
        }
        ka.size.compareTo(kb.size)
    }

    /** 文件名去掉后缀 */
    fun stem(fileName: String): String = fileName.substringBeforeLast('.', fileName)

    /** 去掉路径分隔符等非法字符，用于导出文件名 */
    fun safeFileName(name: String, fallback: String = "album"): String {
        val cleaned = sanitize(name).ifEmpty { fallback }
        return if (cleaned.length > 150) cleaned.substring(0, 150) else cleaned
    }

    /** 把 "JM1493634" / "1493634" 统一成 "1493634"；不合法返回 null */
    fun normalizeAlbumId(text: String): String? {
        val digits = Regex("\\d+").findAll(text).map { it.value }.toList()
        if (digits.size != 1) return null
        return digits[0].dropWhile { it == '0' }.ifEmpty { null }
    }

    /** 从一段文本里提取所有车牌号（空格 / 逗号 / 换行分隔），去重且保持顺序 */
    fun extractAlbumIds(text: String): List<String> {
        val result = ArrayList<String>()
        for (token in text.trim().split(Regex("[\\s,，;；、]+"))) {
            val id = normalizeAlbumId(token) ?: continue
            if (id !in result) result.add(id)
        }
        return result
    }
}
