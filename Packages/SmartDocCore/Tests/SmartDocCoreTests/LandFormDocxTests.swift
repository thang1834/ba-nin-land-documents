import AppKit
import CoreGraphics
import Foundation
import ImageIO
import Testing
@testable import SmartDocCore

/// Dữ liệu hư cấu đã dùng để dựng fixture bằng bản Python (Phụ lục C của hợp đồng), và các file fixture đó.
enum LandFormSample {
    static let fixtures = URL(fileURLWithPath: #filePath).deletingLastPathComponent().appendingPathComponent("Fixtures/LandForms")
    static let address = "Thôn An Đức, Xã Cẩm Lý, Tỉnh Bắc Ninh"

    static func form(_ template: LandFormTemplate) -> LandForm {
        var form = blank(template)
        form.fullName = "Nguyễn Văn Mẫu"
        form.idNumber = "001099000001"
        form.address = address
        form.phone = "0900000000"
        form.attachments = ["CCCD", "Giấy viết tay năm 1993", ""]
        form.recipient = "Ủy ban nhân dân xã Cẩm Lý"
        form.place = "Cẩm Lý"
        if template.hasParcelTable {
            form.parcels = (0..<5).map {
                LandParcel(number: "\(10 + $0)", sheet: "7", address: address, area: "30\($0),0", landUse: "LUC",
                           term: "50 năm", origin: "Nhà nước giao đất không thu tiền")
            }
        } else {
            form.parcel = LandParcel(number: "123", sheet: "45", address: address, area: "250,5", landUse: "ONT+CLN",
                                     term: "Lâu dài", origin: "Nhận chuyển nhượng")
            form.since = "1993"
        }
        return form
    }

    /// Đơn chưa gõ gì, ngày cố định 11/11/2026.
    static func blank(_ template: LandFormTemplate) -> LandForm {
        var form = LandForm(template: template)
        form.day = 11
        form.month = 11
        form.year = 2026
        return form
    }

    static func fixture(_ name: String) throws -> Data {
        try Data(contentsOf: fixtures.appendingPathComponent(name + ".docx"))
    }

    /// Chữ ký PNG 600 × 240 và hai mặt thẻ JPEG 1012 × 638, lấy từ chính fixture có chữ ký.
    static func images() throws -> (signature: Data, cards: [Data]) {
        let archive = try DocxArchive(data: try fixture("dat_o_ky"))
        let signature = try #require(archive["word/media/image1.png"])
        let front = try #require(archive["word/media/image2.jpg"])
        let back = try #require(archive["word/media/image3.jpg"])
        return (signature, [front, back])
    }

    static func image(width: Int, height: Int, type: String) throws -> Data {
        let context = try #require(CGContext(data: nil, width: width, height: height, bitsPerComponent: 8, bytesPerRow: 0,
                                             space: CGColorSpaceCreateDeviceRGB(),
                                             bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue))
        context.setFillColor(CGColor(red: 0.2, green: 0.3, blue: 0.4, alpha: 1))
        context.fill(CGRect(x: 0, y: 0, width: width, height: height))
        let image = try #require(context.makeImage())
        let data = NSMutableData()
        let destination = try #require(CGImageDestinationCreateWithData(data, type as CFString, 1, nil))
        CGImageDestinationAddImage(destination, image, nil)
        #expect(CGImageDestinationFinalize(destination))
        return data as Data
    }
}

/// Một nút của cây XML đọc bằng XMLParser. Cố ý không dùng XMLDocument như mã chính: XMLDocument giấu chữ chỉ gồm dấu cách
/// (chỗ thụt đầu dòng của mẫu), còn bộ đọc này thấy đúng những gì Word thấy.
final class LandFormNode {
    /// Tên có tiền tố ("w:p"); rỗng với nút chữ.
    let name: String
    let attributes: [String: String]
    var children: [LandFormNode] = []
    var characters = ""
    private(set) weak var parent: LandFormNode?

    init(name: String, attributes: [String: String] = [:], parent: LandFormNode? = nil) {
        self.name = name
        self.attributes = attributes
        self.parent = parent
    }

    var elements: [LandFormNode] { children.filter { !$0.name.isEmpty } }

    /// Không gian tên mà một tiền tố trỏ tới tại nút này; nil khi chưa được khai báo ở nút này hay nút bọc ngoài.
    func namespace(of prefix: String) -> String? {
        attributes["xmlns:" + prefix] ?? parent?.namespace(of: prefix)
    }

    var uri: String? { name.split(separator: ":").count == 2 ? namespace(of: String(name.split(separator: ":")[0])) : attributes["xmlns"] ?? parent?.uri }
    var localName: String { String(name.split(separator: ":").last ?? "") }

    private final class Builder: NSObject, XMLParserDelegate {
        var root: LandFormNode?
        var current: LandFormNode?

        func parser(_ parser: XMLParser, didStartElement elementName: String, namespaceURI: String?, qualifiedName: String?,
                    attributes: [String: String]) {
            let node = LandFormNode(name: elementName, attributes: attributes, parent: current)
            current?.children.append(node)
            if root == nil { root = node }
            current = node
        }

        func parser(_ parser: XMLParser, didEndElement elementName: String, namespaceURI: String?, qualifiedName: String?) {
            current = current?.parent
        }

        func parser(_ parser: XMLParser, foundCharacters string: String) {
            guard let current else { return }
            if let last = current.children.last, last.name.isEmpty {
                last.characters += string
            } else {
                let text = LandFormNode(name: "", parent: current)
                text.characters = string
                current.children.append(text)
            }
        }
    }

    static func parse(_ data: Data) throws -> LandFormNode {
        let parser = XMLParser(data: data)
        let builder = Builder()
        parser.delegate = builder
        #expect(parser.parse(), "XML không đọc được: \(String(describing: parser.parserError))")
        return try #require(builder.root)
    }
}

/// File Word mở ra để soi: các đoạn, bảng, ảnh của `word/document.xml`.
struct LandFormDocument {
    struct Drawing: Equatable {
        let width: Int
        let height: Int
        let relationship: String
    }

    let archive: DocxArchive
    let root: LandFormNode
    let body: LandFormNode

    init(_ data: Data) throws {
        archive = try DocxArchive(data: data)
        root = try LandFormNode.parse(try #require(archive["word/document.xml"]))
        body = try #require(Self.children(root, "w:body").first)
    }

    static func children(_ element: LandFormNode, _ name: String) -> [LandFormNode] {
        element.children.filter { $0.name == name }
    }

    static func all(_ name: String, in element: LandFormNode) -> [LandFormNode] {
        var found: [LandFormNode] = []
        for child in element.elements {
            if child.name == name { found.append(child) }
            found += all(name, in: child)
        }
        return found
    }

    static func attribute(_ element: LandFormNode?, _ name: String) -> String? { element?.attributes[name] }

    /// Chữ của một đoạn: xuống dòng trong đoạn là "\n", tab là "\t". Với ô hay hàng của bảng: các đoạn nối bằng "\n".
    static func text(_ element: LandFormNode) -> String {
        guard element.name == "w:p" else { return all("w:p", in: element).map(text).joined(separator: "\n") }
        func inline(_ node: LandFormNode) -> String {
            var text = ""
            for child in node.elements {
                switch child.name {
                case "w:t": text += child.children.map(\.characters).joined()
                case "w:br": text += child.attributes["w:type"] == "page" ? "" : "\n"
                case "w:tab": text += "\t"
                case "w:p", "w:pPr", "w:rPr": break
                default: text += inline(child)
                }
            }
            return text
        }
        return inline(element)
    }

    /// Cây XML ghi lại theo một cách duy nhất: thuộc tính xếp theo tên, không kể khai báo không gian tên, không phân biệt
    /// `<a/>` với `<a></a>`. Hai file cho cùng chuỗi này thì Word đọc ra như nhau.
    static func canonical(_ node: LandFormNode) -> String {
        guard !node.name.isEmpty else { return node.characters }
        let attributes = node.attributes.filter { !$0.key.hasPrefix("xmlns") }.map { " \($0.key)=\"\($0.value)\"" }.sorted().joined()
        return "<\(node.name)\(attributes)>\(node.children.map(canonical).joined())</\(node.name)>"
    }

    var paragraphs: [LandFormNode] { Self.all("w:p", in: body) }
    var texts: [String] { paragraphs.map(Self.text) }
    var text: String { texts.joined(separator: "\n") }
    var tables: [LandFormNode] { Self.children(body, "w:tbl") }
    var blocks: [String] { body.elements.map(Self.canonical) }

    static func drawings(in element: LandFormNode) -> [Drawing] {
        all("w:drawing", in: element).compactMap { drawing in
            let extent = all("wp:extent", in: drawing).first
            guard let width = attribute(extent, "cx").flatMap({ Int($0) }), let height = attribute(extent, "cy").flatMap({ Int($0) }),
                  let relationship = attribute(all("a:blip", in: drawing).first, "r:embed") else { return nil }
            return Drawing(width: width, height: height, relationship: relationship)
        }
    }

    var drawings: [Drawing] { Self.drawings(in: body) }

    /// Mã quan hệ của ảnh → tên phần trong gói.
    func imageTargets() throws -> [String: String] {
        let links = try LandFormNode.parse(try #require(archive["word/_rels/document.xml.rels"]))
        var targets: [String: String] = [:]
        for link in links.elements {
            #expect(link.name == "Relationship")
            #expect(link.uri == "http://schemas.openxmlformats.org/package/2006/relationships")
            guard link.attributes["Type"]?.hasSuffix("/image") == true, let id = link.attributes["Id"],
                  let target = link.attributes["Target"] else { continue }
            targets[id] = "word/" + target
        }
        return targets
    }

    /// Đuôi file → kiểu khai trong `[Content_Types].xml`.
    func defaultTypes() throws -> [String: String] {
        let types = try LandFormNode.parse(try #require(archive["[Content_Types].xml"]))
        var defaults: [String: String] = [:]
        for entry in types.elements where entry.name == "Default" {
            #expect(entry.uri == "http://schemas.openxmlformats.org/package/2006/content-types")
            if let ext = entry.attributes["Extension"], let type = entry.attributes["ContentType"] { defaults[ext] = type }
        }
        return defaults
    }

    /// Mọi tiền tố của phần tử và thuộc tính đều được khai báo ở chính nó hoặc ở phần tử bọc ngoài; thiếu là Word báo
    /// file hỏng.
    func undeclaredPrefixes() -> [String] {
        var missing: [String] = []
        func check(_ element: LandFormNode) {
            for name in [element.name] + element.attributes.keys where !name.hasPrefix("xml:") && !name.hasPrefix("xmlns") {
                let parts = name.split(separator: ":")
                if parts.count == 2, element.namespace(of: String(parts[0])) == nil { missing.append(name) }
            }
            for child in element.elements { check(child) }
        }
        check(root)
        return missing
    }
}

@Suite struct LandFormDocxTests {
    /// Bản Python gõ sai "mục đích" thành "mục dích" ở tiêu đề cột 6 của bảng thửa; bản Swift in đúng chính tả.
    private static func spelled(_ text: String) -> String {
        text.replacingOccurrences(of: "mục\ndích", with: "mục\nđích").replacingOccurrences(of: "<w:t>dích</w:t>", with: "<w:t>đích</w:t>")
    }

    private static func attributedText(_ data: Data) throws -> String {
        let options: [NSAttributedString.DocumentReadingOptionKey: Any] = [.documentType: NSAttributedString.DocumentType.officeOpenXML]
        return try NSAttributedString(data: data, options: options, documentAttributes: nil).string
    }

    private static func replacingDocument(in template: Data, _ change: (String) -> String) throws -> Data {
        var archive = try DocxArchive(data: template)
        archive["word/document.xml"] = Data(change(try #require(archive.text("word/document.xml"))).utf8)
        return try archive.data()
    }

    // MARK: Khớp bản Python

    @Test(arguments: LandFormTemplate.allCases)
    func filledFormMatchesThePythonFixture(template: LandFormTemplate) throws {
        let mine = try LandFormDocument(try LandFormDocx.fill(LandFormSample.form(template)))
        let theirs = try LandFormDocument(try LandFormSample.fixture(template.rawValue))
        #expect(mine.texts == theirs.texts.map(Self.spelled))
        // Không chỉ chữ: từng đoạn, bảng cùng định dạng, canh lề, cỡ chữ.
        let expected = theirs.blocks.map(Self.spelled)
        #expect(mine.blocks.count == expected.count)
        for (index, pair) in zip(mine.blocks, expected).enumerated() {
            #expect(pair.0 == pair.1, "khối thứ \(index) của thân tài liệu")
        }
        #expect(mine.drawings.isEmpty)
        let templateParts = try DocxArchive(data: template.templateData()).names
        #expect(mine.archive.names == templateParts)
    }

    @Test(arguments: LandFormTemplate.allCases)
    func signedFormWithCardsMatchesThePythonFixture(template: LandFormTemplate) throws {
        let images = try LandFormSample.images()
        let data = try LandFormDocx.fill(LandFormSample.form(template), signature: images.signature, cards: images.cards)
        let mine = try LandFormDocument(data)
        let theirs = try LandFormDocument(try LandFormSample.fixture(template.rawValue + "_ky"))
        #expect(mine.texts == theirs.texts.map(Self.spelled))
        #expect(mine.drawings == theirs.drawings)
        var expected = theirs.blocks.map(Self.spelled)
        if template.hasParcelTable, let list = theirs.body.elements.lastIndex(where: { $0.name == "w:tbl" }) {
            // Chữ ký và họ tên cuối bảng thửa canh phải như khối ký ở đó. Bản Python cũng định thế, nhưng phép so
            // `t is doc.tables[-1]` của nó không bao giờ đúng nên fixture ra canh giữa, lệch khỏi khối ký.
            let centred = "</w:spacing><w:jc w:val=\"center\">"
            #expect(expected[list].components(separatedBy: centred).count == 3)
            expected[list] = expected[list].replacingOccurrences(of: centred, with: "</w:spacing><w:jc w:val=\"right\">")
        }
        #expect(mine.blocks.count == expected.count)
        for (index, pair) in zip(mine.blocks, expected).enumerated() {
            #expect(pair.0 == pair.1, "khối thứ \(index) của thân tài liệu")
        }

        // Ảnh nằm trong gói đúng như bản Python: cùng tên phần, cùng dữ liệu, cùng mã quan hệ.
        let targets = try mine.imageTargets(), theirTargets = try theirs.imageTargets()
        #expect(targets == theirTargets)
        #expect(targets.count == 3)
        for (_, part) in targets { #expect(mine.archive[part] != nil && mine.archive[part] == theirs.archive[part]) }
        let types = try mine.defaultTypes()
        #expect(types["png"] == "image/png")
        #expect(types["jpg"] == "image/jpeg")
        // Các phần của mẫu giữ nguyên thứ tự, ảnh thêm vào cuối gói.
        let templateParts = try DocxArchive(data: template.templateData()).names
        #expect(mine.archive.names == templateParts + ["word/media/image1.png", "word/media/image2.jpg", "word/media/image3.jpg"])
    }

    @Test func signatureSitsUnderTheSigningLineAndCardsOnTheLastPage() throws {
        let images = try LandFormSample.images()
        let data = try LandFormDocx.fill(LandFormSample.form(.residential), signature: images.signature, cards: images.cards)
        let document = try LandFormDocument(data)
        // Chữ ký cao 15 mm (rộng theo ảnh 600 × 240), hai mặt thẻ rộng 85,6 mm (cao theo ảnh 1012 × 638).
        #expect(document.drawings.map(\.width) == [1_350_000, 3_081_600, 3_081_600])
        #expect(document.drawings.map(\.height) == [540_000, 1_942_748, 1_942_748])

        let table = try #require(document.tables.last)
        let cell = try #require(LandFormDocument.all("w:tc", in: table).last)
        let lines = LandFormDocument.children(cell, "w:p")
        #expect(lines.count == 3)
        #expect(LandFormDocument.text(lines[0]).hasSuffix("(Ký, ghi rõ họ tên hoặc đóng dấu (nếu có))"))
        #expect(LandFormDocument.drawings(in: lines[0]).isEmpty)
        #expect(LandFormDocument.drawings(in: lines[1]).count == 1)
        #expect(LandFormDocument.text(lines[2]) == "NGUYỄN VĂN MẪU")
        for line in lines[1...] {
            let format = LandFormDocument.children(line, "w:pPr").first
            #expect(LandFormDocument.attribute(format.flatMap { LandFormDocument.children($0, "w:jc").first }, "w:val") == "center")
        }
        let spacing = LandFormDocument.children(lines[1], "w:pPr").first.flatMap { LandFormDocument.children($0, "w:spacing").first }
        #expect(LandFormDocument.attribute(spacing, "w:before") == "57")
        #expect(LandFormDocument.attribute(spacing, "w:after") == "0")

        // Cuối thân: đoạn ngắt trang, rồi mỗi mặt thẻ một đoạn canh giữa, cách trên 6 mm và 12 mm; sau cùng là khai báo trang.
        let blocks = document.body.elements
        #expect(blocks.last?.name == "w:sectPr")
        let tail = Array(blocks.dropLast().suffix(3))
        #expect(tail.map(\.name) == ["w:p", "w:p", "w:p"])
        #expect(LandFormDocument.all("w:br", in: tail[0]).map { LandFormDocument.attribute($0, "w:type") } == ["page"])
        #expect(LandFormDocument.drawings(in: tail[0]).isEmpty)
        var before: [String?] = []
        for card in tail[1...] {
            #expect(LandFormDocument.drawings(in: card).count == 1)
            let format = LandFormDocument.children(card, "w:pPr").first
            #expect(LandFormDocument.attribute(format.flatMap { LandFormDocument.children($0, "w:jc").first }, "w:val") == "center")
            before.append(LandFormDocument.attribute(format.flatMap { LandFormDocument.children($0, "w:spacing").first }, "w:before"))
        }
        #expect(before == ["340", "680"])
        // Bỏ hai dòng trống trên mục 1 để khối ký có chỗ; dòng trống ngay dưới quốc hiệu còn nguyên.
        let unsigned = try LandFormDocument(try LandFormDocx.fill(LandFormSample.form(.residential)))
        #expect(Array(unsigned.texts.prefix(7)) == ["CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM", "Độc lập - Tự do - Hạnh phúc", "",
                                                     "ĐƠN ĐĂNG KÝ ĐẤT ĐAI", "", "Kính gửi: Ủy ban nhân dân xã Cẩm Lý", ""])
        #expect(Array(document.texts.prefix(5)) == ["CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM", "Độc lập - Tự do - Hạnh phúc", "",
                                                     "ĐƠN ĐĂNG KÝ ĐẤT ĐAI", "Kính gửi: Ủy ban nhân dân xã Cẩm Lý"])
        #expect(document.texts[5].hasPrefix("1. Người sử dụng đất"))
    }

    @Test func multiParcelFormSignsBothTheFormAndTheParcelList() throws {
        let images = try LandFormSample.images()
        let data = try LandFormDocx.fill(LandFormSample.form(.farmMulti), signature: images.signature, cards: images.cards)
        let document = try LandFormDocument(data)
        // Một file chữ ký dùng cho cả hai khối ký.
        #expect(document.drawings.map(\.relationship) == ["rId7", "rId7", "rId8", "rId9"])
        #expect(document.archive.names.filter { $0.hasPrefix("word/media/") } ==
                ["word/media/image1.png", "word/media/image2.jpg", "word/media/image3.jpg"])
        #expect(document.tables.count == 2)
        func signingLines(_ table: LandFormNode) throws -> [LandFormNode] {
            LandFormDocument.children(try #require(LandFormDocument.all("w:tc", in: table).last), "w:p")
        }
        func alignment(_ paragraph: LandFormNode) -> String? {
            LandFormDocument.attribute(LandFormDocument.all("w:jc", in: paragraph).first, "w:val")
        }
        let form = try signingLines(document.tables[0]), list = try signingLines(document.tables[1])
        #expect(form.count == 3 && list.count == 3)
        #expect([alignment(form[1]), alignment(form[2])] == ["center", "center"])
        // Khối ký cuối bảng thửa canh phải như chính khối đó.
        #expect([alignment(list[0]), alignment(list[1]), alignment(list[2])] == ["right", "right", "right"])
        #expect(LandFormDocument.text(list[2]) == "NGUYỄN VĂN MẪU")
    }

    // MARK: Bảng thửa

    @Test func parcelTableHasTheSameShapeAsThePythonOne() throws {
        let document = try LandFormDocument(try LandFormDocx.fill(LandFormSample.form(.farmMulti)))
        let table = try #require(document.tables.last)
        let properties = try #require(LandFormDocument.children(table, "w:tblPr").first)
        #expect(LandFormDocument.attribute(LandFormDocument.children(properties, "w:tblStyle").first, "w:val") == "TableGrid")
        let grid = try #require(LandFormDocument.children(table, "w:tblGrid").first)
        #expect(LandFormDocument.children(grid, "w:gridCol").map { LandFormDocument.attribute($0, "w:w") } == Array(repeating: "1175", count: 8))
        let rows = LandFormDocument.children(table, "w:tr")
        #expect(rows.count == 2 + 5 + 1)
        #expect(rows.map { LandFormDocument.children($0, "w:tc").count } == [8, 8, 8, 8, 8, 8, 8, 1])
        func cellTexts(_ row: LandFormNode) -> [String] { LandFormDocument.children(row, "w:tc").map(LandFormDocument.text) }
        #expect(cellTexts(rows[0]) == ["Số\nthứ\ntự", "Thửa\nđất số\n(nếu có)", "Tờ bản\nđồ số\n(nếu có)", "Địa chỉ thửa đất",
                                       "Diện tích\n(m²)", "Sử\ndụng\nvào\nmục\nđích", "Thời hạn\nđề nghị được sử\ndụng đất",
                                       "Nguồn gốc sử\ndụng đất"])
        #expect(cellTexts(rows[1]) == (1...8).map { "(\($0))" })
        #expect(cellTexts(rows[2]) == ["1", "10", "7", LandFormSample.address, "300,0", "LUC", "50 năm", "Nhà nước giao đất không thu tiền"])
        #expect(cellTexts(rows[6]) == ["5", "14", "7", LandFormSample.address, "304,0", "LUC", "50 năm", "Nhà nước giao đất không thu tiền"])
        // Cột số canh giữa, địa chỉ và nguồn gốc canh trái.
        let aligned = LandFormDocument.children(rows[2], "w:tc").map {
            LandFormDocument.attribute(LandFormDocument.all("w:jc", in: $0).first, "w:val")
        }
        #expect(aligned == ["center", "center", "center", nil, "center", "center", "center", nil])
        // Hàng cuối gộp 8 cột, canh phải.
        let last = try #require(LandFormDocument.children(rows[7], "w:tc").first)
        #expect(LandFormDocument.attribute(LandFormDocument.all("w:gridSpan", in: last).first, "w:val") == "8")
        #expect(LandFormDocument.attribute(LandFormDocument.all("w:tcW", in: last).first, "w:w") == "9400")
        #expect(LandFormDocument.attribute(LandFormDocument.all("w:jc", in: last).first, "w:val") == "right")
        #expect(LandFormDocument.text(last) == "Cẩm Lý, ngày 11 tháng 11 năm 2026\nNgười kê khai\n(Người sử dụng đất/Người quản lý đất)\n(Ký và ghi rõ họ tên)")
        // Bảng nằm cuối thân, ngay trước khai báo trang; đoạn giữ chỗ đã trống.
        let blocks = document.body.elements
        #expect(blocks.suffix(2).map(\.name) == ["w:tbl", "w:sectPr"])
        #expect(!document.text.contains("{{"))
        #expect(document.text.contains("Tổng số thửa đất: 5."))
    }

    @Test func blankParcelRowsAreSkippedAndCodesAreTidied() throws {
        var form = LandFormSample.form(.farmMulti)
        form.parcels = [LandParcel(), LandParcel(number: " 8 ", sheet: "3", landUse: "luc + cln"), LandParcel(address: "   ")]
        let document = try LandFormDocument(try LandFormDocx.fill(form))
        let rows = LandFormDocument.children(try #require(document.tables.last), "w:tr")
        #expect(rows.count == 4)
        #expect(LandFormDocument.children(rows[2], "w:tc").map(LandFormDocument.text) == ["1", "8", "3", "", "", "LUC+CLN", "", ""])
        #expect(document.text.contains("Tổng số thửa đất: 1."))
    }

    // MARK: Ô trống

    @Test func blankFieldsBecomeDottedLinesForHandwriting() throws {
        let long = LandForm.longBlank, short = LandForm.shortBlank
        let single = try LandFormDocument(try LandFormDocx.fill(LandFormSample.blank(.residential)))
        let lines = single.texts
        #expect(lines.contains("Kính gửi: \(long)"))
        #expect(lines.contains("a) Họ và tên (2): \(long)."))
        #expect(lines.contains("b) Giấy tờ nhân thân/pháp nhân (3): CCCD \(long)."))
        #expect(lines.contains("c) Địa chỉ (4): \(long)."))
        #expect(lines.contains("d) Điện thoại liên hệ (nếu có): \(long) Hộp thư điện tử (nếu có): \(long)"))
        #expect(lines.contains("a) Thửa đất số: \(short); Tờ bản đồ số: \(short)"))
        #expect(lines.contains("b) Địa chỉ (5): \(long)."))
        #expect(lines.contains("c) Diện tích (6): \(short) m²; sử dụng chung: ....... m²; sử dụng riêng: \(short) m²."))
        #expect(lines.contains("d) Đang sử dụng/quản lý vào mục đích (7): Đất ở (\(short)), từ thời điểm \(short)"))
        #expect(lines.contains("e) Nguồn gốc sử dụng đất (9): \(long)"))
        #expect(lines.contains("(1) CCCD"))
        #expect(lines.contains("(2)\(LandForm.dotLine)"))
        #expect(lines.contains("(3)\(LandForm.dotLine)"))
        #expect(lines.contains { $0.hasPrefix("\(short), ngày 11 tháng 11 năm 2026\nNgười kê khai") })
        #expect(!single.text.contains("{{"))

        var noPapers = LandFormSample.blank(.farmSingle)
        noPapers.attachments = []
        let farm = try LandFormDocument(try LandFormDocx.fill(noPapers))
        #expect(farm.texts.contains("(1)\(LandForm.dotLine)"))
        #expect(farm.texts.contains("d) Đang sử dụng/quản lý vào mục đích (7): \(short), từ thời điểm: \(short)"))

        let multi = try LandFormDocument(try LandFormDocx.fill(LandFormSample.blank(.farmMulti)))
        #expect(multi.texts.contains("    Tổng số thửa đất: \(short)."))
        let rows = LandFormDocument.children(try #require(multi.tables.last), "w:tr")
        #expect(rows.count == 3)
        #expect(LandFormDocument.text(rows[2]).hasPrefix("\(short), ngày 11 tháng 11 năm 2026\n"))
    }

    @Test func indentSpacesOfTheTemplateSurvive() throws {
        // Chỗ thụt đầu dòng của mẫu là một run chỉ có dấu cách; bộ đọc XML mặc định bỏ mất.
        let document = try LandFormDocument(try LandFormDocx.fill(LandFormSample.form(.residential)))
        #expect(document.texts.contains("    Diện tích quản lý: 250,5 m²"))
        #expect(document.texts.contains { $0.hasPrefix("        Tôi/chúng tôi xin cam đoan") })

        // Cả khi ô ở cùng đoạn bị chia nhiều run và chữ cả đoạn phải gom về run đầu.
        let split = try Self.replacingDocument(in: try LandFormTemplate.farmMulti.templateData()) {
            $0.replacingOccurrences(of: "<w:t>{{SO_LUONG_THUA}}</w:t>", with: "<w:t>{{SO_LUONG_</w:t></w:r><w:r><w:t>THUA}}</w:t>")
        }
        let gathered = try LandFormDocument(try LandFormDocx.fill(LandFormSample.form(.farmMulti), template: split))
        #expect(gathered.texts.contains("    Tổng số thửa đất: 5."))
    }

    // MARK: Chữ người dùng gõ

    @Test func bracesInAnyFieldAreRefused() throws {
        var name = LandFormSample.form(.residential)
        name.fullName = "Nguyễn {{NAM}} Mẫu"
        #expect(throws: LandFormError.bracesInInput) { _ = try LandFormDocx.fill(name) }
        var paper = LandFormSample.form(.farmSingle)
        paper.attachments[2] = "giấy }}"
        #expect(throws: LandFormError.bracesInInput) { _ = try LandFormDocx.fill(paper) }
        var parcel = LandFormSample.form(.farmMulti)
        parcel.parcels[3].origin = "{{"
        #expect(throws: LandFormError.bracesInInput) { _ = try LandFormDocx.fill(parcel) }
        // Một dấu ngoặc đơn lẻ thì không sao.
        var single = LandFormSample.form(.residential)
        single.fullName = "Mẫu {a}"
        let filled = try LandFormDocument(try LandFormDocx.fill(single))
        #expect(filled.text.contains("a) Họ và tên (2): MẪU {A}."))
    }

    @Test func markupCharactersInInputStayText() throws {
        var form = LandFormSample.form(.farmMulti)
        form.fullName = "Nguyễn & <Văn> \"Mẫu\" 'A'"
        form.address = "Số 1 < 2 > 0 & \"ngõ\""
        form.recipient = "UBND xã A&B </w:t>"
        form.place = "Cẩm <Lý>"
        form.parcels[0].origin = "Cha & mẹ <cho>"
        let images = try LandFormSample.images()
        let data = try LandFormDocx.fill(form, signature: images.signature, cards: images.cards)
        let document = try LandFormDocument(data)
        #expect(document.undeclaredPrefixes().isEmpty)
        #expect(document.texts.contains("a) Họ và tên (2): NGUYỄN & <VĂN> \"MẪU\" 'A'."))
        #expect(document.texts.contains("c) Địa chỉ (4): Số 1 < 2 > 0 & \"ngõ\"."))
        #expect(document.texts.contains("Kính gửi: UBND xã A&B </w:t>"))
        #expect(document.texts.contains("Cha & mẹ <cho>"))
        #expect(document.texts.contains("NGUYỄN & <VĂN> \"MẪU\" 'A'"))
        #expect(document.texts.contains { $0.hasPrefix("Cẩm <Lý>, ngày 11") })
        // Số đoạn không đổi: chữ gõ không thành phần tử XML.
        let plain = try LandFormDocument(try LandFormDocx.fill(LandFormSample.form(.farmMulti), signature: images.signature, cards: images.cards))
        #expect(document.paragraphs.count == plain.paragraphs.count)
        let shown = try Self.attributedText(data)
        #expect(shown.contains("NGUYỄN & <VĂN> \"MẪU\" 'A'"))
        #expect(shown.contains("Cha & mẹ <cho>"))
    }

    @Test func controlCharactersNeverReachTheFile() throws {
        var form = LandFormSample.form(.residential)
        form.fullName = "Nguyễn\u{0}Văn\u{1F}\u{FFFE}Mẫu\u{7}"
        form.address = "Thôn\tAn\nĐức,\r\nXã  Cẩm Lý"
        let data = try LandFormDocx.fill(form)
        let document = try LandFormDocument(data)
        #expect(document.texts.contains("a) Họ và tên (2): NGUYỄN VĂN MẪU."))
        #expect(document.texts.contains("c) Địa chỉ (4): Thôn An Đức, Xã Cẩm Lý."))
        let shown = try Self.attributedText(data)
        #expect(shown.contains("NGUYỄN VĂN MẪU"))
    }

    // MARK: Mở được

    @Test(arguments: LandFormTemplate.allCases)
    func filledFileOpensAsAWordDocument(template: LandFormTemplate) throws {
        let images = try LandFormSample.images()
        for signed in [false, true] {
            let data = try LandFormDocx.fill(LandFormSample.form(template), signature: signed ? images.signature : nil,
                                             cards: signed ? images.cards : [])
            let document = try LandFormDocument(data)
            #expect(document.undeclaredPrefixes().isEmpty)
            for part in document.archive.names where part.hasSuffix(".xml") || part.hasSuffix(".rels") {
                let content = try #require(document.archive[part])
                #expect(throws: Never.self, "\(part)") { _ = try XMLDocument(data: content, options: []) }
            }
            let shown = try Self.attributedText(data)
            var values = ["ĐƠN ĐĂNG KÝ ĐẤT ĐAI", "Kính gửi: Ủy ban nhân dân xã Cẩm Lý", "NGUYỄN VĂN MẪU", "001099000001",
                          LandFormSample.address, "0900000000", "Giấy viết tay năm 1993", "Cẩm Lý, ngày 11 tháng 11 năm 2026"]
            values += template.hasParcelTable
                ? ["Tổng số thửa đất: 5", "300,0", "304,0", "LUC", "50 năm", "Nhà nước giao đất không thu tiền", "(Ký và ghi rõ họ tên)"]
                : ["123", "45", "250,5", "ONT+CLN", "1993", "Lâu dài", "Nhận chuyển nhượng"]
            for value in values { #expect(shown.contains(value), "\(template.rawValue) \(signed): \(value)") }
            #expect(!shown.contains("{{"))
        }
    }

    @Test func sameInputGivesTheSameBytes() throws {
        let images = try LandFormSample.images()
        let form = LandFormSample.form(.farmMulti)
        let first = try LandFormDocx.fill(form, signature: images.signature, cards: images.cards)
        let second = try LandFormDocx.fill(form, signature: images.signature, cards: images.cards)
        #expect(first == second)
    }

    @Test func prefixesMissingFromTheTemplateRootAreDeclaredAtThePicture() throws {
        // Mẫu lưu lại bằng trình soạn khác có thể không khai báo sẵn wp, pic ở gốc.
        let bare = try Self.replacingDocument(in: try LandFormTemplate.residential.templateData()) { xml in
            var xml = xml
            for prefix in ["wp", "pic", "wps", "wpg", "wp14"] {
                let pattern = try! NSRegularExpression(pattern: " xmlns:\(prefix)=\"[^\"]*\"")
                xml = pattern.stringByReplacingMatches(in: xml, range: NSRange(xml.startIndex..., in: xml), withTemplate: "")
            }
            return xml.replacingOccurrences(of: " mc:Ignorable=\"w14 wp14 w15\"", with: "")
        }
        let bareXML = try #require(try DocxArchive(data: bare).text("word/document.xml"))
        #expect(!bareXML.contains("xmlns:wp=") && !bareXML.contains("xmlns:pic="))
        let images = try LandFormSample.images()
        let data = try LandFormDocx.fill(LandFormSample.form(.residential), signature: images.signature, cards: images.cards, template: bare)
        let document = try LandFormDocument(data)
        #expect(document.undeclaredPrefixes().isEmpty)
        #expect(document.drawings.count == 3)
        let inline = try #require(LandFormDocument.all("wp:inline", in: document.body).first)
        #expect(inline.uri == "http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing")
        #expect(LandFormDocument.all("pic:pic", in: inline).first?.uri == "http://schemas.openxmlformats.org/drawingml/2006/picture")
        #expect(LandFormDocument.all("a:blip", in: inline).first?.uri == "http://schemas.openxmlformats.org/drawingml/2006/main")
        let shown = try Self.attributedText(data)
        #expect(shown.contains("NGUYỄN VĂN MẪU"))
    }

    // MARK: Mẫu hỏng

    @Test func brokenTemplatesAreReported() throws {
        let form = LandFormSample.form(.residential)
        let broken = LandFormError.brokenTemplate("dat-o.docx")
        #expect(throws: broken) { _ = try LandFormDocx.fill(form, template: Data("không phải file Word".utf8)) }
        #expect(throws: broken) { _ = try LandFormDocx.fill(form, template: Data()) }

        var archive = try DocxArchive(data: try LandFormTemplate.residential.templateData())
        archive["word/document.xml"] = nil
        let missing = try archive.data()
        #expect(throws: broken) { _ = try LandFormDocx.fill(form, template: missing) }

        archive["word/document.xml"] = Data("<w:document xmlns:w=\"http://schemas.openxmlformats.org/wordprocessingml/2006/main\"><w:body>".utf8)
        let cut = try archive.data()
        #expect(throws: broken) { _ = try LandFormDocx.fill(form, template: cut) }

        archive["word/document.xml"] = Data("<html><body/></html>".utf8)
        let other = try archive.data()
        #expect(throws: broken) { _ = try LandFormDocx.fill(form, template: other) }

        // Gói thiếu bảng quan hệ thì không chèn ảnh được.
        var noLinks = try DocxArchive(data: try LandFormTemplate.residential.templateData())
        noLinks["word/_rels/document.xml.rels"] = nil
        let unlinked = try noLinks.data()
        let images = try LandFormSample.images()
        #expect(throws: broken) { _ = try LandFormDocx.fill(form, signature: images.signature, template: unlinked) }
        #expect(throws: Never.self) { _ = try LandFormDocx.fill(form, template: unlinked) }
    }

    @Test func unknownPlaceholdersInAnEditedTemplateAreReported() throws {
        let edited = try Self.replacingDocument(in: try LandFormTemplate.residential.templateData()) {
            $0.replacingOccurrences(of: "{{SO_CCCD}}", with: "{{O_LA}}").replacingOccurrences(of: "{{EMAIL}}", with: "{{A_MOI_2}}")
        }
        #expect(throws: LandFormError.leftoverPlaceholders(["{{A_MOI_2}}", "{{O_LA}}"])) {
            _ = try LandFormDocx.fill(LandFormSample.form(.residential), template: edited)
        }
        // Mẫu một thửa không có bảng thửa: ô giữ chỗ của bảng là ô lạ.
        let table = try Self.replacingDocument(in: try LandFormTemplate.farmSingle.templateData()) {
            $0.replacingOccurrences(of: "<w:t>2. Thửa đất đăng ký:</w:t>", with: "<w:t>{{TABLE_DANH_SACH}}</w:t>")
        }
        #expect(throws: LandFormError.leftoverPlaceholders(["{{TABLE_DANH_SACH}}"])) {
            _ = try LandFormDocx.fill(LandFormSample.form(.farmSingle), template: table)
        }
    }

    @Test func placeholderSplitAcrossRunsIsStillFilled() throws {
        // Word hay tự chia một ô thành nhiều run khi người sửa mẫu gõ lại vài chữ.
        let split = try Self.replacingDocument(in: try LandFormTemplate.residential.templateData()) {
            $0.replacingOccurrences(of: "<w:t>{{HO_TEN}}</w:t>", with: "<w:t>{{HO_</w:t></w:r><w:r><w:rPr><w:i/></w:rPr><w:t>TEN}}</w:t>")
        }
        let splitXML = try #require(try DocxArchive(data: split).text("word/document.xml"))
        #expect(splitXML.contains("<w:t>{{HO_</w:t>"))
        let document = try LandFormDocument(try LandFormDocx.fill(LandFormSample.form(.residential), template: split))
        #expect(document.texts.contains("a) Họ và tên (2): NGUYỄN VĂN MẪU."))
        #expect(!document.text.contains("{{"))
    }

    // MARK: Ảnh

    @Test func unreadablePicturesAreReported() throws {
        let images = try LandFormSample.images()
        let form = LandFormSample.form(.residential)
        #expect(throws: LandFormError.brokenImage("chữ ký")) { _ = try LandFormDocx.fill(form, signature: Data("không phải ảnh".utf8)) }
        // Ảnh truyền dở: còn đọc được cỡ nhưng thiếu phần cuối.
        let half = images.cards[1].prefix(images.cards[1].count / 2)
        #expect(throws: LandFormError.brokenImage("thẻ căn cước (ảnh 2)")) {
            _ = try LandFormDocx.fill(form, cards: [images.cards[0], Data(half)])
        }
        let cutSignature = images.signature.dropLast(20)
        #expect(throws: LandFormError.brokenImage("chữ ký")) { _ = try LandFormDocx.fill(form, signature: Data(cutSignature)) }
        // Word không đọc được TIFF lồng trong đơn theo cách này: chỉ nhận PNG và JPEG.
        let tiff = try LandFormSample.image(width: 40, height: 20, type: "public.tiff")
        #expect(throws: LandFormError.brokenImage("thẻ căn cước (ảnh 1)")) { _ = try LandFormDocx.fill(form, cards: [tiff]) }
    }

    @Test func emptyPicturesCountAsNone() throws {
        let form = LandFormSample.form(.residential)
        let plain = try LandFormDocx.fill(form)
        let withEmpty = try LandFormDocx.fill(form, signature: Data(), cards: [Data(), Data()])
        #expect(withEmpty == plain)
    }

    @Test func oneCardOrTheSameCardTwice() throws {
        let images = try LandFormSample.images()
        let form = LandFormSample.form(.residential)
        let one = try LandFormDocument(try LandFormDocx.fill(form, cards: [images.cards[0]]))
        #expect(one.drawings == [LandFormDocument.Drawing(width: 3_081_600, height: 1_942_748, relationship: "rId7")])
        #expect(one.archive["word/media/image1.jpg"] == images.cards[0])
        // Không có chữ ký thì không bỏ dòng trống nào và khối ký để trống cho người dân ký tay.
        #expect(one.texts.filter { $0 == "NGUYỄN VĂN MẪU" }.isEmpty)
        #expect(one.texts[4] == "")

        let twice = try LandFormDocument(try LandFormDocx.fill(form, cards: [images.cards[0], images.cards[0]]))
        #expect(twice.drawings.map(\.relationship) == ["rId7", "rId7"])
        #expect(twice.archive.names.filter { $0.hasPrefix("word/media/") } == ["word/media/image1.jpg"])
        let targets = try twice.imageTargets()
        #expect(targets == ["rId7": "word/media/image1.jpg"])
    }

    @Test func pictureSizesFollowThePixelRatio() throws {
        let form = LandFormSample.form(.residential)
        // Thẻ 856 × 540 điểm ảnh: rộng 85,6 mm, cao 54 mm.
        let card = try LandFormSample.image(width: 856, height: 540, type: "public.jpeg")
        let withCard = try LandFormDocument(try LandFormDocx.fill(form, cards: [card]))
        #expect(withCard.drawings.map(\.width) == [3_081_600])
        #expect(withCard.drawings.map(\.height) == [1_944_000])

        // Chữ ký 300 × 100: cao 15 mm, rộng 45 mm.
        let signature = try LandFormSample.image(width: 300, height: 100, type: "public.png")
        let signed = try LandFormDocument(try LandFormDocx.fill(form, signature: signature))
        #expect(signed.drawings == [LandFormDocument.Drawing(width: 1_620_000, height: 540_000, relationship: "rId7")])

        // Nét ký dẹt và dài: giữ cao 15 mm thì rộng 300 mm, tràn khỏi ô ký. Chặn rộng 70 mm, cao thu theo tỷ lệ.
        let flat = try LandFormSample.image(width: 1200, height: 60, type: "public.png")
        let capped = try LandFormDocument(try LandFormDocx.fill(form, signature: flat))
        #expect(capped.drawings == [LandFormDocument.Drawing(width: 2_520_000, height: 126_000, relationship: "rId7")])
    }

    @Test func templateWithoutASigningLineKeepsThePackageClean() throws {
        // Không có chỗ đặt chữ ký thì không nhét ảnh thừa vào gói.
        let unsigned = try Self.replacingDocument(in: try LandFormTemplate.residential.templateData()) {
            $0.replacingOccurrences(of: "ghi rõ họ tên", with: "ghi họ tên")
        }
        let images = try LandFormSample.images()
        let document = try LandFormDocument(try LandFormDocx.fill(LandFormSample.form(.residential), signature: images.signature, template: unsigned))
        #expect(document.drawings.isEmpty)
        let templateParts = try DocxArchive(data: unsigned).names
        #expect(document.archive.names == templateParts)
    }

    @Test func signatureWithoutANameAddsOnlyThePicture() throws {
        var form = LandFormSample.form(.residential)
        form.fullName = "  "
        let images = try LandFormSample.images()
        let document = try LandFormDocument(try LandFormDocx.fill(form, signature: images.signature))
        let table = try #require(document.tables.last)
        let cell = try #require(LandFormDocument.all("w:tc", in: table).last)
        let lines = LandFormDocument.children(cell, "w:p")
        #expect(lines.count == 2)
        #expect(LandFormDocument.drawings(in: lines[1]).count == 1)
        #expect(document.texts.contains("a) Họ và tên (2): \(LandForm.longBlank)."))
    }
}
