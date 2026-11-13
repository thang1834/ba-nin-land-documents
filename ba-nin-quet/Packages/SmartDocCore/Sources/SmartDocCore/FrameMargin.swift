import CoreGraphics
import Foundation

/// Tờ giấy nằm sát mép khung mà vẫn trọn trong khung.
///
/// `DocumentCrop` coi góc cách mép khung dưới 1 % là giấy đã ra ngoài khung và giữ toàn ảnh, vì tứ giác của Vision ở đó
/// thường là giấy bị khung cắt. Trên khung hình thật (một ảnh iPhone qua mã QR và một khung Camera trên bàn, 11/11/2026)
/// tờ giấy nằm trọn trong khung, chỉ đặt sát một mép: giữa mép giấy và mép khung vẫn thấy một dải nền mỏng.
///
/// Ở đây dải nền đó được đo ngay trên ảnh. Với mỗi mép khung mà tứ giác nằm sát, đọc nhiều đường từ mép khung đi vào,
/// suốt chiều dài cạnh sát mép của tứ giác. Một đường thấy dải nền khi:
///
/// - màu ngay tại mép khung là màu nền: giống màu ở phía ngoài các cạnh khác của tứ giác, nơi còn đủ chỗ để so. Lề trắng
///   của một trang bị khung cắt không giống mặt bàn nên không đạt;
/// - đi vào thì màu đổi gắt, ở gần chỗ tứ giác đặt mép giấy, và chỗ đổi cách mép khung ít nhất vài pixel. Giấy chạm mép
///   khung thì đổi màu ngay từ pixel đầu, giấy ra ngoài khung thì không thấy chỗ đổi nào.
///
/// Mọi mép khung mà tứ giác nằm sát đều phải thấy dải nền ở gần hết các đường đọc. Khi đó các góc sát mép được kéo về
/// đúng mép giấy đo được. Không đủ bằng chứng ở bất kỳ mép nào thì trả nil và nơi gọi báo chạm mép như trước.
enum FrameMargin {
    /// Dải nền mỏng nhất còn tin được, theo phần cạnh ngắn của ảnh làm việc (cạnh dài `EdgeRefiner.workingEdge`), và ít
    /// nhất chừng này pixel. Hai khung hình thật đo được dải nền dày 0,7–1 % chiều khung.
    static let thinnestShare: CGFloat = 0.003
    static let fewestPixels = 3
    /// Màu đổi ít nhất chừng này so với màu tại mép khung, liền `run` pixel, là đã gặp vật.
    static let step = 0.08
    static let run = 3
    /// Tìm chỗ đổi màu sâu hơn mép của tứ giác nhiều nhất chừng này, theo phần chiều khung. Vision lệch mép giấy 1–2 %.
    static let slack: CGFloat = 0.02
    static let scanlines = 32
    /// Phần đường đọc phải thấy dải nền.
    static let agreement = 0.85
    /// Màu tại mép khung phải giống ít nhất chừng này phần mẫu nền lấy ở các cạnh khác.
    static let deskShare = 0.1
    /// Lùi ra ngoài mép giấy một sợi, pixel ảnh làm việc.
    static let hairline: CGFloat = 1

    private enum Side: CaseIterable { case left, right, top, bottom }

    /// Tứ giác với các góc sát mép khung đã kéo về mép giấy đo được, cùng tọa độ 0...1 gốc dưới trái như `CropQuad`.
    /// Nil khi tứ giác không sát mép nào, hay ở một mép không thấy dải nền giữa giấy và mép khung.
    static func settled(_ quad: CropQuad, in image: CGImage) -> CropQuad? {
        guard quad.isConvex, let map = ColorMap(image, maxEdge: EdgeRefiner.workingEdge) else { return nil }
        let w = CGFloat(map.width), h = CGFloat(map.height)
        var corners = quad.corners.map(map.point)

        func depth(_ p: CGPoint, _ side: Side) -> CGFloat {
            switch side {
            case .left: return p.x
            case .right: return w - p.x
            case .top: return p.y
            case .bottom: return h - p.y
            }
        }
        func along(_ p: CGPoint, _ side: Side) -> CGFloat { side == .left || side == .right ? p.y : p.x }
        func extent(_ side: Side) -> CGFloat { side == .left || side == .right ? w : h }
        func point(_ side: Side, along a: CGFloat, depth d: CGFloat) -> CGPoint {
            switch side {
            case .left: return CGPoint(x: d, y: a)
            case .right: return CGPoint(x: w - d, y: a)
            case .top: return CGPoint(x: a, y: d)
            case .bottom: return CGPoint(x: a, y: h - d)
            }
        }

        let desk = deskSamples(around: quad, in: map)
        guard desk.count >= 12 else { return nil }
        let needed = max(Int((deskShare * Double(desk.count)).rounded(.up)), 3)
        func isDesk(_ colour: (Double, Double, Double)) -> Bool {
            var like = 0
            for sample in desk where ColorMap.distance(sample, colour) <= StrayText.deskTolerance {
                like += 1
                if like >= needed { return true }
            }
            return false
        }

        let thinnest = max(Int((thinnestShare * min(w, h)).rounded(.up)), fewestPixels)
        var moved: Set<Int> = []
        for side in Side.allCases {
            let margin = DocumentCrop.frameMargin * extent(side)
            guard corners.contains(where: { depth($0, side) <= margin }) else { continue }
            // Cạnh của tứ giác nằm về phía mép khung này: hai góc gần mép nhất, phải kề nhau quanh tứ giác.
            let order = corners.indices.sorted { depth(corners[$0], side) < depth(corners[$1], side) }
            let i = order[0], j = order[1]
            guard (i + 1) % 4 == j || (j + 1) % 4 == i else { return nil }
            let a = corners[i], b = corners[j]
            let from = min(along(a, side), along(b, side)), to = max(along(a, side), along(b, side))
            let length = to - from
            guard length >= CGFloat(scanlines) else { return nil }
            func edgeDepth(_ position: CGFloat) -> CGFloat {
                let t = (position - along(a, side)) / (along(b, side) - along(a, side))
                return depth(a, side) + (depth(b, side) - depth(a, side)) * t
            }
            var readings: [(position: CGFloat, depth: CGFloat)] = []
            for k in 0..<scanlines {
                let position = from + length * (0.08 + 0.84 * CGFloat(k) / CGFloat(scanlines - 1))
                let reach = Int((max(edgeDepth(position), 0) + slack * extent(side)).rounded(.up)) + run
                var colours: [(Double, Double, Double)] = []
                for d in 0..<reach {
                    guard let colour = map.interpolated(point(side, along: position, depth: CGFloat(d) + 0.5)) else { break }
                    colours.append(colour)
                }
                guard colours.count == reach, reach > thinnest + run else { continue }
                // Màu tại mép khung: trung bình hai pixel ngoài cùng.
                let border = ((colours[0].0 + colours[1].0) / 2, (colours[0].1 + colours[1].1) / 2, (colours[0].2 + colours[1].2) / 2)
                guard isDesk(border) else { continue }
                var streak = 0, found: Int?
                for d in 1..<reach {
                    streak = ColorMap.distance(colours[d], border) >= step ? streak + 1 : 0
                    if streak == run {
                        found = d - run + 1
                        break
                    }
                }
                guard let found, found >= thinnest else { continue }
                readings.append((position, CGFloat(found)))
            }
            guard Double(readings.count) >= agreement * Double(scanlines), let line = fitted(readings) else { return nil }
            // Chỉ kéo góc đang sát mép: góc kia của cạnh đã được Vision đặt ở chỗ còn đủ nền để đo.
            for index in [i, j] where depth(corners[index], side) <= margin {
                let position = along(corners[index], side)
                let measured = max(line.offset + line.slope * position - hairline, 0)
                corners[index] = point(side, along: position, depth: measured)
                moved.insert(index)
            }
        }
        guard !moved.isEmpty else { return nil }
        // Góc không kéo giữ đúng tọa độ cũ, không đi vòng qua pixel.
        let points = corners.indices.map { index -> CGPoint in
            guard moved.contains(index) else { return quad.corners[index] }
            return CGPoint(x: min(max(corners[index].x / w, 0), 1), y: min(max(1 - corners[index].y / h, 0), 1))
        }
        let result = CropQuad(topLeft: points[0], topRight: points[1], bottomRight: points[2], bottomLeft: points[3])
        return result.isUsable ? result : nil
    }

    /// Màu ở phía ngoài các cạnh không nằm dọc mép khung, tại những chỗ hai phía của cạnh khác màu (mép giấy thật).
    private static func deskSamples(around quad: CropQuad, in map: ColorMap) -> [(Double, Double, Double)] {
        let centre = map.point(quad.center)
        let band = 0.012 * CGFloat(min(map.width, map.height))
        var samples: [(Double, Double, Double)] = []
        for i in 0..<4 {
            let p = quad.corners[i], q = quad.corners[(i + 1) % 4]
            guard !DocumentCrop.isAlongFrame(p, q) else { continue }
            let start = map.point(p), end = map.point(q)
            let length = hypot(end.x - start.x, end.y - start.y)
            guard length > 0 else { continue }
            var normal = CGPoint(x: -(end.y - start.y) / length, y: (end.x - start.x) / length)
            let middle = CGPoint(x: (start.x + end.x) / 2, y: (start.y + end.y) / 2)
            if normal.x * (centre.x - middle.x) + normal.y * (centre.y - middle.y) > 0 { normal = CGPoint(x: -normal.x, y: -normal.y) }
            for stepIndex in 0..<24 {
                let t = 0.15 + 0.7 * CGFloat(stepIndex) / 23
                let at = CGPoint(x: start.x + (end.x - start.x) * t, y: start.y + (end.y - start.y) * t)
                guard let inside = map.value(CGPoint(x: at.x - normal.x * band, y: at.y - normal.y * band)),
                      let outside = map.value(CGPoint(x: at.x + normal.x * band, y: at.y + normal.y * band)),
                      ColorMap.distance(inside, outside) >= step else { continue }
                samples.append(outside)
            }
        }
        return samples
    }

    /// Đường thẳng bền với điểm lạc qua các chỗ đo: độ dốc trung vị của các cặp đủ xa nhau, rồi trung vị phần dư.
    private static func fitted(_ readings: [(position: CGFloat, depth: CGFloat)]) -> (offset: CGFloat, slope: CGFloat)? {
        guard let first = readings.first, let last = readings.last, last.position > first.position else { return nil }
        let span = last.position - first.position
        var slopes: [CGFloat] = []
        for i in readings.indices {
            for j in (i + 1)..<readings.count where readings[j].position - readings[i].position >= span * 0.2 {
                slopes.append((readings[j].depth - readings[i].depth) / (readings[j].position - readings[i].position))
            }
        }
        guard let slope = median(slopes), let offset = median(readings.map { $0.depth - slope * $0.position }) else { return nil }
        return (offset, slope)
    }

    private static func median(_ values: [CGFloat]) -> CGFloat? {
        guard !values.isEmpty else { return nil }
        let sorted = values.sorted()
        return sorted.count % 2 == 1 ? sorted[sorted.count / 2] : (sorted[sorted.count / 2 - 1] + sorted[sorted.count / 2]) / 2
    }
}
