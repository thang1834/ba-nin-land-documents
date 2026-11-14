package com.stephhoang.smartdoc.ui

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.KeyboardArrowRight
import androidx.compose.material.icons.outlined.DocumentScanner
import androidx.compose.material.icons.outlined.SearchOff
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.drawWithContent
import androidx.compose.ui.graphics.BlendMode
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.CompositingStrategy
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.withStyle
import androidx.compose.ui.unit.dp
import com.stephhoang.smartdoc.AppModel
import com.stephhoang.smartdoc.core.Batch
import com.stephhoang.smartdoc.core.ExportCheck
import com.stephhoang.smartdoc.core.Naming
import java.time.LocalDate

/**
 * Khu Scan, như `LotListView` của iPhone: chỉ các lô quét theo ngày, mới nhất trên cùng, ô tìm sát trên. Hồ sơ mới vào lô hôm nay
 * bằng nút chụp giữa thanh dưới (giữ lâu: nhập ảnh, chụp bổ sung Bá Nin). Chủ đề Giáng sinh: tuyết rơi nhẹ ở đầu màn.
 */
@Composable
fun HomeScreen(model: AppModel, nav: Nav) {
    val batches by model.batches.collectAsState()
    val scan = batches.filter { it.kind == null }
        .sortedWith(compareByDescending<Batch> { Naming.batchDate(it.name) ?: LocalDate.MIN }.thenByDescending { it.createdAt })
    var query by rememberSaveable { mutableStateOf("") }
    val q = query.trim().uppercase().replace(" ", "")
    val today = Naming.batchName(LocalDate.now())

    Box(Modifier.fillMaxSize()) {
        LazyColumn(Modifier.fillMaxSize()) {
            item { IosSearchField(query, { query = it }, "Tìm theo số seri", Modifier.padding(horizontal = 16.dp).padding(top = 8.dp)) }
            if (q.isNotEmpty()) {
                val hits = scan.flatMap { b -> b.cases.filter { c -> (c.serial ?: c.suggestion)?.compact?.contains(q) == true }.map { b to it } }
                if (hits.isEmpty()) item { IosEmpty(Icons.Outlined.SearchOff, "Không thấy", "Không có hồ sơ nào mang số seri này.") }
                else item {
                    IosSection("${hits.size} hồ sơ") {
                        hits.forEachIndexed { i, (b, c) ->
                            if (i > 0) IosDivider()
                            IosRow(c.displayName, subtitle = "Lô ${b.name}", onClick = { nav.push(Screen.Case(b.id, c.id)) })
                        }
                    }
                }
            } else if (scan.isEmpty()) {
                item { IosEmpty(Icons.Outlined.DocumentScanner, "Chưa có lô nào", "Chạm nút chụp ở giữa thanh dưới để quét sổ.") }
            } else item {
                IosSection {
                    scan.forEachIndexed { i, b ->
                        if (i > 0) IosDivider()
                        val cases = b.cases.count { it.gcnPages.isNotEmpty() || it.gtPages.isNotEmpty() }
                        val pages = b.cases.sumOf { it.gcnPages.size + it.gtPages.size }
                        LotRow(b, b.name == today, ExportCheck.check(b).blockers.map { it.caseId }.distinct().size, "$cases hồ sơ · $pages trang") {
                            nav.push(Screen.Lot(b.id))
                        }
                    }
                }
            }
            item { Spacer(Modifier.height(TabBarClearance + 16.dp)) }
        }
        if (Look.theme.snows) Snowfall(Modifier.fillMaxWidth().height(300.dp)
            .graphicsLayer(compositingStrategy = CompositingStrategy.Offscreen)
            .drawWithContent {
                drawContent()
                drawRect(Brush.verticalGradient(listOf(Color.Black, Color.Black.copy(alpha = 0.6f), Color.Transparent)), blendMode = BlendMode.DstIn)
            })
    }
}

/**
 * Một dòng lô như `LotRow` của iPhone: tên `dd.MM.yy` đậm, "Hôm nay" màu nhấn, dòng phụ "N hồ sơ · M trang" kèm " · K cần xem lại"
 * màu cam; mũi tên mờ bên phải. Dùng cho lô quét và lô đơn.
 */
@Composable
fun LotRow(b: Batch, isToday: Boolean, review: Int, subtitle: String, onClick: () -> Unit) {
    Row(Modifier.fillMaxWidth().clickable(onClick = onClick).heightIn(min = 60.dp).padding(horizontal = 16.dp, vertical = 10.dp),
        verticalAlignment = Alignment.CenterVertically) {
        Column(Modifier.weight(1f)) {
            Row(verticalAlignment = Alignment.Bottom) {
                Text(b.name, style = MaterialTheme.typography.titleMedium)
                if (isToday) {
                    Spacer(Modifier.width(8.dp))
                    Text("Hôm nay", style = MaterialTheme.typography.bodySmall, fontWeight = FontWeight.SemiBold, color = Accent)
                }
            }
            Spacer(Modifier.height(2.dp))
            Text(buildAnnotatedString {
                append(subtitle)
                if (review > 0) withStyle(SpanStyle(color = Orange)) { append(" · $review cần xem lại") }
            }, style = MaterialTheme.typography.bodyMedium, color = ios.secondary)
        }
        Icon(Icons.AutoMirrored.Filled.KeyboardArrowRight, null, tint = ios.tertiary, modifier = Modifier.size(22.dp))
    }
}
