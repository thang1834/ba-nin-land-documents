package com.stephhoang.smartdoc.ui

import androidx.compose.material3.CenterAlignedTopAppBar
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.Box
import androidx.compose.material.icons.filled.Error
import androidx.compose.material.icons.outlined.Description
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.withStyle
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.filled.CameraAlt
import androidx.compose.material.icons.outlined.Delete
import androidx.compose.material.icons.outlined.IosShare
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import com.stephhoang.smartdoc.AppModel
import com.stephhoang.smartdoc.CaptureTarget
import com.stephhoang.smartdoc.core.CaseRecord
import com.stephhoang.smartdoc.core.DocumentKind
import com.stephhoang.smartdoc.core.ExportCheck
import com.stephhoang.smartdoc.core.SerialStatus
import kotlinx.coroutines.launch
import java.util.UUID

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun LotScreen(model: AppModel, batchId: UUID, nav: Nav, snack: SnackbarHostState) {
    val batches by model.batches.collectAsState()
    val batch = batches.firstOrNull { it.id == batchId } ?: run { Gone(nav); return }
    val context = rememberContext()
    val scope = rememberCoroutineScope()
    val check = ExportCheck.check(batch)
    var confirmDelete by remember { mutableStateOf(false) }
    val cases = batch.cases.filter { it.gcnPages.isNotEmpty() || it.gtPages.isNotEmpty() }

    Column(Modifier.fillMaxSize()) {
        CenterAlignedTopAppBar(title = { Text(batch.name, style = MaterialTheme.typography.titleMedium) }, windowInsets = androidx.compose.foundation.layout.WindowInsets(0),
            colors = androidx.compose.material3.TopAppBarDefaults.centerAlignedTopAppBarColors(containerColor = MaterialTheme.colorScheme.background),
            navigationIcon = { IconButton({ nav.pop() }) { Icon(Icons.AutoMirrored.Filled.ArrowBack, "Quay lại", tint = Accent) } },
            actions = {
                IconButton({
                    scope.launch {
                        model.exportLot(batchId).onSuccess { shareFile(context, it, "application/zip") }
                            .onFailure { snack.showSnackbar(it.message ?: "Không xuất được") }
                    }
                }) { Icon(Icons.Outlined.IosShare, "Xuất ZIP", tint = Accent) }
                DriveUploadAction(model, batch, nav)
                BaNinSendAction(model, batch)
                IconButton({ confirmDelete = true }) { Icon(Icons.Outlined.Delete, "Xóa lô", tint = Accent) }
            })
        DriveUploadBar(model, batchId)
        BaNinSendBar(model, batchId)
        // như iPhone: hồ sơ mới chụp nằm trên cùng; chụp thêm bằng nút chụp giữa thanh dưới (vào đúng lô này)
        val review = cases.count { c -> check.blockers.any { it.caseId == c.id } }
        val pages = cases.sumOf { it.gcnPages.size + it.gtPages.size }
        LazyColumn(Modifier.weight(1f)) {
            if (cases.isEmpty()) item { IosEmpty(Icons.Filled.CameraAlt, "Lô chưa có hồ sơ", "Chạm nút chụp ở giữa thanh dưới để quét sổ vào lô này.") }
            else item {
                IosSection("${cases.size} hồ sơ · $pages trang" + (if (review > 0) " · $review cần xem lại" else "")) {
                    cases.asReversed().forEachIndexed { i, c ->
                        if (i > 0) IosDivider(76.dp)
                        CaseRow(model, batchId, c, check.blockers.filter { it.caseId == c.id }.map { it.text },
                            check.warnings.filter { it.caseId == c.id }.map { it.text }) { nav.push(Screen.Case(batchId, c.id)) }
                    }
                }
            }
            item { TabBarSpacer() }
        }
    }
    if (confirmDelete) AlertDialog(onDismissRequest = { confirmDelete = false },
        title = { Text("Xóa lô ${batch.name}?") },
        text = { Text("Xóa ${cases.size} hồ sơ và mọi ảnh của lô trên máy này. Không lấy lại được.") },
        confirmButton = { TextButton({ confirmDelete = false; model.deleteBatch(batchId); nav.pop() }) { Text("Xóa lô") } },
        dismissButton = { TextButton({ confirmDelete = false }) { Text("Thôi") } })
}

/**
 * Một hồ sơ trong lô như iPhone (`LotView`): ảnh bìa 44 × 60 bo 4, tên (seri) đậm vừa, dòng nhắc cam khi cần xem lại, "GCN n · GT n"
 * (GT 0 màu cam); đang đọc seri thì có vòng quay nhỏ bên phải.
 */
@Composable
fun CaseRow(model: AppModel, batchId: UUID, c: CaseRecord, blockers: List<String>, warnings: List<String>, onClick: () -> Unit) {
    Row(Modifier.fillMaxWidth().clickable(onClick = onClick).padding(horizontal = 16.dp, vertical = 8.dp), verticalAlignment = Alignment.CenterVertically) {
        val cover = c.gcnPages.firstOrNull() ?: c.gtPages.firstOrNull()
        Box(Modifier.size(44.dp, 60.dp).clip(RoundedCornerShape(4.dp)).border(0.5.dp, ios.separator, RoundedCornerShape(4.dp))) {
            if (cover != null) PageImage(model.pageFile(batchId, cover.file), cover.rotation, 240, Modifier.matchParentSize(), ContentScale.Crop)
            else Icon(Icons.Outlined.Description, null, tint = ios.secondary, modifier = Modifier.align(Alignment.Center))
        }
        Spacer(Modifier.width(16.dp))
        Column(Modifier.weight(1f)) {
            Text(c.displayName, style = MaterialTheme.typography.bodyLarge, fontWeight = FontWeight.Medium, maxLines = 1)
            val note = when {
                c.awaitsCover -> "Thiếu bìa GCN"
                c.serialStatus == SerialStatus.SUGGESTED -> "Xác nhận seri"
                !c.serialStatus.isNamed && c.serialStatus != SerialStatus.PENDING -> "Chưa có seri"
                else -> blockers.firstOrNull()
            }
            note?.let {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Icon(Icons.Filled.Error, null, tint = Orange, modifier = Modifier.size(14.dp))
                    Spacer(Modifier.width(4.dp))
                    Text(it, style = MaterialTheme.typography.bodyMedium, color = Orange, maxLines = 1)
                }
            } ?: warnings.firstOrNull()?.let { Text(it, style = MaterialTheme.typography.bodyMedium, color = ios.secondary, maxLines = 1) }
            Text(buildAnnotatedString {
                append("GCN ${c.gcnPages.size} · ")
                if (c.gtPages.isEmpty()) withStyle(SpanStyle(color = Orange)) { append("GT 0") } else append("GT ${c.gtPages.size}")
            }, style = if (note != null) MaterialTheme.typography.bodySmall else MaterialTheme.typography.bodyMedium, color = ios.secondary)
        }
        if (c.serialStatus == SerialStatus.PENDING && c.gcnPages.isNotEmpty())
            androidx.compose.material3.CircularProgressIndicator(Modifier.size(18.dp), strokeWidth = 2.dp)
    }
}

@Composable
fun OutlinedAction(text: String, onClick: () -> Unit, modifier: Modifier = Modifier) {
    OutlinedButton(onClick, modifier) { Text(text) }
}

@Composable
fun Gap(h: Int = 12) = Spacer(Modifier.height(h.dp))

/** Mục đang xem không còn (đã xóa): quay lại màn trước. */
@Composable
fun Gone(nav: Nav) {
    androidx.compose.runtime.LaunchedEffect(Unit) { nav.pop() }
}
