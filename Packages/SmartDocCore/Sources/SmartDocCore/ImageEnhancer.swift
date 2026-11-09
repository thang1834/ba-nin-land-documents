import Accelerate
import CoreGraphics
import CoreImage
import CoreImage.CIFilterBuiltins
import Foundation
import ImageIO
import UniformTypeIdentifiers

/// Lựa chọn làm rõ của một trang. Ghi tên công thức để bản cập nhật sau không đổi hình của lô đã làm.
public enum PageEnhancement: String, Codable, Sendable {
    case color1
    /// `color1` cộng nâng sáng toàn trang: giấy chụp trên bàn ra trắng thay vì xám đục. Cùng một hệ số cho ba kênh,
    /// nên màu mực, hoa văn và ảnh chân dung giữ nguyên tương quan; trang tối hay thẻ sẫm màu không bị kéo.
    case color2
    /// `color2` với nền giấy ước lượng ở hai mức: ô thô như trước và ô mịn (1/96 cạnh dài) chỉ được tin khi gần mức thô,
    /// nên bóng đổ hẹp, nếp gấp, vết bẩn nhạt được san phẳng tới 2,2 lần mà ảnh chân dung, khối in đậm không bị kéo sáng.
    /// Phần giấy chênh dưới 5 % so với nền quanh đó được là phẳng (chữ hằn từ mặt sau, vân giấy), sắc lệch nhẹ so với
    /// màu giấy quanh đó được kéo về màu giấy (vết ố nhạt). Mực màu, dấu, hoa văn in vẫn giữ như `color2`.
    case color3
    /// Trắng nền bằng bộ lọc tài liệu có sẵn của macOS (`CIDocumentEnhancer`, cũng là bộ lọc của Notes): nền giấy mọi màu
    /// thành trắng, chữ và nét đậm lên, như "Magic Color" của CamScanner. Hợp với giấy trắng, biểu mẫu; giấy màu mất màu
    /// nền nên không phải mặc định. Chạy trên GPU với mô hình của Apple: cùng ảnh có thể lệch vài giá trị giữa máy hay
    /// bản macOS, khác ba công thức số nguyên ở trên.
    case white1

    /// Công thức cho trang mới. Trang đã lưu giữ công thức của nó.
    public static let current: PageEnhancement = .color3

    /// Công thức mặc định theo loại giấy: tờ giấy (GCN) dùng `color3` san phẳng nền; thẻ nhựa in hoa văn (GT) chỉ bù sáng
    /// theo vùng bằng `color2`, vì san phẳng coi mảng hoa văn nhạt là nền và kéo lên trắng thành loang lổ (ảnh căn cước
    /// 07/11/2026). Người dùng vẫn chọn công thức khác trong menu Làm rõ.
    public static func standard(for kind: DocumentKind) -> PageEnhancement { kind == .gt ? .color2 : current }
}

/// Đường cong độ sáng tính từ chính trang đó. Nền giấy giữ nguyên độ sáng, chỉ phần tối hơn nền được kéo đậm,
/// và dốc bị giới hạn nên trang đã đủ tương phản gần như không đổi.
struct ToneCurve: Equatable {
    let table: [UInt8]
    let top: UInt8

    /// `paper`: mức giấy đã biết (loại giấy tối nhất trên trang, từ `color3`); không có thì lấy điểm 60 % của trang.
    init(histogram: [Int], paper known: Int? = nil) {
        func percentile(_ fraction: Double) -> Int {
            let total = histogram.reduce(0, +)
            let target = Int(Double(total) * fraction)
            var seen = 0
            for (value, count) in histogram.enumerated() {
                seen += count
                if seen > target { return value }
            }
            return 255
        }
        let darkest = percentile(0.005), brightest = percentile(0.995)
        // Trang gần như một màu: không có gì để kéo giãn, chỉ làm hỏng nền.
        guard brightest - darkest >= 40 else {
            table = (0...255).map { UInt8($0) }
            top = 255
            return
        }
        let low = min(darkest, 96), high = max(brightest, 176)
        let paper = min(max(known ?? percentile(0.6), low + 30), high)
        let outHigh = min(246, high + 6)
        let range = min(Double(paper - min(low, 10)), Double(paper - low) * 1.7)
        let outLow = Double(paper) - range
        table = (0...255).map { value in
            if value >= paper {
                let t = high > paper ? min(Double(value - paper) / Double(high - paper), 1) : 1
                return UInt8((Double(paper) + t * Double(max(outHigh, paper) - paper)).rounded())
            }
            let t = max(Double(value - low) / Double(paper - low), 0)
            return UInt8((outLow + pow(t, 1.35) * range).rounded())
        }
        top = UInt8(max(outHigh, paper))
    }
}

public enum ImageEnhancer {
    /// Giữ màu giấy và dấu đỏ: cân lại vùng thiếu sáng, kéo đậm nét tối, tăng nhẹ độ bão hòa. Không tách nền,
    /// không đổi sang đen trắng, không vẽ thêm gì. Dùng số nguyên trên CPU để cùng ảnh luôn ra cùng kết quả.
    public static func enhance(_ image: CGImage, formula: PageEnhancement = .color1) -> CGImage? {
        if formula == .white1 { return whitened(image) }
        let width = image.width, height = image.height
        guard width > 0, height > 0, let space = CGColorSpace(name: CGColorSpace.sRGB),
              let ctx = CGContext(data: nil, width: width, height: height, bitsPerComponent: 8, bytesPerRow: width * 4,
                                  space: space, bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue),
              let raw = ctx.data else { return nil }
        ctx.draw(image, in: CGRect(x: 0, y: 0, width: width, height: height))
        let pixels = raw.bindMemory(to: UInt8.self, capacity: width * height * 4)
        let count = width * height

        func measureLuma(into luma: inout [UInt8]) {
            for i in 0..<count {
                let p = pixels + i * 4
                // Rec. 709 trên giá trị đã gamma.
                luma[i] = UInt8(min((54 * Int(p[0]) + 183 * Int(p[1]) + 19 * Int(p[2]) + 128) >> 8, 255))
            }
        }
        var luma = [UInt8](repeating: 0, count: count)
        measureLuma(into: &luma)
        if formula != .color1 {
            let exposure = exposureGain(luma)
            if exposure > 256 {
                for i in 0..<count {
                    let p = pixels + i * 4
                    // Kênh sáng nhất chạm trần thì hạ hệ số của riêng pixel đó, giữ tỷ lệ ba kênh để không lệch sắc.
                    let peak = max(Int(p[0]), Int(p[1]), Int(p[2]))
                    let scale = peak > 0 ? min(exposure, 255 * 256 / peak) : exposure
                    p[0] = UInt8((Int(p[0]) * scale) >> 8)
                    p[1] = UInt8((Int(p[1]) * scale) >> 8)
                    p[2] = UInt8((Int(p[2]) * scale) >> 8)
                }
                measureLuma(into: &luma)
            }
        }
        let fine: FineBackground?
        let gain: [UInt16]
        if formula == .color3 {
            guard let background = fineBackground(luma, pixels: pixels, width: width, height: height) else { return nil }
            fine = background
            gain = background.gain
        } else {
            guard let coarse = lightGain(luma, width: width, height: height) else { return nil }
            fine = nil
            gain = coarse.map { UInt16($0) }
        }

        var level = [UInt8](repeating: 0, count: count)
        var histogram = [Int](repeating: 0, count: 256)
        for i in 0..<count {
            var value = min((Int(luma[i]) * (256 + Int(gain[i]))) >> 8, 255)
            // Gần mức nền là giấy: chữ hằn mặt sau, vân giấy, nhiễu được kéo phẳng về nền; sáng hơn nền thì để nguyên.
            if let fine, fine.plain[i] != 0 {
                let paper = Int(fine.paper[i])
                let low = (paper * Self.kneeLow) >> 8, mid = (paper * Self.kneeMid) >> 8
                if value < paper, value >= low {
                    let t = min((value - low) * 256 / max(mid - low, 1), 256)
                    value += ((paper - value) * t) >> 8
                }
            }
            level[i] = UInt8(value)
            histogram[value] += 1
        }
        // Trang có hai loại giấy (ngà cạnh hồng): đường cong lấy mức giấy tối hơn làm mốc, không thì giấy hồng bị kéo tối
        // và mảng sáng sẵn có trên bìa nổi loang lổ.
        let curve = ToneCurve(histogram: histogram, paper: fine?.paperLevel)

        var toned = [UInt8](repeating: 0, count: count)
        for i in 0..<count {
            let p = pixels + i * 4, y = Int(luma[i])
            let chroma = max(abs(Int(p[0]) - y), abs(Int(p[1]) - y), abs(Int(p[2]) - y))
            var value = Int(curve.table[Int(level[i])])
            // Mực màu tối gần bằng mực đen: kéo theo đường cong sẽ thành gần đen và mất màu.
            let keep = Int(level[i]) * 7 / 8
            if chroma > 20, keep > value { value += (keep - value) * min(chroma - 20, 50) / 50 }
            toned[i] = UInt8(value)
        }
        let sharpened = sharpen(&toned, width: width, height: height, ceiling: curve.top)

        let saturation = 282 // 1,10 theo thang 256.
        luma.withUnsafeBufferPointer { before in
            sharpened.withUnsafeBufferPointer { after in
                gain.withUnsafeBufferPointer { gain in
                    let level = level
                    let pixels = UnsafeMutablePointer(mutating: pixels)
                    DispatchQueue.concurrentPerform(iterations: height) { row in
                        for x in 0..<width {
                            let i = row * width + x
                            let p = pixels + i * 4
                            let y = Int(before[i]), target = Int(after[i])
                            let boost = ((256 + Int(gain[i])) * saturation) >> 8
                            var cr = Int(p[0]) - y, cg = Int(p[1]) - y, cb = Int(p[2]) - y
                            // Điểm gần nền mà sắc chỉ lệch nhẹ so với màu giấy quanh đó là vết ố nhạt hay chữ hằn: kéo sắc về giấy.
                            if let fine, fine.plain[i] != 0, Int(level[i]) >= (Int(fine.paper[i]) * Self.kneeLow) >> 8 {
                                let t = fine.tint(x: x, y: row, luma: y)
                                if abs(cr - t.0) <= Self.tintSlack, abs(cg - t.1) <= Self.tintSlack, abs(cb - t.2) <= Self.tintSlack {
                                    cr += ((t.0 - cr) * Self.tintPull) >> 8
                                    cg += ((t.1 - cg) * Self.tintPull) >> 8
                                    cb += ((t.2 - cb) * Self.tintPull) >> 8
                                }
                            }
                            var dr = (cr * boost) >> 8
                            var dg = (cg * boost) >> 8
                            var db = (cb * boost) >> 8
                            // Thu độ bão hòa thay vì cắt từng kênh: cắt một kênh sẽ làm lệch sắc hồng.
                            let peak = max(dr, dg, db), floor = min(dr, dg, db)
                            var scale = 256
                            if target + peak > 255, peak > 0 { scale = min(scale, (255 - target) * 256 / peak) }
                            if target + floor < 0, floor < 0 { scale = min(scale, target * 256 / -floor) }
                            if scale < 256 {
                                dr = (dr * scale) >> 8
                                dg = (dg * scale) >> 8
                                db = (db * scale) >> 8
                            }
                            p[0] = UInt8(min(max(target + dr, 0), 255))
                            p[1] = UInt8(min(max(target + dg, 0), 255))
                            p[2] = UInt8(min(max(target + db, 0), 255))
                        }
                    }
                }
            }
        }
        return ctx.makeImage()
    }

    private static let whiteContext = CIContext()

    /// `CIDocumentEnhancer` mức 1 (mức Apple mặc định; cao hơn chỉ trắng thêm và mỏng nét), đầu ra sRGB 8 bit đúng cỡ ảnh.
    static func whitened(_ image: CGImage) -> CGImage? {
        guard image.width > 0, image.height > 0, let space = CGColorSpace(name: CGColorSpace.sRGB) else { return nil }
        let filter = CIFilter.documentEnhancer()
        filter.inputImage = CIImage(cgImage: image)
        filter.amount = 1
        guard let output = filter.outputImage else { return nil }
        let extent = CGRect(x: 0, y: 0, width: image.width, height: image.height)
        return whiteContext.createCGImage(output, from: extent, format: .RGBA8, colorSpace: space)
    }

    /// Hệ số sáng toàn trang trên thang 256, 256 là giữ nguyên. Đưa mức sáng của phần giấy sáng nhất ổn định
    /// (bỏ 2% chói nhất) lên gần trắng, tối đa 1,45 lần. Ảnh không có vùng sáng như giấy, hay đã đủ sáng, thì giữ nguyên.
    static func exposureGain(_ luma: [UInt8]) -> Int {
        var histogram = [Int](repeating: 0, count: 256)
        for value in luma { histogram[Int(value)] += 1 }
        let total = luma.count
        var seen = 0, bright = 255
        for value in stride(from: 255, through: 0, by: -1) {
            seen += histogram[value]
            if seen >= total / 50 {
                bright = value
                break
            }
        }
        guard bright >= 110, bright < 242 else { return 256 }
        return min(Int((250.0 * 256.0 / Double(bright)).rounded()), 371)
    }

    /// Phần giấy chênh dưới 5 % so với nền (243/256) bắt đầu được kéo về nền, từ 2,5 % (250/256) trở lên là phẳng hẳn.
    static let kneeLow = 243
    static let kneeMid = 250
    /// Sắc lệch tối đa (mỗi kênh, thang 255) so với màu giấy quanh đó để còn được coi là vết ố nhạt, và mức kéo về (0,7).
    static let tintSlack = 24
    static let tintPull = 179
    /// Mức nền mịn thấp hơn chừng này phần mức thô thì là khối in đậm, ảnh chân dung: không tin, lấp từ ô xung quanh.
    private static let fineTrust = 0.6
    /// Ô mịn thấp hơn chừng này lần ô bên cạnh đã tin thì không còn là bóng đổ mà là mép của ảnh, khối in.
    private static let fineSlope = 0.72
    /// Sắc trung bình của ô mịn lệch quá chừng này (mỗi kênh, thang 255) so với màu giấy quanh đó thì ô là vùng màu đậm.
    private static let coloredSlack = 40
    /// Bề rộng ô sắc khi gom ô mịn thành loại giấy (thang tỷ lệ 256).
    private static let tintBin = 16
    /// Sắc giấy (thang tỷ lệ 256, mỗi kênh) tới mức này còn là giấy gần trung tính; hơn là giấy màu, chỉ bù thô.
    private static let plainTint = 16
    /// Hệ số bù sáng tối đa của `color3`, phần lẻ trên thang 256: 2,2 lần.
    private static let fineCeiling = 307

    /// Mức giấy theo ô thô: điểm sáng thứ 90 % của từng ô, rồi chỉ được giảm dần theo khoảng cách (khối in đậm, ảnh chân dung
    /// được lấp từ giấy xung quanh, bóng đổ thật giữ nguyên) và làm mượt hai lượt.
    private static func coarsePaper(_ luma: [UInt8], width: Int, height: Int) -> (paper: [UInt8], columns: Int, rows: Int, cell: Int)? {
        let long = max(width, height)
        let cell = max(long / 32, 4)
        let columns = max(width / cell, 1), rows = max(height / cell, 1)
        var histograms = [Int32](repeating: 0, count: columns * rows * 64)
        for y in 0..<height {
            let row = min(y / cell, rows - 1)
            for x in 0..<width {
                let index = (row * columns + min(x / cell, columns - 1)) * 64 + Int(luma[y * width + x]) / 4
                histograms[index] += 1
            }
        }
        var paper = [UInt8](repeating: 0, count: columns * rows)
        for c in 0..<(columns * rows) {
            var total = 0
            for b in 0..<64 { total += Int(histograms[c * 64 + b]) }
            var seen = 0, value = 255
            for b in 0..<64 {
                seen += Int(histograms[c * 64 + b])
                if seen * 10 >= total * 9 {
                    value = b * 4 + 2
                    break
                }
            }
            paper[c] = UInt8(value)
        }
        // Bóng đổ đổi chậm, khối in đậm đổi đột ngột. Mức giấy chỉ được giảm dần theo khoảng cách,
        // nên ảnh chân dung hay mảng tối được lấp từ giấy xung quanh, còn bóng đổ thật vẫn giữ nguyên.
        let slope = 3
        func raise(_ index: Int, from neighbour: Int) {
            paper[index] = UInt8(max(Int(paper[index]), Int(paper[neighbour]) - slope))
        }
        for r in 0..<rows {
            for c in 0..<columns {
                if c > 0 { raise(r * columns + c, from: r * columns + c - 1) }
                if r > 0 { raise(r * columns + c, from: (r - 1) * columns + c) }
            }
        }
        for r in stride(from: rows - 1, through: 0, by: -1) {
            for c in stride(from: columns - 1, through: 0, by: -1) {
                if c < columns - 1 { raise(r * columns + c, from: r * columns + c + 1) }
                if r < rows - 1 { raise(r * columns + c, from: (r + 1) * columns + c) }
            }
        }
        var smooth = paper
        var scratch = paper
        func buffer(_ pointer: UnsafeMutableRawBufferPointer) -> vImage_Buffer {
            vImage_Buffer(data: pointer.baseAddress, height: vImagePixelCount(rows), width: vImagePixelCount(columns), rowBytes: columns)
        }
        for _ in 0..<2 {
            let failed = scratch.withUnsafeMutableBytes { source in
                smooth.withUnsafeMutableBytes { target in
                    var input = buffer(source), output = buffer(target)
                    return vImageBoxConvolve_Planar8(&input, &output, nil, 0, 0, 3, 3, 0, vImage_Flags(kvImageEdgeExtend)) != kvImageNoError
                }
            }
            guard !failed else { return nil }
            scratch = smooth
        }
        return (smooth, columns, rows, cell)
    }

    /// Phóng lưới `columns`×`rows` lên đúng cỡ ảnh, nội suy song tuyến tính.
    private static func upscale(_ grid: [UInt8], columns: Int, rows: Int, width: Int, height: Int) -> [UInt8]? {
        var grid = grid
        var result = [UInt8](repeating: 0, count: width * height)
        let scaled: vImage_Error = grid.withUnsafeMutableBytes { source in
            result.withUnsafeMutableBytes { target in
                var input = vImage_Buffer(data: source.baseAddress, height: vImagePixelCount(rows), width: vImagePixelCount(columns), rowBytes: columns)
                var output = vImage_Buffer(data: target.baseAddress, height: vImagePixelCount(height),
                                           width: vImagePixelCount(width), rowBytes: width)
                return vImageScale_Planar8(&input, &output, nil, vImage_Flags(kvImageEdgeExtend))
            }
        }
        return scaled == kvImageNoError ? result : nil
    }

    /// Hệ số bù sáng theo vùng, phần lẻ trên thang 256: 0 là giữ nguyên, tối đa 1,3 lần. Chỉ làm sáng, không làm tối.
    /// Lấy mức giấy của từng ô rồi làm mượt mạnh, nên chỉ theo được bóng đổ rộng, không theo từng chữ hay ảnh chân dung.
    private static func lightGain(_ luma: [UInt8], width: Int, height: Int) -> [UInt8]? {
        guard let grid = coarsePaper(luma, width: width, height: height) else { return nil }
        return lightGain(from: grid, width: width, height: height)
    }

    private static func lightGain(from grid: (paper: [UInt8], columns: Int, rows: Int, cell: Int), width: Int, height: Int) -> [UInt8]? {
        let (smooth, columns, rows, _) = grid
        // Mức của chính tờ giấy, không phải vùng trắng nhất: lấy theo vùng trắng sẽ nâng cả trang và làm nhạt nền hồng.
        let reference = Int(smooth.sorted()[smooth.count * 3 / 4])
        let gains = smooth.map { value -> UInt8 in
            let local = max(Int(value), 1)
            return UInt8(min(max((reference - local) * 256 / local, 0), 77))
        }
        return upscale(gains, columns: columns, rows: rows, width: width, height: height)
    }

    /// Nền giấy hai mức của `color3`: hệ số bù sáng từng điểm (tới 2,2 lần), mức nền sau khi bù từng điểm, và màu lệch
    /// của giấy theo ô thô.
    struct FineBackground {
        let gain: [UInt16]
        let paper: [UInt8]
        /// 255 ở giấy gần trung tính (trắng, ngà, xám) là nơi được san phẳng mịn; 0 ở giấy màu (hồng, vàng) chỉ bù như `color2`.
        let plain: [UInt8]
        let tint: [Int16]
        /// Mức tham chiếu thấp nhất trong các loại giấy lớn của trang, sau khi bù.
        let paperLevel: Int
        let columns: Int
        let rows: Int
        let cell: Int

        /// Màu lệch (r−y, g−y, b−y) mong đợi của giấy quanh điểm, ở độ sáng `luma` của chính điểm đó.
        func tint(x: Int, y: Int, luma: Int) -> (Int, Int, Int) {
            let c = (min(y / cell, rows - 1) * columns + min(x / cell, columns - 1)) * 3
            return ((Int(tint[c]) * luma) >> 8, (Int(tint[c + 1]) * luma) >> 8, (Int(tint[c + 2]) * luma) >> 8)
        }
    }

    /// Ô mịn 1/96 cạnh dài: mức giấy là điểm sáng thứ 95 % của ô, chỉ tin khi không thấp hơn `fineTrust` lần mức thô
    /// (thấp hơn là khối in đậm, ảnh) hoặc không thấp hơn `fineSlope` lần ô bên cạnh đã tin (bóng đổ xuống dốc từ từ),
    /// và sắc của ô không lệch xa màu giấy quanh đó (con dấu, hoa văn đậm không bao giờ là nền). Mức tham chiếu tính
    /// riêng cho từng loại giấy trên trang, gom theo sắc (tỷ lệ với độ sáng nên bóng không đổi sắc): trang hồng cạnh trang
    /// ngà được kéo về mức hồng sáng nhất của chính nó, không về mức trang ngà. Ô chưa tin lấp từ ô bên cạnh.
    private static func fineBackground(_ luma: [UInt8], pixels: UnsafePointer<UInt8>, width: Int, height: Int) -> FineBackground? {
        guard let grid = coarsePaper(luma, width: width, height: height) else { return nil }
        let (coarse, columns, rows, cell) = grid
        let long = max(width, height)
        let fineCell = max(long / 96, 6)
        let fineColumns = max(width / fineCell, 1), fineRows = max(height / fineCell, 1)
        let fineCount = fineColumns * fineRows
        var histograms = [Int32](repeating: 0, count: fineCount * 64)
        var chromaSum = [Int](repeating: 0, count: fineCount * 3)
        var lumaSum = [Int](repeating: 0, count: fineCount)
        var tintSum = [Int](repeating: 0, count: columns * rows * 3)
        var tintLuma = [Int](repeating: 0, count: columns * rows)
        var tintCount = [Int](repeating: 0, count: columns * rows)
        var coarseRow = [Int](repeating: 0, count: height), coarseColumn = [Int](repeating: 0, count: width)
        for y in 0..<height { coarseRow[y] = min(y / cell, rows - 1) }
        for x in 0..<width { coarseColumn[x] = min(x / cell, columns - 1) }
        for y in 0..<height {
            let fineRow = min(y / fineCell, fineRows - 1)
            for x in 0..<width {
                let i = y * width + x, value = Int(luma[i])
                let f = fineRow * fineColumns + min(x / fineCell, fineColumns - 1)
                histograms[f * 64 + value / 4] += 1
                let p = pixels + i * 4
                let dr = Int(p[0]) - value, dg = Int(p[1]) - value, db = Int(p[2]) - value
                chromaSum[f * 3] += dr
                chromaSum[f * 3 + 1] += dg
                chromaSum[f * 3 + 2] += db
                lumaSum[f] += value
                let c = coarseRow[y] * columns + coarseColumn[x]
                // Giấy là điểm sáng sát mức thô; chữ, dấu, ảnh và cả vết ố nhạt không góp vào màu giấy.
                if value * 20 >= Int(coarse[c]) * 19 {
                    tintSum[c * 3] += dr
                    tintSum[c * 3 + 1] += dg
                    tintSum[c * 3 + 2] += db
                    tintLuma[c] += value
                    tintCount[c] += 1
                }
            }
        }
        // Sắc = (kênh − độ sáng) / độ sáng trên thang 256, nên giấy trong bóng vẫn cùng sắc với giấy ngoài sáng.
        func ratio(_ sum: Int, _ luma: Int) -> Int16 { Int16(min(max(sum * 256 / max(luma, 1), -2047), 2047)) }
        var tint = [Int16](repeating: 0, count: columns * rows * 3)
        var filled = [Bool](repeating: false, count: columns * rows)
        for c in 0..<(columns * rows) where tintCount[c] * 10 >= cell * cell {
            for k in 0..<3 { tint[c * 3 + k] = ratio(tintSum[c * 3 + k], tintLuma[c]) }
            filled[c] = true
        }
        // Ô không có giấy (ảnh lớn, khối in, con dấu) lấy màu giấy của ô bên cạnh gần nhất.
        func copy(_ index: Int, from neighbour: Int) {
            guard !filled[index], filled[neighbour] else { return }
            for k in 0..<3 { tint[index * 3 + k] = tint[neighbour * 3 + k] }
            filled[index] = true
        }
        for _ in 0..<2 {
            for r in 0..<rows {
                for c in 0..<columns {
                    if c > 0 { copy(r * columns + c, from: r * columns + c - 1) }
                    if r > 0 { copy(r * columns + c, from: (r - 1) * columns + c) }
                }
            }
            for r in stride(from: rows - 1, through: 0, by: -1) {
                for c in stride(from: columns - 1, through: 0, by: -1) {
                    if c < columns - 1 { copy(r * columns + c, from: r * columns + c + 1) }
                    if r < rows - 1 { copy(r * columns + c, from: (r + 1) * columns + c) }
                }
            }
        }
        var level = [UInt8](repeating: 0, count: fineCount)
        var fineTint = [Int16](repeating: 0, count: fineCount * 3)
        var trusted = [Bool](repeating: false, count: fineCount)
        var colored = [Bool](repeating: false, count: fineCount)
        var plainGrid = [UInt8](repeating: 0, count: fineCount)
        for r in 0..<fineRows {
            for c in 0..<fineColumns {
                let index = r * fineColumns + c
                var total = 0
                for b in 0..<64 { total += Int(histograms[index * 64 + b]) }
                var seen = 0, value = 255
                for b in 0..<64 {
                    seen += Int(histograms[index * 64 + b])
                    if seen * 20 >= total * 19 {
                        value = b * 4 + 2
                        break
                    }
                }
                level[index] = UInt8(value)
                for k in 0..<3 { fineTint[index * 3 + k] = ratio(chromaSum[index * 3 + k], lumaSum[index]) }
                let anchorCell = min((r * fineCell + fineCell / 2) / cell, rows - 1) * columns + min((c * fineCell + fineCell / 2) / cell, columns - 1)
                // Ô có sắc lệch xa màu giấy quanh đó là con dấu, hoa văn đậm, bút dạ: không bao giờ là nền, dù sáng.
                colored[index] = (0..<3).contains { k in abs(Int(fineTint[index * 3 + k]) - Int(tint[anchorCell * 3 + k])) > coloredSlack }
                trusted[index] = !colored[index] && Double(value) >= fineTrust * Double(coarse[anchorCell])
            }
        }
        // Giấy màu (hồng GCN, vàng) có hoa văn in: san phẳng mịn làm loang lổ, nên chỉ bù thô như `color2` ở đó. Sắc từng ô
        // dao động theo mật độ hoa văn và chữ (trang hồng học bạ: điểm 1 % là 12, trung vị 32), nên xét trên sắc đã làm mượt
        // 5×5 ô để một trang là một quyết định, không lốm đốm.
        var smoothTint: [[UInt8]] = (0..<3).map { k in
            (0..<fineCount).map { f in UInt8(min(max(Int(fineTint[f * 3 + k]), -127), 127) + 128) }
        }
        for k in 0..<3 {
            for _ in 0..<2 {
                var source = smoothTint[k]
                let ok = source.withUnsafeMutableBytes { input in
                    smoothTint[k].withUnsafeMutableBytes { output in
                        var a = vImage_Buffer(data: input.baseAddress, height: vImagePixelCount(fineRows), width: vImagePixelCount(fineColumns), rowBytes: fineColumns)
                        var b = vImage_Buffer(data: output.baseAddress, height: vImagePixelCount(fineRows), width: vImagePixelCount(fineColumns), rowBytes: fineColumns)
                        return vImageBoxConvolve_Planar8(&a, &b, nil, 0, 0, 3, 3, 0, vImage_Flags(kvImageEdgeExtend)) == kvImageNoError
                    }
                }
                guard ok else { return nil }
            }
        }
        for f in 0..<fineCount {
            plainGrid[f] = (0..<3).allSatisfy { k in abs(Int(smoothTint[k][f]) - 128) <= plainTint } ? 255 : 0
        }
        // Mức thô được nâng dần từ ô bên cạnh nên bóng đổ sâu và rộng nằm dưới neo thô. Bóng thật xuống dốc từ từ
        // (nửa tối rộng vài ô), ảnh và khối in tụt thẳng xuống trong một ô: ô chưa tin được tin thêm khi không thấp hơn
        // `fineSlope` lần ô bên cạnh đã tin, lan dần vào trong bóng.
        func spread(_ index: Int, from neighbour: Int) {
            guard !trusted[index], !colored[index], trusted[neighbour], Double(level[index]) >= fineSlope * Double(level[neighbour]) else { return }
            trusted[index] = true
        }
        for _ in 0..<2 {
            for r in 0..<fineRows {
                for c in 0..<fineColumns {
                    if c > 0 { spread(r * fineColumns + c, from: r * fineColumns + c - 1) }
                    if r > 0 { spread(r * fineColumns + c, from: (r - 1) * fineColumns + c) }
                }
            }
            for r in stride(from: fineRows - 1, through: 0, by: -1) {
                for c in stride(from: fineColumns - 1, through: 0, by: -1) {
                    if c < fineColumns - 1 { spread(r * fineColumns + c, from: r * fineColumns + c + 1) }
                    if r < fineRows - 1 { spread(r * fineColumns + c, from: (r + 1) * fineColumns + c) }
                }
            }
        }
        // Loại giấy theo sắc: ô tin được gom theo ô sắc (đỏ, lam) rộng `tintBin`; lớp có ≥ 10 % số ô tin được là một loại
        // giấy với mức tham chiếu riêng (điểm 75 % của lớp, như mức thô); ô thuộc lớp nhỏ (vết ố, nhãn nhỏ) lấy tham chiếu
        // của lớp lớn gần sắc nhất.
        func classKey(_ f: Int) -> Int {
            let r = (Int(fineTint[f * 3]) + 2048) / tintBin, b = (Int(fineTint[f * 3 + 2]) + 2048) / tintBin
            return r * 1024 + b
        }
        var classes: [Int: [UInt8]] = [:]
        var trustedTotal = 0
        for f in 0..<fineCount where trusted[f] {
            classes[classKey(f), default: []].append(level[f])
            trustedTotal += 1
        }
        var bigClasses: [(key: Int, reference: UInt8)] = []
        for (key, levels) in classes where levels.count * 10 >= trustedTotal {
            bigClasses.append((key, levels.sorted()[levels.count * 3 / 4]))
        }
        if bigClasses.isEmpty {
            let all = (0..<fineCount).filter { trusted[$0] }.map { level[$0] }.sorted()
            bigClasses = [(0, all.isEmpty ? coarse.sorted()[coarse.count * 3 / 4] : all[all.count * 3 / 4])]
        }
        var reference = [UInt8](repeating: 0, count: fineCount)
        var fine = [UInt8](repeating: 0, count: fineCount)
        for f in 0..<fineCount where trusted[f] {
            fine[f] = level[f]
            let key = classKey(f)
            if let own = bigClasses.first(where: { $0.key == key }) {
                reference[f] = own.reference
            } else {
                let r = key / 1024, b = key % 1024
                reference[f] = bigClasses.min { a, c in
                    let da = (a.key / 1024 - r) * (a.key / 1024 - r) + (a.key % 1024 - b) * (a.key % 1024 - b)
                    let dc = (c.key / 1024 - r) * (c.key / 1024 - r) + (c.key % 1024 - b) * (c.key % 1024 - b)
                    return da < dc
                }!.reference
            }
        }
        // Chỉ ô chưa tin (ảnh, khối in) được lấp từ ô bên cạnh: mức giảm 1 mỗi ô, tham chiếu lấy của ô bên cạnh.
        func raise(_ index: Int, from neighbour: Int) {
            guard !trusted[index] else { return }
            fine[index] = UInt8(max(Int(fine[index]), Int(fine[neighbour]) - 1))
            reference[index] = max(reference[index], reference[neighbour])
        }
        for r in 0..<fineRows {
            for c in 0..<fineColumns {
                if c > 0 { raise(r * fineColumns + c, from: r * fineColumns + c - 1) }
                if r > 0 { raise(r * fineColumns + c, from: (r - 1) * fineColumns + c) }
            }
        }
        for r in stride(from: fineRows - 1, through: 0, by: -1) {
            for c in stride(from: fineColumns - 1, through: 0, by: -1) {
                if c < fineColumns - 1 { raise(r * fineColumns + c, from: r * fineColumns + c + 1) }
                if r < fineRows - 1 { raise(r * fineColumns + c, from: (r + 1) * fineColumns + c) }
            }
        }
        func blurred(_ grid: [UInt8]) -> [UInt8]? {
            var source = grid, target = grid
            let ok = source.withUnsafeMutableBytes { input in
                target.withUnsafeMutableBytes { output in
                    var a = vImage_Buffer(data: input.baseAddress, height: vImagePixelCount(fineRows), width: vImagePixelCount(fineColumns), rowBytes: fineColumns)
                    var b = vImage_Buffer(data: output.baseAddress, height: vImagePixelCount(fineRows), width: vImagePixelCount(fineColumns), rowBytes: fineColumns)
                    return vImageBoxConvolve_Planar8(&a, &b, nil, 0, 0, 3, 3, 0, vImage_Flags(kvImageEdgeExtend)) == kvImageNoError
                }
            }
            return ok ? target : nil
        }
        guard let smoothFine = blurred(fine), let smoothReference = blurred(reference), let smoothPlain = blurred(plainGrid),
              let background = upscale(smoothFine, columns: fineColumns, rows: fineRows, width: width, height: height),
              let target = upscale(smoothReference, columns: fineColumns, rows: fineRows, width: width, height: height),
              let plainMask = upscale(smoothPlain, columns: fineColumns, rows: fineRows, width: width, height: height),
              let coarseGain = lightGain(from: grid, width: width, height: height) else { return nil }
        var gain = [UInt16](repeating: 0, count: width * height)
        var paper = [UInt8](repeating: 0, count: width * height)
        var plain = [UInt8](repeating: 0, count: width * height)
        for i in 0..<(width * height) {
            guard plainMask[i] >= 128 else {
                gain[i] = UInt16(coarseGain[i])
                continue
            }
            let local = max(Int(background[i]), 1)
            let g = min(max((Int(target[i]) - local) * 256 / local, 0), fineCeiling)
            gain[i] = UInt16(g)
            paper[i] = UInt8(min((local * (256 + g)) >> 8, 255))
            plain[i] = 255
        }
        let paperLevel = Int(bigClasses.map(\.reference).min() ?? 0)
        return FineBackground(gain: gain, paper: paper, plain: plain, tint: tint, paperLevel: paperLevel, columns: columns, rows: rows, cell: cell)
    }

    /// Làm nét nhẹ cho nét mảnh. Bỏ qua dao động rất nhỏ để không khuếch đại nhiễu, không đẩy sáng vượt `ceiling`.
    private static func sharpen(_ plane: inout [UInt8], width: Int, height: Int, ceiling: UInt8) -> [UInt8] {
        let kernel: UInt32 = width * height > 6_000_000 ? 5 : 3
        guard width > Int(kernel), height > Int(kernel) else { return plane }
        var blurred = [UInt8](repeating: 0, count: plane.count)
        let done: vImage_Error = plane.withUnsafeMutableBytes { source in
            blurred.withUnsafeMutableBytes { target in
                var input = vImage_Buffer(data: source.baseAddress, height: vImagePixelCount(height),
                                          width: vImagePixelCount(width), rowBytes: width)
                var output = vImage_Buffer(data: target.baseAddress, height: vImagePixelCount(height),
                                           width: vImagePixelCount(width), rowBytes: width)
                return vImageTentConvolve_Planar8(&input, &output, nil, 0, 0, kernel, kernel, 0, vImage_Flags(kvImageEdgeExtend))
            }
        }
        guard done == kvImageNoError else { return plane }
        var result = plane
        for i in plane.indices {
            let value = Int(plane[i]), difference = value - Int(blurred[i])
            guard abs(difference) >= 3 else { continue }
            let moved = value + ((difference * 115) >> 8) // 0,45 theo thang 256.
            let limit = max(value, Int(ceiling))
            result[i] = UInt8(min(max(moved, 0), limit))
        }
        return result
    }

    static func jpegData(_ image: CGImage) -> Data? {
        let data = NSMutableData()
        guard let dest = CGImageDestinationCreateWithData(data, UTType.jpeg.identifier as CFString, 1, nil) else { return nil }
        CGImageDestinationAddImage(dest, image, [kCGImageDestinationLossyCompressionQuality: 0.9] as CFDictionary)
        return CGImageDestinationFinalize(dest) ? data as Data : nil
    }

    /// Ảnh JPEG để PDF nhúng thẳng. Vẽ ảnh thô vào PDF sẽ nén không mất và làm file lớn gấp nhiều lần.
    static func embeddable(_ image: CGImage, formula: PageEnhancement = .color1) -> CGImage? {
        enhance(image, formula: formula).flatMap(compressed)
    }

    static func compressed(_ image: CGImage) -> CGImage? {
        guard let data = jpegData(image), let provider = CGDataProvider(data: data as CFData) else { return nil }
        return CGImage(jpegDataProviderSource: provider, decode: nil, shouldInterpolate: true, intent: .defaultIntent)
    }

    /// Dựng trang PDF, hoặc riêng vùng `frame`, ở đúng độ phân giải ảnh gốc.
    static func raster(_ page: CGPDFPage, showing frame: CGRect? = nil, maxEdge: CGFloat = 8192, facts: PDFPageFacts? = nil) -> CGImage? {
        let content = facts ?? PDFContentInspector.facts(page)
        let size = frame.map { ImageTools.displaySize(of: $0, on: page) } ?? ImageTools.displaySize(page)
        guard size.width > 0, size.height > 0, content.largestImagePixels > 0, content.imageArea > 0 else { return nil }
        // Tính theo diện tích ảnh trên trang, vì ảnh có thể không phủ hết trang.
        let pixelsPerPoint = (content.largestImagePixels / content.imageArea).squareRoot()
        return ImageTools.render(page: page, maxEdge: min(max(size.width, size.height) * CGFloat(pixelsPerPoint), maxEdge), showing: frame)
    }
}

/// Lý do không làm rõ được một trang PDF. Làm rõ phải dựng lại trang thành ảnh, nên chữ thật và nét vector sẽ mất.
public enum EnhanceBlock: String, Equatable, Sendable {
    case annotations, visibleText, vector, notFullPage, unreadable

    public var message: String {
        switch self {
        case .annotations: return "Giữ nguyên PDF: trang có ghi chú hoặc biểu mẫu."
        case .visibleText: return "Giữ nguyên PDF: trang có chữ thật."
        case .vector: return "Giữ nguyên PDF: trang có nét vẽ."
        case .notFullPage: return "Giữ nguyên PDF: ảnh chiếm quá ít trang."
        case .unreadable: return "Giữ nguyên PDF: không đọc được trang."
        }
    }
}

/// Những gì đọc được từ luồng lệnh của một trang.
public struct PDFPageFacts: Equatable, Sendable {
    public let check: EnhanceCheck
    public let imageCount: Int
    /// Tổng diện tích ảnh trên trang, tính bằng point vuông.
    public let imageArea: Double
    /// Kích thước ảnh thực sự được vẽ, kể cả ảnh nằm trong một Form XObject.
    let largestImagePixels: Double
    /// Khung của ảnh duy nhất khi ảnh đặt thẳng trục.
    public let imageBox: CGRect?
    /// Có lệnh vẽ trước ảnh mà không phải nền trắng. Nét nằm ngoài ảnh vẫn nhìn thấy nên không được cắt.
    public let paintBeforeImage: Bool
    /// Ảnh có mặt nạ hoặc bị vùng cắt che bớt, nên khung tính được không phải hình nhìn thấy.
    public let imageIsMaskedOrClipped: Bool
}

public enum EnhanceCheck: Equatable, Sendable {
    /// `hiddenText`: có lớp chữ nhận dạng không hiện trên trang, phải được giữ lại khi xuất.
    case allowed(hiddenText: Bool)
    case blocked(EnhanceBlock)
}

/// Đọc luồng lệnh của trang PDF để biết trang chỉ gồm ảnh quét hay không.
public enum PDFContentInspector {
    private final class State {
        struct Saved {
            var matrix: (a: Double, b: Double, c: Double, d: Double, e: Double, f: Double)
            var textMode: Int
            var fillIsWhite: Bool
            var clip: CGRect?
            var clipIsComplex: Bool
        }

        var matrix = (a: 1.0, b: 0.0, c: 0.0, d: 1.0, e: 0.0, f: 0.0)
        var textMode = 0
        var fillIsWhite = false
        var clip: CGRect?
        var clipIsComplex = false
        var stack: [Saved] = []
        var pathBox: CGRect?
        var pathIsComplex = false
        var clipPending = false
        var paintBeforeImage = false
        var imageIsMaskedOrClipped = false

        func concat(_ v: [CGPDFReal]) {
            let a = Double(v[0]), b = Double(v[1]), c = Double(v[2]), d = Double(v[3]), e = Double(v[4]), f = Double(v[5])
            let m = matrix
            matrix = (a * m.a + b * m.c, a * m.b + b * m.d, c * m.a + d * m.c, c * m.b + d * m.d,
                      e * m.a + f * m.c + m.e, e * m.b + f * m.d + m.f)
        }

        /// Khung của hình chữ nhật qua ma trận hiện hành; nil nếu ma trận nghiêng.
        func box(x: Double, y: Double, width: Double, height: Double) -> CGRect? {
            let m = matrix
            guard (abs(m.b) < 0.001 && abs(m.c) < 0.001) || (abs(m.a) < 0.001 && abs(m.d) < 0.001) else { return nil }
            let x1 = m.a * x + m.c * y + m.e, y1 = m.b * x + m.d * y + m.f
            let x2 = m.a * (x + width) + m.c * (y + height) + m.e, y2 = m.b * (x + width) + m.d * (y + height) + m.f
            return CGRect(x: min(x1, x2), y: min(y1, y2), width: abs(x2 - x1), height: abs(y2 - y1))
        }

        /// Kết thúc một đường: áp vùng cắt nếu có lệnh W đi trước.
        func finishPath() {
            if clipPending {
                if let pathBox, !pathIsComplex {
                    clip = clip.map { $0.intersection(pathBox) } ?? pathBox
                } else {
                    clipIsComplex = true
                }
            }
            clipPending = false
            pathBox = nil
            pathIsComplex = false
        }

        func paint(onlyFill: Bool) {
            if sawImage {
                pathOverImage = true
            } else if !(onlyFill && fillIsWhite) {
                paintBeforeImage = true
            }
            finishPath()
        }

        var imageArea = 0.0
        var largestImagePixels = 0.0
        var imageBoxes: [CGRect?] = []
        var sawImage = false
        var pathOverImage = false
        var textOverImage = false
        var hiddenText = false
        var textUnderImage = false
        var depth = 0
        var table: CGPDFOperatorTableRef?
    }

    public static func inspect(url: URL) -> EnhanceCheck {
        guard let page = CGPDFDocument(url as CFURL)?.page(at: 1) else { return .blocked(.unreadable) }
        return inspect(page)
    }

    public static func inspect(data: Data) -> EnhanceCheck {
        guard let provider = CGDataProvider(data: data as CFData),
              let page = CGPDFDocument(provider)?.page(at: 1) else { return .blocked(.unreadable) }
        return inspect(page)
    }

    public static func inspect(_ page: CGPDFPage) -> EnhanceCheck { facts(page).check }

    /// Ảnh phải chiếm ít nhất chừng này trang. Bản quét từ iPhone thường để lề trắng quanh ảnh.
    private static let minimumCoverage = 0.3

    public static func facts(_ page: CGPDFPage) -> PDFPageFacts {
        func result(_ check: EnhanceCheck, _ state: State? = nil) -> PDFPageFacts {
            let boxes = state?.imageBoxes ?? []
            return PDFPageFacts(check: check, imageCount: boxes.count, imageArea: state?.imageArea ?? 0,
                                largestImagePixels: state?.largestImagePixels ?? 0, imageBox: boxes.count == 1 ? boxes[0] : nil,
                                paintBeforeImage: state?.paintBeforeImage ?? false,
                                imageIsMaskedOrClipped: state?.imageIsMaskedOrClipped ?? false)
        }
        let box = page.getBoxRect(.mediaBox)
        guard box.width > 0, box.height > 0, let table = makeTable() else { return result(.blocked(.unreadable)) }
        let state = State()
        state.table = table
        scan(CGPDFContentStreamCreateWithPage(page), state: state)
        CGPDFOperatorTableRelease(table)
        if let dictionary = page.dictionary {
            var annotations: CGPDFArrayRef?
            if CGPDFDictionaryGetArray(dictionary, "Annots", &annotations), let annotations, CGPDFArrayGetCount(annotations) > 0 {
                return result(.blocked(.annotations), state)
            }
        }
        let coverage = state.imageArea / Double(box.width * box.height)
        if state.textOverImage { return result(.blocked(.visibleText), state) }
        if state.pathOverImage { return result(.blocked(.vector), state) }
        guard state.sawImage, coverage >= minimumCoverage else {
            return result(state.textUnderImage ? .blocked(.visibleText) : .blocked(.notFullPage), state)
        }
        // Chữ nằm dưới ảnh chỉ được coi là ẩn khi ảnh che kín, không lộ ra ở phần viền.
        if state.textUnderImage, coverage < 0.99 { return result(.blocked(.visibleText), state) }
        return result(.allowed(hiddenText: state.hiddenText || state.textUnderImage), state)
    }

    private static func scan(_ stream: CGPDFContentStreamRef, state: State) {
        defer { CGPDFContentStreamRelease(stream) }
        guard let table = state.table else { return }
        let scanner = CGPDFScannerCreate(stream, table, Unmanaged.passUnretained(state).toOpaque())
        CGPDFScannerScan(scanner)
        CGPDFScannerRelease(scanner)
    }

    /// Lấy hết các số đang chờ trên ngăn xếp của lệnh.
    private static func numbers(_ scanner: CGPDFScannerRef) -> [Double] {
        var values: [Double] = []
        var value: CGPDFReal = 0
        while CGPDFScannerPopNumber(scanner, &value) { values.insert(Double(value), at: 0) }
        return values
    }

    /// Một số là xám, ba số là RGB, bốn số là CMYK nên trắng là toàn số 0. Không rõ thì coi như có màu.
    private static func isWhite(_ values: [Double]) -> Bool {
        switch values.count {
        case 1, 3: return values.allSatisfy { $0 >= 0.99 }
        case 4: return values.allSatisfy { $0 <= 0.01 }
        default: return false
        }
    }

    private static func state(_ info: UnsafeMutableRawPointer?) -> State {
        Unmanaged<State>.fromOpaque(info!).takeUnretainedValue()
    }

    private static func makeTable() -> CGPDFOperatorTableRef? {
        guard let table = CGPDFOperatorTableCreate() else { return nil }
        CGPDFOperatorTableSetCallback(table, "q") { _, info in
            let s = PDFContentInspector.state(info)
            s.stack.append(.init(matrix: s.matrix, textMode: s.textMode, fillIsWhite: s.fillIsWhite,
                                 clip: s.clip, clipIsComplex: s.clipIsComplex))
        }
        CGPDFOperatorTableSetCallback(table, "Q") { _, info in
            let s = PDFContentInspector.state(info)
            guard let saved = s.stack.popLast() else { return }
            s.matrix = saved.matrix
            s.textMode = saved.textMode
            s.fillIsWhite = saved.fillIsWhite
            s.clip = saved.clip
            s.clipIsComplex = saved.clipIsComplex
        }
        CGPDFOperatorTableSetCallback(table, "cm") { scanner, info in
            var v = [CGPDFReal](repeating: 0, count: 6)
            for i in stride(from: 5, through: 0, by: -1) {
                guard CGPDFScannerPopNumber(scanner, &v[i]) else { return }
            }
            PDFContentInspector.state(info).concat(v)
        }
        // Màu tô: chỉ cần biết có phải trắng không, vì trắng trên nền trắng không nhìn thấy.
        CGPDFOperatorTableSetCallback(table, "g") { scanner, info in
            var v: CGPDFReal = 0
            if CGPDFScannerPopNumber(scanner, &v) { PDFContentInspector.state(info).fillIsWhite = v >= 0.99 }
        }
        CGPDFOperatorTableSetCallback(table, "rg") { scanner, info in
            PDFContentInspector.state(info).fillIsWhite = PDFContentInspector.isWhite(PDFContentInspector.numbers(scanner))
        }
        CGPDFOperatorTableSetCallback(table, "k") { scanner, info in
            PDFContentInspector.state(info).fillIsWhite = PDFContentInspector.isWhite(PDFContentInspector.numbers(scanner))
        }
        for name in ["sc", "scn"] {
            CGPDFOperatorTableSetCallback(table, name) { scanner, info in
                PDFContentInspector.state(info).fillIsWhite = PDFContentInspector.isWhite(PDFContentInspector.numbers(scanner))
            }
        }
        CGPDFOperatorTableSetCallback(table, "cs") { _, info in PDFContentInspector.state(info).fillIsWhite = false }
        CGPDFOperatorTableSetCallback(table, "re") { scanner, info in
            let s = PDFContentInspector.state(info)
            var v = [CGPDFReal](repeating: 0, count: 4)
            for i in stride(from: 3, through: 0, by: -1) {
                guard CGPDFScannerPopNumber(scanner, &v[i]) else { return }
            }
            if s.pathBox != nil { s.pathIsComplex = true }
            s.pathBox = s.box(x: Double(v[0]), y: Double(v[1]), width: Double(v[2]), height: Double(v[3]))
            if s.pathBox == nil { s.pathIsComplex = true }
        }
        for name in ["m", "l", "c", "v", "y"] {
            CGPDFOperatorTableSetCallback(table, name) { _, info in PDFContentInspector.state(info).pathIsComplex = true }
        }
        for name in ["W", "W*"] {
            CGPDFOperatorTableSetCallback(table, name) { _, info in PDFContentInspector.state(info).clipPending = true }
        }
        CGPDFOperatorTableSetCallback(table, "n") { _, info in PDFContentInspector.state(info).finishPath() }
        CGPDFOperatorTableSetCallback(table, "Tr") { scanner, info in
            var mode: CGPDFInteger = 0
            if CGPDFScannerPopInteger(scanner, &mode) { PDFContentInspector.state(info).textMode = Int(mode) }
        }
        for name in ["Tj", "TJ", "'", "\""] {
            CGPDFOperatorTableSetCallback(table, name) { _, info in
                let s = PDFContentInspector.state(info)
                if s.textMode == 3 {
                    s.hiddenText = true
                } else if s.sawImage {
                    s.textOverImage = true
                } else {
                    s.textUnderImage = true
                }
            }
        }
        // Tô nền trắng trước ảnh là bình thường; vẽ sau ảnh, hay vẽ màu khác trước ảnh, đều là nội dung nhìn thấy.
        for name in ["f", "F", "f*"] {
            CGPDFOperatorTableSetCallback(table, name) { _, info in PDFContentInspector.state(info).paint(onlyFill: true) }
        }
        for name in ["B", "B*", "b", "b*", "S", "s", "sh", "EI"] {
            CGPDFOperatorTableSetCallback(table, name) { _, info in PDFContentInspector.state(info).paint(onlyFill: false) }
        }
        CGPDFOperatorTableSetCallback(table, "Do") { scanner, info in
            let s = PDFContentInspector.state(info)
            var name: UnsafePointer<CChar>?
            guard CGPDFScannerPopName(scanner, &name), let name else { return }
            let content = CGPDFScannerGetContentStream(scanner)
            guard let object = CGPDFContentStreamGetResource(content, "XObject", name) else { return }
            var stream: CGPDFStreamRef?
            guard CGPDFObjectGetValue(object, .stream, &stream), let stream,
                  let dictionary = CGPDFStreamGetDictionary(stream) else { return }
            var subtype: UnsafePointer<CChar>?
            guard CGPDFDictionaryGetName(dictionary, "Subtype", &subtype), let subtype else { return }
            switch String(cString: subtype) {
            case "Image":
                s.sawImage = true
                var w: CGPDFInteger = 0, h: CGPDFInteger = 0
                if CGPDFDictionaryGetInteger(dictionary, "Width", &w), CGPDFDictionaryGetInteger(dictionary, "Height", &h), w > 0, h > 0 {
                    s.largestImagePixels = max(s.largestImagePixels, Double(w) * Double(h))
                }
                let m = s.matrix
                s.imageArea += abs(m.a * m.d - m.b * m.c)
                // Ảnh là hình vuông đơn vị qua ma trận hiện hành. Nghiêng hay méo thì không có khung thẳng.
                let image = s.box(x: 0, y: 0, width: 1, height: 1)
                s.imageBoxes.append(image)
                var masked = false
                var object: CGPDFObjectRef?
                for key in ["SMask", "Mask"] where CGPDFDictionaryGetObject(dictionary, key, &object) { masked = true }
                var isMask: CGPDFBoolean = 0
                if CGPDFDictionaryGetBoolean(dictionary, "ImageMask", &isMask), isMask != 0 { masked = true }
                let clipped = s.clipIsComplex || (s.clip != nil && image != nil && !s.clip!.insetBy(dx: -1, dy: -1).contains(image!))
                if masked || clipped { s.imageIsMaskedOrClipped = true }
            case "Form":
                guard s.depth < 4 else {
                    s.pathOverImage = true
                    return
                }
                var resources: CGPDFDictionaryRef?
                _ = CGPDFDictionaryGetDictionary(dictionary, "Resources", &resources)
                s.depth += 1
                let saved = s.matrix
                var values: CGPDFArrayRef?
                if CGPDFDictionaryGetArray(dictionary, "Matrix", &values), let values, CGPDFArrayGetCount(values) == 6 {
                    var v = [CGPDFReal](repeating: 0, count: 6)
                    if (0..<6).allSatisfy({ CGPDFArrayGetNumber(values, $0, &v[$0]) }) { s.concat(v) }
                }
                PDFContentInspector.scan(CGPDFContentStreamCreateWithStream(stream, resources ?? dictionary, content), state: s)
                s.matrix = saved
                s.depth -= 1
            default:
                break
            }
        }
        return table
    }
}

/// Bản quét iPhone đặt ảnh giấy giữa một trang Letter trắng. Dựng theo cả trang thì mặt nằm ngang bị thu nhỏ
/// giữa tờ dọc. Chỉ canh theo khung ảnh khi chắc chắn trang đúng là một ảnh trên nền trắng.
public enum PaperFit {
    /// Tăng khi cách dựng PDF đổi kết quả, để lô đã xuất trước đó được báo cần xuất lại.
    public static let layoutVersion = 4
    /// Trần bộ nhớ của bước dựng thử: đủ cho khổ A1 ở hai điểm ảnh mỗi point. Lớn hơn thì giữ nguyên trang.
    static let maximumCheckPixels = 16_000_000.0

    /// Vùng của ảnh duy nhất trên trang. Bỏ lề ngoài ảnh chỉ sau khi kiểm tra cả vùng đó.
    private static func safeImageBox(on page: CGPDFPage, facts: PDFPageFacts) -> CGRect? {
        guard case .allowed = facts.check, facts.imageCount == 1, let image = facts.imageBox,
              !facts.paintBeforeImage, !facts.imageIsMaskedOrClipped else { return nil }
        let box = page.getBoxRect(.mediaBox)
        guard !image.isEmpty, box.insetBy(dx: -1, dy: -1).contains(image) else { return nil }
        if image.contains(box) { return box }
        return marginIsWhite(of: page, outside: image) ? image : nil
    }

    /// Khung ảnh trên trang. nil nghĩa là giữ nguyên cả trang.
    public static func frame(of page: CGPDFPage) -> CGRect? {
        let facts = PDFContentInspector.facts(page)
        guard facts.check == .allowed(hiddenText: false), let image = safeImageBox(on: page, facts: facts) else { return nil }
        return fittedFrame(image: image, page: page)
    }

    private static func fittedFrame(image: CGRect, page: CGPDFPage) -> CGRect? {
        let box = page.getBoxRect(.mediaBox)
        return image.width * image.height < 0.97 * box.width * box.height ? image : nil
    }

    /// Trang PDF này có bị căn mép khi dựng không. Chỉ đọc; phải dựng thử trang nên gọi ngoài luồng chính.
    public static func changesPage(at url: URL) -> Bool {
        guard let page = CGPDFDocument(url as CFURL)?.page(at: 1) else { return false }
        let result = layout(of: page, facts: PDFContentInspector.facts(page))
        return result.frame != nil || result.paper != nil
    }

    static func layout(of page: CGPDFPage, facts: PDFPageFacts) -> (frame: CGRect?, paper: ScanPaperLayout?) {
        guard let image = safeImageBox(on: page, facts: facts) else { return (nil, nil) }
        let fallback = facts.check == .allowed(hiddenText: false) ? fittedFrame(image: image, page: page) : nil
        guard let preview = ImageEnhancer.raster(page, showing: image, maxEdge: 2200, facts: facts),
              let edge = ScanPaperEdges.outline(in: preview),
              let paper = ScanPaperLayout(quad: edge.quad, sourceSize: ImageTools.displaySize(of: image, on: page),
                                          contour: edge.contour) else {
            return (fallback, nil)
        }
        return (image, paper)
    }

    private static func marginIsWhite(of page: CGPDFPage, outside image: CGRect) -> Bool {
        let box = page.getBoxRect(.mediaBox)
        // Lưới cuối: dựng hai điểm ảnh mỗi point để một dấu nhỏ sát mép ảnh vẫn bị thấy.
        // Kiểm trên số thực trước khi đổi sang Int, vì khổ trang do file PDF quy định, không đáng tin.
        let columns = (Double(box.width) * 2).rounded(), rows = (Double(box.height) * 2).rounded()
        guard columns.isFinite, rows.isFinite, columns >= 1, rows >= 1, columns * rows <= maximumCheckPixels else { return false }
        let width = Int(columns), height = Int(rows)
        var pixels = [UInt8](repeating: 0, count: width * height)
        let drawn: Bool = pixels.withUnsafeMutableBytes { raw in
            guard let ctx = CGContext(data: raw.baseAddress, width: width, height: height, bitsPerComponent: 8, bytesPerRow: width,
                                      space: CGColorSpaceCreateDeviceGray(), bitmapInfo: CGImageAlphaInfo.none.rawValue) else { return false }
            ctx.setFillColor(gray: 1, alpha: 1)
            ctx.fill(CGRect(x: 0, y: 0, width: width, height: height))
            ctx.scaleBy(x: CGFloat(width) / box.width, y: CGFloat(height) / box.height)
            ctx.translateBy(x: -box.minX, y: -box.minY)
            ctx.drawPDFPage(page)
            return true
        }
        guard drawn else { return false }
        // Chỉ chừa đúng một điểm ảnh ở mép, nơi màu ảnh bị trộn khi thu nhỏ.
        let guardBand = image.insetBy(dx: -0.75, dy: -0.75)
        var outside = 0, dark = 0
        for y in 0..<height {
            for x in 0..<width {
                let point = CGPoint(x: box.minX + (CGFloat(x) + 0.5) * box.width / CGFloat(width),
                                    y: box.minY + (CGFloat(height - y) - 0.5) * box.height / CGFloat(height))
                guard !guardBand.contains(point) else { continue }
                outside += 1
                if pixels[y * width + x] < 240 { dark += 1 }
            }
        }
        return outside > 0 && dark == 0
    }
}
