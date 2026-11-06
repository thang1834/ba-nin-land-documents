import AppKit
import Foundation
import ImageIO
import PDFKit
import UniformTypeIdentifiers

/// Đổi dữ liệu nhận từ iPhone thành các trang.
///
/// Scan Documents trả PDF nhiều trang. PDF phải được đọc trực tiếp: đi qua `NSImage` chỉ còn một trang.
public enum ScanImport {
    private static let jpegQuality: CGFloat = 0.88

    /// Tách PDF thành từng trang, giữ nguyên dữ liệu ảnh, đúng thứ tự.
    public static func payloads(fromPDF data: Data) throws -> [PagePayload] {
        guard let document = PDFDocument(data: data), document.pageCount > 0 else { throw SmartDocError.noScanData }
        var result: [PagePayload] = []
        for index in 0..<document.pageCount {
            guard let page = document.page(at: index), let copy = page.copy() as? PDFPage else {
                throw SmartDocError.noScanData
            }
            let single = PDFDocument()
            single.insert(copy, at: 0)
            guard let bytes = single.dataRepresentation() else { throw SmartDocError.noScanData }
            let box = page.bounds(for: .mediaBox)
            var width = Int(box.width), height = Int(box.height)
            if let cg = page.pageRef {
                let mp = BatchValidator.largestImage(cg)
                if mp > 0 {
                    // Lưu số pixel thật theo tỷ lệ trang để cảnh báo chất lượng đúng.
                    let ratio = box.width / max(box.height, 1)
                    let h = (mp * 1_000_000 / Double(ratio)).squareRoot()
                    height = Int(h)
                    width = Int(h * Double(ratio))
                }
            }
            result.append(PagePayload(data: bytes, fileExtension: "pdf", width: max(width, 1), height: max(height, 1)))
        }
        return result
    }

    private static func jpegData(_ image: CGImage) -> Data? {
        let data = NSMutableData()
        guard let dest = CGImageDestinationCreateWithData(data, UTType.jpeg.identifier as CFString, 1, nil) else { return nil }
        CGImageDestinationAddImage(dest, image, [kCGImageDestinationLossyCompressionQuality: jpegQuality] as CFDictionary)
        return CGImageDestinationFinalize(dest) ? data as Data : nil
    }

    /// Ảnh đơn (Take Photo, kéo thả, Camera trên bàn). Ảnh chụp có nền được cắt và nắn; không chắc thì giữ toàn ảnh.
    /// `rotation` tính theo chiều kim đồng hồ, áp dụng trước khi cắt để đọc seri thấy đúng chiều.
    /// Khi đã cắt, ảnh toàn khung đi kèm để hoàn tác được.
    public static func payload(fromImage data: Data, crop: Bool = true, rotation: Int = 0) throws -> PagePayload {
        guard let decoded = ImageTools.decode(data, maxEdge: 8192) else { throw SmartDocError.invalidImage }
        guard let turned = ImageTools.rotated(decoded, degrees: rotation) else { throw SmartDocError.invalidImage }
        guard crop else { return try whole(turned, reason: .off) }
        let analysis = DocumentCrop.analyze(turned)
        guard let quad = analysis.quad else { return try whole(turned, reason: analysis.reason ?? .noEdges) }
        guard let cut = DocumentCrop.apply(quad, to: turned),
              let jpeg = jpegData(cut), let original = jpegData(turned) else { return try whole(turned, reason: .noEdges) }
        return PagePayload(jpeg: jpeg, width: cut.width, height: cut.height, original: original, crop: .cropped)
    }

    private static func whole(_ image: CGImage, reason: CropKeepReason) throws -> PagePayload {
        guard let jpeg = jpegData(image) else { throw SmartDocError.invalidImage }
        return PagePayload(jpeg: jpeg, width: image.width, height: image.height, crop: .keptWhole(reason))
    }

    /// Cắt lại một trang đã lưu. `base` là ảnh toàn khung của trang, không tính độ xoay hiển thị.
    public static func recropped(base url: URL, quad: CropQuad) throws -> PagePayload {
        guard let data = try? Data(contentsOf: url), let image = ImageTools.decode(data, maxEdge: 8192),
              let cut = DocumentCrop.apply(quad, to: image), let jpeg = jpegData(cut)
        else { throw SmartDocError.invalidImage }
        return PagePayload(jpeg: jpeg, width: cut.width, height: cut.height, crop: .cropped)
    }

    public static func payloads(fromFile url: URL) throws -> [PagePayload] {
        let data = try Data(contentsOf: url)
        if url.pathExtension.lowercased() == "pdf" { return try payloads(fromPDF: data) }
        return [try payload(fromImage: data)]
    }

    /// Kiểu app nhận qua Continuity Camera, PDF đứng đầu để giữ đủ trang.
    public static let pasteboardTypes: [NSPasteboard.PasteboardType] = [
        .pdf, NSPasteboard.PasteboardType(UTType.jpeg.identifier), .png,
        NSPasteboard.PasteboardType(UTType.heic.identifier), .tiff,
    ]

    /// Đọc từng item trên pasteboard, giữ thứ tự. Mỗi item ưu tiên PDF.
    public static func payloads(from pasteboard: NSPasteboard) throws -> [PagePayload] {
        var result: [PagePayload] = []
        for item in pasteboard.pasteboardItems ?? [] {
            if let pdf = item.data(forType: .pdf) {
                result += try payloads(fromPDF: pdf)
                continue
            }
            if let type = pasteboardTypes.dropFirst().first(where: { item.types.contains($0) }),
               let data = item.data(forType: type) {
                result.append(try payload(fromImage: data))
            }
        }
        guard !result.isEmpty else { throw SmartDocError.noScanData }
        return result
    }
}
