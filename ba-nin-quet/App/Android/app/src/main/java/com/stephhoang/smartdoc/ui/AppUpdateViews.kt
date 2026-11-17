package com.stephhoang.smartdoc.ui

import android.content.Intent
import android.net.Uri
import android.provider.Settings
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Info
import androidx.compose.material.icons.filled.Refresh
import androidx.compose.material.icons.filled.SystemUpdate
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import com.stephhoang.smartdoc.AppModel
import com.stephhoang.smartdoc.BuildConfig
import com.stephhoang.smartdoc.banin.AppUpdate
import com.stephhoang.smartdoc.banin.AppUpdateService

/** Các ô bản app ở cuối Cài đặt: bản đang chạy, Kiểm tra bản mới, và ô Có bản mới (mở hộp cập nhật) khi máy chủ phát bản mới hơn. */
@Composable
fun AppUpdateRows(model: AppModel) {
    val u by model.updates.ui.collectAsState()
    IosRow("Bá Nin Quét", icon = Icons.Filled.Info, iconTint = Color(0xFF8E8E93), chevron = false, value = BuildConfig.VERSION_NAME)
    IosDivider(59.dp)
    IosRow("Kiểm tra bản mới", icon = Icons.Filled.Refresh, iconTint = Color(0xFF007AFF), chevron = false, subtitle = u.note.ifEmpty { null },
        onClick = { model.updates.check(manual = true) },
        trailing = { if (u.checking) CircularProgressIndicator(Modifier.size(18.dp), strokeWidth = 2.dp) })
    u.release?.let { r ->
        IosDivider(59.dp)
        IosRow("Có bản mới: ${r.version}", icon = Icons.Filled.SystemUpdate, iconTint = Green, titleColor = Accent,
            subtitle = u.downloaded?.let { "Đang tải ${progressText(it, r.size)}" } ?: r.size?.let(AppUpdate::sizeText),
            onClick = { model.updates.showPrompt(true) })
    }
}

private fun progressText(done: Long, total: Long?) =
    if (total == null) AppUpdate.sizeText(done) else "${AppUpdate.sizeText(done).removeSuffix(" MB")} / ${AppUpdate.sizeText(total)}"

/**
 * Hộp "Có bản mới": số bản, cỡ, ghi chú phát hành (khi máy chủ có); bấm Cập nhật mới tải; tải xong mở trình cài của Android. Android chưa cho app cài ứng dụng thì dẫn
 * sang màn "Cài ứng dụng không rõ nguồn" của máy, quay lại thì cài tiếp.
 */
@Composable
fun AppUpdateDialog(model: AppModel) {
    val u by model.updates.ui.collectAsState()
    val r = u.release
    val done = u.downloaded          // chốt giá trị của lượt vẽ này: thanh tiến độ đọc lại lambda sau khi tải xong (downloaded về null)
    val context = LocalContext.current
    var askSource by remember { mutableStateOf(false) }

    fun openInstaller() {
        val apk = model.updates.ui.value.apk ?: return
        model.updates.installerOpened()
        if (!context.packageManager.canRequestPackageInstalls()) { askSource = true; return }
        askSource = false
        runCatching { context.startActivity(AppUpdateService.installIntent(context, apk)) }
            .onFailure { model.updates.fail("Không mở được trình cài của Android — bấm Cài đặt lại") }
    }
    val sourceSettings = rememberLauncherForActivityResult(ActivityResultContracts.StartActivityForResult()) {
        if (context.packageManager.canRequestPackageInstalls()) openInstaller()
    }
    // vừa tải xong theo lần bấm Cập nhật (hộp còn mở): mở trình cài luôn, Android hỏi lại trước khi cài
    LaunchedEffect(u.openInstaller, u.prompt) { if (u.openInstaller && u.prompt) openInstaller() }
    if (r == null || !u.prompt) return

    AlertDialog(onDismissRequest = { model.updates.showPrompt(false) },
        title = { Text("Có bản mới: Bá Nin Quét ${r.version}") },
        text = {
            Column {
                when {
                    askSource -> Text("Android chưa cho Bá Nin Quét cài ứng dụng. Bấm Mở cài đặt, bật \"Cho phép từ nguồn này\", rồi quay lại app.")
                    done != null -> {
                        Text("Đang tải ${progressText(done, r.size)}")
                        val total = r.size
                        if (total != null) LinearProgressIndicator({ (done.toFloat() / total).coerceIn(0f, 1f) }, Modifier.fillMaxWidth().padding(top = 12.dp))
                        else LinearProgressIndicator(Modifier.fillMaxWidth().padding(top = 12.dp))
                    }
                    u.apk != null -> Text("Đã tải xong bản ${r.version}. Bấm Cài đặt, Android sẽ hỏi lại trước khi cài; hồ sơ trên máy giữ nguyên.")
                    else -> Text("Đang dùng bản ${BuildConfig.VERSION_NAME}." + (r.size?.let { " Bản mới nặng ${AppUpdate.sizeText(it)}." } ?: "") +
                        " Bấm Cập nhật để tải về rồi cài; hồ sơ trên máy giữ nguyên.")
                }
                // ghi chú phát hành (máy chủ cũ không trả thì không có dòng này)
                if (r.notes.isNotEmpty() && !askSource) Text(r.notes, modifier = Modifier.padding(top = 10.dp))
                u.error?.let { Text(it, color = Orange, modifier = Modifier.padding(top = 10.dp)) }
            }
        },
        confirmButton = {
            when {
                askSource -> TextButton({
                    runCatching { sourceSettings.launch(Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES, Uri.parse("package:${context.packageName}"))) }
                        .onFailure { model.updates.fail("Không mở được cài đặt của máy — vào Cài đặt › Ứng dụng › Bá Nin Quét › Cài ứng dụng không rõ nguồn") }
                }) { Text("Mở cài đặt") }
                done != null -> {}
                u.apk != null -> TextButton({ openInstaller() }) { Text("Cài đặt") }
                else -> TextButton({ model.updates.download() }) { Text("Cập nhật") }
            }
        },
        dismissButton = { TextButton({ model.updates.showPrompt(false) }) { Text(if (done != null) "Ẩn" else "Để sau") } })
}
