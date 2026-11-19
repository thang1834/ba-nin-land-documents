package com.stephhoang.smartdoc.ui

import androidx.compose.material.icons.filled.Error
import androidx.compose.material3.TopAppBarDefaults
import androidx.compose.material3.CenterAlignedTopAppBar
import androidx.compose.material.icons.filled.CloudUpload
import androidx.compose.material.icons.filled.AccountCircle
import androidx.compose.material.icons.filled.Dns
import androidx.compose.material.icons.filled.Videocam
import androidx.compose.material.icons.filled.Place
import androidx.compose.material.icons.filled.Check
import androidx.compose.material.icons.filled.Home
import androidx.compose.material3.ExposedDropdownMenuBox
import androidx.compose.material3.ExposedDropdownMenuAnchorType
import androidx.compose.material.icons.filled.KeyboardArrowDown
import androidx.compose.material.icons.filled.KeyboardArrowUp
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.DropdownMenu
import androidx.compose.material.icons.outlined.UnfoldMore
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.size
import com.stephhoang.smartdoc.banin.TrungTamClient
import androidx.compose.ui.graphics.Color
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.FilterChip
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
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
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import com.stephhoang.smartdoc.AppModel
import com.stephhoang.smartdoc.banin.BaNinProtocol
import com.stephhoang.smartdoc.core.CaseRecord
import com.stephhoang.smartdoc.core.DocumentKind
import kotlinx.coroutines.launch
import java.util.UUID

/**
 * Nhóm "Tài khoản" ở đầu Cài đặt (máy chủ trung tâm Bá Nin): Gmail đang đăng nhập, địa bàn (đổi được), thôn của hồ sơ mới, tự gửi, chế độ
 * tripod, đăng nhập / đăng xuất. Địa chỉ máy chủ, tên máy, ghép bằng mã QR ở Cài đặt › Nâng cao.
 */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun BaNinSettingsCard(model: AppModel, nav: Nav) {
    val ui by model.banin.ui.collectAsState()
    val s = ui.settings
    val scope = rememberCoroutineScope()
    var villages by remember { mutableStateOf<List<String>>(emptyList()) }
    var confirmUnpair by remember { mutableStateOf(false) }
    var villageMenu by remember { mutableStateOf(false) }
    var areas by remember { mutableStateOf<List<TrungTamClient.Companion.Area>?>(null) }
    LaunchedEffect(s.paired, s.baseUrl, s.areaId) { if (s.paired) runCatching { villages = model.banin.villages() } }
    IosSection("Tài khoản") {
        when {
            s.paired -> IosRow(s.email.ifBlank { "Đã đăng nhập" }, icon = Icons.Filled.AccountCircle, iconTint = Green, chevron = false,
                subtitle = ui.status.ifEmpty { null })
            s.baseUrl != null -> IosRow("Cần đăng nhập lại", icon = Icons.Filled.AccountCircle, iconTint = Orange, chevron = false,
                subtitle = "Phiên đã hết hạn")
            else -> IosRow("Chưa đăng nhập", icon = Icons.Filled.AccountCircle, iconTint = Color(0xFF8E8E93), chevron = false)
        }
        if (s.paired) {
            IosDivider(59.dp)
            IosRow("Địa bàn", icon = Icons.Filled.Place, iconTint = Color(0xFF34C759), value = s.area.ifBlank { "#${s.areaId}" }, onClick = {
                scope.launch { runCatching { areas = model.banin.areas() }.onFailure { model.say(it.message ?: "Chưa đọc được danh sách địa bàn") } }
            })
            IosDivider(59.dp)
            IosRow("Tự gửi hồ sơ mới", icon = Icons.Filled.CloudUpload, iconTint = Color(0xFF007AFF), chevron = false,
                trailing = { IosSwitch(s.autoSend) { model.banin.setAutoSend(it) } })
            IosDivider(59.dp)
            // thôn của hồ sơ mới: một dòng, chạm thả danh sách ngay dưới dòng, rộng bằng thẻ (không bật lên che chữ)
            ExposedDropdownMenuBox(villageMenu, { if (villages.isNotEmpty()) villageMenu = it }) {
                IosRow("Thôn", Modifier.menuAnchor(ExposedDropdownMenuAnchorType.PrimaryNotEditable, villages.isNotEmpty()),
                    icon = Icons.Filled.Home, iconTint = Color(0xFFFF9500), chevron = false,
                    trailing = {
                        Row(verticalAlignment = androidx.compose.ui.Alignment.CenterVertically) {
                            Text(s.village ?: if (villages.isEmpty()) "Đang đọc…" else "Chọn thôn", style = MaterialTheme.typography.bodyLarge,
                                color = if (s.village != null) Accent else ios.secondary)
                            Icon(if (villageMenu) Icons.Filled.KeyboardArrowUp else Icons.Filled.KeyboardArrowDown, null, tint = ios.secondary)
                        }
                    })
                ExposedDropdownMenu(villageMenu, { villageMenu = false }, shape = RoundedCornerShape(12.dp), containerColor = ios.cell) {
                    villages.forEach { v ->
                        DropdownMenuItem({ Text(v, fontWeight = if (v == s.village) FontWeight.SemiBold else FontWeight.Normal) },
                            { villageMenu = false; model.banin.setVillage(v) },
                            trailingIcon = if (v == s.village) ({ Icon(Icons.Filled.Check, "Đang chọn", tint = Accent) }) else null)
                    }
                }
            }
            IosDivider(59.dp)
            IosRow("Chế độ tripod", icon = Icons.Filled.Videocam, iconTint = Color(0xFF5856D6), onClick = { nav.push(Screen.Tripod) })
        }
        if (!s.paired) {
            IosDivider(16.dp)
            IosRow(if (s.baseUrl == null) "Đăng nhập" else "Đăng nhập lại", titleColor = Accent, chevron = false, onClick = { nav.push(Screen.Pair) })
        }
        if (s.baseUrl != null) {
            IosDivider(16.dp)
            IosRow("Đăng xuất", titleColor = IosRed, chevron = false, onClick = { confirmUnpair = true })
        }
    }
    if (confirmUnpair) AlertDialog(onDismissRequest = { confirmUnpair = false }, title = { Text("Đăng xuất khỏi máy chủ?") },
        text = { Text("Hồ sơ đã gửi vẫn ở máy chủ; hồ sơ chưa gửi xong sẽ chờ tới khi đăng nhập lại.") },
        confirmButton = { TextButton({ confirmUnpair = false; model.banin.unpair() }) { Text("Đăng xuất") } },
        dismissButton = { TextButton({ confirmUnpair = false }) { Text("Thôi") } })
    areas?.let { list ->
        AlertDialog(onDismissRequest = { areas = null }, title = { Text("Đổi địa bàn") },
            text = {
                Column(Modifier.verticalScroll(rememberScrollState())) {
                    if (list.isEmpty()) Text("Gmail chưa được cấp địa bàn nào — nhờ quản trị cấp.")
                    list.forEach { a ->
                        Row(Modifier.fillMaxWidth().clickable {
                            areas = null
                            if (a.id != s.areaId) scope.launch {
                                runCatching { model.banin.switchArea(a) }
                                    .onSuccess { model.say("Đã chuyển sang địa bàn ${it.area}"); model.refreshAreas() }
                                    .onFailure { model.say(it.message ?: "Chưa đổi được địa bàn") }
                            }
                        }.padding(vertical = 10.dp), verticalAlignment = androidx.compose.ui.Alignment.CenterVertically) {
                            Column(Modifier.weight(1f)) {
                                Text(a.commune.ifBlank { a.code }, fontWeight = FontWeight.Medium)
                                if (a.province.isNotBlank()) Text(a.province, style = MaterialTheme.typography.bodySmall, color = ios.secondary)
                            }
                            if (a.id == s.areaId) Icon(Icons.Filled.Check, "Đang làm", tint = Accent)
                        }
                    }
                }
            },
            confirmButton = { TextButton({ areas = null }) { Text("Thôi") } })
    }
}

/** Thẻ Bá Nin trong màn hồ sơ: trạng thái gửi, mã máy chủ đọc, Hoàn tất, GT của hồ sơ khác, Mở lại. */
@OptIn(ExperimentalLayoutApi::class)
@Composable
fun BaNinCaseCard(model: AppModel, batchId: UUID, case: CaseRecord) {
    val ui by model.banin.ui.collectAsState()
    if (!ui.settings.paired && ui.links[case.id] == null) return
    val scope = rememberCoroutineScope()
    val link = ui.links[case.id]
    var gtChoices by remember { mutableStateOf<List<BaNinProtocol.Other>?>(null) }
    var chooseVillage by remember { mutableStateOf(false) }
    val pending = remember(ui, case) { model.banin.pending(case.id) }
    var villages by remember { mutableStateOf<List<String>>(emptyList()) }
    LaunchedEffect(link != null, ui.settings.areaId) {
        if (link != null) villages = runCatching { model.banin.villages() }.getOrNull()?.takeIf { it.isNotEmpty() } ?: model.forms.currentArea?.hamlets.orEmpty()
    }
    fun run(block: suspend () -> Unit) = scope.launch { runCatching { block() }.onFailure { model.say(it.message ?: "Máy chủ báo lỗi") } }
    IosSection("Máy chủ Bá Nin") {
        Column(Modifier.padding(horizontal = 16.dp, vertical = 12.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
            if (link == null) {
                Text("Hồ sơ này chưa gửi về máy chủ.")
                Button({ chooseVillage = true }) { Text("Gửi về Bá Nin") }
            } else {
                val state = when {
                    link.error != null -> link.error
                    link.serverId == null -> "Chờ gửi (thôn ${link.village})"
                    pending > 0 -> "Còn $pending việc chờ gửi · ${link.stateName}"
                    else -> "Đã gửi đủ · ${link.stateName}"
                }
                CaseVillageRow(link.village, villages, enabled = !link.cancelled && link.state != "da_chuyen") { v ->
                    if (v != link.village) run { model.banin.setCaseVillage(case.id, v) }
                }
                Text(state, color = if (link.error != null) Orange else if (pending > 0) Accent else Green)
                Text(listOfNotNull(link.code?.let { "mã $it" } ?: link.suggestedCode?.let { "máy chủ đọc $it?" },
                    link.missing.takeIf { it.isNotEmpty() }, link.gtCopiedFrom?.let { "GT dùng từ hồ sơ khác" }).joinToString(" · "),
                    style = MaterialTheme.typography.bodySmall)
                val warned = link.warnings.values.flatten().distinct()
                if (warned.isNotEmpty()) Text("Máy chủ nhắc: " + warned.joinToString(", "), style = MaterialTheme.typography.bodySmall, color = Orange)
                FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    if (!link.completed && !link.cancelled) {
                        OutlinedButton({ model.banin.requestComplete(case.id) }, enabled = (case.gcnPages.isNotEmpty() || link.serverGcn > 0) && !link.wantComplete) {
                            Text(if (link.wantComplete) "Chờ Hoàn tất…" else "Hoàn tất")
                        }
                        if (link.serverId != null && case.gtPages.isEmpty()) OutlinedButton({
                            run { gtChoices = model.banin.gtSources(case.id) }
                        }) { Text("GT của hồ sơ khác") }
                    }
                    if (link.completed && link.state != "da_chuyen") OutlinedButton({ run { model.banin.reopen(case.id) } }) { Text("Mở lại để gửi bổ sung") }
                }
            }
        }
    }
    if (chooseVillage) VillageDialog(model, onDismiss = { chooseVillage = false }) { v -> chooseVillage = false; model.banin.link(batchId, case.id, v) }
    gtChoices?.let { list ->
        AlertDialog(onDismissRequest = { gtChoices = null }, title = { Text("Dùng GT của hồ sơ khác") },
            text = {
                Column(Modifier.verticalScroll(rememberScrollState())) {
                    if (list.isEmpty()) Text("Hôm nay chưa có hồ sơ nào có GT để dùng lại.")
                    list.forEach { o ->
                        Column(Modifier.fillMaxWidth().clickable { gtChoices = null; run { model.banin.useGt(case.id, o.id); model.say("Đã dùng GT của ${o.code ?: o.id}") } }
                            .padding(vertical = 8.dp)) {
                            Text(o.code ?: "(chưa có mã)", fontWeight = FontWeight.Medium)
                            Text("${o.village} · ${o.gtPages} trang GT · ${if (o.mine) "máy này" else o.device}", style = MaterialTheme.typography.bodySmall)
                        }
                    }
                }
            },
            confirmButton = { TextButton({ gtChoices = null }) { Text("Thôi") } })
    }
}

/** Ô Thôn của hồ sơ quét (như ô Thôn của đơn): bấm là xổ danh sách thôn của địa bàn. */
@Composable
private fun CaseVillageRow(village: String, villages: List<String>, enabled: Boolean, onPick: (String) -> Unit) {
    var open by remember { mutableStateOf(false) }
    val can = enabled && villages.isNotEmpty()
    Box {
        Row(Modifier.fillMaxWidth().clickable(enabled = can) { open = true }.padding(vertical = 4.dp),
            verticalAlignment = androidx.compose.ui.Alignment.CenterVertically) {
            Text("Thôn", style = MaterialTheme.typography.bodyLarge, modifier = Modifier.weight(1f))
            Text(village, style = MaterialTheme.typography.bodyLarge, color = if (can) Accent else ios.secondary)
            if (can) Icon(Icons.Outlined.UnfoldMore, null, tint = Accent, modifier = Modifier.size(18.dp))
        }
        DropdownMenu(open, { open = false }) {
            for (v in villages) DropdownMenuItem({ Text(v) }, { open = false; onPick(v) },
                trailingIcon = { if (v == village) Icon(Icons.Filled.Check, null, tint = Accent) })
        }
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
fun VillageDialog(model: AppModel, onDismiss: () -> Unit, onPick: (String) -> Unit) {
    var villages by remember { mutableStateOf<List<String>?>(null) }
    LaunchedEffect(Unit) { villages = runCatching { model.banin.villages() }.getOrElse { model.say(it.message); emptyList() } }
    AlertDialog(onDismissRequest = onDismiss, title = { Text("Gửi về thôn nào?") },
        text = {
            FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                when (val v = villages) {
                    null -> Text("Đang đọc danh sách thôn…")
                    else -> v.forEach { FilterChip(false, { onPick(it) }, { Text(it) }) }
                }
            }
        },
        confirmButton = { TextButton(onDismiss) { Text("Thôi") } })
}

/** Chụp bổ sung: hồ sơ hôm nay đã Hoàn tất chưa chuyển của mọi điện thoại, hồ sơ còn thiếu đứng trước. */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun SupplementScreen(model: AppModel, nav: Nav) {
    val scope = rememberCoroutineScope()
    var list by remember { mutableStateOf<List<BaNinProtocol.Other>?>(null) }
    var error by remember { mutableStateOf<String?>(null) }
    var picked by remember { mutableStateOf<BaNinProtocol.Other?>(null) }
    LaunchedEffect(Unit) { runCatching { list = model.banin.supplementList() }.onFailure { error = it.message } }
    Column(Modifier.fillMaxSize()) {
        CenterAlignedTopAppBar(title = { Text("Chụp bổ sung", style = MaterialTheme.typography.titleMedium, maxLines = 1) }, windowInsets = androidx.compose.foundation.layout.WindowInsets(0),
            colors = TopAppBarDefaults.centerAlignedTopAppBarColors(containerColor = MaterialTheme.colorScheme.background),
            navigationIcon = { IconButton({ nav.pop() }) { Icon(Icons.AutoMirrored.Filled.ArrowBack, "Quay lại", tint = Accent) } })
        Column(Modifier.weight(1f).verticalScroll(rememberScrollState())) {
            error?.let { IosSection { IosRow(it, icon = Icons.Filled.Error, iconTint = Orange, chevron = false) } }
            val l = list
            if (l == null && error == null) IosSection { LoadingRow("Đang đọc…") }
            if (l != null) IosSection("Hồ sơ đã Hoàn tất hôm nay",
                "Hồ sơ hôm nay đã Hoàn tất mà chưa chuyển, của mọi điện thoại. Chọn hồ sơ để chụp thêm trang còn thiếu.") {
                if (l.isEmpty()) IosRow("Không có hồ sơ nào chờ chụp bổ sung.", titleColor = ios.secondary, chevron = false)
                l.forEachIndexed { i, o ->
                    if (i > 0) IosDivider()
                    IosRow(o.code ?: "(chưa có mã)", subtitle = "${o.village} · ${if (o.mine) "máy này" else o.device}" + (if (o.missing.isNotEmpty()) " · ${o.missing}" else ""),
                        onClick = { picked = o })
                }
            }
        }
    }
    picked?.let { o ->
        AlertDialog(onDismissRequest = { picked = null }, title = { Text("Chụp bổ sung ${o.code ?: ""}") },
            text = { Text("Mở lại hồ sơ trên máy chủ rồi chụp thêm. Chụp loại giấy nào trước?") },
            confirmButton = {
                Row {
                    for (k in DocumentKind.entries) TextButton({
                        picked = null
                        scope.launch {
                            runCatching { model.startSupplement(o, k) }
                                .onSuccess { t -> nav.pop(); nav.push(Screen.Camera(t)) }
                                .onFailure { model.say(it.message ?: "Không mở lại được hồ sơ") }
                        }
                    }) { Text(k.raw) }
                }
            },
            dismissButton = { TextButton({ picked = null }) { Text("Thôi") } })
    }
}

/**
 * Nút máy chủ ở thanh trên của lô (khi đã đăng nhập máy chủ trung tâm): lô đơn → "Gửi lại tất cả" (đơn đã tự gửi khi lưu; nút gửi lại
 * mọi đơn đủ mã + thôn, cả đơn chưa ký); lô quét → liên kết mọi hồ sơ chưa gửi với thôn đang chọn để hàng gửi đẩy lên máy chủ.
 */
@Composable
fun BaNinSendAction(model: AppModel, batch: com.stephhoang.smartdoc.core.Batch) {
    val ui by model.banin.ui.collectAsState()
    val s = ui.settings
    if (!s.paired) return
    val forms by model.centralForms.ui.collectAsState()
    var chooseVillage by remember { mutableStateOf(false) }
    fun linkAll(village: String) {
        val cases = batch.cases.filter { (it.gcnPages.isNotEmpty() || it.gtPages.isNotEmpty()) && ui.links[it.id] == null }
        cases.forEach { model.banin.link(batch.id, it.id, village) }
        model.say(if (cases.isEmpty()) "Mọi hồ sơ của lô đã ở hàng gửi" else "Đã đưa ${cases.size} hồ sơ vào hàng gửi về máy chủ ($village)")
    }
    IconButton({
        when {
            batch.isLandForm -> model.centralForms.send(batch.id)
            s.village != null -> linkAll(s.village)
            else -> chooseVillage = true
        }
    }, enabled = forms.busy == null) {
        Icon(Icons.Filled.Dns, if (batch.isLandForm) "Gửi lại tất cả" else "Gửi lên máy chủ trung tâm", tint = Accent)
    }
    if (chooseVillage) VillageDialog(model, onDismiss = { chooseVillage = false }) { v -> chooseVillage = false; model.banin.setVillage(v); linkAll(v) }
}

/** Dòng tiến độ / kết quả gửi lô đơn lên máy chủ trung tâm (dưới thanh tiêu đề của lô). */
@Composable
fun BaNinSendBar(model: AppModel, batchId: UUID) {
    val ui by model.centralForms.ui.collectAsState()
    if (ui.batchId != batchId) return
    val text = ui.busy ?: ui.done ?: ui.error ?: return
    Row(Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 8.dp), verticalAlignment = androidx.compose.ui.Alignment.CenterVertically) {
        Text(text, Modifier.weight(1f), style = MaterialTheme.typography.bodyMedium,
            color = if (ui.error != null) Orange else if (ui.done != null) Green else MaterialTheme.colorScheme.onSurface)
        if (ui.busy == null) TextButton({ model.centralForms.dismiss() }) { Text("Ẩn") }
    }
}
