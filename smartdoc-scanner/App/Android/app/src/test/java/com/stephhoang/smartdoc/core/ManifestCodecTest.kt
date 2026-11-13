package com.stephhoang.smartdoc.core

import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File
import java.nio.file.Files
import java.time.Instant
import java.time.LocalDate
import java.util.UUID

class ManifestCodecTest {
    private val t = Instant.parse("2026-11-13T03:04:05.678Z")
    private val page = PageRecord(id = UUID.fromString("00000000-0000-0000-0000-0000000000AA"), file = "P1.jpg", width = 3000, height = 4000,
        originalFile = "O1.jpg")
    private val case = CaseRecord(id = UUID.fromString("00000000-0000-0000-0000-0000000000BB"), serial = Serial("AB", "12345678"),
        serialStatus = SerialStatus.CONFIRMED, gcnPages = listOf(page), createdAt = t)
    private val batch = Batch(id = UUID.fromString("00000000-0000-0000-0000-0000000000CC"), name = "13.11.26", createdAt = t,
        updatedAt = t, revision = 3, cases = listOf(case))

    @Test fun writesLikeSwiftEncoder() {
        val text = ManifestCodec.encode(batch)
        // khóa xếp theo thứ tự, "khóa" : giá trị, ngày tròn giây, UUID chữ hoa
        assertTrue(text.startsWith("{\n  \"cases\" : [\n    {\n      \"createdAt\" : \"2026-11-13T03:04:05Z\","))
        assertTrue(text.contains("\"id\" : \"00000000-0000-0000-0000-0000000000CC\""))
        assertTrue(text.contains("\"schemaVersion\" : 9"))
        // trường nil không ghi
        assertFalse(text.contains("exportedAt"))
        assertFalse(text.contains("suggestion"))
        assertFalse(text.contains("null"))
    }

    @Test fun roundTrips() {
        val back = ManifestCodec.decode(ManifestCodec.encode(batch))
        assertEquals(batch.copy(createdAt = Instant.parse("2026-11-13T03:04:05Z"), updatedAt = Instant.parse("2026-11-13T03:04:05Z"),
            cases = listOf(case.copy(createdAt = Instant.parse("2026-11-13T03:04:05Z")))), back)
    }

    @Test fun escapesSlashAndKeepsVietnamese() {
        val json = SwiftJson.encode(JsonObject(mapOf("b" to JsonPrimitive("12/11 Thôn Đông"), "a" to JsonPrimitive(1))), pretty = false)
        assertEquals("{\"a\":1,\"b\":\"12\\/11 Thôn Đông\"}", json)
    }

    @Test fun readsManifestWrittenBySwift() {
        val swift = """
            {
              "cases" : [
                {
                  "createdAt" : "2026-11-04T01:02:03Z",
                  "gcnPages" : [
                    {
                      "enhancement" : "color4",
                      "file" : "A.jpg",
                      "height" : 4000,
                      "id" : "11111111-2222-3333-4444-555555555555",
                      "rotation" : 90,
                      "width" : 3000
                    }
                  ],
                  "gcnVersion" : 1,
                  "gtPages" : [

                  ],
                  "id" : "AAAAAAAA-2222-3333-4444-555555555555",
                  "serialStatus" : "suggested",
                  "serialVersion" : 0,
                  "suggestion" : "AB 123456"
                }
              ],
              "createdAt" : "2026-11-04T01:00:00Z",
              "id" : "BBBBBBBB-2222-3333-4444-555555555555",
              "name" : "4.11.26am",
              "revision" : 7,
              "schemaVersion" : 9,
              "updatedAt" : "2026-11-04T02:00:00Z"
            }
        """.trimIndent()
        val b = ManifestCodec.decode(swift)
        assertEquals("4.11.26am", b.name)
        assertEquals(LocalDate.of(2026, 11, 4), Naming.batchDate(b.name))
        val c = b.cases.single()
        assertEquals(SerialStatus.SUGGESTED, c.serialStatus)
        assertEquals(Serial("AB", "123456"), c.suggestion)
        assertEquals(90, c.gcnPages.single().rotation)
        assertEquals("color4", c.gcnPages.single().enhancement)
        // Ghi lại giữ nguyên công thức làm rõ và schema
        assertTrue(ManifestCodec.encode(b).contains("\"enhancement\" : \"color4\""))
    }

    @Test(expected = IllegalArgumentException::class)
    fun refusesNewerSchema() {
        ManifestCodec.decode("""{"schemaVersion": 11, "id": "BBBBBBBB-2222-3333-4444-555555555555", "name": "x", "cases": []}""")
    }

    @Test fun storeCreatesTodayLotOnceAndCommitsAtomically() {
        val dir = Files.createTempDirectory("store").toFile()
        try {
            val store = BatchStore(dir)
            val day = LocalDate.of(2026, 11, 13)
            val a = store.scanBatchCreating(day, t)
            assertEquals("13.11.26", a.name)
            assertEquals(0, a.revision)
            val b = store.scanBatchCreating(day, t)
            assertEquals(a.id, b.id)
            val saved = store.commit(a.copy(cases = listOf(case)), t)
            assertEquals(1, saved.revision)
            assertEquals(1, store.list().size)
            assertEquals(listOf("manifest.json", "pages"), File(dir, a.id.toString().uppercase()).list()!!.sorted())
            // lô cũ tên 13.11.26am vẫn là lô của ngày đó
            val dir2 = Files.createTempDirectory("store2").toFile()
            val s2 = BatchStore(dir2)
            val old = s2.commit(Batch(name = "13.11.26am", createdAt = t, updatedAt = t), t)
            assertEquals(old.id, s2.scanBatchCreating(day, t).id)
            dir2.deleteRecursively()
        } finally {
            dir.deleteRecursively()
        }
    }

    @Test fun schemaFollowsFields() {
        assertEquals(1, Batch(name = "x").requiredSchema)
        assertEquals(2, Batch(name = "x", cases = listOf(case)).requiredSchema)
        val enhanced = case.copy(gcnPages = listOf(page.copy(enhancement = "color5")))
        assertEquals(9, Batch(name = "x", cases = listOf(enhanced)).requiredSchema)
        assertEquals(10, Batch(name = "x", kind = "landForm").requiredSchema)
    }
}
