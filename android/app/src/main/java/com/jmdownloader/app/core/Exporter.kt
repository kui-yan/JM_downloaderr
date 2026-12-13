package com.jmdownloader.app.core

import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.withContext
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.Json
import org.apache.commons.compress.archivers.sevenz.SevenZMethod
import org.apache.commons.compress.archivers.sevenz.SevenZOutputFile
import java.io.File

@Serializable
data class ShelfItem(val id: String, val jmId: String, val name: String)

/** 导出：漫画架（名单 + 车牌号）与本子（.7z） */
object Exporter {

    /** 按扩展名决定格式：.json / .csv / 其它（.txt，制表符分隔） */
    fun exportShelf(albums: List<Album>, target: File): File {
        target.parentFile?.mkdirs()
        val items = albums.map { ShelfItem(it.id, it.jmId, it.name) }
        when (target.extension.lowercase()) {
            "json" -> {
                val json = Json { prettyPrint = true }
                val payload = json.encodeToString(
                    kotlinx.serialization.builtins.ListSerializer(ShelfItem.serializer()), items,
                )
                target.writeText(payload, Charsets.UTF_8)
            }
            "csv" -> {
                // 带 BOM，方便用 Excel 打开
                val sb = StringBuilder("\uFEFF车牌号,名字\r\n")
                for (item in items) sb.append(csv(item.jmId)).append(',').append(csv(item.name)).append("\r\n")
                target.writeText(sb.toString(), Charsets.UTF_8)
            }
            else -> {
                val lines = items.joinToString("\n") { "${it.jmId}\t${it.name}" }
                target.writeText(if (lines.isEmpty()) "" else "$lines\n", Charsets.UTF_8)
            }
        }
        return target
    }

    private fun csv(text: String): String =
        if (text.any { it == ',' || it == '"' || it == '\n' || it == '\r' }) "\"${text.replace("\"", "\"\"")}\"" else text

    /**
     * 把每个本子打包成一个独立的 .7z 文件。
     *
     * @param compress true 使用 LZMA2 压缩（慢、体积略小）；false 仅打包不压缩
     *                 （图片本身已是压缩格式，体积几乎不变，速度快很多）
     */
    suspend fun exportAlbums(
        albums: List<Album>,
        baseDir: File,
        outDir: File,
        compress: Boolean,
        onProgress: (String) -> Unit = {},
    ): List<File> = withContext(Dispatchers.IO) {
        outDir.mkdirs()
        val method = if (compress) SevenZMethod.LZMA2 else SevenZMethod.COPY
        val produced = ArrayList<File>()
        val usedNames = HashSet<String>()
        val total = albums.size
        albums.forEachIndexed { index, album ->
            currentCoroutineContext().ensureActive()
            onProgress("(${index + 1}/$total) ${album.name}")
            val roots = archiveRoots(album, baseDir)
            if (roots.isEmpty()) return@forEachIndexed
            var stem = Naming.safeFileName(album.name, "JM${album.id}")
            if (!usedNames.add(stem)) {
                stem = "$stem (JM${album.id})"
                usedNames.add(stem)
            }
            val target = File(outDir, "$stem.7z")
            val tmp = File(outDir, "$stem.7z.tmp")
            try {
                SevenZOutputFile(tmp).use { archive ->
                    archive.setContentCompression(method)
                    for (root in roots) {
                        addRecursively(archive, root, root.name)
                    }
                }
                if (target.exists()) target.delete()
                if (!tmp.renameTo(target)) {
                    tmp.copyTo(target, overwrite = true)
                    tmp.delete()
                }
                produced.add(target)
            } catch (e: Exception) {
                tmp.delete()
                throw Exception("导出「${album.name}」失败: ${e.message}", e)
            }
        }
        produced
    }

    private fun archiveRoots(album: Album, baseDir: File): List<File> =
        if (album.dir == "." || album.dir.isEmpty()) {
            album.chapters.filter { !it.startsWith("/") && !it.startsWith("\\") }.map { File(baseDir, it) }.filter { it.isDirectory }
        } else {
            listOf(album.albumDir(baseDir)).filter { it.isDirectory }
        }

    private fun addRecursively(archive: SevenZOutputFile, file: File, entryName: String) {
        if (file.isDirectory) {
            val children = file.listFiles()?.sortedBy { it.name.lowercase() } ?: return
            for (child in children) {
                addRecursively(archive, child, "$entryName/${child.name}")
            }
        } else {
            archive.putArchiveEntry(archive.createArchiveEntry(file, entryName))
            file.inputStream().use { input ->
                val buffer = ByteArray(64 * 1024)
                while (true) {
                    val read = input.read(buffer)
                    if (read < 0) break
                    archive.write(buffer, 0, read)
                }
            }
            archive.closeArchiveEntry()
        }
    }
}
