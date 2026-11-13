import CoreGraphics
import CoreText
import Foundation

/// Bản in PDF của một file Word.
public struct DocxPDF: Sendable {
    public let data: Data
    public let pageCount: Int
    /// Số trang PDF của từng "tờ" (phần thân giữa hai chỗ ngắt trang `w:br w:type="page"`), theo thứ tự.
    public let sheetPageCounts: [Int]
}

public enum DocxRenderError: LocalizedError, Equatable {
    /// Không phải docx, thiếu `word/document.xml` hoặc XML hỏng.
    case unreadable

    public var errorDescription: String? {
        switch self {
        case .unreadable: return "Không đọc được file Word của đơn — tạo lại đơn rồi thử lại."
        }
    }
}

/// Dựng file Word của Đơn đăng ký đất đai thành PDF để in và lưu vào hồ sơ. Bản Swift của `html_don` bên Python: cùng luật
/// đọc file Word (xem `DocxBody`), nhưng thay vì ra HTML cho trình duyệt in thì tự dàn trang bằng Core Text và vẽ thẳng vào
/// PDF. Không dùng bộ đọc Word của macOS (`NSAttributedString` với `.officeOpenXML`): nó làm mất ảnh, mất khoảng cách đoạn,
/// chia đều cột bảng và tự kẻ viền bảng không viền.
public enum DocxRenderer {
    /// Tờ dài hơn vùng chữ không quá mức này thì thu nhỏ cho vừa một trang (như "Fit to page" của hộp in).
    static let fitAllowance: CGFloat = 0.18
    /// Chừa 2 px của trình duyệt (1,5 pt) khi so với chiều cao vùng chữ, để sai số làm tròn không đẩy dòng cuối sang trang.
    static let fitSlack: CGFloat = 1.5

    /// Một trang PDF: các mảnh của tờ nằm trên trang, `offset` là vị trí đỉnh trang trong chiều dài của tờ, `scale` < 1 khi
    /// cả tờ được thu nhỏ cho vừa một trang.
    struct Page {
        var scale: CGFloat
        var offset: CGFloat
        var fragments: [DocxFragment]
    }

    struct Plan {
        var margins: DocxBody.Margins
        /// Các trang của từng tờ.
        var sheets: [[Page]]
    }

    /// File Word đã điền → PDF khổ A4 (595,28 × 841,89 pt), chữ thật (chọn và tìm được). Chạy được ngoài luồng chính và
    /// không cần cửa sổ: chỉ dùng Core Text và Core Graphics.
    ///
    /// `sheets` chọn một số tờ liền nhau (đơn không kèm trang căn cước, hay riêng trang căn cước) để ghi thành file riêng;
    /// nil là cả tài liệu. Tách bằng cách dựng lại chứ không cắt trang của PDF đã dựng: PDFKit ghi lại trang thì lớp chữ
    /// ẩn sửa chữ "Ị" đậm (`DocxParagraphSetter`) mất tác dụng, họ tên chép ra thành "THN". Khoảng không trúng tờ nào ra
    /// một trang trắng, như thân trống.
    public static func pdf(docx: Data, sheets: Range<Int>? = nil) throws -> DocxPDF {
        var planned = plan(try DocxBody(docx: docx))
        if let sheets {
            let kept = sheets.clamped(to: 0..<planned.sheets.count)
            planned.sheets = kept.isEmpty ? [[Page(scale: 1, offset: 0, fragments: [])]] : Array(planned.sheets[kept])
        }
        return try draw(planned)
    }

    /// Vùng chữ của trang A4 với lề của file.
    static func textArea(_ margins: DocxBody.Margins) -> CGSize {
        CGSize(width: max(PrintLayout.a4.width - margins.left - margins.right, 1),
               height: max(PrintLayout.a4.height - margins.top - margins.bottom, 1))
    }

    /// Dàn từng tờ riêng: vừa một trang thì một trang; dư ít thì thu nhỏ cả tờ cho vừa; dư nhiều (bảng thửa dài) thì sang
    /// trang giữa các mảnh, lề trên dưới lặp ở mỗi trang.
    static func plan(_ body: DocxBody) -> Plan {
        let area = textArea(body.margins)
        let fonts = DocxFonts()
        var sheets: [[Page]] = []
        for blocks in body.sheets {
            let flow = DocxFlow(blocks, fonts: fonts)
            let natural = flow.layout(x: 0, y: 0, width: area.width, closed: false)
            let room = area.height - fitSlack
            if natural.height <= room {
                sheets.append([Page(scale: 1, offset: 0, fragments: natural.fragments)])
            } else if natural.height < room * (1 + fitAllowance) {
                // Thu nhỏ như `zoom` của CSS: chữ nhỏ lại còn cột vẫn rộng trọn vùng chữ, tức là dàn ở cột rộng hơn rồi thu
                // cả tờ. Tỷ lệ tính từ lần dàn đầu; dàn lại chỉ có thể bằng hoặc ngắn hơn, lỡ dài hơn thì thu thêm cho vừa.
                var scale = room / natural.height
                let fitted = flow.layout(x: 0, y: 0, width: area.width / scale, closed: false)
                if fitted.height * scale > room { scale = room / fitted.height }
                sheets.append([Page(scale: scale, offset: 0, fragments: fitted.fragments)])
            } else {
                sheets.append(pages(natural.fragments, height: area.height))
            }
        }
        // Thân trống vẫn ra một trang trắng: PDF không trang nào thì không mở được.
        if sheets.isEmpty { sheets = [[Page(scale: 1, offset: 0, fragments: [])]] }
        return Plan(margins: body.margins, sheets: sheets)
    }

    /// Chia các mảnh của một tờ vào các trang cao `height`. Mảnh không vừa phần còn lại thì sang đầu trang sau (khoảng cách
    /// phía trên nó bỏ đi); mảnh cao hơn cả trang đành để tràn.
    static func pages(_ fragments: [DocxFragment], height: CGFloat) -> [Page] {
        var pages = [Page(scale: 1, offset: 0, fragments: [])]
        for fragment in fragments {
            let page = pages[pages.count - 1]
            if !page.fragments.isEmpty, fragment.bottom - page.offset > height + 0.01 {
                pages.append(Page(scale: 1, offset: fragment.top, fragments: [fragment]))
            } else {
                pages[pages.count - 1].fragments.append(fragment)
            }
        }
        return pages
    }

    static func draw(_ plan: Plan) throws -> DocxPDF {
        let output = NSMutableData()
        var box = CGRect(origin: .zero, size: PrintLayout.a4)
        guard let consumer = CGDataConsumer(data: output as CFMutableData),
              let context = CGContext(consumer: consumer, mediaBox: &box, nil) else {
            throw SmartDocError.outputNotWritten("bản in đơn")
        }
        for page in plan.sheets.joined() {
            context.beginPDFPage(nil)
            context.saveGState()
            // Gốc ở góc trên trái vùng chữ; thu nhỏ neo tại đó. Trong hệ này điểm cách đỉnh trang d nằm ở y = −d.
            context.translateBy(x: plan.margins.left, y: box.height - plan.margins.top)
            context.scaleBy(x: page.scale, y: page.scale)
            context.setFillColor(gray: 0, alpha: 1)
            context.setStrokeColor(gray: 0, alpha: 1)
            context.setLineWidth(DocxLayout.ruleWidth)
            for mark in page.fragments.flatMap(\.marks) { draw(mark, offset: page.offset, in: context) }
            context.restoreGState()
            context.endPDFPage()
        }
        context.closePDF()
        let counts = plan.sheets.map(\.count)
        return DocxPDF(data: output as Data, pageCount: counts.reduce(0, +), sheetPageCounts: counts)
    }

    private static func draw(_ mark: DocxMark, offset: CGFloat, in context: CGContext) {
        func flipped(_ rect: CGRect) -> CGRect {
            CGRect(x: rect.minX, y: offset - rect.maxY, width: rect.width, height: rect.height)
        }
        switch mark {
        case .text(let line, let origin):
            DocxParagraphSetter.draw(line, at: CGPoint(x: origin.x, y: offset - origin.y), in: context)
        case .picture(let image, let rect):
            context.draw(image, in: flipped(rect))
        case .bar(let rect):
            context.fill(flipped(rect))
        case .frame(let rect):
            context.stroke(flipped(rect))
        }
    }
}
