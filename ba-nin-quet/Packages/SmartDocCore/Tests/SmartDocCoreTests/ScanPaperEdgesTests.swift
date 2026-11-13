import CoreGraphics
import CoreImage
import Foundation
import ImageIO
import Testing
import UniformTypeIdentifiers
@testable import SmartDocCore

/// Mọi ảnh đều vẽ giả ngay trong test, không có dữ liệu từ giấy tờ thật.
@Suite struct ScanPaperEdgesTests {
    // MARK: Dải nền mỏng

    @Test(arguments: [-0.2, -0.1, 0, 0.1, 0.2])
    func openSpreadFollowsThinStripsAndRightFrame(tilt: Double) throws {
        var scene = PaperScene()
        scene.tilt = tilt
        let image = scene.render()
        let quad = try #require(ScanPaperEdges.quad(in: image))
        scene.expectEdges(of: quad)
        #expect(quad.topRight.x >= 0.999 && quad.bottomRight.x >= 0.999, "Giấy chạm khung thì cạnh phải trùng mép nguồn")
        try expectCleanCrop(quad, of: image, scene: scene)
    }

    @Test(arguments: [-1.0, -0.6, 0.6, 1.0])
    func skewedEdgeThatLeavesTheFrameIsTracedWithoutCuttingPaper(tilt: Double) throws {
        // Ở 1° mỗi cạnh chỉ thấy dải nền ở một đoạn, đoạn còn lại giấy vượt khung, nên phải có đường viền.
        // Ở 0,6° dải nền vẫn chạy suốt cạnh, tứ giác là đủ.
        var scene = PaperScene()
        scene.tilt = tilt
        scene.left = 14
        scene.top = 14
        scene.bottom = 14
        let image = scene.render()
        let outline = try #require(ScanPaperEdges.outline(in: image))
        #expect((outline.contour != nil) == (abs(tilt) == 1))
        try expectTrimmed(outline, of: image, printedFrom: 34)
        try expectCleanCrop(outline.quad, contour: outline.contour, of: image, scene: scene)
    }

    @Test(arguments: [-3.0, 3.0])
    func paperRunningFarOutOfTheFrameKeepsWholeFrame(tilt: Double) {
        var scene = PaperScene()
        scene.tilt = tilt
        scene.left = 14
        scene.top = 14
        scene.bottom = 14
        #expect(ScanPaperEdges.quad(in: scene.render()) == nil)
    }

    @Test(arguments: [3.0, 5.0, 10.0])
    func stripOfSpecifiedWidthOnEveryDarkSide(width: Double) throws {
        var scene = PaperScene()
        scene.left = width
        scene.top = width
        scene.bottom = width
        let quad = try #require(ScanPaperEdges.quad(in: scene.render()))
        scene.expectEdges(of: quad, within: 1.5)
    }

    @Test func cornersUseCropQuadCoordinatesWithOriginAtBottomLeft() throws {
        var scene = PaperScene()
        scene.left = 5
        scene.right = 9
        scene.top = 3
        scene.bottom = 10
        let quad = try #require(ScanPaperEdges.quad(in: scene.render()))
        let w = CGFloat(scene.width), h = CGFloat(scene.height)
        #expect(abs(quad.topLeft.x * w - 5) < 1.5 && abs((1 - quad.topLeft.y) * h - 3) < 1.5)
        #expect(abs(quad.topRight.x * w - (w - 9)) < 1.5 && abs((1 - quad.topRight.y) * h - 3) < 1.5)
        #expect(abs(quad.bottomLeft.x * w - 5) < 1.5 && abs((1 - quad.bottomLeft.y) * h - (h - 10)) < 1.5)
        #expect(abs(quad.bottomRight.x * w - (w - 9)) < 1.5 && abs((1 - quad.bottomRight.y) * h - (h - 10)) < 1.5)
    }

    @Test func twoAdjacentDarkSidesAreEnough() throws {
        var scene = PaperScene()
        scene.bottom = -8
        let quad = try #require(ScanPaperEdges.quad(in: scene.render()))
        scene.expectEdges(of: quad)
        #expect(quad.bottomLeft.y == 0 && quad.bottomRight.y == 0)
    }

    @Test func survivesPhotoCompression() throws {
        for quality in [0.6, 0.85] {
            for tilt in [-0.2, 0.2] {
                var scene = PaperScene()
                scene.tilt = tilt
                scene.left = 7
                scene.top = 7
                scene.bottom = 7
                let image = try roundTrip(scene.render(), quality: quality)
                let quad = try #require(ScanPaperEdges.quad(in: image))
                scene.expectEdges(of: quad, within: 2)
            }
        }
    }

    @Test(arguments: [3.0, 6.0])
    func softFocusAndSensorNoiseKeepTheEdge(strip: Double) throws {
        var scene = PaperScene()
        scene.tilt = 0.1
        scene.left = strip + 3
        scene.top = strip + 3
        scene.bottom = strip + 3
        let image = try worn(scene.render(), blur: 1.1, noise: 18)
        let quad = try #require(ScanPaperEdges.quad(in: image))
        scene.expectEdges(of: quad, within: 2)
    }

    @Test func wornStraightEdgeLeavesNoDarkThread() throws {
        // Mép thẳng không có đường viền để che, nên cạnh tứ giác phải tự tránh bước chuyển mờ.
        var scene = PaperScene()
        scene.tilt = 0.17
        scene.left = 7
        scene.top = 7
        scene.bottom = 7
        let image = try worn(scene.render())
        let outline = try #require(ScanPaperEdges.outline(in: image))
        #expect(outline.contour == nil)
        let out = try #require(DocumentCrop.apply(outline.quad, to: image))
        #expect(try Pixels(out).darkRimShare(below: 128) < 0.01)
    }

    @Test func dimBackdropAndGreyPaperStillSeparate() throws {
        var scene = PaperScene()
        scene.backdrop = [0.2, 0.19, 0.2]
        scene.leftPage = [0.62, 0.6, 0.58]
        scene.rightPage = [0.62, 0.6, 0.58]
        let quad = try #require(ScanPaperEdges.quad(in: scene.render()))
        scene.expectEdges(of: quad)
    }

    @Test func dustOnBackdropAndNicksInPaperAreIgnored() throws {
        var scene = PaperScene()
        scene.left = 12
        scene.top = 12
        scene.bottom = 12
        scene.overlay = { ctx in
            ctx.setFillColor(gray: 1, alpha: 1)
            for x in stride(from: CGFloat(40), to: 1900, by: 190) { ctx.fill(CGRect(x: x, y: 3, width: 7, height: 5)) }
            ctx.setFillColor(gray: 0, alpha: 1)
            for x in stride(from: CGFloat(100), to: 1900, by: 420) { ctx.fill(CGRect(x: x, y: 8, width: 14, height: 22)) }
        }
        let quad = try #require(ScanPaperEdges.quad(in: scene.render()))
        scene.expectEdges(of: quad)
    }

    @Test func gentlyBowedEdgeKeepsTheOuterPaper() throws {
        var scene = PaperScene()
        scene.overlay = { ctx in
            // Mép trên võng vào 4 pixel ở giữa, hai đầu vẫn là biên ngoài.
            ctx.setFillColor(gray: 0.03, alpha: 1)
            ctx.move(to: CGPoint(x: 0, y: 0))
            ctx.addLine(to: CGPoint(x: 2000, y: 0))
            ctx.addLine(to: CGPoint(x: 2000, y: 6))
            ctx.addQuadCurve(to: CGPoint(x: 0, y: 6), control: CGPoint(x: 1000, y: 14))
            ctx.closePath()
            ctx.fillPath()
        }
        let quad = try #require(ScanPaperEdges.quad(in: scene.render()))
        let h = CGFloat(scene.height)
        #expect((1 - quad.topLeft.y) * h <= 8, "Không được xén vào phần giấy nhô ra ở hai đầu")
        #expect((1 - quad.topRight.y) * h <= 8)
    }

    @Test func bowedEdgeIsTracedByTheContour() throws {
        var scene = PaperScene()
        scene.overlay = { ctx in
            ctx.setFillColor(gray: 0.03, alpha: 1)
            ctx.move(to: CGPoint(x: 0, y: 0))
            ctx.addLine(to: CGPoint(x: 2000, y: 0))
            ctx.addLine(to: CGPoint(x: 2000, y: 6))
            ctx.addQuadCurve(to: CGPoint(x: 0, y: 6), control: CGPoint(x: 1000, y: 22))
            ctx.closePath()
            ctx.fillPath()
        }
        let image = scene.render()
        let outline = try #require(ScanPaperEdges.outline(in: image))
        try expectTrimmed(outline, of: image, printedFrom: 30)
    }

    // MARK: Mép cong đo từ bản quét thật

    @Test(arguments: PaperEdgeFinish.allCases)
    func measuredProfileGetsEnclosingQuadAndContour(finish: PaperEdgeFinish) throws {
        let scene = MeasuredProfile.scene()
        let image = try finish.apply(to: scene.render(), using: self)
        let outline = try #require(ScanPaperEdges.outline(in: image), "Hồ sơ đo được từng ra nil với đường thẳng")
        #expect(outline.contour != nil)
        try expectTrimmed(outline, of: image, printedFrom: MeasuredProfile.printedFrom)
        #expect(outline.quad == ScanPaperEdges.quad(in: image))
    }

    @Test func measuredProfileQuadFollowsTheOuterSide() throws {
        let scene = MeasuredProfile.scene()
        let outline = try #require(ScanPaperEdges.outline(in: scene.render()))
        let quad = outline.quad
        let w = CGFloat(scene.width), h = CGFloat(scene.height)
        // Cạnh dưới biến mất ở cả hai góc và cạnh phải không có nền, nên hai cạnh này phải nằm trên mép nguồn.
        #expect(quad.topRight.x == 1 && quad.bottomRight.x == 1)
        #expect(quad.bottomLeft.y == 0 && quad.bottomRight.y == 0)
        // Hai cạnh còn lại tựa vào chỗ nông nhất của dải nền.
        #expect(quad.topLeft.x * w > 5 && quad.topLeft.x * w < 10)
        #expect(quad.bottomLeft.x * w > 1 && quad.bottomLeft.x * w < 6)
        #expect((1 - quad.topLeft.y) * h > 2 && (1 - quad.topLeft.y) * h < 6)
    }

    @Test(arguments: [90, 180, 270])
    func measuredProfileWorksAtEveryQuarterTurn(turn: Int) throws {
        let scene = MeasuredProfile.scene()
        let image = try #require(ImageTools.rotated(scene.render(), degrees: turn))
        let outline = try #require(ScanPaperEdges.outline(in: image))
        try expectTrimmed(outline, of: image, printedFrom: MeasuredProfile.printedFrom)
    }

    @Test func plateauFallingAwayAtOneEndIsStillAnEdge() throws {
        // Đường thẳng khớp nhất nằm trên đoạn phẳng và lệch xa ở đầu kia, còn đường bao ngoài vẫn trong giới hạn cong.
        let scene = MeasuredProfile.scene(left: Array(repeating: 26, count: 15) + [22, 16, 10, 6, 4], printedFrom: 34)
        let image = scene.render()
        let outline = try #require(ScanPaperEdges.outline(in: image))
        try expectTrimmed(outline, of: image, printedFrom: 34)
    }

    @Test(arguments: [-1.4, 1.4])
    func deepWedgeFromAStraightEdgeIsNotMistakenForABow(tilt: Double) throws {
        // Dải nền sâu hơn giới hạn cong, nhưng mép vẫn thẳng và chỉ ra khỏi khung, nên vẫn đo được.
        var scene = PaperScene()
        scene.tilt = tilt
        scene.left = 14
        scene.top = 14
        scene.bottom = 14
        scene.right = -2
        let image = scene.render()
        let outline = try #require(ScanPaperEdges.outline(in: image))
        try expectTrimmed(outline, of: image, printedFrom: 42)
    }

    @Test func unreadableStretchTakesTheShallowerSide() throws {
        // Đoạn giữa loang mờ nên không đọc được. Lấy theo bên sâu hơn sẽ che vào phần có thể là giấy.
        // Bên sâu thoải dần về mức cũ nên vẫn là nền.
        var scene = PaperScene()
        scene.top = -6
        scene.overlay = { ctx in
            ctx.setFillColor(gray: 0.03, alpha: 1)
            ctx.fill(CGRect(x: 0, y: 0, width: 900, height: 4))
            ctx.move(to: CGPoint(x: 1000, y: 0))
            ctx.addLine(to: CGPoint(x: 1000, y: 12))
            ctx.addLine(to: CGPoint(x: 2000, y: 4))
            ctx.addLine(to: CGPoint(x: 2000, y: 0))
            ctx.fillPath()
            for depth in 0..<60 {
                ctx.setFillColor(gray: 0.03 + 0.9 * CGFloat(depth) / 60, alpha: 1)
                ctx.fill(CGRect(x: 900, y: depth, width: 100, height: 1))
            }
        }
        let image = scene.render()
        let outline = try #require(ScanPaperEdges.outline(in: image))
        let masked = try Pixels(Pixels.masked(image, outside: try #require(outline.contour)))
        #expect(!masked.isMask(950, 8))
        #expect(masked.isMask(1100, 8), "Bên sâu hơn vẫn phải được che")
    }

    @Test func straightPaperNeedsNoContour() throws {
        let outline = try #require(ScanPaperEdges.outline(in: PaperScene().render()))
        #expect(outline.contour == nil)
    }

    @Test func contourWalksClockwiseFromTheTopLeftInsideTheFrame() throws {
        let image = MeasuredProfile.scene().render()
        let outline = try #require(ScanPaperEdges.outline(in: image))
        let contour = try #require(outline.contour)
        #expect(contour.first == outline.quad.topLeft)
        #expect(contour.allSatisfy { (0...1).contains($0.x) && (0...1).contains($0.y) })
        #expect(contour.count >= 64)
        var signedArea: CGFloat = 0
        for (a, b) in zip(contour, contour.dropFirst() + contour.prefix(1)) { signedArea += a.x * b.y - b.x * a.y }
        #expect(signedArea < 0, "Tọa độ gốc dưới: thuận chiều kim đồng hồ có diện tích âm")
        #expect(abs(signedArea / 2) > 0.95)
    }

    @Test(arguments: [(40.0, 26.0), (64.0, 30.0)])
    func darkInkTouchingThePaperEdgeIsNotBackground(ink: (width: Double, depth: Double)) throws {
        var scene = MeasuredProfile.scene()
        let band = scene.overlay
        scene.overlay = { ctx in
            band?(ctx)
            // Dấu in đen liền với dải nền. Nó hẹp nên không phải nền, và không được che.
            ctx.setFillColor(gray: 0.05, alpha: 1)
            ctx.fill(CGRect(x: 700, y: 0, width: ink.width, height: ink.depth))
        }
        let image = scene.render()
        let outline = try #require(ScanPaperEdges.outline(in: image))
        let masked = try Pixels(try Pixels.masked(image, outside: try #require(outline.contour)))
        for x in stride(from: 704, to: 700 + Int(ink.width) - 4, by: 6) {
            #expect(!masked.isMask(x, Int(ink.depth) - 6), "Che mất dấu in tại \(x)")
        }
    }

    @Test(arguments: [(EdgeInk.top, 96), (.top, 120), (.top, 160), (.top, 300), (.top, 480),
                      (.bottom, 120), (.bottom, 300), (.left, 96), (.left, 300),
                      (.right, 96), (.right, 300), (.topLeftCorner, 96), (.topLeftCorner, 300),
                      (.topRightCorner, 96), (.topRightCorner, 300)])
    func darkInkOfAnyWidthStaysOnEverySide(place: (EdgeInk, Int)) throws {
        for color in [[0.25, 0.05, 0.05], [0.05, 0.05, 0.05]] as [[CGFloat]] {
            let image = place.0.scene(width: place.1, color: color).render()
            // Vệt chiếm gần một phần tư cạnh thì giữ toàn ảnh, mực vẫn còn nguyên.
            guard let outline = ScanPaperEdges.outline(in: image) else {
                #expect(place.1 >= 300, "Vệt hẹp không được làm mất cả phần cắt")
                continue
            }
            let masked = try Pixels(Pixels.masked(image, outside: outline.contour ?? outline.quad.corners))
            for depth in [12, 18, 22] {
                let lost = place.0.points(width: place.1, depth: depth).filter { masked.isMask($0.0, $0.1) }.count
                #expect(lost == 0, "Mất \(lost) điểm mực ở độ sâu \(depth)")
            }
        }
    }

    @Test(arguments: [120, 300])
    func brightInkIsPaperAndIsNeverMasked(width: Int) throws {
        for place in [EdgeInk.top, .bottom, .left, .right, .topLeftCorner, .topRightCorner] {
            let image = place.scene(width: width, color: [0.85, 0.1, 0.1]).render()
            // Vệt sáng phủ qua dải nền trông như giấy nhô ra. Giữ toàn ảnh ở đây cũng là giữ mực.
            guard let outline = ScanPaperEdges.outline(in: image) else { continue }
            let masked = try Pixels(Pixels.masked(image, outside: outline.contour ?? outline.quad.corners))
            #expect(place.points(width: width, depth: 18).allSatisfy { !masked.isMask($0.0, $0.1) })
        }
    }

    @Test(arguments: [120, 300, 480])
    func brightInkPrintedInsideThePaperChangesNothing(width: Int) throws {
        var scene = MeasuredProfile.scene()
        let band = scene.overlay
        scene.overlay = { ctx in
            band?(ctx)
            ctx.setFillColor(red: 0.85, green: 0.1, blue: 0.1, alpha: 1)
            ctx.fill(CGRect(x: 700, y: 12, width: width, height: 14))
        }
        let image = scene.render()
        let plain = try #require(ScanPaperEdges.outline(in: MeasuredProfile.scene().render()))
        let outline = try #require(ScanPaperEdges.outline(in: image))
        let contour = try #require(outline.contour), plainContour = try #require(plain.contour)
        #expect(contour.count == plainContour.count)
        for (point, reference) in zip(contour, plainContour) {
            #expect(abs(point.x - reference.x) * 2032 < 1 && abs(point.y - reference.y) * 1427 < 1)
        }
    }

    @Test(arguments: PaperEdgeFinish.allCases)
    func inkSurvivesAndTheRestOfTheBandIsStillTrimmed(finish: PaperEdgeFinish) throws {
        let image = try finish.apply(to: EdgeInk.top.scene(width: 160, color: [0.05, 0.05, 0.05]).render(), using: self)
        let outline = try #require(ScanPaperEdges.outline(in: image))
        let masked = try Pixels(Pixels.masked(image, outside: try #require(outline.contour)))
        #expect(EdgeInk.top.points(width: 160, depth: 18).allSatisfy { !masked.isMask($0.0, $0.1) })
        // Vệt mực không được kéo theo cả cạnh: dải nền ở chỗ khác vẫn phải bị che.
        #expect(masked.isMask(300, 3) && masked.isMask(1300, 4))
        #expect(masked.isMask(4, 700) && masked.isMask(1000, 1427 - 4))
    }

    @Test(arguments: [160, 300])
    func wedgeOfInkWithOneSteepSideStays(width: Int) throws {
        // Một đầu thoải không đủ chứng minh là mép giấy: đoạn này ngắn so với cạnh.
        var scene = MeasuredProfile.scene()
        let band = scene.overlay
        scene.overlay = { ctx in
            band?(ctx)
            ctx.setFillColor(gray: 0.05, alpha: 1)
            ctx.move(to: CGPoint(x: 700, y: 0))
            ctx.addLine(to: CGPoint(x: 700, y: 28))
            ctx.addLine(to: CGPoint(x: 700 + width, y: 8))
            ctx.addLine(to: CGPoint(x: 700 + width, y: 0))
            ctx.fillPath()
        }
        let image = scene.render()
        let outline = try #require(ScanPaperEdges.outline(in: image))
        let masked = try Pixels(Pixels.masked(image, outside: try #require(outline.contour)))
        #expect(!masked.isMask(704, 22) && !masked.isMask(720, 14))
    }

    @Test func inkOnAStraightTiltedEdgeStaysAndKeepsTheQuadOnThePaper() throws {
        var scene = PaperScene()
        scene.tilt = 0.15
        scene.left = 7
        scene.top = 7
        scene.bottom = 7
        scene.overlay = { ctx in
            ctx.setFillColor(gray: 0.05, alpha: 1)
            ctx.fill(CGRect(x: 600, y: 0, width: 220, height: 30))
        }
        let image = scene.render()
        let outline = try #require(ScanPaperEdges.outline(in: image))
        scene.expectEdges(of: outline.quad, within: 2)
        let masked = try Pixels(Pixels.masked(image, outside: outline.contour ?? outline.quad.corners))
        #expect(stride(from: 610, to: 810, by: 10).allSatisfy { !masked.isMask($0, 20) })
    }

    @Test func narrowInkTooShallowToShowAWallStays() throws {
        // Chỉ sâu hơn dải nền 3 pixel nên không có vách, và chỉ độ hẹp mới cho biết nó không phải nền.
        var scene = MeasuredProfile.scene()
        let band = scene.overlay
        scene.overlay = { ctx in
            band?(ctx)
            ctx.setFillColor(gray: 0.05, alpha: 1)
            ctx.fill(CGRect(x: 700, y: 0, width: 60, height: 11))
        }
        let image = scene.render()
        let outline = try #require(ScanPaperEdges.outline(in: image))
        let masked = try Pixels(Pixels.masked(image, outside: try #require(outline.contour)))
        #expect(stride(from: 708, to: 752, by: 4).allSatisfy { !masked.isMask($0, 9) })
    }

    @Test func smoothArcDeeperThanABowIsNotAPaperEdge() {
        // Không có vách, không có răng cưa. Chỉ độ cong 2,5% mới loại nó.
        var scene = PaperScene()
        scene.overlay = { ctx in
            ctx.setFillColor(gray: 0.03, alpha: 1)
            ctx.move(to: CGPoint(x: 0, y: 0))
            ctx.addLine(to: CGPoint(x: 2000, y: 0))
            ctx.addLine(to: CGPoint(x: 2000, y: 6))
            ctx.addQuadCurve(to: CGPoint(x: 0, y: 6), control: CGPoint(x: 1000, y: 106))
            ctx.closePath()
            ctx.fillPath()
        }
        #expect(ScanPaperEdges.outline(in: scene.render()) == nil)
    }

    @Test func inkAcrossTooMuchOfASideKeepsWholeFrame() {
        let scene = EdgeInk.top.scene(width: 640, color: [0.05, 0.05, 0.05])
        #expect(ScanPaperEdges.outline(in: scene.render()) == nil)
    }

    @Test func arcEndingInAWallIsStillBackground() throws {
        // Cạnh dưới thoải từ 0 ở góc lên 8, rồi dừng đột ngột. Một đầu thoải là đủ để biết đây là mép giấy.
        var scene = MeasuredProfile.scene()
        let band = scene.overlay
        scene.overlay = { ctx in
            band?(ctx)
            ctx.setFillColor(red: 0.96, green: 0.9, blue: 0.88, alpha: 1)
            ctx.fill(CGRect(x: 1400, y: 1427 - 14, width: 632, height: 14))
        }
        let image = scene.render()
        let outline = try #require(ScanPaperEdges.outline(in: image))
        let masked = try Pixels(Pixels.masked(image, outside: try #require(outline.contour)))
        #expect(masked.isMask(1000, 1427 - 4), "Dải nền cong phải được che")
        #expect(!masked.isMask(1600, 1427 - 2))
    }

    @Test func wideBrightSpeckDoesNotCancelTheBand() throws {
        var scene = PaperScene()
        scene.top = -6
        scene.overlay = { ctx in
            ctx.setFillColor(gray: 0.03, alpha: 1)
            ctx.fill(CGRect(x: 0, y: 0, width: 2000, height: 12))
            ctx.move(to: CGPoint(x: 0, y: 12))
            ctx.addLine(to: CGPoint(x: 1000, y: 16))
            ctx.addLine(to: CGPoint(x: 2000, y: 12))
            ctx.addLine(to: CGPoint(x: 0, y: 12))
            ctx.fillPath()
            ctx.setFillColor(gray: 0.95, alpha: 1)
            ctx.fill(CGRect(x: 900, y: 0, width: 60, height: 16))
        }
        let image = scene.render()
        let outline = try #require(ScanPaperEdges.outline(in: image))
        let masked = try Pixels(Pixels.masked(image, outside: try #require(outline.contour)))
        #expect(masked.isMask(500, 10) && masked.isMask(1500, 10))
        #expect(!masked.isMask(930, 10))
    }

    // MARK: Khung in và nửa trang

    @Test(arguments: [(46.0, 6.0), (20.0, 12.0), (9.0, 8.0)])
    func blackPrintedFrameIsNotThePaperEdge(frame: (inset: Double, thickness: Double)) throws {
        var scene = PaperScene()
        scene.frameInset = frame.inset
        scene.frameThickness = frame.thickness
        scene.frameColor = [0.04, 0.04, 0.04]
        let image = scene.render()
        let quad = try #require(ScanPaperEdges.quad(in: image))
        scene.expectEdges(of: quad)
        try expectCleanCrop(quad, of: image, scene: scene)
    }

    @Test func tintedMarginOutsideThePrintedFrameIsPaper() throws {
        var scene = PaperScene()
        scene.frameColor = [0.05, 0.05, 0.05]
        scene.overlay = { ctx in
            // Lề ngoài khung in sẫm màu, tối hơn hẳn phần giấy bên trong nhưng vẫn là giấy.
            ctx.setStrokeColor(red: 0.42, green: 0.36, blue: 0.3, alpha: 1)
            ctx.setLineWidth(36)
            ctx.stroke(CGRect(x: 24, y: 24, width: 1976, height: 1352))
        }
        let quad = try #require(ScanPaperEdges.quad(in: scene.render()))
        scene.expectEdges(of: quad)
    }

    @Test(arguments: [(8.0, [0.3, 0.22, 0.2]), (36.0, [0.02, 0.02, 0.02]), (60.0, [0.02, 0.02, 0.02])] as [(Double, [CGFloat])])
    func darkFoldDoesNotSplitTheSpread(fold: (width: Double, color: [CGFloat])) throws {
        var scene = PaperScene()
        scene.foldWidth = fold.width
        scene.foldColor = fold.color
        let quad = try #require(ScanPaperEdges.quad(in: scene.render()))
        scene.expectEdges(of: quad)
        #expect(quad.area > 0.95, "Phải lấy cả hai trang")
    }

    @Test(arguments: [[0.55, 0.1, 0.1], [0.08, 0.12, 0.42], [0.36, 0.34, 0.33]] as [[CGFloat]])
    func darkColouredRightPageIsStillPaper(page: [CGFloat]) throws {
        var scene = PaperScene()
        scene.rightPage = page
        let quad = try #require(ScanPaperEdges.quad(in: scene.render()))
        scene.expectEdges(of: quad)
        #expect(quad.area > 0.95)
    }

    @Test func nearBlackRightPageIsNeverCutAwayAsBackground() {
        var scene = PaperScene()
        scene.rightPage = [0.1, 0.1, 0.1]
        #expect(ScanPaperEdges.quad(in: scene.render()) == nil)
    }

    @Test func nearBlackRightPageWithPaleInkIsNeverCutAway() {
        var scene = PaperScene()
        scene.rightPage = [0.1, 0.1, 0.1]
        scene.overlay = { ctx in
            var random = SeededNoise(seed: 3)
            ctx.setFillColor(gray: 0.85, alpha: 1)
            for y in stride(from: CGFloat(60), to: 1340, by: 24) {
                let start = 1040 + random.next() * 500
                ctx.fill(CGRect(x: start, y: y, width: 300 + random.next() * 100, height: 10))
            }
        }
        #expect(ScanPaperEdges.quad(in: scene.render()) == nil)
    }

    @Test func singlePageBesideEmptyBackdropKeepsWholeFrame() {
        var scene = PaperScene()
        scene.right = 1000
        #expect(ScanPaperEdges.quad(in: scene.render()) == nil)
    }

    @Test func wideDarkBandOnOneSideIsNotTrimmedAway() {
        // Hai cạnh kề vẫn đọc được gần hết, nên chỉ giới hạn độ sâu mới chặn được việc cắt mất 1/5 ảnh.
        var scene = PaperScene()
        scene.right = 400
        #expect(ScanPaperEdges.quad(in: scene.render()) == nil)
    }

    // MARK: Không đủ bằng chứng

    @Test func paperFillingTheWholeFrameHasNoStripToCut() {
        var scene = PaperScene()
        scene.left = -6
        scene.top = -6
        scene.bottom = -6
        #expect(ScanPaperEdges.quad(in: scene.render()) == nil)
    }

    @Test func brightScannerLidGivesNoEdge() {
        var scene = PaperScene()
        scene.backdrop = [0.98, 0.98, 0.98]
        #expect(ScanPaperEdges.quad(in: scene.render()) == nil)
    }

    @Test func oneDarkSideIsNotEnough() {
        var scene = PaperScene()
        scene.top = -6
        scene.bottom = -6
        #expect(ScanPaperEdges.quad(in: scene.render()) == nil)
    }

    @Test func fullBleedPrintedBandIsNotBackdrop() {
        var scene = PaperScene()
        scene.left = -6
        scene.top = -6
        scene.bottom = -6
        scene.overlay = { ctx in
            ctx.setFillColor(gray: 0.04, alpha: 1)
            ctx.fill(CGRect(x: 0, y: 0, width: 2000, height: 120))
        }
        #expect(ScanPaperEdges.quad(in: scene.render()) == nil)
    }

    @Test func strongTiltIsLeftToTheCaller() {
        var scene = PaperScene()
        scene.left = 90
        scene.right = 90
        scene.top = 90
        scene.bottom = 90
        scene.tilt = 8
        #expect(ScanPaperEdges.quad(in: scene.render()) == nil)
    }

    @Test func tiltBeyondTheLimitInsideTheFrameIsLeftToTheCaller() {
        // Cả tờ giấy nằm trong khung và mọi cạnh đều đọc được, chỉ độ xiên 6° mới loại nó.
        var scene = PaperScene()
        scene.left = 180
        scene.right = 180
        scene.top = 120
        scene.bottom = 120
        scene.tilt = 6
        #expect(ScanPaperEdges.quad(in: scene.render()) == nil)
    }

    @Test func sidesThatLeanApartAreNotOneSheet() {
        // Mỗi cạnh tự nó hợp lệ, nhưng hai cạnh đứng ngả ngược nhau 8° thì không phải một tờ giấy phẳng.
        var scene = PaperScene()
        scene.overlay = { ctx in
            ctx.setFillColor(gray: 0.03, alpha: 1)
            for wedge in [[(0, 0), (100, 0), (0, 1400)], [(2000, 0), (1900, 0), (2000, 1400)]] {
                ctx.move(to: CGPoint(x: wedge[0].0, y: wedge[0].1))
                ctx.addLine(to: CGPoint(x: wedge[1].0, y: wedge[1].1))
                ctx.addLine(to: CGPoint(x: wedge[2].0, y: wedge[2].1))
                ctx.closePath()
                ctx.fillPath()
            }
        }
        #expect(ScanPaperEdges.quad(in: scene.render()) == nil)
    }

    @Test func unevenBackdropOutlineIsNotAStraightEdge() {
        var scene = PaperScene()
        scene.overlay = { ctx in
            ctx.setFillColor(gray: 0.03, alpha: 1)
            for side in 0..<2 {
                for x in stride(from: CGFloat(0), to: 2000, by: 120) {
                    let depth = 10 + CGFloat(Int(x) / 120 % 5) * 26
                    ctx.fill(CGRect(x: x, y: side == 0 ? 0 : 1400 - depth, width: 120, height: depth))
                }
            }
        }
        #expect(ScanPaperEdges.quad(in: scene.render()) == nil)
    }

    @Test func combOutlineIsNotAnEdge() {
        // Mỗi răng đều thẳng và nông, chỉ việc đường đọc nhảy liên tục mới cho biết đây không phải mép giấy.
        var scene = PaperScene()
        scene.overlay = { ctx in
            ctx.setFillColor(gray: 0.03, alpha: 1)
            for x in stride(from: CGFloat(0), to: 2000, by: 40) {
                ctx.fill(CGRect(x: x, y: 0, width: 20, height: 30))
                ctx.fill(CGRect(x: x, y: 1370, width: 20, height: 30))
            }
        }
        #expect(ScanPaperEdges.quad(in: scene.render()) == nil)
    }

    @Test func softShadowIsNotAnEdge() throws {
        let image = try paint(width: 2000, height: 1400) { ctx in
            let colors = [CGColor(gray: 0.1, alpha: 1), CGColor(gray: 0.9, alpha: 1)] as CFArray
            let gradient = try #require(CGGradient(colorsSpace: CGColorSpaceCreateDeviceGray(), colors: colors, locations: nil))
            ctx.drawLinearGradient(gradient, start: .zero, end: CGPoint(x: 2000, y: 1400), options: [.drawsBeforeStartLocation, .drawsAfterEndLocation])
        }
        #expect(ScanPaperEdges.quad(in: image) == nil)
    }

    @Test func vignetteParallelToTheFrameIsNotAnEdge() throws {
        // Tối dần đều về bốn phía, song song với khung nên đường thẳng rất khớp. Chỉ yêu cầu bước nhảy gấp mới loại nó.
        let w = 2000, h = 1400, fade = 90
        let image = try paint(width: w, height: h) { ctx in
            for depth in stride(from: 0, to: fade, by: 2) {
                ctx.setFillColor(gray: 0.05 + 0.85 * CGFloat(depth) / CGFloat(fade), alpha: 1)
                ctx.fill(CGRect(x: depth, y: depth, width: w - 2 * depth, height: h - 2 * depth))
            }
        }
        #expect(ScanPaperEdges.quad(in: image) == nil)
    }

    @Test(arguments: [0.0, 0.5, 1.0])
    func flatFramesGiveNothing(gray: CGFloat) throws {
        let image = try paint(width: 1200, height: 900) { ctx in
            ctx.setFillColor(gray: gray, alpha: 1)
            ctx.fill(CGRect(x: 0, y: 0, width: 1200, height: 900))
        }
        #expect(ScanPaperEdges.quad(in: image) == nil)
    }

    @Test func speckledFrameGivesNothing() throws {
        var random = SeededNoise(seed: 7)
        let image = try paint(width: 1200, height: 900) { ctx in
            for y in stride(from: 0, to: 900, by: 6) {
                for x in stride(from: 0, to: 1200, by: 6) {
                    ctx.setFillColor(gray: random.next(), alpha: 1)
                    ctx.fill(CGRect(x: x, y: y, width: 6, height: 6))
                }
            }
        }
        #expect(ScanPaperEdges.quad(in: image) == nil)
    }

    @Test(arguments: [(1, 1), (8, 8), (40, 2000), (2000, 40)])
    func tinyImagesAreRefused(size: (width: Int, height: Int)) throws {
        let image = try paint(width: size.width, height: size.height) { ctx in
            ctx.setFillColor(gray: 0.9, alpha: 1)
            ctx.fill(CGRect(x: 1, y: 1, width: size.width, height: size.height))
        }
        #expect(ScanPaperEdges.quad(in: image) == nil)
    }

    // MARK: Khổ ảnh

    @Test func strayLightRowAtTheVeryEdgeDoesNotHideTheStrip() throws {
        var scene = PaperScene()
        scene.overlay = { ctx in
            ctx.setFillColor(gray: 0.9, alpha: 1)
            ctx.fill(CGRect(x: 0, y: 0, width: 2000, height: 1))
            ctx.fill(CGRect(x: 0, y: 0, width: 1, height: 1400))
        }
        let quad = try #require(ScanPaperEdges.quad(in: scene.render()))
        scene.expectEdges(of: quad)
    }

    @Test(arguments: [(1000, 700, 4.0), (4000, 2800, 16.0), (6000, 4200, 24.0)])
    func stripScalesWithTheImage(size: (width: Int, height: Int, strip: Double)) throws {
        var scene = PaperScene()
        scene.width = size.width
        scene.height = size.height
        scene.left = size.strip
        scene.top = size.strip
        scene.bottom = size.strip
        scene.right = -size.strip
        let quad = try #require(ScanPaperEdges.quad(in: scene.render()))
        scene.expectEdges(of: quad, within: 2 * max(Double(size.width) / 2000, 1))
    }

    @Test func portraitPageWorksLikeASpread() throws {
        var scene = PaperScene()
        scene.width = 1400
        scene.height = 2000
        scene.right = 4
        scene.tilt = 0.15
        scene.foldWidth = 0
        scene.left = 8
        scene.top = 8
        scene.bottom = 8
        let image = scene.render()
        let quad = try #require(ScanPaperEdges.quad(in: image))
        scene.expectEdges(of: quad)
        try expectCleanCrop(quad, of: image, scene: scene)
    }

    @Test func grayscaleScanIsRead() throws {
        var scene = PaperScene()
        scene.left = 7
        scene.top = 7
        scene.bottom = 7
        let color = scene.render()
        let w = color.width, h = color.height
        let ctx = try #require(CGContext(data: nil, width: w, height: h, bitsPerComponent: 8, bytesPerRow: 0,
            space: CGColorSpaceCreateDeviceGray(), bitmapInfo: CGImageAlphaInfo.none.rawValue))
        ctx.draw(color, in: CGRect(x: 0, y: 0, width: w, height: h))
        let gray = try #require(ctx.makeImage())
        let quad = try #require(ScanPaperEdges.quad(in: gray))
        scene.expectEdges(of: quad)
    }

    // MARK: Ảnh ra

    /// Bốn dấu góc còn nguyên và không còn viền đen quanh ảnh sau khi nắn.
    private func expectCleanCrop(_ quad: CropQuad, contour: [CGPoint]? = nil, of image: CGImage, scene: PaperScene,
                                 sourceLocation: SourceLocation = #_sourceLocation) throws {
        let source = try contour.map { try Pixels.masked(image, outside: $0, fill: [1, 1, 1]) } ?? image
        let out = try #require(DocumentCrop.apply(quad, to: source), sourceLocation: sourceLocation)
        let pixels = try Pixels(out)
        #expect(pixels.darkRimShare() < 0.01, "Còn viền nền quanh ảnh ra", sourceLocation: sourceLocation)
        for (name, count) in pixels.markCounts() {
            #expect(count > 150, "Mất dấu góc \(name)", sourceLocation: sourceLocation)
        }
    }

    /// So ảnh gốc với ảnh đã che ngoài đường viền, chỉ xét vùng sát mép khung.
    /// Tứ giác phải chứa hết giấy, đường viền phải bỏ gần hết nền, và không được chạm vào nét in từ độ sâu `printedFrom`.
    private func expectTrimmed(_ outline: (quad: CropQuad, contour: [CGPoint]?), of image: CGImage, printedFrom: Int,
                               sourceLocation: SourceLocation = #_sourceLocation) throws {
        let before = try Pixels(image), after = try Pixels(Pixels.masked(image, outside: outline.contour ?? outline.quad.corners))
        let quad = try Pixels(Pixels.masked(image, outside: outline.quad.corners))
        let w = before.width, h = before.height
        var paperOutsideQuad = 0, paperMasked = 0, darkLeft = 0, printedMasked = 0
        func inspect(_ x: Int, _ y: Int, depth: Int) {
            let isPaper = before.brightest(x, y) >= 128, isDark = before.brightest(x, y) < 72
            if isPaper && quad.isMask(x, y) { paperOutsideQuad += 1 }
            if isPaper && after.isMask(x, y) { paperMasked += 1 }
            if depth < printedFrom && isDark && !after.isMask(x, y) { darkLeft += 1 }
            if depth >= printedFrom && after.isMask(x, y) { printedMasked += 1 }
        }
        let reach = printedFrom + 12
        for y in 0..<h {
            for x in 0..<w where y < reach || y >= h - reach || x < reach || x >= w - reach {
                inspect(x, y, depth: min(x, y, w - 1 - x, h - 1 - y))
            }
        }
        // Tứ giác được lấn dưới một pixel để khỏi chừa sợi nền, tức nhiều nhất một hàng trên chu vi.
        let perimeter = 2 * (w + h)
        #expect(paperOutsideQuad < perimeter, "Tứ giác xén vào giấy", sourceLocation: sourceLocation)
        // Đường viền đi đúng mép giấy nên chặt hơn. Không có đường viền thì phần che chính là tứ giác.
        #expect(paperMasked < (outline.contour == nil ? perimeter : perimeter / 2), "Đường viền che vào giấy", sourceLocation: sourceLocation)
        #expect(darkLeft < perimeter, "Còn nền ngoài giấy", sourceLocation: sourceLocation)
        #expect(printedMasked == 0, "Đường viền che vào nét in", sourceLocation: sourceLocation)
    }

    fileprivate func worn(_ image: CGImage) throws -> CGImage { try worn(image, blur: 1.1, noise: 18) }

    fileprivate func roundTrip(_ image: CGImage, quality: Double) throws -> CGImage {
        let data = NSMutableData()
        let dest = try #require(CGImageDestinationCreateWithData(data, UTType.jpeg.identifier as CFString, 1, nil))
        CGImageDestinationAddImage(dest, image, [kCGImageDestinationLossyCompressionQuality: quality] as CFDictionary)
        #expect(CGImageDestinationFinalize(dest))
        let source = try #require(CGImageSourceCreateWithData(data, nil))
        return try #require(CGImageSourceCreateImageAtIndex(source, 0, nil))
    }

    /// Làm mờ như máy quét rồi rắc nhiễu từng pixel.
    private func worn(_ image: CGImage, blur: Double, noise: Int) throws -> CGImage {
        let source = CIImage(cgImage: image).clampedToExtent()
            .applyingGaussianBlur(sigma: blur)
            .cropped(to: CGRect(x: 0, y: 0, width: image.width, height: image.height))
        let soft = try #require(CIContext().createCGImage(source, from: source.extent))
        let w = soft.width, h = soft.height
        var bytes = [UInt8](repeating: 0, count: w * h * 4)
        var random = SeededNoise(seed: 5)
        try bytes.withUnsafeMutableBytes { raw in
            let ctx = try #require(CGContext(data: raw.baseAddress, width: w, height: h, bitsPerComponent: 8, bytesPerRow: w * 4,
                space: CGColorSpace(name: CGColorSpace.sRGB)!, bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue))
            ctx.draw(soft, in: CGRect(x: 0, y: 0, width: w, height: h))
            let pixels = raw.bindMemory(to: UInt8.self)
            for i in 0..<(w * h) {
                let shift = Int(random.next() * CGFloat(2 * noise)) - noise
                for channel in 0..<3 {
                    pixels[i * 4 + channel] = UInt8(min(max(Int(pixels[i * 4 + channel]) + shift, 0), 255))
                }
            }
        }
        let ctx = try #require(CGContext(data: &bytes, width: w, height: h, bitsPerComponent: 8, bytesPerRow: w * 4,
            space: CGColorSpace(name: CGColorSpace.sRGB)!, bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue))
        return try #require(ctx.makeImage())
    }

    private func paint(width: Int, height: Int, _ draw: (CGContext) throws -> Void) throws -> CGImage {
        let ctx = try #require(CGContext(data: nil, width: width, height: height, bitsPerComponent: 8, bytesPerRow: width * 4,
            space: CGColorSpace(name: CGColorSpace.sRGB)!, bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue))
        try draw(ctx)
        return try #require(ctx.makeImage())
    }
}

enum PaperEdgeFinish: CaseIterable, CustomStringConvertible, Sendable {
    case clean, wornScan, photo

    var description: String {
        switch self {
        case .clean: return "sạch"
        case .wornScan: return "mờ và nhiễu"
        case .photo: return "JPEG"
        }
    }

    func apply(to image: CGImage, using tests: ScanPaperEdgesTests) throws -> CGImage {
        switch self {
        case .clean: return image
        case .wornScan: return try tests.worn(image)
        case .photo: return try tests.roundTrip(image, quality: 0.8)
        }
    }
}

/// Vệt mực sâu 24 pixel chạm mép khung, phủ lên hồ sơ dải nền đo được. Vệt liền với dải nền và cùng độ tối,
/// nên chỉ hình dạng mới cho biết nó không phải nền.
enum EdgeInk: CaseIterable, Sendable {
    case top, bottom, left, right, topLeftCorner, topRightCorner

    private static let w = 2032, h = 1427

    private func rect(width: Int) -> CGRect {
        switch self {
        case .top: return CGRect(x: 700, y: 0, width: width, height: 24)
        case .bottom: return CGRect(x: 900, y: Self.h - 24, width: width, height: 24)
        case .left: return CGRect(x: 0, y: 500, width: 24, height: width)
        case .right: return CGRect(x: Self.w - 24, y: 500, width: 24, height: width)
        case .topLeftCorner: return CGRect(x: 0, y: 0, width: width, height: 24)
        case .topRightCorner: return CGRect(x: Self.w - width, y: 0, width: width, height: 24)
        }
    }

    fileprivate func scene(width: Int, color: [CGFloat]) -> PaperScene {
        var scene = MeasuredProfile.scene()
        let band = scene.overlay
        let rect = rect(width: width)
        scene.overlay = { ctx in
            band?(ctx)
            ctx.setFillColor(red: color[0], green: color[1], blue: color[2], alpha: 1)
            ctx.fill(rect)
        }
        return scene
    }

    /// Các điểm kiểm tra trong vệt mực, cách mép khung `depth` pixel. Bỏ đoạn nằm trong dải nền của cạnh kề.
    func points(width: Int, depth: Int) -> [(Int, Int)] {
        let rect = rect(width: width)
        return stride(from: 16, to: width - 4, by: 4).map { offset in
            switch self {
            case .top, .topLeftCorner, .topRightCorner: return (Int(rect.minX) + offset, depth)
            case .bottom: return (Int(rect.minX) + offset, Self.h - 1 - depth)
            case .left: return (depth, Int(rect.minY) + offset)
            case .right: return (Self.w - 1 - depth, Int(rect.minY) + offset)
            }
        }
    }
}

/// Độ sâu dải nền đo trên một bản quét thật 2032×1427, chỉ gồm các con số, không có dữ liệu giấy tờ.
/// Cạnh phải toàn 0. Ba cạnh còn lại cong nhẹ, cạnh dưới biến mất ở cả hai góc và có đoạn chập chờn 5, 0, 3, 0.
private enum MeasuredProfile {
    static let left: [Double] = [8, 9, 11, 11, 11, 10, 11, 11, 11, 11, 12, 11, 11, 9, 8, 6, 5, 4, 3, 4]
    /// Bản đo gửi 18 số dù nói 20 mẫu, nên ở đây rải đều 18 số trên cả cạnh.
    static let top: [Double] = [4, 5, 6, 6, 7, 8, 8, 9, 8, 10, 10, 10, 8, 7, 6, 5, 4, 5]
    static let bottom: [Double] = [0, 0, 0, 2, 4, 5, 7, 8, 8, 8, 8, 7, 7, 6, 5, 0, 3, 0, 0, 0]
    /// Khung in bắt đầu từ đây, ngay trong dải nền sâu nhất 12 pixel cộng một lề giấy mỏng.
    static let printedFrom = 18

    /// Giấy trải quá khung ở cả bốn phía, sau đó phủ nền theo đúng các số đo.
    static func scene(left: [Double] = MeasuredProfile.left, printedFrom: Int = MeasuredProfile.printedFrom) -> PaperScene {
        var scene = PaperScene()
        scene.width = 2032
        scene.height = 1427
        scene.left = -6
        scene.top = -6
        scene.right = -6
        scene.bottom = -6
        scene.frameInset = Double(printedFrom) + 6
        scene.frameColor = [0.05, 0.05, 0.05]
        scene.overlay = { ctx in
            ctx.setFillColor(gray: 0.03, alpha: 1)
            let w = 2032.0, h = 1427.0
            func band(_ depths: [Double], length: Double, _ point: (Double, Double) -> CGPoint) {
                ctx.move(to: point(0, 0))
                ctx.addLine(to: point(0, depths[0]))
                for (index, depth) in depths.enumerated() {
                    ctx.addLine(to: point((Double(index) + 0.5) / Double(depths.count) * length, depth))
                }
                ctx.addLine(to: point(length, depths[depths.count - 1]))
                ctx.addLine(to: point(length, 0))
                ctx.closePath()
                ctx.fillPath()
            }
            band(left, length: h) { CGPoint(x: $1, y: $0) }
            band(top, length: w) { CGPoint(x: $0, y: $1) }
            band(bottom, length: w) { CGPoint(x: $0, y: h - $1) }
        }
        return scene
    }
}

/// Tờ giấy mở đôi giả: nền, hai trang, nếp gấp, khung in, các dòng chữ giả và bốn dấu màu ở góc giấy.
/// Tọa độ gốc trên bên trái. Bốn số `left...bottom` là khoảng từ khung tới giấy trước khi xoay, âm là giấy vượt khung.
private struct PaperScene {
    var width = 2000
    var height = 1400
    var left = 6.0
    var top = 6.0
    var right = -6.0
    var bottom = 6.0
    /// Độ, theo chiều kim đồng hồ.
    var tilt = 0.0
    var backdrop: [CGFloat] = [0.03, 0.03, 0.03]
    var leftPage: [CGFloat] = [0.96, 0.9, 0.88]
    var rightPage: [CGFloat] = [0.96, 0.9, 0.88]
    var frameInset = 46.0
    var frameThickness = 6.0
    var frameColor: [CGFloat] = [0.5, 0.14, 0.1]
    var foldWidth = 8.0
    var foldColor: [CGFloat] = [0.3, 0.22, 0.2]
    /// Vẽ sau cùng, không xoay theo giấy, theo tọa độ gốc trên bên trái.
    var overlay: ((CGContext) -> Void)?

    private var paper: CGRect {
        CGRect(x: left, y: top, width: Double(width) - left - right, height: Double(height) - top - bottom)
    }

    private var pivot: CGPoint { CGPoint(x: paper.midX, y: paper.midY) }

    /// Bốn góc giấy thật theo thứ tự trên trái, trên phải, dưới phải, dưới trái.
    var corners: [CGPoint] {
        let angle = tilt * .pi / 180
        func turn(_ p: CGPoint) -> CGPoint {
            let x = Double(p.x - pivot.x), y = Double(p.y - pivot.y)
            return CGPoint(x: Double(pivot.x) + x * cos(angle) - y * sin(angle),
                           y: Double(pivot.y) + x * sin(angle) + y * cos(angle))
        }
        return [CGPoint(x: paper.minX, y: paper.minY), CGPoint(x: paper.maxX, y: paper.minY),
                CGPoint(x: paper.maxX, y: paper.maxY), CGPoint(x: paper.minX, y: paper.maxY)].map(turn)
    }

    func render() -> CGImage {
        let ctx = CGContext(data: nil, width: width, height: height, bitsPerComponent: 8, bytesPerRow: width * 4,
                            space: CGColorSpace(name: CGColorSpace.sRGB)!, bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue)!
        ctx.translateBy(x: 0, y: CGFloat(height))
        ctx.scaleBy(x: 1, y: -1)
        func fill(_ rect: CGRect, _ color: [CGFloat]) {
            ctx.setFillColor(red: color[0], green: color[1], blue: color[2], alpha: 1)
            ctx.fill(rect)
        }
        fill(CGRect(x: 0, y: 0, width: width, height: height), backdrop)

        ctx.saveGState()
        ctx.translateBy(x: pivot.x, y: pivot.y)
        ctx.rotate(by: tilt * .pi / 180)
        ctx.translateBy(x: -pivot.x, y: -pivot.y)
        let page = paper
        fill(CGRect(x: page.minX, y: page.minY, width: page.width / 2, height: page.height), leftPage)
        fill(CGRect(x: page.midX, y: page.minY, width: page.width / 2, height: page.height), rightPage)

        var random = SeededNoise(seed: 11)
        let inner = page.insetBy(dx: frameInset + 40, dy: frameInset + 40)
        for row in stride(from: inner.minY, to: inner.maxY, by: max(inner.height / 24, 8)) {
            for column in stride(from: inner.minX, to: inner.maxX, by: max(inner.width / 6, 8)) {
                let ink = 0.1 + random.next() * 0.3
                fill(CGRect(x: column, y: row, width: inner.width / 8 * (0.5 + random.next() * 0.5), height: 8),
                     [ink, ink, ink + 0.05])
            }
        }
        ctx.setStrokeColor(red: frameColor[0], green: frameColor[1], blue: frameColor[2], alpha: 1)
        ctx.setLineWidth(frameThickness)
        ctx.stroke(page.insetBy(dx: frameInset + frameThickness / 2, dy: frameInset + frameThickness / 2))
        if foldWidth > 0 {
            fill(CGRect(x: page.midX - foldWidth / 2, y: page.minY, width: foldWidth, height: page.height), foldColor)
        }
        for (index, color) in Pixels.marks.enumerated() {
            let x = index % 3 == 0 ? page.minX + 20 : page.maxX - 38
            let y = index < 2 ? page.minY + 20 : page.maxY - 38
            fill(CGRect(x: x, y: y, width: 18, height: 18), color.rgb)
        }
        ctx.restoreGState()

        overlay?(ctx)
        return ctx.makeImage()!
    }

    /// So biên tìm được với biên giấy thật đã bị khung ảnh cắt, đo bằng pixel tại nhiều điểm dọc mỗi cạnh.
    func expectEdges(of quad: CropQuad, within limit: Double = 2, sourceLocation: SourceLocation = #_sourceLocation) {
        let w = Double(width), h = Double(height)
        func pixel(_ p: CGPoint) -> CGPoint { CGPoint(x: Double(p.x) * w, y: (1 - Double(p.y)) * h) }
        func lerp(_ a: CGPoint, _ b: CGPoint, _ t: Double) -> CGPoint {
            CGPoint(x: Double(a.x) + (Double(b.x) - Double(a.x)) * t, y: Double(a.y) + (Double(b.y) - Double(a.y)) * t)
        }
        func xOnLine(_ a: CGPoint, _ b: CGPoint, atY y: Double) -> Double {
            Double(a.x) + (Double(b.x) - Double(a.x)) * (y - Double(a.y)) / (Double(b.y) - Double(a.y))
        }
        func yOnLine(_ a: CGPoint, _ b: CGPoint, atX x: Double) -> Double {
            Double(a.y) + (Double(b.y) - Double(a.y)) * (x - Double(a.x)) / (Double(b.x) - Double(a.x))
        }
        let truth = corners
        let topLeft = pixel(quad.topLeft), topRight = pixel(quad.topRight)
        let bottomRight = pixel(quad.bottomRight), bottomLeft = pixel(quad.bottomLeft)
        for t in stride(from: 0.06, through: 0.94, by: 0.08) {
            let onLeft = lerp(topLeft, bottomLeft, t), onRight = lerp(topRight, bottomRight, t)
            let onTop = lerp(topLeft, topRight, t), onBottom = lerp(bottomLeft, bottomRight, t)
            let misses = [
                ("trái", abs(Double(onLeft.x) - min(max(xOnLine(truth[0], truth[3], atY: Double(onLeft.y)), 0), w))),
                ("phải", abs(Double(onRight.x) - min(max(xOnLine(truth[1], truth[2], atY: Double(onRight.y)), 0), w))),
                ("trên", abs(Double(onTop.y) - min(max(yOnLine(truth[0], truth[1], atX: Double(onTop.x)), 0), h))),
                ("dưới", abs(Double(onBottom.y) - min(max(yOnLine(truth[3], truth[2], atX: Double(onBottom.x)), 0), h))),
            ]
            for (name, miss) in misses {
                #expect(miss <= limit, "Cạnh \(name) lệch \(miss) px tại \(t)", sourceLocation: sourceLocation)
            }
        }
    }
}

private struct Pixels {
    static let marks: [(name: String, rgb: [CGFloat])] = [
        ("trên trái", [0.9, 0.1, 0.1]), ("trên phải", [0.1, 0.75, 0.15]),
        ("dưới phải", [0.1, 0.2, 0.9]), ("dưới trái", [0.9, 0.75, 0.05]),
    ]

    let width: Int
    let height: Int
    let rgba: [UInt8]

    init(_ image: CGImage) throws {
        width = image.width
        height = image.height
        var buffer = [UInt8](repeating: 0, count: width * height * 4)
        let w = width, h = height
        try buffer.withUnsafeMutableBytes { bytes in
            let ctx = try #require(CGContext(data: bytes.baseAddress, width: w, height: h, bitsPerComponent: 8, bytesPerRow: w * 4,
                space: CGColorSpace(name: CGColorSpace.sRGB)!, bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue))
            ctx.draw(image, in: CGRect(x: 0, y: 0, width: w, height: h))
        }
        rgba = buffer
    }

    /// Màu đánh dấu phần bị che, không có trong ảnh giả.
    private static let maskColor: [CGFloat] = [1, 0, 1]

    func isMask(_ x: Int, _ y: Int) -> Bool {
        let i = (y * width + x) * 4
        return rgba[i] == 255 && rgba[i + 1] == 0 && rgba[i + 2] == 255
    }

    /// Tô phần ngoài đa giác. Đa giác theo tọa độ 0...1 gốc dưới bên trái, tô không khử răng cưa để đếm được từng pixel.
    static func masked(_ image: CGImage, outside polygon: [CGPoint], fill: [CGFloat] = maskColor) throws -> CGImage {
        let w = image.width, h = image.height
        let ctx = try #require(CGContext(data: nil, width: w, height: h, bitsPerComponent: 8, bytesPerRow: w * 4,
            space: CGColorSpace(name: CGColorSpace.sRGB)!, bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue))
        ctx.draw(image, in: CGRect(x: 0, y: 0, width: w, height: h))
        ctx.setShouldAntialias(false)
        ctx.setFillColor(red: fill[0], green: fill[1], blue: fill[2], alpha: 1)
        ctx.addRect(CGRect(x: 0, y: 0, width: w, height: h))
        ctx.addLines(between: polygon.map { CGPoint(x: $0.x * CGFloat(w), y: $0.y * CGFloat(h)) })
        ctx.closePath()
        ctx.fillPath(using: .evenOdd)
        return try #require(ctx.makeImage())
    }

    func brightest(_ x: Int, _ y: Int) -> UInt8 {
        let i = (y * width + x) * 4
        return max(rgba[i], rgba[i + 1], rgba[i + 2])
    }

    /// Phần pixel tối trên vòng cách mép 1 pixel, bỏ đoạn nếp gấp vì nếp gấp được phép chạm mép.
    /// Vòng ngoài cùng do `DocumentCrop.apply` tạo: ảnh sáng phẳng cũng ra hàng trên tối, nên không phản ánh tứ giác.
    func darkRimShare(below limit: UInt8 = 72) -> Double {
        let fold = (width / 2 - 12)...(width / 2 + 12)
        var dark = 0, total = 0
        func count(_ x: Int, _ y: Int) {
            total += 1
            if brightest(x, y) < limit { dark += 1 }
        }
        for x in 1..<(width - 1) where !fold.contains(x) {
            count(x, 1)
            count(x, height - 2)
        }
        for y in 1..<(height - 1) {
            count(1, y)
            count(width - 2, y)
        }
        return Double(dark) / Double(total)
    }

    /// Mỗi dấu chỉ được tìm ở đúng góc của nó.
    func markCounts() -> [(String, Int)] {
        Self.marks.enumerated().map { index, mark in
            let xs = index % 3 == 0 ? 0..<90 : (width - 90)..<width
            let ys = index < 2 ? 0..<90 : (height - 90)..<height
            var count = 0
            for y in ys {
                for x in xs {
                    let i = (y * width + x) * 4
                    let close = (0..<3).allSatisfy { abs(Int(rgba[i + $0]) - Int(mark.rgb[$0] * 255)) < 50 }
                    if close { count += 1 }
                }
            }
            return (mark.name, count)
        }
    }
}

/// Dãy số cố định để ảnh giả giống hệt nhau giữa các lần chạy.
private struct SeededNoise {
    private var state: UInt32

    init(seed: UInt32) { state = seed }

    mutating func next() -> CGFloat {
        state = state &* 1_664_525 &+ 1_013_904_223
        return CGFloat(state >> 8) / CGFloat(1 << 24)
    }
}
