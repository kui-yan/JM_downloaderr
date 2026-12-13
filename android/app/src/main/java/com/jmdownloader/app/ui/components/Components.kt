package com.jmdownloader.app.ui.components

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.grid.LazyGridScope
import androidx.compose.foundation.lazy.grid.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import coil.compose.AsyncImage
import com.jmdownloader.app.ui.theme.Danger
import com.jmdownloader.app.ui.theme.Surface
import com.jmdownloader.app.ui.theme.SurfaceActive
import com.jmdownloader.app.ui.theme.TextFaint
import com.jmdownloader.app.ui.theme.TextMuted
import java.io.File

private val CardBorder = Color(0xFF3A3F49)
private val Outline = Color(0xFF2F333B)

/** 封面网格里的一个条目 */
data class CoverItem(
    val key: String,
    val title: String,
    val coverPath: String?,
    val badge: String? = null,
    val progress: Int? = null,       // 0~100，不为 null 时显示下载进度
    val warning: Boolean = false,
)

/** 封面网格（仓库页与搜索页共用） */
fun LazyGridScope.coverGridItems(items: List<CoverItem>, onClick: (CoverItem) -> Unit) {
    items(items, key = { it.key }) { item ->
        CoverCard(item = item, onClick = { onClick(item) })
    }
}

/** 封面 + 下方的名字 + 角标文字 */
@Composable
fun CoverCard(item: CoverItem, onClick: () -> Unit, modifier: Modifier = Modifier) {
    Column(
        modifier = modifier
            .clip(RoundedCornerShape(12.dp))
            .clickable(onClick = onClick)
            .padding(4.dp),
        horizontalAlignment = Alignment.CenterHorizontally,
    ) {
        Box(
            modifier = Modifier
                .fillMaxWidth()
                .aspectRatio(0.74f)
                .clip(RoundedCornerShape(12.dp))
                .background(SurfaceActive)
                .border(1.dp, CardBorder, RoundedCornerShape(12.dp)),
            contentAlignment = Alignment.Center,
        ) {
            if (item.coverPath != null) {
                AsyncImage(
                    model = File(item.coverPath),
                    contentDescription = item.title,
                    contentScale = ContentScale.Fit,
                    modifier = Modifier.fillMaxWidth(),
                )
            } else {
                Text("无封面", color = TextFaint, fontSize = 14.sp)
            }
            if (item.progress != null) {
                Box(
                    modifier = Modifier
                        .matchParentSize()
                        .background(Color(0xAA000000)),
                    contentAlignment = Alignment.Center,
                ) {
                    Column(horizontalAlignment = Alignment.CenterHorizontally) {
                        Text(
                            "${item.progress}%",
                            color = Color.White,
                            fontSize = 24.sp,
                            fontWeight = FontWeight.Bold,
                        )
                        LinearProgressIndicator(
                            progress = { item.progress / 100f },
                            modifier = Modifier
                                .fillMaxWidth(0.7f)
                                .padding(top = 8.dp),
                        )
                    }
                }
            }
        }
        Text(
            text = item.title,
            color = MaterialTheme.colorScheme.onBackground,
            fontSize = 13.sp,
            maxLines = 2,
            overflow = TextOverflow.Ellipsis,
            textAlign = TextAlign.Center,
            modifier = Modifier
                .fillMaxWidth()
                .padding(top = 6.dp),
        )
        if (!item.badge.isNullOrBlank()) {
            Text(
                text = item.badge!!,
                color = if (item.warning) Danger else TextMuted,
                fontSize = 11.sp,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis,
                modifier = Modifier.padding(top = 2.dp),
            )
        }
    }
}

/** 设置页的卡片：标题 + 说明 + 自定义内容 */
@Composable
fun SettingsCard(
    title: String,
    description: String,
    modifier: Modifier = Modifier,
    content: @Composable () -> Unit = {},
) {
    Column(
        modifier = modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(14.dp))
            .background(Surface)
            .border(1.dp, Outline, RoundedCornerShape(14.dp))
            .padding(16.dp),
    ) {
        Text(title, style = MaterialTheme.typography.titleMedium)
        if (description.isNotEmpty()) {
            Text(
                description,
                color = TextMuted,
                fontSize = 13.sp,
                modifier = Modifier.padding(top = 6.dp),
            )
        }
        content()
    }
}

/** 空状态提示 */
@Composable
fun EmptyState(text: String, modifier: Modifier = Modifier, action: (@Composable () -> Unit)? = null) {
    Column(
        modifier = modifier.fillMaxWidth(),
        horizontalAlignment = Alignment.CenterHorizontally,
        verticalArrangement = Arrangement.Center,
    ) {
        Text(text, color = TextMuted, textAlign = TextAlign.Center)
        if (action != null) {
            androidx.compose.foundation.layout.Spacer(Modifier.padding(top = 12.dp))
            action()
        }
    }
}

/** 一行操作按钮 */
@Composable
fun ActionRow(content: @Composable () -> Unit) {
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .padding(top = 12.dp),
        horizontalArrangement = Arrangement.spacedBy(10.dp),
    ) { content() }
}
