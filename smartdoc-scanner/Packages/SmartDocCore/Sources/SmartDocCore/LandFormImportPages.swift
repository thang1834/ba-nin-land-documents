import CoreGraphics
import Foundation

/// Tách các trang của file đơn thành trang của hồ sơ: mỗi trang một file PDF một trang.
enum LandFormImportPages {
    /// Trang không có nét nào (dựng ảnh nhỏ rồi tìm điểm không trắng). Dùng cho trang không có chữ: có hình thì là trang
    /// căn cước, không có gì thì là trang thừa.
    static func isBlank(_ page: CGPDFPage) -> Bool {
        let size = ImageTools.displaySize(page)
        guard size.width > 0, size.height > 0 else { return true }
        let scale = 160 / max(size.width, size.height)
        let width = max(Int((size.width * scale).rounded()), 1), height = max(Int((size.height * scale).rounded()), 1)
        var pixels = [UInt8](repeating: 255, count: width * height)
        let drawn: Bool = pixels.withUnsafeMutableBytes { buffer in
            guard let context = CGContext(data: buffer.baseAddress, width: width, height: height, bitsPerComponent: 8,
                                          bytesPerRow: width, space: CGColorSpaceCreateDeviceGray(),
                                          bitmapInfo: CGImageAlphaInfo.none.rawValue) else { return false }
            context.setFillColor(gray: 1, alpha: 1)
            context.fill(CGRect(x: 0, y: 0, width: width, height: height))
            ImageTools.draw(page, in: CGRect(x: 0, y: 0, width: width, height: height), context: context)
            return true
        }
        // Không dựng được thì coi như có nội dung: giữ nhầm một trang còn hơn bỏ mất trang căn cước.
        return drawn && !pixels.contains { $0 < 245 }
    }

    /// Một trang của file thành `PagePayload` PDF một trang. `whole` là dữ liệu file gốc khi file chỉ có đúng trang này.
    /// `scanned`: trang là ảnh (trang căn cước), cỡ ghi theo số điểm ảnh như `ScanImport.payloads(fromPDF:)`; trang chữ ghi
    /// cỡ trang theo điểm.
    static func payload(_ page: CGPDFPage, whole: Data?, scanned: Bool) -> PagePayload? {
        let size = ImageTools.displaySize(page)
        guard size.width > 0, size.height > 0, let data = whole ?? single(page) else { return nil }
        var width = Int(size.width), height = Int(size.height)
        let megapixels = scanned ? BatchValidator.largestImage(page) : 0
        if megapixels > 0 {
            let ratio = Double(size.width / size.height)
            let tall = (megapixels * 1_000_000 / ratio).squareRoot()
            height = Int(tall)
            width = Int(tall * ratio)
        }
        return PagePayload(data: data, fileExtension: "pdf", width: max(width, 1), height: max(height, 1))
    }

    /// Vẽ lại một trang vào file PDF mới bằng Core Graphics: hình, phông và lớp chữ của trang đi theo nguyên vẹn, chữ vẫn
    /// chọn và tìm được. Riêng đơn do app này dựng có một ngoại lệ đã biết: Core Graphics ghi lại phông Times New Roman
    /// đậm theo tên glyph nên chữ "Ị" đậm chép ra thành "N" (hình vẫn đúng), xem `DocxFonts.standIn`; PDFKit cũng vậy, và
    /// bước xuất hồ sơ (`PDFComposer`) cũng vẽ lại theo cùng cách. File của Chrome không bị.
    static func single(_ page: CGPDFPage) -> Data? {
        let size = ImageTools.displaySize(page)
        var box = CGRect(origin: .zero, size: size)
        let output = NSMutableData()
        guard let consumer = CGDataConsumer(data: output as CFMutableData),
              let context = CGContext(consumer: consumer, mediaBox: &box, nil) else { return nil }
        context.beginPDFPage(nil)
        ImageTools.draw(page, in: box, context: context)
        context.endPDFPage()
        context.closePDF()
        return output.length > 0 ? output as Data : nil
    }
}
