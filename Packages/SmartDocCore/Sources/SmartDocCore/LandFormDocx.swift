import CoreText
import Foundation
import ImageIO

/// Điền mẫu Word của Đơn đăng ký đất đai: thay ô `{{…}}`, dựng bảng thửa, chèn chữ ký và trang thẻ căn cước.
///
/// Làm thẳng trên XML của `word/document.xml`, giữ nguyên mọi thứ khác của mẫu (kiểu chữ, lề, phông). Mẫu và phần dựng
/// thêm theo thể thức văn bản hành chính (Nghị định 30/2020/NĐ-CP, Phụ lục I): khổ A4, Times New Roman, nội dung 13 pt căn
/// đều, ngày tháng nghiêng, họ tên người ký chữ thường đậm. Chữ của đơn (nhãn, ô, thứ tự cột bảng thửa) vẫn như bản Python
/// dùng python-docx, để bước đọc đơn đã ký của ba-nin và phần nhập lại PDF đơn vẫn nhận ra.
public enum LandFormDocx {
    /// Điền mẫu thành file .docx. `signature`: PNG nền trong suốt. `cards`: JPEG các mặt thẻ (mặt trước, mặt sau), có thể
    /// 0, 1 hay 2 ảnh. `template` nil thì dùng mẫu trong gói của `form.template`.
    public static func fill(_ form: LandForm, signature: Data? = nil, cards: [Data] = [],
                            template: Data? = nil) throws -> Data {
        guard !form.containsBraces else { throw LandFormError.bracesInInput }
        let name = form.template.resourceName + ".docx"
        var draft = try Draft(template: try template ?? form.template.templateData(), name: name)
        try draft.fill(form, signature: signature, cards: cards)
        return try draft.data()
    }

    /// Họ tên dưới chữ ký: chữ in thường, viết hoa chữ cái đầu mỗi tiếng (thể thức họ tên người ký), dù ô họ tên gõ in
    /// hoa như trên căn cước.
    static func signingName(_ fullName: String) -> String {
        let vietnamese = Locale(identifier: "vi_VN")
        return LandForm.tidy(fullName).split(separator: " ").map { word in
            let lower = word.lowercased(with: vietnamese)
            // Chữ cái đầu tiên của tiếng, kể cả khi tiếng mở bằng dấu ngoặc hay dấu nháy.
            guard let first = lower.firstIndex(where: \.isLetter) else { return lower }
            let next = lower.index(after: first)
            return lower[..<first] + lower[first..<next].uppercased(with: vietnamese) + lower[next...]
        }.joined(separator: " ")
    }
}

// MARK: Hằng số

private enum Namespace {
    static let word = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
    static let inline = "http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing"
    static let drawing = "http://schemas.openxmlformats.org/drawingml/2006/main"
    static let picture = "http://schemas.openxmlformats.org/drawingml/2006/picture"
    static let relationships = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    static let image = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/image"
}

/// Word đo ảnh bằng EMU (1 mm = 36 000), khoảng cách đoạn và bề rộng cột bằng twip (1/20 pt = 635 EMU).
private enum Measure {
    static let emuPerMillimetre = 36_000
    static let emuPerTwip = 635
    /// Chữ ký cao 15 mm: cùng họ tên bên dưới, đơn một thửa có chữ ký vẫn vừa một trang A4.
    static let signatureHeight = 15 * emuPerMillimetre
    /// Ô ký (cột phải của khối ký) rộng chừng 95 mm. Nét ký dẹt và dài mà giữ cao 15 mm thì quá rộng, nên chặn bề rộng và
    /// thu chiều cao theo.
    static let signatureMaxWidth = 70 * emuPerMillimetre
    /// Khối ký không kẻ ô: cột trái trống chiếm phần này của vùng chữ, cột phải (canh giữa) phần còn lại, như mẫu.
    static let signingLeftShare = 0.4
    /// Thẻ căn cước in đúng cỡ thật, rộng 85,6 mm.
    static let cardWidth = 3_081_600

    static func twips(millimetres: Double) -> Int {
        Int((millimetres * Double(emuPerMillimetre) / Double(emuPerTwip)).rounded())
    }

    /// Cạnh còn lại của ảnh khi một cạnh đã định, giữ tỷ lệ điểm ảnh.
    static func scaled(_ length: Int, by other: Int, over this: Int) -> Int {
        max(1, Int((Double(length) * Double(other) / Double(this)).rounded()))
    }

    /// Cỡ chữ nội dung của mẫu (pt), theo thể thức văn bản hành chính.
    static let bodySize: CGFloat = 13
    /// Phần chừa (pt) khi xét một dòng có vừa vùng chữ không: Word, LibreOffice hay phông Times New Roman khác đo chữ
    /// lệch đôi chút so với Core Text.
    static let lineSlack = 8.0

    /// Phông chữ nội dung, tạo một lần: mỗi lần tạo phông theo tên là một lượt hỏi trình quản lý phông của hệ thống.
    private static let bodyFont = DocxFonts().font(size: bodySize)

    /// Bề rộng (pt) của chữ dàn trên một dòng ở cỡ chữ nội dung, đo như bộ dựng PDF.
    static func width(of text: String) -> Double {
        let line = CTLineCreateWithAttributedString(NSAttributedString(
            string: text, attributes: [NSAttributedString.Key(kCTFontAttributeName as String): bodyFont]))
        return CTLineGetTypographicBounds(line, nil, nil, nil)
    }
}

// MARK: Cây XML

private extension XMLElement {
    /// Phần tử con trực tiếp theo tên có tiền tố ("w:p"). Mẫu đã được kiểm là dùng tiền tố `w` cho WordprocessingML.
    func childElements(_ name: String) -> [XMLElement] {
        (children ?? []).compactMap { $0 as? XMLElement }.filter { $0.name == name }
    }

    func firstChild(_ name: String) -> XMLElement? { childElements(name).first }

    func value(_ attribute: String) -> String? {
        attributes?.first { $0.name == attribute }?.stringValue
    }

    /// Mọi phần tử bên dưới theo tên, đúng thứ tự trong tài liệu.
    func descendants(_ name: String) -> [XMLElement] {
        var found: [XMLElement] = []
        func walk(_ node: XMLElement) {
            for case let child as XMLElement in node.children ?? [] {
                if child.name == name { found.append(child) }
                walk(child)
            }
        }
        walk(self)
        return found
    }

    /// Bỏ mọi phần tử con trừ phần định dạng (`w:rPr` của run, `w:pPr` của đoạn).
    func removeContent(keeping kept: String) {
        for child in children ?? [] where child.name != kept { child.detach() }
    }
}

/// Dựng phần tử theo tên có tiền tố. Tiền tố `w` đã khai báo ở gốc `w:document`; các tiền tố của ảnh khai báo tại
/// `wp:inline` khi gốc chưa có.
private func element(_ name: String, _ attributes: [(String, String)] = [], _ children: [XMLElement] = []) -> XMLElement {
    let element = XMLElement(name: name)
    for (key, value) in attributes {
        guard let attribute = XMLNode.attribute(withName: key, stringValue: value) as? XMLNode else { continue }
        element.addAttribute(attribute)
    }
    for child in children { element.addChild(child) }
    return element
}

/// Chữ của các đoạn, run trong `word/document.xml`, đọc và ghi theo cùng quy ước với python-docx: xuống dòng trong đoạn
/// là `w:br`, tab là `w:tab`.
private enum WordText {
    /// Chữ của một `w:t`. Chữ chỉ gồm dấu cách (chỗ thụt đầu dòng của mẫu) được XMLDocument giữ khi ghi lại nhưng không
    /// trả qua `stringValue` hay `children`, nên phải lấy từ dạng XML của phần tử.
    static func of(text node: XMLElement) -> String {
        if node.childCount > 0 { return node.stringValue ?? "" }
        let xml = node.xmlString
        guard let open = xml.firstIndex(of: ">"), let close = xml.range(of: "</", options: .backwards),
              open < close.lowerBound else { return "" }
        return String(xml[xml.index(after: open)..<close.lowerBound])
    }

    static func of(run: XMLElement) -> String {
        var text = ""
        for case let child as XMLElement in run.children ?? [] {
            switch child.name {
            case "w:t": text += of(text: child)
            case "w:tab", "w:ptab": text += "\t"
            case "w:cr": text += "\n"
            case "w:noBreakHyphen": text += "-"
            case "w:br":
                // Ngắt trang, ngắt cột không phải là chữ.
                let type = child.value("w:type")
                if type == nil || type == "textWrapping" { text += "\n" }
            default: break
            }
        }
        return text
    }

    /// Chữ của các run trực tiếp trong đoạn.
    static func of(paragraph: XMLElement) -> String {
        paragraph.childElements("w:r").map(of(run:)).joined()
    }

    /// Thêm chữ vào cuối run. Chữ có khoảng trắng đầu hay cuối cần `xml:space="preserve"`, không thì Word bỏ mất.
    static func append(_ text: String, to run: XMLElement) {
        var pending = String.UnicodeScalarView()
        func flush() {
            guard !pending.isEmpty else { return }
            let chunk = String(pending)
            let node = XMLElement(name: "w:t", stringValue: chunk)
            if chunk.first?.isWhitespace == true || chunk.last?.isWhitespace == true,
               let preserve = XMLNode.attribute(withName: "xml:space", stringValue: "preserve") as? XMLNode {
                node.addAttribute(preserve)
            }
            run.addChild(node)
            pending = String.UnicodeScalarView()
        }
        for scalar in text.unicodeScalars {
            switch scalar {
            case "\n", "\r":
                flush()
                run.addChild(element("w:br"))
            case "\t":
                flush()
                run.addChild(element("w:tab"))
            default:
                pending.append(scalar)
            }
        }
        flush()
    }

    /// Thay chữ của run, giữ định dạng.
    static func set(_ text: String, of run: XMLElement) {
        run.removeContent(keeping: "w:rPr")
        append(text, to: run)
    }

    /// Run mới; `halfPoints` là cỡ chữ tính bằng nửa point như Word ghi (22 là 11 pt).
    static func run(_ text: String = "", bold: Bool = false, italic: Bool = false, halfPoints: Int? = nil) -> XMLElement {
        var format: [XMLElement] = []
        if bold { format.append(element("w:b")) }
        if italic { format.append(element("w:i")) }
        if let halfPoints { format.append(element("w:sz", [("w:val", String(halfPoints))])) }
        let run = element("w:r", [], format.isEmpty ? [] : [element("w:rPr", [], format)])
        append(text, to: run)
        return run
    }

    /// Đoạn mới: canh lề và khoảng cách trước / sau (twip) chỉ ghi khi có.
    static func paragraph(_ alignment: String? = nil, before: Int? = nil, after: Int? = nil,
                          _ runs: [XMLElement]) -> XMLElement {
        var format: [XMLElement] = []
        var spacing: [(String, String)] = []
        if let before { spacing.append(("w:before", String(before))) }
        if let after { spacing.append(("w:after", String(after))) }
        if !spacing.isEmpty { format.append(element("w:spacing", spacing)) }
        if let alignment { format.append(element("w:jc", [("w:val", alignment)])) }
        return element("w:p", [], (format.isEmpty ? [] : [element("w:pPr", [], format)]) + runs)
    }
}

// MARK: Điền mẫu

/// Một ảnh đã nằm trong gói: mã quan hệ để `a:blip` trỏ tới, và cỡ điểm ảnh để tính cỡ in.
private struct Picture {
    let relationshipID: String
    let fileName: String
    let width: Int
    let height: Int
}

/// Mẫu đang được điền: gói Word và cây XML của thân tài liệu.
private struct Draft {
    private static let parsing: XMLNode.Options = [.nodePreserveWhitespace, .nodeLoadExternalEntitiesNever]
    private static let documentPart = "word/document.xml"
    private static let relationshipsPart = "word/_rels/document.xml.rels"
    private static let contentTypesPart = "[Content_Types].xml"
    private static let tableToken = "{{TABLE_DANH_SACH}}"
    private static let token = try! NSRegularExpression(pattern: #"\{\{[A-Z0-9_]+\}\}"#)

    /// Tên file mẫu, để báo lỗi.
    private let name: String
    private var archive: DocxArchive
    private let document: XMLDocument
    private let body: XMLElement
    private var relationships: XMLDocument?
    private var contentTypes: XMLDocument?
    private var pictures: [Data: Picture] = [:]
    private var lastShapeID: Int?

    init(template: Data, name: String) throws {
        // Không giữ khoảng trắng thì `<w:t xml:space="preserve">    </w:t>` (chỗ thụt đầu dòng của mẫu) bị bỏ mất.
        guard let archive = try? DocxArchive(data: template), let xml = archive[Self.documentPart],
              let document = try? XMLDocument(data: xml, options: Self.parsing),
              let root = document.rootElement(), root.name == "w:document", root.uri == Namespace.word,
              let body = root.firstChild("w:body") else { throw LandFormError.brokenTemplate(name) }
        self.name = name
        self.archive = archive
        self.document = document
        self.body = body
    }

    mutating func fill(_ form: LandForm, signature: Data?, cards: [Data]) throws {
        let values = form.placeholders()
        let signature = signature.flatMap { $0.isEmpty ? nil : $0 }
        let recipient = LandForm.tidy(form.recipient)
        setRecipient(recipient.isEmpty ? LandForm.longBlank : recipient)
        setAttachments(form.attachments)
        replacePlaceholders(values)
        fitContactLine()
        if form.template.hasParcelTable { appendParcelTable(form, values: values) }
        let leftovers = leftoverPlaceholders()
        guard leftovers.isEmpty else { throw LandFormError.leftoverPlaceholders(leftovers) }
        try placeSignature(signature, name: LandFormDocx.signingName(form.fullName))
        try appendCardPage(cards.filter { !$0.isEmpty })
    }

    /// Gói Word hoàn chỉnh. Đọc lại XML vừa ghi trước khi trả: một file Word hỏng thì Word từ chối mở cả đơn.
    mutating func data() throws -> Data {
        let xml = document.xmlData
        guard (try? XMLDocument(data: xml, options: [.nodeLoadExternalEntitiesNever])) != nil else {
            throw LandFormError.brokenTemplate(name)
        }
        archive[Self.documentPart] = xml
        if let relationships { archive[Self.relationshipsPart] = relationships.xmlData }
        if let contentTypes { archive[Self.contentTypesPart] = contentTypes.xmlData }
        return try archive.data()
    }

    // MARK: Chữ

    private var bodyParagraphs: [XMLElement] { body.childElements("w:p") }

    private static func trimmed(_ text: String) -> String {
        text.precomposedStringWithCanonicalMapping.trimmingCharacters(in: .whitespacesAndNewlines)
    }

    /// Thay chữ cả đoạn, giữ định dạng của run đầu.
    private func setText(_ text: String, of paragraph: XMLElement) {
        let runs = paragraph.childElements("w:r")
        guard let first = runs.first else {
            paragraph.addChild(WordText.run(text))
            return
        }
        WordText.set(text, of: first)
        for run in runs.dropFirst() { WordText.set("", of: run) }
    }

    /// Mẫu ghi cứng tên một phường sau "Kính gửi:"; thay bằng nơi nhận của địa bàn đang làm, in đậm (người dùng 11/11/2026
    /// bên ba-nin): "Kính gửi: " giữ định dạng run đầu, nơi nhận là run riêng chép định dạng đó rồi bật đậm.
    private func setRecipient(_ recipient: String) {
        guard let paragraph = bodyParagraphs.first(where: {
            Self.trimmed(WordText.of(paragraph: $0)).hasPrefix("Kính gửi")
        }) else { return }
        setText("Kính gửi: ", of: paragraph)
        let name = WordText.run(recipient, bold: true)
        if let format = paragraph.childElements("w:r").first?.firstChild("w:rPr")?.copy() as? XMLElement {
            if format.firstChild("w:b") == nil {
                // Thứ tự con của `w:rPr` theo lược đồ: kiểu và phông đứng trước `w:b`.
                let children = (format.children ?? []).compactMap { $0 as? XMLElement }
                let at = children.prefix { ["w:rStyle", "w:rFonts"].contains($0.name ?? "") }.count
                format.insertChild(element("w:b"), at: at)
            }
            name.firstChild("w:rPr")?.detach()
            name.insertChild(format, at: 0)
        }
        paragraph.addChild(name)
    }

    /// Số trong "(1)", "(2)"… ở đầu dòng giấy tờ nộp kèm.
    private static func lineNumber(_ text: String) -> Int? {
        let rest = text.drop(while: \.isWhitespace)
        guard rest.first == "(", let digit = rest.dropFirst().first?.wholeNumberValue,
              rest.dropFirst(2).first == ")" else { return nil }
        return digit
    }

    /// Các dòng (1), (2), (3) ngay dưới "3. Những giấy tờ nộp kèm theo": có chữ thì ghi chữ, trống thì dòng chấm.
    private func setAttachments(_ attachments: [String]) {
        let paragraphs = bodyParagraphs
        guard let heading = paragraphs.firstIndex(where: {
            Self.trimmed(WordText.of(paragraph: $0)).hasPrefix("3. Những giấy tờ")
        }) else { return }
        for paragraph in paragraphs[(heading + 1)...] {
            guard let number = Self.lineNumber(WordText.of(paragraph: paragraph)) else { break }
            let text = number >= 1 && number <= attachments.count ? LandForm.tidy(attachments[number - 1]) : ""
            setText(text.isEmpty ? "(\(number))\(LandForm.dotLine)" : "(\(number)) \(text)", of: paragraph)
        }
    }

    /// Dòng "d) Điện thoại liên hệ…: <số> Hộp thư điện tử…: <hộp thư>" của mẫu căn đều hai bên. Hộp thư là một chữ dài
    /// không ngắt được: không vừa dòng thì nó rớt xuống dòng dưới một mình, còn dòng trên bị giãn cho đủ bề rộng, chữ thưa
    /// hẳn ra (người dùng 12/11/2026, đơn có hộp thư: "thừa cách kìa"). Không vừa một dòng thì nhãn "Hộp thư điện tử"
    /// xuống dòng cùng hộp thư, và đoạn canh trái: Word giãn cả dòng đứng trước chỗ xuống dòng cứng của đoạn căn đều. Vừa
    /// một dòng (dòng cuối của đoạn căn đều vốn không giãn) thì để nguyên như mẫu.
    ///
    /// Hộp thư bỏ trống (dòng "…") thì trước hết bớt dần dấu "…" (còn ít nhất ba) cho vừa dòng: số điện thoại viết nhóm
    /// "0912.345.678" dài hơn hai dấu chấm, đủ đẩy riêng ô trống của hộp thư xuống dòng.
    private func fitContactLine() {
        let label = "Hộp thư điện tử"
        guard let paragraph = bodyParagraphs.first(where: {
            Self.trimmed(WordText.of(paragraph: $0)).hasPrefix("d) Điện thoại liên hệ")
        }) else { return }
        var text = WordText.of(paragraph: paragraph).precomposedStringWithCanonicalMapping
        guard !text.contains("\n"), text.range(of: " " + label) != nil else { return }
        let format = paragraph.firstChild("w:pPr")
        let indent = format?.firstChild("w:ind")?.value("w:firstLine").flatMap { Int($0) } ?? 0
        let room = Double(textWidth - indent) / 20 - Measure.lineSlack
        guard Measure.width(of: text) > room else { return }
        if text.hasSuffix(": " + LandForm.contactBlank) {
            var shorter = text
            let keeps = String(repeating: "…", count: 4)
            while shorter.hasSuffix(keeps), Measure.width(of: shorter) > room { shorter.removeLast() }
            if Measure.width(of: shorter) <= room {
                setText(shorter, of: paragraph)
                return
            }
        }
        guard let gap = text.range(of: " " + label) else { return }
        text.replaceSubrange(gap, with: "\n" + label)
        setText(text, of: paragraph)
        setAlignment("left", of: paragraph)
    }

    /// Đặt canh lề của đoạn (`w:jc`), đúng chỗ của nó giữa các con của `w:pPr` theo lược đồ.
    private func setAlignment(_ value: String, of paragraph: XMLElement) {
        let jc = element("w:jc", [("w:val", value)])
        let format: XMLElement
        if let existing = paragraph.firstChild("w:pPr") {
            format = existing
        } else {
            format = element("w:pPr")
            paragraph.insertChild(format, at: 0)
        }
        if let old = format.firstChild("w:jc") {
            format.replaceChild(at: old.index, with: jc)
            return
        }
        let after = ["w:textDirection", "w:textAlignment", "w:textboxTightWrap", "w:outlineLvl", "w:divId", "w:cnfStyle",
                     "w:rPr", "w:sectPr", "w:pPrChange"]
        let children = (format.children ?? []).compactMap { $0 as? XMLElement }
        if let next = children.first(where: { after.contains($0.name ?? "") }) {
            format.insertChild(jc, at: next.index)
        } else {
            format.addChild(jc)
        }
    }

    /// Thay một lượt mọi ô có trong bảng; nil khi chữ không có ô nào thay được. Thay một lượt nên chữ vừa điền không bị
    /// đọc lại thành ô.
    private static func substituted(_ text: String, _ values: [String: String]) -> String? {
        let source = text as NSString
        var result = ""
        var end = 0
        var changed = false
        for match in token.matches(in: text, range: NSRange(location: 0, length: source.length)) {
            guard let value = values[source.substring(with: match.range)] else { continue }
            result += source.substring(with: NSRange(location: end, length: match.range.location - end)) + value
            end = match.range.location + match.range.length
            changed = true
        }
        return changed ? result + source.substring(from: end) : nil
    }

    /// Thay ô trong mọi đoạn của thân, kể cả trong bảng. Thay trong từng run trước để giữ định dạng (họ tên đậm); ô bị Word
    /// chia ra nhiều run thì gom chữ cả đoạn về run đầu. Đoạn giữ chỗ của bảng thửa để nguyên cho bước dựng bảng.
    private func replacePlaceholders(_ values: [String: String]) {
        for paragraph in body.descendants("w:p") {
            let runs = paragraph.childElements("w:r")
            let text = runs.map(WordText.of(run:)).joined()
            guard !text.contains(Self.tableToken), Self.substituted(text, values) != nil else { continue }
            for run in runs {
                if let replaced = Self.substituted(WordText.of(run: run), values) { WordText.set(replaced, of: run) }
            }
            guard let first = runs.first, let whole = Self.substituted(runs.map(WordText.of(run:)).joined(), values) else {
                continue
            }
            WordText.set(whole, of: first)
            for run in runs.dropFirst() { WordText.set("", of: run) }
        }
    }

    /// Ô `{{…}}` còn lại ở bất kỳ đâu trong thân: mẫu bị sửa thêm ô mà bảng thay không có.
    private func leftoverPlaceholders() -> [String] {
        var names = Set<String>()
        for paragraph in body.descendants("w:p") {
            let text = paragraph.descendants("w:t").map(WordText.of(text:)).joined()
            let source = text as NSString
            for match in Self.token.matches(in: text, range: NSRange(location: 0, length: source.length)) {
                names.insert(source.substring(with: match.range))
            }
        }
        return names.sorted()
    }

    // MARK: Bảng thửa

    /// Thêm một khối vào cuối thân, trước phần khai báo trang giấy.
    private func append(_ block: XMLElement) {
        if let section = body.childElements("w:sectPr").last {
            body.insertChild(block, at: section.index)
        } else {
            body.addChild(block)
        }
    }

    /// Bề rộng vùng chữ của trang (twip); mẫu không ghi khổ giấy hay lề thì 9354 (A4, lề trái 30, phải 15 mm).
    private var textWidth: Int {
        let section = body.childElements("w:sectPr").last
        let margins = section?.firstChild("w:pgMar")
        if let page = section?.firstChild("w:pgSz")?.value("w:w").flatMap({ Int($0) }),
           let left = margins?.value("w:left").flatMap({ Int($0) }),
           let right = margins?.value("w:right").flatMap({ Int($0) }), page - left - right > 0 {
            return page - left - right
        }
        return 9354
    }


    /// Tiêu đề cột của bảng thửa, "\n" là xuống dòng trong ô. Bản Python gõ sai cột 6 thành "mục dích".
    private static let parcelHeadings = [
        "Số\nthứ\ntự", "Thửa\nđất số\n(nếu có)", "Tờ bản\nđồ số\n(nếu có)", "Địa chỉ thửa đất", "Diện tích\n(m²)",
        "Sử\ndụng\nvào\nmục\nđích", "Thời hạn\nđề nghị được sử\ndụng đất", "Nguồn gốc sử\ndụng đất",
    ]

    /// Trang Danh sách các thửa đất của mẫu nhiều thửa: làm trống đoạn giữ chỗ, thêm vào cuối thân bảng kẻ ô 8 cột (hàng
    /// tiêu đề, hàng đánh số cột, mỗi thửa một hàng; chữ 12 pt) rồi khối ký của người kê khai, không kẻ ô, như khối ký của
    /// trang đơn.
    private func appendParcelTable(_ form: LandForm, values: [String: String]) {
        for paragraph in body.descendants("w:p") where WordText.of(paragraph: paragraph).contains(Self.tableToken) {
            paragraph.removeContent(keeping: "w:pPr")
        }
        let columns = Self.parcelHeadings.count
        let widths = parcelColumnWidths()
        // Chữ giữa ô theo chiều dọc (người dùng 11/11/2026 bên ba-nin: "align center đi").
        func cell(_ column: Int, _ alignment: String?, _ runs: [XMLElement]) -> XMLElement {
            element("w:tc", [], [
                element("w:tcPr", [], [element("w:tcW", [("w:type", "dxa"), ("w:w", String(widths[column]))]),
                                       element("w:vAlign", [("w:val", "center")])]),
                WordText.paragraph(alignment, before: 0, after: 0, runs),
            ])
        }
        var rows = [
            element("w:tr", [], Self.parcelHeadings.enumerated().map {
                cell($0.offset, "center", [WordText.run($0.element, bold: true, halfPoints: Self.tableSize)])
            }),
            element("w:tr", [], (0..<columns).map {
                cell($0, "center", [WordText.run("(\($0 + 1))", italic: true, halfPoints: Self.tableSize - 2)])
            }),
        ]
        for (index, parcel) in form.filledParcels.enumerated() {
            let texts = [
                String(index + 1), LandForm.tidy(parcel.number), LandForm.tidy(parcel.sheet), LandForm.tidy(parcel.address),
                LandForm.areaText(parcel.area), LandForm.landCode(parcel.landUse), LandForm.tidy(parcel.term),
                LandForm.tidy(parcel.origin),
            ]
            // Địa chỉ và nguồn gốc là câu dài nên canh trái; các cột số canh giữa.
            rows.append(element("w:tr", [], texts.enumerated().map { column, text in
                cell(column, column == 3 || column == 7 ? nil : "center", [WordText.run(text, halfPoints: Self.tableSize)])
            }))
        }
        let look = [("w:firstColumn", "1"), ("w:firstRow", "1"), ("w:lastColumn", "0"), ("w:lastRow", "0"),
                    ("w:noHBand", "0"), ("w:noVBand", "1"), ("w:val", "04A0")]
        let properties = element("w:tblPr", [], [
            element("w:tblStyle", [("w:val", "TableGrid")]), element("w:tblW", [("w:type", "auto"), ("w:w", "0")]),
            element("w:tblLook", look),
        ])
        let grid = element("w:tblGrid", [], widths.map { element("w:gridCol", [("w:w", String($0))]) })
        append(element("w:tbl", [], [properties, grid] + rows))
        // Hai bảng liền nhau thì Word gộp làm một: cách bằng một đoạn trống.
        append(WordText.paragraph(after: 0, []))
        append(signingBlock([
            WordText.run(values["{{DIA_DANH}}"] ?? LandForm.shortBlank, italic: true), WordText.run(", ngày ", italic: true),
            WordText.run(values["{{NGAY}}"] ?? "", italic: true), WordText.run(" tháng ", italic: true),
            WordText.run(values["{{THANG}}"] ?? "", italic: true), WordText.run(" năm ", italic: true),
            WordText.run(values["{{NAM}}"] ?? "", italic: true), WordText.run("\n"),
            WordText.run("Người kê khai", bold: true), WordText.run("\n"),
            WordText.run("(Người sử dụng đất/Người quản lý đất)", italic: true), WordText.run("\n"),
            WordText.run("(Ký và ghi rõ họ tên)", italic: true),
        ]))
    }

    /// Cỡ chữ của bảng thửa (nửa point): 12 pt, hàng đánh số cột 11 pt.
    private static let tableSize = 24

    /// Phần vùng chữ của từng cột bảng thửa (%), gần với bề rộng mà bản in co theo nội dung chia cho đơn thường gặp: cột số
    /// hẹp, địa chỉ và nguồn gốc rộng. Bảng vẫn co theo nội dung (Word, bản in của app); trình đọc chỉ theo lưới cột
    /// (LibreOffice) cũng ra gần như vậy thay vì tám cột bằng nhau.
    private static let parcelColumnShares: [Double] = [6.1, 9.6, 8.9, 23.8, 9.8, 8.1, 12.7, 21.0]

    /// Bề rộng (twip) từng cột bảng thửa; cột cuối nhận phần làm tròn còn lại để tổng đúng bằng vùng chữ.
    private func parcelColumnWidths() -> [Int] {
        let total = textWidth, sum = Self.parcelColumnShares.reduce(0, +)
        var widths = Self.parcelColumnShares.dropLast().map { Int((Double(total) * $0 / sum).rounded()) }
        widths.append(total - widths.reduce(0, +))
        return widths
    }

    /// Khối ký không kẻ ô rộng trọn vùng chữ: cột trái trống, cột phải là một đoạn canh giữa chứa `runs`.
    private func signingBlock(_ runs: [XMLElement]) -> XMLElement {
        let total = textWidth
        let left = Int((Double(total) * Measure.signingLeftShare).rounded()), right = total - left
        func cell(_ width: Int, _ paragraph: XMLElement) -> XMLElement {
            element("w:tc", [], [element("w:tcPr", [], [element("w:tcW", [("w:w", String(width)), ("w:type", "dxa")])]),
                                 paragraph])
        }
        let none = ["w:top", "w:left", "w:bottom", "w:right", "w:insideH", "w:insideV"].map { element($0, [("w:val", "nil")]) }
        let margins = [("w:top", 0), ("w:left", 108), ("w:bottom", 0), ("w:right", 108)].map {
            element($0.0, [("w:w", String($0.1)), ("w:type", "dxa")])
        }
        let properties = element("w:tblPr", [], [
            element("w:tblW", [("w:w", String(total)), ("w:type", "dxa")]),
            element("w:tblInd", [("w:w", "0"), ("w:type", "dxa")]),
            element("w:tblBorders", [], none),
            element("w:tblLayout", [("w:type", "fixed")]),
            element("w:tblCellMar", [], margins),
            element("w:tblLook", [("w:val", "0000")]),
        ])
        let grid = element("w:tblGrid", [], [element("w:gridCol", [("w:w", String(left))]),
                                             element("w:gridCol", [("w:w", String(right))])])
        let row = element("w:tr", [], [
            element("w:trPr", [], [element("w:cantSplit")]),
            cell(left, WordText.paragraph(after: 0, [])),
            cell(right, WordText.paragraph("center", before: 120, after: 0, runs)),
        ])
        return element("w:tbl", [], [properties, grid, row])
    }

    // MARK: Ảnh

    /// Đưa ảnh vào gói: phần `word/media/…`, quan hệ của thân tài liệu, kiểu file trong `[Content_Types].xml`. Cùng một
    /// ảnh dùng hai lần thì chỉ lưu một bản.
    private mutating func picture(_ data: Data, what: String) throws -> Picture {
        if let known = pictures[data] { return known }
        // Ảnh truyền dở từ điện thoại vẫn đọc được cỡ; phải thấy dấu kết thúc mới nhận.
        let type: (extension: String, mime: String)
        if ImageEndMarker.png(data) == .complete {
            type = ("png", "image/png")
        } else if ImageEndMarker.jpeg(data) == .complete {
            type = ("jpg", "image/jpeg")
        } else {
            throw LandFormError.brokenImage(what)
        }
        guard let source = CGImageSourceCreateWithData(data as CFData, nil), CGImageSourceGetCount(source) > 0,
              let properties = CGImageSourceCopyPropertiesAtIndex(source, 0, nil) as? [CFString: Any],
              let width = (properties[kCGImagePropertyPixelWidth] as? NSNumber)?.intValue,
              let height = (properties[kCGImagePropertyPixelHeight] as? NSNumber)?.intValue,
              width > 0, height > 0 else { throw LandFormError.brokenImage(what) }

        let relationships = try self.relationships ?? part(Self.relationshipsPart, root: "Relationships")
        let contentTypes = try self.contentTypes ?? part(Self.contentTypesPart, root: "Types")
        self.relationships = relationships
        self.contentTypes = contentTypes
        guard let links = relationships.rootElement(), let types = contentTypes.rootElement() else {
            throw LandFormError.brokenTemplate(name)
        }

        let prefix = "word/media/image"
        let taken = Set(archive.names.compactMap { name -> Int? in
            name.hasPrefix(prefix) ? Int(name.dropFirst(prefix.count).prefix { $0 != "." }) : nil
        })
        let number = (1...).first { !taken.contains($0) } ?? taken.count + 1
        let target = "media/image\(number).\(type.extension)"
        archive["word/" + target] = data

        let linkElements = (links.children ?? []).compactMap { $0 as? XMLElement }
        let ids = Set(linkElements.compactMap { $0.value("Id") })
        let id = (1...).lazy.map { "rId\($0)" }.first { !ids.contains($0) } ?? "rId\(ids.count + 1)"
        links.addChild(element(Self.qualified("Relationship", like: links),
                               [("Id", id), ("Type", Namespace.image), ("Target", target)]))

        let typeElements = (types.children ?? []).compactMap { $0 as? XMLElement }
        let declared = typeElements.contains {
            $0.localName == "Default" && $0.value("Extension")?.lowercased() == type.extension
        }
        if !declared {
            types.insertChild(element(Self.qualified("Default", like: types),
                                      [("Extension", type.extension), ("ContentType", type.mime)]), at: 0)
        }

        let picture = Picture(relationshipID: id, fileName: "image.\(type.extension)", width: width, height: height)
        pictures[data] = picture
        return picture
    }

    private func part(_ partName: String, root: String) throws -> XMLDocument {
        guard let data = archive[partName], let document = try? XMLDocument(data: data, options: Self.parsing),
              document.rootElement()?.localName == root else { throw LandFormError.brokenTemplate(name) }
        return document
    }

    /// Tên phần tử con cùng tiền tố với phần tử cha (các phần của gói thường dùng không gian tên mặc định).
    private static func qualified(_ name: String, like parent: XMLElement) -> String {
        guard let prefix = parent.prefix, !prefix.isEmpty else { return name }
        return "\(prefix):\(name)"
    }

    /// Số hiệu hình vẽ kế tiếp: lớn hơn mọi thuộc tính `id` bằng số đã có trong tài liệu.
    private mutating func nextShapeID() -> Int {
        if lastShapeID == nil, let root = document.rootElement() {
            var highest = 0
            func walk(_ node: XMLElement) {
                if let id = node.value("id"), id.allSatisfy({ $0.isASCII && $0.isNumber }), let number = Int(id) {
                    highest = max(highest, number)
                }
                for case let child as XMLElement in node.children ?? [] { walk(child) }
            }
            walk(root)
            lastShapeID = highest
        }
        let next = (lastShapeID ?? 0) + 1
        lastShapeID = next
        return next
    }

    /// Run chứa ảnh nằm trên dòng chữ (`wp:inline`), cỡ in tính bằng EMU.
    private mutating func pictureRun(_ picture: Picture, width: Int, height: Int) -> XMLElement {
        let id = nextShapeID()
        let size = [("cx", String(width)), ("cy", String(height))]
        let shape = element("pic:pic", [], [
            element("pic:nvPicPr", [], [
                element("pic:cNvPr", [("id", "0"), ("name", picture.fileName)]), element("pic:cNvPicPr"),
            ]),
            element("pic:blipFill", [], [
                element("a:blip", [("r:embed", picture.relationshipID)]),
                element("a:stretch", [], [element("a:fillRect")]),
            ]),
            element("pic:spPr", [], [
                element("a:xfrm", [], [element("a:off", [("x", "0"), ("y", "0")]), element("a:ext", size)]),
                element("a:prstGeom", [("prst", "rect")]),
            ]),
        ])
        let inline = element("wp:inline", [], [
            element("wp:extent", size),
            element("wp:docPr", [("id", String(id)), ("name", "Picture \(id)")]),
            element("wp:cNvGraphicFramePr", [], [element("a:graphicFrameLocks", [("noChangeAspect", "1")])]),
            element("a:graphic", [], [element("a:graphicData", [("uri", Namespace.picture)], [shape])]),
        ])
        // Mẫu thường khai báo sẵn wp, pic, r ở gốc; tiền tố nào gốc chưa có (hay trỏ nơi khác) thì khai báo ngay tại đây,
        // thiếu là Word báo file hỏng.
        let root = document.rootElement()
        for (prefix, uri) in [("wp", Namespace.inline), ("a", Namespace.drawing), ("pic", Namespace.picture),
                              ("r", Namespace.relationships)]
        where root?.resolveNamespace(forName: "\(prefix):x")?.stringValue != uri {
            if let declaration = XMLNode.namespace(withName: prefix, stringValue: uri) as? XMLNode {
                inline.addNamespace(declaration)
            }
        }
        return element("w:r", [], [element("w:drawing", [], [inline])])
    }

    /// Chỗ ký và họ tên (đậm) dưới dòng "(Ký, ghi rõ họ tên…)" của khối ký, canh giữa như khối đó: trong mỗi bảng, ô đầu
    /// tiên có dòng đó và chưa có ảnh. Mẫu nhiều thửa có thêm khối ký sau bảng Danh sách các thửa đất.
    ///
    /// Họ tên luôn in sẵn từ ô Họ và tên, cả khi chưa ký trong app (người dùng 12/11/2026: "phần kí điền sẵn họ và tên ở
    /// trên, bớt lại khoảng trống điền chữ kí thôi"): có ảnh chữ ký thì ảnh nằm giữa, chưa có thì chừa một khoảng trống
    /// đúng cao như ảnh để ký tay, nên tờ ký tay và tờ ký trong app dàn giống nhau. Họ tên trống thì để nguyên chỗ trống của
    /// mẫu cho người kê khai ký và viết tay.
    private mutating func placeSignature(_ data: Data?, name: String) throws {
        let tables = body.childElements("w:tbl")
        let cells = tables.map { table in
            table.childElements("w:tr").flatMap { $0.childElements("w:tc") }.first { cell in
                let text = cell.childElements("w:p").map(WordText.of(paragraph:)).joined(separator: "\n")
                return text.precomposedStringWithCanonicalMapping.contains("ghi rõ họ tên")
                    && cell.descendants("w:drawing").isEmpty
            }
        }
        guard cells.contains(where: { $0 != nil }) else { return }
        guard let data else {
            guard !name.isEmpty else { return }
            let gap = Measure.twips(millimetres: 1 + Double(Measure.signatureHeight) / Double(Measure.emuPerMillimetre))
            for case let cell? in cells {
                cell.addChild(WordText.paragraph("center", before: gap, after: 0, [WordText.run(name, bold: true)]))
            }
            return
        }
        let picture = try picture(data, what: "chữ ký")
        var height = Measure.signatureHeight
        var width = Measure.scaled(height, by: picture.width, over: picture.height)
        if width > Measure.signatureMaxWidth {
            width = Measure.signatureMaxWidth
            height = Measure.scaled(width, by: picture.height, over: picture.width)
        }
        for case let cell? in cells {
            let image = pictureRun(picture, width: width, height: height)
            cell.addChild(WordText.paragraph("center", before: Measure.twips(millimetres: 1), after: 0, [image]))
            if !name.isEmpty { cell.addChild(WordText.paragraph("center", after: 0, [WordText.run(name, bold: true)])) }
        }
    }

    /// Trang cuối: các mặt thẻ đúng cỡ thật, giữa trang, cách nhau 12 mm, như một bản photo thẻ.
    private mutating func appendCardPage(_ cards: [Data]) throws {
        guard !cards.isEmpty else { return }
        var paragraphs = [element("w:p", [], [element("w:r", [], [element("w:br", [("w:type", "page")])])])]
        for (index, card) in cards.enumerated() {
            let picture = try picture(card, what: "thẻ căn cước (ảnh \(index + 1))")
            let height = Measure.scaled(Measure.cardWidth, by: picture.height, over: picture.width)
            let image = pictureRun(picture, width: Measure.cardWidth, height: height)
            let before = Measure.twips(millimetres: index == 0 ? 6 : 12)
            paragraphs.append(WordText.paragraph("center", before: before, after: 0, [image]))
        }
        for paragraph in paragraphs { append(paragraph) }
    }
}
