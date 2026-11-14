package com.stephhoang.smartdoc.ui

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.automirrored.filled.KeyboardArrowRight
import androidx.compose.material.icons.outlined.CloudDone
import androidx.compose.material.icons.outlined.CloudUpload
import androidx.compose.material.icons.outlined.Folder
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.FilterChip
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBar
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
                    Text("File đưa vào thư mục <ngày>/<thôn> trên Drive.", style = MaterialTheme.typography.bodySmall)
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
                    if (r.skipped > 0) Text("${r.skipped} hồ sơ chưa có seri nên chưa tải.", color = Orange)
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
        TopAppBar(title = { Text(current?.second ?: "Thư mục Drive để tải lên", maxLines = 1) }, windowInsets = WindowInsets(0),
            navigationIcon = { IconButton({ if (trail.isNotEmpty()) trail.removeAt(trail.size - 1) else nav.pop() }) { Icon(Icons.AutoMirrored.Filled.ArrowBack, "Quay lại") } })
        LazyColumn(Modifier.weight(1f), contentPadding = PaddingValues(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            error?.let { item { Text(it, color = Orange) } }
            if (current == null) {
                item {
                    Text(listOfNotNull(email, model.upload.root()?.let { "đang dùng: ${it.name}" }).joinToString(" · "),
                        style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                }
                item { FolderRow("Drive của tôi") { trail.add("root" to "Drive của tôi") } }
                item { FolderRow("Được chia sẻ với tôi") { trail.add(DriveUpload.SHARED to "Được chia sẻ với tôi") } }
                val recent = model.upload.recent()
                if (recent.isNotEmpty()) item { Text("Gần đây", style = MaterialTheme.typography.titleSmall, modifier = Modifier.padding(top = 8.dp)) }
                items(recent, key = { "r" + it.id }) { r -> FolderRow(r.name) { choose(r.id) } }
                item {
                    OutlinedTextField(link, { link = it }, Modifier.fillMaxWidth().padding(top = 8.dp), singleLine = true,
                        label = { Text("Hoặc dán liên kết thư mục Drive") })
                    Button({ DriveClient.folderId(link)?.let(::choose) ?: run { error = "Liên kết không phải thư mục Drive" } },
                        enabled = link.isNotBlank(), modifier = Modifier.padding(top = 6.dp)) { Text("Dùng thư mục này") }
                }
            } else {
                if (list == null && error == null) item { Text("Đang đọc thư mục…") }
                if (list?.isEmpty() == true) item { Text("Không có thư mục con", color = MaterialTheme.colorScheme.onSurfaceVariant) }
                items(list.orEmpty(), key = { it.id }) { f -> FolderRow(f.name) { trail.add(f.id to f.name) } }
            }
        }
        // "Drive của tôi" và "Được chia sẻ với tôi" không chọn được làm thư mục gốc (như iPhone)
        if (current != null && current.first != "root" && current.first != DriveUpload.SHARED)
            Button({ choose(current.first) }, Modifier.fillMaxWidth().padding(16.dp)) { Text("Chọn \"${current.second}\"") }
    }
}

@Composable
private fun FolderRow(name: String, onClick: () -> Unit) {
    Card(Modifier.fillMaxWidth().clickable(onClick = onClick)) {
        Row(Modifier.padding(14.dp), verticalAlignment = Alignment.CenterVertically) {
            Icon(Icons.Outlined.Folder, null)
            Text(name, Modifier.weight(1f).padding(start = 12.dp))
            Icon(Icons.AutoMirrored.Filled.KeyboardArrowRight, null)
        }
    }
}

/** Mục Google Drive ở Cài đặt: Gmail, thư mục tải lên. */
@Composable
fun DriveSettingsCard(model: AppModel, nav: Nav) {
    val email by model.google.email.collectAsState()
    val open = rememberGoogleSignIn(model, GoogleAccount.WRITE) { nav.push(Screen.DriveFolder) }
    val context = rememberContext()
    val scope = rememberCoroutineScope()
    Card(Modifier.fillMaxWidth().padding(top = 8.dp)) {
        Row(Modifier.clickable(onClick = open).padding(16.dp), verticalAlignment = Alignment.CenterVertically) {
            Column(Modifier.weight(1f)) {
                Text("Thư mục tải lên: ${model.upload.root()?.name ?: "chưa chọn"}")
                Text(listOfNotNull(email, "Mỗi lô bấm nút đám mây để tải PDF lên <thư mục>/<ngày>/<thôn>/").joinToString(" · "),
                    style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                GoogleSignInError(model)
                if (email != null) TextButton({ scope.launch { model.google.signOut() } }) { Text("Đổi Gmail") }
            }
            Icon(Icons.AutoMirrored.Filled.KeyboardArrowRight, null)
        }
        // cặp phải đăng ký thành OAuth client loại Android trong Google Cloud của kho (đúng bản đang cài: debug hay phát hành)
        val sha1 = model.google.signingSha1
        Column(Modifier.padding(start = 16.dp, end = 16.dp, bottom = 12.dp)) {
            Text("Đăng ký app trong Google Cloud (OAuth client loại Android):", style = MaterialTheme.typography.labelMedium)
            Text("Tên gói: ${model.google.packageName}", style = MaterialTheme.typography.bodySmall)
            Text("SHA-1: ${sha1 ?: "không đọc được"}", style = MaterialTheme.typography.bodySmall)
            if (sha1 != null) TextButton({
                (context.getSystemService(android.content.Context.CLIPBOARD_SERVICE) as android.content.ClipboardManager)
                    .setPrimaryClip(android.content.ClipData.newPlainText("SHA-1", sha1))
                model.say("Đã chép SHA-1")
            }) { Text("Chép SHA-1") }
        }
    }
}
