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

    /// Phần diện tích của `other` nằm trong tứ giác này, đo trên lưới điểm đều trong `other`.
    func covers(_ other: CropQuad) -> CGFloat {
        let n = 12
        var inside = 0
        for u in 0..<n {
            for v in 0..<n {
                let s = (CGFloat(u) + 0.5) / CGFloat(n), t = (CGFloat(v) + 0.5) / CGFloat(n)
                let top = CGPoint(x: other.topLeft.x + (other.topRight.x - other.topLeft.x) * s,
                                  y: other.topLeft.y + (other.topRight.y - other.topLeft.y) * s)
                let bottom = CGPoint(x: other.bottomLeft.x + (other.bottomRight.x - other.bottomLeft.x) * s,
                                     y: other.bottomLeft.y + (other.bottomRight.y - other.bottomLeft.y) * s)
                if contains(CGPoint(x: top.x + (bottom.x - top.x) * t, y: top.y + (bottom.y - top.y) * t)) { inside += 1 }
            }
        }
        return CGFloat(inside) / CGFloat(n * n)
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
    var contour: [CGPoint]? = nil
    /// Trong khung có ít nhất hai giấy tờ cùng cỡ, mép rõ, tờ kia nằm trọn trong khung (hai thẻ, thẻ cạnh trang giấy, hai tờ
    /// giấy): gợi ý chỉ là một trong số đó. Không bao giờ tự cắt theo gợi ý này (`DocumentCrop.trustedSuggestion`): cắt là
    /// mất tờ kia khỏi trang.
    var rivals = false
}

/// Cắt và nắn tài liệu trong ảnh chụp bằng Vision và Core Image.
public enum DocumentCrop {
    private static let context = CIContext()
    /// Nhỏ hơn mức này là chi tiết, không phải một tờ giấy hay tấm thẻ.
    private static let minimumArea: CGFloat = 0.04
    /// Bộ nhận tài liệu trả cả khung với độ tin dưới mức này là không thấy tờ giấy nào nằm trên nền.
    private static let blindSegment: Float = 0.1
    /// Vật lớn hơn chừng này lần mới được coi là rõ ràng hơn vật thứ hai.
    private static let dominance: CGFloat = 4
    /// Nới ra một chút vì Vision hay đặt góc lẹm vào mép thẻ.
    private static let edgeAllowance: CGFloat = 0.015

    /// Trả nil khi không chắc.
    public static func crop(_ image: CGImage) -> CGImage? {
        let analysis = analyze(image)
        return analysis.quad.flatMap { apply($0, to: image, contour: analysis.contour) }
    }

    /// Bộ nhận tài liệu định vị được thẻ nhỏ nhưng độ tin cậy thấp, nên nó chỉ góp ứng viên khi tin cậy cao.
    /// Bộ nhận hình chữ nhật mới là nguồn chính cho thẻ.
    public static func analyze(_ image: CGImage) -> CropAnalysis {
        analyze(image, nested: false)
    }

    /// Tứ giác này là nền chứ không phải giấy tờ: một bề mặt trơn có vành, hoặc chạm mép khung và chỉ mang vài vật nhỏ (khay,
    /// tấm lót, mặt bàn), không có nét in hay chữ nào của riêng nó. Phép đo màu chạy trước; bộ dò vùng chữ của Vision chỉ
    /// được gọi khi phép đo màu đã cho là nền, để một trang giấy thưa chữ không bao giờ bị coi là cái khay. Dùng cho khung vẽ
    /// trực tiếp: bỏ qua tứ giác của bộ nhận nhanh trước khi `analyze` trả lời.
    public static func isBackdrop(_ quad: CropQuad, in image: CGImage) -> Bool {
        guard let container = PlainContainer(quad, in: image), container.isBackdrop,
              let regions = textRegions(in: image, along: quad) else { return false }
        return !container.carriesText(regions)
    }

    /// Kết quả xét một tứ giác lớn có phải vật chứa giấy tờ hay không.
    private enum Holding {
        /// Không phải vật chứa, hoặc chưa đủ chắc: xử lý đúng như khi chưa có phép xét này.
        case paper
        /// Là vật chứa và bên trong có giấy tờ, hay thứ giống giấy tờ mà chưa đủ chắc để cắt.
        case document(CropAnalysis)
        /// Là cái khay (có vành) mà bên trong chưa tìm được gì. Tứ giác nào bao trọn sàn `floor` của nó là chính cái khay.
        case tray(floor: CropQuad)
    }

    /// Các vùng chữ của bộ dò, trên cảnh đã cân theo `quad` khi nó nằm xiên. Nil khi không dò được.
    private static func textRegions(in image: CGImage, along quad: CropQuad) -> [[CGPoint]]? {
        let tilt = DeskewedScene.tilt(of: quad, width: CGFloat(image.width), height: CGFloat(image.height))
        if abs(tilt) >= DeskewedScene.smallestTilt, let scene = DeskewedScene(image, angle: -tilt) { return try? scene.textRegions() }
        return try? CropVision.textRectangles(VNImageRequestHandler(cgImage: image, options: [:]))
    }

    /// Xét `outer` có phải vật chứa (khay, tấm lót) không, và nếu phải thì tìm giấy tờ nằm trong nó bằng cách phân tích lại
    /// riêng vùng quanh các vật trên sàn, nơi cái khay không còn trong hình.
    ///
    /// Chữ nằm ngay trên bề mặt thì đó là một trang giấy, dù bề mặt trơn và mép có dải viền cỡ nào; không dò được chữ thì
    /// coi như có. Có vành thì chắc chắn là cái khay: không bao giờ trả về chính nó. Tấm trơn không vành chạm mép khung có
    /// thể là tấm lót mà cũng có thể là tờ giấy gần trắng, nên chỉ nhường chỗ khi bên trong đã cắt được một giấy tờ.
    private static func holding(_ outer: CropQuad, in image: CGImage) -> Holding {
        guard let container = PlainContainer(outer, in: image), container.isBackdrop,
              let regions = textRegions(in: image, along: outer), !container.carriesText(regions) else { return .paper }
        let nothing: Holding = container.rimmed ? .tray(floor: container.interior) : .paper
        guard let region = container.focus, let scene = image.cropping(to: region) else { return nothing }
        let inner = analyze(scene, nested: true)
        func framed(_ quad: CropQuad?) -> CropQuad? { quad.map { container.framed($0, from: region) } }
        if let found = framed(inner.quad) {
            // Vật trơn không có nét in nào (bàn tay, miếng nhựa) không phải giấy tờ, dù mép nó rõ đến đâu.
            guard container.detailShare(in: found) >= PlainContainer.smallestDetail else { return nothing }
            return .document(CropAnalysis(quad: found, reason: nil, suggestion: framed(inner.suggestion),
                                          contour: inner.contour.map { $0.map { container.framed($0, from: region) } }))
        }
        // Chưa đủ chắc để cắt (tay đang che thẻ): trong cái khay thì vẫn chỉ vào thứ nằm bên trong, không phải cái khay.
        guard container.rimmed, let suggestion = framed(inner.suggestion) else { return nothing }
        return .document(CropAnalysis(quad: nil, reason: inner.reason ?? .noEdges, suggestion: suggestion, rivals: inner.rivals))
    }

    /// `nested` là lượt phân tích lại bên trong một vật chứa: không tìm vật chứa lần nữa.
    /// `screen`: lượt nhìn lại phần màn hình của chiếc điện thoại (`onScreen`).
    private static func analyze(_ image: CGImage, nested: Bool, screen: Bool = false) -> CropAnalysis {
        var trayFloor: CropQuad?
        let found = survey(image, nested: nested, screen: screen, trayFloor: &trayFloor)
        // Đã nhận ra cái khay mà lượt nhìn riêng vào bên trong không thấy giấy tờ nào: phần còn lại của khung chỉ được gợi ý
        // chỗ bắt đầu cho Cắt lại, không tự cắt.
        if trayFloor != nil, let quad = found.quad { return CropAnalysis(quad: nil, reason: .noEdges, suggestion: found.suggestion ?? quad) }
        guard !nested, let map = ColorMap(image, maxEdge: 640) else { return found }
        var result = found
        if let chosen = found.quad ?? found.suggestion, DeviceScreen.isDevice(chosen, in: map) { result = onScreen(of: chosen, in: image) }
        // Chưa đủ chắc: thẻ trên trang giấy nhiều chữ, thẻ trên màn hình điện thoại (`CardRescue`); nhiều giấy tờ chụp chung
        // (`CardRescue.group`). Khung Cắt cũng bắt đầu từ đó.
        guard result.quad == nil, hasCameraFrame(image), let mask = ForegroundMask(image), let silhouette = mask.silhouette() else {
            return result
        }
        if let card = CardRescue.card(in: image, after: result, mask: mask, silhouette: silhouette) {
            return CropAnalysis(quad: card, reason: nil, suggestion: card)
        }
        if let group = CardRescue.group(in: image, after: result, silhouette: silhouette) {
            return CropAnalysis(quad: nil, reason: result.reason, suggestion: group)
        }
        return result
    }

    /// Tứ giác đã chọn là điện thoại đang hiện giấy tờ (`DeviceScreen`): không bao giờ cắt theo thân máy. Phần màn hình được
    /// phân tích lại như một ảnh chụp riêng; chắc chắn thì cắt theo giấy tờ trên màn hình, không thì giữ cả khung và chỉ gợi ý.
    private static func onScreen(of device: CropQuad, in image: CGImage) -> CropAnalysis {
        guard let region = DeviceScreen.screen(of: device, in: image), let scene = image.cropping(to: region) else {
            return CropAnalysis(quad: nil, reason: .ambiguous, suggestion: nil)
        }
        let size = CGSize(width: image.width, height: image.height)
        let inner = analyze(scene, nested: true, screen: true)
        let quad = inner.quad.map { DeviceScreen.framed($0, from: region, size: size) }
        let suggestion = inner.suggestion.map { DeviceScreen.framed($0, from: region, size: size) }
        if let quad, quad.area >= minimumArea { return CropAnalysis(quad: quad, reason: nil, suggestion: quad) }
        return CropAnalysis(quad: nil, reason: .ambiguous, suggestion: suggestion.flatMap { $0.area >= minimumArea ? $0 : nil })
    }

    /// `trayFloor` nhận sàn của cái khay đã nhận ra mà bên trong chưa tìm được giấy tờ. Mọi tứ giác bao trọn sàn ấy là chính
    /// cái khay và bị bỏ khỏi phần còn lại, nên kết quả là thứ bản trước sẽ trả về nếu không có cái khay, và không bao giờ
    /// chỉ vào nó.
    private static func survey(_ image: CGImage, nested: Bool, screen: Bool, trayFloor: inout CropQuad?) -> CropAnalysis {
        if let edge = ScanPaperEdges.outline(in: image) {
            switch nested ? Holding.paper : holding(edge.quad, in: image) {
            case .document(let inside): return inside
            case .tray(let floor): trayFloor = floor
            case .paper: return CropAnalysis(quad: edge.quad, reason: nil, suggestion: edge.quad, contour: edge.contour)
            }
        }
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
        try? CropVision.perform(rectangles, on: handler)
        try? CropVision.perform(document, on: handler)
        var rectangleQuads = (rectangles.results ?? []).map { CropQuad($0) }
        var segment = document.results?.first.flatMap { $0.confidence >= 0.8 ? CropQuad($0) : nil }
        guard let map = ColorMap(image, maxEdge: 640) else { return CropAnalysis(quad: nil, reason: .noEdges, suggestion: nil) }
        // Vật chứa không bao giờ thắng giấy tờ nằm trong nó: khay nhựa là hình chữ nhật lớn và rõ nhất trong khung.
        if !nested, trayFloor == nil, let largest = (rectangleQuads + (segment.map { [$0] } ?? [])).max(by: { $0.area < $1.area }) {
            switch holding(largest, in: image) {
            case .document(let inside): return inside
            case .tray(let floor): trayFloor = floor
            case .paper: break
            }
        }
        // The outline of one foreground object is independent of the angle at which Vision
        // labeled a rectangle. Confirm it against the scene before trusting all four sides.
        let mask = ForegroundMask(image)
        // Đoạn thẳng EDLines chỉ dò khi cần: mép nhạt cần tựa, hay nắn cạnh mà màu không thấy mép.
        lazy var edgeLines = EdgeDrawing.segments(in: image)
        var outline = mask?.documentOutline()
        if let found = outline, !(edgesAreClear(found, in: map) || corroborated(found, by: segment, in: map, lines: edgeLines)) { outline = nil }
        // Cái khay nằm trọn trong khung cũng là một vật nổi duy nhất.
        if !nested, trayFloor == nil, let found = outline {
            switch holding(found, in: image) {
            case .document(let inside): return inside
            case .tray(let floor): trayFloor = floor
            case .paper: break
            }
        }
        // Bộ nhận tài liệu không thấy tờ giấy nào nằm trên nền: nó trả cả khung với độ tin gần 0. Đó là ảnh đã cắt sẵn sát
        // giấy tờ (ảnh thẻ gửi qua Zalo, nhập từ Album), nơi các hình chữ nhật còn lại chỉ là ô ảnh, ô vân tay, mã QR của chính
        // tấm thẻ, hay mặt bàn trống. Không bao giờ cắt theo các hình chữ nhật đó và không gợi ý chúng. Có chữ in kín khung thì
        // là giấy tờ kín khung. Trên 584 trang thật, độ tin dưới 0,1 chỉ gặp ở 103 ảnh đã cắt sẵn; ảnh chụp giấy tờ trên bàn
        // đều từ 0,39. Ảnh khung camera (4:3, 16:9) không theo luật này: ảnh đã cắt sẵn trên ảnh thật đều có tỉ lệ khác, còn
        // độ tin của bộ nhận tài liệu tùy máy (Simulator iOS trả cả khung, độ tin gần 0, cho một tờ giấy rõ trên nền trơn mà
        // Mac thấy với độ tin 0,99), nên ảnh chụp từ camera không bao giờ mất đường cắt vì nó.
        if !nested, outline == nil, !hasCameraFrame(image), let whole = document.results?.first, whole.confidence < blindSegment,
           CropQuad(whole).area >= 0.9 {
            return CropAnalysis(quad: nil, reason: isPrinted(image, handler: handler) ? .fillsFrame : .noEdges, suggestion: nil)
        }
        if let floor = trayFloor {
            func isTray(_ quad: CropQuad) -> Bool { quad.covers(floor) >= nestedShare }
            rectangleQuads.removeAll(where: isTray)
            if let found = segment, isTray(found) { segment = nil }
            if let found = outline, isTray(found) { outline = nil }
        }
        let quads = rectangleQuads + (segment.map { [$0] } ?? [])
        // Cuốn sổ đang mở: bộ nhận tài liệu chỉ cả cuốn, bộ nhận hình chữ nhật chỉ từng trang. Mép ngoài của cả cuốn là mép
        // ngoài của các trang, nên cả cuốn được tính là mép rõ dù bìa vênh làm cạnh thẳng của nó lệch khỏi mép giấy.
        let spread = segment.flatMap { whole in isTiled(whole, by: rectangleQuads.filter { edgesAreClear($0, in: map) }) ? whole : nil }
        let clear: (CropQuad) -> Bool = { $0 == spread || edgesAreClear($0, in: map) }
        let size = CGSize(width: image.width, height: image.height)
        var result = decide(quads, edgesClear: clear, size: size)
        // Cả hai bộ dò cùng chỉ một vật: bộ nhận tài liệu và ít nhất một hình chữ nhật trùng với nó, hoặc các hình chữ nhật
        // là những trang lát kín nó (cuốn sổ mở).
        func bothAgree(on quad: CropQuad) -> Bool {
            agrees(quad, with: segment) && (quad == spread || rectangleQuads.contains { agrees($0, with: segment) })
        }
        // Giấy đặt sát mép khung nhưng giữa mép giấy và mép khung còn thấy dải nền thì nó vẫn nằm trọn trong khung. Chỉ tin
        // khi cả hai bộ dò cùng chỉ vật đó: tứ giác sát mép của riêng một bộ dò hay là giấy đã bị khung cắt, hoặc là tờ
        // giấy nằm trên một tờ khác lớn hơn.
        var settledFrom: CropQuad?
        if result.reason == .touchesFrame, let first = result.suggestion, bothAgree(on: first),
           let settled = FrameMargin.settled(first, in: image), problem(with: settled.corners, margin: 0) == nil {
            result = CropAnalysis(quad: settled.expanded(by: edgeAllowance), reason: nil, suggestion: settled)
            settledFrom = first
        }
        // Vật chạm mép khung mà bên trong có một tờ giấy gần cỡ nó: vật ngoài là tờ giấy cộng phần vật khác bị bộ dò gộp vào
        // (trang GCN ở mép bàn, góc trên bị sổ đè: gợi ý kéo chéo ra mép khung, ảnh thật 14/11/2026). Gợi ý là tờ giấy bên
        // trong khi cạnh mới của nó là mép thật (`newEdgesAreLines`; cuốn sổ mở chạm mép khung thì khung bên trong hụt mất góc
        // in số seri). Bộ dò hình chữ nhật (ngưỡng chắc 0,8) không thấy tờ giấy bên trong thì dò lại nới ngưỡng.
        if result.quad == nil, result.reason == .touchesFrame, let first = result.suggestion,
           problem(with: first.corners) == .touchesFrame {
            var inner = innerSheet(of: first, among: quads, edgesClear: clear)
            if inner == nil {
                let loose = VNDetectRectanglesRequest()
                loose.minimumAspectRatio = 0.3
                loose.maximumAspectRatio = 1
                loose.minimumSize = 0.08
                loose.quadratureTolerance = 30
                loose.minimumConfidence = 0
                loose.maximumObservations = 8
                // Gợi ý cũ đã kéo chéo ra mép khung, nên tờ giấy bên trong chỉ cần mép gần rõ: mọi cạnh từ 0,5, trung bình từ
                // 0,75 (mép phải trang GCN cạnh bóng sổ: 0,56).
                let mostlyClear: (CropQuad) -> Bool = { quad in
                    let shares = clearShares(quad, in: map).compactMap { $0 }
                    return !shares.isEmpty && shares.allSatisfy { $0 >= 0.5 } && shares.reduce(0, +) / Double(shares.count) >= 0.75
                }
                if (try? CropVision.perform(loose, on: handler)) != nil {
                    inner = innerSheet(of: first, among: (loose.results ?? []).map(CropQuad.init), edgesClear: mostlyClear)
                }
            }
            // Bộ dò hình chữ nhật chỉ đặt cạnh gần đúng: đo lại mép theo màu và đoạn thẳng trước khi xét cạnh mới có tựa mép thật.
            if let found = inner { inner = EdgeRefiner.refine(found, in: image, lines: edgeLines) ?? found }
            if let inner, newEdgesAreLines(inner, of: first, lines: edgeLines) {
                result = CropAnalysis(quad: nil, reason: .touchesFrame, suggestion: inner)
            }
        }
        if let outline {
            let margin = outline.expanded(by: 0.10)
            let competitor = quads.contains { q in
                // Vật nhỏ hơn tờ giấy `dominance` lần không tranh chấp, cùng mức với `decide`.
                guard q.area >= minimumArea, q.area * dominance > outline.area, !q.corners.allSatisfy(margin.contains),
                      edgesAreClear(q, in: map) else { return false }
                // Two detectors can describe the same sheet with one misplaced corner.
                return !outline.contains(q.center) || !q.contains(outline.center) || q.area > 1.30 * outline.area
            }
            if competitor {
                let whole = quads.contains { q in
                    q.area >= minimumArea && q.area * dominance > outline.area && isWhole(q) && isSheet(q, size: size)
                        && edgesAreClear(q, in: map) && (!outline.contains(q.center) || !q.contains(outline.center))
                }
                return CropAnalysis(quad: nil, reason: .ambiguous, suggestion: outline, rivals: whole)
            }
            if let measured = confirmedOutline(outline, in: image, stray: { strayText(around: outline, in: image, map: map) }) { return measured }
        }
        // Trang kín khung không có nền để so: ô màu hay ảnh chân dung bên trong trông như tờ giấy trên bàn.
        // Chữ ngoài tứ giác là dấu hiệu, trừ khi mọi bằng chứng đều nói đây là tài liệu duy nhất và chữ đó ở xa.
        guard let quad = result.quad, let chosen = result.suggestion else { return result }
        let w = CGFloat(image.width), h = CGFloat(image.height)
        // Vật đã chọn phải được cả hai bộ dò cùng chỉ, là vật duy nhất, và bốn cạnh của nó tách rõ khỏi nền. Tứ giác đã kéo
        // về mép giấy sát khung được xét theo vật mà các bộ dò chỉ ra trước khi kéo.
        let found = settledFrom ?? chosen
        let agreed = bothAgree(on: found)
        let trusted = agreed && isLoneDocument(found, among: quads, clear: clear) && hasStrongEdges(chosen, in: map)
        // Giấy đặt xiên: dò chữ trên cảnh đã xoay cho cạnh giấy nằm ngang, vì Vision gộp thẻ xiên với nền thành một vùng.
        let tilt = DeskewedScene.tilt(of: chosen, width: w, height: h)
        let lines: () throws -> [[CGPoint]] = abs(tilt) < DeskewedScene.smallestTilt
            ? { try CropVision.textRectangles(handler) }
            : { guard let scene = DeskewedScene(image, angle: -tilt) else { return try CropVision.textRectangles(handler) }; return try scene.textRegions() }
        var detected: [[CGPoint]]?
        // Mặt nạ của tờ giấy khi nó là vật chính duy nhất giữa nhiều vật nổi: mép được đo lại theo nó.
        var soleMask: ForegroundMask?
        let cachedLines: () throws -> [[CGPoint]] = {
            if let detected { return detected }
            let found = try lines()
            detected = found
            return found
        }
        if textLeaves(quad, trusted: trusted, ignoring: strayText(around: chosen, in: image, map: map),
                      unreadable: { !StrayText.reads($0, in: image) }, lines: cachedLines) {
            // Tờ giấy là vật chính duy nhất (`soleSubject`): chữ ngoài nó nằm trên đồ vật bị khung cắt hay nhỏ hơn hẳn (sổ
            // đỏ, túi giấy, tay người ngồi đối diện), không phải tài liệu thứ hai. Chữ cắt ngang hay sát mép tờ giấy vẫn chặn:
            // tứ giác có thể đang hụt mất một dải của chính trang đó.
            soleMask = nested ? nil : soleSubject(chosen, mask: mask, in: image, map: map)
            let sole = soleMask != nil
            // Tấm thẻ hiện trên màn hình điện thoại: vật nổi duy nhất là cả chiếc máy (viền tối) chứa trọn tấm thẻ. Chữ ngoài thẻ
            // mà vẫn trong máy là thanh trạng thái, tên người gửi, nút của app: vô hại. Chữ ngoài máy thì vẫn chặn.
            let device = !sole && !nested ? phone(holding: chosen, mask: mask, in: map) : nil
            // Lượt nhìn lại màn hình của chiếc máy đã nhận ra (`onScreen`): cả cảnh là màn hình, chữ ngoài tấm thẻ là của app.
            let onScreen = screen && problem(with: chosen.corners) == nil && hasStrongEdges(chosen, in: map)
            guard sole || device != nil || onScreen, let regions = detected,
                  !regions.contains(where: { region in
                      guard !region.allSatisfy(quad.contains) else { return false }
                      if region.contains(where: quad.expanded(by: soleMargin).contains) { return true }
                      return device.map { phone in region.filter(phone.contains).count < 3 } ?? false
                  }) else {
                return CropAnalysis(quad: nil, reason: .ambiguous, suggestion: quad)
            }
        }
        // Vision chỉ ra tứ giác gần đúng. Mép thật lấy theo mặt nạ vật thể khi chỉ có một vật và mặt nạ trùng tứ giác
        // (bám vành ngoài tốt nhất, kể cả thẻ xiên), không thì đo lại theo màu; không đo được thì giữ tứ giác đã nới như trước.
        // Bốn góc sắp theo vị trí trong cảnh đã cân, để thẻ xiên không bị cắt ra nằm nghiêng.
        func leveled(_ q: CropQuad) -> CropQuad { DeskewedScene.leveled(q, tilt: tilt, width: w, height: h) }
        var refined: CropQuad?
        if let mask, mask.agrees(with: chosen) { refined = mask.fit(chosen) }
        // Nhiều vật nổi mà tờ giấy là vật chính: mép theo mặt nạ của riêng nó. Đo theo màu thì mép tờ giấy nằm song song,
        // cách mép bàn một dải gỗ hẹp sẽ trượt ra mép bàn (sau mép giấy còn dải gỗ chứ chưa phải sàn).
        if refined == nil, let soleMask, soleMask.agrees(with: chosen) { refined = soleMask.fit(chosen) }
        // Trên màn hình điện thoại, mép màn hình sáng giáp viền máy đen là bước màu mạnh nhất quanh ảnh thẻ nhạt: đo lại theo màu
        // sẽ trượt ra mép màn hình. Giữ tứ giác của bộ dò.
        if refined == nil, !screen { refined = EdgeRefiner.refine(chosen, in: image, lines: edgeLines) }
        if let refined { return CropAnalysis(quad: leveled(refined), reason: nil, suggestion: leveled(refined)) }
        return CropAnalysis(quad: leveled(quad), reason: nil, suggestion: leveled(chosen), contour: result.contour)
    }

    /// Ảnh có tỉ lệ khung của camera điện thoại: 4:3 (camera của Apple, Chụp ảnh) hay 16:9, đứng hay ngang.
    static func hasCameraFrame(_ image: CGImage) -> Bool {
        let long = CGFloat(max(image.width, image.height)), short = CGFloat(min(image.width, image.height))
        guard short > 0 else { return false }
        return [CGFloat(4) / 3, CGFloat(16) / 9].contains { abs(long / short - $0) < 0.02 }
    }

    /// Gợi ý cắt mà app dùng để tự cắt dù không đủ chắc (`ScanImport.payload(from:)`, mọi đường nhận ảnh): người dùng
    /// ấn Cắt là nhận đúng gợi ý ấy ở phần lớn trang, mà ảnh gốc đi kèm mọi trang đã cắt nên Cắt lại, Về ảnh gốc vẫn làm
    /// được. Chỉ ảnh khung camera (ảnh đã cắt sẵn gửi qua Zalo, Album giữ nguyên), chỉ khi giữ cả khung vì nhiều vật, giấy
    /// chạm mép khung, mép mờ hay không thấy mép (giấy kín khung, hình quá méo thì không). Gợi ý chạy ra ngoài khung được
    /// kéo về mép khung; còn phải lồi, rộng từ `minimumArea` tới dưới 0,9 khung, hai cạnh đối không lệch quá. Hai giấy tờ
    /// cùng cỡ trong khung (`CropAnalysis.rivals`) thì không: app không tự chọn giữa hai tờ. Nil khi không dùng được.
    static func trustedSuggestion(_ analysis: CropAnalysis, in image: CGImage) -> CropQuad? {
        guard analysis.quad == nil, !analysis.rivals, let suggestion = analysis.suggestion, let reason = analysis.reason,
              [.ambiguous, .touchesFrame, .weakEdges, .noEdges].contains(reason), hasCameraFrame(image) else { return nil }
        let inside = suggestion.corners.map { CGPoint(x: min(max($0.x, 0), 1), y: min(max($0.y, 0), 1)) }
        guard problem(with: inside, margin: 0) == nil else { return nil }
        return CropQuad(topLeft: inside[0], topRight: inside[1], bottomRight: inside[2], bottomLeft: inside[3])
    }

    /// Vật nằm trọn trong khung, không góc nào sát mép: một giấy tờ đủ cả, không phải phần còn lại của tờ đã ra ngoài khung
    /// (mặt sau thẻ trên màn hình điện thoại bị mép khung cắt, sổ để bên cạnh).
    private static func isWhole(_ quad: CropQuad) -> Bool {
        quad.corners.allSatisfy { $0.x >= frameMargin && $0.x <= 1 - frameMargin && $0.y >= frameMargin && $0.y <= 1 - frameMargin }
    }

    /// Vật có khổ của giấy tờ: cạnh dài sau khi nắn không quá hai lần cạnh ngắn (thẻ 1,59, trang A4 1,41, hai trang sổ mở
    /// 1,41). Dải dài và dẹt (thanh tiêu đề trắng của app trên màn hình điện thoại, 3:1, ảnh thật 14/11/2026) không phải
    /// giấy tờ thứ hai.
    private static func isSheet(_ quad: CropQuad, size: CGSize) -> Bool {
        let s = RectifiedSize.size(of: quad, width: size.width, height: size.height)
        let short = min(s.width, s.height)
        return short > 0 && max(s.width, s.height) / short <= 2
    }

    /// Chữ ngoài tờ giấy nằm trong dải này quanh tứ giác (phần khoảng cách tới tâm) thì vẫn chặn khi tờ giấy là vật chính.
    private static let soleMargin: CGFloat = 0.02

    /// Tờ giấy đã chọn là vật chính duy nhất của cảnh: nằm trọn trong khung, bốn cạnh tách rõ khỏi nền, và mô hình vật nổi
    /// (độc lập với hai bộ dò hình) thấy đúng nó: có một vật duy nhất và vật đó trùng tứ giác, hoặc có nhiều vật mà mọi vật
    /// khác đều bị khung cắt hay nhỏ hơn nó `dominance` lần. Trang GCN ở mép bàn hôm 14/11/2026: sổ đỏ, túi đựng giấy, xấp
    /// giấy hồng, tay người ngồi đối diện ở mép trên đều không phải vật nổi, hoặc bị khung cắt. Trả mặt nạ của tờ giấy để đo
    /// lại mép theo nó; nil khi tờ giấy không phải vật chính duy nhất.
    private static func soleSubject(_ chosen: CropQuad, mask: ForegroundMask?, in image: CGImage, map: ColorMap) -> ForegroundMask? {
        guard problem(with: chosen.corners) == nil, hasStrongEdges(chosen, in: map) else { return nil }
        if let mask { return mask.agrees(with: chosen) ? mask : nil }
        return ForegroundInstances(image)?.sole(chosen, dominance: dominance)
    }

    /// Chiếc điện thoại đang hiện `chosen`: mặt nạ vật thể chỉ có một vật, vật đó có viền tối như thân máy, lớn hơn hẳn tấm
    /// thẻ và chứa trọn nó; tấm thẻ nằm trọn trong khung, bốn cạnh tách rõ khỏi màn hình. Nil khi không phải.
    private static func phone(holding chosen: CropQuad, mask: ForegroundMask?, in map: ColorMap) -> ForegroundMask? {
        guard let mask, problem(with: chosen.corners) == nil, hasStrongEdges(chosen, in: map),
              mask.share >= Double(chosen.area) * 1.3, chosen.corners.allSatisfy(mask.contains),
              mask.contains(chosen.center), mask.hasDarkRim(in: map) else { return nil }
        return mask
    }

    /// Bộ dò vùng chữ thấy ít nhất chừng này vùng chữ thì ảnh có chữ in.
    private static let printedRegions = 3

    /// Ảnh có chữ in: bộ dò vùng chữ thấy đủ vùng chữ khi ảnh nằm nguyên hay xoay 90° (thẻ dựng đứng, chữ chạy dọc khung).
    private static func isPrinted(_ image: CGImage, handler: VNImageRequestHandler) -> Bool {
        if let found = try? CropVision.textRectangles(handler), found.count >= printedRegions { return true }
        guard let turned = ImageTools.rotated(image, degrees: 90),
              let found = try? CropVision.textRectangles(VNImageRequestHandler(cgImage: turned, options: [:])) else { return false }
        return found.count >= printedRegions
    }

    /// Bộ lọc chữ ngoài tờ giấy mà không phải nội dung (`StrayText`), chỉ có khi tờ giấy rõ ràng là vật chính: nằm trọn
    /// trong khung và cả bốn cạnh tách rõ khỏi nền. Tờ giấy chưa chắc thì chữ ngoài nó ở đâu cũng vẫn chặn.
    private static func strayText(around sheet: CropQuad, in image: CGImage, map: ColorMap) -> StrayText? {
        guard problem(with: sheet.corners) == nil, hasStrongEdges(sheet, in: map) else { return nil }
        return StrayText(around: sheet, in: image, dominance: dominance)
    }

    private static func confirmedOutline(_ quad: CropQuad, in image: CGImage, stray: () -> StrayText? = { nil }) -> CropAnalysis? {
        let w = CGFloat(image.width), h = CGFloat(image.height)
        let tilt = DeskewedScene.tilt(of: quad, width: w, height: h)
        guard let scene = DeskewedScene(image, angle: -tilt) else { return nil }
        // Text rectangle detection can join vertical writing to empty desk. Recognize
        // actual lines on the leveled scene and map their four corners back to the sensor.
        guard let reading = CropVision.reading(scene.image) else { return nil }
        let read = reading.lines
        let lines = read.filter(CropVision.isLegible).map { line in
            [line.topLeft, line.topRight, line.bottomRight, line.bottomLeft].map(scene.original)
        }
        // A text-free scene offers no independent evidence that the subject is a document.
        // A legible line on another page, even far away, vetoes this recovery path.
        // Chữ trên vật nhỏ bị khung cắt (tên hãng trên cục sạc ở mép khung) không phải trang khác.
        // Bị phủ quyết thì quay về đường chính (`decide` và cổng chữ), không tự giữ cả khung: chữ nổi trên nắp laptop hay xấp
        // giấy khác bị khung cắt ở mép bàn (EF20A3D3, F93A9001, 73870D5E, CBF7B833) từng làm thẻ, trang GCN mép rõ, nằm một
        // mình bị giữ cả khung, trong khi cổng chữ chính vẫn chặn đúng mọi ca có tài liệu thứ hai thật.
        let margin = quad.expanded(by: 0.025)
        guard lines.count >= 2 else { return nil }
        let leveled = DeskewedScene.leveled(quad, tilt: tilt, width: w, height: h)
        let outside = lines.filter { !$0.allSatisfy(margin.contains) }
        if !outside.isEmpty {
            // Bỏ qua chữ trên vật vụn thì vẫn phải còn ít nhất hai dòng của chính tờ giấy làm bằng chứng.
            // Bộ đọc chính xác lỗi, phải đọc bằng mức nhanh: nó đọc cả vân khăn ra chữ, nên dòng nằm trên vùng chỉ có màu
            // nền thì không tính.
            guard lines.count - outside.count >= 2, let stray = stray(),
                  outside.allSatisfy({ stray.isHarmless($0, detectedOnly: false) || (reading.fast && stray.isBareDesk($0)) }) else {
                return nil
            }
        }
        return CropAnalysis(quad: leveled, reason: nil, suggestion: leveled)
    }

    /// Các vùng chữ mà bộ dò vùng chữ thấy trên ảnh, bốn góc mỗi vùng, tọa độ như `CropQuad`.
    static func detectedTextRegions(in image: CGImage) throws -> [[CGPoint]] {
        try CropVision.textRectangles(VNImageRequestHandler(cgImage: image, options: [:]))
    }

    /// Vùng chữ ngoài tứ giác gần hơn chừng này, tính theo phần khoảng cách tới tâm, là chữ của trang chứa vùng đó.
    private static let nearText: CGFloat = 0.12
    /// Vùng chữ ngoài lớn hơn chừng này phần khung là một tài liệu khác, không phải vết trên bàn.
    private static let largestStrayText: CGFloat = 0.005
    /// Bộ nhận tài liệu và bộ nhận hình chữ nhật phải chỉ cùng một vật trong sai số này.
    private static let agreementSlack: CGFloat = 0.08
    /// Mọi cạnh phải tách khỏi nền ở ít nhất chừng này phần đường đo để coi là bằng chứng mạnh.
    private static let strongEdgeShare = 0.8
    /// Mép mờ: mỗi cạnh của vật mà hai bộ dò cùng chỉ vẫn phải tách khỏi nền ở chừng này phần đường đo.
    private static let faintEdgeShare = 0.4
    /// Vật có chừng này phần diện tích nằm trong vật lớn hơn là chi tiết của vật đó.
    private static let nestedShare: CGFloat = 0.9
    /// Các trang của cuốn sổ mở phải lát được chừng này phần diện tích của cả cuốn.
    static let tiledShare: CGFloat = 0.85
    /// Hai trang chung nếp gấp khi hai góc ở nếp gấp của trang này cách hai góc của trang kia dưới mức này (tọa độ 0...1).
    /// Trên ba khung hình thật các góc đó lệch nhau 0,009–0,012; hai tờ rời trong bài thử cách nhau 0,047.
    static let foldSlack: CGFloat = 0.025
    /// Vùng "chữ" ngoài tờ giấy nhỏ hơn chừng này phần khung có thể chỉ là vết trên mặt bàn. Vết xước, vân gỗ, vết sờn mép
    /// bìa đo được trên ảnh thật chiếm 0,00005–0,0006; một dòng chữ in thường lớn hơn nhiều.
    static let largestMark: CGFloat = 0.001
    /// Nhiều vết hơn thế này thì đó có thể là chữ nhỏ không đọc nổi của một trang khác, không phải vết.
    static let mostMarks = 3

    /// Chỉ cắt khi mọi dòng chữ nằm trọn trong tứ giác. Không đọc được thì coi như còn chữ ngoài: giữ cả khung không mất gì.
    ///
    /// `trusted` là khi bộ nhận tài liệu và bộ nhận hình chữ nhật cùng chỉ một vật, bốn cạnh đều tách rõ khỏi nền và không có
    /// vật nào khác: khi đó chữ rời rạc ở xa trên mặt bàn không được giữ cả khung. Chữ bị tứ giác cắt ngang, chữ sát mép
    /// hay khối chữ lớn bên ngoài vẫn là tài liệu khác và vẫn chặn.
    ///
    /// `stray` bỏ qua chữ không phải nội dung (trên vật nhỏ bị mép khung cắt, hay chỉ là vân mặt bàn), dù có `trusted`
    /// hay không. Chỉ được dựng khi thật sự có chữ ngoài tứ giác.
    ///
    /// `unreadable` hỏi bộ đọc chữ về một vùng mà bộ dò vùng chữ đã thấy. Bộ dò hay coi vết xước, vân gỗ hay vết sờn ở mép
    /// bìa là chữ (ảnh iPhone qua mã QR, 11/11/2026). Khi tứ giác đã `trusted`, vài vùng nhỏ sát tứ giác mà bộ đọc không đọc
    /// ra chữ ở chiều nào thì là vết, không chặn. Vùng lớn, vùng đọc được, hay quá nhiều vùng thì vẫn chặn như trước.
    static func textLeaves(_ quad: CropQuad, trusted: Bool = false, ignoring stray: @autoclosure () -> StrayText? = nil,
                           unreadable: ([CGPoint]) -> Bool = { _ in false }, lines: () throws -> [[CGPoint]]) -> Bool {
        guard let lines = try? lines() else { return true }
        var outside = lines.filter { !$0.allSatisfy(quad.contains) }
        if !outside.isEmpty, let stray = stray() { outside.removeAll { stray.isHarmless($0, detectedOnly: true) } }
        guard !outside.isEmpty else { return false }
        guard trusted else { return true }
        let near = quad.expanded(by: nearText)
        let blocking = outside.filter { region in
            region.contains(where: near.contains) || polygonArea(region) > largestStrayText
        }
        guard !blocking.isEmpty else { return false }
        guard blocking.count <= mostMarks, blocking.allSatisfy({ polygonArea($0) <= largestMark }) else { return true }
        return !blocking.allSatisfy(unreadable)
    }

    /// Các hình chữ nhật mép rõ nằm trong `whole`, lát gần kín nó và chung nhau nếp gấp: những trang của một cuốn sổ đang
    /// mở (bìa đỏ và trang trong của Giấy chứng nhận). Cắt theo cả cuốn không làm mất phần nào của các trang.
    /// Hai tờ giấy rời đặt cạnh nhau cách nhau một dải bàn, lệch nhau về cỡ hay góc xiên, nên không chung cạnh nào: chúng
    /// vẫn là hai vật, dù bộ nhận tài liệu có khoanh cả hai làm một.
    static func isTiled(_ whole: CropQuad, by rectangles: [CropQuad]) -> Bool {
        let pages = outermost(rectangles.filter { $0.area >= minimumArea && whole.covers($0) >= nestedShare })
        guard pages.count >= 2, pages.map(\.area).reduce(0, +) >= tiledShare * whole.area else { return false }
        return pages.allSatisfy { page in pages.contains { $0 != page && sharesAnEdge(page, $0) } }
    }

    /// Một cạnh của `a` trùng một cạnh của `b`: hai góc kề nhau của `a`, mỗi góc nằm sát một góc riêng của `b`.
    private static func sharesAnEdge(_ a: CropQuad, _ b: CropQuad) -> Bool {
        func near(_ p: CGPoint, _ q: CGPoint) -> Bool { hypot(p.x - q.x, p.y - q.y) <= foldSlack }
        for i in 0..<4 {
            let p = a.corners[i], q = a.corners[(i + 1) % 4]
            for j in 0..<4 where near(p, b.corners[j]) {
                if (0..<4).contains(where: { $0 != j && near(q, b.corners[$0]) }) { return true }
            }
        }
        return false
    }

    private static func polygonArea(_ points: [CGPoint]) -> CGFloat {
        guard points.count >= 3 else { return 0 }
        var sum: CGFloat = 0
        for i in points.indices {
            let a = points[i], b = points[(i + 1) % points.count]
            sum += a.x * b.y - b.x * a.y
        }
        return abs(sum) / 2
    }

    /// Hai bộ nhận cùng chỉ một vật: góc của bên này nằm trong tứ giác bên kia đã nới nhẹ, và ngược lại.
    static func agrees(_ quad: CropQuad, with segment: CropQuad?) -> Bool {
        guard let segment else { return false }
        let loose = quad.expanded(by: agreementSlack), looseSegment = segment.expanded(by: agreementSlack)
        return segment.corners.allSatisfy(loose.contains) && quad.corners.allSatisfy(looseSegment.contains)
    }

    /// Không có vật lớn nào khác tách rõ khỏi nền ngoài vật đã chọn.
    private static func isLoneDocument(_ quad: CropQuad, among quads: [CropQuad], clear: (CropQuad) -> Bool) -> Bool {
        let objects = outermost(quads.filter { $0.area >= minimumArea }.filter(clear))
        return objects.count == 1 && objects[0] == quad
    }

    /// Cả bốn cạnh nằm trong khung và tách rõ khỏi nền.
    private static func hasStrongEdges(_ quad: CropQuad, in map: ColorMap) -> Bool {
        let shares = clearShares(quad, in: map)
        return shares.count == 4 && shares.allSatisfy { ($0 ?? 0) >= strongEdgeShare }
    }

    /// Trang nhạt trên bàn sáng (sổ bìa hồng, giấy ngà trên bàn trắng): phép đo màu không thấy mép rõ, nhưng mặt nạ vật thể
    /// và bộ nhận tài liệu là hai mô hình độc lập cùng chỉ đúng một vật nằm gọn trong khung, và mỗi cạnh vẫn tách khỏi nền
    /// ở một phần đường đo (bóng mép giấy). Chưa đủ để cắt: nơi gọi còn phải thấy chữ nằm trọn bên trong.
    static func corroborated(_ outline: CropQuad, by segment: CropQuad?, in map: ColorMap, lines: EdgeDrawing.Result? = nil) -> Bool {
        guard agrees(outline, with: segment), problem(with: outline.corners) == nil else { return false }
        let shares = clearShares(outline, in: map)
        let support = lines.map { lineSupport(of: outline, lines: $0) } ?? Array(repeating: nil, count: 4)
        var checked = 0
        for i in 0..<4 {
            guard let share = shares[i] else { continue }
            checked += 1
            // Màu không thấy hai phía khác nhau thì một đường thẳng dài đã được bộ dò cạnh vẽ ra dọc cạnh cũng là bằng chứng.
            guard share >= faintEdgeShare || (support[i] ?? 0) >= lineSupportShare else { return false }
        }
        return checked > 0
    }

    /// Phần cạnh được đoạn thẳng EDLines tựa vào, tối thiểu để tính là có mép.
    static let lineSupportShare = 0.5
    /// Đoạn thẳng cùng hướng với cạnh trong góc này (cos 3°).
    private static let lineAlignment: CGFloat = 0.9986

    /// Theo từng cạnh: phần chiều dài được đoạn thẳng cùng hướng, nằm trong dải đo quanh cạnh, phủ lên. Cạnh dọc mép khung là nil.
    static func lineSupport(of quad: CropQuad, lines: EdgeDrawing.Result) -> [Double?] {
        (0..<4).map { i in
            let a = quad.corners[i], b = quad.corners[(i + 1) % 4]
            return isAlongFrame(a, b) ? nil : lineSupport(from: a, to: b, lines: lines)
        }
    }

    static func lineSupport(from a: CGPoint, to b: CGPoint, lines: EdgeDrawing.Result) -> Double {
        let w = CGFloat(lines.width), h = CGFloat(lines.height)
        let start = CGPoint(x: a.x * w, y: (1 - a.y) * h), end = CGPoint(x: b.x * w, y: (1 - b.y) * h)
        let length = hypot(end.x - start.x, end.y - start.y)
        guard length > 0 else { return 0 }
        let d = CGPoint(x: (end.x - start.x) / length, y: (end.y - start.y) / length)
        let n = CGPoint(x: -d.y, y: d.x)
        let band = max(0.012 * min(w, h), 3)
        var intervals: [(CGFloat, CGFloat)] = []
        for segment in lines.segments {
            let sd = segment.direction
            guard abs(sd.x * d.x + sd.y * d.y) >= lineAlignment else { continue }
            let mid = CGPoint(x: (segment.start.x + segment.end.x) / 2, y: (segment.start.y + segment.end.y) / 2)
            guard abs((mid.x - start.x) * n.x + (mid.y - start.y) * n.y) <= band else { continue }
            let t0 = (segment.start.x - start.x) * d.x + (segment.start.y - start.y) * d.y
            let t1 = (segment.end.x - start.x) * d.x + (segment.end.y - start.y) * d.y
            let lo = max(min(t0, t1), 0), hi = min(max(t0, t1), length)
            if hi > lo { intervals.append((lo, hi)) }
        }
        intervals.sort { $0.0 < $1.0 }
        var covered: CGFloat = 0, cursor: CGFloat = 0
        for (lo, hi) in intervals {
            let from = max(lo, cursor)
            if hi > from {
                covered += hi - from
                cursor = hi
            }
        }
        return Double(covered / length)
    }

    /// `size`: cỡ ảnh theo điểm ảnh, để biết vật thứ hai có khổ giấy tờ không (`isSheet`); nil thì coi như có.
    static func decide(_ quads: [CropQuad], edgesClear: (CropQuad) -> Bool, size: CGSize? = nil) -> CropAnalysis {
        let large = quads.filter { $0.area >= minimumArea }
        guard !large.isEmpty else { return CropAnalysis(quad: nil, reason: .noEdges, suggestion: nil) }
        // Lọc trước khi so vật ngoài và vật trong: tứ giác nhận sai có thể bao trùm cả tấm thẻ thật.
        let objects = outermost(large.filter(edgesClear))
        guard let first = objects.first else {
            return CropAnalysis(quad: nil, reason: .weakEdges, suggestion: outermost(large).first)
        }
        if objects.count > 1, first.area < objects[1].area * dominance {
            let rivals = objects.dropFirst().contains { other in
                other.area * dominance > first.area && isWhole(other) && (size.map { isSheet(other, size: $0) } ?? true)
            }
            return CropAnalysis(quad: nil, reason: .ambiguous, suggestion: first, rivals: rivals)
        }
        if let problem = problem(with: first.corners) {
            return CropAnalysis(quad: nil, reason: problem, suggestion: first)
        }
        return CropAnalysis(quad: first.expanded(by: edgeAllowance), reason: nil, suggestion: first)
    }

    /// Tứ giác bên trong vật chạm mép khung phải chiếm chừng này diện tích của vật đó mới thay nó làm gợi ý: khối nội dung lớn
    /// của trang (bảng, khung chữ) chiếm dưới một nửa trang.
    static let wedgeShare: CGFloat = 0.7

    /// Tứ giác lớn nhất trong `quads` nằm trong `outer` (vật chạm mép khung), mép rõ, lồi, không méo, chiếm ít nhất
    /// `wedgeShare` diện tích `outer`. Nó vẫn có thể chạm mép khung (trang ra ngoài khung ở một góc). Nil khi không có.
    static func innerSheet(of outer: CropQuad, among quads: [CropQuad], edgesClear: (CropQuad) -> Bool) -> CropQuad? {
        quads.filter { quad in
            quad != outer && quad.area >= wedgeShare * outer.area && problem(with: quad.corners, margin: 0) == nil
                && zip(quad.corners, outer.corners).contains { hypot($0.x - $1.x, $0.y - $1.y) > 0.03 }
                && outer.expanded(by: 0.02).covers(quad) >= nestedShare && edgesClear(quad)
        }.max { $0.area < $1.area }
    }

    /// Cạnh của `inner` lệch khỏi cạnh tương ứng của `outer` quá chừng này (giữa cạnh, phần khung) là cạnh mới.
    static let newEdgeShift: CGFloat = 0.02

    /// Mọi cạnh mới của `inner` (lệch khỏi `outer`, không nằm dọc mép khung) có đoạn thẳng EDLines tựa vào ít nhất
    /// `lineSupportShare` chiều dài: đó là mép thật của tờ giấy. Cạnh chạy xiên qua mặt giấy (cuốn sổ mở chạm mép khung, khung
    /// bên trong hụt mất góc in số seri, ảnh thật 14/11/2026) không có đường thẳng nào tựa. Không có đoạn thẳng thì không thay.
    static func newEdgesAreLines(_ inner: CropQuad, of outer: CropQuad, lines: EdgeDrawing.Result?) -> Bool {
        guard let lines else { return false }
        func mid(_ q: CropQuad, _ i: Int) -> CGPoint {
            let a = q.corners[i], b = q.corners[(i + 1) % 4]
            return CGPoint(x: (a.x + b.x) / 2, y: (a.y + b.y) / 2)
        }
        let support = lineSupport(of: inner, lines: lines)
        var checked = 0
        for i in 0..<4 {
            let p = mid(inner, i), q = mid(outer, i)
            guard hypot(p.x - q.x, p.y - q.y) > newEdgeShift, let share = support[i] else { continue }
            checked += 1
            guard share >= lineSupportShare else { return false }
        }
        return checked > 0
    }

    /// Bỏ những gì nằm trong vật lớn hơn: ảnh chân dung trên thẻ, màn hình trong điện thoại, bản lặp của cùng vật.
    /// Con dấu hay hình in trên trang hay được nhận thành hình chữ nhật xiên với một góc hơi lòi khỏi trang, nên vật có
    /// gần trọn diện tích nằm trong vật lớn hơn cũng là chi tiết, không phải vật thứ hai.
    private static func outermost(_ quads: [CropQuad]) -> [CropQuad] {
        var kept: [CropQuad] = []
        for quad in quads.sorted(by: { $0.area > $1.area }) {
            if !kept.contains(where: { outer in
                let margin = outer.expanded(by: 0.04)
                return quad.corners.allSatisfy(margin.contains) || outer.covers(quad) >= nestedShare
            }) { kept.append(quad) }
        }
        return kept
    }

    /// Góc theo thứ tự quanh tứ giác, tọa độ 0...1. Chỉ cắt khi chắc không mất nội dung:
    /// góc sát mép ảnh thường là giấy nằm ngoài khung, tứ giác méo mạnh thường là nhận sai.
    public static func isSafe(corners: [CGPoint]) -> Bool {
        problem(with: corners) == nil
    }

    /// Góc cách mép khung dưới mức này là sát mép: tứ giác của Vision ở đó thường là giấy đã ra ngoài khung.
    static let frameMargin: CGFloat = 0.01

    /// `margin` bằng 0 dành cho tứ giác đã được `FrameMargin` đo là còn dải nền giữa nó và mép khung.
    private static func problem(with corners: [CGPoint], margin: CGFloat = frameMargin) -> CropKeepReason? {
        guard corners.count == 4 else { return .irregular }
        let quad = CropQuad(topLeft: corners[0], topRight: corners[1], bottomRight: corners[2], bottomLeft: corners[3])
        guard quad.area >= minimumArea else { return .noEdges }
        guard quad.area < 0.9 else { return .fillsFrame }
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
        let shares = clearShares(quad, in: map)
        let checked = shares.compactMap { $0 }
        return !checked.isEmpty && checked.allSatisfy { $0 >= 0.6 }
    }

    /// Phần đường đo thấy hai phía của mép khác màu, theo từng cạnh. Cạnh nằm dọc mép khung không có phía ngoài để so nên là nil.
    /// Cạnh không đo được điểm nào là 0.
    static func clearShares(_ quad: CropQuad, in map: ColorMap) -> [Double?] {
        let c = quad.center
        let band = 0.012 * CGFloat(min(map.width, map.height))
        var shares: [Double?] = []
        for i in 0..<4 {
            let a = quad.corners[i], b = quad.corners[(i + 1) % 4]
            if isAlongFrame(a, b) {
                shares.append(nil)
                continue
            }
            let start = map.point(a), end = map.point(b), middle = map.point(CGPoint(x: (a.x + b.x) / 2, y: (a.y + b.y) / 2))
            let length = hypot(end.x - start.x, end.y - start.y)
            guard length > 0 else {
                shares.append(0)
                continue
            }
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
            shares.append(total > 0 ? Double(clear) / Double(total) : 0)
        }
        return shares
    }

    /// Tứ giác chạm hay bị mép khung cắt: có góc sát mép, kín khung, hay có cạnh nằm dọc mép.
    static func runsOffFrame(_ quad: CropQuad) -> Bool {
        let reason = problem(with: quad.corners)
        if reason == .touchesFrame || reason == .fillsFrame { return true }
        return (0..<4).contains { isAlongFrame(quad.corners[$0], quad.corners[($0 + 1) % 4]) }
    }

    static func isAlongFrame(_ a: CGPoint, _ b: CGPoint) -> Bool {
        let m: CGFloat = 0.02
        return (a.x <= m && b.x <= m) || (a.x >= 1 - m && b.x >= 1 - m) || (a.y <= m && b.y <= m) || (a.y >= 1 - m && b.y >= 1 - m)
    }

    static func clipPaper(_ contour: [CGPoint]?, in size: CGSize, context: CGContext) {
        guard let contour, let first = contour.first, contour.count >= 3 else { return }
        func point(_ p: CGPoint) -> CGPoint { CGPoint(x: p.x * size.width, y: p.y * size.height) }
        context.beginPath()
        context.move(to: point(first))
        for p in contour.dropFirst() { context.addLine(to: point(p)) }
        context.closePath()
        context.clip()
    }

    public static func apply(_ quad: CropQuad, to image: CGImage) -> CGImage? {
        apply(quad, to: image, contour: nil)
    }

    /// Nắn tứ giác thành trang chữ nhật có tỷ lệ thật của tờ giấy (`RectifiedSize`). `principal` là tâm quang học của máy
    /// theo tọa độ 0...1 của `image`: tâm khung máy đầy đủ, nên nằm lệch hay ngoài ảnh khi `image` là một vùng zoom.
    /// `pixelAspect` là độ giãn ngang của điểm ảnh trên `image` (1 là điểm ảnh vuông). `frameLongEdge` là cạnh dài của
    /// khung máy đầy đủ, pixel; nil khi `image` chính là cả khung.
    static func apply(_ quad: CropQuad, to image: CGImage, contour: [CGPoint]?, principal: CGPoint = CGPoint(x: 0.5, y: 0.5),
                      pixelAspect: CGFloat = 1, frameLongEdge: CGFloat? = nil) -> CGImage? {
        let w = CGFloat(image.width), h = CGFloat(image.height)
        func point(_ p: CGPoint) -> CIVector { CIVector(x: p.x * w, y: p.y * h) }
        guard let filter = CIFilter(name: "CIPerspectiveCorrection") else { return nil }
        let source: CGImage
        if let contour {
            guard let ctx = CGContext(data: nil, width: image.width, height: image.height, bitsPerComponent: 8,
                                      bytesPerRow: 0, space: CGColorSpace(name: CGColorSpace.sRGB)!,
                                      bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue) else { return nil }
            let rect = CGRect(x: 0, y: 0, width: w, height: h)
            ctx.setFillColor(gray: 1, alpha: 1)
            ctx.fill(rect)
            clipPaper(contour, in: rect.size, context: ctx)
            ctx.draw(image, in: rect)
            guard let masked = ctx.makeImage() else { return nil }
            source = masked
        } else {
            source = image
        }
        filter.setValue(CIImage(cgImage: source), forKey: kCIInputImageKey)
        filter.setValue(point(quad.topLeft), forKey: "inputTopLeft")
        filter.setValue(point(quad.topRight), forKey: "inputTopRight")
        filter.setValue(point(quad.bottomLeft), forKey: "inputBottomLeft")
        filter.setValue(point(quad.bottomRight), forKey: "inputBottomRight")
        guard let corrected = filter.outputImage else { return nil }
        let extent = corrected.extent
        let size = RectifiedSize.size(of: quad, width: w, height: h, principal: principal, pixelAspect: pixelAspect,
                                      frameLongEdge: frameLongEdge)
        // Nhìn thẳng góc thì Core Image đã cho đúng khổ này: giữ nguyên ảnh của nó, không lấy mẫu lại.
        guard extent.width >= 1, extent.height >= 1, size.width.isFinite, size.height.isFinite,
              abs(size.width - extent.width) >= 1 || abs(size.height - extent.height) >= 1 else {
            return context.createCGImage(corrected, from: extent)
        }
        let target = CGRect(x: 0, y: 0, width: max(size.width.rounded(), 1), height: max(size.height.rounded(), 1))
        let scale = CGAffineTransform(translationX: -extent.minX, y: -extent.minY)
            .concatenating(CGAffineTransform(scaleX: target.width / extent.width, y: target.height / extent.height))
        // Kéo dài mép trước khi co giãn để hàng pixel ngoài cùng không pha với vùng trong suốt.
        return context.createCGImage(corrected.clampedToExtent().transformed(by: scale), from: target)
    }
}

/// Ảnh thu nhỏ để so hai phía của mép. So cả màu: thẻ xanh nhạt trên bàn sáng gần như cùng độ sáng với nền.
struct ColorMap {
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

    /// Bộ đệm RGBX, mỗi pixel bốn byte, hàng trên cùng trước.
    func withBytes<R>(_ body: (UnsafeBufferPointer<UInt8>) -> R) -> R {
        values.withUnsafeBufferPointer(body)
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

    /// Màu nội suy song tuyến tính giữa bốn pixel quanh điểm, tâm pixel ở tọa độ nguyên cộng 0,5. Nil khi chạm ngoài ảnh.
    func interpolated(_ p: CGPoint) -> (Double, Double, Double)? {
        let fx = p.x - 0.5, fy = p.y - 0.5
        let x0 = Int(fx.rounded(.down)), y0 = Int(fy.rounded(.down))
        guard x0 >= 0, y0 >= 0, x0 + 1 < width, y0 + 1 < height else { return value(p) }
        let tx = Double(fx - CGFloat(x0)), ty = Double(fy - CGFloat(y0))
        func at(_ x: Int, _ y: Int) -> (Double, Double, Double) {
            let i = (y * width + x) * 4
            return (Double(values[i]) / 255, Double(values[i + 1]) / 255, Double(values[i + 2]) / 255)
        }
        let a = at(x0, y0), b = at(x0 + 1, y0), c = at(x0, y0 + 1), d = at(x0 + 1, y0 + 1)
        func mix(_ p: Double, _ q: Double, _ t: Double) -> Double { p + (q - p) * t }
        let top = (mix(a.0, b.0, tx), mix(a.1, b.1, tx), mix(a.2, b.2, tx))
        let bottom = (mix(c.0, d.0, tx), mix(c.1, d.1, tx), mix(c.2, d.2, tx))
        return (mix(top.0, bottom.0, ty), mix(top.1, bottom.1, ty), mix(top.2, bottom.2, ty))
    }

    static func distance(_ a: (Double, Double, Double), _ b: (Double, Double, Double)) -> Double {
        max(abs(a.0 - b.0), abs(a.1 - b.1), abs(a.2 - b.2))
    }
}
