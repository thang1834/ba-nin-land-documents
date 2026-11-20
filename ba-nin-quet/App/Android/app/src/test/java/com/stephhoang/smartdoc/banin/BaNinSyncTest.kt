package com.stephhoang.smartdoc.banin

import com.stephhoang.smartdoc.core.Batch
import com.stephhoang.smartdoc.core.BatchStore
import com.stephhoang.smartdoc.core.CaseRecord
import com.stephhoang.smartdoc.core.PageRecord
import com.stephhoang.smartdoc.core.Serial
import com.stephhoang.smartdoc.core.SerialStatus
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.nio.file.Files

/** Máy chủ giả trong bộ nhớ, theo đúng luật của kho_tam (op chống trùng, thay giữ chỗ, rev, Hoàn tất cần GCN). */
private class FakeServer : BaNinApi {
    data class P(val id: String, val kind: String, val op: String)
    var rev = 0
    var state = "dang_chup"
    var code: String? = null
    val pages = ArrayList<P>()
    var calls = ArrayList<String>()
    var failNetworkOnce = false
    var staleRevOnce = false
    private var n = 0

    private fun snapshot() = BaNinProtocol.Case("hs1", "An Đức", code, "AA 00305474", false, state, state, rev, false, "",
        pages.mapIndexed { i, p -> BaNinProtocol.Page(p.id, p.kind, i + 1, 1, 1, emptyList()) }, null)

    override fun create(village: String, key: String?): BaNinProtocol.Case { calls += "create"; rev++; return snapshot() }
    override fun case(id: String) = snapshot()
    override fun upload(id: String, kind: String, jpeg: ByteArray, op: String, replace: String?): BaNinApi.Uploaded {
        if (failNetworkOnce) { failNetworkOnce = false; throw BaNinError(0, "mất mạng") }
        calls += "upload $kind${replace?.let { " thay $it" } ?: ""}"
        pages.firstOrNull { it.op == op }?.let { return BaNinApi.Uploaded(BaNinProtocol.Page(it.id, it.kind, 1, 1, 1, emptyList()), rev, true) }
        if (state == "huy") throw BaNinError(409, "Hồ sơ đã hủy")
        if (state != "dang_chup") state = "dang_chup"         // máy chủ nhận trang mọi hồ sơ chưa hủy (bỏ bước Hoàn tất 20/11/2026)
        val p = P("t${++n}", kind, op)
        if (replace != null) { val i = pages.indexOfFirst { it.id == replace }; pages[i] = p } else pages += p
        rev++
        return BaNinApi.Uploaded(BaNinProtocol.Page(p.id, kind, 1, 1, 1, if (kind == "GT") listOf("ảnh tối") else emptyList()), rev, false)
    }
    override fun deletePage(id: String, pageId: String): Int { calls += "delete $pageId"; pages.removeAll { it.id == pageId }; return ++rev }
    override fun setCode(id: String, code: String, rev: Int): JsonObject {
        if (staleRevOnce) { staleRevOnce = false; throw BaNinError(409, "rev cũ") }
        require(rev == this.rev); calls += "ma $code"; this.code = code; this.rev++
        return JsonObject(mapOf("rev" to JsonPrimitive(this.rev)))
    }
    override fun complete(id: String, rev: Int): JsonObject {
        require(rev == this.rev && pages.any { it.kind == "GCN" }); calls += "hoan tat"; state = "cho_chuyen"; this.rev++
        return JsonObject(mapOf("rev" to JsonPrimitive(this.rev)))
    }
    override fun cancel(id: String): JsonObject { calls += "huy"; state = "huy"; return JsonObject(emptyMap()) }
}

class BaNinSyncTest {
    private val dir = Files.createTempDirectory("banin").toFile()
    private val batches = BatchStore(java.io.File(dir, "Batches"))
    private val links = BaNinStore(java.io.File(dir, "BaNin"))
    private val sync = BaNinSync(links, batches) { _, p -> p.file.toByteArray() }
    private val server = FakeServer()

    @After fun clean() { dir.deleteRecursively() }

    private fun page(f: String) = PageRecord(file = f, width = 1, height = 1)

    private fun save(c: CaseRecord): Batch = batches.commit(Batch(name = "13.11.26", cases = listOf(c)))

    @Test fun sendsCaseOnceEvenWhenRetried() {
        val c = CaseRecord(gcnPages = listOf(page("g1.jpg"), page("g2.jpg")), gtPages = listOf(page("t1.jpg")))
        val b = save(c)
        sync.link(b.id, c.id, "An Đức")
        assertEquals(4, sync.pending(c.id))
        server.failNetworkOnce = true
        assertEquals(BaNinSync.Outcome.NETWORK, sync.runAll(server))
        assertEquals(BaNinSync.Outcome.DONE, sync.runAll(server))
        assertEquals(listOf("create", "upload GCN", "upload GCN", "upload GT"), server.calls)
        assertEquals(3, server.pages.size)
        assertEquals(0, sync.pending(c.id))
        // lời nhắc của máy chủ giữ theo trang
        assertEquals(listOf("ảnh tối"), links.link(c.id)!!.warnings[c.gtPages[0].id])
        // chạy lại không gửi gì nữa
        sync.runAll(server)
        assertEquals(4, server.calls.size)
    }

    @Test fun editsDeletesCodeAndComplete() {
        val g1 = page("g1.jpg"); val g2 = page("g2.jpg"); val t1 = page("t1.jpg")
        var c = CaseRecord(gcnPages = listOf(g1, g2), gtPages = listOf(t1))
        var b = save(c)
        sync.link(b.id, c.id, "An Đức")
        sync.runAll(server)
        // xóa trang GCN 2, xoay GT, đặt tên, bấm Hoàn tất; máy chủ báo rev cũ một lần
        c = c.copy(gcnPages = listOf(g1), gtPages = listOf(t1.copy(rotation = 90)), serial = Serial.parse("AA 00305474"),
            serialStatus = SerialStatus.CONFIRMED)
        b = batches.commit(b.copy(cases = listOf(c)))
        links.update(c.id) { it.copy(wantComplete = true) }
        server.staleRevOnce = true
        server.calls.clear()
        assertEquals(BaNinSync.Outcome.DONE, sync.runAll(server))
        assertEquals(listOf("delete t2", "upload GT thay t3", "ma AA 00305474", "hoan tat"), server.calls)
        val l = links.link(c.id)!!
        assertEquals("cho_chuyen", l.state)
        assertTrue(l.completed && !l.wantComplete)
        assertNull(l.error)
        // sửa sau khi đã Hoàn tất (app cũ): vẫn gửi, máy chủ nhận và hồ sơ về Đang chụp
        batches.commit(b.copy(cases = listOf(c.copy(gcnPages = listOf(g1, page("g3.jpg"))))))
        server.calls.clear()
        sync.runAll(server)
        assertEquals(listOf("upload GCN"), server.calls)
        assertNull(links.link(c.id)!!.error)
        assertEquals("dang_chup", links.link(c.id)!!.state)
    }

    @Test fun deletedLocalCaseCancelsOpenServerCase() {
        val c = CaseRecord(gcnPages = listOf(page("g1.jpg")))
        val b = save(c)
        sync.link(b.id, c.id, "An Đức")
        sync.runAll(server)
        batches.commit(b.copy(cases = emptyList()))
        sync.runAll(server)
        assertEquals("huy", server.state)
        assertNull(links.link(c.id))
    }

    @Test fun needsPairingStopsTheRun() {
        val c = CaseRecord(gcnPages = listOf(page("g1.jpg")))
        val b = save(c)
        sync.link(b.id, c.id, "An Đức")
        val expired = object : BaNinApi by server {
            override fun create(village: String, key: String?): BaNinProtocol.Case = throw BaNinError(401, "hết hạn")
        }
        assertEquals(BaNinSync.Outcome.NEEDS_PAIRING, sync.runAll(expired))
        assertNull(links.link(c.id)!!.serverId)
    }
}
