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
    /// Nhận ra mẫu bìa dọc có số seri ở chân trái.
    public let isPortraitCover: Bool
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

/// Một dòng chữ Vision đọc được, vị trí tính trên trang theo đúng chiều đọc của biến thể, gốc dưới trái.
public struct ReadLine: Sendable {
    public let text: String
    public let box: CGRect
    public let serials: [Serial: Float]

    public init(text: String, box: CGRect, serials: [Serial: Float] = [:]) {
        self.text = text
        self.box = box
        self.serials = serials
    }
}

/// Mẫu bìa dọc: QR trên cùng, tiêu đề GIẤY CHỨNG NHẬN, các mục thửa đất và diện tích ở giữa, số seri ở chân bên trái.
/// Bìa này có cả những chữ vốn chỉ thấy ở trang nội dung, nên phải nhận bằng bố cục, không đếm chữ.
public enum PortraitCover {
    /// Vùng chân trái, gốc dưới trái.
    public static let foot = CGRect(x: 0, y: 0, width: 0.55, height: 0.25)
    private static let titleFloor: CGFloat = 0.55

    public enum Evidence: Equatable, Sendable {
        /// Không phải mẫu này.
        case none
        /// Có tiêu đề và số ở đúng chỗ nhưng không thấy QR: chỉ đủ để gợi ý.
        case partial
        case full
    }

    public static func evidence(titleOnTop: Bool, qrOnTop: Bool, isPortrait: Bool, hasFootSerial: Bool) -> Evidence {
        guard titleOnTop, isPortrait, hasFootSerial else { return .none }
        return qrOnTop ? .full : .partial
    }

    /// Tiêu đề đứng đầu dòng và ở nửa trên trang. Trang sau có câu như "những thay đổi sau khi cấp giấy chứng nhận".
    public static func isTitle(_ line: ReadLine) -> Bool {
        CoverCheck.normalized(line.text).trimmingCharacters(in: .whitespaces).hasPrefix("giay chung nhan") && line.box.midY >= titleFloor
    }

    /// Số seri ở chân trái, đúng dạng hai chữ tám số, không phải số vào sổ.
    public static func footSerials(_ lines: [ReadLine]) -> [Serial: Float] {
        var found: [Serial: Float] = [:]
        for line in lines where foot.contains(CGPoint(x: line.box.minX, y: line.box.midY)) {
            guard !isLabelledRegister(line, among: lines) else { continue }
            for (serial, confidence) in line.serials where serial.letters.count == 2 && serial.digits.count == 8 {
                found[serial] = max(found[serial] ?? 0, confidence)
            }
        }
        return found
    }

    /// Nhãn "số vào sổ" nằm cùng dòng, bên trái, hoặc ngay phía trên con số.
    private static func isLabelledRegister(_ line: ReadLine, among lines: [ReadLine]) -> Bool {
        func labels(_ text: String) -> Bool { CoverCheck.normalized(text).contains("vao so") }
        if labels(line.text) { return true }
        let height = max(line.box.height, 0.005)
        return lines.contains { other in
            guard labels(other.text) else { return false }
            let sameRow = abs(other.box.midY - line.box.midY) < height && other.box.minX < line.box.minX
            // Nhãn đã có số của riêng nó trên cùng dòng thì không phải nhãn của dòng này.
            let above = other.serials.isEmpty && other.box.minY >= line.box.midY && other.box.minY - line.box.maxY < height * 1.5
                && other.box.minX < line.box.maxX && other.box.maxX > line.box.minX
            return sameRow || above
        }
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
    /// Mẫu bìa dọc để số seri ở chân trái.
    private static let foot = PortraitCover.foot

    public static let variants: [Variant] = [
        Variant(useRedChannel: false, orientation: .up, region: nil),
        Variant(useRedChannel: false, orientation: .down, region: nil),
        Variant(useRedChannel: false, orientation: .up, region: corner),
        Variant(useRedChannel: false, orientation: .down, region: corner),
        Variant(useRedChannel: true, orientation: .up, region: nil),
        Variant(useRedChannel: true, orientation: .down, region: nil),
        Variant(useRedChannel: false, orientation: .left, region: nil),
        Variant(useRedChannel: false, orientation: .right, region: nil),
        Variant(useRedChannel: false, orientation: .up, region: foot),
        Variant(useRedChannel: false, orientation: .down, region: foot),
    ]

    private static let pattern = try! NSRegularExpression(
        pattern: #"(?<![A-ZĐ0-9])([A-ZĐ]{1,2})[ .\-:]{0,2}(\d{6,8})(?![0-9])"#)
    /// Số 0 đứng đầu hay bị đọc thành chữ O khi dính liền chữ cái.
    private static let zeroAsLetter = try! NSRegularExpression(
        pattern: #"(?<![A-ZĐ0-9])([A-ZĐ]{2})O(\d{7})(?![0-9])"#)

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

    /// Ứng viên đọc được trong một biến thể, đã khử trùng, kèm từng dòng và vị trí của nó.
    /// Trả nil khi Vision lỗi, để biến thể đó được tính là thiếu bằng chứng.
    public func recognize(image: CGImage, variant: Variant) -> (found: [Serial: Float], text: String, lines: [ReadLine])? {
        let request = VNRecognizeTextRequest()
        request.recognitionLevel = .accurate
        request.usesLanguageCorrection = false
        request.recognitionLanguages = ["vi-VT", "en-US"]
        if let region = variant.region { request.regionOfInterest = region }
        let handler = VNImageRequestHandler(cgImage: image, orientation: variant.orientation, options: [:])
        guard (try? handler.perform([request])) != nil else { return nil }
        var found: [Serial: Float] = [:]
        var lines: [ReadLine] = []
        let region = variant.region ?? CGRect(x: 0, y: 0, width: 1, height: 1)
        for observation in request.results ?? [] {
            var inLine: [Serial: Float] = [:]
            for candidate in observation.topCandidates(2) {
                let text = candidate.string.uppercased().precomposedStringWithCanonicalMapping
                let ns = text as NSString
                let whole = NSRange(location: 0, length: ns.length)
                for match in Self.pattern.matches(in: text, range: whole) {
                    let raw = ns.substring(with: match.range(at: 1)) + " " + ns.substring(with: match.range(at: 2))
                    guard let serial = Serial(raw) else { continue }
                    inLine[serial] = max(inLine[serial] ?? 0, candidate.confidence)
                }
                for match in Self.zeroAsLetter.matches(in: text, range: whole) {
                    let raw = ns.substring(with: match.range(at: 1)) + " 0" + ns.substring(with: match.range(at: 2))
                    guard let serial = Serial(raw) else { continue }
                    // Đã phải sửa một ký tự nên không đủ để tự đặt tên.
                    inLine[serial] = max(inLine[serial] ?? 0, min(candidate.confidence, 0.9))
                }
            }
            for (serial, value) in inLine { found[serial] = max(found[serial] ?? 0, value) }
            let b = observation.boundingBox
            // Có vùng đọc thì tọa độ tính theo vùng đó, đổi về toàn trang.
            let box = CGRect(x: region.minX + b.minX * region.width, y: region.minY + b.minY * region.height,
                             width: b.width * region.width, height: b.height * region.height)
            lines.append(ReadLine(text: observation.topCandidates(1).first?.string ?? "", box: box, serials: inLine))
        }
        return (found, lines.map(\.text).joined(separator: " "), lines)
    }

    /// QR nằm ở phần trên trang theo chiều đọc đó.
    private func hasQROnTop(image: CGImage, orientation: CGImagePropertyOrientation) -> Bool {
        let request = VNDetectBarcodesRequest()
        request.symbologies = [.qr]
        let handler = VNImageRequestHandler(cgImage: image, orientation: orientation, options: [:])
        guard (try? handler.perform([request])) != nil else { return false }
        return (request.results ?? []).contains { $0.boundingBox.midY >= 0.6 }
    }

    /// Chạy đủ mọi biến thể trên một ảnh. Không dừng sớm vì ứng viên thứ hai chính là tín hiệu chặn tự đặt.
    public func read(image: CGImage) -> SerialReading {
        let red = redChannel(image) ?? image
        var votes: [Serial: Int] = [:]
        var confidence: [Serial: Float] = [:]
        var failed = 0
        var markers = Set<String>()
        // Vị trí chỉ có nghĩa theo đúng chiều đọc, nên tách số phiếu theo từng chiều.
        var feet: [UInt32: [Serial: (votes: Int, confidence: Float)]] = [:]
        var titled: CGImagePropertyOrientation?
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
            if variant.region == nil, result.lines.contains(where: PortraitCover.isTitle) { titled = titled ?? variant.orientation }
            for (serial, value) in PortraitCover.footSerials(result.lines) {
                let old = feet[variant.orientation.rawValue]?[serial] ?? (0, 0)
                feet[variant.orientation.rawValue, default: [:]][serial] = (old.votes + 1, max(old.confidence, value))
            }
        }
        let list = SerialPolicy.ranked(votes.map {
            SerialCandidate(serial: $0.key, votes: $0.value, confidence: confidence[$0.key] ?? 0)
        })
        // Trang nằm ngang chỉ có một lượt toàn trang mỗi chiều. Khi đã thấy tiêu đề theo chiều đó, đọc thêm vùng chân
        // trên ảnh thường và kênh đỏ, để số phiếu đến từ các lượt độc lập chứ không hạ yêu cầu hai phiếu.
        var extraRuns = 0
        if let titled, titled == .left || titled == .right {
            for useRed in [false, true] {
                extraRuns += 1
                let variant = Variant(useRedChannel: useRed, orientation: titled, region: PortraitCover.foot)
                guard let result = recognize(image: useRed ? red : image, variant: variant) else {
                    failed += 1
                    continue
                }
                for (serial, value) in PortraitCover.footSerials(result.lines) {
                    let old = feet[titled.rawValue]?[serial] ?? (0, 0)
                    feet[titled.rawValue, default: [:]][serial] = (old.votes + 1, max(old.confidence, value))
                }
            }
        }
        let isContent = markers.count >= CoverCheck.minMarkers
        var (status, serial, suggestion) = SerialPolicy.decide(list, complete: failed == 0, contentPage: isContent)
        var reading = list, content = isContent, portrait = false

        if let titled, let foot = feet[titled.rawValue], !foot.isEmpty {
            let sideways = titled == .left || titled == .right
            let upright = sideways ? image.width > image.height : image.height > image.width
            let evidence = PortraitCover.evidence(titleOnTop: true, qrOnTop: hasQROnTop(image: image, orientation: titled),
                                                  isPortrait: upright, hasFootSerial: true)
            let found = SerialPolicy.ranked(foot.map { SerialCandidate(serial: $0.key, votes: $0.value.votes, confidence: $0.value.confidence) })
            if evidence == .full {
                // Đủ bố cục: chữ thửa đất, diện tích là một phần của bìa, và chỉ số ở chân trái được tính.
                (status, serial, suggestion) = SerialPolicy.decide(found, complete: failed == 0)
                reading = found
                content = false
                portrait = true
            } else if evidence == .partial, isContent, found.count == 1 {
                // Thiếu QR nên chưa chắc là bìa: để người dùng xác nhận, không tự đặt.
                (status, serial, suggestion) = (.suggested, nil, found[0].serial)
                reading = found
                content = false
                portrait = true
            }
        }
        return SerialReading(status: status, serial: serial, suggestion: suggestion, candidates: reading,
                             variantsRun: Self.variants.count + extraRuns, variantsFailed: failed,
                             isContentPage: content, contentMarkers: markers.count, isPortraitCover: portrait)
    }

    private static let unread = SerialReading(status: .missing, serial: nil, suggestion: nil, candidates: [],
                                              variantsRun: 0, variantsFailed: 0, isContentPage: false, contentMarkers: 0,
                                              isPortraitCover: false)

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
        displaySize(of: page.getBoxRect(.mediaBox), on: page)
    }

    /// Kích thước một vùng của trang khi hiển thị, sau khi tính `/Rotate`.
    public static func displaySize(of box: CGRect, on page: CGPDFPage) -> CGSize {
        page.rotationAngle % 180 == 0 ? box.size : CGSize(width: box.height, height: box.width)
    }

    /// Vẽ trang vừa khung, giữ tỷ lệ, có phóng to. `frame` là vùng của trang sẽ hiện ra; phần ngoài bị cắt.
    /// Không dùng `getDrawingTransform`: hàm đó chỉ thu nhỏ, trang nhỏ hơn khung sẽ bị vẽ bé.
    public static func draw(_ page: CGPDFPage, showing frame: CGRect? = nil, in rect: CGRect, context ctx: CGContext) {
        let box = frame ?? page.getBoxRect(.mediaBox)
        let size = displaySize(of: box, on: page)
        guard size.width > 0, size.height > 0 else { return }
        let scale = min(rect.width / size.width, rect.height / size.height)
        ctx.saveGState()
        if frame != nil { ctx.clip(to: rect) }
        ctx.translateBy(x: rect.midX, y: rect.midY)
        ctx.scaleBy(x: scale, y: scale)
        ctx.rotate(by: -CGFloat(page.rotationAngle) * .pi / 180)
        ctx.translateBy(x: -box.midX, y: -box.midY)
        ctx.drawPDFPage(page)
        ctx.restoreGState()
    }

    public static func render(page: CGPDFPage, maxEdge: CGFloat, showing frame: CGRect? = nil) -> CGImage? {
        let size = frame.map { displaySize(of: $0, on: page) } ?? displaySize(page)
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
        draw(page, showing: frame, in: rect, context: ctx)
        return ctx.makeImage()
    }
}
