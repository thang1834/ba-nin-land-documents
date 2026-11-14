import AppKit
import CoreGraphics
import ImageIO
import Testing
import UniformTypeIdentifiers
@testable import SmartDocCore

/// Ảnh giả có chữ, tên giả. Không đọc hồ sơ thật.
enum FakeIDCard {
    typealias Text = FakeCover.Text

    static let width = 1200, height = 760
    static let background: (CGFloat, CGFloat, CGFloat) = (0.93, 0.95, 0.97)

    /// Mặt trước căn cước gắn chip: tên in hoa ở dòng riêng dưới nhãn.
    static func front(name: String = "VŨ TRÍ HỘI") -> CGImage {
        FakeCover.page(width: width, height: height, background: background, texts: [
            Text(value: "CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM", x: 330, y: 690, size: 30, bold: true),
            Text(value: "CĂN CƯỚC CÔNG DÂN", x: 400, y: 620, size: 42, bold: true),
            Text(value: "Số / No.: 001090012345", x: 400, y: 550, size: 30),
            Text(value: "Họ và tên / Full name:", x: 400, y: 480, size: 28),
            Text(value: name, x: 400, y: 425, size: 42, bold: true),
            Text(value: "Ngày sinh / Date of birth: 01/01/1990", x: 400, y: 360, size: 28),
            Text(value: "Giới tính / Sex: Nam  Quốc tịch / Nationality: Việt Nam", x: 400, y: 305, size: 26),
            Text(value: "Quê quán / Place of origin: Xã Cẩm Lý, Lục Nam", x: 400, y: 250, size: 26),
        ], qr: false)
    }

    /// Mặt sau: chỉ có dòng mã, tên không dấu.
    static func back(code: String = "VU<<TRI<HOI<<<<<<<<<<<<<<<<<<<") -> CGImage {
        let c = CGContext(data: nil, width: width, height: height, bitsPerComponent: 8, bytesPerRow: 0,
                          space: CGColorSpace(name: CGColorSpace.sRGB)!, bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue)!
        c.setFillColor(red: background.0, green: background.1, blue: background.2, alpha: 1)
        c.fill(CGRect(x: 0, y: 0, width: width, height: height))
        let lines = [("Đặc điểm nhân dạng / Personal identification: Nốt ruồi", "Helvetica", CGFloat(26), CGFloat(620)),
                     ("Ngày, tháng, năm / Date, month, year: 01/01/2021", "Helvetica", 26, 570),
                     ("IDVNM0900123459001090012345<<8", "Menlo-Regular", 38, 220),
                     ("9001014M3001017VNM<<<<<<<<<<<6", "Menlo-Regular", 38, 150),
                     (code, "Menlo-Regular", 38, 80)]
        for (value, fontName, size, y) in lines {
            let font = CTFontCreateWithName(fontName as CFString, size, nil)
            let attributes: [NSAttributedString.Key: Any] = [.font: font, .foregroundColor: CGColor(gray: 0.05, alpha: 1)]
            c.textPosition = CGPoint(x: 120, y: y)
            CTLineDraw(CTLineCreateWithAttributedString(NSAttributedString(string: value, attributes: attributes)), c)
        }
        return c.makeImage()!
    }

    /// Bìa GCN mẫu 2014: tên chủ sử dụng sau "Ông", "Bà"; dòng địa chỉ có tên đường bắt đầu bằng "Bà".
    static func deedCover() -> CGImage {
        FakeCover.page(texts: [
            Text(value: "GIẤY CHỨNG NHẬN", x: 450, y: 1950, size: 76, bold: true),
            Text(value: "QUYỀN SỬ DỤNG ĐẤT", x: 520, y: 1860, size: 52),
            Text(value: "I. Người sử dụng đất, chủ sở hữu nhà ở", x: 170, y: 1600, size: 36, bold: true),
            Text(value: "Ông: NGUYỄN VĂN AN, sinh năm 1960, CCCD số 001060012345", x: 170, y: 1500, size: 36),
            Text(value: "Địa chỉ: số 10 Bà Huyện Thanh Quan, phường 6", x: 170, y: 1430, size: 36),
            Text(value: "Bà: TRẦN THỊ BÍCH, sinh năm 1962", x: 170, y: 1360, size: 36),
            Text(value: "AB 123456", x: 1200, y: 170, size: 52, bold: true),
        ], qr: false)
    }

    static func jpeg(_ image: CGImage) throws -> Data {
        try #require(NSBitmapImageRep(cgImage: image).representation(using: .jpeg, properties: [.compressionFactor: 0.9]))
    }

    /// PDF nhiều trang, mỗi trang một ảnh, như bản xuất.
    static func pdf(_ images: [CGImage]) throws -> Data {
        let data = NSMutableData()
        let consumer = try #require(CGDataConsumer(data: data))
        let context = try #require(CGContext(consumer: consumer, mediaBox: nil, nil))
        for image in images {
            var box = CGRect(x: 0, y: 0, width: CGFloat(image.width) * 0.5, height: CGFloat(image.height) * 0.5)
            context.beginPage(mediaBox: &box)
            context.draw(image, in: box)
            context.endPage()
        }
        context.closePDF()
        return data as Data
    }
}

private func line(_ text: String, x: CGFloat = 0.3, y: CGFloat, width: CGFloat = 0.4, height: CGFloat = 0.04) -> NameLine {
    NameLine(text: text, box: CGRect(x: x, y: y, width: width, height: height))
}

private func keys(_ names: [String]) -> [String] { names.map { PersonNameKey($0).key } }

@Suite struct HolderNameParserTests {
    @Test func cardNameUnderTheLabel() {
        let lines = [line("CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM", y: 0.9), line("Họ và tên / Full name:", y: 0.6),
                     line("VŨ TRÍ HỘI", y: 0.53), line("Ngày sinh / Date of birth: 01/01/1990", y: 0.45)]
        #expect(HolderNameParser.names(in: lines) == ["Vũ Trí Hội"])
    }

    @Test func cardNameOnTheLabelLine() {
        #expect(HolderNameParser.names(in: [line("Họ và tên: NGUYỄN VĂN AN", y: 0.6)]) == ["Nguyễn Văn An"])
        #expect(HolderNameParser.names(in: [line("Họ tên ......... ĐỖ THỊ MAI ........", y: 0.6)]) == ["Đỗ Thị Mai"])
    }

    @Test func newCardLabel() {
        let lines = [line("Họ, chữ đệm và tên khai sinh/Full name", y: 0.6), line("TRẦN THỊ BÍCH NGỌC", y: 0.53)]
        #expect(HolderNameParser.names(in: lines) == ["Trần Thị Bích Ngọc"])
    }

    @Test func labelValueSplitIntoTwoObservations() {
        let lines = [line("Họ và tên:", x: 0.1, y: 0.6, width: 0.2), line("LÊ VĂN TÁM", x: 0.35, y: 0.6, width: 0.3)]
        #expect(HolderNameParser.names(in: lines) == ["Lê Văn Tám"])
    }

    /// Không có tên dưới nhãn thì không lấy dòng kế tiếp, và không lấy tên cha mẹ.
    @Test func otherLinesAreNotTheHolder() {
        #expect(HolderNameParser.names(in: [line("Họ và tên / Full name:", y: 0.6),
                                            line("Ngày sinh / Date of birth: 01/01/1990", y: 0.53)]).isEmpty)
        #expect(HolderNameParser.names(in: [line("Họ và tên cha: NGUYỄN VĂN BA", y: 0.6)]).isEmpty)
        #expect(HolderNameParser.names(in: [line("CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM", y: 0.9)]).isEmpty)
        #expect(HolderNameParser.names(in: [line("Quốc tịch / Nationality: Việt Nam", y: 0.4)]).isEmpty)
    }

    @Test func codeLineGivesThePlainName() {
        let lines = [line("IDVNM0900123459001090012345<<8", y: 0.3), line("9001014M3001017VNM<<<<<<<<<<<6", y: 0.2),
                     line("VU<<TRI<HOI<<<<<<<<<<<<<<<<<<<", y: 0.1)]
        #expect(HolderNameParser.names(in: lines) == ["Vu Tri Hoi"])
        #expect(HolderNameParser.names(in: [line("NGUYEN<<VAN<AN<<<<<<<<<<<<<<<<", y: 0.1)]) == ["Nguyen Van An"])
    }

    @Test func printedNameWinsOverTheCodeLine() {
        let lines = [line("VU<<TRI<HOI<<<<<<<<<<<<<<<<<<<", y: 0.1), line("Họ và tên: VŨ TRÍ HỘI", y: 0.6)]
        #expect(HolderNameParser.names(in: lines) == ["Vũ Trí Hội"])
        #expect(HolderNameParser.merge(["Vu Tri Hoi"], ["Vũ Trí Hội", "Lê Thị Hoa"]) == ["Vũ Trí Hội", "Lê Thị Hoa"])
        #expect(HolderNameParser.merge(["Vũ Trí Hội"], ["Vu Tri Hoi"]) == ["Vũ Trí Hội"])
    }

    @Test func deedOwners() {
        #expect(HolderNameParser.names(in: [line("Ông: NGUYỄN VĂN A, sinh năm 1960; CMND số 012345678", y: 0.6)]) == ["Nguyễn Văn A"])
        #expect(HolderNameParser.names(in: [line("Bà: LÊ THỊ HOA Năm sinh: 1970", y: 0.6)]) == ["Lê Thị Hoa"])
        #expect(HolderNameParser.names(in: [line("Hộ ông Nguyễn Văn Bình và bà Trần Thị Cúc", y: 0.6)])
                == ["Nguyễn Văn Bình", "Trần Thị Cúc"])
        #expect(HolderNameParser.names(in: [line("Ông Hồ Văn Năm Năm sinh: 1955", y: 0.6)]) == ["Hồ Văn Năm"])
        #expect(HolderNameParser.names(in: [line("1. Ông Nguyễn Công Hoan, CCCD số 001", y: 0.6)]) == ["Nguyễn Công Hoan"])
    }

    @Test func titleSplitFromTheName() {
        let lines = [line("Ông:", x: 0.1, y: 0.6, width: 0.06), line("PHẠM MINH ĐỨC", x: 0.3, y: 0.6, width: 0.3)]
        #expect(HolderNameParser.names(in: lines) == ["Phạm Minh Đức"])
    }

    /// Tên đường và tên tỉnh có "Bà", "Ông" không phải tên người.
    @Test func placesAreNotOwners() {
        #expect(HolderNameParser.names(in: [line("Địa chỉ: số 10 Bà Huyện Thanh Quan, phường 6", y: 0.5)]).isEmpty)
        #expect(HolderNameParser.names(in: [line("Đường Ông Ích Khiêm, quận Hải Châu", y: 0.5)]).isEmpty)
        #expect(HolderNameParser.names(in: [line("Thường trú: tỉnh Bà Rịa - Vũng Tàu", y: 0.5)]).isEmpty)
        #expect(HolderNameParser.names(in: [line("Ba thửa đất liền kề", y: 0.5)]).isEmpty)
        #expect(HolderNameParser.names(in: [line("Ông: Công ty TNHH Một Thành Viên", y: 0.5)]).isEmpty)
    }
}

@Suite struct PersonNameKeyTests {
    private func rank(_ name: String, _ query: String) -> Int? {
        PersonNameKey(name).rank(terms: query.split(separator: " ").map { SearchText.fold(String($0)) })
    }

    @Test func accentsCaseAndSpacingDoNotMatter() {
        for query in ["vu tri hoi", "Vũ Trí Hội", "VŨ TRÍ HỘI", "VU TRI HOI", "vutrihoi", "vu tri", "Vũ"] {
            #expect(rank("Vũ Trí Hội", query) == 0, "\(query)")
        }
        #expect(rank("Đỗ Thị Mai", "do thi") == 0)
        #expect(PersonNameKey("Vũ Trí Hội").key == PersonNameKey("VU TRI HOI").key)
    }

    @Test func partialNamesRankBehindThePrefix() {
        #expect(rank("Vũ Trí Hội", "tri hoi") == 1)
        #expect(rank("Vũ Trí Hội", "hội") == 1)
        #expect(rank("Vũ Trí Hội", "trihoi") == 1)
        #expect(rank("Vũ Trí Hội", "vu hoi") == 2)
        #expect(rank("Vũ Trí Hội", "hoi vu") == 2)
    }

    /// Mỗi từ gõ vào phải khớp từ đầu một chữ: `an` không lấy `Hoàng`, `Văn`, `Thanh`.
    @Test func termsStartAtAWord() {
        #expect(rank("Hoàng Văn Thanh", "an") == nil)
        #expect(rank("Nguyễn Văn An", "an") == 1)
        #expect(rank("Nguyễn Văn Anh", "an") == 1)
        #expect(rank("Nguyễn Văn An", "uyen") == nil)
        #expect(rank("Vũ Trí Hội", "vu tri hoa") == nil)
        #expect(rank("Vũ Trí Hội", "123456") == nil)
        #expect(PersonNameKey("Vũ Trí Hội").rank(terms: []) == nil)
    }

    @Test func mergedKeepsOnePersonOnce() {
        let merged = PersonNameKey.merged([[PersonNameKey("Vu Tri Hoi")], [PersonNameKey("Vũ Trí Hội"), PersonNameKey("Lê Hoa")]])
        #expect(merged.map(\.name) == ["Vũ Trí Hội", "Lê Hoa"])
    }

    @Test func searchFoldMatchesTheFileSearch() {
        #expect(SearchText.fold("AB 123456-GCN.pdf") == "ab123456gcnpdf")
        #expect(SearchText.fold("Bản đồ thửa đất") == "bandothuadat")
        #expect(SearchText.fold("Bản đồ thửa đất".decomposedStringWithCanonicalMapping) == "bandothuadat")
        #expect(SearchText.fold("ＡＢ１２３") == "ab123")
    }
}

@Suite struct HolderNameIndexTests {
    private let folder = FileManager.default.temporaryDirectory.appendingPathComponent("holder-names-\(UUID().uuidString)")

    @Test func namesSurviveAReopen() throws {
        let url = folder.appendingPathComponent("Names.json")
        let index = HolderNameIndex(url: url)
        #expect(index.names(for: "sha256:ab") == nil)
        index.set(["Vũ Trí Hội"], for: "sha256:ab")
        index.set([], for: "pages:a.jpg@0")
        #expect(index.save())
        let reopened = HolderNameIndex(url: url)
        #expect(reopened.names(for: "sha256:ab") == ["Vũ Trí Hội"])
        #expect(reopened.names(for: "pages:a.jpg@0") == [], "Đã đọc mà không có tên khác với chưa đọc")
        #expect(reopened.count == 2)
        try? FileManager.default.removeItem(at: folder)
    }

    /// Đổi cách đọc thì đọc lại hết; file hỏng cũng chỉ làm đọc lại.
    @Test func otherReaderVersionsAreDropped() throws {
        try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
        let old = folder.appendingPathComponent("old.json")
        try Data(#"{"version":0,"entries":{"sha256:ab":["Cũ"]}}"#.utf8).write(to: old)
        #expect(HolderNameIndex(url: old).count == 0)
        let broken = folder.appendingPathComponent("broken.json")
        try Data("{".utf8).write(to: broken)
        #expect(HolderNameIndex(url: broken).count == 0)
        try? FileManager.default.removeItem(at: folder)
    }

    @Test func keysFollowThePagesThatAreRead() {
        let pages = (0..<5).map { PageRecord(file: "p\($0).jpg", width: 10, height: 10, rotation: $0 == 0 ? 90 : 0) }
        #expect(HolderNameIndex.key(pages: pages, kind: .gcn) == "pages:p0.jpg@90|p1.jpg@0")
        #expect(HolderNameIndex.key(pages: pages, kind: .gt) == "pages:p0.jpg@90|p1.jpg@0|p2.jpg@0|p3.jpg@0")
        #expect(HolderNameIndex.key(sha256: "ABC") == "sha256:abc")
    }
}

/// Đọc bằng Vision trên ảnh giả. Chạy tuần tự: Vision chạy song song nhiều lượt dễ đỏ giả.
@Suite(.serialized) struct HolderNameReadingTests {
    private let folder = FileManager.default.temporaryDirectory.appendingPathComponent("holder-read-\(UUID().uuidString)")

    @Test func cardFront() throws {
        let names = try #require(HolderNameReader.read(image: FakeIDCard.front()))
        #expect(keys(names) == ["vutrihoi"], "\(names)")
        #expect(names.allSatisfy(HolderNameParser.hasMarks), "\(names)")
    }

    /// Căn cước gắn chip: tên lấy từ mã QR, đủ dấu, dù chữ in hoa trên thẻ đọc sai dấu (ảnh thật 14/11/2026: "NGUYÊN THỊ
    /// LƯỚI" cho "Nguyễn Thị Lưới", "PHAM VĂN KA" cho "Phạm Văn Ka").
    @Test func cardFrontNameComesFromTheQRCode() throws {
        let names = try #require(HolderNameReader.read(image: FakeCitizenCard.front(printedName: "NGUYÊN VAN MAU")))
        #expect(names == [FakeCitizenCard.name], "\(names)")
    }

    /// Mặt sau quét trước, dòng mã đọc lẫn chữ ("DEUK" cho "ĐỀU"): tên trong mã QR của mặt trước là tên duy nhất của thẻ,
    /// không thêm một người khác từ dòng mã.
    @Test func qrNameReplacesAMisreadCodeLine() throws {
        try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
        let gt = folder.appendingPathComponent("gt-qr.pdf")
        try FakeIDCard.pdf([FakeIDCard.back(code: "NGUYEN<<VAN<MAUK<<<<<<<<<<<<<<"),
                            FakeCitizenCard.front(printedName: "NGUYÊN VAN MAU")]).write(to: gt)
        let names = try #require(HolderNameReader.read(pdf: gt, limit: HolderNameReader.pageLimit(for: .gt)))
        #expect(names == [FakeCitizenCard.name], "\(names)")
        try? FileManager.default.removeItem(at: folder)
    }

    /// Căn cước mẫu 2024 in mã QR ở mặt sau: mặt trước quét trước, chữ in đọc ra tên có dấu nhưng sai ("PHAM VĂN KA"),
    /// vẫn phải xem mặt kia có mã không, và tên trong mã thắng.
    @Test func qrOnTheOtherSideWinsOverThePrintedName() throws {
        try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
        let gt = folder.appendingPathComponent("gt-2024.pdf")
        try FakeIDCard.pdf([FakeIDCard.front(name: "NGUYÊN VĂN MẪU"), FakeCitizenCard.front(printedName: "")]).write(to: gt)
        let names = try #require(HolderNameReader.read(pdf: gt, limit: HolderNameReader.pageLimit(for: .gt)))
        #expect(names == [FakeCitizenCard.name], "\(names)")
        try? FileManager.default.removeItem(at: folder)
    }

    @Test(arguments: [90, 180, 270]) func turnedCardFront(degrees: Int) throws {
        let image = try #require(ImageTools.rotated(FakeIDCard.front(name: "NGUYỄN VĂN AN"), degrees: degrees))
        let names = try #require(HolderNameReader.read(image: image))
        #expect(keys(names) == ["nguyenvanan"], "\(names)")
    }

    @Test func cardBack() throws {
        let names = try #require(HolderNameReader.read(image: FakeIDCard.back()))
        #expect(keys(names) == ["vutrihoi"], "\(names)")
    }

    @Test func deedCoverOwnersButNotTheStreet() throws {
        let names = try #require(HolderNameReader.read(image: FakeIDCard.deedCover()))
        #expect(keys(names) == ["nguyenvanan", "tranthibich"], "\(names)")
    }

    @Test func pageWithoutNames() throws {
        let names = try #require(HolderNameReader.read(image: FakeCover.oldCover()))
        #expect(names.isEmpty, "\(names)")
    }

    /// Trang đã lưu của lô đang làm: áp độ xoay đã lưu trước khi đọc.
    @Test func savedPagesWithTheirRotation() throws {
        try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
        let sideways = try #require(ImageTools.rotated(FakeIDCard.front(), degrees: 270))
        let url = folder.appendingPathComponent("front.jpg")
        try FakeIDCard.jpeg(sideways).write(to: url)
        let names = try #require(HolderNameReader.read(pages: [NamePage(url: url, rotation: 90)]))
        #expect(keys(names) == ["vutrihoi"], "\(names)")
        // Trang chưa mở được không phải trang không có tên: để lần sau đọc lại.
        #expect(HolderNameReader.read(pages: [NamePage(url: folder.appendingPathComponent("none.jpg"), rotation: 0)]) == nil)
        let partly = try #require(HolderNameReader.read(pages: [NamePage(url: folder.appendingPathComponent("none.jpg"), rotation: 0),
                                                                NamePage(url: url, rotation: 90)]))
        #expect(keys(partly) == ["vutrihoi"], "\(partly)")
        try? FileManager.default.removeItem(at: folder)
    }

    /// Mặt sau quét trước: đọc thêm mặt trước để có tên có dấu. GCN sổ cũ có tên ở trang thứ hai.
    @Test func exportedPDFs() throws {
        try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
        let gt = folder.appendingPathComponent("AB 123456-GT.pdf")
        try FakeIDCard.pdf([FakeIDCard.back(), FakeIDCard.front()]).write(to: gt)
        let card = try #require(HolderNameReader.read(pdf: gt, limit: HolderNameReader.pageLimit(for: .gt)))
        #expect(card == ["Vũ Trí Hội"] || (keys(card) == ["vutrihoi"] && card.allSatisfy(HolderNameParser.hasMarks)), "\(card)")

        let gcn = folder.appendingPathComponent("AB 123456-GCN.pdf")
        try FakeIDCard.pdf([FakeCover.oldCover(), FakeIDCard.deedCover()]).write(to: gcn)
        let deed = try #require(HolderNameReader.read(pdf: gcn, limit: HolderNameReader.pageLimit(for: .gcn)))
        #expect(keys(deed) == ["nguyenvanan", "tranthibich"], "\(deed)")
        #expect(try #require(HolderNameReader.read(pdf: gcn, limit: 1)).isEmpty, "Chỉ đọc số trang được phép")

        let broken = folder.appendingPathComponent("hong.pdf")
        try Data("không phải PDF".utf8).write(to: broken)
        #expect(HolderNameReader.read(pdf: broken, limit: 2) == nil)
        #expect(HolderNameReader.read(pdf: folder.appendingPathComponent("mat.pdf"), limit: 2) == nil)
        try? FileManager.default.removeItem(at: folder)
    }
}
