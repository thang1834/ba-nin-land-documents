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
    /// `color2` sau một bước bỏ bóng đổ. Bóng được đo trên kênh sáng nhất của từng điểm (hoa văn hồng, vàng in trên giấy gần
    /// như không hiện ở kênh đó, bóng thì hiện rõ), theo ô 1/96 rồi nội suy mượt, và ở mép bóng thì bám theo mép thật tới
    /// từng điểm ảnh, nên bóng của tay hay giá đỡ trên giấy màu có hoa văn được san phẳng mà không để lại mép hình ô.
    /// Bóng thường ám màu (dưới đèn bàn là ấm hơn phần sáng) nên mỗi kênh có hệ số riêng, đo từ chính trang đó. Không là
    /// phẳng nền và không kéo sắc về màu giấy như `color3`: hoa văn in nhạt giữ nguyên, nhưng chữ hằn mặt sau và vết ố
    /// nhạt trên giấy trắng cũng giữ nguyên.
    case color4
    /// `color4` giữ nguyên ảnh chân dung. Bước bỏ bóng của `color4` tin một ô là giấy theo sắc và vân của nó, nên trên thẻ
    /// căn cước có ô của ảnh (nền ảnh sáng, má, mép tóc) lọt qua thành "giấy trong bóng", và ở mép tóc tỷ lệ bù bám theo độ
    /// tối của tóc như bám mép bóng: tóc ra xám (một thẻ còn ngả hồng), mặt nhạt đi (ảnh căn cước 10/11/2026). Ở đây Vision
    /// tìm mặt người, vùng ảnh in quanh mặt (tóc, vai, áo) không bao giờ được tin là giấy và không bám mép bóng, chỉ lấy tỷ
    /// lệ bóng của giấy quanh ảnh: ảnh ngoài bóng giữ như `color2`, ảnh nằm trong bóng được bù như giấy quanh nó, bóng thật
    /// cạnh ảnh vẫn bỏ như `color4`. Không thấy mặt thì ra đúng từng byte như `color4`.
    /// Khung mặt do mô hình của Apple tìm (Vision, có thể chạy trên Neural Engine hay GPU): trên cùng máy cùng ảnh ra cùng
    /// kết quả, nhưng giữa máy hay bản macOS khung mặt có thể lệch chút ít, nên ở trang có ảnh chân dung kết quả có thể
    /// lệch vài giá trị, khác các công thức số nguyên ở trên. Phần sau khi đã có vùng ảnh thì vẫn là số nguyên trên CPU.
    case color5

    /// Công thức cho trang mới. Trang đã lưu giữ công thức của nó.
    public static let current: PageEnhancement = .color4

    /// Công thức mặc định theo loại giấy: tờ giấy (GCN) dùng `color4` bỏ bóng, giữ hoa văn; thẻ nhựa in hoa văn (GT) dùng
    /// `color5`: bỏ bóng như `color4` (bóng điện thoại, bóng tay trên mặt thẻ) mà ảnh chân dung giữ như `color2`. Thẻ không
    /// dùng `color3`: san phẳng nền coi mảng hoa văn nhạt là nền và kéo lên trắng thành loang lổ (ảnh căn cước 07/11/2026);
    /// trước khi có `color5` thẻ chỉ bù sáng theo vùng bằng `color2`. Người dùng vẫn chọn công thức khác trong menu Làm rõ.
    public static func standard(for kind: DocumentKind) -> PageEnhancement { kind == .gt ? .color5 : current }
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
        enhance(image, formula: formula, portraits: nil)
    }

    /// `portraits`: vùng ảnh chân dung (điểm ảnh, gốc trên trái) mà `color5` giữ nguyên; nil là để Vision tìm. Kiểm thử đưa
    /// thẳng vùng vào vì mặt vẽ bằng mã không chắc Vision nhận ra. Công thức khác bỏ qua tham số này.
    static func enhance(_ image: CGImage, formula: PageEnhancement, portraits: [CGRect]?) -> CGImage? {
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
                let r: Int = 54 * Int(p[0]), g: Int = 183 * Int(p[1]), b: Int = 19 * Int(p[2])
                let y: Int = (r + g + b + 128) >> 8
                luma[i] = UInt8(min(y, 255))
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
        if formula == .color4 || formula == .color5 {
            let protected = formula == .color5 ? portraits ?? portraitRegions(in: image) : []
            guard removeShadows(pixels, width: width, height: height, protecting: protected) else { return nil }
            measureLuma(into: &luma)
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
    private static func coarsePaper(_ luma: [UInt8], width: Int, height: Int, slope: Int = 3) -> (paper: [UInt8], columns: Int, rows: Int, cell: Int)? {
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

    /// Bóng sâu nhất còn được bù hết, trên thang 255: 1/2,2 như trần của `color3`.
    private static let shadowFloor = 116
    /// Sắc của ô lệch khỏi sắc giấy quanh đó (sau khi trừ phần lệch do bóng) tới chừng này còn là hoa văn in, thang 4096.
    private static let shadowTintSlack = 328
    /// Dung sai thêm theo độ sâu bóng cho độ lệch sắc, thang 4096: hệ số màu của từng vùng lệch tới 0,12 so với trung vị.
    private static let shadowTintSlope = 492
    /// Đường bao của bước bỏ bóng giảm tối đa chừng này mức mỗi ô thô (`color2` dùng 3): bóng rộng nửa trang vẫn nằm dưới
    /// đường bao gần hết độ sâu của nó, nên được bù cùng hệ số màu với phần mép.
    private static let shadowEnvelopeSlope = 1
    /// Hai ô thô có sắc giấy chênh nhau tới chừng này (mỗi kênh, thang 4096) là cùng một loại giấy.
    private static let shadowSheetSlack = 205
    /// Ô tối hơn chừng này phần trăm đường bao thì sâu quá mức bù được (2,2 lần): không phải bóng mà là tóc, áo sẫm, khối in đậm.
    private static let shadowReach = 42
    /// Hệ số màu của bóng (kênh tối đi nhanh gấp mấy lần kênh sáng nhất) được chấp nhận khi đo, thang 4096.
    private static let shadowKappaRange = 2048...8192
    /// Dải giữa mức thấp và cao của các ô quanh điểm, thang 255: hẹp hơn mức đầu thì chỉ dùng trường mượt, rộng hơn mức
    /// sau (mép bóng) thì bám hẳn theo ảnh đã đóng hình thái.
    private static let shadowBand = (closed: 10, open: 26)

    /// Bước bỏ bóng của `color4`, sửa thẳng vào `pixels`. Số nguyên trên CPU; chỉ làm sáng, không làm tối.
    ///
    /// 1. Kênh sáng nhất của từng điểm (V): mực hồng, vàng của hoa văn gần như không làm V giảm, bóng đổ thì có.
    /// 2. Đường bao thô của V (`coarsePaper`, chỉ giảm chậm theo khoảng cách) là mức giấy khi không có bóng. Ô mịn 1/96:
    ///    điểm sáng thứ 95 % của V chia cho mức giấy ngoài bóng là tỷ lệ bóng của ô; mức giấy ngoài bóng là đường bao, còn
    ///    với ô trong bóng thì lấy từ các ô giấy ngoài bóng quanh bóng. Ô được tin là giấy khi sắc của nó khớp với giấy
    ///    ngoài bóng quanh đó (sau khi trừ độ lệch sắc mà bóng sâu chừng đó gây ra), không tối quá mức bù được, và nếu
    ///    tối thì phải phẳng như giấy và hoặc xuống dốc từ từ từ ô đã tin (như `color3`), hoặc thuộc một vùng tối rộng chạy
    ///    liền ra tới mép trang (bóng sâu mép sắc của tay, của giá đỡ). Ô không tin (ảnh, khối in, dấu, hình màu, vạch
    ///    đậm, mảng xám mép sắc nằm gọn trong trang) lấy tỷ lệ của các ô tin được quanh nó, nên ảnh nằm trong bóng được bù
    ///    như giấy quanh ảnh, ảnh ngoài bóng giữ nguyên. Mảng xám trơn, trung tính mà nhạt (không dưới `fineSlope` lần
    ///    giấy quanh nó) hay chạm mép trang thì không phân biệt được với bóng và sẽ được nâng sáng, như ở `color3`.
    /// 3. Tỷ lệ từng điểm: lưới ô làm mượt rồi nội suy song tuyến tính. Ở mép bóng (các ô quanh điểm chênh nhau nhiều)
    ///    tỷ lệ bám theo V đã đóng hình thái (nét chữ mảnh bị xóa, mép bóng giữ nguyên chỗ) nhưng không ra ngoài khoảng
    ///    thấp–cao của các ô quanh đó, nên mép bóng sắc hay mềm đều được bù tới từng điểm ảnh, không theo lưới ô.
    /// 4. Bóng ám màu: kênh c tối đi theo `1 − κc·(1 − tỷ lệ)`, κc đo trên các cặp ô trong và ngoài bóng của chính trang.
    ///
    /// Không có chỗ nào chọn một trong hai cách xử lý theo từng ô (như `plain` và loại giấy của `color3`): mọi trường đều
    /// liên tục, nên dù một ô bị đoán sai thì kết quả cũng chỉ lệch từ từ, không thành mảng có mép.
    ///
    /// `portraits` (`color5`): vùng ảnh chân dung, điểm ảnh, gốc trên trái. Ô mịn chạm vùng đó là ô không tin ở bước 2 (và
    /// không góp vào sắc giấy ngoài bóng hay κ), điểm trong vùng đó ở bước 3 chỉ lấy trường mượt. Rỗng là đúng `color4`.
    private static func removeShadows(_ pixels: UnsafeMutablePointer<UInt8>, width: Int, height: Int, protecting portraits: [CGRect] = []) -> Bool {
        let count = width * height, long = max(width, height)
        // Cửa sổ đóng hình thái trên ảnh nửa cỡ: nét tối hẹp hơn chừng 1/160 cạnh dài (nét chữ) bị xóa.
        let reach = vImagePixelCount(2 * max(long / 640, 1) + 1)
        let halfWidth = (width + 1) / 2, halfHeight = (height + 1) / 2
        // Ảnh nhỏ hơn cửa sổ thì không có gì để bỏ bóng.
        guard halfWidth > Int(reach), halfHeight > Int(reach) else { return true }
        var value = [UInt8](repeating: 0, count: count)
        for i in 0..<count {
            let p = pixels + i * 4
            value[i] = max(p[0], max(p[1], p[2]))
        }
        guard let grid = coarsePaper(value, width: width, height: height, slope: shadowEnvelopeSlope) else { return false }
        let (raised, columns, rows, cell) = grid
        let fineCell = max(long / 96, 6)
        let fineColumns = max(width / fineCell, 1), fineRows = max(height / fineCell, 1)
        let fineCount = fineColumns * fineRows
        var fineColumn = [Int](repeating: 0, count: width), coarseColumn = [Int](repeating: 0, count: width)
        for x in 0..<width {
            fineColumn[x] = min(x / fineCell, fineColumns - 1)
            coarseColumn[x] = min(x / cell, columns - 1)
        }
        // `color5`: ô mịn chạm vùng ảnh chân dung (`portraitRegions`) không bao giờ được tin là giấy, không góp vào sắc giấy
        // ngoài bóng hay hệ số màu của bóng, nên lấy tỷ lệ của các ô giấy quanh ảnh như mọi ô không tin. Không có vùng nào
        // (`color4`, hay không thấy mặt) thì mảng này toàn `false` và mọi bước dưới đây chạy đúng như cũ.
        let page = CGRect(x: 0, y: 0, width: width, height: height)
        let shielding = portraits.filter { [$0.minX, $0.minY, $0.maxX, $0.maxY].allSatisfy(\.isFinite) }.map { $0.intersection(page) }
            .filter { !$0.isNull && !$0.isEmpty }
        var guarded = [Bool](repeating: false, count: fineCount)
        for area in shielding {
            let left = fineColumn[min(Int(area.minX), width - 1)], right = fineColumn[min(max(Int(area.maxX.rounded(.up)) - 1, 0), width - 1)]
            let top = min(Int(area.minY) / fineCell, fineRows - 1), bottom = min(max(Int(area.maxY.rounded(.up)) - 1, 0) / fineCell, fineRows - 1)
            for r in top...max(bottom, top) { for c in left...max(right, left) { guarded[r * fineColumns + c] = true } }
        }
        var histograms = [Int32](repeating: 0, count: fineCount * 256)
        for y in 0..<height {
            let base = min(y / fineCell, fineRows - 1) * fineColumns
            for x in 0..<width { histograms[(base + fineColumn[x]) * 256 + Int(value[y * width + x])] += 1 }
        }
        var level = [Int](repeating: 0, count: fineCount)
        var flat = [Bool](repeating: false, count: fineCount)
        for f in 0..<fineCount {
            var total = 0
            for b in 0..<256 { total += Int(histograms[f * 256 + b]) }
            var seen = 0, found = 255
            for b in 0..<256 {
                seen += Int(histograms[f * 256 + b])
                if seen * 20 >= total * 19 {
                    found = b
                    break
                }
            }
            level[f] = found
            // Phẳng như giấy: ít nhất 60 % số điểm của ô không tối hơn mức của ô quá 20 % (giấy, hoa văn in; phần còn lại là chữ).
            var near = 0
            for b in ((found * 4 + 4) / 5)..<256 { near += Int(histograms[f * 256 + b]) }
            flat[f] = near * 5 >= total * 3
        }
        // Vài chỗ sáng hơn giấy (chói đèn trên mặt ép nhựa, nhãn trắng) không được làm mốc để kéo giấy quanh đó sáng theo:
        // đường bao không vượt mức mà một phần mười số ô mịn sáng nhất đạt tới.
        let ceiling = UInt8(level.sorted()[fineCount * 9 / 10])
        let coarse = raised.map { min($0, ceiling) }
        // Màu giấy của từng ô mịn (điểm trong 8 % dưới mức của ô) và màu giấy ngoài bóng của từng ô thô (điểm sát đường bao).
        var paperSum = [Int](repeating: 0, count: fineCount * 4)
        var litSum = [Int](repeating: 0, count: columns * rows * 4)
        var litCount = [Int](repeating: 0, count: columns * rows)
        let fineFloor = level.map { ($0 * 92 + 99) / 100 }
        let coarseFloor = coarse.map { (Int($0) * 19 + 19) / 20 }
        for y in 0..<height {
            let fineBase = min(y / fineCell, fineRows - 1) * fineColumns
            let coarseBase = min(y / cell, rows - 1) * columns
            for x in 0..<width {
                let i = y * width + x, v = Int(value[i])
                let f = fineBase + fineColumn[x], c = coarseBase + coarseColumn[x]
                let inFine = v >= fineFloor[f], inCoarse = v >= coarseFloor[c] && !guarded[f]
                guard inFine || inCoarse else { continue }
                let p = pixels + i * 4
                if inFine {
                    paperSum[f * 4] += Int(p[0])
                    paperSum[f * 4 + 1] += Int(p[1])
                    paperSum[f * 4 + 2] += Int(p[2])
                    paperSum[f * 4 + 3] += v
                }
                if inCoarse {
                    litSum[c * 4] += Int(p[0])
                    litSum[c * 4 + 1] += Int(p[1])
                    litSum[c * 4 + 2] += Int(p[2])
                    litSum[c * 4 + 3] += v
                    litCount[c] += 1
                }
            }
        }
        // Sắc giấy ngoài bóng = kênh / V trên thang 4096, đo ở ô thô có đủ điểm sát đường bao. Ô thô không có điểm nào như thế
        // (nằm trọn trong bóng, trong ảnh) lấy của ô bên cạnh.
        var lit = [Int](repeating: 4096, count: columns * rows * 3)
        var measured = [Bool](repeating: false, count: columns * rows)
        for c in 0..<(columns * rows) where litCount[c] * 10 >= cell * cell {
            for k in 0..<3 { lit[c * 3 + k] = litSum[c * 4 + k] * 4096 / max(litSum[c * 4 + 3], 1) }
            measured[c] = true
        }
        // Một loại giấy chiếm nhiều ô: sắc đo được mà chưa tới 5 % số ô đo được có sắc gần nó là vùng sáng của ảnh chân dung,
        // hình màu, không phải giấy. Bỏ đi để ô đó lấy màu giấy quanh nó.
        let candidates = (0..<(columns * rows)).filter { measured[$0] }
        for c in candidates {
            var alike = 0
            for other in candidates where (0..<3).allSatisfy({ abs(lit[c * 3 + $0] - lit[other * 3 + $0]) <= shadowSheetSlack }) { alike += 1 }
            if alike * 20 < candidates.count { measured[c] = false }
        }
        var filled = measured
        func copy(_ index: Int, from neighbour: Int) {
            guard !filled[index], filled[neighbour] else { return }
            for k in 0..<3 { lit[index * 3 + k] = lit[neighbour * 3 + k] }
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

        // Tâm của ô, điểm ảnh nửa cỡ và điểm ảnh, tính bằng nửa điểm ảnh để mọi tâm là số nguyên.
        let fineCentersX = (0..<fineColumns).map { (2 * $0 + 1) * fineCell }, fineCentersY = (0..<fineRows).map { (2 * $0 + 1) * fineCell }
        let envelope = bilinear(coarse, columns: columns, rows: rows, cell: cell, x: fineCentersX, y: fineCentersY)

        // Độ sâu bóng của từng ô mịn (1 − mức / đường bao, thang 4096) và sắc giấy của ô (kênh / V, thang 4096).
        var depth = [Int](repeating: 0, count: fineCount)
        var tone = [Int](repeating: 4096, count: fineCount * 3)
        for f in 0..<fineCount {
            depth[f] = min(max(4096 - level[f] * 4096 / max(Int(envelope[f]), 1), 0), 4095)
            for k in 0..<3 { tone[f * 3 + k] = paperSum[f * 4 + k] * 4096 / max(paperSum[f * 4 + 3], 1) }
        }
        // Hệ số màu của bóng (kênh c tối đi nhanh gấp κc lần kênh sáng nhất), đo trên từng cặp ô cách nhau hai ô mà một ô
        // nằm sâu trong bóng hơn ô kia ít nhất 6 %: hai ô gần nhau có cùng hoa văn nên chênh sắc giữa chúng là do bóng,
        // không lẫn với chênh sắc giữa vùng hoa văn dày và thưa. Cặp có hệ số ngoài khoảng một bóng đổ gây ra được (da người,
        // mực dấu, hình màu cạnh giấy) bị bỏ; trang không đủ cặp thì coi bóng không ám màu.
        var kappa = [4096, 4096, 4096]
        var samples: [[Int]] = [[], [], []]
        func measure(_ i: Int, _ j: Int) {
            guard !guarded[i], !guarded[j], level[i] * 100 >= Int(envelope[i]) * shadowReach, level[j] * 100 >= Int(envelope[j]) * shadowReach,
                  abs(depth[i] - depth[j]) >= 246 else { return }
            var own = [0, 0, 0]
            for k in 0..<3 {
                // Mức của kênh k so với đường bao ở hai ô; theo mô hình là màu giấy nhân với 1 − κ·độ sâu.
                let a = tone[i * 3 + k] * (4096 - depth[i]) / 4096, b = tone[j * 3 + k] * (4096 - depth[j]) / 4096
                let below = a * depth[j] - b * depth[i]
                guard below != 0 else { return }
                own[k] = (a - b) * 4096 * 4096 / below
            }
            guard own.allSatisfy({ shadowKappaRange.contains($0) }) else { return }
            for k in 0..<3 { samples[k].append(own[k]) }
        }
        for r in 0..<fineRows {
            for c in 0..<fineColumns {
                if c + 2 < fineColumns { measure(r * fineColumns + c, r * fineColumns + c + 2) }
                if r + 2 < fineRows { measure(r * fineColumns + c, (r + 2) * fineColumns + c) }
            }
        }
        if samples[0].count >= max(fineCount / 200, 12) {
            for k in 0..<3 { kappa[k] = min(max(samples[k].sorted()[samples[k].count / 2], 2458), 7782) }
        }
        // Ô là giấy (ngoài bóng hay trong bóng) khi sắc của nó khớp với sắc mong đợi của giấy ngoài bóng dưới bóng sâu chừng
        // đó, và ô không tối quá mức bù được. Giấy để so là của ô thô chứa nó; không khớp thì thử loại giấy mà ô bên cạnh đã
        // khớp (trang có hai loại giấy: phần bìa đỏ nằm trong bóng sát trang trắng nối liền với phần bìa đỏ ngoài bóng).
        // Cái giữ ảnh chân dung, dấu và hình màu khỏi bị coi là bóng là sắc và vân của chúng, còn khối đen thì tối quá mức bù.
        var paper = [Int](repeating: -1, count: fineCount)
        func matches(_ f: Int, _ sheet: Int) -> Bool {
            let slope = depth[f] * 4096 / (4096 - depth[f])
            let slack = shadowTintSlack + shadowTintSlope * slope / 4096
            return (0..<3).allSatisfy { k in
                // Sắc ngoài bóng × (1 − (κ − 1)·độ sâu/(1 − độ sâu)).
                let expected = lit[sheet * 3 + k] - lit[sheet * 3 + k] * ((kappa[k] - 4096) * slope / 4096) / 4096
                return abs(tone[f * 3 + k] - expected) <= slack
            }
        }
        let shaded = (0..<fineCount).map { level[$0] * 10 < Int(envelope[$0]) * 9 }
        // Ô tối hơn đường bao quá 10 % chỉ là bóng khi nó phẳng như giấy. Tóc, áo, ảnh có vân thì trải rộng từ tối tới sáng;
        // ô có mép bóng mềm đi qua cũng thế, nhưng nó nằm giữa các ô tin được ở hai bên nên vẫn được lấp đúng.
        let reachable = (0..<fineCount).map { level[$0] * 100 >= Int(envelope[$0]) * shadowReach && (!shaded[$0] || flat[$0]) && !guarded[$0] }
        for r in 0..<fineRows {
            for c in 0..<fineColumns {
                let f = r * fineColumns + c
                let anchor = min((r * fineCell + fineCell / 2) / cell, rows - 1) * columns + min((c * fineCell + fineCell / 2) / cell, columns - 1)
                if reachable[f], matches(f, anchor) { paper[f] = anchor }
            }
        }
        func adopt(_ index: Int, from neighbour: Int) {
            guard paper[index] < 0, reachable[index], paper[neighbour] >= 0, matches(index, paper[neighbour]) else { return }
            paper[index] = paper[neighbour]
        }
        for _ in 0..<2 {
            for r in 0..<fineRows {
                for c in 0..<fineColumns {
                    if c > 0 { adopt(r * fineColumns + c, from: r * fineColumns + c - 1) }
                    if r > 0 { adopt(r * fineColumns + c, from: (r - 1) * fineColumns + c) }
                }
            }
            for r in stride(from: fineRows - 1, through: 0, by: -1) {
                for c in stride(from: fineColumns - 1, through: 0, by: -1) {
                    if c < fineColumns - 1 { adopt(r * fineColumns + c, from: r * fineColumns + c + 1) }
                    if r < fineRows - 1 { adopt(r * fineColumns + c, from: (r + 1) * fineColumns + c) }
                }
            }
        }
        // Ô sáng gần bằng đường bao và khớp sắc là giấy ngoài bóng: tin ngay. Ô tối hơn (trong bóng) được tin theo hai đường:
        // xuống dốc từ từ từ một ô đã tin, không thấp hơn `fineSlope` lần ô đó, như `color3` (bóng mép mềm, bóng nông);
        // hoặc tối đột ngột nhưng nằm giữa một vùng tối rộng ít nhất 5×5 ô và vùng tối đó chạy liền ra tới mép trang (bóng
        // sâu mép sắc). Bóng mép sắc là bóng của vật nằm sát mặt giấy (bàn tay giữ giấy, chân giá đỡ), mà vật đó phải từ ngoài
        // trang đi vào; mảng xám trơn mép sắc nằm gọn trong trang (áo trong ảnh chân dung, ô nền xám của bảng) và vạch xám
        // hẹp (nét chữ to bị nhạt, đường kẻ dày) không phải bóng và giữ nguyên.
        let dim = (0..<fineCount).map { paper[$0] >= 0 && shaded[$0] }
        var trusted = (0..<fineCount).map { paper[$0] >= 0 && !shaded[$0] }
        var entering = [Bool](repeating: false, count: fineCount)
        var frontier: [Int] = []
        for r in 0..<fineRows {
            for c in 0..<fineColumns where (r == 0 || c == 0 || r == fineRows - 1 || c == fineColumns - 1) && dim[r * fineColumns + c] {
                entering[r * fineColumns + c] = true
                frontier.append(r * fineColumns + c)
            }
        }
        while let f = frontier.popLast() {
            let r = f / fineColumns, c = f % fineColumns
            for (dr, dc) in [(0, 1), (1, 0), (0, -1), (-1, 0)] where r + dr >= 0 && r + dr < fineRows && c + dc >= 0 && c + dc < fineColumns {
                let next = (r + dr) * fineColumns + c + dc
                guard dim[next], !entering[next] else { continue }
                entering[next] = true
                frontier.append(next)
            }
        }
        for r in 0..<fineRows {
            for c in 0..<fineColumns where entering[r * fineColumns + c] {
                var wide = true
                check: for dr in -2...2 where r + dr >= 0 && r + dr < fineRows {
                    for dc in -2...2 where c + dc >= 0 && c + dc < fineColumns && !dim[(r + dr) * fineColumns + c + dc] {
                        wide = false
                        break check
                    }
                }
                if wide { trusted[r * fineColumns + c] = true }
            }
        }
        func spread(_ index: Int, from neighbour: Int) {
            guard !trusted[index], dim[index], trusted[neighbour], Double(level[index]) >= fineSlope * Double(level[neighbour]) else { return }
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
        // Bóng phủ nhiều ô liền nhau. Ô "trong bóng" mà quanh nó chưa tới nửa số ô là giấy (mảng xám lẻ ở mép tóc, giữa hình
        // màu) thì không tin.
        let accepted = paper.map { $0 >= 0 }
        for r in 0..<fineRows {
            for c in 0..<fineColumns where dim[r * fineColumns + c] && trusted[r * fineColumns + c] {
                var around = 0
                for dr in -1...1 where r + dr >= 0 && r + dr < fineRows {
                    for dc in -1...1 where (dr != 0 || dc != 0) && c + dc >= 0 && c + dc < fineColumns && accepted[(r + dr) * fineColumns + c + dc] { around += 1 }
                }
                if around < 4 { trusted[r * fineColumns + c] = false }
            }
        }
        // Lấp các ô chưa có giá trị bằng trung bình các ô đã biết quanh nó, lan dần từ ngoài vào. Lan như thế để lại gờ chéo
        // giữa vùng lấp, nên sau đó vài lượt lấy trung bình tám ô quanh (ô có sẵn giá trị đứng yên) làm phẳng lại.
        func lend(_ grid: inout [UInt8], from fixed: [Bool]) {
            var known = fixed
            var pending = (0..<fineCount).filter { !known[$0] }
            while !pending.isEmpty {
                var found: [(index: Int, value: UInt8)] = []
                var rest: [Int] = []
                for f in pending {
                    let r = f / fineColumns, c = f % fineColumns
                    var sum = 0, n = 0
                    for dr in -1...1 where r + dr >= 0 && r + dr < fineRows {
                        for dc in -1...1 where c + dc >= 0 && c + dc < fineColumns && known[(r + dr) * fineColumns + c + dc] {
                            sum += Int(grid[(r + dr) * fineColumns + c + dc])
                            n += 1
                        }
                    }
                    if n > 0 { found.append((f, UInt8((sum + n / 2) / n))) } else { rest.append(f) }
                }
                // Không còn ô nào biết để lan (cả trang không có ô nào có sẵn giá trị): phần còn lại giữ nguyên.
                guard !found.isEmpty else { break }
                for item in found {
                    grid[item.index] = item.value
                    known[item.index] = true
                }
                pending = rest
            }
            let lent = (0..<fineCount).filter { !fixed[$0] && known[$0] }
            for _ in 0..<8 {
                for f in lent + lent.reversed() {
                    let r = f / fineColumns, c = f % fineColumns
                    var sum = 0, n = 0
                    for dr in -1...1 where r + dr >= 0 && r + dr < fineRows {
                        for dc in -1...1 where (dr != 0 || dc != 0) && c + dc >= 0 && c + dc < fineColumns {
                            sum += Int(grid[(r + dr) * fineColumns + c + dc])
                            n += 1
                        }
                    }
                    grid[f] = UInt8((sum + n / 2) / max(n, 1))
                }
            }
        }
        // Đường bao thô giảm dần theo khoảng cách, nên giữa một bóng rộng nó thấp hơn giấy ngoài bóng vài phần trăm và bóng
        // chỉ được bù tới mức thấp đó. Mức giấy ngoài bóng của ô trong bóng lấy lại từ các ô giấy ngoài bóng quanh bóng.
        var open = envelope
        lend(&open, from: (0..<fineCount).map { trusted[$0] && !shaded[$0] })
        // Tỷ lệ của ô tin được trên thang 255; ô chưa tin (ảnh, khối in, dấu) lấy của các ô tin được quanh nó.
        var ratio = [UInt8](repeating: 255, count: fineCount)
        for f in 0..<fineCount where trusted[f] {
            let unshaded = max(Int(open[f]), 1)
            ratio[f] = UInt8(min(max((level[f] * 255 + unshaded / 2) / unshaded, shadowFloor), 255))
        }
        lend(&ratio, from: trusted)
        // Lưới mượt, và khoảng thấp–cao của các ô trong vòng hai ô quanh mỗi ô (mức của ô là điểm sáng thứ 95 %, nên ô có
        // mép bóng đi qua mang mức ngoài bóng: phải nhìn rộng mới phủ tới điểm tối xa nhất của ô đó). Cả hai lại được làm
        // mượt, để chỗ tỷ lệ bị chặn bởi khoảng này (khối tối không phải bóng nằm cạnh bóng) cũng đổi từ từ, không theo hình ô.
        func window(_ grid: [UInt8], radius: Int, start: Int, _ combine: (Int, Int) -> Int, _ finish: (Int) -> Int = { $0 }) -> [UInt8] {
            var out = [UInt8](repeating: 0, count: fineCount)
            for r in 0..<fineRows {
                for c in 0..<fineColumns {
                    var result = start
                    for dr in -radius...radius {
                        let rr = min(max(r + dr, 0), fineRows - 1)
                        for dc in -radius...radius { result = combine(result, Int(grid[rr * fineColumns + min(max(c + dc, 0), fineColumns - 1)])) }
                    }
                    out[r * fineColumns + c] = UInt8(finish(result))
                }
            }
            return out
        }
        func blurred(_ grid: [UInt8]) -> [UInt8] { window(grid, radius: 1, start: 0, +) { ($0 + 4) / 9 } }
        let smooth = blurred(ratio)
        let low = blurred(window(ratio, radius: 2, start: 255) { min($0, $1) }), high = blurred(window(ratio, radius: 2, start: 0) { max($0, $1) })

        // Ảnh nửa cỡ của V (lấy điểm sáng nhất mỗi 2×2), đóng hình thái: nét tối hẹp hơn cửa sổ biến mất, mép bóng đứng yên.
        var half = [UInt8](repeating: 0, count: halfWidth * halfHeight)
        for y in 0..<halfHeight {
            let y0 = 2 * y, y1 = min(2 * y + 1, height - 1)
            for x in 0..<halfWidth {
                let x0 = 2 * x, x1 = min(2 * x + 1, width - 1)
                half[y * halfWidth + x] = max(max(value[y0 * width + x0], value[y0 * width + x1]), max(value[y1 * width + x0], value[y1 * width + x1]))
            }
        }
        var scratch = [UInt8](repeating: 0, count: half.count)
        func morph(_ source: inout [UInt8], _ target: inout [UInt8], _ filter: (UnsafePointer<vImage_Buffer>, UnsafePointer<vImage_Buffer>) -> vImage_Error) -> Bool {
            source.withUnsafeMutableBytes { input in
                target.withUnsafeMutableBytes { output in
                    var a = vImage_Buffer(data: input.baseAddress, height: vImagePixelCount(halfHeight), width: vImagePixelCount(halfWidth), rowBytes: halfWidth)
                    var b = vImage_Buffer(data: output.baseAddress, height: vImagePixelCount(halfHeight), width: vImagePixelCount(halfWidth), rowBytes: halfWidth)
                    return filter(&a, &b) == kvImageNoError
                }
            }
        }
        guard morph(&half, &scratch, { vImageMax_Planar8($0, $1, nil, 0, 0, reach, reach, vImage_Flags(kvImageNoFlags)) }),
              morph(&scratch, &half, { vImageMin_Planar8($0, $1, nil, 0, 0, reach, reach, vImage_Flags(kvImageNoFlags)) }),
              morph(&half, &scratch, { vImageTentConvolve_Planar8($0, $1, nil, 0, 0, 3, 3, 0, vImage_Flags(kvImageEdgeExtend)) }) else { return false }
        let closed = scratch
        // Trong vùng ảnh chân dung tỷ lệ chỉ lấy trường mượt (tức tỷ lệ của giấy quanh ảnh), không bám theo V đã đóng hình
        // thái: tóc, áo sẫm tối hơn hẳn giấy nên bám theo sẽ kéo chúng lên tới mức thấp nhất của các ô quanh đó. Ảnh nằm
        // ngoài bóng thì trường mượt ở đó là 255 và ảnh giữ nguyên; mép bóng đi qua ảnh chỉ được bù mượt, không sắc.
        var shielded = [Bool](repeating: false, count: half.count)
        for area in shielding {
            let left = min(Int(area.minX) / 2, halfWidth - 1), right = min(max(Int(area.maxX.rounded(.up)) - 1, 0) / 2, halfWidth - 1)
            let top = min(Int(area.minY) / 2, halfHeight - 1), bottom = min(max(Int(area.maxY.rounded(.up)) - 1, 0) / 2, halfHeight - 1)
            for y in top...max(bottom, top) { for x in left...max(right, left) { shielded[y * halfWidth + x] = true } }
        }

        let halfCentersX = (0..<halfWidth).map { 4 * $0 + 2 }, halfCentersY = (0..<halfHeight).map { 4 * $0 + 2 }
        let envelopeHalf = bilinear(coarse, columns: columns, rows: rows, cell: cell, x: halfCentersX, y: halfCentersY)
        let smoothHalf = bilinear(smooth, columns: fineColumns, rows: fineRows, cell: fineCell, x: halfCentersX, y: halfCentersY)
        let lowHalf = bilinear(low, columns: fineColumns, rows: fineRows, cell: fineCell, x: halfCentersX, y: halfCentersY)
        let highHalf = bilinear(high, columns: fineColumns, rows: fineRows, cell: fineCell, x: halfCentersX, y: halfCentersY)
        var ratioHalf = [UInt8](repeating: 255, count: half.count)
        for i in 0..<half.count {
            let around = Int(smoothHalf[i])
            let lowest = min(Int(lowHalf[i]), around), highest = max(Int(highHalf[i]), around)
            var r = around
            if highest - lowest > shadowBand.closed, !shielded[i] {
                let w = min((highest - lowest - shadowBand.closed) * 256 / (shadowBand.open - shadowBand.closed), 256)
                let own = min(Int(closed[i]) * 255 / max(Int(envelopeHalf[i]), 1), 255)
                r = min(max(own, around - (((around - lowest) * w) >> 8)), around + (((highest - around) * w) >> 8))
            }
            ratioHalf[i] = UInt8(max(r, shadowFloor))
        }

        // Hệ số từng kênh theo tỷ lệ (thang 256): kênh c tối đi theo 1 − κc·(1 − tỷ lệ); độ lệch so với kênh sáng nhất
        // bị giới hạn trong 2/3…3/2 để một κ đo sai không đổi màu trang.
        var table = [UInt16](repeating: 256, count: 256 * 3)
        for r in shadowFloor..<255 {
            let plain = 256 * 255 / r
            let d = 4096 - r * 4096 / 255
            for k in 0..<3 {
                let own = 256 * 4096 / max(4096 - kappa[k] * d / 4096, 1)
                table[r * 3 + k] = UInt16(min(max(own, plain * 2 / 3), plain * 3 / 2))
            }
        }
        for r in 0..<shadowFloor { for k in 0..<3 { table[r * 3 + k] = table[shadowFloor * 3 + k] } }
        ratioHalf.withUnsafeBufferPointer { ratioHalf in
            table.withUnsafeBufferPointer { table in
                let pixels = UnsafeMutablePointer(mutating: pixels)
                DispatchQueue.concurrentPerform(iterations: height) { y in
                    // Nội suy song tuyến tính 2× từ nửa cỡ: trọng số 3/4 cho điểm gần, 1/4 cho điểm xa.
                    let near = y / 2, far = min(max(y % 2 == 0 ? near - 1 : near + 1, 0), halfHeight - 1)
                    for x in 0..<width {
                        let nearX = x / 2, farX = min(max(x % 2 == 0 ? nearX - 1 : nearX + 1, 0), halfWidth - 1)
                        let r = (9 * Int(ratioHalf[near * halfWidth + nearX]) + 3 * Int(ratioHalf[near * halfWidth + farX])
                            + 3 * Int(ratioHalf[far * halfWidth + nearX]) + Int(ratioHalf[far * halfWidth + farX]) + 8) >> 4
                        guard r < 255 else { continue }
                        let p = pixels + (y * width + x) * 4
                        var red = (Int(p[0]) * Int(table[r * 3]) + 128) >> 8
                        var green = (Int(p[1]) * Int(table[r * 3 + 1]) + 128) >> 8
                        var blue = (Int(p[2]) * Int(table[r * 3 + 2]) + 128) >> 8
                        // Kênh sáng nhất chạm trần thì thu cả ba kênh theo cùng tỷ lệ để không lệch sắc.
                        let peak = max(red, green, blue)
                        if peak > 255 {
                            red = red * 255 / peak
                            green = green * 255 / peak
                            blue = blue * 255 / peak
                        }
                        p[0] = UInt8(red)
                        p[1] = UInt8(green)
                        p[2] = UInt8(blue)
                    }
                }
            }
        }
        return true
    }

    /// Vùng ảnh chân dung in trên trang (điểm ảnh, gốc trên trái) cho `color5`: khung mặt Vision thấy, nới ra tới mép ảnh in.
    /// Không thấy mặt thì rỗng, và `color5` ra đúng như `color4`.
    static func portraitRegions(in image: CGImage) -> [CGRect] {
        let width = CGFloat(image.width), height = CGFloat(image.height)
        let page = CGRect(x: 0, y: 0, width: width, height: height)
        return ScanOrientation.portraitFaces(image).compactMap { face in
            let box = face.boundingBox
            let rect = CGRect(x: box.minX * width, y: (1 - box.maxY) * height, width: box.width * width, height: box.height * height)
            let quarter = face.roll.flatMap { ScanOrientation.quarter(of: CGFloat($0.doubleValue)) }
            let area = portrait(around: rect, quarter: quarter).intersection(page)
            return area.isNull || area.isEmpty ? nil : area
        }
    }

    /// Ảnh chân dung quanh khung mặt, theo bội số cạnh khung mặt: lên trên (tóc, nền ảnh trên đầu), xuống dưới (cổ, vai,
    /// áo tới mép dưới ảnh), sang mỗi bên. Đo trên mặt trước căn cước thật (9 ảnh khác nhau, cả mẫu 2021 và 2024, 10/11/2026):
    /// khung mặt của Vision vuông, đi từ trán tới cằm, rộng bằng 0,55…0,75 bề ngang ảnh in. Mép ảnh in cách khung mặt tới
    /// 1,02 khung lên trên, 0,68 khung xuống dưới và 0,41 khung mỗi bên (cả ba ở cùng ảnh có mặt nhỏ nhất; các ảnh khác chỉ
    /// tới 0,81, 0,58 và 0,33). Số dưới đây nới thêm chừng 0,1 khung để khung mặt lệch hay đầu nghiêng vẫn phủ hết tóc và
    /// vai áo. Nới thừa ra giấy quanh ảnh thì vô hại khi ở đó không có bóng (ô giấy đó lấy tỷ lệ của giấy kế bên), nhưng mép
    /// bóng đi qua phần nới chỉ được bù mượt, nên không nới rộng hơn mức cần.
    static let portraitReach = (above: 1.15, below: 0.8, side: 0.5)

    /// `quarter`: hướng của mặt như `ScanOrientation.quarter(of:)` (0 đứng thẳng, 1 nghiêng 90° ngược kim đồng hồ nên đỉnh
    /// đầu ở bên trái, 2 lộn ngược, 3 đỉnh đầu ở bên phải); nil là không rõ, khi đó nới theo mức lớn nhất về mọi phía.
    static func portrait(around face: CGRect, quarter: Int?) -> CGRect {
        let reach = portraitReach
        guard let quarter else {
            let most = max(reach.above, reach.below) * max(face.width, face.height)
            return face.insetBy(dx: -most, dy: -most)
        }
        // Cạnh khung theo chiều đầu–cằm và theo chiều ngang mặt; ảnh quay thì hai cạnh đổi chỗ.
        let along = quarter % 2 == 0 ? face.height : face.width, across = quarter % 2 == 0 ? face.width : face.height
        let up = reach.above * along, down = reach.below * along, side = reach.side * across
        switch quarter {
        case 0: return CGRect(x: face.minX - side, y: face.minY - up, width: face.width + 2 * side, height: face.height + up + down)
        case 1: return CGRect(x: face.minX - up, y: face.minY - side, width: face.width + up + down, height: face.height + 2 * side)
        case 2: return CGRect(x: face.minX - side, y: face.minY - down, width: face.width + 2 * side, height: face.height + up + down)
        default: return CGRect(x: face.minX - down, y: face.minY - side, width: face.width + up + down, height: face.height + 2 * side)
        }
    }

    /// Nội suy song tuyến tính một lưới ô (giá trị đặt ở tâm ô, ô rộng `cell` điểm ảnh) ra các điểm có tâm `x`, `y`
    /// tính bằng nửa điểm ảnh. Số nguyên, không phụ thuộc bộ lọc của hệ thống.
    private static func bilinear(_ grid: [UInt8], columns: Int, rows: Int, cell: Int, x: [Int], y: [Int]) -> [UInt8] {
        func weights(_ centers: [Int], _ limit: Int) -> [(index: Int, fraction: Int)] {
            centers.map { center in
                let index = min(max((center - cell) / (2 * cell), 0), max(limit - 2, 0))
                return (index, min(max((center - cell - 2 * cell * index) * 256 / (2 * cell), 0), 256))
            }
        }
        let across = weights(x, columns), down = weights(y, rows)
        var out = [UInt8](repeating: 0, count: x.count * y.count)
        for (row, v) in down.enumerated() {
            let top = v.index * columns, bottom = min(v.index + 1, rows - 1) * columns
            for (column, h) in across.enumerated() {
                let left = h.index, right = min(h.index + 1, columns - 1)
                let upper = Int(grid[top + left]) * (256 - h.fraction) + Int(grid[top + right]) * h.fraction
                let lower = Int(grid[bottom + left]) * (256 - h.fraction) + Int(grid[bottom + right]) * h.fraction
                out[row * x.count + column] = UInt8((upper * (256 - v.fraction) + lower * v.fraction + 32768) >> 16)
            }
        }
        return out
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
