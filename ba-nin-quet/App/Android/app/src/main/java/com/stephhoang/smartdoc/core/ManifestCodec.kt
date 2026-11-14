package com.stephhoang.smartdoc.core

import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.intOrNull
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import java.time.Instant
import java.time.temporal.ChronoUnit
import java.util.UUID

/** Đọc / ghi `manifest.json` của một lô, cùng định dạng với `BatchStore.swift` (ngày ISO 8601 tròn giây, UUID chữ hoa). */
object ManifestCodec {
    fun encode(batch: Batch): String = SwiftJson.encode(batchJson(batch), pretty = true)

    fun decode(text: String): Batch = batch(Json.parseToJsonElement(text).jsonObject)

    // ---- ghi

    fun batchJson(b: Batch): JsonObject = obj(
        "schemaVersion" to num(b.schemaVersion),
        "id" to uuid(b.id),
        "name" to str(b.name),
        "kind" to b.kind?.let(::str),
        "createdAt" to date(b.createdAt),
        "updatedAt" to date(b.updatedAt),
        "exportedAt" to b.exportedAt?.let(::date),
        "driveUploadedAt" to b.driveUploadedAt?.let(::date),
        "revision" to num(b.revision),
        "exportedRevision" to b.exportedRevision?.let(::num),
        "exportedLayout" to b.exportedLayout?.let(::num),
        "uploadedRevision" to b.uploadedRevision?.let(::num),
        "uploadedLayout" to b.uploadedLayout?.let(::num),
        "cases" to JsonArray(b.cases.map(::caseJson)),
    )

    fun caseJson(c: CaseRecord): JsonObject = obj(
        "id" to uuid(c.id),
        "serial" to c.serial?.let { str(it.toString()) },
        "serialStatus" to str(c.serialStatus.raw),
        "suggestion" to c.suggestion?.let { str(it.toString()) },
        "gcnPages" to JsonArray(c.gcnPages.map(::pageJson)),
        "gtPages" to JsonArray(c.gtPages.map(::pageJson)),
        "createdAt" to date(c.createdAt),
        "gcnVersion" to num(c.gcnVersion),
        "serialVersion" to num(c.serialVersion),
        "gtCopiedFrom" to c.gtCopiedFrom?.let(::uuid),
        "form" to c.form?.let(com.stephhoang.smartdoc.core.form.LandFormJson::record),
        "gtOrderedByUser" to c.gtOrderedByUser?.let { JsonPrimitive(it) },
        "modifiedAt" to c.modifiedAt?.let(::date),
    )

    fun pageJson(p: PageRecord): JsonObject = obj(
        "id" to uuid(p.id),
        "file" to str(p.file),
        "width" to num(p.width),
        "height" to num(p.height),
        "rotation" to num(p.rotation),
        "originalFile" to p.originalFile?.let(::str),
        "enhancement" to p.enhancement?.let(::str),
        "keepsFullPage" to p.keepsFullPage?.let { JsonPrimitive(it) },
        "cardSide" to p.cardSide?.let(::str),
    )

    private fun obj(vararg pairs: Pair<String, JsonElement?>) =
        JsonObject(pairs.filter { it.second != null }.associate { it.first to it.second!! })

    private fun str(s: String) = JsonPrimitive(s)
    private fun num(n: Int) = JsonPrimitive(n)
    private fun uuid(u: UUID) = JsonPrimitive(u.toString().uppercase())

    /** `.iso8601` của Swift: `2026-11-13T03:04:05Z`, không phần lẻ giây. */
    fun dateString(i: Instant): String = i.truncatedTo(ChronoUnit.SECONDS).toString()
    private fun date(i: Instant) = JsonPrimitive(dateString(i))

    // ---- đọc

    private fun JsonObject.s(k: String): String? = this[k]?.takeUnless { it is kotlinx.serialization.json.JsonNull }?.jsonPrimitive?.contentOrNull
    private fun JsonObject.i(k: String): Int? = this[k]?.takeUnless { it is kotlinx.serialization.json.JsonNull }?.jsonPrimitive?.intOrNull
    private fun JsonObject.b(k: String): Boolean? = this[k]?.takeUnless { it is kotlinx.serialization.json.JsonNull }?.jsonPrimitive?.booleanOrNull
    private fun JsonObject.d(k: String): Instant? = s(k)?.let { Instant.parse(it) }
    private fun JsonObject.u(k: String): UUID? = s(k)?.let(UUID::fromString)
    private fun JsonObject.arr(k: String): List<JsonObject> = this[k]?.jsonArray?.map { it.jsonObject } ?: emptyList()

    fun batch(o: JsonObject): Batch {
        val schema = o.i("schemaVersion") ?: error("Thiếu schemaVersion")
        require(schema <= Batch.READABLE_SCHEMA) { "Lô do bản mới hơn tạo (schema $schema), cập nhật app để mở" }
        return Batch(
            schemaVersion = schema,
            id = o.u("id") ?: error("Thiếu id"),
            name = o.s("name") ?: "",
            kind = o.s("kind"),
            createdAt = o.d("createdAt") ?: Instant.EPOCH,
            updatedAt = o.d("updatedAt") ?: o.d("createdAt") ?: Instant.EPOCH,
            exportedAt = o.d("exportedAt"),
            driveUploadedAt = o.d("driveUploadedAt"),
            revision = o.i("revision") ?: 0,
            exportedRevision = o.i("exportedRevision"),
            exportedLayout = o.i("exportedLayout"),
            uploadedRevision = o.i("uploadedRevision"),
            uploadedLayout = o.i("uploadedLayout"),
            cases = o.arr("cases").map(::case),
        )
    }

    fun case(o: JsonObject) = CaseRecord(
        id = o.u("id") ?: error("Thiếu id hồ sơ"),
        serial = o.s("serial")?.let(Serial::parse),
        serialStatus = SerialStatus.of(o.s("serialStatus")),
        suggestion = o.s("suggestion")?.let(Serial::parse),
        gcnPages = o.arr("gcnPages").map(::page),
        gtPages = o.arr("gtPages").map(::page),
        createdAt = o.d("createdAt") ?: Instant.EPOCH,
        gcnVersion = o.i("gcnVersion") ?: 0,
        serialVersion = o.i("serialVersion") ?: 0,
        gtCopiedFrom = o.u("gtCopiedFrom"),
        gtOrderedByUser = o.b("gtOrderedByUser"),
        modifiedAt = o.d("modifiedAt"),
        form = o["form"]?.takeUnless { it is kotlinx.serialization.json.JsonNull }?.let(com.stephhoang.smartdoc.core.form.LandFormJson::readRecord),
    )

    fun page(o: JsonObject) = PageRecord(
        id = o.u("id") ?: error("Thiếu id trang"),
        file = o.s("file") ?: error("Thiếu file trang"),
        width = o.i("width") ?: 0,
        height = o.i("height") ?: 0,
        rotation = o.i("rotation") ?: 0,
        originalFile = o.s("originalFile"),
        enhancement = o.s("enhancement"),
        keepsFullPage = o.b("keepsFullPage"),
        cardSide = o.s("cardSide"),
    )
}
