import Foundation

// MARK: Mẫu đơn

/// Ba mẫu Word của Đơn đăng ký đất đai đi kèm gói. `rawValue` là mã mẫu dùng chung với bản Python.
public enum LandFormTemplate: String, Codable, CaseIterable, Sendable, Identifiable {
    case residential = "dat_o"
    case farmSingle = "nn1"
    case farmMulti = "nnN"

    public var id: String { rawValue }

    public var title: String {
        switch self {
        case .residential: return "Đất ở"
        case .farmSingle: return "Nông nghiệp 1 thửa"
        case .farmMulti: return "Nông nghiệp nhiều thửa"
        }
    }

    /// Tên file mẫu trong gói, không đuôi.
    public var resourceName: String {
        switch self {
        case .residential: return "dat-o"
        case .farmSingle: return "nn-1-thua"
        case .farmMulti: return "nn-nhieu-thua"
        }
    }

    /// Mẫu nhiều thửa không có ô của từng thửa mà kèm trang Danh sách các thửa đất.
    public var hasParcelTable: Bool { self == .farmMulti }

    /// Mã loại đất cố định của mẫu: đơn đất ở luôn là "Đất ở (ONT)", không chọn mã khác. Nil: người dùng chọn mã.
    public var fixedLandCode: String? { self == .residential ? "ONT" : nil }

    /// Đọc mẫu từ `Bundle.module`, thư mục con `LandForms`.
    public func templateData() throws -> Data {
        guard let url = Bundle.module.url(forResource: resourceName, withExtension: "docx", subdirectory: "LandForms"),
              let data = try? Data(contentsOf: url) else {
            throw LandFormError.missingTemplate(resourceName + ".docx")
        }
        return data
    }
}

// MARK: Dữ liệu của đơn

/// Một thửa đất trên đơn. Mọi ô là chữ người dùng gõ, giữ nguyên để in đúng như đã gõ (diện tích "250,5").
public struct LandParcel: Codable, Hashable, Sendable, Identifiable {
    public var id: UUID
    public var number: String
    public var sheet: String
    public var address: String
    public var area: String
    /// Mã loại đất, mã ghép "ODT+CLN" hoặc chữ gõ tay.
    public var landUse: String
    public var term: String
    public var origin: String

    public init(id: UUID = UUID(), number: String = "", sheet: String = "", address: String = "", area: String = "",
                landUse: String = "", term: String = "", origin: String = "") {
        self.id = id
        self.number = number
        self.sheet = sheet
        self.address = address
        self.area = area
        self.landUse = landUse
        self.term = term
        self.origin = origin
    }

    /// Thiếu khóa nào thì lấy giá trị mặc định, để đơn lưu từ bản cũ vẫn mở được khi thêm ô mới.
    public init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        self.init(id: try c.decodeIfPresent(UUID.self, forKey: .id) ?? UUID())
        number = try c.decodeIfPresent(String.self, forKey: .number) ?? ""
        sheet = try c.decodeIfPresent(String.self, forKey: .sheet) ?? ""
        address = try c.decodeIfPresent(String.self, forKey: .address) ?? ""
        area = try c.decodeIfPresent(String.self, forKey: .area) ?? ""
        landUse = try c.decodeIfPresent(String.self, forKey: .landUse) ?? ""
        term = try c.decodeIfPresent(String.self, forKey: .term) ?? ""
        origin = try c.decodeIfPresent(String.self, forKey: .origin) ?? ""
    }

    fileprivate var texts: [String] { [number, sheet, address, area, landUse, term, origin] }

    /// Không ô nào có chữ (sau khi gọn khoảng trắng).
    public var isBlank: Bool { texts.allSatisfy { LandForm.tidy($0).isEmpty } }
}

/// Các ô nhập của một Đơn đăng ký đất đai. Ô bỏ trống được in thành dòng chấm để người dân viết tay.
public struct LandForm: Codable, Hashable, Sendable {
    public var template: LandFormTemplate
    public var fullName: String
    public var idNumber: String
    public var address: String
    public var phone: String
    public var email: String
    /// Chữ của dòng (1), (2), (3) mục "Những giấy tờ nộp kèm theo".
    public var attachments: [String]
    /// Thửa của mẫu một thửa.
    public var parcel: LandParcel
    /// "Sử dụng từ thời điểm": chữ tự do ("1993" hay "15/10/1993").
    public var since: String
    /// Các thửa của mẫu nhiều thửa; dòng trống bị bỏ khi điền.
    public var parcels: [LandParcel]
    /// Chữ sau "Kính gửi:", ví dụ "Ủy ban nhân dân xã Cẩm Lý".
    public var recipient: String
    /// Địa danh dòng ký, ví dụ "Cẩm Lý".
    public var place: String
    public var day: Int
    public var month: Int
    public var year: Int

    public init(template: LandFormTemplate = .residential, date: Date = Date(),
                calendar: Calendar = Calendar(identifier: .gregorian)) {
        let parts = calendar.dateComponents([.day, .month, .year], from: date)
        self.template = template
        fullName = ""
        idNumber = ""
        address = ""
        phone = ""
        email = ""
        attachments = Self.defaultAttachments
        parcel = LandParcel()
        since = ""
        parcels = []
        recipient = ""
        place = ""
        day = parts.day ?? 1
        month = parts.month ?? 1
        year = parts.year ?? 2000
    }

    /// Thiếu khóa nào thì lấy giá trị của đơn mới (ngày là hôm nay).
    public init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        self.init(template: try c.decodeIfPresent(LandFormTemplate.self, forKey: .template) ?? .residential)
        fullName = try c.decodeIfPresent(String.self, forKey: .fullName) ?? fullName
        idNumber = try c.decodeIfPresent(String.self, forKey: .idNumber) ?? idNumber
        address = try c.decodeIfPresent(String.self, forKey: .address) ?? address
        phone = try c.decodeIfPresent(String.self, forKey: .phone) ?? phone
        email = try c.decodeIfPresent(String.self, forKey: .email) ?? email
        attachments = try c.decodeIfPresent([String].self, forKey: .attachments) ?? attachments
        parcel = try c.decodeIfPresent(LandParcel.self, forKey: .parcel) ?? parcel
        since = try c.decodeIfPresent(String.self, forKey: .since) ?? since
        parcels = try c.decodeIfPresent([LandParcel].self, forKey: .parcels) ?? parcels
        recipient = try c.decodeIfPresent(String.self, forKey: .recipient) ?? recipient
        place = try c.decodeIfPresent(String.self, forKey: .place) ?? place
        day = try c.decodeIfPresent(Int.self, forKey: .day) ?? day
        month = try c.decodeIfPresent(Int.self, forKey: .month) ?? month
        year = try c.decodeIfPresent(Int.self, forKey: .year) ?? year
    }

    /// Ba dòng giấy tờ nộp kèm của đơn mới: dòng (1) ghi sẵn "CCCD".
    static let defaultAttachments = ["CCCD", "", ""]

    // Ô bỏ trống là dòng chấm cho người dân viết tay. Dòng nào có ô trống cũng phải vừa MỘT dòng chữ 13 pt của bản in (người
    // dùng 11/11/2026 bên ba-nin, dòng Điện thoại + Hộp thư: "thu gọn 1 line thôi"): vùng chữ 165 mm trừ lùi đầu dòng 1 cm, chừa
    // 8 pt. Mỗi dấu "…" rộng 13 pt.

    /// Ô dài bỏ trống: họ tên, địa chỉ, nguồn gốc, nơi nhận. Dòng chật nhất: "e) Nguồn gốc sử dụng đất (9): ".
    public static let longBlank = String(repeating: "…", count: 20)
    /// Ô ngắn bỏ trống: thửa, tờ, thời hạn, địa danh, tổng số thửa.
    public static let shortBlank = String(repeating: "…", count: 8)
    /// Số CCCD bỏ trống: sau nhãn dài "b) Giấy tờ nhân thân/pháp nhân (3): CCCD ".
    public static let idBlank = String(repeating: "…", count: 15)
    /// Điện thoại, hộp thư điện tử bỏ trống: hai ô cùng một dòng "d)", kể cả khi đã có số điện thoại.
    public static let contactBlank = String(repeating: "…", count: 5)
    /// Diện tích, mã loại đất, thời điểm bỏ trống: mỗi dòng có hai ô như vậy ("c) Diện tích (6): … m²; … sử dụng riêng: … m²",
    /// "d) Đang sử dụng/quản lý vào mục đích (7): Đất ở (…), từ thời điểm: …").
    public static let narrowBlank = String(repeating: "…", count: 3)
    /// Dòng giấy tờ nộp kèm bỏ trống, dài như dòng (2), (3) của mẫu: vừa một dòng chữ 13 pt sau chỗ lùi đầu dòng.
    public static let dotLine = String(repeating: ".", count: 120)

    /// Ô `text` đang chép theo ô `source`: còn trống, hay còn đúng chữ của ô đó (không kể khoảng trắng thừa). Ô có chữ khác
    /// là người dùng đã sửa tay, không chép đè.
    public static func isCopy(_ text: String, of source: String) -> Bool {
        let text = tidy(text)
        return text.isEmpty || text == tidy(source)
    }

    /// Chữ gõ → dạng NFC, gộp khoảng trắng, bỏ khoảng trắng hai đầu. Ký tự điều khiển (dán từ nơi khác) thành dấu cách:
    /// file Word là XML, không nhận các ký tự đó, để lại thì Word từ chối mở cả đơn.
    public static func tidy(_ text: String) -> String {
        var words: [String] = []
        var word = String.UnicodeScalarView()
        for scalar in text.precomposedStringWithCanonicalMapping.unicodeScalars {
            let breaks = scalar.properties.isWhitespace || scalar.properties.generalCategory == .control
                || scalar == "\u{FFFE}" || scalar == "\u{FFFF}"
            if !breaks {
                word.append(scalar)
            } else if !word.isEmpty {
                words.append(String(word))
                word = String.UnicodeScalarView()
            }
        }
        if !word.isEmpty { words.append(String(word)) }
        return words.joined(separator: " ")
    }

    /// Mã loại đất gõ thường thành chữ hoa, mã ghép bỏ khoảng trắng quanh dấu + như trên GCN ("odt + cln" → "ODT+CLN").
    /// Chữ không phải mã ("Đất ở + vườn") giữ nguyên.
    public static func landCode(_ text: String) -> String {
        let tidied = tidy(text)
        let parts = tidied.split(separator: "+", omittingEmptySubsequences: false)
            .map { $0.trimmingCharacters(in: .whitespaces) }
        let isCode = parts.allSatisfy { part in
            (2...4).contains(part.unicodeScalars.count)
                && part.unicodeScalars.allSatisfy { $0.isASCII && $0.properties.isAlphabetic }
        }
        return isCode ? parts.joined(separator: "+").uppercased() : tidied
    }

    /// Các thửa không trống của mẫu nhiều thửa.
    public var filledParcels: [LandParcel] { parcels.filter { !$0.isBlank } }

    /// Địa chỉ thửa quyết định thôn của đơn: mẫu một thửa là ô Địa chỉ thửa đất, mẫu nhiều thửa là dòng thửa đầu có dữ liệu.
    public var siteAddress: String { template.hasParcelTable ? (filledParcels.first?.address ?? "") : parcel.address }

    private static func filled(_ text: String, or blank: String = longBlank) -> String {
        let tidied = tidy(text)
        return tidied.isEmpty ? blank : tidied
    }

    /// Bảng thay ô `{{…}}` của mẫu đang chọn; khóa có cả dấu ngoặc nhọn. Họ tên in hoa, ô trống thành dòng chấm.
    public func placeholders() -> [String: String] {
        var values = [
            "{{HO_TEN}}": Self.filled(fullName).uppercased(),
            "{{SO_CCCD}}": Self.filled(idNumber, or: Self.idBlank),
            "{{DIA_CHI_CHU}}": Self.filled(address),
            "{{DIEN_THOAI}}": Self.filled(Self.phoneText(phone), or: Self.contactBlank),
            "{{EMAIL}}": Self.filled(email, or: Self.contactBlank),
            "{{DIA_DANH}}": Self.filled(place, or: Self.shortBlank),
            // Ngày nhỏ hơn 10 và tháng 1, 2 ghi thêm số 0 phía trước, như ngày tháng của văn bản hành chính.
            "{{NGAY}}": day < 10 ? "0\(day)" : String(day),
            "{{THANG}}": month < 3 ? "0\(month)" : String(month),
            "{{NAM}}": String(year),
        ]
        if template.hasParcelTable {
            let count = filledParcels.count
            values["{{SO_LUONG_THUA}}"] = count > 0 ? String(count) : Self.shortBlank
        } else {
            let code = template.fixedLandCode ?? Self.landCode(parcel.landUse)
            values["{{SO_THUA}}"] = Self.filled(parcel.number, or: Self.shortBlank)
            values["{{SO_TO}}"] = Self.filled(parcel.sheet, or: Self.shortBlank)
            values["{{DIA_CHI_THUA}}"] = Self.filled(parcel.address)
            values["{{DIEN_TICH}}"] = Self.filled(Self.areaText(parcel.area), or: Self.narrowBlank)
            values["{{LOAI_DAT}}"] = code.isEmpty ? Self.narrowBlank : code
            values["{{THOI_DIEM}}"] = Self.filled(since, or: Self.narrowBlank)
            values["{{THOI_HAN}}"] = Self.filled(parcel.term, or: Self.shortBlank)
            values["{{NGUON_GOC}}"] = Self.filled(parcel.origin)
        }
        return values
    }

    private static let unsafeInFileName = try! NSRegularExpression(pattern: #"[\\/:*?"<>|]+"#)

    /// Chữ dùng được trong tên file trên cả Windows: ký tự cấm thành "_", khoảng trắng thành "_".
    private static func fileNamePart(_ text: String) -> String {
        let tidied = tidy(text)
        let range = NSRange(tidied.startIndex..., in: tidied)
        return unsafeInFileName.stringByReplacingMatches(in: tidied, range: range, withTemplate: "_")
            .trimmingCharacters(in: .whitespaces)
            .replacingOccurrences(of: " ", with: "_")
    }

    /// Tên file của đơn, không kèm đuôi: "Don_<tên>_To<tờ>_Thua<thửa>", mẫu nhiều thửa "Don_<tên>_<n>_thua".
    public var fileStem: String {
        let person = Self.fileNamePart(fullName)
        let name = person.isEmpty ? "dang_ky" : person
        if template.hasParcelTable { return "Don_\(name)_\(filledParcels.count)_thua" }
        let sheet = Self.fileNamePart(parcel.sheet), number = Self.fileNamePart(parcel.number)
        return sheet.isEmpty || number.isEmpty ? "Don_\(name)" : "Don_\(name)_To\(sheet)_Thua\(number)"
    }

    private static let caseCodePattern = try! NSRegularExpression(
        pattern: #"^CHUACOGIAY_([0-9]{5})_([0-9]{1,5}[a-zA-Z]?)_([0-9]{1,5}[a-zA-Z]?)(?: \([0-9]{1,3}\))?$"#)

    /// Mã hồ sơ của đơn chưa có GCN: "CHUACOGIAY_<mã xã>_<tờ>_<thửa>"; mẫu nhiều thửa lấy thửa đầu không trống. Nil khi
    /// thiếu mã xã, tờ hay thửa, hoặc tờ / thửa không phải số (tối đa 5 chữ số, thêm được một chữ cái): mã đó là tên thư
    /// mục và tên file của hồ sơ, bước đọc đơn về sau chỉ nhận đúng dạng này.
    public func caseCode(communeCode: String) -> String? {
        let first = template.hasParcelTable ? filledParcels.first : parcel
        let commune = Self.tidy(communeCode)
        let sheet = Self.tidy(first?.sheet ?? ""), number = Self.tidy(first?.number ?? "")
        guard !commune.isEmpty, !sheet.isEmpty, !number.isEmpty else { return nil }
        let code = "CHUACOGIAY_\(commune)_\(sheet)_\(number)"
        return Self.isCaseCode(code) ? code : nil
    }

    /// Chữ có đúng dạng mã hồ sơ của đơn "CHUACOGIAY_<mã xã 5 số>_<tờ>_<thửa>" không, kể cả hậu tố " (2)" của đơn sau cùng
    /// thửa (`LandFormRecord.sameParcelNumber`). Dùng để nhận ra file và thư mục của một đơn ("CHUACOGIAY_09876_7_10_GCN.pdf",
    /// "CHUACOGIAY_09876_7_10 (2)_GCN.pdf") giữa các file đặt tên theo số seri.
    public static func isCaseCode(_ text: String) -> Bool {
        caseCodePattern.firstMatch(in: text, range: NSRange(text.startIndex..., in: text)) != nil
    }

    /// Chưa gõ gì vào đơn. Những thứ app tự đặt cho đơn mới không tính: mẫu, ngày, dòng "CCCD" của giấy tờ nộp kèm, mã
    /// loại đất chọn sẵn theo địa bàn, "Kính gửi" và địa danh dòng ký. Chỉ xét các ô mà mẫu đang chọn in ra.
    public var isBlank: Bool {
        guard [fullName, idNumber, address, phone, email, since].allSatisfy({ Self.tidy($0).isEmpty }) else { return false }
        let lines = attachments.map(Self.tidy).filter { !$0.isEmpty }
        guard lines.isEmpty || lines == Self.defaultAttachments.filter({ !$0.isEmpty }) else { return false }
        func untyped(_ parcel: LandParcel) -> Bool {
            var typed = parcel
            typed.landUse = ""
            return typed.isBlank
        }
        return template.hasParcelTable ? parcels.allSatisfy(untyped) : untyped(parcel)
    }

    /// Chữ người dùng gõ có "{{" hay "}}" ở bất kỳ ô nào: trùng dấu của ô giữ chỗ trong mẫu Word, điền vào sẽ làm
    /// hỏng việc thay ô.
    public var containsBraces: Bool {
        let texts = [fullName, idNumber, address, phone, email, since, recipient, place] + attachments + parcel.texts
            + parcels.flatMap(\.texts)
        return texts.contains { $0.contains("{{") || $0.contains("}}") }
    }
}

// MARK: Địa bàn

/// Địa bàn đang làm: cho chữ "Kính gửi", địa danh dòng ký, địa chỉ theo thôn và mã xã của mã hồ sơ.
public struct LandLocality: Codable, Hashable, Sendable, Identifiable {
    public enum Level: String, Codable, CaseIterable, Sendable {
        case commune = "Xã"
        case ward = "Phường"
        case special = "Đặc khu"
    }

    public var id: UUID
    public var level: Level
    /// Tên không kèm cấp: "Cẩm Lý".
    public var name: String
    /// Người dùng gõ cả chữ Tỉnh / Thành phố: "Tỉnh Bắc Ninh".
    public var province: String
    /// Mã đơn vị hành chính cấp xã, 5 chữ số; có thể trống.
    public var communeCode: String
    /// Tên thôn, không kèm chữ Thôn: "An Đức".
    public var hamlets: [String]

    public init(id: UUID = UUID(), level: Level = .commune, name: String = "", province: String = "",
                communeCode: String = "", hamlets: [String] = []) {
        self.id = id
        self.level = level
        self.name = name
        self.province = province
        self.communeCode = communeCode
        self.hamlets = hamlets
    }

    /// Thiếu khóa nào thì lấy giá trị mặc định, để địa bàn lưu từ bản cũ vẫn đọc được.
    public init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        self.init(id: try c.decodeIfPresent(UUID.self, forKey: .id) ?? UUID())
        level = try c.decodeIfPresent(Level.self, forKey: .level) ?? .commune
        name = try c.decodeIfPresent(String.self, forKey: .name) ?? ""
        province = try c.decodeIfPresent(String.self, forKey: .province) ?? ""
        communeCode = try c.decodeIfPresent(String.self, forKey: .communeCode) ?? ""
        hamlets = try c.decodeIfPresent([String].self, forKey: .hamlets) ?? []
    }

    /// "Xã Cẩm Lý"; tên trống thì trống.
    public var title: String {
        let name = LandForm.tidy(name)
        return name.isEmpty ? "" : "\(level.rawValue) \(name)"
    }

    /// "Ủy ban nhân dân xã Cẩm Lý": cấp viết thường như trên đơn; tên trống thì trống.
    public var recipient: String {
        let name = LandForm.tidy(name)
        return name.isEmpty ? "" : "Ủy ban nhân dân \(level.rawValue.lowercased()) \(name)"
    }

    /// Địa danh dòng ký: "Cẩm Lý".
    public var place: String { LandForm.tidy(name) }

    /// Phường chia tổ dân phố; xã và đặc khu chia thôn.
    public var hamletPrefix: String { level == .ward ? "Tổ dân phố" : "Thôn" }

    /// Tên gọi của thôn, tổ dân phố ở các vùng. Thôn gõ sẵn một trong các chữ này thì đã đủ, không thêm tiền tố nữa.
    private static let hamletWords = [
        "thôn", "xóm", "làng", "ấp", "bản", "buôn", "tổ dân phố", "tdp", "tổ", "khu phố", "khu", "khối", "khóm", "tiểu khu",
    ]

    private static func hasHamletWord(_ hamlet: String) -> Bool {
        let lowered = hamlet.lowercased()
        // "TDP3", "TDP.3" viết liền.
        if lowered.hasPrefix("tdp"), let next = lowered.dropFirst(3).first, next.isNumber || next == "." { return true }
        return hamletWords.contains { lowered == $0 || lowered.hasPrefix($0 + " ") }
    }

    /// "Thôn An Đức, Xã Cẩm Lý, Tỉnh Bắc Ninh"; phần nào trống thì bỏ.
    public func address(hamlet: String) -> String {
        var hamlet = LandForm.tidy(hamlet)
        if !hamlet.isEmpty, !Self.hasHamletWord(hamlet) { hamlet = "\(hamletPrefix) \(hamlet)" }
        return [hamlet, title, LandForm.tidy(province)].filter { !$0.isEmpty }.joined(separator: ", ")
    }

    /// Địa chỉ của mọi thôn, theo đúng thứ tự và số lượng của `hamlets`.
    public var addresses: [String] { hamlets.map(address(hamlet:)) }

    /// Thôn có địa chỉ đúng bằng `text` (không kể khoảng trắng thừa); nil khi không khớp thôn nào.
    public func hamlet(at text: String) -> String? {
        let typed = LandForm.tidy(text)
        return hamlets.first { address(hamlet: $0) == typed }
    }
}

// MARK: Danh mục gợi ý

public struct LandUseCode: Codable, Equatable, Sendable, Identifiable {
    public let code: String
    public let name: String
    public var id: String { code }

    public init(code: String, name: String) {
        self.code = code
        self.name = name
    }
}

/// Gợi ý cho ô Mục đích sử dụng, Thời hạn, Nguồn gốc. Ô nào cũng gõ được chữ khác.
public enum LandUseCatalog {
    private static let bundled: (farm: [LandUseCode], residential: [LandUseCode]) = {
        guard let url = Bundle.module.url(forResource: "land-classification-codes", withExtension: "json",
                                          subdirectory: "LandForms"),
              let data = try? Data(contentsOf: url) else { return ([], []) }
        return groups(json: data)
    }()

    /// Mẫu nông nghiệp: mọi mã nhóm đất nông nghiệp theo thứ tự của bảng mã. Mẫu đất ở: chỉ mã cố định của mẫu (ONT).
    /// Bảng mã thiếu hay hỏng thì rỗng, ô nông nghiệp vẫn gõ tay được.
    public static func codes(for template: LandFormTemplate) -> [LandUseCode] {
        template == .residential ? bundled.residential : bundled.farm
    }

    /// Đọc bảng mã: nhóm NNP và mã đất ở của mẫu đất ở (ONT) trong nhóm PNN, duyệt sâu, cha trước con, đúng thứ tự
    /// trong file.
    static func groups(json: Data) -> (farm: [LandUseCode], residential: [LandUseCode]) {
        guard let categories = OrderedJSON(data: json)?["landClassificationCodes"]?["A"]?["categories"] else {
            return ([], [])
        }
        func group(_ groupCode: String) -> [LandUseCode] {
            var found: [LandUseCode] = []
            func visit(_ node: OrderedJSON) {
                if let code = node["code"]?.string, let name = node["name"]?.string {
                    found.append(LandUseCode(code: code, name: name))
                }
                for child in node["subitems"]?.members ?? [] { visit(child.value) }
            }
            for category in categories.members where category.value["code"]?.string == groupCode {
                for item in category.value["items"]?.members ?? [] { visit(item.value) }
            }
            return found
        }
        return (group("NNP"), group("PNN").filter { $0.code == LandFormTemplate.residential.fixedLandCode })
    }

    /// Đất ở lâu dài; đất nông nghiệp của cá nhân 50 năm.
    public static let terms = ["Lâu dài", "50 năm"]

    /// Danh sách chọn Nguồn gốc của báo cáo BIEU 01.
    public static let origins = [
        "Công nhận QSDĐ như giao đất không thu tiền sử dụng đất",
        "Công nhận QSDĐ như giao đất có thu tiền sử dụng đất",
        "Nhà nước công nhận quyền sử dụng đất như Nhà nước giao đất không thu tiền sử dụng đất",
        "Nhà nước công nhận quyền sử dụng đất như Nhà nước giao đất có thu tiền sử dụng đất",
        "Nhà nước giao đất không thu tiền sử dụng đất",
        "Nhà nước giao đất có thu tiền sử dụng đất",
        "Nhà nước giao đất để quản lý",
        "Nhận chuyển nhượng đất được Công nhận QSDĐ như giao đất có thu tiền sử dụng đất",
        "Nhận chuyển nhượng đất được Công nhận QSDĐ như giao đất không thu tiền sử dụng đất",
        "Được tặng cho đất được Công nhận QSDĐ như giao đất có thu tiền sử dụng đất",
        "Được tặng cho đất được Công nhận QSDĐ như giao đất không thu tiền sử dụng đất",
        "Nhận thừa kế đất được Công nhận QSDĐ như giao đất có thu tiền sử dụng đất",
        "Nhận thừa kế đất được Công nhận QSDĐ như giao đất không thu tiền sử dụng đất",
    ]
}

/// JSON giữ thứ tự khóa như trong file. `JSONSerialization` và `JSONDecoder` trả từ điển không thứ tự, mà danh sách mã
/// loại đất phải hiện đúng thứ tự của bảng mã.
private enum OrderedJSON {
    case object([(key: String, value: OrderedJSON)])
    case array([OrderedJSON])
    case string(String)
    /// Số, true, false, null: bảng mã không dùng tới.
    case other

    init?(data: Data) {
        var reader = Reader(bytes: [UInt8](data))
        guard let value = reader.value(depth: 0) else { return nil }
        reader.skipSpace()
        guard reader.atEnd else { return nil }
        self = value
    }

    var members: [(key: String, value: OrderedJSON)] {
        if case .object(let members) = self { return members }
        return []
    }

    var string: String? {
        if case .string(let text) = self { return text }
        return nil
    }

    /// Khóa lặp thì lấy lần cuối, như mọi bộ đọc JSON.
    subscript(key: String) -> OrderedJSON? { members.last { $0.key == key }?.value }

    private struct Reader {
        let bytes: [UInt8]
        var at = 0

        var atEnd: Bool { at >= bytes.count }

        mutating func skipSpace() {
            while at < bytes.count, [0x20, 0x09, 0x0A, 0x0D].contains(bytes[at]) { at += 1 }
        }

        private mutating func take(_ byte: UInt8) -> Bool {
            skipSpace()
            guard at < bytes.count, bytes[at] == byte else { return false }
            at += 1
            return true
        }

        mutating func value(depth: Int) -> OrderedJSON? {
            skipSpace()
            guard at < bytes.count, depth < 64 else { return nil }
            switch bytes[at] {
            case UInt8(ascii: "{"):
                at += 1
                var members: [(key: String, value: OrderedJSON)] = []
                if take(UInt8(ascii: "}")) { return .object(members) }
                repeat {
                    skipSpace()
                    guard let key = string(), take(UInt8(ascii: ":")), let value = value(depth: depth + 1) else {
                        return nil
                    }
                    members.append((key, value))
                } while take(UInt8(ascii: ","))
                return take(UInt8(ascii: "}")) ? .object(members) : nil
            case UInt8(ascii: "["):
                at += 1
                var items: [OrderedJSON] = []
                if take(UInt8(ascii: "]")) { return .array(items) }
                repeat {
                    guard let item = value(depth: depth + 1) else { return nil }
                    items.append(item)
                } while take(UInt8(ascii: ","))
                return take(UInt8(ascii: "]")) ? .array(items) : nil
            case UInt8(ascii: "\""):
                return string().map(OrderedJSON.string)
            default:
                let start = at
                while at < bytes.count, "+-.0123456789aeflnrstuE".utf8.contains(bytes[at]) { at += 1 }
                return at > start ? .other : nil
            }
        }

        private mutating func hex4() -> UInt32? {
            guard at + 4 <= bytes.count, let text = String(bytes: bytes[at..<(at + 4)], encoding: .ascii),
                  let value = UInt32(text, radix: 16) else { return nil }
            at += 4
            return value
        }

        mutating func string() -> String? {
            guard at < bytes.count, bytes[at] == UInt8(ascii: "\"") else { return nil }
            at += 1
            var out: [UInt8] = []
            while at < bytes.count {
                let byte = bytes[at]
                at += 1
                switch byte {
                case UInt8(ascii: "\""):
                    return String(bytes: out, encoding: .utf8)
                case UInt8(ascii: "\\"):
                    guard at < bytes.count else { return nil }
                    let escape = bytes[at]
                    at += 1
                    switch escape {
                    case UInt8(ascii: "\""), UInt8(ascii: "\\"), UInt8(ascii: "/"): out.append(escape)
                    case UInt8(ascii: "b"): out.append(0x08)
                    case UInt8(ascii: "f"): out.append(0x0C)
                    case UInt8(ascii: "n"): out.append(0x0A)
                    case UInt8(ascii: "r"): out.append(0x0D)
                    case UInt8(ascii: "t"): out.append(0x09)
                    case UInt8(ascii: "u"):
                        guard var code = hex4() else { return nil }
                        // Cặp thay thế UTF-16: hai lần \u cho một ký tự ngoài mặt phẳng cơ bản.
                        if (0xD800..<0xDC00).contains(code) {
                            guard at + 2 <= bytes.count, bytes[at] == UInt8(ascii: "\\"), bytes[at + 1] == UInt8(ascii: "u") else {
                                return nil
                            }
                            at += 2
                            guard let low = hex4(), (0xDC00..<0xE000).contains(low) else { return nil }
                            code = 0x10000 + ((code - 0xD800) << 10) + (low - 0xDC00)
                        }
                        guard let scalar = Unicode.Scalar(code) else { return nil }
                        out.append(contentsOf: Array(String(Character(scalar)).utf8))
                    default: return nil
                    }
                default:
                    guard byte >= 0x20 else { return nil }
                    out.append(byte)
                }
            }
            return nil
        }
    }
}

// MARK: Lỗi

public enum LandFormError: LocalizedError, Equatable {
    /// Tên file mẫu không có trong gói.
    case missingTemplate(String)
    /// Tên file mẫu không đọc được: không phải file Word, thiếu `word/document.xml` hay XML hỏng.
    case brokenTemplate(String)
    /// Các ô `{{…}}` còn lại sau khi điền (mẫu bị sửa thêm ô), kèm dấu ngoặc nhọn, xếp theo ABC.
    case leftoverPlaceholders([String])
    case bracesInInput
    /// Ảnh nào không giải mã được: "chữ ký", "thẻ căn cước (ảnh 1)".
    case brokenImage(String)

    public var errorDescription: String? {
        switch self {
        case .missingTemplate(let name):
            return "Thiếu mẫu Word \"\(name)\" trong ứng dụng — cài lại Bá Nin Quét rồi thử lại."
        case .brokenTemplate(let name):
            return "Mẫu Word \"\(name)\" bị hỏng nên không điền được — cài lại Bá Nin Quét rồi thử lại."
        case .leftoverPlaceholders(let names):
            return "Mẫu Word còn ô chưa điền được: \(names.joined(separator: ", ")) — dùng lại mẫu gốc của ứng dụng."
        case .bracesInInput:
            return "Chữ gõ không được có \"{{\" hoặc \"}}\" (trùng ô giữ chỗ của mẫu Word) — sửa lại ô đó."
        case .brokenImage(let what):
            return "Ảnh \(what) không đọc được — chụp hoặc ký lại trên điện thoại rồi thử lại."
        }
    }
}
