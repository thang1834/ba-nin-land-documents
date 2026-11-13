import CoreGraphics
import Foundation

/// Tìm biên ngoài của tờ giấy gần kín khung, trường hợp Vision bỏ qua vì dải nền chỉ dày vài pixel.
///
/// Mỗi cạnh được đọc từ mép khung đi vào và dừng ở chỗ sáng đầu tiên, nên khung in và nếp gấp giữa hai trang,
/// vốn nằm sâu hơn, không bao giờ được xét tới. Chỉ nền tối mới là bằng chứng: giấy trắng trên nắp máy quét
/// không cho biết mép ở đâu. Cạnh nào giấy sáng ngay từ pixel đầu thì coi như giấy chạm khung.
///
/// Mép giấy thật hơi cong nên không đường thẳng nào vừa bỏ hết nền vừa giữ hết giấy. Vì vậy tứ giác luôn bao trọn giấy,
/// còn phần nền cong nằm trong tứ giác được mô tả bằng đường viền để nơi gọi tự che.
enum ScanPaperEdges {
    /// Đủ để giữ dải 3 pixel trên ảnh rộng 2000. Ảnh lớn hơn thì dải cũng dày theo.
    private static let workingEdge = 2400
    private static let smallestEdge = 64
    /// Dưới mức này là nền. Lấy kênh sáng nhất để giấy đỏ hay xanh đậm vẫn là giấy, và cố định
    /// để lề giấy in màu ngoài khung in không bị coi là nền.
    private static let darkLimit = 0.28
    /// Phải sáng liền chừng này pixel mới là giấy, bụi trên nền không làm dừng lại.
    private static let brightRun = 3
    /// Mép giấy là bước nhảy gấp. Bóng đổ loang dần không phải bằng chứng.
    private static let smallestStep = 0.2
    /// Dải nền sâu hơn thế này có thể là một trang tối bị coi là nền, ảnh nền rộng đã có Vision lo.
    private static let deepestInset = 0.15
    /// Khoảng 5°, xa hơn không còn là "hơi xiên".
    private static let steepestSlope = 0.0875
    /// Các cạnh của một tờ giấy phải gần song song hoặc vuông góc, cạnh trùng khung tính là không xiên.
    private static let widestTiltGap = 0.06
    private static let scanlines = 240
    /// Phần đường đọc phải khớp mép đã làm mượt, kể cả những đường không đọc được.
    private static let agreement = 0.75
    /// Mép giấy được cong tới chừng này phần chiều dài cạnh so với đường thẳng khớp nhất. Bản quét đo được cong khoảng 0,5%.
    private static let widestBow = 0.012
    /// Vết tối hẹp hơn chừng này phần chiều dài cạnh là mực in chạm mép giấy, không phải nền.
    private static let shortestBackground = 0.05
    /// Đo vách dựng trên chừng này đường đọc liền nhau.
    private static let wallRun = 3
    /// Sai số đọc dưới một pixel: chấp nhận lấn nhẹ để khỏi chừa lại sợi nền.
    private static let hairline = 0.75
    /// Mép giấy lệch khỏi tứ giác ít hơn mức này thì tứ giác đã đủ, không cần đường viền.
    private static let contourGap = 1.5
    /// Phần đường đọc phải thấy dải nền thì cạnh mới được tính là có bằng chứng.
    private static let provenShare = 0.25
    /// Một cạnh tối có thể là băng in tràn lề, nên cần ít nhất hai cạnh.
    private static let provenSides = 2
    /// Giấy nằm xiên vượt khung quá mức này thì ảnh đã thiếu giấy, nắn cũng không ra hình đúng.
    private static let farthestOvershoot = 0.01
    /// Chừa ở góc giấy, phần chiều dài cạnh. Góc được nối thẳng tới góc tứ giác.
    private static let cornerShare = 0.005

    /// Tọa độ như `CropQuad`. Nil nghĩa là không đủ bằng chứng và nên giữ toàn ảnh.
    static func quad(in image: CGImage) -> CropQuad? {
        outline(in: image)?.quad
    }

    /// Tọa độ 0...1, gốc dưới bên trái, như `CropQuad`. Nil nghĩa là không đủ bằng chứng và nên giữ toàn ảnh.
    ///
    /// `quad` bao trọn giấy và nằm trong khung, cạnh giấy chạm khung trùng đúng mép ảnh nguồn.
    /// `contour` là mép giấy thật, đi theo chiều kim đồng hồ trên ảnh từ góc trên trái, không lặp lại điểm đầu.
    /// Chỉ che phần ngoài đường này, trong ảnh gốc trước khi nắn. Nil khi `quad` đã khớp mép giấy và không còn gì để che.
    static func outline(in image: CGImage) -> (quad: CropQuad, contour: [CGPoint]?)? {
        guard let map = BrightnessMap(image, maxEdge: workingEdge, smallestEdge: smallestEdge) else { return nil }

        // Lượt đầu đọc đoạn giữa của mỗi cạnh, nơi chắc chắn không lẫn nền của cạnh kề.
        var rough: [Side: Trace] = [:]
        for side in Side.allCases {
            let length = Double(map.length(side))
            guard let found = trace(side, from: length * deepestInset, to: length * (1 - deepestInset), in: map) else { return nil }
            rough[side] = found
        }
        // Lượt sau đọc tới sát hai cạnh kề, để đường viền đi gần hết chu vi.
        var traces: [Side: Trace] = [:]
        for side in Side.allCases {
            let length = Double(map.length(side))
            let (near, far) = side.neighbours
            guard let first = rough[near], let last = rough[far] else { return nil }
            let corner = max(cornerShare * length, 4)
            let start = first.deepest(over: map.length(near)) + corner
            let end = length - last.deepest(over: map.length(far)) - corner
            guard let found = trace(side, from: start, to: end, in: map) else { return nil }
            traces[side] = found
        }
        guard let left = traces[.left], let right = traces[.right], let top = traces[.top], let bottom = traces[.bottom] else { return nil }

        guard traces.values.filter(\.isProven).count >= provenSides else { return nil }
        let tilts = traces.map { $0.key.tilt(of: $0.value.straight) }
        guard let lowest = tilts.min(), let highest = tilts.max(), highest - lowest <= widestTiltGap else { return nil }

        let w = Double(map.width), h = Double(map.height)
        let reach = -farthestOvershoot...(1 + farthestOvershoot)
        let straight = corners(left.straight, right.straight, top.straight, bottom.straight, width: w, height: h)
        guard straight.allSatisfy({ reach.contains(Double($0.x)) && reach.contains(Double($0.y)) }) else { return nil }

        let outer = corners(left.outer, right.outer, top.outer, bottom.outer, width: w, height: h)
            .map { CGPoint(x: min(max($0.x, 0), 1), y: min(max($0.y, 0), 1)) }
        let quad = CropQuad(topLeft: outer[0], topRight: outer[1], bottomRight: outer[2], bottomLeft: outer[3])
        guard quad.isUsable else { return nil }

        guard traces.values.contains(where: \.isCurved) else { return (quad, nil) }
        func edge(_ side: Side, _ trace: Trace) -> [CGPoint] {
            trace.samples.map { side.point(position: $0.position, inset: $0.inset, width: w, height: h) }
        }
        let contour = [quad.topLeft] + edge(.top, top) + [quad.topRight] + edge(.right, right) + [quad.bottomRight]
            + edge(.bottom, bottom).reversed() + [quad.bottomLeft] + edge(.left, left).reversed()
        return (quad, contour)
    }

    /// Bốn góc trên trái, trên phải, dưới phải, dưới trái, chưa kéo về trong khung.
    private static func corners(_ left: Line, _ right: Line, _ top: Line, _ bottom: Line, width w: Double, height h: Double) -> [CGPoint] {
        // Hai cạnh đứng: x = a + b·y. Hai cạnh ngang: y = a + b·x.
        let leftLine = (a: left.offset, b: left.slope), rightLine = (a: w - right.offset, b: -right.slope)
        let topLine = (a: top.offset, b: top.slope), bottomLine = (a: h - bottom.offset, b: -bottom.slope)
        func corner(_ upright: (a: Double, b: Double), _ level: (a: Double, b: Double)) -> CGPoint {
            let x = (upright.a + upright.b * level.a) / (1 - upright.b * level.b)
            return CGPoint(x: x / w, y: 1 - (level.a + level.b * x) / h)
        }
        return [corner(leftLine, topLine), corner(rightLine, topLine), corner(rightLine, bottomLine), corner(leftLine, bottomLine)]
    }

    /// Đọc mép giấy dọc một cạnh. Nil khi cạnh này không cho câu trả lời rõ.
    private static func trace(_ side: Side, from start: Double, to end: Double, in map: BrightnessMap) -> Trace? {
        guard end > start else { return nil }
        let length = Double(map.length(side))
        let spacing = max((end - start) / Double(scanlines), 1)
        let positions = Array(stride(from: start, through: end, by: spacing))
        let readings = positions.map { reading(side, at: Int($0), in: map) }
        let radius = max(Int(shortestBackground * length / spacing) / 2, 1)
        // Mép giấy không dốc hơn giới hạn xiên, phần vượt quá sai số đọc là vách dựng.
        let wall = steepestSlope * Double(wallRun) * spacing + contourGap
        guard let levels = smoothed(readings, radius: radius, wall: wall) else { return nil }

        let tolerance = max(2, length * 0.002)
        let steady = zip(readings, levels).filter { read, level in read.map { abs($0 - level) <= tolerance } ?? false }.count
        guard Double(steady) >= agreement * Double(readings.count) else { return nil }

        let samples = zip(positions, levels).map { Sample(position: $0, inset: $1) }
        let outer = outerLine(of: samples, length: length)
        guard abs(outer.slope) <= steepestSlope else { return nil }
        func followsEdge(_ line: Line) -> Bool {
            let misses = samples.map { $0.miss(from: line) }.sorted()
            return misses[Int(Double(misses.count - 1) * 0.95)] <= max(widestBow * length, 3)
        }
        // Tiếp tuyến của phần cong giữa tờ giấy có thể lệch ở cả hai đầu.
        // Thử cả đường bao ngoài, với cùng giới hạn độ cong và độ nghiêng.
        let fitted = straightLine(through: samples, span: end - start, tolerance: tolerance)
        let straight: Line
        if followsEdge(fitted) {
            straight = fitted
        } else {
            guard followsEdge(outer) else { return nil }
            straight = outer
        }
        return Trace(samples: samples, straight: straight, outer: outer,
                     isProven: Double(samples.filter(\.seesBackground).count) >= provenShare * Double(samples.count),
                     isCurved: samples.contains { abs($0.inset - outer.inset(at: $0.position)) > contourGap })
    }

    /// Làm mượt mà không bao giờ đẩy mép sâu hơn vào giấy. Trung vị bỏ bụi và vết hẹp. Sau đó dải nền hẹp hơn
    /// `radius` về mỗi phía bị bỏ qua, rồi đến những đoạn có vách dựng, vì che mực in là mất nét in.
    private static func smoothed(_ readings: [Double?], radius: Int, wall: Double) -> [Double]? {
        guard readings.contains(where: { $0 != nil }) else { return nil }
        // Chỗ không đọc được lấy theo bên nông hơn trong hai đường đọc được gần nhất.
        var last: Double?
        let fromStart = readings.map { read -> Double in
            last = read ?? last
            return last ?? .infinity
        }
        last = nil
        let fromEnd = readings.reversed().map { read -> Double in
            last = read ?? last
            return last ?? .infinity
        }.reversed()
        let filled = zip(fromStart, fromEnd).map { min($0, $1) }

        func sliding(_ values: [Double], radius: Int, _ pick: (ArraySlice<Double>) -> Double) -> [Double] {
            values.indices.map { pick(values[max($0 - radius, 0)...min($0 + radius, values.count - 1)]) }
        }
        let middle = sliding(filled, radius: 2) { $0.sorted()[$0.count / 2] }
        let shallow = sliding(middle, radius: radius) { $0.min() ?? 0 }
        let opened = sliding(shallow, radius: radius) { $0.max() ?? 0 }

        // Vách có thể quay về bất cứ phía nào nên đi cả hai chiều.
        let forward = withoutWalledRuns(opened, wall: wall)
        let backward = withoutWalledRuns(opened.reversed(), wall: wall).reversed()
        return zip(forward, backward).map { min($0, $1) }
    }

    /// Mép giấy thật đi sâu dần, còn mực in chạm mép thì dựng đứng, dù vệt rộng bao nhiêu. Đoạn đi sâu bằng một vách và
    /// không tự thoải về mức cũ thì chưa chắc là nền, nên kéo về mức hai bên: thà còn sót nền hơn che mất mực.
    private static func withoutWalledRuns(_ levels: [Double], wall: Double) -> [Double] {
        var result = levels
        var index = wallRun
        while index < levels.count {
            let start = index - wallRun, base = levels[start]
            guard levels[index] - base > wall else {
                index += 1
                continue
            }
            // Cạnh phải có đủ phần nông như mức trước vách. Một đốm sáng trên nền không đủ để nghi cả dải nền.
            let share = Int((1 - agreement) * Double(levels.count))
            guard levels.filter({ $0 <= base + wall }).count >= share else {
                index += 1
                continue
            }
            // Một đầu thoải dài là đủ biết đây là mép cong bị ngắt, như cạnh chập chờn ở gần góc.
            let back = levels[index...].firstIndex { $0 <= base + wall }
            if let back, back - index >= share, levels[back - wallRun] - levels[back] <= wall {
                index = back
                continue
            }
            let end = back ?? levels.count
            let rejoin = back.map { levels[$0] } ?? base
            for i in (start + 1)..<end {
                result[i] = min(result[i], base + (rejoin - base) * Double(i - start) / Double(end - start))
            }
            index = max(end, index + 1)
        }
        return result
    }

    /// Đường thẳng khớp nhiều đường đọc nhất, để biết tờ giấy xiên bao nhiêu.
    private static func straightLine(through samples: [Sample], span: Double, tolerance: Double) -> Line {
        func score(_ line: Line) -> Double {
            samples.reduce(0) { sum, sample in
                let miss = sample.miss(from: line) / tolerance
                return sum + max(1 - miss * miss, 0)
            }
        }
        let dark = samples.filter(\.seesBackground)
        let seeds = stride(from: 0, to: dark.count, by: max(dark.count / 40, 1)).map { dark[$0] }
        var line = Line.frame
        var bestScore = score(line)
        for (index, first) in seeds.enumerated() {
            for second in seeds[(index + 1)...] {
                let run = second.position - first.position
                guard run >= span * 0.08 else { continue }
                let slope = (second.inset - first.inset) / run
                guard abs(slope) <= steepestSlope else { continue }
                let candidate = Line(offset: first.inset - slope * first.position, slope: slope)
                let candidateScore = score(candidate)
                if candidateScore > bestScore {
                    bestScore = candidateScore
                    line = candidate
                }
            }
        }
        return line
    }

    /// Đường thẳng gần giấy nhất mà không lấn vào giấy ở đâu trên cạnh, và không ra khỏi khung ở hai đầu.
    /// Nó phải tựa vào bao lồi dưới của các đường đọc, hoặc đi qua một đầu của mép khung.
    private static func outerLine(of samples: [Sample], length: Double) -> Line {
        guard samples.contains(where: \.seesBackground) else { return .frame }
        var hull: [Sample] = []
        for sample in samples {
            while let b = hull.last, hull.count >= 2 {
                let a = hull[hull.count - 2]
                guard (b.position - a.position) * (sample.inset - a.inset) <= (b.inset - a.inset) * (sample.position - a.position) else { break }
                hull.removeLast()
            }
            hull.append(sample)
        }
        var lines = zip(hull, hull.dropFirst()).map { a, b -> Line in
            let slope = (b.inset - a.inset) / (b.position - a.position)
            return Line(offset: a.inset - slope * a.position, slope: slope)
        }
        let fromStart = hull.map { $0.inset / $0.position }.min() ?? 0
        let fromEnd = hull.map { $0.inset / (length - $0.position) }.min() ?? 0
        lines += [Line(offset: 0, slope: fromStart), Line(offset: fromEnd * length, slope: -fromEnd)]
        func ends(_ line: Line) -> (start: Double, end: Double) { (line.inset(at: 0), line.inset(at: length)) }
        let best = lines.filter { ends($0).start >= 0 && ends($0).end >= 0 }
            .max { ends($0).start + ends($0).end < ends($1).start + ends($1).end } ?? .frame
        let start = ends(best).start > 0 ? ends(best).start + hairline : 0
        let end = ends(best).end > 0 ? ends(best).end + hairline : 0
        return Line(offset: start, slope: (end - start) / length)
    }

    /// Bề dày dải nền tại một đường đọc, tính bằng pixel. 0 là giấy chạm khung, nil là không thấy mép giấy.
    private static func reading(_ side: Side, at line: Int, in map: BrightnessMap) -> Double? {
        let limit = Int(Double(map.depth(side)) * deepestInset)
        var bright = 0
        for depth in 0..<limit {
            guard map.level(side, line: line, depth: depth) >= darkLimit else {
                bright = 0
                continue
            }
            bright += 1
            guard bright == brightRun else { continue }
            let first = depth - brightRun + 1
            return first == 0 ? 0 : step(side, line: line, firstBright: first, in: map)
        }
        return nil
    }

    /// Vị trí giữa bước nhảy tối sang sáng. Pixel `i` chiếm đoạn i...i+1, nên giá trị của nó nằm ở i + 0,5.
    private static func step(_ side: Side, line: Int, firstBright first: Int, in map: BrightnessMap) -> Double? {
        func level(_ depth: Int) -> Double { map.level(side, line: line, depth: depth) }
        let outside = (max(first - 3, 0)..<first).map(level)
        let inside = ((first + 1)...(first + 4)).map(level)
        let low = outside.reduce(0, +) / Double(outside.count), high = inside.reduce(0, +) / Double(inside.count)
        guard high - low >= smallestStep else { return nil }
        let middle = (low + high) / 2
        for depth in max(first, 1)...(first + 4) where level(depth) >= middle {
            let before = level(depth - 1), after = level(depth)
            guard after > before else { return Double(depth) }
            return Double(depth) - 0.5 + (middle - before) / (after - before)
        }
        return Double(first)
    }
}

private enum Side: CaseIterable {
    case left, right, top, bottom

    var neighbours: (Side, Side) {
        switch self {
        case .left, .right: return (.top, .bottom)
        case .top, .bottom: return (.left, .right)
        }
    }

    /// Góc xiên chung theo chiều kim đồng hồ, để so các cạnh với nhau.
    func tilt(of line: Line) -> Double {
        switch self {
        case .left, .bottom: return -line.slope
        case .right, .top: return line.slope
        }
    }

    /// Điểm cách mép khung `inset` pixel tại vị trí `position`, tọa độ 0...1 gốc dưới bên trái.
    func point(position: Double, inset: Double, width: Double, height: Double) -> CGPoint {
        switch self {
        case .left: return CGPoint(x: inset / width, y: 1 - position / height)
        case .right: return CGPoint(x: 1 - inset / width, y: 1 - position / height)
        case .top: return CGPoint(x: position / width, y: 1 - inset / height)
        case .bottom: return CGPoint(x: position / width, y: inset / height)
        }
    }
}

/// Bề dày dải nền theo vị trí dọc cạnh, tính bằng pixel.
private struct Line {
    var offset: Double
    var slope: Double

    static let frame = Line(offset: 0, slope: 0)

    func inset(at position: Double) -> Double { offset + slope * position }
    func deepest(over length: Int) -> Double { max(inset(at: 0), inset(at: Double(length)), 0) }
}

private struct Trace {
    /// Mép giấy đã làm mượt, theo thứ tự dọc cạnh.
    let samples: [Sample]
    /// Cho biết tờ giấy xiên bao nhiêu.
    let straight: Line
    /// Cạnh của tứ giác, không lấn vào giấy.
    let outer: Line
    let isProven: Bool
    let isCurved: Bool

    /// Chỗ dải nền sâu nhất, để cạnh kề không đọc nhầm vào dải nền này.
    func deepest(over length: Int) -> Double {
        max(samples.map(\.inset).max() ?? 0, straight.deepest(over: length))
    }
}

private struct Sample {
    let position: Double
    let inset: Double

    /// Mỏng hơn thế này thì coi như không có dải nền.
    var seesBackground: Bool { inset >= 1.5 }

    func miss(from line: Line) -> Double {
        abs(inset - line.inset(at: position))
    }
}

/// Độ sáng theo kênh mạnh nhất của từng pixel, hàng đầu là mép trên của ảnh.
private struct BrightnessMap {
    let width: Int
    let height: Int
    private let values: [UInt8]

    init?(_ image: CGImage, maxEdge: Int, smallestEdge: Int) {
        let scale = min(Double(maxEdge) / Double(max(image.width, image.height)), 1)
        let w = Int((Double(image.width) * scale).rounded()), h = Int((Double(image.height) * scale).rounded())
        guard min(w, h) >= smallestEdge, let space = CGColorSpace(name: CGColorSpace.sRGB) else { return nil }
        var rgba = [UInt8](repeating: 0, count: w * h * 4)
        let drawn: Bool = rgba.withUnsafeMutableBytes { bytes in
            guard let ctx = CGContext(data: bytes.baseAddress, width: w, height: h, bitsPerComponent: 8, bytesPerRow: w * 4,
                                      space: space, bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue) else { return false }
            ctx.interpolationQuality = .high
            ctx.draw(image, in: CGRect(x: 0, y: 0, width: w, height: h))
            return true
        }
        guard drawn else { return nil }
        var brightest = [UInt8](repeating: 0, count: w * h)
        rgba.withUnsafeBufferPointer { source in
            brightest.withUnsafeMutableBufferPointer { target in
                for i in target.indices {
                    target[i] = max(source[i * 4], source[i * 4 + 1], source[i * 4 + 2])
                }
            }
        }
        width = w
        height = h
        values = brightest
    }

    /// Độ dài dọc theo cạnh.
    func length(_ side: Side) -> Int {
        switch side {
        case .left, .right: return height
        case .top, .bottom: return width
        }
    }

    /// Độ sâu từ cạnh sang cạnh đối diện.
    func depth(_ side: Side) -> Int {
        switch side {
        case .left, .right: return width
        case .top, .bottom: return height
        }
    }

    /// Trung bình 5 đường liền nhau cho đỡ nhiễu. Dải nền chỉ nghiêng dưới 1 pixel trên từng ấy đường.
    func level(_ side: Side, line: Int, depth: Int) -> Double {
        let last = length(side) - 1
        var sum = 0
        for offset in -2...2 {
            let along = min(max(line + offset, 0), last)
            let index: Int
            switch side {
            case .left: index = along * width + depth
            case .right: index = along * width + (width - 1 - depth)
            case .top: index = depth * width + along
            case .bottom: index = (height - 1 - depth) * width + along
            }
            sum += Int(values[index])
        }
        return Double(sum) / (5 * 255)
    }
}
