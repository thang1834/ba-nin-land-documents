package com.stephhoang.smartdoc.ui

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
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TopAppBar
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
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

    Column(Modifier.fillMaxSize()) {
        TopAppBar(title = { Text("Ghép nối máy chủ Bá Nin") }, windowInsets = androidx.compose.foundation.layout.WindowInsets(0),
            navigationIcon = { IconButton({ nav.pop() }) { Icon(Icons.AutoMirrored.Filled.ArrowBack, "Quay lại") } })
        Column(Modifier.weight(1f).verticalScroll(rememberScrollState()).padding(16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
            val d = done
            if (d != null) {
                Card(Modifier.fillMaxWidth()) {
                    Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                        Text("Đã ghép nối", style = MaterialTheme.typography.titleMedium, color = Green)
                        if (d.area.isNotEmpty()) Text("Địa bàn: ${d.area}")
                        Text("${d.villages.size} thôn: ${d.villages.joinToString(", ")}", style = MaterialTheme.typography.bodySmall)
                        d.fingerprint?.let {
                            Text("Đã kiểm vân tay chứng chỉ máy chủ: ${it.take(23)}…", style = MaterialTheme.typography.bodySmall,
                                color = MaterialTheme.colorScheme.onSurfaceVariant)
                        }
                        Button({ nav.pop() }) { Text("Xong") }
                    }
                }
                return@Column
            }
            val c = confirm
            if (c != null) {
                Card(Modifier.fillMaxWidth()) {
                    Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                        Text("Đối chiếu vân tay chứng chỉ máy chủ", style = MaterialTheme.typography.titleMedium)
                        Text("Địa chỉ này không kèm vân tay để app tự kiểm (gõ tay, hoặc mã QR của máy chủ bản cũ). PIN chưa được gửi. " +
                            "Quét mã QR ở trang Tiếp nhận thì không phải so; còn không, so dãy dưới đây với đoạn sau fp= của liên kết " +
                            "ngay dưới mã QR trên máy tính:", color = MaterialTheme.colorScheme.onSurfaceVariant)
                        Text(BaNinProtocol.fingerprintLines(c), fontFamily = FontFamily.Monospace, style = MaterialTheme.typography.titleMedium)
                        Text("Khác dù chỉ một chữ số, hoặc liên kết trên máy tính không có fp=: bấm Không khớp.",
                            style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                        Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                            OutlinedButton({
                                confirm = null
                                error = "Chưa ghép nối và chưa gửi PIN: vân tay không khớp. Quét mã QR ở trang Tiếp nhận; liên kết ở đó " +
                                    "không có fp= thì cập nhật máy chủ rồi mở nhận hồ sơ lại."
                            }) { Text("Không khớp") }
                            Button({ pair(c) }) { Text("Khớp, ghép nối") }
                        }
                    }
                }
                return@Column
            }
            Text("Trên máy tính: trang Tiếp nhận hồ sơ → Mở nhận hồ sơ, rồi quét mã QR hiện ở đó. Điện thoại và máy tính cùng Wi-Fi.",
                color = MaterialTheme.colorScheme.onSurfaceVariant)
            // trạng thái ghép nối / lỗi đặt ngay đầu, không nằm dưới đáy màn hình
            if (busy) Card(Modifier.fillMaxWidth()) {
                Row(Modifier.padding(16.dp), verticalAlignment = androidx.compose.ui.Alignment.CenterVertically) {
                    CircularProgressIndicator(Modifier.padding(end = 12.dp))
                    Text("Đang ghép nối với ${address.substringBefore('/')}…")
                }
            }
            error?.let { e ->
                Card(Modifier.fillMaxWidth()) { Text(e, color = Orange, modifier = Modifier.padding(16.dp)) }
            }
            if (scanning) {
                QrScanner(Modifier.fillMaxWidth().height(300.dp).clip(RoundedCornerShape(12.dp)),
                    onError = { scanNote = it to true }) { raw ->
                    if (busy || done != null) return@QrScanner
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
                val (note, warn) = scanNote ?: ("Hướng camera vào mã QR ở trang Tiếp nhận hồ sơ trên máy tính (giữ cách màn hình khoảng 20–30 cm)." to false)
                Text(note, style = MaterialTheme.typography.bodySmall, color = if (warn) Orange else MaterialTheme.colorScheme.onSurfaceVariant)
            } else OutlinedButton({ scanning = true; error = null; scanNote = null }) { Text("Quét lại mã QR") }
            OutlinedTextField(address, { address = it }, Modifier.fillMaxWidth(), singleLine = true, label = { Text("Địa chỉ máy chủ") },
                placeholder = { Text("192.168.1.9:8510") })
            OutlinedTextField(pin, { pin = it.filter(Char::isDigit).take(6) }, Modifier.fillMaxWidth(), singleLine = true, label = { Text("PIN") },
                keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.NumberPassword))
            OutlinedTextField(name, { name = it }, Modifier.fillMaxWidth(), singleLine = true, label = { Text("Tên điện thoại (hiện ở máy tính)") })
            Button({ pair() }, enabled = !busy && address.isNotBlank()) { Text("Ghép nối") }
        }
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
