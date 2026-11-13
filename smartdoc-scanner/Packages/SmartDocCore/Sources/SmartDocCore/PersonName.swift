import Foundation

/// Họ tên người viết hoa chữ cái đầu mỗi tiếng, các chữ còn lại thường: "NGUYỄN VĂN MẪU", "nguyễn văn mẫu" → "Nguyễn Văn Mẫu".
/// Là dạng mặc định của họ tên app tự điền từ bản quét (chữ in trên thẻ căn cước viết hoa toàn bộ, phiếu kê thửa đọc bằng AI)
/// và của họ tên dưới chữ ký. Chữ người dùng tự gõ thì app giữ nguyên.
public enum PersonName {
    public static func capitalized(_ text: String) -> String {
        let vietnamese = Locale(identifier: "vi_VN")
        return LandForm.tidy(text).split(separator: " ").map { word in
            let lower = word.lowercased(with: vietnamese)
            // Chữ cái đầu tiên của tiếng, kể cả khi tiếng mở bằng dấu ngoặc hay dấu nháy.
            guard let first = lower.firstIndex(where: \.isLetter) else { return lower }
            let next = lower.index(after: first)
            return lower[..<first] + lower[first..<next].uppercased(with: vietnamese) + lower[next...]
        }.joined(separator: " ")
    }
}
