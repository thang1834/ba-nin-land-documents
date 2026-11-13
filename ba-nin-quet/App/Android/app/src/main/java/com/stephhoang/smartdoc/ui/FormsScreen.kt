package com.stephhoang.smartdoc.ui

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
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
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import com.stephhoang.smartdoc.AppModel
import com.stephhoang.smartdoc.CaptureTarget
import com.stephhoang.smartdoc.banin.BaNinProtocol
import com.stephhoang.smartdoc.core.DocumentKind
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch

private val PHOTO_NAMES = mapOf("truoc" to "Mặt trước", "sau" to "Mặt sau", "chu_ky" to "Chữ ký")

/**
 * Tab Đơn: CCCD hai mặt + chữ ký cho đơn đang mở trên trang Nhập đơn của máy tính (như trang điện thoại `?don=1` của Bá Nin),
 * và ký bù đơn đã lưu. Đơn đăng ký trên chính điện thoại làm ở giai đoạn 3.
 */
@Composable
fun FormsScreen(model: AppModel, nav: Nav) {
    val ui by model.banin.ui.collectAsState()
    if (!ui.settings.paired) {
        Column(Modifier.fillMaxSize().padding(24.dp), verticalArrangement = Arrangement.Center, horizontalAlignment = Alignment.CenterHorizontally) {
            Text("Đơn đăng ký đất đai", style = MaterialTheme.typography.titleLarge)
            Text("Chụp căn cước và ký cho đơn đang mở trên máy tính: ghép nối máy chủ Bá Nin trước. Làm đơn ngay trên điện thoại: giai đoạn 3.",
                color = MaterialTheme.colorScheme.onSurfaceVariant, modifier = Modifier.padding(vertical = 8.dp))
            Button({ nav.push(Screen.Pair) }) { Text("Ghép nối máy chủ") }
        }
        return
    }
    val scope = rememberCoroutineScope()
    var session by remember { mutableStateOf<BaNinProtocol.FormSession?>(null) }
    var error by remember { mutableStateOf<String?>(null) }
    var late by remember { mutableStateOf<List<BaNinProtocol.LateSign>?>(null) }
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
    Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
        Text("Đơn trên máy tính", style = MaterialTheme.typography.headlineSmall)
        error?.let { Text(it, color = Orange) }
        val s = session
        Card(Modifier.fillMaxWidth()) {
            Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                if (s?.id == null) {
                    Text("Chưa có đơn nào đang mở trên trang Nhập đơn đăng ký của máy tính.", color = MaterialTheme.colorScheme.onSurfaceVariant)
                } else {
                    Text(listOf(s.fullName, s.idNumber).filter { it.isNotEmpty() }.joinToString(" · ").ifEmpty { "Đơn mới — chưa đọc được họ tên" },
                        fontWeight = FontWeight.SemiBold)
                    for ((type, label) in PHOTO_NAMES) {
                        val got = s.photos[type]
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            Column(Modifier.weight(1f)) {
                                Text(label)
                                val note = when {
                                    got == null -> "chưa có"
                                    type != "chu_ky" && !got.first -> "Nên chụp lại — không thấy viền thẻ" + got.second.joinToString("") { ", $it" }
                                    got.second.isNotEmpty() -> "Nên chụp lại — " + got.second.joinToString(", ")
                                    else -> "Đạt"
                                }
                                Text(note, style = MaterialTheme.typography.bodySmall, color = if (note == "Đạt") Green else if (got == null) MaterialTheme.colorScheme.onSurfaceVariant else Orange)
                            }
                            if (type == "chu_ky") OutlinedButton({ nav.push(Screen.Sign("don:${s.id}")) }) { Text(if (got == null) "Ký" else "Ký lại") }
                            else OutlinedButton({ nav.push(Screen.Camera(CaptureTarget(null, null, DocumentKind.GT), raw = "don:${s.id}:$type")) }) {
                                Text(if (got == null) "Chụp" else "Chụp lại")
                            }
                        }
                    }
                }
            }
        }
        Text("Ký bù đơn đã lưu", style = MaterialTheme.typography.titleMedium)
        Card(Modifier.fillMaxWidth()) {
            Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                val l = late
                if (l == null) OutlinedButton({ scope.launch { runCatching { model.banin.lateSignList() }.onSuccess { late = it }.onFailure { model.say(it.message) } } }) {
                    Text("Xem đơn chưa ký")
                } else if (l.isEmpty()) Text("Không có đơn nào chờ ký bù.", color = MaterialTheme.colorScheme.onSurfaceVariant)
                else l.forEach { d ->
                    Row(Modifier.fillMaxWidth().clickable { nav.push(Screen.Sign("kybu:${d.id}")) }.padding(vertical = 6.dp)) {
                        Column(Modifier.weight(1f)) {
                            Text(d.name.ifEmpty { "(chưa có tên)" }, fontWeight = FontWeight.Medium)
                            Text("${d.code} · ${d.village} · ${d.parcels} thửa · ${d.day}", style = MaterialTheme.typography.bodySmall)
                        }
                        Text("Ký", color = Accent)
                    }
                }
            }
        }
        Text("Làm đơn đăng ký ngay trên điện thoại (mẫu đơn, nhiều thửa, xuất PDF) có ở giai đoạn 3.", style = MaterialTheme.typography.bodySmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant)
    }
}
