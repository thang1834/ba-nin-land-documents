package com.stephhoang.smartdoc.ui

import androidx.compose.material.icons.filled.CameraAlt
import androidx.compose.material.icons.filled.Crop
import androidx.compose.material.icons.filled.LibraryAdd
import android.Manifest
import android.content.pm.PackageManager
import android.media.AudioManager
import android.media.ToneGenerator
import android.os.Build
import android.os.VibrationEffect
import android.os.Vibrator
import android.util.Size
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.camera.core.CameraSelector
import androidx.camera.core.ImageAnalysis
import androidx.camera.core.ImageCapture
import androidx.camera.core.ImageCaptureException
import androidx.camera.core.Preview
import androidx.camera.core.resolutionselector.AspectRatioStrategy
import androidx.camera.core.resolutionselector.ResolutionSelector
import androidx.camera.lifecycle.ProcessCameraProvider
import androidx.camera.view.PreviewView
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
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
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material3.Icon
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.layout.ContentScale
import androidx.lifecycle.compose.LocalLifecycleOwner
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.viewinterop.AndroidView
import androidx.core.content.ContextCompat
import com.stephhoang.smartdoc.AppModel
import com.stephhoang.smartdoc.CaptureTarget
import com.stephhoang.smartdoc.MainActivity
import com.stephhoang.smartdoc.Shot
import com.stephhoang.smartdoc.core.DocumentKind
import com.stephhoang.smartdoc.core.image.LiveVerdict
import com.stephhoang.smartdoc.core.image.PaperFinder
import com.stephhoang.smartdoc.core.image.Pt
import com.stephhoang.smartdoc.media.Images
import kotlinx.coroutines.launch
import java.io.File
import java.util.concurrent.Executors
import java.util.concurrent.atomic.AtomicReference

/** Khung giấy trên ảnh phân tích: tứ giác chuẩn hóa 0…1 theo khung đã xoay đúng chiều, và màu / lời. */
private data class Live(val quad: List<Pt>?, val verdict: LiveVerdict.Verdict, val frameAspect: Float)

private const val LIVE_PX = 360
/** Khung ngắm GCN: GcnFinder chỉnh theo ảnh 1000 px, ảnh quá nhỏ thì mép giấy mỏng khó đo — dò trên 640 px (cỡ ảnh phân tích). */
private const val GCN_LIVE_PX = 640

@Composable
fun CameraScreen(model: AppModel, start: CaptureTarget, nav: Nav, raw: String? = null) {
    val context = rememberContext()
    val owner = LocalLifecycleOwner.current
    val scope = rememberCoroutineScope()
    var granted by remember { mutableStateOf(ContextCompat.checkSelfPermission(context, Manifest.permission.CAMERA) == PackageManager.PERMISSION_GRANTED) }
    val ask = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { granted = it }
    androidx.compose.runtime.LaunchedEffect(Unit) { if (!granted) ask.launch(Manifest.permission.CAMERA) }
    DarkSystemBars()
    if (!granted) {
        Column(Modifier.fillMaxSize().background(Color.Black).statusBarsPadding().padding(32.dp), verticalArrangement = Arrangement.Center,
            horizontalAlignment = Alignment.CenterHorizontally) {
            Text("Bá Nin Quét cần quyền dùng camera để chụp hồ sơ.", color = Color.White, textAlign = TextAlign.Center)
            TextButton({ ask.launch(Manifest.permission.CAMERA) }) { Text("Cho phép camera") }
            TextButton({ nav.pop() }) { Text("Quay lại") }
        }
        return
    }

    var target by remember { mutableStateOf(start) }
    val banin by model.banin.ui.collectAsState()
    var cropOn by remember { mutableStateOf(model.cropOn) }
    var live by remember { mutableStateOf<Live?>(null) }
    var saving by remember { mutableStateOf(false) }
    var ready by remember { mutableStateOf(false) }
    var last by remember { mutableStateOf<Shot?>(null) }
    var count by remember { mutableIntStateOf(0) }
    val kindRef = remember { AtomicReference(target.kind) }
    val cropRef = remember { AtomicReference(cropOn) }
    kindRef.set(target.kind); cropRef.set(cropOn)
    val capture = remember {
        ImageCapture.Builder().setCaptureMode(ImageCapture.CAPTURE_MODE_MAXIMIZE_QUALITY)
            .setResolutionSelector(ResolutionSelector.Builder().setAspectRatioStrategy(AspectRatioStrategy.RATIO_4_3_FALLBACK_AUTO_STRATEGY).build())
            .build()
    }
    val analysisExec = remember { Executors.newSingleThreadExecutor() }
    val tone = remember { runCatching { ToneGenerator(AudioManager.STREAM_NOTIFICATION, 60) }.getOrNull() }

    DisposableEffect(owner) {
        onDispose {
            val f = ProcessCameraProvider.getInstance(context)
            if (f.isDone) runCatching { f.get().unbindAll() }
            analysisExec.shutdown()
            tone?.release()
        }
    }

    fun feedback(warn: Boolean) {
        val v = context.getSystemService(Vibrator::class.java)
        if (v != null && Build.VERSION.SDK_INT >= 26) {
            v.vibrate(if (warn) VibrationEffect.createWaveform(longArrayOf(0, 60, 80, 60), -1) else VibrationEffect.createOneShot(40, 120))
        }
        tone?.startTone(if (warn) ToneGenerator.TONE_PROP_NACK else ToneGenerator.TONE_PROP_ACK, 150)
    }

    fun shoot() {
        if (saving || !ready) return
        saving = true
        val file = File(context.cacheDir, "shot-${System.nanoTime()}.jpg")
        capture.takePicture(ImageCapture.OutputFileOptions.Builder(file).build(), ContextCompat.getMainExecutor(context),
            object : ImageCapture.OnImageSavedCallback {
                override fun onImageSaved(r: ImageCapture.OutputFileResults) {
                    if (raw != null) {
                        // Ảnh căn cước cho đơn trên máy tính: gửi thẳng (máy chủ tự cắt thẻ, đọc QR), không lưu vào lô.
                        scope.launch {
                            val (_, formId, type) = raw.split(":")
                            val bytes = kotlinx.coroutines.withContext(kotlinx.coroutines.Dispatchers.Default) {
                                Images.decode(file.readBytes(), 4000)?.let { Images.jpeg(it, 92) }
                            }
                            file.delete()
                            runCatching { model.banin.formPhoto(formId, type, bytes ?: error("Ảnh hỏng — chụp lại"), png = false) }
                                .onSuccess { s ->
                                    val got = s.photos[type]
                                    val warn = got == null || !got.first || got.second.isNotEmpty()
                                    feedback(warn)
                                    model.say(if (!warn) "Đã gửi ${if (type == "truoc") "mặt trước" else "mặt sau"} — đạt"
                                        else "Đã gửi, nên chụp lại: " + (listOfNotNull("không thấy viền thẻ".takeIf { got?.first != true }) + got?.second.orEmpty()).joinToString(", "))
                                    if (!warn) nav.pop()
                                }
                                .onFailure { model.say(it.message ?: "Chưa gửi được ảnh — chụp lại") }
                            saving = false
                        }
                        return
                    }
                    scope.launch {
                        val shot = runCatching { model.saveShot(target, file.readBytes()) }.getOrNull()
                        file.delete()
                        if (shot != null) {
                            target = target.copy(batchId = shot.batchId, caseId = shot.caseId)
                            last = shot; count++
                            feedback(shot.warnings.isNotEmpty() || shot.keptReason != null)
                        } else model.say("Chưa lưu được ảnh — chụp lại")
                        saving = false
                    }
                }
                override fun onError(e: ImageCaptureException) {
                    file.delete(); saving = false
                    model.say("Camera không chụp được (${e.imageCaptureError}) — thử lại")
                }
            })
    }

    val activity = context as? MainActivity
    DisposableEffect(activity) {
        activity?.volumeShutter = { shoot() }
        onDispose { activity?.volumeShutter = null }
    }

    // Chụp căn cước cho đơn làm trên điện thoại: chỉ GT, không gửi Bá Nin, không có hồ sơ kế.
    val formCase = model.batch(start.batchId)?.isLandForm == true
    val batches by model.batches.collectAsState()
    val record = target.caseId?.let { id -> batches.firstOrNull { it.id == target.batchId }?.cases?.firstOrNull { it.id == id } }
    // Như `CameraScreen.swift` của iPhone: nền đen, thanh trên (tên hồ sơ, GCN n · GT n, Xong), khung hình giữa, dưới là
    // dòng báo, ảnh vừa chụp, nút chụp vòng trắng, hồ sơ kế.
    Column(Modifier.fillMaxSize().background(Color.Black)) {
        Row(Modifier.fillMaxWidth().statusBarsPadding().padding(horizontal = 8.dp, vertical = 4.dp), verticalAlignment = Alignment.CenterVertically) {
            Box(Modifier.size(72.dp, 44.dp))
            Column(Modifier.weight(1f), horizontalAlignment = Alignment.CenterHorizontally) {
                val gt = record?.gtPages?.size ?: 0
                val (title, sub) = when {
                    raw != null -> "Căn cước" to (if (raw.endsWith(":truoc")) "Mặt trước · gửi thẳng về máy tính" else "Mặt sau · gửi thẳng về máy tính")
                    formCase -> (record?.form?.title?.takeIf { it.isNotBlank() } ?: "Căn cước") to
                        (when (gt) { 0 -> "Mặt trước"; 1 -> "Mặt sau"; else -> "Đủ hai mặt" })
                    else -> (record?.displayName ?: "Hồ sơ mới") to (record?.let { "GCN ${it.gcnPages.size} · GT $gt" } ?: "Chụp bìa GCN trước")
                }
                Text(title, color = Color.White, style = androidx.compose.material3.MaterialTheme.typography.titleMedium, maxLines = 1)
                Text(sub, color = Color.White.copy(alpha = 0.6f), style = androidx.compose.material3.MaterialTheme.typography.bodySmall, maxLines = 1)
            }
            TextButton({ nav.pop() }, Modifier.size(72.dp, 44.dp)) {
                Text(if (count > 0) "Xong" else "Đóng", color = Color.White, fontWeight = FontWeight.SemiBold)
            }
        }
        // Loại giấy (phân đoạn như iOS) và Cắt theo giấy (viên, bật thì vàng như nút của camera iPhone)
        Row(Modifier.fillMaxWidth().padding(vertical = 6.dp), horizontalArrangement = Arrangement.Center, verticalAlignment = Alignment.CenterVertically) {
            if (!formCase && raw == null) {
                Row(Modifier.clip(RoundedCornerShape(9.dp)).background(Color.White.copy(alpha = 0.16f)).padding(2.dp)) {
                    for (k in DocumentKind.entries) {
                        val on = target.kind == k
                        Text(k.raw, color = if (on) Color.Black else Color.White, fontWeight = FontWeight.SemiBold,
                            modifier = Modifier.clip(RoundedCornerShape(7.dp)).background(if (on) Color.White else Color.Transparent)
                                .clickable { target = target.copy(kind = k) }.padding(horizontal = 22.dp, vertical = 6.dp))
                    }
                }
                Box(Modifier.size(12.dp))
            }
            val yellow = Color(0xFFFFD60A)
            Row(Modifier.clip(CircleShape).background(Color.White.copy(alpha = 0.16f)).clickable { cropOn = !cropOn; model.cropOn = cropOn }
                .padding(horizontal = 12.dp, vertical = 7.dp), verticalAlignment = Alignment.CenterVertically) {
                Icon(Icons.Filled.Crop, null, tint = if (cropOn) yellow else Color.White, modifier = Modifier.size(18.dp))
                Box(Modifier.size(6.dp))
                Text("Cắt theo giấy", color = if (cropOn) yellow else Color.White,
                    style = androidx.compose.material3.MaterialTheme.typography.bodyMedium, fontWeight = FontWeight.Medium)
            }
        }
        Box(Modifier.weight(1f).fillMaxWidth()) {
            AndroidView(modifier = Modifier.fillMaxSize(), factory = { ctx ->
                val view = PreviewView(ctx).apply { scaleType = PreviewView.ScaleType.FIT_CENTER }
                val future = ProcessCameraProvider.getInstance(ctx)
                future.addListener({
                    val provider = future.get()
                    val ratio = ResolutionSelector.Builder().setAspectRatioStrategy(AspectRatioStrategy.RATIO_4_3_FALLBACK_AUTO_STRATEGY).build()
                    val preview = Preview.Builder().setResolutionSelector(ratio).build().also { it.surfaceProvider = view.surfaceProvider }
                    val analysis = ImageAnalysis.Builder().setResolutionSelector(ratio)
                        .setBackpressureStrategy(ImageAnalysis.STRATEGY_KEEP_ONLY_LATEST)
                        .setOutputImageFormat(ImageAnalysis.OUTPUT_IMAGE_FORMAT_RGBA_8888).build()
                    var lastRun = 0L
                    analysis.setAnalyzer(analysisExec) { proxy ->
                        proxy.use {
                            val now = System.currentTimeMillis()
                            if (now - lastRun < 250) return@use
                            lastRun = now
                            val kind = kindRef.get()
                            val px = if (kind == DocumentKind.GT) LIVE_PX else GCN_LIVE_PX
                            val frame = Images.rotate(Images.fit(it.toBitmap(), px), it.imageInfo.rotationDegrees)
                            val rgb = Images.toRgb(frame)
                            val found = if (kind == DocumentKind.GT) PaperFinder.findCard(rgb, px) else PaperFinder.findPaper(rgb, px)
                            val mp = capture.resolutionInfo?.resolution?.let { s: Size -> s.width.toDouble() * s.height / 1e6 } ?: 12.0
                            val verdict = LiveVerdict.of(found, kind, frame.width, frame.height, mp, cropRef.get())
                            live = Live(found.quad?.map { q -> Pt(q.x / frame.width, q.y / frame.height) }, verdict, frame.width.toFloat() / frame.height)
                        }
                    }
                    provider.unbindAll()
                    runCatching { provider.bindToLifecycle(owner, CameraSelector.DEFAULT_BACK_CAMERA, preview, capture, analysis) }
                        .onSuccess { ready = true }
                        .onFailure { model.say("Không mở được camera sau") }
                }, ContextCompat.getMainExecutor(ctx))
                view
            })

            // Khung giấy: vẽ theo cùng cách PreviewView FIT_CENTER đặt khung hình.
            Canvas(Modifier.fillMaxSize()) {
                val l = live ?: return@Canvas
                val q = l.quad ?: return@Canvas
                val viewAspect = size.width / size.height
                val (w, h) = if (l.frameAspect > viewAspect) size.width to size.width / l.frameAspect else size.height * l.frameAspect to size.height
                val ox = (size.width - w) / 2; val oy = (size.height - h) / 2
                val path = Path().apply {
                    q.forEachIndexed { i, p -> val o = Offset(ox + p.x.toFloat() * w, oy + p.y.toFloat() * h); if (i == 0) moveTo(o.x, o.y) else lineTo(o.x, o.y) }
                    close()
                }
                val color = toneColor(l.verdict.tone)
                drawPath(path, color.copy(alpha = 0.18f))
                drawPath(path, color, style = Stroke(width = 4.dp.toPx()))
            }

            // Lời nhắc trên khung hình: viên nhỏ giữa trên (như nhãn của camera iPhone)
            Column(Modifier.align(Alignment.TopCenter).padding(top = 8.dp, start = 16.dp, end = 16.dp), horizontalAlignment = Alignment.CenterHorizontally) {
                if (raw == null && !formCase && banin.settings.paired && banin.settings.autoSend) {
                    val sending = target.caseId?.let { banin.links[it] } != null || target.caseId == null
                    Text(if (sending) "Gửi về Bá Nin · thôn ${banin.settings.village ?: "chưa chọn"}" else "Hồ sơ này chưa gửi về Bá Nin",
                        color = Color.White, style = androidx.compose.material3.MaterialTheme.typography.bodySmall,
                        modifier = Modifier.clip(CircleShape).background(Color.Black.copy(alpha = 0.55f)).padding(horizontal = 12.dp, vertical = 5.dp))
                }
                live?.verdict?.takeIf { it.text.isNotEmpty() }?.let {
                    Text(it.text, color = if (it.tone == LiveVerdict.Tone.WHITE) Color.Black else Color.White, textAlign = TextAlign.Center,
                        style = androidx.compose.material3.MaterialTheme.typography.bodyMedium, fontWeight = FontWeight.Medium,
                        modifier = Modifier.padding(top = 6.dp).clip(RoundedCornerShape(8.dp)).background(toneColor(it.tone).copy(alpha = 0.9f))
                            .padding(horizontal = 12.dp, vertical = 5.dp))
                }
            }
        }

        // Dưới: dòng báo, kết quả ảnh vừa chụp, rồi ảnh vừa chụp · nút chụp · hồ sơ kế
        Column(Modifier.fillMaxWidth().navigationBarsPadding().padding(top = 10.dp, bottom = 12.dp), horizontalAlignment = Alignment.CenterHorizontally) {
            val message by model.message.collectAsState()
            message?.let {
                Text(it, color = Color(0xFFFFB86B), style = androidx.compose.material3.MaterialTheme.typography.bodySmall, textAlign = TextAlign.Center,
                    maxLines = 3, modifier = Modifier.padding(horizontal = 24.dp, vertical = 2.dp))
                androidx.compose.runtime.LaunchedEffect(it) { kotlinx.coroutines.delay(4000); model.say(null) }
            }
            // Ảnh không cắt được theo giấy (giữ toàn ảnh) không còn hiện chữ xanh "Đạt": báo cam + rung / tiếng như ảnh cần xem lại (19/11/2026)
            last?.let { s ->
                val kept = s.keptReason?.let { " · giữ toàn ảnh ($it)" } ?: ""
                val dat = s.warnings.isEmpty() && s.keptReason == null
                Text(when {
                    dat -> "Đạt · %.1f MP".format(s.page.megapixels)
                    s.warnings.isEmpty() -> "Chưa cắt được theo giấy (${s.keptReason}) — giữ toàn ảnh · %.1f MP".format(s.page.megapixels)
                    else -> "Nên chụp lại — " + s.warnings.joinToString(", ") + kept
                },
                    color = if (dat) Color(0xFF7EE2A8) else Color(0xFFFFB86B), textAlign = TextAlign.Center,
                    style = androidx.compose.material3.MaterialTheme.typography.bodySmall, modifier = Modifier.padding(horizontal = 24.dp, vertical = 2.dp))
            }
            Row(Modifier.fillMaxWidth().padding(horizontal = 24.dp, vertical = 8.dp), verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.SpaceBetween) {
                Box(Modifier.size(64.dp), contentAlignment = Alignment.Center) {
                    last?.let { s -> PageImage(model.pageFile(s.batchId, s.page.file), 0, 200,
                        Modifier.size(52.dp).clip(RoundedCornerShape(8.dp)).border(1.dp, Color.White.copy(alpha = 0.5f), RoundedCornerShape(8.dp)), ContentScale.Crop) }
                }
                val enabled = !saving && ready
                Box(Modifier.size(74.dp).border(4.dp, Color.White, CircleShape).clickable(enabled = enabled) { shoot() }, contentAlignment = Alignment.Center) {
                    Box(Modifier.size(62.dp).clip(CircleShape).background(if (enabled) Color.White else Color.White.copy(alpha = 0.5f)), contentAlignment = Alignment.Center) {
                        if (saving || !ready) androidx.compose.material3.CircularProgressIndicator(Modifier.size(24.dp), color = Color.Black, strokeWidth = 2.5.dp)
                        else Icon(Icons.Filled.CameraAlt, "Chụp", tint = Color.Black, modifier = Modifier.size(28.dp))
                    }
                }
                val linked = target.caseId?.let { banin.links[it] }
                if (raw == null && !formCase) Column(Modifier.size(64.dp).clip(RoundedCornerShape(12.dp)).clickable(enabled = target.caseId != null && !saving) {
                    // Không bấm Hoàn tất (bỏ 20/11/2026): máy chủ tự coi hồ sơ là chụp xong khi 2 phút không nhận ảnh mới.
                    target = CaptureTarget(target.batchId, null, DocumentKind.GCN); last = null; count = 0
                }, horizontalAlignment = Alignment.CenterHorizontally, verticalArrangement = Arrangement.Center) {
                    val dim = if (target.caseId == null) 0.35f else 1f
                    Icon(Icons.Filled.LibraryAdd, "Hồ sơ kế tiếp", tint = Color.White.copy(alpha = dim), modifier = Modifier.size(28.dp))
                    Text("Hồ sơ kế", color = Color.White.copy(alpha = dim),
                        style = androidx.compose.material3.MaterialTheme.typography.labelSmall, maxLines = 1)
                } else Box(Modifier.size(64.dp))
            }
            Text(if (!ready) "Đang mở camera…" else if (raw != null) "Đặt thẻ trong khung, chụp ${if (raw.endsWith(":truoc")) "mặt trước" else "mặt sau"}"
                else if (formCase) "Đã lưu $count ảnh căn cước vào đơn · mặt trước rồi mặt sau"
                else if (target.caseId == null) "Hồ sơ mới · chụp bìa GCN trước" else "Đã lưu $count ảnh vào hồ sơ này · ${target.kind.raw}",
                color = Color.White.copy(alpha = 0.6f), style = androidx.compose.material3.MaterialTheme.typography.bodySmall)
        }
    }
}

private fun toneColor(t: LiveVerdict.Tone) = when (t) {
    LiveVerdict.Tone.GREEN -> Green
    LiveVerdict.Tone.YELLOW -> Amber
    LiveVerdict.Tone.ORANGE -> Orange
    LiveVerdict.Tone.WHITE -> Color.White
}
