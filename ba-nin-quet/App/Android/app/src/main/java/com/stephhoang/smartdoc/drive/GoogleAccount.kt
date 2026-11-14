package com.stephhoang.smartdoc.drive

import android.app.PendingIntent
import android.content.Context
import android.accounts.Account
import android.app.Activity
import android.content.Intent
import android.content.pm.PackageManager
import android.util.Log
import com.google.android.gms.auth.api.identity.AuthorizationRequest
import com.google.android.gms.auth.api.identity.AuthorizationResult
import com.google.android.gms.auth.api.identity.Identity
import com.google.android.gms.auth.api.identity.RevokeAccessRequest
import com.google.android.gms.common.api.ApiException
import com.google.android.gms.common.api.CommonStatusCodes
import com.google.android.gms.common.api.Scope
import com.google.android.gms.tasks.Tasks
import com.stephhoang.smartdoc.core.drive.DriveClient
import com.stephhoang.smartdoc.core.drive.DriveError
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.withContext
import java.security.MessageDigest
import java.util.concurrent.TimeUnit

/**
 * Đăng nhập Google cho Drive bằng `AuthorizationClient` của Play Services: Google nhận app theo tên gói + SHA-1 khóa ký đăng ký
 * trong Google Cloud của kho, không có mã client trong app. Xin quyền theo việc: xem bản đồ chỉ cần đọc, tải lên mới xin cả `drive`.
 */
class GoogleAccount(private val context: Context) {
    companion object {
        private const val TAG = "BaNinGoogle"
        const val UNREGISTERED = "Google chưa nhận app này: cần tạo OAuth client loại Android (tên gói + SHA-1 hiện ở Cài đặt → Google Drive) " +
            "trong Google Cloud của kho Bá Nin (mã lỗi 10)"
        const val CANCELLED = "Màn đăng nhập Google đã đóng mà chưa xong. Nếu chưa bấm huỷ thì thường là Google chưa nhận app " +
            "(chưa tạo OAuth client Android với tên gói + SHA-1 ở Cài đặt → Google Drive) hoặc Gmail chưa có trong Test users"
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

    /**
     * Kết quả màn chọn tài khoản / đồng ý của Google. Google từ chối app (chưa đăng ký tên gói + SHA-1) thì màn đó tự đóng ngay
     * hoặc trả mã lỗi — báo rõ lý do, không nói chung chung "chưa đăng nhập".
     */
    suspend fun finishAuthorize(resultCode: Int, data: Intent?, scopes: List<String>) = withContext(Dispatchers.IO) {
        if (data == null) {
            Log.w(TAG, "màn đăng nhập Google đóng, resultCode=$resultCode, không có dữ liệu")
            throw DriveError(if (resultCode == Activity.RESULT_CANCELED) CANCELLED else "Google không trả kết quả đăng nhập (mã $resultCode)", auth = true)
        }
        val r = try { auth.getAuthorizationResultFromIntent(data) } catch (e: ApiException) {
            Log.w(TAG, "getAuthorizationResultFromIntent: mã ${e.statusCode}")
            throw DriveError(byCode(e.statusCode), auth = true)
        }
        afterAuth(r, scopes)
    }

    /**
     * Bỏ Gmail đang dùng (thu hồi quyền Drive đã cấp cho app): lần đăng nhập sau Google hỏi chọn tài khoản lại. Bản đồ đã tải
     * về máy vẫn giữ.
     */
    suspend fun signOut() = withContext(Dispatchers.IO) {
        val e = _email.value
        if (e != null) runCatching {
            Tasks.await(auth.revokeAccess(RevokeAccessRequest.builder().setAccount(Account(e, "com.google"))
                .setScopes((READ + WRITE).map(::Scope)).build()), 30, TimeUnit.SECONDS)
        }.onFailure { Log.w(TAG, "revokeAccess: ${it.javaClass.simpleName}") }
        prefs.edit().remove("email").apply()
        context.getSharedPreferences("maps", Context.MODE_PRIVATE).edit().remove("email").apply()
        _email.value = null
        lastError.value = null
    }

    /** Lỗi đăng nhập gần nhất (giữ trên màn hình tới khi đăng nhập được), null khi chưa có lỗi. */
    val lastError = MutableStateFlow<String?>(null)

    /** Câu dễ hiểu cho lỗi đăng nhập / gọi Drive. */
    fun explain(e: Throwable): String {
        val api = e as? ApiException ?: e.cause as? ApiException
        if (api != null) { Log.w(TAG, "ApiException mã ${api.statusCode}"); return byCode(api.statusCode) }
        return (e as? DriveError)?.message ?: "Không đăng nhập được Google${e.message?.let { " ($it)" } ?: ""}"
    }

    private fun byCode(code: Int): String = when (code) {
        CommonStatusCodes.DEVELOPER_ERROR -> UNREGISTERED
        CommonStatusCodes.NETWORK_ERROR -> "Không có mạng để đăng nhập Google"
        CommonStatusCodes.CANCELED, 12501 -> CANCELLED
        CommonStatusCodes.SIGN_IN_REQUIRED -> "Cần chọn một tài khoản Google trên điện thoại (Cài đặt điện thoại → Tài khoản)"
        CommonStatusCodes.API_NOT_CONNECTED, CommonStatusCodes.SERVICE_DISABLED -> "Điện thoại thiếu hoặc tắt Google Play Services"
        else -> "Google báo lỗi đăng nhập (mã $code)"
    }

    /** Tên gói + SHA-1 khóa ký của bản app đang cài — đúng cặp phải đăng ký thành OAuth client Android trong Google Cloud. */
    val signingSha1: String? by lazy {
        runCatching {
            val cert = if (android.os.Build.VERSION.SDK_INT >= 28)
                context.packageManager.getPackageInfo(context.packageName, PackageManager.GET_SIGNING_CERTIFICATES).signingInfo!!.apkContentsSigners.first().toByteArray()
            else @Suppress("DEPRECATION") context.packageManager.getPackageInfo(context.packageName, PackageManager.GET_SIGNATURES).signatures!!.first().toByteArray()
            MessageDigest.getInstance("SHA-1").digest(cert).joinToString(":") { "%02X".format(it) }
        }.getOrNull()
    }
    val packageName: String get() = context.packageName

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
