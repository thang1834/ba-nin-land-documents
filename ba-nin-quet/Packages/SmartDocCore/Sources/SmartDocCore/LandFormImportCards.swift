import CoreGraphics
import Foundation
import ImageIO
import UniformTypeIdentifiers

/// Tờ GT in các mặt thẻ căn cước (ba-nin in cả hai mặt thẻ lên một tờ A4, mỗi mặt một ảnh; đơn nhập từ file giữ nguyên tờ
/// đó làm trang GT): tìm từng mặt thẻ trên tờ, để ô Mặt trước / Mặt sau của hồ sơ hiện đúng ảnh từng mặt và bản đơn dựng
/// lại có hai ảnh thẻ. Trang GT không đổi.
///
/// Chỉ nhận khi chắc: trang không xoay, mọi ảnh lớn trên trang đều có dáng thẻ (tỷ lệ gần 85,6 × 54) và không chồng lên
/// nhau. Trang quét cả tờ (một ảnh khổ A4 chụp hai thẻ) hay trang có hình khác thì không phải tờ in thẻ.
public enum LandFormImportCards {
    /// Tỷ lệ cạnh dài / cạnh ngắn chấp nhận là một mặt thẻ; thẻ căn cước là 85,6 / 54 ≈ 1,585.
    static let cardRatio: ClosedRange<CGFloat> = 1.45...1.75
    /// Ảnh nhỏ hơn tỷ lệ này của trang (logo, dấu) không tính.
    static let minimumShare: CGFloat = 0.02
    /// Cạnh dài tối đa của ảnh thẻ khi phải dựng lại (ảnh không phải JPEG, hay ảnh vẽ xoay).
    static let maxEdge: CGFloat = 2400

    /// Một ảnh vẽ trên trang: khung trong hệ tọa độ trang (điểm) và luồng ảnh của nó.
    struct Placed {
        var frame: CGRect
        var stream: CGPDFStreamRef
        /// Ảnh vẽ thẳng, không xoay, không lật: dữ liệu JPEG trong file dùng nguyên được.
        var upright: Bool
    }

    /// Số mặt thẻ trên tờ GT là file PDF một trang; 0 khi không phải tờ in thẻ (ảnh chụp, nhiều trang, file hỏng…).
    public static func cardCount(inPDF url: URL) -> Int {
        guard let page = singlePage(url) else { return 0 }
        return placedCards(on: page)?.count ?? 0
    }

    /// Ảnh JPEG của từng mặt thẻ trên tờ GT là file PDF một trang, từ trên xuống; nil khi không phải tờ in thẻ.
    public static func cards(inPDF url: URL) -> [PagePayload]? {
        guard let page = singlePage(url) else { return nil }
        return cards(on: page)
    }

    private static func singlePage(_ url: URL) -> CGPDFPage? {
        guard let document = CGPDFDocument(url as CFURL), document.numberOfPages == 1 else { return nil }
        return document.page(at: 1)
    }

    /// Các mặt thẻ trên trang, từ trên xuống, trái sang phải; nil khi trang không phải trang thẻ tách được.
    public static func cards(on page: CGPDFPage) -> [PagePayload]? {
        guard let ordered = placedCards(on: page) else { return nil }
        var payloads: [PagePayload] = []
        for item in ordered {
            guard let payload = payload(item, page: page) else { return nil }
            payloads.append(payload)
        }
        return payloads
    }

    /// Các ảnh thẻ trên trang theo thứ tự đọc; nil khi trang không phải tờ in thẻ.
    static func placedCards(on page: CGPDFPage) -> [Placed]? {
        guard page.rotationAngle % 360 == 0 else { return nil }
        let box = page.getBoxRect(.mediaBox)
        let pageArea = box.width * box.height
        guard pageArea > 0 else { return nil }
        let large = images(on: page).filter { $0.frame.width * $0.frame.height >= pageArea * minimumShare }
        guard (1...4).contains(large.count), large.allSatisfy({ isCard($0.frame) }) else { return nil }
        // Hai ảnh chồng nhau thì không phải các mặt thẻ đặt cạnh nhau.
        for (i, a) in large.enumerated() {
            for b in large[(i + 1)...] {
                let overlap = a.frame.intersection(b.frame)
                if !overlap.isNull, overlap.width * overlap.height > 0.05 * min(area(a.frame), area(b.frame)) { return nil }
            }
        }
        return large.sorted { a, b in
            // Cùng một hàng khi hai khung chồng nhau theo chiều dọc quá nửa: trái trước; khác hàng: trên trước (y lớn là trên).
            let shared = min(a.frame.maxY, b.frame.maxY) - max(a.frame.minY, b.frame.minY)
            if shared > 0.5 * min(a.frame.height, b.frame.height) { return a.frame.minX < b.frame.minX }
            return a.frame.midY > b.frame.midY
        }
    }

    private static func area(_ rect: CGRect) -> CGFloat { rect.width * rect.height }

    static func isCard(_ frame: CGRect) -> Bool {
        let long = max(frame.width, frame.height), short = min(frame.width, frame.height)
        return short > 0 && cardRatio.contains(long / short)
    }

    /// Ảnh của một mặt thẻ: dữ liệu JPEG gốc khi ảnh là JPEG vẽ thẳng (không mất nét gì), không thì dựng lại đúng vùng đó
    /// của trang ở độ phân giải của ảnh.
    private static func payload(_ item: Placed, page: CGPDFPage) -> PagePayload? {
        guard let info = item.stream.dictionary else { return nil }
        var pixelWidth: CGPDFInteger = 0, pixelHeight: CGPDFInteger = 0
        CGPDFDictionaryGetInteger(info, "Width", &pixelWidth)
        CGPDFDictionaryGetInteger(info, "Height", &pixelHeight)
        if item.upright {
            var format = CGPDFDataFormat.raw
            if let data = CGPDFStreamCopyData(item.stream, &format) as Data?, format == .jpegEncoded,
               let source = CGImageSourceCreateWithData(data as CFData, nil), CGImageSourceGetCount(source) > 0,
               let properties = CGImageSourceCopyPropertiesAtIndex(source, 0, nil) as? [CFString: Any],
               let width = properties[kCGImagePropertyPixelWidth] as? Int,
               let height = properties[kCGImagePropertyPixelHeight] as? Int, width > 0, height > 0,
               // JPEG CMYK hay đảo màu (Adobe) thì để Core Graphics dựng lại cho đúng màu.
               (properties[kCGImagePropertyColorModel] as? String) != (kCGImagePropertyColorModelCMYK as String) {
                return PagePayload(data: data, fileExtension: "jpg", width: width, height: height)
            }
        }
        return rendered(item.frame, page: page, pixels: CGFloat(max(pixelWidth, pixelHeight)))
    }

    /// Dựng lại một vùng của trang thành JPEG, cạnh dài bằng số điểm ảnh của ảnh gốc (tối đa `maxEdge`).
    private static func rendered(_ frame: CGRect, page: CGPDFPage, pixels: CGFloat) -> PagePayload? {
        let long = max(frame.width, frame.height)
        guard long > 0 else { return nil }
        let scale = min(max(pixels, long * 300 / 72), maxEdge) / long
        let width = Int((frame.width * scale).rounded()), height = Int((frame.height * scale).rounded())
        guard width > 0, height > 0,
              let context = CGContext(data: nil, width: width, height: height, bitsPerComponent: 8, bytesPerRow: 0,
                                      space: CGColorSpace(name: CGColorSpace.sRGB) ?? CGColorSpaceCreateDeviceRGB(),
                                      bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue) else { return nil }
        context.setFillColor(CGColor(gray: 1, alpha: 1))
        context.fill(CGRect(x: 0, y: 0, width: width, height: height))
        context.interpolationQuality = .high
        context.scaleBy(x: scale, y: scale)
        context.translateBy(x: -frame.minX, y: -frame.minY)
        context.drawPDFPage(page)
        guard let image = context.makeImage() else { return nil }
        let output = NSMutableData()
        guard let destination = CGImageDestinationCreateWithData(output, UTType.jpeg.identifier as CFString, 1, nil) else {
            return nil
        }
        CGImageDestinationAddImage(destination, image, [kCGImageDestinationLossyCompressionQuality: 0.92] as CFDictionary)
        guard CGImageDestinationFinalize(destination) else { return nil }
        return PagePayload(data: output as Data, fileExtension: "jpg", width: width, height: height)
    }

    // MARK: Đọc trang

    /// Trạng thái khi đi qua lệnh vẽ của trang: ma trận hiện hành, chồng `q`/`Q`, các ảnh đã gặp.
    private final class Walk {
        var matrix = CGAffineTransform.identity
        var saved: [CGAffineTransform] = []
        var placed: [Placed] = []
        var xObjects: CGPDFDictionaryRef?
        /// Gặp thứ không đọc được (form XObject lồng ảnh): coi như không biết trang có gì.
        var unknown = false
    }

    /// Mọi ảnh vẽ trực tiếp trên trang, kèm khung. Ảnh nằm trong form XObject thì trả rỗng (không chắc vị trí, giữ nguyên trang).
    static func images(on page: CGPDFPage) -> [Placed] {
        let walk = Walk()
        walk.xObjects = xObjects(of: page)
        guard let table = CGPDFOperatorTableCreate() else { return [] }
        CGPDFOperatorTableSetCallback(table, "q") { _, info in
            guard let info else { return }
            let walk = Unmanaged<Walk>.fromOpaque(info).takeUnretainedValue()
            walk.saved.append(walk.matrix)
        }
        CGPDFOperatorTableSetCallback(table, "Q") { _, info in
            guard let info else { return }
            let walk = Unmanaged<Walk>.fromOpaque(info).takeUnretainedValue()
            if let last = walk.saved.popLast() { walk.matrix = last }
        }
        CGPDFOperatorTableSetCallback(table, "cm") { scanner, info in
            guard let info else { return }
            let walk = Unmanaged<Walk>.fromOpaque(info).takeUnretainedValue()
            var values = [CGPDFReal](repeating: 0, count: 6)
            // Số lấy ra theo thứ tự ngược: f, e, d, c, b, a.
            for index in stride(from: 5, through: 0, by: -1) {
                guard CGPDFScannerPopNumber(scanner, &values[index]) else { walk.unknown = true; return }
            }
            let step = CGAffineTransform(a: values[0], b: values[1], c: values[2], d: values[3], tx: values[4], ty: values[5])
            walk.matrix = step.concatenating(walk.matrix)
        }
        CGPDFOperatorTableSetCallback(table, "Do") { scanner, info in
            guard let info else { return }
            let walk = Unmanaged<Walk>.fromOpaque(info).takeUnretainedValue()
            var name: UnsafePointer<CChar>?
            guard CGPDFScannerPopName(scanner, &name), let name, let objects = walk.xObjects else { walk.unknown = true; return }
            var stream: CGPDFStreamRef?
            guard CGPDFDictionaryGetStream(objects, name, &stream), let stream, let info = stream.dictionary else {
                walk.unknown = true
                return
            }
            var subtype: UnsafePointer<CChar>?
            guard CGPDFDictionaryGetName(info, "Subtype", &subtype), let subtype else { walk.unknown = true; return }
            guard String(cString: subtype) == "Image" else {
                // Form XObject có thể chứa ảnh mà ta không lần vào: không đoán.
                walk.unknown = true
                return
            }
            let m = walk.matrix
            let frame = CGRect(x: 0, y: 0, width: 1, height: 1).applying(m)
            let upright = abs(m.b) < 1e-6 && abs(m.c) < 1e-6 && m.a > 0 && m.d > 0
            walk.placed.append(Placed(frame: frame, stream: stream, upright: upright))
        }
        let content = CGPDFContentStreamCreateWithPage(page)
        let scanner = CGPDFScannerCreate(content, table, Unmanaged.passUnretained(walk).toOpaque())
        CGPDFScannerScan(scanner)
        CGPDFScannerRelease(scanner)
        CGPDFContentStreamRelease(content)
        CGPDFOperatorTableRelease(table)
        return walk.unknown ? [] : walk.placed
    }

    /// Bảng XObject của trang; trang không tự có Resources thì lấy của nút cha (Resources được thừa kế).
    private static func xObjects(of page: CGPDFPage) -> CGPDFDictionaryRef? {
        var node = page.dictionary
        while let current = node {
            var resources: CGPDFDictionaryRef?
            if CGPDFDictionaryGetDictionary(current, "Resources", &resources), let resources {
                var objects: CGPDFDictionaryRef?
                return CGPDFDictionaryGetDictionary(resources, "XObject", &objects) ? objects : nil
            }
            var parent: CGPDFDictionaryRef?
            node = CGPDFDictionaryGetDictionary(current, "Parent", &parent) ? parent : nil
        }
        return nil
    }
}

private extension CGPDFStreamRef {
    var dictionary: CGPDFDictionaryRef? { CGPDFStreamGetDictionary(self) }
}
