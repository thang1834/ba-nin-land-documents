import Foundation
import Testing
@testable import SmartDocCore

/// Bản đồ của giao diện Bá Nin đưa từ Mac sang iPhone: tìm thư mục Bá Nin, liệt kê bộ / tờ, so với sổ đã lấy, tải qua hub.
/// Thư mục, tên bộ, nội dung tờ đều là giả.
@Suite("Bản đồ Mac đưa iPhone")
struct MapShareTests {
    /// Thư mục Bá Nin giả: địa bàn đang làm `bac_ninh/cam_ly` có hai bộ và một bộ trống, địa bàn `bac_ninh/viet_yen` có một
    /// bộ trùng tên; thư mục sổ cấp giấy có "Cẩm Lý.xlsx".
    static func makeBaNin() throws -> (baNin: URL, registers: URL) {
        let root = try LandFormLot.tempDir()
        let baNin = root.appendingPathComponent("ba-nin-land-documents", isDirectory: true)
        let data = baNin.appendingPathComponent("data", isDirectory: true)
        try write("{\"dia_ban\": \"bac_ninh/cam_ly\"}", to: data.appendingPathComponent("cau_hinh.json"))
        let camLy = data.appendingPathComponent("bac_ninh/cam_ly", isDirectory: true)
        try write("""
        {"chinh": "sau_quy_hoach", "bo": {"cam_ly": {"ten": "Cẩm Lý", "mau": "#000"},
         "dan_hoi_o": {"ten": "Đan Hội-Ở", "mau": "#e53935"}, "sau_quy_hoach": {"ten": "Sau quy hoạch"}}}
        """, to: camLy.appendingPathComponent("ban_do/bo_ban_do.json"))
        let input = camLy.appendingPathComponent("dau_vao/ban_do", isDirectory: true)
        try write("tờ 1", to: input.appendingPathComponent("cam_ly/DC 1.dgn"))
        try write("tờ 10", to: input.appendingPathComponent("cam_ly/DC 10.dgn"))
        try write("bản sửa", to: input.appendingPathComponent("cam_ly/to 1-vt/thua-121.dgn"))
        try write("ghi chú", to: input.appendingPathComponent("cam_ly/ghi chu.txt"))
        try write("", to: input.appendingPathComponent("cam_ly/DC 2.dgn"))
        try write("tờ 59", to: input.appendingPathComponent("dan_hoi_o/dc59 in.dgn"))
        try FileManager.default.createDirectory(at: input.appendingPathComponent("sau_quy_hoach"), withIntermediateDirectories: true)
        try write("đọc dở", to: input.appendingPathComponent("raw/DC 3.dgn"))
        // Bộ của địa bàn khác trùng tên bộ đã có: thêm mã bộ vào tên. Bộ không ghi trong bo_ban_do.json: tên là tên thư mục.
        let vietYen = data.appendingPathComponent("bac_ninh/viet_yen", isDirectory: true)
        try write("{\"bo\": {\"cam_ly\": {\"ten\": \"Cẩm Lý\"}}}", to: vietYen.appendingPathComponent("ban_do/bo_ban_do.json"))
        try write("tờ 5", to: vietYen.appendingPathComponent("dau_vao/ban_do/cam_ly/DC 5.dgn"))
        try write("tờ 7", to: vietYen.appendingPathComponent("dau_vao/ban_do/tu_do/DC 7.dgn"))
        let registers = root.appendingPathComponent("Bản đồ", isDirectory: true)
        try write("sổ", to: registers.appendingPathComponent("Cẩm Lý.xlsx"))
        try write("sổ khác", to: registers.appendingPathComponent("Vũ Xá.xlsx"))
        return (baNin, registers)
    }

    static func write(_ text: String, to url: URL) throws {
        try FileManager.default.createDirectory(at: url.deletingLastPathComponent(), withIntermediateDirectories: true)
        try Data(text.utf8).write(to: url)
    }

    @Test("Liệt kê bộ bản đồ của web theo tên có dấu, kèm sổ cùng tên; bỏ bộ trống, raw/, file 0 byte và file khác .dgn")
    func catalog() throws {
        let (baNin, registers) = try Self.makeBaNin()
        let catalog = MapShare.catalog(MapShareSource(baNin: baNin, registers: registers))
        #expect(catalog.list.note == nil)
        #expect(catalog.list.files.map(\.path) == [
            "Cẩm Lý/DC 1.dgn", "Cẩm Lý/DC 10.dgn", "Cẩm Lý/to 1-vt/thua-121.dgn", "Đan Hội-Ở/dc59 in.dgn",
            "Cẩm Lý (cam_ly)/DC 5.dgn", "tu_do/DC 7.dgn", "Cẩm Lý.xlsx",
        ])
        #expect(catalog.sheetCount == 6)
        #expect(catalog.list.files.first?.size == Int64("tờ 1".utf8.count))
        let url = try #require(catalog.url(for: "Đan Hội-Ở/dc59 in.dgn".decomposedStringWithCanonicalMapping))
        #expect(try String(contentsOf: url, encoding: .utf8) == "tờ 59")
        #expect(catalog.url(for: "Cẩm Lý/ghi chu.txt") == nil)
        #expect(catalog.url(for: "../cau_hinh.json") == nil)
    }

    @Test("Chưa tìm thấy thư mục Bá Nin hay chưa có tờ nào: danh sách rỗng kèm lời nói vì sao")
    func emptyCatalog() throws {
        #expect(MapShare.catalog(MapShareSource()).list.note?.contains("thư mục Bá Nin") == true)
        let empty = try LandFormLot.tempDir()
        try Self.write("{}", to: empty.appendingPathComponent("data/cau_hinh.json"))
        let list = MapShare.catalog(MapShareSource(baNin: empty)).list
        #expect(list.files.isEmpty)
        #expect(list.note?.contains("chưa có bản đồ") == true)
    }

    @Test("Đoán thư mục Bá Nin từ nguồn cập nhật dựng sẵn của app Mac, không được thì thư mục quen")
    func guess() throws {
        let (baNin, _) = try Self.makeBaNin()
        let feed = baNin.appendingPathComponent("ba-nin-quet/release/latest.json").absoluteString
        #expect(MapShare.guessBaNinFolder(updateFeed: feed, home: URL(fileURLWithPath: "/khong-co"))?.standardizedFileURL
                == baNin.standardizedFileURL)
        #expect(MapShare.guessBaNinFolder(updateFeed: "https://example.invalid/latest.json", home: URL(fileURLWithPath: "/khong-co")) == nil)
        let home = baNin.deletingLastPathComponent().appendingPathComponent("nha", isDirectory: true)
        try FileManager.default.createDirectory(at: home.appendingPathComponent("Documents/jobs"), withIntermediateDirectories: true)
        try FileManager.default.createSymbolicLink(at: home.appendingPathComponent("Documents/jobs/ba-nin-land-documents"),
                                                   withDestinationURL: baNin)
        #expect(MapShare.guessBaNinFolder(updateFeed: nil, home: home) != nil)
    }

    @Test("So với sổ đã lấy: tải file mới và file đổi, xóa file Mac thôi đưa; tờ xóa tay chỉ tải lại khi người dùng bấm lấy")
    func plan() {
        let a = MapShareFile(path: "Cẩm Lý/DC 1.dgn", size: 10, modified: 100)
        let b = MapShareFile(path: "Cẩm Lý/DC 2.dgn", size: 20, modified: 100)
        let c = MapShareFile(path: "Vũ Xá/DC 3.dgn", size: 30, modified: 100)
        let changedB = MapShareFile(path: b.path, size: 20, modified: 200)
        let held = [a.path: a, b.path: b, "Đan Hội/DC 9.dgn": MapShareFile(path: "Đan Hội/DC 9.dgn", size: 9, modified: 1)]
        let local: [String: Int64] = [b.path: 20]   // DC 1 đã xóa tay trên iPhone

        let auto = MapShare.plan(remote: [a, changedB, c], held: held, refetchMissing: false) { local[$0] }
        #expect(auto.download == [changedB, c])
        #expect(auto.remove == ["Đan Hội/DC 9.dgn"])

        let manual = MapShare.plan(remote: [a, changedB, c], held: held, refetchMissing: true) { local[$0] }
        #expect(manual.download == [a, changedB, c])

        let same = MapShare.plan(remote: [a, b], held: [a.path: a, b.path: b], refetchMissing: true) { _ in 0 }
        #expect(same.download == [a, b])   // máy không còn file nào (cỡ 0): bấm lấy là tải lại
        #expect(MapShare.plan(remote: [a, b], held: [a.path: a, b.path: b], refetchMissing: false) { _ in nil }.isEmpty)

        // Đường dẫn thoát khỏi kho bị bỏ qua.
        let bad = MapShareFile(path: "../Batches/x.dgn", size: 1, modified: 1)
        #expect(MapShare.plan(remote: [bad], held: [:], refetchMissing: true) { _ in nil }.download.isEmpty)
        #expect(!MapShare.isSafe("/etc/x.dgn") && !MapShare.isSafe("a//b.dgn") && !MapShare.isSafe("a/./b.dgn"))
        #expect(MapShare.isSafe("Cẩm Lý/to 1-vt/thua-121.dgn"))
    }

    @Test("iPhone đã ghép lấy danh sách và từng file qua hub; file ngoài danh sách 404; sai mã ghép thì từ chối")
    @MainActor
    func throughHub() async throws {
        let (baNin, registers) = try Self.makeBaNin()
        let store = try BatchStore(root: LandFormLot.tempDir().appendingPathComponent("Batches"))
        let hub = FormSyncHub.detached(store: store, device: UUID(), name: "Mac Mẫu", token: "macsynctoken1",
                                       backend: .init(maps: { MapShareSource(baNin: baNin, registers: registers) }))
        let paired = FormSyncDirectTransport(token: "macsynctoken1") { await hub.handle($0) }
        let list = try #require(try await MapShare.list(transport: paired))
        #expect(list.files.count == 7)
        let data = try await MapShare.download("Cẩm Lý/DC 10.dgn", transport: paired)
        #expect(String(decoding: data, as: UTF8.self) == "tờ 10")

        let phone = try LandFormLot.tempDir().appendingPathComponent("Maps", isDirectory: true)
        try MapShare.write(data, root: phone, path: "Cẩm Lý/DC 10.dgn")
        #expect(try String(contentsOf: phone.appendingPathComponent("Cẩm Lý/DC 10.dgn"), encoding: .utf8) == "tờ 10")
        #expect(throws: FormSyncError.self) { try MapShare.write(data, root: phone, path: "../ngoai.dgn") }

        await #expect(throws: FormSyncError.self) { _ = try await MapShare.download("../cau_hinh.json", transport: paired) }
        await #expect(throws: FormSyncError.self) { _ = try await MapShare.download("Cẩm Lý/ghi chu.txt", transport: paired) }

        // Tờ mới thêm trên Mac sau lần liệt kê trước: hub đọc lại danh sách rồi mới trả.
        try Self.write("tờ 11", to: baNin.appendingPathComponent("data/bac_ninh/cam_ly/dau_vao/ban_do/cam_ly/DC 11.dgn"))
        #expect(String(decoding: try await MapShare.download("Cẩm Lý/DC 11.dgn", transport: paired), as: UTF8.self) == "tờ 11")

        let wrong = FormSyncDirectTransport(token: "khongdungma1") { await hub.handle($0) }
        await #expect(throws: FormSyncError.forbidden) { _ = try await MapShare.list(transport: wrong) }
    }

    @Test("Mac bản cũ chưa có đường lấy bản đồ: iPhone nhận nil, không báo lỗi lạ")
    func oldMac() async throws {
        let old = FormSyncDirectTransport(token: "t") { _ in .text("Không có yêu cầu này.", status: 404) }
        #expect(try await MapShare.list(transport: old) == nil)
    }
}
