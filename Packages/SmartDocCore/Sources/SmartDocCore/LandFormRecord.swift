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

    /// Chưa có gì của người dùng: chưa gõ ô nào (xem `LandForm.isBlank`), chưa ký. Địa bàn và thôn không tính vì đơn mới
    /// mang sẵn địa bàn và thôn chọn lần trước; ô địa chỉ còn đúng là địa chỉ của thôn đó cũng không tính (app điền theo
    /// thôn). Nhờ vậy đơn mới mở ra rồi để đó vẫn được dọn, và xuất lô bỏ qua nó.
    public var isBlank: Bool {
        guard signature == nil else { return false }
        guard let locality, !tidyHamlet.isEmpty else { return form.isBlank }
        let filled = locality.address(hamlet: hamlet)
        func typed(_ address: String) -> String { LandForm.tidy(address) == filled ? "" : address }
        var own = form
        own.address = typed(own.address)
        own.parcel.address = typed(own.parcel.address)
        for index in own.parcels.indices { own.parcels[index].address = typed(own.parcels[index].address) }
        return own.isBlank
    }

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

extension LandLocality {
    /// Mã xã đã biết của địa bàn đang làm, theo "<tên xã>|<tên tỉnh>" viết thường. Đơn nhập từ file chỉ mang tên xã; có bảng
    /// này thì mã hồ sơ `CHUACOGIAY_<mã xã>_<tờ>_<thửa>` có ngay, không phải khai tay. Mã người dùng tự khai luôn thắng.
    static let knownCommuneCodes = ["cẩm lý|bắc ninh": "07519"]

    /// Mã xã đã biết cho địa bàn cùng tên; địa bàn có ghi tỉnh thì tỉnh cũng phải khớp. Nil khi không biết.
    public var knownCommuneCode: String? {
        func plain(_ text: String) -> String { LandForm.tidy(text).precomposedStringWithCanonicalMapping.lowercased() }
        let commune = plain(name)
        guard !commune.isEmpty else { return nil }
        var region = plain(province)
        for prefix in ["tỉnh ", "thành phố ", "tp. ", "tp "] where region.hasPrefix(prefix) {
            region = String(region.dropFirst(prefix.count))
            break
        }
        let matches = Self.knownCommuneCodes.filter { entry in
            let parts = entry.key.split(separator: "|", maxSplits: 1).map(String.init)
            return parts.first == commune && (region.isEmpty || parts.last == region)
        }
        // Tên xã trùng ở hai tỉnh mà địa bàn không ghi tỉnh: không đoán.
        return matches.count == 1 ? matches.first?.value : nil
    }

    /// Địa bàn này với mã xã đã biết khi ô mã còn trống; mã đã khai thì giữ nguyên.
    public var withKnownCommuneCode: LandLocality {
        guard LandForm.tidy(communeCode).isEmpty, let code = knownCommuneCode else { return self }
        var filled = self
        filled.communeCode = code
        return filled
    }
}
