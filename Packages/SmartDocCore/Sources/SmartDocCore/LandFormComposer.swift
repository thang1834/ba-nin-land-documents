import Foundation

/// Đơn đã dựng xong: file Word và bản in PDF của cùng một nội dung, để bản xem trước, bản in và file xuất luôn là một.
public struct LandFormOutput: Sendable {
    public let docx: Data
    /// Đơn, kèm trang căn cước ở cuối khi có ảnh thẻ.
    public let pdf: Data
    public let pageCount: Int
    /// Số trang đầu thuộc về đơn; phần còn lại là trang căn cước.
    public let formPageCount: Int
    /// Số "tờ" của file Word (phần giữa hai chỗ ngắt trang) và số tờ đầu thuộc về đơn.
    let sheetCount: Int
    let formSheetCount: Int

    /// Chỉ các trang đơn: file `<mã> - GCN.pdf` của hồ sơ đơn. Dựng lại từ file Word chứ không cắt trang của `pdf`, xem
    /// `DocxRenderer.pdf(docx:sheets:)`.
    public func formPDF() -> Data? {
        guard formSheetCount > 0 else { return nil }
        return try? DocxRenderer.pdf(docx: docx, sheets: 0..<formSheetCount).data
    }

    /// Chỉ trang căn cước: file `<mã> - GT.pdf`. nil khi đơn không kèm ảnh thẻ.
    public func cardPDF() -> Data? {
        guard formSheetCount < sheetCount else { return nil }
        return try? DocxRenderer.pdf(docx: docx, sheets: formSheetCount..<sheetCount).data
    }
}

public enum LandFormComposer {
    /// Điền mẫu rồi dựng PDF. Trang căn cước là tờ cuối của file Word (sau chỗ ngắt trang do `LandFormDocx` thêm).
    public static func compose(_ form: LandForm, signature: Data? = nil, cards: [Data] = []) throws -> LandFormOutput {
        let docx = try LandFormDocx.fill(form, signature: signature, cards: cards)
        let rendered = try DocxRenderer.pdf(docx: docx)
        let sheets = rendered.sheetPageCounts
        // Ảnh thẻ rỗng (Data()) bị bộ điền bỏ qua, nên chỉ tính tờ căn cước khi thật sự có ảnh và tài liệu có hơn một tờ.
        let cardSheets = cards.contains { !$0.isEmpty } && sheets.count > 1 ? 1 : 0
        let formSheets = sheets.count - cardSheets
        return LandFormOutput(docx: docx, pdf: rendered.data, pageCount: rendered.pageCount,
                              formPageCount: sheets.prefix(formSheets).reduce(0, +), sheetCount: sheets.count,
                              formSheetCount: formSheets)
    }
}
