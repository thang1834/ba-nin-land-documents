package com.stephhoang.smartdoc.ui

import androidx.compose.animation.animateColorAsState
import androidx.compose.animation.core.Spring
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.spring
import androidx.compose.foundation.ExperimentalFoundationApi
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.combinedClickable
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.interaction.collectIsPressedAsState
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Badge
import androidx.compose.material.icons.filled.Description
import androidx.compose.material.icons.filled.DocumentScanner
import androidx.compose.material.icons.filled.Map
import androidx.compose.material.icons.filled.PhotoCamera
import androidx.compose.material.icons.filled.Settings
import androidx.compose.material.icons.outlined.Description
import androidx.compose.material.icons.outlined.DocumentScanner
import androidx.compose.material.icons.outlined.Map
import androidx.compose.material.icons.outlined.Settings
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.scale
import androidx.compose.ui.draw.shadow
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.hapticfeedback.HapticFeedbackType
import androidx.compose.ui.platform.LocalHapticFeedback
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp

/** Một mục trên menu giữ lâu của nút chụp. */
data class CaptureMenuItem(val title: String, val icon: ImageVector, val onClick: () -> Unit)

/** Chừa đáy cho thanh dưới nổi (viên 58 + khe + nút chụp nhô lên), như `FloatingTabBar.clearance` của iPhone. */
val TabBarClearance = 84.dp

/** Chừa đáy cuối mọi màn cuộn có thanh dưới nổi: cao thanh + nút chụp nhô lên + khe, để ô cuối không nằm dưới thanh. */
@Composable
fun TabBarSpacer() = Spacer(Modifier.height(TabBarClearance + 32.dp))

/**
 * Thanh dưới tự vẽ như app iPhone (`FloatingTabBar.swift`): viên nổi bo tròn, Scan · Đơn bên trái, Bản đồ · Cài đặt bên phải,
 * nút chụp tròn màu nhấn nhô lên ở giữa. Khu đang chọn: biểu tượng đặc, màu nhấn, viên sáng nhạt sau; rung nhẹ khi đổi khu.
 * Nút chụp: chạm là quét sổ (khu Đơn: chụp căn cước làm đơn), giữ lâu mở menu các cách khác.
 */
@OptIn(ExperimentalFoundationApi::class)
@Composable
fun FloatingTabBar(selected: Tab, onSelect: (Tab) -> Unit, onCapture: () -> Unit, menu: List<CaptureMenuItem>, modifier: Modifier = Modifier) {
    val haptics = LocalHapticFeedback.current
    Box(modifier.fillMaxWidth().padding(horizontal = 14.dp).padding(bottom = 2.dp), contentAlignment = Alignment.BottomCenter) {
        Row(Modifier.widthIn(max = 440.dp).fillMaxWidth().height(58.dp)
            .shadow(12.dp, CircleShape, ambientColor = Color.Black.copy(alpha = 0.15f), spotColor = Color.Black.copy(alpha = 0.15f))
            .clip(CircleShape).background(ios.cell.copy(alpha = if (ios.dark) 0.94f else 0.96f))
            .border(0.5.dp, MaterialTheme.colorScheme.onSurface.copy(alpha = 0.08f), CircleShape).padding(4.dp),
            horizontalArrangement = Arrangement.spacedBy(2.dp), verticalAlignment = Alignment.CenterVertically) {
            for (t in listOf(Tab.HOME, Tab.FORMS)) TabItem(t, t == selected) { if (t != selected) haptics.performHapticFeedback(HapticFeedbackType.TextHandleMove); onSelect(t) }
            Spacer(Modifier.size(68.dp))
            for (t in listOf(Tab.MAP, Tab.SETTINGS)) TabItem(t, t == selected) { if (t != selected) haptics.performHapticFeedback(HapticFeedbackType.TextHandleMove); onSelect(t) }
        }
        CaptureButton(selected == Tab.FORMS, onCapture, menu, Modifier.offset(y = (-(58 + 14 - 62)).dp))
    }
}

@Composable
private fun androidx.compose.foundation.layout.RowScope.TabItem(tab: Tab, selected: Boolean, onClick: () -> Unit) {
    val source = remember { MutableInteractionSource() }
    val pressed by source.collectIsPressedAsState()
    val scale by animateFloatAsState(if (pressed) 0.88f else 1f, spring(dampingRatio = 0.6f, stiffness = Spring.StiffnessMedium), label = "nhan")
    val tint by animateColorAsState(if (selected) MaterialTheme.colorScheme.primary else ios.secondary, label = "mau")
    val bg by animateColorAsState(if (selected) MaterialTheme.colorScheme.onSurface.copy(alpha = 0.09f) else Color.Transparent, label = "nen")
    Column(Modifier.weight(1f).fillMaxHeight().scale(scale).clip(CircleShape).background(bg)
        .combinedClickable(interactionSource = source, indication = null, onClick = onClick),
        horizontalAlignment = Alignment.CenterHorizontally, verticalArrangement = Arrangement.Center) {
        Icon(if (selected) tab.selectedIcon else tab.icon, null, tint = tint, modifier = Modifier.size(24.dp))
        Spacer(Modifier.height(3.dp))
        Text(tab.label, color = tint, fontSize = 10.5.sp, fontWeight = if (selected) FontWeight.Bold else FontWeight.SemiBold, maxLines = 1)
    }
}

@OptIn(ExperimentalFoundationApi::class)
@Composable
private fun CaptureButton(forForm: Boolean, onCapture: () -> Unit, menu: List<CaptureMenuItem>, modifier: Modifier) {
    val haptics = LocalHapticFeedback.current
    var open by remember { mutableStateOf(false) }
    val source = remember { MutableInteractionSource() }
    val pressed by source.collectIsPressedAsState()
    val scale by animateFloatAsState(if (pressed) 0.9f else 1f, spring(dampingRatio = 0.6f, stiffness = Spring.StiffnessMedium), label = "nhan")
    val accent = MaterialTheme.colorScheme.primary
    Box(modifier) {
        Box(Modifier.size(62.dp).scale(scale)
            .shadow(8.dp, CircleShape, ambientColor = Color.Black.copy(alpha = 0.22f), spotColor = Color.Black.copy(alpha = 0.22f))
            .clip(CircleShape).background(accent)
            .background(Brush.verticalGradient(listOf(Color.White.copy(alpha = 0.24f), Color.Transparent)))
            .border(1.dp, Color.White.copy(alpha = 0.28f), CircleShape)
            .combinedClickable(interactionSource = source, indication = null,
                onClickLabel = if (forForm) "Chụp căn cước, mở đơn mới" else "Quét sổ",
                onLongClick = { if (menu.isNotEmpty()) { haptics.performHapticFeedback(HapticFeedbackType.LongPress); open = true } },
                onClick = { haptics.performHapticFeedback(HapticFeedbackType.LongPress); onCapture() }),
            contentAlignment = Alignment.Center) {
            Icon(if (forForm) Icons.Filled.Badge else Icons.Filled.PhotoCamera, if (forForm) "Chụp căn cước làm đơn" else "Quét sổ",
                tint = Color.White, modifier = Modifier.size(28.dp))
        }
        DropdownMenu(open, { open = false }) {
            for (m in menu) DropdownMenuItem({ Text(m.title) }, { open = false; m.onClick() }, leadingIcon = { Icon(m.icon, null) })
        }
    }
}

/** Biểu tượng thường / đặc của từng khu (SF Symbols → Material). */
val Tab.selectedIcon: ImageVector get() = when (this) {
    Tab.HOME -> Icons.Filled.DocumentScanner
    Tab.FORMS -> Icons.Filled.Description
    Tab.MAP -> Icons.Filled.Map
    Tab.SETTINGS -> Icons.Filled.Settings
}
