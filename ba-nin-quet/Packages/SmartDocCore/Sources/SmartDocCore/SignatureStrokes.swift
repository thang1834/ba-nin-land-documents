import CoreGraphics
import Foundation

/// Chữ ký gửi dạng nét từ trang ký qua mã QR: `{"w":…,"h":…,"s":[[x0,y0,x1,y1,…],…]}`, toạ độ theo điểm CSS của khung ký,
/// y hướng xuống, các nét theo thứ tự ký. Gửi nét thay vì ảnh để Mac biết người ký viết theo hướng nào (máy cầm ngang hay
/// dọc đều được) và dựng lại nét mịn.
struct SignatureStrokes: Decodable {
    let w: Double
    let h: Double
    let s: [[Double]]

    /// Cạnh dài của ảnh dựng: như canvas trên điện thoại mật độ 3.
    static let pixels = 2400
    /// Bề rộng nét theo điểm CSS, như `ctx.lineWidth=3` của trang.
    static let lineWidth = 3.0

    /// nil khi không phải JSON nét (ảnh, PDF).
    init?(json data: Data) {
        guard let first = data.first(where: { !($0 == 0x20 || $0 == 0x0A || $0 == 0x0D || $0 == 0x09) }), first == UInt8(ascii: "{"),
              let decoded = try? JSONDecoder().decode(SignatureStrokes.self, from: data) else { return nil }
        self = decoded
    }

    var points: [[CGPoint]] {
        s.map { flat in stride(from: 0, to: flat.count - 1, by: 2).map { CGPoint(x: flat[$0], y: flat[$0 + 1]) } }
    }

    /// Nét đen trên nền trong suốt, vẽ đúng như trang vẽ: mỗi đoạn cong qua trung điểm hai điểm liền nhau, nét một điểm là
    /// chấm tròn.
    func image() throws -> CGImage {
        guard w.isFinite, h.isFinite, w >= 1, h >= 1 else { throw SignatureInk.Failure.broken }
        let scale = Double(Self.pixels) / max(w, h)
        let width = max(1, Int((w * scale).rounded())), height = max(1, Int((h * scale).rounded()))
        let space = CGColorSpace(name: CGColorSpace.sRGB) ?? CGColorSpaceCreateDeviceRGB()
        guard let context = CGContext(data: nil, width: width, height: height, bitsPerComponent: 8, bytesPerRow: width * 4,
                                      space: space, bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue)
        else { throw SignatureInk.Failure.broken }
        context.clear(CGRect(x: 0, y: 0, width: width, height: height))
        // Lật trục y: toạ độ của trang hướng xuống.
        context.translateBy(x: 0, y: CGFloat(height))
        context.scaleBy(x: scale, y: -scale)
        context.setStrokeColor(CGColor(gray: 0, alpha: 1))
        context.setFillColor(CGColor(gray: 0, alpha: 1))
        context.setLineWidth(Self.lineWidth)
        context.setLineCap(.round)
        context.setLineJoin(.round)
        for stroke in points where !stroke.isEmpty {
            guard stroke.count > 1 else {
                let p = stroke[0]
                context.fillEllipse(in: CGRect(x: p.x - 1.5, y: p.y - 1.5, width: 3, height: 3))
                continue
            }
            func mid(_ a: CGPoint, _ b: CGPoint) -> CGPoint { CGPoint(x: (a.x + b.x) / 2, y: (a.y + b.y) / 2) }
            context.move(to: stroke[0])
            context.addLine(to: mid(stroke[0], stroke[1]))
            for index in 1..<(stroke.count - 1) {
                context.addQuadCurve(to: mid(stroke[index], stroke[index + 1]), control: stroke[index])
            }
            context.addLine(to: stroke[stroke.count - 1])
            context.strokePath()
        }
        guard let image = context.makeImage() else { throw SignatureInk.Failure.broken }
        return image
    }
}
