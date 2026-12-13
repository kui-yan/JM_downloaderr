package com.jmdownloader.app.core

import android.graphics.Bitmap

/**
 * 禁漫图片的还原算法（与 jmcomic 的 JmImageTool 一致）。
 *
 * 禁漫会把图片横向切成 num 条并打乱顺序，还原时按规则把各条放回原位。
 * 这里的核心算法只操作像素数组，不依赖 Android，可以放在电脑上用单元测试对照 Python 的结果。
 */
object Scramble {

    const val SCRAMBLE_268850 = 268850L
    const val SCRAMBLE_421926 = 421926L

    /** 图片被切成的条数（0 表示没有混淆） */
    fun stripCount(scrambleId: Long, aid: Long, fileNameWithoutSuffix: String): Int {
        if (aid < scrambleId) return 0
        if (aid < SCRAMBLE_268850) return 10
        val x = if (aid < SCRAMBLE_421926) 10 else 8
        val digest = JmCrypto.md5hex("$aid$fileNameWithoutSuffix")
        var num = digest.last().code % x
        num = num * 2 + 2
        return num
    }

    /**
     * 把混淆的像素还原。
     *
     * @param pixels 宽 × 高 个像素（行优先）
     */
    fun descramble(pixels: IntArray, width: Int, height: Int, num: Int): IntArray {
        if (num <= 0 || width <= 0 || height <= 0 || pixels.size < width * height) return pixels
        val output = IntArray(pixels.size)
        val move0 = height / num
        val over = height % num
        for (i in 0 until num) {
            var move = move0
            val ySrc = height - move * (i + 1) - over
            var yDst = move * i
            if (i == 0) move += over else yDst += over
            if (move <= 0 || ySrc < 0) continue
            System.arraycopy(pixels, ySrc * width, output, yDst * width, move * width)
        }
        return output
    }
}

/** 对 Bitmap 做还原；没有混淆时原样返回 */
fun Bitmap.descramble(num: Int): Bitmap {
    if (num <= 0) return this
    val w = width
    val h = height
    val pixels = IntArray(w * h)
    getPixels(pixels, 0, w, 0, 0, w, h)
    val restored = Scramble.descramble(pixels, w, h, num)
    val result = Bitmap.createBitmap(w, h, Bitmap.Config.ARGB_8888)
    result.setPixels(restored, 0, w, 0, 0, w, h)
    return result
}
