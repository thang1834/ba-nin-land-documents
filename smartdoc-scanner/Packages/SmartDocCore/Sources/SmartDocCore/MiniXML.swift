import Foundation

// Cây XML thu nhỏ cho iOS. Foundation trên iOS không có `XMLDocument`, `XMLElement`, `XMLNode` (chỉ macOS có), mà
// `LandFormDocx` điền mẫu Word thẳng trên cây đó. Ở đây chỉ làm phần `LandFormDocx` dùng, cư xử như Foundation ở phần đó;
// cuối file gán tên lớp của Foundation cho các lớp này khi không phải macOS, nên `LandFormDocx` không phải sửa. macOS vẫn
// dùng lớp của Foundation.
//
// Bộ đọc tự viết chứ không dùng `XMLParser`: `attributeDict` của nó là từ điển, mất thứ tự thuộc tính và khai báo không
// gian tên, mà phần XML ghi lại phải giữ y như mẫu.

/// Một nút của cây: tài liệu, phần tử, chữ, thuộc tính, khai báo không gian tên, chú thích hay chỉ thị xử lý.
class MiniXMLNode {
    enum Kind { case document, element, text, attribute, namespace, comment, processingInstruction }

    /// Cùng tên với `XMLNode.Options` để chỗ gọi viết như nhau trên hai nền. Bộ đọc luôn giữ mọi khoảng trắng và không
    /// bao giờ nạp thực thể ngoài (DOCTYPE bị từ chối), nên hai tùy chọn chỉ để khớp chữ ký.
    struct Options: OptionSet {
        let rawValue: UInt
        static let nodePreserveWhitespace = Options(rawValue: 1 << 0)
        static let nodeLoadExternalEntitiesNever = Options(rawValue: 1 << 1)
    }

    let kind: Kind
    /// Tên có tiền tố của phần tử, thuộc tính ("w:p", "xml:space"); tiền tố của khai báo không gian tên ("" là không gian
    /// tên mặc định); đích của chỉ thị xử lý. Nil với chữ, chú thích, tài liệu.
    let name: String?
    fileprivate(set) weak var parent: MiniXMLNode?
    /// Chữ của nút chữ, chú thích; giá trị thuộc tính; URI của khai báo; phần sau đích của chỉ thị xử lý.
    fileprivate var content: String
    fileprivate var childNodes: [MiniXMLNode] = []
    fileprivate var attributeNodes: [MiniXMLNode] = []
    fileprivate var namespaceNodes: [MiniXMLNode] = []
    /// Chữ chỉ gồm khoảng trắng đọc từ file không thành nút, như Foundation: nó đi theo nút đứng ngay sau (`leadingSpace`)
    /// hay nằm cuối phần tử cha (`trailingSpace`), không có trong `children`, `childCount`, `index`, `stringValue`, nhưng
    /// vẫn được ghi ra. Nhờ vậy chỗ chèn tính theo số phần tử con (LandFormDocx làm thế) đúng cả với mẫu có thụt dòng.
    fileprivate var leadingSpace = ""
    fileprivate var trailingSpace = ""

    fileprivate init(kind: Kind, name: String? = nil, content: String = "") {
        self.kind = kind
        self.name = name
        self.content = content
    }

    /// Thuộc tính rời, gắn vào phần tử bằng `addAttribute`. Trả `Any` như Foundation.
    static func attribute(withName name: String, stringValue: String) -> Any {
        MiniXMLNode(kind: .attribute, name: name, content: stringValue)
    }

    /// Khai báo không gian tên rời (`name` là tiền tố, "" là mặc định), gắn bằng `addNamespace`. Trả `Any` như Foundation.
    static func namespace(withName name: String, stringValue: String) -> Any {
        MiniXMLNode(kind: .namespace, name: name, content: stringValue)
    }

    /// Phần tử, tài liệu: chữ của mọi nút bên dưới nối lại (như Foundation, kể cả chú thích và chỉ thị xử lý, trừ khoảng
    /// trắng không thành nút). Gán cho phần tử thì mọi con được thay bằng một nút chữ; khoảng trắng cuối phần tử ở lại.
    var stringValue: String? {
        get {
            switch kind {
            case .element, .document:
                var text = ""
                appendText(to: &text)
                return text
            default:
                return content
            }
        }
        set {
            switch kind {
            case .element:
                for child in childNodes { child.parent = nil }
                childNodes = []
                if let newValue { attach(MiniXMLNode(kind: .text, content: newValue)) }
            case .document:
                break
            default:
                content = newValue ?? ""
            }
        }
    }

    private func appendText(to text: inout String) {
        for child in childNodes {
            if child.kind == .element { child.appendText(to: &text) } else { text += child.content }
        }
    }

    /// Nil khi không có con, như Foundation.
    var children: [MiniXMLNode]? { childNodes.isEmpty ? nil : childNodes }

    var childCount: Int { childNodes.count }

    /// Chỗ của nút trong danh sách con (hay thuộc tính, khai báo) của nút cha; 0 khi chưa gắn vào đâu.
    var index: Int {
        guard let parent else { return 0 }
        let siblings = switch kind {
        case .attribute: parent.attributeNodes
        case .namespace: parent.namespaceNodes
        default: parent.childNodes
        }
        return siblings.firstIndex { $0 === self } ?? 0
    }

    /// Khoảng trắng đứng trước nút đi theo nút, như Foundation.
    func detach() {
        guard let parent else { return }
        switch kind {
        case .attribute: parent.attributeNodes.removeAll { $0 === self }
        case .namespace: parent.namespaceNodes.removeAll { $0 === self }
        default: parent.childNodes.removeAll { $0 === self }
        }
        self.parent = nil
    }

    /// Phần trước dấu hai chấm của tên, "" khi tên không có tiền tố (và với khai báo không gian tên, như Foundation).
    var prefix: String? {
        guard let name else { return nil }
        guard kind != .namespace, let colon = name.firstIndex(of: ":") else { return "" }
        return String(name[..<colon])
    }

    var localName: String? {
        guard let name else { return nil }
        guard kind != .namespace, let colon = name.firstIndex(of: ":") else { return name }
        return String(name[name.index(after: colon)...])
    }

    /// Không gian tên của phần tử hay thuộc tính có tiền tố, theo khai báo ở chính nút rồi các nút bọc ngoài; nil khi chưa
    /// khai báo. Khác Foundation: phần tử dựng mới cũng nhận URI khi đã gắn vào cây có khai báo.
    var uri: String? {
        guard let prefix else { return nil }
        let scope: MiniXMLNode?
        switch kind {
        case .element: scope = self
        case .attribute where !prefix.isEmpty: scope = parent
        default: return nil
        }
        if prefix == "xml" { return xmlNamespace }
        guard let uri = scope?.declaration(of: prefix)?.content, !uri.isEmpty else { return nil }
        return uri
    }

    /// Khai báo gần nhất của tiền tố, từ nút này lên gốc.
    fileprivate func declaration(of prefix: String) -> MiniXMLNode? {
        var node: MiniXMLNode? = self
        while let current = node {
            if let found = current.namespaceNodes.first(where: { $0.name == prefix }) { return found }
            node = current.parent
        }
        return nil
    }

    var xmlString: String {
        var out: [UInt8] = []
        write(to: &out)
        return String(decoding: out, as: UTF8.self)
    }

    /// Bản sao sâu, chưa gắn vào đâu. Trả `Any` như `NSObject.copy()`.
    func copy() -> Any { duplicate() }

    fileprivate func duplicate() -> MiniXMLNode {
        let copy = MiniXMLNode(kind: kind, name: name, content: content)
        copy.copyContents(of: self)
        return copy
    }

    fileprivate func copyContents(of source: MiniXMLNode) {
        leadingSpace = source.leadingSpace
        trailingSpace = source.trailingSpace
        for node in source.namespaceNodes { adopt(node.duplicate(), into: \.namespaceNodes) }
        for node in source.attributeNodes { adopt(node.duplicate(), into: \.attributeNodes) }
        for node in source.childNodes { adopt(node.duplicate(), into: \.childNodes) }
    }

    fileprivate func adopt(_ node: MiniXMLNode, into list: ReferenceWritableKeyPath<MiniXMLNode, [MiniXMLNode]>) {
        node.parent = self
        self[keyPath: list].append(node)
    }

    /// Gắn con vào cuối, không kiểm: chỉ bộ đọc và các lớp trong file này dùng.
    fileprivate func attach(_ child: MiniXMLNode) { adopt(child, into: \.childNodes) }

    fileprivate func write(to out: inout [UInt8]) {
        switch kind {
        case .text:
            Self.escape(content, into: &out, quoted: false)
        case .attribute:
            out += (name ?? "").utf8
            out += "=\"".utf8
            Self.escape(content, into: &out, quoted: true)
            out += "\"".utf8
        case .namespace:
            out += "xmlns".utf8
            if let name, !name.isEmpty { out += ":\(name)".utf8 }
            out += "=\"".utf8
            Self.escape(content, into: &out, quoted: true)
            out += "\"".utf8
        case .comment:
            out += "<!--\(content)-->".utf8
        case .processingInstruction:
            out += "<?\(name ?? "")".utf8
            if !content.isEmpty { out += " \(content)".utf8 }
            out += "?>".utf8
        case .element, .document:
            writeChildren(to: &out)
        }
    }

    fileprivate func writeChildren(to out: inout [UInt8]) {
        for child in childNodes {
            Self.escape(child.leadingSpace, into: &out, quoted: false)
            child.write(to: &out)
        }
        Self.escape(trailingSpace, into: &out, quoted: false)
    }

    /// Chữ: `&`, `<`, `>`, và CR (đọc lại không thì thành LF). Giá trị thuộc tính: thêm `"`, tab và xuống dòng thành mã
    /// ký tự, vì bộ đọc đổi tab, xuống dòng nằm trần trong giá trị thành dấu cách.
    private static func escape(_ text: String, into out: inout [UInt8], quoted: Bool) {
        for byte in text.utf8 {
            switch byte {
            case UInt8(ascii: "&"): out += "&amp;".utf8
            case UInt8(ascii: "<"): out += "&lt;".utf8
            case UInt8(ascii: ">"): out += "&gt;".utf8
            case UInt8(ascii: "\r"): out += "&#13;".utf8
            case UInt8(ascii: "\"") where quoted: out += "&quot;".utf8
            case UInt8(ascii: "\t") where quoted: out += "&#9;".utf8
            case UInt8(ascii: "\n") where quoted: out += "&#10;".utf8
            default: out.append(byte)
            }
        }
    }
}

/// Phần tử. Thuộc tính và khai báo không gian tên giữ đúng thứ tự đọc vào hay thêm vào; khi ghi, khai báo đứng trước.
final class MiniXMLElement: MiniXMLNode {
    init(name: String) {
        super.init(kind: .element, name: name)
    }

    convenience init(name: String, stringValue: String?) {
        self.init(name: name)
        if let stringValue { self.stringValue = stringValue }
    }

    var attributes: [MiniXMLNode]? { attributeNodes.isEmpty ? nil : attributeNodes }

    var namespaces: [MiniXMLNode]? { namespaceNodes.isEmpty ? nil : namespaceNodes }

    /// Thuộc tính cùng tên đã có thì bị thay tại chỗ, như Foundation.
    func addAttribute(_ attribute: MiniXMLNode) {
        guard attribute.kind == .attribute else {
            assertionFailure("addAttribute nhận nút không phải thuộc tính")
            return
        }
        attribute.detach()
        attribute.parent = self
        if let same = attributeNodes.firstIndex(where: { $0.name == attribute.name }) {
            attributeNodes[same].parent = nil
            attributeNodes[same] = attribute
        } else {
            attributeNodes.append(attribute)
        }
    }

    /// Khai báo cùng tiền tố đã có thì bị thay tại chỗ, như Foundation.
    func addNamespace(_ namespace: MiniXMLNode) {
        guard namespace.kind == .namespace else {
            assertionFailure("addNamespace nhận nút không phải khai báo không gian tên")
            return
        }
        namespace.detach()
        namespace.parent = self
        if let same = namespaceNodes.firstIndex(where: { $0.name == namespace.name }) {
            namespaceNodes[same].parent = nil
            namespaceNodes[same] = namespace
        } else {
            namespaceNodes.append(namespace)
        }
    }

    /// Khai báo của tiền tố trong `name` ("wp:x" → "wp"; không tiền tố → không gian tên mặc định), tìm ở phần tử này rồi
    /// lên gốc. Tiền tố `xml` luôn có, không cần khai báo.
    func resolveNamespace(forName name: String) -> MiniXMLNode? {
        let prefix = name.firstIndex(of: ":").map { String(name[..<$0]) } ?? ""
        if prefix == "xml" { return MiniXMLNode(kind: .namespace, name: "xml", content: xmlNamespace) }
        return declaration(of: prefix)
    }

    func addChild(_ child: MiniXMLNode) {
        insertChild(child, at: childNodes.count)
    }

    /// Nút đang thuộc chỗ khác thì được gỡ ra trước (Foundation thì dừng chương trình).
    func insertChild(_ child: MiniXMLNode, at index: Int) {
        guard canAdopt(child) else { return }
        var index = index
        if child.parent === self, let old = childNodes.firstIndex(where: { $0 === child }), old < index { index -= 1 }
        child.detach()
        child.parent = self
        childNodes.insert(child, at: index)
    }

    func replaceChild(at index: Int, with node: MiniXMLNode) {
        let old = childNodes[index]
        guard old !== node, canAdopt(node) else { return }
        node.detach()
        // Gỡ `node` khỏi chính phần tử này thì chỗ của nút cũ dịch đi.
        guard let at = childNodes.firstIndex(where: { $0 === old }) else { return }
        old.parent = nil
        node.parent = self
        childNodes[at] = node
    }

    func removeChild(at index: Int) {
        childNodes.remove(at: index).parent = nil
    }

    /// Chỉ phần tử, chữ, chú thích, chỉ thị xử lý làm con được, và không nút nào thành con của chính nó hay của con cháu nó.
    private func canAdopt(_ child: MiniXMLNode) -> Bool {
        guard [.element, .text, .comment, .processingInstruction].contains(child.kind) else {
            assertionFailure("nút loại \(child.kind) không làm con của phần tử được")
            return false
        }
        var node: MiniXMLNode? = self
        while let current = node {
            guard current !== child else {
                assertionFailure("nút không thể nằm trong chính nó")
                return false
            }
            node = current.parent
        }
        return true
    }

    fileprivate override func duplicate() -> MiniXMLNode {
        let copy = MiniXMLElement(name: name ?? "")
        copy.copyContents(of: self)
        return copy
    }

    fileprivate override func write(to out: inout [UInt8]) {
        let name = (self.name ?? "").utf8
        out += "<".utf8
        out += name
        for node in namespaceNodes + attributeNodes {
            out += " ".utf8
            node.write(to: &out)
        }
        guard !childNodes.isEmpty || !trailingSpace.isEmpty else {
            out += "/>".utf8
            return
        }
        out += ">".utf8
        writeChildren(to: &out)
        out += "</".utf8
        out += name
        out += ">".utf8
    }
}

/// Tài liệu: khai báo `<?xml …?>`, phần tử gốc, và chú thích, chỉ thị xử lý quanh gốc.
final class MiniXMLDocument: MiniXMLNode {
    /// Khai báo ghi ra khi file gốc không có: dạng Word ghi.
    private static let standardDeclaration = #"<?xml version="1.0" encoding="UTF-8" standalone="yes"?>"#
    /// Dòng `<?xml …?>` của file gốc, ghi lại nguyên văn.
    fileprivate var declaration: String?

    /// Đọc XML UTF-8 (bỏ qua BOM). XML hỏng, có DOCTYPE, thực thể lạ hay tiền tố chưa khai báo thì báo lỗi.
    init(data: Data, options: Options = []) throws {
        super.init(kind: .document)
        var parser = try MiniXMLParser(data)
        try parser.parse(into: self)
    }

    fileprivate init(declaration: String?) {
        self.declaration = declaration
        super.init(kind: .document)
    }

    func rootElement() -> MiniXMLElement? {
        childNodes.lazy.compactMap { $0 as? MiniXMLElement }.first
    }

    var xmlData: Data {
        var out: [UInt8] = []
        write(to: &out)
        return Data(out)
    }

    fileprivate override func duplicate() -> MiniXMLNode {
        let copy = MiniXMLDocument(declaration: declaration)
        copy.copyContents(of: self)
        return copy
    }

    fileprivate override func write(to out: inout [UInt8]) {
        out += (declaration ?? Self.standardDeclaration).utf8
        writeChildren(to: &out)
    }
}

/// XML đọc hỏng: chỗ hỏng (byte, tính sau BOM) và lý do.
struct MiniXMLError: Error, CustomStringConvertible {
    let offset: Int
    let reason: String

    var description: String { "XML hỏng ở byte \(offset): \(reason)" }
}

/// Không gian tên của tiền tố `xml` (`xml:space`), có sẵn không cần khai báo.
private let xmlNamespace = "http://www.w3.org/XML/1998/namespace"

/// Bộ đọc XML 1.0 có không gian tên, đủ cho các phần XML của file Word: giữ nguyên chữ (cả khoảng trắng), thứ tự thuộc tính
/// và khai báo; chú thích, chỉ thị xử lý giữ lại, CDATA đọc thành chữ. Chặt như Foundation: XML hỏng là lỗi, không đoán.
private struct MiniXMLParser {
    /// Lồng sâu hơn thì coi là hỏng (như giới hạn mặc định của libxml2): file Word thật chỉ sâu vài chục tầng, và ghi, chép
    /// cây đều đệ quy.
    private static let maxDepth = 256
    private let bytes: [UInt8]
    private var at = 0

    init(_ data: Data) throws {
        var bytes = [UInt8](data)
        if bytes.starts(with: [0xEF, 0xBB, 0xBF]) { bytes.removeFirst(3) }
        guard String(validating: bytes, as: UTF8.self) != nil else {
            throw MiniXMLError(offset: 0, reason: "không phải UTF-8")
        }
        // Xuống dòng CRLF hay CR đọc thành LF, như mọi bộ đọc XML.
        if bytes.contains(Byte.cr) {
            var normalized: [UInt8] = []
            normalized.reserveCapacity(bytes.count)
            var i = 0
            while i < bytes.count {
                if bytes[i] == Byte.cr {
                    normalized.append(Byte.lf)
                    if i + 1 < bytes.count, bytes[i + 1] == Byte.lf { i += 1 }
                } else {
                    normalized.append(bytes[i])
                }
                i += 1
            }
            bytes = normalized
        }
        // Ký tự điều khiển (trừ tab, xuống dòng) và U+FFFE, U+FFFF không được có trong XML 1.0.
        for i in bytes.indices {
            let byte = bytes[i]
            if byte < 0x20, byte != Byte.tab, byte != Byte.lf {
                throw MiniXMLError(offset: i, reason: "ký tự điều khiển \(byte)")
            }
            if byte == 0xEF, i + 2 < bytes.count, bytes[i + 1] == 0xBF, bytes[i + 2] >= 0xBE {
                throw MiniXMLError(offset: i, reason: "ký tự U+FFFE hay U+FFFF")
            }
        }
        self.bytes = bytes
    }

    mutating func parse(into document: MiniXMLDocument) throws {
        if starts(with: "<?xml"), at + 5 < bytes.count, Self.isSpace(bytes[at + 5]) {
            guard let end = find("?>") else { throw fail("khai báo <?xml chưa đóng") }
            let declaration = String(decoding: bytes[at..<(end + 2)], as: UTF8.self)
            if let encoding = Self.encoding(in: declaration), !["utf-8", "utf8"].contains(encoding.lowercased()) {
                throw fail("chỉ đọc UTF-8, khai báo là \(encoding)")
            }
            document.declaration = declaration
            at = end + 2
        }
        var root: MiniXMLElement?
        while true {
            skipSpace()
            guard at < bytes.count else { break }
            guard bytes[at] == Byte.lt else { throw fail("chữ nằm ngoài phần tử gốc") }
            if starts(with: "<!--") {
                document.attach(try comment())
            } else if starts(with: "<?") {
                document.attach(try instruction())
            } else if starts(with: "<!") {
                throw fail("không nhận DOCTYPE hay khai báo khác")
            } else {
                guard root == nil else { throw fail("có hơn một phần tử gốc") }
                let element = try tree()
                document.attach(element)
                root = element
            }
        }
        guard root != nil else { throw fail("không có phần tử gốc") }
    }

    /// Phần tử gốc cùng mọi thứ bên trong, đọc bằng vòng lặp với ngăn xếp chứ không đệ quy.
    private mutating func tree() throws -> MiniXMLElement {
        let (root, closed) = try startTag(in: nil)
        guard !closed else { return root }
        var open = [root]
        var text: [UInt8] = []
        while let current = open.last {
            guard at < bytes.count else { throw fail("thẻ <\(current.name ?? "")> chưa đóng") }
            if bytes[at] != Byte.lt {
                try readText(into: &text)
                continue
            }
            if starts(with: "<![CDATA[") {
                try readCDATA(into: &text)
                continue
            }
            // Chữ, mã ký tự và CDATA liền nhau thành một nút chữ; chỉ gồm khoảng trắng thì không thành nút mà đi theo nút kế
            // tiếp, hay nằm cuối phần tử khi gặp thẻ đóng.
            var space = ""
            if !text.isEmpty {
                let content = String(decoding: text, as: UTF8.self)
                if text.allSatisfy(Self.isSpace) {
                    space = content
                } else {
                    current.attach(MiniXMLNode(kind: .text, content: content))
                }
                text.removeAll(keepingCapacity: true)
            }
            if starts(with: "</") {
                at += 2
                let name = try readName()
                skipSpace()
                try expect(Byte.gt)
                guard name == current.name else { throw fail("thẻ đóng </\(name)> không khớp <\(current.name ?? "")>") }
                current.trailingSpace = space
                open.removeLast()
            } else if starts(with: "<!--") {
                let node = try comment()
                node.leadingSpace = space
                current.attach(node)
            } else if starts(with: "<?") {
                let node = try instruction()
                node.leadingSpace = space
                current.attach(node)
            } else if starts(with: "<!") {
                throw fail("không nhận khai báo trong phần tử")
            } else {
                let (child, closed) = try startTag(in: current)
                child.leadingSpace = space
                if !closed {
                    open.append(child)
                    guard open.count <= Self.maxDepth else { throw fail("lồng quá \(Self.maxDepth) tầng") }
                }
            }
        }
        return root
    }

    /// Thẻ mở `<tên thuộc-tính…>` hay `<tên …/>`; phần tử đã gắn vào `parent`. `closed`: thẻ tự đóng.
    private mutating func startTag(in parent: MiniXMLElement?) throws -> (MiniXMLElement, closed: Bool) {
        at += 1
        let element = MiniXMLElement(name: try readName())
        parent?.attach(element)
        var names = Set<String>()
        var closed = false
        while true {
            let spaced = skipSpace()
            guard at < bytes.count else { throw fail("thẻ <\(element.name ?? "")> chưa đóng") }
            if bytes[at] == Byte.gt {
                at += 1
                break
            }
            if starts(with: "/>") {
                at += 2
                closed = true
                break
            }
            guard spaced else { throw fail("thiếu khoảng trắng trước thuộc tính") }
            let name = try readName()
            skipSpace()
            try expect(Byte.equals)
            skipSpace()
            let value = try readAttributeValue()
            guard names.insert(name).inserted else { throw fail("thuộc tính \(name) lặp lại") }
            if name == "xmlns" || name.hasPrefix("xmlns:") {
                let prefix = name == "xmlns" ? "" : String(name.dropFirst(6))
                // `xmlns:p=""` chỉ hợp lệ ở XML 1.1; `xmlns` và `xml` là tiền tố dành sẵn.
                guard prefix != "xmlns", prefix.isEmpty || !value.isEmpty,
                      (prefix == "xml") == (value == xmlNamespace) else { throw fail("khai báo \(name) không hợp lệ") }
                element.adopt(MiniXMLNode(kind: .namespace, name: prefix, content: value), into: \.namespaceNodes)
            } else {
                element.adopt(MiniXMLNode(kind: .attribute, name: name, content: value), into: \.attributeNodes)
            }
        }
        // Tiền tố chưa khai báo thì Foundation cũng từ chối.
        for node in [element] + element.attributeNodes {
            guard let prefix = node.prefix, !prefix.isEmpty, prefix != "xml" else { continue }
            guard prefix != "xmlns", element.declaration(of: prefix) != nil else {
                throw fail("tiền tố \(prefix) chưa khai báo")
            }
        }
        return (element, closed)
    }

    /// Tên XML; có tiền tố thì đúng một dấu hai chấm, hai bên không rỗng.
    private mutating func readName() throws -> String {
        let start = at
        while at < bytes.count, Self.isNameByte(bytes[at], first: at == start) { at += 1 }
        guard at > start else { throw fail("thiếu tên") }
        let name = bytes[start..<at]
        let colons = name.reduce(0) { $0 + ($1 == Byte.colon ? 1 : 0) }
        guard colons == 0 || (colons == 1 && name.first != Byte.colon && name.last != Byte.colon) else {
            throw fail("tên có tiền tố hỏng")
        }
        return String(decoding: name, as: UTF8.self)
    }

    private mutating func readAttributeValue() throws -> String {
        guard at < bytes.count, bytes[at] == Byte.quote || bytes[at] == Byte.apostrophe else {
            throw fail("giá trị thuộc tính phải nằm trong ngoặc")
        }
        let quote = bytes[at]
        at += 1
        var value: [UInt8] = []
        while true {
            guard at < bytes.count else { throw fail("giá trị thuộc tính chưa đóng") }
            let byte = bytes[at]
            switch byte {
            case quote:
                at += 1
                return String(decoding: value, as: UTF8.self)
            case Byte.lt:
                throw fail("dấu < trong giá trị thuộc tính")
            case Byte.amp:
                try readReference(into: &value)
            case Byte.tab, Byte.lf:
                // Tab, xuống dòng nằm trần trong giá trị đọc thành dấu cách; viết bằng mã ký tự thì giữ.
                value.append(Byte.space)
                at += 1
            default:
                value.append(byte)
                at += 1
            }
        }
    }

    /// Chữ tới dấu `<` kế tiếp, giải mã thực thể; `]]>` không được nằm trần trong chữ.
    private mutating func readText(into text: inout [UInt8]) throws {
        var brackets = 0
        while at < bytes.count, bytes[at] != Byte.lt {
            let byte = bytes[at]
            if byte == Byte.amp {
                try readReference(into: &text)
                brackets = 0
                continue
            }
            if byte == Byte.gt, brackets >= 2 { throw fail("]]> nằm trong chữ") }
            brackets = byte == Byte.closeBracket ? brackets + 1 : 0
            text.append(byte)
            at += 1
        }
    }

    private mutating func readCDATA(into text: inout [UInt8]) throws {
        at += 9
        guard let end = find("]]>") else { throw fail("CDATA chưa đóng") }
        text += bytes[at..<end]
        at = end + 3
    }

    /// `&amp;`, `&lt;`, `&gt;`, `&quot;`, `&apos;` và mã ký tự `&#…;`, `&#x…;`. Thực thể khác cần DTD, mà DTD không được
    /// đọc, nên là lỗi.
    private mutating func readReference(into out: inout [UInt8]) throws {
        guard let end = bytes[at...].prefix(32).firstIndex(of: Byte.semicolon) else { throw fail("thực thể thiếu dấu ;") }
        let name = bytes[(at + 1)..<end]
        switch String(decoding: name, as: UTF8.self) {
        case "amp": out.append(Byte.amp)
        case "lt": out.append(Byte.lt)
        case "gt": out.append(Byte.gt)
        case "quot": out.append(Byte.quote)
        case "apos": out.append(Byte.apostrophe)
        default:
            guard name.first == Byte.hash else { throw fail("thực thể &\(String(decoding: name, as: UTF8.self)); không có") }
            let hex = name.dropFirst().first == UInt8(ascii: "x")
            let digits = name.dropFirst(hex ? 2 : 1)
            var value: UInt32 = 0
            for digit in digits {
                let number: UInt32
                switch digit {
                case UInt8(ascii: "0")...UInt8(ascii: "9"): number = UInt32(digit - UInt8(ascii: "0"))
                case UInt8(ascii: "a")...UInt8(ascii: "f") where hex: number = UInt32(digit - UInt8(ascii: "a") + 10)
                case UInt8(ascii: "A")...UInt8(ascii: "F") where hex: number = UInt32(digit - UInt8(ascii: "A") + 10)
                default: throw fail("mã ký tự hỏng")
                }
                value = value * (hex ? 16 : 10) + number
                guard value <= 0x10FFFF else { throw fail("mã ký tự quá lớn") }
            }
            guard !digits.isEmpty, Self.isCharacter(value), let scalar = Unicode.Scalar(value) else {
                throw fail("mã ký tự không được phép trong XML")
            }
            out += String(scalar).utf8
        }
        at = end + 1
    }

    private mutating func comment() throws -> MiniXMLNode {
        at += 4
        // "--" chỉ được có ở dấu đóng.
        guard let end = find("--"), end + 2 < bytes.count, bytes[end + 2] == Byte.gt else { throw fail("chú thích hỏng") }
        let node = MiniXMLNode(kind: .comment, content: String(decoding: bytes[at..<end], as: UTF8.self))
        at = end + 3
        return node
    }

    private mutating func instruction() throws -> MiniXMLNode {
        at += 2
        let target = try readName()
        guard target.lowercased() != "xml" else { throw fail("khai báo <?xml chỉ được ở đầu file") }
        let spaced = skipSpace()
        guard let end = find("?>"), spaced || end == at else { throw fail("chỉ thị xử lý hỏng") }
        let node = MiniXMLNode(kind: .processingInstruction, name: target,
                               content: String(decoding: bytes[at..<end], as: UTF8.self))
        at = end + 2
        return node
    }

    // MARK: Byte

    private func starts(with literal: StaticString) -> Bool {
        literal.withUTF8Buffer { prefix in
            at + prefix.count <= bytes.count && bytes[at..<(at + prefix.count)].elementsEqual(prefix)
        }
    }

    /// Chỗ đầu tiên từ `at` có `literal`.
    private func find(_ literal: StaticString) -> Int? {
        literal.withUTF8Buffer { pattern in
            guard let first = pattern.first else { return nil }
            var i = at
            while i + pattern.count <= bytes.count {
                if bytes[i] == first, bytes[i..<(i + pattern.count)].elementsEqual(pattern) { return i }
                i += 1
            }
            return nil
        }
    }

    @discardableResult
    private mutating func skipSpace() -> Bool {
        let start = at
        while at < bytes.count, Self.isSpace(bytes[at]) { at += 1 }
        return at > start
    }

    private mutating func expect(_ byte: UInt8) throws {
        guard at < bytes.count, bytes[at] == byte else { throw fail("thiếu \"\(Character(Unicode.Scalar(byte)))\"") }
        at += 1
    }

    private func fail(_ reason: String) -> MiniXMLError { MiniXMLError(offset: at, reason: reason) }

    /// Khoảng trắng của XML. CR trần đã thành LF từ đầu, nhưng `&#13;` vẫn cho ra CR.
    private static func isSpace(_ byte: UInt8) -> Bool {
        byte == Byte.space || byte == Byte.tab || byte == Byte.lf || byte == Byte.cr
    }

    /// Byte được có trong tên: chữ Latin, `_`, `:`, mọi byte của ký tự ngoài ASCII; không đứng đầu thì thêm số, `-`, `.`.
    private static func isNameByte(_ byte: UInt8, first: Bool) -> Bool {
        switch byte {
        case UInt8(ascii: "a")...UInt8(ascii: "z"), UInt8(ascii: "A")...UInt8(ascii: "Z"), UInt8(ascii: "_"),
             UInt8(ascii: ":"), 0x80...:
            return true
        case UInt8(ascii: "0")...UInt8(ascii: "9"), UInt8(ascii: "-"), UInt8(ascii: "."):
            return !first
        default:
            return false
        }
    }

    /// Ký tự được phép trong XML 1.0.
    private static func isCharacter(_ value: UInt32) -> Bool {
        value == 0x9 || value == 0xA || value == 0xD || (0x20...0xD7FF).contains(value)
            || (0xE000...0xFFFD).contains(value) || (0x10000...0x10FFFF).contains(value)
    }

    /// Bảng mã trong khai báo `<?xml … encoding="…"?>`.
    private static func encoding(in declaration: String) -> String? {
        guard let range = declaration.range(of: #"encoding\s*=\s*("[^"]*"|'[^']*')"#, options: .regularExpression) else {
            return nil
        }
        return String(declaration[range].drop { $0 != "\"" && $0 != "'" }.dropFirst().dropLast())
    }

    private enum Byte {
        static let tab = UInt8(ascii: "\t")
        static let lf = UInt8(ascii: "\n")
        static let cr = UInt8(ascii: "\r")
        static let space = UInt8(ascii: " ")
        static let quote = UInt8(ascii: "\"")
        static let apostrophe = UInt8(ascii: "'")
        static let amp = UInt8(ascii: "&")
        static let hash = UInt8(ascii: "#")
        static let lt = UInt8(ascii: "<")
        static let gt = UInt8(ascii: ">")
        static let equals = UInt8(ascii: "=")
        static let colon = UInt8(ascii: ":")
        static let semicolon = UInt8(ascii: ";")
        static let closeBracket = UInt8(ascii: "]")
    }
}

#if !os(macOS)
// LandFormDocx viết theo tên lớp của Foundation; ngoài macOS các tên đó trỏ về cây thu nhỏ ở trên.
typealias XMLNode = MiniXMLNode
typealias XMLElement = MiniXMLElement
typealias XMLDocument = MiniXMLDocument
#endif
