package com.stephhoang.smartdoc.ui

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
import androidx.compose.material3.TopAppBar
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
        TopAppBar(title = { Text("Lô ${batch.name}") }, windowInsets = androidx.compose.foundation.layout.WindowInsets(0),
            navigationIcon = { IconButton({ nav.pop() }) { Icon(Icons.AutoMirrored.Filled.ArrowBack, "Quay lại") } },
            actions = {
                IconButton({
                    scope.launch {
                        model.exportLot(batchId).onSuccess { shareFile(context, it, "application/zip") }
                            .onFailure { snack.showSnackbar(it.message ?: "Không xuất được") }
                    }
                }) { Icon(Icons.Outlined.IosShare, "Xuất ZIP") }
                DriveUploadAction(model, batch, nav)
                IconButton({ confirmDelete = true }) { Icon(Icons.Outlined.Delete, "Xóa lô") }
            })
        DriveUploadBar(model, batchId)
        LazyColumn(Modifier.weight(1f), contentPadding = PaddingValues(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            item {
                Text("${cases.size} hồ sơ · ${check.blockers.size} cần xử lý · ${check.warnings.size} lưu ý",
                    color = MaterialTheme.colorScheme.onSurfaceVariant)
            }
            items(cases, key = { it.id }) { c ->
                CaseRow(model, batchId, c, check.blockers.filter { it.caseId == c.id }.map { it.text },
                    check.warnings.filter { it.caseId == c.id }.map { it.text }) { nav.push(Screen.Case(batchId, c.id)) }
            }
        }
        Row(Modifier.fillMaxWidth().padding(16.dp), horizontalArrangement = Arrangement.spacedBy(12.dp)) {
            Button({ nav.push(Screen.Camera(CaptureTarget(batchId, null, DocumentKind.GCN))) }, Modifier.weight(1f)) {
                Icon(Icons.Filled.CameraAlt, null); Spacer(Modifier.width(8.dp)); Text("Quét hồ sơ mới")
            }
        }
    }
    if (confirmDelete) AlertDialog(onDismissRequest = { confirmDelete = false },
        title = { Text("Xóa lô ${batch.name}?") },
        text = { Text("Xóa ${cases.size} hồ sơ và mọi ảnh của lô trên máy này. Không lấy lại được.") },
        confirmButton = { TextButton({ confirmDelete = false; model.deleteBatch(batchId); nav.pop() }) { Text("Xóa lô") } },
        dismissButton = { TextButton({ confirmDelete = false }) { Text("Thôi") } })
}

@Composable
fun CaseRow(model: AppModel, batchId: UUID, c: CaseRecord, blockers: List<String>, warnings: List<String>, onClick: () -> Unit) {
    Card(Modifier.fillMaxWidth().clickable(onClick = onClick)) {
        Row(Modifier.padding(12.dp), verticalAlignment = Alignment.CenterVertically) {
            val cover = c.gcnPages.firstOrNull() ?: c.gtPages.firstOrNull()
            if (cover != null) PageImage(model.pageFile(batchId, cover.file), cover.rotation, 240,
                Modifier.size(52.dp, 68.dp).clip(RoundedCornerShape(6.dp)), ContentScale.Crop)
            Spacer(Modifier.width(12.dp))
            Column(Modifier.weight(1f)) {
                Text(c.displayName, fontWeight = FontWeight.SemiBold)
                Text("GCN ${c.gcnPages.size} · GT ${c.gtPages.size}", style = MaterialTheme.typography.bodySmall)
                (blockers + warnings).firstOrNull()?.let {
                    Text(it, style = MaterialTheme.typography.bodySmall, color = if (blockers.isNotEmpty()) Orange else MaterialTheme.colorScheme.onSurfaceVariant)
                }
            }
            when {
                c.serialStatus == SerialStatus.PENDING && c.gcnPages.isNotEmpty() -> Chip("Đang đọc", Accent)
                c.awaitsCover -> Chip("Chờ GCN", Amber)
                c.serialStatus == SerialStatus.SUGGESTED -> Chip("Cần xác nhận", Orange)
                !c.serialStatus.isNamed -> Chip("Chưa có tên", Orange)
                else -> Chip("Đã đặt tên", Green)
            }
        }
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
