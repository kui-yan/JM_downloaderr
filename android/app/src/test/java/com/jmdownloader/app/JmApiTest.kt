package com.jmdownloader.app

import com.jmdownloader.app.core.JmApi
import com.jmdownloader.app.core.MemoryCookieJar
import com.jmdownloader.app.core.Naming
import com.jmdownloader.app.core.Scramble
import kotlinx.coroutines.runBlocking
import okhttp3.OkHttpClient
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Assume.assumeTrue
import org.junit.Test

/**
 * 联网测试（会访问禁漫接口，默认跳过）：
 *
 *     ./gradlew :app:testDebugUnitTest -Djm.test.network=true --tests "*JmApiTest*"
 */
class JmApiTest {

    private fun api(): JmApi = JmApi(
        OkHttpClient.Builder().cookieJar(MemoryCookieJar()).build(),
    )

    @Test
    fun album_andChapter_matchJmcomicResults() = runBlocking {
        assumeTrue("需要联网，加 -Djm.test.network=true 启用", System.getProperty("jm.test.network") == "true")
        val api = api()
        val album = api.getAlbum("1493634")
        assertEquals("1493634", album.id)
        assertEquals("勇者不休息/용사는 쉴 수 없다/The Hero Cannot Rest", album.name)
        assertEquals(16, album.chapters.size)
        assertEquals("1493634", album.chapters.first().id)
        assertEquals("魔王终焉战斗未止", album.chapters.first().name)
        assertEquals(1304, album.totalPhotos)

        val chapter = api.getChapter("1493634")
        assertEquals(121, chapter.images.size)
        assertEquals("00001.webp", chapter.images.first())

        val scrambleId = api.fetchScrambleId("1493634")
        assertEquals(220980L, scrambleId)
        assertEquals(16, Scramble.stripCount(scrambleId, 1493634L, Naming.stem(chapter.images.first())))

        val bytes = api.fetchImage(api.imagePath(chapter.id, chapter.images.first()))
        assertTrue("图片应为 webp 数据", bytes.size > 1000)
        // webp 文件头：RIFF....WEBP
        assertEquals("RIFF", String(bytes, 0, 4))
        assertEquals("WEBP", String(bytes, 8, 4))
    }

    @Test
    fun missingAlbum_throwsNotFound() = runBlocking {
        assumeTrue("需要联网，加 -Djm.test.network=true 启用", System.getProperty("jm.test.network") == "true")
        val api = api()
        val error = runCatching { api.getAlbum("999999999") }.exceptionOrNull()
        assertTrue("应抛出 JmNotFoundException，实际: $error", error is com.jmdownloader.app.core.JmNotFoundException)
    }
}
