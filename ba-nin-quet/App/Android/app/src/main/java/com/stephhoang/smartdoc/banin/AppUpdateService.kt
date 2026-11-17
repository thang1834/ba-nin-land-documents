package com.stephhoang.smartdoc.banin

import android.app.Application
import android.content.Context
import android.content.Intent
import androidx.core.content.FileProvider
import com.stephhoang.smartdoc.BuildConfig
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import java.io.File

/**
 * Tự cập nhật app từ máy chủ trung tâm: hỏi bản đang phát (lúc mở app khi đã đăng nhập — lặng lẽ; nút Kiểm tra bản mới — báo cả lỗi),
 * có bản mới hơn thì báo, người dùng bấm Cập nhật mới tải APK về bộ nhớ riêng của app (`<cacheDir>/update/`), kiểm tệp (băm SHA-256
 * khi máy chủ cho, rồi gói + mã bản) rồi mở trình
 * cài của Android (Android hỏi lại trước khi cài và tự kiểm chữ ký APK trùng khóa bản đang cài). Không tải ngầm, không tự cài.
 */
class AppUpdateService(private val app: Application, private val banin: BaNinService, private val scope: CoroutineScope) {
    data class Ui(
        val checking: Boolean = false,
        /** Bản máy chủ đang phát, mới hơn bản đang chạy. */
        val release: AppUpdate.Release? = null,
        /** Hộp "Có bản mới" đang mở. */
        val prompt: Boolean = false,
        /** Đang tải: số byte đã về. */
        val downloaded: Long? = null,
        /** APK đã tải và kiểm xong, chờ cài. */
        val apk: File? = null,
        /** Vừa tải xong theo lần bấm Cập nhật: hộp mở trình cài một lần. */
        val openInstaller: Boolean = false,
        /** Dòng dưới ô Kiểm tra bản mới (kết quả lần tự bấm). */
        val note: String = "",
        /** Lỗi tải / cài, hiện trong hộp. */
        val error: String? = null,
    )

    private val _ui = MutableStateFlow(Ui())
    val ui: StateFlow<Ui> = _ui.asStateFlow()
    private val dir = File(app.cacheDir, "update")

    private fun client() = AppUpdate(banin.store.settings().baseUrl ?: BuildConfig.TRUNG_TAM_URL)

    /** `manual`: người dùng bấm Kiểm tra bản mới — báo cả lỗi lẫn "đang dùng bản mới nhất"; lúc mở app thì lặng lẽ. */
    fun check(manual: Boolean) {
        val now = _ui.value
        if (now.checking || now.downloaded != null) return
        _ui.update { it.copy(checking = true, note = if (manual) "" else it.note) }
        scope.launch(Dispatchers.IO) {
            val found = runCatching { client().latest() }
            val r = found.getOrNull()?.takeIf { AppUpdate.isNewer(it.version, BuildConfig.VERSION_NAME) }
            if (found.isSuccess && r == null) dir.deleteRecursively()          // đã ở bản mới nhất: bỏ APK tải lần trước
            val ready = r?.let { apkFile(it) }?.takeIf { it.isFile && isNewerBuild(it) && runCatching { AppUpdate.matches(it, r.sha256) }.getOrDefault(false) }
            _ui.update {
                when {
                    found.isFailure -> it.copy(checking = false, note = if (manual) "Không hỏi được máy chủ về bản mới — kiểm mạng rồi thử lại" else it.note)
                    r == null -> it.copy(checking = false, release = null, prompt = false, apk = null, error = null,
                        note = if (manual) "Đang dùng bản mới nhất" else "")
                    else -> it.copy(checking = false, release = r, prompt = true, apk = ready, error = null, note = "")
                }
            }
        }
    }

    fun showPrompt(on: Boolean) = _ui.update { it.copy(prompt = on && it.release != null) }

    /** Người dùng bấm Cập nhật: tải APK, kiểm, rồi báo hộp mở trình cài. */
    fun download() {
        val r = _ui.value.release ?: return
        if (_ui.value.downloaded != null) return
        _ui.update { it.copy(downloaded = 0, error = null, apk = null) }
        scope.launch(Dispatchers.IO) {
            val file = apkFile(r)
            val result = runCatching {
                dir.listFiles()?.forEach { if (it != file) it.delete() }
                client().download(r, file) { n -> _ui.update { it.copy(downloaded = n) } }
            }
            val got = result.isSuccess
            val ok = got && isNewerBuild(file)
            if (got && !ok) file.delete()
            _ui.update {
                when {
                    ok -> it.copy(downloaded = null, apk = file, openInstaller = true)
                    got -> it.copy(downloaded = null, error = "Tệp tải về không cài đè được lên bản đang dùng — báo quản trị phát hành lại bản mới")
                    (result.exceptionOrNull() as? BaNinError)?.code == AppUpdate.HASH_MISMATCH ->
                        it.copy(downloaded = null, error = "Tệp tải về không khớp bản máy chủ phát (hỏng khi tải) — bấm Cập nhật lại")
                    else -> it.copy(downloaded = null, error = "Không tải được bản mới — kiểm mạng rồi bấm Cập nhật lại")
                }
            }
        }
    }

    fun installerOpened() = _ui.update { it.copy(openInstaller = false) }

    fun fail(message: String) = _ui.update { it.copy(error = message, openInstaller = false) }

    private fun apkFile(r: AppUpdate.Release) = File(dir, r.file)

    /** Tệp là APK của chính app này với mã bản lớn hơn bản đang chạy (tệp hỏng / tải dở / gói khác → false). */
    private fun isNewerBuild(file: File): Boolean = runCatching {
        val info = app.packageManager.getPackageArchiveInfo(file.path, 0) ?: return false
        info.packageName == app.packageName && androidx.core.content.pm.PackageInfoCompat.getLongVersionCode(info) > BuildConfig.VERSION_CODE
    }.getOrDefault(false)

    companion object {
        /** Mở trình cài của Android cho APK đã tải (qua FileProvider của app). */
        fun installIntent(context: Context, apk: File): Intent =
            Intent(Intent.ACTION_VIEW).setDataAndType(FileProvider.getUriForFile(context, context.packageName + ".files", apk),
                "application/vnd.android.package-archive").addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
    }
}
