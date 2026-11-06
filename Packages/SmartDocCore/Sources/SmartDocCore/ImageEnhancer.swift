import Accelerate
import CoreGraphics
import Foundation
import ImageIO
import UniformTypeIdentifiers

/// Lựa chọn làm rõ của một trang. Ghi tên công thức để bản cập nhật sau không đổi hình của lô đã làm.
public enum PageEnhancement: String, Codable, Sendable {
    case color1
}

/// Đường cong độ sáng tính từ chính trang đó. Nền giấy giữ nguyên độ sáng, chỉ phần tối hơn nền được kéo đậm,
/// và dốc bị giới hạn nên trang đã đủ tương phản gần như không đổi.
struct ToneCurve: Equatable {
    let table: [UInt8]
    let top: UInt8

    init(histogram: [Int]) {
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
        let paper = min(max(percentile(0.6), low + 30), high)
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
    public static func enhance(_ image: CGImage) -> CGImage? {
        let width = image.width, height = image.height
        guard width > 0, height > 0, let space = CGColorSpace(name: CGColorSpace.sRGB),
              let ctx = CGContext(data: nil, width: width, height: height, bitsPerComponent: 8, bytesPerRow: width * 4,
                                  space: space, bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue),
              let raw = ctx.data else { return nil }
        ctx.draw(image, in: CGRect(x: 0, y: 0, width: width, height: height))
        let pixels = raw.bindMemory(to: UInt8.self, capacity: width * height * 4)
        let count = width * height

        var luma = [UInt8](repeating: 0, count: count)
        for i in 0..<count {
            let p = pixels + i * 4
            // Rec. 709 trên giá trị đã gamma.
            luma[i] = UInt8(min((54 * Int(p[0]) + 183 * Int(p[1]) + 19 * Int(p[2]) + 128) >> 8, 255))
        }
        guard let gain = lightGain(luma, width: width, height: height) else { return nil }

        var level = [UInt8](repeating: 0, count: count)
        var histogram = [Int](repeating: 0, count: 256)
        for i in 0..<count {
            let value = UInt8(min((Int(luma[i]) * (256 + Int(gain[i]))) >> 8, 255))
            level[i] = value
            histogram[Int(value)] += 1
        }
        let curve = ToneCurve(histogram: histogram)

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
                    let pixels = UnsafeMutablePointer(mutating: pixels)
                    DispatchQueue.concurrentPerform(iterations: height) { row in
                        for x in 0..<width {
                            let i = row * width + x
                            let p = pixels + i * 4
                            let y = Int(before[i]), target = Int(after[i])
                            let boost = ((256 + Int(gain[i])) * saturation) >> 8
                            var dr = ((Int(p[0]) - y) * boost) >> 8
                            var dg = ((Int(p[1]) - y) * boost) >> 8
                            var db = ((Int(p[2]) - y) * boost) >> 8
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

    /// Hệ số bù sáng theo vùng, phần lẻ trên thang 256: 0 là giữ nguyên, tối đa 1,3 lần. Chỉ làm sáng, không làm tối.
    /// Lấy mức giấy của từng ô rồi làm mượt mạnh, nên chỉ theo được bóng đổ rộng, không theo từng chữ hay ảnh chân dung.
    private static func lightGain(_ luma: [UInt8], width: Int, height: Int) -> [UInt8]? {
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
        // Mức của chính tờ giấy, không phải vùng trắng nhất: lấy theo vùng trắng sẽ nâng cả trang và làm nhạt nền hồng.
        let reference = Int(smooth.sorted()[smooth.count * 3 / 4])
        var grid = smooth.map { value -> UInt8 in
            let local = max(Int(value), 1)
            return UInt8(min(max((reference - local) * 256 / local, 0), 77))
        }
        var result = [UInt8](repeating: 0, count: width * height)
        let scaled: vImage_Error = grid.withUnsafeMutableBytes { source in
            result.withUnsafeMutableBytes { target in
                var input = buffer(source)
                var output = vImage_Buffer(data: target.baseAddress, height: vImagePixelCount(height),
                                           width: vImagePixelCount(width), rowBytes: width)
                return vImageScale_Planar8(&input, &output, nil, vImage_Flags(kvImageEdgeExtend))
            }
        }
        return scaled == kvImageNoError ? result : nil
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
    static func embeddable(_ image: CGImage) -> CGImage? {
        guard let data = enhance(image).flatMap(jpegData), let provider = CGDataProvider(data: data as CFData) else { return nil }
        return CGImage(jpegDataProviderSource: provider, decode: nil, shouldInterpolate: true, intent: .defaultIntent)
    }

    /// Dựng trang PDF, hoặc riêng vùng `frame`, ở đúng độ phân giải ảnh gốc.
    static func raster(_ page: CGPDFPage, showing frame: CGRect? = nil) -> CGImage? {
        let megapixels = BatchValidator.largestImage(page)
        let content = PDFContentInspector.facts(page)
        let size = frame.map { ImageTools.displaySize(of: $0, on: page) } ?? ImageTools.displaySize(page)
        guard size.width > 0, size.height > 0, megapixels > 0, content.imageArea > 0 else { return nil }
        // Tính theo diện tích ảnh trên trang, vì ảnh có thể không phủ hết trang.
        let pixelsPerPoint = (megapixels * 1_000_000 / content.imageArea).squareRoot()
        return ImageTools.render(page: page, maxEdge: min(max(size.width, size.height) * CGFloat(pixelsPerPoint), 8192), showing: frame)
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
                                imageBox: boxes.count == 1 ? boxes[0] : nil,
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
    public static let layoutVersion = 2
    /// Trần bộ nhớ của bước dựng thử: đủ cho khổ A1 ở hai điểm ảnh mỗi point. Lớn hơn thì giữ nguyên trang.
    static let maximumCheckPixels = 16_000_000.0

    /// Khung ảnh trên trang. nil nghĩa là giữ nguyên cả trang.
    public static func frame(of page: CGPDFPage) -> CGRect? {
        let facts = PDFContentInspector.facts(page)
        // Trang có lớp chữ thì không cắt, kể cả chữ ẩn. Vẽ gì khác ngoài nền trắng, hay ảnh có mặt nạ, vùng cắt lạ
        // thì phần bị bỏ có thể là nội dung, nên giữ nguyên trang.
        guard facts.check == .allowed(hiddenText: false), facts.imageCount == 1, let image = facts.imageBox,
              !facts.paintBeforeImage, !facts.imageIsMaskedOrClipped else { return nil }
        let box = page.getBoxRect(.mediaBox)
        guard box.insetBy(dx: -1, dy: -1).contains(image) else { return nil }
        // Ảnh gần kín trang thì không có gì để canh.
        guard (image.width * image.height) / (box.width * box.height) < 0.97 else { return nil }
        return marginIsWhite(of: page, outside: image) ? image : nil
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
