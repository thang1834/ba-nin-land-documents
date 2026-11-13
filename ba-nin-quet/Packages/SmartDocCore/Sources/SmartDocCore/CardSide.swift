import Foundation

/// Mặt của thẻ căn cước nhận ra ngay lúc lưu trang, từ chính bằng chứng đã đo khi nhận chiều chữ. Dùng để tự đặt mặt
/// trước lên trước khi người dùng lỡ chụp mặt sau trước: bản in GT ghép hai mặt theo thứ tự trang, file xuất cũng vậy.
public enum CardSide: String, Codable, Sendable {
    /// Có ảnh chân dung.
    case front
    /// Có dòng mã máy đọc (`IDVNM…<<`).
    case back

    /// Chỉ trả về khi chắc: ảnh chân dung mà không có dòng mã là mặt trước, dòng mã mà không có ảnh chân dung là mặt sau.
    /// Có cả hai (trang dữ liệu hộ chiếu), có chữ của GCN, không có gì (CMND cũ mặt sau chỉ có vân tay) hay chưa đo thì nil.
    public init?(_ measure: OrientationMeasure?) {
        guard let measure, measure.gcnPhrases == 0 else { return nil }
        switch (measure.faces > 0, measure.codeLines > 0) {
        case (true, false): self = .front
        case (false, true): self = .back
        default: return nil
        }
    }

    /// Lời trên dòng trạng thái khi app vừa đổi chỗ hai mặt của một thẻ.
    public static let frontMovedNote = "Đã đưa mặt trước lên trước."
}

extension PagePayload {
    /// Mặt thẻ đo được lúc nhận chiều chữ; nil khi trang chưa qua `autoOriented()` hay không chắc.
    public var cardSide: CardSide? { CardSide(orientation) }
}

extension CaseRecord {
    /// Mặt trước chụp sau mặt sau của cùng một thẻ thì đặt lên trước. Thẻ đi theo cặp trang 1–2, 3–4…, nên chỉ xét cặp mà
    /// trang thứ hai nằm từ `start` trở đi (trang vừa thêm), trang đầu cặp đo chắc là mặt sau và trang thứ hai đo chắc là mặt
    /// trước. Không đụng gì khi người dùng đã tự sắp GT của hồ sơ, hay trang lưu từ trước khi có số đo mặt thẻ.
    /// Trả số cặp đã đổi.
    mutating func putCardFrontsFirst(newFrom start: Int) -> Int {
        guard gtOrderedByUser != true else { return 0 }
        var pages = gtPages, swapped = 0
        for second in stride(from: 1, to: pages.count, by: 2) where second >= start {
            guard pages[second - 1].cardSide == .back, pages[second].cardSide == .front else { continue }
            pages.swapAt(second - 1, second)
            swapped += 1
        }
        if swapped > 0 { gtPages = pages }
        return swapped
    }

    /// Bỏ trang GT từ chỉ số `first` (trong `count` trang) có làm lệch cặp mặt thẻ phía sau không. Bỏ trong cặp cuối, như
    /// trang vừa chụp hỏng hay "Bỏ trang vừa gửi" ngay sau khi app đổi chỗ, thì không: trang còn lại chờ mặt kia chụp lại.
    /// Bỏ ở cặp trước đó thì mọi trang sau dịch đi một, ghép sai cặp, nên app thôi tự sắp GT này.
    static func removalShiftsCardPairs(first: Int, count: Int) -> Bool {
        let last = count - 1
        return first - first % 2 < last - last % 2
    }
}
