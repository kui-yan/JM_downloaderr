package com.jmdownloader.app.core

import java.security.MessageDigest
import javax.crypto.Cipher
import javax.crypto.spec.SecretKeySpec

/**
 * 禁漫移动端接口的加解密（与 jmcomic 的 JmCryptoTool 保持一致）。
 */
object JmCrypto {
    /** 普通接口（/album、/chapter、/setting）的密钥 */
    const val APP_TOKEN_SECRET = "185Hcomic3PAPP7R"

    /** /chapter_view_template 接口的密钥 */
    const val APP_TOKEN_SECRET_2 = "18comicAPPContent"

    /** 接口返回数据的密钥 */
    const val APP_DATA_SECRET = "185Hcomic3PAPP7R"

    fun md5hex(text: String): String {
        val digest = MessageDigest.getInstance("MD5").digest(text.toByteArray(Charsets.UTF_8))
        val sb = StringBuilder(digest.size * 2)
        for (b in digest) {
            sb.append(Character.forDigit((b.toInt() shr 4) and 0xF, 16))
            sb.append(Character.forDigit(b.toInt() and 0xF, 16))
        }
        return sb.toString()
    }

    /** 计算请求头里的 token 和 tokenparam */
    fun tokenAndTokenParam(ts: String, version: String, secret: String = APP_TOKEN_SECRET): Pair<String, String> {
        val token = md5hex("$ts$secret")
        val tokenparam = "$ts,$version"
        return token to tokenparam
    }

    /**
     * 解密接口返回值：响应 JSON 中的 data 字段是 Base64 文本，
     * Base64 解码后用 AES-ECB 解密（密钥 = md5(ts + secret) 的 32 个字符），再去掉 padding。
     */
    fun decodeResponseData(data: String, ts: String, secret: String = APP_DATA_SECRET): String {
        val encrypted = java.util.Base64.getDecoder().decode(data)
        val keyBytes = md5hex("$ts$secret").toByteArray(Charsets.UTF_8) // 32 字节 → AES-256
        val cipher = Cipher.getInstance("AES/ECB/PKCS5Padding")
        cipher.init(Cipher.DECRYPT_MODE, SecretKeySpec(keyBytes, "AES"))
        val decrypted = cipher.doFinal(encrypted)
        return String(decrypted, Charsets.UTF_8)
    }
}
