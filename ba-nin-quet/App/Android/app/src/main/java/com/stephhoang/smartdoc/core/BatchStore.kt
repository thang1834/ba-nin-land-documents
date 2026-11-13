package com.stephhoang.smartdoc.core

import java.io.File
import java.io.FileOutputStream
import java.time.Instant
import java.time.LocalDate
import java.util.UUID

/**
 * Kho lô trên máy, cùng bố cục với `BatchStore.swift`: `<gốc>/<UUID lô>/manifest.json` + `pages/<UUID>.jpg`.
 * Mọi lần ghi manifest đi qua file tạm + fsync + đổi tên, nên dừng giữa chừng vẫn còn đúng một manifest hợp lệ.
 */
class BatchStore(val root: File) {
    init { root.mkdirs() }

    fun dir(id: UUID) = File(root, id.toString().uppercase())
    fun pagesDir(id: UUID) = File(dir(id), "pages")
    fun pageFile(batchId: UUID, name: String) = File(pagesDir(batchId), name)

    /** Mọi lô đọc được, mới nhất trước. Lô hỏng / do bản mới hơn tạo bị bỏ qua (không xóa). */
    fun list(): List<Batch> = (root.listFiles() ?: emptyArray())
        .filter { it.isDirectory }
        .mapNotNull { d -> runCatching { load(File(d, "manifest.json")) }.getOrNull() }
        .sortedByDescending { it.createdAt }

    fun load(id: UUID): Batch? = File(dir(id), "manifest.json").takeIf { it.exists() }?.let(::load)

    private fun load(file: File): Batch = ManifestCodec.decode(file.readText(Charsets.UTF_8))

    /** Ghi lô: tăng revision, đặt updatedAt, nâng schema khi lô dùng trường mới. Trả về bản đã ghi. */
    fun commit(batch: Batch, now: Instant = Instant.now()): Batch {
        val schema = maxOf(batch.schemaVersion, batch.requiredSchema,
            if (batch.kind == null) Batch.CURRENT_SCHEMA else Batch.LAND_FORM_SCHEMA)
        val saved = batch.copy(schemaVersion = schema, revision = batch.revision + 1, updatedAt = now)
        val d = dir(saved.id).apply { mkdirs() }
        File(d, "pages").mkdirs()
        writeAtomically(File(d, "manifest.json"), ManifestCodec.encode(saved).toByteArray(Charsets.UTF_8))
        return saved
    }

    /** Lô quét của ngày `date` (so theo ngày trong tên, nên lô cũ `4.11.26` vẫn được nhận), hoặc null. */
    fun scanBatch(date: LocalDate): Batch? = list().firstOrNull { it.kind == null && Naming.batchDate(it.name) == date }

    /** Lô quét hôm nay; chưa có thì tạo (gọi lúc lưu trang đầu tiên, không tạo lô trống). */
    fun scanBatchCreating(date: LocalDate, now: Instant = Instant.now()): Batch =
        scanBatch(date) ?: commit(Batch(name = Naming.batchName(date), createdAt = now, updatedAt = now, revision = -1), now)

    /** Ghi một file trang (ảnh) vào lô, an toàn như manifest. */
    fun writePage(batchId: UUID, name: String, bytes: ByteArray) {
        pagesDir(batchId).mkdirs()
        writeAtomically(pageFile(batchId, name), bytes)
    }

    fun deleteFiles(batchId: UUID, names: Collection<String>) {
        names.forEach { pageFile(batchId, it).delete() }
    }

    fun delete(id: UUID) {
        dir(id).deleteRecursively()
    }

    companion object {
        fun writeAtomically(target: File, bytes: ByteArray) {
            val tmp = File(target.parentFile, ".${target.name}.${UUID.randomUUID()}.tmp")
            FileOutputStream(tmp).use { out ->
                out.write(bytes)
                out.fd.sync()
            }
            if (!tmp.renameTo(target)) {
                target.delete()
                check(tmp.renameTo(target)) { "Không ghi được ${target.name}" }
            }
        }
    }
}
