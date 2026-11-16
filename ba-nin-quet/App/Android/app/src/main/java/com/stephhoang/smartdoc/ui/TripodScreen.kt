package com.stephhoang.smartdoc.ui

import android.Manifest
import android.content.pm.PackageManager
import android.util.Size
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.camera.core.CameraSelector
import androidx.camera.core.ImageCapture
import androidx.camera.core.ImageCaptureException
import androidx.camera.core.Preview
import androidx.camera.core.resolutionselector.AspectRatioStrategy
import androidx.camera.core.resolutionselector.ResolutionSelector
import androidx.camera.lifecycle.ProcessCameraProvider
import androidx.camera.view.PreviewView
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalView
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.viewinterop.AndroidView
import androidx.core.content.ContextCompat
import androidx.lifecycle.compose.LocalLifecycleOwner
import com.stephhoang.smartdoc.AppModel
import com.stephhoang.smartdoc.banin.TrungTamTripod
import kotlinx.coroutines.suspendCancellableCoroutine
import java.io.File
import java.util.concurrent.Executor
import java.util.concurrent.Executors
import kotlin.coroutines.resume
import kotlin.coroutines.resumeWithException

/**
 * Chế độ tripod (máy chủ trung tâm): điện thoại gắn trên giá, camera xem trước toàn màn hình, màn hình luôn sáng. Máy tính bấm Chụp
 * trên trang Tiếp nhận / Nhập đơn → điện thoại chụp một ảnh độ phân giải đầy đủ và gửi vào đúng đích máy tính đã chọn
 * ([TrungTamTripod]). Thoát màn là tắt chế độ tripod; máy khác bật tripod hay phiên hết hạn thì màn tự đóng và báo câu máy chủ trả.
 */
@Composable
fun TripodScreen(model: AppModel, nav: Nav) {
    val context = rememberContext()
    val owner = LocalLifecycleOwner.current
    var granted by remember { mutableStateOf(ContextCompat.checkSelfPermission(context, Manifest.permission.CAMERA) == PackageManager.PERMISSION_GRANTED) }
    val ask = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { granted = it }
    LaunchedEffect(Unit) { if (!granted) ask.launch(Manifest.permission.CAMERA) }
    DarkSystemBars()
    if (!granted) {
        Column(Modifier.fillMaxSize().background(Color.Black).statusBarsPadding().padding(32.dp), verticalArrangement = Arrangement.Center,
            horizontalAlignment = Alignment.CenterHorizontally) {
            Text("Chế độ tripod cần quyền dùng camera.", color = Color.White, textAlign = TextAlign.Center)
            TextButton({ ask.launch(Manifest.permission.CAMERA) }) { Text("Cho phép camera") }
            TextButton({ nav.pop() }) { Text("Quay lại") }
        }
        return
    }
    val tripod = remember { runCatching { model.banin.tripod() } }
    tripod.exceptionOrNull()?.let { e ->
        LaunchedEffect(Unit) { model.say(e.message); nav.pop() }
        return
    }
    val runner = tripod.getOrThrow()
    val banin by model.banin.ui.collectAsState()

    // màn hình không tắt khi điện thoại đứng yên trên giá
    val view = LocalView.current
    DisposableEffect(view) {
        view.keepScreenOn = true
        onDispose { view.keepScreenOn = false }
    }

    val capture = remember {
        ImageCapture.Builder().setCaptureMode(ImageCapture.CAPTURE_MODE_MAXIMIZE_QUALITY)
            .setResolutionSelector(ResolutionSelector.Builder().setAspectRatioStrategy(AspectRatioStrategy.RATIO_4_3_FALLBACK_AUTO_STRATEGY).build())
            .build()
    }
    val exec = remember { Executors.newSingleThreadExecutor() }
    /** Cỡ ảnh ImageCapture sẽ chụp (đã gắn camera); null khi camera chưa mở. */
    var shotSize by remember { mutableStateOf<Size?>(null) }
    var ui by remember { mutableStateOf(TrungTamTripod.Ui("Đang mở camera…")) }

    DisposableEffect(owner) {
        onDispose {
            model.banin.tripodOff(runner)
            val f = ProcessCameraProvider.getInstance(context)
            if (f.isDone) runCatching { f.get().unbindAll() }
            exec.shutdown()
        }
    }

    LaunchedEffect(shotSize) {
        val s = shotSize ?: return@LaunchedEffect
        val why = runner.run(s.width, s.height, { takeJpeg(capture, exec, context.cacheDir) }) { ui = it }
        model.say(why)
        nav.pop()
    }

    Box(Modifier.fillMaxSize().background(Color.Black)) {
        AndroidView(modifier = Modifier.fillMaxSize(), factory = { ctx ->
            val pv = PreviewView(ctx).apply { scaleType = PreviewView.ScaleType.FIT_CENTER }
            val future = ProcessCameraProvider.getInstance(ctx)
            future.addListener({
                val provider = future.get()
                val ratio = ResolutionSelector.Builder().setAspectRatioStrategy(AspectRatioStrategy.RATIO_4_3_FALLBACK_AUTO_STRATEGY).build()
                val preview = Preview.Builder().setResolutionSelector(ratio).build().also { it.surfaceProvider = pv.surfaceProvider }
                provider.unbindAll()
                runCatching { provider.bindToLifecycle(owner, CameraSelector.DEFAULT_BACK_CAMERA, preview, capture) }
                    .onSuccess { shotSize = capture.resolutionInfo?.resolution ?: Size(0, 0) }
                    .onFailure { ui = TrungTamTripod.Ui("Không mở được camera sau", warn = true) }
            }, ContextCompat.getMainExecutor(ctx))
            pv
        })

        // trên: tên chế độ + địa bàn, nút Thoát
        Row(Modifier.fillMaxWidth().statusBarsPadding().background(Color.Black.copy(alpha = 0.45f)).padding(horizontal = 8.dp, vertical = 4.dp),
            verticalAlignment = Alignment.CenterVertically) {
            Box(Modifier.size(72.dp, 44.dp))
            Column(Modifier.weight(1f), horizontalAlignment = Alignment.CenterHorizontally) {
                Text("Chế độ tripod", color = Color.White, style = MaterialTheme.typography.titleMedium, maxLines = 1)
                Text(listOf(banin.settings.area, banin.settings.deviceName).filter { it.isNotBlank() }.joinToString(" · ").ifEmpty { "Máy chủ trung tâm" },
                    color = Color.White.copy(alpha = 0.6f), style = MaterialTheme.typography.bodySmall, maxLines = 1)
            }
            TextButton({ nav.pop() }, Modifier.size(72.dp, 44.dp)) { Text("Thoát", color = Color.White, fontWeight = FontWeight.SemiBold) }
        }

        // dưới: trạng thái, lệnh đang chụp, kết quả lệnh trước
        Column(Modifier.align(Alignment.BottomCenter).fillMaxWidth().navigationBarsPadding().padding(16.dp)
            .clip(RoundedCornerShape(14.dp)).background(Color.Black.copy(alpha = 0.6f)).padding(horizontal = 16.dp, vertical = 12.dp),
            horizontalAlignment = Alignment.CenterHorizontally) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                if (ui.label != null) {
                    CircularProgressIndicator(Modifier.size(18.dp), color = Color.White, strokeWidth = 2.dp)
                    Box(Modifier.size(8.dp))
                }
                Text(ui.line, color = if (ui.offline) Color(0xFFFFB86B) else Color.White, style = MaterialTheme.typography.bodyLarge,
                    fontWeight = FontWeight.Medium, textAlign = TextAlign.Center)
            }
            ui.label?.let { Text(it, color = Color.White, style = MaterialTheme.typography.titleMedium, textAlign = TextAlign.Center, modifier = Modifier.padding(top = 4.dp)) }
            ui.last?.let {
                Text(it, color = if (ui.warn) Color(0xFFFFB86B) else Color(0xFF7EE2A8), style = MaterialTheme.typography.bodySmall,
                    textAlign = TextAlign.Center, maxLines = 3, modifier = Modifier.padding(top = 4.dp))
            }
            if (ui.label == null && ui.last == null && !ui.offline) Text("Đặt máy trên giá, hướng camera vào giấy. Bấm Chụp trên máy tính.",
                color = Color.White.copy(alpha = 0.6f), style = MaterialTheme.typography.bodySmall, textAlign = TextAlign.Center,
                modifier = Modifier.padding(top = 4.dp))
        }
    }
}

/**
 * Chụp một ảnh tĩnh độ phân giải đầy đủ → byte JPEG máy ảnh ghi (giữ thẻ EXIF hướng ảnh; máy chủ tự xoay theo EXIF). Ghi qua file
 * tạm trong bộ đệm của app rồi xóa.
 */
private suspend fun takeJpeg(capture: ImageCapture, exec: Executor, dir: File): ByteArray = suspendCancellableCoroutine { cont ->
    val file = File(dir, "tripod-${System.nanoTime()}.jpg")
    capture.takePicture(ImageCapture.OutputFileOptions.Builder(file).build(), exec, object : ImageCapture.OnImageSavedCallback {
        override fun onImageSaved(r: ImageCapture.OutputFileResults) {
            val bytes = runCatching { file.readBytes() }
            file.delete()
            bytes.fold({ cont.resume(it) }, { cont.resumeWithException(IllegalStateException("không đọc được ảnh vừa chụp")) })
        }

        override fun onError(e: ImageCaptureException) {
            file.delete()
            cont.resumeWithException(IllegalStateException("máy ảnh báo lỗi ${e.imageCaptureError}"))
        }
    })
}
