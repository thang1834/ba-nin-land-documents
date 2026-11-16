package com.stephhoang.smartdoc.drive

import android.content.Context
import android.util.Log
import androidx.credentials.CredentialManager
import androidx.credentials.CustomCredential
import androidx.credentials.GetCredentialRequest
import androidx.credentials.exceptions.GetCredentialCancellationException
import androidx.credentials.exceptions.GetCredentialException
import androidx.credentials.exceptions.GetCredentialProviderConfigurationException
import androidx.credentials.exceptions.GetCredentialUnsupportedException
import androidx.credentials.exceptions.NoCredentialException
import com.google.android.libraries.identity.googleid.GetSignInWithGoogleOption
import com.google.android.libraries.identity.googleid.GoogleIdTokenCredential
import com.stephhoang.smartdoc.BuildConfig

/**
 * "Đăng nhập bằng Google" cho máy chủ trung tâm Bá Nin qua Credential Manager: hiện bảng chọn Gmail của Google (người dùng tự chọn,
 * app không tự chọn thay), lấy ID token có audience = client Web của máy chủ (`BuildConfig.GOOGLE_SERVER_CLIENT_ID`, đặt ở Gradle
 * `banin.googleServerClientId`). Google nhận app theo OAuth client loại Android (tên gói + SHA-1) trong cùng dự án Google Cloud với client
 * Web đó — cùng cơ chế với đăng nhập Drive ([GoogleAccount]).
 */
object GoogleIdLogin {
    private const val TAG = "BaNinGoogleId"

    /** Bản dựng có client Web của máy chủ → hiện nút Đăng nhập bằng Google; trống → chỉ còn ghép bằng mã QR. */
    val available: Boolean get() = BuildConfig.GOOGLE_SERVER_CLIENT_ID.isNotBlank()

    data class Result(val idToken: String, val email: String)

    /** Lỗi đăng nhập Google đã đổi sang câu tiếng Việt. */
    class Failure(message: String) : Exception(message)

    /** `context` phải là Activity (Credential Manager mở bảng chọn tài khoản trên nó). Ném [Failure]. */
    suspend fun signIn(context: Context): Result {
        val option = GetSignInWithGoogleOption.Builder(BuildConfig.GOOGLE_SERVER_CLIENT_ID).build()
        val request = GetCredentialRequest.Builder().addCredentialOption(option).build()
        val cred = try {
            CredentialManager.create(context).getCredential(context, request).credential
        } catch (e: GetCredentialException) {
            Log.w(TAG, "getCredential: ${e.type} ${e.message}")
            throw Failure(explain(e))
        }
        if (cred !is CustomCredential || cred.type != GoogleIdTokenCredential.TYPE_GOOGLE_ID_TOKEN_CREDENTIAL)
            throw Failure("Google trả về loại đăng nhập lạ — thử lại")
        val g = try {
            GoogleIdTokenCredential.createFrom(cred.data)
        } catch (e: Exception) {
            throw Failure("Không đọc được phiếu đăng nhập Google — thử lại")
        }
        return Result(g.idToken, g.email.orEmpty())
    }

    fun explain(e: GetCredentialException): String {
        val text = "${e.type} ${e.message}"
        return when {
            e is GetCredentialCancellationException -> CANCELLED
            // cấu hình sai (chưa có OAuth client Android đúng tên gói + SHA-1 trong cùng dự án với client Web) hiện qua mã 10 / 28444
            text.contains("28444") || text.contains("Developer console", ignoreCase = true) || text.contains("DEVELOPER_ERROR") -> UNREGISTERED
            e is NoCredentialException -> NO_ACCOUNT
            e is GetCredentialProviderConfigurationException || e is GetCredentialUnsupportedException ->
                "Điện thoại thiếu hoặc tắt Google Play Services — cập nhật Google Play Services rồi thử lại"
            else -> "Google báo lỗi đăng nhập (${e.type.substringAfterLast('.')}) — thử lại, hoặc ghép bằng mã QR bên dưới"
        }
    }

    const val CANCELLED = "Đã hủy đăng nhập Google"
    const val NO_ACCOUNT = "Không lấy được tài khoản Google: điện thoại chưa có tài khoản Google (Cài đặt điện thoại → Tài khoản → Thêm " +
        "tài khoản), hoặc Google chưa nhận app (thiếu OAuth client Android — tên gói + SHA-1 ở Cài đặt → Google Drive). Vẫn ghép được bằng mã QR."
    const val UNREGISTERED = "Google chưa nhận app này để đăng nhập: cần OAuth client loại Android (tên gói + SHA-1 hiện ở Cài đặt → Google " +
        "Drive) trong cùng dự án Google Cloud với client Web của máy chủ. Trong lúc chờ, ghép bằng mã QR bên dưới."
}
