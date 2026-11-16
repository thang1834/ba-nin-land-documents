package com.stephhoang.smartdoc.ui

import androidx.compose.material3.CenterAlignedTopAppBar
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.material.icons.filled.CheckCircle
import androidx.compose.material.icons.filled.QrCodeScanner
import androidx.compose.material3.TextField
import androidx.compose.material3.TextFieldDefaults
import androidx.compose.material3.TopAppBarDefaults
import androidx.compose.ui.graphics.Color
import android.Manifest
import android.content.pm.PackageManager
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.camera.core.CameraSelector
import androidx.camera.core.ImageAnalysis
import androidx.camera.core.Preview
import androidx.camera.core.resolutionselector.ResolutionSelector
import androidx.camera.core.resolutionselector.ResolutionStrategy
import android.util.Size
import androidx.camera.lifecycle.ProcessCameraProvider
import androidx.camera.view.PreviewView
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import androidx.compose.ui.viewinterop.AndroidView
import androidx.core.content.ContextCompat
import androidx.lifecycle.compose.LocalLifecycleOwner
import com.google.mlkit.vision.barcode.BarcodeScannerOptions
import com.google.mlkit.vision.barcode.BarcodeScanning
import com.google.mlkit.vision.barcode.ZoomSuggestionOptions
import com.google.mlkit.vision.barcode.common.Barcode
import com.google.mlkit.vision.common.InputImage
import com.stephhoang.smartdoc.AppModel
import com.stephhoang.smartdoc.banin.BaNinProtocol
import com.stephhoang.smartdoc.banin.BaNinError
import com.stephhoang.smartdoc.banin.BaNinService
import com.stephhoang.smartdoc.BuildConfig
import com.stephhoang.smartdoc.drive.GoogleIdLogin
import androidx.compose.material.icons.filled.AccountCircle
import androidx.compose.material.icons.filled.Dns
import kotlinx.coroutines.launch
import java.util.concurrent.Executors

/**
 * Đăng nhập máy chủ trung tâm Bá Nin: nút chính "Đăng nhập bằng Google" (Credential Manager, rồi chọn địa bàn khi Gmail được làm nhiều
 * địa bàn), ô "Máy chủ" mở rộng để sửa địa chỉ. Dự phòng: ghép bằng mã QR ở trang Tiếp nhận / Nhập đơn của app máy tính, hoặc dán liên
 * kết ghép. Bản dựng không có client Web Google thì chỉ còn đường mã QR.
 */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun BaNinPairScreen(model: AppModel, nav: Nav) {
    val scope = rememberCoroutineScope()
    val settings = model.banin.store.settings()
    val google = GoogleIdLogin.available
    var address by remember { mutableStateOf("") }
    var name by remember { mutableStateOf(settings.deviceName.ifEmpty { android.os.Build.MODEL ?: "Điện thoại Android" }) }
    var server by remember { mutableStateOf(settings.baseUrl ?: BuildConfig.TRUNG_TAM_URL) }
    var editServer by remember { mutableStateOf(false) }
    var scanning by remember { mutableStateOf(!google) }
    var busy by remember { mutableStateOf<String?>(null) }
    var error by remember { mutableStateOf<String?>(null) }
    var done by remember { mutableStateOf<BaNinService.Paired?>(null) }
    /** Đã đăng nhập Google, Gmail được làm nhiều địa bàn: chờ chọn. */
    var choose by remember { mutableStateOf<BaNinService.GoogleLogin?>(null) }
    /** Dòng trạng thái dưới khung camera: đang tìm mã / đã đọc mã khác / camera không mở được. */
    var scanNote by remember { mutableStateOf<Pair<String, Boolean>?>(null) }
    val context = rememberContext()
    val ready = BaNinProtocol.centralLink(address) != null

    fun finish(p: BaNinService.Paired) { done = p; scanning = false; scope.launch { model.refreshAreas() } }

    fun pair() {
        busy = "Đang ghép nối với ${address.substringAfter("://").substringBefore('/').substringBefore('?')}…"; error = null
        scope.launch {
            runCatching { model.banin.pair(address, name) }.onSuccess(::finish).onFailure { error = it.message ?: "Không ghép nối được" }
            busy = null
        }
    }

    fun pick(g: BaNinService.GoogleLogin, a: com.stephhoang.smartdoc.banin.TrungTamClient.Companion.Area) {
        busy = "Đang mở địa bàn ${a.commune}…"; error = null
        scope.launch {
            runCatching { model.banin.useGoogleLogin(g, a) }.onSuccess { choose = null; finish(it) }.onFailure { error = it.message }
            busy = null
        }
    }

    fun signInGoogle() {
        busy = "Đang đăng nhập Google…"; error = null; choose = null
        scope.launch {
            var email = ""
            runCatching {
                val r = GoogleIdLogin.signIn(context)
                email = r.email
                busy = "Đang đăng nhập máy chủ với $email…"
                model.banin.signInWithGoogle(server, r.idToken, name)
            }.onSuccess { g -> if (g.areas.size == 1) pick(g, g.areas.single()) else choose = g }
                .onFailure { e ->
                    val gmail = email.takeIf { it.isNotBlank() && e is BaNinError && e.status == 403 }?.let { " (Gmail: $it)" } ?: ""
                    error = (e.message ?: "Không đăng nhập được") + gmail
                }
            if (choose != null || error != null) busy = null
        }
    }

    // các nhóm ô kiểu iOS như Cài đặt; trạng thái đăng nhập / lỗi đặt ngay đầu, không nằm dưới đáy màn hình
    Column(Modifier.fillMaxSize()) {
        CenterAlignedTopAppBar(title = { Text("Đăng nhập máy chủ Bá Nin", style = MaterialTheme.typography.titleMedium) },
            windowInsets = androidx.compose.foundation.layout.WindowInsets(0),
            colors = TopAppBarDefaults.centerAlignedTopAppBarColors(containerColor = MaterialTheme.colorScheme.background),
            navigationIcon = { IconButton({ nav.pop() }) { Icon(Icons.AutoMirrored.Filled.ArrowBack, "Quay lại", tint = Accent) } })
        Column(Modifier.weight(1f).verticalScroll(rememberScrollState())) {
            val d = done
            if (d != null) {
                IosSection {
                    IosRow("Đã đăng nhập", icon = Icons.Filled.CheckCircle, iconTint = Green, chevron = false,
                        subtitle = listOfNotNull(model.banin.store.settings().email.takeIf { it.isNotBlank() },
                            d.area.takeIf { it.isNotEmpty() }?.let { "Địa bàn: $it" },
                            "${d.villages.size} thôn: ${d.villages.joinToString(", ")}").joinToString("\n"))
                    IosDivider(59.dp)
                    IosRow("Xong", titleColor = Accent, chevron = false, onClick = { nav.pop() })
                }
                return@Column
            }
            if (busy != null || error != null) IosSection {
                busy?.let { IosRow(it, chevron = false, trailing = { CircularProgressIndicator(Modifier.size(20.dp), strokeWidth = 2.dp) }) }
                error?.let { e ->
                    if (busy != null) IosDivider()
                    Text(e, color = Orange, style = MaterialTheme.typography.bodyMedium, modifier = Modifier.padding(16.dp))
                }
            }
            choose?.let { g ->
                IosSection("Chọn địa bàn", "${g.session.email} được làm ${g.areas.size} địa bàn. Đổi sau được ở Cài đặt → Máy chủ Bá Nin.") {
                    g.areas.forEachIndexed { i, a ->
                        if (i > 0) IosDivider()
                        IosRow(a.commune.ifBlank { a.code }, subtitle = a.province.takeIf { it.isNotBlank() },
                            onClick = if (busy == null) ({ pick(g, a) }) else null)
                    }
                }
            }
            if (google) {
                IosSection("Đăng nhập", "Chọn Gmail đã được quản trị cấp quyền. Mỗi điện thoại một phiên, thu hồi được trên app máy tính.") {
                    IosRow("Đăng nhập bằng Google", icon = Icons.Filled.AccountCircle, iconTint = Accent, titleColor = if (busy == null) Accent else ios.tertiary,
                        chevron = false, onClick = if (busy == null) ({ signInGoogle() }) else null)
                    IosDivider(59.dp)
                    if (editServer) FormField("Máy chủ", server, { server = it.trim() }, BuildConfig.TRUNG_TAM_URL,
                        KeyboardOptions(keyboardType = androidx.compose.ui.text.input.KeyboardType.Uri))
                    else IosRow("Máy chủ", icon = Icons.Filled.Dns, iconTint = ios.secondary, value = server.removePrefix("https://"), chevron = false,
                        onClick = { editServer = true })
                }
            }
            val (note, warn) = scanNote ?: ("Trên máy tính: trang Tiếp nhận hồ sơ hoặc Nhập đơn (Nơi làm = Máy chủ trung tâm) → nút Ghép " +
                "điện thoại; rồi hướng camera vào mã QR hiện ở đó (giữ cách màn hình khoảng 20–30 cm). Gửi qua Internet, không cần cùng Wi-Fi." to false)
            IosSection(if (google) "Hoặc ghép bằng mã QR" else "Quét mã QR", if (scanning) note else null, footerColor = if (warn) Orange else null) {
                if (scanning) {
                    QrScanner(Modifier.fillMaxWidth().height(300.dp), onError = { scanNote = it to true }) { raw ->
                        if (busy != null || done != null) return@QrScanner
                        if (BaNinProtocol.centralLink(raw) == null) {
                            scanNote = "Đã đọc một mã QR nhưng không phải mã ghép của Bá Nin. Quét mã ở trang Tiếp nhận / Nhập đơn trên máy tính." to true
                            return@QrScanner
                        }
                        buzz(context)
                        address = raw.trim(); scanning = false; scanNote = null
                        pair()
                    }
                } else IosRow(if (google) "Quét mã QR" else "Quét lại mã QR", icon = Icons.Filled.QrCodeScanner, iconTint = Accent, chevron = false,
                    onClick = { scanning = true; error = null; scanNote = null })
            }
            IosSection("Hoặc dán liên kết ghép", "Liên kết ngay dưới mã QR trên máy tính, dạng https://<máy chủ>/?ghep=… (dùng một lần, hạn 10 phút).") {
                FormField("Liên kết", address, { address = it.trim() }, "https://…/?ghep=…")
                IosDivider()
                FormField("Tên máy", name, { name = it }, "hiện ở máy tính")
            }
            IosSection(footer = "Tên máy hiện ở trang Tiếp nhận trên máy tính.") {
                IosRow("Ghép nối", titleColor = if (busy == null && ready) Accent else ios.tertiary, chevron = false,
                    onClick = if (busy == null && ready) ({ pair() }) else null)
            }
            Spacer(Modifier.height(32.dp))
        }
    }
}

/** Một dòng của form kiểu iOS: nhãn bên trái, ô gõ không viền bên phải. */
@Composable
private fun FormField(label: String, value: String, onChange: (String) -> Unit, placeholder: String,
                      keyboard: KeyboardOptions = KeyboardOptions.Default) {
    Row(Modifier.fillMaxWidth().padding(start = 16.dp), verticalAlignment = androidx.compose.ui.Alignment.CenterVertically) {
        Text(label, style = MaterialTheme.typography.bodyLarge, modifier = Modifier.width(84.dp))
        TextField(value, onChange, Modifier.weight(1f), singleLine = true, keyboardOptions = keyboard,
            placeholder = { Text(placeholder, color = ios.tertiary) },
            colors = TextFieldDefaults.colors(focusedContainerColor = Color.Transparent, unfocusedContainerColor = Color.Transparent,
                focusedIndicatorColor = Color.Transparent, unfocusedIndicatorColor = Color.Transparent))
    }
}

/** Rung ngắn khi đọc được mã. */
private fun buzz(context: android.content.Context) {
    runCatching {
        val v = context.getSystemService(android.os.Vibrator::class.java)
        v?.vibrate(android.os.VibrationEffect.createOneShot(60, android.os.VibrationEffect.DEFAULT_AMPLITUDE))
    }
}

/**
 * Ô camera đọc mã QR (ML Kit, offline). Gọi `onCode` mỗi lần thấy một mã (cùng mã liên tiếp chỉ báo một lần mỗi 2 giây).
 * Khung phân tích ~1280×720: mã QR hiện trên màn hình máy tính ở xa nhỏ quá với khung 640×480 mặc định. Không mở được camera
 * thì báo qua `onError`.
 */
@Composable
fun QrScanner(modifier: Modifier, onError: (String) -> Unit = {}, onCode: (String) -> Unit) {
    val context = rememberContext()
    val owner = LocalLifecycleOwner.current
    var granted by remember { mutableStateOf(ContextCompat.checkSelfPermission(context, Manifest.permission.CAMERA) == PackageManager.PERMISSION_GRANTED) }
    val ask = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { granted = it }
    if (!granted) {
        Box(modifier) { OutlinedButton({ ask.launch(Manifest.permission.CAMERA) }, Modifier.padding(16.dp)) { Text("Cho phép camera để quét mã QR") } }
        return
    }
    val exec = remember { Executors.newSingleThreadExecutor() }
    // mã QR nhỏ trong khung (màn hình máy tính ở xa): ML Kit đề xuất phóng to, camera phóng theo
    val camera = remember { java.util.concurrent.atomic.AtomicReference<androidx.camera.core.Camera?>(null) }
    val scanner = remember {
        BarcodeScanning.getClient(BarcodeScannerOptions.Builder().setBarcodeFormats(Barcode.FORMAT_QR_CODE)
            .setZoomSuggestionOptions(ZoomSuggestionOptions.Builder { ratio ->
                val c = camera.get() ?: return@Builder false
                val max = c.cameraInfo.zoomState.value?.maxZoomRatio ?: 1f
                c.cameraControl.setZoomRatio(ratio.coerceAtMost(max)); true
            }.setMaxSupportedZoomRatio(4f).build())
            .build())
    }
    val latest = remember { mutableStateOf(onCode) }
    latest.value = onCode
    val lastCode = remember { arrayOf<String?>(null); }
    val lastAt = remember { longArrayOf(0L) }
    var bound by remember { mutableStateOf<Pair<ProcessCameraProvider, List<androidx.camera.core.UseCase>>?>(null) }
    DisposableEffect(Unit) {
        onDispose { bound?.let { (p, u) -> p.unbind(*u.toTypedArray()) }; exec.shutdown(); scanner.close() }
    }
    AndroidView(modifier = modifier, factory = { ctx ->
        val view = PreviewView(ctx)
        val f = ProcessCameraProvider.getInstance(ctx)
        f.addListener({
            val provider = f.get()
            val preview = Preview.Builder().build().also { it.surfaceProvider = view.surfaceProvider }
            val analysis = ImageAnalysis.Builder().setBackpressureStrategy(ImageAnalysis.STRATEGY_KEEP_ONLY_LATEST)
                .setResolutionSelector(ResolutionSelector.Builder().setResolutionStrategy(
                    ResolutionStrategy(Size(1280, 720), ResolutionStrategy.FALLBACK_RULE_CLOSEST_HIGHER_THEN_LOWER)).build())
                .build()
            analysis.setAnalyzer(exec) { proxy ->
                val media = proxy.image
                if (media == null) { proxy.close(); return@setAnalyzer }
                scanner.process(InputImage.fromMediaImage(media, proxy.imageInfo.rotationDegrees))
                    .addOnSuccessListener { codes ->
                        codes.mapNotNull { it.rawValue }.forEach { c ->
                            val now = System.currentTimeMillis()
                            if (c == lastCode[0] && now - lastAt[0] < 2000) return@forEach
                            lastCode[0] = c; lastAt[0] = now
                            view.post { latest.value(c) }
                        }
                    }
                    .addOnCompleteListener { proxy.close() }
            }
            runCatching { provider.unbindAll(); provider.bindToLifecycle(owner, CameraSelector.DEFAULT_BACK_CAMERA, preview, analysis) }
                .onSuccess { camera.set(it); bound = provider to listOf(preview, analysis) }
                .onFailure { onError("Không mở được camera (${it.javaClass.simpleName}) — dán liên kết ghép bên dưới") }
        }, ContextCompat.getMainExecutor(ctx))
        view
    })
}
