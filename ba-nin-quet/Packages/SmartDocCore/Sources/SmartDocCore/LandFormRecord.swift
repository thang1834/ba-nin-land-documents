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
    /// Đất chia cho nhiều người: mỗi người một đơn nhưng cùng thửa đầu, nên cùng mã gốc. Đơn đứng trước để nil, các đơn
    /// sau mang 2, 3… và mã thêm " (2)", " (3)" như bên nhận hồ sơ đặt khi trùng tờ-thửa. Kho lô tự đánh mỗi lần đọc và
    /// ghi (`Batch.numberSameParcelForms`); người dùng không gõ số này.
    public var sameParcelNumber: Int?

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
        sameParcelNumber = try c.decodeIfPresent(Int.self, forKey: .sameParcelNumber)
    }

    /// Mã theo thửa đầu, chưa có hậu tố của đơn cùng thửa. Nil khi chưa đủ mã xã, tờ, thửa.
    public var parcelCode: String? {
        guard let locality else { return nil }
        return form.caseCode(communeCode: locality.communeCode)
    }

    /// Mã hồ sơ đơn "CHUACOGIAY_<mã xã>_<tờ>_<thửa>", thêm " (2)"… ở đơn sau của cùng thửa: tên hiển thị, tên thư mục và
    /// tên file khi xuất. Nil khi chưa đủ mã xã, tờ, thửa.
    public var code: String? {
        guard let parcelCode else { return nil }
        guard let sameParcelNumber, sameParcelNumber >= 2 else { return parcelCode }
        return "\(parcelCode) (\(sameParcelNumber))"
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

    /// Địa chỉ của thôn đã chọn theo địa bàn của đơn ("Thôn An Đức, Xã Cẩm Lý, Tỉnh Bắc Ninh"). Rỗng khi chưa có địa bàn
    /// hay thôn.
    public var hamletAddress: String {
        guard let locality, !tidyHamlet.isEmpty else { return "" }
        return locality.address(hamlet: hamlet)
    }

    /// Mẫu một thửa (đất ở, nông nghiệp một thửa) mà ô Địa chỉ thửa đất còn trống thì lấy `shared`, là địa chỉ chung của
    /// bảng thửa khi vừa đổi từ mẫu nhiều thửa. Không có `shared` thì lấy ô Địa chỉ của người sử dụng đất (mục 1), ô đó
    /// cũng trống thì địa chỉ của thôn. Ô đã có chữ, hay đơn đang ở mẫu nhiều thửa, thì để nguyên. Trả true khi đã điền.
    @discardableResult
    public mutating func fillParcelAddress(shared: String = "") -> Bool {
        guard !form.template.hasParcelTable, LandForm.tidy(form.parcel.address).isEmpty else { return false }
        let address = [shared, form.address, hamletAddress].first { !LandForm.tidy($0).isEmpty } ?? ""
        guard !address.isEmpty else { return false }
        form.parcel.address = address
        return true
    }

    /// Ô Địa chỉ của người sử dụng đất (mục 1) vừa đổi từ `old` (người dùng chốt 14/11/2026: địa chỉ thửa đất "theo Địa chỉ
    /// mục 1"): ở mẫu một thửa, ô Địa chỉ thửa đất còn trống hay còn đúng chữ cũ của ô mục 1 (đang chép theo, chưa sửa tay)
    /// thì chép chữ mới, có chọn thôn hay không. Ô đã sửa tay giữ nguyên. Trả true khi đã chép.
    @discardableResult
    public mutating func followHolderAddress(from old: String) -> Bool {
        guard !form.template.hasParcelTable, form.parcel.address != form.address,
              LandForm.isCopy(form.parcel.address, of: old) else { return false }
        form.parcel.address = form.address
        return true
    }

    /// Địa chỉ thửa (`LandForm.siteAddress`) vừa đổi từ `old` (người dùng 22/11/2026: "khi đổi địa chỉ thì nhớ cập nhật cho
    /// phiên nhé"): đúng bằng địa chỉ một thôn của địa bàn thì thôn của đơn đổi theo; địa chỉ gõ tay không khớp thôn nào thì
    /// giữ thôn đang chọn. Địa chỉ của chủ (mục 1) không quyết định thôn. Chỉ xét khi địa chỉ thửa vừa đổi: thôn tự chọn ở
    /// ô Thôn không bị kéo lại khi sửa ô khác. Trả true khi đã đổi thôn.
    @discardableResult
    public mutating func followSiteAddress(from old: String) -> Bool {
        guard form.siteAddress != old, let found = locality?.hamlet(at: form.siteAddress), found != hamlet else { return false }
        hamlet = found
        return true
    }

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

extension Batch {
    /// Đánh số các đơn cùng thửa đầu trong lô (đất chia cho nhiều người) để mỗi đơn một mã, tức một thư mục và một tên
    /// file khi xuất và tải lên. Đơn đứng trước giữ mã gốc, các đơn sau lấy số nhỏ nhất còn trống từ 2; số đã có được giữ,
    /// nên thêm hay sửa đơn khác không làm mã của đơn đã xuất đổi theo. Đơn không còn chung thửa với ai thì bỏ số. Ổ của
    /// Mac không phân biệt hoa thường, nên "12a" và "12A" tính là một thửa.
    mutating func numberSameParcelForms() {
        var groups: [String: [Int]] = [:]
        for index in cases.indices {
            guard let code = cases[index].form?.parcelCode else { continue }
            groups[code.lowercased(), default: []].append(index)
        }
        for index in cases.indices where cases[index].form?.sameParcelNumber != nil {
            let shared = cases[index].form?.parcelCode.map { groups[$0.lowercased(), default: []].count > 1 } ?? false
            if !shared { cases[index].form?.sameParcelNumber = nil }
        }
        for members in groups.values where members.count > 1 {
            func rank(_ index: Int) -> (Int, Int) { (cases[index].form?.sameParcelNumber ?? 1, index) }
            let ordered = members.sorted { rank($0) < rank($1) }
            cases[ordered[0]].form?.sameParcelNumber = nil
            var used: Set<Int> = [1]
            var unnumbered: [Int] = []
            for index in ordered.dropFirst() {
                if let number = cases[index].form?.sameParcelNumber, number >= 2, used.insert(number).inserted { continue }
                unnumbered.append(index)
            }
            var next = 2
            for index in unnumbered {
                while used.contains(next) { next += 1 }
                cases[index].form?.sameParcelNumber = next
                used.insert(next)
            }
        }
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
