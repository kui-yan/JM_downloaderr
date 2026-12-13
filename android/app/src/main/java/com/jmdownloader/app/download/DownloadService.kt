package com.jmdownloader.app.download

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.os.Build
import android.os.IBinder
import androidx.core.app.NotificationCompat
import androidx.core.app.ServiceCompat
import com.jmdownloader.app.MainActivity
import com.jmdownloader.app.R
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.flow.collectLatest
import kotlinx.coroutines.launch

/**
 * 下载时显示一条前台通知，让系统在下载期间尽量不回收进程；
 * 没有正在进行的下载时自动停止。
 */
class DownloadService : Service() {

    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Main.immediate)
    private var job: Job? = null
    private val manager get() = (application as com.jmdownloader.app.JMApp).container

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        createChannel()
        ServiceCompat.startForeground(this, NOTIFICATION_ID, buildNotification(null, 0, 0, 1), ServiceInfo.FOREGROUND_SERVICE_TYPE_DATA_SYNC)
        if (job == null) {
            job = scope.launch {
                var lastKey: String? = null
                manager.downloads.states.collectLatest { states ->
                    val active = states.filterValues { it.isActive }
                    if (active.isEmpty()) {
                        stopSelf()
                        return@collectLatest
                    }
                    val first = active.entries.firstOrNull() ?: return@collectLatest
                    val running = first.value as? DownloadState.Running
                    if (running != null) {
                        val key = "${first.key}:${running.progress.done}:${running.progress.total}:${running.progress.attempt}"
                        if (key != lastKey) {
                            lastKey = key
                            val p = running.progress
                            notify(buildNotification(first.key, p.done, p.total, p.percent))
                        }
                    }
                }
            }
        }
        return START_STICKY
    }

    override fun onDestroy() {
        job?.cancel()
        scope.cancel()
        super.onDestroy()
    }

    private fun buildNotification(albumId: String?, done: Int, total: Int, percent: Int): Notification {
        val intent = Intent(this, MainActivity::class.java).apply {
            flags = Intent.FLAG_ACTIVITY_SINGLE_TOP
        }
        val pending = PendingIntent.getActivity(
            this, 0, intent, PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
        )
        val builder = NotificationCompat.Builder(this, CHANNEL_ID)
            .setSmallIcon(android.R.drawable.stat_sys_download)
            .setContentTitle(if (albumId == null) "准备下载…" else "正在下载 JM$albumId")
            .setContentText(if (total > 0) "已下载 $done / $total 页（$percent%）" else "正在获取本子信息…")
            .setProgress(if (total > 0) 100 else 0, percent, total <= 0)
            .setOngoing(true)
            .setOnlyAlertOnce(true)
            .setContentIntent(pending)
        return builder.build()
    }

    private fun notify(notification: Notification) {
        val nm = getSystemService(NOTIFICATION_SERVICE) as NotificationManager
        nm.notify(NOTIFICATION_ID, notification)
    }

    private fun createChannel() {
        val nm = getSystemService(NOTIFICATION_SERVICE) as NotificationManager
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            val channel = NotificationChannel(
                CHANNEL_ID, getString(R.string.download_channel_name), NotificationManager.IMPORTANCE_LOW,
            ).apply { description = getString(R.string.download_channel_desc) }
            nm.createNotificationChannel(channel)
        }
    }

    companion object {
        private const val CHANNEL_ID = "download"
        private const val NOTIFICATION_ID = 1001

        fun start(context: Context) {
            val intent = Intent(context, DownloadService::class.java)
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                context.startForegroundService(intent)
            } else {
                context.startService(intent)
            }
        }

        fun stop(context: Context) {
            context.stopService(Intent(context, DownloadService::class.java))
        }
    }
}
