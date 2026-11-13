import Foundation

/// Đồ thị phẳng của các đoạn có thể là ranh thửa: gộp đầu mút trong dung sai, tách đoạn ở chỗ giao nhau, chỗ chữ T và
/// chỗ hai đoạn chồng nhau, rồi duyệt mặt bằng half-edge. Mỗi cạnh nhớ các level đã vẽ nó (mặt nạ bit), nên thử tổ hợp
/// level nào cũng chỉ phải duyệt mặt lại, không phải tìm giao điểm lại: điểm tách do level không dùng chỉ để lại đỉnh
/// bậc hai trên cạnh, không đổi hình mặt.
///
/// Toạ độ bên trong là toạ độ cục bộ (đã trừ `origin`) để phép nhân trong công thức diện tích không mất chính xác với
/// toạ độ VN-2000 cỡ triệu mét. Lưới không gian cho cả gộp đỉnh lẫn tìm giao, không có vòng O(n²).
struct CadastralPlanarGraph {
    struct Segment {
        var a: MapPoint
        var b: MapPoint
        var mask: UInt64
    }

    let origin: MapPoint
    let tolerance: Double
    private(set) var points: [MapPoint] = []
    private(set) var edgeA: [Int32] = []
    private(set) var edgeB: [Int32] = []
    private(set) var edgeMask: [UInt64] = []
    /// Danh sách half-edge đi ra của mỗi đỉnh, xếp theo góc tăng dần (ngược chiều kim đồng hồ). Half-edge `2e` đi
    /// A→B của cạnh `e`, `2e+1` đi B→A.
    private var adjacencyStart: [Int32] = []
    private var adjacency: [Int32] = []
    private var positionInAdjacency: [Int32] = []

    var edgeCount: Int { edgeA.count }

    /// `segments` tính bằng mét trong toạ độ của bản vẽ; `tolerance` là khoảng gộp đầu mút và bắt chữ T.
    init(segments: [Segment], origin: MapPoint, tolerance: Double = 0.01) {
        self.origin = origin
        self.tolerance = tolerance
        var snapper = VertexSnapper(tolerance: tolerance)

        // 1. Đầu mút về đỉnh chung.
        var segA: [Int32] = [], segB: [Int32] = [], segMask: [UInt64] = []
        segA.reserveCapacity(segments.count)
        segB.reserveCapacity(segments.count)
        segMask.reserveCapacity(segments.count)
        for segment in segments {
            let a = snapper.snap(segment.a - origin), b = snapper.snap(segment.b - origin)
            if a == b { continue }
            segA.append(a)
            segB.append(b)
            segMask.append(segment.mask)
        }

        // 2. Tìm chỗ tách trên lưới ô vuông.
        var splitSegment: [Int32] = [], splitParameter: [Double] = [], splitVertex: [Int32] = []
        if !segA.isEmpty {
            var lengths: [Double] = []
            lengths.reserveCapacity(segA.count)
            for index in segA.indices {
                lengths.append(snapper.points[Int(segA[index])].distance(to: snapper.points[Int(segB[index])]))
            }
            lengths.sort()
            let cell = min(max(lengths[lengths.count / 2] * 2, 2), 50)
            let grid = SegmentGrid(cell: cell, tolerance: tolerance)
            var entries: [SegmentGrid.Entry] = []
            entries.reserveCapacity(segA.count * 4)
            for index in segA.indices {
                grid.cells(snapper.points[Int(segA[index])], snapper.points[Int(segB[index])]) { key in
                    entries.append(SegmentGrid.Entry(key: key, segment: Int32(index)))
                }
            }
            entries.sort { $0.key < $1.key || ($0.key == $1.key && $0.segment < $1.segment) }
            let tol2 = tolerance * tolerance
            var start = 0
            while start < entries.count {
                var end = start + 1
                while end < entries.count && entries[end].key == entries[start].key { end += 1 }
                let key = entries[start].key
                if end - start > 1 {
                    for i in start..<(end - 1) {
                        let s = Int(entries[i].segment)
                        let sa = segA[s], sb = segB[s]
                        let p = snapper.points[Int(sa)], q = snapper.points[Int(sb)]
                        for j in (i + 1)..<end {
                            let t = Int(entries[j].segment)
                            let ta = segA[t], tb = segB[t]
                            let r = snapper.points[Int(ta)], u = snapper.points[Int(tb)]
                            if max(r.x, u.x) < min(p.x, q.x) - tolerance || min(r.x, u.x) > max(p.x, q.x) + tolerance
                                || max(r.y, u.y) < min(p.y, q.y) - tolerance
                                || min(r.y, u.y) > max(p.y, q.y) + tolerance { continue }
                            // Đầu mút của đoạn này nằm trên thân đoạn kia: chữ T hoặc chồng nhau. Mỗi chỗ chạm chỉ
                            // xét ở ô chứa đầu mút, nên không ghi trùng giữa các ô.
                            func touch(_ vertex: Int32, _ point: MapPoint, _ segment: Int, _ from: Int32, _ to: Int32,
                                       _ a: MapPoint, _ b: MapPoint) {
                                guard vertex != from, vertex != to, grid.key(point) == key,
                                      let parameter = Self.projection(point, a, b, tol2: tol2) else { return }
                                splitSegment.append(Int32(segment))
                                splitParameter.append(parameter)
                                splitVertex.append(vertex)
                            }
                            touch(ta, r, s, sa, sb, p, q)
                            touch(tb, u, s, sa, sb, p, q)
                            touch(sa, p, t, ta, tb, r, u)
                            touch(sb, q, t, ta, tb, r, u)
                            // Cắt nhau thật ở giữa hai đoạn.
                            if sa == ta || sa == tb || sb == ta || sb == tb { continue }
                            guard let (along, across) = Self.crossing(p, q, r, u) else { continue }
                            let x = MapPoint(p.x + (q.x - p.x) * along, p.y + (q.y - p.y) * along)
                            guard grid.key(x) == key else { continue }
                            let lengthS = p.distance(to: q), lengthT = r.distance(to: u)
                            let margin = tolerance * 0.5
                            guard along * lengthS > margin, (1 - along) * lengthS > margin,
                                  across * lengthT > margin, (1 - across) * lengthT > margin else { continue }
                            let vertex = snapper.snap(x)
                            splitSegment.append(Int32(s))
                            splitParameter.append(along)
                            splitVertex.append(vertex)
                            splitSegment.append(Int32(t))
                            splitParameter.append(across)
                            splitVertex.append(vertex)
                        }
                    }
                }
                start = end
            }
        }

        // 3. Tách đoạn thành cạnh, bỏ cạnh trùng (giữ hợp các level).
        var order = Array(splitSegment.indices)
        order.sort { splitSegment[$0] < splitSegment[$1]
            || (splitSegment[$0] == splitSegment[$1] && splitParameter[$0] < splitParameter[$1]) }
        var edgeIndex: [Int64: Int32] = [:]
        edgeIndex.reserveCapacity(segA.count * 2)
        var edgeA: [Int32] = [], edgeB: [Int32] = [], edgeMask: [UInt64] = []
        func addEdge(_ a: Int32, _ b: Int32, _ mask: UInt64) {
            if a == b { return }
            let key = Int64(min(a, b)) << 32 | Int64(max(a, b))
            if let existing = edgeIndex[key] {
                edgeMask[Int(existing)] |= mask
            } else {
                edgeIndex[key] = Int32(edgeA.count)
                edgeA.append(a)
                edgeB.append(b)
                edgeMask.append(mask)
            }
        }
        var cursor = 0
        for s in segA.indices {
            var previous = segA[s]
            while cursor < order.count && Int(splitSegment[order[cursor]]) == s {
                let vertex = splitVertex[order[cursor]]
                addEdge(previous, vertex, segMask[s])
                previous = vertex
                cursor += 1
            }
            addEdge(previous, segB[s], segMask[s])
        }

        self.points = snapper.points
        self.edgeA = edgeA
        self.edgeB = edgeB
        self.edgeMask = edgeMask
        buildAdjacency()
    }

    private mutating func buildAdjacency() {
        let vertexCount = points.count
        var degree = [Int32](repeating: 0, count: vertexCount + 1)
        for e in edgeA.indices {
            degree[Int(edgeA[e])] += 1
            degree[Int(edgeB[e])] += 1
        }
        var start = [Int32](repeating: 0, count: vertexCount + 1)
        for v in 0..<vertexCount { start[v + 1] = start[v] + degree[v] }
        var fill = start
        var adjacency = [Int32](repeating: 0, count: edgeA.count * 2)
        for e in edgeA.indices {
            let a = Int(edgeA[e]), b = Int(edgeB[e])
            adjacency[Int(fill[a])] = Int32(2 * e)
            fill[a] += 1
            adjacency[Int(fill[b])] = Int32(2 * e + 1)
            fill[b] += 1
        }
        var angles = [Double](repeating: 0, count: edgeA.count * 2)
        for h in 0..<(edgeA.count * 2) {
            let from = points[Int(origin(of: h))], to = points[Int(target(of: h))]
            angles[h] = atan2(to.y - from.y, to.x - from.x)
        }
        var position = [Int32](repeating: 0, count: edgeA.count * 2)
        for v in 0..<vertexCount {
            let lower = Int(start[v]), upper = Int(start[v + 1])
            if upper - lower > 1 {
                adjacency[lower..<upper].sort { angles[Int($0)] < angles[Int($1)] }
            }
            for k in lower..<upper { position[Int(adjacency[k])] = Int32(k) }
        }
        self.adjacencyStart = start
        self.adjacency = adjacency
        self.positionInAdjacency = position
    }

    @inline(__always) private func origin(of half: Int) -> Int32 { half & 1 == 0 ? edgeA[half >> 1] : edgeB[half >> 1] }
    @inline(__always) private func target(of half: Int) -> Int32 { half & 1 == 0 ? edgeB[half >> 1] : edgeA[half >> 1] }

    /// Các mặt kín (vòng ngược chiều kim đồng hồ) khi chỉ dùng cạnh của các level trong `mask`. Cạnh treo (đầu cụt) bị
    /// tỉa trước nên vòng không có gai.
    func faces(mask: UInt64) -> CadastralFaces {
        let edgeCount = edgeA.count
        var active = [Bool](repeating: false, count: edgeCount)
        var degree = [Int32](repeating: 0, count: points.count)
        for e in 0..<edgeCount where edgeMask[e] & mask != 0 {
            active[e] = true
            degree[Int(edgeA[e])] += 1
            degree[Int(edgeB[e])] += 1
        }
        // Tỉa đỉnh bậc một cho tới khi hết.
        var stack: [Int32] = []
        for v in points.indices where degree[v] == 1 { stack.append(Int32(v)) }
        while let v = stack.popLast() {
            guard degree[Int(v)] == 1 else { continue }
            for k in Int(adjacencyStart[Int(v)])..<Int(adjacencyStart[Int(v) + 1]) {
                let half = Int(adjacency[k]), e = half >> 1
                guard active[e] else { continue }
                active[e] = false
                degree[Int(v)] -= 1
                let other = target(of: half)
                degree[Int(other)] -= 1
                if degree[Int(other)] == 1 { stack.append(other) }
                break
            }
        }

        var visited = [Bool](repeating: false, count: edgeCount * 2)
        var ringStart: [Int32] = [0], ringVertices: [Int32] = [], areas: [Double] = []
        var cycle: [Int32] = []
        for startHalf in 0..<(edgeCount * 2) where active[startHalf >> 1] && !visited[startHalf] {
            cycle.removeAll(keepingCapacity: true)
            var half = startHalf
            var twiceArea = 0.0
            var guardCount = 0
            repeat {
                visited[half] = true
                let from = origin(of: half)
                cycle.append(from)
                let a = points[Int(from)], b = points[Int(target(of: half))]
                twiceArea += a.x * b.y - b.x * a.y
                half = next(after: half, active: active)
                guardCount += 1
            } while half != startHalf && !visited[half] && guardCount <= edgeCount * 2
            guard half == startHalf, twiceArea > 0, cycle.count >= 3 else { continue }
            ringVertices.append(contentsOf: cycle)
            ringStart.append(Int32(ringVertices.count))
            areas.append(twiceArea / 2)
        }
        return CadastralFaces(points: points, ringStart: ringStart, ringVertices: ringVertices, areas: areas)
    }

    /// Half-edge kế tiếp quanh mặt bên trái: tới đỉnh đích, quay theo chiều kim đồng hồ từ cạnh vừa đi tới cạnh còn dùng
    /// đầu tiên.
    @inline(__always) private func next(after half: Int, active: [Bool]) -> Int {
        let twin = half ^ 1
        let vertex = Int(origin(of: twin))
        let lower = Int(adjacencyStart[vertex]), upper = Int(adjacencyStart[vertex + 1])
        var k = Int(positionInAdjacency[twin])
        for _ in lower..<upper {
            k -= 1
            if k < lower { k = upper - 1 }
            let candidate = Int(adjacency[k])
            if active[candidate >> 1] { return candidate }
        }
        return twin
    }

    // MARK: - Hình học

    /// Tham số chiếu của `point` lên thân đoạn a–b khi điểm cách đoạn không quá dung sai và không rơi vào hai đầu.
    private static func projection(_ point: MapPoint, _ a: MapPoint, _ b: MapPoint, tol2: Double) -> Double? {
        let dx = b.x - a.x, dy = b.y - a.y
        let length2 = dx * dx + dy * dy
        guard length2 > 0 else { return nil }
        let t = ((point.x - a.x) * dx + (point.y - a.y) * dy) / length2
        guard t > 0, t < 1 else { return nil }
        let px = a.x + dx * t - point.x, py = a.y + dy * t - point.y
        guard px * px + py * py <= tol2 else { return nil }
        // Quá sát đầu mút thì coi như đã gộp với đầu mút.
        let along = t * t * length2, rest = (1 - t) * (1 - t) * length2
        guard along > tol2, rest > tol2 else { return nil }
        return t
    }

    /// Tham số giao của hai đoạn p–q và r–u khi chúng cắt nhau thật (không song song).
    private static func crossing(_ p: MapPoint, _ q: MapPoint, _ r: MapPoint, _ u: MapPoint) -> (Double, Double)? {
        let d1x = q.x - p.x, d1y = q.y - p.y, d2x = u.x - r.x, d2y = u.y - r.y
        let denominator = d1x * d2y - d1y * d2x
        let scale = (abs(d1x) + abs(d1y)) * (abs(d2x) + abs(d2y))
        guard abs(denominator) > scale * 1e-12, scale > 0 else { return nil }
        let wx = r.x - p.x, wy = r.y - p.y
        let along = (wx * d2y - wy * d2x) / denominator
        let across = (wx * d1y - wy * d1x) / denominator
        guard along > 0, along < 1, across > 0, across < 1 else { return nil }
        return (along, across)
    }
}

/// Gộp điểm gần nhau thành một đỉnh, tra bằng ô vuông cạnh bằng dung sai.
private struct VertexSnapper {
    let tolerance: Double
    private(set) var points: [MapPoint] = []
    private var head: [Int64: Int32] = [:]
    private var nextInCell: [Int32] = []

    init(tolerance: Double) {
        self.tolerance = tolerance
    }

    @inline(__always) private func key(_ x: Int64, _ y: Int64) -> Int64 { x << 32 ^ (y & 0xFFFF_FFFF) }

    mutating func snap(_ point: MapPoint) -> Int32 {
        let cx = Int64((point.x / tolerance).rounded(.down)), cy = Int64((point.y / tolerance).rounded(.down))
        var best: Int32 = -1
        var bestDistance = tolerance * tolerance
        for dx in -1...1 {
            for dy in -1...1 {
                var vertex = head[key(cx + Int64(dx), cy + Int64(dy))] ?? -1
                while vertex >= 0 {
                    let other = points[Int(vertex)]
                    let distance = (other.x - point.x) * (other.x - point.x) + (other.y - point.y) * (other.y - point.y)
                    if distance <= bestDistance {
                        bestDistance = distance
                        best = vertex
                    }
                    vertex = nextInCell[Int(vertex)]
                }
            }
        }
        if best >= 0 { return best }
        let index = Int32(points.count)
        points.append(point)
        let cellKey = key(cx, cy)
        nextInCell.append(head[cellKey] ?? -1)
        head[cellKey] = index
        return index
    }
}

/// Lưới ô vuông để tìm cặp đoạn có thể chạm nhau: mỗi đoạn (dày thêm dung sai) ghi vào mọi ô nó đi qua.
private struct SegmentGrid {
    struct Entry {
        var key: Int64
        var segment: Int32
    }

    let cell: Double
    let tolerance: Double

    @inline(__always) func key(_ point: MapPoint) -> Int64 {
        key(Int64((point.x / cell).rounded(.down)), Int64((point.y / cell).rounded(.down)))
    }

    @inline(__always) func key(_ x: Int64, _ y: Int64) -> Int64 { x << 32 ^ (y & 0xFFFF_FFFF) }

    func cells(_ p: MapPoint, _ q: MapPoint, _ body: (Int64) -> Void) {
        let minX = min(p.x, q.x) - tolerance, maxX = max(p.x, q.x) + tolerance
        let firstColumn = Int64((minX / cell).rounded(.down)), lastColumn = Int64((maxX / cell).rounded(.down))
        let dx = q.x - p.x
        for column in firstColumn...lastColumn {
            let x0 = max(minX, Double(column) * cell) - tolerance
            let x1 = min(maxX, Double(column + 1) * cell) + tolerance
            var low: Double, high: Double
            if abs(dx) < 1e-12 {
                low = min(p.y, q.y)
                high = max(p.y, q.y)
            } else {
                let t0 = min(max((x0 - p.x) / dx, 0), 1), t1 = min(max((x1 - p.x) / dx, 0), 1)
                let y0 = p.y + (q.y - p.y) * t0, y1 = p.y + (q.y - p.y) * t1
                low = min(y0, y1)
                high = max(y0, y1)
            }
            low -= tolerance
            high += tolerance
            let firstRow = Int64((low / cell).rounded(.down)), lastRow = Int64((high / cell).rounded(.down))
            for row in firstRow...lastRow { body(key(column, row)) }
        }
    }
}

/// Các mặt kín của đồ thị: vòng đỉnh (toạ độ cục bộ), diện tích, và tra mặt nhỏ nhất chứa một điểm.
struct CadastralFaces {
    let points: [MapPoint]
    let ringStart: [Int32]
    let ringVertices: [Int32]
    let areas: [Double]
    private var boxes: [MapRect] = []
    private var grid: [Int64: [Int32]] = [:]
    private var cell: Double = 1

    init(points: [MapPoint], ringStart: [Int32], ringVertices: [Int32], areas: [Double]) {
        self.points = points
        self.ringStart = ringStart
        self.ringVertices = ringVertices
        self.areas = areas
        var boxes: [MapRect] = []
        boxes.reserveCapacity(areas.count)
        var total = 0.0
        for face in areas.indices {
            var box = MapRect.empty
            for k in Int(ringStart[face])..<Int(ringStart[face + 1]) { box.include(points[Int(ringVertices[k])]) }
            boxes.append(box)
            total += box.width + box.height
        }
        self.boxes = boxes
        // Ô lưới cỡ khung mặt trung bình, nhưng không nhỏ tới mức cả vùng bản vẽ quá 250 nghìn ô; mặt lớn ghi vào nhiều ô.
        var extent = MapRect.empty
        for box in boxes { extent = extent.union(box) }
        let cell = max(total / Double(max(areas.count, 1)), (extent.width * extent.height / 250_000).squareRoot(), 1)
        self.cell = cell
        var grid: [Int64: [Int32]] = [:]
        for face in areas.indices {
            let box = boxes[face]
            let x0 = Int64((box.minX / cell).rounded(.down)), x1 = Int64((box.maxX / cell).rounded(.down))
            let y0 = Int64((box.minY / cell).rounded(.down)), y1 = Int64((box.maxY / cell).rounded(.down))
            for x in x0...x1 {
                for y in y0...y1 { grid[x << 32 ^ (y & 0xFFFF_FFFF), default: []].append(Int32(face)) }
            }
        }
        self.grid = grid
    }

    var count: Int { areas.count }

    func box(_ face: Int) -> MapRect { boxes[face] }

    func ring(_ face: Int) -> [MapPoint] {
        (Int(ringStart[face])..<Int(ringStart[face + 1])).map { points[Int(ringVertices[$0])] }
    }

    /// Mặt nhỏ nhất chứa điểm (toạ độ cục bộ), nil khi điểm ở ngoài mọi mặt kín.
    func smallestFace(containing point: MapPoint) -> Int? {
        let key = Int64((point.x / cell).rounded(.down)) << 32 ^ (Int64((point.y / cell).rounded(.down)) & 0xFFFF_FFFF)
        guard let candidates = grid[key] else { return nil }
        var best: Int?
        var bestArea = Double.infinity
        for face in candidates {
            let index = Int(face)
            guard areas[index] < bestArea, boxes[index].contains(point), contains(index, point) else { continue }
            best = index
            bestArea = areas[index]
        }
        return best
    }

    func contains(_ face: Int, _ point: MapPoint) -> Bool {
        let lower = Int(ringStart[face]), upper = Int(ringStart[face + 1])
        var inside = false
        var j = upper - 1
        for i in lower..<upper {
            let a = points[Int(ringVertices[i])], b = points[Int(ringVertices[j])]
            if (a.y > point.y) != (b.y > point.y) {
                let x = a.x + (point.y - a.y) / (b.y - a.y) * (b.x - a.x)
                if point.x < x { inside.toggle() }
            }
            j = i
        }
        return inside
    }
}
