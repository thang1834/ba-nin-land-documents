import CoreGraphics
import Foundation

/// Dò lại mép ngoài của thẻ hay tờ giấy ngay trên ảnh, sau khi Vision đã chỉ ra tứ giác gần đúng.
///
/// Vision làm việc trên ảnh thu nhỏ nên góc lệch vài pixel, cộng phần nới an toàn trước đây thành một dải nền quanh thẻ.
/// Ở đây mỗi cạnh được đo lại ở độ phân giải làm việc: dọc cạnh lấy nhiều điểm, tại mỗi điểm đi theo pháp tuyến trong một
/// dải hẹp và tìm chỗ màu đổi gắt nhất giữa giấy và nền; khớp đường thẳng bền với nhiễu; bốn đường cắt nhau thành góc mới.
/// Thiếu bằng chứng ở bất kỳ cạnh nào, hay kết quả rời xa tứ giác Vision, thì trả nil và nơi gọi giữ cách cắt cũ:
/// thà còn dải nền hơn cắt lẹm vào giấy.
enum EdgeRefiner {
    /// Cạnh dài của ảnh làm việc. Đủ để sai số dưới một pixel ảnh thật trên thẻ chiếm một phần tư khung.
    static let workingEdge = 2000
    /// Dải tìm quanh cạnh Vision, tính theo cạnh ngắn nhất của tứ giác. Thẻ xiên làm Vision lệch nhiều hơn thẻ thẳng,
    /// nên dải rộng hơn sai số 2–3% thường gặp; chọn sai trong dải rộng đã có quy tắc chiều mép và mức mạnh chặn.
    static let searchShare: CGFloat = 0.1
    static let narrowestBand: CGFloat = 8
    static let widestBand: CGFloat = 90
    static let samplesPerSide = 48
    /// Cửa sổ so màu mỗi bên một điểm, pixel ảnh làm việc.
    static let window = 3
    /// Chênh màu tối thiểu giữa giấy và nền để tính là mép, cùng thang với `edgesAreClear`.
    static let smallestStep = 0.05
    /// Chỗ đổi màu yếu hơn chừng này phần chỗ mạnh nhất là vân bàn, không xét.
    static let weakShare = 0.25
    /// Màu sau mép phải giống nền xa (hoặc tối hơn, vì bóng đổ) ở ít nhất chừng này phần dải còn lại.
    static let deskShare = 0.85
    /// Khoảng màu còn coi là cùng một nền.
    static let deskTolerance = 0.1
    /// Phần điểm đọc được trên mỗi cạnh và phần điểm bám đường khớp.
    static let agreement = 0.6
    /// Độ xiên tối đa của mép so với cạnh Vision, pixel trên pixel.
    static let steepestSlope: CGFloat = 0.25
    /// Chừa ngoài mép một sợi, pixel ảnh làm việc, để pixel pha màu ở mép không thành viền.
    static let hairline: CGFloat = 1.0

    /// Đường thẳng qua `origin` theo `direction` đơn vị, tọa độ pixel ảnh làm việc, gốc trên trái.
    struct Line {
        let origin: CGPoint
        let direction: CGPoint
    }

    /// Vị trí mép dọc pháp tuyến tại một điểm pixel (gốc trên trái), trong dải ±band; dương là ra ngoài.
    typealias Offset = (_ point: CGPoint, _ normal: CGPoint, _ band: CGFloat) -> CGFloat?

    /// Tứ giác đã dò lại theo màu, cùng tọa độ 0...1 gốc dưới trái như `CropQuad`. Nil khi không đủ bằng chứng.
    static func refine(_ quad: CropQuad, in image: CGImage) -> CropQuad? {
        guard let map = ColorMap(image, maxEdge: workingEdge) else { return nil }
        return refine(quad, in: map)
    }

    static func refine(_ quad: CropQuad, in map: ColorMap) -> CropQuad? {
        refine(quad, width: map.width, height: map.height, point: map.point, hairline: hairline) { p, n, band in
            edgeOffset(at: p, normal: n, band: band, in: map)
        }
    }

    /// Như trên, nhưng chỗ màu không thấy mép thì lấy đoạn thẳng EDLines đi dọc cạnh (mép giấy ngà trên bàn trắng).
    /// Màu vẫn được ưu tiên: đoạn thẳng không biết phía nào là giấy.
    static func refine(_ quad: CropQuad, in image: CGImage, lines: EdgeDrawing.Result?) -> CropQuad? {
        guard let map = ColorMap(image, maxEdge: workingEdge) else { return nil }
        let segments = lines.map { scaled($0, to: map) } ?? []
        return refine(quad, width: map.width, height: map.height, point: map.point, hairline: hairline) { p, n, band in
            edgeOffset(at: p, normal: n, band: band, in: map) ?? lineOffset(at: p, normal: n, band: band, segments: segments)
        }
    }

    /// Đoạn thẳng đưa về lưới pixel của bản đồ màu.
    static func scaled(_ lines: EdgeDrawing.Result, to map: ColorMap) -> [(start: CGPoint, end: CGPoint)] {
        let sx = CGFloat(map.width) / CGFloat(lines.width), sy = CGFloat(map.height) / CGFloat(lines.height)
        return lines.segments.map { (CGPoint(x: $0.start.x * sx, y: $0.start.y * sy), CGPoint(x: $0.end.x * sx, y: $0.end.y * sy)) }
    }

    /// Đoạn thẳng cùng hướng cạnh (lệch dưới 6°) mà chân pháp tuyến tại `p` rơi vào, gần `p` nhất trong dải.
    static let lineSlant: CGFloat = 0.1045

    static func lineOffset(at p: CGPoint, normal n: CGPoint, band: CGFloat, segments: [(start: CGPoint, end: CGPoint)]) -> CGFloat? {
        var best: CGFloat?
        for segment in segments {
            let dx = segment.end.x - segment.start.x, dy = segment.end.y - segment.start.y
            let length = hypot(dx, dy)
            guard length > 0 else { continue }
            let d = CGPoint(x: dx / length, y: dy / length)
            guard abs(d.x * n.x + d.y * n.y) <= lineSlant else { continue }
            let u = (p.x - segment.start.x) * d.x + (p.y - segment.start.y) * d.y
            guard u >= -4, u <= length + 4 else { continue }
            let q = CGPoint(x: segment.start.x + d.x * u, y: segment.start.y + d.y * u)
            let s = (q.x - p.x) * n.x + (q.y - p.y) * n.y
            guard abs(s) <= band else { continue }
            if let current = best, abs(current) <= abs(s) { continue }
            best = s
        }
        return best
    }

    /// Khớp bốn đường mép từ một phép đo bất kỳ (màu hay mặt nạ) trên lưới pixel `width` × `height`, `point` đổi tọa độ 0...1
    /// sang pixel gốc trên trái. Mỗi cạnh lấy 48 điểm ở phần giữa, bỏ hai đầu vì góc bo tròn; đường khớp bền với điểm lạc;
    /// bốn đường cắt nhau thành góc mới, lùi ra ngoài `hairline` pixel.
    static func refine(_ quad: CropQuad, width: Int, height: Int, point: (CGPoint) -> CGPoint, hairline: CGFloat,
                       offset: Offset) -> CropQuad? {
        let corners = quad.corners.map(point)
        let center = CGPoint(x: corners.map(\.x).reduce(0, +) / 4, y: corners.map(\.y).reduce(0, +) / 4)
        let lengths = (0..<4).map { i -> CGFloat in
            let a = corners[i], b = corners[(i + 1) % 4]
            return hypot(b.x - a.x, b.y - a.y)
        }
        guard let shortest = lengths.min(), shortest >= narrowestBand * 4 else { return nil }
        let band = min(max(searchShare * shortest, narrowestBand), widestBand)
        var lines: [Line] = []
        for i in 0..<4 {
            let a = corners[i], b = corners[(i + 1) % 4], length = lengths[i]
            let direction = CGPoint(x: (b.x - a.x) / length, y: (b.y - a.y) / length)
            var normal = CGPoint(x: -direction.y, y: direction.x)
            let middle = CGPoint(x: (a.x + b.x) / 2, y: (a.y + b.y) / 2)
            // Pháp tuyến hướng ra khỏi tâm: dương là ra ngoài nền.
            if (middle.x - center.x) * normal.x + (middle.y - center.y) * normal.y < 0 { normal = CGPoint(x: -normal.x, y: -normal.y) }
            guard let line = fitEdge(from: a, direction: direction, normal: normal, length: length, band: band, hairline: hairline, offset: offset)
            else { return nil }
            lines.append(line)
        }
        var refined: [CGPoint] = []
        for i in 0..<4 {
            guard let corner = intersect(lines[(i + 3) % 4], lines[i]) else { return nil }
            // Góc mới phải ở gần góc Vision; đi xa hơn dải tìm là đã bắt nhầm vật khác.
            guard hypot(corner.x - corners[i].x, corner.y - corners[i].y) <= band * 1.5 else { return nil }
            refined.append(corner)
        }
        let w = CGFloat(width), h = CGFloat(height)
        let points = refined.map { CGPoint(x: min(max($0.x / w, 0), 1), y: min(max(1 - $0.y / h, 0), 1)) }
        let result = CropQuad(topLeft: points[0], topRight: points[1], bottomRight: points[2], bottomLeft: points[3])
        guard result.isUsable, result.area >= quad.area * 0.8, result.area <= quad.area * 1.25 else { return nil }
        return result
    }

    /// Mép của một cạnh: đường khớp qua các chỗ mép đọc được dọc cạnh, đã lùi ra ngoài `hairline`.
    private static func fitEdge(from a: CGPoint, direction d: CGPoint, normal n: CGPoint, length: CGFloat, band: CGFloat,
                                hairline: CGFloat, offset: Offset) -> Line? {
        var samples: [(t: CGFloat, s: CGFloat)] = []
        for k in 0..<samplesPerSide {
            // Bỏ hai đầu cạnh: góc thẻ bo tròn và cạnh kề lẫn vào.
            let t = length * (0.1 + 0.8 * CGFloat(k) / CGFloat(samplesPerSide - 1))
            let p = CGPoint(x: a.x + d.x * t, y: a.y + d.y * t)
            if let s = offset(p, n, band) { samples.append((t, s)) }
        }
        let needed = Int((agreement * Double(samplesPerSide)).rounded(.up))
        guard samples.count >= needed else { return nil }

        // Theil–Sen: độ dốc trung vị của mọi cặp đủ xa nhau, không bị vài điểm lạc kéo lệch.
        var slopes: [CGFloat] = []
        for i in 0..<samples.count {
            for j in (i + 1)..<samples.count where samples[j].t - samples[i].t >= length * 0.1 {
                slopes.append((samples[j].s - samples[i].s) / (samples[j].t - samples[i].t))
            }
        }
        guard let slope = median(slopes) else { return nil }
        guard let intercept = median(samples.map { $0.s - slope * $0.t }) else { return nil }
        let residuals = samples.map { abs($0.s - (intercept + slope * $0.t)) }
        let spread = max(median(residuals) ?? 0, 0.5)
        let kept = samples.filter { abs($0.s - (intercept + slope * $0.t)) <= max(2.5 * spread, 1.5) }
        guard kept.count >= needed else { return nil }

        // Bình phương tối thiểu trên các điểm bám đường, để mép mịn hơn trung vị.
        let count = CGFloat(kept.count)
        let meanT = kept.map(\.t).reduce(0, +) / count, meanS = kept.map(\.s).reduce(0, +) / count
        let variance = kept.map { ($0.t - meanT) * ($0.t - meanT) }.reduce(0, +)
        let fittedSlope = variance > 0 ? kept.map { ($0.t - meanT) * ($0.s - meanS) }.reduce(0, +) / variance : 0
        let fittedIntercept = meanS - fittedSlope * meanT
        let start = fittedIntercept, end = fittedIntercept + fittedSlope * length
        guard abs(start) <= band, abs(end) <= band, abs(fittedSlope) <= steepestSlope else { return nil }

        let offset = fittedIntercept + hairline
        let origin = CGPoint(x: a.x + n.x * offset, y: a.y + n.y * offset)
        let raw = CGPoint(x: d.x + n.x * fittedSlope, y: d.y + n.y * fittedSlope)
        let size = hypot(raw.x, raw.y)
        guard size > 0 else { return nil }
        return Line(origin: origin, direction: CGPoint(x: raw.x / size, y: raw.y / size))
    }

    /// Vị trí mép dọc pháp tuyến tại một điểm, pixel, dương là ra ngoài. Nil khi không có chỗ đổi màu đủ rõ.
    ///
    /// Đường đọc đi xiên qua lưới pixel nên màu lấy theo nội suy, không lấy pixel gần nhất: thẻ xiên mới đo được dưới một pixel.
    /// Mép thật là chỗ đổi màu theo đúng chiều từ giấy sang nền (giấy sáng hơn nền thì tối dần ra ngoài, và ngược lại)
    /// mà sau nó chỉ còn nền: phần dải phía ngoài phải giống màu nền xa, hoặc tối hơn vì bóng đổ. Khung in bên trong thẻ
    /// đổi màu mạnh hơn mép nhưng sau nó còn lề giấy, nên không đạt; bóng đổ kết thúc bằng chỗ sáng lên nên sai chiều.
    /// Trong các chỗ đạt, lấy chỗ trong cùng: vân bàn ngoài mép không kéo mép ra.
    static func edgeOffset(at p: CGPoint, normal n: CGPoint, band: CGFloat, in map: ColorMap) -> CGFloat? {
        let reach = Int(band.rounded(.up))
        let colours = ((-reach - window)...(reach + window)).map { s in
            map.interpolated(CGPoint(x: p.x + n.x * CGFloat(s), y: p.y + n.y * CGFloat(s)))
        }
        func mean(_ range: ClosedRange<Int>) -> (Double, Double, Double)? {
            var sum = (0.0, 0.0, 0.0)
            for i in range {
                guard let c = colours[i] else { return nil }
                sum = (sum.0 + c.0, sum.1 + c.1, sum.2 + c.2)
            }
            let n = Double(range.count)
            return (sum.0 / n, sum.1 / n, sum.2 / n)
        }
        func luma(_ c: (Double, Double, Double)) -> Double { 0.2126 * c.0 + 0.7152 * c.1 + 0.0722 * c.2 }
        // Chiều mép: so phần sâu trong giấy với phần xa ngoài nền.
        guard let deepInside = mean(0...(window - 1)), let farOutside = mean((colours.count - window)...(colours.count - 1)) else { return nil }
        let brighterInside = luma(deepInside) >= luma(farOutside)
        let deskLuma = luma(farOutside)
        /// Bóng đổ là chính mặt bàn tối đi: cùng sắc với nền xa, chỉ kém sáng. Khung in đỏ tối hơn bàn xám không phải bóng.
        func isShadow(_ c: (Double, Double, Double)) -> Bool {
            let level = luma(c)
            guard brighterInside, level < deskLuma, level > 0.02 else { return false }
            let scale = deskLuma / level
            return ColorMap.distance((c.0 * scale, c.1 * scale, c.2 * scale), farOutside) <= deskTolerance * 1.5
        }
        var strengths: [(s: Int, strength: Double)] = []
        for s in -reach...reach {
            let index = s + reach + window
            guard let inside = mean((index - window)...(index - 1)), let outside = mean((index + 1)...(index + window)) else { continue }
            let darkensOutward = luma(inside) > luma(outside)
            // Đổi ngược chiều mép là bóng đổ kết thúc hay vệt sáng trên nền, không phải mép giấy.
            let strength = darkensOutward == brighterInside ? ColorMap.distance(inside, outside) : 0
            strengths.append((s, strength))
        }
        guard let peak = strengths.map(\.strength).max(), peak >= smallestStep else { return nil }
        let floor = max(smallestStep, weakShare * peak)
        /// Sau chỗ này chỉ còn nền: giống nền xa, hoặc là bóng đổ của chính tờ giấy trên nền đó.
        func onlyDeskBeyond(_ s: Int) -> Bool {
            let start = s + reach + window + window + 1
            guard start < colours.count - 1 else { return false }
            var like = 0, total = 0
            for i in start..<colours.count {
                guard let c = colours[i] else { return false }
                let isDesk = ColorMap.distance(c, farOutside) <= deskTolerance || isShadow(c)
                // Ngay sau mép phải là nền. Khung in mỏng rồi lề giấy ở ngay sau sẽ lọt nếu chỉ đếm tỷ lệ trên dải dài.
                if !isDesk, total < window * 2 { return false }
                total += 1
                if isDesk { like += 1 }
            }
            return total >= window * 2 && Double(like) >= deskShare * Double(total)
        }
        guard let chosenIndex = strengths.indices.first(where: { strengths[$0].strength >= floor && onlyDeskBeyond(strengths[$0].s) }) else { return nil }
        let chosen = strengths[chosenIndex]
        // Đỉnh dưới pixel: parabol qua ba điểm quanh chỗ mạnh nhất.
        var fraction = 0.0
        if chosenIndex > 0, chosenIndex + 1 < strengths.count {
            let before = strengths[chosenIndex - 1].strength, after = strengths[chosenIndex + 1].strength
            let curvature = before - 2 * chosen.strength + after
            if curvature < 0 { fraction = max(min(0.5 * (before - after) / curvature, 0.5), -0.5) }
        }
        return CGFloat(chosen.s) + CGFloat(fraction)
    }

    private static func intersect(_ a: Line, _ b: Line) -> CGPoint? {
        let cross = a.direction.x * b.direction.y - a.direction.y * b.direction.x
        guard abs(cross) > 1e-6 else { return nil }
        let dx = b.origin.x - a.origin.x, dy = b.origin.y - a.origin.y
        let t = (dx * b.direction.y - dy * b.direction.x) / cross
        return CGPoint(x: a.origin.x + a.direction.x * t, y: a.origin.y + a.direction.y * t)
    }

    private static func median(_ values: [CGFloat]) -> CGFloat? {
        guard !values.isEmpty else { return nil }
        let sorted = values.sorted()
        return sorted.count % 2 == 1 ? sorted[sorted.count / 2] : (sorted[sorted.count / 2 - 1] + sorted[sorted.count / 2]) / 2
    }
}
