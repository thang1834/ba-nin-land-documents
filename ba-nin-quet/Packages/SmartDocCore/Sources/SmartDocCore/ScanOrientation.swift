import CoreGraphics
import Foundation
import Vision

/// Kết quả đo chiều chữ của một trang: góc cần xoay thêm và mức chắc chắn, để dòng trạng thái và nhật ký nói được
/// vì sao trang đã xoay hay vẫn giữ nguyên.
public struct OrientationMeasure: Sendable, Equatable {
    /// Góc xoay thêm theo chiều kim đồng hồ để chữ đứng thẳng: 0, 90, 180 hoặc 270. Bằng 0 khi chưa chắc.
    public let rotation: Int
    /// Tổng phiếu đọc được (chữ cái × độ tin, cộng ảnh chân dung). Dưới `ScanOrientation.minimumVotes` là chưa đọc được.
    public let strength: Double
    /// Phần phiếu của hướng thắng trên tổng phiếu, 0 khi không có phiếu.
    public let share: Double
    /// Đủ phiếu và một hướng áp đảo. Không chắc thì trang giữ chiều đang thấy.
    public let isConfident: Bool
    /// Số ảnh chân dung thấy được (mặt trước thẻ căn cước, hộ chiếu).
    public let faces: Int
    /// Số dòng mã kiểu MRZ (`IDVNM…<<<`) ở mặt sau thẻ căn cước và trang dữ liệu hộ chiếu.
    public let codeLines: Int
    /// Số dòng có cụm từ chỉ thấy trên Giấy chứng nhận ("giấy chứng nhận", "sử dụng đất", "thửa đất"…). Tỷ lệ cạnh của tờ
    /// giấy sau nắn phối cảnh hay rơi vào vùng thẻ (đo 80 trang GCN một ngày: 1,43…1,59), nên chữ là bằng chứng chắc hơn.
    public let gcnPhrases: Int
    /// Số dòng có chữ tiếng Anh chỉ in trên thẻ căn cước, CMND mẫu mới ("Citizen Identity Card", "Full name", "Personal
    /// identification"…): GCN không có chữ tiếng Anh. Nhận được mặt thẻ cắt sẵn mất ảnh chân dung, không có dòng mã.
    public let cardPhrases: Int
    /// Giới tính in trên thẻ căn cước ("Giới tính: Nam", hay chữ `M`/`F` của dòng mã), nil khi không đọc chắc.
    public let sex: CardHolderSex?

    public init(rotation: Int, strength: Double, share: Double, isConfident: Bool, faces: Int = 0, codeLines: Int = 0,
                gcnPhrases: Int = 0, cardPhrases: Int = 0, sex: CardHolderSex? = nil) {
        self.rotation = rotation
        self.strength = strength
        self.share = share
        self.isConfident = isConfident
        self.faces = faces
        self.codeLines = codeLines
        self.gcnPhrases = gcnPhrases
        self.cardPhrases = cardPhrases
        self.sex = sex
    }
}

/// Đoán loại giấy của một trang từ chính bằng chứng đã đo khi nhận chiều chữ, để app tự xếp vào GCN hay GT mà không
/// bắt người dùng bấm chọn trước mỗi loại. Chữ của Giấy chứng nhận là GCN. Thẻ căn cước: ảnh chân dung (mặt trước),
/// dòng mã `<<<` (mặt sau), nhãn tiếng Anh in trên thẻ ("Citizen Identity Card", "Full name"…), hay tỷ lệ cạnh của thẻ
/// ID-1 (1,586); tờ A4/A3 mở (1,414) là GCN. Không chắc thì trả nil và giữ loại đang chọn.
public enum DocumentKindGuess {
    public struct Guess: Equatable, Sendable {
        public let kind: DocumentKind
        /// Lý do ngắn để nói trong thông báo: "chữ trên GCN", "ảnh chân dung", "dòng mã thẻ", "tỷ lệ thẻ", "tỷ lệ tờ giấy".
        public let reason: String
    }

    /// Tỷ lệ cạnh dài/ngắn của thẻ ID-1 với dung sai, và của tờ A4/A3 mở.
    public static let cardAspect: ClosedRange<Double> = 1.52...1.66
    public static let sheetAspect: ClosedRange<Double> = 1.25...1.48

    public static func guess(_ page: PagePayload) -> Guess? {
        if let measure = page.orientation {
            // Chữ của GCN xét trước: thẻ không bao giờ có, còn tờ GCN nằm xiên được nắn dài tới tỷ lệ thẻ (CIPerspectiveCorrection
            // kéo chiều rộng theo cạnh gần máy: tứ giác có cạnh phải ngắn hơn 12% biến tờ 1,40 thành 1,59).
            if measure.gcnPhrases > 0 { return Guess(kind: .gcn, reason: "chữ trên GCN") }
            if measure.faces > 0 { return Guess(kind: .gt, reason: "ảnh chân dung") }
            if measure.codeLines > 0 { return Guess(kind: .gt, reason: "dòng mã thẻ") }
            if measure.cardPhrases > 0 { return Guess(kind: .gt, reason: "chữ trên thẻ") }
        }
        // Tỷ lệ cạnh chỉ có nghĩa khi trang là chính tờ giấy đã cắt; ảnh giữ toàn khung mang tỷ lệ của camera.
        guard page.crop == .cropped, page.width > 0, page.height > 0 else { return nil }
        let aspect = Double(max(page.width, page.height)) / Double(min(page.width, page.height))
        if cardAspect.contains(aspect) { return Guess(kind: .gt, reason: "tỷ lệ thẻ") }
        if sheetAspect.contains(aspect) { return Guess(kind: .gcn, reason: "tỷ lệ tờ giấy") }
        return nil
    }

    /// Cụm từ chỉ có trên Giấy chứng nhận (bìa, trang thửa đất, trang thay đổi). So sau khi bỏ dấu, hoa thường và đ → d để
    /// chịu được lỗi dấu của Vision. Căn cước, CMND, hộ chiếu không có cụm nào trong này ("CMND số" trên GCN không tính).
    static let gcnPhrases = ["giấy chứng nhận", "sử dụng đất", "thửa đất", "sở hữu nhà ở", "gắn liền với đất",
                             "cơ sở pháp lý", "cơ quan có thẩm quyền", "thời hạn sử dụng"].map(Self.folded)

    static func isGCNPhrase(_ text: String) -> Bool {
        let line = folded(text)
        return gcnPhrases.contains { line.contains($0) }
    }

    /// Nhãn tiếng Anh in trên thẻ căn cước (mặt trước, mặt sau) mà Giấy chứng nhận không có.
    static let cardPhrases = ["citizen identity", "identity card", "socialist republic of viet nam", "full name",
                              "date of birth", "place of origin", "place of residence", "date of expiry",
                              "personal identification", "left index finger", "right index finger"].map(Self.folded)

    static func isCardPhrase(_ text: String) -> Bool {
        let line = folded(text)
        return cardPhrases.contains { line.contains($0) }
    }

    /// Hoa thường, bỏ dấu, đ thành d, gộp khoảng trắng.
    static func folded(_ text: String) -> String {
        text.folding(options: [.diacriticInsensitive, .caseInsensitive, .widthInsensitive], locale: nil)
            .replacingOccurrences(of: "đ", with: "d").replacingOccurrences(of: "Đ", with: "d")
            .split(whereSeparator: \.isWhitespace).joined(separator: " ")
    }

    /// Dòng mã máy đọc: toàn chữ hoa, số và `<`, dài; dòng đầu của căn cước chỉ có hai `<` cuối dòng (`…598<<0`).
    static func isCodeLine(_ text: String) -> Bool {
        let trimmed = text.replacingOccurrences(of: " ", with: "")
        guard trimmed.count >= 18, trimmed.filter({ $0 == "<" }).count >= 2 else { return false }
        return trimmed.allSatisfy { $0 == "<" || $0.isNumber || ($0.isUppercase && $0.isASCII) }
    }

    /// Như `guess`, thêm mã QR của thẻ căn cước (mặt trước thẻ gắn chip, mặt sau thẻ mẫu 2024) khi bằng chứng đã đo chưa
    /// đủ: ảnh thẻ cắt sẵn gửi qua Zalo mất nửa ảnh chân dung, không có dòng mã, giữ nguyên khung nên không xét tỷ lệ. Mã QR
    /// của GCN không phải mã căn cước nên không tính. Đọc QR mất vài lượt Vision: chỉ thử khi `guess` không chắc, gọi ở
    /// hàng đợi nền.
    public static func guessReadingCode(_ page: PagePayload) -> Guess? {
        if let known = guess(page) { return known }
        guard let image = ImageTools.decode(page.data, maxEdge: CitizenCard.decodeEdge),
              CitizenCard.readQR(images: [image]) != nil else { return nil }
        return Guess(kind: .gt, reason: "mã QR căn cước")
    }

    /// Loại giấy của từng trang nhập một lượt (ảnh có sẵn trong Ảnh, tệp ảnh) vào một hồ sơ mới, như khi chụp: trang đoán
    /// được theo nội dung đi theo đoán; trang không đoán được đi cùng loại với trang trước, trang đầu không đoán được là
    /// `first`.
    public static func kinds(_ guesses: [DocumentKind?], first: DocumentKind = .gcn) -> [DocumentKind] {
        var previous = first
        return guesses.map { guess in
            let kind = guess ?? previous
            previous = kind
            return kind
        }
    }
}

extension PagePayload {
    /// Đo chiều đọc trên bản xem nhỏ. Chỉ lưu góc xoay, giữ nguyên ảnh hoặc PDF gốc. Trang đã xoay rồi thì không đo lại.
    public func autoOriented() -> PagePayload {
        guard rotation == 0 else { return self }
        let maxEdge: CGFloat = 1600
        let image: CGImage?
        if fileExtension == "pdf" {
            guard let provider = CGDataProvider(data: data as CFData), let page = CGPDFDocument(provider)?.page(at: 1) else {
                return self
            }
            // Cùng phép vẽ với bản xem và bản xuất, đã tính /Rotate của trang nguồn.
            image = ImageTools.render(page: page, maxEdge: maxEdge)
        } else {
            image = ImageTools.decode(data, maxEdge: maxEdge)
        }
        guard let image else { return self }
        var page = self
        let measure = ScanOrientation.measure(image)
        page.orientation = measure
        page.rotation = measure.rotation
        return page
    }
}

enum ScanOrientation {
    /// Tổng phiếu tối thiểu: một dòng ba chữ cái đọc chắc là chưa đủ, tránh xoay tờ gần trắng theo một dấu lẻ.
    static let minimumVotes = 8.0
    /// Hướng thắng phải chiếm phần này của tổng phiếu; hai chiều chữ ngang nhau thì giữ nguyên.
    static let minimumShare = 0.72
    /// Phiếu của một ảnh chân dung đọc chắc, tính như 12 chữ cái: đủ tự quyết trên thẻ ít chữ, nhưng thua chữ trên trang thường.
    static let faceVote = 12.0

    static func correction(for image: CGImage) -> Int { measure(image).rotation }

    static func measure(_ image: CGImage) -> OrientationMeasure {
        let text = textVotes(image)
        var votes = text.votes
        let faces = faceVotes(image)
        for (quarter, vote) in faces { votes[quarter] += vote }
        let total = votes.reduce(0, +)
        // Trang trắng, sơ đồ có ít chữ hoặc hai chiều chữ ngang nhau: giữ chiều đang hiển thị.
        guard let best = votes.indices.max(by: { votes[$0] < votes[$1] }), total > 0 else {
            return OrientationMeasure(rotation: 0, strength: 0, share: 0, isConfident: false, faces: faces.count,
                                      codeLines: text.codeLines, gcnPhrases: text.gcnPhrases, cardPhrases: text.cardPhrases,
                                      sex: text.sex)
        }
        let share = votes[best] / total
        let confident = votes[best] >= minimumVotes && share >= minimumShare
        return OrientationMeasure(rotation: confident ? best * 90 : 0, strength: total, share: share, isConfident: confident,
                                  faces: faces.count, codeLines: text.codeLines, gcnPhrases: text.gcnPhrases,
                                  cardPhrases: text.cardPhrases, sex: text.sex)
    }

    /// Phiếu theo bốn hướng từ các dòng chữ Vision đọc được, kèm số dòng mã kiểu MRZ, số dòng có cụm từ của GCN, của thẻ và
    /// giới tính in trên thẻ. Vision trả góc của dòng kể cả khi chữ đang nằm ngang hoặc lộn ngược. Tọa độ Vision hướng lên: một
    /// dòng hướng lên cần xoay trang theo chiều kim đồng hồ.
    private static func textVotes(_ image: CGImage)
        -> (votes: [Double], codeLines: Int, gcnPhrases: Int, cardPhrases: Int, sex: CardHolderSex?) {
        let request = VNRecognizeTextRequest()
        request.recognitionLevel = .accurate
        request.recognitionLanguages = ["vi-VT", "en-US"]
        request.usesLanguageCorrection = false
        let handler = VNImageRequestHandler(cgImage: image, orientation: .up)
        guard (try? handler.perform([request])) != nil else { return ([0, 0, 0, 0], 0, 0, 0, nil) }
        var votes = [Double](repeating: 0, count: 4)
        var codeLines = 0, gcnPhrases = 0, cardPhrases = 0
        var lines: [String] = []
        for line in request.results ?? [] {
            guard let text = line.topCandidates(1).first, text.confidence >= 0.5 else { continue }
            lines.append(text.string)
            if DocumentKindGuess.isCodeLine(text.string) { codeLines += 1 }
            if DocumentKindGuess.isGCNPhrase(text.string) { gcnPhrases += 1 }
            if DocumentKindGuess.isCardPhrase(text.string) { cardPhrases += 1 }
            let letters = text.string.filter(\.isLetter).count
            guard letters >= 3 else { continue }
            let dx = (line.topRight.x - line.topLeft.x) * CGFloat(image.width)
            let dy = (line.topRight.y - line.topLeft.y) * CGFloat(image.height)
            guard dx.isFinite, dy.isFinite, hypot(dx, dy) > 1, let quarter = quarter(of: atan2(dy, dx)) else { continue }
            votes[quarter] += Double(min(letters, 24)) * Double(text.confidence)
        }
        return (votes, codeLines, gcnPhrases, cardPhrases, CardHolderSex.read(lines))
    }

    /// Ảnh chân dung trên giấy tờ tùy thân: Vision thấy mặt ở mọi chiều và báo góc nghiêng (dương là ngược kim đồng hồ),
    /// nên mặt nghiêng 90° nghĩa là trang cần xoay 90° theo chiều kim đồng hồ. Mặt quá nhỏ hay đọc không chắc thì bỏ qua.
    private static func faceVotes(_ image: CGImage) -> [(quarter: Int, vote: Double)] {
        portraitFaces(image).compactMap { face in
            guard let roll = face.roll?.doubleValue, let quarter = quarter(of: CGFloat(roll)) else { return nil }
            return (quarter, faceVote * Double(face.confidence))
        }
    }

    /// Mặt người đọc chắc trên ảnh (hướng `.up`): độ tin từ 0,7 và khung mặt chiếm từ 0,5 % ảnh. Dùng chung cho phiếu chiều
    /// chữ ở trên và cho vùng ảnh chân dung mà công thức làm rõ `color5` giữ nguyên. Khung là tọa độ chuẩn hóa của Vision,
    /// gốc dưới trái.
    static func portraitFaces(_ image: CGImage) -> [VNFaceObservation] {
        let request = VNDetectFaceRectanglesRequest()
        let handler = VNImageRequestHandler(cgImage: image, orientation: .up)
        guard (try? handler.perform([request])) != nil else { return [] }
        return (request.results ?? []).filter { $0.confidence >= 0.7 && $0.boundingBox.width * $0.boundingBox.height >= 0.005 }
    }

    /// Góc (radian, ngược kim đồng hồ) về một trong bốn hướng, nil khi lệch quá 22,5° so với mọi hướng.
    static func quarter(of angle: CGFloat) -> Int? {
        let quarter = Int((angle / (.pi / 2)).rounded())
        guard abs(angle - CGFloat(quarter) * .pi / 2) < .pi / 8 else { return nil }
        return ((quarter % 4) + 4) % 4
    }
}
