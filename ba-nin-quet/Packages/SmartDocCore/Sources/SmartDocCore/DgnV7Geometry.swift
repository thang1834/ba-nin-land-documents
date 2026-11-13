import Foundation

// Phần hình học của bộ đọc DGN V7: đọc số kiểu VAX, phép đổi toạ độ nguyên (UOR) ra mét, chia cung/elip, B-spline và
// curve thành đoạn thẳng, nối thành phần của complex chain/shape thành một đường.

// MARK: - Đọc byte

/// Đọc số trong một file V7. Số nguyên 16 bit để little-endian; số nguyên 32 bit để kiểu VAX "middle-endian" (hai nửa
/// 16 bit little-endian, nửa cao trước); số thực là VAX D-float. Người gọi tự kiểm độ dài trước khi đọc.
struct DgnV7Bytes {
    let base: UnsafePointer<UInt8>
    let count: Int

    @inline(__always) func u8(_ offset: Int) -> UInt8 { base[offset] }

    @inline(__always) func u16(_ offset: Int) -> Int { Int(base[offset]) | Int(base[offset + 1]) << 8 }

    /// Số nguyên 32 bit kiểu VAX: byte 2, 3 là nửa thấp, byte 0, 1 là nửa cao.
    @inline(__always) func int32(_ offset: Int) -> Int32 {
        let value = UInt32(base[offset + 2]) | UInt32(base[offset + 3]) << 8
            | UInt32(base[offset]) << 16 | UInt32(base[offset + 1]) << 24
        return Int32(bitPattern: value)
    }

    /// Số nguyên 32 bit little-endian thường (shared cell lưu gốc đặt theo kiểu này).
    @inline(__always) func int32LE(_ offset: Int) -> Int32 {
        let value = UInt32(base[offset]) | UInt32(base[offset + 1]) << 8
            | UInt32(base[offset + 2]) << 16 | UInt32(base[offset + 3]) << 24
        return Int32(bitPattern: value)
    }

    /// Số thực VAX D-float (8 byte, bốn từ 16 bit little-endian, từ đầu chứa dấu, 8 bit mũ lệch 128 và phần định trị
    /// cao) đổi sang IEEE 754. Phần định trị VAX dài 55 bit, IEEE 52 bit: bỏ 3 bit thấp và giữ dấu vết của chúng ở bit
    /// cuối như dgnlib của GDAL, để số đọc ra trùng với GDAL từng bit.
    func double(_ offset: Int) -> Double {
        let w0 = UInt64(u16(offset)), w1 = UInt64(u16(offset + 2))
        let w2 = UInt64(u16(offset + 4)), w3 = UInt64(u16(offset + 6))
        let raw = w0 << 48 | w1 << 32 | w2 << 16 | w3
        let exponent = (raw >> 55) & 0xFF
        guard exponent != 0 else { return 0 }
        var fraction = (raw & ((1 << 55) - 1)) >> 3
        if raw & 7 != 0 { fraction |= 1 }
        let sign = raw & (1 << 63)
        return Double(bitPattern: sign | (exponent + 1023 - 129) << 52 | fraction)
    }
}

// MARK: - Phép đổi toạ độ

/// Phép biến đổi afin 2D: x' = a·x + b·y + tx, y' = c·x + d·y + ty. Đổi toạ độ nguyên của file ra mét, có ghép thêm
/// phép đặt của shared cell khi mở thành phần của nó.
struct DgnV7Affine: Equatable {
    var a: Double, b: Double, c: Double, d: Double, tx: Double, ty: Double

    @inline(__always) func apply(_ x: Double, _ y: Double) -> MapPoint {
        MapPoint(a * x + b * y + tx, c * x + d * y + ty)
    }

    /// Phép ghép: điểm đi qua `inner` trước rồi mới qua phép này.
    func after(_ inner: DgnV7Affine) -> DgnV7Affine {
        DgnV7Affine(a: a * inner.a + b * inner.c, b: a * inner.b + b * inner.d,
                    c: c * inner.a + d * inner.c, d: c * inner.b + d * inner.d,
                    tx: a * inner.tx + b * inner.ty + tx, ty: c * inner.tx + d * inner.ty + ty)
    }

    /// Hệ số co giãn trung bình (căn bậc hai của định thức): đổi chiều cao, chiều rộng chữ.
    var scale: Double { abs(a * d - b * c).squareRoot() }

    /// Độ giãn lớn nhất theo một hướng (giá trị kỳ dị lớn nhất): giữ sai lệch khi chia cung.
    var maxStretch: Double {
        let sum = a * a + b * b + c * c + d * d, det = a * d - b * c
        return ((sum + max(0, sum * sum - 4 * det * det).squareRoot()) / 2).squareRoot()
    }

    /// Góc xoay của trục x sau phép đổi, radian.
    var rotation: Double { atan2(c, a) }
}

// MARK: - Chia đường cong thành đoạn thẳng

enum DgnV7Stroke {
    /// Sai lệch lớn nhất giữa đường cong và đoạn thẳng thay nó, mét.
    static let tolerance = 0.01
    /// Cung nhỏ (ký hiệu, bản vẽ khổ giấy tính bằng cm) dùng sai lệch tương đối để vẫn tròn: 0,5% bán kính, khoảng 32
    /// đoạn một vòng.
    static let relativeTolerance = 0.005
    /// Chặn số đoạn của một phần tử, phòng số đọc từ file hỏng quá lớn.
    static let maxSegments = 20_000

    /// Bước góc tham số để dây cung lệch khỏi elip (bán trục lớn nhất `radius`, mét) không quá ngưỡng. Với điểm
    /// P(t) = tâm + cos t·u + sin t·v, dây cung bước h lệch tối đa h²/8·max|P''| và |P''| ≤ radius.
    static func step(radius: Double) -> Double {
        guard radius > 0, radius.isFinite else { return .pi / 4 }
        let allowed = min(tolerance, radius * relativeTolerance)
        return min((8 * allowed / radius).squareRoot(), .pi / 4)
    }

    /// Điểm của cung elip P(t) = tâm + cos t·u + sin t·v với t từ `start` quét `sweep` (radian), toạ độ nguyên của file
    /// đổi qua `transform`. Đủ vòng (`closed`) thì trả vòng kín không lặp điểm đầu. Trả rỗng khi số đọc ra không hợp lệ.
    static func ellipse(center: (Double, Double), u: (Double, Double), v: (Double, Double), start: Double,
                        sweep: Double, transform: DgnV7Affine, closed: Bool) -> [MapPoint] {
        let radius = max(hypot(u.0, u.1), hypot(v.0, v.1)) * transform.maxStretch
        guard radius.isFinite, start.isFinite, sweep.isFinite, center.0.isFinite, center.1.isFinite else { return [] }
        var segments = Int((abs(sweep) / step(radius: radius)).rounded(.up))
        segments = min(max(segments, closed ? 8 : 1), maxSegments)
        let count = closed ? segments : segments + 1
        var points: [MapPoint] = []
        points.reserveCapacity(count)
        for index in 0..<count {
            let t = start + sweep * Double(index) / Double(segments)
            let cosT = cos(t), sinT = sin(t)
            points.append(transform.apply(center.0 + cosT * u.0 + sinT * v.0, center.1 + cosT * u.1 + sinT * v.1))
        }
        return points
    }

    /// Đường B-spline bậc `order` (2...) qua các cực đã đổi ra mét (B-spline bất biến qua phép afin nên tính thẳng trên
    /// toạ độ mét). Đường hở dùng véc-tơ nút kẹp hai đầu với nút trong `interior` (rỗng hay sai số lượng thì chia đều);
    /// đường kín dùng nút đều tuần hoàn và trả vòng không lặp điểm đầu.
    static func bspline(poles: [MapPoint], order: Int, closed: Bool, interior: [Double]) -> [MapPoint] {
        guard poles.count >= 2 else { return poles }
        if closed {
            let degree = max(1, min(order, poles.count) - 1)
            let control = poles + poles.prefix(degree)
            let knots = (0..<(control.count + degree + 1)).map(Double.init)
            let samples = min(4096, max(32, poles.count * 16))
            let low = Double(degree), high = Double(control.count)
            return (0..<samples).map { index in
                deBoor(control, knots: knots, degree: degree, at: low + (high - low) * Double(index) / Double(samples))
            }
        }
        let k = max(2, min(order, poles.count))
        let degree = k - 1
        var knots = Array(repeating: 0.0, count: k)
        let inner = poles.count - k
        if interior.count == inner, interior.allSatisfy({ $0 > 0 && $0 < 1 }) {
            knots += interior.sorted()
        } else if inner > 0 {
            knots += (1...inner).map { Double($0) / Double(inner + 1) }
        }
        knots += Array(repeating: 1.0, count: k)
        let samples = min(4096, max(16, (inner + 1) * 16))
        return (0...samples).map { index in
            deBoor(poles, knots: knots, degree: degree, at: Double(index) / Double(samples))
        }
    }

    private static func deBoor(_ control: [MapPoint], knots: [Double], degree p: Int, at x: Double) -> MapPoint {
        // Khoảng nút i với knots[i] <= x < knots[i+1], trong miền [p, n-1].
        let n = control.count
        var span = p
        while span < n - 1 && knots[span + 1] <= x { span += 1 }
        var d = (0...p).map { control[$0 + span - p] }
        if p > 0 {
            for r in 1...p {
                for j in stride(from: p, through: r, by: -1) {
                    let left = knots[j + span - p], right = knots[j + 1 + span - r]
                    let alpha = right > left ? (x - left) / (right - left) : 0
                    d[j] = MapPoint(d[j - 1].x + alpha * (d[j].x - d[j - 1].x), d[j - 1].y + alpha * (d[j].y - d[j - 1].y))
                }
            }
        }
        return d[p]
    }

    /// Phần tử curve (loại 11): đường cong đi qua các điểm từ thứ ba tới thứ ba từ cuối, hai điểm đầu và hai điểm cuối
    /// chỉ định hướng tiếp tuyến. Nội suy Catmull-Rom, 8 đoạn giữa hai điểm liền nhau.
    static func curve(_ points: [MapPoint]) -> [MapPoint] {
        guard points.count >= 6 else { return points }
        var result: [MapPoint] = []
        for index in 2..<(points.count - 3) {
            let p0 = points[index - 1], p1 = points[index], p2 = points[index + 1], p3 = points[index + 2]
            for step in 0..<8 {
                let t = Double(step) / 8, t2 = t * t, t3 = t2 * t
                func blend(_ a: Double, _ b: Double, _ c: Double, _ d: Double) -> Double {
                    0.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t2 + (3 * b - a - 3 * c + d) * t3)
                }
                result.append(MapPoint(blend(p0.x, p1.x, p2.x, p3.x), blend(p0.y, p1.y, p2.y, p3.y)))
            }
        }
        result.append(points[points.count - 3])
        return result
    }

    /// Nối thành phần của complex chain/shape thành một đường theo thứ tự trong file. Thành phần có thể lưu ngược chiều
    /// (cung quét âm, đoạn vẽ ngược): đảo lại khi đầu cuối của nó gần điểm cuối đường đang nối hơn đầu đầu; điểm nối
    /// trùng chỉ giữ một.
    static func join(_ parts: [[MapPoint]]) -> [MapPoint] {
        let pieces = parts.filter { !$0.isEmpty }
        var result: [MapPoint] = []
        for (index, original) in pieces.enumerated() {
            var piece = original
            if result.isEmpty {
                if index + 1 < pieces.count, piece.count > 1 {
                    let next = pieces[index + 1]
                    let fromEnd = min(piece[piece.count - 1].distance(to: next[0]),
                                      piece[piece.count - 1].distance(to: next[next.count - 1]))
                    let fromStart = min(piece[0].distance(to: next[0]), piece[0].distance(to: next[next.count - 1]))
                    if fromStart < fromEnd - 1e-6 { piece.reverse() }
                }
                result = piece
                continue
            }
            let tail = result[result.count - 1]
            if piece.count > 1, piece[piece.count - 1].distance(to: tail) < piece[0].distance(to: tail) - 1e-6 {
                piece.reverse()
            }
            if piece[0].distance(to: tail) <= 1e-6 { piece.removeFirst() }
            result += piece
        }
        return result
    }
}
