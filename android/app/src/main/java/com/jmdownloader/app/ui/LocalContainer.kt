package com.jmdownloader.app.ui

import androidx.compose.runtime.staticCompositionLocalOf
import com.jmdownloader.app.Container

/** 让所有界面都能拿到共享对象 */
val LocalContainer = staticCompositionLocalOf<Container> {
    error("Container 未提供")
}
