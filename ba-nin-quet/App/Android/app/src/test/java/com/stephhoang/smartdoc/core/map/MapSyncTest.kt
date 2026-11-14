package com.stephhoang.smartdoc.core.map

import com.stephhoang.smartdoc.core.drive.DriveClient
import com.stephhoang.smartdoc.core.drive.DriveError
import mockwebserver3.Dispatcher
import mockwebserver3.MockResponse
import mockwebserver3.MockWebServer
import mockwebserver3.RecordedRequest
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test
import java.io.File
import java.nio.file.Files

/** Drive giả: cây `Cẩm Lý/ban_do/{bo_ban_do.json, cam_ly/{7,8}.json}` + `Cẩm Lý/dau_vao/ban_do/` (phải bỏ). */
class MapSyncTest {
    private val server = MockWebServer()
    private val files = mutableMapOf<String, String>()   // id → nội dung
    private var md5 = mutableMapOf("t7" to "a", "t8" to "b")
    private var listed = mutableListOf("t7", "t8")
    val downloads = mutableListOf<String>()
    private lateinit var dir: File

    private fun f(id: String, name: String, mime: String, parent: String, extra: String = "") =
        """{"id":"$id","name":"$name","mimeType":"$mime","parents":["$parent"]$extra}"""

    private fun ok(body: String) = MockResponse.Builder().code(200).body(body).build()

    @Before fun start() {
        files["t7"] = FakeSheets.sheet("7", FakeSheets.parcel(12, 433000.0, 2345000.0, 20.0, chu = "Nguyễn Văn Mẫu"))
        files["t8"] = FakeSheets.sheet("8", FakeSheets.parcel(3, 433100.0, 2345000.0, 20.0))
        files["cfg"] = """{"chinh": "cam_ly", "bo": {"cam_ly": {"ten": "Cẩm Lý"}}}"""
        server.dispatcher = object : Dispatcher() {
            override fun dispatch(request: RecordedRequest): MockResponse {
                val url = request.url
                if (request.headers["Authorization"] != "Bearer tok") return MockResponse.Builder().code(401).body("{}").build()
                val path = url.encodedPath
                val q = url.queryParameter("q") ?: ""
                val folder = DriveClient.FOLDER
                return when {
                    path == "/drive/v3/files" && q.startsWith("name = 'ban_do'") -> ok("""{"files":[${f("bd", "ban_do", folder, "xa")},${f("bd2", "ban_do", folder, "dv")}]}""")
                    path == "/drive/v3/files" && q.startsWith("sharedWithMe") -> ok("""{"files":[${f("chia", "Xã Chia Sẻ", folder, "goc_khac")},${f("tinh2", "Tỉnh Hai", folder, "goc_khac")}]}""")
                    path == "/drive/v3/files" && q.startsWith("(") -> {
                        // câu hỏi gộp nhiều thư mục cha: trả con của mọi cha được hỏi
                        val asked = Regex("'([^']+)' in parents").findAll(q).map { it.groupValues[1] }.toSet()
                        val tree = mapOf("chia" to listOf(f("bdc", "ban_do", folder, "chia")),
                            "tinh2" to listOf(f("xa2", "Xã Trong Tỉnh", folder, "tinh2"), f("dv2", "dau_vao", folder, "tinh2")),
                            "xa2" to listOf(f("bdx", "ban_do", folder, "xa2")), "dv2" to listOf(f("bdd", "ban_do", folder, "dv2")))
                        val only = if (q.contains("name = 'ban_do'")) "\"name\":\"ban_do\"" else ""
                        ok("""{"files":[${asked.flatMap { tree[it].orEmpty() }.filter { only.isEmpty() || it.contains(only) }.joinToString(",")}]}""")
                    }
                    path == "/drive/v3/files" && q.startsWith("'bd' in parents") -> ok("""{"files":[${f("cfg", "bo_ban_do.json", "application/json", "bd")},${f("bo", "cam_ly", folder, "bd")}]}""")
                    path == "/drive/v3/files" && q.startsWith("'bo' in parents") -> {
                        val items = listed.map { id -> f(id, id.removePrefix("t") + ".json", "application/json", "bo", ""","md5Checksum":"${md5[id]}"""") }
                        // trang 2 để thử lật trang
                        if (url.queryParameter("pageToken") == null && items.size > 1) ok("""{"files":[${items.first()}],"nextPageToken":"p2"}""")
                        else ok("""{"files":[${if (url.queryParameter("pageToken") == null) items.joinToString(",") else items.drop(1).joinToString(",")}]}""")
                    }
                    path == "/drive/v3/files/xa" -> ok(f("xa", "Cẩm Lý", folder, "tinh", ""","appProperties":{"gv":"bac_ninh/cam_ly","gl":"dia_ban"}"""))
                    path == "/drive/v3/files/dv" -> ok(f("dv", "dau_vao", folder, "xa"))
                    path.startsWith("/drive/v3/files/") && url.queryParameter("alt") == "media" -> {
                        val id = path.removePrefix("/drive/v3/files/"); downloads += id
                        files[id]?.let(::ok) ?: MockResponse.Builder().code(404).body("{}").build()
                    }
                    else -> MockResponse.Builder().code(404).body("""{"error":{"message":"không có $path"}}""").build()
                }
            }
        }
        server.start()
        dir = Files.createTempDirectory("bando").toFile()
    }

    @After fun stop() { server.close(); dir.deleteRecursively() }

    private fun client(token: String = "tok") = DriveClient({ token }, server.url("/"))

    @Test fun findsAreasSkippingDgnSourceFolder() {
        val areas = MapSync(client()).areas()
        // ban_do trong thư mục được chia sẻ (không ra khi tìm theo tên trên cả Drive), kể cả sâu một cấp; bỏ dau_vao/ban_do
        assertEquals(listOf(MapArea("xa", "bd", "Cẩm Lý", "bac_ninh/cam_ly"), MapArea("chia", "bdc", "Xã Chia Sẻ", null),
            MapArea("xa2", "bdx", "Xã Trong Tỉnh", null)), areas)
    }

    @Test fun readsSetsWithMain() {
        val (cfg, sets) = MapSync(client()).sets(MapArea("xa", "bd", "Cẩm Lý", null))
        assertEquals("cam_ly", cfg.main)
        assertEquals(listOf(MapSet("cam_ly", "Cẩm Lý", "bo")), sets)
    }

    @Test fun downloadsOnlyChangedSheetsAndRemovesGoneOnes() {
        val sync = MapSync(client())
        val set = MapSet("cam_ly", "Cẩm Lý", "bo")
        val r1 = sync.download(set, dir)
        assertEquals(2, r1.downloaded); assertEquals(listOf("t7", "t8"), downloads)
        assertEquals(listOf("7", "8"), readIndex(dir).map { it.sheet })

        downloads.clear()
        assertEquals(0, sync.download(set, dir).downloaded)
        assertTrue(downloads.isEmpty())

        md5["t8"] = "c"; listed.remove("t7")
        val r3 = sync.download(set, dir)
        assertEquals(listOf("t8"), downloads)
        assertEquals(1, r3.removed)
        assertFalse(File(dir, "7.json").exists())
        assertEquals(listOf("8"), readIndex(dir).map { it.sheet })
    }

    @Test fun expiredTokenIsAuthError() {
        val e = runCatching { MapSync(client("cu")).areas() }.exceptionOrNull()
        assertTrue(e is DriveError && e.auth)
    }

    @Test fun rejectsUnsafeSheetNames() {
        assertTrue(MapSync.safeSheetName("7.json")); assertTrue(MapSync.safeSheetName("12a.json")); assertTrue(MapSync.safeSheetName("Tờ 5 (mới).json"))
        for (bad in listOf("../7.json", "a/7.json", "a\\7.json", ".7.json", "_chi_muc.json", "7..json", "7.txt"))
            assertFalse(bad, MapSync.safeSheetName(bad))
        assertEquals("cam_ly", MapSync.safeDirName("cam_ly")); assertEquals("______x", MapSync.safeDirName("../../x"))
    }

    @Test fun quotesQueryStrings() {
        assertEquals("'a\\'b\\\\c'", DriveClient.quote("a'b\\c"))
    }
}
