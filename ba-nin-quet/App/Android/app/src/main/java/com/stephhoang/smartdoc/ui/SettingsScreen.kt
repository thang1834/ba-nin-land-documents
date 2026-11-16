package com.stephhoang.smartdoc.ui

import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Contrast
import androidx.compose.material.icons.filled.Check
import androidx.compose.material.icons.filled.Crop
import androidx.compose.material.icons.filled.Folder
import androidx.compose.material.icons.filled.Info
import androidx.compose.material.icons.filled.Place
import androidx.compose.material.icons.filled.Palette
import androidx.compose.material.icons.filled.Park
import androidx.compose.material.icons.filled.Tune
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.Icon
import androidx.compose.material3.Switch
import androidx.compose.material3.SwitchDefaults
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.unit.dp
import com.stephhoang.smartdoc.AppModel
import com.stephhoang.smartdoc.BuildConfig

/** Công tắc kiểu iOS: bật là xanh lá. */
@Composable
fun IosSwitch(checked: Boolean, onChange: (Boolean) -> Unit) =
    Switch(checked, onChange, colors = SwitchDefaults.colors(checkedTrackColor = Green, checkedThumbColor = Color.White,
        checkedBorderColor = Green, uncheckedThumbColor = Color.White, uncheckedTrackColor = ios.fill, uncheckedBorderColor = ios.fill))

/** Ô chọn một giá trị trong danh sách (như `Picker` dạng menu của iOS): giá trị bên phải, chạm mở menu. */
@Composable
fun <T> IosPickerRow(title: String, icon: androidx.compose.ui.graphics.vector.ImageVector, tint: Color, value: T, options: List<T>,
                     label: (T) -> String, onPick: (T) -> Unit) {
    var open by remember { mutableStateOf(false) }
    Box {
        IosRow(title, icon = icon, iconTint = tint, value = label(value), chevron = false, onClick = { open = true })
        DropdownMenu(open, { open = false }) {
            for (o in options) DropdownMenuItem({ Text(label(o)) }, { open = false; onPick(o) },
                trailingIcon = { if (o == value) Icon(androidx.compose.material.icons.Icons.Filled.Check, null, tint = Accent) })
        }
    }
}

/** Cài đặt như `SettingsView` của iPhone: các nhóm ô trắng, ô có biểu tượng màu, chú thích xám dưới nhóm. */
@Composable
fun SettingsScreen(model: AppModel, nav: Nav) {
    var crop by remember { mutableStateOf(model.cropOn) }
    val batches by model.batches.collectAsState()
    Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState())) {
        // người dùng thường chỉ thấy tài khoản, địa bàn, tuỳ chọn chụp, giao diện, bản app; phần kỹ thuật ở Nâng cao (16/11/2026)
        BaNinSettingsCard(model, nav)
        IosSection("Chụp", "Ảnh gốc luôn được giữ.") {
            IosRow("Cắt theo giấy", icon = Icons.Filled.Crop, iconTint = Color(0xFFAF52DE), chevron = false,
                trailing = { IosSwitch(crop) { crop = it; model.cropOn = it } })
        }
        // như "Cài đặt đơn" của iPhone (tab Cài đặt): địa bàn làm đơn, không lặp ở danh sách đơn
        val areas by model.forms.areas.collectAsState()
        val area = remember(areas) { model.forms.currentArea }
        // đã đăng nhập máy chủ: địa bàn làm đơn theo Địa bàn của Tài khoản, không hiện ô riêng
        val paired = model.banin.ui.collectAsState().value.settings.paired
        if (!paired) IosSection("Đơn") {
            IosRow("Địa bàn làm đơn", icon = Icons.Filled.Place, iconTint = if (area == null || area.communeCode.isBlank()) Color(0xFFFF9500) else Color(0xFF34C759),
                value = area?.title ?: "Chưa có", onClick = { nav.push(Screen.Locality) })
        }
        IosSection("Ứng dụng") {
            IosPickerRow("Chủ đề", if (Look.theme == AppThemeKind.CHRISTMAS) Icons.Filled.Park else Icons.Filled.Palette,
                if (Look.theme == AppThemeKind.CHRISTMAS) Green else Color(0xFF007AFF), Look.theme, AppThemeKind.entries, { it.title }) { Look.chooseTheme(it) }
            IosDivider(59.dp)
            IosPickerRow("Giao diện", Icons.Filled.Contrast, Color(0xFF5856D6), Look.appearance, Appearance.entries, { it.title }) { Look.chooseAppearance(it) }
        }
        IosSection("Lưu trữ") {
            IosRow("Trên máy này", icon = Icons.Filled.Folder, iconTint = Color(0xFFA2845E), chevron = false,
                value = "${batches.size} lô · ${batches.sumOf { it.cases.size }} hồ sơ")
        }
        IosSection {
            IosRow("Nâng cao", icon = Icons.Filled.Tune, iconTint = Color(0xFF8E8E93), onClick = { nav.push(Screen.AdvancedSettings) })
            IosDivider(59.dp)
            IosRow("Bá Nin Quét", icon = Icons.Filled.Info, iconTint = Color(0xFF8E8E93), chevron = false, value = BuildConfig.VERSION_NAME)
        }
        TabBarSpacer()
    }
}

/** Cài đặt › Nâng cao: thông tin kỹ thuật người dùng thường không cần — địa chỉ máy chủ, tên máy, đăng nhập bằng mã QR, Google Drive. */
@OptIn(androidx.compose.material3.ExperimentalMaterial3Api::class)
@Composable
fun AdvancedSettingsScreen(model: AppModel, nav: Nav) {
    val ui by model.banin.ui.collectAsState()
    val s = ui.settings
    Column(Modifier.fillMaxSize()) {
        androidx.compose.material3.CenterAlignedTopAppBar(title = { Text("Nâng cao", style = MaterialTheme.typography.titleMedium) },
            windowInsets = androidx.compose.foundation.layout.WindowInsets(0),
            colors = androidx.compose.material3.TopAppBarDefaults.topAppBarColors(containerColor = MaterialTheme.colorScheme.background),
            navigationIcon = { androidx.compose.material3.IconButton({ nav.pop() }) {
                androidx.compose.material3.Icon(Icons.AutoMirrored.Filled.ArrowBack, "Quay lại", tint = Accent) } })
        Column(Modifier.weight(1f).verticalScroll(rememberScrollState())) {
            IosSection("Máy chủ Bá Nin") {
                IosRow("Máy chủ", chevron = false, value = (s.baseUrl ?: BuildConfig.TRUNG_TAM_URL).removePrefix("https://"))
                if (s.deviceName.isNotBlank()) {
                    IosDivider(16.dp)
                    IosRow("Tên máy", chevron = false, value = s.deviceName)
                }
                IosDivider(16.dp)
                IosRow("Đăng nhập bằng mã QR / liên kết", titleColor = Accent, onClick = { nav.push(Screen.Pair) })
            }
            DriveSettingsCard(model, nav)
            Spacer(Modifier.height(32.dp))
        }
    }
}
