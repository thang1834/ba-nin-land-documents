import Foundation

/// Giới tính in trên thẻ căn cước, đọc từ chính các dòng chữ Vision đã đọc lúc nhận chiều chữ (không đọc thêm lần nào). Dùng
/// để tự xếp thẻ của chồng lên trước thẻ của vợ, như thứ tự người đứng tên trên GCN.
public enum CardHolderSex: String, Codable, Sendable {
    case male
    case female

    /// Lời trên dòng trạng thái khi app vừa đổi chỗ hai thẻ.
    public static let husbandFirstNote = "Đã xếp thẻ chồng trước, vợ sau."

    /// Mặt trước in "Giới tính / Sex: Nam" (hay "Nữ"); mặt sau có dòng mã thứ hai `YYMMDD` + số kiểm + `M`/`F`. Hai nguồn
    /// trái nhau, hay không có nguồn nào (CMND cũ không in giới tính, ảnh mờ) thì nil: không đoán.
    static func read(_ lines: [String]) -> CardHolderSex? {
        var found = Set<CardHolderSex>()
        for (index, line) in lines.enumerated() {
            let next = index + 1 < lines.count ? lines[index + 1] : nil
            if let sex = fromLabel(line, next: next) ?? fromCodeLine(line) { found.insert(sex) }
        }
        return found.count == 1 ? found.first : nil
    }

    /// Chữ đứng sau nhãn "Giới tính" / "Sex" trên cùng dòng; Vision tách giá trị ra dòng riêng thì lấy dòng kế khi dòng ấy
    /// chỉ có đúng một chữ "Nam" / "Nữ".
    static func fromLabel(_ line: String, next: String? = nil) -> CardHolderSex? {
        let folded = DocumentKindGuess.folded(line)
        guard let label = folded.range(of: "gioi tinh") ?? folded.range(of: "sex") else { return nil }
        var rest = folded[label.upperBound...]
        // Cùng dòng thường có "Quốc tịch / Nationality: Việt Nam": cắt ở đó, kẻo chữ "Nam" của Việt Nam thành giới tính.
        for stop in ["quoc tich", "nationality", "ngay sinh", "date of birth"] {
            if let range = rest.range(of: stop) { rest = rest[..<range.lowerBound] }
        }
        let words = rest.split { !$0.isLetter }.map(String.init).filter { $0 != "sex" }
        if let word = words.first { return sex(word) }
        guard let next else { return nil }
        let alone = DocumentKindGuess.folded(next).split { !$0.isLetter }.map(String.init)
        return alone.count == 1 ? sex(alone[0]) : nil
    }

    private static func sex(_ word: String) -> CardHolderSex? {
        switch word {
        case "nam": return .male
        case "nu": return .female
        default: return nil
        }
    }

    /// Dòng mã thứ hai của thẻ (khổ TD1): 6 số ngày sinh, số kiểm, giới tính `M`/`F`, 6 số ngày hết hạn, số kiểm. Vision
    /// hay đọc số 0 thành chữ O. Dòng đầu (`IDVNM…`), dòng tên và dòng mã hộ chiếu không khớp khuôn này.
    static func fromCodeLine(_ line: String) -> CardHolderSex? {
        let code = Array(line.replacingOccurrences(of: " ", with: "").uppercased())
        guard code.count >= 15 else { return nil }
        func digit(_ c: Character) -> Bool { c.isASCII && (c.isNumber || c == "O") }
        guard code[0..<7].allSatisfy(digit), code[8..<15].allSatisfy(digit) else { return nil }
        switch code[7] {
        case "M": return .male
        case "F": return .female
        default: return nil
        }
    }
}

extension PagePayload {
    /// Giới tính đọc được trên trang thẻ lúc nhận chiều chữ; nil khi trang chưa qua `autoOriented()`, có chữ của GCN hay
    /// không đọc chắc.
    public var holderSex: CardHolderSex? {
        guard let orientation, orientation.gcnPhrases == 0 else { return nil }
        return orientation.sex
    }
}

extension CaseRecord {
    /// GT đúng hai thẻ (bốn trang, mỗi thẻ hai mặt) mà thẻ đầu của nữ, thẻ sau của nam: đổi chỗ hai thẻ để chồng đứng
    /// trước vợ. Ba người trở lên (hộ gia đình) thì không đoán được thứ tự nên để nguyên. Không đụng gì khi người dùng đã tự
    /// sắp GT, hay chưa đọc được giới tính của cả hai thẻ. Trả true khi đã đổi.
    mutating func putHusbandFirst() -> Bool {
        guard gtOrderedByUser != true, gtPages.count == 4 else { return false }
        guard Self.sex(ofCard: gtPages[0..<2]) == .female, Self.sex(ofCard: gtPages[2..<4]) == .male else { return false }
        gtPages = Array(gtPages[2..<4] + gtPages[0..<2])
        return true
    }

    /// Giới tính của một thẻ từ các mặt đã đọc được (mặt trước, dòng mã mặt sau); hai mặt trái nhau thì nil.
    static func sex(ofCard pages: ArraySlice<PageRecord>) -> CardHolderSex? {
        let read = Set(pages.compactMap(\.holderSex))
        return read.count == 1 ? read.first : nil
    }

    /// Các thẻ của GT theo cặp trang 1–2, 3–4…; cặp cuối thiếu một mặt vẫn tính là một thẻ.
    public var gtCards: [Range<Int>] {
        stride(from: 0, to: gtPages.count, by: 2).map { $0..<min($0 + 2, gtPages.count) }
    }
}
