import AppKit
import CoreText
import ImageIO
import Testing
@testable import SmartDocCore

/// Vị trí số seri chỉ để xem lại. Đo bằng chữ in tại vị trí cố định, ảnh giả.
@Suite(.serialized) struct SerialLocationTests {
    private static let code = "AB 12345678", other = "CD 87654321"
    private static let size = CGSize(width: 2000, height: 1000)

    private enum Cover: CaseIterable {
        case portrait, spread

        var size: CGSize { self == .portrait ? CGSize(width: 1200, height: 1600) : CGSize(width: 1800, height: 1200) }
        var baseline: CGPoint { self == .portrait ? CGPoint(x: 110, y: 210) : CGPoint(x: 1220, y: 170) }
        var region: CGRect { self == .portrait ? PortraitCover.foot : CGRect(x: 0.5, y: 0, width: 0.5, height: 0.4) }
    }

    private func canvas(_ size: CGSize) throws -> CGContext {
        let context = try #require(CGContext(data: nil, width: Int(size.width), height: Int(size.height), bitsPerComponent: 8, bytesPerRow: 0,
                                             space: CGColorSpace(name: CGColorSpace.sRGB)!, bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue))
        context.setFillColor(gray: 0.97, alpha: 1)
        context.fill(CGRect(origin: .zero, size: size))
        return context
    }

    /// Trả về tâm nét chữ, 0...1, gốc dưới trái.
    @discardableResult
    private func draw(_ text: String, at point: CGPoint, on context: CGContext, size: CGSize) -> CGPoint {
        let attrs = [NSAttributedString.Key.font: CTFontCreateWithName("Helvetica" as CFString, 40, nil), .foregroundColor: NSColor.black]
        let line = CTLineCreateWithAttributedString(NSAttributedString(string: text, attributes: attrs))
        context.textPosition = point
        CTLineDraw(line, context)
        let bounds = CTLineGetBoundsWithOptions(line, .useGlyphPathBounds).offsetBy(dx: point.x, dy: point.y)
        return CGPoint(x: bounds.midX / size.width, y: bounds.midY / size.height)
    }

    private func page(_ cover: Cover) throws -> (image: CGImage, center: CGPoint) {
        let context = try canvas(cover.size)
        let center = draw(Self.code, at: cover.baseline, on: context, size: cover.size)
        return (try #require(context.makeImage()), center)
    }

    private static func line(_ codes: [String], box: CGRect = CGRect(x: 0.6, y: 0.1, width: 0.2, height: 0.04), upright: Bool = true, backup: [String] = []) -> ReadLine {
        let serials = (codes + backup).compactMap(Serial.init).reduce(into: [Serial: Float]()) { $0[$1] = 1 }
        return ReadLine(text: codes.joined(separator: " "), box: box, serials: serials, codes: codes.compactMap(Serial.init), isUpright: upright)
    }

    private func locate(_ sightings: [(CGImagePropertyOrientation, ReadLine)]) -> SerialRegion? {
        SerialRegion.locate(Serial(Self.code)!, in: sightings.map { .init(orientation: $0.0, line: $0.1) }, imageSize: Self.size)
    }

    // MARK: Quy tắc

    @Test func oneCodeSeenSeveralTimesInOnePlaceIsLocated() {
        let whole = CGRect(x: 0.6, y: 0.1, width: 0.2, height: 0.04), roi = CGRect(x: 0.61, y: 0.1, width: 0.18, height: 0.05)
        let region = locate([(.up, Self.line([Self.code], box: whole)), (.up, Self.line([Self.code], box: roi))])
        #expect(region?.orientation == .up)
        #expect(region?.box == whole.union(roi))
        #expect(region?.serial == Serial(Self.code))
    }

    @Test func twoCodesSharingALineGiveNoRegion() {
        #expect(locate([(.up, Self.line([Self.code, Self.other]))]) == nil)
        // Một lượt đọc khác thấy riêng mã này cũng không cứu được: hộp đã biết là dùng chung.
        #expect(locate([(.up, Self.line([Self.code])), (.up, Self.line([Self.other, Self.code]))]) == nil)
    }

    @Test func aCodeRepeatedWithinALineGivesNoRegion() {
        #expect(locate([(.up, Self.line([Self.code, Self.code]))]) == nil)
    }

    @Test func theSameCodeInTwoPlacesGivesNoRegion() {
        let top = CGRect(x: 0.1, y: 0.8, width: 0.2, height: 0.04)
        #expect(locate([(.up, Self.line([Self.code])), (.up, Self.line([Self.code], box: top))]) == nil)
    }

    @Test func twoPlacesAreFoundAcrossReadingOrientations() {
        let box = CGRect(x: 0.6, y: 0.1, width: 0.2, height: 0.04)
        // Nhìn ở .down, hộp này nằm đúng chỗ đối xứng của hộp trên, nên là cùng một chỗ.
        let same = CGRect(x: 0.2, y: 0.86, width: 0.2, height: 0.04)
        #expect(locate([(.up, Self.line([Self.code], box: box)), (.down, Self.line([Self.code], box: same, upright: false))])?.orientation == .up)
        // Giữ nguyên tọa độ thì trên ảnh gốc là chỗ khác.
        #expect(locate([(.up, Self.line([Self.code], box: box)), (.down, Self.line([Self.code], box: box, upright: false))]) == nil)
    }

    @Test func onlyUprightReadingsChooseTheOrientation() {
        #expect(locate([(.up, Self.line([Self.code], upright: false))]) == nil)
    }

    @Test func aTiedOrientationGivesNoRegion() {
        let box = CGRect(x: 0.6, y: 0.1, width: 0.2, height: 0.04), same = CGRect(x: 0.2, y: 0.86, width: 0.2, height: 0.04)
        #expect(locate([(.up, Self.line([Self.code], box: box)), (.down, Self.line([Self.code], box: same))]) == nil)
    }

    @Test func aBackupGuessDoesNotCountAsASecondCodeOrAsASighting() {
        #expect(locate([(.up, Self.line([Self.code], backup: [Self.other]))]) != nil, "Chữ dự phòng đọc lệch một số không phải mã thứ hai")
        #expect(locate([(.up, Self.line([Self.other], backup: [Self.code]))]) == nil, "Chỉ chữ dự phòng thấy mã này thì chưa chắc")
    }

    private static let spot = CGRect(x: 0.6, y: 0.1, width: 0.2, height: 0.04)

    @Test func theWindowStaysClearOfTheNextCode() throws {
        let above = CGRect(x: 0.6, y: 0.145, width: 0.2, height: 0.04), below = CGRect(x: 0.6, y: 0.055, width: 0.2, height: 0.04)
        let region = try #require(locate([(.up, Self.line([Self.code], box: Self.spot)), (.up, Self.line([Self.other], box: above)),
                                          (.up, Self.line(["EF 11223344"], box: below))]))
        #expect(region.box == Self.spot)
        #expect(region.window.maxY <= above.minY + 1e-9)
        #expect(region.window.minY >= below.maxY - 1e-9)
    }

    @Test func aCodeBesideTheLineTrimsTheWindowSideways() throws {
        let right = CGRect(x: 0.801, y: 0.1, width: 0.1, height: 0.04)
        let region = try #require(locate([(.up, Self.line([Self.code], box: Self.spot)), (.up, Self.line([Self.other], box: right))]))
        #expect(region.window.maxX <= right.minX + 1e-9)
    }

    @Test func aFarCodeLeavesTheWindowAlone() throws {
        let far = CGRect(x: 0.1, y: 0.8, width: 0.2, height: 0.04)
        let alone = try #require(locate([(.up, Self.line([Self.code], box: Self.spot))]))
        let region = try #require(locate([(.up, Self.line([Self.code], box: Self.spot)), (.up, Self.line([Self.other], box: far))]))
        #expect(region.window == alone.window)
        #expect(alone.window.contains(Self.spot))
        #expect(alone.window.height <= Self.spot.height * 1.6, "Biên phải theo cỡ chữ, không theo cỡ trang")
    }

    /// Dòng nghiêng có hộp thẳng trục lớn, mã ngắn kế bên nằm gọn trong đó.
    @Test func anotherCodeInsideTheLineBoxGivesNoRegion() {
        let inside = CGRect(x: 0.65, y: 0.11, width: 0.04, height: 0.015)
        #expect(locate([(.up, Self.line([Self.code], box: Self.spot)), (.up, Self.line([Self.other], box: inside))]) == nil)
    }

    @Test func aMisreadOfTheSameLineIsNotANeighbour() {
        let misread = CGRect(x: 0.602, y: 0.1, width: 0.2, height: 0.04)
        #expect(locate([(.up, Self.line([Self.code], box: Self.spot)), (.up, Self.line([Self.other], box: misread))]) != nil)
    }

    @Test func plainTextBesideTheCodeIsNotANeighbour() throws {
        let label = CGRect(x: 0.65, y: 0.11, width: 0.04, height: 0.015)
        #expect(locate([(.up, Self.line([Self.code], box: Self.spot)), (.up, ReadLine(text: "So seri", box: label))]) != nil)
    }

    private func twoRows(spacing: Int) throws -> (reader: SerialReader, reading: SerialReading, image: CGImage) {
        let size = CGSize(width: 2000, height: 2800)
        let context = try canvas(size)
        draw(Self.code, at: CGPoint(x: 160, y: 180), on: context, size: size)
        draw(Self.other, at: CGPoint(x: 160, y: 180 + CGFloat(spacing)), on: context, size: size)
        let image = try #require(context.makeImage())
        let reader = SerialReader()
        return (reader, reader.read(image: image), image)
    }

    @Test(arguments: [48, 64, 112])
    func aRealStripShowsOnlyTheSelectedCode(spacing: Int) throws {
        let (reader, reading, image) = try twoRows(spacing: spacing)
        let chosen = try #require(reading.suggestion ?? reading.serial)
        let strip = try #require(reading.region?.crop(from: image), "Hai dòng tách bạch phải định vị được")
        let plain = SerialReader.Variant(useRedChannel: false, orientation: .up, region: nil)
        #expect(Set(try #require(reader.recognize(image: strip, variant: plain)).found.keys) == [chosen], "Cách \(spacing)")
    }

    /// Chữ cỡ 40 cách dòng 41: Vision lúc tách được hai dòng, lúc không. Có vùng thì phải chỉ chứa đúng mã được chọn.
    @Test func rowsNearlyTouchingNeverShowTheOtherCode() throws {
        for _ in 0..<3 {
            let (reader, reading, image) = try twoRows(spacing: 41)
            guard let strip = reading.region?.crop(from: image) else { continue }
            let chosen = try #require(reading.suggestion ?? reading.serial)
            let plain = SerialReader.Variant(useRedChannel: false, orientation: .up, region: nil)
            #expect(Set(try #require(reader.recognize(image: strip, variant: plain)).found.keys).isSubset(of: [chosen]))
        }
    }

    // MARK: Chữ thật, bốn hướng

    /// Hướng và độ xoay đưa ảnh về chiều đọc, như `SerialReader.variants`.
    private static let turns: [(angle: Int, orientation: CGImagePropertyOrientation)] = [(0, .up), (90, .left), (180, .down), (270, .right)]

    /// Đối chiếu phép đổi tọa độ với ảnh xoay thật, không với công thức của chính nó.
    @Test func boxesMapBackToTheRotatedImagePixels() throws {
        let size = CGSize(width: 600, height: 400)
        let context = try canvas(size)
        context.setFillColor(gray: 0, alpha: 1)
        context.fill(CGRect(x: 410, y: 70, width: 20, height: 20))
        let upright = try #require(context.makeImage())
        let dot = CGRect(x: 400 / size.width, y: 60 / size.height, width: 40 / size.width, height: 40 / size.height)
        for (angle, orientation) in Self.turns {
            let turned = try #require(ImageTools.rotated(upright, degrees: angle))
            var px = [UInt8](repeating: 0, count: turned.width * turned.height * 4)
            let copy = try #require(CGContext(data: &px, width: turned.width, height: turned.height, bitsPerComponent: 8, bytesPerRow: turned.width * 4,
                                              space: CGColorSpace(name: CGColorSpace.sRGB)!, bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue))
            copy.draw(turned, in: CGRect(x: 0, y: 0, width: turned.width, height: turned.height))
            var sumX = 0, sumY = 0, count = 0
            for y in 0..<turned.height { for x in 0..<turned.width where px[(y * turned.width + x) * 4] < 100 { sumX += x; sumY += y; count += 1 } }
            try #require(count > 0)
            // Bộ đệm có hàng đầu là mép trên, đổi về gốc dưới trái.
            let found = CGPoint(x: (Double(sumX) / Double(count) + 0.5) / Double(turned.width), y: 1 - (Double(sumY) / Double(count) + 0.5) / Double(turned.height))
            let mapped = orientation.encoded(dot)
            #expect(mapped.contains(found), "\(angle): \(mapped), chấm ở \(found)")
            let width = CGFloat(upright.width) , height = CGFloat(upright.height)
            let back = try #require(ImageTools.rotated(turned, degrees: orientation.turnToRead))
            #expect(CGFloat(back.width) == width && CGFloat(back.height) == height, "\(angle): xoay về chiều đọc sai cỡ")
        }
    }

    @Test func wholePageAndRegionPointAtTheSameGlyphInEveryOrientation() throws {
        let serial = try #require(Serial(Self.code))
        let reader = SerialReader()
        for cover in Cover.allCases {
            let (source, center) = try page(cover)
            for (angle, orientation) in Self.turns {
                let turned = try #require(ImageTools.rotated(source, degrees: angle))
                let size = CGSize(width: turned.width, height: turned.height)
                for area in [nil, cover.region] as [CGRect?] {
                    let variant = SerialReader.Variant(useRedChannel: false, orientation: orientation, region: area)
                    let output = try #require(reader.recognize(image: turned, variant: variant))
                    let sightings = output.lines.map { SerialRegion.Sighting(orientation: orientation, line: $0) }
                    let region = try #require(SerialRegion.locate(serial, in: sightings, imageSize: size), "\(cover) \(angle) ROI=\(area != nil)")
                    #expect(region.orientation == orientation)
                    #expect(region.box.contains(center), "\(cover) \(angle) ROI=\(area != nil): \(region.box), chữ ở \(center)")
                }
            }
        }
    }

    @Test func aFullReadFindsTheCodeAndItsCropReadsUprightInEveryOrientation() throws {
        let serial = try #require(Serial(Self.code))
        let reader = SerialReader()
        let plain = SerialReader.Variant(useRedChannel: false, orientation: .up, region: nil)
        for cover in Cover.allCases {
            let (source, center) = try page(cover)
            for (angle, orientation) in Self.turns {
                let turned = try #require(ImageTools.rotated(source, degrees: angle))
                let reading = reader.read(image: turned)
                #expect(reading.suggestion == serial || reading.serial == serial)
                let region = try #require(reading.region, "\(cover) \(angle)")
                #expect(region.serial == serial)
                #expect(region.orientation == orientation, "\(cover) \(angle)")
                #expect(region.box.contains(center), "\(cover) \(angle): \(region.box), chữ ở \(center)")
                #expect(region.imageSize == CGSize(width: turned.width, height: turned.height))
                let crop = try #require(region.crop(from: turned))
                #expect(crop.width < turned.width && crop.height < turned.height, "Phải là vùng nhỏ, không phải cả trang")
                #expect(try #require(reader.recognize(image: crop, variant: plain)).found[serial] != nil, "\(cover) \(angle): ảnh cắt không đọc được mã")
            }
        }
    }

    @Test func aRealLineWithTwoCodesGivesNoRegionButKeepsTheReading() throws {
        let size = Cover.spread.size
        let context = try canvas(size)
        draw("\(Self.code)   \(Self.other)", at: CGPoint(x: 900, y: 170), on: context, size: size)
        let reading = SerialReader().read(image: try #require(context.makeImage()))
        #expect(reading.candidates.map(\.serial).contains(try #require(Serial(Self.code))), "Vẫn giữ nguyên ứng viên")
        #expect(reading.candidates.count == 2)
        #expect(reading.status == .suggested)
        #expect(reading.region == nil)
    }

    @Test func aRealCodePrintedTwiceGivesNoRegionButKeepsTheReading() throws {
        let size = Cover.spread.size
        let context = try canvas(size)
        draw(Self.code, at: CGPoint(x: 1220, y: 170), on: context, size: size)
        draw(Self.code, at: CGPoint(x: 200, y: 900), on: context, size: size)
        let reading = SerialReader().read(image: try #require(context.makeImage()))
        #expect(reading.serial == Serial(Self.code) || reading.suggestion == Serial(Self.code))
        #expect(reading.region == nil)
    }

    @Test func aPageWithNoCodeHasNoRegion() throws {
        let size = Cover.spread.size
        let context = try canvas(size)
        draw("Khong co ma nao", at: CGPoint(x: 900, y: 170), on: context, size: size)
        #expect(SerialReader().read(image: try #require(context.makeImage())).region == nil)
    }

    // MARK: Gắn với nguồn

    @Test func aRegionReadFromAFileNamesThatFileAndRotation() throws {
        let (source, _) = try page(.spread)
        let turned = try #require(ImageTools.rotated(source, degrees: 90))
        let url = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString + ".png")
        defer { try? FileManager.default.removeItem(at: url) }
        try #require(NSBitmapImageRep(cgImage: turned).representation(using: .png, properties: [:])).write(to: url)
        let reading = SerialReader().read(files: [url], rotation: 270)
        let region = try #require(reading.region)
        #expect(region.file == url)
        #expect(region.rotation == 270)
        #expect(region.orientation == .up, "Đã xoay về đúng chiều trước khi đọc")
    }

    @Test func aCropRefusesAnImageWithAnotherShape() throws {
        let (source, _) = try page(.spread)
        let region = try #require(SerialReader().read(image: source).region)
        let wrong = try #require(ImageTools.rotated(source, degrees: 90))
        #expect(region.crop(from: wrong) == nil)
        // Cùng tỉ lệ nhưng khác cỡ, như khi đọc bản thu nhỏ 3400: vẫn đúng chỗ.
        let context = try #require(CGContext(data: nil, width: source.width / 2, height: source.height / 2, bitsPerComponent: 8, bytesPerRow: 0,
                                             space: CGColorSpace(name: CGColorSpace.sRGB)!, bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue))
        context.draw(source, in: CGRect(x: 0, y: 0, width: source.width / 2, height: source.height / 2))
        #expect(region.crop(from: try #require(context.makeImage())) != nil)
    }
}
