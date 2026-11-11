import Foundation

/// Phần "đơn" của một hồ sơ đơn trong lô Đơn đăng ký đất đai: những gì người dùng đã gõ, địa bàn lúc gõ, thôn của hồ sơ và
/// chữ ký. Nằm trong manifest của lô như mọi thông tin khác của hồ sơ, nên gõ tới đâu lưu tới đó và mở lại app vẫn còn.
public struct LandFormRecord: Codable, Hashable, Sendable {
    /// Các ô của đơn. Ngày làm đơn chốt lúc tạo hồ sơ; "Kính gửi" và địa danh dòng ký lấy từ `locality` lúc dựng.
    public var form: LandForm
    /// Bản chụp địa bàn lúc làm đơn, để đơn đã làm không đổi khi người dùng sửa địa bàn về sau. Nil khi chưa chọn.
    public var locality: LandLocality?
    /// Thôn của hồ sơ: thư mục con khi xuất (`<thôn>/<mã>/`). Rỗng khi chưa chọn.
    public var hamlet: String
    /// Tên file PNG chữ ký trong thư mục trang của lô; nil khi chưa ký trên điện thoại.
    public var signature: String?

    public init(form: LandForm = LandForm(), locality: LandLocality? = nil, hamlet: String = "", signature: String? = nil) {
        self.form = form
        self.locality = locality
        self.hamlet = hamlet
        self.signature = signature
    }

    /// Thiếu khóa nào thì lấy mặc định, để hồ sơ đơn lưu từ bản trước vẫn mở được khi thêm trường mới.
    public init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        form = try c.decodeIfPresent(LandForm.self, forKey: .form) ?? LandForm()
        locality = try c.decodeIfPresent(LandLocality.self, forKey: .locality)
        hamlet = try c.decodeIfPresent(String.self, forKey: .hamlet) ?? ""
        signature = try c.decodeIfPresent(String.self, forKey: .signature)
    }

    /// Mã hồ sơ đơn "CHUACOGIAY_<mã xã>_<tờ>_<thửa>": tên hiển thị và tên file khi xuất. Nil khi chưa đủ mã xã, tờ, thửa.
    public var code: String? {
        guard let locality else { return nil }
        return form.caseCode(communeCode: locality.communeCode)
    }

    /// Tên hiện trong danh sách: mã khi đã đủ, không thì họ tên người kê khai để còn nhận ra đơn đang gõ dở.
    public var title: String {
        if let code { return code }
        let name = LandForm.tidy(form.fullName)
        return name.isEmpty ? "Đơn chưa có tên" : "Đơn · \(name)"
    }

    /// Thôn đã gọn khoảng trắng; rỗng khi chưa chọn.
    public var tidyHamlet: String { LandForm.tidy(hamlet) }

    /// Đủ để xuất: có mã và có thôn.
    public var isReady: Bool { code != nil && !tidyHamlet.isEmpty }

    /// Chưa có gì của người dùng: chưa gõ ô nào (xem `LandForm.isBlank`), chưa chọn thôn, chưa ký. Địa bàn không tính vì
    /// đơn mới mang sẵn địa bàn đã nhớ.
    public var isBlank: Bool { form.isBlank && tidyHamlet.isEmpty && signature == nil }

    /// Đơn như sẽ in: thêm "Kính gửi" và địa danh dòng ký theo địa bàn đã chụp.
    public var composed: LandForm {
        var filled = form
        filled.recipient = locality?.recipient ?? ""
        filled.place = locality?.place ?? ""
        return filled
    }
}

extension LandFormComposer {
    /// Dựng đơn của một hồ sơ đơn. `signature` là dữ liệu PNG của file chữ ký (người gọi đọc từ kho), `cards` là ảnh JPEG
    /// các mặt thẻ in kèm (để trống khi chỉ cần tờ đơn, như lúc xuất file đơn của hồ sơ).
    public static func compose(_ record: LandFormRecord, signature: Data? = nil, cards: [Data] = []) throws -> LandFormOutput {
        try compose(record.composed, signature: signature, cards: cards)
    }
}
