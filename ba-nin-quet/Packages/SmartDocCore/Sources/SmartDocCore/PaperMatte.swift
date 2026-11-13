import CoreGraphics
import Foundation

/// Bỏ phần nền còn sót bên trong khung cắt khi tờ giấy không phải một tứ giác.
///
/// Sổ cũ rách mép, hai trang lệch nhau ở gáy, góc khuyết: tứ giác nào bao trọn giấy cũng ôm theo những nêm mặt bàn. Nắn
/// hình không bỏ được chúng, vì kéo mép rách ra thành cạnh thẳng là làm méo chữ. Ở đây mép giấy thật được dò theo từng
/// đường đọc, phần nền nằm giữa cạnh tứ giác và mép giấy được tô trắng ngay trên ảnh gốc trước khi nắn, và tứ giác được
/// thu vào cho sát giấy. Trang ra có hình đúng của tờ giấy trên nền trắng, chữ không bị xê dịch.
///
/// 1. Mọi phép đo làm trong hình vuông đơn vị mà phép chiếu đưa về tứ giác, nên đường đọc luôn vuông góc với cạnh dù
///    giấy nằm xiên hay chụp chéo.
/// 2. Nền của mỗi đường đọc là một bảng vài màu lấy ở vành ngoài tứ giác quanh chính đường đó (nền thật, đúng chỗ, đúng
///    ánh sáng), cộng màu mặt bàn thấy quanh cả tứ giác. Màu nào cũng là màu của trang ở sâu bên trong thì bị bỏ khỏi
///    bảng: góc giấy thò ra ngoài tứ giác hay giấy nằm đè lên tờ cùng màu không được biến màu giấy thành màu nền.
/// 3. Từ cạnh tứ giác đi vào, điểm còn giống nền là nền; màu nền được cập nhật dần để theo được vùng sáng loang, và một
///    dải hẹp tối hơn nền mà cùng sắc là bóng của mép giấy. Mép giấy là chỗ đầu tiên có `paperRun` điểm liền nhau không
///    giống nền, với điều kiện sau nó là một màu khác hẳn nền và bước chuyển là bậc gắt. Chữ, khung in, dấu nằm sâu hơn
///    mép nên không được xét tới.
/// 4. Cạnh chỉ được tin khi một phần đáng kể đường đọc thấy giấy ngay sát cạnh tứ giác. Giấy trùng màu nền thì mép không
///    hiện ra, đường đọc sẽ trôi vào tận chữ: khi đó hầu như không đường nào thấy giấy sát cạnh và cả cạnh bị bỏ qua.
/// 5. Khe hẹp mà sâu (rãnh tối giữa hai trang, vết nứt) không được đào theo: chỉ nêm nền đủ rộng mới được tô.
///
/// Chỉ tô những điểm mang màu nền và nối liền ra ngoài tứ giác; không đủ bằng chứng thì trả nil và nơi gọi cắt như trước.
/// Vật thò từ ngoài tứ giác vào (ngón tay giữ giấy) có mặt ở vành ngoài nên cũng là nền, được tô tới chỗ nó kết thúc.
/// Số thực trên CPU, không ngẫu nhiên: cùng ảnh và cùng tứ giác luôn ra cùng kết quả.
///
/// Đo trên 196 ảnh gốc thật của hai ngày 09–10/11/2026 (127 trang GCN, 69 thẻ): phần bị tô trung vị 1,1 % tứ giác với GCN
/// và 2,3 % với thẻ (góc bo tròn); dò mép trung vị 135 ms, ảnh 12 MP chừng 200 ms.
enum PaperMatte {
    /// Cạnh dài của ảnh dò mép. Ảnh 12 MP thu về cỡ này, nửa pixel ở đây là một pixel ảnh thật.
    static let workingEdge = 2400
    /// Dò vào trong tới chừng này phần chiều của hình vuông nắn. Mép rách và bậc lệch giữa hai trang đo trên GCN thật
    /// (10/11/2026) sâu tới 9 %.
    static let reach = 0.14
    /// Vành ngoài tứ giác dùng để lấy màu nền, theo phần chiều của hình vuông nắn. Không lấy sát cạnh: mép giấy cong có thể
    /// phình ra ngoài tứ giác gần 1 %, và một khi màu giấy lọt vào bảng màu nền thì đường đọc sẽ đi xuyên qua giấy.
    static let ring: [Double] = [0.010, 0.013, 0.016, 0.020, 0.024, 0.028, 0.032, 0.036, 0.040]
    /// Mặt bàn quanh giấy có thể gồm vài thứ nằm song song với mép giấy (mặt gỗ, nẹp bàn, khoảng tối sau mép bàn), nên nền
    /// của mỗi đường đọc là một bảng vài màu. Hai màu gần nhau hơn mức này là một.
    static let sameColor = 0.05
    /// Một màu phải chiếm chừng này phần mẫu quanh đường đọc mới vào bảng: hạt bụi và vệt sáng lẻ không phải nền.
    static let colorShare = 0.06
    static let mostColors = 4
    /// Màu chiếm chừng này phần vành ngoài của cả bốn cạnh là mặt bàn: nó là nền ở mọi cạnh, kể cả cạnh mà vành ngoài
    /// chỉ thấy thứ khác (giấy nằm sát mép bàn, ngoài mép bàn là khoảng tối).
    static let commonShare = 0.2
    /// Màu trang lấy ở sâu hơn tầm dò chừng này phần chiều, nơi chắc chắn là giấy. Màu nào chiếm `pageShare` mẫu ở đó thì
    /// không thể là nền và bị bỏ khỏi bảng màu nền: góc giấy thò ra ngoài tứ giác, hay giấy nằm đè lên một tờ cùng màu,
    /// đều đưa màu giấy vào vành ngoài, và đường đọc sẽ đi xuyên lề giấy tới tận con dấu.
    static let pageDepths: [Double] = [0.01, 0.02, 0.03, 0.04, 0.05]
    static let pageShare = 0.2
    /// Điểm lệch màu nền không quá chừng này (kênh lệch nhiều nhất, thang 0...1) còn là nền: vân gỗ, hạt nhiễu.
    static let tolerance = 0.08
    /// Mỗi điểm nền kéo màu nền về phía nó chừng này, để theo được vùng sáng loang dần trên mặt bàn.
    static let drift = 0.08
    /// Bóng của mép giấy đổ lên mặt bàn: cùng sắc với nền nhưng tối hơn, tới chừng này lần.
    static let darkestShadow = 0.25
    /// Dải bóng sát mép giấy không rộng hơn chừng này phần chiều. Rộng hơn thì đó không phải bóng mà là một tờ giấy
    /// sẫm hơn nền và cùng sắc với nền (giấy xám trên bàn trắng), và mép là chỗ "bóng" bắt đầu.
    static let widestShadow = 0.012
    /// Thứ nằm ngay cạnh tứ giác mà không có trong bảng màu nền có thể là một dải nền khác bị cạnh tứ giác cắt ngang (nẹp
    /// bàn). Nó là nền khi không rộng hơn chừng này phần chiều và ngay sau nó lại là nền đã biết.
    static let widestStripe = 0.025
    /// Nền phải trở lại liền chừng này điểm thì thứ vừa đi qua mới là một dải hay một hạt nằm trên nền.
    static let deskRun = 6
    /// Phần tầm dò được đọc trước. Chỉ để đỡ tốn công: kết quả không đổi theo số này.
    static let firstLook = 0.35
    /// Phải khác nền liền chừng này điểm mới là giấy: bụi và vệt sáng trên vân gỗ không làm dừng lại.
    static let paperRun = 4
    /// Màu giấy ngay sau mép lấy trung vị trên chừng này điểm.
    static let paperSpan = 10
    /// Giấy sau mép phải khác nền ít nhất chừng này thì mép mới là bằng chứng.
    static let smallestContrast = 0.14
    /// Ở chỗ mép, ba điểm ngay ngoài và ba điểm ngay trong phải chênh ít nhất chừng này phần của chênh lệch giấy–nền.
    static let sharpShare = 0.5
    /// Giấy nằm trong chừng này phần chiều tính từ cạnh tứ giác là "sát cạnh": tứ giác vốn được đặt theo mép giấy.
    static let nearShare = 0.03
    /// Phần đường đọc phải thấy giấy sát cạnh thì cạnh mới được tin.
    static let provenShare = 0.3
    /// Đoạn không đọc được ngắn hơn chừng này phần chiều dài cạnh thì nối theo hai bên; dài hơn thì để nguyên nền.
    static let bridgeShare = 0.015
    /// Thứ nhô ra khỏi mép giấy mà hẹp hơn chừng này phần chiều dài cạnh là xơ giấy hay sợi chỉ: tô luôn cùng nền quanh nó,
    /// không để lại vạch tối lẻ ở mép.
    static let fiberShare = 0.006
    /// Nêm nền hẹp hơn chừng này phần chiều dài cạnh là khe: rãnh giữa hai trang, vết nứt, nếp gấp tối.
    static let narrowShare = 0.008
    /// Khe chỉ được sâu hơn nêm rộng quanh nó chừng này phần chiều.
    static let crevice = 0.004
    /// Lẹm thêm vào giấy, pixel ảnh làm việc, để điểm pha màu ở mép không thành viền tối.
    static let hairline = 1.25
    /// Tổng phần bị tô không quá chừng này phần tứ giác: nhiều hơn là đọc sai.
    static let largestShare = 0.2
    /// Ít hơn chừng này thì coi như không có gì để tô và giữ nguyên cách cắt cũ.
    static let smallestShare = 0.0004

    /// Kết quả dò: tứ giác đã thu sát giấy và các dải nền cần tô trắng trên ảnh gốc trước khi nắn.
    struct Outline {
        /// Tứ giác mới, nằm trong tứ giác cũ.
        var quad: CropQuad
        /// Mỗi dải là một đa giác, tọa độ 0...1 gốc dưới trái như `CropQuad`.
        var strips: [[CGPoint]]
        /// Độ lùi của mép giấy theo từng cạnh, để kiểm thử và chẩn đoán.
        var edges: Edges
        /// Phần diện tích tứ giác cũ bị tô.
        var share: Double
    }

    /// Độ lùi của mép giấy so với cạnh tứ giác, theo phần chiều của hình vuông nắn, lấy mẫu đều dọc cạnh.
    /// Cạnh trên và dưới đi theo u tăng (trái sang phải), cạnh trái và phải đi theo v tăng (trên xuống dưới).
    struct Edges: Equatable {
        var top: [Double]
        var right: [Double]
        var bottom: [Double]
        var left: [Double]

        subscript(side: Side) -> [Double] {
            get {
                switch side {
                case .top: return top
                case .right: return right
                case .bottom: return bottom
                case .left: return left
                }
            }
            set {
                switch side {
                case .top: top = newValue
                case .right: right = newValue
                case .bottom: bottom = newValue
                case .left: left = newValue
                }
            }
        }
    }

    enum Side: CaseIterable { case top, right, bottom, left }

    /// Ảnh gốc đã tô trắng phần nền còn sót trong tứ giác, kèm tứ giác đã thu sát giấy. Không có gì để tô hay không đủ
    /// bằng chứng thì trả nguyên ảnh và tứ giác đã đưa vào.
    static func prepared(_ image: CGImage, quad: CropQuad) -> (image: CGImage, quad: CropQuad) {
        guard let outline = outline(quad, in: image), let clean = masked(image, strips: outline.strips) else { return (image, quad) }
        return (clean, outline.quad)
    }

    static func outline(_ quad: CropQuad, in image: CGImage) -> Outline? {
        guard quad.isUsable, let map = ColorMap(image, maxEdge: workingEdge) else { return nil }
        return outline(quad, in: map)
    }

    // MARK: Phép chiếu

    /// Phép chiếu từ hình vuông đơn vị (u sang phải, v xuống dưới) về tứ giác, tọa độ 0...1 gốc trên trái.
    struct Projection {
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

        /// Điểm của hình vuông đơn vị trong tọa độ của `CropQuad` (gốc dưới trái).
        func point(_ u: Double, _ v: Double) -> CGPoint {
            let p = map(u, v)
            return CGPoint(x: p.x, y: 1 - p.y)
        }
    }

    /// Điểm trên hình vuông nắn: `along` chạy dọc cạnh, `depth` là độ lùi vào trong tính từ cạnh (âm là ra ngoài).
    static func point(_ side: Side, along: Double, depth: Double) -> (u: Double, v: Double) {
        switch side {
        case .top: return (along, depth)
        case .bottom: return (along, 1 - depth)
        case .left: return (depth, along)
        case .right: return (1 - depth, along)
        }
    }

    // MARK: Dò mép

    typealias Color = (Double, Double, Double)

    /// Điều một đường đọc cho biết.
    enum Reading: Equatable {
        /// Mép giấy ở độ sâu này, tính bằng bước đọc từ cạnh tứ giác.
        case edge(Double)
        /// Giấy đã ở ngay cạnh tứ giác.
        case paper
        /// Cả đường đọc là nền: mép giấy sâu hơn tầm dò, hay đường đọc đi dọc dải nền của cạnh kề.
        case desk
        /// Không kết luận được.
        case unknown
    }

    static func outline(_ quad: CropQuad, in map: ColorMap) -> Outline? {
        let projection = Projection(quad)
        let mapW = Double(map.width), mapH = Double(map.height)
        func color(_ u: Double, _ v: Double) -> Color? {
            let p = projection.map(u, v)
            guard p.x >= 0, p.y >= 0, p.x <= 1, p.y <= 1 else { return nil }
            return map.interpolated(CGPoint(x: p.x * mapW, y: p.y * mapH))
        }
        func pixels(_ from: (Double, Double), _ to: (Double, Double)) -> Double {
            let p = projection.map(from.0, from.1), q = projection.map(to.0, to.1)
            return hypot((p.x - q.x) * mapW, (p.y - q.y) * mapH)
        }
        // Cỡ của hình vuông nắn tính bằng pixel ảnh làm việc, để mỗi bước đọc và mỗi đường đọc cách nhau chừng một pixel.
        let widthPx = max(pixels((0, 0.5), (1, 0.5)), 1), heightPx = max(pixels((0.5, 0), (0.5, 1)), 1)
        guard widthPx >= 48, heightPx >= 48 else { return nil }

        func size(_ side: Side) -> (along: Double, across: Double) {
            side == .top || side == .bottom ? (widthPx, heightPx) : (heightPx, widthPx)
        }
        // Mẫu nền ở vành ngoài của từng cạnh, theo vị trí dọc cạnh.
        var rings: [Side: [[Color]]] = [:]
        for side in Side.allCases {
            let count = Int(size(side).along.rounded())
            rings[side] = (0..<count).map { i in
                let t = (Double(i) + 0.5) / Double(count)
                return ring.compactMap { depth -> Color? in
                    let p = point(side, along: t, depth: -depth)
                    return color(p.u, p.v)
                }
            }
        }
        let common = palette(Side.allCases.flatMap { side in
            stride(from: 0, to: rings[side]!.count, by: 4).flatMap { rings[side]![$0] }
        }, share: commonShare)

        var edges = Edges(top: [], right: [], bottom: [], left: [])
        var proven = 0
        for side in Side.allCases {
            let (along, across) = size(side)
            let count = Int(along.rounded())
            let limit = Int((reach * across).rounded(.up))
            let readings = readings(side, ring: rings[side]!, common: common, across: across, color: color)

            let near = nearShare * across
            let close = readings.filter { reading in
                switch reading {
                case .paper: return true
                case .edge(let depth): return depth <= near
                default: return false
                }
            }.count
            guard Double(close) >= provenShare * Double(count) else {
                edges[side] = [Double](repeating: 0, count: count)
                continue
            }
            var depths = resolved(readings, bridge: Int(bridgeShare * Double(count)))
            depths = medianFiltered(depths, window: 5)
            depths = closed(depths, radius: max(Int(fiberShare * Double(count)) / 2, 1))
            let narrow = max(Int(narrowShare * Double(count)), 3)
            let wide = opened(depths, radius: narrow / 2)
            let allowance = crevice * across
            depths = zip(depths, wide).map { min($0, $1 + allowance) }
            // Mép đã dò là chỗ màu đổi nửa chừng; lẹm thêm một sợi để nửa còn lại không thành viền.
            edges[side] = depths.map { $0 > 0 ? min($0 + hairline, Double(limit)) / across : 0 }
            if edges[side].contains(where: { $0 > 0 }) { proven += 1 }
        }
        guard proven > 0 else { return nil }

        func mean(_ v: [Double]) -> Double { v.isEmpty ? 0 : v.reduce(0, +) / Double(v.count) }
        let kept = (1 - mean(edges.left) - mean(edges.right)) * (1 - mean(edges.top) - mean(edges.bottom))
        let share = 1 - kept
        guard share >= smallestShare, share <= largestShare else { return nil }

        // Cạnh nào cả chiều dài đều có nền thì thu tứ giác vào tới chỗ nông nhất: không bao giờ lẹm vào giấy.
        let trimTop = edges.top.min() ?? 0, trimBottom = edges.bottom.min() ?? 0
        let trimLeft = edges.left.min() ?? 0, trimRight = edges.right.min() ?? 0
        let tight = CropQuad(topLeft: projection.point(trimLeft, trimTop), topRight: projection.point(1 - trimRight, trimTop),
                             bottomRight: projection.point(1 - trimRight, 1 - trimBottom),
                             bottomLeft: projection.point(trimLeft, 1 - trimBottom))
        guard tight.isUsable else { return nil }

        // Dải nền của mỗi cạnh: từ ngoài cạnh tứ giác một chút (để không sót sợi nào ở biên) vào tới mép giấy.
        let outside = -0.01
        var strips: [[CGPoint]] = []
        for side in Side.allCases {
            let depths = edges[side]
            guard depths.contains(where: { $0 > 0 }) else { continue }
            let n = depths.count
            var inner: [CGPoint] = []
            inner.reserveCapacity(n + 2)
            func add(_ along: Double, _ depth: Double) {
                let p = point(side, along: along, depth: depth)
                inner.append(projection.point(p.u, p.v))
            }
            add(outside, depths[0])
            for i in 0..<n { add((Double(i) + 0.5) / Double(n), depths[i]) }
            add(1 - outside, depths[n - 1])
            let first = point(side, along: outside, depth: outside), last = point(side, along: 1 - outside, depth: outside)
            strips.append([projection.point(first.u, first.v)] + inner + [projection.point(last.u, last.v)])
        }
        return Outline(quad: tight, strips: strips, edges: edges, share: share)
    }

    /// Đọc mọi đường của một cạnh. `ring[i]` là mẫu nền ở vành ngoài của đường đọc thứ i, `common` là màu mặt bàn thấy quanh
    /// cả tứ giác; mỗi bước đọc dài `1 / across` phần chiều của hình vuông nắn.
    static func readings(_ side: Side, ring: [[Color]], common: [Color], across: Double,
                         color: (Double, Double) -> Color?) -> [Reading] {
        let count = ring.count
        let limit = Int((reach * across).rounded(.up))
        let radius = max(count / 100, 2)
        let shadow = max(Int((widestShadow * across).rounded()), paperRun)
        let stripe = max(Int((widestStripe * across).rounded()), paperSpan)
        // Màu trang theo vị trí dọc cạnh. Hai đầu cạnh lấy mẫu lùi vào trong: ở đó phía sâu của đường đọc còn là dải nền
        // của cạnh kề, không phải trang.
        let pages: [[Color]] = (0..<count).map { i in
            let t = (Double(i) + 0.5) / Double(count)
            return pageDepths.compactMap { extra -> Color? in
                let p = point(side, along: t, depth: reach + extra)
                return color(p.u, p.v)
            }
        }
        let wide = max(count / 40, 4)
        let inner = min(Int((reach + (pageDepths.last ?? 0)) * Double(count)) + wide, count / 2)
        var readings = [Reading](repeating: .unknown, count: count)
        for i in 0..<count {
            // Bảng màu của một đường đọc gom mẫu của các đường quanh nó, để một vật lạ nhỏ không thành nền và nền không
            // đổi giật cục giữa hai đường kề nhau.
            var desk = palette(ring[max(i - radius, 0)...min(i + radius, count - 1)].flatMap { $0 }, share: colorShare)
            for c in common where !desk.contains(where: { ColorMap.distance($0, c) <= sameColor }) { desk.append(c) }
            let centre = min(max(i, inner), count - 1 - inner)
            let sheet = palette(stride(from: max(centre - wide, 0), through: min(centre + wide, count - 1), by: max(wide / 6, 1))
                .flatMap { pages[$0] }, share: pageShare)
            desk.removeAll { known in sheet.contains { ColorMap.distance(known, $0) <= tolerance } }
            guard !desk.isEmpty else { continue }
            let t = (Double(i) + 0.5) / Double(count)
            readings[i] = staged(desk: desk, limit: limit, shadow: shadow, stripe: stripe) { steps in
                var profile: [Color] = []
                profile.reserveCapacity(steps)
                for k in 0..<steps {
                    let p = point(side, along: t, depth: Double(k) / across)
                    guard let c = color(p.u, p.v) else { break }
                    profile.append(c)
                }
                return profile
            }
        }
        return readings
    }

    /// Các màu chiếm ít nhất `share` phần mẫu, màu nhiều mẫu nhất đứng đầu.
    static func palette(_ samples: [Color], share: Double) -> [Color] {
        var clusters: [(sum: Color, count: Int)] = []
        for c in samples {
            var best: Int?
            var nearest = sameColor
            for (index, cluster) in clusters.enumerated() {
                let n = Double(cluster.count)
                let d = ColorMap.distance(c, (cluster.sum.0 / n, cluster.sum.1 / n, cluster.sum.2 / n))
                if d <= nearest {
                    nearest = d
                    best = index
                }
            }
            if let best {
                clusters[best].sum = (clusters[best].sum.0 + c.0, clusters[best].sum.1 + c.1, clusters[best].sum.2 + c.2)
                clusters[best].count += 1
            } else {
                clusters.append((c, 1))
            }
        }
        let fewest = max(Int((share * Double(samples.count)).rounded(.up)), 2)
        return clusters.filter { $0.count >= fewest }.sorted { $0.count > $1.count }.prefix(mostColors).map {
            let n = Double($0.count)
            return ($0.sum.0 / n, $0.sum.1 / n, $0.sum.2 / n)
        }
    }

    /// Phần lớn đường đọc gặp giấy ngay trong vài phần trăm đầu, nên chỉ đọc màu của đoạn đầu; đoạn đầu không kết luận được
    /// thì mới đọc hết tầm dò. Kết quả luôn bằng đúng kết quả đọc cả đường ngay từ đầu. `profile(n)` trả màu của n bước đầu.
    static func staged(desk: [Color], limit: Int, shadow: Int, stripe: Int, profile: (Int) -> [Color]) -> Reading {
        let short = Int((Double(limit) * firstLook).rounded(.up))
        if short < limit {
            let head = profile(short + stripe + deskRun + paperSpan + paperRun)
            let found = reading(head, desk: desk, limit: short, shadow: shadow, stripe: stripe, partial: true)
            if found != .desk { return found }
        }
        return reading(profile(limit + paperSpan + paperRun), desk: desk, limit: limit, shadow: shadow, stripe: stripe)
    }

    /// Đọc một đường từ cạnh tứ giác vào trong. `profile[k]` là màu ở bước k, `desk` là bảng màu nền, `limit` là số bước
    /// được phép dò, `shadow` là số bước liền nhau được coi là bóng của mép giấy, `stripe` là bề rộng lớn nhất của một
    /// dải nền lạ nằm ngay cạnh tứ giác. `partial` là khi `profile` chỉ là đoạn đầu của đường đọc: mọi chỗ mà kết quả còn
    /// tùy vào phần chưa đọc thì trả `.desk`, nghĩa là phải đọc tiếp.
    static func reading(_ profile: [Color], desk: [Color], limit: Int, shadow: Int, stripe: Int, partial: Bool = false) -> Reading {
        if shadow > 0, let found = scan(profile, desk: desk, limit: limit, shadow: shadow, stripe: stripe, partial: partial) {
            return found
        }
        return scan(profile, desk: desk, limit: limit, shadow: 0, stripe: stripe, partial: partial) ?? .unknown
    }

    /// Điểm có phải nền đang nằm trong bóng: cùng sắc với nền, tối hơn.
    static func isShadow(_ c: Color, of desk: Color) -> Bool {
        let power = desk.0 * desk.0 + desk.1 * desk.1 + desk.2 * desk.2
        guard power > 0 else { return false }
        let k = min(max((c.0 * desk.0 + c.1 * desk.1 + c.2 * desk.2) / power, darkestShadow), 1)
        return ColorMap.distance(c, (desk.0 * k, desk.1 * k, desk.2 * k)) <= tolerance
    }

    /// Một lượt đọc. Nil khi dải bóng dài quá `shadow` bước: nơi gọi đọc lại mà không coi gì là bóng.
    static func scan(_ profile: [Color], desk: [Color], limit: Int, shadow: Int, stripe: Int, partial: Bool = false) -> Reading? {
        guard profile.count >= paperRun + paperSpan, !desk.isEmpty else { return .unknown }
        let last = min(limit, profile.count - paperSpan)
        var colors = desk
        func match(_ c: Color) -> Int? {
            var best: Int?
            var nearest = tolerance
            for (index, known) in colors.enumerated() {
                let d = ColorMap.distance(c, known)
                if d <= nearest {
                    nearest = d
                    best = index
                }
            }
            return best
        }
        /// Chỗ nền trở lại sau một vệt bắt đầu ở `edge`, trong tầm `reach` bước.
        func deskResumes(after edge: Int, within reach: Int) -> Int? {
            var matched = 0
            var q = edge + paperRun
            while q < min(edge + reach + deskRun, profile.count) {
                matched = match(profile[q]) != nil ? matched + 1 : 0
                if matched == deskRun { return q - deskRun + 1 }
                q += 1
            }
            return nil
        }
        var run = 0
        var shaded = 0
        var k = 0
        while k < last {
            let c = profile[k]
            if let index = match(c) {
                run = 0
                shaded = 0
                let known = colors[index]
                colors[index] = (known.0 + (c.0 - known.0) * drift, known.1 + (c.1 - known.1) * drift,
                                 known.2 + (c.2 - known.2) * drift)
                k += 1
                continue
            }
            if shadow > 0, colors.contains(where: { isShadow(c, of: $0) }) {
                shaded += 1
                guard shaded <= shadow else { return nil }
                run = 0
                k += 1
                continue
            }
            run += 1
            guard run == paperRun else {
                k += 1
                continue
            }
            let edge = k - paperRun + 1
            // Một hạt bụi, một vệt sáng, hay một dải nền lạ ngay cạnh tứ giác: sau nó lại là nền, đi tiếp.
            if let resume = deskResumes(after: edge, within: edge == 0 ? stripe : paperSpan) {
                // Nền trở lại ở ngoài đoạn đang đọc: đọc cả đường mới biết.
                if partial, resume >= last { return .desk }
                if resume < last {
                    run = 0
                    shaded = 0
                    k = resume
                    continue
                }
            }
            guard edge > 0 else { return .paper }
            let paper = median(Array(profile[edge..<min(edge + paperSpan, profile.count)]))
            let contrast = colors.map { ColorMap.distance(paper, $0) }.min() ?? 0
            guard contrast >= smallestContrast else { return .unknown }
            let before = mean(profile[max(edge - 3, 0)..<edge])
            let after = mean(profile[(edge + 1)..<min(edge + 4, profile.count)])
            guard ColorMap.distance(before, after) >= sharpShare * contrast else { return .unknown }
            return .edge(crossing(profile, near: edge, from: before, to: paper))
        }
        return profile.count >= limit + paperSpan ? .desk : .unknown
    }

    /// Vị trí màu đi được nửa đường từ nền sang giấy, quanh bước `edge`, chính xác dưới một bước.
    static func crossing(_ profile: [Color], near edge: Int, from desk: Color, to paper: Color) -> Double {
        let d = (paper.0 - desk.0, paper.1 - desk.1, paper.2 - desk.2)
        let length = d.0 * d.0 + d.1 * d.1 + d.2 * d.2
        guard length > 0 else { return Double(edge) }
        func progress(_ k: Int) -> Double {
            let c = profile[k]
            return ((c.0 - desk.0) * d.0 + (c.1 - desk.1) * d.1 + (c.2 - desk.2) * d.2) / length
        }
        let lo = max(edge - 2, 1), hi = min(edge + 2, profile.count - 1)
        guard lo <= hi else { return Double(edge) }
        for k in lo...hi {
            let now = progress(k)
            guard now >= 0.5 else { continue }
            let before = progress(k - 1)
            guard now > before, before < 0.5 else { return Double(k) }
            return Double(k - 1) + (0.5 - before) / (now - before)
        }
        return Double(edge)
    }

    /// Độ sâu theo từng đường đọc, tính bằng bước đọc.
    ///
    /// Đường đọc toàn nền nằm ở đầu cạnh (đi dọc dải nền của cạnh kề) hay ở chỗ mép sâu quá tầm dò: lấy theo đường đọc được
    /// gần nhất, giữa hai bên thì lấy bên nông hơn. Đoạn không kết luận được mà ngắn thì nối thẳng giữa hai bên, dài thì
    /// để nguyên nền: thà sót nền hơn tô nhầm giấy.
    static func resolved(_ readings: [Reading], bridge: Int) -> [Double] {
        let n = readings.count
        var values = [Double?](repeating: nil, count: n)
        for i in 0..<n {
            switch readings[i] {
            case .edge(let depth): values[i] = depth
            case .paper: values[i] = 0
            default: break
            }
        }
        // Giá trị đọc được gần nhất về mỗi phía.
        var before = [Double?](repeating: nil, count: n), after = [Double?](repeating: nil, count: n)
        var last: Double?
        for i in 0..<n {
            if let v = values[i] { last = v }
            before[i] = last
        }
        last = nil
        for i in (0..<n).reversed() {
            if let v = values[i] { last = v }
            after[i] = last
        }
        for i in 0..<n where readings[i] == .desk {
            if let left = before[i], let right = after[i] {
                values[i] = min(left, right)
            } else {
                values[i] = before[i] ?? after[i]
            }
        }
        var result = [Double](repeating: 0, count: n)
        var i = 0
        while i < n {
            if let v = values[i] {
                result[i] = v
                i += 1
                continue
            }
            var j = i
            while j < n, values[j] == nil { j += 1 }
            if j - i <= bridge, i > 0, j < n, let left = values[i - 1], let right = values[j] {
                for k in i..<j { result[k] = left + (right - left) * Double(k - i + 1) / Double(j - i + 1) }
            }
            i = j
        }
        return result
    }

    static func medianFiltered(_ values: [Double], window: Int) -> [Double] {
        let half = window / 2
        return values.indices.map { i in
            let s = values[max(i - half, 0)...min(i + half, values.count - 1)].sorted()
            return s[s.count / 2]
        }
    }

    /// Bỏ nêm hẹp hơn `2 * radius` đường đọc: co rồi nở lại, phần còn lại không sâu hơn ban đầu ở bất kỳ đâu.
    static func opened(_ values: [Double], radius: Int) -> [Double] {
        guard radius > 0 else { return values }
        func sliding(_ v: [Double], _ pick: (ArraySlice<Double>) -> Double) -> [Double] {
            v.indices.map { pick(v[max($0 - radius, 0)...min($0 + radius, v.count - 1)]) }
        }
        return sliding(sliding(values) { $0.min() ?? 0 }) { $0.max() ?? 0 }
    }

    /// Lấp khía hẹp hơn `2 * radius` đường đọc: nở rồi co lại, phần còn lại không nông hơn ban đầu ở bất kỳ đâu.
    static func closed(_ values: [Double], radius: Int) -> [Double] {
        guard radius > 0 else { return values }
        func sliding(_ v: [Double], _ pick: (ArraySlice<Double>) -> Double) -> [Double] {
            v.indices.map { pick(v[max($0 - radius, 0)...min($0 + radius, v.count - 1)]) }
        }
        return sliding(sliding(values) { $0.max() ?? 0 }) { $0.min() ?? 0 }
    }

    static func mean(_ colors: ArraySlice<Color>) -> Color {
        guard !colors.isEmpty else { return (0, 0, 0) }
        let n = Double(colors.count)
        return (colors.reduce(0) { $0 + $1.0 } / n, colors.reduce(0) { $0 + $1.1 } / n, colors.reduce(0) { $0 + $1.2 } / n)
    }

    /// Trung vị theo từng kênh.
    static func median(_ colors: [Color]) -> Color {
        guard !colors.isEmpty else { return (0, 0, 0) }
        func middle(_ values: [Double]) -> Double { values.sorted()[values.count / 2] }
        return (middle(colors.map(\.0)), middle(colors.map(\.1)), middle(colors.map(\.2)))
    }

    // MARK: Tô nền

    /// Ảnh gốc với các dải nền được tô trắng. Giữ không gian màu của ảnh gốc (ảnh iPhone là Display P3), để phần giấy đi
    /// tiếp qua bước nắn đúng như khi không tô.
    static func masked(_ image: CGImage, strips: [[CGPoint]]) -> CGImage? {
        let w = image.width, h = image.height
        let own = image.colorSpace.flatMap { $0.model == .rgb && $0.supportsOutput ? $0 : nil }
        guard let space = own ?? CGColorSpace(name: CGColorSpace.sRGB),
              let ctx = CGContext(data: nil, width: w, height: h, bitsPerComponent: 8, bytesPerRow: 0, space: space,
                                  bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue) else { return nil }
        let rect = CGRect(x: 0, y: 0, width: w, height: h)
        ctx.draw(image, in: rect)
        ctx.setFillColor(gray: 1, alpha: 1)
        ctx.setShouldAntialias(true)
        for strip in strips where strip.count >= 3 {
            ctx.beginPath()
            ctx.move(to: CGPoint(x: strip[0].x * rect.width, y: strip[0].y * rect.height))
            for p in strip.dropFirst() { ctx.addLine(to: CGPoint(x: p.x * rect.width, y: p.y * rect.height)) }
            ctx.closePath()
            ctx.fillPath()
        }
        return ctx.makeImage()
    }
}
