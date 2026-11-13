import CoreGraphics
import CoreText
import Foundation
import ImageIO
import PDFKit
import Testing
import UniformTypeIdentifiers
@testable import SmartDocCore

/// Đọc file PDF đơn có sẵn. Mọi dữ liệu là hư cấu: đơn app tự dựng trong test, hai bản in của Chrome
/// (`chrome_dat_o.pdf`, `chrome_nnN.pdf`: trang đơn của ba-nin với người kê khai "Nguyễn Thị Mẫu", in bằng Chrome không
/// cửa sổ), và `macos_word_reader_nnN.pdf` (file Word `nnN_ky.docx` dựng bằng bộ đọc Word của macOS như TextEdit).
@Suite struct LandFormImportTests {
    private static let fixtures = URL(fileURLWithPath: #filePath).deletingLastPathComponent().appendingPathComponent("Fixtures/LandForms")

    // MARK: Dựng tài liệu thử

    private static func encode(_ image: CGImage, as type: UTType) -> Data {
        let data = NSMutableData()
        let dest = CGImageDestinationCreateWithData(data, type.identifier as CFString, 1, nil)!
        CGImageDestinationAddImage(dest, image, nil)
        CGImageDestinationFinalize(dest)
        return data as Data
    }

    private static func signature() -> Data {
        let c = CGContext(data: nil, width: 600, height: 240, bitsPerComponent: 8, bytesPerRow: 0,
                          space: CGColorSpace(name: CGColorSpace.sRGB)!, bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue)!
        c.setStrokeColor(CGColor(gray: 0, alpha: 1))
        c.setLineWidth(6)
        c.move(to: CGPoint(x: 30, y: 60))
        for point in [CGPoint(x: 120, y: 200), CGPoint(x: 200, y: 50), CGPoint(x: 300, y: 180), CGPoint(x: 560, y: 160)] { c.addLine(to: point) }
        c.strokePath()
        return encode(c.makeImage()!, as: .png)
    }

    private static func card(_ gray: CGFloat) -> Data {
        let c = CGContext(data: nil, width: 1012, height: 638, bitsPerComponent: 8, bytesPerRow: 0,
                          space: CGColorSpace(name: CGColorSpace.sRGB)!, bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue)!
        c.setFillColor(CGColor(gray: gray, alpha: 1))
        c.fill(CGRect(x: 0, y: 0, width: 1012, height: 638))
        return encode(c.makeImage()!, as: .jpeg)
    }

    private static let commune = LandLocality(level: .commune, name: "Mẫu Sơn", province: "Tỉnh Mẫu", communeCode: "01234",
                                              hamlets: ["Đồng Mẫu"])
    private static let home = "Thôn Đồng Mẫu, Xã Mẫu Sơn, Tỉnh Mẫu"

    private static func record(_ template: LandFormTemplate, locality: LandLocality? = commune) -> LandFormRecord {
        var form = LandForm(template: template)
        form.fullName = "Trần Thị Mẫu"
        form.idNumber = "001099000001"
        form.address = home
        // Số điện thoại viết nhóm như app tự viết lại khi rời ô, để đơn in ra đọc lại đúng chữ đã lưu.
        form.phone = "0900.000.000"
        form.email = "mau@example.com"
        form.attachments = ["CCCD", "Giấy viết tay năm 1993", ""]
        form.day = 9
        form.month = 10
        form.year = 2026
        if template.hasParcelTable {
            form.parcels = parcels(7)
        } else {
            form.parcel = LandParcel(number: "123", sheet: "45", address: home, area: "250,5",
                                     landUse: template == .residential ? "ONT" : "LUC", term: "Lâu dài",
                                     origin: "Nhận chuyển nhượng")
            form.since = "15/10/1993"
        }
        return LandFormRecord(form: form, locality: locality, hamlet: "Đồng Mẫu")
    }

    /// Các thửa có ô trống và địa chỉ dài ngắn khác nhau, để hàng của bảng cao thấp khác nhau.
    private static func parcels(_ count: Int) -> [LandParcel] {
        (0..<count).map { index in
            LandParcel(number: index == 4 ? "" : "\(100 + index)", sheet: index == 4 ? "" : "\(7 + index % 3)",
                       address: index % 5 == 2 ? "Xứ đồng Cửa Mẫu, \(home)" : home,
                       area: index == 9 ? "" : "\(300 + index),\(index % 10)", landUse: index % 4 == 3 ? "BHK" : "LUC",
                       term: index % 2 == 0 ? "50 năm" : "",
                       origin: index % 3 == 1 ? "" : "Nhà nước giao đất không thu tiền sử dụng đất")
        }
    }

    /// Các ô của đơn thành chữ để so, bỏ mã riêng của từng thửa.
    private static func cells(_ parcel: LandParcel) -> [String] {
        [parcel.number, parcel.sheet, parcel.address, parcel.area, parcel.landUse, parcel.term, parcel.origin]
    }

    private static func cells(_ form: LandForm) -> [String] {
        [form.template.rawValue, form.fullName, form.idNumber, form.address, form.phone, form.email, form.since,
         "\(form.day)/\(form.month)/\(form.year)"] + form.attachments + cells(form.parcel) + form.parcels.flatMap(cells)
    }

    private static func line(_ text: String, size: CGFloat) -> CTLine {
        let font = CTFontCreateWithName("TimesNewRomanPSMT" as CFString, size, nil)
        return CTLineCreateWithAttributedString(NSAttributedString(
            string: text, attributes: [NSAttributedString.Key(kCTFontAttributeName as String): font]))
    }

    /// PDF một trang chỉ có vài dòng chữ.
    private static func textPDF(_ lines: [String], size: CGFloat = 13) -> Data {
        let output = NSMutableData()
        var box = CGRect(x: 0, y: 0, width: 595, height: 842)
        let context = CGContext(consumer: CGDataConsumer(data: output as CFMutableData)!, mediaBox: &box, nil)!
        context.beginPDFPage(nil)
        for (index, text) in lines.enumerated() {
            context.textPosition = CGPoint(x: 72, y: 780 - CGFloat(index) * size * 1.7)
            CTLineDraw(line(text, size: size), context)
        }
        context.endPDFPage()
        context.closePDF()
        return output as Data
    }

    /// Trang "Danh sách các thửa đất" tự vẽ, để thử bộ đọc bảng với một thể thức in khác các bản đã có: cỡ chữ và lời của
    /// khối ký tùy chọn. Mỗi hàng là tám ô, mỗi ô là các dòng chữ; ô căn trên, cột số canh giữa, cột địa chỉ và nguồn gốc
    /// canh trái. `numbersCentred` false: hàng đánh số "(4)", "(8)" cũng canh trái như cột của nó.
    private static func listPDF(rows: [[[String]]], size: CGFloat, sign: [String], numbersCentred: Bool = true) -> Data {
        let widths: [CGFloat] = [34, 48, 48, 128, 60, 44, 62, 76]
        let lefts = widths.indices.map { 60 + widths[..<$0].reduce(0, +) }
        let pitch = size * 1.3
        let output = NSMutableData()
        var box = CGRect(x: 0, y: 0, width: 595, height: 842)
        let context = CGContext(consumer: CGDataConsumer(data: output as CFMutableData)!, mediaBox: &box, nil)!
        context.beginPDFPage(nil)
        func draw(_ text: String, x: CGFloat, y: CGFloat) {
            context.textPosition = CGPoint(x: x, y: y)
            CTLineDraw(line(text, size: size), context)
        }
        func width(_ text: String) -> CGFloat { CGFloat(CTLineGetTypographicBounds(line(text, size: size), nil, nil, nil)) }
        /// Vẽ một hàng, trả tung độ dòng đầu của hàng kế.
        func row(_ cells: [[String]], top: CGFloat, allCentred: Bool = false) -> CGFloat {
            for (column, lines) in cells.enumerated() {
                for (index, text) in lines.enumerated() {
                    let centred = allCentred || (column != 3 && column != 7)
                    let x = centred ? lefts[column] + (widths[column] - width(text)) / 2 : lefts[column] + 4
                    draw(text, x: x, y: top - CGFloat(index) * pitch)
                }
            }
            return top - CGFloat(max(cells.map(\.count).max() ?? 1, 1)) * pitch - 3
        }
        draw("DANH SÁCH CÁC THỬA ĐẤT", x: 200, y: 790)
        var top = row([["Số", "thứ", "tự"], ["Thửa", "đất số"], ["Tờ bản", "đồ số"], ["Địa chỉ thửa đất"], ["Diện tích", "(m²)"],
                       ["Mục", "đích"], ["Thời hạn"], ["Nguồn gốc"]], top: 730)
        top = row((1...8).map { ["(\($0))"] }, top: top, allCentred: numbersCentred)
        for cells in rows { top = row(cells, top: top) }
        for (index, text) in sign.enumerated() { draw(text, x: 556 - width(text), y: top - CGFloat(index) * pitch) }
        context.endPDFPage()
        context.closePDF()
        return output as Data
    }

    private static func text(_ page: PagePayload) -> String {
        LandForm.tidy(PDFDocument(data: page.data)?.string ?? "")
    }

    /// Độ lệch trung bình (0…255) giữa hình của một trang đã tách và trang `index` của file gốc, dựng ở cùng cỡ.
    private static func difference(_ page: PagePayload, from source: Data, page index: Int) throws -> Double {
        func gray(_ data: Data, _ number: Int) throws -> [UInt8] {
            let provider = try #require(CGDataProvider(data: data as CFData))
            let shown = try #require(CGPDFDocument(provider)?.page(at: number))
            let image = try #require(ImageTools.render(page: shown, maxEdge: 900))
            var pixels = [UInt8](repeating: 255, count: 636 * 900)
            pixels.withUnsafeMutableBytes { buffer in
                let context = CGContext(data: buffer.baseAddress, width: 636, height: 900, bitsPerComponent: 8, bytesPerRow: 636,
                                        space: CGColorSpaceCreateDeviceGray(), bitmapInfo: CGImageAlphaInfo.none.rawValue)
                context?.draw(image, in: CGRect(x: 0, y: 0, width: 636, height: 900))
            }
            return pixels
        }
        let a = try gray(page.data, 1), b = try gray(source, index + 1)
        return Double(zip(a, b).reduce(0) { $0 + abs(Int($1.0) - Int($1.1)) }) / Double(a.count)
    }

    // MARK: Bản in của Chrome (trang Nhập đơn của ba-nin)

    @Test func aChromePrintOfTheSingleParcelFormBecomesAFormCase() throws {
        let url = Self.fixtures.appendingPathComponent("chrome_dat_o.pdf")
        #expect(LandFormImport.looksLikeForm(pdf: url))
        let result = try LandFormImport.read(pdf: url)
        let form = result.record.form
        #expect(form.template == .residential)
        #expect(form.fullName == "Nguyễn Thị Mẫu")
        #expect(form.idNumber == "001099000001")
        #expect(form.address == "Thôn An Đức, Xã Cẩm Lý, Tỉnh Bắc Ninh")
        #expect(form.phone == "0900000000")
        // Ô hộp thư in dòng chấm (bị đẩy xuống dòng dưới): ô trống.
        #expect(form.email == "")
        #expect(form.attachments == ["CCCD", "Giấy viết tay năm 1993", ""])
        #expect(Self.cells(form.parcel) == ["123", "45", "Thôn An Đức, Xã Cẩm Lý, Tỉnh Bắc Ninh", "250,5", "ONT+CLN", "Lâu dài",
                                           "Nhận chuyển nhượng"])
        #expect(form.since == "1993")
        #expect("\(form.day)/\(form.month)/\(form.year)" == "11/11/2026")
        #expect(form.parcels.isEmpty)
        // "Kính gửi" và địa danh dòng ký do địa bàn của hồ sơ dựng lại, không lưu trong các ô.
        #expect(form.recipient == "" && form.place == "")

        let locality = try #require(result.record.locality)
        #expect(locality.level == .commune)
        #expect(locality.name == "Cẩm Lý")
        #expect(locality.province == "Tỉnh Bắc Ninh")
        #expect(locality.communeCode == "" && locality.hamlets.isEmpty)
        #expect(locality.recipient == "Ủy ban nhân dân xã Cẩm Lý")
        #expect(result.record.hamlet == "An Đức")
        #expect(locality.address(hamlet: result.record.hamlet) == form.parcel.address)
        // Chưa có mã xã nên chưa có mã hồ sơ: tên hiện theo họ tên.
        #expect(result.record.code == nil)
        #expect(result.record.title == "Đơn · Nguyễn Thị Mẫu")
        #expect(result.record.signature == nil)
    }

    @Test func pagesOfAChromePrintAreSplitWithTheirTextIntact() throws {
        let url = Self.fixtures.appendingPathComponent("chrome_dat_o.pdf")
        let source = try #require(PDFDocument(url: url))
        #expect(source.pageCount == 2)
        let result = try LandFormImport.read(pdf: url)
        #expect(result.formPages.count == 1)
        #expect(result.cardPages.count == 1)
        let formPage = try #require(result.formPages.first), cardPage = try #require(result.cardPages.first)
        for page in [formPage, cardPage] {
            #expect(page.fileExtension == "pdf")
            #expect(page.original == nil && page.crop == nil)
            #expect(PDFDocument(data: page.data)?.pageCount == 1)
        }
        // Trang đơn: chữ y nguyên, kể cả chữ "THỊ" đậm của họ tên, và ghi cỡ trang A4 theo điểm.
        #expect(Self.text(formPage) == LandForm.tidy(source.page(at: 0)?.string ?? ""))
        #expect(Self.text(formPage).contains("a) Họ và tên (2): NGUYỄN THỊ MẪU."))
        #expect(formPage.width == 594 && formPage.height == 841)
        let box = try #require(PDFDocument(data: formPage.data)?.page(at: 0)?.bounds(for: .mediaBox))
        #expect(abs(box.width - 594.96) < 0.1 && abs(box.height - 841.92) < 0.1)
        // Trang căn cước: không có chữ, còn nguyên hai ảnh thẻ, cỡ ghi theo điểm ảnh của ảnh như bản quét.
        #expect(Self.text(cardPage).isEmpty)
        let card = try #require(CGPDFDocument(CGDataProvider(data: cardPage.data as CFData)!)?.page(at: 1))
        #expect(!LandFormImportPages.isBlank(card))
        let megapixels = Double(cardPage.width * cardPage.height) / 1_000_000
        #expect(megapixels > 0.55 && megapixels < 0.75)
        // Hình của từng trang (chữ, chữ ký, ảnh thẻ) y như trang gốc, và hai trang không lẫn vào nhau.
        let whole = try Data(contentsOf: url)
        #expect(try Self.difference(formPage, from: whole, page: 0) < 0.5)
        #expect(try Self.difference(cardPage, from: whole, page: 1) < 0.5)
        #expect(try Self.difference(formPage, from: whole, page: 1) > 5)
    }

    @Test func aChromeParcelListAcrossThreePagesIsReadRowByRow() throws {
        let url = Self.fixtures.appendingPathComponent("chrome_nnN.pdf")
        let result = try LandFormImport.read(pdf: url)
        let form = result.record.form
        #expect(form.template == .farmMulti)
        #expect(form.fullName == "Nguyễn Thị Mẫu")
        #expect(Self.cells(form.parcel) == [String](repeating: "", count: 7))
        // 45 thửa, có thửa thiếu số thửa và số tờ, thiếu diện tích, thời hạn và nguồn gốc để trống xen kẽ, địa chỉ dài
        // ngắn khác nhau: đúng như lúc dựng bản in.
        #expect(form.parcels.count == 45)
        for (index, parcel) in form.parcels.enumerated() {
            let blank = index == 4
            var expected = [blank || index == 12 ? "" : "\(100 + index)", blank ? "" : "\(7 + index % 3)",
                            (index % 5 == 2 ? "Xứ đồng Cửa Mẫu, " : "") + "Thôn An Đức, Xã Cẩm Lý, Tỉnh Bắc Ninh"]
            expected += [index == 9 ? "" : "\(300 + index),\(index % 10)", index % 4 == 3 ? "BHK" : "LUC",
                         index % 2 == 0 ? "50 năm" : "", index % 3 == 1 ? "" : "Nhà nước giao đất không thu tiền"]
            #expect(Self.cells(parcel) == expected, "thửa thứ \(index + 1)")
        }
        #expect(form.fileStem == "Don_Nguyễn_Thị_Mẫu_45_thua")
        #expect(result.record.hamlet == "An Đức")
        #expect(result.record.locality?.province == "Tỉnh Bắc Ninh")

        // Trang đơn, ba trang danh sách, rồi trang căn cước.
        #expect(result.cardPages.count == 1)
        try #require(result.formPages.count == 4)
        #expect(Self.text(result.formPages[1]).contains("DANH SÁCH CÁC THỬA ĐẤT"))
        #expect(Self.text(result.formPages[2]).contains("322,2"))
        // Khối ký cuối bảng, họ tên đậm có chữ "Ị".
        #expect(Self.text(result.formPages[3]).hasSuffix("(Ký và ghi rõ họ tên) NGUYỄN THỊ MẪU"))
    }

    // MARK: Thể thức in khác

    /// Bộ đọc bảng dựa vào hàng đánh số cột, số thứ tự và lời của khối ký, không dựa vào vị trí tuyệt đối hay cỡ chữ: đổi
    /// cỡ chữ, in ngày có số 0 đứng đầu hay in hoa "NGƯỜI KÊ KHAI" vẫn đọc ra đúng các thửa.
    @Test func theParcelListDoesNotDependOnFontSizeOrSignatureWording() throws {
        let rows: [[[String]]] = [
            [["1"], ["12"], ["7"], ["Thôn Đồng Mẫu,", "Xã Mẫu Sơn,", "Tỉnh Mẫu"], ["773,4"], ["LUC"], ["50 năm"], ["Nhà nước", "giao đất"]],
            [["2"], [], ["7"], ["Thôn Đồng Mẫu,", "Xã Mẫu Sơn"], ["520"], ["BHK"], [], []],
            [["3"], ["14a"], ["8"], ["Xã Mẫu Sơn"], [], ["LUC"], ["50 năm"], ["Nhận", "thừa kế", "năm 2001"]],
        ]
        let expected = [
            ["12", "7", "Thôn Đồng Mẫu, Xã Mẫu Sơn, Tỉnh Mẫu", "773,4", "LUC", "50 năm", "Nhà nước giao đất"],
            ["", "7", "Thôn Đồng Mẫu, Xã Mẫu Sơn", "520", "BHK", "", ""],
            ["14a", "8", "Xã Mẫu Sơn", "", "LUC", "50 năm", "Nhận thừa kế năm 2001"],
        ]
        let signs = [
            ["Mẫu Sơn, ngày 11 tháng 11 năm 2026", "Người kê khai", "(Ký và ghi rõ họ tên)", "NGUYỄN VĂN MẪU"],
            ["Mẫu Sơn, ngày 05 tháng 02 năm 2026", "NGƯỜI KÊ KHAI", "(Ký và ghi rõ họ tên)", "NGUYỄN VĂN MẪU"],
            // Dòng ngày để trống cho người dân tự ghi.
            ["………, ngày … tháng … năm ……", "NGƯỜI KÊ KHAI", "NGUYỄN VĂN MẪU"],
            // Lời dưới dòng ngày đổi khác: dòng ngày vẫn là chỗ bảng kết thúc.
            ["Mẫu Sơn, ngày 05 tháng 02 năm 2026", "NGƯỜI LÀM ĐƠN", "NGUYỄN VĂN MẪU"],
        ]
        for size in [CGFloat(9), 11, 13] {
            for sign in signs {
                let document = try #require(PDFDocument(data: Self.listPDF(rows: rows, size: size, sign: sign)))
                let parcels = LandFormImportTable.parcels(on: [try #require(document.page(at: 0))])
                #expect(parcels.map(Self.cells) == expected, "cỡ chữ \(size), khối ký \(sign[1])")
            }
            // Hàng đánh số không canh giữa ở cột địa chỉ và cột nguồn gốc: mép cột tìm theo khe trắng giữa các cột.
            let loose = try #require(PDFDocument(data: Self.listPDF(rows: rows, size: size, sign: signs[0], numbersCentred: false)))
            let parcels = LandFormImportTable.parcels(on: [try #require(loose.page(at: 0))])
            #expect(parcels.map(Self.cells) == expected, "cỡ chữ \(size), hàng đánh số canh trái")
        }
    }

    @Test func columnEdgesFromGapsAreOnlyTakenWhenUnambiguous() {
        func word(_ text: String, _ from: CGFloat, _ to: CGFloat, y: CGFloat = 100) -> LandFormImportTable.Word {
            LandFormImportTable.Word(text: text, box: CGRect(x: from, y: y, width: to - from, height: 12))
        }
        // Tám cột rộng 50 pt từ x = 100; số của cột nằm lệch trái.
        let numbers = (0..<8).map { word("(\($0 + 1))", 104 + CGFloat($0) * 50, 116 + CGFloat($0) * 50) }
        let filled = numbers + (0..<8).map { word("chữ", 104 + CGFloat($0) * 50, 142 + CGFloat($0) * 50, y: 80) }
        let edges = LandFormImportTable.columnEdges(between: numbers, words: filled)
        #expect(edges?.count == 9)
        #expect(edges?[1...7].enumerated().allSatisfy { abs($0.element - (148 + CGFloat($0.offset) * 50)) < 0.01 } == true)
        // Một cột có hai cụm chữ cách xa nhau: không biết khe nào là mép cột, không đoán.
        let split = filled + [word("x", 104, 110, y: 60), word("y", 136, 142, y: 60)]
        #expect(LandFormImportTable.columnEdges(between: numbers, words: split.filter { $0.text != "chữ" || $0.box.minX > 110 }) == nil)
        // Chữ dính sát nhau, không có khe đủ rộng.
        #expect(LandFormImportTable.columnEdges(between: numbers, words: numbers + [word("dài", 104, 500, y: 80)]) == nil)
    }

    // MARK: File Word của đơn in qua bộ đọc Word của macOS

    /// Bảng ở bản in này chia đều tám cột và căn ô giữa theo chiều dọc: số thứ tự nằm giữa hàng, các dòng của ô địa chỉ và ô
    /// nguồn gốc nằm cả trên lẫn dưới nó.
    @Test func aParcelListWithVerticallyCentredCellsIsReadByRowBands() throws {
        let result = try LandFormImport.read(pdf: Self.fixtures.appendingPathComponent("macos_word_reader_nnN.pdf"))
        let form = result.record.form
        #expect(form.template == .farmMulti)
        #expect(form.fullName == "Nguyễn Văn Mẫu")
        #expect(form.idNumber == "001099000001")
        #expect(form.parcels.map(Self.cells) == (0..<5).map { index in
            ["\(10 + index)", "7", "Thôn An Đức, Xã Cẩm Lý, Tỉnh Bắc Ninh", "\(300 + index),0", "LUC", "50 năm", "Nhà nước giao đất không thu tiền"]
        })
        #expect(result.record.hamlet == "An Đức")
        // Bộ đọc Word của macOS làm mất ảnh: trang thẻ thành trang trắng và bị bỏ.
        #expect(result.formPages.count == 2)
        #expect(result.cardPages.isEmpty)
    }

    // MARK: Đơn do app này dựng

    @Test func aFormComposedByThisAppReadsBackToTheSameFields() throws {
        for template in LandFormTemplate.allCases {
            let record = Self.record(template)
            let made = try LandFormComposer.compose(record)
            let result = try LandFormImport.read(pdfData: made.pdf, name: "don.pdf")
            #expect(Self.cells(result.record.form) == Self.cells(record.form), "\(template)")
            let locality = try #require(result.record.locality)
            #expect([locality.level.rawValue, locality.name, locality.province] == ["Xã", "Mẫu Sơn", "Tỉnh Mẫu"])
            #expect(result.record.hamlet == "Đồng Mẫu")
            #expect(result.cardPages.isEmpty)
            #expect(result.formPages.count == made.pageCount)
        }
    }

    @Test func aSignedFormWithCardsKeepsItsPagesApart() throws {
        for template in LandFormTemplate.allCases {
            let record = Self.record(template)
            let made = try LandFormComposer.compose(record, signature: Self.signature(), cards: [Self.card(0.9), Self.card(0.8)])
            let result = try LandFormImport.read(pdfData: made.pdf, name: "don.pdf")
            // Chữ ký và họ tên in dưới chữ ký không làm lệch ô nào.
            #expect(Self.cells(result.record.form) == Self.cells(record.form), "\(template)")
            #expect(result.formPages.count == made.formPageCount)
            #expect(result.cardPages.count == 1)
            #expect(result.formPages.first.map(Self.text)?.contains("ĐƠN ĐĂNG KÝ ĐẤT ĐAI") == true)
            #expect(result.cardPages.first.map(Self.text) == "")
            // Trang tách ra trông y như trang gốc: chữ ký còn trên trang đơn, hai ảnh thẻ còn trên trang căn cước.
            for (index, page) in (result.formPages + result.cardPages).enumerated() {
                #expect(try Self.difference(page, from: made.pdf, page: index) < 0.5, "\(template) trang \(index + 1)")
            }
        }
    }

    @Test func aOnePageFileIsKeptByteForByte() throws {
        // Trang đơn tự vẽ từng dòng: địa chỉ bị ngắt sang dòng kế, ô hộp thư nằm ở dòng dưới nhãn, dấu chấm rơi xuống dòng.
        let pdf = Self.textPDF(Self.page.components(separatedBy: "\n"), size: 9)
        let result = try LandFormImport.read(pdfData: pdf, name: "don.pdf")
        #expect(result.formPages.map(\.data) == [pdf])
        #expect(result.cardPages.isEmpty)
        let form = result.record.form
        #expect(form.fullName == "Nguyễn Văn Mẫu")
        #expect(form.address == "Tổ dân phố Số 3, Phường Mẫu Sơn, Tỉnh Mẫu")
        #expect(form.email == "mau@example.com")
        #expect(form.parcel.area == "1.250,5")
        #expect(result.record.locality?.level == .ward)
        #expect(result.record.hamlet == "Số 3")

        // Đơn app dựng vừa một trang: không ghi lại gì nên lớp chữ ẩn sửa chữ "Ị" đậm còn nguyên.
        let made = try LandFormComposer.compose(Self.record(.residential))
        if made.pageCount == 1 {
            let page = try #require(try LandFormImport.read(pdfData: made.pdf, name: "don.pdf").formPages.first)
            #expect(page.data == made.pdf)
            #expect(Self.text(page).contains("TRẦN THỊ MẪU"))
            #expect(page.width == 595 && page.height == 841)
        }
    }

    /// Giới hạn đã biết: tách trang của file nhiều trang phải vẽ lại bằng Core Graphics, mà Core Graphics (và PDFKit) ghi
    /// lại phông Times New Roman đậm theo tên glyph nên chữ "Ị" đậm của bản app dựng chép ra thành "N". Hình chữ vẫn đúng,
    /// các ô của hồ sơ đọc từ file gốc nên vẫn đúng; bản in của Chrome không bị (xem test tách trang ở trên).
    @Test func splittingAnAppComposedFileStillReadsTheNameFromTheOriginal() throws {
        let made = try LandFormComposer.compose(Self.record(.residential), cards: [Self.card(0.9)])
        #expect(made.pageCount >= 2)
        let result = try LandFormImport.read(pdfData: made.pdf, name: "don.pdf")
        #expect(result.record.form.fullName == "Trần Thị Mẫu")
        #expect(result.cardPages.count == 1)
        let split = Self.text(try #require(result.formPages.first))
        #expect(split.contains("001099000001") && split.contains("250,5"))
        // Hôm nào Core Graphics hết lỗi thì vế đầu đúng; còn lỗi thì chỉ riêng chữ "Ị" đổi thành "N".
        #expect(split.contains("TRẦN THỊ MẪU") || split.contains("TRẦN THN MẪU"))
    }

    @Test func aLongParcelListComposedByThisAppIsReadAcrossPages() throws {
        var record = Self.record(.farmMulti)
        record.form.parcels = Self.parcels(40)
        let made = try LandFormComposer.compose(record, signature: Self.signature(), cards: [Self.card(0.9), Self.card(0.8)])
        // Bảng 40 thửa dài hơn một trang; trang sau không lặp hàng tiêu đề.
        #expect(made.formPageCount >= 3)
        let result = try LandFormImport.read(pdfData: made.pdf, name: "don.pdf")
        #expect(result.record.form.parcels.count == 40)
        #expect(result.record.form.parcels.map(Self.cells) == record.form.parcels.map(Self.cells))
        #expect(result.formPages.count == made.formPageCount)
        #expect(result.cardPages.count == 1)
        // Thửa đầu thiếu số nên chưa có mã, dù đã có mã xã.
        var coded = result.record
        coded.locality?.communeCode = "01234"
        #expect(coded.code == "CHUACOGIAY_01234_7_100")
    }

    @Test func aBlankFormReadsAsEmptyFields() throws {
        for template in LandFormTemplate.allCases {
            var form = LandForm(template: template)
            form.day = 1
            form.month = 2
            form.year = 2026
            // Như đơn trống app tạo: mẫu đất ở in sẵn ONT, đọc lại là ONT.
            form.parcel.landUse = template.fixedLandCode ?? ""
            let made = try LandFormComposer.compose(LandFormRecord(form: form))
            let result = try LandFormImport.read(pdfData: made.pdf, name: "trong.pdf")
            // Mọi ô in dòng chấm đều là ô trống; dòng (1) của mẫu in sẵn "CCCD".
            #expect(Self.cells(result.record.form) == Self.cells(form), "\(template)")
            #expect(result.record.form.attachments == ["CCCD", "", ""])
            #expect(result.record.locality == nil)
            #expect(result.record.hamlet == "")
            #expect(result.record.title == "Đơn chưa có tên")
        }
    }

    // MARK: Nhận ra file đơn

    @Test func onlyRealFormsLookLikeForms() throws {
        let folder = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
        defer { try? FileManager.default.removeItem(at: folder) }
        func file(_ name: String, _ data: Data) throws -> URL {
            let url = folder.appendingPathComponent(name)
            try data.write(to: url)
            return url
        }
        let form = try file("Don_Trần_Thị_Mẫu.pdf", LandFormComposer.compose(Self.record(.farmSingle)).pdf)
        #expect(LandFormImport.looksLikeForm(pdf: form))
        #expect(LandFormImport.looksLikeForm(pdfData: try Data(contentsOf: form)))
        #expect(try LandFormImport.read(pdf: form).record.form.fullName == "Trần Thị Mẫu")

        // Bản in danh sách người đã làm đơn có nhắc tên đơn mà không phải đơn.
        let list = try file("Danh_sach.pdf", Self.textPDF(["DANH SÁCH NGƯỜI ĐÃ LÀM ĐƠN ĐĂNG KÝ ĐẤT ĐAI", "1. Nguyễn Văn Mẫu, 7 thửa"]))
        #expect(PDFDocument(url: list)?.string?.contains("ĐƠN ĐĂNG KÝ ĐẤT ĐAI") == true)
        #expect(!LandFormImport.looksLikeForm(pdf: list))
        #expect(throws: LandFormImport.Failure.notAForm("Danh_sach.pdf")) { try LandFormImport.read(pdf: list) }

        let other = try file("khac.pdf", Self.textPDF(["Giấy chứng nhận quyền sử dụng đất", "Kính gửi: Ủy ban nhân dân xã Mẫu Sơn"]))
        #expect(!LandFormImport.looksLikeForm(pdf: other))
        #expect(throws: LandFormImport.Failure.notAForm("khac.pdf")) { try LandFormImport.read(pdf: other) }

        // Bản quét không có lớp chữ: không đọc được gì, không coi là đơn.
        let scan = try file("quet.pdf", try #require(LandFormComposer.compose(Self.record(.residential), cards: [Self.card(0.8)]).cardPDF()))
        #expect(!LandFormImport.looksLikeForm(pdf: scan))
        #expect(throws: LandFormImport.Failure.notAForm("quet.pdf")) { try LandFormImport.read(pdf: scan) }

        let broken = try file("hong.pdf", Data("không phải PDF".utf8))
        #expect(!LandFormImport.looksLikeForm(pdf: broken))
        #expect(throws: LandFormImport.Failure.unreadable("hong.pdf")) { try LandFormImport.read(pdf: broken) }
        let missing = folder.appendingPathComponent("khong_co.pdf")
        #expect(!LandFormImport.looksLikeForm(pdf: missing))
        #expect(throws: LandFormImport.Failure.unreadable("khong_co.pdf")) { try LandFormImport.read(pdf: missing) }
        #expect(LandFormImport.Failure.notAForm("a.pdf").errorDescription == "a.pdf không phải file Đơn đăng ký đất đai.")
    }

    @Test func aStrayBlankPageIsDropped() throws {
        let made = try LandFormComposer.compose(Self.record(.farmSingle), cards: [Self.card(0.85)])
        let document = try #require(PDFDocument(data: made.pdf))
        document.insert(PDFPage(), at: made.formPageCount)
        document.insert(PDFPage(), at: document.pageCount)
        #expect(document.pageCount == made.pageCount + 2)
        let result = try LandFormImport.read(pdfData: try #require(document.dataRepresentation()), name: "don.pdf")
        #expect(result.formPages.count == made.formPageCount)
        #expect(result.cardPages.count == 1)
    }

    // MARK: Chữ của trang đơn

    private static let page = """
    CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM Độc lập - Tự do - Hạnh phúc ĐƠN ĐĂNG KÝ ĐẤT ĐAI
    Kính gửi: Ủy ban nhân dân phường Mẫu Sơn
    1. Người sử dụng đất, người quản lý đất:
    a) Họ và tên (2): NGUYỄN VĂN MẪU.
    b) Giấy tờ nhân thân/pháp nhân (3): CCCD 001099000001.
    c) Địa chỉ (4): Tổ dân phố Số 3, Phường Mẫu Sơn,
    Tỉnh Mẫu.
    d) Điện thoại liên hệ (nếu có): ……………………………………………………………… Hộp thư điện tử (nếu có):
    mau@example.com
    2. Thửa đất đăng ký:
    a) Thửa đất số: ………………; Tờ bản đồ số: 45a
    b) Địa chỉ (5): Tổ dân phố Số 3, Phường Mẫu Sơn, Tỉnh Mẫu.
    c) Diện tích (6): 1.250,5 m2; sử dụng chung: ....... m2; sử dụng riêng: 1.250,5 m2
    .
    Diện tích quản lý: 1.250,5 m2
    d) Đang sử dụng/quản lý vào mục đích (7): Đất ở (………………), từ thời điểm ………………
    d) Thời hạn để nghị được sử dụng đất (8): ………………
    e) Nguồn gốc sử dụng đất (9): Nhà nước giao đất có thu tiền sử dụng đất
    3. Những giấy tờ nộp kèm theo :
    (1) CCCD
    (2)........................................................................................................................................
    (3) Biên lai nộp tiền năm 1998
    Tôi/chúng tôi xin cam đoan nội dung kê khai trên đơn là đúng sự thật, nếu sai tôi/chúng tôi hoàn
    toàn chịu trách nhiệm trước pháp luật.
    ………………, ngày 3 tháng 4 năm 2025
    Người kê khai
    """

    @Test func fieldsAreReadBetweenThePrintedLabels() {
        let read = LandFormImportFields.read(LandForm.tidy(Self.page))
        let form = read.form
        #expect(form.template == .residential)
        #expect(form.fullName == "Nguyễn Văn Mẫu")
        #expect(form.idNumber == "001099000001")
        // Địa chỉ bị xuống dòng vẫn đọc trọn; ô điện thoại là dòng chấm.
        #expect(form.address == "Tổ dân phố Số 3, Phường Mẫu Sơn, Tỉnh Mẫu")
        #expect(form.phone == "")
        #expect(form.email == "mau@example.com")
        #expect(Self.cells(form.parcel) == ["", "45a", "Tổ dân phố Số 3, Phường Mẫu Sơn, Tỉnh Mẫu", "1.250,5", "", "",
                                           "Nhà nước giao đất có thu tiền sử dụng đất"])
        #expect(form.since == "")
        #expect(form.attachments == ["CCCD", "", "Biên lai nộp tiền năm 1998"])
        #expect("\(form.day)/\(form.month)/\(form.year)" == "3/4/2025")
        #expect(read.recipient == "Ủy ban nhân dân phường Mẫu Sơn")
        #expect(LandFormImportFields.isForm(LandForm.tidy(Self.page)))

        // Ngày, tháng in thêm số 0 đứng đầu vẫn là cùng ngày đó.
        let padded = LandFormImportFields.read(LandForm.tidy(Self.page.replacingOccurrences(
            of: "ngày 3 tháng 4 năm 2025", with: "ngày 05 tháng 02 năm 2026"))).form
        #expect(padded.day == 5 && padded.month == 2 && padded.year == 2026)

        // Mẫu nông nghiệp một thửa: không có "Đất ở (", chữ "đề nghị" gõ đúng, nguồn gốc có dấu chấm của mẫu.
        let farm = Self.page
            .replacingOccurrences(of: "Đất ở (………………), từ thời điểm ………………", with: "luc + bhk, từ thời điểm: 1993")
            .replacingOccurrences(of: "để nghị được sử dụng đất (8): ………………", with: "đề nghị được sử dụng đất (8): 50 năm")
            .replacingOccurrences(of: "có thu tiền sử dụng đất", with: "có thu tiền sử dụng đất.")
        let single = LandFormImportFields.read(LandForm.tidy(farm)).form
        #expect(single.template == .farmSingle)
        #expect(single.parcel.landUse == "LUC+BHK")
        #expect(single.since == "1993")
        #expect(single.parcel.term == "50 năm")
        #expect(single.parcel.origin == "Nhà nước giao đất có thu tiền sử dụng đất")

        // Mẫu nhiều thửa: có "Tổng số thửa đất", không có ô của từng thửa.
        let start = Self.page.range(of: "a) Thửa đất số")!.lowerBound, end = Self.page.range(of: "3. Những giấy tờ")!.lowerBound
        let multi = LandFormImportFields.read(LandForm.tidy(Self.page.replacingCharacters(in: start..<end, with: "Tổng số thửa đất: 5.\n"))).form
        #expect(multi.template == .farmMulti)
        #expect(multi.email == "mau@example.com")
        #expect(Self.cells(multi.parcel) == [String](repeating: "", count: 7))
        #expect(multi.attachments == ["CCCD", "", "Biên lai nộp tiền năm 1998"])
    }

    @Test func theLocalityComesFromTheRecipientLine() throws {
        let ward = try #require(LandFormImportFields.locality(
            recipient: "Ủy ban nhân dân phường Mẫu Sơn", parcelAddresses: ["Tổ dân phố Số 3, Phường Mẫu Sơn, Thành phố Mẫu"],
            holderAddress: "Thôn Xa, Xã Khác, Tỉnh Khác"))
        #expect(ward.level == .ward && ward.name == "Mẫu Sơn" && ward.province == "Thành phố Mẫu")
        let special = try #require(LandFormImportFields.locality(recipient: "UBND đặc khu Mẫu Đảo", parcelAddresses: [],
                                                                 holderAddress: "Khu 2, Đặc khu Mẫu Đảo, Tỉnh Mẫu"))
        #expect(special.level == .special && special.name == "Mẫu Đảo" && special.province == "Tỉnh Mẫu")
        // Người kê khai ở tỉnh khác và đơn không ghi địa chỉ thửa: không đoán tỉnh.
        let unknown = try #require(LandFormImportFields.locality(recipient: "Uỷ ban nhân dân xã Mẫu Sơn", parcelAddresses: [],
                                                                 holderAddress: "Thôn Xa, Xã Khác, Tỉnh Khác"))
        #expect(unknown.level == .commune && unknown.name == "Mẫu Sơn" && unknown.province == "")
        // Dòng "Kính gửi" để trống hoặc viết kiểu khác: chưa có địa bàn.
        #expect(LandFormImportFields.locality(recipient: "", parcelAddresses: [Self.home], holderAddress: Self.home) == nil)
        #expect(LandFormImportFields.locality(recipient: "Văn phòng đăng ký đất đai", parcelAddresses: [], holderAddress: "") == nil)
    }

    @Test func theHamletIsThePartBeforeTheCommune() {
        func hamlet(_ parcels: [String], holder: String = "", _ locality: LandLocality? = Self.commune) -> String {
            LandFormImportFields.hamlet(parcelAddresses: parcels, holderAddress: holder, locality: locality)
        }
        #expect(hamlet([Self.home]) == "Đồng Mẫu")
        // Địa chỉ thửa mở đầu bằng xứ đồng: thôn là phần ngay trước xã.
        #expect(hamlet(["Xứ đồng Cửa Mẫu, Thôn Đồng Mẫu, Xã Mẫu Sơn, Tỉnh Mẫu"]) == "Đồng Mẫu")
        // Tên gọi khác của thôn giữ nguyên, để địa bàn dựng lại đúng địa chỉ cũ.
        #expect(hamlet(["Xóm Đông, Xã Mẫu Sơn, Tỉnh Mẫu"]) == "Xóm Đông")
        #expect(Self.commune.address(hamlet: "Xóm Đông") == "Xóm Đông, Xã Mẫu Sơn, Tỉnh Mẫu")
        let ward = LandLocality(level: .ward, name: "Mẫu Sơn", province: "Tỉnh Mẫu")
        #expect(hamlet(["Tổ dân phố Số 3, Phường Mẫu Sơn, Tỉnh Mẫu"], ward) == "Số 3")
        #expect(ward.address(hamlet: "Số 3") == "Tổ dân phố Số 3, Phường Mẫu Sơn, Tỉnh Mẫu")
        // Địa chỉ thửa không có thôn: lấy thôn của người kê khai khi họ ở cùng xã, không lấy khi ở xã khác.
        #expect(hamlet(["Xứ đồng Cửa Mẫu, Xã Mẫu Sơn, Tỉnh Mẫu"], holder: Self.home) == "Đồng Mẫu")
        #expect(hamlet(["Xã Mẫu Sơn, Tỉnh Mẫu"], holder: "Thôn Xa, Xã Khác, Tỉnh Khác") == "")
        #expect(hamlet([], holder: "") == "")
    }

    // MARK: Đo trên đơn thật

    /// Đo bộ đọc trên một thư mục đơn thật (`SMARTDOC_FORM_SAMPLES=<thư mục>`): chỉ in con số, không in nội dung nào.
    @Test(.enabled(if: ProcessInfo.processInfo.environment["SMARTDOC_FORM_SAMPLES"] != nil))
    func measureOnRealForms() throws {
        let path = ProcessInfo.processInfo.environment["SMARTDOC_FORM_SAMPLES"] ?? ""
        let folder = URL(fileURLWithPath: NSString(string: path).expandingTildeInPath)
        let all = try FileManager.default.contentsOfDirectory(at: folder, includingPropertiesForKeys: nil)
            .filter { $0.pathExtension.lowercased() == "pdf" }.sorted { $0.lastPathComponent < $1.lastPathComponent }
        let forms = all.filter { $0.lastPathComponent.hasPrefix("Don_") }
        var looks = 0, read = 0, templates: [String: Int] = [:], counted = 0, countMatch = 0, cards = 0, complete = 0
        var hamlets = 0, formPages = 0, parcels = 0, fullRows = 0, kept = 0
        for url in forms {
            if LandFormImport.looksLikeForm(pdf: url) { looks += 1 }
            guard let result = try? LandFormImport.read(pdf: url) else { continue }
            read += 1
            let form = result.record.form
            templates[form.template.rawValue, default: 0] += 1
            formPages += result.formPages.count
            if !result.cardPages.isEmpty { cards += 1 }
            let digits = form.idNumber.count == 12 && form.idNumber.allSatisfy { ("0"..."9").contains($0) }
            if !form.fullName.isEmpty, digits, result.record.locality != nil { complete += 1 }
            if !result.record.hamlet.isEmpty { hamlets += 1 }
            // Tên file "Don_<họ tên>_<n>_thua.pdf", tải hai lần thì thêm " (1)".
            let stem = url.deletingPathExtension().lastPathComponent
            if let found = stem.range(of: #"_\d+_thua(?= ?\(\d+\)$|$)"#, options: .regularExpression),
               let expected = Int(stem[found].dropFirst().dropLast(5)) {
                counted += 1
                if expected == form.filledParcels.count { countMatch += 1 }
            }
            parcels += form.filledParcels.count
            fullRows += form.filledParcels.filter { !$0.number.isEmpty && !$0.sheet.isEmpty && !$0.area.isEmpty && !$0.address.isEmpty }.count
            // Chữ của các trang sau khi tách phải y như chữ trang gốc.
            if let source = PDFDocument(url: url) {
                let original = (0..<source.pageCount).map { LandForm.tidy(source.page(at: $0)?.string ?? "") }.filter { !$0.isEmpty }
                if result.formPages.map(Self.text) == original { kept += 1 }
            }
        }
        let others = all.filter { !$0.lastPathComponent.hasPrefix("Don_") }
        let rejected = others.filter { url in
            !LandFormImport.looksLikeForm(pdf: url) && (try? LandFormImport.read(pdf: url)) == nil
        }.count
        print("ĐO ĐƠN THẬT: \(forms.count) file Don_*.pdf | nhận là đơn \(looks) | đọc được \(read) | mẫu \(templates.sorted { $0.key < $1.key }.map { "\($0.key)=\($0.value)" }) "
              + "| số thửa khớp tên file \(countMatch)/\(counted) | có trang căn cước \(cards) | đủ họ tên + CCCD 12 số + địa bàn \(complete) "
              + "| có thôn \(hamlets) | \(parcels) thửa, \(fullRows) thửa đủ số thửa, số tờ, diện tích, địa chỉ | \(formPages) trang đơn "
              + "| tách trang giữ nguyên chữ \(kept)/\(read) | file khác \(others.count), không nhận là đơn \(rejected)")
        #expect(read == forms.count)
        #expect(countMatch == counted)
    }
}
