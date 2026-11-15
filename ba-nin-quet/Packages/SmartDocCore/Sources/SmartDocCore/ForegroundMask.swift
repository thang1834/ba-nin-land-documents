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

    /// Ảnh thu về cạnh dài `EdgeRefiner.workingEdge` để dò vật nổi.
    static func working(_ image: CGImage) -> CGImage? {
        guard max(image.width, image.height) > EdgeRefiner.workingEdge else { return image }
        let scale = CGFloat(EdgeRefiner.workingEdge) / CGFloat(max(image.width, image.height))
        let w = Int((CGFloat(image.width) * scale).rounded()), h = Int((CGFloat(image.height) * scale).rounded())
        guard let ctx = CGContext(data: nil, width: w, height: h, bitsPerComponent: 8, bytesPerRow: 0,
                                  space: CGColorSpaceCreateDeviceRGB(), bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue) else { return nil }
        ctx.interpolationQuality = .high
        ctx.draw(image, in: CGRect(x: 0, y: 0, width: w, height: h))
        return ctx.makeImage()
    }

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
        guard (try? CropVision.perform(request, on: handler)) != nil, let observation = request.results?.first,
              observation.allInstances.count == 1,
              let buffer = try? observation.generateScaledMaskForImage(forInstances: observation.allInstances, from: handler) else { return nil }
        self.init(buffer: buffer)
    }

    /// Mặt nạ từ ảnh nhị phân Vision trả về (Float 0...1, cỡ ảnh làm việc).
    init?(buffer: CVPixelBuffer) {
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

    /// Điểm 0...1 gốc dưới trái nằm trong vật.
    func contains(_ p: CGPoint) -> Bool { inside(point(p)) }

    /// Phần khung vật chiếm.
    var share: Double {
        let step = max(min(width, height) / 400, 1)
        var total = 0, within = 0
        for y in stride(from: 0, to: height, by: step) {
            for x in stride(from: 0, to: width, by: step) {
                total += 1
                if bits[y * width + x] { within += 1 }
            }
        }
        return total > 0 ? Double(within) / Double(total) : 0
    }

    /// Viền thân máy: xám tối không ngả màu (vỏ đen, vỏ xám có ánh đèn đo trên ảnh thật 0,18–0,45), khác mặt bàn gỗ ngả
    /// nâu, giấy sáng, bìa sổ đỏ.
    static let rimLevel = 0.5
    static let rimTint = 0.15
    static let rimShare = 0.7

    /// Vật là thân điện thoại: phần lớn điểm trên dải viền của nó (trừ chỗ khung ảnh cắt) là xám tối không ngả màu.
    func hasDarkRim(in map: ColorMap) -> Bool {
        let step = max(min(width, height) / 300, 1)
        // Dải viền: cách mép mặt nạ từ 0,5 % tới 1,5 % cạnh ngắn, để không lấy điểm pha màu nền ở chính mép mặt nạ.
        let near = max(min(width, height) / 200, 1), far = max(min(width, height) * 3 / 200, 2)
        func within(_ x: Int, _ y: Int) -> Bool { x >= 0 && y >= 0 && x < width && y < height ? bits[y * width + x] : true }
        var total = 0, dark = 0
        for y in stride(from: 0, to: height, by: step) {
            for x in stride(from: 0, to: width, by: step) where bits[y * width + x] {
                let solid = within(x - near, y) && within(x + near, y) && within(x, y - near) && within(x, y + near)
                let rim = !within(x - far, y) || !within(x + far, y) || !within(x, y - far) || !within(x, y + far)
                guard solid, rim else { continue }
                let p = CGPoint(x: (CGFloat(x) + 0.5) / CGFloat(width), y: 1 - (CGFloat(y) + 0.5) / CGFloat(height))
                guard let colour = map.value(map.point(p)) else { continue }
                total += 1
                let high = max(colour.0, colour.1, colour.2), low = min(colour.0, colour.1, colour.2)
                if high <= Self.rimLevel, high - low <= Self.rimTint { dark += 1 }
            }
        }
        return total >= 20 && Double(dark) >= Self.rimShare * Double(total)
    }

    /// Bóng của vật: hộp chữ nhật nhỏ nhất bao nó (xoay từng 2°), theo tọa độ `CropQuad`, và cỡ vật theo điểm ảnh.
    struct Silhouette {
        let box: CropQuad
        /// Diện tích vật (điểm ảnh của mặt nạ).
        let area: CGFloat
        /// Phần hộp mà vật phủ.
        let fill: Double
        let samples: Int
        let strideSize: Int
    }

    /// Find the orientation of the silhouette in image pixels. The two ends of each
    /// occupied row are sufficient to find its bounding box on any rotated axes.
    /// Nil khi vật nhỏ hơn 4 % khung.
    func silhouette() -> Silhouette? {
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
        guard box.count == 4, smallest > 0 else { return nil }
        return Silhouette(box: CropQuad(topLeft: box[0], topRight: box[1], bottomRight: box[2], bottomLeft: box[3]),
                          area: subjectArea, fill: Double(subjectArea / smallest), samples: sampleCount, strideSize: strideSize)
    }

    func documentOutline() -> CropQuad? {
        guard let silhouette = silhouette(), silhouette.fill >= 0.80 else { return nil }
        let strideSize = silhouette.strideSize, sampleCount = silhouette.samples, subjectArea = silhouette.area
        let seed = silhouette.box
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

/// Mọi vật nổi mà Vision thấy trong khung, kể cả khi có nhiều vật (`ForegroundMask` chỉ dựng khi có đúng một vật).
/// Dùng để biết tờ giấy đã chọn có phải vật chính duy nhất nằm trọn trong khung: mỗi vật khác hoặc bị khung cắt (sổ đỏ,
/// túi giấy, tay người ngồi đối diện ở mép trên), hoặc nhỏ hơn hẳn.
struct ForegroundInstances {
    struct Instance {
        /// Phần khung vật chiếm.
        let share: Double
        /// Có điểm nằm trên mép khung.
        let touchesFrame: Bool
        /// Phần điểm của vật nằm trong tứ giác đã nới `ForegroundMask.slack`, đo theo hàm này.
        let inside: (CropQuad) -> Double
    }

    let instances: [Instance]
    private let observation: VNInstanceMaskObservation
    private let handler: VNImageRequestHandler
    /// Chỉ số Vision của từng vật, cùng thứ tự với `instances`.
    private let indices: [Int]

    /// Nil khi Vision không chạy được hay không thấy vật nào.
    init?(_ image: CGImage) {
        let request = VNGenerateForegroundInstanceMaskRequest()
        guard let working = ForegroundMask.working(image) else { return nil }
        let handler = VNImageRequestHandler(cgImage: working, options: [:])
        guard (try? CropVision.perform(request, on: handler)) != nil, let observation = request.results?.first,
              !observation.allInstances.isEmpty else { return nil }
        let buffer = observation.instanceMask
        CVPixelBufferLockBaseAddress(buffer, .readOnly)
        defer { CVPixelBufferUnlockBaseAddress(buffer, .readOnly) }
        let w = CVPixelBufferGetWidth(buffer), h = CVPixelBufferGetHeight(buffer), row = CVPixelBufferGetBytesPerRow(buffer)
        guard w > 1, h > 1, CVPixelBufferGetPixelFormatType(buffer) == kCVPixelFormatType_OneComponent8,
              let base = CVPixelBufferGetBaseAddress(buffer)?.assumingMemoryBound(to: UInt8.self) else { return nil }
        var labels = [UInt8](repeating: 0, count: w * h)
        for y in 0..<h { for x in 0..<w { labels[y * w + x] = base[y * row + x] } }
        self.observation = observation
        self.handler = handler
        indices = Array(observation.allInstances)
        instances = observation.allInstances.map { index in
            let label = UInt8(truncatingIfNeeded: index)
            var count = 0, touches = false
            for y in 0..<h {
                for x in 0..<w where labels[y * w + x] == label {
                    count += 1
                    if x == 0 || y == 0 || x == w - 1 || y == h - 1 { touches = true }
                }
            }
            let share = Double(count) / Double(w * h)
            return Instance(share: share, touchesFrame: touches) { quad in
                let loose = quad.expanded(by: ForegroundMask.slack)
                var within = 0
                for y in 0..<h {
                    for x in 0..<w where labels[y * w + x] == label {
                        if loose.contains(CGPoint(x: (CGFloat(x) + 0.5) / CGFloat(w), y: 1 - (CGFloat(y) + 0.5) / CGFloat(h))) { within += 1 }
                    }
                }
                return count > 0 ? Double(within) / Double(count) : 0
            }
        }
    }

    /// `quad` là vật chính duy nhất: đúng một vật trùng nó (gần trọn vật nằm trong tứ giác đã nới, diện tích gần bằng), và
    /// mọi vật khác hoặc chạm mép khung, hoặc nhỏ hơn nó `dominance` lần.
    /// Trả mặt nạ đầy đủ của vật trùng `quad` để đo lại mép theo nó; nil khi không phải vật chính duy nhất.
    func sole(_ quad: CropQuad, dominance: CGFloat) -> ForegroundMask? {
        let area = Double(quad.area)
        let matching = instances.indices.filter {
            instances[$0].inside(quad) >= ForegroundMask.insideShare && ForegroundMask.areaRange.contains(instances[$0].share / area)
        }
        guard matching.count == 1, let main = matching.first,
              instances.indices.allSatisfy({ $0 == main || instances[$0].touchesFrame || instances[$0].share * Double(dominance) < area }),
              let buffer = try? observation.generateScaledMaskForImage(forInstances: [indices[main]], from: handler) else { return nil }
        return ForegroundMask(buffer: buffer)
    }
}

