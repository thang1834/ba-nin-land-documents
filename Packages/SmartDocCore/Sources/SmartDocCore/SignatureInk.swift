import CoreGraphics
import Foundation
import ImageIO
import UniformTypeIdentifiers

/// Chuẩn hóa chữ ký vẽ trên màn hình điện thoại trước khi đặt vào đơn: chỉ còn nét đen trên nền trong suốt, cắt sát nét,
/// để chữ ký nằm gọn trên dòng ký của file Word dù người ký viết ở góc nào của khung.
public enum SignatureInk {
    public enum Failure: LocalizedError, Equatable {
        case broken
        case empty

        public var errorDescription: String? {
            switch self {
            case .broken: "Ảnh chữ ký hỏng — ký lại rồi gửi."
            case .empty: "Chưa có nét ký — ký vào khung rồi gửi lại."
            }
        }
    }

    /// Lề giữ quanh nét sau khi cắt, để nét bo tròn không chạm mép ảnh.
    static let margin = 8
    /// Ảnh không có nền trong suốt: điểm tối hơn mức này (0…255) là nét, sáng hơn là giấy.
    static let inkLuma = 160
    /// Khung ký trên điện thoại chưa tới 6 triệu điểm ảnh; ảnh lớn hơn mức này không phải chữ ký, và một file PNG vài KB
    /// khai kích thước khổng lồ sẽ ăn hết bộ nhớ nếu cứ giải mã.
    static let maxPixels = 40_000_000

    /// Như `chuan_chu_ky`: PNG từ canvas (nền trong suốt hoặc trắng) → PNG RGBA nét đen nền trong suốt, cắt sát nét cộng lề
    /// 8 px, rộng tối đa `maxWidth` (thu nhỏ giữ tỷ lệ). Ảnh không có kênh alpha thực (alpha nhỏ nhất = 255): nét là điểm có
    /// độ sáng < 160. Nhận cả PDF (bản phác thảo từ iPhone qua Continuity): trang đầu dựng ra điểm ảnh rồi làm như trên; và
    /// các nét dạng JSON của trang ký qua mã QR (`SignatureStrokes`): dựng nét ra ảnh, tự quay về đúng chiều giấy theo hướng
    /// viết (`SignatureOrientation`). `quarterTurns`: quay thêm bấy nhiêu lần 90° theo chiều kim đồng hồ (nét đã biết hướng
    /// từ nơi khác, hay người dùng bấm Xoay); nil thì chỉ nét JSON tự quay, ảnh giữ nguyên chiều.
    public static func normalized(_ data: Data, maxWidth: Int = 1200, quarterTurns: Int? = nil) throws -> Data {
        var whole: Plane
        if let strokes = SignatureStrokes(json: data) {
            whole = try plane(of: try strokes.image())
            whole = whole.rotated(quarterTurns: quarterTurns ?? SignatureOrientation.quarterTurns(strokes: strokes.points))
        } else {
            whole = try inkPlane(data).rotated(quarterTurns: quarterTurns ?? 0)
        }
        guard let box = whole.inkBox() else { throw Failure.empty }
        var plane = whole.cropped(x0: max(0, box.x0 - margin), y0: max(0, box.y0 - margin),
                                  x1: min(whole.width, box.x1 + margin), y1: min(whole.height, box.y1 + margin))
        let limit = max(1, maxWidth)
        if plane.width > limit {
            // Như `Image.thumbnail((limit, limit))`: cả hai cạnh không quá `limit`, giữ tỷ lệ.
            let scale = Double(limit) / Double(max(plane.width, plane.height))
            let width = max(1, Int((Double(plane.width) * scale).rounded()))
            let height = max(1, Int((Double(plane.height) * scale).rounded()))
            guard let smaller = plane.scaled(width: width, height: height) else { throw Failure.broken }
            plane = smaller
        }
        guard let png = plane.blackPNG() else { throw Failure.broken }
        return png
    }

    /// Độ đậm của nét tại từng điểm (0 = giấy, 255 = nét), hàng trên cùng trước.
    struct Plane {
        var width: Int
        var height: Int
        var ink: [UInt8]

        /// Quay `quarterTurns` lần 90° theo chiều kim đồng hồ (ảnh hàng trên cùng trước).
        func rotated(quarterTurns: Int) -> Plane {
            let turns = (quarterTurns % 4 + 4) % 4
            guard turns != 0 else { return self }
            let w = turns == 2 ? width : height, h = turns == 2 ? height : width
            var out = [UInt8](repeating: 0, count: w * h)
            ink.withUnsafeBufferPointer { source in
                out.withUnsafeMutableBufferPointer { target in
                    for y in 0..<h {
                        for x in 0..<w {
                            // Điểm (x, y) của ảnh mới lấy từ điểm nào của ảnh cũ.
                            let (sx, sy) = switch turns {
                            case 1: (y, height - 1 - x)
                            case 2: (width - 1 - x, height - 1 - y)
                            default: (width - 1 - y, x)
                            }
                            target[y * w + x] = source[sy * width + sx]
                        }
                    }
                }
            }
            return Plane(width: w, height: h, ink: out)
        }

        /// Hộp bao mọi điểm có nét; `x1`, `y1` là mép ngoài. nil khi không có nét nào.
        func inkBox() -> (x0: Int, y0: Int, x1: Int, y1: Int)? {
            var x0 = width, y0 = height, x1 = 0, y1 = 0
            ink.withUnsafeBufferPointer { pixels in
                for y in 0..<height {
                    let row = y * width
                    var first = 0
                    while first < width, pixels[row + first] == 0 { first += 1 }
                    guard first < width else { continue }
                    var last = width - 1
                    while pixels[row + last] == 0 { last -= 1 }
                    x0 = min(x0, first)
                    x1 = max(x1, last + 1)
                    y0 = min(y0, y)
                    y1 = y + 1
                }
            }
            return x1 > x0 && y1 > y0 ? (x0, y0, x1, y1) : nil
        }

        func cropped(x0: Int, y0: Int, x1: Int, y1: Int) -> Plane {
            let w = x1 - x0, h = y1 - y0
            var out = [UInt8](repeating: 0, count: w * h)
            for y in 0..<h {
                let from = (y0 + y) * width + x0
                out.replaceSubrange((y * w)..<((y + 1) * w), with: ink[from..<(from + w)])
            }
            return Plane(width: w, height: h, ink: out)
        }

        /// Thu nhỏ bằng Core Graphics trên một kênh xám: nét đen nên chỉ cần nội suy độ đậm.
        func scaled(width newWidth: Int, height newHeight: Int) -> Plane? {
            let gray = CGColorSpaceCreateDeviceGray()
            guard let provider = CGDataProvider(data: Data(ink) as CFData),
                  let image = CGImage(width: width, height: height, bitsPerComponent: 8, bitsPerPixel: 8, bytesPerRow: width,
                                      space: gray, bitmapInfo: CGBitmapInfo(rawValue: CGImageAlphaInfo.none.rawValue),
                                      provider: provider, decode: nil, shouldInterpolate: true, intent: .defaultIntent)
            else { return nil }
            var out = [UInt8](repeating: 0, count: newWidth * newHeight)
            let drawn = out.withUnsafeMutableBytes { buffer -> Bool in
                guard let context = CGContext(data: buffer.baseAddress, width: newWidth, height: newHeight,
                                              bitsPerComponent: 8, bytesPerRow: newWidth, space: gray,
                                              bitmapInfo: CGImageAlphaInfo.none.rawValue) else { return false }
                context.interpolationQuality = .high
                context.draw(image, in: CGRect(x: 0, y: 0, width: newWidth, height: newHeight))
                return true
            }
            return drawn ? Plane(width: newWidth, height: newHeight, ink: out) : nil
        }

        /// PNG RGBA: màu luôn đen, độ đậm của nét thành alpha (không nhân sẵn, đúng như PNG lưu).
        func blackPNG() -> Data? {
            var rgba = [UInt8](repeating: 0, count: width * height * 4)
            for index in 0..<(width * height) { rgba[index * 4 + 3] = ink[index] }
            guard let provider = CGDataProvider(data: Data(rgba) as CFData),
                  let image = CGImage(width: width, height: height, bitsPerComponent: 8, bitsPerPixel: 32,
                                      bytesPerRow: width * 4, space: SignatureInk.sRGB,
                                      bitmapInfo: CGBitmapInfo(rawValue: CGImageAlphaInfo.last.rawValue), provider: provider,
                                      decode: nil, shouldInterpolate: false, intent: .defaultIntent)
            else { return nil }
            let data = NSMutableData()
            guard let dest = CGImageDestinationCreateWithData(data, UTType.png.identifier as CFString, 1, nil)
            else { return nil }
            CGImageDestinationAddImage(dest, image, nil)
            return CGImageDestinationFinalize(dest) ? data as Data : nil
        }
    }

    private static let sRGB = CGColorSpace(name: CGColorSpace.sRGB) ?? CGColorSpaceCreateDeviceRGB()

    /// Cạnh dài của ảnh dựng từ trang PDF: đủ cho bản chuẩn hóa rộng 1200 px dù nét chỉ chiếm một phần trang.
    static let pdfPixels = 2400

    /// Giải mã rồi tách nét. Nền trong suốt: nét là kênh alpha (giữ cả viền mờ của nét bo tròn). Ảnh đặc: nét là điểm tối.
    static func inkPlane(_ data: Data) throws -> Plane { try plane(of: try decoded(data)) }

    static func plane(of image: CGImage) throws -> Plane {
        let width = image.width, height = image.height
        guard width > 0, height > 0, width <= maxPixels / height else { throw Failure.broken }

        var rgba = [UInt8](repeating: 0, count: width * height * 4)
        guard draw(image, into: &rgba, width: width, height: height) else { throw Failure.broken }

        var ink = [UInt8](repeating: 0, count: width * height)
        rgba.withUnsafeBufferPointer { pixels in
            var opaque = true
            for index in 0..<(width * height) where pixels[index * 4 + 3] != 255 {
                opaque = false
                break
            }
            ink.withUnsafeMutableBufferPointer { out in
                for index in 0..<(width * height) {
                    let p = index * 4
                    if opaque {
                        // Độ sáng theo ITU-R 601 như `convert('L')` của Pillow, làm tròn số nguyên giống hệt.
                        let weighted = Int(pixels[p]) * 19595 + Int(pixels[p + 1]) * 38470 + Int(pixels[p + 2]) * 7471
                        let luma = (weighted + 0x8000) >> 16
                        out[index] = luma < inkLuma ? 255 : 0
                    } else {
                        out[index] = pixels[p + 3]
                    }
                }
            }
        }
        return Plane(width: width, height: height, ink: ink)
    }

    /// Ảnh của chữ ký. PDF (bản phác thảo ký trên iPhone gửi về Mac qua Continuity, file PDF chọn tay) dựng trang đầu ra
    /// điểm ảnh; ảnh thường giải bằng ImageIO.
    static func decoded(_ data: Data) throws -> CGImage {
        if data.starts(with: Data("%PDF".utf8)) { return try pdfImage(data) }
        guard let source = CGImageSourceCreateWithData(data as CFData, nil), CGImageSourceGetCount(source) > 0,
              let image = CGImageSourceCreateImageAtIndex(source, 0, nil) else { throw Failure.broken }
        // File bị cắt cụt (mạng rớt giữa chừng) ImageIO vẫn giải mã ra nửa trên; coi là hỏng để người ký gửi lại,
        // không lấy nửa chữ ký.
        let type = CGImageSourceGetType(source) as String?
        if type == UTType.png.identifier, ImageEndMarker.png(data) != .complete { throw Failure.broken }
        if type == UTType.jpeg.identifier, ImageEndMarker.jpeg(data) != .complete { throw Failure.broken }
        return image
    }

    /// Trang đầu của PDF ra ảnh RGBA, cạnh dài `pdfPixels`, nền trong suốt: nét vẽ vector thành kênh alpha như chữ ký ký
    /// trên khung; PDF tô nền trắng thì ảnh đặc và nét tách theo độ sáng. Trang xoay (/Rotate) dựng theo chiều đọc.
    static func pdfImage(_ data: Data) throws -> CGImage {
        guard let provider = CGDataProvider(data: data as CFData), let document = CGPDFDocument(provider),
              let page = document.page(at: 1) else { throw Failure.broken }
        let box = page.getBoxRect(.cropBox)
        let quarter = ((page.rotationAngle % 360) + 360) % 360 / 90
        let size = quarter % 2 == 0 ? box.size : CGSize(width: box.height, height: box.width)
        guard size.width >= 1, size.height >= 1 else { throw Failure.broken }
        let scale = Double(pdfPixels) / Double(max(size.width, size.height))
        let width = max(1, Int((size.width * scale).rounded())), height = max(1, Int((size.height * scale).rounded()))
        guard let context = CGContext(data: nil, width: width, height: height, bitsPerComponent: 8, bytesPerRow: width * 4,
                                      space: sRGB, bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue)
        else { throw Failure.broken }
        context.clear(CGRect(x: 0, y: 0, width: width, height: height))
        context.interpolationQuality = .high
        context.scaleBy(x: scale, y: scale)
        // Khung bằng đúng cỡ trang (đã tính xoay) nên phép biến đổi chỉ xoay và dời, không co giãn: co giãn đã làm ở trên
        // (`getDrawingTransform` không bao giờ phóng to).
        context.concatenate(page.getDrawingTransform(.cropBox, rect: CGRect(origin: .zero, size: size), rotate: 0,
                                                     preserveAspectRatio: true))
        context.drawPDFPage(page)
        guard let image = context.makeImage() else { throw Failure.broken }
        return image
    }

    /// Vẽ ảnh vào bộ đệm RGBA 8 bit. Dùng chính không gian màu của ảnh khi được, để giá trị điểm ảnh đi qua nguyên vẹn
    /// (ngưỡng độ sáng tính trên số gốc như bản Python); không được thì sRGB.
    private static func draw(_ image: CGImage, into rgba: inout [UInt8], width: Int, height: Int) -> Bool {
        var spaces: [CGColorSpace] = []
        if let own = image.colorSpace, own.model == .rgb { spaces.append(own) }
        spaces.append(sRGB)
        return rgba.withUnsafeMutableBytes { buffer -> Bool in
            for space in spaces {
                guard let context = CGContext(data: buffer.baseAddress, width: width, height: height, bitsPerComponent: 8,
                                              bytesPerRow: width * 4, space: space,
                                              bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue) else { continue }
                // Chép thẳng, không trộn với nền: alpha trong bộ đệm phải đúng alpha của ảnh.
                context.setBlendMode(.copy)
                context.interpolationQuality = .none
                context.draw(image, in: CGRect(x: 0, y: 0, width: width, height: height))
                return true
            }
            return false
        }
    }
}
