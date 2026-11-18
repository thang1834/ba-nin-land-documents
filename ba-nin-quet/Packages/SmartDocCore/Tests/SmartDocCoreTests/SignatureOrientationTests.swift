import CoreGraphics
import Foundation
import ImageIO
import Testing
@testable import SmartDocCore

/// Chữ ký ký trên điện thoại cầm ngang hay dọc: theo thứ tự nét biết hướng viết, quay về đúng chiều giấy.
@Suite struct SignatureOrientationTests {
    // MARK: Chữ ký giả (toạ độ y hướng xuống, trong khung của người ký)

    private static func line(_ a: CGPoint, _ b: CGPoint, steps: Int = 12) -> [CGPoint] {
        (0...steps).map { i in
            let t = Double(i) / Double(steps)
            return CGPoint(x: a.x + (b.x - a.x) * t, y: a.y + (b.y - a.y) * t)
        }
    }

    /// Chữ hoa cao ở đầu, sáu vòng chữ thường đi sang phải, một dấu chấm, và (nếu có) gạch dưới kéo ngược từ phải sang trái.
    /// Rộng chừng 270, cao chừng 100.
    private static func signature(underline: Bool = true, width loops: Int = 6, top: Double = 0) -> [[CGPoint]] {
        var main = line(CGPoint(x: 0, y: top + 80), CGPoint(x: 10, y: top)) + line(CGPoint(x: 10, y: top), CGPoint(x: 20, y: top + 80))
        for i in 0..<loops {
            let cx = 40 + Double(i) * 35
            for k in 0...16 {
                let a = Double.pi / 2 + 2 * Double.pi * Double(k) / 16
                main.append(CGPoint(x: cx + 14 * cos(a) + Double(k) * 1.2, y: top + 62 + 16 * sin(a)))
            }
        }
        var strokes = [main, [CGPoint(x: 120, y: top + 30)]]
        if underline {
            strokes.append(line(CGPoint(x: Double(loops) * 35 + 50, y: top + 92), CGPoint(x: 0, y: top + 100), steps: 30))
        }
        return strokes
    }

    /// Người ký xoay máy mà khung đứng yên: chữ ký trong khung bị quay ngược chiều kim đồng hồ `turns` lần, nên cần quay
    /// thuận `turns` lần để về đúng.
    private static func rotatedBack(_ strokes: [[CGPoint]], turns: Int) -> [[CGPoint]] {
        strokes.map { stroke in
            stroke.map { p in
                var q = p
                for _ in 0..<turns { q = CGPoint(x: q.y, y: -q.x) }
                return q
            }
        }
    }

    private static func json(_ strokes: [[CGPoint]], w: Double = 400, h: Double = 400) -> Data {
        // Dời vào giữa khung: toạ độ sau khi quay có thể âm.
        let all = strokes.joined()
        let minX = all.map(\.x).min() ?? 0, minY = all.map(\.y).min() ?? 0
        let s = strokes.map { stroke in stroke.flatMap { [$0.x - minX + 40, $0.y - minY + 40] } }
        return try! JSONSerialization.data(withJSONObject: ["w": w, "h": h, "s": s])
    }

    // MARK: Đoán hướng

    @Test(arguments: [true, false])
    func eachOfTheFourWaysToHoldThePhoneComesBackUpright(underline: Bool) {
        let upright = Self.signature(underline: underline)
        for turns in 0..<4 {
            let found = SignatureOrientation.quarterTurns(strokes: Self.rotatedBack(upright, turns: turns))
            #expect(found == turns, "cầm máy lệch \(turns) lần 90°, gạch dưới \(underline): đoán \(found)")
        }
    }

    @Test func aNameWrittenUnderTheSignatureIsNotTurned() {
        // Ký một dòng rồi viết tên dòng dưới, hai dòng hẹp xếp chồng: hộp bao cao hơn rộng, điểm đặt bút trôi chéo xuống.
        let twoLines = Self.signature(underline: false, width: 3) + Self.signature(underline: false, width: 3, top: 110)
        #expect(SignatureOrientation.quarterTurns(strokes: twoLines) == 0)
        // Cùng chữ ký ấy nằm ngang trong khung (máy cầm ngang): hướng trôi chéo, không đủ chắc để quay.
        #expect(SignatureOrientation.quarterTurns(strokes: Self.rotatedBack(twoLines, turns: 2)) == 0)
    }

    @Test func tooLittleInkOrNoDriftStaysAsItIs() {
        #expect(SignatureOrientation.quarterTurns(strokes: []) == 0)
        #expect(SignatureOrientation.quarterTurns(strokes: [[CGPoint(x: 5, y: 5)]]) == 0)
        #expect(SignatureOrientation.quarterTurns(strokes: [[CGPoint(x: 5, y: 5), CGPoint(x: 5, y: 5)]]) == 0)
        // Một vòng tròn khép kín: không trôi về hướng nào.
        let circle = (0...64).map { k -> CGPoint in
            let a = 2 * Double.pi * Double(k) / 64
            return CGPoint(x: 100 + 60 * cos(a), y: 100 + 60 * sin(a))
        }
        #expect(SignatureOrientation.quarterTurns(strokes: [circle]) == 0)
        // Chỉ một chữ hoa cao (hẹp hơn bề cao): nằm ngang trong khung nhưng không dài theo hướng viết, không quay.
        let capital = Self.line(CGPoint(x: 0, y: 80), CGPoint(x: 10, y: 0)) + Self.line(CGPoint(x: 10, y: 0), CGPoint(x: 20, y: 80))
        let stubby = Self.rotatedBack([capital], turns: 1)
        #expect(SignatureOrientation.quarterTurns(strokes: stubby) == 0)
    }

    @Test func aSlowUnderlineDoesNotTipTheBalance() {
        // Gạch dưới kéo ngược rất chậm (ngón tay đi chậm nên có rất nhiều điểm sát nhau): lấy mẫu theo quãng đường nên nó
        // không lấn phần chữ đi sang phải.
        var strokes = Self.signature()
        strokes[2] = Self.line(CGPoint(x: 260, y: 92), CGPoint(x: 0, y: 100), steps: 900)
        for turns in [0, 3] {
            #expect(SignatureOrientation.quarterTurns(strokes: Self.rotatedBack(strokes, turns: turns)) == turns)
        }
    }

    @Test func theSignatureFromTheSimulatorWithItsUnderlineFarBelow() {
        // Đúng các điểm đã ký thử trên máy ảo iPhone (máy dọc, chữ đi từ dưới lên): vòng chữ thưa điểm, gạch dưới cách xa và
        // kéo ngược. Cách lấy trung bình cũ lệch trục 21° vì gạch dưới, không quay.
        func screen(_ x: Double, _ y: Double) -> CGPoint { CGPoint(x: 150 + y * 1.4, y: 760 - x * 1.5) }
        let down: [CGPoint] = (0...12).map { (i: Int) -> CGPoint in
            let t = Double(i) / 12
            return screen(10 * t, 80 - 80 * t)
        }
        let up: [CGPoint] = (0...12).map { (i: Int) -> CGPoint in
            let t = Double(i) / 12
            return screen(10 + 10 * t, 80 * t)
        }
        var main = down + up
        for loop in 0..<5 {
            for k in stride(from: 0, through: 16, by: 2) {
                let a = Double.pi / 2 + 2 * Double.pi * Double(k) / 16
                let x: Double = 40 + Double(loop) * 35 + 14 * cos(a) + Double(k) * 1.2
                main.append(screen(x, 62 + 16 * sin(a)))
            }
        }
        let underline: [CGPoint] = (0...14).map { (i: Int) -> CGPoint in
            let t = Double(i) / 14
            return screen(230 - 230 * t, 92 + 8 * t)
        }
        #expect(SignatureOrientation.quarterTurns(strokes: [main, underline]) == 1)
    }

    @Test func aBackAndForthScribbleHasNoWritingDirection() {
        // Kéo lên kéo xuống cùng một chỗ, dài theo chiều dọc: nửa lên nửa xuống, không hướng nào trội.
        let down = Self.line(CGPoint(x: 50, y: 0), CGPoint(x: 55, y: 300), steps: 40)
        let up = Self.line(CGPoint(x: 60, y: 300), CGPoint(x: 65, y: 0), steps: 40)
        #expect(SignatureOrientation.quarterTurns(strokes: [down, up]) == 0)
        #expect(SignatureOrientation.quarterTurns(strokes: [down, up, down, up]) == 0)
    }

    @Test func aWideScribbleThatZigzagsDownIsNotTurned() {
        // Ngoằn ngoèo rộng 300, đi dần xuống 100: hướng đi là xuống nhưng nằm ngang sẵn, quay là sai.
        let zigzag = (0...10).flatMap { row -> [CGPoint] in
            let y = Double(row) * 10
            return row % 2 == 0 ? Self.line(CGPoint(x: 0, y: y), CGPoint(x: 300, y: y + 5))
                : Self.line(CGPoint(x: 300, y: y), CGPoint(x: 0, y: y + 5))
        }
        #expect(SignatureOrientation.quarterTurns(strokes: [zigzag]) == 0)
    }

    // MARK: Ảnh ra

    private struct Ink {
        let width: Int, height: Int
        let alpha: [UInt8]

        init(_ png: Data) throws {
            let source = try #require(CGImageSourceCreateWithData(png as CFData, nil))
            let image = try #require(CGImageSourceCreateImageAtIndex(source, 0, nil))
            width = image.width
            height = image.height
            var rgba = [UInt8](repeating: 0, count: width * height * 4)
            let space = try #require(CGColorSpace(name: CGColorSpace.sRGB))
            let w = width, h = height
            try rgba.withUnsafeMutableBytes { raw in
                let context = try #require(CGContext(data: raw.baseAddress, width: w, height: h, bitsPerComponent: 8,
                                                     bytesPerRow: w * 4, space: space,
                                                     bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue))
                context.setBlendMode(.copy)
                context.draw(image, in: CGRect(x: 0, y: 0, width: w, height: h))
            }
            alpha = stride(from: 3, to: rgba.count, by: 4).map { rgba[$0] }
        }

        /// Bề cao phần có nét trong dải cột [from, to) (tỉ lệ theo bề rộng ảnh).
        func inkHeight(columns from: Double, _ to: Double) -> Int {
            var top = height, bottom = -1
            for y in 0..<height {
                for x in Int(from * Double(width))..<Int(to * Double(width)) where alpha[y * width + x] > 128 {
                    top = min(top, y)
                    bottom = max(bottom, y)
                }
            }
            return bottom >= top ? bottom - top + 1 : 0
        }
    }

    @Test func strokesFromTheQRPageAreDrawnUprightWhicheverWayThePhoneWasHeld() throws {
        for turns in 0..<4 {
            let data = Self.json(Self.rotatedBack(Self.signature(), turns: turns))
            let png = try SignatureInk.normalized(data)
            let ink = try Ink(png)
            #expect(ink.width > 2 * ink.height, "lệch \(turns): ảnh ra nằm ngang \(ink.width) × \(ink.height)")
            // Chữ hoa cao ở đầu: phần bên trái cao hơn hẳn phần giữa (không bị lật ngược hay soi gương).
            let head = ink.inkHeight(columns: 0, 0.08), body = ink.inkHeight(columns: 0.4, 0.6)
            #expect(head > body, "lệch \(turns): đầu chữ ký cao \(head), giữa \(body)")
        }
    }

    @Test func aGivenTurnRotatesAPictureAndOverridesTheGuess() throws {
        // Ảnh một vạch ngang: quay một lần thành vạch đứng.
        let data = Self.json([Self.line(CGPoint(x: 0, y: 0), CGPoint(x: 300, y: 0))])
        let flat = try Ink(try SignatureInk.normalized(data, quarterTurns: 0))
        #expect(flat.width > 5 * flat.height)
        let upright = try Ink(try SignatureInk.normalized(try SignatureInk.normalized(data, quarterTurns: 0), quarterTurns: 1))
        #expect(upright.height > 5 * upright.width)
        let back = try Ink(try SignatureInk.normalized(try SignatureInk.normalized(data, quarterTurns: 0), quarterTurns: 4))
        #expect(back.width == flat.width && back.height == flat.height)
    }

    @Test func strokeJSONIsReadOnlyWhenItIsOne() throws {
        #expect(SignatureStrokes(json: Data("{\"w\":10,\"h\":10,\"s\":[[1,2,3,4]]}".utf8)) != nil)
        #expect(SignatureStrokes(json: Data("  \n{\"w\":10,\"h\":10,\"s\":[]}".utf8)) != nil)
        #expect(SignatureStrokes(json: Data([0x89, 0x50, 0x4E, 0x47])) == nil)
        #expect(SignatureStrokes(json: Data("%PDF-1.4".utf8)) == nil)
        #expect(SignatureStrokes(json: Data("{\"w\":10}".utf8)) == nil)
        // Nét trống: báo chưa có nét; JSON hỏng: báo ảnh hỏng.
        #expect(throws: SignatureInk.Failure.empty) { try SignatureInk.normalized(Data("{\"w\":10,\"h\":10,\"s\":[]}".utf8)) }
        #expect(throws: SignatureInk.Failure.broken) { try SignatureInk.normalized(Data("{\"w\":".utf8)) }
        #expect(throws: SignatureInk.Failure.broken) { try SignatureInk.normalized(Data("{\"w\":0,\"h\":10,\"s\":[[1,1]]}".utf8)) }
    }
}
