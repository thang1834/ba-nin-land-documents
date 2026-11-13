package com.stephhoang.smartdoc.ui

import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.filled.CameraAlt
import androidx.compose.material.icons.outlined.Delete
import androidx.compose.material.icons.outlined.IosShare
import androidx.compose.material.icons.outlined.PhotoLibrary
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.FilledTonalButton
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBar
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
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
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardCapitalization
import androidx.compose.ui.unit.dp
import com.stephhoang.smartdoc.AppModel
import com.stephhoang.smartdoc.CaptureTarget
import com.stephhoang.smartdoc.core.CaseRecord
import com.stephhoang.smartdoc.core.DocumentKind
import com.stephhoang.smartdoc.core.SerialStatus
import kotlinx.coroutines.launch
import java.util.UUID

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun CaseScreen(model: AppModel, batchId: UUID, caseId: UUID, nav: Nav, snack: SnackbarHostState) {
    val batches by model.batches.collectAsState()
    val batch = batches.firstOrNull { it.id == batchId }
    val case = batch?.cases?.firstOrNull { it.id == caseId } ?: run { Gone(nav); return }
    val context = rememberContext()
    val scope = rememberCoroutineScope()
    var confirmDelete by remember { mutableStateOf(false) }
    var importKind by remember { mutableStateOf(DocumentKind.GCN) }
    val picker = rememberImagePicker { uris -> scope.launch { model.importImages(CaptureTarget(batchId, caseId, importKind), uris) } }

    Column(Modifier.fillMaxSize()) {
        TopAppBar(title = { Text(case.displayName) }, windowInsets = androidx.compose.foundation.layout.WindowInsets(0),
            navigationIcon = { IconButton({ nav.pop() }) { Icon(Icons.AutoMirrored.Filled.ArrowBack, "Quay lại") } },
            actions = { IconButton({ confirmDelete = true }) { Icon(Icons.Outlined.Delete, "Xóa hồ sơ") } })
        Column(Modifier.weight(1f).verticalScroll(rememberScrollState()).padding(16.dp)) {
            SerialCard(model, batchId, case, snack)
            BaNinCaseCard(model, batchId, case)
            for (kind in DocumentKind.entries) {
                Gap(20)
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Text("${kind.raw} · ${case.pages(kind).size} trang", style = MaterialTheme.typography.titleMedium, modifier = Modifier.weight(1f))
                    if (case.pages(kind).isNotEmpty()) IconButton({
                        scope.launch { model.casePdf(batchId, caseId, kind)?.let { shareFile(context, it, "application/pdf") } }
                    }) { Icon(Icons.Outlined.IosShare, "Chia sẻ PDF ${kind.raw}") }
                    IconButton({ importKind = kind; picker.pickImages() }) { Icon(Icons.Outlined.PhotoLibrary, "Nhập ảnh ${kind.raw}") }
                    FilledTonalButton({ nav.push(Screen.Camera(CaptureTarget(batchId, caseId, kind))) }) {
                        Icon(Icons.Filled.CameraAlt, null); Spacer(Modifier.width(6.dp)); Text("Chụp ${kind.raw}")
                    }
                }
                Row(Modifier.horizontalScroll(rememberScrollState()).padding(top = 8.dp), horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                    if (case.pages(kind).isEmpty()) Text(if (kind == DocumentKind.GCN) "Chưa có trang GCN" else "Chưa có trang GT",
                        color = MaterialTheme.colorScheme.onSurfaceVariant)
                    case.pages(kind).forEachIndexed { i, p ->
                        Column(horizontalAlignment = Alignment.CenterHorizontally) {
                            PageImage(model.pageFile(batchId, p.file), p.rotation, 400,
                                Modifier.size(if (kind == DocumentKind.GT) 150.dp else 120.dp, if (kind == DocumentKind.GT) 96.dp else 160.dp)
                                    .clip(RoundedCornerShape(8.dp)).clickable { nav.push(Screen.Page(batchId, caseId, kind, p.id)) },
                                ContentScale.Fit)
                            Text("Trang ${i + 1}", style = MaterialTheme.typography.bodySmall)
                        }
                    }
                }
            }
        }
    }
    if (confirmDelete) AlertDialog(onDismissRequest = { confirmDelete = false },
        title = { Text("Xóa hồ sơ ${case.displayName}?") },
        text = { Text("Xóa mọi trang GCN và GT của hồ sơ này trên máy. Không lấy lại được.") },
        confirmButton = { TextButton({ confirmDelete = false; model.deleteCase(batchId, caseId); nav.pop() }) { Text("Xóa hồ sơ") } },
        dismissButton = { TextButton({ confirmDelete = false }) { Text("Thôi") } })
}

@Composable
private fun SerialCard(model: AppModel, batchId: UUID, case: CaseRecord, snack: SnackbarHostState) {
    val scope = rememberCoroutineScope()
    var editing by remember(case.id, case.serialStatus) { mutableStateOf(!case.serialStatus.isNamed && case.serialStatus != SerialStatus.PENDING) }
    var text by remember(case.id, case.serial, case.suggestion) { mutableStateOf((case.serial ?: case.suggestion)?.toString() ?: "") }
    var error by remember { mutableStateOf<String?>(null) }
    LaunchedEffect(case.serialStatus) { error = null }
    Card(Modifier.fillMaxWidth()) {
        Column(Modifier.padding(16.dp)) {
            Text("Số seri", style = MaterialTheme.typography.labelLarge, color = MaterialTheme.colorScheme.onSurfaceVariant)
            when {
                case.gcnPages.isEmpty() -> Text("Chờ GCN — chụp bìa GCN để đọc số seri", color = Amber)
                case.serialStatus == SerialStatus.PENDING -> Text("Đang đọc số seri trên bìa…", color = Accent)
                case.serialStatus == SerialStatus.SUGGESTED -> Text("Gợi ý ${case.suggestion} — đối chiếu với bìa rồi bấm Xác nhận", color = Orange)
                case.serialStatus == SerialStatus.MISSING -> Text("Không đọc được — gõ số seri trên bìa", color = Orange)
                case.serialStatus == SerialStatus.AUTO -> Text("App tự đặt ${case.serial} (đủ chắc)", color = Green)
                else -> Text("Đã xác nhận ${case.serial}", color = Green)
            }
            if (editing || case.serialStatus == SerialStatus.SUGGESTED) {
                Gap(8)
                fun save() {
                    val msg = model.confirmSerial(batchId, case.id, text)
                    if (msg == null || msg.startsWith("Đã lưu")) { editing = false; error = null; msg?.let { scope.launch { snack.showSnackbar(it) } } } else error = msg
                }
                OutlinedTextField(text, { text = it; error = null }, Modifier.fillMaxWidth(), singleLine = true,
                    label = { Text("Ví dụ AB 12345678") }, isError = error != null,
                    supportingText = error?.let { { Text(it) } },
                    keyboardOptions = KeyboardOptions(capitalization = KeyboardCapitalization.Characters, imeAction = ImeAction.Done),
                    keyboardActions = KeyboardActions(onDone = { save() }))
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    Button({ save() }) { Text("Xác nhận") }
                    if (case.gcnPages.isNotEmpty()) TextButton({ model.rereadSerial(batchId, case.id) }) { Text("Đọc lại") }
                }
            } else if (case.serialStatus.isNamed) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Text(case.serial.toString(), style = MaterialTheme.typography.headlineSmall, fontWeight = FontWeight.SemiBold, modifier = Modifier.weight(1f))
                    TextButton({ editing = true }) { Text("Sửa") }
                }
            }
        }
    }
}
