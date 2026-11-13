import CoreGraphics
import CoreVideo
import Foundation
import Vision

/// Mặt nạ vật thể nổi của Vision. Trên ảnh thật, mặt nạ bám sát vành ngoài của thẻ hơn phép đo màu, kể cả thẻ đặt xiên,
/// nên khi chỉ có một vật và mặt nạ trùng với tứ giác đã chọn thì mép được lấy theo mặt nạ. Chỉ là bằng chứng bổ sung:
/// không có mặt nạ, có nhiều vật, hay mặt nạ không khớp tứ giác thì nơi gọi dùng cách đo màu như trước.
struct ForegroundMask {
    /// Bằng chứng khớp tứ giác: phần mặt nạ nằm trong tứ giác đã nới, và tỷ lệ diện tích hai bên.
    static let insideShare = 0.95
    static let areaRange = 0.8...1.25
    static let slack: CGFloat = 0.05
    /// Chừa ngoài mép mặt nạ, pixel ảnh làm việc.
    static let allowance: CGFloat = 2

    let width: Int
    let height: Int
    private let bits: [Bool]

    /// Nil khi Vision không tìm được đúng một vật.
    init?(_ image: CGImage) {
        let request = VNGenerateForegroundInstanceMaskRequest()
        let workingImage: CGImage
        if max(image.width, image.height) > EdgeRefiner.workingEdge {
            let scale = CGFloat(EdgeRefiner.workingEdge) / CGFloat(max(image.width, image.height))
            let w = Int((CGFloat(image.width) * scale).rounded()), h = Int((CGFloat(image.height) * scale).rounded())
            guard let ctx = CGContext(data: nil, width: w, height: h, bitsPerComponent: 8, bytesPerRow: 0,
                                      space: CGColorSpaceCreateDeviceRGB(), bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue) else { return nil }
            ctx.interpolationQuality = .high
            ctx.draw(image, in: CGRect(x: 0, y: 0, width: w, height: h))
            guard let resized = ctx.makeImage() else { return nil }
            workingImage = resized
        } else {
            workingImage = image
        }
        let handler = VNImageRequestHandler(cgImage: workingImage, options: [:])
        guard (try? handler.perform([request])) != nil, let observation = request.results?.first,
              observation.allInstances.count == 1,
              let buffer = try? observation.generateScaledMaskForImage(forInstances: observation.allInstances, from: handler) else { return nil }
        CVPixelBufferLockBaseAddress(buffer, .readOnly)
        defer { CVPixelBufferUnlockBaseAddress(buffer, .readOnly) }
        let w = CVPixelBufferGetWidth(buffer), h = CVPixelBufferGetHeight(buffer)
        guard w > 0, h > 0, CVPixelBufferGetPixelFormatType(buffer) == kCVPixelFormatType_OneComponent32Float,
              let base = CVPixelBufferGetBaseAddress(buffer) else { return nil }
        let rowBytes = CVPixelBufferGetBytesPerRow(buffer)
        var bits = [Bool](repeating: false, count: w * h)
        for y in 0..<h {
            let row = base.advanced(by: y * rowBytes).assumingMemoryBound(to: Float.self)
            for x in 0..<w { bits[y * w + x] = row[x] >= 0.5 }
        }
        width = w
        height = h
        self.bits = bits
    }

    /// Mặt nạ tại điểm pixel, gốc trên trái. Ngoài ảnh là ngoài vật.
    func inside(_ p: CGPoint) -> Bool {
        let x = Int(p.x), y = Int(p.y)
        guard x >= 0, y >= 0, x < width, y < height else { return false }
        return bits[y * width + x]
    }

    /// Điểm 0...1 gốc dưới trái về pixel mặt nạ gốc trên trái.
    func point(_ p: CGPoint) -> CGPoint {
        CGPoint(x: p.x * CGFloat(width), y: (1 - p.y) * CGFloat(height))
    }

    /// Mặt nạ và tứ giác có phải cùng một vật: hầu hết mặt nạ nằm trong tứ giác đã nới, và diện tích gần nhau.
    func agrees(with quad: CropQuad) -> Bool {
        let loose = quad.expanded(by: Self.slack)
        let step = max(min(width, height) / 400, 1)
        var total = 0, within = 0
        for y in stride(from: 0, to: height, by: step) {
            for x in stride(from: 0, to: width, by: step) where bits[y * width + x] {
                total += 1
                if loose.contains(CGPoint(x: (CGFloat(x) + 0.5) / CGFloat(width), y: 1 - (CGFloat(y) + 0.5) / CGFloat(height))) { within += 1 }
            }
        }
        guard total > 0 else { return false }
        let maskArea = Double(total * step * step) / Double(width * height)
        return Double(within) >= Self.insideShare * Double(total) && Self.areaRange.contains(maskArea / Double(quad.area))
    }

    /// Find the orientation of the silhouette in image pixels. The two ends of each
    /// occupied row are sufficient to find its bounding box on any rotated axes.
    func documentOutline() -> CropQuad? {
        let strideSize = max(1, max(width, height) / 600)
        var ends: [CGPoint] = []
        var sampleCount = 0
        for y in stride(from: 0, to: height, by: strideSize) {
            var first: Int?
            var last = 0
            for x in stride(from: 0, to: width, by: strideSize) where bits[y * width + x] {
                if first == nil { first = x }
                last = x
                sampleCount += 1
            }
            if let first {
                ends.append(CGPoint(x: first, y: y))
                ends.append(CGPoint(x: last, y: y))
            }
        }
        let subjectArea = CGFloat(sampleCount * strideSize * strideSize)
        guard subjectArea >= 0.04 * CGFloat(width * height) else { return nil }

        var smallest = CGFloat.infinity
        var box: [CGPoint] = []
        for degree in stride(from: 0, to: 90, by: 2) {
            let angle = CGFloat(degree) * .pi / 180
            let c = cos(angle), s = sin(angle)
            var u0 = CGFloat.infinity, v0 = CGFloat.infinity
            var u1 = -CGFloat.infinity, v1 = -CGFloat.infinity
            for p in ends {
                let u = p.x * c + p.y * s, v = -p.x * s + p.y * c
                u0 = min(u0, u)
                u1 = max(u1, u)
                v0 = min(v0, v)
                v1 = max(v1, v)
            }
            let area = (u1 - u0) * (v1 - v0)
            if area < smallest {
                smallest = area
                func corner(_ u: CGFloat, _ v: CGFloat) -> CGPoint {
                    CGPoint(x: (u * c - v * s) / CGFloat(width), y: 1 - (u * s + v * c) / CGFloat(height))
                }
                box = [corner(u0, v0), corner(u1, v0), corner(u1, v1), corner(u0, v1)]
            }
        }
        guard box.count == 4, subjectArea >= 0.80 * smallest else { return nil }
        let seed = CropQuad(topLeft: box[0], topRight: box[1], bottomRight: box[2], bottomLeft: box[3])
        guard let outline = fit(seed), DocumentCrop.isSafe(corners: outline.corners) else { return nil }
        // A single instance can include a hand, two touching sheets or just an illustration.
        // Accept the four fitted sides only when they enclose the silhouette with little desk.
        var enclosed = 0
        for y in stride(from: 0, to: height, by: strideSize) {
            for x in stride(from: 0, to: width, by: strideSize) where bits[y * width + x] {
                let p = CGPoint(x: (CGFloat(x) + 0.5) / CGFloat(width), y: 1 - (CGFloat(y) + 0.5) / CGFloat(height))
                if outline.contains(p) { enclosed += 1 }
            }
        }
        guard CGFloat(enclosed) >= 0.995 * CGFloat(sampleCount),
              subjectArea >= 0.93 * outline.area * CGFloat(width * height) else { return nil }
        return outline
    }

    /// Tứ giác khớp vành ngoài của mặt nạ: dọc mỗi cạnh của `quad` tìm chỗ mặt nạ kết thúc theo pháp tuyến, khớp đường thẳng
    /// trên phần giữa cạnh để bỏ góc bo tròn, chừa 2 px. Nil khi mặt nạ không cho mép rõ ở cạnh nào đó.
    func fit(_ quad: CropQuad) -> CropQuad? {
        EdgeRefiner.refine(quad, width: width, height: height, point: point, hairline: Self.allowance) { p, n, band in
            let reach = Int(band.rounded(.up))
            var edge: Int?
            var run = 0
            // Chỗ cuối cùng còn trong vật mà sau nó chỉ còn ngoài vật trong phần dải còn lại.
            for s in -reach...reach {
                if inside(CGPoint(x: p.x + n.x * CGFloat(s), y: p.y + n.y * CGFloat(s))) {
                    edge = s
                    run = 0
                } else {
                    run += 1
                }
            }
            guard let edge, run >= EdgeRefiner.window * 2, edge > -reach else { return nil }
            return CGFloat(edge) + 0.5
        }
    }
}
