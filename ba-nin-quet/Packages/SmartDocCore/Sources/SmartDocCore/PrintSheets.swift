import CoreGraphics
import Foundation

/// Cách dàn các trang lên tờ A4 để in: như đem giấy tờ đi photo. Thẻ căn cước in đúng cỡ thật (ID-1, 85,6 × 53,98 mm),
/// hai mặt liền nhau chung một tờ, mặt trước ở trên; mọi trang khác (GCN, giấy tờ khổ lớn) mỗi trang một tờ, vừa khít
/// trong lề mà máy in laser in tới.
///
/// Bản xuất thì khác: mỗi trang một tờ A4 phóng hết cỡ, nên in thẳng file GT là ra thẻ to bằng cả tờ giấy.
public enum PrintLayout {
    public static let a4 = CGSize(width: PDFComposer.a4Short, height: PDFComposer.a4Long)
    /// Thẻ ID-1 (ISO/IEC 7810): căn cước, CMND, giấy phép lái xe thẻ nhựa.
    public static let card = CGSize(width: points(mm: 85.6), height: points(mm: 53.98))
    /// Lề của tờ in cả trang. Máy in laser văn phòng không in sát mép, thường chừa khoảng 4–5 mm.
    public static let margin = points(mm: 6)
    /// Khoảng trống giữa hai mặt thẻ trên cùng tờ.
    public static let cardGap = points(mm: 15)

    public static func points(mm: CGFloat) -> CGFloat { mm / 25.4 * 72 }

    /// Trang thứ `item` (tính từ 0, theo thứ tự trang của tài liệu) đặt vào `frame`, toạ độ PDF của tờ (gốc dưới trái).
    public struct Placement: Equatable, Sendable {
        public let item: Int
        public let frame: CGRect
    }

    public struct Sheet: Equatable, Sendable {
        public let size: CGSize
        public let placements: [Placement]
    }

    /// Trang có tỷ lệ cạnh của thẻ ID-1, cùng dung sai với bộ tự xếp loại giấy.
    public static func isCard(_ size: CGSize) -> Bool {
        let short = min(size.width, size.height), long = max(size.width, size.height)
        guard short > 0 else { return false }
        return DocumentKindGuess.cardAspect.contains(Double(long / short))
    }

    /// Các tờ in cho một tài liệu, giữ đúng thứ tự trang. Chỉ trang GT có dáng thẻ mới in cỡ thật; hai trang thẻ liền nhau
    /// (1–2, 3–4…) chung một tờ. Trang khác dáng chen giữa thì thẻ đứng trước nó in một mình, để mặt sau của người này
    /// không ghép với mặt trước của người kia. GCN luôn mỗi trang một tờ.
    public static func sheets(for sizes: [CGSize], kind: DocumentKind) -> [Sheet] {
        var sheets: [Sheet] = []
        var cards: [Int] = []
        func flush() {
            guard !cards.isEmpty else { return }
            sheets.append(cardSheet(cards.map { ($0, sizes[$0]) }))
            cards = []
        }
        for (index, size) in sizes.enumerated() {
            if kind == .gt, isCard(size) {
                cards.append(index)
                if cards.count == 2 { flush() }
            } else {
                flush()
                sheets.append(fullSheet(item: index, size: size))
            }
        }
        flush()
        return sheets
    }

    /// Thẻ cỡ thật theo chiều của ảnh, xếp chồng giữa tờ dọc theo thứ tự trang. Cạnh dài luôn đúng 85,6 mm, cạnh ngắn theo
    /// tỷ lệ của chính ảnh quét (cắt lệch vài phần trăm thì thẻ cao thấp theo), để ảnh chân dung và dòng mã không bị kéo méo.
    static func cardSheet(_ items: [(item: Int, size: CGSize)]) -> Sheet {
        let shapes = items.map { item -> CGSize in
            let long = max(item.size.width, item.size.height), short = min(item.size.width, item.size.height)
            let side = card.width * short / long
            return item.size.width >= item.size.height ? CGSize(width: card.width, height: side) : CGSize(width: side, height: card.width)
        }
        let total = shapes.reduce(0) { $0 + $1.height } + cardGap * CGFloat(max(shapes.count - 1, 0))
        var top = (a4.height + total) / 2
        var placements: [Placement] = []
        for (item, shape) in zip(items, shapes) {
            let frame = CGRect(x: (a4.width - shape.width) / 2, y: top - shape.height, width: shape.width, height: shape.height)
            placements.append(Placement(item: item.item, frame: frame))
            top = frame.minY - cardGap
        }
        return Sheet(size: a4, placements: placements)
    }

    /// Một trang một tờ, tờ xoay theo chiều trang, vừa khít trong lề và ở giữa tờ.
    static func fullSheet(item: Int, size: CGSize) -> Sheet {
        // Cùng quy ước với bản xuất: trang vuông ra tờ ngang.
        let landscape = size.width >= size.height
        let paper = landscape ? CGSize(width: a4.height, height: a4.width) : a4
        let box = CGRect(origin: .zero, size: paper).insetBy(dx: margin, dy: margin)
        guard size.width > 0, size.height > 0 else { return Sheet(size: paper, placements: [Placement(item: item, frame: box)]) }
        let scale = min(box.width / size.width, box.height / size.height)
        let shown = CGSize(width: size.width * scale, height: size.height * scale)
        let frame = CGRect(x: box.midX - shown.width / 2, y: box.midY - shown.height / 2, width: shown.width, height: shown.height)
        return Sheet(size: paper, placements: [Placement(item: item, frame: frame)])
    }
}

/// Dựng PDF để in từ đúng các trang như khi xuất (cùng độ xoay, làm rõ, căn mép), dàn theo `PrintLayout`.
public enum PrintComposer {
    /// Các trang của một GCN hay GT theo thứ tự, như nguồn của `PDFComposer`.
    public struct Document {
        public var kind: DocumentKind
        public var sources: [PDFComposer.Source]

        public init(kind: DocumentKind, sources: [PDFComposer.Source]) {
            self.kind = kind
            self.sources = sources
        }
    }

    /// Trang không đọc hay dựng được: tài liệu thứ `document` (tính từ 0) của danh sách, trang `page` (tính từ 1) của nó.
    public struct UnreadablePage: Error, Equatable {
        public let document: Int
        public let page: Int
    }

    /// PDF các tờ in, theo thứ tự tài liệu rồi thứ tự trang. Tài liệu rỗng được bỏ qua; không còn trang nào thì báo
    /// `emptyBatch`. Mỗi trang dựng một lần, ảnh nhúng giữ nguyên độ phân giải của bản xuất.
    public static func data(_ documents: [Document]) throws -> Data {
        let work = FileManager.default.temporaryDirectory.appendingPathComponent("smartdoc-print-\(UUID().uuidString)")
        try FileManager.default.createDirectory(at: work, withIntermediateDirectories: true)
        defer { try? FileManager.default.removeItem(at: work) }
        let output = NSMutableData()
        var box = CGRect(origin: .zero, size: PrintLayout.a4)
        guard let consumer = CGDataConsumer(data: output as CFMutableData),
              let context = CGContext(consumer: consumer, mediaBox: &box, nil) else {
            throw SmartDocError.outputNotWritten("bản in")
        }
        var printed = 0
        for (number, document) in documents.enumerated() where !document.sources.isEmpty {
            let file = work.appendingPathComponent("\(number).pdf")
            try PDFComposer.write(document.sources, to: file, unreadablePage: { UnreadablePage(document: number, page: $0) },
                                  layout: PDFComposer.tight(contentSize:))
            guard let pdf = CGPDFDocument(file as CFURL), pdf.numberOfPages == document.sources.count else {
                throw SmartDocError.outputNotWritten("bản in")
            }
            let pages = (1...pdf.numberOfPages).compactMap { pdf.page(at: $0) }
            guard pages.count == document.sources.count else { throw SmartDocError.outputNotWritten("bản in") }
            for sheet in PrintLayout.sheets(for: pages.map { $0.getBoxRect(.mediaBox).size }, kind: document.kind) {
                draw(sheet, pages: pages, in: context)
                printed += 1
            }
        }
        context.closePDF()
        guard printed > 0 else { throw SmartDocError.emptyBatch }
        return output as Data
    }

    private static func draw(_ sheet: PrintLayout.Sheet, pages: [CGPDFPage], in context: CGContext) {
        var media = CGRect(origin: .zero, size: sheet.size)
        let info = [kCGPDFContextMediaBox as String: NSData(bytes: &media, length: MemoryLayout<CGRect>.size)]
        context.beginPDFPage(info as CFDictionary)
        context.setFillColor(CGColor(red: 1, green: 1, blue: 1, alpha: 1))
        context.fill(media)
        for placement in sheet.placements {
            let page = pages[placement.item]
            let source = page.getBoxRect(.mediaBox)
            guard source.width > 0, source.height > 0 else { continue }
            context.saveGState()
            context.clip(to: placement.frame)
            context.translateBy(x: placement.frame.minX, y: placement.frame.minY)
            context.scaleBy(x: placement.frame.width / source.width, y: placement.frame.height / source.height)
            context.translateBy(x: -source.minX, y: -source.minY)
            context.drawPDFPage(page)
            context.restoreGState()
        }
        context.endPDFPage()
    }
}
