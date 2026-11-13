package com.stephhoang.smartdoc.ui

import android.graphics.Bitmap
import android.util.LruCache
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.foundation.layout.Box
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

val Accent = Color(0xFF1F6FEB)
val Green = Color(0xFF1F9D55)
val Amber = Color(0xFFE3A008)
val Orange = Color(0xFFE8590C)

@Composable
fun SmartDocTheme(content: @Composable () -> Unit) {
    val scheme = if (isSystemInDarkTheme()) darkColorScheme(primary = Color(0xFF6EA8FE))
    else lightColorScheme(primary = Accent, surface = Color(0xFFFDFDFE), background = Color(0xFFF5F6F8),
        primaryContainer = Color(0xFFDCE8FD), onPrimaryContainer = Color(0xFF0B2E66),
        secondaryContainer = Color(0xFFDCE8FD), onSecondaryContainer = Color(0xFF0B2E66),
        surfaceContainer = Color(0xFFEFF2F6), surfaceContainerHighest = Color(0xFFE6EAF0), surfaceContainerLow = Color(0xFFF7F8FA),
        surfaceVariant = Color(0xFFE6EAF0))
    MaterialTheme(colorScheme = scheme, content = content)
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

@Composable
fun Chip(text: String, color: Color, modifier: Modifier = Modifier) {
    Text(text, color = Color.White, fontSize = 12.sp, fontWeight = FontWeight.Medium,
        modifier = modifier.clip(RoundedCornerShape(50)).background(color).padding(horizontal = 8.dp, vertical = 2.dp))
}
