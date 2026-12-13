package com.jmdownloader.app.core

import java.io.File

/** 修改下载位置：把已下载本子的文件夹搬到新目录（数据库里记录的是相对路径，不用改） */
object Storage {

    class MoveException(message: String) : Exception(message)

    /** 该本子在下载根目录下占据的顶层文件夹（相对路径） */
    fun albumRootDirs(album: Album): List<String> =
        if (album.dir.isEmpty() || album.dir == ".") {
            album.chapters.filter { it.isNotEmpty() && !it.startsWith("/") && !it.startsWith("\\") }
        } else {
            listOf(album.dir)
        }

    fun isSubdirectory(child: File, parent: File): Boolean {
        val childPath = child.canonicalPath
        val parentPath = parent.canonicalPath
        return childPath != parentPath && childPath.startsWith("$parentPath${File.separator}")
    }

    /**
     * 把所有本子从 oldBase 搬到 newBase。
     *
     * @return 搬迁过程中出现的问题描述（为空表示全部成功）
     */
    fun moveDownloadDir(oldBase: File, newBase: File, albums: List<Album>, onProgress: (String) -> Unit = {}): List<String> {
        if (isSubdirectory(newBase, oldBase)) throw MoveException("新位置不能在当前下载目录的内部")
        if (!newBase.exists() && !newBase.mkdirs()) throw MoveException("无法创建新目录")
        val problems = ArrayList<String>()
        val total = albums.size
        albums.forEachIndexed { index, album ->
            onProgress("(${index + 1}/$total) ${album.name}")
            for (rel in albumRootDirs(album)) {
                val src = File(oldBase, rel)
                if (!src.exists()) continue
                try {
                    mergeMove(src, File(newBase, rel))
                } catch (e: Exception) {
                    problems.add("${album.name}: ${e.message}")
                }
            }
        }
        return problems
    }

    /** 把 src 移动到 dst；dst 已存在时合并内容（同名文件视为同一文件） */
    private fun mergeMove(src: File, dst: File) {
        if (!dst.exists()) {
            dst.parentFile?.mkdirs()
            if (src.renameTo(dst)) return
            // 跨存储位置时无法重命名，改为复制后删除
            copyRecursively(src, dst)
            src.deleteRecursively()
            return
        }
        if (src.isDirectory) {
            src.listFiles()?.forEach { mergeMove(it, File(dst, it.name)) }
            src.delete()
        } else {
            src.copyTo(dst, overwrite = true)
            src.delete()
        }
    }

    private fun copyRecursively(src: File, dst: File) {
        if (src.isDirectory) {
            dst.mkdirs()
            src.listFiles()?.forEach { copyRecursively(it, File(dst, it.name)) }
        } else {
            dst.parentFile?.mkdirs()
            src.copyTo(dst, overwrite = true)
        }
    }

    fun dirSize(file: File): Long {
        if (!file.exists()) return 0
        return file.walkTopDown().filter { it.isFile }.sumOf { it.length() }
    }
}
