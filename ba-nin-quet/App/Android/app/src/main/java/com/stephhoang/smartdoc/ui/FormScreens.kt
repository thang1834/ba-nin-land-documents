package com.stephhoang.smartdoc.ui

import android.graphics.Bitmap
import android.graphics.pdf.PdfRenderer
import android.os.ParcelFileDescriptor
import android.print.PageRange
import android.print.PrintAttributes
import android.print.PrintDocumentAdapter
import android.print.PrintDocumentInfo
import android.print.PrintManager
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.systemBarsPadding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.automirrored.filled.KeyboardArrowRight
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.outlined.Delete
import androidx.compose.material.icons.outlined.IosShare
import androidx.compose.material.icons.outlined.Print
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.FilledTonalButton
import androidx.compose.material3.FilterChip
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBar
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardCapitalization
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import com.stephhoang.smartdoc.AppModel
import com.stephhoang.smartdoc.CaptureTarget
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
import java.time.LocalDate
import java.util.UUID

/** Tab Đơn: các lô đơn theo ngày, Đơn mới, địa bàn, và lối sang "Đơn trên máy tính" (Bá Nin). */
@Composable
fun FormsHome(model: AppModel, nav: Nav) {
    val batches by model.batches.collectAsState()
    val banin by model.banin.ui.collectAsState()
    val scope = rememberCoroutineScope()
    val lots = batches.filter { it.isLandForm }.sortedByDescending { Naming.batchDate(it.name) ?: LocalDate.MIN }
    val areas by model.forms.areas.collectAsState()
    val area = remember(areas) { model.forms.currentArea }
    LazyColumn(Modifier.fillMaxSize(), contentPadding = PaddingValues(16.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
        item {
            Text("Đơn đăng ký đất đai", style = MaterialTheme.typography.headlineSmall, fontWeight = FontWeight.SemiBold)
            Card(Modifier.fillMaxWidth().padding(top = 8.dp).clickable { nav.push(Screen.Locality) }) {
                Row(Modifier.padding(14.dp), verticalAlignment = Alignment.CenterVertically) {
                    Column(Modifier.weight(1f)) {
                        Text("Địa bàn", style = MaterialTheme.typography.labelLarge, color = MaterialTheme.colorScheme.onSurfaceVariant)
                        Text(area?.let { listOf(it.title, it.locality.province).filter { s -> s.isNotBlank() }.joinToString(", ") + (if (it.communeCode.isBlank()) " · Bá Nin chưa khai mã xã" else " · mã ${it.communeCode}") }
                            ?: "App chưa có cấu hình địa bàn — ghép nối máy chủ Bá Nin (Cài đặt) rồi cập nhật", color = if (area == null || area.communeCode.isBlank()) Orange else Color.Unspecified)
                    }
                    Icon(Icons.AutoMirrored.Filled.KeyboardArrowRight, null)
                }
            }
            Button({ scope.launch { val (b, c) = model.newForm(); nav.push(Screen.FormEdit(b, c)) } }, Modifier.padding(top = 8.dp)) {
                Icon(Icons.Filled.Add, null); Spacer(Modifier.width(6.dp)); Text("Đơn mới")
            }
        }
        items(lots, key = { it.id }) { b ->
            val count = b.cases.count { !it.isBlankForm }
            val check = LandFormExportCheck.check(b)
            Card(Modifier.fillMaxWidth().clickable { nav.push(Screen.FormLot(b.id)) }) {
                Row(Modifier.padding(16.dp), verticalAlignment = Alignment.CenterVertically) {
                    Column(Modifier.weight(1f)) {
                        Text("Lô đơn ${b.name}", style = MaterialTheme.typography.titleMedium)
                        Text("$count đơn", style = MaterialTheme.typography.bodySmall)
                    }
                    if (count > 0) Chip(if (check.canExport) "Sẵn sàng" else "Cần xử lý", if (check.canExport) Accent else Orange)
                    Icon(Icons.AutoMirrored.Filled.KeyboardArrowRight, null)
                }
            }
        }
        item {
            Card(Modifier.fillMaxWidth().padding(top = 8.dp).clickable { nav.push(Screen.RemoteForm) }) {
                Row(Modifier.padding(14.dp), verticalAlignment = Alignment.CenterVertically) {
                    Column(Modifier.weight(1f)) {
                        Text("Đơn trên máy tính (Bá Nin)")
                        Text(if (banin.settings.paired) "Chụp căn cước, ký cho đơn đang mở ở trang Nhập đơn; ký bù" else "Cần ghép nối máy chủ Bá Nin",
                            style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                    }
                    Icon(Icons.AutoMirrored.Filled.KeyboardArrowRight, null)
                }
            }
        }
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun FormLotScreen(model: AppModel, batchId: UUID, nav: Nav) {
    val batches by model.batches.collectAsState()
    val batch = batches.firstOrNull { it.id == batchId } ?: run { Gone(nav); return }
    val context = rememberContext()
    val scope = rememberCoroutineScope()
    var confirmDelete by remember { mutableStateOf(false) }
    val check = LandFormExportCheck.check(batch)
    Column(Modifier.fillMaxSize()) {
        TopAppBar(title = { Text("Lô đơn ${batch.name}") }, windowInsets = WindowInsets(0),
            navigationIcon = { IconButton({ nav.pop() }) { Icon(Icons.AutoMirrored.Filled.ArrowBack, "Quay lại") } },
            actions = {
                IconButton({
                    scope.launch { model.exportFormLot(batchId).onSuccess { shareFile(context, it, "application/zip") }.onFailure { model.say(it.message) } }
                }) { Icon(Icons.Outlined.IosShare, "Xuất ZIP") }
                DriveUploadAction(model, batch, nav)
                IconButton({ confirmDelete = true }) { Icon(Icons.Outlined.Delete, "Xóa lô") }
            })
        DriveUploadBar(model, batchId)
        LazyColumn(Modifier.weight(1f), contentPadding = PaddingValues(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            if (check.blockers.isNotEmpty() || check.warnings.isNotEmpty()) item {
                (check.blockers.map { it to Orange } + check.warnings.map { it to Color.Gray }).forEach { (t, c) -> Text(t, color = c, style = MaterialTheme.typography.bodySmall) }
            }
            items(batch.cases.filter { !it.isBlankForm }, key = { it.id }) { c ->
                val r = c.form ?: LandFormRecord()
                Card(Modifier.fillMaxWidth().clickable { nav.push(Screen.FormEdit(batchId, c.id)) }) {
                    Row(Modifier.padding(14.dp), verticalAlignment = Alignment.CenterVertically) {
                        Column(Modifier.weight(1f)) {
                            Text(r.title, fontWeight = FontWeight.SemiBold)
                            Text(listOf(LandForm.tidy(r.form.fullName), r.tidyHamlet.ifEmpty { "chưa chọn thôn" }, r.form.template.title).filter { it.isNotEmpty() }.joinToString(" · "),
                                style = MaterialTheme.typography.bodySmall)
                        }
                        when {
                            r.code == null -> Chip("Chưa đủ mã", Orange)
                            r.signature == null && c.gcnPages.isEmpty() -> Chip("Chưa ký", Amber)
                            else -> Chip("Đã ký", Green)
                        }
                    }
                }
            }
        }
        Button({ scope.launch { model.newForm().let { (b, c) -> nav.push(Screen.FormEdit(b, c)) } } }, Modifier.fillMaxWidth().padding(16.dp)) {
            Icon(Icons.Filled.Add, null); Spacer(Modifier.width(6.dp)); Text("Đơn mới")
        }
    }
    if (confirmDelete) AlertDialog(onDismissRequest = { confirmDelete = false }, title = { Text("Xóa lô đơn ${batch.name}?") },
        text = { Text("Xóa mọi đơn, chữ ký và ảnh căn cước của lô này trên máy. Không lấy lại được.") },
        confirmButton = { TextButton({ confirmDelete = false; model.deleteBatch(batchId); nav.pop() }) { Text("Xóa lô") } },
        dismissButton = { TextButton({ confirmDelete = false }) { Text("Thôi") } })
}

/** Sửa một đơn: một trang cuộn, tự lưu sau khi ngừng gõ. */
@OptIn(ExperimentalMaterial3Api::class, ExperimentalLayoutApi::class)
@Composable
fun FormEditScreen(model: AppModel, batchId: UUID, caseId: UUID, nav: Nav) {
    val batches by model.batches.collectAsState()
    val case = batches.firstOrNull { it.id == batchId }?.cases?.firstOrNull { it.id == caseId }
    val stored = case?.form ?: run { Gone(nav); return }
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
    var tableDefaults by remember(caseId) { mutableStateOf(parcelDefaults(model, stored.form)) }
    val form = record.form
    fun set(f: LandForm) { record = record.copy(form = f) }
    val areas by model.forms.areas.collectAsState()
    val locality = remember(areas, record.locality) { model.forms.localityFor(record.locality) }

    Column(Modifier.fillMaxSize()) {
        TopAppBar(title = { Text(record.title, maxLines = 1) }, windowInsets = WindowInsets(0),
            navigationIcon = { IconButton({ model.saveForm(batchId, caseId, record); nav.pop() }) { Icon(Icons.AutoMirrored.Filled.ArrowBack, "Quay lại") } },
            actions = {
                IconButton({ model.saveForm(batchId, caseId, record); nav.push(Screen.FormPreview(batchId, caseId)) }) { Icon(Icons.Outlined.Print, "Xem và in") }
                IconButton({ confirmDelete = true }) { Icon(Icons.Outlined.Delete, "Xóa đơn") }
            })
        Column(Modifier.weight(1f).verticalScroll(rememberScrollState()).padding(16.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
            FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                for (t in LandFormTemplate.entries) FilterChip(form.template == t, { set(switchTemplate(form, t)) }, { Text(t.title) })
            }
            if (locality == null) Text("App chưa có cấu hình địa bàn: ghép nối máy chủ Bá Nin (Cài đặt) rồi vào Đơn → Địa bàn → Cập nhật.", color = Orange)
            else {
                Text("${locality.title}${if (locality.communeCode.isBlank()) " · Bá Nin chưa khai mã xã" else " · mã ${locality.communeCode}"}",
                    color = if (locality.communeCode.isBlank()) Orange else MaterialTheme.colorScheme.onSurfaceVariant, style = MaterialTheme.typography.bodySmall)
                FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                    for (h in locality.hamlets) FilterChip(record.tidyHamlet == h, {
                        val oldAddress = if (record.tidyHamlet.isNotEmpty()) locality.address(record.hamlet) else ""
                        val newAddress = locality.address(h)
                        fun moved(a: String) = if (a.isBlank() || LandForm.tidy(a) == oldAddress) newAddress else a
                        record = record.copy(locality = locality, hamlet = h, form = form.copy(address = moved(form.address),
                            parcel = form.parcel.copy(address = moved(form.parcel.address)), parcels = form.parcels.map { it.copy(address = moved(it.address)) }))
                    }, { Text(h) })
                }
            }
            Section("1. Người sử dụng đất")
            Field("Họ và tên", form.fullName, caps = KeyboardCapitalization.Words) { set(form.copy(fullName = it)) }
            Field("Số CCCD", form.idNumber, number = true) { set(form.copy(idNumber = it)) }
            Field("Địa chỉ", form.address) { set(form.copy(address = it)) }
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Field("Điện thoại", form.phone, number = true, modifier = Modifier.weight(1f)) { set(form.copy(phone = it)) }
                Field("Hộp thư điện tử", form.email, modifier = Modifier.weight(1f)) { set(form.copy(email = it)) }
            }
            if (form.template.hasParcelTable) {
                Section("2. Danh sách thửa (${form.filledParcels.size})")
                ParcelTable(model, form, tableDefaults, { tableDefaults = it }) { set(it) }
                OutlinedButton({ paste = true }) { Text("Dán / gõ nhanh nhiều thửa") }
            } else {
                Section("2. Thửa đất")
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    Field("Thửa số", form.parcel.number, modifier = Modifier.weight(1f)) { set(form.copy(parcel = form.parcel.copy(number = it))) }
                    Field("Tờ số", form.parcel.sheet, modifier = Modifier.weight(1f)) { set(form.copy(parcel = form.parcel.copy(sheet = it))) }
                    Field("Diện tích", form.parcel.area, modifier = Modifier.weight(1f)) { set(form.copy(parcel = form.parcel.copy(area = it))) }
                }
                Field("Địa chỉ thửa đất", form.parcel.address) { set(form.copy(parcel = form.parcel.copy(address = it))) }
                if (form.template == LandFormTemplate.RESIDENTIAL) Text("Mục đích: Đất ở (ONT)", style = MaterialTheme.typography.bodySmall)
                else LandUseField(model, form.parcel.landUse) { set(form.copy(parcel = form.parcel.copy(landUse = it))) }
                Field("Sử dụng từ thời điểm", form.since) { set(form.copy(since = it)) }
                ChoiceField("Thời hạn", form.parcel.term, LandUseCatalog.terms) { set(form.copy(parcel = form.parcel.copy(term = it))) }
                ChoiceField("Nguồn gốc sử dụng", form.parcel.origin, LandUseCatalog.origins) { set(form.copy(parcel = form.parcel.copy(origin = it))) }
            }
            Section("3. Giấy tờ nộp kèm")
            form.attachments.forEachIndexed { i, a -> Field("(${i + 1})", a) { v -> set(form.copy(attachments = form.attachments.toMutableList().also { it[i] = v })) } }
            Section("Căn cước và chữ ký")
            CardsAndSignature(model, batchId, caseId, case, record, nav)
            Text("Ngày làm đơn: ${form.day}/${form.month}/${form.year}", style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
            Spacer(Modifier.height(40.dp))
        }
    }
    if (paste) QuickEntryDialog(onDismiss = { paste = false }) { rows ->
        paste = false
        val defaults = tableDefaults
        val added = rows.map { LandParcel(number = it.number, sheet = it.sheet, area = it.area, address = defaults.address, landUse = defaults.landUse, term = defaults.term, origin = defaults.origin) }
        set(form.copy(parcels = form.parcels.filter { !it.isBlank } + added))
    }
    if (confirmDelete) AlertDialog(onDismissRequest = { confirmDelete = false }, title = { Text("Xóa đơn này?") },
        text = { Text("Xóa chữ gõ, chữ ký và ảnh căn cước của đơn trên máy. Không lấy lại được.") },
        confirmButton = { TextButton({ confirmDelete = false; model.deleteCase(batchId, caseId); nav.pop() }) { Text("Xóa đơn") } },
        dismissButton = { TextButton({ confirmDelete = false }) { Text("Thôi") } })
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

@Composable
private fun Section(title: String) = Text(title, style = MaterialTheme.typography.titleMedium, modifier = Modifier.padding(top = 8.dp))

@Composable
private fun Field(label: String, value: String, modifier: Modifier = Modifier.fillMaxWidth(), number: Boolean = false,
                  caps: KeyboardCapitalization = KeyboardCapitalization.Sentences, onChange: (String) -> Unit) {
    OutlinedTextField(value, onChange, modifier, label = { Text(label) }, singleLine = true,
        keyboardOptions = KeyboardOptions(capitalization = caps, keyboardType = if (number) KeyboardType.Phone else KeyboardType.Text))
}

@Composable
private fun ChoiceField(label: String, value: String, choices: List<String>, onChange: (String) -> Unit) {
    var open by remember { mutableStateOf(false) }
    Column {
        OutlinedTextField(value, onChange, Modifier.fillMaxWidth(), label = { Text(label) }, singleLine = true,
            trailingIcon = { TextButton({ open = true }) { Text("Chọn") } })
        DropdownMenu(open, { open = false }) { choices.forEach { c -> DropdownMenuItem({ Text(c) }, { onChange(c); open = false }) } }
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun LandUseField(model: AppModel, value: String, onChange: (String) -> Unit) {
    val codes = model.forms.catalog.first
    val chosen = value.split("+").map { it.trim().uppercase() }.filter { it.isNotEmpty() }.toSet()
    Column {
        OutlinedTextField(value, onChange, Modifier.fillMaxWidth(), label = { Text("Mục đích sử dụng (mã, ghép bằng +)") }, singleLine = true)
        Row(Modifier.horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            for (c in codes.take(14)) FilterChip(c.code in chosen, {
                val next = if (c.code in chosen) chosen - c.code else chosen + c.code
                onChange(codes.map { it.code }.filter { it in next }.joinToString("+"))
            }, { Text(c.code) })
        }
    }
}

/** Dòng mẫu của bảng thửa (như `FormParcels.defaults` của iPhone): giá trị chung của các thửa đã có số liệu. */
private fun parcelDefaults(model: AppModel, form: LandForm): LandParcel {
    val used = form.parcels.filter(::hasFigures)
    fun common(v: List<String>) = v.distinct().singleOrNull() ?: ""
    if (used.isEmpty()) model.forms.parcelDefaults.let { return LandParcel(address = form.address, landUse = it.landUse, term = it.term, origin = it.origin) }
    return LandParcel(address = common(used.map { it.address }), landUse = common(used.map { it.landUse }), term = common(used.map { it.term }), origin = common(used.map { it.origin }))
}

/** Bảng thửa: phần chung (địa chỉ, mục đích, thời hạn, nguồn gốc) áp cho mọi thửa, mỗi dòng chỉ tờ / thửa / diện tích; luôn có một dòng trống cuối. */
@Composable
private fun ParcelTable(model: AppModel, form: LandForm, defaults: LandParcel, onDefaults: (LandParcel) -> Unit, onChange: (LandForm) -> Unit) {
    val rows = form.parcels.filter { !it.isBlank } + LandParcel()
    fun commit(next: List<LandParcel>) = onChange(form.copy(parcels = next.filter { !it.isBlank }))
    fun shared(d: LandParcel) { onDefaults(d); commit(rows.map { if (hasFigures(it)) it.copy(address = d.address, landUse = d.landUse, term = d.term, origin = d.origin) else it }) }
    fun update(i: Int, p: LandParcel) {
        val filled = if (!hasFigures(rows[i]) && hasFigures(p)) p.copy(address = p.address.ifBlank { defaults.address }, landUse = p.landUse.ifBlank { defaults.landUse },
            term = p.term.ifBlank { defaults.term }, origin = p.origin.ifBlank { defaults.origin }) else p
        commit(rows.toMutableList().also { it[i] = filled })
    }
    Card(Modifier.fillMaxWidth()) {
        Column(Modifier.padding(10.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
            Text("Chung cho mọi thửa", style = MaterialTheme.typography.labelLarge)
            Field("Địa chỉ thửa", defaults.address) { shared(defaults.copy(address = it)) }
            LandUseField(model, defaults.landUse) { shared(defaults.copy(landUse = it)) }
            ChoiceField("Thời hạn", defaults.term, LandUseCatalog.terms) { shared(defaults.copy(term = it)) }
            ChoiceField("Nguồn gốc", defaults.origin, LandUseCatalog.origins) { shared(defaults.copy(origin = it)) }
        }
    }
    rows.forEachIndexed { i, p ->
        Row(horizontalArrangement = Arrangement.spacedBy(6.dp), verticalAlignment = Alignment.CenterVertically) {
            Text("${i + 1}", Modifier.width(22.dp))
            Field("Tờ", p.sheet, Modifier.weight(1f)) { update(i, p.copy(sheet = it)) }
            Field("Thửa", p.number, Modifier.weight(1f)) { update(i, p.copy(number = it)) }
            Field("Diện tích", p.area, Modifier.weight(1.3f)) { update(i, p.copy(area = it)) }
            if (!p.isBlank) IconButton({ commit(rows.filterIndexed { k, _ -> k != i }) }) { Icon(Icons.Outlined.Delete, "Bỏ thửa") }
            else Spacer(Modifier.width(48.dp))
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
                Text("Mỗi dòng một thửa: tờ thửa diện tích (dán được bảng từ Excel).", style = MaterialTheme.typography.bodySmall)
                OutlinedTextField(text, { text = it }, Modifier.fillMaxWidth().height(160.dp), placeholder = { Text("7 12 773,4\n7 13 520") })
                Text("${rows.size} thửa" + (rows.count { it.unsure }.takeIf { it > 0 }?.let { " · $it dòng cần xem lại" } ?: ""),
                    color = if (rows.any { it.unsure }) Orange else Color.Unspecified)
            }
        },
        confirmButton = { TextButton({ onInsert(rows) }, enabled = rows.isNotEmpty()) { Text("Thêm vào đơn") } },
        dismissButton = { TextButton(onDismiss) { Text("Thôi") } })
}

@Composable
private fun CardsAndSignature(model: AppModel, batchId: UUID, caseId: UUID, case: com.stephhoang.smartdoc.core.CaseRecord, record: LandFormRecord, nav: Nav) {
    Row(Modifier.horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(10.dp)) {
        for (i in 0..1) {
            val p = case.gtPages.getOrNull(i)
            Column(horizontalAlignment = Alignment.CenterHorizontally) {
                if (p != null) PageImage(model.pageFile(batchId, p.file), p.rotation, 400, Modifier.size(112.dp, 76.dp).clip(RoundedCornerShape(8.dp)).clickable { nav.push(Screen.Page(batchId, caseId, DocumentKind.GT, p.id)) }, ContentScale.Fit)
                else OutlinedButton({ nav.push(Screen.Camera(CaptureTarget(batchId, caseId, DocumentKind.GT))) }, Modifier.size(112.dp, 76.dp), shape = RoundedCornerShape(8.dp)) { Text(if (i == 0) "Chụp mặt trước" else "Chụp mặt sau") }
                Text(if (i == 0) "Mặt trước" else "Mặt sau", style = MaterialTheme.typography.bodySmall)
            }
        }
        Column(horizontalAlignment = Alignment.CenterHorizontally) {
            val sig = record.signature
            if (sig != null) PageImage(model.pageFile(batchId, sig), 0, 400, Modifier.size(112.dp, 76.dp).clip(RoundedCornerShape(8.dp)).background(Color.White).clickable { nav.push(Screen.Sign("form:$batchId:$caseId")) }, ContentScale.Fit)
            else OutlinedButton({ nav.push(Screen.Sign("form:$batchId:$caseId")) }, Modifier.size(112.dp, 76.dp), shape = RoundedCornerShape(8.dp)) { Text("Ký") }
            Text("Chữ ký", style = MaterialTheme.typography.bodySmall)
        }
    }
    if (case.gtPages.size >= 2) TextButton({ nav.push(Screen.Camera(CaptureTarget(batchId, caseId, DocumentKind.GT))) }) { Text("Chụp thêm GT") }
}

/**
 * Địa bàn làm đơn: chọn trong cấu hình trang Quản trị của Bá Nin (đóng trong APK, máy chủ tiếp nhận gửi bản mới), không gõ tay.
 * Mỗi địa bàn hiện tên, mã xã, xã cũ, thôn (kèm thôn cũ, tờ bản đồ).
 */
@OptIn(ExperimentalMaterial3Api::class, ExperimentalLayoutApi::class)
@Composable
fun LocalityScreen(model: AppModel, nav: Nav) {
    val scope = rememberCoroutineScope()
    val banin by model.banin.ui.collectAsState()
    val cfg by model.forms.areas.collectAsState()
    var chosen by remember(cfg) { mutableStateOf(model.forms.currentAreaCode) }
    var busy by remember { mutableStateOf(false) }
    Column(Modifier.fillMaxSize()) {
        TopAppBar(title = { Text("Địa bàn làm đơn") }, windowInsets = WindowInsets(0),
            navigationIcon = { IconButton({ nav.pop() }) { Icon(Icons.AutoMirrored.Filled.ArrowBack, "Quay lại") } })
        LazyColumn(Modifier.weight(1f), contentPadding = PaddingValues(16.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
            item {
                Text(listOfNotNull(
                    model.forms.serverAreasAt?.let { "Theo máy chủ Bá Nin lúc ${it.replace('T', ' ')}" },
                    model.forms.bundledAreas.createdAt.takeIf { it.isNotBlank() }?.let { "Bản trong app lúc ${it.replace('T', ' ')}" },
                ).joinToString(" · ").ifEmpty { "Cấu hình địa bàn lấy từ trang Quản trị của Bá Nin." },
                    style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                if (banin.settings.paired) OutlinedButton({
                    busy = true
                    scope.launch {
                        model.refreshAreas().onSuccess { model.say("Đã cập nhật ${it.areas.size} địa bàn từ máy chủ Bá Nin") }
                            .onFailure { model.say(it.message ?: "Chưa lấy được cấu hình địa bàn") }
                        busy = false
                    }
                }, enabled = !busy, modifier = Modifier.padding(top = 6.dp)) { Text(if (busy) "Đang cập nhật…" else "Cập nhật từ máy chủ Bá Nin") }
                else Text("Ghép nối máy chủ tiếp nhận Bá Nin (Cài đặt) để lấy cấu hình mới nhất.", style = MaterialTheme.typography.bodySmall)
            }
            if (cfg.areas.isEmpty()) item { Text("App chưa có địa bàn nào: APK dựng không kèm cấu hình và chưa lấy được từ máy chủ.", color = Orange) }
            items(cfg.areas, key = { it.code }) { a ->
                val selected = a.code == chosen
                Card(Modifier.fillMaxWidth().clickable { chosen = a.code; model.forms.currentAreaCode = a.code }) {
                    Column(Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            Text(listOf(a.title, a.locality.province).filter { it.isNotBlank() }.joinToString(", "), Modifier.weight(1f), style = MaterialTheme.typography.titleMedium)
                            if (selected) Chip("Đang làm", Accent)
                        }
                        Text(if (a.communeCode.isBlank()) "Bá Nin chưa khai mã xã" else "Mã xã ${a.communeCode}",
                            color = if (a.communeCode.isBlank()) Orange else Color.Unspecified, style = MaterialTheme.typography.bodySmall)
                        if (a.oldCommunes.isNotEmpty()) Text("Xã cũ: ${a.oldCommunes.joinToString(", ")}", style = MaterialTheme.typography.bodySmall)
                        if (selected) {
                            Text("${a.hamlets.size} thôn", style = MaterialTheme.typography.labelLarge, modifier = Modifier.padding(top = 4.dp))
                            for (h in a.hamlets) {
                                val old = a.oldHamlets[h]?.keys.orEmpty()
                                val sheets = a.hamletSheets[h].orEmpty()
                                Text(buildString {
                                    append("• ").append(h)
                                    if (old.isNotEmpty()) append(" (thôn cũ: ").append(old.joinToString(", ")).append(")")
                                    if (sheets.isNotEmpty()) append(" · ").append(sheets.size).append(" tờ")
                                }, style = MaterialTheme.typography.bodySmall)
                            }
                            if (a.hamlets.isEmpty()) Text("Bá Nin chưa khai thôn cho địa bàn này", color = Orange, style = MaterialTheme.typography.bodySmall)
                        }
                    }
                }
            }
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
    Column(Modifier.fillMaxSize().background(Color(0xFFE9ECF1)).systemBarsPadding()) {
        TopAppBar(title = { Text("Xem đơn") }, windowInsets = WindowInsets(0),
            navigationIcon = { IconButton({ nav.pop() }) { Icon(Icons.AutoMirrored.Filled.ArrowBack, "Quay lại") } },
            actions = {
                file?.let { f ->
                    IconButton({ shareFile(context, f, "application/pdf") }) { Icon(Icons.Outlined.IosShare, "Chia sẻ PDF") }
                    IconButton({ print(context, f) }) { Icon(Icons.Outlined.Print, "In") }
                }
            })
        error?.let { Text(it, color = Orange, modifier = Modifier.padding(16.dp)) }
        if (file == null && error == null) Text("Đang dựng đơn…", Modifier.padding(16.dp))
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
