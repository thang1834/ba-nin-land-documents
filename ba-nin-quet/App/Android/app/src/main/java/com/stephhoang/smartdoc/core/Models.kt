package com.stephhoang.smartdoc.core

import java.time.Instant
import java.util.UUID

/**
 * Mô hình lô / hồ sơ / trang, cùng tên trường và giá trị với `Models.swift` của lõi Swift để `manifest.json` của Android
 * đọc được ở app iPhone / Mac và ngược lại. Trường nil không ghi ra (như `JSONEncoder` của Swift).
 */
enum class SerialStatus(val raw: String) {
    PENDING("pending"), AUTO("auto"), SUGGESTED("suggested"), CONFIRMED("confirmed"), MISSING("missing");

    /** Hồ sơ đã có tên dùng được để xuất. */
    val isNamed: Boolean get() = this == AUTO || this == CONFIRMED

    companion object {
        fun of(raw: String?): SerialStatus = entries.firstOrNull { it.raw == raw } ?: PENDING
    }
}

/** Công thức làm rõ (tên lưu trong trang). Android giai đoạn 1 chưa dựng, chỉ giữ nguyên giá trị đọc được. */
object PageEnhancement {
    val known = setOf("color1", "color2", "color3", "color4", "color5", "white1")
    fun standard(kind: DocumentKind) = if (kind == DocumentKind.GCN) "color4" else "color5"
}

data class PageRecord(
    val id: UUID = UUID.randomUUID(),
    val file: String,
    val width: Int,
    val height: Int,
    /** Độ xoay theo chiều kim đồng hồ: 0, 90, 180, 270. */
    val rotation: Int = 0,
    /** Ảnh toàn khung trước khi cắt; nil nếu trang chưa bị cắt. Chỉ để cắt lại / hoàn tác, không xuất. */
    val originalFile: String? = null,
    val enhancement: String? = null,
    val keepsFullPage: Boolean? = null,
    /** `front` / `back`: mặt thẻ đo chắc lúc lưu. */
    val cardSide: String? = null,
) {
    val megapixels: Double get() = width.toDouble() * height / 1_000_000
    val allFiles: List<String> get() = listOfNotNull(file, originalFile)
}

data class CaseRecord(
    val id: UUID = UUID.randomUUID(),
    val serial: Serial? = null,
    val serialStatus: SerialStatus = SerialStatus.PENDING,
    val suggestion: Serial? = null,
    val gcnPages: List<PageRecord> = emptyList(),
    val gtPages: List<PageRecord> = emptyList(),
    val createdAt: Instant = Instant.now(),
    val gcnVersion: Int = 0,
    val serialVersion: Int = 0,
    val gtCopiedFrom: UUID? = null,
    val gtOrderedByUser: Boolean? = null,
    val modifiedAt: Instant? = null,
    /** Đơn đăng ký đất đai: khác null là hồ sơ đơn (lô `landForm`). */
    val form: com.stephhoang.smartdoc.core.form.LandFormRecord? = null,
) {
    fun pages(kind: DocumentKind): List<PageRecord> = if (kind == DocumentKind.GCN) gcnPages else gtPages

    fun withPages(kind: DocumentKind, pages: List<PageRecord>): CaseRecord =
        if (kind == DocumentKind.GCN) copy(gcnPages = pages) else copy(gtPages = pages)

    val isForm: Boolean get() = form != null

    /** Đã có GT mà chưa có bìa GCN là trạng thái chờ hợp lệ, khác với đọc seri thất bại. */
    val awaitsCover: Boolean get() = form == null && gcnPages.isEmpty() && !serialStatus.isNamed

    val allFiles: List<String> get() = (gcnPages + gtPages).flatMap { it.allFiles } + listOfNotNull(form?.signature)

    /** Hồ sơ đơn chưa có gì: chưa gõ, chưa ký, không trang nào — xuất lô bỏ qua. */
    val isBlankForm get() = form != null && gcnPages.isEmpty() && gtPages.isEmpty() && form.isBlank

    val displayName: String
        get() {
            if (form != null) return form.title
            if (serial != null && serialStatus.isNamed) return serial.toString()
            if (gcnPages.isEmpty()) return "Chờ GCN"
            return when (serialStatus) {
                SerialStatus.PENDING -> "Đang đọc số seri…"
                SerialStatus.SUGGESTED -> suggestion?.let { "$it?" } ?: "Chưa có tên"
                else -> "Chưa có tên"
            }
        }
}

data class Batch(
    val schemaVersion: Int = CURRENT_SCHEMA,
    val id: UUID = UUID.randomUUID(),
    val name: String,
    /** nil: lô quét GCN; `landForm`: lô Đơn đăng ký đất đai. */
    val kind: String? = null,
    val createdAt: Instant = Instant.now(),
    val updatedAt: Instant = createdAt,
    val exportedAt: Instant? = null,
    val driveUploadedAt: Instant? = null,
    val revision: Int = 0,
    val exportedRevision: Int? = null,
    val exportedLayout: Int? = null,
    val uploadedRevision: Int? = null,
    val uploadedLayout: Int? = null,
    val cases: List<CaseRecord> = emptyList(),
) {
    val isLandForm: Boolean get() = kind == "landForm"

    /** Bản hiện tại đã có đủ trên Drive (như `Batch.isUploaded` của Swift, không xét khổ giấy cũ). */
    val isUploaded: Boolean get() = uploadedRevision == revision

    /** Schema thấp nhất đọc đúng được các trường lô đang dùng (như `Batch.requiredSchema` của Swift). */
    val requiredSchema: Int
        get() {
            if (kind != null || cases.any { it.form != null }) return LAND_FORM_SCHEMA
            val pages = cases.flatMap { it.gcnPages + it.gtPages }
            val e = pages.mapNotNull { it.enhancement }.toSet()
            return when {
                "color5" in e -> 9
                "color4" in e -> 8
                "white1" in e -> 7
                "color3" in e -> 6
                "color2" in e -> 5
                pages.any { it.keepsFullPage != null } -> 4
                e.isNotEmpty() -> 3
                pages.any { it.originalFile != null } -> 2
                else -> 1
            }
        }

    companion object {
        /** Lô quét ghi schema 9 như lõi Swift; lô đơn 10. Đọc được tối đa 10. */
        const val CURRENT_SCHEMA = 9
        const val LAND_FORM_SCHEMA = 10
        const val READABLE_SCHEMA = 10
    }
}
