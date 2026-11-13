import CoreGraphics
import CoreImage
import Foundation

/// Nắn trang theo mép giấy thật thay vì theo bốn góc, để ảnh ra không còn dải nền nào ở bốn cạnh.
///
/// Sổ GCN mở đặt trên bàn không phải một tứ giác: mép giấy hơi cong, hai trang lệch nhau ở gáy (trang trái thấp hơn trang
/// phải), góc bìa hơi vênh. Nắn theo bốn góc thì không có tứ giác nào vừa bỏ hết nền vừa giữ hết giấy, nên ảnh còn nêm
/// nền tối ở góc và dọc mép. Ở đây mỗi cạnh được dò lại thành một đường cong trên ảnh gốc, rồi bốn đường cong được kéo
/// thành bốn cạnh thẳng của ảnh ra bằng mặt Coons (nội suy từ bốn biên) đặt trong mặt phẳng đã nắn phối cảnh:
///
/// 1. Phép chiếu `Homography` đưa hình vuông đơn vị về tứ giác đã chọn. Mọi phép đo làm trong tọa độ (u, v) của hình
///    vuông đó, nên pháp tuyến của cạnh luôn là trục u hay v, dù giấy nằm xiên hay chụp chéo.
/// 2. Dọc mỗi cạnh lấy `samplesPerSide` đường đọc theo pháp tuyến, từ ngoài vào trong. Màu nền tham chiếu là đầu ngoài của
///    đường (hay màu nền chung của ảnh khi đầu ngoài không giống nền), màu giấy là đoạn sâu bên trong của chính đường đó,
///    nên bìa đỏ và trang ngà cạnh nhau đều có màu giấy của riêng chúng. Mép là chỗ đầu tiên có `paperRun` điểm liền nhau
///    giống giấy hơn giống nền: khung in, nếp gấp, chữ nằm sâu hơn mép nên không được xét tới.
/// 3. Mỗi cạnh lọc trung vị để bỏ vật lạ (bút, ngón tay), rồi lấy chỗ sâu nhất trong cửa sổ hẹp: thà lẹm một sợi lề giấy
///    hơn để lại một sợi nền. Gần góc không đọc (góc thẻ bo tròn, góc bìa quăn) mà kéo dài từ đoạn đã đọc.
/// 4. Ảnh ra: mỗi điểm (s, t) lấy điểm trên mặt Coons của bốn đường cong, qua phép chiếu về ảnh gốc, nội suy song tuyến tính.
///    Cạnh thẳng thì mặt Coons là chính hình vuông và kết quả trùng cách nắn bốn góc.
///
/// Chỉ làm khi có bằng chứng: ít nhất `provenSides` cạnh đọc được ở phần lớn đường đọc với giấy và nền tách màu rõ. Thiếu
/// bằng chứng thì trả nil và nơi gọi nắn theo bốn góc như trước. Cạnh không đọc được giữ đúng cạnh tứ giác.
/// Chỉ làm sáng tỏ hình học: không đổi màu, không vẽ thêm. Số thực trên CPU nên cùng ảnh luôn ra cùng kết quả.
enum PaperFlattener {
    /// Cạnh dài của ảnh dò mép. Sai số dưới một pixel ở đây là khoảng hai pixel ảnh 12 MP, đã được `hairline` bù.
    static let workingEdge = 2000
    static let samplesPerSide = 120
    /// Phần đầu và cuối mỗi cạnh không đọc: góc thẻ bo tròn và góc bìa quăn không phải mép thẳng của trang.
    static let cornerShare = 0.05
    /// Giới hạn dò vào trong và ra ngoài cạnh tứ giác, theo phần chiều của hình vuông nắn. Trên 20 trang GCN thật
    /// (10/11/2026) mép giấy lùi vào trong cạnh tứ giác dưới 2 %: phần lớn là phần nới an toàn của bộ cắt.
    static let inwardReach = 0.06
    static let outwardReach = 0.03
    /// Mép dùng để nắn không ra ngoài tứ giác quá mức này: giấy tràn ra ngoài hiếm, đọc nhầm thì kéo cả nền vào.
    static let farthestOutward = 0.01
    /// Quanh trung vị của cạnh, mép chỉ được lùi sâu hơn chừng này hay nông hơn chừng kia: vật lạ đè lên mép (tay, bút,
    /// bóng điện thoại) không kéo cả cạnh vào sâu.
    static let deepestBeyondMedian = 0.015
    static let shallowestBelowMedian = 0.01
    /// Độ dốc lớn nhất của mép dọc cạnh (phần chiều ngang cạnh trên phần chiều dọc cạnh). Mặt Coons dời cả cột ảnh theo mép,
    /// nên bước nhảy gắt ở mép thành nét chữ bị xô lệch; giới hạn này giữ chữ thẳng mà mép cong nhẹ vẫn theo được.
    static let steepestSlope = 0.05
    /// Ở chỗ mép, màu ba điểm ngoài và ba điểm trong phải chênh ít nhất chừng này phần của chênh lệch giấy–nền:
    /// mép giấy là bậc gắt, bóng loang dần không phải mép.
    static let sharpShare = 0.5
    /// Khoảng chừa hai bên chỗ mép và độ dài đoạn so màu, số điểm đọc.
    static let edgeGap = 4
    static let edgeSpan = 8
    /// Số điểm đọc trên mỗi đường pháp tuyến. Với ảnh làm việc 2000 px, mỗi bước chưa tới một pixel.
    static let steps = 240
    /// Phải giống giấy liền chừng này điểm mới là giấy: bụi và vân bàn không làm dừng lại.
    static let paperRun = 4
    /// Màu giấy lấy trung bình trên đoạn sâu này của đường đọc (phần trong cùng).
    static let paperShare = 0.25
    /// Giấy và nền phải chênh ít nhất chừng này (kênh lệch nhiều nhất, thang 0...1) thì đường đọc mới là bằng chứng.
    static let smallestContrast = 0.14
    /// Phần đường đọc phải đọc được thì cạnh mới được tính.
    static let validShare = 0.6
    /// Ít nhất chừng này cạnh có bằng chứng thì mới nắn theo mép.
    static let provenSides = 2
    /// Cửa sổ lọc trung vị, số đường đọc (khoảng 7 % chiều dài cạnh).
    static let medianWindow = 9
    /// Lẹm thêm vào trong, pixel ảnh làm việc, để điểm pha màu giữa giấy và nền không thành viền.
    static let hairline = 1.5
    /// Diện tích trang sau khi nắn phải còn ít nhất chừng này phần tứ giác: lẹm sâu hơn là đọc sai.
    static let smallestAreaShare = 0.78

    /// Ảnh trang đã nắn theo mép giấy, hay nil khi không đủ bằng chứng.
    ///
    /// `pageSize` là khổ trang (pixel) mà cách nắn bốn góc cho ra với đúng tứ giác này; ảnh ra giữ tỷ lệ đó và chỉ nhỏ đi
    /// bằng phần nền đã bỏ, nên trang nắn theo mép và trang nắn bốn góc cùng tỷ lệ. Không truyền thì lấy khổ của
    /// `CIPerspectiveCorrection`.
    ///
    /// `pixels` là ảnh để lấy điểm ảnh khi dựng, cùng cỡ với `image`: bản đã tô trắng chỗ giấy rách, góc khuyết mà kéo mép
    /// không lấp được. Mép luôn dò trên `image` chưa tô, vì mép là chỗ giấy gặp nền thật; trên ảnh đã tô thì nền thành
    /// trắng và giấy ngà không còn tách khỏi nền.
    static func flatten(_ image: CGImage, quad: CropQuad, pageSize: CGSize? = nil, pixels: CGImage? = nil) -> CGImage? {
        if let pixels, pixels.width != image.width || pixels.height != image.height { return nil }
        guard let map = ColorMap(image, maxEdge: workingEdge), let edges = edges(quad, in: map),
              let size = pageSize ?? correctedSize(of: quad, width: image.width, height: image.height) else { return nil }
        return render(pixels ?? image, quad: quad, edges: edges, pageSize: size)
    }

    // MARK: Phép chiếu

    /// Phép chiếu từ hình vuông đơn vị (u sang phải, v xuống dưới) về tứ giác, tọa độ 0...1 gốc trên trái.
    struct Homography {
        let a, b, c, d, e, f, g, h: Double

        init(_ quad: CropQuad) {
            func flip(_ p: CGPoint) -> (Double, Double) { (Double(p.x), 1 - Double(p.y)) }
            let p00 = flip(quad.topLeft), p10 = flip(quad.topRight), p11 = flip(quad.bottomRight), p01 = flip(quad.bottomLeft)
            let sx = p00.0 - p10.0 + p11.0 - p01.0, sy = p00.1 - p10.1 + p11.1 - p01.1
            let dx1 = p10.0 - p11.0, dx2 = p01.0 - p11.0, dy1 = p10.1 - p11.1, dy2 = p01.1 - p11.1
            let den = dx1 * dy2 - dx2 * dy1
            let g = abs(den) > 1e-12 ? (sx * dy2 - dx2 * sy) / den : 0
            let h = abs(den) > 1e-12 ? (dx1 * sy - sx * dy1) / den : 0
            self.g = g
            self.h = h
            a = p10.0 - p00.0 + g * p10.0
            b = p01.0 - p00.0 + h * p01.0
            c = p00.0
            d = p10.1 - p00.1 + g * p10.1
            e = p01.1 - p00.1 + h * p01.1
            f = p00.1
        }

        @inline(__always) func map(_ u: Double, _ v: Double) -> (x: Double, y: Double) {
            let w = g * u + h * v + 1
            return ((a * u + b * v + c) / w, (d * u + e * v + f) / w)
        }
    }

    // MARK: Dò mép

    /// Độ lùi vào trong của mép giấy so với cạnh tứ giác, theo phần chiều của hình vuông nắn (âm là giấy tràn ra ngoài),
    /// lấy mẫu đều từ đầu tới cuối cạnh. Thứ tự cạnh: trên, phải, dưới, trái; cạnh trên và dưới đi theo u tăng, cạnh trái
    /// và phải đi theo v tăng.
    struct Edges: Equatable {
        var top: [Double]
        var right: [Double]
        var bottom: [Double]
        var left: [Double]
    }

    enum Side: CaseIterable { case top, right, bottom, left }

    /// Điểm trên hình vuông nắn: `along` chạy dọc cạnh, `depth` là độ lùi vào trong tính từ cạnh.
    static func point(_ side: Side, along: Double, depth: Double) -> (u: Double, v: Double) {
        switch side {
        case .top: return (along, depth)
        case .bottom: return (along, 1 - depth)
        case .left: return (depth, along)
        case .right: return (1 - depth, along)
        }
    }

    static func edges(_ quad: CropQuad, in map: ColorMap) -> Edges? {
        let homography = Homography(quad)
        let mapW = Double(map.width), mapH = Double(map.height)
        func color(_ u: Double, _ v: Double) -> (Double, Double, Double)? {
            let p = homography.map(u, v)
            guard p.x >= 0, p.y >= 0, p.x <= 1, p.y <= 1 else { return nil }
            return map.interpolated(CGPoint(x: p.x * mapW, y: p.y * mapH))
        }
        // Chiều dài từng cạnh trên ảnh làm việc, để đổi một pixel sang phần chiều của hình vuông.
        func pixels(_ from: (Double, Double), _ to: (Double, Double)) -> Double {
            let p = homography.map(from.0, from.1), q = homography.map(to.0, to.1)
            return hypot((p.x - q.x) * mapW, (p.y - q.y) * mapH)
        }
        let across: [Side: Double] = [
            .top: pixels((0.5, 0), (0.5, 1)), .bottom: pixels((0.5, 0), (0.5, 1)),
            .left: pixels((0, 0.5), (1, 0.5)), .right: pixels((0, 0.5), (1, 0.5)),
        ]

        // Đọc màu dọc mọi đường pháp tuyến một lần.
        let positions = (0..<samplesPerSide).map { cornerShare + (1 - 2 * cornerShare) * (Double($0) + 0.5) / Double(samplesPerSide) }
        let depths = (0..<steps).map { -outwardReach + (inwardReach + outwardReach) * Double($0) / Double(steps - 1) }
        var profiles: [Side: [[(Double, Double, Double)?]]] = [:]
        var outerColors: [(Double, Double, Double)] = []
        for side in Side.allCases {
            profiles[side] = positions.map { along in
                depths.map { depth in
                    let p = point(side, along: along, depth: depth)
                    return color(p.u, p.v)
                }
            }
            for profile in profiles[side]! { if let first = profile.first(where: { $0 != nil }) ?? nil { outerColors.append(first) } }
        }
        guard outerColors.count >= samplesPerSide else { return nil }
        let spacing = (1 - 2 * cornerShare) / Double(samplesPerSide)

        var result: [Side: [Double]] = [:]
        var proven = 0
        for side in Side.allCases {
            let hair = hairline / max(across[side]!, 1)
            var found: [Double?] = profiles[side]!.map { profile in
                edgeDepth(profile, depths: depths).map { $0 + hair }
            }
            let readable = found.compactMap { $0 }.count
            guard Double(readable) >= validShare * Double(samplesPerSide) else {
                result[side] = [Double](repeating: 0, count: samplesPerSide)
                continue
            }
            proven += 1
            fillGaps(&found)
            let filtered = medianFiltered(found.map { $0 ?? 0 }, window: medianWindow)
            let middle = filtered.sorted()[filtered.count / 2]
            let bounded = filtered.map {
                min(max($0, middle - shallowestBelowMedian, -farthestOutward), middle + deepestBeyondMedian, inwardReach)
            }
            result[side] = gentle(bounded, slope: steepestSlope * spacing)
        }
        guard proven >= provenSides else { return nil }
        let edges = Edges(top: result[.top]!, right: result[.right]!, bottom: result[.bottom]!, left: result[.left]!)
        guard Coons(edges).areaShare >= smallestAreaShare else { return nil }
        return edges
    }

    /// Độ lùi của mép trên một đường đọc (từ ngoài vào trong), hay nil khi đường đó không phải bằng chứng.
    ///
    /// Nền là vài điểm ngoài cùng của chính đường này, không phải màu nền chung của ảnh: trong bóng đổ cả nền lẫn giấy
    /// cùng tối đi, so với nền sáng ngoài bóng thì giấy trong bóng trông như nền và mép bị đặt sai chỗ.
    static func edgeDepth(_ profile: [(Double, Double, Double)?], depths: [Double]) -> Double? {
        let deep = max(Int(Double(profile.count) * paperShare), paperRun)
        let inner = profile.suffix(deep).compactMap { $0 }
        guard inner.count * 2 >= deep, let firstIndex = profile.firstIndex(where: { $0 != nil }) else { return nil }
        func mean(_ colors: some Collection<(Double, Double, Double)>) -> (Double, Double, Double) {
            let n = Double(colors.count)
            return (colors.reduce(0) { $0 + $1.0 } / n, colors.reduce(0) { $0 + $1.1 } / n, colors.reduce(0) { $0 + $1.2 } / n)
        }
        let paper = mean(inner)
        let outer = profile[firstIndex...].prefix(3).compactMap { $0 }
        guard !outer.isEmpty else { return nil }
        let background = mean(outer)
        // Đầu ngoài giống giấy là giấy tràn quá giới hạn dò: không biết mép ở đâu.
        let contrast = ColorMap.distance(paper, background)
        guard contrast >= smallestContrast else { return nil }
        var run = 0
        for k in firstIndex..<profile.count {
            guard let c = profile[k] else { run = 0; continue }
            if ColorMap.distance(c, paper) < ColorMap.distance(c, background) {
                run += 1
                guard run == paperRun else { continue }
                let edge = k - paperRun + 1
                // Mép phải là bậc gắt: đoạn ngay ngoài và đoạn ngay trong khác nhau rõ. Chừa `edgeGap` điểm hai bên chỗ mép,
                // vì mỗi bước chỉ khoảng nửa pixel và mép giấy trên ảnh thu nhỏ đã nhòe vài pixel.
                let before = profile[max(edge - edgeGap - edgeSpan, firstIndex)..<max(edge - edgeGap, firstIndex)].compactMap { $0 }
                let after = profile[min(edge + edgeGap, profile.count)..<min(edge + edgeGap + edgeSpan, profile.count)].compactMap { $0 }
                guard !before.isEmpty, !after.isEmpty,
                      ColorMap.distance(mean(before), mean(after)) >= sharpShare * contrast else { return nil }
                return depths[edge]
            } else {
                run = 0
            }
        }
        return nil
    }

    /// Lấp chỗ không đọc được bằng giá trị đọc được gần nhất.
    static func fillGaps(_ values: inout [Double?]) {
        guard values.contains(where: { $0 != nil }) else { return }
        var last: Double?
        for i in values.indices { if let v = values[i] { last = v } else if let last { values[i] = last } }
        last = nil
        for i in values.indices.reversed() { if let v = values[i] { last = v } else if let last { values[i] = last } }
    }

    static func medianFiltered(_ values: [Double], window: Int) -> [Double] {
        let half = window / 2
        return values.indices.map { i in
            let lo = max(i - half, 0), hi = min(i + half, values.count - 1)
            let s = values[lo...hi].sorted()
            return s[s.count / 2]
        }
    }

    /// Đường thấp nhất không nông hơn mép đã đọc ở bất kỳ đâu mà độ dốc không quá `slope` mỗi đường đọc: chỗ mép lùi
    /// sâu đột ngột (bậc lệch giữa hai trang, góc khuyết) được nối dốc thoải sang hai bên. Nền không lọt vào, đổi lại
    /// lẹm thêm một chút lề giấy cạnh chỗ đó, và chữ gần mép không bị xô lệch.
    static func gentle(_ values: [Double], slope: Double) -> [Double] {
        values.indices.map { i in
            values.indices.reduce(-Double.infinity) { deepest, j in max(deepest, values[j] - slope * Double(abs(i - j))) }
        }
    }

    // MARK: Mặt Coons

    /// Bốn biên trên hình vuông nắn: y = T(x) ở trên, y = 1 − B(x) ở dưới, x = L(y) bên trái, x = 1 − R(y) bên phải.
    struct Coons {
        let edges: Edges
        let topLeft: (Double, Double), topRight: (Double, Double), bottomLeft: (Double, Double), bottomRight: (Double, Double)

        init(_ edges: Edges) {
            self.edges = edges
            func corner(_ x: (Double) -> Double, _ y: (Double) -> Double, start: (Double, Double)) -> (Double, Double) {
                var p = start
                for _ in 0..<4 { p = (x(p.1), y(p.0)) }
                return p
            }
            let t = { Coons.value(edges.top, at: $0) }, b = { 1 - Coons.value(edges.bottom, at: $0) }
            let l = { Coons.value(edges.left, at: $0) }, r = { 1 - Coons.value(edges.right, at: $0) }
            topLeft = corner(l, t, start: (0, 0))
            topRight = corner(r, t, start: (1, 0))
            bottomLeft = corner(l, b, start: (0, 1))
            bottomRight = corner(r, b, start: (1, 1))
        }

        /// Giá trị của biên tại vị trí 0...1 dọc cạnh: nội suy tuyến tính giữa các đường đọc, ngoài đoạn đọc thì giữ giá trị đầu cuối.
        static func value(_ samples: [Double], at position: Double) -> Double {
            let n = samples.count
            let f = (position - PaperFlattener.cornerShare) / (1 - 2 * PaperFlattener.cornerShare) * Double(n) - 0.5
            if f <= 0 { return samples[0] }
            if f >= Double(n - 1) { return samples[n - 1] }
            let i = Int(f), w = f - Double(i)
            return samples[i] * (1 - w) + samples[i + 1] * w
        }

        func top(_ s: Double) -> (Double, Double) {
            let x = topLeft.0 + s * (topRight.0 - topLeft.0)
            return (x, Coons.value(edges.top, at: x))
        }
        func bottom(_ s: Double) -> (Double, Double) {
            let x = bottomLeft.0 + s * (bottomRight.0 - bottomLeft.0)
            return (x, 1 - Coons.value(edges.bottom, at: x))
        }
        func left(_ t: Double) -> (Double, Double) {
            let y = topLeft.1 + t * (bottomLeft.1 - topLeft.1)
            return (Coons.value(edges.left, at: y), y)
        }
        func right(_ t: Double) -> (Double, Double) {
            let y = topRight.1 + t * (bottomRight.1 - topRight.1)
            return (1 - Coons.value(edges.right, at: y), y)
        }

        /// Phần diện tích hình vuông nắn mà trang chiếm, ước lượng bằng độ lùi trung bình của bốn cạnh.
        var areaShare: Double {
            func mean(_ v: [Double]) -> Double { v.reduce(0, +) / Double(v.count) }
            return (1 - mean(edges.left) - mean(edges.right)) * (1 - mean(edges.top) - mean(edges.bottom))
        }
    }

    // MARK: Dựng ảnh

    /// Cỡ ảnh mà `CIPerspectiveCorrection` cho ra với tứ giác này. Chỉ đọc khung của ảnh kết quả, không dựng điểm ảnh nào.
    static func correctedSize(of quad: CropQuad, width: Int, height: Int) -> CGSize? {
        guard let filter = CIFilter(name: "CIPerspectiveCorrection") else { return nil }
        let w = CGFloat(width), h = CGFloat(height)
        func point(_ p: CGPoint) -> CIVector { CIVector(x: p.x * w, y: p.y * h) }
        filter.setValue(CIImage(color: .white).cropped(to: CGRect(x: 0, y: 0, width: w, height: h)), forKey: kCIInputImageKey)
        filter.setValue(point(quad.topLeft), forKey: "inputTopLeft")
        filter.setValue(point(quad.topRight), forKey: "inputTopRight")
        filter.setValue(point(quad.bottomLeft), forKey: "inputBottomLeft")
        filter.setValue(point(quad.bottomRight), forKey: "inputBottomRight")
        guard let extent = filter.outputImage?.extent, extent.width.isFinite, extent.height.isFinite,
              extent.width >= 1, extent.height >= 1 else { return nil }
        return extent.size
    }

    static func render(_ image: CGImage, quad: CropQuad, edges: Edges, pageSize: CGSize) -> CGImage? {
        let w0 = image.width, h0 = image.height
        guard w0 > 1, h0 > 1, let space = CGColorSpace(name: CGColorSpace.sRGB) else { return nil }
        var source = [UInt8](repeating: 0, count: w0 * h0 * 4)
        let drawn: Bool = source.withUnsafeMutableBytes { raw in
            guard let ctx = CGContext(data: raw.baseAddress, width: w0, height: h0, bitsPerComponent: 8, bytesPerRow: w0 * 4,
                                      space: space, bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue) else { return false }
            ctx.draw(image, in: CGRect(x: 0, y: 0, width: w0, height: h0))
            return true
        }
        guard drawn else { return nil }
        let homography = Homography(quad)
        let coons = Coons(edges)

        // Cỡ ảnh ra: khổ trang của cách nắn bốn góc (đã ước lượng tỷ lệ thật của trang theo phối cảnh: hình thang cạnh trên
        // ngắn thì chiều cao được kéo dài ra), nhân phần trang còn lại sau khi bỏ nền. Tỷ lệ trang vì thế giữ như cũ.
        guard pageSize.width.isFinite, pageSize.height.isFinite, pageSize.width >= 1, pageSize.height >= 1 else { return nil }
        let quadWidth = Double(pageSize.width), quadHeight = Double(pageSize.height)
        let widthShare = ((coons.topRight.0 - coons.topLeft.0) + (coons.bottomRight.0 - coons.bottomLeft.0)) / 2
        let heightShare = ((coons.bottomLeft.1 - coons.topLeft.1) + (coons.bottomRight.1 - coons.topRight.1)) / 2
        let width = Int((quadWidth * widthShare).rounded()), height = Int((quadHeight * heightShare).rounded())
        guard width >= 2, height >= 2, width <= 16384, height <= 16384 else { return nil }

        // Biên theo cột và theo hàng tính trước; mỗi điểm ảnh chỉ còn phép cộng nhân của mặt Coons và phép chiếu.
        let columns = (0..<width).map { (Double($0) + 0.5) / Double(width) }
        let rows = (0..<height).map { (Double($0) + 0.5) / Double(height) }
        let tops = columns.map(coons.top), bottoms = columns.map(coons.bottom)
        let lefts = rows.map(coons.left), rights = rows.map(coons.right)
        let c00 = coons.topLeft, c10 = coons.topRight, c01 = coons.bottomLeft, c11 = coons.bottomRight

        var output = [UInt8](repeating: 255, count: width * height * 4)
        let sx = Double(w0), sy = Double(h0)
        output.withUnsafeMutableBufferPointer { out in
            source.withUnsafeBufferPointer { src in
                let outBase = out.baseAddress!, srcBase = src.baseAddress!
                let chunk = 32
                DispatchQueue.concurrentPerform(iterations: (height + chunk - 1) / chunk) { block in
                    for j in (block * chunk)..<min((block + 1) * chunk, height) {
                        let t = rows[j], l = lefts[j], r = rights[j]
                        for i in 0..<width {
                            let s = columns[i], top = tops[i], bottom = bottoms[i]
                            let u = (1 - t) * top.0 + t * bottom.0 + (1 - s) * l.0 + s * r.0
                                - ((1 - s) * (1 - t) * c00.0 + s * (1 - t) * c10.0 + (1 - s) * t * c01.0 + s * t * c11.0)
                            let v = (1 - t) * top.1 + t * bottom.1 + (1 - s) * l.1 + s * r.1
                                - ((1 - s) * (1 - t) * c00.1 + s * (1 - t) * c10.1 + (1 - s) * t * c01.1 + s * t * c11.1)
                            let p = homography.map(u, v)
                            let fx = min(max(p.x * sx - 0.5, 0), sx - 1), fy = min(max(p.y * sy - 0.5, 0), sy - 1)
                            let x0 = min(Int(fx), w0 - 2), y0 = min(Int(fy), h0 - 2)
                            let ax = fx - Double(x0), ay = fy - Double(y0)
                            let q = srcBase + (y0 * w0 + x0) * 4, o = outBase + (j * width + i) * 4
                            for k in 0..<3 {
                                let top = Double(q[k]) * (1 - ax) + Double(q[4 + k]) * ax
                                let below = Double(q[w0 * 4 + k]) * (1 - ax) + Double(q[w0 * 4 + 4 + k]) * ax
                                o[k] = UInt8(min(max((top * (1 - ay) + below * ay).rounded(), 0), 255))
                            }
                        }
                    }
                }
            }
        }
        let data = Data(output) as CFData
        guard let provider = CGDataProvider(data: data) else { return nil }
        return CGImage(width: width, height: height, bitsPerComponent: 8, bitsPerPixel: 32, bytesPerRow: width * 4, space: space,
                       bitmapInfo: CGBitmapInfo(rawValue: CGImageAlphaInfo.noneSkipLast.rawValue), provider: provider,
                       decode: nil, shouldInterpolate: true, intent: .defaultIntent)
    }
}
