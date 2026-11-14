package com.stephhoang.smartdoc.core.drive

import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.jsonObject
import java.io.File
import java.security.MessageDigest

/**
 * Giữ đúng các byte PDF đã đưa lên Drive của một lô, theo "dấu vân" nguồn (trang + ảnh, hay chữ đơn + chữ ký). PDF dựng lại có
 * giờ tạo khác nên md5 khác: không giữ thì lần tải sau mọi file thành xung đột. Nguồn không đổi → dùng lại file cũ; đổi → dựng lại
 * đúng file đó (như `LandFormDriveCache` / `DriveUploadCache` của iPhone).
 */
class UploadCache(private val dir: File) {
    companion object {
        private const val INDEX = "index.json"

        fun sha256(bytes: ByteArray): String = MessageDigest.getInstance("SHA-256").digest(bytes).joinToString("") { "%02x".format(it) }

        fun sha256(f: File): String {
            val md = MessageDigest.getInstance("SHA-256")
            f.inputStream().use { s -> val b = ByteArray(1 shl 16); while (true) { val n = s.read(b); if (n < 0) break; md.update(b, 0, n) } }
            return md.digest().joinToString("") { "%02x".format(it) }
        }

        /** Dấu vân từ các phần nguồn (thứ tự có nghĩa). */
        fun fingerprint(vararg parts: String) = sha256(parts.joinToString("\u0000").toByteArray())
    }

    private data class Entry(val source: String, val sha: String, val file: String)

    private val index: MutableMap<String, Entry> = runCatching {
        Json.parseToJsonElement(File(dir, INDEX).readText()).jsonObject.mapValues { (_, v) ->
            val o = v.jsonObject
            fun s(k: String) = (o[k] as JsonPrimitive).content
            Entry(s("source"), s("sha256"), s("file"))
        }.toMutableMap()
    }.getOrDefault(mutableMapOf())

    /**
     * File cho `path` với nguồn `source`: bản cũ nếu nguồn không đổi và file còn nguyên, không thì gọi `render(file đích)` để dựng.
     * Ghi qua file tạm rồi đổi tên.
     */
    fun file(path: String, source: String, render: (File) -> Unit): File {
        dir.mkdirs()
        index[path]?.let { e ->
            val f = File(dir, e.file)
            if (e.source == source && f.isFile && runCatching { sha256(f) }.getOrNull() == e.sha) return f
        }
        val name = sha256(path.toByteArray()).take(24) + ".pdf"
        val tmp = File(dir, "$name.tam")
        render(tmp)
        val f = File(dir, name)
        if (f.exists()) f.delete()
        if (!tmp.renameTo(f)) { tmp.delete(); throw IllegalStateException("Không ghi được bộ nhớ tạm tải lên") }
        index[path] = Entry(source, sha256(f), name)
        save()
        return f
    }

    /** Bỏ các file không còn trong lô. */
    fun keepOnly(paths: Set<String>) {
        val gone = index.keys - paths
        if (gone.isEmpty()) return
        for (p in gone) index.remove(p)?.let { File(dir, it.file).delete() }
        save()
    }

    private fun save() {
        val json = JsonObject(index.mapValues { (_, e) -> JsonObject(mapOf("source" to JsonPrimitive(e.source), "sha256" to JsonPrimitive(e.sha), "file" to JsonPrimitive(e.file))) })
        val tmp = File(dir, "$INDEX.tam")
        tmp.writeText(json.toString())
        File(dir, INDEX).delete()
        tmp.renameTo(File(dir, INDEX))
    }
}
