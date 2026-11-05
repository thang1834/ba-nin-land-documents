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

    /// Ảnh đơn (Take Photo, kéo thả, Camera trên bàn). Ảnh chụp có nền được cắt và nắn; không chắc thì giữ toàn ảnh.
    /// `rotation` tính theo chiều kim đồng hồ, áp dụng trước khi cắt để đọc seri thấy đúng chiều.
    public static func payload(fromImage data: Data, crop: Bool = true, rotation: Int = 0) throws -> PagePayload {
        guard let decoded = ImageTools.decode(data, maxEdge: 8192) else { throw SmartDocError.invalidImage }
        guard let turned = ImageTools.rotated(decoded, degrees: rotation) else { throw SmartDocError.invalidImage }
        let image = crop ? (DocumentCrop.crop(turned) ?? turned) : turned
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
        guard isSafe(corners: [quad.topLeft, quad.topRight, quad.bottomRight, quad.bottomLeft]) else { return nil }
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

    /// Góc theo thứ tự quanh tứ giác, tọa độ 0...1. Chỉ cắt khi chắc không mất nội dung:
    /// góc sát mép ảnh thường là giấy nằm ngoài khung, tứ giác méo mạnh thường là nhận sai.
    public static func isSafe(corners: [CGPoint]) -> Bool {
        guard corners.count == 4 else { return false }
        let margin: CGFloat = 0.01
        guard corners.allSatisfy({ $0.x >= margin && $0.x <= 1 - margin && $0.y >= margin && $0.y <= 1 - margin }) else { return false }
        let area = quadArea(corners)
        guard area > 0.1, area < 0.9, isConvex(corners) else { return false }
        func length(_ a: CGPoint, _ b: CGPoint) -> CGFloat { hypot(a.x - b.x, a.y - b.y) }
        let top = length(corners[0], corners[1]), bottom = length(corners[3], corners[2])
        let left = length(corners[0], corners[3]), right = length(corners[1], corners[2])
        guard max(top, bottom) > 0, max(left, right) > 0 else { return false }
        return min(top, bottom) / max(top, bottom) >= 0.6 && min(left, right) / max(left, right) >= 0.6
    }

    private static func isConvex(_ pts: [CGPoint]) -> Bool {
        var sign: CGFloat = 0
        for i in 0..<pts.count {
            let a = pts[i], b = pts[(i + 1) % pts.count], c = pts[(i + 2) % pts.count]
            let cross = (b.x - a.x) * (c.y - b.y) - (b.y - a.y) * (c.x - b.x)
            guard cross != 0 else { return false }
            if sign == 0 { sign = cross } else if (sign > 0) != (cross > 0) { return false }
        }
        return true
    }

    private static func quadArea(_ pts: [CGPoint]) -> CGFloat {
        var sum: CGFloat = 0
        for i in 0..<pts.count {
            let a = pts[i], b = pts[(i + 1) % pts.count]
            sum += a.x * b.y - b.x * a.y
        }
        return abs(sum) / 2
    }
}
