package com.jmdownloader.app.core

import android.content.ContentValues
import android.content.Context
import android.database.sqlite.SQLiteDatabase
import android.database.sqlite.SQLiteOpenHelper
import android.database.DatabaseUtils
import kotlinx.serialization.builtins.ListSerializer
import kotlinx.serialization.builtins.serializer
import kotlinx.serialization.json.Json
import java.io.File
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

/** 仓库中的一个本子 */
data class Album(
    val id: String,
    val name: String,            // 本子文件夹名（显示的名字）
    val title: String,           // 网站原始标题
    val dir: String,             // 相对下载根目录的文件夹，"." 表示就是根目录
    val chapters: List<String>, // 章节子文件夹（相对 dir，按顺序），单章本子为空
    val chapterCount: Int,
    val pageCount: Int,
    val coverPath: String?,
    val addedAt: String,
) {
    /** 带 JM 前缀的车牌号，用于显示；本地本子（拿不到车牌号）返回「本地」 */
    val jmId: String get() = if (isLocal) "本地" else "JM$id"

    /** 是否为「只有文件夹、没有车牌号」的本地本子（例如手动放进下载目录的） */
    val isLocal: Boolean get() = !id.toCharArray().all { it.isDigit() } || id.isEmpty()

    fun albumDir(baseDir: File): File = if (dir.isEmpty() || dir == ".") baseDir else File(baseDir, dir)

    /** 按阅读顺序返回所有章节文件夹；单章本子返回 [本子文件夹] */
    fun chapterDirs(baseDir: File): List<File> {
        val root = albumDir(baseDir)
        if (chapters.isEmpty()) return listOf(root)
        return chapters.map { File(root, it) }
    }
}

/**
 * 仓库数据库（SQLite），表结构与桌面版一致。
 * 图片保存在下载目录里由下载器创建的文件夹中，这里只记录相对路径，
 * 这样「修改下载位置」时只需要搬文件夹。
 */
class LibraryDb(context: Context) : SQLiteOpenHelper(context, DB_NAME, null, DB_VERSION) {

    companion object {
        private const val DB_NAME = "library.db"
        private const val DB_VERSION = 1
        private val json = Json
    }

    override fun onCreate(db: SQLiteDatabase) {
        db.execSQL(
            """
            CREATE TABLE albums (
                id            TEXT PRIMARY KEY,
                name          TEXT NOT NULL,
                title         TEXT NOT NULL,
                dir           TEXT NOT NULL,
                chapters      TEXT NOT NULL,
                chapter_count INTEGER NOT NULL DEFAULT 1,
                page_count    INTEGER NOT NULL DEFAULT 0,
                cover_path    TEXT,
                added_at      TEXT NOT NULL
            )
            """.trimIndent()
        )
    }

    override fun onUpgrade(db: SQLiteDatabase, oldVersion: Int, newVersion: Int) = Unit

    /** 新增或更新；重复下载时保留最初的添加时间 */
    fun upsert(album: Album) {
        val now = SimpleDateFormat("yyyy-MM-dd HH:mm:ss", Locale.ROOT).format(Date())
        val values = ContentValues().apply {
            put("id", album.id)
            put("name", album.name)
            put("title", album.title)
            put("dir", album.dir)
            put("chapters", json.encodeToString(ListSerializer(String.serializer()), album.chapters))
            put("chapter_count", album.chapterCount)
            put("page_count", album.pageCount)
            put("cover_path", album.coverPath)
            put("added_at", now)
        }
        // 不使用 UPSERT 语法（ON CONFLICT DO UPDATE 需要 SQLite 3.24+，旧手机不支持）：
        // 先尝试插入（已存在则忽略），再更新除添加时间外的字段
        val db = writableDatabase
        db.beginTransaction()
        try {
            db.insertWithOnConflict("albums", null, values, SQLiteDatabase.CONFLICT_IGNORE)
            db.update(
                "albums", ContentValues().apply {
                    put("name", album.name)
                    put("title", album.title)
                    put("dir", album.dir)
                    put("chapters", values.getAsString("chapters"))
                    put("chapter_count", album.chapterCount)
                    put("page_count", album.pageCount)
                    put("cover_path", album.coverPath)
                },
                "id = ?", arrayOf(album.id),
            )
            db.setTransactionSuccessful()
        } finally {
            db.endTransaction()
        }
    }

    fun get(id: String): Album? = readableDatabase.query("albums", null, "id = ?", arrayOf(id), null, null, null).use { cursor ->
        if (!cursor.moveToFirst()) return@use null
        cursor.toAlbum()
    }

    fun list(): List<Album> {
        val result = ArrayList<Album>()
        readableDatabase.query("albums", null, null, null, null, null, "added_at DESC, id DESC").use { cursor ->
            while (cursor.moveToNext()) result.add(cursor.toAlbum())
        }
        return result
    }

    fun remove(id: String) {
        writableDatabase.delete("albums", "id = ?", arrayOf(id))
    }

    /** 清空仓库记录（不删除下载目录里的文件），返回清掉的条数 */
    fun clearAll(): Int = writableDatabase.use { db ->
        db.beginTransaction()
        try {
            val count = DatabaseUtils.queryNumEntries(db, "albums").toInt()
            db.delete("albums", null, null)
            db.setTransactionSuccessful()
            count
        } finally {
            db.endTransaction()
        }
    }

    private fun android.database.Cursor.toAlbum(): Album {
        val rawChapters = getString(getColumnIndexOrThrow("chapters"))
        val chapters = runCatching { json.decodeFromString(ListSerializer(String.serializer()), rawChapters) }.getOrDefault(emptyList())
        return Album(
            id = getString(getColumnIndexOrThrow("id")),
            name = getString(getColumnIndexOrThrow("name")),
            title = getString(getColumnIndexOrThrow("title")),
            dir = getString(getColumnIndexOrThrow("dir")),
            chapters = chapters,
            chapterCount = getInt(getColumnIndexOrThrow("chapter_count")),
            pageCount = getInt(getColumnIndexOrThrow("page_count")),
            coverPath = getString(getColumnIndexOrThrow("cover_path")),
            addedAt = getString(getColumnIndexOrThrow("added_at")),
        )
    }
}

/** 列出文件夹里的图片（不递归），按自然顺序排序 */
fun listImages(folder: File): List<File> {
    if (!folder.isDirectory) return emptyList()
    return folder.listFiles()?.filter { it.isFile && Naming.isImageFile(it.name) }
        ?.sortedWith(compareBy(Naming.naturalOrder) { it.name }) ?: emptyList()
}

/** 列出子文件夹，按自然顺序排序 */
fun listSubfolders(folder: File): List<File> =
    folder.listFiles()?.filter { it.isDirectory }?.sortedWith(compareBy(Naming.naturalOrder) { it.name }) ?: emptyList()

/** 按阅读顺序返回本子的所有页面文件 */
fun listAlbumPages(baseDir: File, album: Album): List<File> {
    if (!album.albumDir(baseDir).isDirectory) return emptyList<File>()
    val result = ArrayList<File>()
    for (chapter in album.chapterDirs(baseDir)) result.addAll(listImages(chapter))
    if (result.isEmpty() && album.chapters.isEmpty()) {
        // 兼容：没有章节信息但磁盘上有子文件夹
        for (sub in listSubfolders(album.albumDir(baseDir))) result.addAll(listImages(sub))
    }
    return result
}

// ---------------- 本子文件夹自带的元数据（album.json），与桌面版格式一致 ----------------

const val META_FILENAME = "album.json"

/** album.json 的内容。桌面版写出的字段这里都有，读取时忽略未知字段。 */
@kotlinx.serialization.Serializable
data class AlbumMeta(
    val id: String,
    val name: String,
    val title: String,
    val dir: String = "",
    val chapters: List<String> = emptyList(),
    @kotlinx.serialization.SerialName("chapter_count") val chapterCount: Int = 1,
    @kotlinx.serialization.SerialName("page_count") val pageCount: Int = 0,
)

private val metaJson = Json { ignoreUnknownKeys = true; encodeDefaults = true; prettyPrint = true }

/** 读取本子文件夹里的 album.json；不存在或损坏时返回 null */
fun readAlbumMeta(albumDir: File): AlbumMeta? {
    val file = File(albumDir, META_FILENAME)
    if (!file.isFile) return null
    return runCatching { metaJson.decodeFromString(AlbumMeta.serializer(), file.readText()) }.getOrNull()
}

/** 把本子的车牌号与章节结构写进本子文件夹，方便换设备后重建仓库 */
fun writeAlbumMeta(albumDir: File, album: Album) {
    val meta = AlbumMeta(
        id = album.id,
        name = album.name,
        title = album.title,
        dir = album.dir,
        chapters = album.chapters,
        chapterCount = album.chapterCount,
        pageCount = album.pageCount,
    )
    val file = File(albumDir, META_FILENAME)
    albumDir.mkdirs()
    val tmp = File(albumDir, "$META_FILENAME.tmp")
    tmp.writeText(metaJson.encodeToString(AlbumMeta.serializer(), meta))
    if (file.exists()) file.delete()
    if (!tmp.renameTo(file)) {
        tmp.copyTo(file, overwrite = true)
        tmp.delete()
    }
}

/** 没有车牌号的本地本子：用文件夹名的哈希生成一个稳定的 id（与桌面版规则相同） */
fun localAlbumId(folderName: String): String {
    val digest = java.security.MessageDigest.getInstance("SHA-1").digest(folderName.toByteArray(Charsets.UTF_8))
    return "local-" + digest.joinToString("") { "%02x".format(it) }.substring(0, 12)
}

/**
 * 扫描磁盘上的本子文件夹，推断章节结构。
 *
 * @return 章节子文件夹名列表 to 页面总数；单章本子的章节列表为空
 */
fun scanAlbumFolder(albumDir: File): Pair<List<String>, Int> {
    if (!albumDir.isDirectory) return emptyList<String>() to 0
    val top = listImages(albumDir)
    if (top.isNotEmpty()) return emptyList<String>() to top.size
    val chapters = ArrayList<String>()
    var total = 0
    for (sub in listSubfolders(albumDir)) {
        val n = listImages(sub).size
        if (n > 0) {
            chapters.add(sub.name)
            total += n
        }
    }
    return chapters to total
}

/**
 * 扫描下载目录，把磁盘上的本子文件夹重新登记进仓库。
 *
 * - 每个一级子文件夹视作一个本子；
 * - 优先读取文件夹里的 album.json（车牌号、标题、章节结构）；
 * - 没有元数据时按文件夹名生成「本地」条目，章节结构从磁盘推断；
 * - 空文件夹（没有图片）自动跳过。
 *
 * @param onProgress (已处理文件夹数, 总文件夹数)
 * @return 成功登记的本子数量
 */
fun rebuildFromDisk(
    baseDir: File,
    db: LibraryDb,
    coversDir: File,
    onProgress: (Int, Int) -> Unit = { _, _ -> },
): Int {
    baseDir.mkdirs()
    val folders = baseDir.listFiles()
        ?.filter { it.isDirectory && !it.name.startsWith(".") }
        ?.sortedBy { it.name }
        ?: emptyList()
    var count = 0
    folders.forEachIndexed { index, folder ->
        onProgress(index + 1, folders.size)
        val meta = readAlbumMeta(folder)
        val (scannedChapters, pageCount) = scanAlbumFolder(folder)
        if (pageCount == 0) return@forEachIndexed  // 空文件夹
        val albumId = meta?.id?.trim().orEmpty().ifEmpty { localAlbumId(folder.name) }
        // 章节结构优先用 album.json 里记录的，其次用磁盘扫描出来的
        var chapters = meta?.chapters?.filter { it.isNotEmpty() && it != "." }.orEmpty().ifEmpty { scannedChapters }
        if (chapters.size <= 1) chapters = emptyList()
        val firstPage = listAlbumPages(baseDir, Album(albumId, folder.name, folder.name, folder.name, chapters, 0, 0, null, "")).firstOrNull()
        val cover = File(coversDir, "$albumId.jpg")
        val coverPath = if (firstPage != null && Images.makeThumbnail(firstPage, cover)) cover.absolutePath else null
        val record = Album(
            id = albumId,
            name = folder.name,
            title = meta?.title?.trim().orEmpty().ifEmpty { folder.name },
            dir = folder.name,
            chapters = chapters,
            chapterCount = maxOf(1, chapters.size),
            pageCount = pageCount,
            coverPath = coverPath,
            addedAt = "",
        )
        db.upsert(record)
        runCatching { writeAlbumMeta(folder, record) }
        count += 1
    }
    return count
}
