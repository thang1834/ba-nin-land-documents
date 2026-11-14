package com.stephhoang.smartdoc.ui

import androidx.compose.material3.CenterAlignedTopAppBar
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.height
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.filled.Refresh
import androidx.compose.material.icons.outlined.CameraAlt
import androidx.compose.material.icons.outlined.HourglassEmpty
import androidx.compose.material.icons.outlined.MoreHoriz
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.TextField
import androidx.compose.material3.TextFieldDefaults
import androidx.compose.material3.TopAppBarDefaults
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.PathEffect
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.foundation.clickable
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
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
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

@OptIn(ExperimentalMaterial3Api::class, ExperimentalLayoutApi::class)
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

    var menu by remember { mutableStateOf(false) }
    // Như `CaseView.swift` của iPhone: ô số seri, rồi mục GCN và GT là lưới trang (số trang ở góc), ô "+" cuối mục chụp thêm.
    Column(Modifier.fillMaxSize()) {
        CenterAlignedTopAppBar(title = { Text(case.displayName, style = MaterialTheme.typography.titleMedium, maxLines = 1) },
            windowInsets = androidx.compose.foundation.layout.WindowInsets(0),
            colors = TopAppBarDefaults.centerAlignedTopAppBarColors(containerColor = MaterialTheme.colorScheme.background),
            navigationIcon = { IconButton({ nav.pop() }) { Icon(Icons.AutoMirrored.Filled.ArrowBack, "Quay lại", tint = Accent) } },
            actions = {
                Box {
                    IconButton({ menu = true }) { Icon(Icons.Outlined.MoreHoriz, "Tùy chọn hồ sơ", tint = Accent) }
                    DropdownMenu(menu, { menu = false }) {
                        DropdownMenuItem({ Text("Xóa hồ sơ", color = IosRed) }, { menu = false; confirmDelete = true },
                            trailingIcon = { Icon(Icons.Outlined.Delete, null, tint = IosRed) })
                    }
                }
            })
        Column(Modifier.weight(1f).verticalScroll(rememberScrollState())) {
            SerialSection(model, batchId, case, snack)
            BaNinCaseCard(model, batchId, case)
            for (kind in DocumentKind.entries) {
                val pages = case.pages(kind)
                IosSection("${kind.raw} · ${pages.size} trang", headerTrailing = {
                    if (pages.isNotEmpty()) IconButton({
                        scope.launch { model.casePdf(batchId, caseId, kind)?.let { shareFile(context, it, "application/pdf") } }
                    }) { Icon(Icons.Outlined.IosShare, "Chia sẻ PDF ${kind.raw}", tint = Accent, modifier = Modifier.size(20.dp)) }
                    IconButton({ importKind = kind; picker.pickImages() }) {
                        Icon(Icons.Outlined.PhotoLibrary, "Nhập ảnh ${kind.raw}", tint = Accent, modifier = Modifier.size(20.dp))
                    }
                }) {
                    BoxWithConstraints(Modifier.fillMaxWidth().padding(12.dp)) {
                        val tile = (maxWidth - 24.dp) / 3
                        // mọi ô cùng hình theo trang cao nhất của mục, như iPhone (GCN mở đôi nằm ngang, thẻ GT nằm ngang)
                        val aspect = (pages.minOfOrNull { pg -> if (pg.rotation % 180 == 0) pg.width.toFloat() / pg.height else pg.height.toFloat() / pg.width }
                            ?: if (kind == DocumentKind.GCN) 1.414f else 1.586f).coerceIn(0.6f, 1.7f)
                        FlowRow(horizontalArrangement = Arrangement.spacedBy(12.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
                            pages.forEachIndexed { i, pg ->
                                Box(Modifier.size(tile, tile / aspect).clip(RoundedCornerShape(4.dp))
                                    .clickable { nav.push(Screen.Page(batchId, caseId, kind, pg.id)) }) {
                                    PageImage(model.pageFile(batchId, pg.file), pg.rotation, 400, Modifier.fillMaxSize(), ContentScale.Fit)
                                    Text("${i + 1}", style = MaterialTheme.typography.labelSmall, fontWeight = FontWeight.SemiBold,
                                        modifier = Modifier.align(Alignment.BottomEnd).padding(4.dp).clip(RoundedCornerShape(50))
                                            .background(ios.cell.copy(alpha = 0.85f)).padding(horizontal = 6.dp, vertical = 1.dp))
                                }
                            }
                            val dash = ios.secondary.copy(alpha = 0.5f)
                            Box(Modifier.size(tile, tile / aspect).clip(RoundedCornerShape(8.dp))
                                .drawBehind {
                                    drawRoundRect(dash, cornerRadius = CornerRadius(8.dp.toPx()),
                                        style = Stroke(1.5.dp.toPx(), pathEffect = PathEffect.dashPathEffect(floatArrayOf(5.dp.toPx(), 4.dp.toPx()))))
                                }
                                .clickable { nav.push(Screen.Camera(CaptureTarget(batchId, caseId, kind))) }, contentAlignment = Alignment.Center) {
                                Icon(if (pages.isEmpty()) Icons.Outlined.CameraAlt else Icons.Filled.Add,
                                    if (pages.isEmpty()) "Chụp ${kind.raw}" else "Chụp thêm ${kind.raw}", tint = Accent, modifier = Modifier.size(28.dp))
                            }
                        }
                    }
                }
            }
            Spacer(Modifier.height(32.dp))
        }
    }
    if (confirmDelete) AlertDialog(onDismissRequest = { confirmDelete = false },
        title = { Text("Xóa hồ sơ ${case.displayName}?") },
        text = { Text("Xóa mọi trang GCN và GT của hồ sơ này trên máy. Không lấy lại được.") },
        confirmButton = { TextButton({ confirmDelete = false; model.deleteCase(batchId, caseId); nav.pop() }) { Text("Xóa hồ sơ", color = IosRed) } },
        dismissButton = { TextButton({ confirmDelete = false }) { Text("Thôi") } })
}

/**
 * Tên hồ sơ như `CaseNameSection` của iPhone: ô số seri điền sẵn số đã đọc (hay số gợi ý), nút Đọc lại khi bìa chưa cho tên chắc,
 * nút Xác nhận / Lưu tên chỉ hiện khi có gì để lưu; dưới nhóm là trạng thái đọc seri. Chưa có GCN thì chỉ "Chờ GCN".
 */
@Composable
private fun SerialSection(model: AppModel, batchId: UUID, case: CaseRecord, snack: SnackbarHostState) {
    val scope = rememberCoroutineScope()
    val prefill = (case.serial ?: case.suggestion.takeIf { case.serialStatus == SerialStatus.SUGGESTED })?.toString() ?: ""
    var text by remember(case.id, prefill) { mutableStateOf(prefill) }
    var error by remember { mutableStateOf<String?>(null) }
    LaunchedEffect(case.serialStatus) { error = null }
    val suggested = case.serialStatus == SerialStatus.SUGGESTED
    val clean = text.trim()
    val canSave = clean.isNotEmpty() && (suggested || !(case.serialStatus.isNamed && clean.equals(case.serial?.toString(), ignoreCase = true)))
    val canReread = case.serialStatus == SerialStatus.MISSING || suggested || case.serialStatus == SerialStatus.PENDING
    val status = when {
        error != null -> error
        case.gcnPages.isEmpty() -> null
        case.serialStatus == SerialStatus.PENDING -> "Đang đọc số seri trên bìa…"
        suggested -> "Gợi ý ${case.suggestion} — đối chiếu với bìa rồi bấm Xác nhận"
        case.serialStatus == SerialStatus.MISSING -> "Không đọc được — gõ số seri trên bìa"
        case.serialStatus == SerialStatus.AUTO -> "App tự đặt ${case.serial} (đủ chắc)"
        else -> "Đã xác nhận ${case.serial}"
    }
    fun save() {
        if (!canSave) return
        val msg = model.confirmSerial(batchId, case.id, clean)
        if (msg == null || msg.startsWith("Đã lưu")) { error = null; msg?.let { scope.launch { snack.showSnackbar(it) } } } else error = msg
    }
    IosSection("Số seri", status, footerColor = if (error != null) IosRed else if (suggested || case.serialStatus == SerialStatus.MISSING) Orange else null) {
        if (case.gcnPages.isEmpty()) {
            IosRow("Chờ GCN", icon = Icons.Outlined.HourglassEmpty, iconTint = ios.secondary, chevron = false, titleColor = ios.secondary)
        } else Row(Modifier.fillMaxWidth().padding(end = 10.dp, top = 4.dp, bottom = 4.dp), verticalAlignment = Alignment.CenterVertically) {
            TextField(text, { text = it.uppercase(); error = null }, Modifier.weight(1f), singleLine = true,
                textStyle = MaterialTheme.typography.titleLarge.copy(fontWeight = FontWeight.Normal),
                placeholder = { Text("Số seri, ví dụ AB 123456", style = MaterialTheme.typography.bodyLarge) },
                colors = TextFieldDefaults.colors(focusedContainerColor = Color.Transparent, unfocusedContainerColor = Color.Transparent,
                    focusedIndicatorColor = Color.Transparent, unfocusedIndicatorColor = Color.Transparent, errorContainerColor = Color.Transparent),
                keyboardOptions = KeyboardOptions(capitalization = KeyboardCapitalization.Characters, imeAction = ImeAction.Done),
                keyboardActions = KeyboardActions(onDone = { save() }))
            if (case.serialStatus == SerialStatus.PENDING) CircularProgressIndicator(Modifier.size(20.dp), strokeWidth = 2.dp)
            else if (canReread) IconButton({ model.rereadSerial(batchId, case.id) }) { Icon(Icons.Filled.Refresh, "Đọc lại", tint = Accent) }
            if (canSave) Button({ save() }, shape = RoundedCornerShape(50)) { Text(if (suggested) "Xác nhận" else "Lưu tên") }
        }
    }
}
