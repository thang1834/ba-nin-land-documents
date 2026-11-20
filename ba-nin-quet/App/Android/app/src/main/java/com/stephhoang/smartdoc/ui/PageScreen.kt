package com.stephhoang.smartdoc.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.pager.HorizontalPager
import androidx.compose.foundation.pager.rememberPagerState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.RotateRight
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.outlined.Delete
import androidx.compose.material.icons.outlined.SwapHoriz
import androidx.compose.material.icons.outlined.SwapVert
import androidx.compose.material.icons.outlined.Visibility
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import com.stephhoang.smartdoc.AppModel
import com.stephhoang.smartdoc.core.DocumentKind

/**
 * Xem một trang như `PageViewer` của iPhone: nền đen, "GCN 1/3" giữa trên, nút đóng; dưới là hàng biểu tượng Xoay, bản cắt ↔ ảnh
 * gốc, Chuyển sang GCN/GT, Sắp xếp (lên trước / xuống sau), Xóa trang. Dòng nhỏ trên hàng nút: cỡ ảnh và lời nhắc chụp lại.
 * Vuốt trái / phải sang trang trước / sau cùng loại giấy (20/11/2026); các nút áp vào trang đang xem.
 */
@Composable
fun PageScreen(model: AppModel, s: Screen.Page, nav: Nav) {
    val batches by model.batches.collectAsState()
    val warnings by model.warnings.collectAsState()
    val case = batches.firstOrNull { it.id == s.batchId }?.cases?.firstOrNull { it.id == s.caseId }
    val pages = case?.pages(s.kind).orEmpty()
    val start = pages.indexOfFirst { it.id == s.pageId }
    if (start < 0) { Gone(nav); return }
    val pager = rememberPagerState(initialPage = start) { pages.size }
    val index = pager.currentPage.coerceIn(0, pages.size - 1)
    val page = pages[index]
    var confirmDelete by remember { mutableStateOf(false) }
    var order by remember { mutableStateOf(false) }
    var follow by remember { mutableStateOf<java.util.UUID?>(null) }    // Sắp xếp: trang vừa dời — lật theo tới chỗ mới
    LaunchedEffect(pages, follow) {
        val i = pages.indexOfFirst { it.id == follow }
        if (i >= 0 && i != pager.currentPage) pager.scrollToPage(i)
        follow = null
    }
    DarkSystemBars()

    Box(Modifier.fillMaxSize().background(Color.Black)) {
        HorizontalPager(pager, Modifier.fillMaxSize(), key = { pages[it].id }) { i ->
            PageImage(model.pageFile(s.batchId, pages[i].file), pages[i].rotation, 2000, Modifier.fillMaxSize().padding(top = 96.dp, bottom = 150.dp))
        }
        Box(Modifier.fillMaxWidth().background(Brush.verticalGradient(listOf(Color.Black.copy(alpha = 0.6f), Color.Transparent)))
            .statusBarsPadding().padding(horizontal = 8.dp, vertical = 6.dp)) {
            IconButton({ nav.pop() }, Modifier.align(Alignment.CenterStart)) { Icon(Icons.Filled.Close, "Đóng", tint = Color.White) }
            Text("${s.kind.raw} ${index + 1}/${pages.size}", color = Color.White, style = MaterialTheme.typography.titleMedium,
                modifier = Modifier.align(Alignment.Center))
            if (page.originalFile != null) IconButton({ model.toggleCrop(s.batchId, s.caseId, s.kind, page.id) }, Modifier.align(Alignment.CenterEnd)) {
                Icon(Icons.Outlined.Visibility, "Đổi bản cắt ↔ ảnh gốc", tint = Color.White)
            }
        }
        val notes = warnings[page.id].orEmpty()
        Column(Modifier.align(Alignment.BottomCenter).fillMaxWidth()
            .background(Brush.verticalGradient(listOf(Color.Transparent, Color.Black.copy(alpha = 0.7f)))).navigationBarsPadding()
            .padding(horizontal = 12.dp, vertical = 8.dp), horizontalAlignment = Alignment.CenterHorizontally) {
            Text(
                "%d × %d (%.1f MP)".format(page.width, page.height, page.megapixels) +
                    (if (page.originalFile != null) " · còn bản kia (cắt / gốc)" else "") +
                    (if (notes.isEmpty()) "" else " · Nên chụp lại: " + notes.joinToString(", ")),
                color = if (notes.isEmpty()) Color.White.copy(alpha = 0.7f) else Color(0xFFFFB86B),
                style = MaterialTheme.typography.bodySmall, textAlign = TextAlign.Center, modifier = Modifier.padding(bottom = 8.dp))
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceEvenly) {
                BarButton("Xoay", Icons.AutoMirrored.Filled.RotateRight) { model.rotate(s.batchId, s.caseId, s.kind, page.id) }
                BarButton("Sang ${s.kind.other.raw}", Icons.Outlined.SwapHoriz) { model.moveToOtherKind(s.batchId, s.caseId, s.kind, page.id); nav.pop() }
                if (pages.size > 1) Box {
                    BarButton("Sắp xếp", Icons.Outlined.SwapVert) { order = true }
                    DropdownMenu(order, { order = false }) {
                        if (index > 0) DropdownMenuItem({ Text("Trang lên trước") }, { order = false; follow = page.id; model.move(s.batchId, s.caseId, s.kind, page.id, -1) })
                        if (index < pages.size - 1) DropdownMenuItem({ Text("Trang xuống sau") }, { order = false; follow = page.id; model.move(s.batchId, s.caseId, s.kind, page.id, 1) })
                    }
                }
                BarButton("Xóa trang", Icons.Outlined.Delete) { confirmDelete = true }
            }
        }
    }
    if (confirmDelete) AlertDialog(onDismissRequest = { confirmDelete = false },
        title = { Text("Xóa trang ${index + 1} của ${s.kind.raw}?") },
        text = { Text(if (s.kind == DocumentKind.GCN && index == 0) "Đây là trang bìa: số seri đọc từ bìa này sẽ bị bỏ." else "Không lấy lại được.") },
        confirmButton = { TextButton({ confirmDelete = false; model.deletePage(s.batchId, s.caseId, s.kind, page.id); nav.pop() }) { Text("Xóa", color = IosRed) } },
        dismissButton = { TextButton({ confirmDelete = false }) { Text("Thôi") } })
}

/** Nút của thanh dưới màn xem trang: biểu tượng trắng, tên nhỏ bên dưới. */
@Composable
private fun BarButton(title: String, icon: ImageVector, onClick: () -> Unit) {
    Column(Modifier.clip(RoundedCornerShape(10.dp)).clickable(onClick = onClick).padding(horizontal = 10.dp, vertical = 6.dp),
        horizontalAlignment = Alignment.CenterHorizontally) {
        Icon(icon, title, tint = Color.White, modifier = Modifier.size(24.dp))
        Text(title, color = Color.White.copy(alpha = 0.85f), style = MaterialTheme.typography.labelSmall, fontWeight = FontWeight.Medium, maxLines = 1)
    }
}
