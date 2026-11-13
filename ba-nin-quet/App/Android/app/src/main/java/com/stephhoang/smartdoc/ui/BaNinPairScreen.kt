package com.stephhoang.smartdoc.ui

import android.Manifest
import android.content.pm.PackageManager
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.camera.core.CameraSelector
import androidx.camera.core.ImageAnalysis
import androidx.camera.core.Preview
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
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import androidx.compose.ui.viewinterop.AndroidView
import androidx.core.content.ContextCompat
import androidx.lifecycle.compose.LocalLifecycleOwner
import com.google.mlkit.vision.barcode.BarcodeScannerOptions
import com.google.mlkit.vision.barcode.BarcodeScanning
import com.google.mlkit.vision.barcode.common.Barcode
import com.google.mlkit.vision.common.InputImage
import com.stephhoang.smartdoc.AppModel
import com.stephhoang.smartdoc.banin.BaNinProtocol
import com.stephhoang.smartdoc.banin.BaNinService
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

    fun pair() {
        busy = true; error = null
        scope.launch {
            runCatching { model.banin.pair(address, pin, name) }
                .onSuccess { done = it; scanning = false }
                .onFailure { error = it.message ?: "Không ghép nối được" }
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
                            Text("Vân tay chứng chỉ máy chủ (đối chiếu khi cần): ${it.take(23)}…", style = MaterialTheme.typography.bodySmall,
                                color = MaterialTheme.colorScheme.onSurfaceVariant)
                        }
                        Button({ nav.pop() }) { Text("Xong") }
                    }
                }
                return@Column
            }
            Text("Trên máy tính: trang Tiếp nhận hồ sơ → Mở nhận hồ sơ, rồi quét mã QR hiện ở đó. Điện thoại và máy tính cùng Wi-Fi.",
                color = MaterialTheme.colorScheme.onSurfaceVariant)
            if (scanning) QrScanner(Modifier.fillMaxWidth().height(280.dp).clip(RoundedCornerShape(12.dp))) { raw ->
                val p = BaNinProtocol.parsePairing(raw) ?: return@QrScanner
                if (busy || done != null) return@QrScanner
                address = p.baseUrl.removePrefix("https://").removePrefix("http://")
                if (p.baseUrl.startsWith("http://")) address = p.baseUrl
                p.pin?.let { pin = it }
                scanning = false
                if (p.pin != null) pair()
            } else OutlinedButton({ scanning = true; error = null }) { Text("Quét lại mã QR") }
            OutlinedTextField(address, { address = it }, Modifier.fillMaxWidth(), singleLine = true, label = { Text("Địa chỉ máy chủ") },
                placeholder = { Text("192.168.1.9:8510") })
            OutlinedTextField(pin, { pin = it.filter(Char::isDigit).take(6) }, Modifier.fillMaxWidth(), singleLine = true, label = { Text("PIN") },
                keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.NumberPassword))
            OutlinedTextField(name, { name = it }, Modifier.fillMaxWidth(), singleLine = true, label = { Text("Tên điện thoại (hiện ở máy tính)") })
            error?.let { Text(it, color = Orange) }
            Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                Button({ pair() }, enabled = !busy && address.isNotBlank()) { Text("Ghép nối") }
                if (busy) CircularProgressIndicator(Modifier.padding(4.dp))
            }
        }
    }
}

/** Ô camera đọc mã QR (ML Kit, offline). Gọi `onCode` mỗi lần thấy một mã. */
@Composable
fun QrScanner(modifier: Modifier, onCode: (String) -> Unit) {
    val context = rememberContext()
    val owner = LocalLifecycleOwner.current
    var granted by remember { mutableStateOf(ContextCompat.checkSelfPermission(context, Manifest.permission.CAMERA) == PackageManager.PERMISSION_GRANTED) }
    val ask = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { granted = it }
    if (!granted) {
        Box(modifier) { OutlinedButton({ ask.launch(Manifest.permission.CAMERA) }, Modifier.padding(16.dp)) { Text("Cho phép camera để quét mã QR") } }
        return
    }
    val exec = remember { Executors.newSingleThreadExecutor() }
    val scanner = remember { BarcodeScanning.getClient(BarcodeScannerOptions.Builder().setBarcodeFormats(Barcode.FORMAT_QR_CODE).build()) }
    val latest = remember { mutableStateOf(onCode) }
    latest.value = onCode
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
            val analysis = ImageAnalysis.Builder().setBackpressureStrategy(ImageAnalysis.STRATEGY_KEEP_ONLY_LATEST).build()
            analysis.setAnalyzer(exec) { proxy ->
                val media = proxy.image
                if (media == null) { proxy.close(); return@setAnalyzer }
                scanner.process(InputImage.fromMediaImage(media, proxy.imageInfo.rotationDegrees))
                    .addOnSuccessListener { codes -> codes.mapNotNull { it.rawValue }.forEach { c -> view.post { latest.value(c) } } }
                    .addOnCompleteListener { proxy.close() }
            }
            runCatching { provider.bindToLifecycle(owner, CameraSelector.DEFAULT_BACK_CAMERA, preview, analysis) }
                .onSuccess { bound = provider to listOf(preview, analysis) }
        }, ContextCompat.getMainExecutor(ctx))
        view
    })
}
