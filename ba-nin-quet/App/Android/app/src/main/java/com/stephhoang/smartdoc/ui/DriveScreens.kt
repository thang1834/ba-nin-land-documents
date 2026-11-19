package com.stephhoang.smartdoc.ui

import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.Box
import androidx.compose.material.icons.filled.Error
import androidx.compose.material3.TopAppBarDefaults
import androidx.compose.material3.CenterAlignedTopAppBar
import androidx.compose.ui.graphics.Color
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.outlined.CloudDone
import androidx.compose.material.icons.outlined.CloudUpload
import androidx.compose.material.icons.outlined.Folder
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.FilterChip
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import com.stephhoang.smartdoc.AppModel
import com.stephhoang.smartdoc.core.Batch
import com.stephhoang.smartdoc.core.drive.DriveClient
import com.stephhoang.smartdoc.core.drive.DriveFile
import com.stephhoang.smartdoc.core.drive.DriveUploader
import com.stephhoang.smartdoc.drive.DriveUpload
import com.stephhoang.smartdoc.drive.GoogleAccount
import kotlinx.coroutines.launch
import java.util.Locale

/** Nút "Tải lên Drive" trên thanh tiêu đề của lô: đăng nhập (quyền `drive`), chọn thư mục gốc lần đầu, hỏi thôn cho lô quét. */
@OptIn(ExperimentalLayoutApi::class)
@Composable
fun DriveUploadAction(model: AppModel, batch: Batch, nav: Nav) {
    val ui by model.upload.ui.collectAsState()
    val banin by model.banin.ui.collectAsState()
    var askHamlet by remember { mutableStateOf<List<String>?>(null) }
    var typed by remember { mutableStateOf("") }
    fun go() {
        if (model.upload.root() == null) { nav.push(Screen.DriveFolder); return }
        if (batch.isLandForm) { model.upload.start(batch.id, null); return }
        // thôn theo cấu hình địa bàn của Bá Nin (không gõ tay); thôn đã chọn cho lô trước đây vẫn nhận
        val choices = (model.forms.currentArea?.hamlets.orEmpty() + listOfNotNull(banin.settings.village)).distinct()
        val known = model.upload.hamletFor(batch, choices)
        if (known != null) model.upload.start(batch.id, known)
        else { typed = model.upload.lastHamlet()?.takeIf { it in choices } ?: ""; askHamlet = choices }
    }
    val signIn = rememberGoogleSignIn(model, GoogleAccount.WRITE) { go() }
    val busy = ui.busy != null
    IconButton(signIn, enabled = !busy && batch.cases.isNotEmpty()) {
        Icon(if (batch.isUploaded) Icons.Outlined.CloudDone else Icons.Outlined.CloudUpload, "Tải lên Drive")
    }
    askHamlet?.let { choices ->
        AlertDialog(onDismissRequest = { askHamlet = null }, title = { Text("Thôn của lô ${batch.name}") },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text("File đưa vào thư mục của thôn trên Drive.", style = MaterialTheme.typography.bodySmall)
                    FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                        for (h in choices) FilterChip(typed == h, { typed = h }, { Text(h) })
                    }
                    if (choices.isEmpty()) Text("Cấu hình địa bàn chưa có thôn: vào Đơn → Địa bàn chọn địa bàn hoặc cập nhật từ máy chủ Bá Nin.", color = Orange)
                }
            },
            confirmButton = { TextButton({ askHamlet = null; model.upload.start(batch.id, typed) }, enabled = typed.isNotBlank()) { Text("Tải lên") } },
            dismissButton = { TextButton({ askHamlet = null }) { Text("Thôi") } })
    }
}

private fun mb(bytes: Long) = String.format(Locale("vi", "VN"), "%.1f MB", bytes / 1_048_576.0)

/** Thanh tiến độ / kết quả tải lên của lô (đặt dưới thanh tiêu đề). */
@Composable
fun DriveUploadBar(model: AppModel, batchId: java.util.UUID) {
    val ui by model.upload.ui.collectAsState()
    if (ui.batchId != batchId) return
    ui.busy?.let { b ->
        Surface(tonalElevation = 2.dp) {
            Column(Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 8.dp)) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    val p = ui.progress
                    Text(if (p != null) "$b ${minOf(p.index + 1, p.count)}/${p.count} · ${mb(p.sent)}/${mb(p.total)}" else b,
                        Modifier.weight(1f), style = MaterialTheme.typography.bodyMedium)
                    TextButton({ model.upload.cancel() }) { Text("Dừng") }
                }
                ui.place?.let { Text(it, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant) }
                val p = ui.progress
                if (p != null && p.total > 0) LinearProgressIndicator({ p.sent.toFloat() / p.total }, Modifier.fillMaxWidth().padding(top = 4.dp))
                else LinearProgressIndicator(Modifier.fillMaxWidth().padding(top = 4.dp))
            }
        }
    }
    ui.error?.let { e ->
        AlertDialog(onDismissRequest = { model.upload.dismiss() }, title = { Text("Chưa tải lên được") }, text = { Text(e) },
            confirmButton = { TextButton({ model.upload.dismiss() }) { Text("Đóng") } })
    }
    ui.result?.let { r ->
        val rep = r.report
        AlertDialog(onDismissRequest = { model.upload.dismiss() },
            title = { Text(if (rep.complete && !r.stale) "Đã tải lên Drive" else "Tải lên chưa trọn") },
            text = {
                Column(Modifier.heightIn(max = 360.dp).verticalScroll(rememberScrollState()), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                    Text(r.place, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                    Text("Đã tải ${rep.uploaded.size} file, ${rep.already.size} file đã có sẵn trên Drive.")
                    if (r.skipped > 0) Text(if (r.forms) "${r.skipped} đơn chưa đủ mã / thôn nên chưa tải." else "${r.skipped} hồ sơ chưa có seri nên chưa tải.", color = Orange)
                    if (rep.conflicts.isNotEmpty()) {
                        Text("${rep.conflicts.size} file trên Drive cùng tên nhưng khác nội dung (không ghi đè):", color = Orange, fontWeight = FontWeight.SemiBold)
                        rep.conflicts.forEach { Text(it, style = MaterialTheme.typography.bodySmall) }
                    }
                    if (rep.failed.isNotEmpty()) {
                        Text("${rep.failed.size} file lỗi:", color = Orange, fontWeight = FontWeight.SemiBold)
                        rep.failed.forEach { (p, m) -> Text("$p — $m", style = MaterialTheme.typography.bodySmall) }
                    }
                    if (r.stale) Text("Lô vừa thay đổi trong lúc tải: bấm tải lên lần nữa để đưa bản mới.", color = Orange)
                }
            },
            confirmButton = { TextButton({ model.upload.dismiss() }) { Text("Đóng") } })
    }
}

/** Chọn thư mục gốc trên Drive để tải lên: Drive của tôi / được chia sẻ, mở dần từng thư mục, hoặc dán liên kết. */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun DriveFolderScreen(model: AppModel, nav: Nav) {
    val scope = rememberCoroutineScope()
    val trail = remember { mutableStateListOf<Pair<String, String>>() }   // (id, tên) đang mở
    var list by remember { mutableStateOf<List<DriveFile>?>(null) }
    var error by remember { mutableStateOf<String?>(null) }
    var link by remember { mutableStateOf("") }
    val email by model.google.email.collectAsState()
    val current = trail.lastOrNull()
    LaunchedEffect(current) {
        list = null; error = null
        val c = current ?: return@LaunchedEffect
        runCatching { model.upload.folders(c.first) }.onSuccess { list = it }.onFailure { error = googleError(model, it) }
    }
    fun choose(id: String) = scope.launch {
        runCatching { model.upload.choose(id) }.onSuccess { model.say("Tải lên vào thư mục \"${it.name}\""); nav.pop() }.onFailure { error = googleError(model, it) }
    }
    Column(Modifier.fillMaxSize()) {
        CenterAlignedTopAppBar(title = { Text(current?.second ?: "Thư mục tải lên", style = MaterialTheme.typography.titleMedium, maxLines = 1) }, windowInsets = WindowInsets(0),
            colors = TopAppBarDefaults.centerAlignedTopAppBarColors(containerColor = MaterialTheme.colorScheme.background),
            navigationIcon = { IconButton({ if (trail.isNotEmpty()) trail.removeAt(trail.size - 1) else nav.pop() }) { Icon(Icons.AutoMirrored.Filled.ArrowBack, "Quay lại", tint = Accent) } })
        val folder = Icons.Outlined.Folder
        val blue = Color(0xFF34AADC)
        LazyColumn(Modifier.weight(1f)) {
            error?.let { item { IosSection { IosRow(it, icon = Icons.Filled.Error, iconTint = Orange, chevron = false) } } }
            if (current == null) {
                item {
                    IosSection(footer = listOfNotNull(email, model.upload.root()?.let { "đang dùng: ${it.name}" }).joinToString(" · ").ifEmpty { null }) {
                        IosRow("Drive của tôi", icon = folder, iconTint = blue, onClick = { trail.add("root" to "Drive của tôi") })
                        IosDivider(59.dp)
                        IosRow("Được chia sẻ với tôi", icon = folder, iconTint = blue, onClick = { trail.add(DriveUpload.SHARED to "Được chia sẻ với tôi") })
                    }
                }
                val recent = model.upload.recent()
                if (recent.isNotEmpty()) item {
                    IosSection("Gần đây") {
                        recent.forEachIndexed { i, r ->
                            if (i > 0) IosDivider(59.dp)
                            IosRow(r.name, icon = folder, iconTint = blue, chevron = false, onClick = { choose(r.id) })
                        }
                    }
                }
                item {
                    IosSection("Hoặc dán liên kết thư mục Drive", "Thư mục phải cho phép bạn thêm file.") {
                        androidx.compose.foundation.text.BasicTextField(link, { link = it }, Modifier.fillMaxWidth().padding(16.dp), singleLine = true,
                            textStyle = MaterialTheme.typography.bodyLarge.copy(color = MaterialTheme.colorScheme.onSurface),
                            cursorBrush = androidx.compose.ui.graphics.SolidColor(Accent),
                            decorationBox = { inner -> Box { if (link.isEmpty()) Text("https://drive.google.com/…", color = ios.tertiary); inner() } })
                        IosDivider()
                        IosRow("Dùng thư mục này", titleColor = if (link.isNotBlank()) Accent else ios.tertiary, chevron = false,
                            onClick = if (link.isNotBlank()) ({ DriveClient.folderId(link)?.let(::choose) ?: run { error = "Liên kết không phải thư mục Drive" } }) else null)
                    }
                }
            } else {
                if (list == null && error == null) item { IosSection { LoadingRow("Đang đọc thư mục…") } }
                if (list?.isEmpty() == true) item { IosSection { IosRow("Không có thư mục con", titleColor = ios.secondary, chevron = false) } }
                if (!list.isNullOrEmpty()) item {
                    IosSection {
                        list.orEmpty().forEachIndexed { i, f ->
                            if (i > 0) IosDivider(59.dp)
                            IosRow(f.name, icon = folder, iconTint = blue, onClick = { trail.add(f.id to f.name) })
                        }
                    }
                }
                // "Drive của tôi" và "Được chia sẻ với tôi" không chọn được làm thư mục gốc (như iPhone)
                if (current.first != "root" && current.first != DriveUpload.SHARED) item {
                    val kho = list.orEmpty().any { DriveUploader.key(it.name) == DriveUploader.KHO_INPUT }
                    IosSection(footer = if (kho) "Thư mục xã của kho Bá Nin: hồ sơ quét vào dau_vao/ho_so_quet/<thôn>/<seri>/, đơn vào dau_vao/bieu_mau_da_ky/<thôn>/<mã>/."
                        else "Ảnh lô tải lên thành <ngày>/<thôn>/ trong thư mục này.") {
                        IosRow("Chọn \"${current.second}\"", titleColor = Accent, chevron = false, onClick = { choose(current.first) })
                    }
                }
            }
            item { Spacer(Modifier.height(32.dp)) }
        }
    }
}

/** Mục Google Drive ở Cài đặt › Nâng cao: thư mục tải lên, Gmail, tên gói + SHA-1 để đăng ký app trong Google Cloud. */
@Composable
fun DriveSettingsCard(model: AppModel, nav: Nav) {
    val email by model.google.email.collectAsState()
    val open = rememberGoogleSignIn(model, GoogleAccount.WRITE) { nav.push(Screen.DriveFolder) }
    val context = rememberContext()
    val scope = rememberCoroutineScope()
    val sha1 = model.google.signingSha1
    IosSection("Google Drive") {
        IosRow("Thư mục tải lên", icon = Icons.Outlined.Folder, iconTint = Color(0xFF34AADC), value = model.upload.root()?.name ?: "Chưa chọn",
            subtitle = email ?: "Chưa đăng nhập Google", onClick = open)
        GoogleSignInError(model)
        if (email != null) {
            IosDivider(59.dp)
            IosRow("Đổi Gmail", titleColor = Accent, chevron = false, onClick = { scope.launch { model.google.signOut() } })
        }
        IosDivider(16.dp)
        IosRow("Tên gói", chevron = false, value = model.google.packageName)
        IosDivider(16.dp)
        IosRow("SHA-1", chevron = false, subtitle = sha1 ?: "Không đọc được")
        if (sha1 != null) {
            IosDivider(16.dp)
            IosRow("Chép SHA-1", titleColor = Accent, chevron = false, onClick = {
                (context.getSystemService(android.content.Context.CLIPBOARD_SERVICE) as android.content.ClipboardManager)
                    .setPrimaryClip(android.content.ClipData.newPlainText("SHA-1", sha1))
                model.say("Đã chép SHA-1")
            })
        }
    }
}
