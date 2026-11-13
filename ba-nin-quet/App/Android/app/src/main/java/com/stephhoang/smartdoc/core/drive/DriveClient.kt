package com.stephhoang.smartdoc.core.drive

import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.jsonObject
import okhttp3.HttpUrl
import okhttp3.HttpUrl.Companion.toHttpUrl
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.Response
import java.io.File
import java.io.IOException
import java.util.concurrent.TimeUnit

/** Một file / thư mục trên Drive (trường đọc về trong `files.list`). */
data class DriveFile(
    val id: String,
    val name: String,
    val mimeType: String,
    val md5: String? = null,
    val size: Long? = null,
    val parents: List<String> = emptyList(),
    val modifiedTime: String? = null,
    val appProperties: Map<String, String> = emptyMap(),
) {
    val isFolder get() = mimeType == DriveClient.FOLDER
}

/** Lỗi gọi Drive kèm câu cho người dùng; `auth` = token hết hạn / bị thu hồi, phải xin lại. */
class DriveError(message: String, val auth: Boolean = false, val status: Int = 0) : IOException(message)

/**
 * Drive API v3 qua REST (OkHttp), không thư viện Google: liệt kê, tải về, hỏi người đăng nhập. Token do phía Android
 * (`AuthorizationClient`) cấp, lấy lại mỗi lượt gọi qua [token].
 */
open class DriveClient(
    private val token: () -> String,
    private val base: HttpUrl = "https://www.googleapis.com/".toHttpUrl(),
    private val http: OkHttpClient = OkHttpClient.Builder().connectTimeout(20, TimeUnit.SECONDS).readTimeout(60, TimeUnit.SECONDS).build(),
) {
    companion object {
        const val FOLDER = "application/vnd.google-apps.folder"
        private const val FIELDS = "id,name,mimeType,md5Checksum,size,parents,modifiedTime,appProperties"

        /** Chuỗi trong câu hỏi `q` của Drive: bọc nháy đơn, thoát `\` và `'`. */
        fun quote(s: String) = "'" + s.replace("\\", "\\\\").replace("'", "\\'") + "'"
    }

    private fun url(path: String) = base.newBuilder().addPathSegments(path)

    protected fun call(req: Request.Builder): Response {
        val r = try { http.newCall(req.header("Authorization", "Bearer ${token()}").build()).execute() }
            catch (e: DriveError) { throw e } catch (e: IOException) { throw DriveError("Không kết nối được Google Drive (${e.message ?: "mạng"})") }
        if (r.isSuccessful) return r
        val body = r.body.string()
        r.close()
        val reason = runCatching { Json.parseToJsonElement(body).jsonObject["error"]?.jsonObject?.get("message")?.let { (it as JsonPrimitive).content } }.getOrNull()
        throw when (r.code) {
            401 -> DriveError("Phiên đăng nhập Google đã hết, đăng nhập lại", auth = true, status = 401)
            403 -> DriveError("Google Drive từ chối: ${reason ?: "không có quyền"}", status = 403)
            404 -> DriveError("Không thấy file trên Drive (đã xóa hoặc chưa được chia sẻ)", status = 404)
            else -> DriveError("Google Drive lỗi ${r.code}${reason?.let { ": $it" } ?: ""}", status = r.code)
        }
    }

    protected fun json(req: Request.Builder): JsonObject = call(req).use { Json.parseToJsonElement(it.body.string()).jsonObject }

    private fun file(o: JsonObject): DriveFile {
        fun s(k: String) = (o[k] as? JsonPrimitive)?.content
        return DriveFile(s("id")!!, s("name") ?: "", s("mimeType") ?: "", s("md5Checksum"), s("size")?.toLongOrNull(),
            (o["parents"] as? JsonArray)?.map { (it as JsonPrimitive).content } ?: emptyList(), s("modifiedTime"),
            (o["appProperties"] as? JsonObject)?.mapValues { (it.value as JsonPrimitive).content } ?: emptyMap())
    }

    /** Mọi file khớp câu hỏi `q` (đã lật hết trang), gồm cả Drive dùng chung. */
    fun list(q: String): List<DriveFile> {
        val out = ArrayList<DriveFile>()
        var page: String? = null
        do {
            val u = url("drive/v3/files").addQueryParameter("q", q).addQueryParameter("pageSize", "1000")
                .addQueryParameter("fields", "nextPageToken,files($FIELDS)").addQueryParameter("supportsAllDrives", "true")
                .addQueryParameter("includeItemsFromAllDrives", "true").addQueryParameter("orderBy", "name")
            page?.let { u.addQueryParameter("pageToken", it) }
            val o = json(Request.Builder().url(u.build()))
            (o["files"] as? JsonArray)?.forEach { out += file(it.jsonObject) }
            page = (o["nextPageToken"] as? JsonPrimitive)?.content
        } while (page != null)
        return out
    }

    fun children(folderId: String, extra: String = ""): List<DriveFile> =
        list("${quote(folderId)} in parents and trashed = false" + (if (extra.isNotEmpty()) " and $extra" else ""))

    fun get(id: String): DriveFile = file(json(Request.Builder().url(url("drive/v3/files/$id").addQueryParameter("fields", FIELDS)
        .addQueryParameter("supportsAllDrives", "true").build())))

    /** Tải nội dung về file `dest` qua file tạm rồi đổi tên (không để lại file dở). */
    fun download(id: String, dest: File) {
        dest.parentFile?.mkdirs()
        val tmp = File(dest.parentFile, dest.name + ".tai")
        call(Request.Builder().url(url("drive/v3/files/$id").addQueryParameter("alt", "media").addQueryParameter("supportsAllDrives", "true").build()))
            .use { r -> tmp.outputStream().use { r.body.byteStream().copyTo(it) } }
        if (dest.exists()) dest.delete()
        if (!tmp.renameTo(dest)) { tmp.delete(); throw DriveError("Không ghi được file tải về") }
    }

    fun downloadText(id: String): String =
        call(Request.Builder().url(url("drive/v3/files/$id").addQueryParameter("alt", "media").addQueryParameter("supportsAllDrives", "true").build()))
            .use { it.body.string() }

    /** Email của người đang đăng nhập. */
    fun email(): String = json(Request.Builder().url(url("drive/v3/about").addQueryParameter("fields", "user(emailAddress)").build()))["user"]
        ?.jsonObject?.get("emailAddress")?.let { (it as JsonPrimitive).content } ?: ""
}
