import CoreGraphics
import Foundation

/// Dò đoạn thẳng theo Edge Drawing và EDLines (Topal & Akinlar, 2010–2012), viết lại từ bài báo.
///
/// Khác Canny + Hough: cạnh được *vẽ* bằng cách nối các điểm neo (cực đại gradient) theo hướng cạnh, nên ra chuỗi điểm
/// liền một pixel, sạch; chuỗi được chia thành đoạn thẳng bằng bình phương tối thiểu với sai số ≤ 1 px; mỗi đoạn được
/// kiểm bằng nguyên lý Helmholtz (số kỳ vọng sai NFA ≤ 1) nên đoạn ngắn do nhiễu bị loại mà không cần ngưỡng tay.
/// Ngưỡng gradient đặt thấp để bắt được mép giấy ngà trên bàn trắng (chênh chừng 6/255); nhiễu sinh ra bị NFA chặn.
enum EdgeDrawing {
    /// Cạnh dài của ảnh làm việc: 1 px ở đây là 0,1 % khung, đủ để tựa cạnh và nắn mép.
    static let workingEdge = 1000
    /// Gradient Sobel (|gx| + |gy|, thang 0…2040) tối thiểu để là cạnh: bậc chênh 4 mức xám sau làm mờ cho chừng 14.
    static let gradientThreshold: Int32 = 12
    /// Điểm neo phải trội hơn hai láng giềng theo hướng gradient chừng này.
    static let anchorThreshold: Int32 = 2
    /// Sai số khớp đường thẳng, pixel ảnh làm việc.
    static let fitError: Double = 1.0
    /// Góc lệch cho phép giữa gradient của điểm và pháp tuyến đoạn thẳng khi đếm điểm "thẳng hàng" (22,5°).
    static let alignedProbability = 0.125

    /// Đoạn thẳng trên ảnh làm việc, tọa độ pixel gốc trên trái, kèm bản chuẩn hóa 0…1 (gốc trên trái).
    struct Segment: Equatable {
        let start: CGPoint
        let end: CGPoint
        let normalizedStart: CGPoint
        let normalizedEnd: CGPoint
        /// Số điểm cạnh của đoạn.
        let support: Int

        var length: CGFloat { hypot(end.x - start.x, end.y - start.y) }
        var direction: CGPoint {
            let l = length
            return l > 0 ? CGPoint(x: (end.x - start.x) / l, y: (end.y - start.y) / l) : .zero
        }
    }

    struct Result {
        let width: Int
        let height: Int
        let segments: [Segment]
    }

    /// Mọi đoạn thẳng đã qua kiểm NFA trên bản xám thu về `workingEdge`.
    static func segments(in image: CGImage) -> Result? {
        let scale = min(CGFloat(workingEdge) / CGFloat(max(image.width, image.height)), 1)
        let w = max(Int(CGFloat(image.width) * scale), 8), h = max(Int(CGFloat(image.height) * scale), 8)
        var gray = [UInt8](repeating: 0, count: w * h)
        let drawn: Bool = gray.withUnsafeMutableBytes { bytes in
            guard let ctx = CGContext(data: bytes.baseAddress, width: w, height: h, bitsPerComponent: 8, bytesPerRow: w,
                                      space: CGColorSpaceCreateDeviceGray(), bitmapInfo: CGImageAlphaInfo.none.rawValue) else { return false }
            ctx.interpolationQuality = .medium
            ctx.draw(image, in: CGRect(x: 0, y: 0, width: w, height: h))
            return true
        }
        guard drawn else { return nil }
        return Result(width: w, height: h, segments: segments(gray: gray, width: w, height: h))
    }

    /// Cùng phép dò trên bộ đệm xám sẵn có (gốc trên trái).
    static func segments(gray: [UInt8], width w: Int, height h: Int) -> [Segment] {
        guard w >= 8, h >= 8 else { return [] }
        let smooth = blurred(gray, width: w, height: h)
        let count = w * h
        var grad = [Int32](repeating: 0, count: count)
        var gx = [Int32](repeating: 0, count: count)
        var gy = [Int32](repeating: 0, count: count)
        // 0: cạnh dọc (|gx| ≥ |gy|, đi lên xuống), 1: cạnh ngang.
        var kind = [UInt8](repeating: 0, count: count)
        smooth.withUnsafeBufferPointer { s in
            for y in 1..<(h - 1) {
                for x in 1..<(w - 1) {
                    let i = y * w + x
                    let a = Int32(s[i - w - 1]), b = Int32(s[i - w]), c = Int32(s[i - w + 1])
                    let d = Int32(s[i - 1]), f = Int32(s[i + 1])
                    let g = Int32(s[i + w - 1]), hh = Int32(s[i + w]), k = Int32(s[i + w + 1])
                    let dx = (c + 2 * f + k) - (a + 2 * d + g)
                    let dy = (g + 2 * hh + k) - (a + 2 * b + c)
                    gx[i] = dx
                    gy[i] = dy
                    grad[i] = abs(dx) + abs(dy)
                    kind[i] = abs(dx) >= abs(dy) ? 0 : 1
                }
            }
        }
        // Điểm neo: cực đại gradient theo hướng gradient, chỉ xét điểm đủ mạnh.
        var anchors: [Int32] = []
        for y in 1..<(h - 1) {
            for x in 1..<(w - 1) {
                let i = y * w + x
                let g = grad[i]
                guard g >= gradientThreshold else { continue }
                if kind[i] == 0 {
                    if g - grad[i - 1] >= anchorThreshold, g - grad[i + 1] >= anchorThreshold { anchors.append(Int32(i)) }
                } else {
                    if g - grad[i - w] >= anchorThreshold, g - grad[i + w] >= anchorThreshold { anchors.append(Int32(i)) }
                }
            }
        }
        anchors.sort { grad[Int($0)] > grad[Int($1)] }
        var edge = [UInt8](repeating: 0, count: count)
        var chains: [[Int32]] = []
        for anchor in anchors where edge[Int(anchor)] == 0 {
            let i = Int(anchor)
            let first: Walk = kind[i] == 0 ? .up : .left
            let second: Walk = kind[i] == 0 ? .down : .right
            // Đi một chiều trước, rồi chiều ngược lại; điểm neo được đánh dấu khi đi chiều đầu.
            let one = walk(from: i, direction: first, grad: grad, kind: kind, edge: &edge, width: w, height: h)
            let two = walk(from: i, direction: second, grad: grad, kind: kind, edge: &edge, width: w, height: h, skipStart: true)
            var chain = Array(one.reversed())
            chain.append(contentsOf: two)
            if chain.count >= minimumLength(width: w, height: h) { chains.append(chain) }
        }
        let minimum = minimumLength(width: w, height: h)
        var segments: [Segment] = []
        let logN4 = 4 * log10(Double(w) * Double(h)) / 2 // log10(N^4) với N = √(w·h)
        for chain in chains {
            for piece in lines(in: chain, width: w, minimum: minimum) {
                guard let segment = validated(piece, gx: gx, gy: gy, width: w, height: h, logN4: logN4) else { continue }
                segments.append(segment)
            }
        }
        return segments
    }

    // MARK: Chi tiết

    private enum Walk { case up, down, left, right }

    /// Độ dài đoạn tối thiểu để một đoạn thẳng hoàn hảo có NFA ≤ 1 (công thức của EDLines).
    static func minimumLength(width: Int, height: Int) -> Int {
        let n = (Double(width) * Double(height)).squareRoot()
        return max(Int((-4 * log(n) / log(0.125)).rounded()), 6)
    }

    /// Gaussian 5×5 (σ ≈ 1) tách được, biên lặp lại.
    private static func blurred(_ gray: [UInt8], width w: Int, height h: Int) -> [UInt8] {
        let kernel: [Int32] = [1, 4, 6, 4, 1]
        var temp = [Int32](repeating: 0, count: w * h)
        var out = [UInt8](repeating: 0, count: w * h)
        for y in 0..<h {
            for x in 0..<w {
                var sum: Int32 = 0
                for k in -2...2 { sum += kernel[k + 2] * Int32(gray[y * w + min(max(x + k, 0), w - 1)]) }
                temp[y * w + x] = sum
            }
        }
        for y in 0..<h {
            for x in 0..<w {
                var sum: Int32 = 0
                for k in -2...2 { sum += kernel[k + 2] * temp[min(max(y + k, 0), h - 1) * w + x] }
                out[y * w + x] = UInt8(min((sum + 128) >> 8, 255))
            }
        }
        return out
    }

    /// Vẽ cạnh từ `start` theo `direction`: mỗi bước chọn láng giềng có gradient lớn nhất trong ba ô phía trước,
    /// đổi chiều đi khi loại cạnh của điểm đổi (cạnh dọc đi lên xuống, cạnh ngang đi trái phải). Dừng khi gradient yếu,
    /// gặp điểm đã là cạnh hay ra khỏi ảnh. Trả các điểm theo thứ tự đi, kể cả `start` trừ khi `skipStart`.
    private static func walk(from start: Int, direction: Walk, grad: [Int32], kind: [UInt8], edge: inout [UInt8],
                             width w: Int, height h: Int, skipStart: Bool = false) -> [Int32] {
        var path: [Int32] = []
        var i = start, dir = direction
        var x = i % w, y = i / w
        if !skipStart {
            edge[i] = 1
            path.append(Int32(i))
        }
        while true {
            // Loại cạnh tại điểm hiện tại quyết định trục đi; đổi trục thì chọn chiều có gradient mạnh hơn.
            if kind[i] == 0 {
                if dir == .left || dir == .right {
                    dir = y > 0 && (y + 1 >= h || grad[i - w] >= grad[i + w]) ? .up : .down
                }
            } else if dir == .up || dir == .down {
                dir = x > 0 && (x + 1 >= w || grad[i - 1] >= grad[i + 1]) ? .left : .right
            }
            let candidates: [(Int, Int)]
            switch dir {
            case .up: candidates = [(x - 1, y - 1), (x, y - 1), (x + 1, y - 1)]
            case .down: candidates = [(x - 1, y + 1), (x, y + 1), (x + 1, y + 1)]
            case .left: candidates = [(x - 1, y - 1), (x - 1, y), (x - 1, y + 1)]
            case .right: candidates = [(x + 1, y - 1), (x + 1, y), (x + 1, y + 1)]
            }
            var best = -1, bestGrad: Int32 = -1
            for (cx, cy) in candidates where cx >= 1 && cy >= 1 && cx < w - 1 && cy < h - 1 {
                let j = cy * w + cx
                if grad[j] > bestGrad {
                    bestGrad = grad[j]
                    best = j
                }
            }
            guard best >= 0, bestGrad >= gradientThreshold, edge[best] == 0 else { return path }
            i = best
            x = i % w
            y = i / w
            edge[i] = 1
            path.append(Int32(i))
            if path.count > 4 * max(w, h) { return path }
        }
    }

    /// Chia một chuỗi điểm thành các đoạn thẳng: khởi đầu bằng `minimum` điểm khớp được với sai số trung bình ≤ `fitError`,
    /// rồi kéo dài tới khi điểm kế lệch khỏi đường quá sai số. Đường khớp bằng tổng chạy (cập nhật O(1)).
    private static func lines(in chain: [Int32], width w: Int, minimum: Int) -> [[Int32]] {
        var pieces: [[Int32]] = []
        var i = 0
        while chain.count - i >= minimum {
            var fit = LineFit()
            for k in i..<(i + minimum) { fit.add(x: Double(Int(chain[k]) % w), y: Double(Int(chain[k]) / w)) }
            guard fit.meanError(chain[i..<(i + minimum)], width: w) <= fitError else {
                i += 1
                continue
            }
            var end = i + minimum
            while end < chain.count {
                let px = Double(Int(chain[end]) % w), py = Double(Int(chain[end]) / w)
                guard fit.distance(x: px, y: py) <= fitError else { break }
                fit.add(x: px, y: py)
                end += 1
            }
            pieces.append(Array(chain[i..<end]))
            i = end
        }
        return pieces
    }

    /// Kiểm Helmholtz: trong `n` điểm dọc đoạn, `k` điểm có gradient thẳng góc với đoạn (±22,5°); NFA = N⁴·B(n, k, 1/8) ≤ 1.
    private static func validated(_ piece: [Int32], gx: [Int32], gy: [Int32], width w: Int, height h: Int, logN4: Double) -> Segment? {
        guard piece.count >= 2 else { return nil }
        var fit = LineFit()
        for p in piece { fit.add(x: Double(Int(p) % w), y: Double(Int(p) / w)) }
        guard let (direction, origin) = fit.line else { return nil }
        // Hình chiếu hai đầu lên đường khớp.
        func project(_ p: Int32) -> (t: Double, point: CGPoint) {
            let px = Double(Int(p) % w), py = Double(Int(p) / w)
            let t = (px - origin.x) * direction.x + (py - origin.y) * direction.y
            return (t, CGPoint(x: origin.x + direction.x * t, y: origin.y + direction.y * t))
        }
        let a = project(piece[0]), b = project(piece[piece.count - 1])
        // Pháp tuyến của đoạn; gradient thẳng góc với đoạn nghĩa là gradient song song với pháp tuyến.
        let nx = -direction.y, ny = direction.x
        let cosTolerance = cos(22.5 * .pi / 180)
        var aligned = 0
        for p in piece {
            let i = Int(p)
            let gxv = Double(gx[i]), gyv = Double(gy[i])
            let mag = (gxv * gxv + gyv * gyv).squareRoot()
            guard mag > 0 else { continue }
            if abs(gxv * nx + gyv * ny) / mag >= cosTolerance { aligned += 1 }
        }
        let n = piece.count
        // log10 của đuôi nhị thức: Σ_{j=k}^{n} C(n,j) p^j (1-p)^(n-j), tính bằng log-gamma để không tràn.
        let logTail = logBinomialTail(n: n, k: aligned, p: alignedProbability)
        guard logN4 + logTail <= 0 else { return nil }
        let (x0, y0) = (a.point.x, a.point.y), (x1, y1) = (b.point.x, b.point.y)
        return Segment(start: CGPoint(x: x0, y: y0), end: CGPoint(x: x1, y: y1),
                       normalizedStart: CGPoint(x: x0 / CGFloat(w), y: y0 / CGFloat(h)),
                       normalizedEnd: CGPoint(x: x1 / CGFloat(w), y: y1 / CGFloat(h)), support: n)
    }

    static func logBinomialTail(n: Int, k: Int, p: Double) -> Double {
        guard k > 0 else { return 0 }
        guard k <= n else { return -Double.infinity }
        let logP = log10(p), logQ = log10(1 - p)
        var terms: [Double] = []
        for j in k...n {
            let logC = (lgamma(Double(n + 1)) - lgamma(Double(j + 1)) - lgamma(Double(n - j + 1))) / log(10)
            terms.append(logC + Double(j) * logP + Double(n - j) * logQ)
        }
        let top = terms.max() ?? -Double.infinity
        guard top > -Double.infinity else { return -Double.infinity }
        return top + log10(terms.reduce(0) { $0 + pow(10, $1 - top) })
    }

    /// Khớp đường thẳng tổng bình phương khoảng cách trực giao nhỏ nhất (trục chính của đám điểm), cập nhật bằng tổng chạy.
    struct LineFit {
        var n = 0.0, sx = 0.0, sy = 0.0, sxx = 0.0, syy = 0.0, sxy = 0.0

        mutating func add(x: Double, y: Double) {
            n += 1; sx += x; sy += y; sxx += x * x; syy += y * y; sxy += x * y
        }

        /// (hướng đơn vị, một điểm trên đường) hay nil khi chưa đủ điểm.
        var line: (direction: CGPoint, origin: CGPoint)? {
            guard n >= 2 else { return nil }
            let mx = sx / n, my = sy / n
            let vxx = sxx / n - mx * mx, vyy = syy / n - my * my, vxy = sxy / n - mx * my
            // Vector riêng ứng với trị riêng lớn của ma trận hiệp phương sai 2×2.
            let theta = 0.5 * atan2(2 * vxy, vxx - vyy)
            return (CGPoint(x: cos(theta), y: sin(theta)), CGPoint(x: mx, y: my))
        }

        func distance(x: Double, y: Double) -> Double {
            guard let (d, o) = line else { return .infinity }
            return abs((x - o.x) * -d.y + (y - o.y) * d.x)
        }

        func meanError(_ points: ArraySlice<Int32>, width w: Int) -> Double {
            guard !points.isEmpty else { return .infinity }
            var total = 0.0
            for p in points { total += distance(x: Double(Int(p) % w), y: Double(Int(p) / w)) }
            return total / Double(points.count)
        }
    }
}
