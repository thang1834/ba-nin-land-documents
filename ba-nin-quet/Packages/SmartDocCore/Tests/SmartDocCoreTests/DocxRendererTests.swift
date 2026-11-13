import CoreGraphics
import CoreText
import Foundation
import ImageIO
import PDFKit
import Testing
@testable import SmartDocCore

@Suite struct DocxRendererTests {
    private static let fixtures = URL(fileURLWithPath: #filePath).deletingLastPathComponent().appendingPathComponent("Fixtures/LandForms")
    private static let a4 = CGSize(width: 595.28, height: 841.89)

    // MARK: Dựng tài liệu thử

    private static func fixture(_ name: String) throws -> Data {
        try Data(contentsOf: fixtures.appendingPathComponent("\(name).docx"))
    }

    /// Một fixture với `word/document.xml` đã sửa.
    private static func variant(of name: String, _ edit: (String) throws -> String) throws -> Data {
        var archive = try DocxArchive(data: fixture(name))
        let xml = try #require(archive.text("word/document.xml"))
        archive["word/document.xml"] = Data(try edit(xml).utf8)
        return try archive.data()
    }

    /// Tài liệu tự viết: `body` là các phần tử con của `w:body`, đặt trong gói của `dat_o_ky` (có sẵn ảnh rId7, rId8, rId9).
    private static func document(_ body: String) throws -> Data {
        try variant(of: "dat_o_ky") { _ in
            """
            <?xml version="1.0" encoding="UTF-8" standalone="yes"?>
            <w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" \
            xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" \
            xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing" \
            xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"><w:body>\(body)</w:body></w:document>
            """
        }
    }

    /// Đơn nhiều thửa với `count` hàng thửa: nhân hàng thửa đầu của fixture, mỗi hàng thêm một diện tích riêng để đếm.
    private static func parcelTable(rows count: Int) throws -> (docx: Data, areas: [String]) {
        var areas = ["300,0", "301,0", "302,0", "303,0", "304,0"]
        let docx = try variant(of: "nnN_ky") { xml in
            let marker = try #require(xml.range(of: ">300,0<"))
            let start = try #require(xml.range(of: "<w:tr>", options: .backwards, range: xml.startIndex..<marker.lowerBound))
            let end = try #require(xml.range(of: "</w:tr>", range: marker.upperBound..<xml.endIndex))
            let row = String(xml[start.lowerBound..<end.upperBound])
            var extra = ""
            for index in 0..<(count - 5) {
                let area = "\(7001 + index),5"
                areas.append(area)
                extra += row.replacingOccurrences(of: ">300,0<", with: ">\(area)<")
            }
            return xml.replacingCharacters(in: end.upperBound..<end.upperBound, with: extra)
        }
        return (docx, areas)
    }

    // MARK: Đọc lại bản dựng

    /// Chữ của một trang PDF, chuẩn NFC, gộp khoảng trắng (PDFKit xuống dòng theo dòng in). Trang không chữ → "".
    private static func text(_ document: PDFDocument, page: Int) -> String {
        let raw = document.page(at: page)?.string ?? ""
        return raw.precomposedStringWithCanonicalMapping.split(whereSeparator: \.isWhitespace).joined(separator: " ")
    }

    /// Khung của các chỗ có chuỗi `needle` trên một trang, toạ độ pt tính từ góc trên trái trang.
    private static func bounds(of needle: String, in document: PDFDocument, page index: Int) -> [CGRect] {
        guard let page = document.page(at: index) else { return [] }
        return document.findString(needle, withOptions: []).filter { $0.pages.contains(page) }.map { selection in
            let box = selection.bounds(for: page)
            return CGRect(x: box.minX, y: a4.height - box.maxY, width: box.width, height: box.height)
        }
    }

    /// Tên các phông nhúng trong một trang PDF.
    private static func fontNames(_ data: Data, page number: Int) throws -> [String] {
        let provider = try #require(CGDataProvider(data: data as CFData))
        let page = try #require(CGPDFDocument(provider)?.page(at: number + 1))
        var resources: CGPDFDictionaryRef?
        var fonts: CGPDFDictionaryRef?
        guard let dictionary = page.dictionary, CGPDFDictionaryGetDictionary(dictionary, "Resources", &resources), let resources,
              CGPDFDictionaryGetDictionary(resources, "Font", &fonts), let fonts else { return [] }
        var names: [String] = []
        CGPDFDictionaryApplyBlock(fonts, { _, object, _ in
            var font: CGPDFDictionaryRef?
            var name: UnsafePointer<CChar>?
            if CGPDFObjectGetValue(object, .dictionary, &font), let font, CGPDFDictionaryGetName(font, "BaseFont", &name), let name {
                names.append(String(cString: name))
            }
            return true
        }, nil)
        return names
    }

    /// Một trang PDF vẽ ra điểm ảnh (2 điểm ảnh mỗi pt, nền trắng). Hàng 0 là mép trên trang.
    private struct Bitmap {
        static let scale: CGFloat = 2
        let width: Int
        let height: Int
        let pixels: [UInt8]

        init(_ data: Data, page number: Int) throws {
            let provider = try #require(CGDataProvider(data: data as CFData))
            let page = try #require(CGPDFDocument(provider)?.page(at: number + 1))
            let box = page.getBoxRect(.mediaBox)
            let width = Int((box.width * Self.scale).rounded()), height = Int((box.height * Self.scale).rounded())
            var pixels = [UInt8](repeating: 255, count: width * height * 4)
            try pixels.withUnsafeMutableBytes { buffer in
                let context = try #require(CGContext(data: buffer.baseAddress, width: width, height: height, bitsPerComponent: 8,
                                                     bytesPerRow: width * 4, space: CGColorSpaceCreateDeviceRGB(),
                                                     bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue))
                context.setFillColor(CGColor(gray: 1, alpha: 1))
                context.fill(CGRect(x: 0, y: 0, width: width, height: height))
                context.scaleBy(x: Self.scale, y: Self.scale)
                context.drawPDFPage(page)
            }
            self.width = width
            self.height = height
            self.pixels = pixels
        }

        /// Khoảng cột [đầu, cuối] và số điểm có kênh tối nhất dưới `level` trên hàng `y`, chỉ xét các cột trong `columns`.
        private func ink(row y: Int, columns: Range<Int>, below level: UInt8) -> (first: Int, last: Int, count: Int)? {
            var first = -1, last = -1, count = 0
            pixels.withUnsafeBufferPointer { buffer in
                var index = (y * width + columns.lowerBound) * 4
                for x in columns {
                    if min(buffer[index], buffer[index + 1], buffer[index + 2]) < level {
                        if first < 0 { first = x }
                        last = x
                        count += 1
                    }
                    index += 4
                }
            }
            return count > 0 ? (first, last, count) : nil
        }

        /// Hộp bao (pt, gốc trên trái trang) của từng dải hàng liền nhau có điểm không trắng.
        func bands(below level: UInt8 = 250) -> [CGRect] {
            var bands: [CGRect] = []
            var open: (top: Int, left: Int, right: Int)?
            for y in 0...height {
                let row = y < height ? ink(row: y, columns: 0..<width, below: level) : nil
                if let row {
                    open = (open?.top ?? y, min(open?.left ?? row.first, row.first), max(open?.right ?? row.last, row.last))
                } else if let band = open {
                    bands.append(CGRect(x: CGFloat(band.left) / Self.scale, y: CGFloat(band.top) / Self.scale,
                                        width: CGFloat(band.right - band.left + 1) / Self.scale,
                                        height: CGFloat(y - band.top) / Self.scale))
                    open = nil
                }
            }
            return bands
        }

        /// Số điểm tối trong một vùng (pt, gốc trên trái trang).
        func darkCount(in rect: CGRect, below level: UInt8 = 128) -> Int {
            let columns = max(Int(rect.minX * Self.scale), 0)..<min(Int(rect.maxX * Self.scale), width)
            let rows = max(Int(rect.minY * Self.scale), 0)..<min(Int(rect.maxY * Self.scale), height)
            guard !columns.isEmpty else { return 0 }
            return rows.reduce(0) { $0 + (ink(row: $1, columns: columns, below: level)?.count ?? 0) }
        }

        /// Hàng có mực đầu tiên và cuối cùng của trang: vị trí (pt từ mép trên) và bề rộng phần mực liền mạch tính bằng pt.
        func edgeRows(below level: UInt8 = 160) -> (first: (y: CGFloat, width: CGFloat), last: (y: CGFloat, width: CGFloat))? {
            let marked = (0..<height).compactMap { y in ink(row: y, columns: 0..<width, below: level).map { (y, $0) } }
            guard let first = marked.first, let last = marked.last else { return nil }
            func describe(_ row: (Int, (first: Int, last: Int, count: Int))) -> (y: CGFloat, width: CGFloat) {
                (CGFloat(row.0) / Self.scale, CGFloat(row.1.count) / Self.scale)
            }
            return (describe(first), describe(last))
        }
    }

    // MARK: Đọc mô hình và dấu vẽ

    private static func paragraphs(_ blocks: [DocxBody.Block]) -> [DocxBody.Paragraph] {
        blocks.flatMap { block -> [DocxBody.Paragraph] in
            switch block {
            case .paragraph(let paragraph): return [paragraph]
            case .table(let table): return table.rows.flatMap { row in row.flatMap { paragraphs($0.blocks) } }
            }
        }
    }

    private static func tables(_ blocks: [DocxBody.Block]) -> [DocxBody.Table] {
        blocks.compactMap { block in
            if case .table(let table) = block { return table }
            return nil
        }
    }

    private static func plain(_ paragraph: DocxBody.Paragraph) -> String {
        paragraph.pieces.map { piece in
            if case .text(let text, _) = piece { return text }
            return "\u{FFFC}"
        }.joined()
    }

    private static func style(of needle: String, in body: DocxBody) -> DocxBody.Style? {
        for paragraph in body.sheets.flatMap(paragraphs) {
            for case .text(let text, let style) in paragraph.pieces where text.contains(needle) { return style }
        }
        return nil
    }

    private static func marks(_ pages: [DocxRenderer.Page]) -> [DocxMark] {
        pages.flatMap { $0.fragments.flatMap(\.marks) }
    }

    private static func pictures(_ marks: [DocxMark]) -> [CGRect] {
        marks.compactMap { mark in
            if case .picture(_, let rect) = mark { return rect }
            return nil
        }
    }

    private static func mm(_ points: CGFloat) -> CGFloat { points / 72 * 25.4 }

    // MARK: Đơn một thửa

    @Test func unsignedFormIsOneA4PageOfRealText() throws {
        let pdf = try DocxRenderer.pdf(docx: Self.fixture("dat_o"))
        #expect(pdf.pageCount == 1)
        #expect(pdf.sheetPageCounts == [1])
        let document = try #require(PDFDocument(data: pdf.data))
        #expect(document.pageCount == 1)
        let box = try #require(document.page(at: 0)).bounds(for: .mediaBox)
        #expect(abs(box.width - 595.28) < 0.01)
        #expect(abs(box.height - 841.89) < 0.01)
        let text = Self.text(document, page: 0)
        #expect(text.contains("ĐƠN ĐĂNG KÝ ĐẤT ĐAI"))
        #expect(text.contains("NGUYỄN VĂN MẪU"))
        #expect(text.contains("Kính gửi: Ủy ban nhân dân xã Cẩm Lý"))
        #expect(text.contains("Diện tích quản lý: 250,5"))
        // Không có ký tự giữ chỗ nào lọt vào lớp chữ.
        #expect(!text.contains("\u{FFFC}"))
    }

    @Test(arguments: ["dat_o_ky", "nn1_ky"])
    func signedSingleParcelFormFitsOnePageAndTheCardSheetIsRealSize(name: String) throws {
        let docx = try Self.fixture(name)
        let pdf = try DocxRenderer.pdf(docx: docx)
        #expect(pdf.pageCount == 2)
        #expect(pdf.sheetPageCounts == [1, 1])
        let document = try #require(PDFDocument(data: pdf.data))
        #expect(document.pageCount == 2)
        #expect(Self.text(document, page: 0).contains("ĐƠN ĐĂNG KÝ ĐẤT ĐAI"))
        #expect(Self.text(document, page: 1).isEmpty)

        // Trang căn cước: hai vùng ảnh rộng đúng 85,6 mm, cao theo tỷ lệ ảnh 1012 × 638, canh giữa vùng chữ.
        let margins = try DocxBody(docx: docx).margins
        let middle = margins.left + (Self.a4.width - margins.left - margins.right) / 2
        let cards = try Bitmap(pdf.data, page: 1).bands()
        #expect(cards.count == 2)
        for card in cards {
            #expect(abs(Self.mm(card.width) - 85.6) < 0.4)
            #expect(abs(Self.mm(card.height) - 85.6 * 638 / 1012) < 0.4)
            #expect(abs(card.midX - middle) < 0.75)
        }
        if cards.count == 2 {
            // Ảnh đầu cách đoạn trống đầu tờ 17 pt (6 mm), ảnh sau cách ảnh trước 34 pt (12 mm).
            #expect(abs(cards[0].minY - (margins.top + 13.2 + 17)) < 0.75)
            #expect(abs(cards[1].minY - cards[0].maxY - 34) < 0.75)
        }
    }

    @Test func signedFormIsShrunkOnlyAsMuchAsNeededToFitOnePage() throws {
        let body = try DocxBody(docx: Self.fixture("dat_o_ky"))
        let plan = DocxRenderer.plan(body)
        let page = try #require(plan.sheets.first?.first)
        let area = DocxRenderer.textArea(body.margins)
        #expect(plan.sheets.map(\.count) == [1, 1])
        #expect(page.scale < 1)
        #expect(page.scale > 0.95)
        let bottom = try #require(page.fragments.last?.bottom)
        #expect(bottom * page.scale <= area.height)
        #expect(bottom * page.scale > area.height - 3)
        // Tờ căn cước vừa sẵn một trang nên không thu nhỏ: ảnh thẻ giữ cỡ thật.
        #expect(plan.sheets.last?.first?.scale == 1)
    }

    @Test func signatureIsDrawnBetweenTheSigningLineAndTheName() throws {
        let docx = try Self.fixture("dat_o_ky")
        let body = try DocxBody(docx: docx)
        let plan = DocxRenderer.plan(body)
        let page = try #require(plan.sheets.first?.first)
        let placed = Self.pictures(page.fragments.flatMap(\.marks))
        #expect(placed.count == 1)
        let mark = try #require(placed.first)
        // Cỡ ghi trong file: 1 350 000 × 540 000 EMU = 37,5 × 15 mm.
        #expect(abs(Self.mm(mark.width) - 37.5) < 0.01)
        #expect(abs(Self.mm(mark.height) - 15) < 0.01)
        let signature = CGRect(x: body.margins.left + mark.minX * page.scale, y: body.margins.top + mark.minY * page.scale,
                               width: mark.width * page.scale, height: mark.height * page.scale)

        let pdf = try DocxRenderer.pdf(docx: docx)
        let document = try #require(PDFDocument(data: pdf.data))
        let line = try #require(Self.bounds(of: "(Ký, ghi rõ họ tên", in: document, page: 0).first)
        let names = Self.bounds(of: "NGUYỄN VĂN MẪU", in: document, page: 0)
        #expect(names.count == 2)
        let name = try #require(names.max { $0.minY < $1.minY })
        #expect(signature.minY >= line.maxY - 3)
        #expect(signature.maxY <= name.minY + 3)
        // Khối ký canh giữa nửa phải của vùng chữ: chữ ký và họ tên cùng trục với dòng "(Ký, ghi rõ họ tên…)".
        let area = DocxRenderer.textArea(body.margins)
        let axis = body.margins.left + area.width * 0.75
        #expect(abs(signature.midX - axis) < 1)
        #expect(abs(name.midX - axis) < 1.5)
        let whole = try #require(Self.bounds(of: "(Ký, ghi rõ họ tên hoặc đóng dấu (nếu có))", in: document, page: 0).first)
        #expect(abs(whole.midX - axis) < 1.5)
        #expect(try Bitmap(pdf.data, page: 0).darkCount(in: signature) > 150)

        // Đơn chưa ký: dưới dòng ký không có nét nào.
        let unsigned = try DocxRenderer.pdf(docx: Self.fixture("dat_o"))
        let blank = try #require(PDFDocument(data: unsigned.data))
        let unsignedLine = try #require(Self.bounds(of: "(Ký, ghi rõ họ tên", in: blank, page: 0).first)
        let below = CGRect(x: body.margins.left, y: unsignedLine.maxY + 2, width: area.width, height: 60)
        #expect(try Bitmap(unsigned.data, page: 0).darkCount(in: below) == 0)
        #expect(Self.pictures(Self.marks(DocxRenderer.plan(try DocxBody(docx: Self.fixture("dat_o"))).sheets[0])).isEmpty)
    }

    @Test func boldItalicAndUnderlineReachThePDF() throws {
        let docx = try Self.fixture("nnN_ky")
        let body = try DocxBody(docx: docx)
        #expect(Self.style(of: "NGUYỄN VĂN MẪU", in: body)?.bold == true)
        #expect(Self.style(of: "(Người sử dụng đất/Người quản lý đất)", in: body) == DocxBody.Style(italic: true))
        #expect(Self.style(of: "ĐƠN ĐĂNG KÝ ĐẤT ĐAI", in: body) == DocxBody.Style(bold: true, size: 16))
        #expect(Self.style(of: "Kính gửi", in: body) == DocxBody.Style())

        let fonts = DocxFonts()
        #expect(CTFontCopyPostScriptName(fonts.font(size: 11)) as String == "TimesNewRomanPSMT")
        #expect(CTFontCopyPostScriptName(fonts.font(size: 11, bold: true)) as String == "TimesNewRomanPS-BoldMT")
        #expect(CTFontCopyPostScriptName(fonts.font(size: 11, italic: true)) as String == "TimesNewRomanPS-ItalicMT")
        #expect(CTFontCopyPostScriptName(fonts.font(size: 11, bold: true, italic: true)) as String == "TimesNewRomanPS-BoldItalicMT")

        let pdf = try DocxRenderer.pdf(docx: docx)
        let embedded = try Self.fontNames(pdf.data, page: 0)
        #expect(embedded.contains { $0.hasSuffix("TimesNewRomanPSMT") })
        #expect(embedded.contains { $0.hasSuffix("TimesNewRomanPS-BoldMT") })
        #expect(embedded.contains { $0.hasSuffix("TimesNewRomanPS-ItalicMT") })

        // Mẫu nhiều thửa gạch chân dòng "Độc lập - Tự do - Hạnh phúc"; mẫu đất ở chỉ ghi gạch chân ở dấu đoạn nên không gạch.
        let plan = DocxRenderer.plan(body)
        let bars = Self.marks(plan.sheets[0]).compactMap { mark -> CGRect? in
            if case .bar(let rect) = mark { return rect }
            return nil
        }
        #expect(bars.count == 1)
        let document = try #require(PDFDocument(data: pdf.data))
        let motto = try #require(Self.bounds(of: "Độc lập - Tự do - Hạnh phúc", in: document, page: 0).first)
        if let bar = bars.first {
            #expect(abs(bar.width - motto.width) < 1.5)
            #expect(abs(body.margins.left + bar.minX - motto.minX) < 1.5)
            #expect(body.margins.top + bar.midY > motto.midY)
            #expect(body.margins.top + bar.midY < motto.maxY + 1)
        }
        let plain = DocxRenderer.plan(try DocxBody(docx: Self.fixture("dat_o")))
        #expect(!Self.marks(plain.sheets[0]).contains { mark in
            if case .bar = mark { return true }
            return false
        })
    }

    @Test func boldCapitalIWithDotBelowStaysSearchable() throws {
        // Times New Roman Bold đặt nhầm tên glyph của "Ị": vẽ thường thì PDF ghi thành "N" ("THỊ" → "THN").
        let docx = try Self.variant(of: "dat_o_ky") { $0.replacingOccurrences(of: "NGUYỄN VĂN MẪU", with: "NGUYỄN THỊ MẪU") }
        let pdf = try DocxRenderer.pdf(docx: docx)
        let document = try #require(PDFDocument(data: pdf.data))
        let text = Self.text(document, page: 0)
        #expect(text.contains("a) Họ và tên (2): NGUYỄN THỊ MẪU."))
        #expect(!text.contains("THN"))
        let found = Self.bounds(of: "NGUYỄN THỊ MẪU", in: document, page: 0)
        #expect(found.count == 2)
        // Chữ "Ị" vẫn được vẽ: chỗ của họ tên có mực trọn bề rộng, không thủng một ô.
        let bitmap = try Bitmap(pdf.data, page: 0)
        for box in found {
            let third = box.width / 14
            // "NGUYỄN THỊ MẪU": ký tự thứ 10 là "Ị".
            let slot = CGRect(x: box.minX + third * 9.2, y: box.minY, width: third * 0.9, height: box.height)
            #expect(bitmap.darkCount(in: slot) > 10)
        }
    }

    // MARK: Đơn nhiều thửa

    @Test func multiParcelFormHasTheFormTheParcelListAndTheCardSheet() throws {
        let pdf = try DocxRenderer.pdf(docx: Self.fixture("nnN_ky"))
        #expect(pdf.pageCount == 3)
        #expect(pdf.sheetPageCounts == [1, 1, 1])
        let document = try #require(PDFDocument(data: pdf.data))
        #expect(document.pageCount == 3)
        for index in 0..<document.pageCount {
            let box = try #require(document.page(at: index)).bounds(for: .mediaBox)
            #expect(abs(box.width - Self.a4.width) < 0.01 && abs(box.height - Self.a4.height) < 0.01)
        }
        #expect(Self.text(document, page: 0).contains("Tổng số thửa đất: 5."))
        let list = Self.text(document, page: 1)
        #expect(list.contains("DANH SÁCH CÁC THỬA ĐẤT"))
        #expect(list.contains("ĐỊNH CƯ Ở NƯỚC NGOÀI"))
        for row in 0..<5 {
            #expect(list.contains("\(row + 1) \(10 + row) 7 Thôn An Đức"))
            #expect(list.contains("30\(row),0 LUC 50 năm Nhà nước giao đất"))
        }
        #expect(list.components(separatedBy: "không thu tiền").count == 6)
        #expect(list.contains("(Ký và ghi rõ họ tên) NGUYỄN VĂN MẪU"))
        #expect(Self.text(document, page: 2).isEmpty)
        #expect(try Bitmap(pdf.data, page: 2).bands().count == 2)
    }

    @Test func parcelTableIsRuledAndItsColumnsFollowTheirContent() throws {
        let body = try DocxBody(docx: Self.fixture("nnN_ky"))
        let area = DocxRenderer.textArea(body.margins)
        let list = try #require(body.sheets.dropFirst().first)
        let flow = DocxFlow(list, fonts: DocxFonts())
        let setters = flow.items.compactMap { item -> DocxTableSetter? in
            if case .table(let setter) = item { return setter }
            return nil
        }
        let table = try #require(setters.first)
        #expect(table.grid)
        let widths = table.columnWidths(area.width)
        try #require(widths.count == 8)
        #expect(abs(widths.reduce(0, +) - area.width) < 0.01)
        // Cột số hẹp vừa chữ, cột địa chỉ và nguồn gốc rộng (bản tham chiếu: 28,6 – 42 – 39,6 – 110 – 44 – 35 – 58 – 96 pt).
        let reference: [CGFloat] = [28.6, 42, 39.6, 109.8, 44.3, 35.1, 58.3, 95.5]
        for (width, expected) in zip(widths, reference) { #expect(abs(width - expected) < 2) }
        #expect(widths[3] > widths[0] * 3)
        #expect(widths[7] > widths[4] * 2)

        // Mỗi hàng một mảnh: tiêu đề, "(1)…(8)", 5 thửa, hàng ký gộp 8 cột.
        let rows = table.rows(x: 0, y: 0, width: area.width)
        try #require(rows.count == 8)
        #expect(rows.allSatisfy { $0.kind == .row })
        let frames = rows.map { row in
            row.marks.compactMap { mark -> CGRect? in
                if case .frame(let rect) = mark { return rect }
                return nil
            }
        }
        #expect(frames.dropLast().allSatisfy { $0.count == 8 })
        #expect(frames.last?.count == 1)
        #expect(abs((frames.last?.first?.width ?? 0) - area.width) < 0.01)
        // Trong bảng kẻ ô đoạn không có khoảng cách sau và dòng cao 1,2 × 11 pt: hàng "(1)…(8)" cao một dòng cộng nét kẻ.
        #expect(abs(rows[1].height - (13.2 + 0.5)) < 0.01)
        // Hàng thửa: địa chỉ xuống ba dòng trong cột của nó.
        #expect(abs(rows[2].height - (13.2 * 3 + 0.5)) < 0.01)

        // Bảng ký của tờ đơn không kẻ ô, hai cột cố định bằng nhau.
        let form = DocxFlow(try #require(body.sheets.first), fonts: DocxFonts())
        let signing = try #require(form.items.compactMap { item -> DocxTableSetter? in
            if case .table(let setter) = item { return setter }
            return nil
        }.first)
        #expect(!signing.grid)
        let halves = signing.columnWidths(area.width)
        try #require(halves.count == 2)
        #expect(abs(halves[0] - area.width / 2) < 0.1)
        #expect(signing.rows(x: 0, y: 0, width: area.width).allSatisfy { row in
            !row.marks.contains { mark in
                if case .frame = mark { return true }
                return false
            }
        })
    }

    @Test func parcelListTextIsAlignedAsInTheTemplate() throws {
        let docx = try Self.fixture("nnN_ky")
        let margins = try DocxBody(docx: docx).margins
        let area = DocxRenderer.textArea(margins)
        let pdf = try DocxRenderer.pdf(docx: docx)
        let document = try #require(PDFDocument(data: pdf.data))
        let title = try #require(Self.bounds(of: "DANH SÁCH CÁC THỬA ĐẤT", in: document, page: 1).first)
        #expect(abs(title.midX - (margins.left + area.width / 2)) < 1.5)
        // Khối ngày tháng và "Người kê khai" canh phải trong ô gộp: cách mép bảng đúng phần đệm ô.
        let right = margins.left + area.width - DocxLayout.cellPadding - DocxLayout.ruleWidth / 2
        let signer = try #require(Self.bounds(of: "Người kê khai", in: document, page: 1).first)
        #expect(abs(signer.maxX - right) < 1.5)
        // Chữ ký và họ tên canh giữa ô gộp.
        let name = try #require(Self.bounds(of: "NGUYỄN VĂN MẪU", in: document, page: 1).first)
        #expect(abs(name.midX - (margins.left + area.width / 2)) < 1.5)
        // Địa chỉ canh trái trong cột thứ tư.
        let address = try #require(Self.bounds(of: "Thôn An Đức", in: document, page: 1).first)
        let fourth = margins.left + [28.6, 42, 39.6].reduce(0, +) + DocxLayout.cellPadding
        #expect(abs(address.minX - fourth) < 3)
    }

    @Test func signatureInTheParcelTableFollowsTheAlignmentWrittenInTheFile() throws {
        // Đơn do app điền canh phải chữ ký và họ tên ở ô gộp cuối bảng (fixture của bản Python canh giữa).
        let docx = try Self.variant(of: "nnN_ky") { xml in
            let row = try #require(xml.range(of: "<w:gridSpan w:val=\"8\"/>"))
            let end = try #require(xml.range(of: "</w:tr>", range: row.upperBound..<xml.endIndex))
            let cell = xml[row.upperBound..<end.lowerBound]
            try #require(cell.components(separatedBy: "<w:jc w:val=\"center\"/>").count == 3)
            let moved = cell.replacingOccurrences(of: "<w:jc w:val=\"center\"/>", with: "<w:jc w:val=\"right\"/>")
            return xml.replacingCharacters(in: row.upperBound..<end.lowerBound, with: moved)
        }
        let body = try DocxBody(docx: docx)
        let area = DocxRenderer.textArea(body.margins)
        let inner = area.width - DocxLayout.cellPadding - DocxLayout.ruleWidth / 2
        let list = try #require(DocxRenderer.plan(body).sheets.dropFirst().first)
        let signature = try #require(Self.pictures(Self.marks(list)).first)
        #expect(abs(signature.maxX - inner) < 0.01)

        let pdf = try DocxRenderer.pdf(docx: docx)
        let document = try #require(PDFDocument(data: pdf.data))
        let name = try #require(Self.bounds(of: "NGUYỄN VĂN MẪU", in: document, page: 1).first)
        #expect(abs(name.maxX - (body.margins.left + inner)) < 1.5)
        let placed = CGRect(x: body.margins.left + signature.minX, y: body.margins.top + signature.minY,
                            width: signature.width, height: signature.height)
        #expect(try Bitmap(pdf.data, page: 1).darkCount(in: placed) > 150)
        #expect(placed.maxY <= name.minY + 3)

        // Fixture gốc: cùng khối đó canh giữa ô.
        let original = try DocxBody(docx: Self.fixture("nnN_ky"))
        let originalList = try #require(DocxRenderer.plan(original).sheets.dropFirst().first)
        let centered = try #require(Self.pictures(Self.marks(originalList)).first)
        #expect(abs(centered.midX - area.width / 2) < 0.01)
    }

    @Test func rowsOfALongParcelTableAreNeverSplitAcrossPages() throws {
        let (docx, areas) = try Self.parcelTable(rows: 40)
        let pdf = try DocxRenderer.pdf(docx: docx)
        #expect(pdf.sheetPageCounts.count == 3)
        #expect(pdf.sheetPageCounts.first == 1)
        #expect(pdf.sheetPageCounts.last == 1)
        let listPages = try #require(pdf.sheetPageCounts.dropFirst().first)
        #expect(listPages >= 3)
        #expect(pdf.pageCount == listPages + 2)

        // Theo bản dàn: mảnh nào cũng nằm trọn trong vùng chữ của trang nó, đủ 2 hàng đầu + 40 thửa + hàng ký.
        let body = try DocxBody(docx: docx)
        let area = DocxRenderer.textArea(body.margins)
        let pages = try #require(DocxRenderer.plan(body).sheets.dropFirst().first)
        #expect(pages.count == listPages)
        #expect(pages.flatMap(\.fragments).filter { $0.kind == .row }.count == 43)
        for page in pages {
            #expect(page.scale == 1)
            #expect(!page.fragments.isEmpty)
            for fragment in page.fragments {
                #expect(fragment.top - page.offset >= -0.01)
                #expect(fragment.bottom - page.offset <= area.height + 0.01)
            }
        }

        // Theo bản dựng: mỗi thửa có mặt đúng một lần; trang nào cũng kết thúc (và trang nối bắt đầu) bằng một đường kẻ
        // ngang trọn bề rộng bảng, tức là hàng được đóng khung trọn vẹn chứ không bị cắt giữa chừng; không gì lấn vào lề.
        let document = try #require(PDFDocument(data: pdf.data))
        let texts = (1...listPages).map { Self.text(document, page: $0) }
        for value in areas {
            #expect(texts.reduce(0) { $0 + $1.components(separatedBy: " \(value) ").count - 1 } == 1)
        }
        for index in 1...listPages {
            let edges = try #require(try Bitmap(pdf.data, page: index).edgeRows())
            #expect(edges.last.width > area.width * 0.97)
            #expect(edges.last.y <= Self.a4.height - body.margins.bottom + 0.5)
            #expect(edges.first.y >= body.margins.top - 0.5)
            if index > 1 { #expect(edges.first.width > area.width * 0.97) }
        }
    }

    // MARK: Vừa một trang, sang trang

    @Test func slightOverflowIsShrunkOntoOnePageButALongSheetFlowsOn() throws {
        func extended(by count: Int) throws -> Data {
            let extra = (1...count).map { "<w:p><w:r><w:t>Dòng thêm \($0)</w:t></w:r></w:p>" }.joined()
            return try Self.variant(of: "dat_o") { $0.replacingOccurrences(of: "<w:body>", with: "<w:body>" + extra) }
        }
        // Ba đoạn thêm (mỗi đoạn 13,2 + 10 pt) làm tờ dài hơn vùng chữ chừng 10 %: thu nhỏ cho vừa một trang.
        let slightly = try extended(by: 3)
        let pdf = try DocxRenderer.pdf(docx: slightly)
        #expect(pdf.sheetPageCounts == [1])
        let body = try DocxBody(docx: slightly)
        let area = DocxRenderer.textArea(body.margins)
        let page = try #require(DocxRenderer.plan(body).sheets.first?.first)
        #expect(page.scale < 0.95)
        #expect(page.scale > 1 / (1 + DocxRenderer.fitAllowance))
        let document = try #require(PDFDocument(data: pdf.data))
        let text = Self.text(document, page: 0)
        #expect(text.contains("Dòng thêm 3"))
        #expect(text.contains("(Ký, ghi rõ họ tên hoặc đóng dấu (nếu có))"))
        // Thu đều, neo góc trên trái vùng chữ: mực không lấn lề dưới, lề trái giữ nguyên, tiêu đề vẫn ở giữa vùng chữ.
        let edges = try #require(try Bitmap(pdf.data, page: 0).edgeRows())
        #expect(edges.last.y <= Self.a4.height - body.margins.bottom)
        #expect(edges.first.y >= body.margins.top)
        let first = try #require(Self.bounds(of: "Dòng thêm 1", in: document, page: 0).first)
        #expect(abs(first.minX - body.margins.left) < 1)
        let title = try #require(Self.bounds(of: "ĐƠN ĐĂNG KÝ ĐẤT ĐAI", in: document, page: 0).first)
        #expect(abs(title.midX - (body.margins.left + area.width / 2)) < 1.5)

        // Mười hai đoạn thêm thì dư quá 18 %: không thu nhỏ, sang trang thứ hai.
        let much = try extended(by: 12)
        let long = try DocxRenderer.pdf(docx: much)
        #expect(long.sheetPageCounts == [2])
        let pages = try #require(DocxRenderer.plan(try DocxBody(docx: much)).sheets.first)
        #expect(pages.allSatisfy { $0.scale == 1 })
        #expect(pages.allSatisfy { page in page.fragments.allSatisfy { $0.bottom - page.offset <= area.height + 0.01 } })
        let longDocument = try #require(PDFDocument(data: long.data))
        #expect(Self.text(longDocument, page: 0).contains("Dòng thêm 12"))
        #expect(Self.text(longDocument, page: 1).contains("NGUYỄN VĂN MẪU") == false)
        #expect(Self.text(longDocument, page: 1).contains("(Ký, ghi rõ họ tên hoặc đóng dấu (nếu có))"))
    }

    @Test func paragraphsBreakAcrossPagesWithoutLeavingASingleLine() throws {
        func fragments(lines count: Int) throws -> [DocxFragment] {
            let breaks = String(repeating: "<w:br/><w:t>dòng</w:t>", count: count - 1)
            let body = try DocxBody(docx: Self.document("<w:p><w:r><w:t>dòng</w:t>\(breaks)</w:r></w:p>"))
            return DocxFlow(body.sheets[0], fonts: DocxFonts()).layout(x: 0, y: 0, width: 400, closed: false).fragments
        }
        // Đoạn tới ba dòng đi liền một khối; dài hơn thì hai dòng đầu và hai dòng cuối không tách đôi.
        let three = try fragments(lines: 3)
        #expect(three.count == 1)
        #expect(abs((three.first?.height ?? 0) - 13.2 * 3) < 0.001)
        let six = try fragments(lines: 6)
        #expect(six.count == 4)
        for (fragment, lines) in zip(six, [2, 1, 1, 2] as [CGFloat]) { #expect(abs(fragment.height - 13.2 * lines) < 0.001) }

        // Sang trang: mảnh không vừa phần còn lại thì xuống đầu trang sau.
        let pages = DocxRenderer.pages(six, height: 13.2 * 3.5)
        #expect(pages.map(\.fragments.count) == [2, 2])
        #expect(abs((pages.last?.offset ?? 0) - 13.2 * 3) < 0.001)
    }

    // MARK: Luật đọc file Word

    @Test func readsParagraphAndRunRulesLikeThePrintTemplate() throws {
        let body = try DocxBody(docx: Self.document("""
        <w:p><w:pPr></w:pPr><w:r><w:rPr></w:rPr><w:t>Thường</w:t></w:r><w:r><w:rPr></w:rPr></w:r></w:p>\
        <w:p><w:pPr><w:jc w:val="both"/><w:spacing w:before="120" w:after="60" w:line="360" w:lineRule="auto"/>\
        <w:ind w:left="720" w:hanging="360"/><w:rPr><w:b/><w:u w:val="single"/></w:rPr></w:pPr>\
        <w:r><w:rPr><w:b/><w:i w:val="true"/><w:u w:val="single"/><w:sz w:val="26"/></w:rPr><w:t>Đậm</w:t></w:r>\
        <w:r><w:rPr><w:b w:val="0"/><w:i w:val="false"/><w:u w:val="none"/></w:rPr><w:t xml:space="preserve">    </w:t>\
        <w:tab/><w:t>nhạt</w:t><w:br/><w:noBreakHyphen/><w:cr/></w:r><w:r><w:rPr><w:b w:val="off"/></w:rPr><w:t>cuối</w:t></w:r></w:p>\
        <w:p><w:pPr><w:jc w:val="end"/><w:spacing w:line="200" w:lineRule="exact"/><w:ind w:start="200" w:firstLine="400"/></w:pPr>\
        <w:r><w:t>Phải</w:t></w:r></w:p>\
        <w:p><w:pPr><w:jc w:val="center"/><w:spacing w:line="200"/></w:pPr><w:r><w:t>Giữa</w:t></w:r></w:p>\
        <w:bookmarkStart w:id="0" w:name="x"/><w:sdt><w:sdtContent><w:p><w:r><w:t>bỏ qua</w:t></w:r></w:p></w:sdtContent></w:sdt>\
        <w:sectPr><w:pgMar w:left="1699" w:right="1138" w:top="1138" w:bottom="567"/></w:sectPr>
        """))
        #expect(body.sheets.count == 1)
        let paragraphs = Self.paragraphs(body.sheets[0])
        #expect(paragraphs.map(Self.plain) == ["Thường", "Đậm    \tnhạt\n-\ncuối", "Phải", "Giữa"])
        try #require(paragraphs.count == 4)

        // Ngoài bảng kẻ ô: sau 10 pt, giãn dòng 1,15 nhưng không dưới 1,2.
        #expect(paragraphs[0].alignment == .left)
        #expect(paragraphs[0].before == 0)
        #expect(paragraphs[0].after == 10)
        #expect(paragraphs[0].lineFactor == 1.2)
        #expect(paragraphs[0].left == 0)
        #expect(paragraphs[0].firstLine == 0)

        #expect(paragraphs[1].alignment == .justified)
        #expect(paragraphs[1].before == 6)
        #expect(paragraphs[1].after == 3)
        #expect(paragraphs[1].lineFactor == 1.5)
        #expect(paragraphs[1].left == 36)
        #expect(paragraphs[1].firstLine == -18)
        let styles = paragraphs[1].pieces.compactMap { piece -> DocxBody.Style? in
            if case .text(_, let style) = piece { return style }
            return nil
        }
        // Kiểu ghi ở dấu đoạn (w:pPr/w:rPr) không áp cho chữ; w:val "0", "false", "none", "off" là tắt.
        #expect(styles.first == DocxBody.Style(bold: true, italic: true, underline: true, size: 13))
        #expect(styles.dropFirst().allSatisfy { $0 == DocxBody.Style() })
        #expect(styles.count == 8)

        // Giãn dòng "exact" không dùng; thiếu lineRule là auto; hệ số dưới 1,2 bị chặn ở 1,2.
        #expect(paragraphs[2].alignment == .right)
        #expect(paragraphs[2].lineFactor == 1.2)
        #expect(paragraphs[2].left == 10)
        #expect(paragraphs[2].firstLine == 20)
        #expect(paragraphs[3].alignment == .center)
        #expect(paragraphs[3].lineFactor == 1.2)

        // Lề theo w:pgMar, làm tròn tới 0,1 mm: 1699 twips → 30,0 mm; 1138 → 20,1 mm; 567 → 10,0 mm.
        #expect(abs(Self.mm(body.margins.left) - 30.0) < 0.001)
        #expect(abs(Self.mm(body.margins.right) - 20.1) < 0.001)
        #expect(abs(Self.mm(body.margins.top) - 20.1) < 0.001)
        #expect(abs(Self.mm(body.margins.bottom) - 10.0) < 0.001)
    }

    @Test func keepsTheIndentWrittenAsARunOfSpaces() throws {
        // Mẫu thụt đầu dòng bằng một run chỉ có dấu cách; bộ đọc XML bỏ nút trắng sẽ làm mất chỗ thụt.
        let body = try DocxBody(docx: Self.fixture("dat_o"))
        let paragraphs = body.sheets.flatMap(Self.paragraphs).map(Self.plain)
        #expect(paragraphs.contains("    Diện tích quản lý: 250,5 m²"))
        #expect(paragraphs.contains { $0.hasPrefix("        Tôi/chúng tôi xin cam đoan") })
        let document = try #require(PDFDocument(data: try DocxRenderer.pdf(docx: Self.fixture("dat_o")).data))
        let indented = try #require(Self.bounds(of: "Diện tích quản lý", in: document, page: 0).first)
        // Bốn dấu cách cỡ 11 pt của Times New Roman rộng 11 pt; câu cam đoan thụt tám dấu cách, 22 pt.
        #expect(abs(indented.minX - (body.margins.left + 11)) < 1)
        let pledge = try #require(Self.bounds(of: "Tôi/chúng tôi xin cam đoan", in: document, page: 0).first)
        #expect(abs(pledge.minX - (body.margins.left + 22)) < 1)
        // Các dòng không thụt bắt đầu sát lề trái.
        let plain = try #require(Self.bounds(of: "2. Thửa đất đăng ký", in: document, page: 0).first)
        #expect(abs(plain.minX - body.margins.left) < 1)
    }

    @Test func missingSectionFallsBackTo20mmMargins() throws {
        let body = try DocxBody(docx: Self.document("<w:p><w:r><w:t>Không ghi lề</w:t></w:r></w:p>"))
        for margin in [body.margins.top, body.margins.right, body.margins.bottom, body.margins.left] {
            #expect(abs(Self.mm(margin) - 20) < 0.001)
        }
        let pdf = try DocxRenderer.pdf(docx: Self.document("<w:p><w:r><w:t>Không ghi lề</w:t></w:r></w:p>"))
        let document = try #require(PDFDocument(data: pdf.data))
        let line = try #require(Self.bounds(of: "Không ghi lề", in: document, page: 0).first)
        #expect(abs(Self.mm(line.minX) - 20) < 0.3)
        #expect(Self.mm(line.minY) >= 20)
        #expect(Self.mm(line.minY) < 21.5)
    }

    @Test func pageBreaksSplitTheBodyIntoSheets() throws {
        let docx = try Self.document("""
        <w:p><w:r><w:t>Một</w:t></w:r></w:p>\
        <w:p><w:r><w:br w:type="page"/></w:r></w:p>\
        <w:p><w:r><w:t>Hai</w:t><w:br w:type="page"/><w:t>Ba</w:t></w:r></w:p>\
        <w:p><w:pPr><w:pageBreakBefore/></w:pPr><w:r><w:t>Bốn</w:t></w:r></w:p>\
        <w:p><w:pPr><w:pageBreakBefore w:val="0"/></w:pPr><w:r><w:t>Năm</w:t></w:r></w:p>\
        <w:p><w:r><w:br w:type="page"/></w:r></w:p>
        """)
        let body = try DocxBody(docx: docx)
        // Phần trống trước chỗ ngắt không vẽ dòng nào ở tờ cũ; phần sau chỗ ngắt mở tờ mới kể cả khi trống.
        #expect(body.sheets.map { Self.paragraphs($0).map(Self.plain) } == [["Một"], ["", "Hai"], ["Ba"], ["Bốn", "Năm"], [""]])
        let pdf = try DocxRenderer.pdf(docx: docx)
        #expect(pdf.sheetPageCounts == [1, 1, 1, 1, 1])
        #expect(pdf.pageCount == 5)
        let document = try #require(PDFDocument(data: pdf.data))
        #expect((0..<5).map { Self.text(document, page: $0) } == ["Một", "Hai", "Ba", "Bốn Năm", ""])
    }

    @Test func tablesAreRuledOnlyWithTheGridStyleOrBorders() throws {
        func table(_ properties: String, grid: String = "", cells: String) -> String {
            "<w:tbl><w:tblPr>\(properties)</w:tblPr>\(grid)<w:tr>\(cells)</w:tr></w:tbl>"
        }
        let cell = "<w:tc><w:p><w:r><w:t>ô</w:t></w:r></w:p></w:tc>"
        let nested = "<w:tc><w:tcPr><w:gridSpan w:val=\"2\"/></w:tcPr><w:p><w:r><w:t>ngoài</w:t></w:r></w:p>"
            + table("<w:tblStyle w:val=\"TableGrid\"/>", cells: cell) + "</w:tc>"
        let body = try DocxBody(docx: Self.document(
            table("<w:tblStyle w:val=\"TableGrid\"/>", cells: cell + cell)
                + table("<w:tblBorders><w:top w:val=\"nil\"/><w:left w:val=\"single\"/></w:tblBorders>", cells: cell)
                + table("<w:tblBorders><w:top w:val=\"nil\"/><w:left w:val=\"none\"/></w:tblBorders>", cells: cell)
                + table("<w:tblStyle w:val=\"Khac\"/><w:tblLayout w:type=\"fixed\"/>",
                        grid: "<w:tblGrid><w:gridCol w:w=\"1000\"/><w:gridCol w:w=\"3000\"/></w:tblGrid>", cells: nested)
                + table("<w:tblLayout w:type=\"autofit\"/>",
                        grid: "<w:tblGrid><w:gridCol w:w=\"1000\"/><w:gridCol w:w=\"3000\"/></w:tblGrid>", cells: cell)))
        let tables = Self.tables(body.sheets[0])
        #expect(tables.map(\.grid) == [true, true, false, false, false])
        try #require(tables.count == 5 && tables.allSatisfy { $0.rows.count == 1 && !$0.rows[0].isEmpty })
        #expect(tables.map(\.fixedColumns) == [nil, nil, nil, [1000, 3000], nil])
        #expect(tables[0].rows.map { $0.map(\.span) } == [[1, 1]])
        #expect(tables[3].rows.map { $0.map(\.span) } == [[2]])
        // Trong bảng kẻ ô đoạn mặc định sau 0 pt; trong bảng không kẻ vẫn sau 10 pt như ngoài bảng.
        #expect(Self.paragraphs(tables[0].rows[0][0].blocks).map(\.after) == [0])
        #expect(Self.paragraphs(tables[2].rows[0][0].blocks).map(\.after) == [10])
        // Bảng lồng trong ô được đọc như một khối của ô.
        let inner = Self.tables(tables[3].rows[0][0].blocks)
        #expect(inner.map(\.grid) == [true])
        #expect(Self.paragraphs(tables[3].rows[0][0].blocks).map(Self.plain) == ["ngoài", "ô"])

        // Cột cố định chia theo tỷ lệ lưới: 1 : 3.
        let setter = DocxTableSetter(tables[3], fonts: DocxFonts())
        #expect(setter.columnWidths(400) == [100, 300])
        // Bản dựng: bảng lồng kẻ ô nằm trọn trong ô ngoài (không kẻ).
        let rows = setter.rows(x: 0, y: 0, width: 400)
        let frames = rows.flatMap(\.marks).compactMap { mark -> CGRect? in
            if case .frame(let rect) = mark { return rect }
            return nil
        }
        #expect(frames.count == 1)
        #expect(frames.allSatisfy { $0.minX > DocxLayout.cellPadding - 0.001 && $0.maxX < 400 - DocxLayout.cellPadding + 0.001 })
    }

    // MARK: Luật dàn đoạn

    @Test func paragraphSpacingAndLineHeightFollowTheStyleSheet() throws {
        let body = try DocxBody(docx: Self.document("""
        <w:p><w:r><w:t>Một</w:t></w:r></w:p>\
        <w:p><w:pPr><w:spacing w:before="340" w:after="0"/></w:pPr><w:r><w:rPr><w:sz w:val="32"/></w:rPr><w:t>Hai</w:t></w:r></w:p>\
        <w:p/>\
        <w:p><w:pPr><w:spacing w:before="100" w:line="480"/></w:pPr><w:r><w:rPr><w:sz w:val="16"/></w:rPr><w:t>Bốn</w:t><w:br/>\
        <w:t>Năm</w:t></w:r></w:p>
        """))
        let flow = DocxFlow(body.sheets[0], fonts: DocxFonts())
        let open = flow.layout(x: 0, y: 0, width: 400, closed: false)
        // Dòng cao hệ số × cỡ chữ lớn nhất trên dòng, không thấp hơn dòng chữ 11 pt: 13,2 – 19,2 – 13,2 (đoạn trống) – 2 × 22.
        let heights: [CGFloat] = [13.2, 19.2, 13.2, 44]
        // Lề hai đoạn liền nhau gộp lấy cái lớn hơn: max(10, 17) = 17; max(0, 0) = 0; max(10, 5) = 10.
        let tops: [CGFloat] = [0, 13.2 + 17, 13.2 + 17 + 19.2, 13.2 + 17 + 19.2 + 13.2 + 10]
        #expect(open.fragments.count == 4)
        for (fragment, expected) in zip(open.fragments, zip(tops, heights)) {
            #expect(abs(fragment.top - expected.0) < 0.001)
            #expect(abs(fragment.height - expected.1) < 0.001)
        }
        // Cuối tờ bỏ lề dưới của đoạn cuối; trong ô bảng thì lề đó nằm trong ô.
        #expect(abs(open.height - (tops[3] + 44)) < 0.001)
        #expect(abs(flow.layout(x: 0, y: 0, width: 400, closed: true).height - (tops[3] + 44 + 10)) < 0.001)
    }

    @Test func lineBreaksInsideAParagraphEachEndALine() throws {
        func height(_ run: String) throws -> CGFloat {
            let body = try DocxBody(docx: Self.document("<w:p><w:r>\(run)</w:r></w:p>"))
            let laid = DocxFlow(body.sheets[0], fonts: DocxFonts()).layout(x: 0, y: 0, width: 400, closed: false)
            #expect(laid.fragments.count == 1)
            return laid.height / 13.2
        }
        // Hai dấu xuống dòng liền nhau để lại một dòng trống; dấu xuống dòng cuối đoạn không thêm dòng (như `pre-wrap`).
        #expect(abs(try height("<w:t>a</w:t><w:br/><w:br/><w:t>b</w:t>") - 3) < 0.001)
        #expect(abs(try height("<w:t>a</w:t><w:br/>") - 1) < 0.001)
        #expect(abs(try height("<w:br/><w:t>b</w:t>") - 2) < 0.001)
        #expect(abs(try height("<w:br/>") - 1) < 0.001)
        #expect(abs(try height("") - 1) < 0.001)
        // Dòng chỉ có dấu xuống dòng cao theo cỡ chữ của run chứa dấu đó: 22 pt × 1,2 = hai dòng thường.
        #expect(abs(try height("<w:rPr><w:sz w:val=\"44\"/></w:rPr><w:br/><w:br/>") - 4) < 0.001)
    }

    @Test func textIsAlignedIndentedAndJustifiedWithinItsColumn() throws {
        let words = Array(repeating: "một hai ba bốn năm sáu bảy tám chín mười", count: 6).joined(separator: " ")
        func lines(_ properties: String, width: CGFloat = 300) throws -> [(x: CGFloat, width: CGFloat)] {
            let body = try DocxBody(docx: Self.document("<w:p><w:pPr>\(properties)</w:pPr><w:r><w:t>\(words)</w:t></w:r></w:p>"))
            let fragments = DocxFlow(body.sheets[0], fonts: DocxFonts()).layout(x: 0, y: 0, width: width, closed: false).fragments
            return fragments.flatMap(\.marks).compactMap { mark -> (x: CGFloat, width: CGFloat)? in
                guard case .text(let line, let origin) = mark else { return nil }
                let shown = CTLineGetTypographicBounds(line, nil, nil, nil) - CTLineGetTrailingWhitespaceWidth(line)
                return (origin.x, CGFloat(shown))
            }
        }
        let left = try lines("")
        #expect(left.count > 3)
        #expect(left.allSatisfy { $0.x == 0 && $0.width <= 300 })
        #expect(left.dropLast().allSatisfy { $0.width > 240 })

        let centered = try lines("<w:jc w:val=\"center\"/>")
        #expect(centered.allSatisfy { abs($0.x + $0.width / 2 - 150) < 0.001 })
        let right = try lines("<w:jc w:val=\"right\"/>")
        #expect(right.allSatisfy { abs($0.x + $0.width - 300) < 0.001 })

        // Căn đều: mọi dòng trừ dòng cuối giãn trọn bề rộng cột; dòng cuối để tự nhiên.
        let justified = try lines("<w:jc w:val=\"both\"/>")
        #expect(justified.count == left.count)
        #expect(justified.dropLast().allSatisfy { abs($0.width - 300) < 0.5 && $0.x == 0 })
        #expect((justified.last?.width ?? 300) < 299)

        // Thụt trái 36 pt, dòng đầu thụt thêm 18 pt; thụt treo thì dòng đầu lùi ra.
        let indented = try lines("<w:ind w:left=\"720\" w:firstLine=\"360\"/>")
        #expect(indented.first?.x == 54)
        #expect(indented.dropFirst().allSatisfy { $0.x == 36 && $0.width <= 264 })
        let hanging = try lines("<w:ind w:left=\"720\" w:hanging=\"360\"/>")
        #expect(hanging.first?.x == 18)
        #expect(hanging.dropFirst().allSatisfy { $0.x == 36 })
    }

    @Test func picturesSitOnTheLineAtTheSizeWrittenInTheFile() throws {
        func drawing(_ id: String, _ width: Int, _ height: Int) -> String {
            "<w:r><w:drawing><wp:inline><wp:extent cx=\"\(width)\" cy=\"\(height)\"/><a:graphic><a:graphicData><a:blip r:embed=\"\(id)\"/>"
                + "</a:graphicData></a:graphic></wp:inline></w:drawing></w:r>"
        }
        // 1 pt = 12 700 EMU: ảnh 100 × 40 pt giữa hai chữ; ảnh trỏ tới quan hệ không có thì bỏ qua.
        let body = try DocxBody(docx: Self.document(
            "<w:p><w:r><w:t>Trước</w:t></w:r>\(drawing("rId7", 1_270_000, 508_000))\(drawing("rId99", 127_000, 127_000))"
                + "<w:r><w:t>sau</w:t></w:r></w:p><w:p><w:r><w:t>Dòng dưới</w:t></w:r></w:p>"))
        #expect(Self.paragraphs(body.sheets[0]).map(Self.plain) == ["Trước\u{FFFC}sau", "Dòng dưới"])
        let fragments = DocxFlow(body.sheets[0], fonts: DocxFonts()).layout(x: 0, y: 0, width: 400, closed: false).fragments
        try #require(fragments.count == 2)
        let placed = Self.pictures(fragments[0].marks)
        #expect(placed.count == 1)
        let picture = try #require(placed.first)
        #expect(abs(picture.width - 100) < 0.001)
        #expect(abs(picture.height - 40) < 0.001)
        // Dòng cao bằng ảnh, đáy ảnh trùng đáy dòng; ảnh đứng ngay sau chữ "Trước".
        #expect(abs(fragments[0].height - 40) < 0.001)
        #expect(abs(picture.maxY - fragments[0].bottom) < 0.001)
        #expect(picture.minX > 20)
        #expect(picture.minX < 35)
        #expect(abs(fragments[1].top - 50) < 0.001)

        // Bản dựng không có ký tự giữ chỗ của ảnh trong lớp chữ.
        let pdf = try DocxRenderer.pdf(docx: Self.document("<w:p><w:r><w:t>Trước</w:t></w:r>\(drawing("rId7", 1_270_000, 508_000))</w:p>"))
        let document = try #require(PDFDocument(data: pdf.data))
        #expect(Self.text(document, page: 0) == "Trước")
    }

    @Test func defaultSizeAndSpacingComeFromTheStyleSheet() throws {
        func body(styles: String?) throws -> DocxBody {
            var archive = try DocxArchive(data: Self.document("<w:p><w:r><w:t>Một</w:t></w:r></w:p>"
                + "<w:tbl><w:tblPr><w:tblStyle w:val=\"TableGrid\"/></w:tblPr><w:tr><w:tc><w:p><w:r><w:t>ô</w:t></w:r></w:p></w:tc></w:tr></w:tbl>"))
            archive["word/styles.xml"] = styles.map { Data($0.utf8) }
            return try DocxBody(docx: archive.data())
        }
        let w = "xmlns:w=\"http://schemas.openxmlformats.org/wordprocessingml/2006/main\""
        // Như mẫu theo thể thức: mặc định tài liệu 12 pt, kiểu Normal 13 pt, dòng đơn, sau 6 pt; Table Grid sau 0, 1,5 dòng.
        let standard = try body(styles: """
            <w:styles \(w)><w:docDefaults><w:rPrDefault><w:rPr><w:sz w:val="24"/></w:rPr></w:rPrDefault>\
            <w:pPrDefault><w:pPr><w:spacing w:after="160" w:line="259" w:lineRule="auto"/></w:pPr></w:pPrDefault></w:docDefaults>\
            <w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:pPr><w:spacing w:after="120" w:line="240" \
            w:lineRule="auto"/></w:pPr><w:rPr><w:sz w:val="26"/></w:rPr></w:style>\
            <w:style w:type="table" w:styleId="TableGrid"><w:pPr><w:spacing w:after="0" w:line="360" w:lineRule="auto"/></w:pPr>\
            </w:style></w:styles>
            """)
        #expect(standard.defaults == DocxBody.Defaults(size: 13, paragraph: .init(before: 0, after: 6, factor: 1),
                                                       grid: .init(before: 0, after: 0, factor: 1.5)))
        let outside = try #require(Self.paragraphs(standard.sheets[0]).first)
        #expect(outside.baseSize == 13 && outside.after == 6 && outside.lineFactor == DocxBody.minimumLineFactor)
        let inside = try #require(Self.paragraphs(standard.sheets[0]).last)
        #expect(inside.baseSize == 13 && inside.after == 0 && inside.lineFactor == 1.5)
        // Chữ không ghi cỡ dựng theo cỡ mặc định: dòng cao 1,2 × 13 pt, không phải 1,2 × 11 pt.
        let laid = DocxFlow([.paragraph(outside)], fonts: DocxFonts()).layout(x: 0, y: 0, width: 400, closed: false)
        #expect(abs(laid.height - 15.6) < 0.001)

        // Chỉ có mặc định tài liệu thì theo đó; styles.xml không ghi gì thì như Word: 10 pt, dòng đơn, không cách đoạn.
        let documentOnly = try body(styles: "<w:styles \(w)><w:docDefaults><w:rPrDefault><w:rPr><w:sz w:val=\"28\"/></w:rPr>"
            + "</w:rPrDefault></w:docDefaults></w:styles>")
        #expect(documentOnly.defaults.size == 14)
        #expect(try body(styles: "<w:styles \(w)/>").defaults
            == DocxBody.Defaults(size: 10, paragraph: .init(before: 0, after: 0, factor: 1), grid: .init(before: 0, after: 0, factor: 1)))
        // Không có styles.xml hay XML hỏng: như CSS của bản in cũ; mẫu cũ (fixture của bản Python) cũng ra đúng các số đó.
        #expect(try body(styles: nil).defaults == .printSheet)
        #expect(try body(styles: "<w:styles").defaults == .printSheet)
        #expect(try DocxBody(docx: Self.fixture("nnN_ky")).defaults == .printSheet)
    }

    private static func bars(_ marks: [DocxMark]) -> [CGRect] {
        marks.compactMap { mark in
            if case .bar(let rect) = mark { return rect }
            return nil
        }
    }

    private static func textLines(_ marks: [DocxMark]) -> [(line: CTLine, origin: CGPoint)] {
        marks.compactMap { mark in
            if case .text(let line, let origin) = mark { return (line, origin) }
            return nil
        }
    }

    private static func shown(_ line: CTLine) -> CGFloat {
        CGFloat(CTLineGetTypographicBounds(line, nil, nil, nil) - CTLineGetTrailingWhitespaceWidth(line))
    }

    @Test func rightIndentNarrowsTheLineAndABottomBorderIsARuleUnderTheParagraph() throws {
        let body = try DocxBody(docx: Self.document("""
            <w:p><w:pPr><w:pBdr><w:bottom w:val="single" w:sz="6" w:space="1"/></w:pBdr><w:ind w:left="1440" w:right="2880"/>\
            <w:jc w:val="center"/></w:pPr><w:r><w:t>Độc lập</w:t></w:r></w:p>\
            <w:p><w:pPr><w:pBdr><w:bottom w:val="nil"/></w:pBdr></w:pPr><w:r><w:t>Không kẻ</w:t></w:r></w:p>
            """))
        let paragraphs = Self.paragraphs(body.sheets[0])
        #expect(paragraphs[0].left == 72 && paragraphs[0].right == 144)
        #expect(paragraphs[0].bottomRule == DocxBody.Rule(width: 0.75, space: 1))
        #expect(paragraphs[1].bottomRule == nil)
        let fragments = DocxFlow(body.sheets[0], fonts: DocxFonts()).layout(x: 0, y: 0, width: 400, closed: false).fragments
        // Nét chạy từ chỗ thụt trái tới chỗ thụt phải, cách đáy dòng chữ 1 pt; đoạn cao thêm khoảng cách cộng bề dày nét và
        // nét đi cùng mảnh với dòng chữ, không tách sang trang khác.
        let bars = Self.bars(fragments[0].marks)
        try #require(bars.count == 1)
        #expect(abs(bars[0].minX - 72) < 0.001 && abs(bars[0].maxX - 256) < 0.001)
        #expect(abs(bars[0].minY - (13.2 + 1)) < 0.001 && abs(bars[0].height - 0.75) < 0.001)
        #expect(abs(fragments[0].height - (13.2 + 1.75)) < 0.001)
        #expect(Self.bars(fragments[1].marks).isEmpty)
        // Chữ canh giữa khoảng giữa hai chỗ thụt.
        let motto = try #require(Self.textLines(fragments[0].marks).first)
        #expect(abs(motto.origin.x + Self.shown(motto.line) / 2 - (72 + 256) / 2) < 0.01)

        // Dòng dài xuống dòng trước chỗ thụt phải.
        let words = Array(repeating: "một hai ba", count: 20).joined(separator: " ")
        let long = try DocxBody(docx: Self.document("<w:p><w:pPr><w:ind w:right=\"2880\"/></w:pPr><w:r><w:t>\(words)</w:t></w:r></w:p>"))
        let lines = Self.textLines(DocxFlow(long.sheets[0], fonts: DocxFonts()).layout(x: 0, y: 0, width: 400, closed: false)
            .fragments.flatMap(\.marks))
        #expect(lines.count > 2)
        #expect(lines.allSatisfy { $0.origin.x == 0 && Self.shown($0.line) <= 256 })
        #expect(lines.dropLast().allSatisfy { Self.shown($0.line) > 200 })
    }

    @Test func justifiedLinesWidenOnlyTheSpacesLikeWord() throws {
        // Dòng thiếu nhiều (ô chấm dài bị đẩy xuống dòng sau): chỉ dấu cách giãn ra, chữ cái giữ nguyên khoảng cách.
        let text = "b) Giấy tờ nhân thân/pháp nhân (3): CCCD " + String(repeating: "…", count: 20) + "."
        let body = try DocxBody(docx: Self.document(
            "<w:p><w:pPr><w:jc w:val=\"both\"/></w:pPr><w:r><w:rPr><w:sz w:val=\"26\"/></w:rPr><w:t>\(text)</w:t></w:r></w:p>"))
        let paragraph = try #require(Self.paragraphs(body.sheets[0]).first)
        let lines = Self.textLines(DocxParagraphSetter(paragraph, fonts: DocxFonts()).lines(x: 0, y: 0, width: 400).flatMap(\.marks))
        try #require(lines.count == 2)
        #expect(abs(Self.shown(lines[0].line) - 400) < 0.5)
        #expect(Self.shown(lines[1].line) < 300)
        // Đo từ chữ cái thứ hai: vị trí con trỏ ở đầu từ nằm trước khoảng giãn của dấu cách đứng trước nó.
        let font = DocxFonts().font(size: 13)
        func width(_ text: String) -> Double {
            CTLineGetTypographicBounds(CTLineCreateWithAttributedString(NSAttributedString(
                string: text, attributes: [NSAttributedString.Key(kCTFontAttributeName as String): font])), nil, nil, nil)
        }
        for word in ["Giấy", "thân/pháp", "CCCD"] {
            let range = (text as NSString).range(of: word)
            let spread = CTLineGetOffsetForStringIndex(lines[0].line, NSMaxRange(range), nil)
                - CTLineGetOffsetForStringIndex(lines[0].line, range.location + 1, nil)
            #expect(abs(Double(spread) - (width(word) - width(String(word.prefix(1))))) < 0.01, "\(word)")
        }
        // Dòng chỉ một từ không có dấu cách để giãn: để nguyên, không kéo giãn chữ cái.
        let single = try DocxBody(docx: Self.document("<w:p><w:pPr><w:jc w:val=\"both\"/></w:pPr><w:r><w:t>"
            + String(repeating: "…", count: 60) + " cuối</w:t></w:r></w:p>"))
        let first = try #require(Self.textLines(DocxFlow(single.sheets[0], fonts: DocxFonts())
            .layout(x: 0, y: 0, width: 400, closed: false).fragments.flatMap(\.marks)).first)
        #expect(Self.shown(first.line) < 400)
    }

    @Test func cellsCanBeCentredOrBottomAlignedInTheirRow() throws {
        func cell(_ align: String?, _ text: String) -> String {
            let property = align.map { "<w:tcPr><w:vAlign w:val=\"\($0)\"/></w:tcPr>" } ?? ""
            return "<w:tc>\(property)<w:p><w:r><w:t>\(text)</w:t></w:r></w:p></w:tc>"
        }
        // Ô đầu cao bốn dòng; ba ô sau một dòng: trên (mặc định), giữa, dưới.
        let body = try DocxBody(docx: Self.document("<w:tbl><w:tblPr><w:tblStyle w:val=\"TableGrid\"/></w:tblPr><w:tr>"
            + "<w:tc><w:p><w:r><w:t>a</w:t><w:br/><w:t>b</w:t><w:br/><w:t>c</w:t><w:br/><w:t>d</w:t></w:r></w:p></w:tc>"
            + cell(nil, "trên") + cell("center", "giữa") + cell("bottom", "dưới") + "</w:tr></w:tbl>"))
        let table = try #require(Self.tables(body.sheets[0]).first)
        #expect(table.rows[0].map(\.vertical) == [.top, .top, .center, .bottom])
        let row = try #require(DocxTableSetter(table, fonts: DocxFonts()).rows(x: 0, y: 0, width: 400).first)
        // Mỗi dòng cao 13,2 pt; hàng cao 4 dòng cộng nét kẻ. Đường chân dòng của một ô một dòng ở dòng 1, giữa hàng, dòng 4.
        #expect(abs(row.height - (13.2 * 4 + 0.5)) < 0.001)
        let baselines = Self.textLines(row.marks).map(\.origin.y)
        try #require(baselines.count == 7)
        let first = baselines[0]
        #expect(abs(baselines[4] - first) < 0.001)
        #expect(abs(baselines[5] - (first + 13.2 * 1.5)) < 0.001)
        #expect(abs(baselines[6] - (first + 13.2 * 3)) < 0.001)
    }

    // MARK: Đơn theo thể thức hành chính

    @Test(arguments: LandFormTemplate.allCases)
    func everyLineWithABlankFitsOnOneLine(template: LandFormTemplate) throws {
        // Người dùng bên ba-nin (dòng Điện thoại + Hộp thư tràn sang dòng hai): "thu gọn 1 line thôi". Đơn bỏ trống mọi ô và đơn
        // đã điền (hộp thư vẫn trống): mỗi đoạn có ô chấm dàn được trong một dòng của vùng chữ, chừa 8 pt cho phông khác.
        for (form, least) in [(LandFormSample.blank(template), template.hasParcelTable ? 6 : 13), (LandFormSample.form(template), 1)] {
            let body = try DocxBody(docx: try LandFormDocx.fill(form))
            let width = DocxRenderer.textArea(body.margins).width - 8
            let blanks = Self.paragraphs(try #require(body.sheets.first)).filter { Self.plain($0).contains("…") }
            #expect(blanks.count >= least)
            for paragraph in blanks {
                let lines = DocxParagraphSetter(paragraph, fonts: DocxFonts()).lines(x: 0, y: 0, width: width)
                let shown = lines.filter { !Self.textLines($0.marks).isEmpty }
                // Khối ký (địa danh bỏ trống) có bốn dòng vì xuống dòng cứng; các đoạn khác đúng một dòng.
                let expected = Self.plain(paragraph).components(separatedBy: "\n").count
                #expect(shown.count == expected, "\(Self.plain(paragraph))")
            }
        }
    }

    @Test(arguments: LandFormTemplate.allCases)
    func aLongMailboxMovesToItsOwnLineInsteadOfStretchingTheContactLine(template: LandFormTemplate) throws {
        // Người dùng 12/11/2026, đơn có hộp thư: "thừa cách kìa". Dòng "d)" căn đều, hộp thư dài không ngắt được rớt xuống
        // dòng dưới một mình và dòng trên giãn chữ cho đủ bề rộng.
        func contactLine(phone: String, email: String) throws -> (DocxBody.Paragraph, [DocxParagraphSetter.Line]) {
            var form = LandFormSample.form(template)
            form.phone = phone
            form.email = email
            let body = try DocxBody(docx: try LandFormDocx.fill(form))
            let sheet = try #require(body.sheets.first)
            let paragraph = try #require(Self.paragraphs(sheet).first { Self.plain($0).hasPrefix("d) Điện thoại liên hệ") })
            let lines = DocxParagraphSetter(paragraph, fonts: DocxFonts())
                .lines(x: 0, y: 0, width: DocxRenderer.textArea(body.margins).width)
            return (paragraph, lines.filter { !Self.textLines($0.marks).isEmpty })
        }

        let mailbox = "steph30forwork@gmail.com"
        for phone in ["", "0912 345 678"] {
            let (paragraph, lines) = try contactLine(phone: phone, email: mailbox)
            // Nhãn hộp thư xuống dòng cùng hộp thư; đoạn canh trái nên không dòng nào bị giãn.
            let rows = Self.plain(paragraph).components(separatedBy: "\n")
            #expect(rows.count == 2)
            #expect(rows.first?.hasPrefix("d) Điện thoại liên hệ (nếu có): ") == true)
            #expect(rows.last == "Hộp thư điện tử (nếu có): \(mailbox)")
            #expect(paragraph.alignment == .left)
            #expect(lines.count == 2)
        }

        // Vừa một dòng thì để như mẫu: căn đều, một dòng.
        let (paragraph, lines) = try contactLine(phone: "", email: "a@b.vn")
        #expect(!Self.plain(paragraph).contains("\n"))
        #expect(paragraph.alignment == .justified)
        #expect(lines.count == 1)
    }

    @Test(arguments: LandFormTemplate.allCases)
    func signedFormFitsOneA4PageAtFullSizeInTheAdministrativeFormat(template: LandFormTemplate) throws {
        let images = try LandFormSample.images()
        let docx = try LandFormDocx.fill(LandFormSample.form(template), signature: images.signature, cards: images.cards)
        let body = try DocxBody(docx: docx)
        // Lề trên 20, phải 15, dưới 20, trái 30 mm; chữ mặc định 13 pt.
        #expect([body.margins.top, body.margins.right, body.margins.bottom, body.margins.left].map { (Self.mm($0) * 10).rounded() / 10 }
                == [20, 15, 20, 30])
        #expect(body.defaults.size == 13)
        #expect(Self.style(of: "CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM", in: body) == DocxBody.Style(bold: true, size: 13))
        #expect(Self.style(of: "Độc lập - Tự do - Hạnh phúc", in: body) == DocxBody.Style(bold: true, size: 14))
        #expect(Self.style(of: "ĐƠN ĐĂNG KÝ ĐẤT ĐAI", in: body) == DocxBody.Style(bold: true, size: 14))
        #expect(Self.style(of: "a) Họ và tên (2): ", in: body) == DocxBody.Style())
        #expect(Self.style(of: "NGUYỄN VĂN MẪU", in: body) == DocxBody.Style())
        #expect(Self.style(of: "Kính gửi: ", in: body) == DocxBody.Style())
        #expect(Self.style(of: "Ủy ban nhân dân xã Cẩm Lý", in: body) == DocxBody.Style(bold: true))
        #expect(Self.style(of: ", ngày ", in: body) == DocxBody.Style(italic: true))
        #expect(Self.style(of: "Nguyễn Văn Mẫu", in: body) == DocxBody.Style(bold: true))

        // Trang đơn có chữ ký vừa một trang mà không thu nhỏ (chữ in đúng cỡ); Danh sách các thửa đất và trang căn cước
        // mỗi thứ một trang.
        let plan = DocxRenderer.plan(body)
        #expect(plan.sheets.map(\.count) == (template.hasParcelTable ? [1, 1, 1] : [1, 1]))
        #expect(plan.sheets.joined().allSatisfy { $0.scale == 1 })
        let page = try #require(plan.sheets.first?.first)

        // Nét kẻ duy nhất của trang đơn là nét dưới tiêu ngữ: dài bằng dòng chữ cộng chừng 1 pt mỗi bên, giữa vùng chữ.
        let area = DocxRenderer.textArea(body.margins)
        let bars = Self.bars(page.fragments.flatMap(\.marks))
        try #require(bars.count == 1)
        let motto = CTLineGetTypographicBounds(CTLineCreateWithAttributedString(NSAttributedString(
            string: "Độc lập - Tự do - Hạnh phúc",
            attributes: [NSAttributedString.Key(kCTFontAttributeName as String): DocxFonts().font(size: 14, bold: true)])), nil, nil, nil)
        #expect(Double(bars[0].width) >= motto && Double(bars[0].width) <= motto + 4)
        #expect(abs(bars[0].midX - area.width / 2) < 0.5)

        // Trên giấy: nét kẻ là một dải mực riêng, tách khỏi dòng chữ (không chạm dấu nặng của "Độc", "lập", "Tự", "Hạnh").
        let pdf = try DocxRenderer.pdf(docx: docx)
        let bitmap = try Bitmap(pdf.data, page: 0)
        let ruleTop = body.margins.top + bars[0].minY
        let band = try #require(bitmap.bands().first { $0.minY <= ruleTop + 0.75 && $0.maxY >= ruleTop })
        #expect(band.height < 2)
        #expect(abs(band.width - bars[0].width) < 1.5)

        // Nội dung lùi đầu dòng 1 cm; câu cam đoan lùi cả đoạn 1 cm nên cả hai dòng thẳng mép trái với "a)", dòng đầu căn đều
        // chạm lề phải; khối ký giữa cột phải (60 % vùng chữ).
        let document = try #require(PDFDocument(data: pdf.data))
        let item = try #require(Self.bounds(of: "a) Họ và tên (2):", in: document, page: 0).first)
        #expect(abs(item.minX - (body.margins.left + 28.35)) < 1)
        let first = try #require(document.page(at: 0))
        for needle in ["xin cam đoan", "trước pháp luật"] {
            let found = try #require(document.findString(needle, withOptions: []).first { $0.pages.contains(first) })
            found.extendForLineBoundaries()
            let line = found.bounds(for: first)
            #expect(line.width > 200, "\(needle)")
            #expect(abs(line.minX - (body.margins.left + 28.35)) < 1, "\(needle)")
        }
        let pledge = try #require(Self.bounds(of: "nếu sai tôi", in: document, page: 0).first)
        #expect(pledge.maxX > body.margins.left + area.width - 8)
        let signer = try #require(Self.bounds(of: "Người kê khai", in: document, page: 0).first)
        #expect(abs(signer.midX - (body.margins.left + area.width * 0.7)) < 1.5)
        let text = Self.text(document, page: 0)
        for line in ["a) Họ và tên (2): NGUYỄN VĂN MẪU.", "Kính gửi: Ủy ban nhân dân xã Cẩm Lý", "Cẩm Lý, ngày 11 tháng 11 năm 2026",
                     "Tôi/chúng tôi xin cam đoan nội dung kê khai trên đơn là đúng sự thật", "Nguyễn Văn Mẫu"] {
            #expect(text.contains(line), "\(line)")
        }
    }

    // MARK: Lỗi và luồng

    @Test func refusesWhatIsNotAReadableWordFile() throws {
        #expect(throws: DocxRenderError.unreadable) { _ = try DocxRenderer.pdf(docx: Data("không phải docx".utf8)) }
        #expect(throws: DocxRenderError.unreadable) { _ = try DocxRenderer.pdf(docx: Data()) }

        var missing = try DocxArchive(data: Self.fixture("dat_o"))
        missing["word/document.xml"] = nil
        let withoutBody = try missing.data()
        #expect(throws: DocxRenderError.unreadable) { _ = try DocxRenderer.pdf(docx: withoutBody) }

        let broken = try Self.variant(of: "dat_o") { String($0.prefix($0.count / 2)) }
        #expect(throws: DocxRenderError.unreadable) { _ = try DocxRenderer.pdf(docx: broken) }

        let foreign = try Self.variant(of: "dat_o") { _ in "<?xml version=\"1.0\"?><trang><than/></trang>" }
        #expect(throws: DocxRenderError.unreadable) { _ = try DocxRenderer.pdf(docx: foreign) }

        #expect(DocxRenderError.unreadable.errorDescription?.isEmpty == false)
    }

    @Test func oddStructuresAreRenderedOrSkippedButNeverFail() throws {
        func drawing(_ extent: String, _ id: String) -> String {
            "<w:r><w:drawing><wp:inline>\(extent)<a:graphic><a:graphicData><a:blip r:embed=\"\(id)\"/></a:graphicData></a:graphic>"
                + "</wp:inline></w:drawing></w:r>"
        }
        let docx = try Self.document(
            "<w:tbl></w:tbl><w:tbl><w:tr></w:tr></w:tbl><w:tbl><w:tr><w:tc></w:tc></w:tr></w:tbl>"
                + "<w:tbl><w:tblPr><w:tblStyle w:val=\"TableGrid\"/></w:tblPr><w:tr><w:tc><w:tcPr><w:gridSpan w:val=\"999\"/></w:tcPr>"
                + "<w:p><w:r><w:t>gộp</w:t></w:r></w:p></w:tc><w:tc><w:p/></w:tc></w:tr>"
                + "<w:tr><w:tc><w:p><w:r><w:t>một ô</w:t></w:r></w:p></w:tc></w:tr></w:tbl>"
                + "<w:p><w:pPr><w:ind w:left=\"20000\" w:hanging=\"900\"/><w:spacing w:before=\"-500\" w:after=\"x\" w:line=\"1\"/></w:pPr>"
                + "<w:r><w:rPr><w:sz w:val=\"99999\"/></w:rPr><w:t>to</w:t></w:r>"
                + "<w:r><w:rPr><w:sz w:val=\"-4\"/></w:rPr><w:tab/><w:tab/><w:t>thường</w:t></w:r></w:p>"
                + "<w:p>\(drawing("<wp:extent cx=\"99999999999\" cy=\"1\"/>", "rId7"))\(drawing("", "rId8"))"
                + drawing("<wp:extent cx=\"0\" cy=\"nan\"/>", "rId9") + "</w:p>"
                + "<w:p><w:hyperlink><w:r><w:t>trong liên kết</w:t></w:r></w:hyperlink><w:r><w:lastRenderedPageBreak/><w:sym/></w:r></w:p>"
                + "<w:sectPr><w:pgMar w:left=\"-5\" w:right=\"999999\" w:top=\"x\"/></w:sectPr>")
        let body = try DocxBody(docx: docx)
        // Lề âm về 0, lề quá lớn giữ trong một phần ba tờ, lề không đọc được thì 20 mm.
        #expect(body.margins.left == 0)
        #expect(abs(body.margins.right - Self.a4.width / 3) < 0.001)
        #expect(abs(Self.mm(body.margins.top) - 20) < 0.001)
        let styles = Self.paragraphs(body.sheets[0]).flatMap(\.pieces).compactMap { piece -> CGFloat?? in
            if case .text(_, let style) = piece { return style.size }
            return nil
        }
        #expect(styles.contains(1638))
        #expect(!styles.contains { ($0 ?? 1) <= 0 })

        let pdf = try DocxRenderer.pdf(docx: docx)
        #expect(pdf.pageCount >= 1)
        #expect(pdf.pageCount == pdf.sheetPageCounts.reduce(0, +))
        let document = try #require(PDFDocument(data: pdf.data))
        #expect(document.pageCount == pdf.pageCount)
        let text = (0..<pdf.pageCount).map { Self.text(document, page: $0) }.joined(separator: " ")
        #expect(text.contains("gộp"))
        #expect(text.contains("một ô"))
        #expect(text.contains("trong liên kết"))
    }

    @Test func emptyBodyStillGivesOneBlankPage() throws {
        let pdf = try DocxRenderer.pdf(docx: Self.document(""))
        #expect(pdf.pageCount == 1)
        #expect(pdf.sheetPageCounts == [1])
        let document = try #require(PDFDocument(data: pdf.data))
        #expect(document.pageCount == 1)
        #expect(Self.text(document, page: 0).isEmpty)
    }

    @Test func rendersOffTheMainThreadAndSeveralAtOnce() async throws {
        let names = ["dat_o", "dat_o_ky", "nn1_ky", "nnN_ky", "nnN", "nn1"]
        let expected = [[1], [1, 1], [1, 1], [1, 1, 1], [1, 1], [1]]
        let sources = try names.map(Self.fixture)
        let counts = try await withThrowingTaskGroup(of: (Int, [Int], Bool).self) { group in
            for (index, docx) in sources.enumerated() {
                group.addTask(priority: .background) {
                    let pdf = try DocxRenderer.pdf(docx: docx)
                    return (index, pdf.sheetPageCounts, pthread_main_np() != 0)
                }
            }
            var counts = [[Int]](repeating: [], count: sources.count)
            for try await (index, sheets, onMain) in group {
                counts[index] = sheets
                #expect(!onMain)
            }
            return counts
        }
        #expect(counts == expected)
    }

    // MARK: Kết xuất để xem bằng mắt

    /// Chạy với biến môi trường `DOCX_RENDER_OUT=<thư mục>` để ghi PDF và PNG (rộng 1000 px) của mọi fixture ra đó (so với
    /// ảnh tham chiếu do Chrome dựng), và của ba mẫu đơn đã điền (`mau_…`: đủ, có chữ ký, bỏ trống) kèm file Word để mở thử.
    @Test(.enabled(if: ProcessInfo.processInfo.environment["DOCX_RENDER_OUT"] != nil))
    func exportsEveryFixtureForReview() throws {
        let folder = URL(fileURLWithPath: try #require(ProcessInfo.processInfo.environment["DOCX_RENDER_OUT"]))
        try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
        var sources = try ["dat_o", "dat_o_ky", "nn1", "nn1_ky", "nnN", "nnN_ky"].map { ($0, try Self.fixture($0)) }
        let images = try LandFormSample.images()
        for template in LandFormTemplate.allCases {
            sources.append(("mau_\(template.rawValue)", try LandFormDocx.fill(LandFormSample.form(template))))
            sources.append(("mau_\(template.rawValue)_ky", try LandFormDocx.fill(LandFormSample.form(template),
                                                                                 signature: images.signature, cards: images.cards)))
            sources.append(("mau_\(template.rawValue)_trong", try LandFormDocx.fill(LandFormSample.blank(template))))
        }
        for (name, docx) in sources {
            if name.hasPrefix("mau_") { try docx.write(to: folder.appendingPathComponent("\(name).docx")) }
            let pdf = try DocxRenderer.pdf(docx: docx)
            try pdf.data.write(to: folder.appendingPathComponent("\(name).pdf"))
            let provider = try #require(CGDataProvider(data: pdf.data as CFData))
            let document = try #require(CGPDFDocument(provider))
            for number in 1...pdf.pageCount {
                let page = try #require(document.page(at: number))
                let box = page.getBoxRect(.mediaBox)
                let scale = 1000 / box.width
                let context = try #require(CGContext(data: nil, width: 1000, height: Int((box.height * scale).rounded()), bitsPerComponent: 8,
                                                     bytesPerRow: 0, space: CGColorSpaceCreateDeviceRGB(),
                                                     bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue))
                context.setFillColor(CGColor(gray: 1, alpha: 1))
                context.fill(CGRect(x: 0, y: 0, width: context.width, height: context.height))
                context.scaleBy(x: scale, y: scale)
                context.drawPDFPage(page)
                let image = try #require(context.makeImage())
                let file = folder.appendingPathComponent("\(name)-\(number).png")
                let destination = try #require(CGImageDestinationCreateWithURL(file as CFURL, "public.png" as CFString, 1, nil))
                CGImageDestinationAddImage(destination, image, nil)
                #expect(CGImageDestinationFinalize(destination))
            }
        }
    }
}
