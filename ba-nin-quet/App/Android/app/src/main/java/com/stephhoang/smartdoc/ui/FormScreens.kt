package com.stephhoang.smartdoc.ui

import androidx.compose.material3.CenterAlignedTopAppBar
import android.graphics.Bitmap
import android.graphics.pdf.PdfRenderer
import android.os.ParcelFileDescriptor
import android.print.PageRange
import android.print.PrintAttributes
import android.print.PrintDocumentAdapter
import android.print.PrintDocumentInfo
import android.print.PrintManager
import androidx.compose.foundation.ExperimentalFoundationApi
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.combinedClickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.automirrored.filled.KeyboardArrowRight
import androidx.compose.material.icons.filled.Check
import androidx.compose.material.icons.outlined.CloudDone
import androidx.compose.material.icons.outlined.CloudUpload
import androidx.compose.material.icons.filled.Computer
import androidx.compose.material.icons.filled.Error
import androidx.compose.material.icons.filled.Place
import androidx.compose.material.icons.filled.Warning
import androidx.compose.material.icons.outlined.ArrowDropDownCircle
import androidx.compose.material.icons.outlined.Badge
import androidx.compose.material.icons.outlined.CreditCard
import androidx.compose.material.icons.outlined.Delete
import androidx.compose.material.icons.outlined.Description
import androidx.compose.material.icons.outlined.Draw
import androidx.compose.material.icons.outlined.IosShare
import androidx.compose.material.icons.outlined.Keyboard
import androidx.compose.material.icons.outlined.MoreHoriz
import androidx.compose.material.icons.outlined.Print
import androidx.compose.material.icons.outlined.Search
import androidx.compose.material.icons.outlined.UnfoldMore
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBarDefaults
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.PathEffect
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.withStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardCapitalization
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.stephhoang.smartdoc.AppModel
import com.stephhoang.smartdoc.CaptureTarget
import com.stephhoang.smartdoc.banin.FormOutbox
import com.stephhoang.smartdoc.banin.TrungTamForms
import com.stephhoang.smartdoc.core.Batch
import com.stephhoang.smartdoc.core.CaseRecord
import com.stephhoang.smartdoc.core.DocumentKind
import com.stephhoang.smartdoc.core.Naming
import com.stephhoang.smartdoc.core.form.LandForm
import com.stephhoang.smartdoc.core.form.LandFormExportCheck
import com.stephhoang.smartdoc.core.form.LandFormRecord
import com.stephhoang.smartdoc.core.form.LandFormTemplate
import com.stephhoang.smartdoc.core.form.LandLocality
import com.stephhoang.smartdoc.core.form.LandParcel
import com.stephhoang.smartdoc.core.form.LandUseCatalog
import com.stephhoang.smartdoc.core.form.ParcelQuickEntry
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.io.File
import java.io.FileOutputStream
import java.text.Normalizer
import java.time.LocalDate
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import java.util.UUID

// ---- Khu Đơn: danh sách lô đơn (`FormListView`), một lô (`FormLotView`), một đơn (`FormEditorView`) của app iPhone

/** Thứ tự đơn trong lô (`FormOrder` của iPhone), nhớ trong SharedPreferences "land_forms". */
private enum class FormOrder(val raw: String, val title: String) {
    NEWEST("newest", "Mới nhất trước"), OLDEST("oldest", "Cũ nhất trước"), NAME("name", "Theo họ tên");

    fun sorted(cases: List<CaseRecord>): List<CaseRecord> = when (this) {
        NEWEST -> cases.sortedByDescending { it.createdAt }
        OLDEST -> cases.sortedBy { it.createdAt }
        NAME -> {
            val collator = java.text.Collator.getInstance(java.util.Locale.forLanguageTag("vi"))
            fun name(c: CaseRecord) = LandForm.tidy(c.form?.form?.fullName ?: "")
            cases.sortedWith { a, b ->
                val l = name(a); val r = name(b)
                if (l.isEmpty() != r.isEmpty()) (if (l.isEmpty()) 1 else -1) else collator.compare(l, r)
            }
        }
    }

    companion object { fun of(raw: String?) = entries.firstOrNull { it.raw == raw } ?: NEWEST }
}

/** Bỏ dấu, chữ thường: so chữ tìm như `SearchText.fold` của iPhone. */
private fun fold(s: String) = Normalizer.normalize(s.lowercase(), Normalizer.Form.NFD).replace(Regex("\\p{M}+"), "").replace('đ', 'd')

/** Họ tên, mã hồ sơ, số căn cước, thôn, điện thoại của đơn, đã bỏ dấu. */
private fun searchKey(c: CaseRecord): String {
    val r = c.form ?: return ""
    return fold(listOf(r.form.fullName, r.code ?: "", r.form.idNumber, r.tidyHamlet, r.form.phone).joinToString(" "))
}

/** Lý do đơn chưa xuất được (`ReviewReason.form` của iPhone); null khi xuất được. */
private fun reviewReason(c: CaseRecord): String? {
    val r = c.form ?: return "Cần sửa"
    if (r.code == null) return if (r.locality == null) "Chưa chọn địa bàn" else "Thiếu tờ, thửa"
    if (r.tidyHamlet.isEmpty()) return "Chưa chọn thôn"
    return null
}

/** "Tờ 5 · Thửa 317" (+ " (2)" đơn sau cùng thửa, "+2" các thửa sau) như `FormRow.parcelText` của iPhone. */
private fun parcelText(r: LandFormRecord): String {
    val f = r.form
    val parcels = if (f.template.hasParcelTable) f.filledParcels else listOf(f.parcel)
    val first = parcels.firstOrNull() ?: return ""
    val parts = listOfNotNull(LandForm.tidy(first.sheet).takeIf { it.isNotEmpty() }?.let { "Tờ $it" },
        LandForm.tidy(first.number).takeIf { it.isNotEmpty() }?.let { "Thửa $it" })
    if (parts.isEmpty()) return ""
    var text = parts.joinToString(" · ")
    r.sameParcelNumber?.takeIf { it >= 2 }?.let { text += " ($it)" }
    if (parcels.size > 1) text += " +${parcels.size - 1}"
    return text
}

private val dayTime = DateTimeFormatter.ofPattern("dd/MM/yy HH:mm")

/** Trạng thái gửi máy chủ của một đơn để hiện; `error`: máy chủ từ chối bản này (dòng cam thay ngày giờ). */
private data class SendLine(val text: String, val color: Color, val error: Boolean = false, val sent: Boolean = false)

/**
 * Đơn tự gửi lên máy chủ trung tâm khi lưu: Đã gửi / Đang gửi / Chờ gửi (kèm lý do: chưa đăng nhập, mất mạng) / Chưa ký / Lỗi gửi;
 * đơn có từ trước khi có tự gửi (chưa sửa từ đó): Chưa gửi.
 * Null khi đơn chưa đủ mã, thôn (dòng cam "cần sửa" đã nói) hay đơn trống.
 */
@Composable
private fun sendLine(q: TrungTamForms.Queue, paired: Boolean, batch: Batch, c: CaseRecord): SendLine? {
    val s = q.status(batch, c)
    return when (s.state) {
        FormOutbox.State.NOT_READY -> null
        FormOutbox.State.SENT -> SendLine("Đã gửi máy chủ", Green, sent = true)
        FormOutbox.State.ERROR -> SendLine("Lỗi gửi: ${s.text}", Orange, error = true)
        FormOutbox.State.OLD -> SendLine("Chưa gửi", ios.secondary)
        FormOutbox.State.UNSIGNED -> SendLine("Chưa ký · chưa gửi", ios.secondary)
        FormOutbox.State.PENDING -> when {
            q.sending == c.id -> SendLine("Đang gửi…", Accent)
            !paired -> SendLine("Chờ gửi · chưa đăng nhập máy chủ", Orange)
            q.offline -> SendLine("Chờ gửi · mất mạng, tự thử lại", Orange)
            else -> SendLine("Chờ gửi", ios.secondary)
        }
    }
}

/**
 * Một dòng đơn như `FormRow` của iPhone: ảnh mặt trước căn cước (chưa có thì hình tờ đơn), họ tên đậm, "Tờ · Thửa · thôn", rồi
 * ngày giờ tạo và số trang — đơn chưa xuất được thì dòng cam nói thiếu gì thay cho ngày giờ.
 */
@OptIn(ExperimentalFoundationApi::class)
@Composable
private fun FormRow(model: AppModel, batchId: UUID, c: CaseRecord, review: String?, send: SendLine?, onClick: () -> Unit, onLongClick: (() -> Unit)? = null) {
    val r = c.form ?: LandFormRecord()
    val name = LandForm.tidy(r.form.fullName)
    Row(Modifier.fillMaxWidth().combinedClickable(onClick = onClick, onLongClick = onLongClick).padding(horizontal = 16.dp, vertical = 8.dp),
        verticalAlignment = Alignment.CenterVertically) {
        Box(Modifier.size(44.dp, 60.dp).clip(RoundedCornerShape(4.dp)).border(0.5.dp, ios.separator, RoundedCornerShape(4.dp))) {
            val front = c.gtPages.firstOrNull()
            if (front != null) PageImage(model.pageFile(batchId, front.file), front.rotation, 240, Modifier.matchParentSize(), ContentScale.Crop)
            else Icon(Icons.Outlined.Description, null, tint = ios.secondary, modifier = Modifier.align(Alignment.Center))
        }
        Spacer(Modifier.width(12.dp))
        Column(Modifier.weight(1f)) {
            Text(name.ifEmpty { "Đơn chưa có tên" }, style = MaterialTheme.typography.bodyLarge, fontWeight = FontWeight.SemiBold,
                color = if (name.isEmpty()) ios.secondary else MaterialTheme.colorScheme.onSurface, maxLines = 1)
            val detail = listOf(parcelText(r), r.tidyHamlet).filter { it.isNotEmpty() }.joinToString(" · ")
            if (detail.isNotEmpty()) Text(detail, style = MaterialTheme.typography.bodyMedium, color = ios.secondary, maxLines = 1)
            if (review != null) Row(verticalAlignment = Alignment.CenterVertically) {
                Icon(Icons.Filled.Error, null, tint = Orange, modifier = Modifier.size(13.dp))
                Spacer(Modifier.width(4.dp))
                Text(review, style = MaterialTheme.typography.bodySmall, color = Orange, maxLines = 1)
            } else if (send?.error == true) Row(verticalAlignment = Alignment.CenterVertically) {
                Icon(Icons.Filled.Error, null, tint = Orange, modifier = Modifier.size(13.dp))
                Spacer(Modifier.width(4.dp))
                Text(send.text, style = MaterialTheme.typography.bodySmall, color = Orange, maxLines = 1)
            } else {
                val pages = maxOf(c.gcnPages.size, 1) + c.gtPages.size
                Text(buildAnnotatedString {
                    append("${c.createdAt.atZone(ZoneId.systemDefault()).format(dayTime)} · $pages trang")
                    if (send != null) { append(" · "); withStyle(SpanStyle(color = send.color)) { append(send.text) } }
                }, style = MaterialTheme.typography.bodySmall, color = ios.secondary, maxLines = 1)
            }
        }
        Icon(Icons.AutoMirrored.Filled.KeyboardArrowRight, null, tint = ios.tertiary)
    }
}

/** Đơn có nội dung (đơn trống mới mở chưa gõ gì không tính) như `LandFormExportCheck.filled`. */
private fun forms(b: Batch) = b.cases.filter { !it.isBlankForm }

/**
 * Khu Đơn như `FormListView` của iPhone: ô tìm trên cùng (họ tên, mã hồ sơ, số căn cước, thôn, điện thoại; kết quả theo lô),
 * dưới là các lô đơn (mới nhất trước, lô hôm nay có nhãn). Đơn mới bằng nút chụp giữa thanh dưới. Riêng Android: lối sang
 * "Đơn trên máy tính" (Bá Nin). Địa bàn làm đơn ở Cài đặt › Đơn và trong màn đơn.
 */
@Composable
fun FormsHome(model: AppModel, nav: Nav) {
    val batches by model.batches.collectAsState()
    val banin by model.banin.ui.collectAsState()
    val queue by model.centralForms.queue.collectAsState()
    var query by rememberSaveable { mutableStateOf("") }
    val lots = batches.filter { it.isLandForm }.sortedWith(compareByDescending<Batch> { Naming.batchDate(it.name) ?: LocalDate.MIN }.thenByDescending { it.createdAt })
    val today = Naming.batchName(LocalDate.now())
    LazyColumn(Modifier.fillMaxSize()) {
        item { IosSearchField(query, { query = it }, "Họ tên, mã hồ sơ, số căn cước", Modifier.padding(horizontal = 16.dp).padding(top = 8.dp)) }
        val words = query.split(Regex("\\s+")).map(::fold).filter { it.isNotEmpty() }
        if (words.isNotEmpty()) {
            val hits = lots.mapNotNull { lot -> forms(lot).filter { c -> searchKey(c).let { k -> words.all { k.contains(it) } } }.takeIf { it.isNotEmpty() }?.let { lot to it } }
            if (hits.isEmpty()) item { IosEmpty(Icons.Outlined.Search, "Không có kết quả", "Không thấy đơn nào khớp “${query.trim()}”.") }
            else hits.forEach { (lot, found) ->
                item(key = "tim-${lot.id}") {
                    IosSection(lot.name) {
                        FormOrder.NEWEST.sorted(found).forEachIndexed { i, c ->
                            if (i > 0) IosDivider(72.dp)
                            FormRow(model, lot.id, c, null, sendLine(queue, banin.settings.paired, lot, c), { nav.push(Screen.FormEdit(lot.id, c.id)) })
                        }
                    }
                }
            }
        } else if (lots.isEmpty()) {
            item { IosEmpty(Icons.Outlined.Description, "Chưa có đơn", "Chạm nút chụp ở giữa thanh dưới để chụp căn cước và làm đơn đầu tiên.") }
        } else item {
            IosSection {
                lots.forEachIndexed { i, b ->
                    if (i > 0) IosDivider()
                    val list = forms(b)
                    LotRow(b, b.name == today, list.count { reviewReason(it) != null }, "${list.size} đơn") { nav.push(Screen.FormLot(b.id)) }
                }
            }
        }
        if (words.isEmpty()) item {
            IosSection(footer = if (banin.settings.paired) "Chụp căn cước, ký cho đơn đang mở ở trang Nhập đơn trên máy tính; ký bù đơn đã lưu."
                else "Cần đăng nhập máy chủ Bá Nin (Cài đặt).") {
                IosRow("Đơn trên máy tính (Bá Nin)", icon = Icons.Filled.Computer, iconTint = Color(0xFF007AFF), onClick = { nav.push(Screen.RemoteForm) })
            }
        }
        item { TabBarSpacer() }
    }
}

/**
 * Một lô đơn như `FormLotView` của iPhone: "N đơn · K cần sửa" ở đầu, các đơn (giữ lâu để xóa), nút xuất / Drive / "…" (Đơn mới
 * vào lô này, Sắp xếp, Xóa lô). Đơn mới vào đúng lô này bằng nút chụp giữa thanh dưới hay menu "…".
 */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun FormLotScreen(model: AppModel, batchId: UUID, nav: Nav) {
    val batches by model.batches.collectAsState()
    val batch = batches.firstOrNull { it.id == batchId } ?: run { Gone(nav); return }
    val queue by model.centralForms.queue.collectAsState()
    val paired = model.banin.ui.collectAsState().value.settings.paired
    val context = rememberContext()
    val scope = rememberCoroutineScope()
    val prefs = remember { context.getSharedPreferences("land_forms", android.content.Context.MODE_PRIVATE) }
    var order by remember { mutableStateOf(FormOrder.of(prefs.getString("formListOrder", null))) }
    var menu by remember { mutableStateOf(false) }
    var confirmDelete by remember { mutableStateOf(false) }
    var deleting by remember { mutableStateOf<CaseRecord?>(null) }
    var rowMenu by remember { mutableStateOf<UUID?>(null) }
    val check = LandFormExportCheck.check(batch)
    val list = order.sorted(forms(batch))
    val review = list.count { reviewReason(it) != null }
    val waiting = list.count { queue.status(batch, it).state == FormOutbox.State.PENDING }
    // thiếu mã / chưa chọn thôn đã có dòng cam ở từng đơn; còn lại (mã trùng, dấu {{ }}, tên thôn hỏng) là của cả lô
    val lotBlockers = check.blockers.filter { !it.contains("chưa đủ mã") && !it.contains("chưa chọn thôn") }
    Column(Modifier.fillMaxSize()) {
        CenterAlignedTopAppBar(title = { Text(batch.name, style = MaterialTheme.typography.titleMedium) }, windowInsets = WindowInsets(0),
            colors = TopAppBarDefaults.centerAlignedTopAppBarColors(containerColor = MaterialTheme.colorScheme.background),
            navigationIcon = { IconButton({ nav.pop() }) { Icon(Icons.AutoMirrored.Filled.ArrowBack, "Quay lại", tint = Accent) } },
            actions = {
                IconButton({
                    scope.launch { model.exportFormLot(batchId).onSuccess { shareFile(context, it, "application/zip") }.onFailure { model.say(it.message) } }
                }, enabled = list.isNotEmpty()) { Icon(Icons.Outlined.IosShare, "Xuất và chia sẻ", tint = if (list.isNotEmpty()) Accent else ios.tertiary) }
                DriveUploadAction(model, batch, nav)
                BaNinSendAction(model, batch)
                Box {
                    IconButton({ menu = true }) { Icon(Icons.Outlined.MoreHoriz, "Tùy chọn lô", tint = Accent) }
                    DropdownMenu(menu, { menu = false }) {
                        DropdownMenuItem({ Text("Đơn mới vào lô này") }, {
                            menu = false
                            scope.launch { val (b, c) = model.newForm(batchId); nav.push(Screen.FormEdit(b, c)) }
                        })
                        HorizontalDivider()
                        for (o in FormOrder.entries) DropdownMenuItem({ Text(o.title) }, {
                            menu = false; order = o; prefs.edit().putString("formListOrder", o.raw).apply()
                        }, trailingIcon = { if (o == order) Icon(Icons.Filled.Check, null, tint = Accent) })
                        HorizontalDivider()
                        DropdownMenuItem({ Text("Xóa lô", color = IosRed) }, { menu = false; confirmDelete = true },
                            trailingIcon = { Icon(Icons.Outlined.Delete, null, tint = IosRed) })
                    }
                }
            })
        DriveUploadBar(model, batchId)
        BaNinSendBar(model, batchId)
        LazyColumn(Modifier.weight(1f)) {
            if (list.isEmpty()) item { IosEmpty(Icons.Outlined.Description, "Lô chưa có đơn", "Chạm nút chụp ở giữa thanh dưới để chụp căn cước và làm đơn đầu tiên.") }
            else item {
                // lỗi chặn xuất của cả lô (mã trùng, dấu {{ }}…) dưới nhóm; từng đơn thiếu gì thì dòng cam của đơn đó nói
                IosSection(listOfNotNull("${list.size} đơn", if (review > 0) "$review cần sửa" else null,
                        if (waiting > 0) "$waiting chờ gửi" else null).joinToString(" · "),
                    footer = (lotBlockers + check.warnings).joinToString("\n").ifEmpty { null },
                    footerColor = if (lotBlockers.isNotEmpty()) Orange else null) {
                    list.forEachIndexed { i, c ->
                        if (i > 0) IosDivider(72.dp)
                        Box {
                            FormRow(model, batchId, c, reviewReason(c), sendLine(queue, paired, batch, c), { nav.push(Screen.FormEdit(batchId, c.id)) }, { rowMenu = c.id })
                            DropdownMenu(rowMenu == c.id, { rowMenu = null }) {
                                DropdownMenuItem({ Text("Xóa đơn", color = IosRed) }, { rowMenu = null; deleting = c },
                                    trailingIcon = { Icon(Icons.Outlined.Delete, null, tint = IosRed) })
                            }
                        }
                    }
                }
            }
            item { TabBarSpacer() }
        }
    }
    deleting?.let { c ->
        val name = LandForm.tidy(c.form?.form?.fullName ?: "")
        AlertDialog(onDismissRequest = { deleting = null }, title = { Text(if (name.isEmpty()) "Xóa đơn này?" else "Xóa đơn của $name?") },
            text = { Text("Đơn, ảnh căn cước và chữ ký của đơn sẽ mất hẳn.") },
            confirmButton = { TextButton({ deleting = null; model.deleteCase(batchId, c.id) }) { Text("Xóa đơn", color = IosRed) } },
            dismissButton = { TextButton({ deleting = null }) { Text("Hủy") } })
    }
    if (confirmDelete) AlertDialog(onDismissRequest = { confirmDelete = false }, title = { Text("Xóa lô ${batch.name}?") },
        text = { Text(if (batch.cases.isEmpty()) "Lô trống." else "${batch.cases.size} đơn cùng ảnh căn cước và chữ ký sẽ mất hẳn.") },
        confirmButton = { TextButton({ confirmDelete = false; model.deleteBatch(batchId); nav.pop() }) { Text("Xóa lô", color = IosRed) } },
        dismissButton = { TextButton({ confirmDelete = false }) { Text("Hủy") } })
}

// ---- Màn một đơn

/**
 * Một đơn như `FormEditorView` của iPhone: nhóm đầu (thôn, mã hồ sơ, mẫu đơn), dải ba ô căn cước / chữ ký, rồi
 * "1. Người sử dụng đất", "2. Thửa đất" (hay bảng thửa của mẫu nhiều thửa), "3. Giấy tờ nộp kèm"; ô có nhãn nhỏ phía trên.
 * Tự lưu sau khi ngừng gõ (Android không có Sửa / Lưu như iPhone).
 */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun FormEditScreen(model: AppModel, batchId: UUID, caseId: UUID, nav: Nav) {
    val batches by model.batches.collectAsState()
    val lot = batches.firstOrNull { it.id == batchId }
    val case = lot?.cases?.firstOrNull { it.id == caseId }
    val stored = case?.form ?: run { Gone(nav); return }
    val queue by model.centralForms.queue.collectAsState()
    val paired = model.banin.ui.collectAsState().value.settings.paired
    var record by remember(caseId) { mutableStateOf(stored) }
    // Phần máy tự đổi (đọc QR thẻ, chữ ký, số đơn cùng thửa) trong lúc đang mở: lấy vào nếu người dùng chưa gõ khác.
    LaunchedEffect(stored.signature, stored.sameParcelNumber, stored.form.fullName, stored.form.idNumber) {
        record = record.copy(signature = stored.signature, sameParcelNumber = stored.sameParcelNumber,
            form = record.form.copy(fullName = record.form.fullName.ifBlank { stored.form.fullName }, idNumber = record.form.idNumber.ifBlank { stored.form.idNumber }))
    }
    LaunchedEffect(record) { delay(700); if (record != stored) model.saveForm(batchId, caseId, record) }
    // Rời màn hình trước khi hết 700 ms (nút Back của máy) vẫn lưu phần vừa gõ.
    val latest by rememberUpdatedState(record)
    val saved by rememberUpdatedState(stored)
    DisposableEffect(caseId) { onDispose { if (latest != saved) model.saveForm(batchId, caseId, latest) } }
    var confirmDelete by remember { mutableStateOf(false) }
    var paste by remember { mutableStateOf(false) }
    var menu by remember { mutableStateOf(false) }
    var tableDefaults by remember(caseId) { mutableStateOf(parcelDefaults(model, stored.form)) }
    val form = record.form
    val areas by model.forms.areas.collectAsState()
    val locality = remember(areas, record.locality) { model.forms.localityFor(record.locality) }
    // Địa chỉ thửa đổi sang địa chỉ của thôn khác thì ô Thôn (phiên của đơn trên máy chủ) đổi theo.
    fun set(f: LandForm) { record = record.edited(f, locality) }
    val addressChoices = locality?.let { l -> l.hamlets.map { l.address(it) } }.orEmpty()
    val name = LandForm.tidy(form.fullName)
    fun preview() { model.saveForm(batchId, caseId, record); nav.push(Screen.FormPreview(batchId, caseId)) }

    Column(Modifier.fillMaxSize()) {
        CenterAlignedTopAppBar(title = { Text(name.ifEmpty { "Đơn" }, style = MaterialTheme.typography.titleMedium, maxLines = 1) }, windowInsets = WindowInsets(0),
            colors = TopAppBarDefaults.centerAlignedTopAppBarColors(containerColor = MaterialTheme.colorScheme.background),
            navigationIcon = { IconButton({ model.saveForm(batchId, caseId, record); nav.pop() }) { Icon(Icons.AutoMirrored.Filled.ArrowBack, "Quay lại", tint = Accent) } },
            actions = {
                Box {
                    IconButton({ menu = true }) { Icon(Icons.Outlined.MoreHoriz, "Thêm", tint = Accent) }
                    DropdownMenu(menu, { menu = false }) {
                        DropdownMenuItem({ Text("Xem đơn") }, { menu = false; preview() }, trailingIcon = { Icon(Icons.Outlined.Description, null) })
                        DropdownMenuItem({ Text("Địa bàn làm đơn") }, { menu = false; nav.push(Screen.Locality) }, trailingIcon = { Icon(Icons.Filled.Place, null) })
                        HorizontalDivider()
                        DropdownMenuItem({ Text("Xóa đơn", color = IosRed) }, { menu = false; confirmDelete = true },
                            trailingIcon = { Icon(Icons.Outlined.Delete, null, tint = IosRed) })
                    }
                }
                IconButton({ preview() }) { Icon(Icons.Outlined.Print, "In đơn", tint = Accent) }
            })
        Column(Modifier.weight(1f).verticalScroll(rememberScrollState())) {
            // Thôn lên đầu (việc chọn hằng ngày), mã hồ sơ, mẫu đơn; dòng địa bàn khi chưa có hay thiếu mã xã
            IosSection {
                if (locality == null) IosRow("Khai địa bàn", icon = Icons.Filled.Place, iconTint = Orange, titleColor = Accent,
                    subtitle = "Đăng nhập máy chủ Bá Nin (Cài đặt) rồi cập nhật địa bàn", onClick = { nav.push(Screen.Locality) })
                else {
                    HamletRow(locality, record.tidyHamlet) { h ->
                        val oldAddress = if (record.tidyHamlet.isNotEmpty()) locality.address(record.hamlet) else ""
                        val newAddress = locality.address(h)
                        fun moved(a: String) = if (a.isBlank() || LandForm.tidy(a) == oldAddress) newAddress else a
                        record = record.copy(locality = locality, hamlet = h, form = form.copy(address = moved(form.address),
                            parcel = form.parcel.copy(address = moved(form.parcel.address)), parcels = form.parcels.map { it.copy(address = moved(it.address)) }))
                        // Địa chỉ chung cũng dời: còn địa chỉ thôn cũ thì dòng thửa gõ sau kéo thôn về.
                        tableDefaults = tableDefaults.copy(address = moved(tableDefaults.address))
                    }
                    if (locality.communeCode.isBlank()) {
                        IosDivider()
                        IosRow(locality.title, subtitle = "Bá Nin chưa khai mã xã: đơn chưa có mã hồ sơ", icon = Icons.Filled.Warning, iconTint = Orange,
                            onClick = { nav.push(Screen.Locality) })
                    }
                }
                record.code?.let { code ->
                    IosDivider()
                    Text(code, fontFamily = FontFamily.Monospace, style = MaterialTheme.typography.bodyMedium, maxLines = 1,
                        modifier = Modifier.padding(horizontal = 16.dp, vertical = 12.dp))
                }
                // tự gửi khi lưu: trạng thái của bản đã lưu (lỗi máy chủ hiện đủ câu)
                if (lot != null) sendLine(queue, paired, lot, case)?.let { l ->
                    IosDivider()
                    IosRow(l.text, icon = when { l.error -> Icons.Filled.Error; l.sent -> Icons.Outlined.CloudDone; else -> Icons.Outlined.CloudUpload },
                        iconTint = l.color, titleColor = l.color, chevron = false)
                }
                IosDivider()
                Segmented(LandFormTemplate.entries, form.template, { shortTitle(it) }, Modifier.padding(horizontal = 16.dp, vertical = 10.dp)) {
                    // Sang bảng thửa còn trống: Địa chỉ chung theo địa chỉ thửa đang có, như dòng đầu của bảng.
                    if (it.hasParcelTable && !form.template.hasParcelTable && form.filledParcels.isEmpty() && form.parcel.address.isNotBlank())
                        tableDefaults = tableDefaults.copy(address = form.parcel.address)
                    set(switchTemplate(form, it))
                }
            }
            IosSection { CardsStrip(model, batchId, caseId, case, record, nav) { record = record.copy(signature = null) } }

            IosSection("1. Người sử dụng đất", prominent = true) {
                LabeledField("Họ và tên", form.fullName, KeyboardOptions(capitalization = KeyboardCapitalization.Words)) { set(form.copy(fullName = it)) }
                IosDivider()
                LabeledField("Số CCCD", form.idNumber, KeyboardOptions(keyboardType = KeyboardType.Number)) { set(form.copy(idNumber = it)) }
                IosDivider()
                SuggestField("Địa chỉ", form.address, addressChoices) { set(form.copy(address = it)) }
                IosDivider()
                LabeledField("Điện thoại", form.phone, KeyboardOptions(keyboardType = KeyboardType.Phone)) { set(form.copy(phone = it)) }
                IosDivider()
                LabeledField("Hộp thư điện tử", form.email, KeyboardOptions(keyboardType = KeyboardType.Email)) { set(form.copy(email = it)) }
            }

            if (form.template.hasParcelTable) {
                ParcelTable(model, form, tableDefaults, addressChoices, { tableDefaults = it }, { paste = true }) { set(it) }
            } else IosSection("2. Thửa đất", prominent = true) {
                Row {
                    LabeledField("Thửa đất số", form.parcel.number, KeyboardOptions(keyboardType = KeyboardType.Number), Modifier.weight(1f)) {
                        set(form.copy(parcel = form.parcel.copy(number = it)))
                    }
                    LabeledField("Tờ bản đồ số", form.parcel.sheet, KeyboardOptions(keyboardType = KeyboardType.Number), Modifier.weight(1f)) {
                        set(form.copy(parcel = form.parcel.copy(sheet = it)))
                    }
                }
                IosDivider()
                Row {
                    LabeledField("Diện tích (m²)", form.parcel.area, KeyboardOptions(keyboardType = KeyboardType.Decimal), Modifier.weight(1f)) {
                        set(form.copy(parcel = form.parcel.copy(area = it)))
                    }
                    val fixed = form.template.fixedLandCode
                    if (fixed != null) Labeled("Loại đất", Modifier.weight(1f)) { Text(fixed, style = MaterialTheme.typography.bodyLarge) }
                    else LandUseField(model, form.parcel.landUse, Modifier.weight(1f)) { set(form.copy(parcel = form.parcel.copy(landUse = it))) }
                }
                IosDivider()
                SuggestField("Địa chỉ thửa đất", form.parcel.address, addressChoices) { set(form.copy(parcel = form.parcel.copy(address = it))) }
                IosDivider()
                LabeledField("Sử dụng từ", form.since) { set(form.copy(since = it)) }
                IosDivider()
                SuggestField("Thời hạn", form.parcel.term, LandUseCatalog.terms) { set(form.copy(parcel = form.parcel.copy(term = it))) }
                IosDivider()
                SuggestField("Nguồn gốc", form.parcel.origin, LandUseCatalog.origins) { set(form.copy(parcel = form.parcel.copy(origin = it))) }
            }

            IosSection("3. Giấy tờ nộp kèm", "Ngày làm đơn: ${form.day}/${form.month}/${form.year}", prominent = true) {
                val count = maxOf(3, form.attachments.size)
                for (i in 0 until count) {
                    if (i > 0) IosDivider(48.dp)
                    Row(Modifier.padding(horizontal = 16.dp, vertical = 12.dp), verticalAlignment = Alignment.CenterVertically) {
                        Text("(${i + 1})", color = ios.secondary, modifier = Modifier.width(32.dp))
                        PlainField(form.attachments.getOrElse(i) { "" }, { v ->
                            val papers = form.attachments.toMutableList()
                            while (papers.size <= i) papers.add("")
                            papers[i] = v
                            set(form.copy(attachments = papers))
                        }, placeholder = "Giấy tờ ${i + 1}")
                    }
                }
            }
            Spacer(Modifier.height(32.dp))
        }
    }
    if (paste) QuickEntryDialog(onDismiss = { paste = false }) { rows ->
        paste = false
        val defaults = tableDefaults
        val added = rows.map { LandParcel(number = it.number, sheet = it.sheet, area = it.area, address = defaults.address, landUse = defaults.landUse, term = defaults.term, origin = defaults.origin) }
        set(form.copy(parcels = form.parcels.filter { !it.isBlank } + added))
    }
    if (confirmDelete) AlertDialog(onDismissRequest = { confirmDelete = false }, title = { Text("Xóa đơn này?") },
        text = { Text("Đơn, ảnh căn cước và chữ ký của đơn sẽ mất hẳn.") },
        confirmButton = { TextButton({ confirmDelete = false; model.deleteCase(batchId, caseId); nav.pop() }) { Text("Xóa đơn", color = IosRed) } },
        dismissButton = { TextButton({ confirmDelete = false }) { Text("Hủy") } })
}

private fun shortTitle(t: LandFormTemplate) = when (t) {
    LandFormTemplate.RESIDENTIAL -> "Đất ở"
    LandFormTemplate.FARM_SINGLE -> "NN 1 thửa"
    LandFormTemplate.FARM_MULTI -> "NN nhiều thửa"
}

/** Dòng chọn thôn như `Picker` của iPhone: nhãn bên trái, thôn đã chọn (màu nhấn) bên phải, chạm mở danh sách; chưa chọn thì dấu cam. */
@Composable
private fun HamletRow(locality: LandLocality, hamlet: String, onPick: (String) -> Unit) {
    var open by remember { mutableStateOf(false) }
    Box {
        Row(Modifier.fillMaxWidth().clickable(enabled = locality.hamlets.isNotEmpty()) { open = true }.padding(horizontal = 16.dp, vertical = 12.dp),
            verticalAlignment = Alignment.CenterVertically) {
            Text(locality.hamletPrefix, style = MaterialTheme.typography.bodyLarge, modifier = Modifier.weight(1f))
            if (hamlet.isEmpty()) Icon(Icons.Filled.Warning, "Chưa chọn ${locality.hamletPrefix.lowercase()}", tint = Orange, modifier = Modifier.size(18.dp).padding(end = 2.dp))
            Spacer(Modifier.width(6.dp))
            Text(hamlet.ifEmpty { if (locality.hamlets.isEmpty()) "Bá Nin chưa khai thôn" else "Chọn" }, style = MaterialTheme.typography.bodyLarge,
                color = if (locality.hamlets.isEmpty()) ios.secondary else Accent)
            if (locality.hamlets.isNotEmpty()) Icon(Icons.Outlined.UnfoldMore, null, tint = Accent, modifier = Modifier.size(18.dp))
        }
        DropdownMenu(open, { open = false }) {
            for (h in locality.hamlets) DropdownMenuItem({ Text(h) }, { open = false; onPick(h) },
                trailingIcon = { if (h == hamlet) Icon(Icons.Filled.Check, null, tint = Accent) })
        }
    }
}

/** Phân đoạn như `Picker(.segmented)` của iOS: nền xám bo 9, ô đang chọn nền ô (trắng / xám tối) có bóng nhẹ. */
@Composable
private fun <T> Segmented(options: List<T>, selected: T, label: (T) -> String, modifier: Modifier = Modifier, onPick: (T) -> Unit) {
    Row(modifier.fillMaxWidth().height(32.dp).clip(RoundedCornerShape(9.dp)).background(ios.fill).padding(2.dp)) {
        for (o in options) {
            val on = o == selected
            Box(Modifier.weight(1f).fillMaxSize().clip(RoundedCornerShape(7.dp))
                .background(if (on) (if (ios.dark) Color(0xFF636366) else Color.White) else Color.Transparent)
                .clickable { onPick(o) }, contentAlignment = Alignment.Center) {
                Text(label(o), style = MaterialTheme.typography.bodyMedium, fontWeight = if (on) FontWeight.SemiBold else FontWeight.Normal, maxLines = 1)
            }
        }
    }
}

// ---- Ô nhập kiểu iPhone (`FormFields.swift`)

/** Ô có nhãn nhỏ phía trên như `FormLabeled`: nhãn vẫn thấy khi ô đã có chữ. */
@Composable
private fun Labeled(label: String, modifier: Modifier = Modifier, content: @Composable () -> Unit) {
    Column(modifier.padding(horizontal = 16.dp, vertical = 8.dp)) {
        Text(label, fontSize = 12.sp, color = ios.secondary)
        Spacer(Modifier.height(2.dp))
        content()
    }
}

/** Ô gõ không viền (như `TextField` trong `Form` của iOS); chữ mờ khi trống. */
@Composable
private fun PlainField(value: String, onChange: (String) -> Unit, modifier: Modifier = Modifier, keyboard: KeyboardOptions = KeyboardOptions.Default,
                       singleLine: Boolean = true, placeholder: String = "") {
    val style = MaterialTheme.typography.bodyLarge.copy(color = MaterialTheme.colorScheme.onSurface)
    BasicTextField(value, onChange, modifier.fillMaxWidth(), singleLine = singleLine, maxLines = if (singleLine) 1 else 3, textStyle = style,
        cursorBrush = SolidColor(Accent), keyboardOptions = keyboard,
        decorationBox = { inner ->
            Box {
                if (value.isEmpty() && placeholder.isNotEmpty()) Text(placeholder, style = style.copy(color = ios.tertiary), maxLines = 1)
                inner()
            }
        })
}

@Composable
private fun LabeledField(label: String, value: String, keyboard: KeyboardOptions = KeyboardOptions.Default, modifier: Modifier = Modifier,
                         onChange: (String) -> Unit) = Labeled(label, modifier) { PlainField(value, onChange, keyboard = keyboard) }

/** Ô gõ có danh sách gợi ý như `FormSuggestField`: gõ tự do hoặc chọn câu có sẵn ở nút mũi tên; chữ dài xuống dòng (tối đa ba dòng). */
@Composable
private fun SuggestField(label: String, value: String, choices: List<String>, modifier: Modifier = Modifier, onChange: (String) -> Unit) {
    var open by remember { mutableStateOf(false) }
    Labeled(label, modifier) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            PlainField(value, onChange, Modifier.weight(1f), singleLine = false)
            if (choices.isNotEmpty()) Box {
                Icon(Icons.Outlined.ArrowDropDownCircle, "Chọn ${label.lowercase()}", tint = Accent,
                    modifier = Modifier.padding(start = 6.dp).size(24.dp).clip(RoundedCornerShape(50)).clickable { open = true })
                DropdownMenu(open, { open = false }) {
                    choices.forEach { c -> DropdownMenuItem({ Text(c, maxLines = 2) }, { onChange(c); open = false }) }
                }
            }
        }
    }
}

/** Ô mã loại đất như `FormLandUseField`: gõ mã ("LUC", "LUC+CLN") hoặc đánh dấu trong danh sách; nhiều mã ghép bằng dấu +. */
@Composable
private fun LandUseField(model: AppModel, value: String, modifier: Modifier = Modifier, label: String = "Loại đất", onChange: (String) -> Unit) {
    val codes = model.forms.catalog.first
    val chosen = value.split("+").map { it.trim().uppercase() }.filter { it.isNotEmpty() }
    var open by remember { mutableStateOf(false) }
    Labeled(label, modifier) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            PlainField(value, onChange, Modifier.weight(1f), KeyboardOptions(capitalization = KeyboardCapitalization.Characters))
            if (codes.isNotEmpty()) Box {
                Icon(Icons.Outlined.ArrowDropDownCircle, "Chọn mã loại đất", tint = Accent,
                    modifier = Modifier.padding(start = 6.dp).size(24.dp).clip(RoundedCornerShape(50)).clickable { open = true })
                DropdownMenu(open, { open = false }) {
                    for (c in codes) DropdownMenuItem({ Text("${c.code} · ${c.name}", maxLines = 1) }, {
                        onChange((if (c.code in chosen) chosen - c.code else chosen + c.code).joinToString("+"))
                    }, trailingIcon = { if (c.code in chosen) Icon(Icons.Filled.Check, null, tint = Accent) })
                }
            }
        }
    }
}

/** Đổi mẫu như `FormDraft.templateChanged` của iPhone: thửa đơn có số liệu thành dòng đầu bảng thửa và ngược lại. */
private fun hasFigures(p: LandParcel) = listOf(p.sheet, p.number, p.area).any { LandForm.tidy(it).isNotEmpty() }

private fun switchTemplate(f: LandForm, t: LandFormTemplate): LandForm {
    if (f.template == t) return f
    val old = f.template
    var out = f.copy(template = t)
    if (old.fixedLandCode != null && t.fixedLandCode == null) out = out.copy(parcel = out.parcel.copy(landUse = ""))
    if (t.hasParcelTable && !old.hasParcelTable && f.filledParcels.isEmpty() && hasFigures(f.parcel)) out = out.copy(parcels = listOf(out.parcel.copy(id = UUID.randomUUID())))
    else if (!t.hasParcelTable && old.hasParcelTable && !hasFigures(f.parcel)) f.filledParcels.firstOrNull()?.let { first ->
        out = out.copy(parcel = first.copy(landUse = t.fixedLandCode ?: first.landUse))
    }
    t.fixedLandCode?.let { out = out.copy(parcel = out.parcel.copy(landUse = it)) }
    return out
}

/** Dòng mẫu của bảng thửa (như `FormParcels.defaults` của iPhone): giá trị chung của các thửa đã có số liệu; chưa có thửa thì địa chỉ
 *  thửa đang có (theo thôn) trước địa chỉ của chủ — địa chỉ này thành địa chỉ dòng đầu, quyết định thôn. */
private fun parcelDefaults(model: AppModel, form: LandForm): LandParcel {
    val used = form.parcels.filter(::hasFigures)
    fun common(v: List<String>) = v.distinct().singleOrNull() ?: ""
    if (used.isEmpty()) model.forms.parcelDefaults.let { return LandParcel(address = form.parcel.address.ifBlank { form.address }, landUse = it.landUse, term = it.term, origin = it.origin) }
    return LandParcel(address = common(used.map { it.address }), landUse = common(used.map { it.landUse }), term = common(used.map { it.term }), origin = common(used.map { it.origin }))
}

/**
 * Mẫu nhiều thửa như `FormParcelsSection` của iPhone: nhóm "2. Thửa đất" là dòng mẫu (địa chỉ chung, loại đất, thời hạn, nguồn
 * gốc gõ một lần, áp cho mọi thửa; nút bàn phím ở tiêu đề để dán / gõ nhanh), rồi bảng thửa mỗi dòng Tờ · Thửa · Diện tích, dòng
 * trống cuối bảng luôn có sẵn.
 */
@Composable
private fun ParcelTable(model: AppModel, form: LandForm, defaults: LandParcel, addressChoices: List<String>, onDefaults: (LandParcel) -> Unit,
                        onQuickEntry: () -> Unit, onChange: (LandForm) -> Unit) {
    val rows = form.parcels.filter { !it.isBlank } + LandParcel()
    fun commit(next: List<LandParcel>) = onChange(form.copy(parcels = next.filter { !it.isBlank }))
    fun shared(d: LandParcel) { onDefaults(d); commit(rows.map { if (hasFigures(it)) it.copy(address = d.address, landUse = d.landUse, term = d.term, origin = d.origin) else it }) }
    fun update(i: Int, p: LandParcel) {
        val filled = if (!hasFigures(rows[i]) && hasFigures(p)) p.copy(address = p.address.ifBlank { defaults.address }, landUse = p.landUse.ifBlank { defaults.landUse },
            term = p.term.ifBlank { defaults.term }, origin = p.origin.ifBlank { defaults.origin }) else p
        commit(rows.toMutableList().also { it[i] = filled })
    }
    IosSection("2. Thửa đất", prominent = true, headerTrailing = {
        IconButton(onQuickEntry) { Icon(Icons.Outlined.Keyboard, "Dán hoặc gõ nhanh nhiều thửa", tint = Accent) }
    }) {
        SuggestField("Địa chỉ chung", defaults.address, addressChoices) { shared(defaults.copy(address = it)) }
        IosDivider()
        LandUseField(model, defaults.landUse) { shared(defaults.copy(landUse = it)) }
        IosDivider()
        SuggestField("Thời hạn", defaults.term, LandUseCatalog.terms) { shared(defaults.copy(term = it)) }
        IosDivider()
        SuggestField("Nguồn gốc", defaults.origin, LandUseCatalog.origins) { shared(defaults.copy(origin = it)) }
    }
    IosSection("${form.filledParcels.size} thửa") {
        Row(Modifier.padding(start = 16.dp, end = 48.dp, top = 8.dp, bottom = 4.dp)) {
            Text("#", fontSize = 12.sp, color = ios.secondary, modifier = Modifier.width(28.dp))
            Text("Tờ", fontSize = 12.sp, color = ios.secondary, modifier = Modifier.weight(1f))
            Text("Thửa", fontSize = 12.sp, color = ios.secondary, modifier = Modifier.weight(1f))
            Text("Diện tích (m²)", fontSize = 12.sp, color = ios.secondary, modifier = Modifier.weight(1.3f))
        }
        rows.forEachIndexed { i, p ->
            IosDivider()
            Row(Modifier.padding(start = 16.dp).height(44.dp), verticalAlignment = Alignment.CenterVertically) {
                Text("${i + 1}", color = ios.secondary, modifier = Modifier.width(28.dp))
                PlainField(p.sheet, { update(i, p.copy(sheet = it)) }, Modifier.weight(1f), KeyboardOptions(keyboardType = KeyboardType.Number), placeholder = "Tờ")
                PlainField(p.number, { update(i, p.copy(number = it)) }, Modifier.weight(1f), KeyboardOptions(keyboardType = KeyboardType.Number), placeholder = "Thửa")
                PlainField(p.area, { update(i, p.copy(area = it)) }, Modifier.weight(1.3f), KeyboardOptions(keyboardType = KeyboardType.Decimal), placeholder = "m²")
                if (!p.isBlank) IconButton({ commit(rows.filterIndexed { k, _ -> k != i }) }) { Icon(Icons.Outlined.Delete, "Bỏ thửa", tint = ios.secondary) }
                else Spacer(Modifier.width(48.dp))
            }
        }
    }
}

@Composable
private fun QuickEntryDialog(onDismiss: () -> Unit, onInsert: (List<ParcelQuickEntry.Row>) -> Unit) {
    var text by remember { mutableStateOf("") }
    val rows = ParcelQuickEntry.parse(text)
    AlertDialog(onDismissRequest = onDismiss, title = { Text("Gõ nhanh nhiều thửa") },
        text = {
            Column {
                Text("Mỗi dòng một thửa: tờ thửa diện tích (dán được bảng từ Excel).", style = MaterialTheme.typography.bodySmall, color = ios.secondary)
                OutlinedTextField(text, { text = it }, Modifier.fillMaxWidth().height(160.dp).padding(top = 8.dp), placeholder = { Text("7 12 773,4\n7 13 520") })
                Text("${rows.size} thửa" + (rows.count { it.unsure }.takeIf { it > 0 }?.let { " · $it dòng cần xem lại" } ?: ""),
                    color = if (rows.any { it.unsure }) Orange else ios.secondary, style = MaterialTheme.typography.bodySmall, modifier = Modifier.padding(top = 6.dp))
            }
        },
        confirmButton = { TextButton({ onInsert(rows) }, enabled = rows.isNotEmpty()) { Text("Thêm vào đơn") } },
        dismissButton = { TextButton(onDismiss) { Text("Hủy") } })
}

/**
 * Ba ô như `FormCardsSection` của iPhone: mặt trước, mặt sau căn cước (hai trang GT đầu) và chữ ký, cỡ thẻ thật thu nhỏ (cao 58).
 * Ô thẻ trống chạm là mở camera; ô có ảnh chạm để xem / sửa trang; ô ký trống chạm là ký, đã ký thì Ký lại / Bỏ chữ ký.
 */
@Composable
private fun CardsStrip(model: AppModel, batchId: UUID, caseId: UUID, case: CaseRecord, record: LandFormRecord, nav: Nav, onRemoveSignature: () -> Unit) {
    val h = 58.dp; val w = 92.dp
    var signMenu by remember { mutableStateOf(false) }
    var confirmRemove by remember { mutableStateOf(false) }
    val dash = ios.secondary.copy(alpha = 0.45f)
    @Composable
    fun empty(icon: ImageVector, label: String, onClick: () -> Unit) = Box(Modifier.size(w, h).clip(RoundedCornerShape(6.dp))
        .drawBehind {
            drawRoundRect(dash, cornerRadius = CornerRadius(6.dp.toPx()),
                style = Stroke(1.dp.toPx(), pathEffect = PathEffect.dashPathEffect(floatArrayOf(4.dp.toPx(), 4.dp.toPx()))))
        }.clickable(onClick = onClick), contentAlignment = Alignment.Center) { Icon(icon, label, tint = ios.secondary) }
    Row(Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 10.dp), horizontalArrangement = Arrangement.spacedBy(10.dp),
        verticalAlignment = Alignment.CenterVertically) {
        for (i in 0..1) {
            val p = case.gtPages.getOrNull(i)
            if (p != null) Box(Modifier.size(w, h).clip(RoundedCornerShape(6.dp)).background(Color.White)
                .border(1.dp, ios.secondary.copy(alpha = 0.3f), RoundedCornerShape(6.dp))
                .clickable { nav.push(Screen.Page(batchId, caseId, DocumentKind.GT, p.id)) }) {
                PageImage(model.pageFile(batchId, p.file), p.rotation, 300, Modifier.fillMaxSize(), ContentScale.Fit)
            }
            else empty(if (i == 0) Icons.Outlined.Badge else Icons.Outlined.CreditCard, if (i == 0) "Chụp mặt trước căn cước" else "Chụp mặt sau căn cước") {
                nav.push(Screen.Camera(CaptureTarget(batchId, caseId, DocumentKind.GT)))
            }
        }
        val sig = record.signature
        if (sig != null) Box {
            Box(Modifier.size(w, h).clip(RoundedCornerShape(6.dp)).background(Color.White)
                .border(1.dp, ios.secondary.copy(alpha = 0.3f), RoundedCornerShape(6.dp)).clickable { signMenu = true }) {
                PageImage(model.pageFile(batchId, sig), 0, 300, Modifier.fillMaxSize().padding(5.dp), ContentScale.Fit)
            }
            DropdownMenu(signMenu, { signMenu = false }) {
                DropdownMenuItem({ Text("Ký lại") }, { signMenu = false; nav.push(Screen.Sign("form:$batchId:$caseId")) },
                    trailingIcon = { Icon(Icons.Outlined.Draw, null) })
                DropdownMenuItem({ Text("Bỏ chữ ký", color = IosRed) }, { signMenu = false; confirmRemove = true },
                    trailingIcon = { Icon(Icons.Outlined.Delete, null, tint = IosRed) })
            }
        } else empty(Icons.Outlined.Draw, "Ký tên") { nav.push(Screen.Sign("form:$batchId:$caseId")) }
        Spacer(Modifier.weight(1f))
        if (case.gtPages.size >= 2) Icon(Icons.Outlined.Badge, "Chụp thêm căn cước", tint = Accent,
            modifier = Modifier.size(28.dp).clickable { nav.push(Screen.Camera(CaptureTarget(batchId, caseId, DocumentKind.GT))) })
    }
    if (confirmRemove) AlertDialog(onDismissRequest = { confirmRemove = false }, title = { Text("Bỏ chữ ký của đơn này?") },
        confirmButton = { TextButton({ confirmRemove = false; onRemoveSignature() }) { Text("Bỏ chữ ký", color = IosRed) } },
        dismissButton = { TextButton({ confirmRemove = false }) { Text("Hủy") } })
}

/**
 * Địa bàn làm đơn: chọn trong cấu hình trang Quản trị của Bá Nin (đóng trong APK, máy chủ trung tâm gửi bản mới), không gõ tay.
 * Nhóm ô kiểu iOS: cập nhật, các địa bàn (dấu ✓ là địa bàn đang làm), thôn của địa bàn đang làm (kèm thôn cũ, số tờ).
 */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun LocalityScreen(model: AppModel, nav: Nav) {
    val scope = rememberCoroutineScope()
    val banin by model.banin.ui.collectAsState()
    val cfg by model.forms.areas.collectAsState()
    var chosen by remember(cfg) { mutableStateOf(model.forms.currentAreaCode) }
    var busy by remember { mutableStateOf(false) }
    Column(Modifier.fillMaxSize()) {
        CenterAlignedTopAppBar(title = { Text("Địa bàn làm đơn", style = MaterialTheme.typography.titleMedium) }, windowInsets = WindowInsets(0),
            colors = TopAppBarDefaults.centerAlignedTopAppBarColors(containerColor = MaterialTheme.colorScheme.background),
            navigationIcon = { IconButton({ nav.pop() }) { Icon(Icons.AutoMirrored.Filled.ArrowBack, "Quay lại", tint = Accent) } })
        LazyColumn(Modifier.weight(1f)) {
            item {
                IosSection(footer = listOfNotNull(
                    model.forms.serverAreasAt?.let { "Theo máy chủ Bá Nin lúc ${it.replace('T', ' ')}" },
                    model.forms.bundledAreas.createdAt.takeIf { it.isNotBlank() }?.let { "Bản trong app lúc ${it.replace('T', ' ')}" },
                ).joinToString(" · ").ifEmpty { "Cấu hình địa bàn lấy từ trang Quản trị của Bá Nin." }) {
                    if (banin.settings.paired) IosRow(if (busy) "Đang cập nhật…" else "Cập nhật từ máy chủ Bá Nin", titleColor = if (busy) ios.secondary else Accent,
                        chevron = false, trailing = if (busy) ({ CircularProgressIndicator(Modifier.size(20.dp), strokeWidth = 2.dp) }) else null,
                        onClick = if (busy) null else ({
                            busy = true
                            scope.launch {
                                model.refreshAreas().onSuccess { model.say("Đã cập nhật ${it.areas.size} địa bàn từ máy chủ Bá Nin") }
                                    .onFailure { model.say(it.message ?: "Chưa lấy được cấu hình địa bàn") }
                                busy = false
                            }
                        }))
                    else IosRow("Đăng nhập máy chủ Bá Nin", subtitle = "để lấy cấu hình mới nhất", titleColor = Accent, onClick = { nav.push(Screen.Pair) })
                }
            }
            if (cfg.areas.isEmpty()) item { IosEmpty(Icons.Filled.Place, "Chưa có địa bàn", "APK dựng không kèm cấu hình và chưa lấy được từ máy chủ.") }
            else item {
                IosSection("Địa bàn") {
                    cfg.areas.forEachIndexed { i, a ->
                        if (i > 0) IosDivider()
                        IosRow(listOf(a.title, a.locality.province).filter { it.isNotBlank() }.joinToString(", "),
                            subtitle = (if (a.communeCode.isBlank()) "Bá Nin chưa khai mã xã" else "Mã xã ${a.communeCode}") +
                                (if (a.oldCommunes.isNotEmpty()) " · xã cũ: ${a.oldCommunes.joinToString(", ")}" else ""),
                            chevron = false, trailing = { if (a.code == chosen) Icon(Icons.Filled.Check, "Đang làm", tint = Accent) },
                            onClick = { chosen = a.code; model.forms.currentAreaCode = a.code })
                    }
                }
            }
            cfg.areas.firstOrNull { it.code == chosen }?.let { a ->
                item {
                    IosSection("${a.hamlets.size} ${a.locality.hamletPrefix.lowercase()}", if (a.hamlets.isEmpty()) "Bá Nin chưa khai thôn cho địa bàn này." else null) {
                        a.hamlets.forEachIndexed { i, h ->
                            if (i > 0) IosDivider()
                            val old = a.oldHamlets[h]?.keys.orEmpty()
                            val sheets = a.hamletSheets[h].orEmpty()
                            IosRow(h, subtitle = old.takeIf { it.isNotEmpty() }?.let { "thôn cũ: ${it.joinToString(", ")}" }, chevron = false,
                                value = sheets.takeIf { it.isNotEmpty() }?.let { "${it.size} tờ" })
                        }
                    }
                }
            }
            item { Spacer(Modifier.height(32.dp)) }
        }
    }
}

/** Xem đơn như sẽ in (kèm trang căn cước), In qua máy in của Android, chia sẻ PDF. */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun FormPreviewScreen(model: AppModel, batchId: UUID, caseId: UUID, nav: Nav) {
    val context = rememberContext()
    var file by remember { mutableStateOf<File?>(null) }
    var pages by remember { mutableStateOf<List<Bitmap>>(emptyList()) }
    var error by remember { mutableStateOf<String?>(null) }
    LaunchedEffect(caseId) {
        delay(800)   // chờ lần lưu đơn cuối
        runCatching { model.formPdf(batchId, caseId, withCards = true) }.onSuccess { f ->
            file = f
            pages = withContext(Dispatchers.IO) { f?.let(::renderPages) ?: emptyList() }
        }.onFailure { error = it.message }
    }
    Column(Modifier.fillMaxSize().background(MaterialTheme.colorScheme.background)) {
        CenterAlignedTopAppBar(title = { Text("Xem đơn", style = MaterialTheme.typography.titleMedium) }, windowInsets = WindowInsets(0),
            colors = TopAppBarDefaults.centerAlignedTopAppBarColors(containerColor = MaterialTheme.colorScheme.background),
            navigationIcon = { IconButton({ nav.pop() }) { Icon(Icons.AutoMirrored.Filled.ArrowBack, "Quay lại", tint = Accent) } },
            actions = {
                file?.let { f ->
                    IconButton({ shareFile(context, f, "application/pdf") }) { Icon(Icons.Outlined.IosShare, "Chia sẻ PDF", tint = Accent) }
                    IconButton({ print(context, f) }) { Icon(Icons.Outlined.Print, "In", tint = Accent) }
                }
            })
        error?.let { Text(it, color = Orange, modifier = Modifier.padding(16.dp)) }
        if (file == null && error == null) Row(Modifier.fillMaxWidth().padding(32.dp), horizontalArrangement = Arrangement.Center,
            verticalAlignment = Alignment.CenterVertically) {
            CircularProgressIndicator(Modifier.size(20.dp), strokeWidth = 2.dp)
            Spacer(Modifier.width(10.dp))
            Text("Đang dựng đơn…", color = ios.secondary)
        }
        LazyColumn(Modifier.weight(1f), contentPadding = PaddingValues(12.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
            items(pages) { b -> Image(b.asImageBitmap(), null, Modifier.fillMaxWidth().background(Color.White), contentScale = ContentScale.FillWidth) }
        }
    }
}

private fun renderPages(f: File): List<Bitmap> = ParcelFileDescriptor.open(f, ParcelFileDescriptor.MODE_READ_ONLY).use { fd ->
    PdfRenderer(fd).use { r ->
        (0 until r.pageCount).map { i ->
            r.openPage(i).use { p ->
                val scale = 2.0
                Bitmap.createBitmap((p.width * scale).toInt(), (p.height * scale).toInt(), Bitmap.Config.ARGB_8888).also {
                    it.eraseColor(android.graphics.Color.WHITE)
                    p.render(it, null, null, PdfRenderer.Page.RENDER_MODE_FOR_DISPLAY)
                }
            }
        }
    }
}

private fun print(context: android.content.Context, f: File) {
    val manager = context.getSystemService(android.content.Context.PRINT_SERVICE) as PrintManager
    manager.print(f.nameWithoutExtension, object : PrintDocumentAdapter() {
        override fun onLayout(old: PrintAttributes?, new: PrintAttributes, cancel: android.os.CancellationSignal?, cb: LayoutResultCallback, extras: android.os.Bundle?) {
            if (cancel?.isCanceled == true) { cb.onLayoutCancelled(); return }
            cb.onLayoutFinished(PrintDocumentInfo.Builder(f.name).setContentType(PrintDocumentInfo.CONTENT_TYPE_DOCUMENT).build(), true)
        }
        override fun onWrite(pages: Array<out PageRange>, dest: ParcelFileDescriptor, cancel: android.os.CancellationSignal?, cb: WriteResultCallback) {
            runCatching { f.inputStream().use { input -> FileOutputStream(dest.fileDescriptor).use { input.copyTo(it) } } }
                .onSuccess { cb.onWriteFinished(arrayOf(PageRange.ALL_PAGES)) }.onFailure { cb.onWriteFailed(it.message) }
        }
    }, PrintAttributes.Builder().setMediaSize(PrintAttributes.MediaSize.ISO_A4).build())
}
