import AppKit
import CoreImage
import Foundation
import ImageIO
import PDFKit
import UniformTypeIdentifiers
import Vision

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

    /// Ảnh đơn (Take Photo, kéo thả). Ảnh chụp có nền được cắt và nắn; không tìm thấy tài liệu thì giữ nguyên.
    public static func payload(fromImage data: Data, crop: Bool = true) throws -> PagePayload {
        guard let decoded = ImageTools.decode(data, maxEdge: 8192) else { throw SmartDocError.invalidImage }
        let image = crop ? (DocumentCrop.crop(decoded) ?? decoded) : decoded
        guard let jpeg = jpegData(image) else { throw SmartDocError.invalidImage }
        return PagePayload(jpeg: jpeg, width: image.width, height: image.height)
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

/// Cắt và nắn tài liệu trong ảnh chụp bằng Vision và Core Image.
public enum DocumentCrop {
    private static let context = CIContext()

    /// Trả nil khi không chắc: không thấy tài liệu, hoặc tài liệu gần như đã kín ảnh.
    public static func crop(_ image: CGImage) -> CGImage? {
        let request = VNDetectDocumentSegmentationRequest()
        try? VNImageRequestHandler(cgImage: image, options: [:]).perform([request])
        guard let quad = request.results?.first, quad.confidence >= 0.8 else { return nil }
        let area = quadArea(quad)
        guard area > 0.1, area < 0.9 else { return nil }
        let w = CGFloat(image.width), h = CGFloat(image.height)
        func point(_ p: CGPoint) -> CIVector { CIVector(x: p.x * w, y: p.y * h) }
        guard let filter = CIFilter(name: "CIPerspectiveCorrection") else { return nil }
        filter.setValue(CIImage(cgImage: image), forKey: kCIInputImageKey)
        filter.setValue(point(quad.topLeft), forKey: "inputTopLeft")
        filter.setValue(point(quad.topRight), forKey: "inputTopRight")
        filter.setValue(point(quad.bottomLeft), forKey: "inputBottomLeft")
        filter.setValue(point(quad.bottomRight), forKey: "inputBottomRight")
        return filter.outputImage.flatMap { context.createCGImage($0, from: $0.extent) }
    }

    private static func quadArea(_ q: VNRectangleObservation) -> CGFloat {
        let pts = [q.topLeft, q.topRight, q.bottomRight, q.bottomLeft]
        var sum: CGFloat = 0
        for i in 0..<4 {
            let a = pts[i], b = pts[(i + 1) % 4]
            sum += a.x * b.y - b.x * a.y
        }
        return abs(sum) / 2
    }
}
