package com.jmdownloader.app.core

import android.graphics.Bitmap
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.async
import kotlinx.coroutines.awaitAll
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.sync.Semaphore
import kotlinx.coroutines.sync.withPermit
import kotlinx.coroutines.withContext
import java.io.File

/** 下载进度 */
data class DownloadProgress(
    val done: Int = 0,
    val total: Int = 0,
    val chapterDone: Int = 0,
    val chapterTotal: Int = 0,
    val attempt: Int = 1,
    val retrying: Boolean = false,
) {
    val percent: Int get() = if (total <= 0) 0 else (done * 100 / total).coerceIn(0, 100)
}

class DownloadFailedException(message: String) : Exception(message)

/** 下载整本本子并入库 */
class AlbumDownloader(
    private val api: JmApi,
    private val settings: AppSettings,
    private val baseDir: File,
    private val coversDir: File,
    private val db: LibraryDb,
) {
    companion object {
        const val MAX_ATTEMPTS = 3
        private const val IMAGE_PARALLELISM = 4
        private const val CHAPTER_PARALLELISM = 4
    }

    private class PageJob(val chapterId: String, val fileName: String, val target: File) {
        val stem: String get() = Naming.stem(fileName)
        val isGif: Boolean get() = fileName.lowercase().endsWith(".gif")
        val isDone: Boolean get() = target.isFile && target.length() > 0
    }

    /**
     * 下载整本。个别图片因网络问题失败时会自动重试（最多 MAX_ATTEMPTS 轮），仍失败才报错。
     *
     * @param onProgress 进度回调（可能从任意线程调用）
     * @param isCancelled 取消标志，返回 true 时中断下载
     */
    suspend fun download(
        albumId: String,
        onProgress: (DownloadProgress) -> Unit = {},
        isCancelled: () -> Boolean = { false },
    ): Album = withContext(Dispatchers.IO) {
        baseDir.mkdirs()

        val album = api.getAlbum(albumId)
        val name = Naming.sanitize(album.name).ifEmpty { albumId }
        val albumDir = File(baseDir, name)
        val multiChapter = album.chapters.size > 1

        // 先拿到所有章节的图片列表，这样进度条的总数是准确的
        val semaphore = Semaphore(CHAPTER_PARALLELISM)
        val chapters = coroutineScope {
            album.chapters.map { brief ->
                async {
                    semaphore.withPermit {
                        api.getChapter(brief.id)
                    }
                }
            }.awaitAll()
        }
        val scrambleId = runCatching { api.fetchScrambleId(album.chapters.first().id) }.getOrDefault(JmApi.DEFAULT_SCRAMBLE_ID)
        val format = settings.saveFormat
        val jobs = ArrayList<PageJob>()
        val chapterDirs = ArrayList<File>()
        album.chapters.forEachIndexed { index, brief ->
            val dir = if (multiChapter) File(albumDir, Naming.chapterDirName(brief.sort, brief.name)) else albumDir
            chapterDirs.add(dir)
            for (fileName in chapters[index].images) {
                jobs.add(PageJob(chapters[index].id, fileName, File(dir, "${Naming.stem(fileName)}.${if (fileName.lowercase().endsWith(".gif")) "gif" else format}")))
            }
        }
        // 一个下载任务都没有（例如接口没有返回图片列表）时不能当作成功，否则会入库一条 0 页的空记录
        if (jobs.isEmpty()) {
            throw DownloadFailedException("没有获取到这个本子的图片列表，请稍后重试")
        }

        val total = jobs.size
        val doneCounter = java.util.concurrent.atomic.AtomicInteger(0)
        var pending = jobs.filter { !it.isDone }.also { doneCounter.set(total - it.size) }
        var attempt = 1
        while (true) {
            currentCoroutineContext().ensureActive()
            if (isCancelled()) throw CancellationException("下载已取消")
            if (pending.isEmpty()) break
            onProgress(DownloadProgress(done = doneCounter.get(), total = total, chapterTotal = album.chapters.size, attempt = attempt))
            val failed = downloadAll(pending, scrambleId, isCancelled) { doneCounter.incrementAndGet(); onProgress(DownloadProgress(done = doneCounter.get(), total = total, chapterTotal = album.chapters.size, attempt = attempt)) }
            if (failed.isEmpty()) break
            if (attempt >= MAX_ATTEMPTS) {
                throw DownloadFailedException("重试 $MAX_ATTEMPTS 次后仍有 ${failed.size} 项下载失败，请检查网络后再试（已下载的部分不会重复下载）")
            }
            attempt += 1
            onProgress(DownloadProgress(done = doneCounter.get(), total = total, chapterTotal = album.chapters.size, attempt = attempt, retrying = true))
            pending = failed
        }

        // ---- 统计页数、生成封面缩略图 ----
        var pageCount = 0
        var firstPage: File? = null
        for (dir in chapterDirs) {
            val images = listImages(dir)
            pageCount += images.size
            if (firstPage == null && images.isNotEmpty()) firstPage = images.first()
        }
        val cover = File(coversDir, "$albumId.jpg")
        val hasCover = firstPage != null && Images.makeThumbnail(firstPage, cover)

        val chapterNames = if (multiChapter) chapterDirs.map { it.name } else emptyList()
        val record = Album(
            id = album.id,
            name = name,
            title = album.name,
            dir = name,
            chapters = chapterNames,
            chapterCount = maxOf(1, chapterNames.size),
            pageCount = pageCount,
            coverPath = if (hasCover) cover.absolutePath else null,
            addedAt = "",
        )
        db.upsert(record)
        // 在本子文件夹里写一份元数据，这样把下载目录拷到电脑 / 换手机后，
        // 仅凭文件夹本身就能重建仓库（车牌号、标题、章节结构都不会丢）。
        runCatching { writeAlbumMeta(albumDir, record) }
            .onFailure { android.util.Log.w("AlbumDownloader", "写入本子元数据失败: $albumDir", it) }
        record
    }

    private suspend fun downloadAll(jobs: List<PageJob>, scrambleId: Long, isCancelled: () -> Boolean, onDone: () -> Unit): List<PageJob> = coroutineScope {
        val semaphore = Semaphore(IMAGE_PARALLELISM)
        val results = jobs.map { job ->
            async {
                semaphore.withPermit {
                    if (isCancelled()) throw CancellationException("下载已取消")
                    try {
                        downloadOne(job, scrambleId)
                        onDone()
                        null
                    } catch (e: CancellationException) {
                        throw e
                    } catch (e: Exception) {
                        job
                    }
                }
            }
        }.awaitAll()
        results.filterNotNull()
    }

    private suspend fun downloadOne(job: PageJob, scrambleId: Long) {
        val bytes = api.fetchImage(api.imagePath(job.chapterId, job.fileName))
        if (job.isGif) {
            job.target.parentFile?.mkdirs()
            val tmp = File(job.target.parentFile, job.target.name + ".tmp")
            tmp.writeBytes(bytes)
            if (job.target.exists()) job.target.delete()
            if (!tmp.renameTo(job.target)) {
                tmp.copyTo(job.target, overwrite = true)
                tmp.delete()
            }
            return
        }
        var bitmap: Bitmap = Images.decode(bytes) ?: throw Exception("无法解析图片 ${job.fileName}")
        try {
            val num = Scramble.stripCount(scrambleId, job.chapterId.toLongOrNull() ?: 0L, job.stem)
            val restored = if (num > 0) bitmap.descramble(num) else bitmap
            if (!Images.savePage(restored, job.target, settings.saveFormat)) throw Exception("保存图片失败 ${job.fileName}")
            if (restored !== bitmap) restored.recycle()
        } finally {
            bitmap.recycle()
        }
    }
}
