import CoreGraphics
import CoreImage
import Foundation
import Testing
@testable import SmartDocCore

/// Máy ảnh lỗ kim giả: điểm ảnh vuông, tâm quang học ở giữa khung. Tờ giấy xoay `turn` trong mặt phẳng của nó, rồi máy
/// ngửa `pitch` và lệch `yaw` (độ). Tọa độ ảnh có gốc dưới trái như `CropQuad`.
struct PinholeView {
    var width: CGFloat = 1920
    var height: CGFloat = 1440
    var focal: Double = 1400
    var pitch: Double = 0
    var yaw: Double = 0
    var turn: Double = 0
    /// Khoảng cách tới tâm tờ giấy và độ dời tâm tờ giấy trên mặt giấy, cùng đơn vị với khổ giấy.
    var distance: Double = 300
    var shift = CGPoint.zero

    func pixel(_ x: Double, _ y: Double) -> CGPoint {
        let (p, w, t) = (pitch * .pi / 180, yaw * .pi / 180, turn * .pi / 180)
        let sx = (x + Double(shift.x)) * cos(t) - (y + Double(shift.y)) * sin(t), sy = (x + Double(shift.x)) * sin(t) + (y + Double(shift.y)) * cos(t)
        // Ngửa quanh trục ngang, rồi lệch quanh trục đứng.
        let (px, py, pz) = (sx, sy * cos(p), sy * sin(p))
        let (cx, cy, cz) = (px * cos(w) + pz * sin(w), py, -px * sin(w) + pz * cos(w) + distance)
        return CGPoint(x: width / 2 + CGFloat(focal * cx / cz), y: height / 2 + CGFloat(focal * cy / cz))
    }

    /// Bốn góc trên trái, trên phải, dưới phải, dưới trái của tờ giấy `w` × `h`, tính bằng pixel.
    func corners(_ w: Double, _ h: Double) -> [CGPoint] {
        [pixel(-w / 2, h / 2), pixel(w / 2, h / 2), pixel(w / 2, -h / 2), pixel(-w / 2, -h / 2)]
    }

    func quad(_ w: Double, _ h: Double) -> CropQuad {
        let c = corners(w, h).map { CGPoint(x: $0.x / width, y: $0.y / height) }
        return CropQuad(topLeft: c[0], topRight: c[1], bottomRight: c[2], bottomLeft: c[3])
    }

    var principal: CGPoint { CGPoint(x: width / 2, y: height / 2) }

    /// Cạnh dài nhất của tờ giấy đo trên ảnh, pixel.
    func longestEdge(_ w: Double, _ h: Double) -> CGFloat {
        let c = corners(w, h)
        var longest: CGFloat = 0
        for i in 0..<4 {
            let a = c[i], b = c[(i + 1) % 4]
            longest = max(longest, hypot(a.x - b.x, a.y - b.y))
        }
        return longest
    }
}

@Suite struct RectifiedSizeTests {
    private static let a4 = 297.0 / 210.0

    /// Máy nghiêng theo cả hai trục, hoặc nghiêng một trục với giấy đặt xoay: cả hai cặp cạnh đều chụm, tỷ lệ thật giải ra
    /// gần như chính xác dù chiều dài cạnh đo trên ảnh lệch tới mười mấy phần trăm.
    @Test(arguments: [(10.0, 10.0, 5.0), (20, 20, 10), (-15, 25, 0), (25, -10, 30), (20, 0, 15), (35, 20, -8), (-30, -25, 50)])
    func recoversTheTrueAspectOfATiltedSheet(pitch: Double, yaw: Double, turn: Double) throws {
        for (w, h) in [(297.0, 210.0), (210.0, 297.0), (85.6, 53.98)] {
            let view = PinholeView(pitch: pitch, yaw: yaw, turn: turn, distance: 1.6 * max(w, h), shift: CGPoint(x: 0.05 * w, y: -0.04 * h))
            let solved = RectifiedSize.aspect(corners: view.corners(w, h), principal: view.principal, longEdge: 1920)
            let aspect = try #require(solved, "nghiêng \(pitch), \(yaw), xoay \(turn), giấy \(w)×\(h)")
            #expect(abs(Double(aspect) / (w / h) - 1) < 0.002, "nghiêng \(pitch), \(yaw), xoay \(turn): \(aspect) so với \(w / h)")
            let size = RectifiedSize.size(of: view.quad(w, h), width: view.width, height: view.height)
            #expect(abs(Double(size.width / size.height) / (w / h) - 1) < 0.002)
            // Không chiều nào dài hơn cạnh dài nhất đo được trên ảnh.
            #expect(max(size.width, size.height) <= view.longestEdge(w, h) + 0.01)
        }
    }

    /// Góc dò được lệch chừng một pixel: tỷ lệ vẫn trong 2 %.
    @Test func staysWithinTwoPercentWhenCornersAreOffByAPixel() throws {
        var random = SeededGenerator(seed: 21)
        for (pitch, yaw, turn) in [(20.0, 20.0, 10.0), (25, -10, 30), (-15, 25, 0), (35, 20, -8)] {
            let view = PinholeView(pitch: pitch, yaw: yaw, turn: turn, distance: 480)
            for _ in 0..<40 {
                let noisy = view.corners(297, 210).map {
                    CGPoint(x: $0.x + CGFloat.random(in: -1...1, using: &random), y: $0.y + CGFloat.random(in: -1...1, using: &random))
                }
                guard let aspect = RectifiedSize.aspect(corners: noisy, principal: view.principal, longEdge: 1920) else { continue }
                #expect(abs(Double(aspect) / Self.a4 - 1) < 0.02, "nghiêng \(pitch), \(yaw), xoay \(turn): \(aspect)")
            }
        }
    }

    private static func measuredRatio(_ corners: [CGPoint]) -> CGFloat {
        func length(_ a: Int, _ b: Int) -> CGFloat { hypot(corners[a].x - corners[b].x, corners[a].y - corners[b].y) }
        return (length(0, 1) + length(3, 2)) / (length(0, 3) + length(1, 2))
    }

    /// Nhìn thẳng góc, hay giấy chỉ xoay trong mặt phẳng ảnh: không cặp cạnh nào chụm, tiêu cự không xác định. Phép giải phải
    /// từ chối thay vì trả số nhiễu, và khổ trang lấy đúng theo cạnh đo.
    @Test(arguments: [(0.0, 0.0, 0.0), (0, 0, 17), (0, 0, -40)])
    func frontalViewKeepsTheMeasuredRatio(pitch: Double, yaw: Double, turn: Double) {
        let view = PinholeView(pitch: pitch, yaw: yaw, turn: turn, distance: 480)
        let corners = view.corners(297, 210)
        #expect(RectifiedSize.aspect(corners: corners, principal: view.principal, longEdge: 1920) == nil, "nghiêng \(pitch), \(yaw), xoay \(turn)")
        let size = RectifiedSize.size(of: view.quad(297, 210), width: view.width, height: view.height)
        #expect(abs(size.width - hypot(corners[0].x - corners[1].x, corners[0].y - corners[1].y)) < 0.01)
        #expect(abs(size.width / size.height - Self.measuredRatio(corners)) < 0.001)
    }

    /// Máy chỉ nghiêng quanh một trục song song cạnh giấy, hoặc nghiêng rất ít: chỉ một cặp cạnh chụm nên tiêu cự không giải
    /// được. Khổ trang khi đó tính với tiêu cự điển hình (0,75 cạnh dài khung): máy có tiêu cự cỡ đó thì ra gần đúng tỷ lệ
    /// thật (trong 1–2 %) dù cạnh đo lệch 5–9 %; nghiêng rất ít thì kết quả vẫn sát tỷ lệ thật.
    @Test(arguments: [(2.0, 0.0), (0, 3), (1, 1), (20, 0), (0, -25)])
    func oneAxisTiltIsCorrectedWithTheTypicalFocalLength(pitch: Double, yaw: Double) {
        let view = PinholeView(pitch: pitch, yaw: yaw, distance: 480)
        let corners = view.corners(297, 210)
        #expect(RectifiedSize.aspect(corners: corners, principal: view.principal, longEdge: 1920) == nil, "nghiêng \(pitch), \(yaw)")
        let size = RectifiedSize.size(of: view.quad(297, 210), width: view.width, height: view.height)
        let error = abs(Double(size.width / size.height) / Self.a4 - 1), raw = abs(Double(Self.measuredRatio(corners)) / Self.a4 - 1)
        // Ca nghiêng 25° cần sửa hơn mức chặn 8 % nên còn lệch chừng 1,6 %.
        #expect(error < (max(abs(pitch), abs(yaw)) > 20 ? 0.02 : 0.01), "nghiêng \(pitch), \(yaw): lệch \(error), cạnh đo lệch \(raw)")
        if max(abs(pitch), abs(yaw)) >= 20 { #expect(raw > 0.05, "ca này phải là ca cạnh đo sai rõ: \(raw)") }
        #expect(max(size.width, size.height) <= view.longestEdge(297, 210) + 0.01)
    }

    /// Tiêu cự thật lệch xa mức điển hình (ống kính siêu rộng, ống tele): mức sửa bị chặn ở 8 % quanh tỷ lệ đo, nên ống siêu
    /// rộng không bị sửa quá tay, còn ống dài hơn thì vẫn tốt hơn cạnh đo.
    @Test(arguments: [(20.0, 0.0), (0, -25), (30, 0)])
    func typicalFocalLengthNeverMovesTheRatioFarFromTheMeasuredOne(pitch: Double, yaw: Double) {
        for focal in [700.0, 900, 2400, 3600] {
            let view = PinholeView(focal: focal, pitch: pitch, yaw: yaw, distance: 480 * focal / 1400)
            let corners = view.corners(297, 210)
            let size = RectifiedSize.size(of: view.quad(297, 210), width: view.width, height: view.height)
            let ratio = size.width / size.height, measured = Self.measuredRatio(corners)
            #expect(ratio <= measured * 1.0801 && ratio * 1.0801 >= measured, "tiêu cự \(focal), nghiêng \(pitch), \(yaw): \(ratio) so với cạnh đo \(measured)")
            if focal > 1440 {
                #expect(abs(Double(ratio) / Self.a4 - 1) < abs(Double(measured) / Self.a4 - 1), "tiêu cự \(focal), nghiêng \(pitch), \(yaw)")
            }
        }
    }

    /// Nhìn thẳng thì khổ trang đúng bằng cạnh đo, như Core Image vẫn cho: ảnh cắt không bị lấy mẫu lại.
    @Test func frontalRectangleKeepsItsMeasuredSize() {
        let quad = CropQuad(topLeft: CGPoint(x: 0.1, y: 0.8), topRight: CGPoint(x: 0.85, y: 0.8),
                            bottomRight: CGPoint(x: 0.85, y: 0.2), bottomLeft: CGPoint(x: 0.1, y: 0.2))
        let size = RectifiedSize.size(of: quad, width: 2000, height: 1500)
        #expect(abs(size.width - 1500) < 0.001 && abs(size.height - 900) < 0.001)
    }

    /// Tứ giác đo trên vùng zoom lệch tâm: tâm quang học vẫn là tâm khung máy đầy đủ. Lấy nhầm tâm vùng zoom thì tỷ lệ sai.
    @Test func principalPointIsTheCentreOfTheFullFrameNotOfTheZoomRegion() throws {
        let view = PinholeView(pitch: 20, yaw: 18, turn: 10, distance: 900, shift: CGPoint(x: 170, y: 110))
        let corners = view.corners(297, 210)
        let region = CGRect(x: 960, y: 620, width: 960, height: 720)
        #expect(corners.allSatisfy(region.contains), "tờ giấy phải nằm trong vùng zoom: \(corners)")
        let local = corners.map { CGPoint(x: ($0.x - region.minX) / region.width, y: ($0.y - region.minY) / region.height) }
        let quad = CropQuad(topLeft: local[0], topRight: local[1], bottomRight: local[2], bottomLeft: local[3])
        let principal = CGPoint(x: (view.width / 2 - region.minX) / region.width, y: (view.height / 2 - region.minY) / region.height)
        let right = RectifiedSize.size(of: quad, width: region.width, height: region.height, principal: principal)
        #expect(abs(Double(right.width / right.height) / Self.a4 - 1) < 0.002)
        let wrong = RectifiedSize.size(of: quad, width: region.width, height: region.height)
        #expect(abs(Double(wrong.width / wrong.height) / Self.a4 - 1) > 0.03, "tâm vùng zoom cho \(wrong.width / wrong.height)")
    }

    /// Nguồn có điểm ảnh giãn ngang 4 %: tỷ lệ tính trên điểm ảnh đã đưa về vuông, chiều lớn hơn giữ đủ số pixel đã đo.
    @Test func stretchedPixelsAreSquaredBeforeMeasuring() throws {
        let stretch: CGFloat = 1.04
        for (pitch, yaw, turn) in [(0.0, 0.0, 0.0), (20, 20, 10)] {
            let view = PinholeView(pitch: pitch, yaw: yaw, turn: turn, distance: 480)
            // Ảnh đúng bị kéo ngang quanh tâm khung.
            let c = view.corners(297, 210).map { CGPoint(x: (view.width / 2 + ($0.x - view.width / 2) * stretch) / view.width, y: $0.y / view.height) }
            let quad = CropQuad(topLeft: c[0], topRight: c[1], bottomRight: c[2], bottomLeft: c[3])
            let size = RectifiedSize.size(of: quad, width: view.width, height: view.height, pixelAspect: stretch)
            #expect(abs(Double(size.width / size.height) / Self.a4 - 1) < 0.002, "nghiêng \(pitch), \(yaw)")
            let across = max(hypot((c[0].x - c[1].x) * view.width, (c[0].y - c[1].y) * view.height),
                             hypot((c[3].x - c[2].x) * view.width, (c[3].y - c[2].y) * view.height))
            #expect(abs(size.width - across) < 0.01, "chiều rộng phải giữ số pixel đã đo")
        }
        // Giấy dọc trong khung: chiều cao là chiều lớn hơn và không bị giãn, chiều rộng thu lại.
        let tall = PinholeView(distance: 480)
        let c = tall.corners(210, 297).map { CGPoint(x: (tall.width / 2 + ($0.x - tall.width / 2) * stretch) / tall.width, y: $0.y / tall.height) }
        let quad = CropQuad(topLeft: c[0], topRight: c[1], bottomRight: c[2], bottomLeft: c[3])
        let size = RectifiedSize.size(of: quad, width: tall.width, height: tall.height, pixelAspect: stretch)
        #expect(abs(Double(size.height / size.width) / Self.a4 - 1) < 0.002)
        #expect(abs(size.height - (c[0].y - c[3].y) * tall.height) < 0.01)
    }
}

@Suite struct RectifiedCropTests {
    private static let a4 = 297.0 / 210.0

    /// Tờ A4 có viền đỏ sát mép và vài dòng chữ in, chiếu theo phối cảnh của `view` lên bàn tối. `stretch` kéo ngang cả
    /// khung quanh tâm, như nguồn có điểm ảnh không vuông.
    static func scene(_ view: PinholeView, text: Bool = true, stretch: CGFloat = 1) -> CGImage {
        // Tờ giấy phẳng, 5 pixel mỗi milimét.
        let flat = CGContext(data: nil, width: 1485, height: 1050, bitsPerComponent: 8, bytesPerRow: 0,
                             space: CGColorSpace(name: CGColorSpace.sRGB)!, bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue)!
        flat.setFillColor(red: 0.94, green: 0.94, blue: 0.92, alpha: 1)
        flat.fill(CGRect(x: 0, y: 0, width: 1485, height: 1050))
        flat.setStrokeColor(red: 0.85, green: 0.05, blue: 0.05, alpha: 1)
        flat.setLineWidth(14)
        flat.stroke(CGRect(x: 30, y: 30, width: 1425, height: 990))
        let lines = ["DON DANG KY MAU THU", "Kinh gui Uy ban nhan dan xa Kiem Thu", "Ho va ten nguoi dung thu NGUYEN VAN A",
                     "Dia chi thuong tru so 1 duong Thu Nghiem", "Tong so thua dat 4"]
        for (index, line) in (text ? lines : []).enumerated() {
            ClothDesk.write(line, at: CGPoint(x: 130, y: 850 - 160 * CGFloat(index)), size: 54, on: flat)
        }
        func corner(_ p: CGPoint) -> CIVector { CIVector(x: p.x, y: p.y) }
        let corners = view.corners(297, 210).map { CGPoint(x: view.width / 2 + ($0.x - view.width / 2) * stretch, y: $0.y) }
        let warp = CIFilter(name: "CIPerspectiveTransform")!
        warp.setValue(CIImage(cgImage: flat.makeImage()!), forKey: kCIInputImageKey)
        warp.setValue(corner(corners[0]), forKey: "inputTopLeft")
        warp.setValue(corner(corners[1]), forKey: "inputTopRight")
        warp.setValue(corner(corners[2]), forKey: "inputBottomRight")
        warp.setValue(corner(corners[3]), forKey: "inputBottomLeft")
        let frame = CGRect(x: 0, y: 0, width: view.width, height: view.height)
        let desk = CIImage(color: CIColor(red: 0.12, green: 0.13, blue: 0.18)).cropped(to: frame)
        return CIContext().createCGImage(warp.outputImage!.composited(over: desk), from: frame)!
    }

    /// Core Image tự chọn khổ theo độ chụm của cạnh nên trang ra sai tỷ lệ; khổ mới theo tỷ lệ thật của tờ A4.
    @Test(arguments: [(20.0, 20.0, 10.0), (25, -10, 30), (-15, 25, 0)])
    func rectifiedPageHasTheTrueProportions(pitch: Double, yaw: Double, turn: Double) throws {
        let view = PinholeView(pitch: pitch, yaw: yaw, turn: turn, distance: 480)
        let cut = try #require(DocumentCrop.apply(view.quad(297, 210), to: Self.scene(view)))
        #expect(abs(Double(cut.width) / Double(cut.height) / Self.a4 - 1) < 0.005, "nghiêng \(pitch), \(yaw), xoay \(turn): \(cut.width)×\(cut.height)")
        #expect(CGFloat(max(cut.width, cut.height)) <= view.longestEdge(297, 210) + 1, "không phóng quá cạnh dài nhất đo được")
        // Trang vẫn là cả tờ giấy: viền đỏ sát mép còn đủ bốn phía.
        #expect(try FakeDesk.redBorderSides(FakeDesk.jpeg(cut)) == 4)
    }

    /// Cả đường đi từ ảnh chụp: bộ dò tự tìm tờ giấy đặt chếch, trang ra đúng tỷ lệ A4 trong sai số dò mép.
    @Test func capturedTiltedSheetComesOutInA4Proportions() throws {
        let view = PinholeView(pitch: 22, yaw: 18, turn: 8, distance: 480)
        let page = try ScanImport.payload(fromImage: FakeDesk.jpeg(Self.scene(view)))
        #expect(page.crop == .cropped)
        #expect(abs(Double(page.width) / Double(page.height) / Self.a4 - 1) < 0.03, "\(page.width)×\(page.height)")
    }

    /// Nguồn ảnh bị giãn ngang 4 %: nơi gọi báo `pixelAspect` thì trang ra đúng tỷ lệ A4, không báo thì trang rộng hơn
    /// thật đúng chừng đó. Máy xoay 90° thì chiều giãn nằm dọc trên ảnh đã xoay.
    @Test(arguments: [0, 90])
    func stretchedSourceComesOutInA4ProportionsWhenTheCallerSaysSo(rotation: Int) throws {
        let view = PinholeView(pitch: 4, yaw: -3, turn: 2, distance: 480)
        let stretch: CGFloat = 1.04
        let stretched = Self.scene(view, stretch: stretch)
        let sensor = try #require(ImageTools.rotated(stretched, degrees: 360 - rotation))
        let data = try FakeDesk.jpeg(sensor)
        // Khung đã kéo ngang trước khi máy xoay: với ảnh cảm biến đã xoay 90° thì chiều giãn là chiều dọc của nó.
        let aspect = rotation == 90 ? 1 / stretch : stretch
        let told = try ScanImport.payload(fromImage: data, rotation: rotation, pixelAspect: aspect)
        #expect(told.crop == .cropped)
        #expect(abs(Double(max(told.width, told.height)) / Double(min(told.width, told.height)) / Self.a4 - 1) < 0.015, "xoay \(rotation): \(told.width)×\(told.height)")
        let untold = try ScanImport.payload(fromImage: data, rotation: rotation)
        #expect(Double(max(untold.width, untold.height)) / Double(min(untold.width, untold.height)) / Self.a4 - 1 > 0.025, "xoay \(rotation): \(untold.width)×\(untold.height)")
    }

    /// Chụp có zoom lệch tâm: `ScanImport` phải báo tâm khung đầy đủ cho phép giải, không phải tâm vùng zoom.
    @Test func zoomedOffCentreCaptureStillComesOutInA4Proportions() throws {
        let view = PinholeView(pitch: 20, yaw: 18, turn: 10, distance: 900, shift: CGPoint(x: 150, y: 95))
        let centre = CGPoint(x: 0.7, y: 0.32)
        let page = try ScanImport.payload(fromImage: FakeDesk.jpeg(Self.scene(view)), zoom: 2, center: centre)
        #expect(page.crop == .cropped)
        #expect(abs(Double(page.width) / Double(page.height) / Self.a4 - 1) < 0.03, "\(page.width)×\(page.height)")
    }

    /// Máy xoay 90/180/270° và app xoay ảnh lại trước khi cắt: tâm quang học phải xoay theo vùng zoom. Ảnh sau khi xoay
    /// giống hệt ca không xoay nên trang phải ra cùng tỷ lệ; quên xoay tâm thì lệch hàng chục phần trăm.
    @Test(arguments: [90, 180, 270])
    func opticalCentreFollowsTheRotationAppliedBeforeCropping(rotation: Int) throws {
        let view = PinholeView(pitch: 20, yaw: 18, turn: 10, distance: 900, shift: CGPoint(x: 150, y: 95))
        let sensor = try #require(ImageTools.rotated(Self.scene(view), degrees: 360 - rotation))
        let centre = DeskZoom.rotated(CGPoint(x: 0.7, y: 0.32), clockwise: 360 - rotation)
        let page = try ScanImport.payload(fromImage: FakeDesk.jpeg(sensor), rotation: rotation, zoom: 2, center: centre)
        #expect(page.crop == .cropped)
        #expect(abs(Double(page.width) / Double(page.height) / Self.a4 - 1) < 0.03, "xoay \(rotation): \(page.width)×\(page.height)")
    }
}
