import Foundation
import Testing
@testable import SmartDocCore

/// `MiniXML` thay cây XML của Foundation cho `LandFormDocx` trên iOS. Thử từng thao tác `LandFormDocx` dùng, và trên macOS
/// so với `XMLDocument` của Foundation trên chính các phần XML của mẫu đơn.
@Suite struct MiniXMLTests {
    private static let parsing: MiniXMLNode.Options = [.nodePreserveWhitespace, .nodeLoadExternalEntitiesNever]
    private static let standardDeclaration = #"<?xml version="1.0" encoding="UTF-8" standalone="yes"?>"#
    private static let xmlNamespace = "http://www.w3.org/XML/1998/namespace"
    static let word = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
    static let inline = "http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing"
    static let drawing = "http://schemas.openxmlformats.org/drawingml/2006/main"

    private static func document(_ xml: String) throws -> MiniXMLDocument {
        try MiniXMLDocument(data: Data(xml.utf8), options: parsing)
    }

    private static func root(_ xml: String) throws -> MiniXMLElement {
        try #require(try document(xml).rootElement())
    }

    static func elements(_ node: MiniXMLNode) -> [MiniXMLElement] {
        (node.children ?? []).compactMap { $0 as? MiniXMLElement }
    }

    static func all(_ name: String, in node: MiniXMLNode) -> [MiniXMLElement] {
        elements(node).flatMap { ($0.name == name ? [$0] : []) + all(name, in: $0) }
    }

    static func attribute(_ name: String, _ value: String) throws -> MiniXMLNode {
        try #require(MiniXMLNode.attribute(withName: name, stringValue: value) as? MiniXMLNode)
    }

    static func namespace(_ prefix: String, _ uri: String) throws -> MiniXMLNode {
        try #require(MiniXMLNode.namespace(withName: prefix, stringValue: uri) as? MiniXMLNode)
    }

    // MARK: Thao tác LandFormDocx dùng

    @Test func insertChildAtTheStartInTheMiddleAndBeforeTheSection() throws {
        let p = try Self.root("<p><a/><c/></p>")
        let b = MiniXMLElement(name: "b")
        p.insertChild(b, at: 1)
        let z = MiniXMLElement(name: "z")
        p.insertChild(z, at: 0)
        #expect(p.xmlString == "<p><z/><a/><b/><c/></p>")
        #expect(b.index == 2)
        #expect(z.index == 0)
        #expect(b.parent === p)

        // Nút đang thuộc chỗ khác thì được gỡ ra trước khi chèn.
        let other = try Self.root("<q><d/></q>")
        let d = try #require(other.children?.first)
        p.insertChild(d, at: 1)
        #expect(other.children == nil)
        #expect(p.xmlString == "<p><z/><d/><a/><b/><c/></p>")
        // Dời trong cùng phần tử: "chèn ở 3" là đứng trước nút đang ở chỗ 3.
        p.insertChild(z, at: 3)
        #expect(p.xmlString == "<p><d/><a/><z/><b/><c/></p>")
        p.addChild(d)
        #expect(p.xmlString == "<p><a/><z/><b/><c/><d/></p>")

        // Khối mới của LandFormDocx đứng trước `w:sectPr` cuối thân.
        let body = try Self.root(#"<w:body xmlns:w="urn:w"><w:p/><w:sectPr/></w:body>"#)
        let section = try #require(Self.elements(body).last)
        body.insertChild(MiniXMLElement(name: "w:tbl"), at: section.index)
        body.insertChild(MiniXMLElement(name: "w:p"), at: section.index)
        #expect(body.xmlString == #"<w:body xmlns:w="urn:w"><w:p/><w:tbl/><w:p/><w:sectPr/></w:body>"#)
    }

    @Test func replaceChildPutsTheNewNodeInPlace() throws {
        let format = try Self.root(#"<w:pPr xmlns:w="urn:w"><w:spacing w:after="0"/><w:jc w:val="both"/><w:rPr/></w:pPr>"#)
        let old = try #require(Self.elements(format).first { $0.name == "w:jc" })
        let jc = MiniXMLElement(name: "w:jc")
        jc.addAttribute(try Self.attribute("w:val", "left"))
        format.replaceChild(at: old.index, with: jc)
        #expect(format.xmlString == #"<w:pPr xmlns:w="urn:w"><w:spacing w:after="0"/><w:jc w:val="left"/><w:rPr/></w:pPr>"#)
        #expect(old.parent == nil)
        #expect(jc.parent === format)
        #expect(jc.index == 1)

        // Thay bằng một con khác của chính phần tử: con đó rời chỗ cũ.
        let spacing = Self.elements(format)[0]
        format.replaceChild(at: 2, with: spacing)
        #expect(format.xmlString == #"<w:pPr xmlns:w="urn:w"><w:jc w:val="left"/><w:spacing w:after="0"/></w:pPr>"#)
        format.removeChild(at: 0)
        #expect(jc.parent == nil)
        #expect(format.xmlString == #"<w:pPr xmlns:w="urn:w"><w:spacing w:after="0"/></w:pPr>"#)
    }

    @Test func detachRemovesTheNodeAndChildrenIsNilWhenEmpty() throws {
        let run = try Self.root(#"<w:r xmlns:w="urn:w"><w:rPr><w:b/></w:rPr><w:t>a</w:t><w:br/>b</w:r>"#)
        // Cách LandFormDocx bỏ mọi con trừ phần định dạng.
        for child in run.children ?? [] where child.name != "w:rPr" { child.detach() }
        #expect(run.xmlString == #"<w:r xmlns:w="urn:w"><w:rPr><w:b/></w:rPr></w:r>"#)
        let format = try #require(run.children?.first)
        format.detach()
        format.detach()
        #expect(format.parent == nil)
        #expect(format.index == 0)
        #expect(run.children == nil)
        #expect(run.childCount == 0)
        #expect(run.xmlString == #"<w:r xmlns:w="urn:w"/>"#)

        let t = try Self.root(#"<t a="1" b="2"/>"#)
        try #require(t.attributes?.first).detach()
        #expect(t.xmlString == #"<t b="2"/>"#)
        try #require(t.attributes?.first).detach()
        #expect(t.attributes == nil)
    }

    @Test func copyIsDeepAndDetached() throws {
        let paragraph = try Self.root(
            #"<w:p xmlns:w="urn:w"><w:r><w:rPr><w:rFonts w:ascii="Times"/><w:sz w:val="26"/></w:rPr><w:t>Kính gửi</w:t></w:r></w:p>"#)
        let run = Self.elements(paragraph)[0]
        let format = Self.elements(run)[0]
        // Đúng cách LandFormDocx dựng run đậm cho nơi nhận: chép `w:rPr`, chèn `w:b` sau kiểu và phông.
        let copy = try #require(format.copy() as? MiniXMLElement)
        #expect(copy !== format)
        #expect(copy.parent == nil)
        #expect(copy.xmlString == format.xmlString)
        let at = Self.elements(copy).prefix { ["w:rStyle", "w:rFonts"].contains($0.name ?? "") }.count
        copy.insertChild(MiniXMLElement(name: "w:b"), at: at)
        try #require(Self.elements(copy).last).addAttribute(try Self.attribute("w:val", "24"))
        let name = MiniXMLElement(name: "w:r")
        name.addChild(MiniXMLElement(name: "w:rPr"))
        Self.elements(name).first?.detach()
        name.insertChild(copy, at: 0)
        paragraph.addChild(name)
        #expect(format.xmlString == #"<w:rPr><w:rFonts w:ascii="Times"/><w:sz w:val="26"/></w:rPr>"#)
        #expect(copy.xmlString == #"<w:rPr><w:rFonts w:ascii="Times"/><w:b/><w:sz w:val="24"/></w:rPr>"#)
        #expect(copy.attributes == nil)
        #expect(Self.elements(copy)[0].attributes?.first !== Self.elements(format)[0].attributes?.first)

        // Chép cả khai báo của chính phần tử, và cả tài liệu.
        let document = try Self.document(#"<?xml version="1.0"?><w:p xmlns:w="urn:w" w:a="1"><w:t>x</w:t></w:p>"#)
        let root = try #require(document.rootElement())
        let rootCopy = try #require(root.copy() as? MiniXMLElement)
        #expect(rootCopy.xmlString == root.xmlString)
        #expect(rootCopy.resolveNamespace(forName: "w:t")?.stringValue == "urn:w")
        let documentCopy = try #require(document.copy() as? MiniXMLDocument)
        #expect(documentCopy.xmlData == document.xmlData)
        documentCopy.rootElement()?.addChild(MiniXMLElement(name: "w:br"))
        #expect(documentCopy.xmlData != document.xmlData)
        #expect(root.childCount == 1)
    }

    @Test func addAttributeReplacesTheSameNameInPlace() throws {
        let width = MiniXMLElement(name: "w:tcW")
        for (key, value) in [("w:type", "dxa"), ("w:w", "100"), ("w:type", "auto")] {
            width.addAttribute(try Self.attribute(key, value))
        }
        #expect(width.xmlString == #"<w:tcW w:type="auto" w:w="100"/>"#)
        #expect(width.attributes?.count == 2)
        #expect(width.attributes?.map(\.index) == [0, 1])

        // Thuộc tính đang thuộc phần tử khác thì được dời sang.
        let other = MiniXMLElement(name: "x")
        let moved = try #require(width.attributes?.last)
        other.addAttribute(moved)
        #expect(width.xmlString == #"<w:tcW w:type="auto"/>"#)
        #expect(other.xmlString == #"<x w:w="100"/>"#)
        #expect(moved.parent === other)
    }

    @Test func namespacesResolveThroughAncestors() throws {
        let document = try Self.document(#"<w:document xmlns:w="urn:w" xmlns:r="urn:r"><w:body><w:p/></w:body></w:document>"#)
        let root = try #require(document.rootElement())
        let paragraph = try #require(Self.all("w:p", in: root).first)
        #expect(paragraph.resolveNamespace(forName: "w:x")?.stringValue == "urn:w")
        #expect(root.resolveNamespace(forName: "wp:x") == nil)
        #expect(root.resolveNamespace(forName: "x") == nil)

        // Như ảnh của LandFormDocx: tiền tố gốc chưa có thì khai báo ngay tại `wp:inline`.
        let inline = MiniXMLElement(name: "wp:inline")
        for (prefix, uri) in [("wp", "urn:wp"), ("r", "urn:r")]
        where root.resolveNamespace(forName: "\(prefix):x")?.stringValue != uri {
            inline.addNamespace(try Self.namespace(prefix, uri))
        }
        let extent = MiniXMLElement(name: "wp:extent")
        inline.addChild(extent)
        paragraph.addChild(inline)
        #expect(inline.namespaces?.count == 1)
        #expect(extent.resolveNamespace(forName: "wp:extent")?.stringValue == "urn:wp")
        #expect(extent.resolveNamespace(forName: "r:id")?.stringValue == "urn:r")
        #expect(root.resolveNamespace(forName: "wp:x") == nil)
        #expect(extent.uri == "urn:wp")

        // Khai báo cùng tiền tố thì thay.
        inline.addNamespace(try Self.namespace("wp", "urn:wp2"))
        #expect(inline.namespaces?.count == 1)
        #expect(extent.uri == "urn:wp2")
        let xml = String(decoding: document.xmlData, as: UTF8.self)
        #expect(xml.contains(#"<w:p><wp:inline xmlns:wp="urn:wp2"><wp:extent/></wp:inline></w:p>"#))

        // Tiền tố `xml` luôn có; tên không tiền tố theo không gian tên mặc định.
        #expect(paragraph.resolveNamespace(forName: "xml:space")?.stringValue == Self.xmlNamespace)
        let types = try Self.root(#"<Types xmlns="urn:ct"><Default Extension="png"/></Types>"#)
        #expect(types.resolveNamespace(forName: "Default")?.stringValue == "urn:ct")
        #expect(Self.elements(types)[0].uri == "urn:ct")
        #expect(types.xmlString == #"<Types xmlns="urn:ct"><Default Extension="png"/></Types>"#)

        let declaration = try #require(root.namespaces?.first)
        #expect(declaration.name == "w")
        #expect(declaration.prefix == "")
        #expect(declaration.localName == "w")
        #expect(declaration.stringValue == "urn:w")
        #expect(declaration.xmlString == #"xmlns:w="urn:w""#)
    }

    @Test func prefixedNamesSplitAndResolve() throws {
        let root = try Self.root(#"<w:document xmlns:w="\#(Self.word)"><w:body/></w:document>"#)
        #expect(root.name == "w:document")
        #expect(root.prefix == "w")
        #expect(root.localName == "document")
        #expect(root.uri == Self.word)
        let body = Self.elements(root)[0]
        #expect(body.uri == Self.word)
        let fresh = MiniXMLElement(name: "w:p")
        #expect(fresh.uri == nil)
        body.addChild(fresh)
        #expect(fresh.uri == Self.word)

        let plain = MiniXMLElement(name: "Relationship")
        #expect(plain.prefix == "")
        #expect(plain.localName == "Relationship")
        #expect(plain.uri == nil)
        let text = try #require(MiniXMLElement(name: "w:t", stringValue: "x").children?.first)
        #expect(text.name == nil)
        #expect(text.prefix == nil)
        #expect(text.uri == nil)
        #expect(text.kind == .text)
    }

    @Test func stringValueJoinsNestedText() throws {
        let paragraph = try Self.root(
            #"<w:p xmlns:w="urn:w"><w:r><w:t>Kính </w:t><w:tab/><w:t>gửi</w:t></w:r><w:r><w:t>:</w:t></w:r></w:p>"#)
        #expect(paragraph.stringValue == "Kính gửi:")
        let t = MiniXMLElement(name: "w:t", stringValue: "a < b")
        #expect(t.childCount == 1)
        #expect(t.xmlString == "<w:t>a &lt; b</w:t>")
        t.stringValue = "khác"
        #expect(t.childCount == 1)
        #expect(t.xmlString == "<w:t>khác</w:t>")
        let empty = MiniXMLElement(name: "w:t", stringValue: "")
        #expect(empty.childCount == 1)
        #expect(empty.xmlString == "<w:t></w:t>")
        #expect(MiniXMLElement(name: "w:t").xmlString == "<w:t/>")
        let attribute = try Self.attribute("w:val", "x")
        attribute.stringValue = "y"
        #expect(attribute.xmlString == #"w:val="y""#)
    }

    @Test func xmlSpaceAttributeNeedsNoDeclaration() throws {
        let t = MiniXMLElement(name: "w:t", stringValue: " a ")
        t.addAttribute(try Self.attribute("xml:space", "preserve"))
        #expect(t.xmlString == #"<w:t xml:space="preserve"> a </w:t>"#)
        let parsed = try Self.root(#"<w:t xmlns:w="urn:w" xml:space="preserve"> a </w:t>"#)
        let attribute = try #require(parsed.attributes?.first)
        #expect(attribute.name == "xml:space")
        #expect(attribute.prefix == "xml")
        #expect(attribute.localName == "space")
        #expect(attribute.uri == Self.xmlNamespace)
        #expect(attribute.stringValue == "preserve")
        #expect(parsed.namespaces?.count == 1)
        #expect(parsed.stringValue == " a ")
    }

    @Test func entitiesAndCharacterReferencesAreDecodedAndEscapedAgain() throws {
        let root = try Self.root(
            #"<t a="&lt;&amp;&gt;&quot;&apos;&#9;&#xA;&#13;x&#x1F600;" b='say "hi"'>&lt;w:t&gt; &amp; &quot;&apos; &#233;&#x1EA1; &#x1F600;</t>"#)
        let value = try #require(root.attributes?.first?.stringValue)
        #expect(value == "<&>\"'\t\n\rx😀")
        #expect(root.attributes?.last?.stringValue == "say \"hi\"")
        #expect(root.stringValue == "<w:t> & \"' éạ 😀")
        #expect(root.xmlString == #"<t a="&lt;&amp;&gt;&quot;'&#9;&#10;&#13;x😀" b="say &quot;hi&quot;">&lt;w:t&gt; &amp; "' éạ 😀</t>"#)
        let again = try Self.root(root.xmlString)
        #expect(again.attributes?.first?.stringValue == value)
        #expect(again.stringValue == root.stringValue)

        // Tab, xuống dòng nằm trần trong giá trị thuộc tính đọc thành dấu cách; CRLF, CR trong chữ thành LF.
        let raw = try Self.root("<t a=\"1\t2\n3\r\n4\">x\r\ny\rz</t>")
        #expect(raw.attributes?.first?.stringValue == "1 2 3 4")
        #expect(raw.stringValue == "x\ny\nz")
        // CR gõ vào chữ được ghi bằng mã ký tự, đọc lại vẫn là CR.
        let carriage = MiniXMLElement(name: "t", stringValue: "a\rb")
        #expect(carriage.xmlString == "<t>a&#13;b</t>")
        let back = try Self.root(carriage.xmlString)
        #expect(back.stringValue == "a\rb")

        #if os(macOS)
        // Foundation đọc bản MiniXML ghi ra đúng các giá trị đó.
        let foundation = try Foundation.XMLDocument(data: Data(root.xmlString.utf8), options: [.nodeLoadExternalEntitiesNever])
        let foundationRoot = try #require(foundation.rootElement())
        #expect(foundationRoot.attributes?.first?.stringValue == value)
        #expect(foundationRoot.stringValue == root.stringValue)
        #endif
    }

    /// Chữ của phần tử lá theo cách `WordText.of(text:)` của LandFormDocx đọc: không có con thì lấy chữ nằm giữa hai thẻ
    /// trong dạng XML (chỗ khoảng trắng không thành nút).
    static func wordText(childCount: Int, stringValue: String?, xmlString: String) -> String {
        if childCount > 0 { return stringValue ?? "" }
        guard let open = xmlString.firstIndex(of: ">"), let close = xmlString.range(of: "</", options: .backwards),
              open < close.lowerBound else { return "" }
        return String(xmlString[xmlString.index(after: open)..<close.lowerBound])
    }

    @Test func whitespaceOnlyTextIsWrittenButIsNotAChild() throws {
        // Như Foundation: thụt dòng giữa các thẻ và `<w:t xml:space="preserve">    </w:t>` của mẫu không thành nút con.
        let xml = "<w:p xmlns:w=\"urn:w\"> <w:r><w:t xml:space=\"preserve\">    </w:t></w:r>\n</w:p>"
        let document = try Self.document(xml)
        let root = try #require(document.rootElement())
        let t = try #require(Self.all("w:t", in: root).first)
        #expect(t.childCount == 0)
        #expect(t.children == nil)
        #expect(t.stringValue == "")
        #expect(Self.wordText(childCount: t.childCount, stringValue: t.stringValue, xmlString: t.xmlString) == "    ")
        #expect(root.childCount == 1)
        #expect(Self.elements(root)[0].index == 0)
        #expect(String(decoding: document.xmlData, as: UTF8.self) == Self.standardDeclaration + xml)

        // Chỗ chèn tính theo số phần tử con vẫn đúng khi mẫu thụt dòng (`w:b` của LandFormDocx sau `w:rFonts`).
        let format = try Self.root("<w:rPr xmlns:w=\"urn:w\">\n  <w:rFonts/>\n  <w:sz/>\n</w:rPr>")
        let at = Self.elements(format).prefix { ["w:rStyle", "w:rFonts"].contains($0.name ?? "") }.count
        format.insertChild(MiniXMLElement(name: "w:b"), at: at)
        #expect(format.xmlString == "<w:rPr xmlns:w=\"urn:w\">\n  <w:rFonts/><w:b/>\n  <w:sz/>\n</w:rPr>")

        let leaf = try Self.root("<t>  </t>")
        leaf.addChild(MiniXMLElement(name: "q"))
        #expect(leaf.xmlString == "<t><q/>  </t>")
        #expect(try Self.root("<r>  <!--c-->  <a/>  </r>").childCount == 2)
        #expect(try Self.root("<r>  <!--c-->  <a/>  </r>").xmlString == "<r>  <!--c-->  <a/>  </r>")
        #expect(try Self.root("<r>&#32;<a/>&#x20;&#13;</r>").childCount == 1)
        #expect(try Self.root("<r>&#32;<a/>&#x20;&#13;</r>").xmlString == "<r> <a/> &#13;</r>")
        #expect(try Self.root("<r><![CDATA[  ]]><a/></r>").childCount == 1)
        #expect(try Self.root("<r>\u{A0}<a/></r>").childCount == 2)
        #expect(try Self.root("<r>x <a/> y</r>").children?.map(\.kind) == [.text, .element, .text])
    }

    /// Thao tác trên `<r>\n <a/>\n <b/>\n</r>`, và chỗ Foundation đặt khoảng trắng sau đó (đo trên macOS): khoảng trắng đi
    /// theo nút đứng sau nó, khoảng trắng cuối ở lại cuối.
    enum SpacedStep: String, CaseIterable, Sendable {
        case insertFirst, insertMiddle, append, replaceFirst, replaceLast, detachFirst, removeFirst, setText, moveFirst, copy

        static let source = "<r>\n <a/>\n <b/>\n</r>"

        var expected: String {
            switch self {
            case .insertFirst: "<r><x/>\n <a/>\n <b/>\n</r>"
            case .insertMiddle: "<r>\n <a/><x/>\n <b/>\n</r>"
            case .append: "<r>\n <a/>\n <b/><x/>\n</r>"
            case .replaceFirst: "<r><x/>\n <b/>\n</r>"
            case .replaceLast: "<r>\n <a/><x/>\n</r>"
            case .detachFirst, .removeFirst: "<r>\n <b/>\n</r>"
            case .setText: "<r>s\n</r>"
            case .moveFirst: "<r>\n <b/>\n</r><o>\n <a/></o>"
            case .copy: Self.source
            }
        }

        func apply(to root: MiniXMLElement) -> String {
            let x = MiniXMLElement(name: "x")
            switch self {
            case .insertFirst: root.insertChild(x, at: 0)
            case .insertMiddle: root.insertChild(x, at: 1)
            case .append: root.addChild(x)
            case .replaceFirst: root.replaceChild(at: 0, with: x)
            case .replaceLast: root.replaceChild(at: 1, with: x)
            case .detachFirst: root.children?.first?.detach()
            case .removeFirst: root.removeChild(at: 0)
            case .setText: root.stringValue = "s"
            case .moveFirst:
                let other = MiniXMLElement(name: "o")
                if let first = root.children?.first {
                    first.detach()
                    other.addChild(first)
                }
                return root.xmlString + other.xmlString
            case .copy: return (root.copy() as? MiniXMLNode)?.xmlString ?? ""
            }
            return root.xmlString
        }

        #if os(macOS)
        func apply(to root: Foundation.XMLElement) -> String {
            let x = Foundation.XMLElement(name: "x")
            switch self {
            case .insertFirst: root.insertChild(x, at: 0)
            case .insertMiddle: root.insertChild(x, at: 1)
            case .append: root.addChild(x)
            case .replaceFirst: root.replaceChild(at: 0, with: x)
            case .replaceLast: root.replaceChild(at: 1, with: x)
            case .detachFirst: root.children?.first?.detach()
            case .removeFirst: root.removeChild(at: 0)
            case .setText: root.stringValue = "s"
            case .moveFirst:
                let other = Foundation.XMLElement(name: "o")
                if let first = root.children?.first {
                    first.detach()
                    other.addChild(first)
                }
                return root.xmlString + other.xmlString
            case .copy: return (root.copy() as? Foundation.XMLNode)?.xmlString ?? ""
            }
            return root.xmlString
        }
        #endif
    }

    @Test(arguments: SpacedStep.allCases)
    func whitespaceFollowsTheNodesLikeFoundation(step: SpacedStep) throws {
        let mini = step.apply(to: try Self.root(SpacedStep.source))
        #expect(mini == step.expected)
        #if os(macOS)
        let parsed = try Foundation.XMLDocument(data: Data(SpacedStep.source.utf8), options: [.nodePreserveWhitespace])
        let foundation = step.apply(to: try #require(parsed.rootElement()))
        let miniTree = try CanonicalXML(Data("<all>\(mini)</all>".utf8))
        let foundationTree = try CanonicalXML(Data("<all>\(foundation)</all>".utf8))
        #expect(miniTree == foundationTree)
        #endif
    }

    @Test func declarationCommentsInstructionsAndCDATAAreKept() throws {
        let declared = #"<?xml version="1.0" encoding="UTF-8"?>"#
        let source = "\u{FEFF}" + declared + "\n<!-- đầu --><r><?pi giữ ?><![CDATA[a<b&c]]>d<!--x--></r>\n"
        let document = try Self.document(source)
        let written = String(decoding: document.xmlData, as: UTF8.self)
        #expect(written == declared + "<!-- đầu --><r><?pi giữ ?>a&lt;b&amp;cd<!--x--></r>")
        let root = try #require(document.rootElement())
        #expect(root.children?.map(\.kind) == [.processingInstruction, .text, .comment])
        #expect(root.children?.first?.name == "pi")
        #expect(document.children?.count == 2)

        let bare = try Self.document("<r/>")
        #expect(String(decoding: bare.xmlData, as: UTF8.self) == Self.standardDeclaration + "<r/>")

        #if os(macOS)
        // Chữ của phần tử gồm cả chú thích và chỉ thị xử lý, như Foundation.
        let foundation = try Foundation.XMLDocument(data: Data(source.utf8), options: [.nodePreserveWhitespace])
        #expect(root.stringValue == foundation.rootElement()?.stringValue)
        #endif
    }

    // MARK: XML hỏng

    static let malformed = [
        "<a><b></b>",
        "<w:p xmlns:w=\"urn:w\"><w:r></w:p>",
        "<a></b>",
        "<!DOCTYPE a><a/>",
        "<!DOCTYPE a [<!ENTITY e \"x\">]><a>&e;</a>",
        "<a>&nbsp;</a>",
        "<a>& b</a>",
        "<a>&#0;</a>",
        "<a>&#xD800;</a>",
        "<a>&#x110000;</a>",
        "<a>&#;</a>",
        "<a>&#x;</a>",
        "<a>&#+65;</a>",
        "<w:p/>",
        "<a w:x=\"1\"/>",
        "<a xmlns:p=\"\"/>",
        "<a b=\"1\" b=\"2\"/>",
        "<a b=1/>",
        "<a b/>",
        "<a b=\"<\"/>",
        "<a b=\"1\"c=\"2\"/>",
        "<a/><b/>",
        "<a/>x",
        "x<a/>",
        "",
        "   ",
        "<!-- chỉ có chú thích -->",
        "<a>]]></a>",
        "<a><!-- -- --></a>",
        "<a><!-- x ---></a>",
        "<a>\u{1}</a>",
        "<a>\u{FFFE}</a>",
        "<?xml version=\"1.0\" encoding=\"ISO-8859-1\"?><a/>",
        "<a><?xml version=\"1.0\"?></a>",
        " <?xml version=\"1.0\"?><a/>",
        "<1a/>",
        "<a:/>",
        "<:a/>",
        "<a",
        "<a b=\"1",
        "<a><![CDATA[x</a>",
        "<a><!ELEMENT a ANY></a>",
    ]

    @Test(arguments: malformed)
    func malformedXMLIsRefused(xml: String) {
        #expect(throws: MiniXMLError.self) { _ = try MiniXMLDocument(data: Data(xml.utf8), options: Self.parsing) }
    }

    #if os(macOS)
    /// Foundation cũng từ chối những XML đó (trừ DOCTYPE, mà file Word không bao giờ có).
    @Test(arguments: malformed.filter { !$0.contains("<!DOCTYPE") && !$0.contains("ISO-8859-1") })
    func foundationRefusesTheSameXML(xml: String) {
        #expect(throws: (any Error).self) {
            _ = try Foundation.XMLDocument(data: Data(xml.utf8), options: [.nodePreserveWhitespace, .nodeLoadExternalEntitiesNever])
        }
    }
    #endif

    @Test func bytesThatAreNotUTF8AndDeepNestingAreRefused() throws {
        #expect(throws: MiniXMLError.self) {
            _ = try MiniXMLDocument(data: Data([0x3C, 0x61, 0x3E, 0xFF, 0x3C, 0x2F, 0x61, 0x3E]), options: Self.parsing)
        }
        let deep = String(repeating: "<a>", count: 300) + String(repeating: "</a>", count: 300)
        #expect(throws: MiniXMLError.self) { _ = try MiniXMLDocument(data: Data(deep.utf8), options: Self.parsing) }
        let fine = String(repeating: "<a>", count: 200) + "x" + String(repeating: "</a>", count: 200)
        let document = try Self.document(fine)
        #expect(document.rootElement()?.stringValue == "x")
        let lone = try Self.document(#"<a xmlns:p="urn:p" p:b="1" xml:lang="vi"><p:c></p:c ></a >"#)
        #expect(lone.rootElement()?.xmlString == #"<a xmlns:p="urn:p" p:b="1" xml:lang="vi"><p:c/></a>"#)
    }

    // MARK: So với Foundation trên mẫu thật

    #if os(macOS)
    /// Ba phần LandFormDocx đọc và ghi lại (thân, quan hệ, kiểu file) của ba mẫu và của các đơn mẫu đã điền (có ảnh), cùng
    /// mọi phần XML khác của ba mẫu cho bộ đọc chạy qua nhiều kiểu XML. Phần khác trùng nội dung chỉ lấy một lần: ba mẫu
    /// chung một `styles.xml` 350 KB, đọc ở bản gỡ lỗi mất nửa giây mỗi lượt.
    private static func xmlParts() throws -> [(name: String, data: Data)] {
        let rewritten: Set = ["word/document.xml", "word/_rels/document.xml.rels", "[Content_Types].xml"]
        var sources = try LandFormTemplate.allCases.map { ($0.resourceName, try $0.templateData(), true) }
        let fixtures = URL(fileURLWithPath: #filePath).deletingLastPathComponent().appendingPathComponent("Fixtures/LandForms")
        for file in try FileManager.default.contentsOfDirectory(at: fixtures, includingPropertiesForKeys: nil)
            .sorted(by: { $0.lastPathComponent < $1.lastPathComponent }) where file.pathExtension == "docx" {
            sources.append((file.lastPathComponent, try Data(contentsOf: file), false))
        }
        var parts: [(name: String, data: Data)] = []
        var seen = Set<Data>()
        for (source, data, everyPart) in sources {
            let archive = try DocxArchive(data: data)
            for name in archive.names where name.hasSuffix(".xml") || name.hasSuffix(".rels") {
                let part = try #require(archive[name])
                guard rewritten.contains(name) || (everyPart && seen.insert(part).inserted) else { continue }
                parts.append(("\(source)/\(name)", part))
            }
        }
        return parts
    }

    @Test func everyXMLPartOfTheFormsRoundTripsLikeFoundation() throws {
        let parts = try Self.xmlParts()
        for template in LandFormTemplate.allCases {
            for name in ["word/document.xml", "word/_rels/document.xml.rels", "[Content_Types].xml"] {
                #expect(parts.contains { $0.name == "\(template.resourceName)/\(name)" }, "\(template) \(name)")
            }
        }
        for part in parts {
            let original = try CanonicalXML(part.data)
            let mini = try MiniXMLDocument(data: part.data, options: Self.parsing)
            let foundation = try Foundation.XMLDocument(data: part.data,
                                                        options: [.nodePreserveWhitespace, .nodeLoadExternalEntitiesNever])
            let fromMini = try CanonicalXML(mini.xmlData)
            let fromFoundation = try CanonicalXML(foundation.xmlData)
            #expect(fromMini == original, "\(part.name)")
            #expect(fromMini == fromFoundation, "\(part.name)")
            // Khai báo `<?xml …?>` ghi lại nguyên văn; đọc lại bản vừa ghi thì ghi ra đúng từng byte.
            let source = String(decoding: part.data, as: UTF8.self)
            if source.hasPrefix("<?xml"), let end = source.range(of: "?>") {
                #expect(String(decoding: mini.xmlData, as: UTF8.self).hasPrefix(source[..<end.upperBound]), "\(part.name)")
            }
            let again = try MiniXMLDocument(data: mini.xmlData, options: Self.parsing).xmlData
            #expect(again == mini.xmlData, "\(part.name)")
            // Cây đọc ra như Foundation: tên, URI, thứ tự thuộc tính và khai báo, chữ của từng phần tử lá.
            let miniOutline = Self.outline(mini)
            let foundationOutline = Self.outline(foundation)
            #expect(miniOutline == foundationOutline, "\(part.name)")
        }
        // Phép so có thấy khai báo không gian tên (XMLParser báo chúng như thuộc tính).
        let document = try #require(parts.first { $0.name == "dat-o/word/document.xml" })
        guard case .element(_, let attributes, _)? = try CanonicalXML(document.data).nodes.first else {
            Issue.record("document.xml không có phần tử gốc")
            return
        }
        #expect(attributes["xmlns:w"] == Self.word)
    }

    /// Mỗi phần tử một dòng, theo thứ tự trong tài liệu: tên, URI, số con và chỗ của nó, khai báo và thuộc tính theo thứ tự,
    /// chữ của phần tử lá đọc như LandFormDocx đọc `w:t`.
    private static func outline(_ document: MiniXMLDocument) -> [String] {
        var lines: [String] = []
        func walk(_ element: MiniXMLElement) {
            let children = elements(element)
            lines.append(line(name: element.name, uri: element.uri, prefix: element.prefix, localName: element.localName,
                              count: element.childCount, index: element.index,
                              namespaces: (element.namespaces ?? []).map { ($0.name, $0.stringValue) },
                              attributes: (element.attributes ?? []).map { ($0.name, $0.stringValue) },
                              text: children.isEmpty ? wordText(childCount: element.childCount, stringValue: element.stringValue,
                                                                xmlString: element.xmlString) : nil))
            children.forEach(walk)
        }
        document.rootElement().map(walk)
        return lines
    }

    private static func outline(_ document: Foundation.XMLDocument) -> [String] {
        var lines: [String] = []
        func walk(_ element: Foundation.XMLElement) {
            let children = (element.children ?? []).compactMap { $0 as? Foundation.XMLElement }
            lines.append(line(name: element.name, uri: element.uri, prefix: element.prefix, localName: element.localName,
                              count: element.childCount, index: element.index,
                              namespaces: (element.namespaces ?? []).map { ($0.name, $0.stringValue) },
                              attributes: (element.attributes ?? []).map { ($0.name, $0.stringValue) },
                              text: children.isEmpty ? wordText(childCount: element.childCount, stringValue: element.stringValue,
                                                                xmlString: element.xmlString) : nil))
            children.forEach(walk)
        }
        document.rootElement().map(walk)
        return lines
    }

    private static func line(name: String?, uri: String?, prefix: String?, localName: String?, count: Int, index: Int,
                             namespaces: [(String?, String?)], attributes: [(String?, String?)], text: String?) -> String {
        func pairs(_ list: [(String?, String?)]) -> String {
            list.map { "\($0.0 ?? "-")=\($0.1 ?? "-")" }.joined(separator: " ")
        }
        return [name ?? "-", uri ?? "-", prefix ?? "-", localName ?? "-", "\(count)@\(index)", pairs(namespaces),
                pairs(attributes), text.map { "«\($0)»" } ?? ""].joined(separator: " | ")
    }

    /// Cùng các bước LandFormDocx làm, trên mẫu thật, bằng Foundation và bằng MiniXML: hai bản ghi ra cùng nghĩa, và
    /// Foundation đọc lại được bản MiniXML (bước kiểm cuối của LandFormDocx).
    @Test(arguments: LandFormTemplate.allCases)
    func landFormStepsWriteTheSameXMLAsFoundation(template: LandFormTemplate) throws {
        let xml = try #require(try DocxArchive(data: try template.templateData())["word/document.xml"])
        let viaMini = try MiniSteps.run(xml)
        let viaFoundation = try FoundationSteps.run(xml)
        let mini = try CanonicalXML(viaMini)
        let foundation = try CanonicalXML(viaFoundation)
        #expect(mini == foundation)
        #expect(mini != (try CanonicalXML(xml)))
        #expect(throws: Never.self) { _ = try Foundation.XMLDocument(data: viaMini, options: [.nodeLoadExternalEntitiesNever]) }

        // Quan hệ của ảnh thêm vào cuối, kiểu file thêm vào đầu (bảng quan hệ của mẫu có xuống dòng trước thẻ đóng).
        let archive = try DocxArchive(data: try template.templateData())
        for (part, atStart) in [("word/_rels/document.xml.rels", false), ("[Content_Types].xml", true)] {
            let data = try #require(archive[part])
            let miniDocument = try MiniXMLDocument(data: data, options: Self.parsing)
            let miniRoot = try #require(miniDocument.rootElement())
            let miniChild = MiniXMLElement(name: "Default")
            miniChild.addAttribute(try Self.attribute("Id", "rId99"))
            if atStart { miniRoot.insertChild(miniChild, at: 0) } else { miniRoot.addChild(miniChild) }
            let foundationDocument = try Foundation.XMLDocument(data: data, options: [.nodePreserveWhitespace,
                                                                                      .nodeLoadExternalEntitiesNever])
            let foundationRoot = try #require(foundationDocument.rootElement())
            let foundationChild = Foundation.XMLElement(name: "Default")
            foundationChild.addAttribute(try FoundationSteps.attribute("Id", "rId99"))
            if atStart { foundationRoot.insertChild(foundationChild, at: 0) } else { foundationRoot.addChild(foundationChild) }
            let miniTree = try CanonicalXML(miniDocument.xmlData)
            let foundationTree = try CanonicalXML(foundationDocument.xmlData)
            #expect(miniTree == foundationTree, "\(part)")
        }
    }
    #endif
}

#if os(macOS)
/// Các bước điền của LandFormDocx trên MiniXML. `FoundationSteps` dưới đây là cùng mã đó trên Foundation.
private enum MiniSteps {
    static func run(_ xml: Data) throws -> Data {
        typealias T = MiniXMLTests
        let document = try MiniXMLDocument(data: xml, options: [.nodePreserveWhitespace, .nodeLoadExternalEntitiesNever])
        let root = try #require(document.rootElement())
        #expect(root.name == "w:document" && root.uri == T.word)
        let body = try #require(T.elements(root).first { $0.name == "w:body" })

        // Run đậm chép định dạng của run đầu có định dạng, chữ có khoảng trắng hai đầu và ký tự đánh dấu.
        let run = try #require(T.all("w:r", in: body).first { T.elements($0).contains { $0.name == "w:rPr" } })
        let format = try #require(T.elements(run).first { $0.name == "w:rPr" }?.copy() as? MiniXMLElement)
        let at = T.elements(format).prefix { ["w:rStyle", "w:rFonts"].contains($0.name ?? "") }.count
        format.insertChild(MiniXMLElement(name: "w:b"), at: at)
        let bold = MiniXMLElement(name: "w:r")
        bold.addChild(MiniXMLElement(name: "w:rPr"))
        T.elements(bold).first?.detach()
        bold.insertChild(format, at: 0)
        let text = MiniXMLElement(name: "w:t", stringValue: "  Ủy ban <A&B> \"x\"  ")
        text.addAttribute(try T.attribute("xml:space", "preserve"))
        bold.addChild(text)
        (run.parent as? MiniXMLElement)?.addChild(bold)

        // Chữ của run có ô {{…}}: bỏ mọi con trừ w:rPr, ghi chữ mới và xuống dòng.
        for run in T.all("w:r", in: body) where (run.stringValue ?? "").contains("{{") {
            for child in run.children ?? [] where child.name != "w:rPr" { child.detach() }
            run.addChild(MiniXMLElement(name: "w:t", stringValue: "điền"))
            run.addChild(MiniXMLElement(name: "w:br"))
        }

        // Canh trái: thay `w:jc` tại chỗ, chưa có thì chèn trước `w:rPr` của đoạn.
        for paragraph in T.all("w:p", in: body) {
            guard let properties = T.elements(paragraph).first(where: { $0.name == "w:pPr" }) else { continue }
            let jc = MiniXMLElement(name: "w:jc")
            jc.addAttribute(try T.attribute("w:val", "left"))
            if let old = T.elements(properties).first(where: { $0.name == "w:jc" }) {
                properties.replaceChild(at: old.index, with: jc)
            } else if let next = T.elements(properties).first(where: { $0.name == "w:rPr" }) {
                properties.insertChild(jc, at: next.index)
            } else {
                properties.addChild(jc)
            }
        }

        // Bảng trước `w:sectPr` cuối thân, và ảnh khai báo tiền tố gốc chưa có.
        let table = MiniXMLElement(name: "w:tbl")
        for width in ["100", "200"] {
            let column = MiniXMLElement(name: "w:gridCol")
            column.addAttribute(try T.attribute("w:w", width))
            table.addChild(column)
        }
        if let section = T.elements(body).last(where: { $0.name == "w:sectPr" }) {
            body.insertChild(table, at: section.index)
        } else {
            body.addChild(table)
        }
        let inline = MiniXMLElement(name: "wp:inline")
        for (prefix, uri) in [("wp", T.inline), ("a", T.drawing), ("x", "urn:x-moi")]
        where root.resolveNamespace(forName: "\(prefix):x")?.stringValue != uri {
            inline.addNamespace(try T.namespace(prefix, uri))
        }
        inline.addChild(MiniXMLElement(name: "a:graphic"))
        inline.addChild(MiniXMLElement(name: "x:moi"))
        let picture = MiniXMLElement(name: "w:p")
        picture.addChild(inline)
        body.insertChild(picture, at: 0)
        return document.xmlData
    }
}

private enum FoundationSteps {
    static func elements(_ node: Foundation.XMLNode) -> [Foundation.XMLElement] {
        (node.children ?? []).compactMap { $0 as? Foundation.XMLElement }
    }

    static func all(_ name: String, in node: Foundation.XMLNode) -> [Foundation.XMLElement] {
        elements(node).flatMap { ($0.name == name ? [$0] : []) + all(name, in: $0) }
    }

    static func attribute(_ name: String, _ value: String) throws -> Foundation.XMLNode {
        try #require(Foundation.XMLNode.attribute(withName: name, stringValue: value) as? Foundation.XMLNode)
    }

    static func run(_ xml: Data) throws -> Data {
        typealias T = MiniXMLTests
        let document = try Foundation.XMLDocument(data: xml, options: [.nodePreserveWhitespace, .nodeLoadExternalEntitiesNever])
        let root = try #require(document.rootElement())
        let body = try #require(elements(root).first { $0.name == "w:body" })

        let run = try #require(all("w:r", in: body).first { elements($0).contains { $0.name == "w:rPr" } })
        let format = try #require(elements(run).first { $0.name == "w:rPr" }?.copy() as? Foundation.XMLElement)
        let at = elements(format).prefix { ["w:rStyle", "w:rFonts"].contains($0.name ?? "") }.count
        format.insertChild(Foundation.XMLElement(name: "w:b"), at: at)
        let bold = Foundation.XMLElement(name: "w:r")
        bold.addChild(Foundation.XMLElement(name: "w:rPr"))
        elements(bold).first?.detach()
        bold.insertChild(format, at: 0)
        let text = Foundation.XMLElement(name: "w:t", stringValue: "  Ủy ban <A&B> \"x\"  ")
        text.addAttribute(try attribute("xml:space", "preserve"))
        bold.addChild(text)
        (run.parent as? Foundation.XMLElement)?.addChild(bold)

        for run in all("w:r", in: body) where (run.stringValue ?? "").contains("{{") {
            for child in run.children ?? [] where child.name != "w:rPr" { child.detach() }
            run.addChild(Foundation.XMLElement(name: "w:t", stringValue: "điền"))
            run.addChild(Foundation.XMLElement(name: "w:br"))
        }

        for paragraph in all("w:p", in: body) {
            guard let properties = elements(paragraph).first(where: { $0.name == "w:pPr" }) else { continue }
            let jc = Foundation.XMLElement(name: "w:jc")
            jc.addAttribute(try attribute("w:val", "left"))
            if let old = elements(properties).first(where: { $0.name == "w:jc" }) {
                properties.replaceChild(at: old.index, with: jc)
            } else if let next = elements(properties).first(where: { $0.name == "w:rPr" }) {
                properties.insertChild(jc, at: next.index)
            } else {
                properties.addChild(jc)
            }
        }

        let table = Foundation.XMLElement(name: "w:tbl")
        for width in ["100", "200"] {
            let column = Foundation.XMLElement(name: "w:gridCol")
            column.addAttribute(try attribute("w:w", width))
            table.addChild(column)
        }
        if let section = elements(body).last(where: { $0.name == "w:sectPr" }) {
            body.insertChild(table, at: section.index)
        } else {
            body.addChild(table)
        }
        let inline = Foundation.XMLElement(name: "wp:inline")
        for (prefix, uri) in [("wp", T.inline), ("a", T.drawing), ("x", "urn:x-moi")]
        where root.resolveNamespace(forName: "\(prefix):x")?.stringValue != uri {
            inline.addNamespace(try #require(Foundation.XMLNode.namespace(withName: prefix, stringValue: uri) as? Foundation.XMLNode))
        }
        inline.addChild(Foundation.XMLElement(name: "a:graphic"))
        inline.addChild(Foundation.XMLElement(name: "x:moi"))
        let picture = Foundation.XMLElement(name: "w:p")
        picture.addChild(inline)
        body.insertChild(picture, at: 0)
        return document.xmlData
    }
}

/// Dạng chuẩn của một tài liệu XML, đọc bằng `XMLParser` (không phải MiniXML hay XMLDocument), để so nghĩa chứ không so
/// byte: tên có tiền tố, thuộc tính cùng khai báo không gian tên không kể thứ tự, chữ giữ nguyên khoảng trắng, chú thích,
/// chỉ thị xử lý.
private struct CanonicalXML: Equatable {
    indirect enum Node: Equatable {
        case element(String, [String: String], [Node])
        case text(String)
        case comment(String)
        case instruction(String, String)
    }

    let nodes: [Node]

    init(_ data: Data) throws {
        let parser = XMLParser(data: data)
        let builder = Builder()
        parser.delegate = builder
        parser.shouldResolveExternalEntities = false
        guard parser.parse() else { throw parser.parserError ?? CocoaError(.fileReadCorruptFile) }
        nodes = builder.levels[0].children
    }

    private final class Builder: NSObject, XMLParserDelegate {
        var levels: [(name: String, attributes: [String: String], children: [Node])] = [("", [:], [])]

        func parser(_ parser: XMLParser, didStartElement elementName: String, namespaceURI: String?, qualifiedName: String?,
                    attributes: [String: String]) {
            levels.append((elementName, attributes, []))
        }

        func parser(_ parser: XMLParser, didEndElement elementName: String, namespaceURI: String?, qualifiedName: String?) {
            let done = levels.removeLast()
            levels[levels.count - 1].children.append(.element(done.name, done.attributes, done.children))
        }

        func parser(_ parser: XMLParser, foundCharacters string: String) { appendText(string) }

        func parser(_ parser: XMLParser, foundIgnorableWhitespace whitespaceString: String) { appendText(whitespaceString) }

        func parser(_ parser: XMLParser, foundCDATA CDATABlock: Data) { appendText(String(decoding: CDATABlock, as: UTF8.self)) }

        func parser(_ parser: XMLParser, foundComment comment: String) {
            levels[levels.count - 1].children.append(.comment(comment))
        }

        func parser(_ parser: XMLParser, foundProcessingInstructionWithTarget target: String, data: String?) {
            levels[levels.count - 1].children.append(.instruction(target, data ?? ""))
        }

        /// Chữ liền nhau gộp một; khoảng trắng ngoài phần tử gốc bỏ qua.
        private func appendText(_ string: String) {
            guard levels.count > 1, !string.isEmpty else { return }
            let last = levels.count - 1
            if case .text(let previous)? = levels[last].children.last {
                levels[last].children[levels[last].children.count - 1] = .text(previous + string)
            } else {
                levels[last].children.append(.text(string))
            }
        }
    }
}
#endif
