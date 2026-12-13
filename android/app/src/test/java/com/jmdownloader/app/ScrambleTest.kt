package com.jmdownloader.app

import android.graphics.Bitmap
import android.graphics.BitmapFactory
import com.jmdownloader.app.core.Scramble
import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode

/**
 * 图片还原算法的单元测试。
 * 测试数据由 Python（jmcomic）生成：raw.png 是禁漫原始的混淆图片，
 * expected.png 是 jmcomic 解码后的结果，这里要求 Kotlin 的实现逐像素一致。
 */
@RunWith(RobolectricTestRunner::class)
@GraphicsMode(GraphicsMode.Mode.NATIVE)
@Config(sdk = [35])
class ScrambleTest {

    private fun load(name: String): Bitmap {
        val stream = javaClass.classLoader?.getResource("scramble/$name")?.openStream() ?: error("缺少测试资源 $name")
        return stream.use { BitmapFactory.decodeStream(it) }
    }

    private fun pixels(image: Bitmap): IntArray {
        val w = image.width
        val h = image.height
        val out = IntArray(w * h)
        image.getPixels(out, 0, w, 0, 0, w, h)
        return out
    }

    @Test
    fun stripCount_matchesJmcomic() {
        // meta.json 里的参数来自 Python：photo 1493634, scramble_id 220980, 文件名 00001 → 16 条
        assertEquals(16, Scramble.stripCount(220980L, 1493634L, "00001"))
        // aid 小于 scramble_id 时不混淆
        assertEquals(0, Scramble.stripCount(220980L, 100000L, "00001"))
        // 旧算法固定 10 条
        assertEquals(10, Scramble.stripCount(220980L, 268849L, "00001"))
        // 新算法的条数一定是偶数且在 2..18 之间
        for (aid in listOf(421926L, 422000L, 1493634L, 3000000L)) {
            for (name in listOf("00001", "00002", "00121")) {
                val num = Scramble.stripCount(220980L, aid, name)
                assert(num in 2..18 && num % 2 == 0) { "num=$num aid=$aid name=$name" }
            }
        }
    }

    @Test
    fun descramble_isPixelIdenticalToJmcomic() {
        val raw = load("raw.png")
        val expected = load("expected.png")
        val w = raw.width
        val h = raw.height
        assertEquals(480, w)
        assertEquals(623, h)
        assertEquals(w, expected.width)
        assertEquals(h, expected.height)

        val restored = Scramble.descramble(pixels(raw), w, h, num = 16)
        assertArrayEquals(pixels(expected), restored)
    }

    @Test
    fun descramble_numZero_isNoop() {
        val pixels = IntArray(4 * 4) { it }
        assertArrayEquals(pixels, Scramble.descramble(pixels, 4, 4, 0))
    }

    @Test
    fun descramble_coversEveryRowExactlyOnce() {
        // 任意高度 / 条数组合下，输出的每一行都来自输入的某一行，且不重不漏
        for (h in listOf(623, 624, 1000, 3600)) {
            for (num in listOf(2, 10, 16, 18)) {
                val w = 3
                val input = IntArray(w * h) { it }
                val output = Scramble.descramble(input, w, h, num)
                val seen = HashMap<Int, Int>() // 行号 → 出现次数
                for (y in 0 until h) {
                    val rowValue = output[y * w] / w // 该行原来所在的行号
                    assertEquals("行内容必须保持连续", (rowValue * w until rowValue * w + w).toList(), (0 until w).map { output[y * w + it] })
                    seen[rowValue] = (seen[rowValue] ?: 0) + 1
                }
                assertEquals(h, seen.size)
            }
        }
    }
}
