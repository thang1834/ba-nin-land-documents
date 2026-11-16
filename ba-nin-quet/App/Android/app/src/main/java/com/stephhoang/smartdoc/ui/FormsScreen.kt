package com.stephhoang.smartdoc.ui

import androidx.compose.material3.CenterAlignedTopAppBar
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.filled.CheckCircle
import androidx.compose.material.icons.filled.Error
import androidx.compose.material.icons.outlined.Badge
import androidx.compose.material.icons.outlined.CreditCard
import androidx.compose.material.icons.outlined.Draw
import androidx.compose.material.icons.outlined.Inbox
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TopAppBarDefaults
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import com.stephhoang.smartdoc.AppModel
import com.stephhoang.smartdoc.CaptureTarget
import com.stephhoang.smartdoc.banin.BaNinProtocol
import com.stephhoang.smartdoc.core.DocumentKind
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch

private val PHOTO_NAMES = mapOf("truoc" to "Mặt trước", "sau" to "Mặt sau", "chu_ky" to "Chữ ký")

/**
 * Đơn trên máy tính (Bá Nin): CCCD hai mặt + chữ ký cho đơn đang mở trên trang Nhập đơn của máy tính (như trang điện thoại
 * `?don=1` của Bá Nin), và ký bù đơn đã lưu. Nhóm ô kiểu iOS: đơn đang mở (ba dòng ảnh, dòng màu nhấn để chụp / ký), ký bù.
 */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun RemoteFormScreen(model: AppModel, nav: Nav) {
    val ui by model.banin.ui.collectAsState()
    Column(Modifier.fillMaxSize()) {
        CenterAlignedTopAppBar(title = { Text("Đơn trên máy tính", style = MaterialTheme.typography.titleMedium) }, windowInsets = WindowInsets(0),
            colors = TopAppBarDefaults.centerAlignedTopAppBarColors(containerColor = MaterialTheme.colorScheme.background),
            navigationIcon = { IconButton({ nav.pop() }) { Icon(Icons.AutoMirrored.Filled.ArrowBack, "Quay lại", tint = Accent) } })
        if (!ui.settings.paired) {
            IosEmpty(Icons.Outlined.Inbox, "Chưa đăng nhập máy chủ", "Chụp căn cước và ký cho đơn đang mở trên máy tính: đăng nhập máy chủ Bá Nin trước.")
            IosSection { IosRow("Đăng nhập máy chủ", titleColor = Accent, chevron = false, onClick = { nav.push(Screen.Pair) }) }
            return@Column
        }
        RemoteFormContent(model, nav)
    }
}

@Composable
private fun RemoteFormContent(model: AppModel, nav: Nav) {
    val scope = rememberCoroutineScope()
    var session by remember { mutableStateOf<BaNinProtocol.FormSession?>(null) }
    var error by remember { mutableStateOf<String?>(null) }
    var late by remember { mutableStateOf<List<BaNinProtocol.LateSign>?>(null) }
    var loadingLate by remember { mutableStateOf(false) }
    var lastId by remember { mutableStateOf<String?>(null) }
    // Hỏi đơn đang mở mỗi 2 giây như trang điện thoại; đơn đổi (máy tính mở đơn người kế) thì báo.
    LaunchedEffect(Unit) {
        while (true) {
            runCatching { model.banin.formSession() }
                .onSuccess { s ->
                    if (s.id != null && lastId != null && s.id != lastId) model.say("Máy tính đã mở đơn mới — chụp căn cước người kế tiếp")
                    lastId = s.id; session = s; error = null
                }
                .onFailure { error = it.message }
            delay(2000)
        }
    }
    Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState())) {
        val s = session
        // mất kết nối: nhóm báo lỗi đầu màn, vẫn giữ đơn vừa thấy bên dưới
        error?.let { e -> IosSection { IosRow(e, icon = Icons.Filled.Error, iconTint = Orange, chevron = false) } }
        if (s == null && error == null) IosSection {
            IosRow("Đang hỏi máy tính…", chevron = false, trailing = { CircularProgressIndicator(Modifier.size(20.dp), strokeWidth = 2.dp) })
        } else if (s != null) {
            if (s.id == null) IosSection("Đơn đang mở", "Mở một đơn ở trang Nhập đơn đăng ký trên máy tính; màn này tự thấy sau vài giây.") {
                IosRow("Chưa có đơn nào đang mở", titleColor = ios.secondary, chevron = false)
            } else IosSection("Đơn đang mở", "Chụp xong máy chủ tự cắt thẻ, đọc mã QR; ảnh chưa đạt thì dòng cam nói lý do.") {
                IosRow(listOf(s.fullName, s.idNumber).filter { it.isNotEmpty() }.joinToString(" · ").ifEmpty { "Đơn mới — chưa đọc được họ tên" }, chevron = false)
                for ((type, label) in PHOTO_NAMES) {
                    IosDivider(59.dp)
                    val got = s.photos[type]
                    val note = when {
                        got == null -> "Chưa có"
                        type != "chu_ky" && !got.first -> "Nên chụp lại — không thấy viền thẻ" + got.second.joinToString("") { ", $it" }
                        got.second.isNotEmpty() -> "Nên chụp lại — " + got.second.joinToString(", ")
                        else -> "Đạt"
                    }
                    val icon = when (type) { "truoc" -> Icons.Outlined.Badge; "sau" -> Icons.Outlined.CreditCard; else -> Icons.Outlined.Draw }
                    val tint = if (note == "Đạt") Green else if (got == null) ios.secondary else Orange
                    IosRow(label, subtitle = note, icon = if (note == "Đạt") Icons.Filled.CheckCircle else icon, iconTint = tint, chevron = false,
                        value = if (type == "chu_ky") (if (got == null) "Ký" else "Ký lại") else (if (got == null) "Chụp" else "Chụp lại"),
                        onClick = {
                            if (type == "chu_ky") nav.push(Screen.Sign("don:${s.id}"))
                            else nav.push(Screen.Camera(CaptureTarget(null, null, DocumentKind.GT), raw = "don:${s.id}:$type"))
                        })
                }
            }
        }
        val l = late
        IosSection("Ký bù đơn đã lưu", if (l != null && l.isEmpty()) "Không có đơn nào chờ ký bù." else null) {
            if (l == null) IosRow(if (loadingLate) "Đang tải…" else "Xem đơn chưa ký", titleColor = if (loadingLate) ios.secondary else Accent, chevron = false,
                trailing = if (loadingLate) ({ CircularProgressIndicator(Modifier.size(20.dp), strokeWidth = 2.dp) }) else null,
                onClick = if (loadingLate) null else ({
                    loadingLate = true
                    scope.launch {
                        runCatching { model.banin.lateSignList() }.onSuccess { late = it }.onFailure { model.say(it.message) }
                        loadingLate = false
                    }
                }))
            else if (l.isEmpty()) IosRow("Đã ký đủ", icon = Icons.Filled.CheckCircle, iconTint = Green, chevron = false)
            else l.forEachIndexed { i, d ->
                if (i > 0) IosDivider()
                IosRow(d.name.ifEmpty { "(chưa có tên)" }, subtitle = "${d.code} · ${d.village} · ${d.parcels} thửa · ${d.day}", value = "Ký",
                    onClick = { nav.push(Screen.Sign("kybu:${d.id}")) })
            }
        }
        Spacer(Modifier.height(32.dp))
    }
}
