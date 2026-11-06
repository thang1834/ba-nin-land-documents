import CoreGraphics
import CoreImage
import Foundation
import ImageIO
import Vision

public struct SerialCandidate: Hashable, Sendable {
    public let serial: Serial
    /// Số biến thể ảnh đọc ra ứng viên này. Mỗi biến thể góp tối đa một phiếu.
    public let votes: Int
    public let confidence: Float

    public init(serial: Serial, votes: Int, confidence: Float) {
        self.serial = serial
        self.votes = votes
        self.confidence = confidence
    }
}

public struct SerialReading: Sendable {
    public let status: SerialStatus
    public let serial: Serial?
    public let suggestion: Serial?
    public let candidates: [SerialCandidate]
    public let variantsRun: Int
    public let variantsFailed: Int
    /// Trang đọc được là trang nội dung, không phải mặt ngoài GCN.
    public let isContentPage: Bool
    /// Số dấu hiệu trang nội dung khác nhau tìm thấy.
    public let contentMarkers: Int
}

/// Nhận ra trang nội dung của GCN. Trang này có mã khác cùng dạng với số seri,
/// nên nếu bị quét lên đầu thì không được dùng để đặt tên.
public enum CoverCheck {
    public static let contentMarkers = ["thua dat", "to ban do", "dien tich", "muc dich su dung",
                                        "thoi han su dung", "nguon goc su dung", "so vao so", "hinh thuc su dung"]
    public static let minMarkers = 2

    public static func normalized(_ text: String) -> String {
        text.replacingOccurrences(of: "Đ", with: "D").replacingOccurrences(of: "đ", with: "d")
            .folding(options: [.diacriticInsensitive, .caseInsensitive], locale: Locale(identifier: "en_US_POSIX"))
    }

    public static func markers(in text: String) -> Set<String> {
        let plain = normalized(text)
        return Set(contentMarkers.filter { plain.contains($0) })
    }
}

/// Quy tắc tự đặt tên. Thuần túy để test được và để eval dùng đúng cùng một quy tắc với app.
public enum SerialPolicy {
    public static let minVotes = 2
    public static let minConfidence: Float = 0.99
    /// Chỉ tiền tố đủ dài mới được tự đặt. Đo trên 192 GCN: mọi ca sai đều ở tiền tố một chữ,
    /// và số phiếu không tách được ca sai (≥5 phiếu vẫn còn sai). Ca này luôn cần xác nhận.
    public static let minLettersForAuto = 2

    public static func ranked(_ candidates: [SerialCandidate]) -> [SerialCandidate] {
        candidates.sorted { ($0.votes, $0.confidence) > ($1.votes, $1.confidence) }
    }

    /// Chỉ tự đặt khi có đúng một ứng viên, đủ phiếu từ các biến thể khác nhau, độ tin cậy tối đa.
    /// Mọi trường hợp khác chỉ là đề xuất; không bao giờ tự chọn giữa hai ứng viên.
    /// `complete` là false khi có biến thể lỗi: thiếu bằng chứng nên không được tự đặt.
    /// `contentPage` là true khi trang đầu là trang nội dung: mã trên đó không phải số seri nên không dùng cả làm đề xuất.
    public static func decide(_ candidates: [SerialCandidate], complete: Bool = true,
                              contentPage: Bool = false) -> (SerialStatus, Serial?, Serial?) {
        guard !contentPage else { return (.missing, nil, nil) }
        let ranked = ranked(candidates)
        guard let top = ranked.first else { return (.missing, nil, nil) }
        if complete, ranked.count == 1, top.serial.letters.count >= minLettersForAuto,
           top.votes >= minVotes, top.confidence >= minConfidence {
            return (.auto, top.serial, nil)
        }
        return (.suggested, nil, top.serial)
    }
}

/// Đọc số seri trên trang đầu của GCN bằng Vision, chạy hoàn toàn trên máy.
public final class SerialReader: @unchecked Sendable {
    public struct Variant: Sendable {
        let useRedChannel: Bool
        let orientation: CGImagePropertyOrientation
        let region: CGRect?
    }

    /// Góc dưới phải, nơi seri thường nằm. Gốc tọa độ của Vision ở dưới trái.
    private static let corner = CGRect(x: 0.5, y: 0, width: 0.5, height: 0.4)

    public static let variants: [Variant] = [
        Variant(useRedChannel: false, orientation: .up, region: nil),
        Variant(useRedChannel: false, orientation: .down, region: nil),
        Variant(useRedChannel: false, orientation: .up, region: corner),
        Variant(useRedChannel: false, orientation: .down, region: corner),
        Variant(useRedChannel: true, orientation: .up, region: nil),
        Variant(useRedChannel: true, orientation: .down, region: nil),
        Variant(useRedChannel: false, orientation: .left, region: nil),
        Variant(useRedChannel: false, orientation: .right, region: nil),
    ]

    private static let pattern = try! NSRegularExpression(
        pattern: #"(?<![A-ZĐ0-9])([A-ZĐ]{1,2})[ .\-:]{0,2}(\d{6,8})(?![0-9])"#)

    private let context = CIContext(options: [.useSoftwareRenderer: false])

    public init() {}

    /// Lấy kênh đỏ: chữ tối trên bìa đỏ trở thành chữ tối trên nền sáng.
    private func redChannel(_ image: CGImage) -> CGImage? {
        guard let filter = CIFilter(name: "CIColorMatrix") else { return nil }
        filter.setValue(CIImage(cgImage: image), forKey: kCIInputImageKey)
        let red = CIVector(x: 1, y: 0, z: 0, w: 0)
        filter.setValue(red, forKey: "inputRVector")
        filter.setValue(red, forKey: "inputGVector")
        filter.setValue(red, forKey: "inputBVector")
        return filter.outputImage.flatMap { context.createCGImage($0, from: $0.extent) }
    }

    /// Ứng viên đọc được trong một biến thể, đã khử trùng.
    /// Trả nil khi Vision lỗi, để biến thể đó được tính là thiếu bằng chứng.
    public func recognize(image: CGImage, variant: Variant) -> (found: [Serial: Float], text: String)? {
        let request = VNRecognizeTextRequest()
        request.recognitionLevel = .accurate
        request.usesLanguageCorrection = false
        request.recognitionLanguages = ["vi-VT", "en-US"]
        if let region = variant.region { request.regionOfInterest = region }
        let handler = VNImageRequestHandler(cgImage: image, orientation: variant.orientation, options: [:])
        guard (try? handler.perform([request])) != nil else { return nil }
        var found: [Serial: Float] = [:]
        var lines: [String] = []
        for observation in request.results ?? [] {
            if let best = observation.topCandidates(1).first { lines.append(best.string) }
            for candidate in observation.topCandidates(2) {
                let text = candidate.string.uppercased().precomposedStringWithCanonicalMapping
                let ns = text as NSString
                for match in Self.pattern.matches(in: text, range: NSRange(location: 0, length: ns.length)) {
                    let raw = ns.substring(with: match.range(at: 1)) + " " + ns.substring(with: match.range(at: 2))
                    guard let serial = Serial(raw) else { continue }
                    found[serial] = max(found[serial] ?? 0, candidate.confidence)
                }
            }
        }
        return (found, lines.joined(separator: " "))
    }

    /// Chạy đủ mọi biến thể trên một ảnh. Không dừng sớm vì ứng viên thứ hai chính là tín hiệu chặn tự đặt.
    public func read(image: CGImage) -> SerialReading {
        let red = redChannel(image) ?? image
        var votes: [Serial: Int] = [:]
        var confidence: [Serial: Float] = [:]
        var failed = 0
        var markers = Set<String>()
        for variant in Self.variants {
            let input = variant.useRedChannel ? red : image
            guard let result = recognize(image: input, variant: variant) else {
                failed += 1
                continue
            }
            markers.formUnion(CoverCheck.markers(in: result.text))
            for (serial, value) in result.found {
                votes[serial, default: 0] += 1
                confidence[serial] = max(confidence[serial] ?? 0, value)
            }
        }
        let list = SerialPolicy.ranked(votes.map {
            SerialCandidate(serial: $0.key, votes: $0.value, confidence: confidence[$0.key] ?? 0)
        })
        let isContent = markers.count >= CoverCheck.minMarkers
        let (status, serial, suggestion) = SerialPolicy.decide(list, complete: failed == 0, contentPage: isContent)
        return SerialReading(status: status, serial: serial, suggestion: suggestion, candidates: list,
                             variantsRun: Self.variants.count, variantsFailed: failed,
                             isContentPage: isContent, contentMarkers: markers.count)
    }

    private static let unread = SerialReading(status: .missing, serial: nil, suggestion: nil, candidates: [],
                                              variantsRun: 0, variantsFailed: 0, isContentPage: false, contentMarkers: 0)

    /// Chỉ trang đầu (mặt ngoài GCN) mới cấp tên. Trang nội dung có mã khác nên không bao giờ
    /// được dùng thay: bìa trắng hoặc hỏng thì trả về chưa có tên để người dùng xử lý.
    public func read(pages: [CGImage]) -> SerialReading {
        pages.first.map { read(image: $0) } ?? Self.unread
    }

    /// Đọc trang bìa đã lưu (JPEG hoặc PDF một trang). Không tải được bìa thì không xét trang sau.
    public func read(files: [URL]) -> SerialReading {
        guard let cover = files.first, let image = ImageTools.loadImage(url: cover, maxEdge: 3400) else { return Self.unread }
        return read(image: image)
    }

    /// Đọc ảnh JPEG, có thu nhỏ nếu quá lớn.
    public func read(jpeg: Data, maxEdge: CGFloat = 3400) -> SerialReading? {
        guard let image = ImageTools.decode(jpeg, maxEdge: maxEdge) else { return nil }
        return read(image: image)
    }
}

public enum ImageTools {
    /// Mở ảnh của một trang đã lưu.
    public static func loadImage(url: URL, maxEdge: CGFloat) -> CGImage? {
        if url.pathExtension.lowercased() == "pdf" {
            return CGPDFDocument(url as CFURL)?.page(at: 1).flatMap { render(page: $0, maxEdge: maxEdge) }
        }
        return (try? Data(contentsOf: url)).flatMap { decode($0, maxEdge: maxEdge) }
    }

    public static func decode(_ data: Data, maxEdge: CGFloat) -> CGImage? {
        guard let source = CGImageSourceCreateWithData(data as CFData, nil) else { return nil }
        let options: [CFString: Any] = [
            kCGImageSourceCreateThumbnailFromImageAlways: true,
            kCGImageSourceCreateThumbnailWithTransform: true,
            kCGImageSourceThumbnailMaxPixelSize: maxEdge,
        ]
        return CGImageSourceCreateThumbnailAtIndex(source, 0, options as CFDictionary)
    }

    /// Kích thước theo pixel sau khi tính hướng ảnh.
    static func pixelSize(url: URL) -> (width: Int, height: Int)? {
        guard let source = CGImageSourceCreateWithURL(url as CFURL, nil),
              let properties = CGImageSourceCopyPropertiesAtIndex(source, 0, nil) as? [CFString: Any],
              let width = (properties[kCGImagePropertyPixelWidth] as? NSNumber)?.intValue,
              let height = (properties[kCGImagePropertyPixelHeight] as? NSNumber)?.intValue else { return nil }
        let orientation = (properties[kCGImagePropertyOrientation] as? NSNumber)?.intValue ?? 1
        return orientation >= 5 ? (height, width) : (width, height)
    }

    /// Xoay theo chiều kim đồng hồ, bội số của 90 độ.
    public static func rotated(_ image: CGImage, degrees: Int) -> CGImage? {
        let turns = ((degrees % 360 + 360) % 360) / 90
        guard turns > 0 else { return image }
        let swapped = turns % 2 == 1
        let width = swapped ? image.height : image.width
        let height = swapped ? image.width : image.height
        guard let ctx = CGContext(data: nil, width: width, height: height, bitsPerComponent: 8, bytesPerRow: 0,
                                  space: CGColorSpace(name: CGColorSpace.sRGB)!,
                                  bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue) else { return nil }
        ctx.interpolationQuality = .none
        ctx.translateBy(x: CGFloat(width) / 2, y: CGFloat(height) / 2)
        ctx.rotate(by: -CGFloat(turns) * .pi / 2)
        ctx.draw(image, in: CGRect(x: -CGFloat(image.width) / 2, y: -CGFloat(image.height) / 2,
                                   width: CGFloat(image.width), height: CGFloat(image.height)))
        return ctx.makeImage()
    }

    /// Kích thước trang sau khi tính `/Rotate`.
    public static func displaySize(_ page: CGPDFPage) -> CGSize {
        let box = page.getBoxRect(.mediaBox)
        return page.rotationAngle % 180 == 0 ? box.size : CGSize(width: box.height, height: box.width)
    }

    /// Vẽ trang vừa khung, giữ tỷ lệ, có phóng to.
    /// Không dùng `getDrawingTransform`: hàm đó chỉ thu nhỏ, trang nhỏ hơn khung sẽ bị vẽ bé.
    public static func draw(_ page: CGPDFPage, in rect: CGRect, context ctx: CGContext) {
        let box = page.getBoxRect(.mediaBox)
        let size = displaySize(page)
        guard size.width > 0, size.height > 0 else { return }
        let scale = min(rect.width / size.width, rect.height / size.height)
        ctx.saveGState()
        ctx.translateBy(x: rect.midX, y: rect.midY)
        ctx.scaleBy(x: scale, y: scale)
        ctx.rotate(by: -CGFloat(page.rotationAngle) * .pi / 180)
        ctx.translateBy(x: -box.midX, y: -box.midY)
        ctx.drawPDFPage(page)
        ctx.restoreGState()
    }

    /// Dựng ảnh một trang PDF ra bitmap nền trắng, cạnh dài bằng `maxEdge`.
    public static func render(page: CGPDFPage, maxEdge: CGFloat) -> CGImage? {
        let size = displaySize(page)
        guard size.width > 0, size.height > 0 else { return nil }
        let scale = maxEdge / max(size.width, size.height)
        let width = Int((size.width * scale).rounded()), height = Int((size.height * scale).rounded())
        guard let ctx = CGContext(data: nil, width: width, height: height, bitsPerComponent: 8, bytesPerRow: 0,
                                  space: CGColorSpace(name: CGColorSpace.sRGB)!,
                                  bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue) else { return nil }
        let rect = CGRect(x: 0, y: 0, width: width, height: height)
        ctx.setFillColor(CGColor(red: 1, green: 1, blue: 1, alpha: 1))
        ctx.fill(rect)
        ctx.interpolationQuality = .high
        draw(page, in: rect, context: ctx)
        return ctx.makeImage()
    }
}
