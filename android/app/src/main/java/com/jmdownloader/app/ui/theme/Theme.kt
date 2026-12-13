package com.jmdownloader.app.ui.theme

import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Typography
import androidx.compose.material3.darkColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.sp

// 与桌面版一致的配色（深色主题）
val Bg = Color(0xFF141518)
val Surface = Color(0xFF1D1F24)
val SurfaceHover = Color(0xFF262930)
val SurfaceActive = Color(0xFF2D313A)
val BorderColor = Color(0xFF2F333B)
val TextPrimary = Color(0xFFE8E9EC)
val TextMuted = Color(0xFF9AA0AB)
val TextFaint = Color(0xFF6B7280)
val Accent = Color(0xFFEF5B7A)
val AccentHover = Color(0xFFFF708D)
val Danger = Color(0xFFE5484D)
val Success = Color(0xFF3DD68C)
val ReaderBg = Color(0xFF0E0F11)

private val DarkColors = darkColorScheme(
    primary = Accent,
    onPrimary = Color.White,
    background = Bg,
    onBackground = TextPrimary,
    surface = Surface,
    onSurface = TextPrimary,
    surfaceVariant = SurfaceActive,
    onSurfaceVariant = TextMuted,
    outline = BorderColor,
    error = Danger,
    secondaryContainer = SurfaceActive,
    onSecondaryContainer = TextPrimary,
    surfaceContainer = Surface,
    surfaceContainerHigh = SurfaceActive,
)

private val AppTypography = Typography(
    titleLarge = TextStyle(fontSize = 22.sp, fontWeight = FontWeight.SemiBold, color = TextPrimary),
    titleMedium = TextStyle(fontSize = 16.sp, fontWeight = FontWeight.SemiBold, color = TextPrimary),
    bodyLarge = TextStyle(fontSize = 16.sp, color = TextPrimary),
    bodyMedium = TextStyle(fontSize = 14.sp, color = TextPrimary),
    bodySmall = TextStyle(fontSize = 12.sp, color = TextMuted),
    labelLarge = TextStyle(fontSize = 14.sp, fontWeight = FontWeight.SemiBold, color = TextPrimary),
)

@Composable
fun JMTheme(content: @Composable () -> Unit) {
    MaterialTheme(
        colorScheme = DarkColors,
        typography = AppTypography,
        content = content,
    )
}
