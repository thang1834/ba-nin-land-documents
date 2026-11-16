package com.stephhoang.smartdoc.map

import android.content.Context
import android.graphics.BitmapFactory
import android.util.LruCache
import androidx.compose.ui.graphics.ImageBitmap
import androidx.compose.ui.graphics.asImageBitmap
import com.stephhoang.smartdoc.BuildConfig
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import kotlinx.coroutines.sync.Semaphore
import kotlinx.coroutines.sync.withPermit
import okhttp3.Cache
import okhttp3.OkHttpClient
import okhttp3.Request
import java.io.File
import java.util.concurrent.TimeUnit

/**
 * Ô ảnh nền (vệ tinh / đường phố) của tab Bản đồ: tải qua mạng, nhớ ảnh đã giải mã trong RAM và tệp trên đĩa (bộ đệm HTTP 200 MB trong
 * cache của app — xem lại chỗ cũ không tải lại khi máy chủ ảnh cho giữ). Chỉ tải ô đang cần ([want]); mất mạng thì báo [offline], thửa
 * vẫn vẽ trên nền trống. Mỗi ô tải xong tăng [version] để màn hình vẽ lại.
 */
class TileLoader(context: Context, private val scope: CoroutineScope) {
    private val http = OkHttpClient.Builder()
        .cache(Cache(File(context.cacheDir, "ban_do_nen"), 200L shl 20))
        .connectTimeout(10, TimeUnit.SECONDS).readTimeout(20, TimeUnit.SECONDS)
        // OpenStreetMap đòi tên app trong User-Agent (chính sách dùng ô ảnh)
        .addInterceptor { c -> c.proceed(c.request().newBuilder().header("User-Agent", "BaNinQuet/${BuildConfig.VERSION_NAME} (Android)").build()) }
        .build()
    private val mem = object : LruCache<String, ImageBitmap>(48 shl 20) {
        override fun sizeOf(key: String, value: ImageBitmap) = value.width * value.height * 4
    }
    private val pending = HashSet<String>()
    private val failedAt = HashMap<String, Long>()
    private var wanted: Set<String> = emptySet()
    private var retrying = false
    private val slots = Semaphore(6)
    private val _version = MutableStateFlow(0)
    val version: StateFlow<Int> = _version.asStateFlow()
    private val _offline = MutableStateFlow(false)
    /** Lần tải gần nhất hỏng (mất mạng / máy chủ ảnh từ chối). */
    val offline: StateFlow<Boolean> = _offline.asStateFlow()

    fun cached(url: String): ImageBitmap? = mem.get(url)

    /** Các ô màn hình đang cần: ô chưa có thì tải; ô đã xếp hàng mà không còn cần thì bỏ. */
    fun want(urls: Collection<String>) {
        val now = System.currentTimeMillis()
        val start = synchronized(this) {
            wanted = urls.toHashSet()
            urls.filter { u -> mem.get(u) == null && u !in pending && (failedAt[u]?.let { now - it > RETRY_MS } ?: true) }.also { pending += it }
        }
        for (u in start) scope.launch(Dispatchers.IO) {
            slots.withPermit {
                if (synchronized(this@TileLoader) { u !in wanted }) return@withPermit
                runCatching {
                    http.newCall(Request.Builder().url(u).build()).execute().use { r ->
                        check(r.isSuccessful) { "HTTP ${r.code}" }
                        BitmapFactory.decodeStream(r.body.byteStream())?.asImageBitmap() ?: error("ảnh hỏng")
                    }
                }.onSuccess { img ->
                    mem.put(u, img); _offline.value = false; _version.update { it + 1 }
                }.onFailure { synchronized(this@TileLoader) { failedAt[u] = System.currentTimeMillis() }; _offline.value = true; retryLater() }
            }
            synchronized(this@TileLoader) { pending -= u }
        }
    }

    /** Ô hỏng thử lại sau [RETRY_MS]: màn hình vẽ lại (tăng [version]) để hỏi lại ô đang cần — có mạng lại thì nền tự hiện. */
    private fun retryLater() {
        if (synchronized(this) { retrying.also { retrying = true } }) return
        scope.launch { delay(RETRY_MS + 500); synchronized(this@TileLoader) { retrying = false }; _version.update { it + 1 } }
    }

    private companion object { const val RETRY_MS = 15_000L }
}
