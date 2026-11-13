import CoreGraphics
import Foundation
import Testing
@testable import SmartDocCore

/// Mọi ảnh đều vẽ giả ngay trong test, không có dữ liệu từ giấy tờ thật.
@Suite struct PaperFlattenerTests {
    // MARK: Cảnh giả

    /// Tờ giấy sáng trên bàn tối. Mép giấy là hàm của vị trí dọc cạnh, tính bằng pixel, gốc trên trái.
    struct Scene {
        var width = 1200, height = 900
        var desk: (Double, Double, Double) = (0.22, 0.14, 0.10)
        var paper: (Double, Double, Double) = (0.93, 0.90, 0.84)
        var top: (Double) -> Double = { _ in 90 }
        var bottom: (Double) -> Double = { _ in 810 }
        var left: (Double) -> Double = { _ in 120 }
        var right: (Double) -> Double = { _ in 1080 }
        /// Hệ số sáng theo điểm: bóng đổ phủ cả giấy lẫn bàn.
        var light: (Double, Double) -> Double = { _, _ in 1 }
        /// Vật đè lên cảnh: bút, ngón tay.
        var objects: [(CGRect, (Double, Double, Double))] = []

        func render() -> CGImage {
            var bytes = [UInt8](repeating: 255, count: width * height * 4)
            for y in 0..<height {
                for x in 0..<width {
                    let fx = Double(x) + 0.5, fy = Double(y) + 0.5
                    let onPaper = fx >= left(fy) && fx <= right(fy) && fy >= top(fx) && fy <= bottom(fx)
                    var colour = onPaper ? paper : desk
                    if onPaper {
                        // Khung in và vài dòng chữ nằm sâu trong trang; ô đỏ đánh dấu tâm trang.
                        let frame = (abs(fx - 240) < 1.5 || abs(fx - 960) < 1.5) && fy > 200 && fy < 700
                            || (abs(fy - 200) < 1.5 || abs(fy - 700) < 1.5) && fx > 240 && fx < 960
                        let line = fx > 300 && fx < 900 && fy > 260 && fy < 640 && Int(fy) % 40 < 3
                        if frame || line { colour = (0.15, 0.15, 0.18) }
                        if abs(fx - 600) < 12 && abs(fy - 450) < 12 { colour = (0.85, 0.1, 0.1) }
                    }
                    for (rect, c) in objects where rect.contains(CGPoint(x: fx, y: fy)) { colour = c }
                    let l = light(fx, fy)
                    let i = (y * width + x) * 4
                    bytes[i] = UInt8(min(colour.0 * l, 1) * 255)
                    bytes[i + 1] = UInt8(min(colour.1 * l, 1) * 255)
                    bytes[i + 2] = UInt8(min(colour.2 * l, 1) * 255)
                }
            }
            return bytes.withUnsafeMutableBytes { raw in
                CGContext(data: raw.baseAddress, width: width, height: height, bitsPerComponent: 8, bytesPerRow: width * 4,
                          space: CGColorSpace(name: CGColorSpace.sRGB)!, bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue)!.makeImage()!
            }
        }

        /// Tứ giác thẳng trục quanh hộp pixel đã cho, nới ra `allowance` pixel như phần nới an toàn của bộ cắt.
        func quad(x0: Double = 120, y0: Double = 90, x1: Double = 1080, y1: Double = 810, allowance: Double = 18) -> CropQuad {
            let w = Double(width), h = Double(height)
            func p(_ x: Double, _ y: Double) -> CGPoint { CGPoint(x: x / w, y: 1 - y / h) }
            return CropQuad(topLeft: p(x0 - allowance, y0 - allowance), topRight: p(x1 + allowance, y0 - allowance),
                            bottomRight: p(x1 + allowance, y1 + allowance), bottomLeft: p(x0 - allowance, y1 + allowance))
        }
    }

    static func pixels(_ image: CGImage) -> [UInt8] {
        var bytes = [UInt8](repeating: 0, count: image.width * image.height * 4)
        bytes.withUnsafeMutableBytes { raw in
            let c = CGContext(data: raw.baseAddress, width: image.width, height: image.height, bitsPerComponent: 8, bytesPerRow: image.width * 4,
                              space: CGColorSpace(name: CGColorSpace.sRGB)!, bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue)!
            c.draw(image, in: CGRect(x: 0, y: 0, width: image.width, height: image.height))
        }
        return bytes
    }

    /// Phần điểm trong dải viền 1 % còn tối như mặt bàn (kênh sáng nhất dưới 0,42).
    static func deskShare(inBorderOf image: CGImage) -> Double {
        let b = pixels(image), w = image.width, h = image.height
        let band = max(Int(Double(min(w, h)) * 0.01), 2)
        var dark = 0, total = 0
        for y in 0..<h {
            for x in 0..<w where y < band || y >= h - band || x < band || x >= w - band {
                let i = (y * w + x) * 4
                total += 1
                if max(b[i], b[i + 1], b[i + 2]) < 107 { dark += 1 }
            }
        }
        return Double(dark) / Double(total)
    }

    /// Tâm của ô đỏ đánh dấu, theo phần chiều ảnh (gốc trên trái).
    static func redCentre(of image: CGImage) -> CGPoint? {
        let b = pixels(image), w = image.width, h = image.height
        var sx = 0.0, sy = 0.0, n = 0.0
        for y in 0..<h {
            for x in 0..<w {
                let i = (y * w + x) * 4
                if b[i] > 180, b[i + 1] < 80, b[i + 2] < 80 { sx += Double(x); sy += Double(y); n += 1 }
            }
        }
        return n > 0 ? CGPoint(x: sx / n / Double(w), y: sy / n / Double(h)) : nil
    }

    // MARK: Bỏ nền ở bốn cạnh

    @Test func straightSheetLosesTheSafetyMarginOnEverySide() throws {
        let scene = Scene()
        let image = scene.render(), quad = scene.quad()
        let old = try #require(DocumentCrop.apply(quad, to: image))
        let flat = try #require(PaperFlattener.flatten(image, quad: quad))
        let before = Self.deskShare(inBorderOf: old), after = Self.deskShare(inBorderOf: flat)
        #expect(before > 0.5, "nắn bốn góc với phần nới để lại dải nền: \(before)")
        #expect(after < 0.005, "nắn theo mép không còn nền: \(after)")
        // Ảnh ra chỉ nhỏ đi đúng bằng phần nền đã bỏ (18 px mỗi cạnh, cộng sợi lẹm vào trong).
        #expect(abs(flat.width - 960) <= 8 && abs(flat.height - 720) <= 8, "\(flat.width)x\(flat.height)")
        let centre = try #require(Self.redCentre(of: flat))
        #expect(abs(centre.x - 0.5) < 0.01 && abs(centre.y - 0.5) < 0.01, "tâm trang giữ nguyên chỗ: \(centre)")
    }

    @Test func bowedEdgesAreFollowedSoNoDeskIsLeft() throws {
        var scene = Scene()
        // Mép cong khoảng 1 % chiều dài cạnh, như mép sổ đặt trên bàn.
        scene.top = { 90 + 9 * sin($0 / 1200 * .pi) }
        scene.bottom = { 810 - 7 * sin($0 / 1200 * .pi) }
        scene.left = { 120 + 8 * sin($0 / 900 * .pi) }
        scene.right = { 1080 - 6 * sin($0 / 900 * 2 * .pi) }
        let image = scene.render(), quad = scene.quad()
        let flat = try #require(PaperFlattener.flatten(image, quad: quad))
        let after = Self.deskShare(inBorderOf: flat)
        #expect(after < 0.005, "mép cong vẫn không còn nền: \(after)")
        let centre = try #require(Self.redCentre(of: flat))
        #expect(abs(centre.x - 0.5) < 0.015 && abs(centre.y - 0.5) < 0.015, "\(centre)")
    }

    @Test func twoPagesSittingAtDifferentHeightsBothLoseTheDesk() throws {
        var scene = Scene()
        // Trang phải thấp hơn trang trái 1,5 % chiều cao, như hai trang sổ lệch nhau ở gáy.
        scene.top = { $0 < 600 ? 90 : 103 }
        let image = scene.render(), quad = scene.quad()
        let flat = try #require(PaperFlattener.flatten(image, quad: quad))
        let after = Self.deskShare(inBorderOf: flat)
        #expect(after < 0.01, "bậc lệch giữa hai trang không để lọt nền: \(after)")
    }

    // MARK: Khi nào rút lui

    @Test func paleSheetOnPaleDeskIsLeftToTheCornerCrop() {
        var scene = Scene()
        scene.desk = (0.90, 0.90, 0.88)
        let flat = PaperFlattener.flatten(scene.render(), quad: scene.quad())
        #expect(flat == nil, "giấy và nền gần cùng màu thì không đủ bằng chứng")
    }

    @Test func sheetFillingTheFrameOnThreeSidesIsLeftToTheCornerCrop() {
        var scene = Scene()
        scene.top = { _ in -10 }
        scene.left = { _ in -10 }
        scene.right = { _ in 2000 }
        let quad = scene.quad(x0: 2, y0: 2, x1: 1198, y1: 810, allowance: 0)
        let flat = PaperFlattener.flatten(scene.render(), quad: quad)
        #expect(flat == nil, "chỉ một cạnh thấy nền thì không nắn theo mép")
    }

    // MARK: Không xô lệch nội dung

    @Test func shadowCrossingTheSheetDoesNotBendTheEdge() throws {
        var scene = Scene()
        // Bóng điện thoại phủ một phần ba bên trái, cả giấy lẫn bàn (ảnh căn cước 10/11/2026).
        scene.light = { x, _ in x < 420 ? 0.45 : 1 }
        scene.desk = (0.55, 0.20, 0.50)
        let image = scene.render(), quad = scene.quad()
        let map = try #require(ColorMap(image, maxEdge: PaperFlattener.workingEdge))
        let edges = try #require(PaperFlattener.edges(quad, in: map))
        for (name, side) in [("trên", edges.top), ("dưới", edges.bottom)] {
            let spread = side.max()! - side.min()!
            #expect(spread < 0.004, "mép \(name) thẳng thì độ lùi gần như không đổi dọc cạnh: \(spread)")
        }
        let flat = try #require(PaperFlattener.render(image, quad: quad, edges: edges, pageSize: CGSize(width: 996, height: 756)))
        let centre = try #require(Self.redCentre(of: flat))
        #expect(abs(centre.x - 0.5) < 0.01 && abs(centre.y - 0.5) < 0.01, "\(centre)")
    }

    @Test func penLyingAcrossTheEdgeDoesNotPullTheEdgeIn() throws {
        var scene = Scene()
        scene.objects = [(CGRect(x: 500, y: 60, width: 28, height: 120), (0.05, 0.05, 0.08))]
        let image = scene.render(), quad = scene.quad()
        let map = try #require(ColorMap(image, maxEdge: PaperFlattener.workingEdge))
        let edges = try #require(PaperFlattener.edges(quad, in: map))
        let spread = edges.top.max()! - edges.top.min()!
        #expect(spread < 0.004, "vật hẹp đè lên mép bị lọc trung vị bỏ: \(spread)")
    }

    @Test func gentleNeverGoesShallowerAndNeverSteeperThanTheSlope() {
        let jagged: [Double] = [0.01, 0.01, 0.05, 0.01, 0.0, -0.01, 0.02, 0.02, 0.06, 0.0]
        let slope = 0.004
        let smooth = PaperFlattener.gentle(jagged, slope: slope)
        for i in jagged.indices { #expect(smooth[i] >= jagged[i]) }
        for i in 1..<smooth.count { #expect(abs(smooth[i] - smooth[i - 1]) <= slope + 1e-12) }
        let flat = [Double](repeating: 0.012, count: 8)
        #expect(PaperFlattener.gentle(flat, slope: slope) == flat)
    }

    // MARK: Hình học

    @Test func homographySendsTheUnitSquareToTheQuad() {
        let quad = CropQuad(topLeft: CGPoint(x: 0.12, y: 0.91), topRight: CGPoint(x: 0.88, y: 0.86),
                            bottomRight: CGPoint(x: 0.95, y: 0.08), bottomLeft: CGPoint(x: 0.05, y: 0.12))
        let h = PaperFlattener.Homography(quad)
        let corners: [((Double, Double), CGPoint)] = [((0, 0), quad.topLeft), ((1, 0), quad.topRight), ((1, 1), quad.bottomRight), ((0, 1), quad.bottomLeft)]
        for ((u, v), corner) in corners {
            let p = h.map(u, v)
            #expect(abs(p.x - Double(corner.x)) < 1e-9 && abs(p.y - (1 - Double(corner.y))) < 1e-9)
        }
    }

    @Test func straightEdgesGiveTheSamePictureAsTheCornerCrop() throws {
        // Không lùi mép nào thì mặt Coons là chính hình vuông: ảnh ra phải trùng cách nắn bốn góc.
        let scene = Scene()
        let image = scene.render()
        let quad = CropQuad(topLeft: CGPoint(x: 0.08, y: 0.93), topRight: CGPoint(x: 0.9, y: 0.9),
                            bottomRight: CGPoint(x: 0.93, y: 0.07), bottomLeft: CGPoint(x: 0.06, y: 0.1))
        let old = try #require(DocumentCrop.apply(quad, to: image))
        let zero = [Double](repeating: 0, count: PaperFlattener.samplesPerSide)
        let edges = PaperFlattener.Edges(top: zero, right: zero, bottom: zero, left: zero)
        let flat = try #require(PaperFlattener.render(image, quad: quad, edges: edges,
                                                      pageSize: CGSize(width: old.width, height: old.height)))
        #expect(flat.width == old.width && flat.height == old.height)
        let a = Self.pixels(old), b = Self.pixels(flat)
        var total = 0
        for i in stride(from: 0, to: a.count, by: 4) { for k in 0..<3 { total += abs(Int(a[i + k]) - Int(b[i + k])) } }
        let mean = Double(total) / Double(a.count / 4 * 3)
        #expect(mean < 2.0, "lệch trung bình mỗi kênh so với nắn bốn góc: \(mean)")
    }

    @Test func outputFollowsTheGivenPageSize() throws {
        let scene = Scene()
        let image = scene.render(), quad = scene.quad()
        let flat = try #require(PaperFlattener.flatten(image, quad: quad, pageSize: CGSize(width: 2000, height: 1000)))
        // Tứ giác rộng 996 × 756 pixel, giấy chiếm 960 × 720 trong đó.
        #expect(abs(Double(flat.width) - 2000 * 960 / 996) <= 14 && abs(Double(flat.height) - 1000 * 720 / 756) <= 14,
                "\(flat.width)x\(flat.height)")
    }

    @Test func sameInputGivesTheSameBytes() throws {
        var scene = Scene()
        scene.top = { 90 + 9 * sin($0 / 1200 * .pi) }
        let image = scene.render(), quad = scene.quad()
        let first = try #require(PaperFlattener.flatten(image, quad: quad)), second = try #require(PaperFlattener.flatten(image, quad: quad))
        #expect(Self.pixels(first) == Self.pixels(second))
    }

    @Test func tinyImagesDoNotBreak() {
        for (w, h) in [(1, 1), (2, 2), (9, 5), (40, 64)] {
            var scene = Scene()
            scene.width = w
            scene.height = h
            _ = PaperFlattener.flatten(scene.render(), quad: .inset(0.1))
        }
    }
}
