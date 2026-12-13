package com.jmdownloader.app.core

import android.content.Context
import android.os.Environment
import kotlinx.serialization.builtins.ListSerializer
import kotlinx.serialization.builtins.serializer
import kotlinx.serialization.json.Json
import java.io.File

/** 应用设置（SharedPreferences）与下载位置 */
class AppSettings(context: Context) {
    private val appContext = context.applicationContext
    private val prefs = appContext.getSharedPreferences("settings", Context.MODE_PRIVATE)
    private val json = Json

    /** 搜索记录（最近搜索的在最前面，只保存车牌号） */
    var searchHistory: List<String>
        get() = runCatching { json.decodeFromString(ListSerializer(String.serializer()), prefs.getString(KEY_HISTORY, "[]") ?: "[]") }
            .getOrDefault(emptyList())
        set(value) = prefs.edit().putString(KEY_HISTORY, json.encodeToString(ListSerializer(String.serializer()), value)).apply()

    var historyExpanded: Boolean
        get() = prefs.getBoolean(KEY_HISTORY_EXPANDED, false)
        set(value) = prefs.edit().putBoolean(KEY_HISTORY_EXPANDED, value).apply()

    /** 下载根目录（仅在拥有"所有文件访问权限"时生效，否则使用应用专属目录） */
    var downloadDir: String
        get() = prefs.getString(KEY_DOWNLOAD_DIR, null) ?: defaultDownloadDir(appContext).absolutePath
        set(value) = prefs.edit().putString(KEY_DOWNLOAD_DIR, value).apply()

    /** 图片保存格式：png（无损，体积大）或 jpg（有损，体积小） */
    var saveFormat: String
        get() = prefs.getString(KEY_SAVE_FORMAT, "png") ?: "png"
        set(value) = prefs.edit().putString(KEY_SAVE_FORMAT, value).apply()

    var lastExportDir: String?
        get() = prefs.getString(KEY_EXPORT_DIR, null)
        set(value) = prefs.edit().putString(KEY_EXPORT_DIR, value).apply()

    fun addSearchHistory(albumId: String, limit: Int = 50) {
        val next = ArrayList<String>()
        next.add(albumId)
        for (item in searchHistory) if (item != albumId) next.add(item)
        while (next.size > limit) next.removeAt(next.size - 1)
        searchHistory = next
    }

    fun clearSearchHistory() {
        searchHistory = emptyList()
    }

    companion object {
        private const val KEY_HISTORY = "search_history"
        private const val KEY_HISTORY_EXPANDED = "history_expanded"
        private const val KEY_DOWNLOAD_DIR = "download_dir"
        private const val KEY_SAVE_FORMAT = "save_format"
        private const val KEY_EXPORT_DIR = "export_dir"

        fun defaultDownloadDir(context: Context): File =
            File(Environment.getExternalStoragePublicDirectory(Environment.DIRECTORY_DOWNLOADS), "JMDownloader")

        /** 没有"所有文件访问权限"时使用的应用专属目录 */
        fun fallbackDownloadDir(context: Context): File = File(context.getExternalFilesDir(null) ?: context.filesDir, "JMDownloader")

        fun hasAllFilesAccess(): Boolean = runCatching { Environment.isExternalStorageManager() }.getOrDefault(false)

        /** 实际生效的下载目录 */
        fun effectiveDownloadDir(context: Context, settings: AppSettings): File =
            if (hasAllFilesAccess()) File(settings.downloadDir) else fallbackDownloadDir(context)

        /** 缩略图（仓库封面）目录 */
        fun coversDir(context: Context): File = File(context.filesDir, "covers").apply { mkdirs() }

        /** 搜索缓存目录（清除缓存只删这里） */
        fun searchCacheDir(context: Context): File = File(context.filesDir, "cache/search").apply { mkdirs() }
    }
}
