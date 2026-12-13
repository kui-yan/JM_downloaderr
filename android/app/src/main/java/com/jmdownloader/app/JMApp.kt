package com.jmdownloader.app

import android.app.Application
import android.content.Context
import com.jmdownloader.app.core.AlbumDownloader
import com.jmdownloader.app.core.AppSettings
import com.jmdownloader.app.core.JmApi
import com.jmdownloader.app.core.LibraryDb
import com.jmdownloader.app.core.MemoryCookieJar
import com.jmdownloader.app.core.SearchCache
import com.jmdownloader.app.download.DownloadManager
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import okhttp3.OkHttpClient
import java.io.File
import java.util.concurrent.TimeUnit

/** 全局共享的对象（网络、数据库、下载管理），界面通过 LocalContainer 获取 */
class Container(val context: Context) {
    val settings = AppSettings(context)
    val okHttp: OkHttpClient = OkHttpClient.Builder()
        .connectTimeout(20, TimeUnit.SECONDS)
        .readTimeout(60, TimeUnit.SECONDS)
        .writeTimeout(60, TimeUnit.SECONDS)
        .cookieJar(MemoryCookieJar())
        .build()
    val api = JmApi(okHttp)
    val db = LibraryDb(context)
    val searchCache = SearchCache(AppSettings.searchCacheDir(context))
    val scope = CoroutineScope(SupervisorJob() + Dispatchers.Default)

    val downloads: DownloadManager by lazy { DownloadManager(this, scope) }

    /** 实际生效的下载根目录 */
    fun downloadBase(): File = AppSettings.effectiveDownloadDir(context, settings)

    fun coversDir(): File = AppSettings.coversDir(context)

    fun newDownloader(): AlbumDownloader = AlbumDownloader(api, settings, downloadBase(), coversDir(), db)
}

class JMApp : Application() {
    lateinit var container: Container
        private set

    override fun onCreate() {
        super.onCreate()
        container = Container(this)
    }
}
