package com.jmdownloader.app

import android.content.Context
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.ui.test.junit4.createAndroidComposeRule
import androidx.compose.ui.test.onAllNodesWithText
import androidx.compose.ui.test.onRoot
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.performScrollTo
import androidx.compose.ui.test.performTouchInput
import androidx.compose.ui.test.swipeUp
import androidx.compose.ui.test.isSelected
import androidx.compose.ui.semantics.getOrNull
import androidx.compose.ui.test.performTextReplacement
import androidx.compose.ui.test.hasText
import androidx.compose.ui.test.hasSetTextAction
import androidx.test.core.app.ApplicationProvider
import com.jmdownloader.app.core.Album
import com.jmdownloader.app.core.SearchEntry
import com.jmdownloader.app.ui.LocalContainer
import com.jmdownloader.app.ui.theme.JMTheme
import org.junit.Before
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode
import java.io.File

/**
 * 用 Robolectric 在电脑上渲染各个页面并截图（不需要手机 / 模拟器），
 * 截图输出到 app/build/screenshots/，方便检查界面布局。
 */
@RunWith(RobolectricTestRunner::class)
@GraphicsMode(GraphicsMode.Mode.NATIVE)
@Config(sdk = [35], qualifiers = "w411dp-h891dp-xxhdpi")
class ScreenshotTest {

    @get:Rule
    val compose = createAndroidComposeRule<androidx.activity.ComponentActivity>()

    private lateinit var container: Container
    private lateinit var shots: File

    @Before
    fun setUp() {
        val context = ApplicationProvider.getApplicationContext<Context>()
        container = Container(context)
        shots = File("build/screenshots").apply { mkdirs() }

        // 准备一个 12 页的测试本子（两种长宽比，模拟封面页 + 长条页面）
        val base = container.downloadBase()
        val albumDir = File(base, "测试本子")
        val chapter = File(albumDir, "第1话 测试章节").apply { mkdirs() }
        for (i in 1..12) {
            val wide = i == 1
            val w = if (wide) 480 else 720
            val h = if (wide) 623 else 1600
            val image = Bitmap.createBitmap(w, h, Bitmap.Config.ARGB_8888)
            val canvas = android.graphics.Canvas(image)
            canvas.drawColor(android.graphics.Color.rgb(40 + i * 15, 60, 90))
            val paint = android.graphics.Paint(android.graphics.Paint.ANTI_ALIAS_FLAG).apply {
                color = android.graphics.Color.WHITE
                textSize = 120f
            }
            canvas.drawText("PAGE $i", 40f, h / 2f, paint)
            File(chapter, "%05d.png".format(i)).outputStream().use { image.compress(Bitmap.CompressFormat.PNG, 100, it) }
        }
        val cover = File(container.coversDir(), "900001.jpg")
        val first = BitmapFactory.decodeFile(File(chapter, "00001.png").absolutePath)
        cover.outputStream().use { first.compress(Bitmap.CompressFormat.JPEG, 90, it) }
        container.db.upsert(
            Album(
                id = "900001", name = "测试本子", title = "测试本子", dir = "测试本子",
                chapters = listOf("第1话 测试章节"), chapterCount = 1, pageCount = 12,
                coverPath = cover.absolutePath, addedAt = "2026-12-07 22:00:00",
            ),
        )
        container.searchCache.put(
            SearchEntry(albumId = "900002", name = "搜索结果本子", title = "搜索结果本子", chapterCount = 2, pageCount = 40),
            cover = null,
        )
    }

    private fun setContent() {
        compose.setContent {
            JMTheme {
                CompositionLocalProvider(LocalContainer provides container, LocalToast provides {}) {
                    MainScreen()
                }
            }
        }
    }

    private fun shot(name: String) {
        compose.waitForIdle()
        compose.mainClock.advanceTimeBy(500)
        compose.waitForIdle()
        // 直接把窗口画到位图上（Robolectric 下 captureToImage 的像素拷贝等待不到真实绘制帧）
        compose.runOnIdle { }
        val activity = compose.activity
        val view = activity.window.decorView
        val bitmap = Bitmap.createBitmap(view.width.coerceAtLeast(1), view.height.coerceAtLeast(1), Bitmap.Config.ARGB_8888)
        view.draw(android.graphics.Canvas(bitmap))
        File(shots, "$name.png").outputStream().use { bitmap.compress(Bitmap.CompressFormat.PNG, 100, it) }
        println("[screenshot] ${File(shots, "$name.png").absolutePath} ${bitmap.width}x${bitmap.height}")
    }

    private fun waitForText(text: String, timeoutMs: Long = 10_000) {
        compose.waitUntil(timeoutMs) { compose.onAllNodesWithText(text, substring = true).fetchSemanticsNodes().isNotEmpty() }
    }

    @Test
    fun library_detail_reader() {
        setContent()
        waitForText("测试本子")
        shot("01_library")

        compose.onNodeWithText("测试本子").performClick()
        waitForText("JM900001")
        shot("02_detail_library")

        compose.onNodeWithText("开始阅读").performClick()
        // 小本子：全部页面解码完成后遮罩消失
        compose.waitUntil(30_000) { compose.onAllNodesWithText("正在加载全部页面").fetchSemanticsNodes().isEmpty() }
        shot("03_reader_top")

        // 向上滑动几次，检查书签里的页码会跟着变化
        // 书签里的当前页码 = "/ 总页数" 文本的前一个兄弟文本
        fun ribbonPage(): String {
            compose.waitForIdle()
            val totalNode = compose.onAllNodesWithText("/ 12", substring = true).fetchSemanticsNodes().firstOrNull() ?: return "?"
            val siblings = totalNode.parent?.children ?: return "?"
            val index = siblings.indexOfFirst { it.id == totalNode.id }
            val previous = siblings.getOrNull(index - 1) ?: return "?"
            val texts = previous.config.getOrNull(androidx.compose.ui.semantics.SemanticsProperties.Text) ?: return "?"
            return texts.firstOrNull()?.text ?: "?"
        }
        println("[reader] ribbon before: ${ribbonPage()}")
        repeat(2) {
            compose.onRoot().performTouchInput { swipeUp(startY = centerY, endY = top, durationMillis = 400) }
            compose.waitForIdle()
        }
        compose.mainClock.advanceTimeBy(1000)
        compose.waitForIdle()
        println("[reader] ribbon after: ${ribbonPage()}")
        shot("04_reader_scrolled")
        compose.onNodeWithText("← 返回").performClick()
        waitForText("JM900001")
    }

    @Test
    fun search_detail_settings() {
        setContent()
        compose.onAllNodesWithText("搜索")[0].performClick()
        shot("05_search_empty")

        // 搜索仓库里已有的本子和缓存里的本子（都不需要联网）
        compose.onNode(hasSetTextAction()).performTextReplacement("JM900001 JM900002")
        // 底部导航的"搜索"带有 selected 语义，页面上的"搜索"按钮没有
        compose.onNode(hasText("搜索") and isSelected().not()).performClick()
        waitForText("搜索结果本子")
        shot("06_search_results")

        compose.onNodeWithText("搜索记录", substring = true).performClick()
        shot("07_search_history")

        compose.onNodeWithText("搜索结果本子").performClick()
        waitForText("JM900002")
        shot("08_detail_search")

        compose.onNodeWithText("← 返回").performClick()
        compose.onNodeWithText("设置").performClick()
        waitForText("下载位置")
        shot("09_settings")
    }
}
