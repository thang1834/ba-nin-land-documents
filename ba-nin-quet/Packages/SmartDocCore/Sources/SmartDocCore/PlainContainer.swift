import CoreGraphics
import Foundation

/// Vật chứa giấy tờ: khay nhựa, tấm lót hay chính mặt bàn, thứ mà giấy tờ nằm bên trong chứ không phải thứ được chụp.
///
/// Trên ảnh thật (thẻ căn cước trong khay nhựa xanh nhạt, 10/11/2026) các bộ dò đều chỉ vào cái khay: nó là hình chữ nhật
/// lớn nhất, mép rõ nhất, còn tấm thẻ bên trong bị coi là chi tiết của nó. Ở đây một tứ giác lớn là nền (`isBackdrop`) khi:
///
/// - mỗi cạnh của nó là mép thật của một vật (hai phía khác màu) hoặc nằm sát mép khung: tứ giác lệch một góc, có cạnh chạy
///   vắt qua mặt bàn, không được xét;
/// - bề mặt bên trong là một màu trơn, đổi dần theo ánh sáng (sàn khay), và không có nét in nào của riêng nó: nét mực chỉ
///   nằm trong các vật đặc đặt trên sàn (tấm thẻ, tờ giấy, bàn tay đang giữ thẻ);
/// - và hoặc nó có vành (`rimmed`), hoặc nó chạm, bị cắt hay nằm sát mép khung và các vật trên sàn chỉ chiếm một phần nhỏ.
///
/// Vành là thành khay: một dải khác màu sàn chạy liền suốt cạnh, rộng đều, giữa mép tứ giác và sàn. Chữ, dấu hay ô in nằm
/// gần mép một tờ giấy chỉ chặn sàn ở vài chỗ nên không phải vành; tờ giấy thì màu giấy chạy ra tới sát mép. Phải thấy
/// vành ở ít nhất hai cạnh, và cạnh nào không có vành thì phải nằm sát mép khung (khay bị khung cắt ở phía đó).
///
/// Vật đặt trên sàn thì che kín sàn. Chữ đậm cỡ lớn cũng thành mảng "đặc" ở cỡ ô này, nhưng giữa các nét vẫn thấy màu sàn
/// (`porousShare`), nên nó được đếm là nét in của bề mặt chứ không phải vật. Phép đo màu vẫn có thể sót chữ nhỏ hay nhạt,
/// nên nơi gọi còn hỏi bộ dò vùng chữ (`carriesText`): chữ nằm ngay trên bề mặt thì đó là một trang giấy, không phải vật chứa.
///
/// Ảnh làm việc chia thành ô vuông `cell` pixel. Mỗi ô có màu nền (trung vị theo độ sáng) và phần pixel lệch khỏi màu đó:
/// ô trơn gần màu sàn là sàn; ô có nét lệch trên nền màu sàn là nét mực; còn lại là vật đặc.
///
/// Chưa làm được: giấy tờ che quá nửa sàn khay (khi đó mặt giấy mới là mảng trơn lớn nhất), và khay nằm trọn trong khung mà
/// bộ dò chỉ bám mép trong của vành (không còn thấy vành, không chạm khung). Cả hai giữ cách xử lý cũ.
struct PlainContainer {
    static let workingEdge = 960
    static let cell = 12
    /// Nhỏ hơn chừng này phần khung thì không xét: vật chứa luôn lớn hơn thứ nằm trong nó nhiều lần.
    static let smallestArea: CGFloat = 0.2
    /// Pixel lệch màu nền của ô quá mức này là nét mực hay mép vật. Đốm trên nhựa thật lệch 0,12–0,15 ở vài pixel.
    static let inkStep = 0.13
    /// Ô trơn: nhiều nhất chừng này phần pixel lệch. Một đốm chiếm 2–4 pixel của ô 144 pixel; dòng chữ đi qua ô chiếm trên 10 %.
    static let flatShare = 0.035
    /// Hai ô sàn kề nhau lệch màu nhiều nhất chừng này. Ánh sáng đổi dần đo được 0,23 trên cả khung, tức 0,003 mỗi ô.
    static let neighbourStep = 0.035
    /// Ô cách màu sàn gần nhất dưới mức này là cùng bề mặt.
    static let floorTolerance = 0.07
    /// Sàn trơn phải chiếm chừng này phần bên trong vành. Đã thấy vành thì chắc chắn không phải tờ giấy, nên giấy tờ lớn
    /// nằm trong khay được che nhiều sàn hơn.
    static let floorShare = 0.5
    static let rimmedFloorShare = 0.25
    /// Vành sâu nhất còn dò, và nông nhất để tính là vành, theo phần cạnh ngắn của tứ giác. Thành khay đo được 7,6 %;
    /// tứ giác của Vision lệch mép giấy 1–2 %.
    static let deepestRim: CGFloat = 0.14
    static let shallowestRim: CGFloat = 0.03
    /// Số cạnh phải có vành.
    static let rimSides = 2
    /// Vành chạy liền suốt cạnh: chừng này phần đường dò phải gặp sàn, và chừng này phần trong số đó gặp sàn ở cùng một độ
    /// sâu (lệch nhiều nhất một ô).
    static let rimCoverage = 0.9
    static let rimSteadiness = 0.8
    /// Cạnh của tứ giác là mép thật khi hai phía khác màu ở ít nhất chừng này phần đường đo, như `edgesAreClear`.
    static let clearEdge = 0.6
    /// Mảng đặc mà từ chừng này phần pixel của nó vẫn là màu sàn thì là chữ đậm in trên bề mặt, không phải vật đặt lên.
    /// Chữ đậm đo được 0,35–0,41; thẻ căn cước thật trên khay cùng tông màu 0,09–0,13; ô in đặc, bàn tay dưới 0,06.
    static let porousShare = 0.25
    /// Vùng chữ của bộ dò là chữ thật trên bề mặt khi ít nhất chừng này phần ô của nó có nét mực nằm ngoài mọi vật đặc.
    static let textShare = 0.3
    /// Vật đặc nhỏ hơn chừng này ô là chấm in hay đốm bẩn.
    static let smallestIsland = 4
    /// Từ chừng này ô có nét mực nằm ngoài các vật đặc thì bề mặt là một trang in. Chỉ tính các mảng liền từ `printRun` ô.
    static let printCells = 6
    static let printRun = 3
    /// Cạnh nằm cách mép khung dưới mức này (cả hai đầu) là sát mép: vành khay nằm ngay mép khung, tứ giác bám mép trong của vành.
    static let nearFrame: CGFloat = 0.035
    /// Không thấy vành thì các vật trên sàn chỉ được chiếm chừng này phần bề mặt. Nhiều hơn thì đó có thể là một trang giấy
    /// có mảng in lớn (trang phải của cuốn sổ mở, sáng tối khác trang trái), không phải vật nằm trên tấm lót.
    static let largestLoad = 0.3
    /// Giấy tờ có nét in: ít nhất chừng này phần ô của nó không trơn. Thẻ căn cước thật đo được 0,82–0,91, tờ đơn thưa chữ
    /// 0,2; bàn tay hay miếng nhựa trơn thì gần 0.
    static let smallestDetail = 0.1
    /// Vùng phân tích lại nới quanh các vật trên sàn chừng này lần cạnh dài của khung bao chúng.
    static let focusMargin: CGFloat = 0.6

    private enum Kind: UInt8 { case floor, inked, solid }

    /// Tứ giác chạm, bị cắt hay nằm sát mép khung.
    let runsOffFrame: Bool
    /// Có vành ở ít nhất `rimSides` cạnh, các cạnh còn lại nằm sát mép khung: không phải tờ giấy.
    let rimmed: Bool
    /// Phần bên trong vành (sàn khay), tọa độ như `CropQuad`.
    let interior: CropQuad
    /// Vùng nên phân tích lại, pixel ảnh gốc, gốc trên trái. Nil khi trên sàn không có vật đặc nào.
    let focus: CGRect?
    /// Có nét in nằm ngoài các vật đặc.
    let hasPrint: Bool
    /// Các vật trên sàn chiếm quá `largestLoad`.
    let crowded: Bool
    private let imageSize: CGSize
    private let cols: Int, rows: Int
    private let grid: CGSize
    /// Ô không trơn: có nét in, hoa văn hay mép vật đi qua.
    private let detail: [Bool]
    /// Ô mang màu sàn (sàn trơn hay sàn có nét mực), ô nằm bên trong vành, và ô thuộc một vật đặc đặt trên sàn.
    private let surface: [Bool]
    private let within: [Bool]
    private let object: [Bool]

    /// Nil khi `quad` không bao một bề mặt trơn: không phải vật chứa, cũng không phải tờ giấy trơn.
    init?(_ quad: CropQuad, in image: CGImage) {
        guard quad.isConvex, quad.area >= Self.smallestArea, let map = ColorMap(image, maxEdge: Self.workingEdge) else { return nil }
        let size = Self.cell, cols = map.width / size, rows = map.height / size
        guard cols >= 8, rows >= 8 else { return nil }
        let count = cols * rows
        func index(_ x: Int, _ y: Int) -> Int { y * cols + x }
        /// Tâm ô theo tọa độ 0...1 gốc dưới trái.
        func centre(_ x: Int, _ y: Int) -> CGPoint {
            CGPoint(x: (CGFloat(x) + 0.5) * CGFloat(size) / CGFloat(map.width), y: 1 - (CGFloat(y) + 0.5) * CGFloat(size) / CGFloat(map.height))
        }

        // Màu nền và độ trơn của từng ô.
        var colour = [(Double, Double, Double)](repeating: (0, 0, 0), count: count)
        var flat = [Bool](repeating: false, count: count)
        let step = Int((Self.inkStep * 255).rounded()), allowed = Int(Self.flatShare * Double(size * size))
        map.withBytes { bytes in
            var order = [(Int, Int)](repeating: (0, 0), count: size * size)
            for cy in 0..<rows {
                for cx in 0..<cols {
                    var n = 0
                    for y in (cy * size)..<((cy + 1) * size) {
                        var i = (y * map.width + cx * size) * 4
                        for _ in 0..<size {
                            order[n] = (Int(bytes[i]) + Int(bytes[i + 1]) + Int(bytes[i + 2]), i)
                            n += 1
                            i += 4
                        }
                    }
                    order.sort { $0.0 < $1.0 }
                    // Nền của ô: trung bình một phần năm số pixel quanh trung vị độ sáng, nét mực chiếm dưới nửa ô không lọt vào.
                    var r = 0, g = 0, b = 0
                    let middle = (n * 2 / 5)..<(n * 3 / 5)
                    for k in middle {
                        let i = order[k].1
                        r += Int(bytes[i]); g += Int(bytes[i + 1]); b += Int(bytes[i + 2])
                    }
                    r /= middle.count; g /= middle.count; b /= middle.count
                    var off = 0
                    for k in 0..<n {
                        let i = order[k].1
                        if max(abs(Int(bytes[i]) - r), abs(Int(bytes[i + 1]) - g), abs(Int(bytes[i + 2]) - b)) > step { off += 1 }
                    }
                    colour[index(cx, cy)] = (Double(r) / 255, Double(g) / 255, Double(b) / 255)
                    flat[index(cx, cy)] = off <= allowed
                }
            }
        }

        var inside = [Bool](repeating: false, count: count)
        for y in 0..<rows { for x in 0..<cols { inside[index(x, y)] = quad.contains(centre(x, y)) } }

        // Sàn: mảng ô trơn liền nhau lớn nhất, màu đổi dần từ ô này sang ô kề.
        var label = [Int](repeating: -1, count: count)
        var best = (label: -1, size: 0), next = 0
        var stack: [Int] = []
        for start in 0..<count where inside[start] && flat[start] && label[start] < 0 {
            var members = 0
            label[start] = next
            stack.append(start)
            while let at = stack.popLast() {
                members += 1
                let x = at % cols, y = at / cols
                for (nx, ny) in [(x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)] where nx >= 0 && ny >= 0 && nx < cols && ny < rows {
                    let to = index(nx, ny)
                    guard inside[to], flat[to], label[to] < 0, ColorMap.distance(colour[at], colour[to]) <= Self.neighbourStep else { continue }
                    label[to] = next
                    stack.append(to)
                }
            }
            if members > best.size { best = (next, members) }
            next += 1
        }
        guard best.size > 0 else { return nil }

        // Màu sàn gần nhất tại mọi ô, loang từ các ô sàn ra.
        var local = colour
        var reached = [Bool](repeating: false, count: count)
        var queue: [Int] = []
        for i in 0..<count where label[i] == best.label {
            reached[i] = true
            queue.append(i)
        }
        var head = 0
        while head < queue.count {
            let at = queue[head]
            head += 1
            let x = at % cols, y = at / cols
            for (nx, ny) in [(x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)] where nx >= 0 && ny >= 0 && nx < cols && ny < rows {
                let to = index(nx, ny)
                guard !reached[to] else { continue }
                reached[to] = true
                local[to] = local[at]
                queue.append(to)
            }
        }
        var kind = [Kind](repeating: .solid, count: count)
        for i in 0..<count {
            if label[i] == best.label {
                kind[i] = .floor
            } else if ColorMap.distance(colour[i], local[i]) <= Self.floorTolerance {
                kind[i] = flat[i] ? .floor : .inked
            }
        }

        // Vành: từ mỗi cạnh đi vào theo pháp tuyến tới ô sàn đầu tiên.
        let corners = quad.corners.map(map.point), middle = map.point(quad.center)
        var shortest = CGFloat.infinity
        for i in 0..<4 { shortest = min(shortest, hypot(corners[i].x - corners[(i + 1) % 4].x, corners[i].y - corners[(i + 1) % 4].y)) }
        let reach = max(Int((Self.deepestRim * shortest / CGFloat(size)).rounded(.up)), 2)
        var lines: [(origin: CGPoint, direction: CGPoint)] = []
        var rims = 0, open = 0
        let clear = DocumentCrop.clearShares(quad, in: map)
        for i in 0..<4 {
            let a = corners[i], b = corners[(i + 1) % 4]
            let length = hypot(b.x - a.x, b.y - a.y)
            guard length > 0 else { return nil }
            let direction = CGPoint(x: (b.x - a.x) / length, y: (b.y - a.y) / length)
            var normal = CGPoint(x: -direction.y, y: direction.x)
            if normal.x * (middle.x - a.x) + normal.y * (middle.y - a.y) < 0 { normal = CGPoint(x: -normal.x, y: -normal.y) }
            var depths: [Int] = []
            let samples = 25
            for sample in 0..<samples {
                let t = 0.15 + 0.7 * CGFloat(sample) / CGFloat(samples - 1)
                let p = CGPoint(x: a.x + (b.x - a.x) * t, y: a.y + (b.y - a.y) * t)
                for depth in 0...reach {
                    let q = CGPoint(x: p.x + normal.x * (CGFloat(depth) + 0.5) * CGFloat(size), y: p.y + normal.y * (CGFloat(depth) + 0.5) * CGFloat(size))
                    let x = Int(q.x) / size, y = Int(q.y) / size
                    guard q.x >= 0, q.y >= 0, x < cols, y < rows else { continue }
                    if kind[index(x, y)] == .floor {
                        depths.append(depth)
                        break
                    }
                }
            }
            // Cạnh mà phần lớn đường dò không gặp sàn thì tứ giác không bao một bề mặt trơn.
            guard depths.count * 2 > samples else { return nil }
            // Cạnh phải là mép thật của vật, hoặc nằm sát mép khung nơi không còn phía ngoài để so. Tứ giác có một góc bị
            // kéo lệch thì hai cạnh kề góc đó chạy vắt qua mặt bàn: không phải đường bao của bề mặt nào cả.
            let side = (quad.corners[i], quad.corners[(i + 1) % 4])
            let atFrame = Self.isNearFrame(side.0, side.1)
            let edged = clear[i].map { $0 >= Self.clearEdge } ?? true
            guard edged || atFrame else { return nil }
            depths.sort()
            let depth = depths[depths.count / 2]
            let steady = depths.filter { abs($0 - depth) <= 1 }.count
            // Vành: sàn bắt đầu sâu trong mép, ở cùng một độ sâu suốt cạnh. Cạnh trùng mép khung cũng tính: tờ giấy bị khung
            // cắt thì màu giấy bắt đầu ngay từ mép, thành khay thì không.
            if edged, CGFloat(depth * size) >= Self.shallowestRim * shortest, Double(depths.count) >= Self.rimCoverage * Double(samples),
               Double(steady) >= Self.rimSteadiness * Double(depths.count) {
                rims += 1
            } else if !atFrame {
                open += 1
            }
            let inset = CGFloat(depth + 1) * CGFloat(size)
            lines.append((CGPoint(x: a.x + normal.x * inset, y: a.y + normal.y * inset), direction))
        }
        // Bên trong vành: bốn cạnh đã lùi vào cắt nhau.
        var inner: [CGPoint] = []
        for i in 0..<4 {
            let p = lines[(i + 3) % 4], q = lines[i]
            let cross = p.direction.x * q.direction.y - p.direction.y * q.direction.x
            guard abs(cross) > 1e-6 else { return nil }
            let t = ((q.origin.x - p.origin.x) * q.direction.y - (q.origin.y - p.origin.y) * q.direction.x) / cross
            let hit = CGPoint(x: p.origin.x + p.direction.x * t, y: p.origin.y + p.direction.y * t)
            inner.append(CGPoint(x: hit.x / CGFloat(map.width), y: 1 - hit.y / CGFloat(map.height)))
        }
        let interior = CropQuad(topLeft: inner[0], topRight: inner[1], bottomRight: inner[2], bottomLeft: inner[3])
        guard interior.isConvex else { return nil }
        var within = [Bool](repeating: false, count: count)
        var cells = 0, plain = 0
        for y in 0..<rows {
            for x in 0..<cols where interior.contains(centre(x, y)) {
                within[index(x, y)] = true
                cells += 1
                if kind[index(x, y)] == .floor { plain += 1 }
            }
        }
        guard cells > 0, Double(plain) >= (rims >= Self.rimSides ? Self.rimmedFloorShare : Self.floorShare) * Double(cells) else { return nil }

        // Vật đặc trên sàn: các mảng ô đặc liền nhau (kể cả chéo) đủ lớn.
        var island = [Bool](repeating: false, count: count), covered = [Bool](repeating: false, count: count)
        var seen = [Bool](repeating: false, count: count)
        var box: (x0: Int, y0: Int, x1: Int, y1: Int)?, printed: (x0: Int, y0: Int, x1: Int, y1: Int)?
        var printedCells = 0
        for start in 0..<count where within[start] && kind[start] == .solid && !seen[start] {
            var members: [Int] = []
            seen[start] = true
            stack.append(start)
            while let at = stack.popLast() {
                members.append(at)
                let x = at % cols, y = at / cols
                for ny in max(y - 1, 0)...min(y + 1, rows - 1) {
                    for nx in max(x - 1, 0)...min(x + 1, cols - 1) {
                        let to = index(nx, ny)
                        guard within[to], kind[to] == .solid, !seen[to] else { continue }
                        seen[to] = true
                        stack.append(to)
                    }
                }
            }
            guard members.count >= Self.smallestIsland else { continue }
            // Vật thật che kín sàn. Mảng "đặc" mà giữa các nét vẫn thấy màu sàn là chữ đậm in trên chính bề mặt này: nó
            // không phải vật, và được đếm vào nét in ở dưới.
            var through = 0
            let tolerance = Int((Self.floorTolerance * 255).rounded())
            map.withBytes { bytes in
                for at in members {
                    let cx = at % cols, cy = at / cols
                    let r = Int((local[at].0 * 255).rounded()), g = Int((local[at].1 * 255).rounded()), b = Int((local[at].2 * 255).rounded())
                    for y in (cy * size)..<((cy + 1) * size) {
                        var i = (y * map.width + cx * size) * 4
                        for _ in 0..<size {
                            if max(abs(Int(bytes[i]) - r), abs(Int(bytes[i + 1]) - g), abs(Int(bytes[i + 2]) - b)) <= tolerance { through += 1 }
                            i += 4
                        }
                    }
                }
            }
            guard Double(through) < Self.porousShare * Double(members.count * size * size) else { continue }
            var spanX = [Int: (Int, Int)](), spanY = [Int: (Int, Int)]()
            for at in members {
                island[at] = true
                let x = at % cols, y = at / cols
                box = box.map { (min($0.x0, x), min($0.y0, y), max($0.x1, x), max($0.y1, y)) } ?? (x, y, x, y)
                if !flat[at] {
                    printed = printed.map { (min($0.x0, x), min($0.y0, y), max($0.x1, x), max($0.y1, y)) } ?? (x, y, x, y)
                    printedCells += 1
                }
                spanX[y] = spanX[y].map { (min($0.0, x), max($0.1, x)) } ?? (x, x)
                spanY[x] = spanY[x].map { (min($0.0, y), max($0.1, y)) } ?? (y, y)
            }
            // Phần nằm giữa hai mép của vật theo hàng và theo cột cũng thuộc về vật: chữ in trên tấm thẻ nhạt màu.
            for (y, span) in spanX { for x in span.0...span.1 { covered[index(x, y)] = true } }
            for (x, span) in spanY { for y in span.0...span.1 { covered[index(x, y)] = true } }
        }
        // Nét in: ô có nét mực hay chấm đặc lẻ, không nằm trong hay sát vật đặc nào (bóng đổ quanh vật). Đốm trên nhựa rơi vào
        // từng ô lẻ; chữ thì nối thành dải, nên chỉ đếm các mảng từ `printRun` ô trở lên.
        var mark = [Bool](repeating: false, count: count)
        for y in 0..<rows {
            for x in 0..<cols where within[index(x, y)] && !covered[index(x, y)] && kind[index(x, y)] != .floor {
                var beside = false
                for ny in max(y - 2, 0)...min(y + 2, rows - 1) {
                    for nx in max(x - 2, 0)...min(x + 2, cols - 1) where covered[index(nx, ny)] { beside = true }
                }
                mark[index(x, y)] = !beside
            }
        }
        var marks = 0
        seen = [Bool](repeating: false, count: count)
        for start in 0..<count where mark[start] && !seen[start] {
            var members = 0
            seen[start] = true
            stack.append(start)
            while let at = stack.popLast() {
                members += 1
                let x = at % cols, y = at / cols
                for ny in max(y - 1, 0)...min(y + 1, rows - 1) {
                    for nx in max(x - 1, 0)...min(x + 1, cols - 1) {
                        let to = index(nx, ny)
                        guard mark[to], !seen[to] else { continue }
                        seen[to] = true
                        stack.append(to)
                    }
                }
            }
            if members >= Self.printRun { marks += members }
        }

        rimmed = rims >= Self.rimSides && open == 0
        runsOffFrame = DocumentCrop.runsOffFrame(quad) || (0..<4).contains { Self.isNearFrame(quad.corners[$0], quad.corners[($0 + 1) % 4]) }
        self.interior = interior
        surface = kind.map { $0 != .solid }
        self.within = within
        object = covered
        hasPrint = marks >= Self.printCells
        let load = (0..<count).filter { within[$0] && covered[$0] }.count
        crowded = Double(load) > Self.largestLoad * Double(cells)
        imageSize = CGSize(width: image.width, height: image.height)
        self.cols = cols
        self.rows = rows
        grid = CGSize(width: CGFloat(size) / CGFloat(map.width), height: CGFloat(size) / CGFloat(map.height))
        detail = flat.map { !$0 }
        // Vùng nhìn lại bám theo phần có nét in của các vật (tấm thẻ), không theo mảng trơn (bàn tay thò vào từ mép khung).
        guard let box = printedCells >= Self.smallestIsland ? printed : box else {
            focus = nil
            return
        }
        // Hình chữ nhật thẳng trục nằm trong phần bên trong vành, pixel ảnh gốc gốc trên trái.
        let xs = inner.map(\.x).sorted(), ys = inner.map { 1 - $0.y }.sorted()
        let room = CGRect(x: xs[1] * imageSize.width, y: ys[1] * imageSize.height,
                          width: (xs[2] - xs[1]) * imageSize.width, height: (ys[2] - ys[1]) * imageSize.height)
        let scale = imageSize.width / CGFloat(map.width) * CGFloat(size)
        let objects = CGRect(x: CGFloat(box.x0) * scale, y: CGFloat(box.y0) * scale,
                             width: CGFloat(box.x1 - box.x0 + 1) * scale, height: CGFloat(box.y1 - box.y0 + 1) * scale)
        let margin = Self.focusMargin * max(objects.width, objects.height)
        var region = objects.insetBy(dx: -margin, dy: -margin).intersection(room)
        if region.isNull || region.width * region.height >= 0.7 * room.width * room.height { region = room }
        region = region.integral.intersection(CGRect(origin: .zero, size: imageSize))
        focus = region.width >= 64 && region.height >= 64 ? region : nil
    }

    /// Bề mặt trơn có vành, hoặc chạm khung và chỉ mang vài vật nhỏ, không có nét in của riêng nó: là nền, không phải giấy tờ.
    /// Còn phải hỏi `carriesText` trước khi tin.
    var isBackdrop: Bool { !hasPrint && (rimmed || (runsOffFrame && !crowded)) }

    /// Cạnh nằm sát mép khung: cả hai đầu cách cùng một mép dưới `nearFrame`.
    private static func isNearFrame(_ a: CGPoint, _ b: CGPoint) -> Bool {
        let m = nearFrame
        return (a.x <= m && b.x <= m) || (a.x >= 1 - m && b.x >= 1 - m) || (a.y <= m && b.y <= m) || (a.y >= 1 - m && b.y >= 1 - m)
    }

    /// Có chữ nằm ngay trên bề mặt. `regions` là các vùng chữ của bộ dò (bốn góc, tọa độ như `CropQuad`). Vùng chữ mà phần
    /// đáng kể số ô của nó có nét mực nằm ngoài mọi vật đặc là chữ in trên chính bề mặt này: một trang giấy. Chữ trên tấm
    /// thẻ hay tờ giấy đặt trong khay nằm trọn trong vật đó; "chữ" mà bộ dò thấy trên đốm của mặt nhựa hay dọc thành khay
    /// thì gần như không có ô nào có nét.
    func carriesText(_ regions: [[CGPoint]]) -> Bool {
        for region in regions where region.count >= 3 {
            let xs = region.map { Int(($0.x / grid.width).rounded(.down)) }, ys = region.map { Int(((1 - $0.y) / grid.height).rounded(.down)) }
            guard let left = xs.min(), let right = xs.max(), let top = ys.min(), let bottom = ys.max() else { continue }
            let x0 = max(left, 0), x1 = min(right, cols - 1), y0 = max(top, 0), y1 = min(bottom, rows - 1)
            guard x0 <= x1, y0 <= y1 else { continue }
            var total = 0, inked = 0
            for y in y0...y1 {
                for x in x0...x1 where within[y * cols + x] {
                    total += 1
                    if !object[y * cols + x], detail[y * cols + x] || !surface[y * cols + x] { inked += 1 }
                }
            }
            if inked >= 2, Double(inked) >= Self.textShare * Double(total) { return true }
        }
        return false
    }

    /// Phần ô không trơn trong tứ giác (tọa độ của ảnh gốc).
    func detailShare(in quad: CropQuad) -> Double {
        var total = 0, busy = 0
        for y in 0..<rows {
            for x in 0..<cols where quad.contains(CGPoint(x: (CGFloat(x) + 0.5) * grid.width, y: 1 - (CGFloat(y) + 0.5) * grid.height)) {
                total += 1
                if detail[y * cols + x] { busy += 1 }
            }
        }
        return total > 0 ? Double(busy) / Double(total) : 0
    }

    /// Tứ giác đo trên ảnh vùng `focus` (0...1 gốc dưới trái) về tọa độ của ảnh gốc.
    func framed(_ quad: CropQuad, from region: CGRect) -> CropQuad {
        func move(_ p: CGPoint) -> CGPoint { framed(p, from: region) }
        return CropQuad(topLeft: move(quad.topLeft), topRight: move(quad.topRight), bottomRight: move(quad.bottomRight), bottomLeft: move(quad.bottomLeft))
    }

    func framed(_ p: CGPoint, from region: CGRect) -> CGPoint {
        CGPoint(x: (region.minX + p.x * region.width) / imageSize.width,
                y: 1 - (region.minY + (1 - p.y) * region.height) / imageSize.height)
    }
}
