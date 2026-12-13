package com.jmdownloader.app.download

import android.content.Context
import com.jmdownloader.app.Container
import com.jmdownloader.app.core.Album
import com.jmdownloader.app.core.DownloadProgress
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Job
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import java.util.concurrent.ConcurrentHashMap
import java.util.concurrent.atomic.AtomicBoolean

/** 一个下载任务的状态 */
sealed class DownloadState {
    data object Queued : DownloadState()
    data class Running(val progress: DownloadProgress) : DownloadState()
    data class Done(val album: Album) : DownloadState()
    data class Failed(val message: String) : DownloadState()
    data object Cancelled : DownloadState()

    val isActive: Boolean get() = this is Queued || this is Running
}

/**
 * 下载任务管理：负责启动 / 取消下载，状态以 StateFlow 的形式供所有页面观察。
 * 下载在后台进行，由 DownloadService 保证进程尽量不被系统回收。
 */
class DownloadManager(private val container: Container, private val scope: CoroutineScope) {

    private val _states = MutableStateFlow<Map<String, DownloadState>>(emptyMap())
    val states: StateFlow<Map<String, DownloadState>> = _states.asStateFlow()
    private val jobs = ConcurrentHashMap<String, Job>()
    private val cancelled = ConcurrentHashMap<String, AtomicBoolean>()

    val hasActive: Boolean get() = _states.value.values.any { it.isActive }

    fun isActive(albumId: String): Boolean = _states.value[albumId]?.isActive == true

    fun state(albumId: String): DownloadState? = _states.value[albumId]

    fun start(albumId: String) {
        if (jobs[albumId]?.isActive == true) return
        _states.update { it + (albumId to DownloadState.Queued) }
        val flag = AtomicBoolean(false)
        cancelled[albumId] = flag
        val appContext = container.context.applicationContext
        DownloadService.start(appContext)
        jobs[albumId] = scope.launch {
            try {
                val downloader = container.newDownloader()
                val album = downloader.download(
                    albumId,
                    onProgress = { progress -> _states.update { it + (albumId to DownloadState.Running(progress)) } },
                    isCancelled = { flag.get() },
                )
                _states.update { it + (albumId to DownloadState.Done(album)) }
            } catch (e: CancellationException) {
                _states.update { it + (albumId to DownloadState.Cancelled) }
            } catch (e: Exception) {
                _states.update { it + (albumId to DownloadState.Failed(e.message ?: "下载失败")) }
            } finally {
                jobs.remove(albumId)
                cancelled.remove(albumId)
                if (!hasActive) DownloadService.stop(appContext)
            }
        }
    }

    fun cancel(albumId: String) {
        cancelled[albumId]?.set(true)
        jobs[albumId]?.cancel(CancellationException("用户取消下载"))
    }

    /** 清除已结束任务的状态 */
    fun clearFinished() {
        _states.update { map -> map.filterValues { it.isActive } }
    }
}
