package com.stephhoang.smartdoc.ui

import androidx.activity.enableEdgeToEdge

import android.graphics.Bitmap
import android.util.LruCache
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.material3.Icon
import androidx.compose.material3.Shapes
import androidx.compose.material3.Typography
import androidx.compose.material.icons.filled.Cancel
import androidx.compose.material.icons.filled.Search
import androidx.compose.material.icons.automirrored.filled.KeyboardArrowRight
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.runtime.staticCompositionLocalOf
import androidx.compose.ui.graphics.drawscope.rotate
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.layout.onSizeChanged
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.produceState
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.stephhoang.smartdoc.media.Images
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import java.io.File

// ---- Giao diện như app iPhone (SwiftUI): nền nhóm xám nhạt, ô trắng bo 10, màu nhấn theo chủ đề (Giáng sinh đỏ Noel / xanh iOS)

/** Màu nhấn đang dùng (đổi theo chủ đề); các màn cũ dùng `Accent` thay `MaterialTheme.colorScheme.primary`. */
val Accent: Color @Composable get() = MaterialTheme.colorScheme.primary
val Green = Color(0xFF34C759)
val Amber = Color(0xFFFFCC00)
val Orange = Color(0xFFFF9500)
val IosRed = Color(0xFFFF3B30)

/** Chủ đề màu như `AppTheme` của iPhone: Giáng sinh (mặc định) hay Mặc định; giao diện Theo máy / Sáng / Tối. */
enum class AppThemeKind(val raw: String, val title: String) {
    CHRISTMAS("christmas", "Giáng sinh"), STANDARD("standard", "Mặc định");
    val snows get() = this == CHRISTMAS
    fun accent(dark: Boolean) = when (this) {
        CHRISTMAS -> if (dark) Color(0xFFF54D54) else Color(0xFFCC1A2B)
        STANDARD -> if (dark) Color(0xFF0A84FF) else Color(0xFF007AFF)
    }
    companion object { fun of(raw: String?) = entries.firstOrNull { it.raw == raw } ?: CHRISTMAS }
}

enum class Appearance(val raw: String, val title: String) {
    SYSTEM("system", "Theo máy"), LIGHT("light", "Sáng"), DARK("dark", "Tối");
    companion object { fun of(raw: String?) = entries.firstOrNull { it.raw == raw } ?: SYSTEM }
}

/** Lựa chọn giao diện, lưu trong SharedPreferences "giao_dien"; đổi là cả app vẽ lại. */
object Look {
    private var prefs: android.content.SharedPreferences? = null
    var theme by mutableStateOf(AppThemeKind.CHRISTMAS); private set
    var appearance by mutableStateOf(Appearance.SYSTEM); private set
    fun load(context: android.content.Context) {
        val p = context.getSharedPreferences("giao_dien", android.content.Context.MODE_PRIVATE)
        prefs = p
        theme = AppThemeKind.of(p.getString("theme", null))
        appearance = Appearance.of(p.getString("appearance", null))
    }
    fun chooseTheme(t: AppThemeKind) { theme = t; prefs?.edit()?.putString("theme", t.raw)?.apply() }
    fun chooseAppearance(a: Appearance) { appearance = a; prefs?.edit()?.putString("appearance", a.raw)?.apply() }
    /** Màn nền đen (camera, xem trang, ghép nối khi đang quét): thanh hệ thống chữ sáng dù app đang sáng. */
    var darkScreens by mutableStateOf(0)
    /** Tăng để áp lại kiểu thanh hệ thống (màn ký ẩn thanh và xoay ngang làm mất kiểu đã đặt). */
    var barsRefresh by mutableStateOf(0)
}

/** Đặt cho màn nền đen: khi màn đang mở, biểu tượng thanh trạng thái / thanh điều hướng sáng màu. */
@Composable
fun DarkSystemBars() {
    androidx.compose.runtime.DisposableEffect(Unit) {
        Look.darkScreens++
        onDispose { Look.darkScreens-- }
    }
}

/** Màu kiểu iOS ngoài bảng màu Material: nền nhóm, ô, đường kẻ, ô tìm, chữ phụ. */
data class IosColors(val grouped: Color, val cell: Color, val separator: Color, val fill: Color, val secondary: Color, val tertiary: Color, val dark: Boolean)

val LocalIos = staticCompositionLocalOf {
    IosColors(Color(0xFFF2F2F7), Color.White, Color(0x4A3C3C43), Color(0x1F767680), Color(0x993C3C43), Color(0x4D3C3C43), false)
}
val ios: IosColors @Composable get() = LocalIos.current

@Composable
fun SmartDocTheme(content: @Composable () -> Unit) {
    val dark = when (Look.appearance) { Appearance.SYSTEM -> isSystemInDarkTheme(); Appearance.LIGHT -> false; Appearance.DARK -> true }
    val accent = Look.theme.accent(dark)
    val c = if (dark) IosColors(Color.Black, Color(0xFF1C1C1E), Color(0xA6545458), Color(0x3D767680), Color(0x99EBEBF5), Color(0x4DEBEBF5), true)
    else IosColors(Color(0xFFF2F2F7), Color.White, Color(0x4A3C3C43), Color(0x1F767680), Color(0x993C3C43), Color(0x4D3C3C43), false)
    val label = if (dark) Color.White else Color.Black
    val tintBg = accent.copy(alpha = if (dark) 0.28f else 0.14f)
    val base = if (dark) darkColorScheme() else lightColorScheme()
    val scheme = base.copy(
        primary = accent, onPrimary = Color.White, primaryContainer = tintBg, onPrimaryContainer = accent,
        secondary = accent, onSecondary = Color.White, secondaryContainer = tintBg, onSecondaryContainer = accent,
        tertiary = accent, background = c.grouped, onBackground = label, surface = c.grouped, onSurface = label,
        surfaceVariant = c.fill, onSurfaceVariant = c.secondary,
        surfaceContainerLowest = c.cell, surfaceContainerLow = c.cell, surfaceContainer = c.cell,
        surfaceContainerHigh = c.cell, surfaceContainerHighest = c.cell, surfaceBright = c.cell,
        outline = c.tertiary, outlineVariant = c.separator, error = IosRed,
    )
    // cỡ chữ kiểu iOS: tiêu đề hàng 17 đậm vừa, thân 17, phụ 15, chú thích 13
    val t = Typography()
    val type = t.copy(
        headlineSmall = t.headlineSmall.copy(fontSize = 28.sp, fontWeight = FontWeight.Bold),
        titleLarge = t.titleLarge.copy(fontSize = 20.sp, fontWeight = FontWeight.SemiBold),
        titleMedium = t.titleMedium.copy(fontSize = 17.sp, fontWeight = FontWeight.SemiBold, letterSpacing = 0.sp),
        titleSmall = t.titleSmall.copy(fontSize = 15.sp, fontWeight = FontWeight.SemiBold),
        bodyLarge = t.bodyLarge.copy(fontSize = 17.sp, letterSpacing = 0.sp),
        bodyMedium = t.bodyMedium.copy(fontSize = 15.sp, letterSpacing = 0.sp),
        bodySmall = t.bodySmall.copy(fontSize = 13.sp, letterSpacing = 0.sp),
        labelLarge = t.labelLarge.copy(fontSize = 15.sp, fontWeight = FontWeight.SemiBold, letterSpacing = 0.sp),
    )
    val shapes = Shapes(extraSmall = RoundedCornerShape(6.dp), small = RoundedCornerShape(8.dp), medium = RoundedCornerShape(10.dp),
        large = RoundedCornerShape(14.dp), extraLarge = RoundedCornerShape(20.dp))
    // Thanh trạng thái / thanh điều hướng theo giao diện của app (không theo máy) như iPhone: app tối thì biểu tượng sáng,
    // thanh điều hướng cùng màu nền app. Màn nền đen (camera, xem trang) luôn sáng chữ.
    val barsDark = dark || Look.darkScreens > 0
    val view = androidx.compose.ui.platform.LocalView.current
    if (!view.isInEditMode) androidx.compose.runtime.LaunchedEffect(barsDark, Look.barsRefresh) {
        val activity = view.context as? androidx.activity.ComponentActivity ?: return@LaunchedEffect
        val clear = android.graphics.Color.TRANSPARENT
        activity.enableEdgeToEdge(
            statusBarStyle = if (barsDark) androidx.activity.SystemBarStyle.dark(clear) else androidx.activity.SystemBarStyle.light(clear, clear),
            navigationBarStyle = if (barsDark) androidx.activity.SystemBarStyle.dark(android.graphics.Color.BLACK)
            else androidx.activity.SystemBarStyle.light(0xFFF2F2F7.toInt(), android.graphics.Color.BLACK))
    }
    CompositionLocalProvider(LocalIos provides c) {
        MaterialTheme(colorScheme = scheme, typography = type, shapes = shapes, content = content)
    }
}

// ---- Thành phần kiểu iOS

/** Một nhóm như `List(.insetGrouped)` của iOS: tiêu đề nhỏ, khối ô trắng bo 10, chú thích dưới. */
@Composable
fun IosSection(header: String? = null, footer: String? = null, modifier: Modifier = Modifier, footerColor: Color? = null,
               headerTrailing: (@Composable androidx.compose.foundation.layout.RowScope.() -> Unit)? = null,
               prominent: Boolean = false,
               content: @Composable ColumnScope.() -> Unit) {
    // prominent: tiêu đề lớn đậm màu chữ chính như `.headerProminence(.increased)` của iOS (các mục của màn đơn)
    val headerStyle = if (prominent) MaterialTheme.typography.titleLarge else MaterialTheme.typography.bodySmall
    val headerColor = if (prominent) MaterialTheme.colorScheme.onSurface else ios.secondary
    Column(modifier.fillMaxWidth().padding(horizontal = 16.dp)) {
        if (header != null && headerTrailing != null) {
            Row(Modifier.fillMaxWidth().padding(start = if (prominent) 4.dp else 16.dp, top = 8.dp), verticalAlignment = Alignment.CenterVertically) {
                Text(header, style = headerStyle, color = headerColor, modifier = Modifier.weight(1f))
                headerTrailing()
            }
        } else header?.let {
            Text(it, style = headerStyle, color = headerColor,
                modifier = Modifier.padding(start = if (prominent) 4.dp else 16.dp, end = 16.dp, top = if (prominent) 22.dp else 18.dp, bottom = 7.dp))
        } ?: Spacer(Modifier.height(18.dp))
        Column(Modifier.fillMaxWidth().clip(RoundedCornerShape(10.dp)).background(ios.cell), content = content)
        footer?.let {
            Text(it, style = MaterialTheme.typography.bodySmall, color = footerColor ?: ios.secondary,
                modifier = Modifier.padding(start = 16.dp, end = 16.dp, top = 7.dp))
        }
    }
}

/** Đường kẻ giữa hai ô trong một nhóm, thụt theo chữ như iOS. */
@Composable
fun IosDivider(start: androidx.compose.ui.unit.Dp = 16.dp) {
    Box(Modifier.fillMaxWidth().padding(start = start).height(0.5.dp).background(ios.separator))
}

/** Biểu tượng ô Cài đặt: hình vuông bo 7 nền màu, biểu tượng trắng. */
@Composable
fun IosIconTile(icon: ImageVector, tint: Color) {
    Box(Modifier.size(29.dp).clip(RoundedCornerShape(7.dp))
        .background(androidx.compose.ui.graphics.Brush.verticalGradient(listOf(tint.copy(alpha = 0.85f), tint))),
        contentAlignment = Alignment.Center) {
        Icon(icon, null, tint = Color.White, modifier = Modifier.size(18.dp))
    }
}

/** Một ô: biểu tượng (tùy), tiêu đề, dòng phụ, giá trị bên phải, mũi tên; chạm được khi có `onClick`. */
@Composable
fun IosRow(title: String, modifier: Modifier = Modifier, subtitle: String? = null, icon: ImageVector? = null, iconTint: Color = Accent,
           value: String? = null, chevron: Boolean = true, titleColor: Color = Color.Unspecified, onClick: (() -> Unit)? = null,
           trailing: (@Composable () -> Unit)? = null) {
    Row(modifier.fillMaxWidth().let { if (onClick != null) it.clickable(onClick = onClick) else it }
        .heightIn(min = 44.dp).padding(horizontal = 16.dp, vertical = 10.dp), verticalAlignment = Alignment.CenterVertically) {
        icon?.let { IosIconTile(it, iconTint); Spacer(Modifier.width(14.dp)) }
        Column(Modifier.weight(1f)) {
            Text(title, style = MaterialTheme.typography.bodyLarge, color = titleColor)
            subtitle?.let { Text(it, style = MaterialTheme.typography.bodySmall, color = ios.secondary) }
        }
        value?.let { Text(it, style = MaterialTheme.typography.bodyLarge, color = ios.secondary, maxLines = 1) }
        trailing?.invoke()
        if (chevron && onClick != null) Icon(androidx.compose.material.icons.Icons.AutoMirrored.Filled.KeyboardArrowRight, null,
            tint = ios.tertiary, modifier = Modifier.padding(start = 4.dp).size(22.dp))
    }
}

/** Ô tìm kiểu thanh tìm iOS: nền xám nhạt bo 10, kính lúp, chữ gợi ý xám. */
@Composable
fun IosSearchField(query: String, onChange: (String) -> Unit, placeholder: String, modifier: Modifier = Modifier) {
    Row(modifier.fillMaxWidth().height(38.dp).clip(RoundedCornerShape(10.dp)).background(ios.fill).padding(horizontal = 8.dp),
        verticalAlignment = Alignment.CenterVertically) {
        Icon(androidx.compose.material.icons.Icons.Filled.Search, null, tint = ios.secondary, modifier = Modifier.size(20.dp))
        Spacer(Modifier.width(6.dp))
        Box(Modifier.weight(1f)) {
            if (query.isEmpty()) Text(placeholder, style = MaterialTheme.typography.bodyLarge, color = ios.secondary, maxLines = 1)
            androidx.compose.foundation.text.BasicTextField(query, onChange, singleLine = true,
                textStyle = MaterialTheme.typography.bodyLarge.copy(color = MaterialTheme.colorScheme.onSurface),
                cursorBrush = androidx.compose.ui.graphics.SolidColor(MaterialTheme.colorScheme.primary), modifier = Modifier.fillMaxWidth())
        }
        if (query.isNotEmpty()) Icon(androidx.compose.material.icons.Icons.Filled.Cancel, "Xóa", tint = ios.tertiary,
            modifier = Modifier.size(20.dp).clickable { onChange("") })
    }
}

/** Màn trống kiểu `ContentUnavailableView`: biểu tượng lớn xám, tiêu đề, một câu. */
@Composable
fun IosEmpty(icon: ImageVector, title: String, text: String, modifier: Modifier = Modifier) {
    Column(modifier.fillMaxWidth().padding(horizontal = 32.dp, vertical = 48.dp), horizontalAlignment = Alignment.CenterHorizontally) {
        Icon(icon, null, tint = ios.secondary, modifier = Modifier.size(52.dp))
        Spacer(Modifier.height(12.dp))
        Text(title, style = MaterialTheme.typography.titleLarge, textAlign = androidx.compose.ui.text.style.TextAlign.Center)
        Spacer(Modifier.height(6.dp))
        Text(text, style = MaterialTheme.typography.bodyMedium, color = ios.secondary, textAlign = androidx.compose.ui.text.style.TextAlign.Center)
    }
}

/**
 * Tuyết rơi nhẹ, thưa (chủ đề Giáng sinh, như `Snowfall` của iPhone): ~2,2 bông/giây, sống 14 giây, rơi 22 ± 10 dp/s, xoay chậm,
 * mờ dần. Nền sáng bông xanh băng nhạt, nền tối bông trắng. Không nhận chạm.
 */
@Composable
fun Snowfall(modifier: Modifier = Modifier) {
    val flakeColor = if (ios.dark) Color.White else Color(0xFF8CB8DB)
    class Flake(var x: Float, var y: Float, val vy: Float, val vx: Float, val size: Float, var angle: Float, val spin: Float, val alpha: Float, val born: Long)
    val flakes = remember { mutableListOf<Flake>() }
    var tick by remember { mutableStateOf(0L) }
    val density = androidx.compose.ui.platform.LocalDensity.current.density
    var width by remember { mutableStateOf(0f) }
    LaunchedEffect(Unit) {
        var last = 0L
        var carry = 0f
        val rnd = java.util.Random()
        while (true) {
            androidx.compose.runtime.withFrameNanos { now ->
                val dt = if (last == 0L) 0f else ((now - last) / 1e9f).coerceAtMost(0.1f)
                last = now
                carry += dt * 2.2f
                while (carry >= 1f && width > 0f) {
                    carry -= 1f
                    flakes += Flake(rnd.nextFloat() * width, -8 * density, (22 + (rnd.nextFloat() * 2 - 1) * 10) * density,
                        (rnd.nextFloat() * 2 - 1) * 4 * density, (18 * (0.7f + (rnd.nextFloat() * 2 - 1) * 0.35f)).coerceAtLeast(6f) * density,
                        rnd.nextFloat() * 360f, (0.4f + (rnd.nextFloat() * 2 - 1) * 0.8f) * 57f, 1f - rnd.nextFloat() * 0.3f, now)
                }
                val it = flakes.iterator()
                while (it.hasNext()) {
                    val f = it.next()
                    f.y += f.vy * dt; f.x += f.vx * dt; f.angle += f.spin * dt
                    if ((now - f.born) / 1e9f > 14f) it.remove()
                }
                tick = now
            }
        }
    }
    androidx.compose.foundation.Canvas(modifier.onSizeChanged { width = it.width.toFloat() }) {
        tick.let { }
        val nowS = tick / 1e9f
        for (f in flakes) {
            val age = nowS - f.born / 1e9f
            val a = (f.alpha - 0.06f * age).coerceIn(0f, 1f)
            if (a <= 0f || f.y > size.height) continue
            rotate(f.angle, androidx.compose.ui.geometry.Offset(f.x, f.y)) { drawFlake(f.x, f.y, f.size / 2, flakeColor.copy(alpha = a)) }
        }
    }
}

/** Bông tuyết sáu cánh. */
private fun androidx.compose.ui.graphics.drawscope.DrawScope.drawFlake(cx: Float, cy: Float, r: Float, color: Color) {
    val w = (r / 5f).coerceAtLeast(1f)
    for (k in 0 until 3) {
        val a = Math.toRadians(k * 60.0)
        val dx = (kotlin.math.cos(a) * r).toFloat(); val dy = (kotlin.math.sin(a) * r).toFloat()
        drawLine(color, androidx.compose.ui.geometry.Offset(cx - dx, cy - dy), androidx.compose.ui.geometry.Offset(cx + dx, cy + dy), w,
            cap = androidx.compose.ui.graphics.StrokeCap.Round)
    }
}

private object Thumbs {
    val cache = object : LruCache<String, Bitmap>(48 * 1024 * 1024) {
        override fun sizeOf(key: String, value: Bitmap) = value.byteCount
    }
}

/** Ảnh trang từ file, giải mã ở nền và nhớ đệm. */
@Composable
fun PageImage(file: File, rotation: Int, maxSide: Int, modifier: Modifier = Modifier, contentScale: ContentScale = ContentScale.Fit) {
    val key = "${file.path}|$rotation|$maxSide|${file.lastModified()}"
    val bmp by produceState<Bitmap?>(Thumbs.cache.get(key), key) {
        if (value == null) value = withContext(Dispatchers.IO) {
            Images.decodeFile(file, maxSide)?.let { Images.rotate(it, rotation) }?.also { Thumbs.cache.put(key, it) }
        }
    }
    Box(modifier.background(Color(0x11000000)), contentAlignment = Alignment.Center) {
        bmp?.let { Image(it.asImageBitmap(), contentDescription = null, contentScale = contentScale, modifier = Modifier.matchParentSize()) }
    }
}

/** Chọn nhiều ảnh trong thư viện ảnh (Photo Picker, không cần quyền đọc bộ nhớ). */
@Composable
fun rememberImagePicker(onPicked: (List<android.net.Uri>) -> Unit) =
    androidx.activity.compose.rememberLauncherForActivityResult(
        androidx.activity.result.contract.ActivityResultContracts.PickMultipleVisualMedia(20)) { if (it.isNotEmpty()) onPicked(it) }

fun androidx.activity.result.ActivityResultLauncher<androidx.activity.result.PickVisualMediaRequest>.pickImages() =
    launch(androidx.activity.result.PickVisualMediaRequest(androidx.activity.result.contract.ActivityResultContracts.PickVisualMedia.ImageOnly))

/** Nhãn nhỏ kiểu iOS: chữ màu trên nền cùng màu nhạt (không phải viên màu đặc). */
@Composable
fun Chip(text: String, color: Color, modifier: Modifier = Modifier) {
    Text(text, color = color, fontSize = 12.sp, fontWeight = FontWeight.SemiBold,
        modifier = modifier.clip(RoundedCornerShape(50)).background(color.copy(alpha = 0.14f)).padding(horizontal = 8.dp, vertical = 3.dp))
}

/** Dòng "đang …" của một nhóm: chữ và vòng quay nhỏ bên phải. */
@Composable
fun LoadingRow(text: String) = IosRow(text, titleColor = ios.secondary, chevron = false,
    trailing = { androidx.compose.material3.CircularProgressIndicator(Modifier.size(20.dp), strokeWidth = 2.dp) })
