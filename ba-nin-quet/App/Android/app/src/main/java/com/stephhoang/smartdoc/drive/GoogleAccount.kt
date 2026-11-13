package com.stephhoang.smartdoc.drive

import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import com.google.android.gms.auth.api.identity.AuthorizationRequest
import com.google.android.gms.auth.api.identity.AuthorizationResult
import com.google.android.gms.auth.api.identity.Identity
import com.google.android.gms.common.api.Scope
import com.google.android.gms.tasks.Tasks
import com.stephhoang.smartdoc.core.drive.DriveClient
import com.stephhoang.smartdoc.core.drive.DriveError
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.withContext
import java.util.concurrent.TimeUnit

/**
 * Đăng nhập Google cho Drive bằng `AuthorizationClient` của Play Services: Google nhận app theo tên gói + SHA-1 khóa ký đăng ký
 * trong Google Cloud của kho, không có mã client trong app. Xin quyền theo việc: xem bản đồ chỉ cần đọc, tải lên mới xin cả `drive`.
 */
class GoogleAccount(private val context: Context) {
    companion object {
        const val DRIVE_READONLY = "https://www.googleapis.com/auth/drive.readonly"
        /** Cả `drive` như iPhone / Bá Nin trên máy tính: thấy được thư mục ngày / thôn đồng nghiệp đã tạo. */
        const val DRIVE = "https://www.googleapis.com/auth/drive"
        val READ = listOf(DRIVE_READONLY)
        val WRITE = listOf(DRIVE)
    }

    private val prefs = context.getSharedPreferences("google", Context.MODE_PRIVATE)
    private val _email = MutableStateFlow(prefs.getString("email", null) ?: context.getSharedPreferences("maps", Context.MODE_PRIVATE).getString("email", null))
    val email: StateFlow<String?> = _email.asStateFlow()

    private val auth get() = Identity.getAuthorizationClient(context)
    private fun request(scopes: List<String>) = AuthorizationRequest.builder().setRequestedScopes(scopes.map(::Scope)).build()

    /** Xin quyền: `null` khi đã có (không cần hỏi), không thì PendingIntent mở màn chọn tài khoản / đồng ý của Google. */
    suspend fun authorize(scopes: List<String>): PendingIntent? = withContext(Dispatchers.IO) {
        val r = Tasks.await(auth.authorize(request(scopes)), 60, TimeUnit.SECONDS)
        if (r.hasResolution()) r.pendingIntent else { afterAuth(r, scopes); null }
    }

    /** Kết quả màn đồng ý của Google. */
    suspend fun finishAuthorize(data: Intent?, scopes: List<String>) = withContext(Dispatchers.IO) {
        val r = runCatching { auth.getAuthorizationResultFromIntent(data) }.getOrElse { throw DriveError("Chưa đăng nhập Google", auth = true) }
        afterAuth(r, scopes)
    }

    private fun afterAuth(r: AuthorizationResult, scopes: List<String>) {
        if (r.accessToken == null) throw DriveError("Chưa đăng nhập Google", auth = true)
        runCatching { client(scopes).email() }.getOrNull()?.takeIf { it.isNotEmpty() }?.let { e ->
            prefs.edit().putString("email", e).apply(); _email.value = e
        }
    }

    /** Token cho một lượt gọi Drive; quyền đã cấp thì Google trả ngay, chưa (hoặc bị thu hồi) thì báo đăng nhập lại. */
    fun token(scopes: List<String>): String {
        val r = Tasks.await(auth.authorize(request(scopes)), 60, TimeUnit.SECONDS)
        return r.accessToken.takeIf { !r.hasResolution() } ?: throw DriveError("Cần đăng nhập Google lại", auth = true)
    }

    fun client(scopes: List<String>) = DriveClient({ token(scopes) })
}
