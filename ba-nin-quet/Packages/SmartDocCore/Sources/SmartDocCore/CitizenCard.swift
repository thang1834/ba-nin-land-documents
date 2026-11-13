import CoreGraphics
import CoreImage
import CoreImage.CIFilterBuiltins
import Foundation
import Vision

/// Họ tên và số đọc được trên thẻ căn cước, để điền sẵn Đơn đăng ký. Chỉ là gợi ý: người nhập đối chiếu với thẻ rồi mới in.
public struct CitizenCardInfo: Codable, Equatable, Sendable {
    public enum Source: String, Codable, Sendable {
        /// Mã QR của thẻ: đủ dấu, đủ số, đáng tin nhất.
        case qr
        /// Chữ in trên thẻ đọc bằng Vision: có thể thiếu ô, sai dấu.
        case text
    }

    /// Số định danh, 12 chữ số. Rỗng khi chỉ đọc được họ tên từ chữ in.
    public var number: String
    /// Có dấu, như trong mã QR ("Nguyễn Văn Mẫu") hay như in trên thẻ ("NGUYỄN VĂN MẪU"). Rỗng khi chỉ đọc được số.
    public var fullName: String
    /// "dd/MM/yyyy" hoặc "".
    public var birthDate: String
    public var sex: String
    public var address: String
    public var source: Source

    public init(number: String, fullName: String, birthDate: String = "", sex: String = "", address: String = "",
                source: Source) {
        self.number = number
        self.fullName = fullName
        self.birthDate = birthDate
        self.sex = sex
        self.address = address
        self.source = source
    }
}

/// Đọc họ tên và số trên thẻ căn cước: mã QR trước, không có thì chữ in. Chạy hoàn toàn trên máy bằng Vision.
public enum CitizenCard {
    // MARK: Mã QR

    /// Như `tach_qr`: "số|số cũ|họ tên|ddMMyyyy|giới tính|địa chỉ|ngày cấp". Cần ít nhất 3 phần, phần đầu đúng 12 chữ số,
    /// họ tên không trống. Ngày sinh 8 chữ số thành "dd/MM/yyyy"; dạng khác thì bỏ trống. Không phải mã của thẻ thì nil.
    public static func parseQR(_ payload: String) -> CitizenCardInfo? {
        let parts = payload.precomposedStringWithCanonicalMapping.components(separatedBy: "|").map(collapsed)
        guard parts.count >= 3, parts[0].count == 12, parts[0].allSatisfy(isDigit), !parts[2].isEmpty else { return nil }
        func part(_ index: Int) -> String { index < parts.count ? parts[index] : "" }
        return CitizenCardInfo(number: parts[0], fullName: parts[2], birthDate: birthDate(part(3)), sex: part(4),
                               address: part(5), source: .qr)
    }

    private static func birthDate(_ text: String) -> String {
        if text.count == 8, text.allSatisfy(isDigit) {
            return "\(text.prefix(2))/\(text.dropFirst(2).prefix(2))/\(text.suffix(4))"
        }
        // Thẻ nào ghi sẵn dấu gạch thì giữ; dạng lạ thì để người nhập gõ, không đưa chữ lạ vào ô ngày.
        let fields = text.split(separator: "/", omittingEmptySubsequences: false)
        let shaped = fields.count == 3 && fields.map(\.count) == [2, 2, 4] && fields.joined().allSatisfy(isDigit)
        return shaped ? text : ""
    }

    private static func isDigit(_ character: Character) -> Bool { ("0"..."9").contains(character) }

    /// Gộp khoảng trắng, bỏ khoảng trắng hai đầu.
    private static func collapsed(_ text: String) -> String {
        text.split(whereSeparator: \.isWhitespace).joined(separator: " ")
    }

    /// Một lượt thử giải mã QR trên một ảnh.
    enum QRAttempt: Equatable, Sendable {
        /// Ảnh nguyên.
        case whole
        /// Vùng góc phải trên, nơi in mã QR của thẻ gắn chip, phóng lên chừng này lần.
        case corner(CGFloat)
        /// Cả ảnh phóng lên chừng này lần.
        case enlarged(CGFloat)
    }

    /// Phần ảnh tính từ mép phải và mép trên được coi là góc có mã QR.
    static let cornerShare: CGFloat = 0.55
    /// Ảnh có cạnh dài tới mức này mới phóng cả ảnh; ảnh lớn hơn thì mã đã đủ to hoặc đã có lượt phóng góc.
    static let enlargeWholeUpTo = 2000
    /// Cạnh dài lớn nhất của ảnh đã phóng, để ảnh chụp 12 MP không thành ảnh trăm triệu điểm.
    static let largestZoomedEdge: CGFloat = 6000
    /// Phóng dưới mức này không thêm được gì so với ảnh nguyên.
    static let smallestZoom: CGFloat = 1.5

    /// Các lượt thử của một ảnh, rẻ trước: ảnh nguyên; góc phải trên phóng 2× rồi 3×; cả ảnh phóng 2× khi ảnh nhỏ. Mã QR
    /// của căn cước dày (chừng 57 ô mỗi cạnh): trên ảnh chụp mỗi ô chỉ còn chừng 3 px và nhòe thì Vision thường không
    /// giải được trên ảnh nguyên.
    static func qrAttempts(width: Int, height: Int) -> [QRAttempt] {
        guard width > 0, height > 0 else { return [] }
        var attempts: [QRAttempt] = [.whole]
        let corner = max(CGFloat(width), CGFloat(height)) * cornerShare
        for wanted in [2, 3] as [CGFloat] {
            let scale = min(wanted, largestZoomedEdge / corner)
            if scale >= smallestZoom, !attempts.contains(.corner(scale)) { attempts.append(.corner(scale)) }
        }
        if max(width, height) <= enlargeWholeUpTo { attempts.append(.enlarged(2)) }
        return attempts
    }

    private static let context = CIContext()

    /// Phóng một vùng ảnh (nil là cả ảnh) rồi làm nét. Làm nét kéo lại tương phản giữa ô đen và ô trắng đã nhòe vào nhau,
    /// là phần giúp nhiều nhất; phóng bằng Lanczos (giữ mép ô) cho Vision đọc được thêm một mức nhòe nữa. Đo trên thẻ giả,
    /// ô 2,2–3,2 px, nhòe 0,8–1,3 px, 216 ảnh: ảnh nguyên giải được 86, chỉ làm nét 153, chỉ phóng 3× 130, phóng 3× rồi
    /// làm nét 183.
    static func zoomed(_ image: CGImage, region: CGRect?, scale: CGFloat) -> CGImage? {
        guard let part = region == nil ? image : image.cropping(to: region!) else { return nil }
        let extent = CGRect(x: 0, y: 0, width: (CGFloat(part.width) * scale).rounded(),
                            height: (CGFloat(part.height) * scale).rounded())
        let resize = CIFilter.lanczosScaleTransform()
        // Kéo dài mép ra ngoài trước khi phóng và làm nét, không thì vùng trống ngoài ảnh hắt một viền tối vào mép.
        resize.inputImage = CIImage(cgImage: part).clampedToExtent()
        resize.scale = Float(scale)
        resize.aspectRatio = 1
        let sharpen = CIFilter.unsharpMask()
        sharpen.inputImage = resize.outputImage
        sharpen.radius = Float(1.35 * scale)
        sharpen.intensity = 2
        guard !extent.isEmpty, let output = sharpen.outputImage?.cropped(to: extent) else { return nil }
        return context.createCGImage(output, from: extent)
    }

    /// Ảnh đưa cho Vision ở một lượt thử. Vùng góc tính theo gốc trên trái của ảnh.
    static func qrInput(_ image: CGImage, attempt: QRAttempt) -> CGImage? {
        switch attempt {
        case .whole:
            return image
        case .corner(let scale):
            let width = (CGFloat(image.width) * cornerShare).rounded()
            let height = (CGFloat(image.height) * cornerShare).rounded()
            let region = CGRect(x: CGFloat(image.width) - width, y: 0, width: width, height: height)
            return zoomed(image, region: region, scale: scale)
        case .enlarged(let scale):
            return zoomed(image, region: nil, scale: scale)
        }
    }

    /// Thẻ đọc được từ mã QR ở một lượt thử; nil khi lượt đó không thấy mã của thẻ hay Vision lỗi.
    static func qrInfo(in image: CGImage, attempt: QRAttempt) -> CitizenCardInfo? {
        guard let input = qrInput(image, attempt: attempt) else { return nil }
        let request = VNDetectBarcodesRequest()
        request.symbologies = [.qr]
        let handler = VNImageRequestHandler(cgImage: input, orientation: .up, options: [:])
        guard (try? handler.perform([request])) != nil else { return nil }
        return (request.results ?? []).lazy.compactMap { $0.payloadStringValue.flatMap(parseQR) }.first
    }

    /// Lượt rẻ đi trước trên mọi ảnh rồi mới tới lượt phóng: thường có một ảnh giải được ngay.
    static func readQR(images: [CGImage]) -> CitizenCardInfo? {
        let plans = images.map { (image: $0, attempts: qrAttempts(width: $0.width, height: $0.height)) }
        for step in 0..<(plans.map(\.attempts.count).max() ?? 0) {
            for plan in plans where step < plan.attempts.count {
                if let info = qrInfo(in: plan.image, attempt: plan.attempts[step]) { return info }
            }
        }
        return nil
    }

    // MARK: Chữ in

    /// Số định danh trong một dòng đã bỏ khoảng trắng: đúng 12 chữ số, bắt đầu bằng 0 (mã tỉnh 001…096), không dính số
    /// khác ở hai đầu.
    private static let numberPattern = try! NSRegularExpression(pattern: "(?<![0-9])(0[0-9]{11})(?![0-9])")
    /// Nhãn ô họ tên trên dòng đã bỏ dấu: "Họ và tên", "Họ tên", "Họ, chữ đệm và tên (khai sinh)", "Full name".
    private static let nameLabelPattern =
        try! NSRegularExpression(pattern: "ho\\s*(va|,?\\s*chu\\s*dem\\s*va)?\\s*ten|full\\s*name")

    private static func matches(_ pattern: NSRegularExpression, _ text: String) -> String? {
        let range = NSRange(text.startIndex..., in: text)
        guard let found = pattern.firstMatch(in: text, range: range), let at = Range(found.range, in: text) else {
            return nil
        }
        return String(text[at])
    }

    /// Dòng trông như họ tên in trên thẻ: từ 2 từ, chỉ có chữ cái, từ 4 chữ cái, ít nhất 80 % là chữ hoa.
    static func looksLikeName(_ text: String) -> Bool {
        let letters = text.filter(\.isLetter)
        guard text.split(separator: " ").count >= 2, letters.count >= 4,
              text.allSatisfy({ $0.isLetter || $0 == " " }) else { return false }
        return Double(letters.filter(\.isUppercase).count) >= 0.8 * Double(letters.count)
    }

    /// Như `tach_chu`: các dòng chữ của mặt trước, theo thứ tự đọc. Số là 12 chữ số bắt đầu bằng 0 (bỏ khoảng trắng trong
    /// dòng). Họ tên đứng sau nhãn "Họ và tên" / "Họ, chữ đệm và tên" / "Full name": cùng dòng sau dấu ":" hoặc một trong
    /// hai dòng kế; giữ nguyên như in trên thẻ. Thiếu ô nào thì ô đó rỗng; không thấy gì thì nil.
    public static func parseText(lines: [String]) -> CitizenCardInfo? {
        let lines = lines.map(\.precomposedStringWithCanonicalMapping)
        var number = ""
        for line in lines {
            if let found = matches(numberPattern, String(line.filter { !$0.isWhitespace })) {
                number = found
                break
            }
        }
        var name = ""
        if let at = lines.firstIndex(where: { matches(nameLabelPattern, DocumentKindGuess.folded($0)) != nil }) {
            let line = lines[at]
            let sameLine = line.firstIndex(of: ":").map { String(line[line.index(after: $0)...]) } ?? ""
            name = ([sameLine] + lines[(at + 1)...].prefix(2)).map(collapsed).first(where: looksLikeName) ?? ""
        }
        guard !number.isEmpty || !name.isEmpty else { return nil }
        return CitizenCardInfo(number: number, fullName: name, source: .text)
    }

    /// Chữ cái Vision hay đọc thay cho chữ số ở vùng mã máy đọc.
    private static let digitLookalikes: [Character: Character] = ["O": "0", "Q": "0", "D": "0", "I": "1", "L": "1",
                                                                  "Z": "2", "S": "5", "B": "8"]

    /// Dòng đầu của vùng mã mặt sau (3 dòng 30 ký tự): "IDVNM" + 9 số + 1 số kiểm + 12 số định danh + "<<" + 1 số kiểm. Trả
    /// 12 số định danh, để bù khi mặt trước không đọc được số. Phần số phải dài đúng 22 ký tự. Thẻ in số hai lần (9 số cuối
    /// rồi đủ 12 số), nên khi phải sửa chữ thành số ("O" thành "0") thì chỉ nhận nếu hai chỗ khớp nhau; còn lại là nil.
    /// Tên không dấu ở dòng ba không dùng.
    public static func numberFromMRZ(lines: [String]) -> String? {
        for line in lines {
            let code = line.filter { !$0.isWhitespace }.uppercased()
                .replacingOccurrences(of: "«", with: "<<").replacingOccurrences(of: "‹", with: "<")
            guard code.hasPrefix("IDVNM") else { continue }
            // Phần số dừng ở ký tự đầu tiên không thể là số: thường là "<<", đôi khi Vision đọc dấu đó thành chữ khác.
            let field = code.dropFirst(5).prefix { isDigit($0) || digitLookalikes[$0] != nil }
            guard field.count == 22 else { continue }
            let fixed = String(field.map { digitLookalikes[$0] ?? $0 })
            let number = String(fixed.suffix(12))
            guard number.hasPrefix("0") else { continue }
            if fixed != String(field), number.suffix(9) != fixed.prefix(9) { continue }
            return number
        }
        return nil
    }

    /// Xếp các dòng Vision trả về theo thứ tự đọc: từ trên xuống, cùng hàng thì từ trái sang. Hộp 0...1, gốc dưới trái.
    /// `parseText` tìm tên ở "hai dòng kế" sau nhãn, nên thứ tự phải là thứ tự trên thẻ chứ không phải thứ tự Vision gặp.
    static func readingOrder(_ lines: [NameLine]) -> [String] {
        var rows: [[NameLine]] = []
        for line in lines.sorted(by: { $0.box.midY > $1.box.midY }) {
            if let anchor = rows.last?.first,
               abs(anchor.box.midY - line.box.midY) < 0.5 * min(anchor.box.height, line.box.height) {
                rows[rows.count - 1].append(line)
            } else {
                rows.append([line])
            }
        }
        return rows.flatMap { $0.sorted { $0.box.minX < $1.box.minX }.map(\.text) }
    }

    /// Các dòng chữ của một ảnh theo thứ tự đọc. Dùng lại lượt đọc của bộ đọc tên (`.accurate`, "vi-VT"): ảnh nằm ngang hay
    /// lộn ngược thì đọc lại theo chiều chữ, vì thứ tự dòng chỉ đúng theo chiều đọc thật. Nil khi Vision lỗi.
    static func textLines(in image: CGImage) -> [String]? {
        let input = fitted(image, maxEdge: HolderNameReader.maxEdge)
        guard let upright = HolderNameReader.recognize(input, orientation: .up) else { return nil }
        guard let turn = upright.turn else { return readingOrder(upright.lines) }
        return HolderNameReader.recognize(input, orientation: turn).map { readingOrder($0.lines) }
    }

    /// Thu ảnh lớn về cỡ đủ đọc chữ in; ảnh nhỏ hơn giữ nguyên.
    private static func fitted(_ image: CGImage, maxEdge: CGFloat) -> CGImage {
        let scale = maxEdge / CGFloat(max(image.width, image.height))
        guard scale < 1 else { return image }
        let width = Int((CGFloat(image.width) * scale).rounded()), height = Int((CGFloat(image.height) * scale).rounded())
        guard let space = CGColorSpace(name: CGColorSpace.sRGB),
              let ctx = CGContext(data: nil, width: width, height: height, bitsPerComponent: 8, bytesPerRow: 0,
                                  space: space, bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue) else { return image }
        ctx.interpolationQuality = .high
        ctx.draw(image, in: CGRect(x: 0, y: 0, width: width, height: height))
        return ctx.makeImage() ?? image
    }

    /// Chữ in của các ảnh: số và họ tên lấy ở ảnh đầu tiên đọc được từng thứ; thiếu số thì lấy từ dòng mã mặt sau.
    static func readText(images: [CGImage]) -> CitizenCardInfo? {
        var number = "", name = ""
        var codeNumber: String?
        for image in images {
            guard let lines = textLines(in: image) else { continue }
            let printed = parseText(lines: lines)
            if number.isEmpty { number = printed?.number ?? "" }
            if name.isEmpty { name = printed?.fullName ?? "" }
            if codeNumber == nil { codeNumber = numberFromMRZ(lines: lines) }
            if !number.isEmpty, !name.isEmpty { break }
        }
        if number.isEmpty { number = codeNumber ?? "" }
        guard !number.isEmpty || !name.isEmpty else { return nil }
        return CitizenCardInfo(number: number, fullName: name, source: .text)
    }

    // MARK: Đọc từ ảnh

    /// Đọc từ ảnh (mặt trước, mặt sau, ảnh gốc độ phân giải cao nếu có; thứ tự bất kỳ). Thử mã QR trước bằng Vision trên:
    /// ảnh nguyên; vùng góc phải trên (55 % bề rộng bên phải × 55 % bề cao phía trên) phóng 2× và 3×; cả ảnh phóng 2× khi
    /// cạnh dài không quá 2000. Không có QR thì đọc chữ in rồi `parseText` + `numberFromMRZ`. Nil khi không đọc được gì.
    /// Đồng bộ và nặng (mỗi ảnh vài lượt Vision): gọi ở hàng đợi nền.
    public static func read(images: [CGImage]) -> CitizenCardInfo? {
        readQR(images: images) ?? readText(images: images)
    }

    /// Như `read(images:)` cho dữ liệu ảnh (JPEG, PNG, HEIC), đã tính hướng ảnh ghi trong file. Dữ liệu không giải mã được
    /// thì bỏ qua.
    public static func read(data: [Data]) -> CitizenCardInfo? {
        read(images: data.compactMap { ImageTools.decode($0, maxEdge: decodeEdge) })
    }

    /// Đủ cho ảnh chụp 12 MP giữ nguyên cỡ: mã QR cần từng điểm ảnh.
    static let decodeEdge: CGFloat = 4096
}
