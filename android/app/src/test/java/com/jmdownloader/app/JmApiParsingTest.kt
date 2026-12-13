package com.jmdownloader.app

import com.jmdownloader.app.core.JmApi
import com.jmdownloader.app.core.JmCrypto
import com.jmdownloader.app.core.MemoryCookieJar
import kotlinx.coroutines.runBlocking
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put
import okhttp3.Interceptor
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Protocol
import okhttp3.Response
import okhttp3.ResponseBody.Companion.toResponseBody
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Assert.fail
import org.junit.Test
import javax.crypto.Cipher
import javax.crypto.spec.SecretKeySpec

/**
 * 用拦截器伪造禁漫接口的响应，不联网即可验证 [JmApi] 的解析逻辑。
 *
 * 响应格式与真实接口一致：`{"code":200,"data":"<Base64(AES-ECB 加密的 JSON)>"}`
 */
class JmApiParsingTest {

    /** 把 JSON 按接口的方式加密：AES-ECB，密钥 = md5(ts + secret) 的 32 个字符 */
    private fun encrypt(payload: String, ts: String): String {
        val keyBytes = JmCrypto.md5hex("$ts${JmCrypto.APP_DATA_SECRET}").toByteArray(Charsets.UTF_8)
        val cipher = Cipher.getInstance("AES/ECB/PKCS5Padding")
        cipher.init(Cipher.ENCRYPT_MODE, SecretKeySpec(keyBytes, "AES"))
        return java.util.Base64.getEncoder().encodeToString(cipher.doFinal(payload.toByteArray(Charsets.UTF_8)))
    }

    /** 从请求头的 tokenparam（格式 "ts,version"）里取出时间戳 */
    private fun tsOf(request: okhttp3.Request): String =
        request.header("tokenparam")?.substringBefore(',') ?: error("缺少 tokenparam 请求头")

    private fun apiWith(handler: (path: String, request: okhttp3.Request) -> String?): JmApi {
        val client = OkHttpClient.Builder()
            .cookieJar(MemoryCookieJar())
            .addInterceptor(Interceptor { chain ->
                val request = chain.request()
                val path = request.url.encodedPath
                val body = handler(path, request)
                    ?: return@Interceptor Response.Builder()
                        .request(request).protocol(Protocol.HTTP_1_1).code(404).message("not mocked")
                        .body("{}".toResponseBody("application/json".toMediaType())).build()
                val envelope = if (body == "__MISSING__") {
                    // 本子不存在：HTTP 200 但没有 data 字段
                    """{"code":200}"""
                } else {
                    val encrypted = encrypt(body, tsOf(request))
                    """{"code":200,"data":"$encrypted"}"""
                }
                Response.Builder()
                    .request(request).protocol(Protocol.HTTP_1_1).code(200).message("OK")
                    .body(envelope.toResponseBody("application/json".toMediaType()))
                    .build()
            })
            .build()
        return JmApi(client)
    }

    /** 单章本子的真实响应形态：series 为空数组，series_id 为 "0"，本子自身就是唯一章节 */
    private fun singleChapterAlbum(id: String = "1479156"): String {
        val data = buildJsonObject {
            put("id", id)
            put("name", "[舞原マツゲ] 100秒后にセックスする义姉 (COMIC ペンギンクラブ山贼版 2020年7月号)")
            put("series_id", "0")
            put("series", JsonArray(emptyList()))
            put("total_photos", 24)
        }
        return data.toString()
    }

    /** 多章本子：series 里有多项 */
    private fun multiChapterAlbum(): String {
        val series = JsonArray(listOf("1493634", "1493644", "1493645").mapIndexed { index, chapterId ->
            buildJsonObject {
                put("id", chapterId)
                put("sort", index + 1)
                put("name", "第${index + 1}话")
            }
        })
        return buildJsonObject {
            put("id", "1493634")
            put("name", "勇者不休息")
            put("series_id", "1493634")
            put("series", series)
            put("total_photos", 1304)
        }.toString()
    }

    @Test
    fun singleChapterAlbum_getsItselfAsTheOnlyChapter() = runBlocking {
        // 回归测试：单章本子的 series 为空，以前会被解析成 0 个章节 → 不生成下载任务 → 入库一条 0 页的空记录
        val api = apiWith { path, _ -> if (path == "/album") singleChapterAlbum() else null }
        val album = api.getAlbum("1479156")
        assertEquals("1479156", album.id)
        assertEquals(1, album.chapters.size)
        assertEquals("1479156", album.chapters.single().id)
        assertEquals(24, album.totalPhotos)
    }

    @Test
    fun multiChapterAlbum_keepsSeriesOrder() = runBlocking {
        val api = apiWith { path, _ -> if (path == "/album") multiChapterAlbum() else null }
        val album = api.getAlbum("1493634")
        assertEquals(3, album.chapters.size)
        assertEquals(listOf("1493634", "1493644", "1493645"), album.chapters.map { it.id })
    }

    @Test
    fun chapterImages_areFlattenedFromNestedArray() = runBlocking {
        // 真实接口的 images 有时是 [["00001.webp", ...]] 的嵌套形式
        val chapter = buildJsonObject {
            put("id", "1479156")
            put("name", "第1话")
            put("images", JsonArray(listOf(JsonArray(listOf(JsonPrimitive("00001.webp"), JsonPrimitive("00002.webp"))))))
        }.toString()
        val api = apiWith { path, _ -> if (path == "/chapter") chapter else null }
        val info = api.getChapter("1479156")
        assertEquals(listOf("00001.webp", "00002.webp"), info.images)
    }

    @Test
    fun chapterIdOfSingleAlbum_resolvesToItself() = runBlocking {
        // 单章本子用本子 ID 查询章节，必须能拿到图片列表
        val chapter = buildJsonObject {
            put("id", "1479156")
            put("name", "")
            put("images", JsonArray(listOf(JsonPrimitive("00001.webp"), JsonPrimitive("00002.webp"))))
        }.toString()
        val api = apiWith { path, _ -> if (path == "/chapter") chapter else null }
        val info = api.getChapter("1479156")
        assertEquals("1479156", info.id)
        assertEquals(2, info.images.size)
    }

    @Test
    fun missingAlbum_isReportedAsNotFound() = runBlocking {
        // 真实接口对本子不存在的情况返回 HTTP 200，但 data 字段缺失
        val api = apiWith { path, _ -> if (path == "/album") "__MISSING__" else null }
        try {
            api.getAlbum("999999999")
            fail("应当抛出 JmNotFoundException")
        } catch (e: com.jmdownloader.app.core.JmNotFoundException) {
            assertTrue(e.message.orEmpty().isNotEmpty())
        }
    }

    @Test
    fun networkFailure_isRetriedOnEveryDomainThenRaised() = runBlocking {
        // 所有域名都失败时，应当抛出最后一次的网络错误，而不是被误报成「本子不存在」
        var calls = 0
        val client = OkHttpClient.Builder()
            .cookieJar(MemoryCookieJar())
            .addInterceptor(Interceptor { chain ->
                calls += 1
                throw java.io.IOException("模拟网络中断")
            })
            .build()
        val api = JmApi(client)
        try {
            api.getAlbum("1479156")
            fail("应当抛出异常")
        } catch (e: com.jmdownloader.app.core.JmNotFoundException) {
            fail("网络错误不应被误报成本子不存在")
        } catch (e: Exception) {
            assertTrue("应当按域名数量重试，实际请求 $calls 次", calls >= JmApi.API_DOMAINS.size)
        }
    }
}
