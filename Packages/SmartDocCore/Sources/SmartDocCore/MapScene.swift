import CoreGraphics
import CoreText
import Foundation

/// Một tờ bản đồ đã dựng sẵn để vẽ: nét gom theo màu, độ dày, kiểu nét và ô lưới (để bỏ qua phần ngoài màn hình), chữ đã
/// đổi sang Unicode và dựng thành dòng CoreText. Dựng ở luồng nền một lần cho mỗi tờ; vẽ chỉ còn đổ đường có sẵn. Bản Mac
/// và iPhone vẽ cùng một cảnh; cảnh không giữ gì đổi được nên vẽ được từ nhiều luồng một lúc (các ô của iPhone).
///
/// Toạ độ trong cảnh là toạ độ của file trừ `origin` (góc dưới trái của tờ), để số nhỏ khi vẽ: toạ độ VN-2000 cỡ hàng triệu
/// mét, nhân với tỉ lệ phóng thì mất độ chính xác ở phần vẽ của hệ thống.
public final class MapScene: @unchecked Sendable {
    public struct Stroke {
        public let level: Int
        public let color: Int
        public let weight: Int
        public let style: Int
        public let path: CGPath
        public let box: CGRect
    }

    public struct Label {
        public let level: Int
        public let line: CTLine
        /// Điểm gốc (góc dưới trái của dòng chữ sau khi tính căn lề), toạ độ cảnh.
        public let origin: CGPoint
        /// Tỉ lệ từ cỡ chữ dựng sẵn ra mét.
        public let scale: CGFloat
        public let rotation: CGFloat
        /// Chiều cao chữ, mét: dưới vài điểm ảnh trên màn hình thì không vẽ.
        public let height: CGFloat
        public let color: Int
        public let box: CGRect
    }

    public let origin: MapPoint
    /// Khung tờ, toạ độ cảnh.
    public let bounds: CGRect
    public let strokes: [Stroke]
    public let labels: [Label]
    public let palette: [UInt32]
    public let elementCount: Int
    /// Các level có phần tử, kèm tên (nếu file có) và số phần tử, theo số level.
    public let levels: [LevelInfo]
    /// Level file đang để tắt: mở tờ là tắt sẵn như trong MicroStation.
    public let hiddenLevels: Set<Int>

    public struct LevelInfo: Identifiable, Hashable, Sendable {
        public var id: Int { number }
        public let number: Int
        public let name: String?
        public let count: Int
    }

    /// Cỡ chữ dựng sẵn; khi vẽ phóng theo chiều cao chữ của file.
    private static let nominalSize: CGFloat = 12
    /// Chiều cao chữ hoa của Arial so với cỡ chữ: MicroStation đo chiều cao chữ theo chữ hoa.
    private static let capRatio: CGFloat = 0.716

    public init(drawing: DgnDrawing) {
        let core = Self.contentBounds(drawing)
        let rect = core.isEmpty ? MapRect(minX: 0, minY: 0, maxX: 1, maxY: 1) : core
        origin = MapPoint(rect.minX, rect.minY)
        bounds = CGRect(x: 0, y: 0, width: max(rect.width, 1), height: max(rect.height, 1))
        palette = drawing.colorTable ?? MapPalette.microStation
        elementCount = drawing.elements.count

        // Ô lưới 16×16 trên cạnh dài của tờ: tờ địa chính vài trăm mét thì mỗi ô vài chục mét, đủ để bỏ phần ngoài màn hình
        // mà không chia nét quá vụn.
        let cell = max(bounds.width, bounds.height) / 16
        struct Key: Hashable { let level, color, weight, style, cx, cy: Int }
        var counts: [Int: Int] = [:]
        var paths: [Key: CGMutablePath] = [:]
        var boxes: [Key: CGRect] = [:]
        var labels: [Label] = []
        let ox = origin.x, oy = origin.y
        let font = CTFontCreateWithName("Arial" as CFString, Self.nominalSize, nil)

        func local(_ p: MapPoint) -> CGPoint { CGPoint(x: p.x - ox, y: p.y - oy) }

        for element in drawing.elements {
            counts[element.level, default: 0] += 1
            switch element.geometry {
            case .polyline(let points), .polygon(let points):
                guard let first = points.first else { continue }
                let path: CGMutablePath
                var box = CGRect(origin: local(first), size: .zero)
                for p in points.dropFirst() { box = box.union(CGRect(origin: local(p), size: .zero)) }
                let key = Key(level: element.level, color: element.color, weight: element.weight, style: element.style,
                              cx: Int(box.midX / cell), cy: Int(box.midY / cell))
                if let existing = paths[key] { path = existing } else { path = CGMutablePath(); paths[key] = path }
                boxes[key] = boxes[key].map { $0.union(box) } ?? box
                path.move(to: local(first))
                for p in points.dropFirst() { path.addLine(to: local(p)) }
                if case .polygon = element.geometry, points.count > 2 { path.closeSubpath() }
            case .point(let p):
                let at = local(p)
                let key = Key(level: element.level, color: element.color, weight: element.weight, style: 0,
                              cx: Int(at.x / cell), cy: Int(at.y / cell))
                let path = paths[key] ?? CGMutablePath()
                paths[key] = path
                let dot = CGRect(x: at.x - 0.05, y: at.y - 0.05, width: 0.1, height: 0.1)
                path.addEllipse(in: dot)
                boxes[key] = boxes[key].map { $0.union(dot) } ?? dot
            case .text(let text):
                let string = VietnameseLegacyText.text(of: text)
                guard !string.isEmpty, text.height > 0 else { continue }
                let attributed = NSAttributedString(string: string, attributes: [.init(kCTFontAttributeName as String): font])
                let line = CTLineCreateWithAttributedString(attributed)
                let scale = CGFloat(text.height) / Self.capRatio / Self.nominalSize
                let width = CGFloat(CTLineGetTypographicBounds(line, nil, nil, nil)) * scale
                let height = CGFloat(text.height)
                let rotation = CGFloat(text.rotation)
                // Cả V7 lẫn V8 lưu góc dưới trái của chữ, bất kể mã căn lề.
                let start = local(text.origin)
                // Khung thô đủ để bỏ chữ ngoài màn hình: hình vuông bao cả dòng chữ dù xoay góc nào.
                let reach = max(width, height) * 1.5
                let box = CGRect(x: start.x - reach, y: start.y - reach, width: reach * 2, height: reach * 2)
                labels.append(Label(level: element.level, line: line, origin: start, scale: scale, rotation: rotation, height: height,
                                    color: element.color, box: box))
            }
        }
        strokes = paths.map { key, path in
            Stroke(level: key.level, color: key.color, weight: key.weight, style: key.style, path: path.copy() ?? path,
                   box: boxes[key] ?? .null)
        }
        // Nét dày vẽ sau để khung tờ, ranh chính nằm trên nét mảnh.
        .sorted { ($0.weight, $0.color) < ($1.weight, $1.color) }
        self.labels = labels
        levels = counts.keys.sorted().map { LevelInfo(number: $0, name: drawing.levelNames[$0], count: counts[$0] ?? 0) }
        hiddenLevels = drawing.hiddenLevels
    }

    /// Khung của phần chính bản vẽ, để "xem cả tờ" và gốc toạ độ của cảnh không bị phần tử lạc kéo đi. Tờ thật có vài cụm
    /// nằm xa khung tờ (phần tử gần gốc thiết kế, cách hàng triệu mét; ký hiệu vẽ nháp cách vài trăm mét). Chia vùng thành
    /// lưới 64 × 64 theo điểm đầu của từng phần tử, nối các ô có phần tử cách nhau không quá hai ô thành cụm, lấy cụm đông
    /// nhất cùng các cụm có ít nhất 15 % số phần tử của nó.
    public static func contentBounds(_ drawing: DgnDrawing) -> MapRect {
        var anchors: [MapPoint] = []
        anchors.reserveCapacity(drawing.elements.count)
        for element in drawing.elements {
            let p: MapPoint?
            switch element.geometry {
            case .polyline(let points), .polygon(let points): p = points.first
            case .text(let text): p = text.origin
            case .point(let point): p = point
            }
            if let p, p.x.isFinite, p.y.isFinite { anchors.append(p) }
        }
        guard anchors.count >= 20 else { return drawing.bounds }
        // Bỏ trước 0,2 % mỗi phía theo từng trục để lưới không trải theo vài điểm cách hàng triệu mét.
        let xs = anchors.map(\.x).sorted(), ys = anchors.map(\.y).sorted()
        let low = anchors.count / 500, high = anchors.count - 1 - anchors.count / 500
        let core = MapRect(minX: xs[low], minY: ys[low], maxX: xs[high], maxY: ys[high]).insetBy(1)
        let n = 64
        let cellW = core.width / Double(n), cellH = core.height / Double(n)
        func cell(_ p: MapPoint) -> Int? {
            guard core.contains(p) else { return nil }
            let cx = min(n - 1, Int((p.x - core.minX) / cellW)), cy = min(n - 1, Int((p.y - core.minY) / cellH))
            return cy * n + cx
        }
        var counts = [Int](repeating: 0, count: n * n)
        for p in anchors { if let c = cell(p) { counts[c] += 1 } }
        var component = [Int](repeating: -1, count: n * n)
        var sizes: [Int] = []
        for start in counts.indices where counts[start] > 0 && component[start] < 0 {
            let id = sizes.count
            var total = 0
            var stack = [start]
            component[start] = id
            while let c = stack.popLast() {
                total += counts[c]
                let cx = c % n, cy = c / n
                for dy in -2...2 {
                    for dx in -2...2 {
                        let x = cx + dx, y = cy + dy
                        guard x >= 0, y >= 0, x < n, y < n else { continue }
                        let other = y * n + x
                        if counts[other] > 0, component[other] < 0 {
                            component[other] = id
                            stack.append(other)
                        }
                    }
                }
            }
            sizes.append(total)
        }
        guard let biggest = sizes.max(), biggest > 0 else { return core }
        let kept = Set(sizes.indices.filter { sizes[$0] * 100 >= biggest * 15 })
        var rect = MapRect.empty
        for p in anchors {
            if let c = cell(p), kept.contains(component[c]) { rect.include(p) }
        }
        guard !rect.isEmpty else { return core }
        // Điểm đầu chỉ là một góc của đường: nới theo cả đường (khung tờ, lưới) của các phần tử bắt đầu gần cụm đã giữ
        // (kể cả ở mép, chỗ lưới trên đã cắt 0,2 %), trừ đường dài bất thường (nối tới phần tử lạc).
        let limit = max(rect.width, rect.height) * 2
        let near = rect.insetBy(max(rect.width, rect.height) * 0.15)
        var full = rect
        for element in drawing.elements {
            switch element.geometry {
            case .polyline(let points), .polygon(let points):
                guard let first = points.first, near.contains(first) else { continue }
                let box = MapRect(points: points)
                if box.width < limit, box.height < limit { full = full.union(box) }
            case .text(let text):
                if near.contains(text.origin) { full.include(text.origin) }
            case .point(let point):
                if near.contains(point) { full.include(point) }
            }
        }
        return full.insetBy(max(full.width, full.height) * 0.02 + 1)
    }

    public func local(_ point: MapPoint) -> CGPoint { CGPoint(x: point.x - origin.x, y: point.y - origin.y) }
    public func world(_ point: CGPoint) -> MapPoint { MapPoint(point.x + origin.x, point.y + origin.y) }

    public func localRect(_ rect: MapRect) -> CGRect {
        CGRect(x: rect.minX - origin.x, y: rect.minY - origin.y, width: rect.width, height: rect.height)
    }

    public func path(for ring: [MapPoint]) -> CGPath? {
        guard let first = ring.first, ring.count > 2 else { return nil }
        let path = CGMutablePath()
        path.move(to: local(first))
        for p in ring.dropFirst() { path.addLine(to: local(p)) }
        path.closeSubpath()
        return path
    }
}

/// Màu của bản đồ. Bảng mặc định theo MicroStation: 8 màu chính, xám, rồi các sắc độ lặp lại. Tờ có bảng màu riêng thì
/// dùng bảng của tờ.
public enum MapPalette {
    public static let microStation: [UInt32] = {
        let primaries: [UInt32] = [0xFFFFFF, 0x0000FF, 0x00FF00, 0xFF0000, 0xFFFF00, 0xFF00FF, 0xFF7F00, 0x00FFFF]
        var table = primaries
        table += [0x404040, 0xC0C0C0, 0xFE0060, 0xA0E000, 0x00FEA0, 0x8000A0, 0xB0B0B0, 0x00F0F0]
        // Từ 16: tám màu chính lặp lại, mỗi vòng tối dần.
        for index in 16..<256 {
            let base = primaries[index % 8]
            let factor = 1 - Double(index / 8 - 2) / 32
            func channel(_ shift: UInt32) -> UInt32 { UInt32(Double((base >> shift) & 0xFF) * factor) }
            table.append(channel(16) << 16 | channel(8) << 8 | channel(0))
        }
        return table
    }()

    /// Màu vẽ cho một chỉ số. Nền giấy (sáng): màu quá sáng sẫm lại để đọc được, trắng thành gần đen như bản in.
    public static func color(_ index: Int, in palette: [UInt32], darkBackground: Bool) -> CGColor {
        let rgb = palette.indices.contains(index) ? palette[index] : 0xFFFFFF
        var r = CGFloat((rgb >> 16) & 0xFF) / 255, g = CGFloat((rgb >> 8) & 0xFF) / 255, b = CGFloat(rgb & 0xFF) / 255
        if !darkBackground {
            let luminance = 0.2126 * r + 0.7152 * g + 0.0722 * b
            if luminance > 0.55 {
                let factor = 0.42 / luminance
                r *= factor; g *= factor; b *= factor
            }
            if rgb == 0xFFFFFF || luminance > 0.97 { (r, g, b) = (0.13, 0.13, 0.13) }
        } else if rgb == 0 {
            (r, g, b) = (0.85, 0.85, 0.85)
        }
        return CGColor(srgbRed: r, green: g, blue: b, alpha: 1)
    }

    /// Độ dày nét trên màn hình theo weight của MicroStation, điểm.
    public static func lineWidth(_ weight: Int) -> CGFloat { 0.7 + CGFloat(min(max(weight, 0), 15)) * 0.55 }

    /// Kiểu nét 1...7 của MicroStation, độ dài theo điểm màn hình.
    public static func dashes(_ style: Int) -> [CGFloat]? {
        switch style {
        case 1: return [1.5, 3]
        case 2: return [6, 3]
        case 3: return [12, 4]
        case 4: return [10, 3, 2, 3]
        case 5: return [4, 3]
        case 6: return [10, 3, 2, 3, 2, 3]
        case 7: return [14, 3, 5, 3]
        default: return nil
        }
    }
}
