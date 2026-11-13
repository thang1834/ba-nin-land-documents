import Testing
@testable import SmartDocCore

/// Họ tên app tự điền từ bản quét: hoa chữ cái đầu mỗi tiếng, dù chữ đọc được in hoa toàn bộ hay lẫn hoa thường.
struct PersonNameTests {
    @Test func scannedCapitalsBecomeCapitalInitials() {
        #expect(PersonName.capitalized("VŨ TRÍ PHƯƠNG") == "Vũ Trí Phương")
        #expect(PersonName.capitalized("NGUYỄN THỊ ĐÀO") == "Nguyễn Thị Đào")
        #expect(PersonName.capitalized("ngô đình bình") == "Ngô Đình Bình")
        #expect(PersonName.capitalized("NGUYỄN văn ÁN") == "Nguyễn Văn Án")
    }

    @Test func properCaseStaysAndSpacingIsTidied() {
        #expect(PersonName.capitalized("Nguyễn Văn Mẫu") == "Nguyễn Văn Mẫu")
        #expect(PersonName.capitalized("  lê   văn\tán ") == "Lê Văn Án")
        #expect(PersonName.capitalized("") == "")
    }

    /// Chữ đọc bằng Vision hay AI có thể ở dạng tổ hợp (chữ cái + dấu rời); kết quả luôn là dạng dựng sẵn như chữ gõ.
    @Test func decomposedMarksComeOutPrecomposed() {
        let decomposed = "PHA\u{323}M VA\u{306}N"
        #expect(PersonName.capitalized(decomposed) == "Phạm Văn")
        #expect(PersonName.capitalized(decomposed).unicodeScalars.count == "Phạm Văn".unicodeScalars.count)
    }
}
