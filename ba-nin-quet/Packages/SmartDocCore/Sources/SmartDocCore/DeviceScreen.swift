import CoreGraphics
import Foundation

/// Điện thoại hay máy tính bảng đang hiện ảnh giấy tờ: người dân quên bản giấy, đưa ảnh căn cước chụp sẵn hay thẻ điện tử
/// trong app để cán bộ chụp lại (yêu cầu 14/11/2026).
///
/// Thân máy là một vật đặc, mép rõ, nằm gọn trên bàn, và mọi dòng chữ (thanh trạng thái, tên app, chữ trên thẻ) đều nằm
/// trong nó, nên các bộ dò và cổng chữ đều coi nó là tờ giấy cần cắt. Ở đây tứ giác đã chọn là thân máy khi dải sát mép
/// trong của nó tối đều ở cả bốn cạnh (viền máy, hay màn hình nền tối liền viền) mà phần giữa có mảng sáng (màn hình đang
/// bật hay ảnh giấy tờ trên đó). Giấy tờ thật không có viền tối liền quanh cả bốn cạnh: thẻ, trang GCN có lề sáng; bìa sổ
/// đỏ có kênh đỏ sáng.
///
/// Khi đó không bao giờ cắt theo thân máy: nhìn riêng vào phần màn hình như một ảnh chụp mới (đủ mọi luật cũ). Thấy chắc
/// giấy tờ thì cắt theo nó; không thì giữ cả khung, gợi ý theo giấy tờ nếu có.
struct DeviceScreen {
    /// Pixel tối: kênh sáng nhất dưới mức này. Viền máy đo trên ảnh thật 0,05–0,15.
    static let darkLevel = 0.2
    /// Dải đo nằm trong tứ giác, cách mép chừng này phần cạnh ngắn: trong viền máy (viền thật 3–4 % bề ngang máy).
    static let bandInsets: [CGFloat] = [0.015, 0.025]
    /// Phần điểm đo tối trên mỗi cạnh.
    static let darkShare = 0.8
    /// Phần giữa (co về tâm còn chừng này) phải có ít nhất chừng này phần điểm sáng.
    static let core: CGFloat = 0.6
    static let brightLevel = 0.5
    static let brightShare = 0.15
    /// Phần màn hình nhìn lại: tứ giác co về tâm chừng này để bỏ viền máy.
    static let bezel: CGFloat = 0.05

    /// Tứ giác có phải thân máy đang bật màn hình.
    static func isDevice(_ quad: CropQuad, in map: ColorMap) -> Bool {
        guard quad.isConvex else { return false }
        let corners = quad.corners.map(map.point)
        let centre = map.point(quad.center)
        var shortest = CGFloat.infinity
        for i in 0..<4 { shortest = min(shortest, hypot(corners[i].x - corners[(i + 1) % 4].x, corners[i].y - corners[(i + 1) % 4].y)) }
        guard shortest >= 20 else { return false }
        func dark(_ p: CGPoint) -> Bool? { map.value(p).map { max($0.0, $0.1, $0.2) <= darkLevel } }
        for i in 0..<4 {
            let a = corners[i], b = corners[(i + 1) % 4]
            let length = hypot(b.x - a.x, b.y - a.y)
            var normal = CGPoint(x: -(b.y - a.y) / length, y: (b.x - a.x) / length)
            let middle = CGPoint(x: (a.x + b.x) / 2, y: (a.y + b.y) / 2)
            if normal.x * (centre.x - middle.x) + normal.y * (centre.y - middle.y) < 0 { normal = CGPoint(x: -normal.x, y: -normal.y) }
            var total = 0, darkCount = 0
            for step in 0...16 {
                // Bỏ hai đầu cạnh: góc máy bo tròn lớn.
                let t = 0.2 + 0.6 * CGFloat(step) / 16
                let p = CGPoint(x: a.x + (b.x - a.x) * t, y: a.y + (b.y - a.y) * t)
                for inset in bandInsets {
                    guard let isDark = dark(CGPoint(x: p.x + normal.x * inset * shortest, y: p.y + normal.y * inset * shortest)) else { continue }
                    total += 1
                    if isDark { darkCount += 1 }
                }
            }
            guard total > 0, Double(darkCount) >= darkShare * Double(total) else { return false }
        }
        let inner = quad.shrunk(to: core)
        var total = 0, bright = 0
        for u in 0..<12 {
            for v in 0..<12 {
                let s = (CGFloat(u) + 0.5) / 12, t = (CGFloat(v) + 0.5) / 12
                let top = CGPoint(x: inner.topLeft.x + (inner.topRight.x - inner.topLeft.x) * s, y: inner.topLeft.y + (inner.topRight.y - inner.topLeft.y) * s)
                let bottom = CGPoint(x: inner.bottomLeft.x + (inner.bottomRight.x - inner.bottomLeft.x) * s,
                                     y: inner.bottomLeft.y + (inner.bottomRight.y - inner.bottomLeft.y) * s)
                guard let colour = map.value(map.point(CGPoint(x: top.x + (bottom.x - top.x) * t, y: top.y + (bottom.y - top.y) * t))) else { continue }
                total += 1
                if max(colour.0, colour.1, colour.2) >= brightLevel { bright += 1 }
            }
        }
        return total > 0 && Double(bright) >= brightShare * Double(total)
    }

    /// Vùng màn hình để nhìn lại: khung bao của tứ giác đã co bỏ viền, pixel ảnh gốc gốc trên trái. Nil khi quá nhỏ.
    static func screen(of quad: CropQuad, in image: CGImage) -> CGRect? {
        let inner = quad.shrunk(to: 1 - 2 * bezel)
        let w = CGFloat(image.width), h = CGFloat(image.height)
        let xs = inner.corners.map { $0.x * w }, ys = inner.corners.map { (1 - $0.y) * h }
        guard let left = xs.min(), let right = xs.max(), let top = ys.min(), let bottom = ys.max() else { return nil }
        let rect = CGRect(x: left, y: top, width: right - left, height: bottom - top).integral
            .intersection(CGRect(x: 0, y: 0, width: w, height: h))
        return rect.width >= 64 && rect.height >= 64 ? rect : nil
    }

    /// Tứ giác đo trên ảnh vùng `region` (0...1 gốc dưới trái) về tọa độ của ảnh gốc cỡ `size`.
    static func framed(_ quad: CropQuad, from region: CGRect, size: CGSize) -> CropQuad {
        func move(_ p: CGPoint) -> CGPoint {
            CGPoint(x: (region.minX + p.x * region.width) / size.width, y: 1 - (region.minY + (1 - p.y) * region.height) / size.height)
        }
        return CropQuad(topLeft: move(quad.topLeft), topRight: move(quad.topRight), bottomRight: move(quad.bottomRight), bottomLeft: move(quad.bottomLeft))
    }
}

extension CropQuad {
    /// Co về tâm, còn `share` phần khoảng cách tới tâm.
    func shrunk(to share: CGFloat) -> CropQuad {
        let c = center
        func pull(_ p: CGPoint) -> CGPoint { CGPoint(x: c.x + (p.x - c.x) * share, y: c.y + (p.y - c.y) * share) }
        return CropQuad(topLeft: pull(topLeft), topRight: pull(topRight), bottomRight: pull(bottomRight), bottomLeft: pull(bottomLeft))
    }
}
