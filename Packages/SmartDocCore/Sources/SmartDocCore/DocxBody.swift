import CoreGraphics
import Foundation

/// Một phần tử XML đã đọc: tên cục bộ, không gian tên, thuộc tính, phần tử con và chữ nằm trực tiếp trong nó.
///
/// Đọc bằng `XMLParser` chứ không phải `XMLDocument`: `XMLDocument` bỏ mất nút chữ chỉ gồm khoảng trắng kể cả khi bật
/// `nodePreserveWhitespace`, mà mẫu đơn thụt đầu dòng bằng đúng những run như vậy (`<w:t xml:space="preserve">    </w:t>`).
final class DocxNode {
    static let word = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
    static let inlineDrawing = "http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing"
    static let graphic = "http://schemas.openxmlformats.org/drawingml/2006/main"
    static let relationship = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"

    let uri: String
    let name: String
    /// Khóa là "<không gian tên> <tên>"; thuộc tính không tiền tố thì chỉ là tên.
    fileprivate(set) var attributes: [String: String] = [:]
    fileprivate(set) var children: [DocxNode] = []
    fileprivate(set) var text = ""

    fileprivate init(uri: String, name: String) {
        self.uri = uri
        self.name = name
    }

    /// Gốc của tài liệu XML; nil khi XML hỏng.
    static func parse(_ data: Data) -> DocxNode? {
        let builder = Builder()
        let parser = XMLParser(data: data)
        parser.shouldProcessNamespaces = true
        parser.shouldReportNamespacePrefixes = true
        parser.shouldResolveExternalEntities = false
        parser.delegate = builder
        guard parser.parse() else { return nil }
        return builder.root
    }

    /// Phần tử của WordprocessingML (`w:<tên>`), so theo không gian tên chứ không theo tiền tố.
    func isWord(_ name: String) -> Bool { self.name == name && uri == Self.word }

    /// Phần tử con trực tiếp `w:<tên>` đầu tiên.
    func child(_ name: String) -> DocxNode? { children.first { $0.isWord(name) } }

    func children(_ name: String) -> [DocxNode] { children.filter { $0.isWord(name) } }

    /// Thuộc tính `w:<tên>`.
    func value(_ name: String) -> String? { attributes[Self.word + " " + name] }

    func value(_ name: String, uri: String) -> String? { attributes[uri + " " + name] }

    /// Thuộc tính không tiền tố (`cx`, `cy`, `Id`, `Target`).
    func plain(_ name: String) -> String? { attributes[name] }

    /// Mọi phần tử con cháu có tên đó, theo thứ tự trong tài liệu.
    func descendants(_ name: String, uri: String) -> [DocxNode] {
        var found: [DocxNode] = []
        var pending = Array(children.reversed())
        while let node = pending.popLast() {
            if node.name == name, node.uri == uri { found.append(node) }
            pending.append(contentsOf: node.children.reversed())
        }
        return found
    }

    private final class Builder: NSObject, XMLParserDelegate {
        var root: DocxNode?
        private var open: [DocxNode] = []
        private var prefixes: [String: [String]] = ["xml": ["http://www.w3.org/XML/1998/namespace"]]

        func parser(_ parser: XMLParser, didStartMappingPrefix prefix: String, toURI namespaceURI: String) {
            prefixes[prefix, default: []].append(namespaceURI)
        }

        func parser(_ parser: XMLParser, didEndMappingPrefix prefix: String) {
            if prefixes[prefix]?.isEmpty == false { prefixes[prefix]?.removeLast() }
        }

        func parser(_ parser: XMLParser, didStartElement elementName: String, namespaceURI: String?, qualifiedName: String?,
                    attributes: [String: String] = [:]) {
            let node = DocxNode(uri: namespaceURI ?? "", name: elementName)
            for (key, value) in attributes {
                guard let colon = key.firstIndex(of: ":") else { node.attributes[key] = value; continue }
                let prefix = String(key[..<colon])
                if prefix == "xmlns" { continue }
                let space = prefixes[prefix]?.last ?? ""
                node.attributes[space + " " + key[key.index(after: colon)...]] = value
            }
            if let parent = open.last { parent.children.append(node) } else if root == nil { root = node }
            open.append(node)
        }

        func parser(_ parser: XMLParser, didEndElement elementName: String, namespaceURI: String?, qualifiedName: String?) {
            if !open.isEmpty { open.removeLast() }
        }

        func parser(_ parser: XMLParser, foundCharacters string: String) {
            open.last?.text += string
        }

        func parser(_ parser: XMLParser, foundCDATA CDATABlock: Data) {
            open.last?.text += String(decoding: CDATABlock, as: UTF8.self)
        }
    }
}

/// Thân của file Word đã đọc theo luật của bản in (bản Swift của phần đọc trong `html_don`): chỉ những gì ba mẫu đơn dùng —
/// đoạn (canh lề, khoảng cách, giãn dòng, thụt hai bên, nét kẻ dưới), run (đậm, nghiêng, gạch chân, cỡ chữ, xuống dòng,
/// ảnh), bảng (kẻ ô, gộp cột, cột cố định, canh dọc trong ô), cỡ chữ và khoảng cách mặc định của `word/styles.xml`. Chữ luôn đen. Phần tử
/// lạ bị bỏ qua.
struct DocxBody {
    struct Margins: Equatable {
        var top: CGFloat
        var right: CGFloat
        var bottom: CGFloat
        var left: CGFloat
    }

    struct Style: Equatable {
        var bold = false
        var italic = false
        var underline = false
        /// Cỡ chữ ghi trên run (pt); nil thì theo cỡ mặc định của trang.
        var size: CGFloat?
    }

    struct Picture {
        /// File ảnh trong gói; ảnh vẫn chiếm chỗ theo `size` kể cả khi không giải mã được.
        var data: Data
        /// Cỡ vẽ ghi trong file Word (pt); nil thì theo số điểm ảnh.
        var size: CGSize?
    }

    enum Piece {
        case text(String, Style)
        case picture(Picture)
    }

    enum Alignment: Equatable { case left, center, right, justified }

    /// Nét liền kẻ dưới đoạn (`w:pBdr/w:bottom`), dài từ chỗ thụt trái tới chỗ thụt phải: dày `width`, cách đáy dòng cuối
    /// `space` (pt). Tiêu ngữ dùng nét này làm "đường kẻ ngang, nét liền, dài bằng dòng chữ" mà không đè lên dấu nặng như
    /// gạch chân chữ.
    struct Rule: Equatable {
        var width: CGFloat
        var space: CGFloat
    }

    struct Paragraph {
        var pieces: [Piece] = []
        var alignment: Alignment = .left
        var before: CGFloat = 0
        var after: CGFloat = 0
        /// Chiều cao dòng tính theo cỡ chữ (như `line-height` của CSS), đã chặn dưới ở `minimumLineFactor`.
        var lineFactor: CGFloat = DocxBody.minimumLineFactor
        var left: CGFloat = 0
        /// Thụt phải: dòng chữ (và nét kẻ dưới) dừng cách mép phải cột chừng này.
        var right: CGFloat = 0
        /// Thụt dòng đầu so với `left`; âm là thụt treo.
        var firstLine: CGFloat = 0
        /// Cỡ chữ (pt) của run không ghi `w:sz`, cũng là cỡ của dòng trống: cỡ mặc định của file.
        var baseSize: CGFloat = DocxLayout.baseSize
        var bottomRule: Rule?

        /// Đoạn có chữ hoặc ảnh (không chỉ khoảng trắng).
        var hasContent: Bool {
            pieces.contains { piece in
                switch piece {
                case .text(let text, _): return !text.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty
                case .picture: return true
                }
            }
        }
    }

    /// Canh chữ trong ô theo chiều dọc (`w:vAlign`); mặc định là trên.
    enum VerticalAlignment: Equatable { case top, center, bottom }

    struct Cell {
        var span: Int
        var blocks: [Block]
        var vertical: VerticalAlignment = .top
    }

    struct Table {
        /// Bảng kẻ ô (kiểu Table Grid hoặc có viền).
        var grid: Bool
        /// Bề rộng lưới cột khi bảng đặt cột cố định (chỉ dùng tỷ lệ giữa chúng); nil thì cột co theo nội dung.
        var fixedColumns: [CGFloat]?
        var rows: [[Cell]]
    }

    indirect enum Block {
        case paragraph(Paragraph)
        case table(Table)
    }

    /// Khoảng cách và giãn dòng của một đoạn khi đoạn không tự ghi.
    struct Spacing: Equatable {
        var before: CGFloat
        var after: CGFloat
        /// Giãn dòng `auto` của Word: số dòng (1 = dòng đơn).
        var factor: CGFloat
    }

    /// Những gì đoạn và run không ghi thì lấy ở đây: cỡ chữ, khoảng cách đoạn ngoài bảng kẻ ô, và trong bảng kẻ ô.
    struct Defaults: Equatable {
        var size: CGFloat
        var paragraph: Spacing
        var grid: Spacing

        /// File không có `word/styles.xml`: theo CSS của bản in Python, tức kiểu Normal và Table Grid của mẫu cũ (11 pt; sau
        /// 10 pt, 1,15 dòng; trong bảng kẻ ô sau 0 pt, 1 dòng).
        static let printSheet = Defaults(size: DocxLayout.baseSize, paragraph: Spacing(before: 0, after: 10, factor: 1.15),
                                         grid: Spacing(before: 0, after: 0, factor: 1))
    }

    /// Bảng thửa giãn 1 dòng (Table Grid) mà để 1 thì dấu tiếng Việt của hai dòng chạm nhau; đây cũng là mức làm đơn một
    /// thửa có chữ ký vừa một trang A4.
    static let minimumLineFactor: CGFloat = 1.2
    /// Lề khi file không ghi (20 mm).
    static let defaultMargin: CGFloat = 20 / 25.4 * 72

    var margins: Margins
    var defaults: Defaults
    /// Các tờ: phần thân giữa hai chỗ ngắt trang. Tờ không có gì thì không có trong danh sách.
    var sheets: [[Block]]

    /// Đọc gói .docx. Không phải docx, thiếu `word/document.xml` hay XML hỏng → `DocxRenderError.unreadable`.
    init(docx: Data) throws {
        guard let archive = try? DocxArchive(data: docx), let xml = archive["word/document.xml"],
              let root = DocxNode.parse(xml), root.isWord("document"), let body = root.child("body") else {
            throw DocxRenderError.unreadable
        }
        let defaults = Reader.defaults(archive["word/styles.xml"])
        let reader = Reader(archive: archive, defaults: defaults)
        var sheets: [[Block]] = [[]]
        for element in body.children {
            if element.isWord("p") {
                let breaksBefore = Reader.isOn(element.child("pPr"), "pageBreakBefore")
                if breaksBefore, !sheets[sheets.count - 1].isEmpty { sheets.append([]) }
                let parts = reader.paragraphs(element, inGrid: false)
                for (index, part) in parts.enumerated() {
                    if index > 0 { sheets.append([]) }
                    // Phần trống đứng trước chỗ ngắt trang: Word không vẽ dòng nào ở trang đó.
                    if index > 0 || part.hasContent || parts.count == 1 {
                        sheets[sheets.count - 1].append(.paragraph(part))
                    }
                }
            } else if element.isWord("tbl") {
                sheets[sheets.count - 1].append(.table(reader.table(element)))
            }
        }
        self.sheets = sheets.filter { !$0.isEmpty }
        self.margins = Reader.margins(body)
        self.defaults = defaults
    }

    /// Bộ đọc giữ gói để lấy ảnh theo quan hệ của `word/document.xml`.
    private struct Reader {
        let archive: DocxArchive
        let defaults: Defaults
        /// Mã quan hệ → tên phần trong gói.
        let targets: [String: String]

        init(archive: DocxArchive, defaults: Defaults) {
            self.archive = archive
            self.defaults = defaults
            var targets: [String: String] = [:]
            if let data = archive["word/_rels/document.xml.rels"], let root = DocxNode.parse(data) {
                for relation in root.children where relation.name == "Relationship" {
                    guard let id = relation.plain("Id"), let target = relation.plain("Target"),
                          relation.plain("TargetMode") != "External" else { continue }
                    targets[id] = Self.partName(target)
                }
            }
            self.targets = targets
        }

        /// Đích của quan hệ tính từ thư mục `word/`; bắt đầu bằng "/" là tính từ gốc gói.
        static func partName(_ target: String) -> String {
            var parts: [Substring] = target.hasPrefix("/") ? [] : ["word"]
            for part in target.split(separator: "/") {
                if part == ".." { _ = parts.popLast() } else if part != "." { parts.append(part) }
            }
            return parts.joined(separator: "/")
        }

        // MARK: Số và công tắc

        static func number(_ text: String?) -> CGFloat? {
            guard let text, let value = Double(text.trimmingCharacters(in: .whitespaces)), value.isFinite else {
                return nil
            }
            return CGFloat(value)
        }

        /// Twips (1/20 pt) của thuộc tính → pt.
        static func points(_ text: String?, default fallback: CGFloat = 0) -> CGFloat {
            number(text).map { $0 / 20 } ?? fallback
        }

        /// Thuộc tính bật/tắt (`w:b`, `w:i`, `w:u`…): có phần tử là bật, trừ khi `w:val` ghi rõ là tắt.
        static func isOn(_ properties: DocxNode?, _ name: String) -> Bool {
            guard let element = properties?.child(name) else { return false }
            return !["0", "false", "off", "none"].contains(element.value("val") ?? "true")
        }

        // MARK: Kiểu mặc định

        /// Cỡ chữ và khoảng cách đoạn mặc định từ `word/styles.xml`, theo thứ tự của Word: mặc định của Word (10 pt, dòng
        /// đơn, không cách đoạn), rồi mặc định tài liệu (`w:docDefaults`), rồi kiểu đoạn mặc định (Normal); trong bảng kẻ ô
        /// thêm khoảng cách của kiểu Table Grid. Không có styles.xml hay XML hỏng → `Defaults.printSheet`.
        static func defaults(_ data: Data?) -> Defaults {
            guard let data, let root = DocxNode.parse(data), root.isWord("styles") else { return .printSheet }
            var size: CGFloat = 10
            var paragraph = Spacing(before: 0, after: 0, factor: 1)
            func take(paragraphProperties: DocxNode?, runProperties: DocxNode?, into spacing: inout Spacing) {
                if let half = number(runProperties?.child("sz")?.value("val")), half > 0 { size = min(half / 2, 1638) }
                apply(paragraphProperties?.child("spacing"), to: &spacing)
            }
            let documentDefaults = root.child("docDefaults")
            take(paragraphProperties: documentDefaults?.child("pPrDefault")?.child("pPr"),
                 runProperties: documentDefaults?.child("rPrDefault")?.child("rPr"), into: &paragraph)
            let styles = root.children("style")
            let normal = styles.first { $0.value("type") == "paragraph" && ["1", "true", "on"].contains($0.value("default")) }
                ?? styles.first { $0.value("styleId") == "Normal" }
            take(paragraphProperties: normal?.child("pPr"), runProperties: normal?.child("rPr"), into: &paragraph)
            var grid = paragraph
            apply(styles.first { $0.value("styleId") == "TableGrid" }?.child("pPr")?.child("spacing"), to: &grid)
            return Defaults(size: size, paragraph: paragraph, grid: grid)
        }

        /// Khoảng cách ghi trong `w:spacing` đè lên `spacing`: trước, sau (twip), giãn dòng `auto` (phần 240). Giãn dòng
        /// cố định hay tối thiểu không đọc, giữ giãn dòng đang có.
        static func apply(_ element: DocxNode?, to spacing: inout Spacing) {
            guard let element else { return }
            if let before = number(element.value("before")) { spacing.before = max(before / 20, 0) }
            if let after = number(element.value("after")) { spacing.after = max(after / 20, 0) }
            if let line = number(element.value("line")), line > 0, (element.value("lineRule") ?? "auto") == "auto" {
                spacing.factor = line / 240
            }
        }

        // MARK: Trang

        /// Lề của phần đầu tiên trong file, làm tròn tới 0,1 mm như bản Python; thiếu thì 20 mm.
        static func margins(_ body: DocxNode) -> Margins {
            var section: DocxNode?
            for element in body.children {
                if element.isWord("sectPr") { section = element } else if element.isWord("p") {
                    section = element.child("pPr")?.child("sectPr")
                }
                if section != nil { break }
            }
            let page = section?.child("pgMar")
            func margin(_ name: String, limit: CGFloat) -> CGFloat {
                guard let twips = number(page?.value(name)) else { return DocxBody.defaultMargin }
                let mm = (twips / 20 / 72 * 25.4 * 10).rounded() / 10
                // Lề âm hay quá lớn không để lại vùng chữ nào: giữ trong một phần ba tờ.
                return min(max(mm / 25.4 * 72, 0), limit / 3)
            }
            let paper = PrintLayout.a4
            return Margins(top: margin("top", limit: paper.height), right: margin("right", limit: paper.width),
                           bottom: margin("bottom", limit: paper.height), left: margin("left", limit: paper.width))
        }

        // MARK: Đoạn

        private enum Fragment {
            case piece(Piece)
            case pageBreak
        }

        /// Run → các mảnh chữ, ảnh và chỗ ngắt trang.
        private func fragments(_ run: DocxNode) -> [Fragment] {
            let properties = run.child("rPr")
            var style = Style(bold: Self.isOn(properties, "b"), italic: Self.isOn(properties, "i"),
                              underline: Self.isOn(properties, "u"))
            // Word cho cỡ chữ tới 1638 pt; số lớn hơn là file hỏng, không để nó thành dòng cao hàng cây số.
            if let half = Self.number(properties?.child("sz")?.value("val")), half > 0 { style.size = min(half / 2, 1638) }
            var found: [Fragment] = []
            for element in run.children where element.uri == DocxNode.word {
                switch element.name {
                case "t": found.append(.piece(.text(element.text, style)))
                case "br", "cr": found.append(element.value("type") == "page" ? .pageBreak : .piece(.text("\n", style)))
                case "tab": found.append(.piece(.text("\t", style)))
                case "noBreakHyphen": found.append(.piece(.text("-", style)))
                case "drawing": if let picture = picture(element) { found.append(.piece(.picture(picture))) }
                default: break
                }
            }
            return found
        }

        /// `w:drawing` → ảnh theo cỡ ghi trong file (`wp:extent`, EMU); không có ảnh hay không tìm được file → nil.
        private func picture(_ drawing: DocxNode) -> Picture? {
            guard let blip = drawing.descendants("blip", uri: DocxNode.graphic).first,
                  let id = blip.value("embed", uri: DocxNode.relationship), let name = targets[id],
                  let data = archive[name] else { return nil }
            var size: CGSize?
            if let extent = drawing.descendants("extent", uri: DocxNode.inlineDrawing).first,
               let width = Self.number(extent.plain("cx")), let height = Self.number(extent.plain("cy")),
               width > 0, height > 0 {
                size = CGSize(width: width / 12_700, height: height / 12_700)
            }
            return Picture(data: data, size: size)
        }

        /// Đoạn → các phần tách tại chỗ ngắt trang; mỗi phần là một đoạn cùng kiểu. `inGrid`: đoạn nằm trong bảng kẻ ô.
        func paragraphs(_ element: DocxNode, inGrid: Bool) -> [Paragraph] {
            var base = Paragraph()
            let properties = element.child("pPr")
            switch properties?.child("jc")?.value("val") {
            case "center": base.alignment = .center
            case "right", "end": base.alignment = .right
            case "both", "distribute": base.alignment = .justified
            default: base.alignment = .left
            }
            // Không ghi thì theo kiểu mặc định của file; trong bảng kẻ ô theo kiểu Table Grid.
            var spacing = inGrid ? defaults.grid : defaults.paragraph
            Self.apply(properties?.child("spacing"), to: &spacing)
            base.before = spacing.before
            base.after = spacing.after
            base.lineFactor = max(spacing.factor, DocxBody.minimumLineFactor)
            base.baseSize = defaults.size
            if let indent = properties?.child("ind") {
                base.left = Self.points(indent.value("left") ?? indent.value("start"))
                base.right = Self.points(indent.value("right") ?? indent.value("end"))
                base.firstLine = Self.points(indent.value("firstLine")) - Self.points(indent.value("hanging"))
            }
            if let border = properties?.child("pBdr")?.child("bottom"),
               !["nil", "none"].contains(border.value("val") ?? "none") {
                // Bề dày ghi theo 1/8 pt (Word nhận 2…96), khoảng cách theo pt (0…31).
                let eighths = min(max(Self.number(border.value("sz")) ?? 4, 2), 96)
                let space = min(max(Self.number(border.value("space")) ?? 0, 0), 31)
                base.bottomRule = Rule(width: eighths / 8, space: space)
            }

            var parts: [[Piece]] = [[]]
            for run in element.descendants("r", uri: DocxNode.word) {
                for fragment in fragments(run) {
                    switch fragment {
                    case .pageBreak: parts.append([])
                    case .piece(.text("", _)): break
                    case .piece(let piece): parts[parts.count - 1].append(piece)
                    }
                }
            }
            return parts.map { pieces in
                var paragraph = base
                paragraph.pieces = pieces
                return paragraph
            }
        }

        // MARK: Bảng

        /// Bảng kẻ ô khi kiểu là Table Grid hoặc có viền; `tblLayout` cố định → cột theo tỷ lệ `tblGrid`; `gridSpan` → gộp
        /// cột.
        func table(_ element: DocxNode) -> Table {
            let properties = element.child("tblPr")
            let borders = properties?.child("tblBorders")?.children ?? []
            let grid = properties?.child("tblStyle")?.value("val") == "TableGrid"
                || borders.contains { border in border.value("val").map { !["nil", "none"].contains($0) } ?? false }
            let columns = element.child("tblGrid")?.children("gridCol") ?? []
            let widths = columns.map { max(Self.number($0.value("w")) ?? 0, 0) }
            let fixed = properties?.child("tblLayout")?.value("type") == "fixed" && widths.reduce(0, +) > 0
            let rows = element.children("tr").map { row in
                row.children("tc").map { cell -> Cell in
                    let merged = Self.number(cell.child("tcPr")?.child("gridSpan")?.value("val")) ?? 1
                    let span = Int(min(max(merged, 1), 1000))
                    let vertical: VerticalAlignment
                    switch cell.child("tcPr")?.child("vAlign")?.value("val") {
                    case "center": vertical = .center
                    case "bottom": vertical = .bottom
                    default: vertical = .top
                    }
                    var blocks: [Block] = []
                    for child in cell.children {
                        if child.isWord("p") {
                            blocks.append(contentsOf: paragraphs(child, inGrid: grid).map(Block.paragraph))
                        } else if child.isWord("tbl") {
                            blocks.append(.table(table(child)))
                        }
                    }
                    return Cell(span: span, blocks: blocks, vertical: vertical)
                }
            }
            return Table(grid: grid, fixedColumns: fixed ? widths : nil, rows: rows)
        }
    }
}
