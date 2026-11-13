import CoreGraphics
import Foundation
import Testing
@testable import SmartDocCore

/// Mọi ảnh đều vẽ giả ngay trong test, không có dữ liệu từ giấy tờ thật.
@Suite struct PaperMatteTests {
    typealias Color = (Double, Double, Double)

    // MARK: Cảnh giả

    /// Tờ giấy sáng có khung in và chữ, nằm trên mặt bàn. Tọa độ cảnh tính bằng pixel, gốc trên trái; cả cảnh có thể xoay
    /// quanh tâm ảnh để tứ giác không thẳng trục.
    struct Scene {
        var width = 1200, height = 900
        /// Độ xoay của cảnh theo chiều kim đồng hồ, tính bằng độ.
        var tilt = 0.0
        var paper: Color = (0.93, 0.90, 0.84)
        var ink: Color = (0.15, 0.15, 0.18)
        /// Màu mặt bàn theo tọa độ cảnh.
        var desk: (Double, Double) -> Color = { _, _ in (0.22, 0.14, 0.10) }
        /// Hộp bao của tờ giấy.
        var x0 = 150.0, y0 = 110.0, x1 = 1050.0, y1 = 790.0
        /// Phần của hộp bao không có giấy: chỗ rách, góc khuyết, trang thấp hơn.
        var missing: (Double, Double) -> Bool = { _, _ in false }
        /// Khung in cách mép giấy chừng này pixel.
        var printInset = 70.0
        /// Thứ vẽ đè lên cả giấy lẫn bàn: ngón tay, rãnh tối giữa hai trang.
        var overlay: (Double, Double) -> Color? = { _, _ in nil }
        /// Tứ giác nới ra ngoài hộp bao chừng này pixel, như phần nới an toàn của bộ cắt.
        var allowance = 16.0
        /// Góc trên phải của tứ giác lùi chéo vào trong chừng này pixel: bộ cắt đặt lệch một góc, góc giấy thò ra ngoài.
        var topRightInset = 0.0

        /// Điểm ảnh ứng với điểm của cảnh.
        func imagePoint(_ sx: Double, _ sy: Double) -> (Double, Double) {
            let a = tilt * .pi / 180, cx = Double(width) / 2, cy = Double(height) / 2
            let dx = sx - cx, dy = sy - cy
            return (cx + dx * cos(a) - dy * sin(a), cy + dx * sin(a) + dy * cos(a))
        }

        func scenePoint(_ ix: Double, _ iy: Double) -> (Double, Double) {
            let a = -tilt * .pi / 180, cx = Double(width) / 2, cy = Double(height) / 2
            let dx = ix - cx, dy = iy - cy
            return (cx + dx * cos(a) - dy * sin(a), cy + dx * sin(a) + dy * cos(a))
        }

        func isPaper(_ sx: Double, _ sy: Double) -> Bool {
            sx >= x0 && sx <= x1 && sy >= y0 && sy <= y1 && !missing(sx, sy)
        }

        func isPrint(_ sx: Double, _ sy: Double) -> Bool {
            let fx0 = x0 + printInset, fx1 = x1 - printInset, fy0 = y0 + printInset, fy1 = y1 - printInset
            let frame = (abs(sx - fx0) < 1.5 || abs(sx - fx1) < 1.5) && sy > fy0 && sy < fy1
                || (abs(sy - fy0) < 1.5 || abs(sy - fy1) < 1.5) && sx > fx0 && sx < fx1
            let line = sx > fx0 + 40 && sx < fx1 - 40 && sy > fy0 + 40 && sy < fy1 - 40 && Int(sy) % 40 < 3
            return frame || line
        }

        func colour(_ sx: Double, _ sy: Double) -> Color {
            if let over = overlay(sx, sy) { return over }
            guard isPaper(sx, sy) else { return desk(sx, sy) }
            return isPrint(sx, sy) ? ink : paper
        }

        func render() -> CGImage {
            var bytes = [UInt8](repeating: 255, count: width * height * 4)
            for y in 0..<height {
                for x in 0..<width {
                    let s = scenePoint(Double(x) + 0.5, Double(y) + 0.5)
                    let c = colour(s.0, s.1)
                    let i = (y * width + x) * 4
                    bytes[i] = UInt8(min(max(c.0, 0), 1) * 255)
                    bytes[i + 1] = UInt8(min(max(c.1, 0), 1) * 255)
                    bytes[i + 2] = UInt8(min(max(c.2, 0), 1) * 255)
                }
            }
            return bytes.withUnsafeMutableBytes { raw in
                CGContext(data: raw.baseAddress, width: width, height: height, bitsPerComponent: 8, bytesPerRow: width * 4,
                          space: CGColorSpace(name: CGColorSpace.sRGB)!, bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue)!.makeImage()!
            }
        }

        /// Tứ giác quanh hộp bao của giấy, đã nới `allowance`.
        var quad: CropQuad {
            func p(_ sx: Double, _ sy: Double) -> CGPoint {
                let i = imagePoint(sx, sy)
                return CGPoint(x: i.0 / Double(width), y: 1 - i.1 / Double(height))
            }
            return CropQuad(topLeft: p(x0 - allowance, y0 - allowance),
                            topRight: p(x1 + allowance - topRightInset, y0 - allowance + topRightInset),
                            bottomRight: p(x1 + allowance, y1 + allowance), bottomLeft: p(x0 - allowance, y1 + allowance))
        }

        /// Điểm của cảnh ứng với điểm (s, t) của trang đã nắn theo tứ giác, s sang phải, t xuống dưới.
        func scenePoint(in quad: CropQuad, s: Double, t: Double) -> (Double, Double) {
            let p = PaperMatte.Projection(quad).map(s, t)
            return scenePoint(p.x * Double(width), p.y * Double(height))
        }

        /// Mọi điểm cách (sx, sy) không quá `margin` pixel đều cùng là giấy, hay cùng là nền.
        func isSolid(_ sx: Double, _ sy: Double, paper: Bool, margin: Double) -> Bool {
            for dy in stride(from: -margin, through: margin, by: margin / 2) {
                for dx in stride(from: -margin, through: margin, by: margin / 2)
                where isPaper(sx + dx, sy + dy) != paper || overlay(sx + dx, sy + dy) != nil { return false }
            }
            return true
        }
    }

    static func pixels(_ image: CGImage) -> [UInt8] {
        var bytes = [UInt8](repeating: 0, count: image.width * image.height * 4)
        bytes.withUnsafeMutableBytes { raw in
            let c = CGContext(data: raw.baseAddress, width: image.width, height: image.height, bitsPerComponent: 8,
                              bytesPerRow: image.width * 4, space: CGColorSpace(name: CGColorSpace.sRGB)!,
                              bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue)!
            c.draw(image, in: CGRect(x: 0, y: 0, width: image.width, height: image.height))
        }
        return bytes
    }

    /// Kết quả đối chiếu trang đã tô với cảnh: nền còn sót, và giấy bị tô nhầm.
    struct Verdict {
        /// Điểm nằm hẳn trên nền (cách mép giấy quá 4 pixel) mà chưa trắng.
        var deskLeft = 0
        /// Điểm nằm hẳn trên nền.
        var desk = 0
        /// Điểm nằm hẳn trên giấy (cách mép giấy quá 6 pixel) mà khác với cách cắt không tô.
        var paperChanged = 0
        var paper = 0
    }

    /// Cắt có tô, rồi so từng điểm với cảnh. Trang không tô để đối chiếu được cắt bằng cùng tứ giác đã thu.
    static func verdict(_ scene: Scene, _ image: CGImage, _ outline: PaperMatte.Outline) throws -> Verdict {
        let clean = try #require(PaperMatte.masked(image, strips: outline.strips))
        let matted = try #require(DocumentCrop.apply(outline.quad, to: clean))
        let plain = try #require(DocumentCrop.apply(outline.quad, to: image))
        #expect(matted.width == plain.width && matted.height == plain.height)
        let a = pixels(matted), b = pixels(plain), w = matted.width, h = matted.height
        var result = Verdict()
        // Bỏ hàng và cột ngoài cùng: điểm biên của phép nắn chỉ phủ một phần.
        for j in stride(from: 2, to: h - 2, by: 2) {
            for i in stride(from: 2, to: w - 2, by: 2) {
                let s = scene.scenePoint(in: outline.quad, s: (Double(i) + 0.5) / Double(w), t: (Double(j) + 0.5) / Double(h))
                let k = (j * w + i) * 4
                if scene.isSolid(s.0, s.1, paper: false, margin: 4) {
                    result.desk += 1
                    if min(a[k], a[k + 1], a[k + 2]) < 245 { result.deskLeft += 1 }
                } else if scene.isSolid(s.0, s.1, paper: true, margin: 6) {
                    result.paper += 1
                    let change = max(abs(Int(a[k]) - Int(b[k])), abs(Int(a[k + 1]) - Int(b[k + 1])), abs(Int(a[k + 2]) - Int(b[k + 2])))
                    if change > 3 { result.paperChanged += 1 }
                }
            }
        }
        return result
    }

    // MARK: Tô đúng nền, giữ đúng giấy

    @Test(arguments: [0.0, 2.0, -3.5])
    func rectangularSheetLosesItsRimOfDesk(tilt: Double) throws {
        var scene = Scene()
        scene.tilt = tilt
        let image = scene.render()
        let outline = try #require(PaperMatte.outline(scene.quad, in: image))
        let result = try Self.verdict(scene, image, outline)
        #expect(result.deskLeft == 0, "Còn \(result.deskLeft)/\(result.desk) điểm nền")
        #expect(result.paperChanged == 0, "Tô nhầm \(result.paperChanged)/\(result.paper) điểm giấy")
        // Cạnh nào cũng có nền suốt chiều dài nên tứ giác được thu vào, nhưng không lẹm quá sợi mép.
        #expect(outline.quad.area < scene.quad.area)
        #expect(outline.quad.corners.allSatisfy(scene.quad.expanded(by: 0.001).contains))
        let lost = 1 - Double(outline.quad.area) / (900.0 * 680.0 / (1200.0 * 900.0))
        #expect(lost < 0.02 && lost > -0.01, "Tứ giác thu vào lệch \(lost) diện tích giấy")
    }

    @Test(arguments: [0.0, 3.0])
    func tornNotchAndLowerPageAreWhitenedAlongTheRealEdge(tilt: Double) throws {
        // Trang trái thấp hơn trang phải 40 pixel, mép trên có một miếng rách hình tam giác sâu thêm 30 pixel sát gáy
        // (tính từ cạnh tứ giác là 12 % chiều cao, trong tầm dò), góc dưới phải khuyết chéo.
        var scene = Scene()
        scene.tilt = tilt
        scene.missing = { x, y in
            if x < 600 && y < 150 { return true }
            if x >= 480 && x < 600 && y < 150 + 30 * (1 - abs(x - 540) / 60) { return true }
            if (1050 - x) + (790 - y) < 70 { return true }
            return false
        }
        let image = scene.render()
        let outline = try #require(PaperMatte.outline(scene.quad, in: image))
        let result = try Self.verdict(scene, image, outline)
        #expect(result.desk > 3000)
        #expect(Double(result.deskLeft) <= 0.002 * Double(result.desk), "Còn \(result.deskLeft)/\(result.desk) điểm nền")
        #expect(result.paperChanged == 0, "Tô nhầm \(result.paperChanged)/\(result.paper) điểm giấy")
        // Viền 16 pixel quanh giấy, bậc lệch 40 pixel trên nửa cạnh, miếng rách và góc khuyết: chừng 12 % tứ giác.
        #expect(outline.share > 0.10 && outline.share < 0.14)
    }

    @Test func shadowOfThePaperEdgeIsDesk() throws {
        // Bóng của mép giấy: mặt bàn tối đi một nửa trong 7 pixel sát mép trái và mép dưới.
        var scene = Scene()
        scene.desk = { x, y in
            let near = (x < 150 && x > 143) || (y > 790 && y < 797)
            return near ? (0.11, 0.07, 0.05) : (0.22, 0.14, 0.10)
        }
        let image = scene.render()
        let outline = try #require(PaperMatte.outline(scene.quad, in: image))
        let result = try Self.verdict(scene, image, outline)
        #expect(result.deskLeft == 0, "Còn \(result.deskLeft)/\(result.desk) điểm nền")
        #expect(result.paperChanged == 0)
    }

    @Test func deskMadeOfParallelStripsIsAllDesk() throws {
        // Giấy nằm sát mép bàn: bên phải giấy là mặt gỗ, rồi nẹp bàn xám, rồi khoảng tối sau mép bàn. Cạnh tứ giác cắt
        // ngang nẹp bàn, vành ngoài của cạnh phải chỉ thấy khoảng tối; mặt gỗ chỉ thấy ở vành ngoài của ba cạnh kia.
        var scene = Scene()
        scene.allowance = 10
        scene.missing = { x, y in x > 1042 + (y - 110) * 0.008 }
        scene.desk = { x, _ in
            if x < 1052 { return (0.30, 0.10, 0.09) }
            if x < 1070 { return (0.50, 0.48, 0.46) }
            return (0.06, 0.05, 0.05)
        }
        let image = scene.render()
        let outline = try #require(PaperMatte.outline(scene.quad, in: image))
        let result = try Self.verdict(scene, image, outline)
        #expect(Double(result.deskLeft) <= 0.002 * Double(result.desk), "Còn \(result.deskLeft)/\(result.desk) điểm nền")
        #expect(result.paperChanged == 0)
    }

    // MARK: Không đủ bằng chứng thì không tô

    @Test func paperTheColourOfTheDeskIsLeftAlone() {
        // Giấy trắng trên bàn trắng: mép không hiện ra, thứ đầu tiên khác nền là khung in. Không được tô lề giấy.
        var scene = Scene()
        scene.desk = { _, _ in (0.90, 0.88, 0.83) }
        #expect(PaperMatte.outline(scene.quad, in: scene.render()) == nil)
    }

    @Test func paperFillingTheQuadHasNothingToWhiten() {
        // Tứ giác trùng mép giấy: bên trong không có nền, khung in sát mép không được coi là mép giấy.
        var scene = Scene()
        scene.allowance = 0
        scene.printInset = 12
        #expect(PaperMatte.outline(scene.quad, in: scene.render()) == nil)
    }

    @Test func paperBulgingPastTheQuadKeepsItsMargin() throws {
        // Mép giấy cong phình ra ngoài tứ giác ở giữa mỗi cạnh: ở đó giấy nằm ngay cạnh tứ giác, và khung in tối như mặt
        // bàn chỉ cách mép vài pixel. Lề giấy và khung in phải còn nguyên.
        var scene = Scene()
        scene.printInset = 14
        scene.allowance = -6
        scene.x0 = 144
        scene.x1 = 1056
        scene.y0 = 104
        scene.y1 = 796
        scene.missing = { x, y in
            // Bốn góc lùi vào 14 pixel, giữa cạnh phình ra hết hộp bao.
            let bowX = 14 * pow(abs(y - 450) / 346, 2), bowY = 14 * pow(abs(x - 600) / 456, 2)
            return x < 144 + bowX || x > 1056 - bowX || y < 104 + bowY || y > 796 - bowY
        }
        let image = scene.render()
        guard let outline = PaperMatte.outline(scene.quad, in: image) else { return }
        let result = try Self.verdict(scene, image, outline)
        #expect(result.paperChanged == 0, "Tô nhầm \(result.paperChanged)/\(result.paper) điểm giấy")
    }

    @Test(arguments: [30.0, 60.0])
    func paperCornerPokingPastTheQuadIsNotWhitened(inset: Double) throws {
        // Bộ cắt đặt lệch góc trên phải: góc giấy thò ra ngoài tứ giác hơn 1 % chiều trang, nên vành ngoài ở đó là giấy.
        // Màu giấy không được thành màu nền: cả góc trang phải còn nguyên. (Ca thật 09/11/2026: góc bìa đỏ bị tô trắng.)
        var scene = Scene()
        scene.topRightInset = inset
        let image = scene.render()
        let outline = try #require(PaperMatte.outline(scene.quad, in: image))
        let result = try Self.verdict(scene, image, outline)
        #expect(result.paperChanged == 0, "Tô nhầm \(result.paperChanged)/\(result.paper) điểm giấy")
    }

    @Test func greyPaperOnWhiteDeskIsNotMistakenForShadow() throws {
        // Giấy xám trên bàn trắng có cùng sắc với "bàn trong bóng". Bóng thật chỉ là một dải hẹp sát mép, nên cả tờ giấy
        // không thể là bóng.
        var scene = Scene()
        scene.paper = (0.70, 0.70, 0.69)
        scene.desk = { _, _ in (0.93, 0.93, 0.92) }
        let image = scene.render()
        let outline = try #require(PaperMatte.outline(scene.quad, in: image))
        let result = try Self.verdict(scene, image, outline)
        #expect(result.deskLeft == 0)
        #expect(result.paperChanged == 0, "Tô nhầm \(result.paperChanged)/\(result.paper) điểm giấy")
    }

    @Test func darkGutterBetweenTwoPagesIsNotDug() throws {
        // Rãnh tối giữa hai trang có màu của mặt bàn và chạy từ mép trên xuống mép dưới. Chỉ được lẹm vào một đoạn ngắn.
        var scene = Scene()
        scene.overlay = { x, y in abs(x - 600) < 3 && y >= 110 && y <= 790 ? (0.22, 0.14, 0.10) : nil }
        let image = scene.render()
        let outline = try #require(PaperMatte.outline(scene.quad, in: image))
        let deepest = (outline.edges.top.max() ?? 0, outline.edges.bottom.max() ?? 0)
        #expect(deepest.0 < 0.04 && deepest.1 < 0.04, "Rãnh giữa hai trang bị đào sâu \(deepest)")
    }

    @Test func thingLyingOnThePaperEdgeStaysInThePicture() throws {
        // Một vật nằm trên mép trái, không thò ra ngoài tứ giác (kẹp giấy, góc trang gập): không phải nền, không được tô,
        // và không làm hỏng phần còn lại của cạnh.
        var scene = Scene()
        scene.overlay = { x, y in x > 136 && x < 200 && abs(y - 450) < 45 ? (0.80, 0.60, 0.50) : nil }
        let image = scene.render()
        let outline = try #require(PaperMatte.outline(scene.quad, in: image))
        let clean = try #require(PaperMatte.masked(image, strips: outline.strips))
        let bytes = Self.pixels(clean)
        // Giữa vật, ngay trong cạnh tứ giác.
        let i = (450 * scene.width + 142) * 4
        #expect(bytes[i] > 190 && bytes[i] < 215 && bytes[i + 2] < 140, "Vật trên mép giấy bị tô")
        // Cách vật 150 pixel, dải nền của cùng cạnh vẫn được tô.
        let j = (250 * scene.width + 142) * 4
        #expect(bytes[j] > 245 && bytes[j + 1] > 245 && bytes[j + 2] > 245)
    }

    @Test func fingerReachingInFromOutsideIsWhitenedLikeTheDesk() throws {
        // Ngón tay giữ giấy thò từ ngoài tứ giác vào: nó có mặt ở vành ngoài nên là nền, được tô tới chỗ nó kết thúc trên
        // giấy. Phần giấy quanh đó giữ nguyên.
        var scene = Scene()
        scene.overlay = { x, y in x < 200 && abs(y - 450) < 45 ? (0.80, 0.60, 0.50) : nil }
        let image = scene.render()
        let outline = try #require(PaperMatte.outline(scene.quad, in: image))
        let clean = try #require(PaperMatte.masked(image, strips: outline.strips))
        let bytes = Self.pixels(clean)
        let finger = (450 * scene.width + 180) * 4
        #expect(bytes[finger] > 245 && bytes[finger + 1] > 245 && bytes[finger + 2] > 245)
        // Giấy ngay sau đầu ngón tay, và giấy cạnh ngón tay, còn nguyên màu.
        for (x, y) in [(212, 450), (180, 380), (180, 520)] {
            let k = (y * scene.width + x) * 4
            #expect(abs(Int(bytes[k]) - 237) <= 2 && abs(Int(bytes[k + 2]) - 214) <= 2, "Giấy tại (\(x), \(y)) bị đổi")
        }
    }

    @Test func sheetLyingOnAnotherSheetOfTheSameColourKeepsItsMargin() throws {
        // Nửa trên của trang nằm đè lên một tờ giấy cùng màu thò ra bên trái; nửa dưới nằm trên mặt bàn tối. Ở nửa trên
        // "nền" của vành ngoài chính là màu trang, và thứ đầu tiên khác nền là một con dấu đỏ cách mép 30 pixel. Lề giấy và
        // chữ trong lề không được tô.
        var scene = Scene()
        scene.desk = { x, y in x < 150 && y < 450 ? (0.93, 0.90, 0.84) : (0.22, 0.14, 0.10) }
        scene.overlay = { x, y in x > 180 && x < 300 && y > 200 && y < 320 ? (0.80, 0.15, 0.12) : nil }
        let image = scene.render()
        guard let outline = PaperMatte.outline(scene.quad, in: image) else { return }
        let clean = try #require(PaperMatte.masked(image, strips: outline.strips))
        let bytes = Self.pixels(clean)
        for (x, y) in [(165, 260), (170, 220), (160, 300), (175, 150), (165, 400)] {
            let k = (y * scene.width + x) * 4
            #expect(abs(Int(bytes[k]) - 237) <= 2 && abs(Int(bytes[k + 2]) - 214) <= 2, "Lề giấy tại (\(x), \(y)) bị tô")
        }
    }

    @Test func sameSceneAlwaysGivesTheSameOutline() throws {
        var scene = Scene()
        scene.tilt = 1.5
        scene.missing = { x, y in x < 600 && y < 140 }
        let image = scene.render()
        let first = try #require(PaperMatte.outline(scene.quad, in: image))
        let second = try #require(PaperMatte.outline(scene.quad, in: image))
        #expect(first.edges == second.edges && first.quad == second.quad)
    }

    // MARK: Một đường đọc

    static let desk: Color = (0.22, 0.14, 0.10)
    static let paper: Color = (0.93, 0.90, 0.84)

    static func profile(_ runs: [(Color, Int)]) -> [Color] {
        runs.flatMap { [Color](repeating: $0.0, count: $0.1) }
    }

    static func read(_ runs: [(Color, Int)], desk: [Color] = [PaperMatteTests.desk], limit: Int = 120) -> PaperMatte.Reading {
        PaperMatte.reading(profile(runs), desk: desk, limit: limit, shadow: 12, stripe: 25)
    }

    @Test func edgeIsWhereThePaperStarts() {
        let reading = Self.read([(Self.desk, 30), (Self.paper, 150)])
        guard case .edge(let depth) = reading else {
            Issue.record("Không thấy mép: \(reading)")
            return
        }
        #expect(abs(depth - 29.5) <= 0.51)
    }

    @Test func paperAtTheQuadEdgeAndDeskAllTheWay() {
        #expect(Self.read([(Self.paper, 200)]) == .paper)
        #expect(Self.read([(Self.desk, 200)]) == .desk)
        // Đường đọc bị khung ảnh cắt trước khi hết tầm dò: không kết luận được.
        #expect(Self.read([(Self.desk, 60)]) == .unknown)
    }

    @Test func speckOnTheDeskDoesNotStopTheReading() {
        let reading = Self.read([(Self.desk, 20), ((0.8, 0.8, 0.8), 5), (Self.desk, 20), (Self.paper, 150)])
        guard case .edge(let depth) = reading else {
            Issue.record("Không thấy mép: \(reading)")
            return
        }
        #expect(abs(depth - 44.5) <= 0.51)
    }

    @Test func stripOfAnotherMaterialAtTheQuadEdgeIsDeskOnlyWhenDeskFollows() {
        let trim: Color = (0.5, 0.48, 0.46)
        // Nẹp bàn bị cạnh tứ giác cắt ngang, sau nó là mặt gỗ: là nền.
        let reading = Self.read([(trim, 18), (Self.desk, 20), (Self.paper, 150)])
        guard case .edge(let depth) = reading else {
            Issue.record("Không thấy mép: \(reading)")
            return
        }
        #expect(abs(depth - 37.5) <= 0.51)
        // Cùng thứ đó mà rộng hơn giới hạn, hay sau nó không phải nền: là giấy nằm sát cạnh.
        #expect(Self.read([(trim, 40), (Self.desk, 20), (Self.paper, 150)]) == .paper)
        #expect(Self.read([(trim, 18), (Self.paper, 180)]) == .paper)
        // Ở sâu hơn, một dải lạ rộng không còn là hạt bụi: đó là mép của một thứ không phải nền.
        if case .edge(let depth) = Self.read([(Self.desk, 20), (trim, 18), (Self.desk, 20), (Self.paper, 150)]) {
            #expect(abs(depth - 19.5) <= 0.51)
        } else {
            Issue.record("Dải lạ ở sâu phải là mép")
        }
    }

    @Test func gradualChangeAndFaintPaperAreNotEdges() {
        // Vùng sáng loang dần trên mặt bàn: không có bậc nào.
        let ramp: [Color] = (0..<200).map { k in
            let f = Double(k) / 200
            return (0.22 + 0.5 * f, 0.14 + 0.5 * f, 0.10 + 0.5 * f)
        }
        let reading = PaperMatte.reading(ramp, desk: [Self.desk], limit: 120, shadow: 12, stripe: 25)
        #expect(reading == .desk || reading == .unknown)
        // Giấy chỉ khác nền 0,1: chưa đủ để gọi là mép.
        #expect(Self.read([(Self.desk, 30), ((0.32, 0.24, 0.20), 170)]) == .unknown)
    }

    @Test func shadowBandBelongsToTheDeskOnlyWhenNarrow() {
        let wood: Color = (0.56, 0.44, 0.32), shade: Color = (0.28, 0.22, 0.16)
        if case .edge(let depth) = Self.read([(wood, 20), (shade, 8), (Self.paper, 170)], desk: [wood]) {
            #expect(abs(depth - 27.5) <= 0.51)
        } else {
            Issue.record("Bóng hẹp sát mép phải thuộc về nền")
        }
        // Dải "bóng" rộng hơn giới hạn là một thứ khác nằm trên bàn: mép ở chỗ nó bắt đầu.
        if case .edge(let depth) = Self.read([(wood, 20), (shade, 60), (Self.paper, 120)], desk: [wood]) {
            #expect(abs(depth - 19.5) <= 0.51)
        } else {
            Issue.record("Dải tối rộng phải dừng ở chỗ nó bắt đầu")
        }
    }

    @Test func readingTheHeadFirstGivesTheSameAnswerAsReadingTheWholeLine() {
        // Đọc đoạn đầu trước chỉ để đỡ tốn công. Với mọi kiểu đường đọc, mép ở mọi độ sâu, kết quả phải bằng đúng kết quả
        // đọc cả đường.
        let trim: Color = (0.5, 0.48, 0.46), shade: Color = (0.11, 0.07, 0.05), speck: Color = (0.8, 0.8, 0.8)
        var lines: [[(Color, Int)]] = []
        for depth in stride(from: 0, through: 130, by: 3) {
            lines.append([(Self.desk, depth), (Self.paper, 220)])
            lines.append([(Self.desk, depth), (shade, 8), (Self.paper, 220)])
            lines.append([(Self.desk, depth), (shade, 40), (Self.paper, 220)])
            lines.append([(trim, 18), (Self.desk, depth), (Self.paper, 220)])
            lines.append([(trim, depth), (Self.desk, 30), (Self.paper, 220)])
            lines.append([(Self.desk, depth), (speck, 5), (Self.desk, 9), (Self.paper, 220)])
            lines.append([(Self.desk, depth), (speck, 5), (Self.desk, 4), (speck, 5), (Self.desk, 40), (Self.paper, 220)])
            lines.append([(Self.desk, depth), ((0.32, 0.24, 0.20), 220)])
        }
        lines.append([(Self.desk, 400)])
        for runs in lines {
            let whole = Self.profile(runs)
            let direct = PaperMatte.reading(whole, desk: [Self.desk], limit: 120, shadow: 12, stripe: 25)
            let staged = PaperMatte.staged(desk: [Self.desk], limit: 120, shadow: 12, stripe: 25) { Array(whole.prefix($0)) }
            #expect(staged == direct, "Đọc trước đoạn đầu ra \(staged), đọc cả đường ra \(direct): \(runs.map(\.1))")
        }
    }

    // MARK: Ghép các đường đọc thành mép

    @Test func unreadableStretchesAreBridgedOnlyWhenShort() {
        let short: [PaperMatte.Reading] = [.edge(10), .unknown, .unknown, .edge(16)]
        #expect(PaperMatte.resolved(short, bridge: 3) == [10, 12, 14, 16])
        let long: [PaperMatte.Reading] = [.edge(10), .unknown, .unknown, .unknown, .unknown, .edge(16)]
        #expect(PaperMatte.resolved(long, bridge: 3) == [10, 0, 0, 0, 0, 16])
    }

    @Test func deskOnlyReadingsTakeTheShallowerNeighbour() {
        // Đầu cạnh đi dọc dải nền của cạnh kề; giữa cạnh là chỗ mép sâu quá tầm dò.
        let readings: [PaperMatte.Reading] = [.desk, .desk, .edge(8), .paper, .desk, .edge(20), .desk]
        #expect(PaperMatte.resolved(readings, bridge: 0) == [8, 8, 8, 0, 0, 20, 20])
        // Một đường không kết luận được nằm giữa mép đã đọc và đoạn toàn nền không làm mất cả đoạn.
        let corner: [PaperMatte.Reading] = [.edge(16), .edge(16), .unknown, .desk, .desk, .desk]
        #expect(PaperMatte.resolved(corner, bridge: 2) == [16, 16, 16, 16, 16, 16])
    }

    @Test func narrowFeaturesAreSmoothedAway() {
        let spike: [Double] = [5, 5, 5, 5, 60, 60, 5, 5, 5, 5]
        #expect(PaperMatte.opened(spike, radius: 2) == [Double](repeating: 5, count: 10))
        let dip: [Double] = [30, 30, 30, 30, 0, 0, 30, 30, 30, 30]
        #expect(PaperMatte.closed(dip, radius: 2) == [Double](repeating: 30, count: 10))
        // Nêm rộng và khía rộng giữ nguyên.
        let wedge: [Double] = [5, 5, 5, 5, 5, 60, 60, 60, 60, 60, 60, 5, 5, 5, 5, 5]
        #expect(PaperMatte.opened(wedge, radius: 2) == wedge)
        #expect(PaperMatte.closed(wedge, radius: 2) == wedge)
    }

    @Test func paletteKeepsEveryCommonDeskColour() {
        let wood: Color = (0.30, 0.10, 0.09), trim: Color = (0.5, 0.48, 0.46), dark: Color = (0.06, 0.05, 0.05)
        let samples = [Color](repeating: wood, count: 30) + [Color](repeating: trim, count: 12)
            + [Color](repeating: dark, count: 50) + [(0.9, 0.9, 0.2)]
        let colours = PaperMatte.palette(samples, share: PaperMatte.colorShare)
        #expect(colours.count == 3)
        #expect(ColorMap.distance(colours[0], dark) < 0.01)
        #expect(colours.contains { ColorMap.distance($0, trim) < 0.01 })
    }
}
