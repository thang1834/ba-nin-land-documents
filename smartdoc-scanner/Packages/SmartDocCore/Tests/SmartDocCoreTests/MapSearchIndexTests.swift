import Foundation
import Testing
@testable import SmartDocCore

/// Tờ bản đồ giả: thửa vuông cạnh 10 m, toạ độ cỡ VN-2000. Tên giả.
enum FakeMap {
    static let t0 = Date(timeIntervalSince1970: 1_700_000_000)

    static func parcel(_ number: Int, x: Double = 580_000, y: Double = 2_340_000, area: Double? = nil, landUse: String? = "ONT",
                       owner: String? = nil) -> CadastralParcel {
        let x = x + Double(number) * 12.345_678, y = y + 0.123_456
        let ring = [MapPoint(x, y), MapPoint(x + 10, y), MapPoint(x + 10, y + 10), MapPoint(x, y + 10)]
        return CadastralParcel(number: number, area: area, landUse: landUse, owner: owner, label: MapPoint(x + 5, y + 5),
                               ring: ring, ringArea: 100, bounds: MapRect(points: ring))
    }

    static func sheet(_ parcels: [CadastralParcel]) -> CadastralSheetIndex {
        CadastralSheetIndex(parcels: parcels, bounds: parcels.reduce(MapRect.empty) { $0.union($1.bounds) })
    }

    static func file(_ path: String, modified: Date = t0) -> MapSheetFile {
        var parts = path.split(separator: "/").map(String.init)
        let name = parts.removeLast()
        return MapSheetFile(relativePath: path, commune: parts.count > 0 ? parts[0] : "", folder: parts.dropFirst().joined(separator: "/"),
                            sheet: MapCatalog.sheetNumber(fromFileName: name), title: String(name.dropLast(4)), size: 100,
                            modified: modified)
    }

    static func entry(_ row: Int, sheet: Int?, parcels: [Int], holder: String, serial: String? = nil,
                      commune: String = "Xã Thử", hamlet: String = "Thôn Đông") -> ParcelRegisterEntry {
        ParcelRegisterEntry(commune: commune, hamlet: hamlet, row: row, sheet: sheet, parcels: parcels,
                            parcelText: parcels.map(String.init).joined(separator: ", "), holder: holder, serial: serial,
                            bookNumber: nil, bookDate: nil, note: nil)
    }

    /// Hai xã; tờ 100 của Xã Thử có tờ chính và một bản sửa mới hơn trong thư mục con.
    static func index() -> MapSearchIndex {
        let primary = file("Xã Thử/DC 100.dgn")
        let edited = file("Xã Thử/sửa/DC 100.dgn", modified: t0.addingTimeInterval(1000))
        let next = file("Xã Thử/DC 101.dgn")
        let small = file("Xã Thử/DC 25.dgn")
        let frame = file("Xã Thử/khung.dgn")
        let other = file("Ấp Giả/DC 100.dgn")
        return MapSearchIndex(
            files: [small, primary, next, frame, edited, other],
            sheets: [
                primary.id: sheet([parcel(25, area: 245.6, owner: "Nguyễn Văn Tuấn"), parcel(26, owner: "Hoàng Văn Bản Đồ"), parcel(27)]),
                edited.id: sheet([parcel(25, area: 999), parcel(30, area: 30)]),
                next.id: sheet([parcel(5, area: 1245.65, landUse: "LUC"), parcel(25)]),
                small.id: sheet([parcel(1), parcel(2)]),
                frame.id: sheet([parcel(25, owner: "Nguyễn Văn Khung")]),
                other.id: sheet([parcel(25, area: 80, owner: "Nguyễn Văn Tuấn")]),
            ],
            failures: ["Xã Thử/DC 99.dgn": "hỏng"],
            registers: [
                entry(2, sheet: 100, parcels: [25], holder: "Nguyễn Văn Tuấn", serial: "DA 335796"),
                entry(3, sheet: 101, parcels: [5, 6], holder: "Trần Thị Bình"),
                entry(4, sheet: 130, parcels: [25], holder: "Lê Văn Đức"),
                entry(5, sheet: nil, parcels: [], holder: "Phạm Văn Tuấn Anh", hamlet: "Thôn Tây"),
            ])
    }
}

/// Ghi lại các lần đọc tờ của `MapIndexer` (đọc song song nên có khoá).
final class SheetReadLog: @unchecked Sendable {
    private let lock = NSLock()
    private var names: [String] = []
    private var active = 0
    private var maxActive = 0

    var count: Int { lock.withLock { names.count } }
    var peak: Int { lock.withLock { maxActive } }
    var read: [String] { lock.withLock { names } }

    /// Nội dung file giả: "1,2,3" là các số thửa; "hỏng" là file đọc lỗi.
    var reader: @Sendable (URL) throws -> CadastralSheetIndex {
        { [self] url in
            lock.withLock {
                names.append(url.lastPathComponent.precomposedStringWithCanonicalMapping)
                active += 1
                maxActive = max(maxActive, active)
            }
            defer { lock.withLock { active -= 1 } }
            Thread.sleep(forTimeInterval: 0.005)
            let text = try String(contentsOf: url, encoding: .utf8)
            if text.hasPrefix("hỏng") { throw DgnReadError.corrupted("phần tử lạ") }
            return FakeMap.sheet(text.split(separator: ",").compactMap { Int($0) }.map { FakeMap.parcel($0) })
        }
    }
}

@Suite struct MapSearchIndexTests {
    // MARK: Tra cứu

    @Test func parcelPrefersThePrimarySheetThenFallsBack() throws {
        let index = FakeMap.index()
        let (file, parcel) = try #require(index.parcel(commune: "Xã Thử", sheet: 100, number: 25))
        #expect(file.relativePath == "Xã Thử/DC 100.dgn")
        #expect(parcel.area == 245.6)
        // Chỉ bản sửa có thửa 30; tên xã gõ khác hoa thường, dạng NFD vẫn khớp.
        let (edited, thirty) = try #require(index.parcel(commune: "xã thử".decomposedStringWithCanonicalMapping, sheet: 100, number: 30))
        #expect(edited.relativePath == "Xã Thử/sửa/DC 100.dgn")
        #expect(thirty.number == 30)
        #expect(index.parcel(commune: "Ấp Giả", sheet: 100, number: 25)?.0.commune == "Ấp Giả")
        #expect(index.parcel(commune: "Xã Thử", sheet: 100, number: 99) == nil)
        #expect(index.parcel(commune: "Xã Khác", sheet: 100, number: 25) == nil)

        // Hai tờ chính cùng số: file sửa sau cùng thắng; thư mục con chỉ khi tờ chính không có.
        let older = FakeMap.file("Xã Thử/DC 7.dgn")
        let newer = FakeMap.file("Xã Thử/DC 7-moi.dgn", modified: FakeMap.t0.addingTimeInterval(60))
        let newest = FakeMap.file("Xã Thử/con/DC 7.dgn", modified: FakeMap.t0.addingTimeInterval(600))
        let twins = MapSearchIndex(files: [older, newer, newest], sheets: [
            older.id: FakeMap.sheet([FakeMap.parcel(1, area: 1)]),
            newer.id: FakeMap.sheet([FakeMap.parcel(1, area: 2)]),
            newest.id: FakeMap.sheet([FakeMap.parcel(1, area: 3)]),
        ])
        #expect(twins.parcel(commune: "Xã Thử", sheet: 7, number: 1)?.1.area == 2)
    }

    @Test func sheetAndParcelQueriesMergeTheRegisterRow() throws {
        let index = FakeMap.index()
        for query in ["100/25", "100 25", "tờ 100 thửa 25", "TO 100 THUA 25", "t100 t25", "thửa 25 tờ 100", " 100-25 "] {
            let hits = index.search(query, commune: "Xã Thử")
            #expect(hits.count == 1, "\(query)")
            let hit = try #require(hits.first)
            #expect(hit.title == "Tờ 100 · Thửa 25")
            #expect(hit.file?.relativePath == "Xã Thử/DC 100.dgn")
            #expect(hit.parcel?.area == 245.6)
            #expect(hit.register?.row == 2)
            #expect(hit.subtitle == "Nguyễn Văn Tuấn · 245,6 m² · ONT · DA 335796")
        }
        // Không chọn xã: mọi xã có tờ 100 thửa 25.
        let everywhere = index.search("100/25")
        #expect(everywhere.map { $0.file?.commune } == ["Xã Thử", "Ấp Giả"])
        // Thửa có ở bản sửa mà tờ chính không có.
        #expect(index.search("100/30", commune: "Xã Thử").first?.file?.folder == "sửa")
        // Dòng sổ mà bản đồ chưa có tờ: vẫn ra, không có file.
        let unmapped = try #require(index.search("130/25", commune: "Xã Thử").first)
        #expect(unmapped.file == nil)
        #expect(unmapped.register?.holder == "Lê Văn Đức")
        #expect(unmapped.subtitle == "Lê Văn Đức")
        // Thửa trên bản đồ mà sổ không có dòng: tên chủ lấy từ nhãn bản đồ.
        let mapOnly = try #require(index.search("100/26", commune: "Xã Thử").first)
        #expect(mapOnly.register == nil)
        #expect(mapOnly.subtitle == "Hoàng Văn Bản Đồ · ≈ 100 m² · ONT")
        #expect(index.search("100/99", commune: "Xã Thử").isEmpty)
    }

    @Test func aBareNumberIsThatParcelOnEverySheetOfTheChosenCommune() throws {
        let index = FakeMap.index()
        let hits = index.search("25", commune: "Xã Thử")
        // Tờ 25 lên đầu, rồi thửa 25 theo số tờ; dòng sổ tờ 130 chưa có trên bản đồ vẫn có mặt.
        #expect(hits.map(\.title) == ["Tờ 25", "Tờ 100 · Thửa 25", "Tờ 101 · Thửa 25", "Tờ 130 · Thửa 25"])
        #expect(hits[0].parcel == nil && hits[0].file?.title == "DC 25")
        #expect(hits[1].register != nil && hits[1].file?.folder == "")
        #expect(hits.allSatisfy { $0.file?.commune ?? $0.register?.commune == "Xã Thử" })
        // "thửa 25" giống hệt nhưng không có tờ 25.
        #expect(index.search("thửa 25", commune: "Xã Thử").map(\.title) == Array(hits.map(\.title).dropFirst()))
        // Không chọn xã: số trần chỉ mở tờ cùng số.
        #expect(index.search("25").map(\.title) == ["Tờ 25"])
        // "tờ 100": tờ chính trước bản sửa.
        #expect(index.search("tờ 100", commune: "Xã Thử").map { $0.file?.relativePath } == ["Xã Thử/DC 100.dgn", "Xã Thử/sửa/DC 100.dgn"])
        #expect(index.search("tờ 100").count == 3)
        #expect(index.search("25", commune: "Xã Thử", limit: 2).count == 2)
        #expect(index.search("25", commune: "Xã Thử", limit: 0).isEmpty)
    }

    @Test func findsBySerial() throws {
        let index = FakeMap.index()
        for query in ["DA 335796", "da335796", "da-335796", "Da 335796"] {
            let hits = index.search(query)
            #expect(hits.count == 1, "\(query)")
            #expect(hits.first?.register?.serial == "DA 335796")
            #expect(hits.first?.parcel?.number == 25)
            #expect(hits.first?.file?.relativePath == "Xã Thử/DC 100.dgn")
        }
        // Chỉ phần số của seri.
        #expect(index.search("335796").first?.register?.row == 2)
        #expect(index.search("DA 335797").isEmpty)
    }

    @Test func findsByNameWithOrWithoutMarks() throws {
        let index = FakeMap.index()
        // Tên đầy đủ: khớp đầu tên, dòng sổ và nhãn bản đồ của cùng thửa gộp làm một; xã đang chọn trước.
        let full = index.search("nguyen van tuan", commune: "Xã Thử")
        #expect(full.map { $0.file?.commune ?? "" } == ["Xã Thử", "Ấp Giả"])
        #expect(full[0].register?.row == 2 && full[0].parcel?.number == 25)
        #expect(full[1].register == nil && full[1].parcel?.owner == "Nguyễn Văn Tuấn")
        #expect(index.search("Nguyễn Văn Tuấn", commune: "Ấp Giả").first?.file?.commune == "Ấp Giả")

        // Một phần tên: khớp đầu tên xếp trước khớp giữa tên.
        let part = index.search("van tuan", commune: "Xã Thử")
        #expect(Set(part.compactMap { $0.register?.holder ?? $0.parcel?.owner }) == ["Nguyễn Văn Tuấn", "Phạm Văn Tuấn Anh"])
        #expect(index.search("pham van").first?.register?.holder == "Phạm Văn Tuấn Anh")
        let tuan = index.search("tuan")
        #expect(tuan.count == 3)

        // Dòng sổ không ghi tờ, thửa: tên làm dòng chính.
        let anh = try #require(index.search("tuan anh").first)
        #expect(anh.title == "Phạm Văn Tuấn Anh")
        #expect(anh.subtitle == "Thôn Tây")
        // đ → d, không phân biệt hoa thường; dòng sổ hai thửa ra hai kết quả.
        for query in ["Đức", "duc", "LE VAN DUC"] {
            #expect(index.search(query).first?.register?.holder == "Lê Văn Đức", "\(query)")
        }
        let binh = index.search("binh")
        #expect(binh.map(\.title) == ["Tờ 101 · Thửa 5", "Tờ 101 · Thửa 6"])
        #expect(binh[0].subtitle == "Trần Thị Bình · 1.245,65 m² · LUC")
        #expect(binh[1].file == nil)
        // Tên chỉ có trên nhãn bản đồ.
        #expect(index.search("ban do").first?.title == "Tờ 100 · Thửa 26")
        // File không có số tờ không vào tra cứu; giữa chữ không khớp.
        #expect(index.search("khung").isEmpty)
        #expect(index.search("guyen").isEmpty)
        #expect(index.search("   ").isEmpty)
    }

    /// Người tra nhớ lệch một chữ ("Phan" thay vì "Phạm"): không tên nào khớp đúng thì đưa tên gần giống, đánh dấu
    /// `approximate`. Mỗi người trong ô chủ nhiều người là một tên riêng.
    @Test func nearNamesWhenNothingMatchesExactly() throws {
        let file = FakeMap.file("Xã Thử/DC 73.dgn")
        let index = MapSearchIndex(files: [file], sheets: [file.id: FakeMap.sheet([
            FakeMap.parcel(63, area: 371.9, owner: "Phạm Trung Thực"),
            FakeMap.parcel(83, owner: "Nguyễn Nam Toàn, Phần Trăm, Trần Văn Trung"),
            FakeMap.parcel(1, owner: "Phạm Đình Trung"),
        ])], failures: [:], registers: [])

        let exact = index.search("Phạm Trung Thực")
        #expect(exact.map { $0.parcel?.number } == [63])
        let exactIsExact = exact.allSatisfy { !$0.approximate }
        #expect(exactIsExact)

        let near = index.search("Phan Trung Thực")
        #expect(near.map { $0.parcel?.number } == [63])
        let nearIsNear = near.allSatisfy { $0.approximate }
        #expect(nearIsNear)
        // "Phan Trung" không ghép "Phần" của người này với "Trung" của người kia trong cùng ô chủ.
        // Gần giống mà đúng thứ tự, liền nhau từ đầu tên xếp trước.
        let partial = index.search("phan trung")
        #expect(partial.map { $0.parcel?.number } == [63, 1])

        // Một người trong ô nhiều người vẫn tìm đúng.
        let spouse = index.search("tran van trung")
        #expect(spouse.map { $0.parcel?.number } == [83])
        let spouseIsExact = spouse.allSatisfy { !$0.approximate }
        #expect(spouseIsExact)

        // Sai hai từ trong ba, hay sai chữ cái đầu: không đưa ra.
        #expect(index.search("Phan Trang Thuc").isEmpty)
        #expect(index.search("Bham Trung").isEmpty)
        // Có tên khớp đúng thì không trộn tên gần giống.
        let named = index.search("Phần Trăm")
        let namedIsExact = !named.isEmpty && named.allSatisfy { !$0.approximate }
        #expect(namedIsExact)
    }

    /// Tên kèm số tờ hay số thửa thu hẹp kết quả; diện tích tìm theo nhãn, thiếu nhãn thì theo ranh.
    @Test func namesWithNumbersAndAreas() throws {
        let index = FakeMap.index()
        // "Nguyễn Văn Tuấn" có ở tờ 100 của hai xã; kèm số tờ chỉ còn thửa ở tờ ấy, xã đang chọn trước.
        let tuan100 = index.search("tuan 100", commune: "Xã Thử")
        #expect(!tuan100.isEmpty)
        let onSheet100 = tuan100.allSatisfy { ($0.file?.sheet ?? $0.register?.sheet) == 100 }
        #expect(onSheet100)
        #expect(tuan100.first?.file?.commune == "Xã Thử")
        // Tờ 101 không có ai tên Tuấn: chỉ còn tên gần giống ("Trần" sai một chữ cái), không có kết quả khớp đúng.
        let elsewhere = index.search("tuan tờ 101")
        let onlyNear = elsewhere.allSatisfy { $0.approximate && $0.register?.sheet == 101 }
        #expect(onlyNear)
        // Số trần sau tên cũng có thể là số thửa.
        let tuan25 = index.search("nguyen van tuan 25")
        #expect(tuan25.count == 2)
        let binh6 = index.search("binh thửa 6")
        #expect(binh6.map(\.title) == ["Tờ 101 · Thửa 6"])
        // Gần giống vẫn chạy khi kèm số.
        let near = index.search("nguyen van tuam 100", commune: "Xã Thử")
        let nearIsNear = !near.isEmpty && near.allSatisfy { $0.approximate }
        #expect(nearIsNear)

        // Diện tích theo nhãn: 245,6 ghi ở thửa 25 tờ 100; 1.245,65 ở thửa 5 tờ 101.
        let a = index.search("245,6", commune: "Xã Thử")
        #expect(a.map(\.title) == ["Tờ 100 · Thửa 25"])
        let b = index.search("1.245,65")
        #expect(b.first?.title == "Tờ 101 · Thửa 5")
        // Thửa không ghi diện tích: theo diện tích ranh (100 m² ở thửa giả).
        let byRing = index.search("100 m2", commune: "Xã Thử")
        #expect(byRing.contains { $0.parcel?.number == 26 })
        #expect(index.search("245,7", commune: "Xã Thử").isEmpty)
    }

    @Test func idsAreUniqueAndStable() {
        let index = FakeMap.index()
        for query in ["25", "tuan", "van", "100/25", "tờ 100", "binh"] {
            let first = index.search(query, commune: "Xã Thử").map(\.id)
            #expect(Set(first).count == first.count, "\(query)")
            #expect(index.search(query, commune: "Xã Thử").map(\.id) == first)
            let decoded = try? JSONDecoder().decode(MapSearchIndex.self, from: JSONEncoder().encode(index))
            #expect(decoded?.search(query, commune: "Xã Thử").map(\.id) == first)
        }
    }

    @Test func changingTheIndexRebuildsTheLookup() {
        var index = FakeMap.index()
        #expect(index.search("ngo van moi").isEmpty)
        index.registers.append(FakeMap.entry(9, sheet: 101, parcels: [5], holder: "Ngô Văn Mới"))
        #expect(index.search("ngo van moi").first?.file?.title == "DC 101")
        let copy = index
        index.sheets["Xã Thử/DC 101.dgn"] = FakeMap.sheet([])
        #expect(index.search("ngo van moi").first?.file == nil)
        // Bản chép trước khi đổi vẫn giữ bảng tra cũ.
        #expect(copy.search("ngo van moi").first?.file?.title == "DC 101")
    }

    @Test func queriesAreClassified() {
        #expect(MapQuery("100/25") == .place(sheet: 100, parcel: 25))
        #expect(MapQuery("Tờ 100, thửa 25") == .place(sheet: 100, parcel: 25))
        #expect(MapQuery("thửa 25 tờ 100") == .place(sheet: 100, parcel: 25))
        #expect(MapQuery("t100 t25") == .place(sheet: 100, parcel: 25))
        #expect(MapQuery("tờ 100") == .place(sheet: 100, parcel: nil))
        #expect(MapQuery("thua 25") == .place(sheet: nil, parcel: 25))
        #expect(MapQuery("025") == .bare(25, digits: "025"))
        #expect(MapQuery("tờ 1 tờ 2") == .empty)
        #expect(MapQuery("DA 335796") == .serial("DA335796"))
        #expect(MapQuery("đa335796") == .serial("DA335796"))
        #expect(MapQuery("Văn Tuấn") == .name([Array("van".utf8), Array("tuan".utf8)]))
        #expect(MapQuery("1 2 3") == .name([Array("1".utf8), Array("2".utf8), Array("3".utf8)]))
        #expect(MapQuery("") == .empty)
        // Diện tích: phẩy, chấm một chữ số lẻ như nhãn bản đồ, nhóm nghìn, kèm đơn vị; chấm hai chữ số vẫn là tờ/thửa.
        #expect(MapQuery("1240,8") == .area(1240.8, decimals: 1))
        #expect(MapQuery("1240.8") == .area(1240.8, decimals: 1))
        #expect(MapQuery("1.240,85") == .area(1240.85, decimals: 2))
        #expect(MapQuery("300 m2") == .area(300, decimals: 0))
        #expect(MapQuery("1.240 m²") == .area(1240, decimals: 0))
        #expect(MapQuery("100.25") == .place(sheet: 100, parcel: 25))
        #expect(MapQuery("300") == .bare(300, digits: "300"))
        // Tên kèm số; "Tô" không số theo sau là họ, không phải từ khoá tờ.
        let thuc = Array("thuc".utf8), to = Array("to".utf8), hung = Array("hung".utf8)
        #expect(MapQuery("Thực 73") == .nameAndPlace([thuc], sheet: nil, parcel: nil, either: 73))
        #expect(MapQuery("thực tờ 73") == .nameAndPlace([thuc], sheet: 73, parcel: nil, either: nil))
        #expect(MapQuery("thửa 12 thực") == .nameAndPlace([thuc], sheet: nil, parcel: 12, either: nil))
        #expect(MapQuery("thực 73 12") == .nameAndPlace([thuc], sheet: 73, parcel: 12, either: nil))
        #expect(MapQuery("Tô Hùng 5") == .nameAndPlace([to, hung], sheet: nil, parcel: nil, either: 5))
        #expect(MapQuery("Tô Hùng") == .name([to, hung]))
        #expect(MapSearchIndex.format(area: 245.6) == "245,6")
        #expect(MapSearchIndex.format(area: 1245.65) == "1.245,65")
        #expect(MapSearchIndex.format(area: 300) == "300")
        #expect(MapSearchIndex.format(area: 1_234_567.891) == "1.234.567,89")
        #expect(MapSearchIndex.format(area: 0.5) == "0,5")
    }

    // MARK: Bộ nhớ đệm

    @Test func packedSheetsRoundTripWithinATenthOfAMillimetre() throws {
        var parcels = (1...50).map { n in
            FakeMap.parcel(n, x: 580_000 + Double(n), y: 2_340_000 - Double(n) / 3, area: n % 3 == 0 ? nil : Double(n) * 10.25,
                           landUse: n % 4 == 0 ? nil : ["ONT", "LUC", "CLN"][n % 3], owner: n % 5 == 0 ? "Chủ Giả \(n % 2)" : nil)
        }
        parcels.append(CadastralParcel(number: -3, area: 1.0 / 3, landUse: "", owner: "", label: MapPoint(-12.5, 7.25), ring: [],
                                       ringArea: nil, bounds: MapRect(minX: -13, minY: 6, maxX: -12, maxY: 8)))
        let sheet = FakeMap.sheet(parcels)
        let packed = MapPackedSheet(sheet)
        let back = try packed.unpack()
        #expect(back.bounds == sheet.bounds)
        #expect(back.parcels.count == sheet.parcels.count)
        for (a, b) in zip(sheet.parcels, back.parcels) {
            #expect(a.number == b.number && a.area == b.area && a.landUse == b.landUse && a.owner == b.owner && a.ringArea == b.ringArea)
            #expect(a.ring.count == b.ring.count)
            for (p, q) in zip([a.label] + a.ring, [b.label] + b.ring) {
                #expect(abs(p.x - q.x) <= 0.000_051 && abs(p.y - q.y) <= 0.000_051)
            }
            #expect(abs(a.bounds.minX - b.bounds.minX) <= 0.000_051 && abs(a.bounds.maxY - b.bounds.maxY) <= 0.000_051)
        }
        // Ghi lại lần hai ra đúng các byte đó: nạp từ bộ nhớ đệm và đọc mới cho cùng toạ độ.
        #expect(MapPackedSheet(back) == packed)
        // Khối byte cụt thì báo lỗi chứ không đổ.
        var cut = packed
        cut.body = packed.body.prefix(packed.body.count / 2)
        #expect(throws: (any Error).self) { try cut.unpack() }
        // Toạ độ lạ thì ghi đủ 8 byte.
        let odd = FakeMap.sheet([CadastralParcel(number: 1, area: nil, landUse: nil, owner: nil, label: MapPoint(1e300, 0),
                                                 ring: [MapPoint(0, 0), MapPoint(1e300, 1)], ringArea: nil, bounds: MapRect(minX: 0, minY: 0, maxX: 1e300, maxY: 1))])
        let oddBack = try MapPackedSheet(odd).unpack()
        #expect(oddBack == odd)
    }

    @Test(.timeLimit(.minutes(1))) func indexerReadsOnlyWhatChangedAndKeepsFailures() async throws {
        let folder = try FakeMapFolder()
        let caches = try FakeMapFolder()
        defer { folder.remove(); caches.remove() }
        try folder.write("Xã Thử/DC 1.dgn", "1,2,3")
        try folder.write("Xã Thử/DC 2.dgn", "4,5")
        try folder.write("Xã Thử/sửa/DC 2.dgn", "6")
        try folder.write("Xã Thử/DC 3.dgn", "hỏng")
        let register = folder.root.appendingPathComponent("Xã Thử.xlsx")
        // Dòng sổ thứ i ghi tờ 1, thửa `parcels[i]`.
        let parcels = [2, 8]
        func writeRegister(_ holders: [String]) throws {
            let rows: [[FakeWorkbook.Cell]] = holders.enumerated().map { i, holder in
                [.number(Double(i + 1)), .number(1), .number(Double(parcels[i])), .shared(holder)]
            }
            try FakeWorkbook.data([FakeWorkbook.Sheet(name: "Thôn Đông", rows: [FakeWorkbook.standardHeader] + rows)]).write(to: register)
        }
        try writeRegister(["Nguyễn Văn Thử"])

        let log = SheetReadLog()
        let first = MapIndexer(root: folder.root, cacheFolder: caches.root, readSheet: log.reader)
        let built = await first.load()
        #expect(log.count == 4)
        #expect(built.files.count == 4)
        #expect(built.sheets.count == 3)
        #expect(built.failures.keys.sorted() == ["Xã Thử/DC 3.dgn"])
        #expect(built.failures["Xã Thử/DC 3.dgn"] == DgnReadError.corrupted("phần tử lạ").localizedDescription)
        #expect(built.registers.map(\.holder) == ["Nguyễn Văn Thử"])
        let hit = try #require(built.search("1/2", commune: "Xã Thử").first)
        #expect(hit.register?.holder == "Nguyễn Văn Thử" && hit.parcel?.number == 2)
        #expect(FileManager.default.fileExists(atPath: first.cacheFile.path))
        // Toạ độ đã làm tròn 0,1 mm như bộ nhớ đệm.
        let original = FakeMap.parcel(2)
        let read = try #require(built.parcel(commune: "Xã Thử", sheet: 1, number: 2)?.1)
        #expect(abs(read.label.x - original.label.x) <= 0.000_051 && read.label != original.label)

        // Gọi lại trên cùng đối tượng, rồi đối tượng mới cùng thư mục đệm: không đọc lại gì, ra đúng chỉ mục cũ.
        _ = await first.load()
        let second = MapIndexer(root: folder.root, cacheFolder: caches.root, readSheet: log.reader)
        let cached = await second.load()
        #expect(log.count == 4)
        #expect(cached.files == built.files)
        #expect(cached.sheets == built.sheets)
        #expect(cached.failures == built.failures)
        #expect(cached.registers == built.registers)

        // Đổi nội dung (khác kích thước), đổi ngày sửa (cùng kích thước), thêm, xoá tờ.
        try folder.write("Xã Thử/DC 2.dgn", "4,5,7")
        try folder.write("Xã Thử/DC 1.dgn", "1,2,8", modified: Date().addingTimeInterval(60))
        try folder.write("Xã Thử/DC 4.dgn", "9")
        try FileManager.default.removeItem(at: folder.root.appendingPathComponent("Xã Thử/sửa/DC 2.dgn".decomposedStringWithCanonicalMapping))
        let updated = await second.load()
        #expect(log.read.suffix(3).sorted() == ["DC 1.dgn", "DC 2.dgn", "DC 4.dgn"])
        #expect(log.count == 7)
        #expect(updated.files.map(\.relativePath) == ["Xã Thử/DC 1.dgn", "Xã Thử/DC 2.dgn", "Xã Thử/DC 3.dgn", "Xã Thử/DC 4.dgn"])
        #expect(updated.sheets["Xã Thử/DC 2.dgn"]?.parcels.map(\.number) == [4, 5, 7])
        #expect(updated.sheets["Xã Thử/DC 1.dgn"]?.parcels.map(\.number) == [1, 2, 8])
        #expect(updated.sheets["Xã Thử/sửa/DC 2.dgn"] == nil)

        // Tờ lỗi không đọc lại khi file chưa đổi; sửa file thì đọc lại và hết lỗi.
        _ = await MapIndexer(root: folder.root, cacheFolder: caches.root, readSheet: log.reader).load()
        #expect(log.count == 7)
        try folder.write("Xã Thử/DC 3.dgn", "10,11")
        let fixed = await second.load()
        #expect(log.count == 8)
        #expect(fixed.failures.isEmpty)
        #expect(fixed.sheets["Xã Thử/DC 3.dgn"]?.parcels.count == 2)

        // Sổ Excel đổi thì đọc lại sổ, không đọc lại tờ nào.
        try writeRegister(["Nguyễn Văn Thử", "Trần Thị Giả"])
        try FileManager.default.setAttributes([.modificationDate: Date().addingTimeInterval(120)], ofItemAtPath: register.path)
        let withRegister = await second.load()
        #expect(log.count == 8)
        #expect(withRegister.registers.map(\.holder) == ["Nguyễn Văn Thử", "Trần Thị Giả"])
        #expect(withRegister.search("tran thi gia").first?.parcel?.number == 8)
        // Sổ hỏng: ghi vào lỗi theo tên file.
        try Data("không phải excel".utf8).write(to: register)
        let broken = await second.load()
        #expect(broken.failures["Xã Thử.xlsx"] == ParcelRegister.Failure.notWorkbook.localizedDescription)
        #expect(broken.registers.isEmpty)
    }

    @Test(.timeLimit(.minutes(1))) func indexerRebuildsFromABrokenOrOutdatedCache() async throws {
        let folder = try FakeMapFolder()
        let caches = try FakeMapFolder()
        defer { folder.remove(); caches.remove() }
        for n in 1...5 { try folder.write("Xã Thử/DC \(n).dgn", "\(n)") }
        let log = SheetReadLog()
        let indexer = MapIndexer(root: folder.root, cacheFolder: caches.root, readSheet: log.reader)
        _ = await indexer.load()
        #expect(log.count == 5)

        try Data("hỏng".utf8).write(to: indexer.cacheFile)
        let rebuilt = await MapIndexer(root: folder.root, cacheFolder: caches.root, readSheet: log.reader).load()
        #expect(log.count == 10)
        #expect(rebuilt.sheets.count == 5)

        var outdated = try #require(MapIndexCache.read(indexer.cacheFile, root: MapIndexCache.rootKey(folder.root)))
        outdated.format = MapIndexCache.currentFormat + 1
        try outdated.write(to: indexer.cacheFile)
        _ = await MapIndexer(root: folder.root, cacheFolder: caches.root, readSheet: log.reader).load()
        #expect(log.count == 15)

        // Bộ đọc tờ đổi phiên bản: file chưa đổi vẫn đọc lại hết, một lần; lần sau cùng phiên bản thì lấy từ đệm.
        _ = await MapIndexer(root: folder.root, cacheFolder: caches.root, readerVersion: 2, readSheet: log.reader).load()
        #expect(log.count == 20)
        _ = await MapIndexer(root: folder.root, cacheFolder: caches.root, readerVersion: 2, readSheet: log.reader).load()
        #expect(log.count == 20)

        // Mỗi thư mục gốc một file đệm riêng.
        let otherRoot = folder.root.appendingPathComponent("Xã Thử")
        #expect(MapIndexer(root: otherRoot, cacheFolder: caches.root, readSheet: log.reader).cacheFile != indexer.cacheFile)

        // Thư mục gốc không còn: chỉ mục rỗng kèm lý do, bộ nhớ đệm giữ nguyên.
        let missing = await MapIndexer(root: folder.root.appendingPathComponent("không có"), cacheFolder: caches.root,
                                       readSheet: log.reader).load()
        #expect(missing.files.isEmpty)
        #expect(missing.failures[""] != nil)
    }

    @Test(.timeLimit(.minutes(1))) func refreshReportsProgressAndReadsInParallel() async throws {
        let folder = try FakeMapFolder()
        let caches = try FakeMapFolder()
        defer { folder.remove(); caches.remove() }
        for n in 1...24 { try folder.write("Xã Thử/DC \(n).dgn", "\(n),\(n + 100)") }
        try FakeWorkbook.data([FakeWorkbook.Sheet(name: "Thôn", rows: [FakeWorkbook.standardHeader,
                                                                       [.number(1), .number(1), .number(1), .shared("Hộ Giả")]])])
            .write(to: folder.root.appendingPathComponent("Xã Thử.xlsx"))
        let log = SheetReadLog()
        let steps = ProgressLog()
        let indexer = MapIndexer(root: folder.root, cacheFolder: caches.root, readSheet: log.reader)
        // Hai lần gọi chồng nhau: lần sau chờ lần trước, không đọc lại.
        async let other = indexer.load()
        let index = await indexer.refresh { done, total in steps.add(done, total) }
        _ = await other
        #expect(index.sheets.count == 24)
        #expect(log.count == 24)
        #expect(log.peak <= ProcessInfo.processInfo.activeProcessorCount)
        let reported = steps.all
        if let first = reported.first, first.total > 0 {
            #expect(first == ProgressLog.Step(done: 0, total: 25))
            #expect(reported.last == ProgressLog.Step(done: 25, total: 25))
            #expect(zip(reported, reported.dropFirst()).allSatisfy { $0.done + 1 == $1.done })
        } else {
            // Lần `load()` chạy trước đã đọc hết: refresh không còn gì phải đọc.
            #expect(reported == [ProgressLog.Step(done: 0, total: 0)])
        }

        // Nhiều lần gọi chồng nhau (đổi một tờ trước): chỉ một lần đọc, ai cũng nhận cùng chỉ mục, không lần nào treo.
        try folder.write("Xã Thử/DC 1.dgn", "1,2,3,4")
        let counts = await withTaskGroup(of: Int.self) { group in
            for _ in 0..<12 { group.addTask { await indexer.load().sheets["Xã Thử/DC 1.dgn"]?.parcels.count ?? 0 } }
            return await group.reduce(into: [Int]()) { $0.append($1) }
        }
        #expect(counts == Array(repeating: 4, count: 12))
        #expect(log.count == 25)
    }

    /// Đo kích thước và thời gian nạp bộ nhớ đệm với dữ liệu giả cỡ thật: 500 tờ × 1500 thửa × 8 điểm. Nặng, chỉ chạy
    /// khi có `SMARTDOC_MAP_BENCH`.
    @Test(.enabled(if: ProcessInfo.processInfo.environment["SMARTDOC_MAP_BENCH"] != nil)) func measuresAFullSizeCache() throws {
        var cache = MapIndexCache(root: "/bench")
        var started = Date()
        for s in 0..<500 {
            let parcels = (1...1500).map { n -> CadastralParcel in
                let cx = 580_000 + Double(s % 20) * 800 + Double(n % 40) * 20 + 0.123, cy = 2_340_000 + Double(s / 20) * 600 + Double(n / 40) * 15 + 0.456
                let ring = (0..<8).map { k in MapPoint(cx + cos(Double(k) * .pi / 4) * 9.87, cy + sin(Double(k) * .pi / 4) * 6.54) }
                return CadastralParcel(number: n, area: Double(n % 900) + 0.5, landUse: ["ONT", "LUC", "CLN"][n % 3],
                                       owner: n % 3 == 0 ? "Chủ Giả \(n)" : nil, label: MapPoint(cx, cy), ring: ring,
                                       ringArea: 197.123, bounds: MapRect(points: ring))
            }
            cache.sheets["Xã \(s / 130)/DC \(s).dgn"] = MapIndexCache.Sheet(size: 1, modified: Date(), failure: nil,
                                                                         packed: MapPackedSheet(FakeMap.sheet(parcels)))
        }
        let packTime = Date().timeIntervalSince(started)
        let file = FileManager.default.temporaryDirectory.appendingPathComponent("map-bench-\(UUID().uuidString).plist")
        defer { try? FileManager.default.removeItem(at: file) }
        started = Date()
        try cache.write(to: file)
        let writeTime = Date().timeIntervalSince(started)
        let size = try FileManager.default.attributesOfItem(atPath: file.path)[.size] as? Int ?? 0
        started = Date()
        let back = try #require(MapIndexCache.read(file, root: "/bench"))
        let readTime = Date().timeIntervalSince(started)
        started = Date()
        let sheets = try back.sheets.values.map { try $0.packed!.unpack() }
        let unpackTime = Date().timeIntervalSince(started)
        print("[cache] \(String(format: "%.1f", Double(size) / 1e6)) MB; nén+dựng \(String(format: "%.2f", packTime)) s, ghi \(String(format: "%.2f", writeTime)) s, đọc plist \(String(format: "%.2f", readTime)) s, giải nén (một luồng) \(String(format: "%.2f", unpackTime)) s")
        #expect(sheets.count == 500)
    }
}

final class ProgressLog: @unchecked Sendable {
    struct Step: Equatable {
        var done: Int
        var total: Int
    }

    private let lock = NSLock()
    private var steps: [Step] = []

    func add(_ done: Int, _ total: Int) { lock.withLock { steps.append(Step(done: done, total: total)) } }
    var all: [Step] { lock.withLock { steps } }
}
