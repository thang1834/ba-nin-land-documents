package com.stephhoang.smartdoc.core.drive

import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.jsonObject
import okhttp3.HttpUrl
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.RequestBody.Companion.toRequestBody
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
    val ownedByMe: Boolean = false,
    val createdTime: String? = null,
    val canAddChildren: Boolean = true,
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
        private const val FIELDS = "id,name,mimeType,md5Checksum,size,parents,modifiedTime,appProperties,ownedByMe,createdTime,capabilities/canAddChildren"
        const val CHUNK = 5 * 1024 * 1024

        /** ID thư mục từ liên kết Drive (`…/folders/<id>`, `?id=<id>`) hoặc chính ID. */
        fun folderId(link: String): String? {
            val t = link.trim()
            Regex("/folders/([A-Za-z0-9_-]{10,})").find(t)?.let { return it.groupValues[1] }
            Regex("[?&]id=([A-Za-z0-9_-]{10,})").find(t)?.let { return it.groupValues[1] }
            return t.takeIf { Regex("^[A-Za-z0-9_-]{10,}$").matches(it) }
        }

        /** Chuỗi trong câu hỏi `q` của Drive: bọc nháy đơn, thoát `\` và `'`. */
        fun quote(s: String) = "'" + s.replace("\\", "\\\\").replace("'", "\\'") + "'"
    }

    private fun url(path: String) = base.newBuilder().addPathSegments(path)

    protected open fun pause(ms: Long) = Thread.sleep(ms)

    /** Gọi Drive. `retry`: lệnh gửi lại được (đọc, hỏi trạng thái) thì thử lại khi mạng chập chờn / Drive bận — 4 lần, chờ 1, 2, 4 giây. */
    protected fun call(req: Request.Builder, retry: Boolean = true, accept: (Int) -> Boolean = { false }): Response {
        var attempt = 0
        while (true) {
            val r = try { http.newCall(req.header("Authorization", "Bearer ${token()}").build()).execute() }
                catch (e: DriveError) { throw e }
                catch (e: IOException) {
                    if (retry && attempt < 3) { pause(1000L shl attempt); attempt++; continue }
                    throw DriveError("Không kết nối được Google Drive (${e.message ?: "mạng"})")
                }
            if (r.isSuccessful || accept(r.code)) return r
            if (retry && attempt < 3 && (r.code == 429 || r.code in 500..504)) { r.close(); pause(1000L shl attempt); attempt++; continue }
            fail(r)
        }
    }

    private fun fail(r: Response): Nothing {
        val body = r.body.string()
        r.close()
        val reason = runCatching { Json.parseToJsonElement(body).jsonObject["error"]?.jsonObject?.get("message")?.let { (it as JsonPrimitive).content } }.getOrNull()
        throw when (r.code) {
            401 -> DriveError("Phiên đăng nhập Google đã hết, đăng nhập lại", auth = true, status = 401)
            403 -> if (body.contains("storageQuotaExceeded")) DriveError("Drive đã hết dung lượng", status = 403)
                else DriveError("Google Drive từ chối: ${reason ?: "không có quyền"}", status = 403)
            404 -> DriveError("Không thấy file trên Drive (đã xóa hoặc chưa được chia sẻ)", status = 404)
            else -> DriveError("Google Drive lỗi ${r.code}${reason?.let { ": $it" } ?: ""}", status = r.code)
        }
    }

    protected fun json(req: Request.Builder, retry: Boolean = true): JsonObject = call(req, retry).use { Json.parseToJsonElement(it.body.string()).jsonObject }

    private fun file(o: JsonObject): DriveFile {
        fun s(k: String) = (o[k] as? JsonPrimitive)?.content
        return DriveFile(s("id")!!, s("name") ?: "", s("mimeType") ?: "", s("md5Checksum"), s("size")?.toLongOrNull(),
            (o["parents"] as? JsonArray)?.map { (it as JsonPrimitive).content } ?: emptyList(), s("modifiedTime"),
            (o["appProperties"] as? JsonObject)?.mapValues { (it.value as JsonPrimitive).content } ?: emptyMap(),
            s("ownedByMe") == "true", s("createdTime"),
            ((o["capabilities"] as? JsonObject)?.get("canAddChildren") as? JsonPrimitive)?.content?.let { it == "true" } ?: true)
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

    /** Tạo thư mục `name` trong `parent`. Không tự gửi lại (gửi hai lần là hai thư mục): người gọi liệt kê lại rồi mới thử lại. */
    fun createFolder(name: String, parent: String): DriveFile {
        val body = JsonObject(mapOf("name" to JsonPrimitive(name), "mimeType" to JsonPrimitive(FOLDER),
            "parents" to JsonArray(listOf(JsonPrimitive(parent))))).toString()
        return file(json(Request.Builder().url(url("drive/v3/files").addQueryParameter("fields", FIELDS).addQueryParameter("supportsAllDrives", "true").build())
            .post(body.toRequestBody("application/json; charset=utf-8".toMediaType())), retry = false))
    }

    /**
     * Tải `src` lên thành `name` trong `parent` bằng phiên resumable, từng khúc 5 MiB; đứt giữa chừng thì hỏi máy chủ đã nhận
     * tới đâu rồi gửi tiếp. `progress(byte đã gửi)`.
     */
    fun upload(name: String, parent: String, src: File, mime: String = "application/pdf", progress: (Long) -> Unit = {}): DriveFile {
        val total = src.length()
        val meta = JsonObject(mapOf("name" to JsonPrimitive(name), "parents" to JsonArray(listOf(JsonPrimitive(parent))))).toString()
        val session = call(Request.Builder().url(url("upload/drive/v3/files").addQueryParameter("uploadType", "resumable")
            .addQueryParameter("supportsAllDrives", "true").addQueryParameter("fields", FIELDS).build())
            .header("X-Upload-Content-Type", mime).header("X-Upload-Content-Length", total.toString())
            .post(meta.toRequestBody("application/json; charset=utf-8".toMediaType())), retry = false)
            .use { it.header("Location") } ?: throw DriveError("Drive không mở phiên tải lên")
        var offset = 0L
        var failures = 0
        java.io.RandomAccessFile(src, "r").use { raf ->
            while (true) {
                val len = minOf(CHUNK.toLong(), total - offset).toInt()
                val buf = ByteArray(len)
                raf.seek(offset); raf.readFully(buf)
                val req = Request.Builder().url(session).put(buf.toRequestBody(mime.toMediaType()))
                    .header("Content-Range", if (total == 0L) "bytes */0" else "bytes $offset-${offset + len - 1}/$total")
                val r = try { call(req, retry = false, accept = { it == 308 }) }
                catch (e: DriveError) {
                    val permanent = e.auth || (e.status in 400..499 && e.status != 429)
                    if (permanent || ++failures > 4) throw e
                    pause(1000L shl (failures - 1)); offset = uploadedBytes(session, total); progress(offset); continue
                }
                r.use { resp ->
                    if (resp.code == 308) {
                        offset = resp.header("Range")?.substringAfter('-')?.toLongOrNull()?.plus(1) ?: 0L
                        progress(offset)
                    } else {
                        progress(total)
                        return file(Json.parseToJsonElement(resp.body.string()).jsonObject)
                    }
                }
            }
        }
    }

    /** Hỏi phiên tải lên đã nhận bao nhiêu byte. */
    private fun uploadedBytes(session: String, total: Long): Long =
        call(Request.Builder().url(session).put(ByteArray(0).toRequestBody(null)).header("Content-Range", "bytes */$total"), accept = { it == 308 })
            .use { r -> if (r.code == 308) r.header("Range")?.substringAfter('-')?.toLongOrNull()?.plus(1) ?: 0L else total }
}
