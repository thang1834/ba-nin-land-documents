import Foundation
import Testing
@testable import SmartDocCore

// Mọi dữ liệu trong test đều giả: tên người, số thửa, địa chỉ không có thật.

@Suite struct LotHamletNameTests {
    private var cal: Calendar {
        var cal = Calendar(identifier: .gregorian)
        cal.timeZone = TimeZone(secondsFromGMT: 7 * 3600)!
        return cal
    }

    private func day(_ d: Int, _ m: Int, hour: Int = 9) -> Date {
        cal.date(from: DateComponents(year: 2026, month: m, day: d, hour: hour))!
    }

    @Test func buildsNameWithHamlet() {
        #expect(Naming.batchName(for: day(6, 11), hamlet: "Tam Kiệu", calendar: cal) == "06.11.26_TamKieu")
        #expect(Naming.batchName(for: day(11, 11), hamlet: "Đan Hội", calendar: cal) == "11.11.26_DanHoi")
        #expect(Naming.batchName(for: day(6, 11), hamlet: "trung  tâm", calendar: cal) == "06.11.26_TrungTam")
        #expect(Naming.batchName(for: day(6, 11), hamlet: nil, calendar: cal) == "06.11.26")
        #expect(Naming.batchName(for: day(6, 11), hamlet: " - ", calendar: cal) == "06.11.26")
        #expect(Naming.hamletTag("Hoàng Lạt") == "HoangLat")
        #expect(Naming.hamletTag("Vũ Xá") == "VuXa")
    }

    @Test func readsDateOfHamletLots() {
        for name in ["06.11.26_TamKieu", "06.11.26_TamKieu-2", "6.11.26_DanHoi", "06.11.2026_Tam2"] {
            #expect(Naming.batchDate(from: name, calendar: cal) == cal.startOfDay(for: day(6, 11)))
        }
        #expect(Naming.batchHamletTag(from: "06.11.26_TamKieu-2") == "TamKieu")
        #expect(Naming.batchHamletTag(from: "06.11.26") == nil)
        #expect(Naming.batchHamletTag(from: "06.11.26-2") == nil)
        #expect(Naming.batchSession(from: "06.11.26_TamKieu") == nil)
        // Không phải tên lô theo ngày: giữ như trước.
        for name in ["06.11.26_", "06.11.26_Tam Kieu", "06.11.26pm-copy", "06.11.26_TamKieu-copy"] {
            #expect(Naming.batchDate(from: name, calendar: cal) == nil)
        }
    }

    @Test func autoLotNames() {
        let today = day(15, 11)
        #expect(Naming.isAutoBatchName("15.11.26", on: today, calendar: cal))
        #expect(Naming.isAutoBatchName("15.11.26_TamKieu", on: today, calendar: cal))
        #expect(!Naming.isAutoBatchName("15.11.26_TamKieu-2", on: today, calendar: cal))
        #expect(!Naming.isAutoBatchName("15.11.26-2", on: today, calendar: cal))
        #expect(!Naming.isAutoBatchName("15.11.26am", on: today, calendar: cal))
        #expect(!Naming.isAutoBatchName("14.11.26_TamKieu", on: today, calendar: cal))
        #expect(!Naming.isAutoBatchName("Bổ sung", on: today, calendar: cal))
    }

    @Test func driveFindsHamletOfBuiltName() {
        let choices = ["An Đức", "Tam Kiệu", "Trung Tâm", "Đan Hội", "Hoàng Lạt"]
        for hamlet in choices {
            let name = Naming.batchName(for: day(6, 11), hamlet: hamlet, calendar: cal)
            #expect(DriveLayout.hamlet(inLotName: name, among: choices) == hamlet)
            #expect(DriveLayout.dayFolderName(batchName: name, createdAt: Date()) == "6/11")
        }
    }
}

@Suite struct HamletReaderTests {
    static let choices = ["An Đức", "Chợ Sa", "Tứ Sơn", "Tam Kiệu", "Trung Tâm", "Liên Phong", "Vũ Xá", "Hoàng Lạt", "Đan Hội"]

    private func read(_ pages: [[String]]) -> String? {
        HamletReader.hamlet(pages: pages, among: Self.choices)
    }

    /// Trang 1: chủ và địa chỉ thường trú. Trang 2: thửa đất và địa chỉ thửa.
    private func gcn(owner: String, parcel: String) -> [[String]] {
        [["GIẤY CHỨNG NHẬN", "QUYỀN SỬ DỤNG ĐẤT", "I. Người sử dụng đất", "Ông: Nguyễn Văn A, năm sinh 1960",
          "Địa chỉ thường trú: \(owner)", "AB 123456"],
         ["II. Thửa đất", "a) Thửa đất số: 12 ; b) Tờ bản đồ số: 7", "c) Địa chỉ: \(parcel)", "d) Diện tích: 300 m2"]]
    }

    @Test func oldHamletsMapToNewOnes() {
        #expect(read(gcn(owner: "Thôn Kiệu Bắc, xã Cẩm Lý", parcel: "Thôn Kiệu Bắc, xã Cẩm Lý, huyện Lục Nam")) == "Tam Kiệu")
        #expect(read(gcn(owner: "thôn Kiệu Đông", parcel: "thôn Kiệu Đông, xã Cẩm Lý")) == "Tam Kiệu")
        #expect(read(gcn(owner: "Thôn Hồ Dầu", parcel: "Thôn Hồ Dầu - xã Cẩm Lý")) == "Tam Kiệu")
        #expect(read(gcn(owner: "Thôn Hồ Chúc", parcel: "Thôn Hồ Chúc, xã Cẩm Lý")) == "Trung Tâm")
        #expect(read(gcn(owner: "Thôn Bưởi, xã Đan Hội", parcel: "Thôn Bưởi, xã Đan Hội, huyện Lục Nam")) == "Đan Hội")
        #expect(read(gcn(owner: "Thôn Triệu", parcel: "Thôn Triệu, xã Đan Hội")) == "Đan Hội")
    }

    @Test func newHamletNamesMatchTheList() {
        #expect(read(gcn(owner: "Thôn Vũ Xá", parcel: "Thôn Vũ Xá, xã Cẩm Lý, tỉnh Bắc Ninh")) == "Vũ Xá")
        // OCR lẫn dấu và hoa thường vẫn khớp, trả đúng tên trong danh sách.
        #expect(read(gcn(owner: "THÔN AN ĐỨC", parcel: "thon an duc, xa cam ly")) == "An Đức")
    }

    @Test func parcelAddressWinsOverOwnerAddress() {
        #expect(read(gcn(owner: "Thôn Hồ Chúc, xã Cẩm Lý", parcel: "Thôn Kiệu Bắc, xã Cẩm Lý")) == "Tam Kiệu")
        // Không có địa chỉ thửa (sổ cũ): lấy địa chỉ trên trang 1.
        let cover = [["GIẤY CHỨNG NHẬN", "Địa chỉ thường trú: Thôn Hồ Chúc, xã Cẩm Lý", "AB 123456"]]
        #expect(read(cover) == "Trung Tâm")
        // Địa chỉ thường trú trên chính trang thửa đất (mẫu một tờ) không làm hỏng địa chỉ thửa.
        let single = [["Thửa đất số: 3, tờ bản đồ số: 9", "Địa chỉ: Thôn Chợ Sa, xã Cẩm Lý",
                       "Người sử dụng đất: Bà Trần Thị B", "Địa chỉ thường trú: Thôn Kiệu Đông"]]
        #expect(read(single) == "Chợ Sa")
    }

    @Test func oldCommuneDanHoiCoversAnyHamlet() {
        // Thôn lạ nhưng thuộc xã Đan Hội cũ, tên xã ở dòng sau.
        #expect(read(gcn(owner: "", parcel: "Thôn Mới Lạ,")) == nil)
        let wrapped = [["Thửa đất số: 1, tờ bản đồ số: 2", "Địa chỉ: Thôn Mới Lạ,", "xã Đan Hội, huyện Lục Nam"]]
        #expect(read(wrapped) == "Đan Hội")
        let fieldOnly = [["Thửa đất số: 1, tờ bản đồ số: 2", "Địa chỉ: Xứ đồng Cửa Đình, xã Đan Hội"]]
        #expect(read(fieldOnly) == "Đan Hội")
    }

    @Test func unsureGivesNil() {
        // Thôn cũ chưa có trong bảng.
        #expect(read(gcn(owner: "Thôn Tân Mỹ", parcel: "Thôn Tân Mỹ, xã Cẩm Lý")) == nil)
        // Hai thôn khác nhau trong địa chỉ thửa.
        let two = [["Thửa đất số: 4, tờ bản đồ số: 5", "Địa chỉ: Thôn Kiệu Bắc", "Thôn Hồ Chúc"]]
        #expect(read(two) == nil)
        // Không có chữ thôn nào.
        #expect(read([["GIẤY CHỨNG NHẬN", "AB 123456"]]) == nil)
        #expect(read([]) == nil)
        // Thôn mới không có trong danh sách của Cài đặt.
        #expect(HamletReader.hamlet(pages: gcn(owner: "", parcel: "Thôn Kiệu Bắc"), among: ["Trung Tâm"]) == nil)
        #expect(HamletReader.hamlet(pages: gcn(owner: "", parcel: "Thôn Kiệu Bắc"), among: []) == nil)
        // "Trung tâm" không đi sau chữ thôn (tên cơ quan) không phải thôn.
        let office = [["Thửa đất số: 4, tờ bản đồ số: 5", "Địa chỉ: Thôn Hồ Dầu", "Trung tâm phát triển quỹ đất"]]
        #expect(read(office) == "Tam Kiệu")
    }

    @Test func lotsOnPeerFromLedger() throws {
        let dir = FileManager.default.temporaryDirectory.appendingPathComponent("hamlet-ledger-\(UUID().uuidString)")
        defer { try? FileManager.default.removeItem(at: dir) }
        #expect(FormSyncBase.onPeers(in: dir).cases.isEmpty)
        try FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        let peer = UUID(), lot = UUID(), synced = UUID(), hidden = UUID()
        var base = FormSyncBase(peer: peer)
        base[lot] = .init(name: "15.11.26", kind: nil, createdAt: Date(), local: [synced: "a"], remote: [synced: "a"],
                          hidden: [hidden])
        try FormSync.encoder.encode(base).write(to: dir.appendingPathComponent("base-\(peer.uuidString).json"))
        try Data("rác".utf8).write(to: dir.appendingPathComponent("base-hong.json"))
        let found = FormSyncBase.onPeers(in: dir)
        #expect(found.batches == [lot])
        #expect(found.cases == [synced, hidden])
    }
}
