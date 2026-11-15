package com.stephhoang.smartdoc.core.drive

import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import mockwebserver3.Dispatcher
import mockwebserver3.MockResponse
import mockwebserver3.MockWebServer
import mockwebserver3.RecordedRequest
import org.junit.After
import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotEquals
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test
import java.io.File
import java.nio.file.Files
import java.security.MessageDigest
import java.time.Instant
import java.time.ZoneOffset

/** Drive giả trong bộ nhớ: thư mục, tạo thư mục, tải lên resumable từng khúc (có thể làm hỏng một khúc). */
class FakeDrive {
    data class Node(val id: String, val name: String, val folder: Boolean, val parent: String, val owned: Boolean = true,
                    val created: String = "2026-11-01T00:00:00Z", var data: ByteArray = ByteArray(0))

    val nodes = mutableListOf(Node("goc", "Hồ sơ", true, "root"))
    val creates = mutableListOf<String>()
    var failNextChunk = 0
    private var seq = 0
    private val sessions = HashMap<String, Triple<String, String, java.io.ByteArrayOutputStream>>()   // id → (tên, cha, dữ liệu)

    fun md5(b: ByteArray) = MessageDigest.getInstance("MD5").digest(b).joinToString("") { "%02x".format(it) }

    private fun json(n: Node) = """{"id":"${n.id}","name":"${n.name}","mimeType":"${if (n.folder) DriveClient.FOLDER else "application/pdf"}",""" +
        """"parents":["${n.parent}"],"ownedByMe":${n.owned},"createdTime":"${n.created}"${if (n.folder) "" else ",\"md5Checksum\":\"${md5(n.data)}\""}}"""

    private fun ok(body: String) = MockResponse.Builder().code(200).body(body).build()

    val dispatcher = object : Dispatcher() {
        override fun dispatch(request: RecordedRequest): MockResponse {
            val url = request.url
            val path = url.encodedPath
            return when {
                request.method == "GET" && path == "/drive/v3/files" -> {
                    val parent = Regex("^'([^']+)' in parents").find(url.queryParameter("q") ?: "")!!.groupValues[1]
                    ok("""{"files":[${nodes.filter { it.parent == parent }.joinToString(",") { json(it) }}]}""")
                }
                request.method == "POST" && path == "/drive/v3/files" -> {
                    val o = Json.parseToJsonElement(request.body!!.utf8()).jsonObject
                    val n = Node("f${++seq}", (o["name"] as JsonPrimitive).content, true, (o["parents"]!!.jsonArray[0] as JsonPrimitive).content)
                    nodes += n; creates += n.name
                    ok(json(n))
                }
                request.method == "POST" && path == "/upload/drive/v3/files" -> {
                    val o = Json.parseToJsonElement(request.body!!.utf8()).jsonObject
                    val sid = "s${++seq}"
                    sessions[sid] = Triple((o["name"] as JsonPrimitive).content, (o["parents"]!!.jsonArray[0] as JsonPrimitive).content, java.io.ByteArrayOutputStream())
                    MockResponse.Builder().code(200).addHeader("Location", url.newBuilder().encodedPath("/phien/$sid").query(null).build().toString()).build()
                }
                request.method == "PUT" && path.startsWith("/phien/") -> {
                    val (name, parent, buf) = sessions[path.removePrefix("/phien/")]!!
                    val range = request.headers["Content-Range"]!!
                    val total = range.substringAfter('/').toLong()
                    if (range.startsWith("bytes */")) {
                        return if (buf.size().toLong() == total) ok("{}") else MockResponse.Builder().code(308).apply { if (buf.size() > 0) addHeader("Range", "bytes=0-${buf.size() - 1}") }.build()
                    }
                    if (failNextChunk > 0) { failNextChunk--; return MockResponse.Builder().code(503).body("{}").build() }
                    val start = range.removePrefix("bytes ").substringBefore('-').toLong()
                    if (start != buf.size().toLong()) return MockResponse.Builder().code(400).body("{}").build()
                    buf.write(request.body!!.toByteArray())
                    if (buf.size().toLong() < total) MockResponse.Builder().code(308).addHeader("Range", "bytes=0-${buf.size() - 1}").build()
                    else { val n = Node("f${++seq}", name, false, parent, data = buf.toByteArray()); nodes += n; ok(json(n)) }
                }
                else -> MockResponse.Builder().code(404).body("{}").build()
            }
        }
    }

    fun path(id: String): String { val n = nodes.first { it.id == id }; return if (n.parent == "root") n.name else path(n.parent) + "/" + n.name }
    fun files() = nodes.filter { !it.folder }.map { path(it.id) }.sorted()
}

class DriveUploaderTest {
    private val fake = FakeDrive()
    private val server = MockWebServer()
    private lateinit var dir: File

    @Before fun start() { server.dispatcher = fake.dispatcher; server.start(); dir = Files.createTempDirectory("tai").toFile() }
    @After fun stop() { server.close(); dir.deleteRecursively() }

    private fun client() = object : DriveClient({ "tok" }, server.url("/")) { override fun pause(ms: Long) {} }
    private fun file(name: String, text: String) = File(dir, name).apply { writeText(text) }

    @Test fun createsFoldersUploadsAndSkipsWhatIsThere() {
        val items = listOf(UploadItem(listOf("5/11", "An Đức"), "AA 001-GCN.pdf", file("a", "gcn")), UploadItem(listOf("5/11", "An Đức"), "AA 001-GT.pdf", file("b", "gt")))
        val r1 = DriveUploader(client()).upload("goc", items)
        assertEquals(2, r1.uploaded.size); assertTrue(r1.complete)
        assertEquals(listOf("Hồ sơ/5/11/An Đức/AA 001-GCN.pdf", "Hồ sơ/5/11/An Đức/AA 001-GT.pdf"), fake.files())
        assertEquals(listOf("5/11", "An Đức"), fake.creates)
        val r2 = DriveUploader(client()).upload("goc", items)
        assertEquals(2, r2.already.size); assertEquals(0, r2.uploaded.size)
        assertEquals(2, fake.creates.size)
    }

    @Test fun matchesExistingFoldersLooselyAndPrefersMine() {
        fake.nodes += FakeDrive.Node("x1", "05/11", true, "goc", owned = false, created = "2026-11-01T00:00:00Z")
        fake.nodes += FakeDrive.Node("x2", "5/11", true, "goc", owned = true, created = "2026-11-03T00:00:00Z")
        fake.nodes += FakeDrive.Node("x3", "an đức", true, "x2")
        DriveUploader(client()).upload("goc", listOf(UploadItem(listOf("5/11", "An Đức"), "a.pdf", file("a", "1"))))
        assertTrue(fake.creates.isEmpty())
        assertEquals(listOf("Hồ sơ/5/11/an đức/a.pdf"), fake.files())
    }

    @Test fun khoAreaGoesStraightIntoHamletFolders() {
        assertTrue(!DriveUploader(client()).isKhoArea("goc"))
        fake.nodes += FakeDrive.Node("dv", "dau_vao", true, "goc", owned = false)
        fake.nodes += FakeDrive.Node("hq", "ho_so_quet", true, "dv", owned = false)
        fake.nodes += FakeDrive.Node("tt", "Trung Tâm", true, "hq", owned = false)
        val kho = DriveUploader(client())
        assertTrue(kho.isKhoArea("goc"))
        val scan = DriveUploader.scanFolders(true, "15/11", "trung tâm", "AA 123456")
        val form = DriveUploader.formFolders(true, "15/11", "Trung Tâm", "CHUACOGIAY_1_2_3")
        assertEquals(listOf("dau_vao", "ho_so_quet", "trung tâm", "AA 123456"), scan)
        assertEquals(listOf("dau_vao", "bieu_mau_da_ky", "Trung Tâm", "CHUACOGIAY_1_2_3"), form)
        kho.upload("goc", listOf(UploadItem(scan, "AA 123456-GCN.pdf", file("g", "1")), UploadItem(form, "CHUACOGIAY_1_2_3_GT.pdf", file("t", "2"))))
        assertEquals(listOf("AA 123456", "bieu_mau_da_ky", "Trung Tâm", "CHUACOGIAY_1_2_3"), fake.creates)   // thôn có sẵn: không tạo lại
        assertEquals(listOf("Hồ sơ/dau_vao/bieu_mau_da_ky/Trung Tâm/CHUACOGIAY_1_2_3/CHUACOGIAY_1_2_3_GT.pdf",
            "Hồ sơ/dau_vao/ho_so_quet/Trung Tâm/AA 123456/AA 123456-GCN.pdf"), fake.files())
        // gốc khác: cách cũ theo ngày
        assertEquals(listOf("15/11", "An Đức"), DriveUploader.scanFolders(false, "15/11", "An Đức", "AA 1"))
        assertEquals(listOf("15/11", "An Đức_DKDD", "M"), DriveUploader.formFolders(false, "15/11", "An Đức", "M"))
    }

    @Test fun sameNameDifferentContentIsConflictNotOverwrite() {
        fake.nodes += FakeDrive.Node("d", "5/11", true, "goc")
        fake.nodes += FakeDrive.Node("p", "a.pdf", false, "d", data = "cũ".toByteArray())
        val r = DriveUploader(client()).upload("goc", listOf(UploadItem(listOf("5/11"), "a.pdf", file("a", "mới"))))
        assertEquals(listOf("5/11/a.pdf"), r.conflicts)
        assertEquals("cũ", String(fake.nodes.first { it.id == "p" }.data))
        assertEquals(1, fake.files().size)
    }

    @Test fun resumesAfterFailedChunk() {
        val big = ByteArray(DriveClient.CHUNK + 123_456) { (it % 251).toByte() }
        val f = File(dir, "lon").apply { writeBytes(big) }
        // hai khúc, máy chủ trả 308 giữa chừng
        val r = DriveUploader(client()).upload("goc", listOf(UploadItem(emptyList(), "lon.pdf", f)))
        assertEquals(1, r.uploaded.size)
        assertArrayEquals(big, fake.nodes.first { it.name == "lon.pdf" }.data)
        // khúc đầu hỏng một lần (503): hỏi phiên đã nhận tới đâu rồi gửi tiếp
        fake.failNextChunk = 1
        val r2 = DriveUploader(client()).upload("goc", listOf(UploadItem(listOf("khac"), "lon.pdf", f)))
        assertEquals(1, r2.uploaded.size)
        assertArrayEquals(big, fake.nodes.last { it.name == "lon.pdf" }.data)
    }

    @Test fun dayFolderFromLotNameOrDate() {
        assertEquals("5/11", DriveUploader.dayFolder("05.11.26", Instant.EPOCH))
        assertEquals("5/11", DriveUploader.dayFolder("5.11.26pm", Instant.EPOCH))
        assertEquals("14/11", DriveUploader.dayFolder("Lô thử", Instant.parse("2026-11-14T03:00:00Z"), ZoneOffset.UTC))
        assertEquals("2/11", DriveUploader.key("02/11"))
        assertEquals("an đức", DriveUploader.key(" An Đức "))
    }

    @Test fun folderIdFromLinks() {
        assertEquals("1AbCdEfGhIjKlMnOp", DriveClient.folderId("https://drive.google.com/drive/folders/1AbCdEfGhIjKlMnOp?usp=sharing"))
        assertEquals("1AbCdEfGhIjKlMnOp", DriveClient.folderId("https://drive.google.com/open?id=1AbCdEfGhIjKlMnOp"))
        assertEquals(null, DriveClient.folderId("không phải"))
    }

    @Test fun cacheKeepsBytesWhileSourceIsUnchanged() {
        val cache = UploadCache(File(dir, "cache"))
        var renders = 0
        fun render(text: String): (File) -> Unit = { it.writeText("$text ${++renders}") }
        val a = cache.file("5/11/x.pdf", "nguon1", render("pdf")).readBytes()
        val b = UploadCache(File(dir, "cache")).file("5/11/x.pdf", "nguon1", render("pdf")).readBytes()
        assertArrayEquals(a, b); assertEquals(1, renders)
        val c = cache.file("5/11/x.pdf", "nguon2", render("pdf")).readBytes()
        assertNotEquals(String(a), String(c)); assertEquals(2, renders)
        cache.keepOnly(emptySet())
        assertEquals(listOf("index.json"), File(dir, "cache").list()!!.toList())
    }
}
