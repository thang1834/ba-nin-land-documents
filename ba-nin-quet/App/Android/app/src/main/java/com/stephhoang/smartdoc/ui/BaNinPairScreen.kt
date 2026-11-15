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
import androidx.compose.foundation.layout.Arrangement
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
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.input.KeyboardType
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
import com.stephhoang.smartdoc.banin.BaNinService
import com.stephhoang.smartdoc.banin.BaNinUnverifiedCa
import kotlinx.coroutines.launch
import java.util.concurrent.Executors

/** Ghép nối với máy chủ tiếp nhận Bá Nin: quét mã QR ở trang Tiếp nhận, hoặc gõ địa chỉ + PIN. */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun BaNinPairScreen(model: AppModel, nav: Nav) {
    val scope = rememberCoroutineScope()
    val settings = model.banin.store.settings()
    var address by remember { mutableStateOf(settings.baseUrl?.removePrefix("https://")?.removePrefix("http://") ?: "") }
    var pin by remember { mutableStateOf("") }
    var name by remember { mutableStateOf(settings.deviceName.ifEmpty { android.os.Build.MODEL ?: "Điện thoại Android" }) }
    var scanning by remember { mutableStateOf(true) }
    var busy by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf<String?>(null) }
    var done by remember { mutableStateOf<BaNinService.Paired?>(null) }
    /** Mã QR vừa quét: vân tay CA trong đó (`fp=`) chỉ dùng cho đúng địa chỉ đã quét. */
    var scanned by remember { mutableStateOf<BaNinProtocol.Pairing?>(null) }
    /** Vân tay CA máy chủ đưa, đang chờ người dùng so với máy chủ (địa chỉ gõ tay / mã QR không kèm vân tay). PIN chưa gửi. */
    var confirm by remember { mutableStateOf<String?>(null) }
    /** Dòng trạng thái dưới khung camera: đang tìm mã / đã đọc mã khác / camera không mở được. */
    var scanNote by remember { mutableStateOf<Pair<String, Boolean>?>(null) }
    val context = rememberContext()

    fun pair(confirmed: String? = null) {
        busy = true; error = null; confirm = null
        val fingerprint = confirmed ?: scanned?.takeIf { it.baseUrl == BaNinProtocol.parsePairing(address)?.baseUrl }?.fingerprint
        scope.launch {
            runCatching { model.banin.pair(address, pin, name, fingerprint) }
                .onSuccess { done = it; scanning = false; model.refreshAreas() }
                .onFailure { if (it is BaNinUnverifiedCa) confirm = it.fingerprint else error = it.message ?: "Không ghép nối được" }
            busy = false
        }
    }

    // các nhóm ô kiểu iOS như Cài đặt; trạng thái ghép nối / lỗi đặt ngay đầu, không nằm dưới đáy màn hình
    Column(Modifier.fillMaxSize()) {
        CenterAlignedTopAppBar(title = { Text("Ghép nối máy chủ Bá Nin", style = MaterialTheme.typography.titleMedium) },
            windowInsets = androidx.compose.foundation.layout.WindowInsets(0),
            colors = TopAppBarDefaults.centerAlignedTopAppBarColors(containerColor = MaterialTheme.colorScheme.background),
            navigationIcon = { IconButton({ nav.pop() }) { Icon(Icons.AutoMirrored.Filled.ArrowBack, "Quay lại", tint = Accent) } })
        Column(Modifier.weight(1f).verticalScroll(rememberScrollState())) {
            val d = done
            if (d != null) {
                IosSection(footer = d.fingerprint?.let { "Đã kiểm vân tay chứng chỉ máy chủ: ${it.take(23)}…" }) {
                    IosRow("Đã ghép nối", icon = Icons.Filled.CheckCircle, iconTint = Green, chevron = false,
                        subtitle = listOfNotNull(d.area.takeIf { it.isNotEmpty() }?.let { "Địa bàn: $it" },
                            "${d.villages.size} thôn: ${d.villages.joinToString(", ")}").joinToString("\n"))
                    IosDivider(59.dp)
                    IosRow("Xong", titleColor = Accent, chevron = false, onClick = { nav.pop() })
                }
                return@Column
            }
            val c = confirm
            if (c != null) {
                IosSection("Đối chiếu vân tay chứng chỉ máy chủ", "Khác dù chỉ một chữ số, hoặc liên kết trên máy tính không có fp=: bấm Không khớp.") {
                    Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                        Text("Địa chỉ này không kèm vân tay để app tự kiểm (gõ tay, hoặc mã QR của máy chủ bản cũ). PIN chưa được gửi. " +
                            "Quét mã QR ở trang Tiếp nhận thì không phải so; còn không, so dãy dưới đây với đoạn sau fp= của liên kết " +
                            "ngay dưới mã QR trên máy tính:", style = MaterialTheme.typography.bodyMedium, color = ios.secondary)
                        Text(BaNinProtocol.fingerprintLines(c), fontFamily = FontFamily.Monospace, style = MaterialTheme.typography.titleMedium)
                    }
                    IosDivider()
                    IosRow("Khớp, ghép nối", titleColor = Accent, chevron = false, onClick = { pair(c) })
                    IosDivider()
                    IosRow("Không khớp", titleColor = IosRed, chevron = false, onClick = {
                        confirm = null
                        error = "Chưa ghép nối và chưa gửi PIN: vân tay không khớp. Quét mã QR ở trang Tiếp nhận; liên kết ở đó " +
                            "không có fp= thì cập nhật máy chủ rồi mở nhận hồ sơ lại."
                    })
                }
                return@Column
            }
            if (busy || error != null) IosSection {
                if (busy) IosRow("Đang ghép nối với ${address.substringAfter("://").substringBefore('/').substringBefore('?')}…", chevron = false,
                    trailing = { CircularProgressIndicator(Modifier.size(20.dp), strokeWidth = 2.dp) })
                error?.let { e ->
                    if (busy) IosDivider()
                    Text(e, color = Orange, style = MaterialTheme.typography.bodyMedium, modifier = Modifier.padding(16.dp))
                }
            }
            val (note, warn) = scanNote ?: ("Trên máy tính: trang Tiếp nhận hồ sơ → Mở nhận hồ sơ (máy chủ trong Wi-Fi), hoặc Nơi làm = " +
                "Máy chủ trung tâm → nút Ghép điện thoại (gửi qua Internet, không cần cùng Wi-Fi); rồi hướng camera vào mã QR hiện ở đó " +
                "(giữ cách màn hình khoảng 20–30 cm)." to false)
            IosSection("Quét mã QR", if (scanning) note else null, footerColor = if (warn) Orange else null) {
                if (scanning) {
                    QrScanner(Modifier.fillMaxWidth().height(300.dp), onError = { scanNote = it to true }) { raw ->
                        if (busy || done != null) return@QrScanner
                        if (BaNinProtocol.centralLink(raw) != null) {          // mã ghép máy chủ trung tâm: không cần PIN
                            buzz(context)
                            address = raw.trim(); pin = ""; scanning = false; scanNote = null
                            pair()
                            return@QrScanner
                        }
                        val p = BaNinProtocol.pairingFromQr(raw)
                        if (p == null) {
                            scanNote = "Đã đọc một mã QR nhưng không phải mã ghép nối của Bá Nin. Quét mã ở trang Tiếp nhận hồ sơ trên máy tính." to true
                            return@QrScanner
                        }
                        buzz(context)
                        scanned = p
                        address = if (p.baseUrl.startsWith("http://")) p.baseUrl else p.baseUrl.removePrefix("https://")
                        pin = p.pin ?: ""
                        scanning = false
                        scanNote = null
                        pair()
                    }
                } else IosRow("Quét lại mã QR", icon = Icons.Filled.QrCodeScanner, iconTint = Accent, chevron = false,
                    onClick = { scanning = true; error = null; scanNote = null })
            }
            IosSection("Hoặc gõ địa chỉ và PIN") {
                FormField("Địa chỉ", address, { address = it }, "192.168.1.9:8510")
                IosDivider()
                FormField("PIN", pin, { pin = it.filter(Char::isDigit).take(6) }, "4 số", KeyboardOptions(keyboardType = KeyboardType.NumberPassword))
                IosDivider()
                FormField("Tên máy", name, { name = it }, "hiện ở máy tính")
            }
            IosSection(footer = "Tên máy hiện ở trang Tiếp nhận trên máy tính.") {
                IosRow("Ghép nối", titleColor = if (!busy && address.isNotBlank()) Accent else ios.tertiary, chevron = false,
                    onClick = if (!busy && address.isNotBlank()) ({ pair() }) else null)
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
                .onFailure { onError("Không mở được camera (${it.javaClass.simpleName}) — gõ địa chỉ và PIN bên dưới") }
        }, ContextCompat.getMainExecutor(ctx))
        view
    })
}
