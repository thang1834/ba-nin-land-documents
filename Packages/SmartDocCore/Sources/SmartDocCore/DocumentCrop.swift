import CoreGraphics
import CoreImage
import Foundation
import Vision

/// Tứ giác trên ảnh, tọa độ 0...1, gốc ở góc dưới bên trái như Vision.
public struct CropQuad: Equatable, Sendable {
    public var topLeft: CGPoint
    public var topRight: CGPoint
    public var bottomRight: CGPoint
    public var bottomLeft: CGPoint

    public init(topLeft: CGPoint, topRight: CGPoint, bottomRight: CGPoint, bottomLeft: CGPoint) {
        self.topLeft = topLeft
        self.topRight = topRight
        self.bottomRight = bottomRight
        self.bottomLeft = bottomLeft
    }

    public init(_ observation: VNRectangleObservation) {
        self.init(topLeft: observation.topLeft, topRight: observation.topRight,
                  bottomRight: observation.bottomRight, bottomLeft: observation.bottomLeft)
    }

    /// Khung lùi vào mỗi cạnh một khoảng `inset`.
    public static func inset(_ inset: CGFloat) -> CropQuad {
        CropQuad(topLeft: CGPoint(x: inset, y: 1 - inset), topRight: CGPoint(x: 1 - inset, y: 1 - inset),
                 bottomRight: CGPoint(x: 1 - inset, y: inset), bottomLeft: CGPoint(x: inset, y: inset))
    }

    public var corners: [CGPoint] { [topLeft, topRight, bottomRight, bottomLeft] }

    public var area: CGFloat {
        var sum: CGFloat = 0
        for i in 0..<4 {
            let a = corners[i], b = corners[(i + 1) % 4]
            sum += a.x * b.y - b.x * a.y
        }
        return abs(sum) / 2
    }

    var center: CGPoint {
        CGPoint(x: corners.map(\.x).reduce(0, +) / 4, y: corners.map(\.y).reduce(0, +) / 4)
    }

    public var isConvex: Bool {
        var sign: CGFloat = 0
        for i in 0..<4 {
            let a = corners[i], b = corners[(i + 1) % 4], c = corners[(i + 2) % 4]
            let cross = (b.x - a.x) * (c.y - b.y) - (b.y - a.y) * (c.x - b.x)
            guard cross != 0 else { return false }
            if sign == 0 { sign = cross } else if (sign > 0) != (cross > 0) { return false }
        }
        return true
    }

    /// Người dùng chỉnh tay được phép chạm mép khung, nhưng phải còn là một tứ giác có diện tích.
    public var isUsable: Bool { area >= 0.005 && isConvex }

    /// Nới ra khỏi tâm, tính theo phần của khoảng cách tới tâm. Giữ trong khung ảnh.
    public func expanded(by amount: CGFloat) -> CropQuad {
        let c = center
        func grow(_ p: CGPoint) -> CGPoint {
            CGPoint(x: min(max(p.x + (p.x - c.x) * amount, 0), 1), y: min(max(p.y + (p.y - c.y) * amount, 0), 1))
        }
        return CropQuad(topLeft: grow(topLeft), topRight: grow(topRight), bottomRight: grow(bottomRight), bottomLeft: grow(bottomLeft))
    }

    func contains(_ point: CGPoint) -> Bool {
        var sign: CGFloat = 0
        for i in 0..<4 {
            let a = corners[i], b = corners[(i + 1) % 4]
            let cross = (b.x - a.x) * (point.y - a.y) - (b.y - a.y) * (point.x - a.x)
            if cross == 0 { continue }
            if sign == 0 { sign = cross } else if (sign > 0) != (cross > 0) { return false }
        }
        return true
    }

    /// Cùng tứ giác nhìn trên ảnh đã xoay theo chiều kim đồng hồ. Tên góc đổi theo để vẫn đúng trên ảnh mới.
    public func rotated(clockwise degrees: Int) -> CropQuad {
        var quad = self
        for _ in 0..<(((degrees % 360 + 360) % 360) / 90) {
            func turn(_ p: CGPoint) -> CGPoint { CGPoint(x: p.y, y: 1 - p.x) }
            quad = CropQuad(topLeft: turn(quad.bottomLeft), topRight: turn(quad.topLeft),
                            bottomRight: turn(quad.topRight), bottomLeft: turn(quad.bottomRight))
        }
        return quad
    }
}

/// Lý do giữ toàn ảnh thay vì cắt.
public enum CropKeepReason: String, Equatable, Sendable {
    case off, noEdges, touchesFrame, ambiguous, irregular, weakEdges, fillsFrame

    public var message: String {
        switch self {
        case .off: return "Giữ toàn ảnh vì Cắt theo giấy đang tắt."
        case .noEdges: return "Giữ toàn ảnh: không thấy rõ mép giấy."
        case .touchesFrame: return "Giữ toàn ảnh: giấy chạm mép khung, có thể bị thiếu."
        case .ambiguous: return "Giữ toàn ảnh: trong khung có nhiều vật giống giấy."
        case .irregular: return "Giữ toàn ảnh: hình nhận được quá méo."
        case .weakEdges: return "Giữ toàn ảnh: mép giấy lẫn vào nền."
        case .fillsFrame: return "Giấy đã gần kín khung, giữ toàn ảnh."
        }
    }
}

public enum CropResult: Equatable, Sendable {
    case cropped
    case keptWhole(CropKeepReason)
}

public struct CropAnalysis: Equatable, Sendable {
    /// Có giá trị khi đủ chắc để tự cắt.
    public let quad: CropQuad?
    public let reason: CropKeepReason?
    /// Điểm xuất phát cho Cắt lại khi app không dám tự cắt.
    public let suggestion: CropQuad?
}

/// Cắt và nắn tài liệu trong ảnh chụp bằng Vision và Core Image.
public enum DocumentCrop {
    private static let context = CIContext()
    /// Nhỏ hơn mức này là chi tiết, không phải một tờ giấy hay tấm thẻ.
    private static let minimumArea: CGFloat = 0.04
    /// Vật lớn hơn chừng này lần mới được coi là rõ ràng hơn vật thứ hai.
    private static let dominance: CGFloat = 4
    /// Nới ra một chút vì Vision hay đặt góc lẹm vào mép thẻ.
    private static let edgeAllowance: CGFloat = 0.015

    /// Trả nil khi không chắc.
    public static func crop(_ image: CGImage) -> CGImage? {
        analyze(image).quad.flatMap { apply($0, to: image) }
    }

    /// Bộ nhận tài liệu định vị được thẻ nhỏ nhưng độ tin cậy thấp, nên nó chỉ góp ứng viên khi tin cậy cao.
    /// Bộ nhận hình chữ nhật mới là nguồn chính cho thẻ.
    public static func analyze(_ image: CGImage) -> CropAnalysis {
        let document = VNDetectDocumentSegmentationRequest()
        let rectangles = VNDetectRectanglesRequest()
        rectangles.minimumAspectRatio = 0.3
        rectangles.maximumAspectRatio = 1
        rectangles.minimumSize = 0.08
        rectangles.quadratureTolerance = 20
        rectangles.minimumConfidence = 0.8
        rectangles.maximumObservations = 8
        // Chạy lần lượt. Gộp hai request vào một lệnh khiến Vision chờ hàng đợi nội bộ, và khi nhiều luồng cùng làm thì kẹt hẳn.
        let handler = VNImageRequestHandler(cgImage: image, options: [:])
        try? handler.perform([rectangles])
        try? handler.perform([document])
        var quads = (rectangles.results ?? []).map { CropQuad($0) }
        if let found = document.results?.first, found.confidence >= 0.8 { quads.append(CropQuad(found)) }
        guard let map = ColorMap(image, maxEdge: 640) else { return CropAnalysis(quad: nil, reason: .noEdges, suggestion: nil) }
        return decide(quads, edgesClear: { edgesAreClear($0, in: map) })
    }

    static func decide(_ quads: [CropQuad], edgesClear: (CropQuad) -> Bool) -> CropAnalysis {
        let large = quads.filter { $0.area >= minimumArea }
        guard !large.isEmpty else { return CropAnalysis(quad: nil, reason: .noEdges, suggestion: nil) }
        // Lọc trước khi so vật ngoài và vật trong: tứ giác nhận sai có thể bao trùm cả tấm thẻ thật.
        let objects = outermost(large.filter(edgesClear))
        guard let first = objects.first else {
            return CropAnalysis(quad: nil, reason: .weakEdges, suggestion: outermost(large).first)
        }
        if objects.count > 1, first.area < objects[1].area * dominance {
            return CropAnalysis(quad: nil, reason: .ambiguous, suggestion: first)
        }
        if let problem = problem(with: first.corners) {
            return CropAnalysis(quad: nil, reason: problem, suggestion: first)
        }
        return CropAnalysis(quad: first.expanded(by: edgeAllowance), reason: nil, suggestion: first)
    }

    /// Bỏ những gì nằm trong vật lớn hơn: ảnh chân dung trên thẻ, màn hình trong điện thoại, bản lặp của cùng vật.
    private static func outermost(_ quads: [CropQuad]) -> [CropQuad] {
        var kept: [CropQuad] = []
        for quad in quads.sorted(by: { $0.area > $1.area }) {
            if !kept.contains(where: { outer in
                let margin = outer.expanded(by: 0.04)
                return quad.corners.allSatisfy(margin.contains)
            }) { kept.append(quad) }
        }
        return kept
    }

    /// Góc theo thứ tự quanh tứ giác, tọa độ 0...1. Chỉ cắt khi chắc không mất nội dung:
    /// góc sát mép ảnh thường là giấy nằm ngoài khung, tứ giác méo mạnh thường là nhận sai.
    public static func isSafe(corners: [CGPoint]) -> Bool {
        problem(with: corners) == nil
    }

    private static func problem(with corners: [CGPoint]) -> CropKeepReason? {
        guard corners.count == 4 else { return .irregular }
        let quad = CropQuad(topLeft: corners[0], topRight: corners[1], bottomRight: corners[2], bottomLeft: corners[3])
        guard quad.area >= minimumArea else { return .noEdges }
        guard quad.area < 0.9 else { return .fillsFrame }
        let margin: CGFloat = 0.01
        guard corners.allSatisfy({ $0.x >= margin && $0.x <= 1 - margin && $0.y >= margin && $0.y <= 1 - margin }) else {
            return .touchesFrame
        }
        guard quad.isConvex else { return .irregular }
        func length(_ a: CGPoint, _ b: CGPoint) -> CGFloat { hypot(a.x - b.x, a.y - b.y) }
        let top = length(corners[0], corners[1]), bottom = length(corners[3], corners[2])
        let left = length(corners[0], corners[3]), right = length(corners[1], corners[2])
        guard max(top, bottom) > 0, max(left, right) > 0,
              min(top, bottom) / max(top, bottom) >= 0.6, min(left, right) / max(left, right) >= 0.6 else { return .irregular }
        return nil
    }

    static func edgesAreClear(_ quad: CropQuad, in image: CGImage) -> Bool {
        ColorMap(image, maxEdge: 640).map { edgesAreClear(quad, in: $0) } ?? false
    }

    /// Mọi cạnh nằm trong khung phải tách khỏi nền. Đường kẻ trên mặt bàn tạo hình chữ nhật giả không qua được
    /// bước này. Cạnh nằm dọc mép khung thì không có phía ngoài để so, nên bỏ qua: giấy thật bị khung cắt vẫn phải
    /// được nhận ra để báo chạm mép, thay vì cắt lấy một chi tiết bên trong nó.
    private static func edgesAreClear(_ quad: CropQuad, in map: ColorMap) -> Bool {
        let c = quad.center
        let band = 0.012 * CGFloat(min(map.width, map.height))
        var checked = 0
        for i in 0..<4 {
            let a = quad.corners[i], b = quad.corners[(i + 1) % 4]
            if isAlongFrame(a, b) { continue }
            checked += 1
            let start = map.point(a), end = map.point(b), middle = map.point(CGPoint(x: (a.x + b.x) / 2, y: (a.y + b.y) / 2))
            let length = hypot(end.x - start.x, end.y - start.y)
            guard length > 0 else { return false }
            // Pháp tuyến hướng ra khỏi tâm.
            var normal = CGPoint(x: -(end.y - start.y) / length, y: (end.x - start.x) / length)
            let toCenter = map.point(c)
            if normal.x * (toCenter.x - middle.x) + normal.y * (toCenter.y - middle.y) > 0 { normal = CGPoint(x: -normal.x, y: -normal.y) }
            var clear = 0, total = 0
            // Bỏ hai đầu cạnh vì góc thẻ bo tròn.
            for step in 0...24 {
                let t = 0.15 + 0.7 * CGFloat(step) / 24
                let p = CGPoint(x: start.x + (end.x - start.x) * t, y: start.y + (end.y - start.y) * t)
                guard let inside = map.value(CGPoint(x: p.x - normal.x * band, y: p.y - normal.y * band)),
                      let outside = map.value(CGPoint(x: p.x + normal.x * band, y: p.y + normal.y * band)) else { continue }
                total += 1
                if ColorMap.distance(inside, outside) >= 0.03 { clear += 1 }
            }
            guard total > 0, Double(clear) / Double(total) >= 0.6 else { return false }
        }
        return checked > 0
    }

    private static func isAlongFrame(_ a: CGPoint, _ b: CGPoint) -> Bool {
        let m: CGFloat = 0.02
        return (a.x <= m && b.x <= m) || (a.x >= 1 - m && b.x >= 1 - m) || (a.y <= m && b.y <= m) || (a.y >= 1 - m && b.y >= 1 - m)
    }

    /// Góc nằm trong `quad`, ảnh ra đúng chiều của `image`.
    public static func apply(_ quad: CropQuad, to image: CGImage) -> CGImage? {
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
}

/// Ảnh thu nhỏ để so hai phía của mép. So cả màu: thẻ xanh nhạt trên bàn sáng gần như cùng độ sáng với nền.
private struct ColorMap {
    let width: Int
    let height: Int
    private let values: [UInt8]

    init?(_ image: CGImage, maxEdge: Int) {
        let scale = min(CGFloat(maxEdge) / CGFloat(max(image.width, image.height)), 1)
        let w = max(Int(CGFloat(image.width) * scale), 1), h = max(Int(CGFloat(image.height) * scale), 1)
        var buffer = [UInt8](repeating: 0, count: w * h * 4)
        let drawn: Bool = buffer.withUnsafeMutableBytes { bytes in
            guard let ctx = CGContext(data: bytes.baseAddress, width: w, height: h, bitsPerComponent: 8, bytesPerRow: w * 4,
                                      space: CGColorSpace(name: CGColorSpace.sRGB)!,
                                      bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue) else { return false }
            ctx.interpolationQuality = .medium
            ctx.draw(image, in: CGRect(x: 0, y: 0, width: w, height: h))
            return true
        }
        guard drawn else { return nil }
        width = w
        height = h
        values = buffer
    }

    /// Đổi tọa độ 0...1 gốc dưới sang tọa độ hàng cột của bộ đệm.
    func point(_ p: CGPoint) -> CGPoint {
        CGPoint(x: p.x * CGFloat(width), y: (1 - p.y) * CGFloat(height))
    }

    func value(_ p: CGPoint) -> (Double, Double, Double)? {
        let x = Int(p.x), y = Int(p.y)
        guard x >= 0, y >= 0, x < width, y < height else { return nil }
        let i = (y * width + x) * 4
        return (Double(values[i]) / 255, Double(values[i + 1]) / 255, Double(values[i + 2]) / 255)
    }

    static func distance(_ a: (Double, Double, Double), _ b: (Double, Double, Double)) -> Double {
        max(abs(a.0 - b.0), abs(a.1 - b.1), abs(a.2 - b.2))
    }
}
