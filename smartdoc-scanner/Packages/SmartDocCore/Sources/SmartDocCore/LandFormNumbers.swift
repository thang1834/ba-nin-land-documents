import Foundation

/// Số trên đơn viết theo cách viết số của văn bản hành chính (Nghị định 30/2020/NĐ-CP): diện tích dùng dấu phẩy thập
/// phân và dấu chấm ngăn nghìn ("1.250,5"), số điện thoại nhóm bằng dấu chấm ("0912.345.678").
extension LandForm {
    /// Diện tích kiểu Việt Nam: "670.1" → "670,1", "1250.5" → "1.250,5", "1500" → "1.500". Đọc dấu như `parse_area` của
    /// ba-nin và `LandFormParcels.area` của app: có cả hai dấu thì dấu đứng sau là dấu thập phân; chỉ có dấu chấm ngăn
    /// đúng từng ba chữ số ("1.500", "12.345.678") là dấu nghìn; một dấu phẩy hay một dấu chấm còn lại là dấu thập phân.
    /// Phần lẻ giữ nguyên chữ số đã gõ, không làm tròn. Bỏ đơn vị "m2", "m²" gõ kèm vì mẫu đã in sẵn "m²". Chữ không phải
    /// một con số (có chữ, hai số, dấu mơ hồ như "1.2.3") thì chỉ gọn khoảng trắng như mọi ô khác.
    public static func areaText(_ text: String) -> String {
        let tidied = tidy(text)
        var plain = tidied
        if let unit = plain.range(of: #"\s*m\s*[2²]$"#, options: [.regularExpression, .caseInsensitive]) {
            plain.removeSubrange(unit)
        }
        guard let (whole, fraction) = areaParts(plain) else { return tidied }
        let significant = whole.drop { $0 == "0" }
        let digits = Array(significant.isEmpty ? "0" : significant)
        var grouped = ""
        for (index, digit) in digits.enumerated() {
            if index > 0, (digits.count - index) % 3 == 0 { grouped.append(".") }
            grouped.append(digit)
        }
        return fraction.isEmpty ? grouped : grouped + "," + fraction
    }

    /// Phần nguyên (chỉ chữ số, đã bỏ dấu nghìn) và phần lẻ của một diện tích; nil khi không phải một con số rõ ràng.
    private static func areaParts(_ text: String) -> (whole: String, fraction: String)? {
        guard let first = text.first, let last = text.last, first.isASCII, first.isNumber, last.isASCII, last.isNumber,
              text.allSatisfy({ $0.isASCII && ($0.isNumber || $0 == "." || $0 == ",") }) else { return nil }
        let dots = text.filter { $0 == "." }.count, commas = text.filter { $0 == "," }.count
        switch (dots, commas) {
        case (0, 0):
            return (text, "")
        case (_, 0) where isGrouped(text, by: ".", leadingZero: false):
            return (text.replacingOccurrences(of: ".", with: ""), "")
        case (1, 0):
            return split(text, at: ".", grouping: nil)
        case (0, 1):
            return split(text, at: ",", grouping: nil)
        case (0, _) where isGrouped(text, by: ",", leadingZero: false):
            return (text.replacingOccurrences(of: ",", with: ""), "")
        case (1..., 1...):
            let comma = text.lastIndex(of: ",")!, dot = text.lastIndex(of: ".")!
            return comma > dot ? split(text, at: ",", grouping: ".") : split(text, at: ".", grouping: ",")
        default:
            return nil
        }
    }

    /// Tách ở dấu thập phân duy nhất `mark`; phần nguyên phải đúng các nhóm ba chữ số ngăn bằng `grouping` (nếu có).
    private static func split(_ text: String, at mark: Character, grouping: Character?) -> (whole: String, fraction: String)? {
        let pieces = text.split(separator: mark, omittingEmptySubsequences: false)
        guard pieces.count == 2, !pieces[0].isEmpty, !pieces[1].isEmpty, pieces[1].allSatisfy(\.isNumber) else { return nil }
        let whole = String(pieces[0])
        guard let grouping else { return whole.allSatisfy(\.isNumber) ? (whole, String(pieces[1])) : nil }
        guard isGrouped(whole, by: grouping, leadingZero: true) else { return nil }
        return (whole.replacingOccurrences(of: String(grouping), with: ""), String(pieces[1]))
    }

    /// "1.250" hay "12.345.678": nhóm đầu một đến ba chữ số, sau đó từng nhóm đúng ba chữ số, có ít nhất một dấu ngăn.
    /// `leadingZero` false thì nhóm đầu không được bắt đầu bằng 0 ("0.500" là không phẩy năm, không phải năm trăm).
    private static func isGrouped(_ text: String, by mark: Character, leadingZero: Bool) -> Bool {
        let groups = text.split(separator: mark, omittingEmptySubsequences: false)
        guard groups.count > 1, let head = groups.first, (1...3).contains(head.count), head.allSatisfy(\.isNumber),
              leadingZero || head.first != "0" else { return false }
        return groups.dropFirst().allSatisfy { $0.count == 3 && $0.allSatisfy(\.isNumber) }
    }

    /// Số điện thoại nhóm bằng dấu chấm: di động mười số "0912.345.678" (4-3-3), máy bàn mười một số có mã vùng
    /// "024.3825.1234" (3-4-4). Đầu số "+84" hay "84" thành "0". Chỉ viết lại khi cả ô là đúng một số như vậy, gõ liền hay
    /// cách bằng dấu cách, chấm, gạch, ngoặc; ô có chữ, có hai số, hay số không theo hai dạng trên thì chỉ gọn khoảng trắng.
    public static func phoneText(_ text: String) -> String {
        let tidied = tidy(text)
        let marks = Set(" .-()")
        let body = tidied.hasPrefix("+") ? tidied.dropFirst() : Substring(tidied)
        guard !body.isEmpty, body.allSatisfy({ ($0.isASCII && $0.isNumber) || marks.contains($0) }) else { return tidied }
        var digits = body.filter(\.isNumber)
        if digits.hasPrefix("84"), digits.count == 11 || digits.count == 12 {
            digits = "0" + digits.dropFirst(2)
        } else if tidied.hasPrefix("+") {
            return tidied
        }
        guard digits.hasPrefix("0") else { return tidied }
        let sizes: [Int]
        switch digits.count {
        case 10 where !digits.hasPrefix("02"): sizes = [4, 3, 3]
        case 11 where digits.hasPrefix("02"): sizes = [3, 4, 4]
        default: return tidied
        }
        var groups: [String] = []
        var rest = Substring(digits)
        for size in sizes {
            groups.append(String(rest.prefix(size)))
            rest = rest.dropFirst(size)
        }
        return groups.joined(separator: ".")
    }
}
