import CoreGraphics
import Foundation

/// Đổi PDF sang PWG raster (PWG 5102.4), xám 8 bit, khổ A4, cho máy in AirPrint không nhận PDF. Ví dụ Canon LBP242 II
/// chỉ nhận urf, pwg-raster và jpeg. Hộp in iOS vẫn tự làm bước này; in thẳng không qua hộp in thì app phải tự làm.
/// Chỉ dùng CoreGraphics để thử được trên Mac.
enum PWGRaster {
    enum Failure: Error { case unreadablePDF, render }

    static let mimeType = "image/pwg-raster"
    /// A4 tính bằng điểm, như trường PageSize của PWG raster.
    private static let a4Points = (width: 595, height: 842)

    /// `sheetBack`: `pwg-raster-document-sheet-back` của máy in ("normal", "rotated", "flipped"), xoay mặt sau khi in hai mặt.
    /// `copies` > 1: lặp cả bộ trang (máy in nhận PWG raster thường không tự in nhiều bản); in hai mặt thì mỗi bộ bắt đầu tờ mới.
    static func encode(pdf: Data, dpi: Int = 300, twoSided: Bool, sheetBack: String = "normal", copies: Int = 1) throws -> Data {
        guard let provider = CGDataProvider(data: pdf as CFData), let document = CGPDFDocument(provider),
              document.numberOfPages > 0 else { throw Failure.unreadablePDF }
        let width = Int((210 / 25.4 * Double(dpi)).rounded())
        let height = Int((297 / 25.4 * Double(dpi)).rounded())
        let pageCount = document.numberOfPages
        var sheets: [Int?] = []
        for copy in 0..<max(1, copies) {
            sheets += (1...pageCount).map { Optional($0) }
            if twoSided, pageCount % 2 == 1, copy < copies - 1 { sheets.append(nil) }
        }
        guard let context = CGContext(data: nil, width: width, height: height, bitsPerComponent: 8, bytesPerRow: width,
                                      space: CGColorSpaceCreateDeviceGray(), bitmapInfo: CGImageAlphaInfo.none.rawValue),
              let pixels = context.data else { throw Failure.render }
        context.interpolationQuality = .high
        var out = [UInt8]("RaS2".utf8)
        out.reserveCapacity(sheets.count * 600_000)
        let scale = CGFloat(dpi) / 72
        for (index, number) in sheets.enumerated() {
            context.setFillColor(gray: 1, alpha: 1)
            context.fill(CGRect(x: 0, y: 0, width: width, height: height))
            if let number, let page = document.page(at: number) {
                context.saveGState()
                if twoSided, index % 2 == 1 {
                    switch sheetBack {
                    case "rotated":
                        context.translateBy(x: CGFloat(width), y: CGFloat(height))
                        context.rotate(by: .pi)
                    case "flipped":
                        context.translateBy(x: 0, y: CGFloat(height))
                        context.scaleBy(x: 1, y: -1)
                    default: break
                    }
                }
                context.scaleBy(x: scale, y: scale)
                // Trang đúng cỡ A4 thì vẽ nguyên cỡ (thẻ cỡ thật không bị co); khác cỡ thì thu vừa trang và đặt giữa.
                var box = page.getBoxRect(.cropBox)
                let turned = page.rotationAngle % 180 != 0
                if turned { box.size = CGSize(width: box.height, height: box.width) }
                let fit = min(1, CGFloat(a4Points.width) / box.width, CGFloat(a4Points.height) / box.height)
                let drawn = CGSize(width: box.width * fit, height: box.height * fit)
                context.translateBy(x: (CGFloat(a4Points.width) - drawn.width) / 2, y: (CGFloat(a4Points.height) - drawn.height) / 2)
                context.scaleBy(x: fit, y: fit)
                context.concatenate(page.getDrawingTransform(.cropBox, rect: CGRect(origin: .zero, size: box.size),
                                                            rotate: 0, preserveAspectRatio: true))
                context.drawPDFPage(page)
                context.restoreGState()
            }
            out += header(width: width, height: height, dpi: dpi, twoSided: twoSided, total: sheets.count)
            compress(pixels.assumingMemoryBound(to: UInt8.self), width: width, height: height, into: &out)
        }
        return Data(out)
    }

    /// Đầu trang 1796 byte (cups_page_header2_t, số big-endian).
    private static func header(width: Int, height: Int, dpi: Int, twoSided: Bool, total: Int) -> [UInt8] {
        var bytes = [UInt8](repeating: 0, count: 1796)
        func put(_ value: Int, at offset: Int) {
            let v = UInt32(truncatingIfNeeded: value)
            bytes[offset] = UInt8(v >> 24 & 0xFF)
            bytes[offset + 1] = UInt8(v >> 16 & 0xFF)
            bytes[offset + 2] = UInt8(v >> 8 & 0xFF)
            bytes[offset + 3] = UInt8(v & 0xFF)
        }
        func put(_ text: String, at offset: Int) {
            for (i, byte) in text.utf8.prefix(63).enumerated() { bytes[offset + i] = byte }
        }
        put("stationery", at: 128)       // MediaType
        put(twoSided ? 1 : 0, at: 272)   // Duplex
        put(dpi, at: 276)                // HWResolution
        put(dpi, at: 280)
        put(1, at: 340)                  // NumCopies
        put(a4Points.width, at: 352)     // PageSize (điểm)
        put(a4Points.height, at: 356)
        put(0, at: 368)                  // Tumble: lật cạnh dài
        put(width, at: 372)              // cupsWidth
        put(height, at: 376)             // cupsHeight
        put(8, at: 384)                  // cupsBitsPerColor
        put(8, at: 388)                  // cupsBitsPerPixel
        put(width, at: 392)              // cupsBytesPerLine
        put(0, at: 396)                  // cupsColorOrder: chunky
        put(18, at: 400)                 // cupsColorSpace: sGray (255 = trắng)
        put(1, at: 420)                  // cupsNumColors
        put(total, at: 452)              // TotalPageCount
        put(1, at: 456)                  // CrossFeedTransform
        put(1, at: 460)                  // FeedTransform
        put(width, at: 472)              // ImageBoxRight
        put(height, at: 476)             // ImageBoxBottom
        put(0x00FF_FFFF, at: 480)        // AlternatePrimary
        put("iso_a4_210x297mm", at: 1732) // cupsPageSizeName
        return bytes
    }

    /// Nén dòng kiểu PWG: byte đầu dòng = số lần lặp dòng − 1; trong dòng, 0…127 = (n+1) điểm giống nhau rồi một giá trị,
    /// 129…255 = (257−n) điểm khác nhau rồi từng giá trị. Không dùng 128.
    static func compress(_ pixels: UnsafePointer<UInt8>, width: Int, height: Int, into out: inout [UInt8]) {
        var y = 0
        while y < height {
            let row = pixels + y * width
            var repeats = 1
            while y + repeats < height, repeats < 256, memcmp(row, pixels + (y + repeats) * width, width) == 0 { repeats += 1 }
            out.append(UInt8(repeats - 1))
            var x = 0
            while x < width {
                var run = 1
                while x + run < width, run < 128, row[x + run] == row[x] { run += 1 }
                if run >= 2 {
                    out.append(UInt8(run - 1))
                    out.append(row[x])
                    x += run
                    continue
                }
                let start = x
                var count = 0
                while x < width, count < 128 {
                    if x + 1 < width, row[x + 1] == row[x] { break }
                    count += 1
                    x += 1
                }
                if count == 1 {
                    out.append(0)
                    out.append(row[start])
                } else {
                    out.append(UInt8(257 - count))
                    out.append(contentsOf: UnsafeBufferPointer(start: row + start, count: count))
                }
            }
            y += repeats
        }
    }
}
