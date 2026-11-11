import CoreGraphics
import CoreText
import Foundation
import ImageIO

/// Hằng số dàn trang của bản in đơn, theo đúng CSS của bản tham chiếu (`_CSS` trong bản Python).
enum DocxLayout {
    /// Cỡ chữ mặc định (pt) khi file không có `word/styles.xml`; có thì theo kiểu Normal của file (`DocxBody.Defaults`).
    /// Run không ghi `w:sz` dùng cỡ mặc định, và dòng nào cũng cao ít nhất bằng dòng chữ cỡ đó.
    static let baseSize: CGFloat = 11
    /// Đệm trái phải của ô bảng (pt).
    static let cellPadding: CGFloat = 5.4
    /// Nét kẻ ô bảng (pt).
    static let ruleWidth: CGFloat = 0.5
    /// Một bước tab bằng tám dấu cách, như `tab-size` mặc định của trình duyệt.
    static let tabSpaces: CGFloat = 8
}

/// Một thứ sẽ vẽ lên trang. Toạ độ tính từ góc trên trái vùng chữ của tờ, y hướng xuống, đơn vị pt.
enum DocxMark {
    /// Một dòng chữ; `origin` là đầu đường chân dòng.
    case text(CTLine, origin: CGPoint)
    case picture(CGImage, CGRect)
    /// Hình chữ nhật tô đen (nét gạch chân).
    case bar(CGRect)
    /// Khung một ô bảng, nét `DocxLayout.ruleWidth`.
    case frame(CGRect)
}

/// Mảnh không cắt được khi sang trang: một nhóm dòng của đoạn hoặc trọn một hàng bảng.
struct DocxFragment {
    enum Kind: Equatable { case lines, row }

    var kind: Kind
    var top: CGFloat
    var height: CGFloat
    var marks: [DocxMark]

    var bottom: CGFloat { top + height }
}

/// Phông của bản in: Times New Roman. Mẫu ghi Cambria nhưng máy Mac không có; bản tham chiếu của Chrome cũng rơi về Times.
final class DocxFonts {
    private static let faces = [
        ["TimesNewRomanPSMT", "Times-Roman"],
        ["TimesNewRomanPS-BoldMT", "Times-Bold"],
        ["TimesNewRomanPS-ItalicMT", "Times-Italic"],
        ["TimesNewRomanPS-BoldItalicMT", "Times-BoldItalic"],
    ]

    private var cache: [String: CTFont] = [:]

    func font(size: CGFloat, bold: Bool = false, italic: Bool = false) -> CTFont {
        let key = "\(size) \(bold) \(italic)"
        if let font = cache[key] { return font }
        let names = Self.faces[(bold ? 1 : 0) + (italic ? 2 : 0)]
        let candidates = names.map { CTFontCreateWithName($0 as CFString, size, nil) }
        // Core Text trả phông thay thế khi không có tên đó; chỉ nhận phông đúng tên, hết cách mới dùng phông thay thế.
        let font = zip(names, candidates).first { CTFontCopyPostScriptName($1) as String == $0 }?.1 ?? candidates[0]
        cache[key] = font
        return font
    }

    private var standIns: [Int: String?] = [:]

    /// Mặt chữ dùng để ghi lớp chữ của một ký tự mà mặt chữ đang dùng ghi sai mã vào PDF; nil khi mặt đang dùng ghi đúng.
    ///
    /// Core Graphics đặt mã cho glyph trong PDF theo *tên glyph*. Times New Roman Bold của macOS ghi nhầm tên "N" cho glyph
    /// của "Ị" (mà không ghi tên đó cho glyph của "N"), nên chữ "THỊ" đậm vẽ ra đúng nhưng chép hay tìm trong PDF lại thành
    /// "THN" — trúng ngay họ tên in hoa đậm của đơn. Ký tự như vậy được vẽ bằng nét (xem `DocxParagraphSetter.draw`).
    func standIn(for unit: unichar, bold: Bool, italic: Bool) -> String? {
        guard unit >= 0x80, !(0xD800...0xDFFF).contains(unit) else { return nil }
        let face = (bold ? 1 : 0) + (italic ? 2 : 0)
        let key = face << 16 | Int(unit)
        if let known = standIns[key] { return known }
        var found: String?
        if Self.misreads(unit, font(size: DocxLayout.baseSize, bold: bold, italic: italic)) {
            found = [0, 2, 1, 3].lazy.map { self.font(size: DocxLayout.baseSize, bold: $0 & 1 == 1, italic: $0 & 2 == 2) }
                .first { Self.glyph(unit, $0) != nil && !Self.misreads(unit, $0) }
                .map { CTFontCopyPostScriptName($0) as String }
        }
        standIns[key] = .some(found)
        return found
    }

    /// Glyph của ký tự mang tên một chữ ASCII khác, trong khi glyph của chính chữ ASCII đó lại không mang tên ấy.
    private static func misreads(_ unit: unichar, _ font: CTFont) -> Bool {
        let graphics = CTFontCopyGraphicsFont(font, nil)
        guard let glyph = glyph(unit, font), let name = graphics.name(for: glyph) as String?, name.utf16.count == 1,
              let letter = name.utf16.first, letter < 0x80, letter != unit, let proper = Self.glyph(letter, font) else {
            return false
        }
        return graphics.name(for: proper) as String? != name
    }

    private static func glyph(_ unit: unichar, _ font: CTFont) -> CGGlyph? {
        var unit = unit
        var glyph: CGGlyph = 0
        return CTFontGetGlyphsForCharacters(font, &unit, &glyph, 1) && glyph != 0 ? glyph : nil
    }
}

/// Giải mã ảnh nhúng trong file Word.
enum DocxPictures {
    /// Ảnh để vẽ và cỡ vẽ (pt). Ảnh không giải mã được vẫn giữ chỗ theo cỡ ghi trong file; không có cả cỡ thì bỏ (nil).
    static func load(_ picture: DocxBody.Picture) -> (image: CGImage?, size: CGSize)? {
        let image = decode(picture.data)
        if let size = picture.size { return (image, size) }
        // Không ghi cỡ: theo số điểm ảnh, mỗi điểm 1/96 inch như trình duyệt.
        guard let image else { return nil }
        return (image, CGSize(width: CGFloat(image.width) * 0.75, height: CGFloat(image.height) * 0.75))
    }

    private static func decode(_ data: Data) -> CGImage? {
        guard let source = CGImageSourceCreateWithData(data as CFData, nil), CGImageSourceGetCount(source) > 0 else {
            return nil
        }
        let properties = CGImageSourceCopyPropertiesAtIndex(source, 0, nil) as? [CFString: Any]
        let orientation = (properties?[kCGImagePropertyOrientation] as? NSNumber)?.intValue ?? 1
        if orientation != 1 {
            // Ảnh chụp ghi chiều trong EXIF: dựng lại cho đúng chiều như trình duyệt hiển thị.
            let width = (properties?[kCGImagePropertyPixelWidth] as? NSNumber)?.intValue ?? 0
            let height = (properties?[kCGImagePropertyPixelHeight] as? NSNumber)?.intValue ?? 0
            let options: [CFString: Any] = [
                kCGImageSourceCreateThumbnailFromImageAlways: true,
                kCGImageSourceCreateThumbnailWithTransform: true,
                kCGImageSourceThumbnailMaxPixelSize: min(max(width, height, 1), 6000),
            ]
            if let turned = CGImageSourceCreateThumbnailAtIndex(source, 0, options as CFDictionary) { return turned }
        }
        // Ảnh JPEG đưa nguyên dòng nén vào PDF, không nén lại.
        if CGImageSourceGetType(source) as String? == "public.jpeg", orientation == 1,
           let provider = CGDataProvider(data: data as CFData),
           let image = CGImage(jpegDataProviderSource: provider, decode: nil, shouldInterpolate: true,
                               intent: .defaultIntent) {
            return image
        }
        return CGImageSourceCreateImageAtIndex(source, 0, nil)
    }
}

/// Một đoạn đã chuẩn bị để dàn: chuỗi có thuộc tính và bộ ngắt dòng của Core Text. Dàn lại ở bề rộng khác không phải dựng
/// lại.
///
/// Chiều cao dòng tính như `line-height` của CSS: hệ số × cỡ chữ lớn nhất trên dòng (không theo chiều cao dòng của phông),
/// phần dư chia đều trên dưới. Ảnh nằm trên dòng, đáy ảnh trùng đáy dòng (`vertical-align: bottom` của bản tham chiếu).
final class DocxParagraphSetter {
    static let pictureKey = "SmartDocDocxPicture"
    /// Ký tự phải vẽ bằng nét, và mặt chữ ghi lớp chữ của nó (xem `DocxFonts.standIn`).
    static let shapeKey = "SmartDocDocxShape"
    static let standInKey = "SmartDocDocxStandIn"

    struct Line {
        var top: CGFloat
        var height: CGFloat
        var marks: [DocxMark]
    }

    /// Một khoảng chữ cùng kiểu, hoặc một ảnh (chiếm một ký tự giữ chỗ).
    private struct Span {
        var range: NSRange
        var above: CGFloat
        var below: CGFloat
        var underline: (offset: CGFloat, thickness: CGFloat)?
        var picture: (image: CGImage?, size: CGSize)?
    }

    let paragraph: DocxBody.Paragraph
    private let text: NSString
    /// Chuỗi đã dựng, để dựng lại dòng căn đều (thêm khoảng vào dấu cách).
    private let attributed: NSAttributedString
    private let typesetter: CTTypesetter?
    private var spans: [Span] = []
    /// Phần trên và dưới đường chân dòng của một dòng chữ cỡ mặc định: dòng nào cũng cao ít nhất chừng này.
    private let strut: (above: CGFloat, below: CGFloat)

    init(_ paragraph: DocxBody.Paragraph, fonts: DocxFonts) {
        self.paragraph = paragraph
        let factor = paragraph.lineFactor
        let base = fonts.font(size: paragraph.baseSize)
        strut = Self.extent(base, factor: factor)
        let fontKey = NSAttributedString.Key(kCTFontAttributeName as String)
        let colorKey = NSAttributedString.Key(kCTForegroundColorAttributeName as String)
        let black = CGColor(gray: 0, alpha: 1)
        let string = NSMutableAttributedString()
        for piece in paragraph.pieces {
            switch piece {
            case .text(let text, let style):
                let font = fonts.font(size: style.size ?? paragraph.baseSize, bold: style.bold, italic: style.italic)
                let start = string.length
                string.append(NSAttributedString(string: text, attributes: [fontKey: font, colorKey: black]))
                for (offset, unit) in text.utf16.enumerated() {
                    guard let standIn = fonts.standIn(for: unit, bold: style.bold, italic: style.italic) else { continue }
                    string.addAttributes([NSAttributedString.Key(Self.shapeKey): String(utf16CodeUnits: [unit], count: 1),
                                          NSAttributedString.Key(Self.standInKey): standIn],
                                         range: NSRange(location: start + offset, length: 1))
                }
                let extent = Self.extent(font, factor: factor)
                var span = Span(range: NSRange(location: start, length: string.length - start), above: extent.above,
                                below: extent.below, underline: nil, picture: nil)
                if style.underline {
                    span.underline = (-CTFontGetUnderlinePosition(font), CTFontGetUnderlineThickness(font))
                }
                spans.append(span)
            case .picture(let picture):
                guard let loaded = DocxPictures.load(picture) else { continue }
                var attributes: [NSAttributedString.Key: Any] = [fontKey: base]
                attributes[NSAttributedString.Key(Self.pictureKey)] = true
                if let delegate = Self.delegate(width: loaded.size.width) {
                    attributes[NSAttributedString.Key(kCTRunDelegateAttributeName as String)] = delegate
                }
                spans.append(Span(range: NSRange(location: string.length, length: 1), above: strut.above, below: strut.below,
                                  underline: nil, picture: loaded))
                string.append(NSAttributedString(string: "\u{FFFC}", attributes: attributes))
            }
        }
        text = string.string as NSString
        if text.range(of: "\t").location != NSNotFound {
            let space = Self.advance(of: " ", in: base)
            string.addAttribute(NSAttributedString.Key(kCTParagraphStyleAttributeName as String),
                                value: Self.tabStyle(interval: DocxLayout.tabSpaces * space),
                                range: NSRange(location: 0, length: string.length))
        }
        typesetter = string.length > 0 ? CTTypesetterCreateWithAttributedString(string) : nil
        attributed = NSAttributedString(attributedString: string)
    }

    // MARK: Dàn dòng

    /// Dàn đoạn trong cột rộng `width` có góc trên trái ở (x, y). Đoạn trống vẫn chiếm một dòng. Nét kẻ dưới đoạn (nếu
    /// có) là một dòng riêng cao bằng khoảng cách cộng bề dày nét, đi liền với dòng chữ cuối.
    func lines(x: CGFloat, y: CGFloat, width: CGFloat) -> [Line] {
        var lines = textLines(x: x, y: y, width: width)
        if let rule = paragraph.bottomRule {
            let top = lines.last.map { $0.top + $0.height } ?? y
            let bar = CGRect(x: x + paragraph.left, y: top + rule.space,
                             width: max(width - paragraph.left - paragraph.right, 0), height: rule.width)
            lines.append(Line(top: top, height: rule.space + rule.width, marks: [.bar(bar)]))
        }
        return lines
    }

    private func textLines(x: CGFloat, y: CGFloat, width: CGFloat) -> [Line] {
        guard let typesetter, text.length > 0 else { return [Line(top: y, height: strut.above + strut.below, marks: [])] }
        let room = width - paragraph.left - paragraph.right
        var lines: [Line] = []
        var start = 0
        var top = y
        while start < text.length {
            let indent = start == 0 ? paragraph.firstLine : 0
            let available = max(room - indent, 1)
            let suggested = CTTypesetterSuggestLineBreakWithOffset(typesetter, start, Double(available), Double(indent))
            let count = min(max(suggested, 1), text.length - start)
            let end = start + count
            // Dòng kết thúc bằng dấu xuống dòng: không vẽ dấu đó, và không căn đều dòng này.
            let hard = Self.isLineEnd(text.character(at: end - 1))
            var drawn = hard ? count - 1 : count
            if paragraph.alignment == .justified, !hard, end < text.length {
                while drawn > 0, Self.isSpace(text.character(at: start + drawn - 1)) { drawn -= 1 }
            }

            var above = strut.above, below = strut.below, tallest: CGFloat = 0
            for span in spans where span.range.location < end && NSMaxRange(span.range) > start {
                above = max(above, span.above)
                below = max(below, span.below)
                if let picture = span.picture { tallest = max(tallest, picture.size.height) }
            }
            let height = max(above + below, tallest)
            var marks: [DocxMark] = []
            // Dòng chỉ có dấu xuống dòng thì không có gì để vẽ (và khoảng dài 0 với Core Text nghĩa là "tới hết chuỗi").
            if drawn > 0 {
                let range = CFRange(location: start, length: drawn)
                var line = CTTypesetterCreateLineWithOffset(typesetter, range, Double(indent))
                let shown = Self.shownWidth(line)
                var shift: CGFloat = 0
                switch paragraph.alignment {
                case .left: break
                case .center: shift = max((available - shown) / 2, 0)
                case .right: shift = max(available - shown, 0)
                case .justified:
                    // Dòng cuối đoạn và dòng trước dấu xuống dòng để tự nhiên.
                    if !hard, end < text.length, let spread = spread(range, indent: indent, by: available - shown) {
                        line = spread
                    }
                }
                let origin = CGPoint(x: x + paragraph.left + indent + shift, y: top + height - below)
                marks.append(.text(line, origin: origin))
                marks.append(contentsOf: decorations(of: line, range: NSRange(location: start, length: drawn),
                                                     origin: origin, bottom: top + height))
            }
            lines.append(Line(top: top, height: height, marks: marks))
            top += height
            start = end
        }
        return lines
    }

    /// Dòng căn đều như Word: phần thiếu chia đều vào các dấu cách của dòng, chữ cái không giãn (`CTLineCreateJustifiedLine`
    /// giãn cả giữa các chữ cái khi dòng thiếu nhiều, như dòng có ô chấm dài bị đẩy xuống dòng sau). Dòng không có dấu cách
    /// nào thì để nguyên (nil). Dựng lại trên cả chuỗi để chỉ số ký tự của dòng vẫn như dòng gốc.
    private func spread(_ range: CFRange, indent: CGFloat, by extra: CGFloat) -> CTLine? {
        guard extra > 0.01 else { return nil }
        let spaces = (range.location..<(range.location + range.length)).filter { text.character(at: $0) == 0x20 }
        guard !spaces.isEmpty else { return nil }
        let widened = NSMutableAttributedString(attributedString: attributed)
        let kern = NSAttributedString.Key(kCTKernAttributeName as String)
        for index in spaces {
            widened.addAttribute(kern, value: extra / CGFloat(spaces.count), range: NSRange(location: index, length: 1))
        }
        return CTTypesetterCreateLineWithOffset(CTTypesetterCreateWithAttributedString(widened), range, Double(indent))
    }

    /// Ảnh và nét gạch chân của một dòng: `range` là khoảng chữ của dòng, `origin` là đầu đường chân dòng, `bottom` là
    /// đáy dòng.
    private func decorations(of line: CTLine, range: NSRange, origin: CGPoint, bottom: CGFloat) -> [DocxMark] {
        var marks: [DocxMark] = []
        for span in spans where span.range.location < NSMaxRange(range) && NSMaxRange(span.range) > range.location {
            let from = CGFloat(CTLineGetOffsetForStringIndex(line, max(span.range.location, range.location), nil))
            if let picture = span.picture {
                guard let image = picture.image else { continue }
                marks.append(.picture(image, CGRect(x: origin.x + from, y: bottom - picture.size.height,
                                                    width: picture.size.width, height: picture.size.height)))
            } else if let underline = span.underline {
                let to = CGFloat(CTLineGetOffsetForStringIndex(line, min(NSMaxRange(span.range), NSMaxRange(range)), nil))
                guard to > from else { continue }
                marks.append(.bar(CGRect(x: origin.x + from, y: origin.y + underline.offset - underline.thickness / 2,
                                         width: to - from, height: underline.thickness)))
            }
        }
        return marks
    }

    // MARK: Vẽ

    /// Vẽ một dòng có đầu đường chân dòng ở `origin` (toạ độ của `context`, y hướng lên).
    static func draw(_ line: CTLine, at origin: CGPoint, in context: CGContext) {
        for case let run as CTRun in CTLineGetGlyphRuns(line) as NSArray {
            let attributes = CTRunGetAttributes(run) as NSDictionary
            // Ký tự giữ chỗ của ảnh không vẽ: ảnh có dấu riêng, và chữ của PDF không lẫn ký tự lạ.
            if attributes[pictureKey] != nil { continue }
            context.textMatrix = .identity
            context.textPosition = origin
            if let character = attributes[shapeKey] as? String, let standIn = attributes[standInKey] as? String,
               let font = attributes[kCTFontAttributeName as String] {
                drawShapes(run, font: font as! CTFont, character: character, standIn: standIn, at: origin, in: context)
            } else {
                CTRunDraw(run, context, CFRange(location: 0, length: 0))
            }
        }
    }

    /// Vẽ các glyph của run bằng nét tô (hình y hệt chữ), rồi đặt chồng lên đúng chỗ đó một lớp chữ không hiện của mặt chữ
    /// ghi đúng mã, để chép và tìm trong PDF ra đúng ký tự.
    private static func drawShapes(_ run: CTRun, font: CTFont, character: String, standIn: String, at origin: CGPoint,
                                   in context: CGContext) {
        let count = CTRunGetGlyphCount(run)
        guard count > 0 else { return }
        var glyphs = [CGGlyph](repeating: 0, count: count), positions = [CGPoint](repeating: .zero, count: count)
        CTRunGetGlyphs(run, CFRange(location: 0, length: 0), &glyphs)
        CTRunGetPositions(run, CFRange(location: 0, length: 0), &positions)
        context.saveGState()
        context.setFillColor(gray: 0, alpha: 1)
        for (glyph, position) in zip(glyphs, positions) {
            var place = CGAffineTransform(translationX: origin.x + position.x, y: origin.y + position.y)
            if let outline = CTFontCreatePathForGlyph(font, glyph, &place) {
                context.addPath(outline)
                context.fillPath()
            }
        }
        let reader = CTFontCreateWithName(standIn as CFString, CTFontGetSize(font), nil)
        let hidden = NSAttributedString(string: String(repeating: character, count: count),
                                        attributes: [NSAttributedString.Key(kCTFontAttributeName as String): reader])
        let layer = CTLineCreateWithAttributedString(hidden)
        let width = CTRunGetTypographicBounds(run, CFRange(location: 0, length: 0), nil, nil, nil)
        let layerWidth = CTLineGetTypographicBounds(layer, nil, nil, nil)
        context.setTextDrawingMode(.invisible)
        context.textMatrix = CGAffineTransform(scaleX: layerWidth > 0 ? CGFloat(width / layerWidth) : 1, y: 1)
        context.textPosition = CGPoint(x: origin.x + positions[0].x, y: origin.y + positions[0].y)
        CTLineDraw(layer, context)
        context.restoreGState()
        context.textMatrix = .identity
    }

    // MARK: Bề rộng theo nội dung (để co cột bảng)

    /// Bề rộng hẹp nhất mà không từ nào phải gãy: từ dài nhất, tính theo chỗ được phép xuống dòng.
    private(set) lazy var minimumWidth: CGFloat = {
        var widest: CGFloat = 0
        let all = CFRange(location: 0, length: text.length)
        if text.length > 0, let tokens = CFStringTokenizerCreate(nil, text, all, kCFStringTokenizerUnitLineBreak, nil) {
            while !CFStringTokenizerAdvanceToNextToken(tokens).isEmpty {
                let range = CFStringTokenizerGetCurrentTokenRange(tokens)
                guard range.length > 0 else { continue }
                let indent = range.location == 0 ? paragraph.firstLine : 0
                widest = max(widest, measure(NSRange(location: range.location, length: range.length)) + indent)
            }
        }
        return max(widest + paragraph.left + paragraph.right, 0)
    }()

    /// Bề rộng để không dòng nào phải xuống: dòng dài nhất giữa các chỗ xuống dòng cứng.
    private(set) lazy var preferredWidth: CGFloat = {
        var widest: CGFloat = 0
        var start = 0
        for index in 0...text.length where index == text.length || Self.isLineEnd(text.character(at: index)) {
            let indent = start == 0 ? paragraph.firstLine : 0
            widest = max(widest, measure(NSRange(location: start, length: index - start)) + indent)
            start = index + 1
        }
        return max(widest + paragraph.left + paragraph.right, minimumWidth)
    }()

    /// Bề rộng phần nhìn thấy của một khoảng chữ đặt trên một dòng (khoảng trắng cuối dòng không tính).
    private func measure(_ range: NSRange) -> CGFloat {
        guard let typesetter, range.length > 0 else { return 0 }
        return Self.shownWidth(CTTypesetterCreateLine(typesetter, CFRange(location: range.location, length: range.length)))
    }

    private static func shownWidth(_ line: CTLine) -> CGFloat {
        CGFloat(CTLineGetTypographicBounds(line, nil, nil, nil)) - CGFloat(CTLineGetTrailingWhitespaceWidth(line))
    }

    // MARK: Phụ trợ

    /// Phần trên và dưới đường chân dòng mà chữ của phông này chiếm trong dòng: chiều cao = hệ số × cỡ chữ.
    private static func extent(_ font: CTFont, factor: CGFloat) -> (above: CGFloat, below: CGFloat) {
        let ascent = CTFontGetAscent(font), descent = CTFontGetDescent(font)
        let half = (factor * CTFontGetSize(font) - ascent - descent) / 2
        return (ascent + half, descent + half)
    }

    private static func isLineEnd(_ unit: unichar) -> Bool {
        unit == 0x0A || unit == 0x0D || unit == 0x2028 || unit == 0x2029 || unit == 0x0B || unit == 0x0C
    }

    private static func isSpace(_ unit: unichar) -> Bool { unit == 0x20 || unit == 0x09 }

    private static func advance(of character: String, in font: CTFont) -> CGFloat {
        var units = Array(character.utf16)
        var glyphs = [CGGlyph](repeating: 0, count: units.count)
        guard CTFontGetGlyphsForCharacters(font, &units, &glyphs, units.count) else { return CTFontGetSize(font) / 4 }
        return CGFloat(CTFontGetAdvancesForGlyphs(font, .horizontal, glyphs, nil, glyphs.count))
    }

    /// Ký tự giữ chỗ của ảnh rộng đúng bằng ảnh; chiều cao do `lines` tự tính nên ở đây để 0.
    private static func delegate(width: CGFloat) -> CTRunDelegate? {
        let box = UnsafeMutablePointer<CGFloat>.allocate(capacity: 1)
        box.initialize(to: width)
        var callbacks = CTRunDelegateCallbacks(
            version: kCTRunDelegateCurrentVersion,
            dealloc: { $0.assumingMemoryBound(to: CGFloat.self).deallocate() },
            getAscent: { _ in 0 },
            getDescent: { _ in 0 },
            getWidth: { $0.assumingMemoryBound(to: CGFloat.self).pointee })
        guard let delegate = CTRunDelegateCreate(&callbacks, box) else {
            box.deallocate()
            return nil
        }
        return delegate
    }

    /// Bước tab đều nhau tính từ mép trái của đoạn; bỏ 12 mốc tab mặc định (28 pt) của Core Text.
    private static func tabStyle(interval: CGFloat) -> CTParagraphStyle {
        var interval = interval
        var stops = [] as CFArray
        return withUnsafePointer(to: &interval) { intervalPointer in
            withUnsafePointer(to: &stops) { stopsPointer in
                let settings = [
                    CTParagraphStyleSetting(spec: .defaultTabInterval, valueSize: MemoryLayout<CGFloat>.size,
                                            value: intervalPointer),
                    CTParagraphStyleSetting(spec: .tabStops, valueSize: MemoryLayout<CFArray>.size, value: stopsPointer),
                ]
                return CTParagraphStyleCreate(settings, settings.count)
            }
        }
    }
}

/// Một dãy khối xếp dọc trong một vùng (cả tờ, hoặc một ô bảng). Lề dưới của khối trên và lề trên của khối dưới gộp lại, lấy
/// cái lớn hơn, như lề của hai khối liền nhau trong CSS.
final class DocxFlow {
    enum Item {
        case paragraph(DocxParagraphSetter)
        case table(DocxTableSetter)
    }

    let items: [Item]

    init(_ blocks: [DocxBody.Block], fonts: DocxFonts) {
        items = blocks.map { block in
            switch block {
            case .paragraph(let paragraph): return .paragraph(DocxParagraphSetter(paragraph, fonts: fonts))
            case .table(let table): return .table(DocxTableSetter(table, fonts: fonts))
            }
        }
    }

    private(set) lazy var minimumWidth: CGFloat = items.reduce(0) { widest, item in
        switch item {
        case .paragraph(let setter): return max(widest, setter.minimumWidth)
        case .table(let setter): return max(widest, setter.minimumWidth)
        }
    }

    private(set) lazy var preferredWidth: CGFloat = items.reduce(0) { widest, item in
        switch item {
        case .paragraph(let setter): return max(widest, setter.preferredWidth)
        case .table(let setter): return max(widest, setter.preferredWidth)
        }
    }

    /// Dàn trong cột rộng `width` có góc trên trái ở (x, y). `closed`: vùng kín như ô bảng, lề dưới của khối cuối nằm trong
    /// vùng; ở cuối tờ thì lề đó bỏ đi.
    func layout(x: CGFloat, y: CGFloat, width: CGFloat, closed: Bool) -> (fragments: [DocxFragment], height: CGFloat) {
        var fragments: [DocxFragment] = []
        var cursor = y
        var pending: CGFloat?
        for item in items {
            switch item {
            case .paragraph(let setter):
                cursor += pending.map { max($0, setter.paragraph.before) } ?? setter.paragraph.before
                let lines = setter.lines(x: x, y: cursor, width: width)
                fragments.append(contentsOf: Self.fragments(lines))
                cursor = lines.last.map { $0.top + $0.height } ?? cursor
                pending = setter.paragraph.after
            case .table(let setter):
                cursor += pending ?? 0
                let rows = setter.rows(x: x, y: cursor, width: width)
                fragments.append(contentsOf: rows)
                cursor = rows.last?.bottom ?? cursor
                pending = 0
            }
        }
        return (fragments, cursor - y + (closed ? pending ?? 0 : 0))
    }

    /// Gom dòng thành mảnh sao cho khi sang trang không để lại một dòng lẻ ở cuối trang hay đầu trang (mỗi bên ít nhất hai
    /// dòng, như `orphans`/`widows` mặc định của trình duyệt): đoạn tới ba dòng đi liền một khối.
    private static func fragments(_ lines: [DocxParagraphSetter.Line]) -> [DocxFragment] {
        func group(_ range: Range<Int>) -> DocxFragment {
            let part = lines[range]
            let height = part.reduce(0) { $0 + $1.height }
            return DocxFragment(kind: .lines, top: part.first?.top ?? 0, height: height, marks: part.flatMap(\.marks))
        }
        let count = lines.count
        guard count > 3 else { return lines.isEmpty ? [] : [group(0..<count)] }
        return [group(0..<2)] + (2..<(count - 2)).map { group($0..<($0 + 1)) } + [group((count - 2)..<count)]
    }
}

/// Một bảng đã chuẩn bị để dàn. Ô đệm ngang 5,4 pt, canh trên (hay giữa, dưới theo `w:vAlign` của ô); bảng rộng trọn vùng
/// chứa nó.
///
/// Cột cố định (`tblLayout` fixed) chia theo tỷ lệ lưới cột. Không cố định thì co theo nội dung như trình duyệt: mỗi cột có
/// bề rộng tối thiểu (từ dài nhất) và bề rộng mong muốn (dòng dài nhất); bảng hẹp hơn tổng mong muốn thì mỗi cột nhận phần
/// vượt tối thiểu theo cùng một tỷ lệ, rộng hơn thì phần dư chia theo bề rộng mong muốn.
final class DocxTableSetter {
    private struct Cell {
        var span: Int
        var flow: DocxFlow
        var vertical: DocxBody.VerticalAlignment
    }

    let grid: Bool
    private let fixed: [CGFloat]?
    private let rows: [[Cell]]
    let columnCount: Int

    init(_ table: DocxBody.Table, fonts: DocxFonts) {
        grid = table.grid
        rows = table.rows.map { row in
            row.map { Cell(span: $0.span, flow: DocxFlow($0.blocks, fonts: fonts), vertical: $0.vertical) }
        }
        let used = rows.map { row in row.reduce(0) { $0 + $1.span } }.max() ?? 0
        if let columns = table.fixedColumns, !columns.isEmpty {
            // Lưới thiếu cột so với hàng dài nhất: cột thiếu lấy bề rộng trung bình của các cột đã ghi.
            let average = columns.reduce(0, +) / CGFloat(columns.count)
            fixed = columns + [CGFloat](repeating: average, count: max(used - columns.count, 0))
            columnCount = max(used, columns.count)
        } else {
            fixed = nil
            columnCount = used
        }
    }

    /// Khoảng từ đường kẻ (hoặc mép ô) tới chữ: đệm ô, cộng nửa nét kẻ khi bảng kẻ ô.
    private var inset: CGFloat { DocxLayout.cellPadding + border / 2 }
    private var border: CGFloat { grid ? DocxLayout.ruleWidth : 0 }

    /// Bề rộng tối thiểu và mong muốn của từng cột, đã tính đệm ô.
    private lazy var limits: (minimum: [CGFloat], preferred: [CGFloat]) = {
        var minimum = [CGFloat](repeating: 0, count: columnCount), preferred = minimum
        for row in rows {
            var column = 0
            for cell in row where column < columnCount {
                if cell.span == 1 {
                    minimum[column] = max(minimum[column], cell.flow.minimumWidth + 2 * inset)
                    preferred[column] = max(preferred[column], cell.flow.preferredWidth + 2 * inset)
                }
                column += cell.span
            }
        }
        // Ô gộp cột chỉ nới các cột nó phủ khi tổng của chúng chưa đủ chứa nó.
        func widen(_ widths: inout [CGFloat], over range: Range<Int>, to need: CGFloat, weights: [CGFloat]) {
            let have = widths[range].reduce(0, +)
            guard need > have, !range.isEmpty else { return }
            let total = weights[range].reduce(0, +)
            for column in range {
                widths[column] += (need - have) * (total > 0 ? weights[column] / total : 1 / CGFloat(range.count))
            }
        }
        for row in rows {
            var column = 0
            for cell in row where column < columnCount {
                let range = column..<min(column + cell.span, columnCount)
                if cell.span > 1 {
                    let weights = preferred
                    widen(&minimum, over: range, to: cell.flow.minimumWidth + 2 * inset, weights: weights)
                    widen(&preferred, over: range, to: cell.flow.preferredWidth + 2 * inset, weights: weights)
                }
                column = range.upperBound
            }
        }
        for column in 0..<columnCount { preferred[column] = max(preferred[column], minimum[column]) }
        return (minimum, preferred)
    }()

    var minimumWidth: CGFloat { limits.minimum.reduce(0, +) }
    var preferredWidth: CGFloat { limits.preferred.reduce(0, +) }

    /// Bề rộng từng cột khi bảng rộng `width`.
    func columnWidths(_ width: CGFloat) -> [CGFloat] {
        guard columnCount > 0 else { return [] }
        let even = [CGFloat](repeating: width / CGFloat(columnCount), count: columnCount)
        if let fixed {
            let total = fixed.reduce(0, +)
            return total > 0 ? fixed.map { width * $0 / total } : even
        }
        let (minimum, preferred) = limits
        let low = minimum.reduce(0, +), high = preferred.reduce(0, +)
        if width <= low { return low > 0 ? minimum.map { $0 * width / low } : even }
        if width < high {
            let share = (width - low) / (high - low)
            return zip(minimum, preferred).map { $0 + ($1 - $0) * share }
        }
        return high > 0 ? preferred.map { $0 * width / high } : even
    }

    /// Dàn bảng rộng `width` có góc trên trái ở (x, y): mỗi hàng một mảnh, không cắt được khi sang trang.
    func rows(x: CGFloat, y: CGFloat, width: CGFloat) -> [DocxFragment] {
        var edges = [x]
        for column in columnWidths(width) { edges.append(edges[edges.count - 1] + column) }
        var fragments: [DocxFragment] = []
        var top = y
        for row in rows {
            var marks: [DocxMark] = []
            var frames: [(x: CGFloat, width: CGFloat)] = []
            var placed: [(cell: Cell, x: CGFloat, width: CGFloat, height: CGFloat, marks: [DocxMark])] = []
            var tallest: CGFloat = 0
            var column = 0
            for cell in row where column < columnCount {
                let next = min(column + cell.span, columnCount)
                let left = edges[column], span = edges[next] - left
                let width = max(span - 2 * inset, 1)
                let content = cell.flow.layout(x: left + inset, y: top + border / 2, width: width, closed: true)
                placed.append((cell, left + inset, width, content.height, content.fragments.flatMap(\.marks)))
                tallest = max(tallest, content.height)
                frames.append((left, span))
                column = next
            }
            // Ô canh giữa hay dưới: dàn lại thấp xuống phần chênh với ô cao nhất của hàng (hay nửa phần đó).
            for cell in placed {
                let spare = tallest - cell.height
                guard cell.cell.vertical != .top, spare > 0.001 else {
                    marks.append(contentsOf: cell.marks)
                    continue
                }
                let drop = cell.cell.vertical == .center ? spare / 2 : spare
                let moved = cell.cell.flow.layout(x: cell.x, y: top + border / 2 + drop, width: cell.width, closed: true)
                marks.append(contentsOf: moved.fragments.flatMap(\.marks))
            }
            let height = tallest + border
            if grid {
                for frame in frames { marks.append(.frame(CGRect(x: frame.x, y: top, width: frame.width, height: height))) }
            }
            fragments.append(DocxFragment(kind: .row, top: top, height: height, marks: marks))
            top += height
        }
        return fragments
    }
}
