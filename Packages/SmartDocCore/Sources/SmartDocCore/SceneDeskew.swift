import CoreGraphics
import Foundation
import Vision

/// Cảnh đã xoay cho cạnh giấy nằm ngang. Bộ dò chữ của Vision đọc theo trục ảnh: thẻ đặt xiên chừng 37° bị gộp cùng nền
/// thành một vùng chữ kéo dài, và vùng đó cắt ngang tứ giác nên cổng chữ giữ cả khung dù mép đã đúng. Dò chữ trên cảnh đã
/// xoay rồi đưa từng góc vùng chữ về tọa độ ảnh gốc, nên quy tắc chữ trong hay ngoài tứ giác không đổi và giấy thứ hai vẫn được giữ.
struct DeskewedScene {
    /// Dưới góc này Vision vẫn đọc tốt, không cần xoay.
    static let smallestTilt: CGFloat = 2 * .pi / 180
    /// Dò chữ không cần ảnh đầy đủ; ảnh lớn thu về cạnh này trước khi xoay.
    static let workingEdge: CGFloat = 2400

    let image: CGImage
    private let toOriginal: CGAffineTransform
    private let sourceSize: CGSize
    private let size: CGSize

    /// Góc xiên của tứ giác so với khung máy, radian, ngược kim đồng hồ trên ảnh gốc (gốc dưới trái), gấp về (−45°, 45°].
    /// Lấy trung bình cả bốn cạnh nên không phụ thuộc Vision gọi cạnh nào là "trên": cảnh được cân theo chiều gần khung nhất.
    static func tilt(of quad: CropQuad, width: CGFloat, height: CGFloat) -> CGFloat {
        var sum = CGPoint.zero
        for i in 0..<4 {
            let a = quad.corners[i], b = quad.corners[(i + 1) % 4]
            var angle = atan2((b.y - a.y) * height, (b.x - a.x) * width)
            while angle > .pi / 4 { angle -= .pi / 2 }
            while angle <= -.pi / 4 { angle += .pi / 2 }
            // Cộng véc-tơ góc gấp bốn để trung bình không vỡ ở biên ±45°.
            sum.x += cos(4 * angle)
            sum.y += sin(4 * angle)
        }
        return atan2(sum.y, sum.x) / 4
    }

    /// Bốn góc của tứ giác theo vai trò trên trái, trên phải, dưới phải, dưới trái *trong cảnh đã cân*. Vision gọi tên góc theo
    /// cách riêng, thẻ xiên có thể bị gọi lệch 90° và ảnh cắt ra nằm nghiêng; sắp theo vị trí sau khi cân thì không còn.
    static func leveled(_ quad: CropQuad, tilt: CGFloat, width: CGFloat, height: CGFloat) -> CropQuad {
        let center = quad.center
        func turned(_ p: CGPoint) -> CGPoint {
            let dx = (p.x - center.x) * width, dy = (p.y - center.y) * height
            return CGPoint(x: dx * cos(-tilt) - dy * sin(-tilt), y: dx * sin(-tilt) + dy * cos(-tilt))
        }
        let placed = quad.corners.map { (point: $0, level: turned($0)) }
        // Hai góc cao nhất là hàng trên; trong mỗi hàng góc bên trái có x nhỏ hơn.
        let byHeight = placed.sorted { $0.level.y > $1.level.y }
        let top = byHeight[0...1].sorted { $0.level.x < $1.level.x }, bottom = byHeight[2...3].sorted { $0.level.x < $1.level.x }
        return CropQuad(topLeft: top[0].point, topRight: top[1].point, bottomRight: bottom[1].point, bottomLeft: bottom[0].point)
    }

    /// Xoay ảnh gốc đi `angle` (ngược kim đồng hồ) trên khung đủ chứa toàn ảnh, nền xám trung tính để không sinh vùng chữ giả.
    init?(_ image: CGImage, angle: CGFloat) {
        let full = CGFloat(max(image.width, image.height))
        let scale = min(Self.workingEdge / full, 1)
        let w = (CGFloat(image.width) * scale).rounded(), h = (CGFloat(image.height) * scale).rounded()
        let c = abs(cos(angle)), s = abs(sin(angle))
        let width = Int((w * c + h * s).rounded(.up)), height = Int((w * s + h * c).rounded(.up))
        guard w > 0, h > 0, width > 0, height > 0, let space = CGColorSpace(name: CGColorSpace.sRGB),
              let ctx = CGContext(data: nil, width: width, height: height, bitsPerComponent: 8, bytesPerRow: 0,
                                  space: space, bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue) else { return nil }
        ctx.setFillColor(gray: 0.5, alpha: 1)
        ctx.fill(CGRect(x: 0, y: 0, width: width, height: height))
        let forward = CGAffineTransform(translationX: CGFloat(width) / 2, y: CGFloat(height) / 2)
            .rotated(by: angle)
            .translatedBy(x: -w / 2, y: -h / 2)
        ctx.concatenate(forward)
        ctx.interpolationQuality = .high
        ctx.draw(image, in: CGRect(x: 0, y: 0, width: w, height: h))
        guard let rotated = ctx.makeImage() else { return nil }
        self.image = rotated
        toOriginal = forward.inverted()
        sourceSize = CGSize(width: w, height: h)
        size = CGSize(width: width, height: height)
    }

    /// Điểm 0...1 trên cảnh đã xoay về 0...1 trên ảnh gốc, cùng gốc dưới trái như `CropQuad`.
    func original(_ point: CGPoint) -> CGPoint {
        let pixel = CGPoint(x: point.x * size.width, y: point.y * size.height).applying(toOriginal)
        return CGPoint(x: pixel.x / sourceSize.width, y: pixel.y / sourceSize.height)
    }

    /// Các vùng chữ trên cảnh đã xoay, bốn góc mỗi vùng, theo tọa độ ảnh gốc.
    func textRegions() throws -> [[CGPoint]] {
        let text = VNDetectTextRectanglesRequest()
        try VNImageRequestHandler(cgImage: image, options: [:]).perform([text])
        return (text.results ?? []).map { [$0.topLeft, $0.topRight, $0.bottomRight, $0.bottomLeft].map(original) }
    }
}
