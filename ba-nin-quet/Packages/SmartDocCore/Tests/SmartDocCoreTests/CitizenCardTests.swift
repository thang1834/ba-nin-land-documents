import CoreGraphics
import CoreImage
import CoreImage.CIFilterBuiltins
import CoreText
import Foundation
import ImageIO
import Testing
import UniformTypeIdentifiers
@testable import SmartDocCore

/// Thẻ căn cước giả dựng bằng mã cho bộ đọc họ tên và số: mọi tên, số, địa chỉ đều hư cấu. Không đọc hồ sơ thật.
enum FakeCitizenCard {
    static let width = 1012, height = 638
    static let number = "001099000001"
    static let name = "Nguyễn Văn Mẫu"
    static let address = "Số 1 Đường Không Tên, Thôn Mẫu Một, Xã Mẫu Thử Nghiệm, Huyện Hư Cấu, Tỉnh Không Có Thật, Việt Nam"
    /// Đủ dài để mã QR dày như mã của thẻ thật (57 ô mỗi cạnh).
    static let payload = "\(number)|123456789|\(name)|01011990|Nam|\(address)|01012022"
    static let paper: (CGFloat, CGFloat, CGFloat) = (0.93, 0.95, 0.97)

    /// Số ô mỗi cạnh của mã QR, kể cả lề trắng mà `QRCode.image` vẽ kèm.
    static var qrModules: Int {
        let filter = CIFilter.qrCodeGenerator()
        filter.message = Data(payload.utf8)
        filter.correctionLevel = "M"
        return Int(filter.outputImage?.extent.width ?? 0)
    }

    private static func canvas(width: Int = width, height: Int = height, fill: (CGFloat, CGFloat, CGFloat) = paper) -> CGContext {
        let c = CGContext(data: nil, width: width, height: height, bitsPerComponent: 8, bytesPerRow: 0,
                          space: CGColorSpace(name: CGColorSpace.sRGB)!, bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue)!
        c.setFillColor(red: fill.0, green: fill.1, blue: fill.2, alpha: 1)
        c.fill(CGRect(x: 0, y: 0, width: width, height: height))
        return c
    }

    private static func text(_ c: CGContext, _ value: String, x: CGFloat, y: CGFloat, size: CGFloat = 22, font: String = "Helvetica") {
        let font = CTFontCreateWithName(font as CFString, size, nil)
        let attributes: [NSAttributedString.Key: Any] = [.font: font, .foregroundColor: CGColor(gray: 0.05, alpha: 1)]
        c.textPosition = CGPoint(x: x, y: y)
        CTLineDraw(CTLineCreateWithAttributedString(NSAttributedString(string: value, attributes: attributes)), c)
    }

    /// Mặt trước căn cước gắn chip: khối ảnh bên trái, chữ ở giữa, mã QR ở góc phải trên. `qrModule` là cỡ một ô của mã
    /// tính bằng điểm ảnh (nil: thẻ không có mã). `blur` làm nhòe cả thẻ như ảnh chụp. `showsNumber` false: ô số bị lóa,
    /// không còn đọc được. `printedName`: tên in trên thẻ, mặc định đúng tên trong mã.
    static func front(qrModule: CGFloat? = 5, blur: Double = 0, showsNumber: Bool = true,
                      printedName: String = name.uppercased()) -> CGImage {
        let c = canvas()
        c.setFillColor(red: 0.62, green: 0.68, blue: 0.76, alpha: 1)
        c.fill(CGRect(x: 40, y: 150, width: 200, height: 270))
        text(c, "CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM", x: 270, y: 585, size: 19, font: "Helvetica-Bold")
        text(c, "CĂN CƯỚC CÔNG DÂN", x: 290, y: 530, size: 32, font: "Helvetica-Bold")
        if showsNumber { text(c, "Số / No.: \(number)", x: 270, y: 460, size: 28, font: "Helvetica-Bold") }
        text(c, "Họ và tên / Full name:", x: 270, y: 400)
        text(c, printedName, x: 270, y: 350, size: 32, font: "Helvetica-Bold")
        text(c, "Ngày sinh / Date of birth: 01/01/1990", x: 270, y: 265)
        text(c, "Giới tính / Sex: Nam   Quốc tịch / Nationality: Việt Nam", x: 270, y: 215)
        text(c, "Quê quán / Place of origin: Xã Mẫu Thử, Tỉnh Không Có Thật", x: 270, y: 165)
        text(c, "Nơi thường trú / Place of residence: Thôn Mẫu Một, Xã Mẫu Thử", x: 270, y: 115)
        if let qrModule, let code = QRCode.image(payload, side: qrModules * 8) {
            let side = CGFloat(qrModules) * qrModule
            c.interpolationQuality = .high
            c.draw(code, in: CGRect(x: CGFloat(width) - side - 30, y: CGFloat(height) - side - 30, width: side, height: side))
        }
        let image = c.makeImage()!
        guard blur > 0 else { return image }
        let soft = CIImage(cgImage: image).clampedToExtent().applyingGaussianBlur(sigma: blur)
            .cropped(to: CGRect(x: 0, y: 0, width: width, height: height))
        return CIContext().createCGImage(soft, from: soft.extent)!
    }

    /// Mặt sau: hai dòng chữ và ba dòng mã máy đọc ở chân thẻ. Dòng đầu in số hai lần: 9 số cuối, số kiểm, đủ 12 số.
    static func back() -> CGImage {
        let c = canvas()
        text(c, "Đặc điểm nhân dạng / Personal identification: Nốt ruồi", x: 60, y: 560)
        text(c, "Ngày, tháng, năm / Date, month, year: 01/01/2022", x: 60, y: 510)
        text(c, mrz[0], x: 60, y: 170, size: 38, font: "Menlo-Regular")
        text(c, mrz[1], x: 60, y: 110, size: 38, font: "Menlo-Regular")
        text(c, mrz[2], x: 60, y: 50, size: 38, font: "Menlo-Regular")
        return c.makeImage()!
    }

    static let mrz = ["IDVNM0990000017001099000001<<5", "9001011M4001019VNM<<<<<<<<<<<4", "NGUYEN<<VAN<MAU<<<<<<<<<<<<<<<"]

    static func blank() -> CGImage { canvas(fill: (1, 1, 1)).makeImage()! }

    /// Thẻ không có chữ (mặt sau chỉ có hình và vạch): chiều chữ không đo được, chỉ còn tỷ lệ cạnh. Góc trên trái có ô đỏ
    /// để biết ảnh đã xoay thế nào.
    static func wordless() -> CGImage {
        let c = canvas()
        c.setFillColor(red: 0.45, green: 0.5, blue: 0.55, alpha: 1)
        c.fill(CGRect(x: 600, y: 200, width: 280, height: 220))
        c.setFillColor(red: 0.2, green: 0.2, blue: 0.25, alpha: 1)
        for i in 0..<5 { c.fill(CGRect(x: 80, y: 120 + CGFloat(i) * 60, width: 420, height: 7)) }
        c.setFillColor(red: 0.85, green: 0.05, blue: 0.05, alpha: 1)
        c.fill(CGRect(x: 0, y: height - 120, width: 120, height: 120))
        return c.makeImage()!
    }

    /// Mặt trước chụp thiếu sáng: cả thẻ tối đi, giấy thành xám.
    static func dim(_ image: CGImage, by factor: CGFloat = 0.7) -> CGImage {
        let c = canvas(width: image.width, height: image.height, fill: (0, 0, 0))
        c.draw(image, in: CGRect(x: 0, y: 0, width: image.width, height: image.height))
        c.setFillColor(red: 0, green: 0, blue: 0, alpha: 1 - factor)
        c.fill(CGRect(x: 0, y: 0, width: image.width, height: image.height))
        return c.makeImage()!
    }

    /// Màu từng điểm ảnh, tọa độ gốc trên trái.
    static func pixels(_ image: CGImage) -> (Int, Int) -> (r: Int, g: Int, b: Int) {
        let w = image.width, h = image.height
        var rgba = [UInt8](repeating: 0, count: w * h * 4)
        rgba.withUnsafeMutableBytes { bytes in
            let ctx = CGContext(data: bytes.baseAddress, width: w, height: h, bitsPerComponent: 8, bytesPerRow: w * 4,
                                space: CGColorSpace(name: CGColorSpace.sRGB)!,
                                bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue | CGBitmapInfo.byteOrder32Big.rawValue)!
            ctx.draw(image, in: CGRect(x: 0, y: 0, width: w, height: h))
        }
        // Hàng 0 của bộ đệm là hàng trên cùng của ảnh.
        return { x, y in (Int(rgba[(y * w + x) * 4]), Int(rgba[(y * w + x) * 4 + 1]), Int(rgba[(y * w + x) * 4 + 2])) }
    }

    /// Góc nào của ảnh có ô đỏ của `wordless()`: "trên trái", "trên phải", "dưới trái", "dưới phải" hoặc "".
    static func redCorner(_ image: CGImage) -> String {
        let at = pixels(image), w = image.width, h = image.height
        func red(_ x: Int, _ y: Int) -> Bool { at(x, y).r > 150 && at(x, y).g < 110 && at(x, y).b < 110 }
        let corners = [("trên trái", 40, 40), ("trên phải", w - 40, 40), ("dưới trái", 40, h - 40), ("dưới phải", w - 40, h - 40)]
        return corners.filter { red($0.1, $0.2) }.map(\.0).joined(separator: ", ")
    }

    /// Độ sáng trung bình (0...255) của một vùng, tọa độ 0...1 gốc trên trái.
    static func brightness(_ image: CGImage, in region: CGRect = CGRect(x: 0, y: 0, width: 1, height: 1)) -> Double {
        let w = image.width, h = image.height
        var gray = [UInt8](repeating: 0, count: w * h)
        gray.withUnsafeMutableBytes { bytes in
            let ctx = CGContext(data: bytes.baseAddress, width: w, height: h, bitsPerComponent: 8, bytesPerRow: w,
                                space: CGColorSpaceCreateDeviceGray(), bitmapInfo: CGImageAlphaInfo.none.rawValue)!
            ctx.draw(image, in: CGRect(x: 0, y: 0, width: w, height: h))
        }
        let xs = Int(region.minX * CGFloat(w))..<max(Int(region.maxX * CGFloat(w)), 1)
        let ys = Int(region.minY * CGFloat(h))..<max(Int(region.maxY * CGFloat(h)), 1)
        var sum = 0
        for y in ys { for x in xs { sum += Int(gray[y * w + x]) } }
        return Double(sum) / Double(xs.count * ys.count)
    }

    /// Ảnh chụp một thẻ nằm trên bàn gỗ tối: thẻ rộng `cardWidth` điểm ảnh, tâm ở giữa khung, xoay `degrees` độ ngược kim
    /// đồng hồ. Vân gỗ gieo cố định để ảnh lần nào cũng như nhau.
    static func photo(of card: CGImage, cardWidth: CGFloat = 900, degrees: CGFloat, width: Int = 1920, height: Int = 1440) -> CGImage {
        let desk: (CGFloat, CGFloat, CGFloat) = (0.28, 0.2, 0.14)
        let c = canvas(width: width, height: height, fill: desk)
        var seed: UInt64 = 7
        func next(_ limit: Int) -> Int {
            seed = seed &* 6364136223846793005 &+ 1442695040888963407
            return Int((seed >> 33) % UInt64(limit))
        }
        for _ in 0..<2600 {
            let d = CGFloat(next(140) - 70) / 1000
            c.setFillColor(red: desk.0 + d, green: desk.1 + d, blue: desk.2 + d, alpha: 1)
            c.fill(CGRect(x: next(width), y: next(height), width: 40 + next(380), height: 2 + next(5)))
        }
        let cardHeight = cardWidth * CGFloat(card.height) / CGFloat(card.width)
        let rect = CGRect(x: -cardWidth / 2, y: -cardHeight / 2, width: cardWidth, height: cardHeight)
        c.translateBy(x: CGFloat(width) / 2, y: CGFloat(height) / 2)
        c.rotate(by: degrees * .pi / 180)
        c.addPath(CGPath(roundedRect: rect, cornerWidth: cardWidth * 0.037, cornerHeight: cardWidth * 0.037, transform: nil))
        c.clip()
        c.interpolationQuality = .high
        c.draw(card, in: rect)
        return c.makeImage()!
    }

    static func jpeg(_ image: CGImage) -> Data {
        let data = NSMutableData()
        let out = CGImageDestinationCreateWithData(data, UTType.jpeg.identifier as CFString, 1, nil)!
        CGImageDestinationAddImage(out, image, [kCGImageDestinationLossyCompressionQuality: 0.9] as CFDictionary)
        CGImageDestinationFinalize(out)
        return data as Data
    }
}

@Suite struct CitizenCardQRTests {
    @Test func allSevenParts() {
        let info = CitizenCard.parseQR("001099000001|123456789|Nguyễn Văn Mẫu|01011990|Nam|Thôn Mẫu, Xã Mẫu|01012022")
        #expect(info == CitizenCardInfo(number: "001099000001", fullName: "Nguyễn Văn Mẫu", birthDate: "01/01/1990", sex: "Nam",
                                        address: "Thôn Mẫu, Xã Mẫu", source: .qr))
    }

    @Test func threePartsAreEnough() {
        let info = CitizenCard.parseQR("001099000001||Nguyễn Văn Mẫu")
        #expect(info == CitizenCardInfo(number: "001099000001", fullName: "Nguyễn Văn Mẫu", source: .qr))
        #expect(info?.birthDate == "" && info?.sex == "" && info?.address == "")
    }

    @Test func notACardCode() {
        #expect(CitizenCard.parseQR("123456789|x|Nguyễn Văn Mẫu|01011990") == nil, "số 9 chữ số là CMND cũ, không phải mã thẻ")
        #expect(CitizenCard.parseQR("0010990000012|x|Nguyễn Văn Mẫu") == nil, "13 chữ số")
        #expect(CitizenCard.parseQR("00109900000A|x|Nguyễn Văn Mẫu") == nil)
        #expect(CitizenCard.parseQR("001099000001|123456789|   |01011990|Nam") == nil, "tên trống")
        #expect(CitizenCard.parseQR("001099000001|Nguyễn Văn Mẫu") == nil, "chỉ hai phần")
        #expect(CitizenCard.parseQR("https://example.invalid/?t=001099000001") == nil)
        #expect(CitizenCard.parseQR("") == nil)
    }

    @Test func spacesAreTidied() {
        let info = CitizenCard.parseQR("  001099000001 | 123456789 |  Nguyễn   Văn  Mẫu | 01011990 | Nam |  Thôn Mẫu,  Xã Mẫu | 01012022\n")
        #expect(info?.number == "001099000001")
        #expect(info?.fullName == "Nguyễn Văn Mẫu")
        #expect(info?.birthDate == "01/01/1990")
        #expect(info?.address == "Thôn Mẫu, Xã Mẫu")
    }

    @Test func nameComesOutComposed() {
        // Tên viết tách dấu (NFD) phải thành dạng ghép sẵn, để so và điền mẫu Word như tên gõ tay.
        let split = "Nguyễn Văn Mẫu".decomposedStringWithCanonicalMapping
        let info = CitizenCard.parseQR("001099000001||\(split)")
        #expect(info?.fullName.unicodeScalars.count == "Nguyễn Văn Mẫu".unicodeScalars.count)
        #expect(info?.fullName == "Nguyễn Văn Mẫu")
    }

    @Test func birthDateIsADateOrEmpty() {
        #expect(CitizenCard.parseQR("001099000001||Nguyễn Văn Mẫu|31121990")?.birthDate == "31/12/1990")
        #expect(CitizenCard.parseQR("001099000001||Nguyễn Văn Mẫu|31/12/1990")?.birthDate == "31/12/1990")
        #expect(CitizenCard.parseQR("001099000001||Nguyễn Văn Mẫu|1990")?.birthDate == "")
        #expect(CitizenCard.parseQR("001099000001||Nguyễn Văn Mẫu|ngày lạ")?.birthDate == "")
    }

    @Test func infoSurvivesJSON() throws {
        // Trạng thái gửi cho điện thoại và hồ sơ đơn lưu kiểu này: tên trường và tên nguồn không được tự đổi.
        let info = try #require(CitizenCard.parseQR(FakeCitizenCard.payload))
        let data = try JSONEncoder().encode(info)
        #expect(try JSONDecoder().decode(CitizenCardInfo.self, from: data) == info)
        let fields = try #require(JSONSerialization.jsonObject(with: data) as? [String: String])
        #expect(Set(fields.keys) == ["number", "fullName", "birthDate", "sex", "address", "source"])
        #expect(fields["source"] == "qr" && CitizenCardInfo.Source.text.rawValue == "text")
    }

    @Test func attemptsGoFromCheapToZoomed() throws {
        #expect(CitizenCard.qrAttempts(width: 1012, height: 638) == [.whole, .corner(2), .corner(3), .enlarged(2)])
        #expect(CitizenCard.qrAttempts(width: 2000, height: 1262) == [.whole, .corner(2), .corner(3), .enlarged(2)])
        #expect(CitizenCard.qrAttempts(width: 2400, height: 1800) == [.whole, .corner(2), .corner(3)], "ảnh lớn không phóng cả ảnh")
        // Ảnh chụp 12 MP: góc phóng 3× sẽ dài 6653 px, nên dừng ở mức vừa trần.
        let photo = CitizenCard.qrAttempts(width: 4032, height: 3024)
        try #require(photo.count == 3, "\(photo)")
        #expect(photo[1] == .corner(2))
        if case .corner(let scale) = photo[2] { #expect(scale > 2.6 && scale < 2.8) } else { Issue.record("\(photo)") }
        // Ảnh rất lớn: hai lượt phóng góc trùng nhau thì chỉ thử một, phóng dưới 1,5× thì bỏ.
        #expect(CitizenCard.qrAttempts(width: 6000, height: 4000).count == 2)
        #expect(CitizenCard.qrAttempts(width: 8000, height: 6000) == [.whole])
        #expect(CitizenCard.qrAttempts(width: 0, height: 0).isEmpty)
    }

    @Test func cornerIsTheTopRightOfThePhotoEnlarged() throws {
        // Ảnh trắng có ô đỏ ở phần tư phải trên. Vùng đem phóng là 55 % bên phải × 55 % phía trên: x 180…400, y 0…110 (gốc
        // trên trái), nên sau khi phóng 2× mép trái ô đỏ (x = 200) phải nằm ở x = 40 và mép dưới (y = 100) ở y = 200.
        let c = try #require(CGContext(data: nil, width: 400, height: 200, bitsPerComponent: 8, bytesPerRow: 0,
                                       space: CGColorSpace(name: CGColorSpace.sRGB)!, bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue))
        c.setFillColor(red: 1, green: 1, blue: 1, alpha: 1)
        c.fill(CGRect(x: 0, y: 0, width: 400, height: 200))
        // Core Graphics gốc dưới trái: phần tư phải trên là x ≥ 200, y ≥ 100.
        c.setFillColor(red: 1, green: 0, blue: 0, alpha: 1)
        c.fill(CGRect(x: 200, y: 100, width: 200, height: 100))
        let quarters = try #require(c.makeImage())
        let corner = try #require(CitizenCard.qrInput(quarters, attempt: .corner(2)))
        try #require(corner.width == 440 && corner.height == 220, "\(corner.width) × \(corner.height)")
        let at = FakeCitizenCard.pixels(corner)
        func isRed(_ x: Int, _ y: Int) -> Bool { at(x, y).r > 200 && at(x, y).g < 60 }
        func isWhite(_ x: Int, _ y: Int) -> Bool { at(x, y).g > 200 && at(x, y).b > 200 }
        #expect(isRed(400, 20) && isRed(50, 100) && isRed(300, 190), "ô đỏ đã phóng 2×")
        #expect(isWhite(30, 100), "bên trái mép x = 40 còn là nền trắng")
        #expect(isWhite(300, 210) && isWhite(10, 215), "dưới mép y = 200 là nền trắng")
        #expect(isRed(439, 0) && isWhite(0, 219) && isWhite(0, 110), "hàng điểm ảnh sát mép vẫn đúng màu, không có viền tối")
        let whole = try #require(CitizenCard.qrInput(quarters, attempt: .enlarged(2)))
        try #require(whole.width == 800 && whole.height == 400)
        let all = FakeCitizenCard.pixels(whole)
        #expect(all(600, 100).g < 60 && all(200, 100).g > 200 && all(600, 300).g > 200, "cả ảnh phóng 2×, không cắt")
    }
}

@Suite struct CitizenCardTextTests {
    @Test func nameOnTheLabelLine() {
        let info = CitizenCard.parseText(lines: ["CĂN CƯỚC CÔNG DÂN", "Số / No.: 001099000001", "Họ và tên / Full name: NGUYỄN VĂN MẪU",
                                                 "Ngày sinh / Date of birth: 01/01/1990"])
        #expect(info == CitizenCardInfo(number: "001099000001", fullName: "NGUYỄN VĂN MẪU", source: .text))
    }

    @Test func nameUnderTheLabel() {
        let info = CitizenCard.parseText(lines: ["Số / No.: 001099000001", "Họ và tên / Full name:", "NGUYỄN VĂN MẪU",
                                                 "Ngày sinh / Date of birth: 01/01/1990"])
        #expect(info?.fullName == "NGUYỄN VĂN MẪU" && info?.number == "001099000001" && info?.source == .text)
    }

    @Test func newCardLabel() {
        // Căn cước 2024: nhãn dài hơn, Vision hay tách phần tiếng Anh thành một dòng riêng nằm giữa nhãn và tên.
        let info = CitizenCard.parseText(lines: ["CĂN CƯỚC", "Số định danh cá nhân / Personal identification number: 001099000001",
                                                 "Họ, chữ đệm và tên khai sinh", "/ Full name", "NGUYỄN  VĂN MẪU"])
        #expect(info?.fullName == "NGUYỄN VĂN MẪU", "tên ở dòng thứ hai sau nhãn, khoảng trắng gộp lại")
        #expect(info?.number == "001099000001")
        #expect(CitizenCard.parseText(lines: ["HỌ TÊN:", "NGUYỄN VĂN MẪU"])?.fullName == "NGUYỄN VĂN MẪU")
        #expect(CitizenCard.parseText(lines: ["Full name", "NGUYỄN VĂN MẪU"])?.fullName == "NGUYỄN VĂN MẪU")
    }

    @Test func numberWithoutAName() {
        let info = CitizenCard.parseText(lines: ["CĂN CƯỚC CÔNG DÂN", "Số / No.: 0010 9900 0001", "Quốc tịch / Nationality: Việt Nam"])
        #expect(info == CitizenCardInfo(number: "001099000001", fullName: "", source: .text), "số có khoảng trắng vẫn đọc được")
    }

    @Test func nameWithoutANumber() {
        let info = CitizenCard.parseText(lines: ["Họ và tên / Full name:", "NGUYỄN VĂN MẪU"])
        #expect(info == CitizenCardInfo(number: "", fullName: "NGUYỄN VĂN MẪU", source: .text))
    }

    @Test func otherDigitsAreNotTheNumber() {
        #expect(CitizenCard.parseText(lines: ["Số: 123456789012"]) == nil, "không bắt đầu bằng 0")
        #expect(CitizenCard.parseText(lines: ["Số: 0010990000012"]) == nil, "13 chữ số")
        #expect(CitizenCard.parseText(lines: ["Số: 00109900000"]) == nil, "11 chữ số")
        #expect(CitizenCard.parseText(lines: ["IDVNM0990000017001099000001<<5"]) == nil, "dòng mã không phải ô số của mặt trước")
        #expect(CitizenCard.parseText(lines: ["Ngày sinh: 01/01/1990", "Có giá trị đến: 01/01/2030"]) == nil)
        #expect(CitizenCard.parseText(lines: []) == nil)
    }

    @Test func onlyAPrintedNameCounts() {
        // Sau nhãn mà không có dòng nào trông như họ tên in hoa thì bỏ trống, không lấy đại dòng kế.
        let label = "Họ và tên / Full name:"
        #expect(CitizenCard.parseText(lines: [label, "Ngày sinh / Date of birth: 01/01/1990", "Quốc tịch: Việt Nam"]) == nil)
        #expect(CitizenCard.parseText(lines: [label, "Nguyễn Văn Mẫu"]) == nil, "chữ thường: không phải dòng tên in trên thẻ")
        #expect(CitizenCard.parseText(lines: [label, "MẪU"]) == nil, "một từ")
        #expect(CitizenCard.parseText(lines: [label, "NGUYỄN VĂN MẪU 2"]) == nil, "có số")
        #expect(CitizenCard.parseText(lines: [label, "x", "y", "NGUYỄN VĂN MẪU"]) == nil, "dòng thứ ba sau nhãn là quá xa")
        #expect(CitizenCard.parseText(lines: ["NGUYỄN VĂN MẪU"]) == nil, "không có nhãn")
        #expect(CitizenCard.looksLikeName("NGUYỄN VĂN MẪu"), "một chữ thường do đọc sai vẫn trên 80 % chữ hoa")
    }

    @Test func codeLineGivesTheNumber() {
        #expect(CitizenCard.numberFromMRZ(lines: FakeCitizenCard.mrz) == "001099000001")
        #expect(CitizenCard.numberFromMRZ(lines: ["Ngày cấp: 01/01/2022", "IDVNM 0990000017 001099000001 << 5"]) == "001099000001",
                "khoảng trắng Vision chèn vào")
        #expect(CitizenCard.numberFromMRZ(lines: ["idvnm0990000017001099000001«5"]) == "001099000001")
        #expect(CitizenCard.numberFromMRZ(lines: ["IDVNM0990000017001099000001K5"]) == "001099000001", "dấu < bị đọc thành chữ")
    }

    @Test func codeLineOfTheWrongLength() {
        #expect(CitizenCard.numberFromMRZ(lines: ["IDVNM099000001700109900001<<5"]) == nil, "thiếu một số")
        #expect(CitizenCard.numberFromMRZ(lines: ["IDVNM09900000170010990000011<<5"]) == nil, "thừa một số")
        #expect(CitizenCard.numberFromMRZ(lines: ["IDVNM0990000017<<<<<<<<<<<<<<<"]) == nil)
        #expect(CitizenCard.numberFromMRZ(lines: ["9001011M4001019VNM<<<<<<<<<<<4", "NGUYEN<<VAN<MAU<<<<<<<<<<<<<<<"]) == nil)
        #expect(CitizenCard.numberFromMRZ(lines: ["IDVNM0990000017101099000001<<5"]) == nil, "số định danh không bắt đầu bằng 0")
        #expect(CitizenCard.numberFromMRZ(lines: []) == nil)
    }

    @Test func lettersReadForDigitsAreFixedOnlyWhenBothCopiesAgree() {
        #expect(CitizenCard.numberFromMRZ(lines: ["IDVNMO99OOOOO17OO1O99OOOOO1<<5"]) == "001099000001", "O thay cho 0 ở cả hai chỗ")
        #expect(CitizenCard.numberFromMRZ(lines: ["IDVNM0990000017001099000001<<S"]) == "001099000001", "số kiểm cuối dòng không dùng")
        #expect(CitizenCard.numberFromMRZ(lines: ["IDVNM09900000170010990000OI<<5"]) == "001099000001", "O và I")
        // Sửa xong mà chín số cuối không khớp chỗ in thứ nhất: không biết chỗ nào đúng.
        #expect(CitizenCard.numberFromMRZ(lines: ["IDVNM0990000017001099000OO7<<5"]) == nil)
        #expect(CitizenCard.numberFromMRZ(lines: ["IDVNM09900000170010990B0001<<5"]) == nil, "B thành 8 làm hai chỗ lệch nhau")
        #expect(CitizenCard.numberFromMRZ(lines: ["IDVNM0990000017001099X00001<<5"]) == nil, "chữ không giống số nào")
    }

    @Test func linesAreReadTopDownThenLeftToRight() {
        func line(_ text: String, x: CGFloat, y: CGFloat, height: CGFloat = 0.04) -> NameLine {
            NameLine(text: text, box: CGRect(x: x, y: y, width: 0.3, height: height))
        }
        // Hộp gốc dưới trái: y lớn là ở trên. Vision trả không theo thứ tự.
        let lines = [line("NGUYỄN VĂN MẪU", x: 0.3, y: 0.5, height: 0.06), line("Quốc tịch", x: 0.6, y: 0.305),
                     line("Họ và tên / Full name:", x: 0.3, y: 0.6), line("Giới tính", x: 0.3, y: 0.3),
                     line("Số / No.: 001099000001", x: 0.3, y: 0.7)]
        let ordered = CitizenCard.readingOrder(lines)
        #expect(ordered == ["Số / No.: 001099000001", "Họ và tên / Full name:", "NGUYỄN VĂN MẪU", "Giới tính", "Quốc tịch"])
        #expect(CitizenCard.parseText(lines: ordered)?.fullName == "NGUYỄN VĂN MẪU")
        // Nhãn và tên cùng hàng, tách thành hai ô: tên đứng ngay sau nhãn.
        let split = [line("NGUYỄN VĂN MẪU", x: 0.6, y: 0.602), line("Họ và tên:", x: 0.2, y: 0.6), line("CĂN CƯỚC", x: 0.3, y: 0.8)]
        #expect(CitizenCard.readingOrder(split) == ["CĂN CƯỚC", "Họ và tên:", "NGUYỄN VĂN MẪU"])
    }
}

/// Đọc bằng Vision trên thẻ giả. Chạy tuần tự: Vision chạy song song nhiều lượt dễ đỏ giả.
@Suite(.serialized) struct CitizenCardReadingTests {
    private let fromCode = CitizenCardInfo(number: FakeCitizenCard.number, fullName: FakeCitizenCard.name, birthDate: "01/01/1990",
                                           sex: "Nam", address: FakeCitizenCard.address, source: .qr)

    @Test func codeOnEitherPhoto() {
        // Thứ tự ảnh bất kỳ: mặt sau không có mã đứng trước cũng không cản.
        let info = CitizenCard.read(images: [FakeCitizenCard.back(), FakeCitizenCard.front()])
        #expect(info == fromCode, "\(String(describing: info))")
    }

    /// Mức nhòe nhỏ nhất (bước 0,1) mà Vision hết giải được mã trên ảnh thẻ nguyên, với mã dày như mã của thẻ thật (57 ô)
    /// và mỗi ô 3 px. Dò chứ không chốt sẵn, để các ca dưới không vỡ khi Vision đổi chút ít. Đo 11/11/2026: 1,3.
    private static let blurThePlainPhotoCannotRead: Double? = (8...25).map { Double($0) / 10 }.first {
        CitizenCard.qrInfo(in: FakeCitizenCard.front(qrModule: 3, blur: $0), attempt: .whole) == nil
    }

    /// Mã nhỏ và nhòe tới mức ảnh nguyên không giải được nữa: bước phóng vùng góc phải trên (cắt góc, phóng, làm nét) vẫn
    /// giải được, kể cả khi nhòe thêm 0,2. Đo 11/11/2026: phóng góc 2× và 3× đọc tới nhòe 1,7.
    @Test func denseSmallCodeNeedsTheZoomedCorner() throws {
        try #require(FakeCitizenCard.qrModules == 59, "57 ô và lề trắng mỗi bên một ô")
        let blur = try #require(Self.blurThePlainPhotoCannotRead, "ảnh nguyên đọc được mọi mức nhòe: không còn gì để chứng minh")
        #expect(blur > 0.8, "ảnh nguyên phải đọc được mã còn nét, không thì thẻ giả hỏng chứ không phải mã nhỏ")
        for extra in [0, 0.2] {
            let card = FakeCitizenCard.front(qrModule: 3, blur: blur + extra)
            #expect(CitizenCard.qrInfo(in: card, attempt: .corner(2)) == fromCode, "phóng 2×, nhòe \(blur + extra)")
            #expect(CitizenCard.qrInfo(in: card, attempt: .corner(3)) == fromCode, "phóng 3×, nhòe \(blur + extra)")
        }
        let card = FakeCitizenCard.front(qrModule: 3, blur: blur)
        #expect(CitizenCard.qrInfo(in: card, attempt: .whole) == nil)
        #expect(CitizenCard.read(images: [card]) == fromCode)
    }

    /// Ảnh gốc lớn hơn 2000 px không có lượt phóng cả ảnh: chỉ lượt phóng góc phải trên cứu được mã nhỏ.
    @Test func smallCodeInTheCornerOfALargePhoto() throws {
        let blur = try #require(Self.blurThePlainPhotoCannotRead) + 0.2
        let card = FakeCitizenCard.front(qrModule: 3, blur: blur)
        let c = try #require(CGContext(data: nil, width: 2400, height: 1600, bitsPerComponent: 8, bytesPerRow: 0,
                                       space: CGColorSpace(name: CGColorSpace.sRGB)!, bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue))
        c.setFillColor(red: 0.2, green: 0.2, blue: 0.22, alpha: 1)
        c.fill(CGRect(x: 0, y: 0, width: 2400, height: 1600))
        c.draw(card, in: CGRect(x: 2400 - 1012 - 80, y: 1600 - 638 - 80, width: 1012, height: 638))
        let photo = try #require(c.makeImage())
        #expect(CitizenCard.qrAttempts(width: photo.width, height: photo.height) == [.whole, .corner(2), .corner(3)])
        #expect(CitizenCard.qrInfo(in: photo, attempt: .whole) == nil, "nhòe \(blur)")
        #expect(CitizenCard.read(images: [photo]) == fromCode, "nhòe \(blur)")
    }

    @Test func printedTextWhenThereIsNoCode() {
        let info = CitizenCard.read(images: [FakeCitizenCard.front(qrModule: nil)])
        #expect(info == CitizenCardInfo(number: FakeCitizenCard.number, fullName: "NGUYỄN VĂN MẪU", source: .text),
                "\(String(describing: info))")
    }

    @Test func codeLineOnTheBackFillsInAMissingNumber() {
        let front = FakeCitizenCard.front(qrModule: nil, showsNumber: false)
        let info = CitizenCard.read(images: [front, FakeCitizenCard.back()])
        #expect(info == CitizenCardInfo(number: FakeCitizenCard.number, fullName: "NGUYỄN VĂN MẪU", source: .text),
                "\(String(describing: info))")
    }

    @Test func sidewaysCardIsReadInItsOwnReadingOrder() throws {
        let turned = try #require(ImageTools.rotated(FakeCitizenCard.front(qrModule: nil), degrees: 90))
        let info = CitizenCard.read(images: [turned])
        #expect(info?.number == FakeCitizenCard.number && info?.fullName == "NGUYỄN VĂN MẪU", "\(String(describing: info))")
    }

    @Test func nothingToRead() {
        #expect(CitizenCard.read(images: [FakeCitizenCard.blank()]) == nil)
        #expect(CitizenCard.read(images: []) == nil)
        #expect(CitizenCard.read(data: [Data("không phải ảnh".utf8)]) == nil)
    }

    @Test func photoDataIsDecodedFirst() {
        let info = CitizenCard.read(data: [Data([1, 2, 3]), FakeCitizenCard.jpeg(FakeCitizenCard.front())])
        #expect(info == fromCode)
    }
}
