package com.stephhoang.smartdoc.ui

import android.app.Activity
import android.content.pm.ActivityInfo
import android.graphics.Bitmap
import androidx.activity.compose.BackHandler
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.detectDragGestures
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.Undo
import androidx.compose.material.icons.filled.Check
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.outlined.Delete
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.StrokeJoin
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.layout.onSizeChanged
import androidx.compose.ui.platform.LocalView
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.IntSize
import androidx.compose.ui.unit.dp
import androidx.core.view.WindowCompat
import androidx.core.view.WindowInsetsCompat
import androidx.core.view.WindowInsetsControllerCompat
import java.io.ByteArrayOutputStream

/**
 * Ký như `FormSignaturePad` của iPhone: cả màn hình là tờ giấy trắng xoay ngang, ẩn thanh hệ thống, dòng ký xám có dấu × và họ
 * tên người ký dưới dòng (chỉ để canh, không vào ảnh); trên cùng bốn nút tròn: Đóng, Hoàn tác nét vừa ký, Xóa hết, Lưu (màu
 * nhấn). Đóng khi đã ký mà chưa lưu thì hỏi. Nét đen trên nền trong suốt, gửi PNG như trang điện thoại của Bá Nin (máy chủ tự cắt
 * sát nét, `cccd.chuan_chu_ky`).
 */
@Composable
fun SignatureScreen(title: String, onCancel: () -> Unit, doneLabel: String = "Gửi chữ ký", name: String = "", onDone: (ByteArray) -> Unit) {
    val strokes = remember { mutableStateListOf<List<Offset>>() }
    var current by remember { mutableStateOf<List<Offset>>(emptyList()) }
    var cleared by remember { mutableStateOf<List<List<Offset>>?>(null) }
    var size by remember { mutableStateOf(IntSize.Zero) }
    var confirmClose by remember { mutableStateOf(false) }
    val hasInk = strokes.isNotEmpty()
    val view = LocalView.current
    DisposableEffect(Unit) {
        val activity = view.context as? Activity
        val window = activity?.window
        val controller = window?.let { WindowCompat.getInsetsController(it, view) }
        controller?.systemBarsBehavior = WindowInsetsControllerCompat.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE
        controller?.hide(WindowInsetsCompat.Type.systemBars())
        val before = activity?.requestedOrientation
        activity?.requestedOrientation = ActivityInfo.SCREEN_ORIENTATION_SENSOR_LANDSCAPE
        onDispose {
            controller?.show(WindowInsetsCompat.Type.systemBars())
            // về dọc như iPhone, rồi trả hướng cũ: máy nằm phẳng thì cảm biến không xoay lại, app không kẹt ở ngang
            if (before != null) {
                activity.requestedOrientation = ActivityInfo.SCREEN_ORIENTATION_PORTRAIT
                view.postDelayed({ activity.requestedOrientation = before }, 800)
            }
            Look.barsRefresh++
        }
    }
    fun close() { if (hasInk) confirmClose = true else onCancel() }
    BackHandler { close() }

    Box(Modifier.fillMaxSize().background(Color.White)) {
        // dòng ký, dấu ×, họ tên: chỉ để canh, ảnh chữ ký chỉ lấy nét
        Canvas(Modifier.fillMaxSize()) {
            val y = size.height * 0.68f
            val inset = 40.dp.toPx()
            drawLine(Color(0xFFC7C7C7), Offset(inset, y), Offset(size.width - inset, y), 1.5.dp.toPx())
            val x = inset + 10.dp.toPx(); val c = y - 18.dp.toPx(); val r = 7.dp.toPx()
            drawLine(Color(0xFFA6A6A6), Offset(x - r, c - r), Offset(x + r, c + r), 1.2.dp.toPx())
            drawLine(Color(0xFFA6A6A6), Offset(x - r, c + r), Offset(x + r, c - r), 1.2.dp.toPx())
        }
        if (name.isNotEmpty()) Text(name, color = Color(0xFF808080), style = MaterialTheme.typography.bodyMedium, textAlign = TextAlign.Center, maxLines = 1,
            modifier = Modifier.fillMaxWidth().align(Alignment.TopCenter).padding(top = with(androidx.compose.ui.platform.LocalDensity.current) {
                (size.height * 0.68f).toDp() + 12.dp
            }))
        Canvas(Modifier.fillMaxSize().onSizeChanged { size = it }.pointerInput(Unit) {
            detectDragGestures(
                onDragStart = { current = listOf(it) },
                onDrag = { change, _ -> current = current + change.position },
                onDragEnd = { if (current.size > 1) { strokes.add(current); cleared = null }; current = emptyList() },
            )
        }) {
            (strokes + listOf(current)).forEach { s ->
                if (s.size < 2) return@forEach
                val path = Path().apply { moveTo(s[0].x, s[0].y); s.drop(1).forEach { lineTo(it.x, it.y) } }
                drawPath(path, Color.Black, style = Stroke(width = 3.dp.toPx(), cap = StrokeCap.Round, join = StrokeJoin.Round))
            }
        }
        Row(Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 10.dp), horizontalArrangement = Arrangement.spacedBy(12.dp),
            verticalAlignment = Alignment.CenterVertically) {
            PadButton(Icons.Filled.Close, "Đóng") { close() }
            Text(title, color = Color(0xFF8E8E93), style = MaterialTheme.typography.bodyMedium, maxLines = 1, modifier = Modifier.weight(1f))
            PadButton(Icons.AutoMirrored.Filled.Undo, "Hoàn tác nét vừa ký", enabled = hasInk || cleared != null) {
                if (strokes.isNotEmpty()) strokes.removeAt(strokes.lastIndex)
                else cleared?.let { strokes.addAll(it); cleared = null }
            }
            PadButton(Icons.Outlined.Delete, "Xóa hết, ký lại", enabled = hasInk) { cleared = strokes.toList(); strokes.clear() }
            PadButton(Icons.Filled.Check, doneLabel, enabled = hasInk, prominent = true) { onDone(png(strokes, size)) }
        }
    }
    if (confirmClose) AlertDialog(onDismissRequest = { confirmClose = false }, title = { Text("Bỏ chữ ký chưa lưu?") },
        confirmButton = { TextButton({ confirmClose = false; onCancel() }) { Text("Bỏ chữ ký", color = IosRed) } },
        dismissButton = { TextButton({ confirmClose = false }) { Text("Hủy") } })
}

/** Nút tròn 44 của khung ký: nền xám nhạt trên giấy trắng; nút Lưu nền màu nhấn. */
@Composable
private fun PadButton(icon: ImageVector, label: String, enabled: Boolean = true, prominent: Boolean = false, onClick: () -> Unit) {
    val bg = when {
        prominent && enabled -> Accent
        prominent -> Color.Black.copy(alpha = 0.12f)
        else -> Color.Black.copy(alpha = 0.06f)
    }
    val fg = if (prominent) Color.White else Color.Black.copy(alpha = if (enabled) 0.75f else 0.25f)
    Box(Modifier.size(44.dp).clip(CircleShape).background(bg).clickable(enabled = enabled, onClick = onClick), contentAlignment = Alignment.Center) {
        Icon(icon, label, tint = fg, modifier = Modifier.size(22.dp))
    }
}

private fun png(strokes: List<List<Offset>>, size: IntSize): ByteArray {
    val bmp = Bitmap.createBitmap(size.width.coerceAtLeast(1), size.height.coerceAtLeast(1), Bitmap.Config.ARGB_8888)
    val c = android.graphics.Canvas(bmp)
    val p = android.graphics.Paint(android.graphics.Paint.ANTI_ALIAS_FLAG).apply {
        color = android.graphics.Color.BLACK; style = android.graphics.Paint.Style.STROKE
        strokeWidth = size.width / 120f; strokeCap = android.graphics.Paint.Cap.ROUND; strokeJoin = android.graphics.Paint.Join.ROUND
    }
    for (s in strokes) {
        val path = android.graphics.Path().apply { moveTo(s[0].x, s[0].y); s.drop(1).forEach { lineTo(it.x, it.y) } }
        c.drawPath(path, p)
    }
    return ByteArrayOutputStream().also { bmp.compress(Bitmap.CompressFormat.PNG, 100, it) }.toByteArray()
}
