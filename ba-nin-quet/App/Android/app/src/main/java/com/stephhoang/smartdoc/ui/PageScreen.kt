package com.stephhoang.smartdoc.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.AssistChip
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBar
import androidx.compose.material3.TopAppBarDefaults
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.unit.dp
import com.stephhoang.smartdoc.AppModel
import com.stephhoang.smartdoc.core.DocumentKind

/** Xem một trang: xoay, đổi thứ tự, chuyển GCN ↔ GT, bỏ cắt / cắt lại, xóa. */
@OptIn(ExperimentalMaterial3Api::class, ExperimentalLayoutApi::class)
@Composable
fun PageScreen(model: AppModel, s: Screen.Page, nav: Nav) {
    val batches by model.batches.collectAsState()
    val warnings by model.warnings.collectAsState()
    val case = batches.firstOrNull { it.id == s.batchId }?.cases?.firstOrNull { it.id == s.caseId }
    val pages = case?.pages(s.kind).orEmpty()
    val index = pages.indexOfFirst { it.id == s.pageId }
    val page = pages.getOrNull(index) ?: run { Gone(nav); return }
    var confirmDelete by remember { mutableStateOf(false) }

    Column(Modifier.fillMaxSize().background(Color(0xFF111214))) {
        TopAppBar(title = { Text("${s.kind.raw} · trang ${index + 1}/${pages.size}") },
            navigationIcon = { IconButton({ nav.pop() }) { Icon(Icons.AutoMirrored.Filled.ArrowBack, "Quay lại") } },
            colors = TopAppBarDefaults.topAppBarColors(containerColor = Color(0xFF111214), titleContentColor = Color.White,
                navigationIconContentColor = Color.White))
        Box(Modifier.weight(1f).fillMaxWidth().padding(12.dp)) {
            PageImage(model.pageFile(s.batchId, page.file), page.rotation, 2000, Modifier.fillMaxSize())
        }
        val notes = warnings[page.id].orEmpty()
        Column(Modifier.fillMaxWidth().background(Color.White).navigationBarsPadding().padding(12.dp)) {
            Text(
                "%d × %d (%.1f MP)".format(page.width, page.height, page.megapixels) +
                    (if (page.originalFile != null) " · còn bản kia (cắt / gốc)" else "") +
                    (if (notes.isEmpty()) "" else " · Nên chụp lại: " + notes.joinToString(", ")),
                color = if (notes.isEmpty()) Color.DarkGray else Orange)
            FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                AssistChip({ model.rotate(s.batchId, s.caseId, s.kind, page.id) }, { Text("Xoay") })
                if (index > 0) AssistChip({ model.move(s.batchId, s.caseId, s.kind, page.id, -1) }, { Text("Lên trước") })
                if (index < pages.size - 1) AssistChip({ model.move(s.batchId, s.caseId, s.kind, page.id, 1) }, { Text("Xuống sau") })
                AssistChip({ model.moveToOtherKind(s.batchId, s.caseId, s.kind, page.id); nav.pop() },
                    { Text("Chuyển sang ${s.kind.other.raw}") })
                if (page.originalFile != null) AssistChip({ model.toggleCrop(s.batchId, s.caseId, s.kind, page.id) },
                    { Text("Đổi bản cắt ↔ ảnh gốc") })
                AssistChip({ confirmDelete = true }, { Text("Xóa trang") })
            }
        }
    }
    if (confirmDelete) AlertDialog(onDismissRequest = { confirmDelete = false },
        title = { Text("Xóa trang ${index + 1} của ${s.kind.raw}?") },
        text = { Text(if (s.kind == DocumentKind.GCN && index == 0) "Đây là trang bìa: số seri đọc từ bìa này sẽ bị bỏ." else "Không lấy lại được.") },
        confirmButton = { TextButton({ confirmDelete = false; model.deletePage(s.batchId, s.caseId, s.kind, page.id); nav.pop() }) { Text("Xóa") } },
        dismissButton = { TextButton({ confirmDelete = false }) { Text("Thôi") } })
}
