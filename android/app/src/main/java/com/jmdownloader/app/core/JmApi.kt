package com.jmdownloader.app.core

import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.intOrNull
import kotlinx.serialization.json.jsonPrimitive
import okhttp3.Cookie
import okhttp3.CookieJar
import okhttp3.HttpUrl
import okhttp3.OkHttpClient
import okhttp3.Request
import java.util.concurrent.ConcurrentHashMap
import java.util.concurrent.atomic.AtomicBoolean

/** 章节的基本信息（来自本子详情） */
data class ChapterBrief(val id: String, val sort: Int, val name: String)

/** 本子信息 */
data class AlbumInfo(
    val id: String,
    val name: String,
    val chapters: List<ChapterBrief>,
    val totalPhotos: Int,
)

/** 章节详情（包含图片文件名列表） */
data class ChapterInfo(val id: String, val name: String, val images: List<String>)

/** 请求的本子不存在 */
class JmNotFoundException(message: String) : Exception(message)

/**
 * 禁漫移动端 API（与 jmcomic 的 api 实现保持一致）：
 *  - 请求头带 token / tokenparam；返回数据是 AES 加密后的 Base64 文本
 *  - 多个域名自动切换，优先使用失败次数最少的域名
 *  - 图片从图床域名下载，同样支持切换
 */
class JmApi(private val client: OkHttpClient) {

    companion object {
        val API_DOMAINS: List<String> = listOf(
            "www.cdngwc.cc", "www.cdnutc.club", "www.cdnutc.cc",
            "www.cdngwc.net", "www.cdngwc.club", "www.cdnhjk.net",
        )
        val IMAGE_DOMAINS: List<String> = listOf(
            "cdn-msp.jmdanjonproxy.vip", "cdn-msp2.jmdanjonproxy.vip", "cdn-msp.jmdanjonproxy.xyz",
            "cdn-msp12.jmdanjonproxy.xyz", "cdn-msp.jmapiproxy1.cc", "cdn-msp.jmapiproxy2.cc",
            "cdn-msp.jmapiproxy3.cc",
        )
        /** 获取最新 API 域名的地址 */
        private val DOMAIN_SERVER_URLS = listOf(
            "https://rup4a04-c01.tos-ap-southeast-1.bytepluses.com/newsvr-2025.txt",
            "https://rup4a04-c02.tos-cn-hongkong.bytepluses.com/newsvr-2025.txt",
            "https://rup4a04-c03.tos-cn-beijing.bytepluses.com.cn/newsvr-2025.txt",
        )
        private const val DOMAIN_SERVER_SECRET = "diosfjckwpqdfjkvnqQjsik"
        const val DEFAULT_APP_VERSION = "2.1.14"
        const val DEFAULT_SCRAMBLE_ID = 220980L
        private const val MAX_ATTEMPTS = 3
        private const val USER_AGENT = "Mozilla/5.0 (Linux; Android 9; V1938CT Build/PQ3A.190705.11211812; wv) " +
            "AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/91.0.4472.114 Safari/537.36"
        private val json = Json { ignoreUnknownKeys = true; isLenient = true }
    }

    private val apiFailures = ConcurrentHashMap<String, Int>()
    private val imageFailures = ConcurrentHashMap<String, Int>()
    private val apiDomains = ConcurrentHashMap.newKeySet<String>().apply { addAll(API_DOMAINS) }
    private val imageDomains = java.util.concurrent.CopyOnWriteArrayList<String>().apply { addAll(IMAGE_DOMAINS) }
    private val initialized = AtomicBoolean(false)

    @Volatile
    var appVersion: String = DEFAULT_APP_VERSION
        private set

    /** 最新图床域名（/setting 返回） */
    @Volatile
    var preferredImageDomain: String? = null
        private set

    /** 首次使用前调用一次：获取最新域名、版本号和 cookies */
    suspend fun ensureInit() {
        if (initialized.getAndSet(true)) return
        try {
            refreshApiDomains()
        } catch (_: Exception) {
            // 域名服务器访问失败时使用内置域名
        }
        try {
            val setting = apiGet("/setting", emptyMap(), secret = JmCrypto.APP_TOKEN_SECRET)
            val host = setting.string("img_host")
            if (!host.isNullOrBlank()) {
                preferredImageDomain = host
                imageDomains.remove(host)
                imageDomains.add(0, host)
            }
            val version = setting.string("jm3_version")
            if (!version.isNullOrBlank() && compareVersions(version, appVersion) > 0) {
                appVersion = version
            }
        } catch (e: Exception) {
            // 设置接口失败不影响后续使用
        }
    }

    private suspend fun refreshApiDomains() = withContext(Dispatchers.IO) {
        for (url in DOMAIN_SERVER_URLS) {
            try {
                val request = Request.Builder().url(url).get().build()
                client.newCall(request).execute().use { response ->
                    if (!response.isSuccessful) return@use
                    var text = response.body?.string() ?: return@use
                    while (text.isNotEmpty() && text[0].code > 127) text = text.substring(1)
                    val decoded = JmCrypto.decodeResponseData(text, "", DOMAIN_SERVER_SECRET)
                    val servers = json.parseToJsonElement(decoded).jsonObject["Server"]?.jsonArray ?: return@use
                    val list = servers.mapNotNull { (it as? JsonPrimitive)?.contentOrNull }.filter { it.isNotBlank() }
                    if (list.isNotEmpty()) {
                        apiDomains.addAll(list)
                        for (domain in list.reversed()) {
                            apiDomains.remove(domain)
                            // 最新域名优先：清空失败计数
                            apiFailures.remove(domain)
                        }
                        return@withContext
                    }
                }
            } catch (_: Exception) {
                // 尝试下一个地址
            }
        }
    }

    // ---------------- 详情接口 ----------------

    /** 查询本子（传入章节 ID 时会自动跳到所属本子） */
    suspend fun getAlbum(albumId: String): AlbumInfo {
        ensureInit()
        val data = apiGet("/album", mapOf("id" to albumId))
        val id = data.string("id") ?: throw JmNotFoundException("请求的本子不存在！")
        val seriesId = data.string("series_id") ?: "0"
        if (seriesId != "0" && seriesId.isNotEmpty() && seriesId != id) {
            return getAlbum(seriesId)
        }
        val chapters = data["series"]?.let { it as? JsonArray }?.mapNotNull { element ->
            val chapter = element as? JsonObject ?: return@mapNotNull null
            val chapterId = chapter.string("id") ?: return@mapNotNull null
            ChapterBrief(
                id = chapterId,
                sort = chapter.int("sort") ?: 0,
                name = chapter.string("name").orEmpty(),
            )
        }.orEmpty().sortedBy { it.sort }
        val name = data.string("name") ?: throw JmNotFoundException("请求的本子不存在！")
        // 单章本子：接口的 series 为空，本子自身就是唯一的章节（jmcomic 会自动补上，这里需要手动处理）
        val episodeList = chapters.ifEmpty {
            listOf(ChapterBrief(id = id, sort = 1, name = name.trim()))
        }
        return AlbumInfo(
            id = id,
            name = name.trim(),
            chapters = episodeList,
            totalPhotos = data.int("total_photos") ?: 0,
        )
    }

    /** 查询章节（图片文件名列表） */
    suspend fun getChapter(chapterId: String): ChapterInfo {
        ensureInit()
        val data = apiGet("/chapter", mapOf("id" to chapterId))
        val id = data.string("id") ?: throw JmNotFoundException("请求的章节不存在！")
        val name = data.string("name").orEmpty().trim()
        val images = data["images"]?.let { flattenStrings(it) }.orEmpty()
        return ChapterInfo(id = id, name = name, images = images)
    }

    /** 章节的 scramble_id（同一本子的所有章节相同） */
    suspend fun fetchScrambleId(photoId: String): Long = withContext(Dispatchers.IO) {
        ensureInit()
        val ts = nowTimestamp()
        val (token, tokenparam) = JmCrypto.tokenAndTokenParam(ts, appVersion, JmCrypto.APP_TOKEN_SECRET_2)
        val candidates = apiDomains.toList()
        for (attempt in 0 until MAX_ATTEMPTS) {
            val domain = pick(candidates, apiFailures)
            val url = buildString {
                append("https://").append(domain).append("/chapter_view_template")
                append("?id=").append(photoId)
                append("&mode=vertical&page=0&app_img_shunt=1&express=off&v=").append(ts)
            }
            val request = Request.Builder().url(url)
                .header("User-Agent", USER_AGENT)
                .header("token", token)
                .header("tokenparam", tokenparam)
                .get()
                .build()
            try {
                val text = client.newCall(request).execute().use { response ->
                    if (!response.isSuccessful) throw Exception("HTTP ${response.code}")
                    response.body?.string().orEmpty()
                }
                return@withContext Regex("var scramble_id = (\\d+);").find(text)?.groupValues?.get(1)?.toLongOrNull()
                    ?: DEFAULT_SCRAMBLE_ID
            } catch (e: Exception) {
                apiFailures[domain] = (apiFailures[domain] ?: 0) + 1
            }
        }
        return@withContext DEFAULT_SCRAMBLE_ID
    }

    // ---------------- 图片 ----------------

    /** 图片的下载路径（不含域名），例如 /media/photos/1493634/00001.webp?v=123 */
    fun imagePath(photoId: String, fileName: String): String {
        val ts = nowTimestamp()
        return "/media/photos/$photoId/$fileName?v=$ts"
    }

    /** 下载一张图片的原始数据（混淆状态） */
    suspend fun fetchImage(path: String): ByteArray = withContext(Dispatchers.IO) {
        val candidates = imageDomains.toList()
        var lastError: Exception? = null
        for (attempt in 0 until MAX_ATTEMPTS) {
            val domain = pick(candidates, imageFailures)
            val request = Request.Builder()
                .url("https://$domain$path")
                .header("User-Agent", USER_AGENT)
                .header("Accept", "image/avif,image/webp,image/apng,image/svg+xml,image/*,*/*;q=0.8")
                .header("X-Requested-With", "com.JMComic3.app")
                .header("Referer", "https://${pick(apiDomains.toList(), apiFailures)}")
                .header("Accept-Language", "zh-CN,zh;q=0.9,en-US;q=0.8,en;q=0.7")
                .get()
                .build()
            try {
                val bytes = client.newCall(request).execute().use { response ->
                    if (!response.isSuccessful) throw Exception("图片请求失败: HTTP ${response.code}")
                    response.body?.bytes() ?: throw Exception("图片响应为空")
                }
                return@withContext bytes
            } catch (e: Exception) {
                imageFailures[domain] = (imageFailures[domain] ?: 0) + 1
                lastError = e
            }
        }
        throw lastError ?: Exception("图片下载失败")
    }

    /** 只下载某个本子的第一页（搜索页做封面缓存用） */
    suspend fun fetchFirstPage(albumId: String): ByteArray {
        val album = getAlbum(albumId)
        val chapter = getChapter(album.chapters.first().id)
        if (chapter.images.isEmpty()) throw JmNotFoundException("这个本子没有图片")
        return fetchImage(imagePath(chapter.id, chapter.images.first()))
    }

    // ---------------- 通用请求 ----------------

    private suspend fun apiGet(path: String, params: Map<String, String>, secret: String = JmCrypto.APP_TOKEN_SECRET): JsonObject {
        val ts = nowTimestamp()
        val (token, tokenparam) = JmCrypto.tokenAndTokenParam(ts, appVersion, secret)
        val query = params.entries.joinToString("&") { (k, v) -> "$k=$v" }
        val pathWithQuery = if (query.isEmpty()) path else "$path?$query"
        val candidates = apiDomains.toList()
        var lastError: Exception? = null
        for (attempt in 0 until MAX_ATTEMPTS) {
            val domain = pick(candidates, apiFailures)
            val request = Request.Builder()
                .url("https://$domain$pathWithQuery")
                .header("User-Agent", USER_AGENT)
                .header("token", token)
                .header("tokenparam", tokenparam)
                .get()
                .build()
            try {
                val text = client.newCall(request).execute().use { response ->
                    if (!response.isSuccessful) throw Exception("接口请求失败: HTTP ${response.code}")
                    response.body?.string() ?: throw Exception("接口响应为空")
                }
                val envelope = json.parseToJsonElement(text).jsonObject
                val code = envelope["code"]?.jsonPrimitive?.intOrNull
                if (code != 200) throw Exception(envelope["errorMsg"]?.jsonPrimitive?.contentOrNull ?: "接口返回错误: $code")
                val dataElement = envelope["data"] ?: throw JmNotFoundException("请求的本子不存在！")
                if (dataElement is JsonArray) throw JmNotFoundException("请求的本子不存在！")
                val encoded = (dataElement as? JsonPrimitive)?.contentOrNull ?: throw JmNotFoundException("请求的本子不存在！")
                val decoded = JmCrypto.decodeResponseData(encoded, ts)
                return json.parseToJsonElement(decoded).jsonObject
            } catch (e: JmNotFoundException) {
                throw e
            } catch (e: Exception) {
                apiFailures[domain] = (apiFailures[domain] ?: 0) + 1
                lastError = e
            }
        }
        throw lastError ?: Exception("接口请求失败")
    }

    private fun firstApiDomain(): String = apiDomains.first()

    /** 选择失败次数最少的域名 */
    private fun pick(candidates: List<String>, failures: ConcurrentHashMap<String, Int>): String {
        if (candidates.isEmpty()) throw Exception("没有可用的域名")
        return candidates.minByOrNull { failures[it] ?: 0 } ?: candidates.first()
    }

    private fun nowTimestamp(): String = (System.currentTimeMillis() / 1000).toString()

    private fun JsonObject.string(key: String): String? = (this[key] as? JsonPrimitive)?.contentOrNull

    private fun JsonObject.int(key: String): Int? = (this[key] as? JsonPrimitive)?.let { it.contentOrNull?.toIntOrNull() }

    /** images 字段可能是 ["00001.webp", ...] 或 [["00001.webp", ...]]，统一拍平 */
    private fun flattenStrings(element: JsonElement): List<String> = when (element) {
        is JsonArray -> element.flatMap { flattenStrings(it) }
        is JsonPrimitive -> listOfNotNull(element.contentOrNull)
        else -> emptyList()
    }

    private fun compareVersions(a: String, b: String): Int {
        val pa = a.split(".").map { it.toIntOrNull() ?: 0 }
        val pb = b.split(".").map { it.toIntOrNull() ?: 0 }
        for (i in 0 until maxOf(pa.size, pb.size)) {
            val x = pa.getOrElse(i) { 0 }
            val y = pb.getOrElse(i) { 0 }
            if (x != y) return x.compareTo(y)
        }
        return 0
    }
}

/** 内存 CookieJar：移动端接口要求携带 /setting 返回的 cookies */
class MemoryCookieJar : CookieJar {
    private val store = ConcurrentHashMap<String, List<Cookie>>()

    override fun saveFromResponse(url: HttpUrl, cookies: List<Cookie>) {
        val existing = store[url.host].orEmpty()
        val merged = (existing.filter { old -> cookies.none { it.name == old.name } } + cookies)
        store[url.host] = merged
    }

    override fun loadForRequest(url: HttpUrl): List<Cookie> = store[url.host].orEmpty()
}
