package com.jmdownloader.app

import android.content.Context
import androidx.test.core.app.ApplicationProvider
import com.jmdownloader.app.core.Album
import com.jmdownloader.app.core.Exporter
import com.jmdownloader.app.core.LibraryDb
import com.jmdownloader.app.core.Naming
import com.jmdownloader.app.core.Storage
import com.jmdownloader.app.core.listImages
import com.jmdownloader.app.core.localAlbumId
import com.jmdownloader.app.core.readAlbumMeta
import com.jmdownloader.app.core.rebuildFromDisk
import com.jmdownloader.app.core.scanAlbumFolder
import com.jmdownloader.app.core.writeAlbumMeta
import kotlinx.coroutines.runBlocking
import org.apache.commons.compress.archivers.sevenz.SevenZFile
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Assert.assertThrows
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import java.io.File

class NamingTest {
    @Test
    fun naturalOrder_sortsNumbersCorrectly() {
        val names = listOf("10.png", "2.png", "1.png", "00003.png", "00012.png", "1.jpg")
        assertEquals(listOf("1.jpg", "1.png", "2.png", "00003.png", "10.png", "00012.png"), names.sortedWith(Naming.naturalOrder))
        val dirs = listOf("第10话 a", "第2话 b", "第1话 c", "第16话 d")
        assertEquals(listOf("第1话 c", "第2话 b", "第10话 a", "第16话 d"), dirs.sortedWith(Naming.naturalOrder))
    }

    @Test
    fun extractAlbumIds_handlesPrefixesAndSeparators() {
        assertEquals(listOf("1493634", "123", "456"), Naming.extractAlbumIds("JM1493634, 123 jm456"))
        assertEquals("12345", Naming.normalizeAlbumId("JM12345"))
        assertEquals(null, Naming.normalizeAlbumId("jm00"))
        assertEquals(null, Naming.normalizeAlbumId("abc"))
    }

    @Test
    fun sanitize_replacesForbiddenCharacters() {
        assertEquals("勇者不休息_용사는 쉴 수 없다_The Hero Cannot Rest", Naming.sanitize("勇者不休息/용사는 쉴 수 없다/The Hero Cannot Rest"))
        assertEquals("a_b_c", Naming.sanitize("a:b?c"))
        assertEquals("name", Naming.sanitize("name..."))
        assertEquals("第2话 标题", Naming.chapterDirName(2, "标题"))
    }
}

class ExporterTest {
    @get:Rule
    val tmp = TemporaryFolder()

    private fun album(id: String, dir: String, chapters: List<String> = emptyList()) = Album(
        id = id, name = "测试本子$id", title = "title", dir = dir, chapters = chapters,
        chapterCount = maxOf(1, chapters.size), pageCount = 3, coverPath = null, addedAt = "",
    )

    @Test
    fun exportShelf_jsonMatchesDesktopFormat() {
        val target = File(tmp.root, "shelf.json")
        Exporter.exportShelf(listOf(album("1493634", "测试本子")), target)
        val text = target.readText()
        assertTrue(text.contains("\"id\": \"1493634\""))
        assertTrue(text.contains("\"jmId\": \"JM1493634\""))
        assertTrue(text.contains("\"name\": \"测试本子1493634\""))
    }

    @Test
    fun exportShelf_csvAndTxt() {
        val csv = Exporter.exportShelf(listOf(album("1", "x")), File(tmp.root, "shelf.csv"))
        assertEquals("车牌号,名字", csv.readText().removePrefix("\uFEFF").lineSequence().first())
        val txt = Exporter.exportShelf(listOf(album("1", "x")), File(tmp.root, "shelf.txt"))
        assertTrue(txt.readText().startsWith("JM1\t"))
    }

    @Test
    fun exportAlbums_producesReadableSevenZip() = runBlocking {
        val base = tmp.newFolder("downloads")
        val chapter = File(base, "测试本子/第1话 测试").apply { mkdirs() }
        for (i in 1..3) File(chapter, "$i.png").writeBytes(ByteArray(i * 10))
        val out = tmp.newFolder("out")
        val produced = Exporter.exportAlbums(listOf(album("999", "测试本子", listOf("第1话 测试"))), base, out, compress = false)
        assertEquals("测试本子999.7z", produced.single().name)
        val sizes = HashMap<String, Int>()
        SevenZFile.builder().setFile(produced.single()).get().use { archive ->
            var entry = archive.nextEntry
            while (entry != null) {
                var total = 0
                val buffer = ByteArray(64 * 1024)
                while (true) {
                    val n = archive.read(buffer)
                    if (n < 0) break
                    total += n
                }
                sizes[entry.name] = total
                entry = archive.nextEntry
            }
        }
        assertEquals(mapOf("测试本子/第1话 测试/1.png" to 10, "测试本子/第1话 测试/2.png" to 20, "测试本子/第1话 测试/3.png" to 30), sizes)

        val producedLzma = Exporter.exportAlbums(listOf(album("999", "测试本子", listOf("第1话 测试"))), base, tmp.newFolder("out2"), compress = true)
        assertTrue(producedLzma.single().length() > 0)
    }
}

class StorageTest {
    @get:Rule
    val tmp = TemporaryFolder()

    @Test
    fun moveDownloadDir_movesAlbumFolders() {
        val old = tmp.newFolder("old")
        val new = File(tmp.root, "new")
        val chapter = File(old, "测试本子/第1话 测试").apply { mkdirs() }
        File(chapter, "1.png").writeText("x")
        val album = Album("1", "测试本子", "t", "测试本子", listOf("第1话 测试"), 1, 1, null, "")
        val problems = Storage.moveDownloadDir(old, new, listOf(album))
        assertTrue(problems.isEmpty())
        assertTrue(File(new, "测试本子/第1话 测试/1.png").isFile)
        assertTrue(!File(old, "测试本子").exists())
        // 目标已存在同名文件夹时合并
        chapter.mkdirs()
        File(chapter, "2.png").writeText("y")
        Storage.moveDownloadDir(old, new, listOf(album))
        assertTrue(File(new, "测试本子/第1话 测试/2.png").isFile)
        assertEquals(2, listImages(File(new, "测试本子/第1话 测试")).size)
    }

    @Test
    fun moveDownloadDir_rejectsNestedLocation() {
        val old = tmp.newFolder("old")
        val nested = File(old, "inner")
        assertThrows(Storage.MoveException::class.java) {
            Storage.moveDownloadDir(old, nested, emptyList())
        }
    }
}

/** album.json 读写、从下载目录重建仓库（与桌面版 core_tests.test_rebuild_from_disk 对应） */
@RunWith(RobolectricTestRunner::class)
class LibraryRebuildTest {
    @get:Rule
    val tmp = TemporaryFolder()

    private val context: Context = ApplicationProvider.getApplicationContext()

    /** 写一张 8x8 的 PNG 到指定位置 */
    private fun makeImage(file: File) {
        val bitmap = android.graphics.Bitmap.createBitmap(8, 8, android.graphics.Bitmap.Config.ARGB_8888)
        bitmap.eraseColor(android.graphics.Color.rgb(200, 80, 100))
        file.parentFile?.mkdirs()
        file.outputStream().use { bitmap.compress(android.graphics.Bitmap.CompressFormat.PNG, 100, it) }
        bitmap.recycle()
    }

    @Test
    fun localAlbumId_isStableAndMatchesDesktop() {
        val a = localAlbumId("本地本子")
        assertEquals(a, localAlbumId("本地本子"))
        assertTrue(a.startsWith("local-") && a.length == "local-".length + 12)
        // 与桌面版 library._local_album_id 规则一致：sha1(文件夹名) 前 12 位
        assertEquals("local-f8b2f2d8e216", a)
    }

    @Test
    fun scanAlbumFolder_detectsChaptersAndPages() {
        val album = tmp.newFolder("多章本子")
        for (chapter in listOf("第1话 甲", "第2话 乙")) {
            makeImage(File(album, "$chapter/00001.png"))
            makeImage(File(album, "$chapter/00002.png"))
        }
        val (chapters, pages) = scanAlbumFolder(album)
        assertEquals(listOf("第1话 甲", "第2话 乙"), chapters)
        assertEquals(4, pages)

        val single = tmp.newFolder("单章本子")
        makeImage(File(single, "1.png"))
        val (singleChapters, singlePages) = scanAlbumFolder(single)
        assertEquals(emptyList<String>(), singleChapters)
        assertEquals(1, singlePages)
    }

    @Test
    fun rebuildFromDisk_readsMetaAndRegistersLocalAlbums() {
        val base = tmp.newFolder("downloads")
        val covers = tmp.newFolder("covers")
        val db = LibraryDb(context)
        // a) 带 album.json 的本子（从电脑拷来的）
        val metaDir = File(base, "带元数据的本子").apply { mkdirs() }
        for (chapter in listOf("第1话 甲", "第2话 乙")) makeImage(File(metaDir, "$chapter/00001.png"))
        File(metaDir, "album.json").writeText(
            """{"id":"123456","name":"带元数据的本子","title":"原始标题","dir":"带元数据的本子",
               "chapters":["第1话 甲","第2话 乙"],"chapter_count":2,"page_count":2}""",
        )
        // b) 没有元数据的本地文件夹
        val localDir = File(base, "本地本子").apply { mkdirs() }
        for (i in listOf(1, 2, 10)) makeImage(File(localDir, "$i.png"))

        val count = rebuildFromDisk(base, db, covers)
        assertEquals(2, count)
        val albums = db.list().associateBy { it.name }
        val meta = albums["带元数据的本子"]!!
        assertEquals("123456", meta.id)
        assertEquals("原始标题", meta.title)
        assertEquals(listOf("第1话 甲", "第2话 乙"), meta.chapters)
        assertEquals(2, meta.pageCount)
        assertNotNull(meta.coverPath)
        assertTrue(File(meta.coverPath!!).isFile)
        val local = albums["本地本子"]!!
        assertTrue(local.isLocal)
        assertEquals("本地", local.jmId)
        assertEquals(3, local.pageCount)
        assertTrue(local.id.startsWith("local-"))
        // 重建时为本地本子补写了 album.json
        assertNotNull(readAlbumMeta(localDir))
    }

    @Test
    fun rebuildFromDisk_skipsEmptyFoldersAndIsRepeatable() {
        val base = tmp.newFolder("downloads")
        val covers = tmp.newFolder("covers")
        val db = LibraryDb(context)
        val albumDir = File(base, "本子A").apply { mkdirs() }
        makeImage(File(albumDir, "1.png"))
        File(base, "空文件夹").mkdirs()
        File(base, "说明.txt").writeText("not an album")

        assertEquals(1, rebuildFromDisk(base, db, covers))
        val first = db.list().single()
        // 再次重建：不重复、添加时间保留
        assertEquals(1, rebuildFromDisk(base, db, covers))
        val again = db.list().single()
        assertEquals(1, db.list().size)
        assertEquals(first.addedAt, again.addedAt)
        // 清空仓库只删记录
        assertEquals(1, db.clearAll())
        assertTrue(db.list().isEmpty())
        assertTrue(File(albumDir, "1.png").isFile)
    }

    @Test
    fun writeAndReadAlbumMeta_roundTrip() {
        val dir = tmp.newFolder("album")
        val album = Album("999", "本子", "标题", "本子", listOf("第1话"), 1, 3, null, "")
        writeAlbumMeta(dir, album)
        val meta = readAlbumMeta(dir)
        assertNotNull(meta)
        assertEquals("999", meta!!.id)
        assertEquals(listOf("第1话"), meta.chapters)
        assertEquals(3, meta.pageCount)
        // 损坏的元数据返回 null 而不是抛异常
        File(dir, "album.json").writeText("{not json")
        assertNull(readAlbumMeta(dir))
    }
}
