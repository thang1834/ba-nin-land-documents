package com.stephhoang.smartdoc.ui

import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Card
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import com.stephhoang.smartdoc.AppModel
import com.stephhoang.smartdoc.BuildConfig

@Composable
fun SettingsScreen(model: AppModel, nav: Nav) {
    var crop by remember { mutableStateOf(model.cropOn) }
    val batches by model.batches.collectAsState()
    Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(16.dp)) {
        Text("Cài đặt", style = MaterialTheme.typography.headlineSmall)
        Gap()
        Text("Chụp", style = MaterialTheme.typography.titleMedium)
        Card(Modifier.fillMaxWidth().padding(top = 8.dp)) {
            Row(Modifier.padding(16.dp), verticalAlignment = Alignment.CenterVertically) {
                Column(Modifier.weight(1f)) {
                    Text("Cắt theo giấy")
                    Text("GCN cắt và nắn theo mép tờ giấy, GT cắt theo thẻ. Ảnh gốc luôn được giữ, đổi lại được ở từng trang.",
                        style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                }
                Switch(crop, { crop = it; model.cropOn = it })
            }
        }
        Gap(20)
        Text("Máy chủ tiếp nhận Bá Nin", style = MaterialTheme.typography.titleMedium)
        BaNinSettingsCard(model, nav)
        Gap(20)
        Text("Google Drive", style = MaterialTheme.typography.titleMedium)
        DriveSettingsCard(model, nav)
        Gap(20)
        Text("Lưu trữ", style = MaterialTheme.typography.titleMedium)
        Card(Modifier.fillMaxWidth().padding(top = 8.dp)) {
            Column(Modifier.padding(16.dp)) {
                Text("${batches.size} lô · ${batches.sumOf { it.cases.size }} hồ sơ trên máy này")
                Text("Máy Windows lấy lô từ Drive bằng nút Nhập dữ liệu cũ (Google Drive cho máy tính).",
                    style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
            }
        }
        Gap(20)
        Text("Giới thiệu", style = MaterialTheme.typography.titleMedium)
        Card(Modifier.fillMaxWidth().padding(top = 8.dp)) {
            Column(Modifier.padding(16.dp)) {
                Text("Bá Nin Quét cho Android ${BuildConfig.VERSION_NAME}")
                Text("Bản chuyển của app iPhone Bá Nin Quét. Mọi xử lý ảnh và đọc số seri chạy trên máy.",
                    style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
            }
        }
    }
}
