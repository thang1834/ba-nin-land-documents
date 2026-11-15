import CoreGraphics
import CoreText
import Foundation

/// Lớp so sánh vẽ chồng lên tờ đang xem (cách xem tờ 2 cấp, "So với bộ" như web): ranh thửa của bản vẽ ở bộ khác, nét đứt
/// màu của bộ, số thửa cùng màu đặt dưới nhãn của thửa. Web vẽ tờ chính bằng nét xám đậm nên màu bộ nào cũng nổi; app vẽ
/// nguyên bản vẽ MicroStation mà nét ranh hay là xanh, đen: bộ màu xanh, đen, xám (Đan Hội-NN, Cẩm Lý) vẽ màu cam (`ink`). Dựng ở luồng nền theo toạ độ cảnh của tờ đang xem (hai bộ cùng hệ
/// VN-2000 nên chồng khít khi vẽ chung); bản Mac và iPhone vẽ cùng một lớp. Không giữ gì đổi được nên vẽ được từ nhiều luồng.
public final class MapOverlay: @unchecked Sendable {
    public struct Number {
        /// Nhãn số thửa, toạ độ cảnh.
        public let at: CGPoint
        public let line: CTLine
        /// Rộng dòng chữ ở cỡ dựng sẵn, để căn giữa.
        public let width: CGFloat
    }

    /// Tên bộ ("Đan Hội-NN").
    public let name: String
    /// Màu của bộ như web, 0xRRGGBB.
    public let color: UInt32
    /// Màu vẽ, 0xRRGGBB: màu của bộ, hay cam khi màu bộ dễ lẫn với nét của bản vẽ.
    public let ink: UInt32
    /// Mọi ranh thửa, toạ độ cảnh của tờ đang xem.
    public let path: CGPath
    /// Khung của các ranh, toạ độ cảnh.
    public let box: CGRect
    public let numbers: [Number]

    /// Cỡ chữ dựng sẵn của số thửa, điểm màn hình.
    public static let numberSize: CGFloat = 11
    /// Mẫu nét đứt như web ("9 5"), điểm màn hình.
    public static let dashes: [CGFloat] = [9, 5]
    /// Độ dày nét, điểm màn hình: mảnh hơn web (2,2) vì app vẽ chồng lên cả bản vẽ MicroStation, nét dày che mất nét tờ chính.
    public static let lineWidth: CGFloat = 1.5
    /// Dưới mức phóng này (điểm màn hình cho một mét) số thửa dày đặc thành vệt: chỉ vẽ ranh.
    public static let numbersFrom: CGFloat = 1.6

    public init(sheet: CadastralSheetIndex, scene: MapScene, name: String, color: UInt32) {
        self.name = name
        self.color = color
        ink = Self.ink(for: color)
        let path = CGMutablePath()
        let font = CTFontCreateWithName("Helvetica-Bold" as CFString, Self.numberSize, nil)
        // Không có màu riêng trong dòng chữ thì Core Text tô đen: lấy màu tô của ngữ cảnh.
        let attributes: [NSAttributedString.Key: Any] = [.init(kCTFontAttributeName as String): font,
                                                         .init(kCTForegroundColorFromContextAttributeName as String): true]
        var numbers: [Number] = []
        for parcel in sheet.parcels {
            if let ring = scene.path(for: parcel.ring) { path.addPath(ring) }
            let line = CTLineCreateWithAttributedString(NSAttributedString(string: "\(parcel.number)", attributes: attributes))
            numbers.append(Number(at: scene.local(parcel.label), line: line,
                                  width: CGFloat(CTLineGetTypographicBounds(line, nil, nil, nil))))
        }
        self.path = path.copy() ?? path
        box = path.isEmpty ? .null : path.boundingBoxOfPath
        self.numbers = numbers
    }

    /// Màu vẽ trên nền sáng hay tối.
    public func cgColor(darkBackground: Bool) -> CGColor { Self.color(ink, darkBackground: darkBackground) }

    /// Màu cam thay cho bộ màu xanh, đen, xám.
    public static let fallbackInk: UInt32 = 0xFF6D00

    /// Màu vẽ lớp so sánh của bộ màu `rgb`: giữ màu bộ khi đủ đậm và không ngả xanh lam (đỏ, cam, tím, xanh lá); bộ màu
    /// xanh lam, đen, xám, nâu nhạt lẫn với nét ranh của bản vẽ nên vẽ cam.
    public static func ink(for rgb: UInt32) -> UInt32 {
        let r = Double((rgb >> 16) & 0xFF) / 255, g = Double((rgb >> 8) & 0xFF) / 255, b = Double(rgb & 0xFF) / 255
        let saturated = max(r, g, b) - min(r, g, b) >= 0.35
        let bluish = b >= r && b >= g
        return saturated && !bluish ? rgb : fallbackInk
    }

    /// Màu 0xRRGGBB trên nền sáng hay tối: nền tối thì màu quá tối sáng lên cho thấy được.
    public static func color(_ rgb: UInt32, darkBackground: Bool) -> CGColor {
        var r = CGFloat((rgb >> 16) & 0xFF) / 255, g = CGFloat((rgb >> 8) & 0xFF) / 255, b = CGFloat(rgb & 0xFF) / 255
        if darkBackground, 0.2126 * r + 0.7152 * g + 0.0722 * b < 0.25 { (r, g, b) = (0.85 - r * 0.3, 0.85 - g * 0.3, 0.85 - b * 0.3) }
        return CGColor(srgbRed: r, green: g, blue: b, alpha: 1)
    }

    /// Vẽ lên ngữ cảnh đang ở toạ độ cảnh (mét, trục y lên), `pointsPerMeter` điểm màn hình cho một mét; `visible` là phần
    /// cần vẽ, toạ độ cảnh. Số thửa cao `numberSize` × `textScale` điểm màn hình, đặt dưới nhãn của thửa ở tờ đang xem.
    /// `textScale`: iPhone vẽ từng ô ở mức chi tiết cao hơn mức đang xem tới 2 lần (luỹ thừa của 2) nên chữ cỡ cố định hiện
    /// nhỏ đi; truyền 1,4 để số thửa vẫn đọc được.
    public func draw(in context: CGContext, pointsPerMeter: CGFloat, visible: CGRect, darkBackground: Bool, textScale: CGFloat = 1) {
        guard pointsPerMeter > 0, !box.isNull, box.intersects(visible.insetBy(dx: -1, dy: -1)) else { return }
        let color = cgColor(darkBackground: darkBackground)
        let metersPerPoint = 1 / pointsPerMeter
        context.saveGState()
        context.addPath(path)
        context.setStrokeColor(color)
        context.setLineWidth(Self.lineWidth * metersPerPoint)
        context.setLineDash(phase: 0, lengths: Self.dashes.map { $0 * metersPerPoint })
        context.strokePath()
        context.setLineDash(phase: 0, lengths: [])
        if pointsPerMeter >= Self.numbersFrom {
            let reach = 40 * metersPerPoint
            let area = visible.insetBy(dx: -reach, dy: -reach)
            let halo = darkBackground ? CGColor(gray: 0, alpha: 0.85) : CGColor(gray: 1, alpha: 0.85)
            for number in numbers where area.contains(number.at) {
                context.saveGState()
                // Dưới nhãn của tờ đang xem chừng 14 điểm, căn giữa.
                let unit = metersPerPoint * textScale
                context.translateBy(x: number.at.x - number.width / 2 * unit, y: number.at.y - 14 * unit)
                context.scaleBy(x: unit, y: unit)
                context.textMatrix = .identity
                context.textPosition = .zero
                context.setLineWidth(3)
                context.setLineJoin(.round)
                context.setStrokeColor(halo)
                context.setTextDrawingMode(.stroke)
                CTLineDraw(number.line, context)
                context.textPosition = .zero
                context.setFillColor(color)
                context.setTextDrawingMode(.fill)
                CTLineDraw(number.line, context)
                context.restoreGState()
            }
        }
        context.restoreGState()
    }
}
