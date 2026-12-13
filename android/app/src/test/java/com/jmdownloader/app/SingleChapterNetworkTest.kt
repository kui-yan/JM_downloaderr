package com.jmdownloader.app

import com.jmdownloader.app.core.JmApi
import com.jmdownloader.app.core.MemoryCookieJar
import kotlinx.coroutines.runBlocking
import okhttp3.OkHttpClient
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Assume.assumeTrue
import org.junit.Test

/** 联网回归测试：单章本子（真机上出问题的 JM1479156 / JM1492927）必须能拿到图片列表 */
class SingleChapterNetworkTest {
    @Test
    fun singleChapterAlbums_returnImages() = runBlocking {
        assumeTrue("需要联网，加 -Djm.test.network=true 启用", System.getProperty("jm.test.network") == "true")
        val api = JmApi(OkHttpClient.Builder().cookieJar(MemoryCookieJar()).build())
        for ((id, minPages) in listOf("1479156" to 10, "1492927" to 5)) {
            val album = api.getAlbum(id)
            assertEquals("JM$id 应恰好有 1 个章节", 1, album.chapters.size)
            assertEquals("JM$id 的章节 id 应是本子自身", id, album.chapters.single().id)
            val chapter = api.getChapter(album.chapters.single().id)
            assertTrue("JM$id 应有图片列表，实际 ${chapter.images.size} 张", chapter.images.size >= minPages)
            println("[network] JM$id: 章节=${album.chapters.size}, 图片=${chapter.images.size} 张, 首图=${chapter.images.first()}")
        }
    }
}
