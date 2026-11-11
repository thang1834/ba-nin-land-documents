import Foundation

/// Đọc các ô của trang đơn từ lớp chữ: tìm nhãn in sẵn của mẫu ("a) Họ và tên (2):", "c) Diện tích (6):"…) theo đúng thứ
/// tự trên đơn, chữ giữa hai nhãn liền nhau là giá trị của ô. Làm trên chữ đã nối thành một dòng nên ô dài bị xuống dòng
/// (địa chỉ, hộp thư) vẫn đọc trọn.
enum LandFormImportFields {
    struct Read {
        var form: LandForm
        /// Chữ sau "Kính gửi:", để dựng địa bàn.
        var recipient: String
    }

    private enum Mark: CaseIterable {
        case recipient, holder, name, id, address, phone, email, parcels, number, sheet, parcelAddress, area, use, term
        case origin, total, attachments, pledge

        /// Nhãn của mẫu. Số chú thích "(2)", "(nếu có)" trước dấu hai chấm không bắt buộc, để mẫu sửa nhẹ vẫn đọc được.
        var pattern: String {
            switch self {
            case .recipient: return #"Kính gửi\s*:"#
            case .holder: return #"1\.\s*Người sử dụng đất[^:]{0,40}:"#
            case .name: return #"a\)\s*Họ và tên[^:]{0,12}:"#
            case .id: return #"b\)\s*Giấy tờ nhân thân[^:]{0,24}:"#
            case .address: return #"c\)\s*Địa chỉ[^:]{0,12}:"#
            case .phone: return #"d\)\s*Điện thoại liên hệ[^:]{0,12}:"#
            case .email: return #"Hộp thư điện tử[^:]{0,12}:"#
            case .parcels: return #"2\.\s*Thửa đất đăng ký\s*:"#
            case .number: return #"a\)\s*Thửa đất số\s*:"#
            case .sheet: return #"Tờ bản đồ số\s*:"#
            case .parcelAddress: return #"b\)\s*Địa chỉ[^:]{0,12}:"#
            case .area: return #"c\)\s*Diện tích[^:]{0,12}:"#
            case .use: return #"d\)\s*Đang sử dụng/quản lý vào mục đích[^:]{0,12}:"#
            // Mẫu đời đầu đánh điểm này là "d)" (trùng điểm trước) và mẫu đất ở gõ "để nghị"; mẫu theo thể thức mới là
            // "đ) Thời hạn đề nghị…". Đọc được cả hai, vì đơn cũ do trang Nhập đơn in ra vẫn còn dùng.
            case .term: return #"[dđ]\)\s*Thời hạn đ[ểề] nghị được sử dụng đất[^:]{0,12}:"#
            case .origin: return #"e\)\s*Nguồn gốc sử dụng đất[^:]{0,12}:"#
            case .total: return #"Tổng số thửa đất\s*:"#
            case .attachments: return #"3\.\s*Những giấy tờ nộp kèm theo\s*:"#
            case .pledge: return #"Tôi/chúng tôi xin cam đoan"#
            }
        }
    }

    private static let expressions: [(mark: Mark, expression: NSRegularExpression)] = Mark.allCases.map {
        ($0, try! NSRegularExpression(pattern: $0.pattern.precomposedStringWithCanonicalMapping))
    }

    /// Các nhãn tìm thấy, theo thứ tự trên đơn. Nhãn nào mẫu không có (mẫu nhiều thửa không có ô của từng thửa) thì bỏ qua.
    private struct Marks {
        let text: NSString
        var found: [(mark: Mark, range: NSRange)] = []

        init(_ text: String) {
            self.text = text as NSString
            var cursor = 0
            for (mark, expression) in LandFormImportFields.expressions {
                let rest = NSRange(location: cursor, length: self.text.length - cursor)
                guard let match = expression.firstMatch(in: text, range: rest) else { continue }
                found.append((mark, match.range))
                cursor = NSMaxRange(match.range)
            }
        }

        /// Chữ từ sau nhãn tới nhãn kế tiếp; nil khi đơn không có nhãn đó.
        func value(_ mark: Mark) -> String? {
            guard let index = found.firstIndex(where: { $0.mark == mark }) else { return nil }
            let start = NSMaxRange(found[index].range)
            let end = index + 1 < found.count ? found[index + 1].range.location : text.length
            return text.substring(with: NSRange(location: start, length: end - start))
        }

        /// Phần chữ sau nhãn cuối cùng tìm thấy (khối ký).
        var tail: String { found.last.map { text.substring(from: NSMaxRange($0.range)) } ?? (text as String) }
    }

    // MARK: Ô trống và dấu chấm của mẫu

    /// Ô in dòng chấm ("…", "....") là ô người dân chưa điền.
    private static let fillers = Set("….·‥_ ".unicodeScalars)

    static func isBlank(_ text: String) -> Bool { text.unicodeScalars.allSatisfy(fillers.contains) }

    /// Giá trị của một ô: bỏ khoảng trắng hai đầu, ô dòng chấm thành rỗng. `period`: mẫu in một dấu chấm ngay sau ô này.
    static func value(_ raw: String?, period: Bool = false) -> String {
        var text = LandForm.tidy(raw ?? "")
        if isBlank(text) { return "" }
        if period, text.hasSuffix(".") { text = LandForm.tidy(String(text.dropLast())) }
        return text
    }

    private static func firstGroup(_ pattern: String, in text: String,
                                   options: NSRegularExpression.Options = []) -> [String]? {
        guard let expression = try? NSRegularExpression(pattern: pattern.precomposedStringWithCanonicalMapping,
                                                        options: options),
              let match = expression.firstMatch(in: text, range: NSRange(text.startIndex..., in: text)) else { return nil }
        return (0..<match.numberOfRanges).map { index in
            Range(match.range(at: index), in: text).map { String(text[$0]) } ?? ""
        }
    }

    // MARK: Đọc trang đơn

    /// Lớp chữ của một trang có phải trang đầu của đơn không: tiêu đề, rồi "Kính gửi", rồi ô họ tên.
    static func isForm(_ text: String) -> Bool {
        guard let title = text.range(of: LandFormImport.title) else { return false }
        let found = Marks(String(text[title.upperBound...])).found.map(\.mark)
        return found.contains(.recipient) && found.contains(.name)
    }

    /// `text` là lớp chữ của trang đơn đã qua `LandForm.tidy` (NFC, một dòng).
    static func read(_ text: String) -> Read {
        let marks = Marks(text)
        let multi = marks.value(.total) != nil
        let use = usePurpose(marks.value(.use))
        var form = LandForm(template: multi ? .farmMulti : use.residential ? .residential : .farmSingle)

        form.fullName = name(value(marks.value(.name), period: true))
        form.idNumber = idNumber(marks.value(.id))
        form.address = value(marks.value(.address), period: true)
        form.phone = value(marks.value(.phone))
        form.email = value(marks.value(.email))
        form.attachments = attachments(marks.value(.attachments))
        if !multi {
            form.parcel = LandParcel(
                number: value(marks.value(.number).map { $0.replacingOccurrences(of: ";", with: " ") }),
                sheet: value(marks.value(.sheet)), address: value(marks.value(.parcelAddress), period: true),
                area: area(marks.value(.area)), landUse: use.code, term: value(marks.value(.term)),
                origin: value(marks.value(.origin), period: true))
            form.since = use.since
        }
        // Ngày ở dòng ký. Không đọc được thì giữ ngày hôm nay của đơn mới.
        if let date = firstGroup(#"ngày\s+(\d{1,2})\s+tháng\s+(\d{1,2})\s+năm\s+(\d{4})"#, in: marks.tail),
           let day = Int(date[1]), let month = Int(date[2]), let year = Int(date[3]) {
            form.day = day
            form.month = month
            form.year = year
        }
        return Read(form: form, recipient: value(marks.value(.recipient)))
    }

    /// Họ tên in hoa trên đơn về dạng viết thường có hoa đầu chữ ("Nguyễn Văn Mẫu"), như người dùng gõ trong app.
    private static func name(_ printed: String) -> String {
        printed == printed.uppercased() ? printed.capitalized(with: Locale(identifier: "vi_VN")) : printed
    }

    /// Mẫu in sẵn chữ "CCCD" trước số.
    private static func idNumber(_ raw: String?) -> String {
        var text = LandForm.tidy(raw ?? "")
        if text.hasSuffix(".") { text = String(text.dropLast()) }
        if let label = text.range(of: #"^CCCD\b[\s:]*"#, options: [.regularExpression, .caseInsensitive]) {
            text.removeSubrange(label)
        }
        return value(text)
    }

    /// "250,5 m²; sử dụng chung: ....... m²; sử dụng riêng: 250,5 m². Diện tích quản lý: 250,5 m²": lấy số đầu tiên.
    private static func area(_ raw: String?) -> String {
        let text = LandForm.tidy(raw ?? "")
        if let found = firstGroup(#"^(.*?)\s*m\s*[²2]"#, in: text) { return value(found[1]) }
        return value(text.split(separator: ";", maxSplits: 1, omittingEmptySubsequences: false).first.map(String.init))
    }

    /// Mẫu đất ở: "Đất ở (ONT+CLN), từ thời điểm 1993"; mẫu nông nghiệp: "LUC, từ thời điểm: 1993".
    private static func usePurpose(_ raw: String?) -> (code: String, since: String, residential: Bool) {
        let text = LandForm.tidy(raw ?? "")
        var purpose = text, since = ""
        if let split = text.range(of: #"\s*,?\s*từ thời điểm\s*:?"#.precomposedStringWithCanonicalMapping,
                                  options: .regularExpression) {
            purpose = String(text[..<split.lowerBound])
            since = value(String(text[split.upperBound...]))
        }
        if let inner = firstGroup(#"^Đất ở\s*\((.*)\)$"#, in: LandForm.tidy(purpose)) {
            return (LandForm.landCode(value(inner[1])), since, true)
        }
        return (LandForm.landCode(value(purpose)), since, purpose.contains("Đất ở ("))
    }

    /// Ba dòng "(1) …", "(2) …", "(3) …" dưới "Những giấy tờ nộp kèm theo".
    private static func attachments(_ raw: String?) -> [String] {
        let text = LandForm.tidy(raw ?? "") as NSString
        var lines = ["", "", ""]
        var starts: [(number: Int, range: NSRange)] = []
        var cursor = 0
        for number in 1...3 {
            let found = text.range(of: "(\(number))", range: NSRange(location: cursor, length: text.length - cursor))
            guard found.location != NSNotFound else { break }
            starts.append((number, found))
            cursor = NSMaxRange(found)
        }
        for (index, start) in starts.enumerated() {
            let end = index + 1 < starts.count ? starts[index + 1].range.location : text.length
            let from = NSMaxRange(start.range)
            lines[start.number - 1] = value(text.substring(with: NSRange(location: from, length: end - from)))
        }
        return lines
    }

    // MARK: Địa bàn và thôn

    private static func parts(_ address: String) -> [String] {
        address.split(separator: ",").map { LandForm.tidy(String($0)) }.filter { !$0.isEmpty }
    }

    private static func starts(_ text: String, with words: [String]) -> Bool {
        let lowered = text.lowercased()
        return words.contains { lowered.hasPrefix($0 + " ") }
    }

    private static let communeWords = LandLocality.Level.allCases.map { $0.rawValue.lowercased() }
    private static let provinceWords = ["tỉnh", "thành phố", "tp", "tp."]

    private static func same(_ a: String, _ b: String) -> Bool { a.lowercased() == b.lowercased() }

    /// Địa bàn của đơn: cấp và tên từ "Kính gửi: Ủy ban nhân dân xã <tên>", tỉnh từ cuối địa chỉ. Mã xã và danh sách thôn
    /// để trống cho người dùng (hoặc địa bàn đã nhớ trong app) điền. Nil khi dòng "Kính gửi" để trống hay viết kiểu khác.
    static func locality(recipient: String, parcelAddresses: [String], holderAddress: String) -> LandLocality? {
        let levels = LandLocality.Level.allCases.map { NSRegularExpression.escapedPattern(for: $0.rawValue) }
        let pattern = "^(?:(?:Ủy|Uỷ) ban nhân dân|UBND)\\s+(\(levels.joined(separator: "|")))\\s+(.+)$"
        guard let found = firstGroup(pattern, in: recipient, options: [.caseInsensitive]),
              let level = LandLocality.Level.allCases.first(where: { same($0.rawValue, found[1]) }) else { return nil }
        let name = value(found[2], period: true)
        guard !name.isEmpty else { return nil }
        var locality = LandLocality(level: level, name: name)

        func province(_ address: String, mustName commune: Bool) -> String? {
            let parts = parts(address)
            guard parts.count >= 2, let last = parts.last, starts(last, with: provinceWords) else { return nil }
            return !commune || parts.contains { same($0, locality.title) } ? last : nil
        }
        // Tỉnh của địa chỉ có nêu đúng xã này; không có thì tỉnh của địa chỉ thửa (thửa nằm trong xã nhận đơn). Địa chỉ
        // người kê khai không nêu xã này thì không dùng: họ có thể ở tỉnh khác.
        let addresses = parcelAddresses + [holderAddress]
        locality.province = addresses.lazy.compactMap { province($0, mustName: true) }.first
            ?? parcelAddresses.lazy.compactMap { province($0, mustName: false) }.first ?? ""
        return locality
    }

    /// Thôn của hồ sơ: phần đứng ngay trước xã trong địa chỉ thửa đầu tiên; không có thì trong địa chỉ người kê khai (khi
    /// người đó ở cùng xã). Bỏ chữ "Thôn" / "Tổ dân phố" mà địa bàn tự thêm lại khi dựng địa chỉ, để tên khớp danh sách
    /// thôn của địa bàn; tên gọi khác ("Xóm Đông") giữ nguyên.
    static func hamlet(parcelAddresses: [String], holderAddress: String, locality: LandLocality?) -> String {
        func hamlet(_ address: String, mustName commune: Bool) -> String? {
            let parts = parts(address)
            if commune, let locality, !parts.contains(where: { same($0, locality.title) }) { return nil }
            let communeIndex = parts.firstIndex { starts($0, with: communeWords) }
            var candidate: String?
            if let communeIndex {
                candidate = communeIndex > 0 ? parts[communeIndex - 1] : nil
            } else if parts.count >= 2, !starts(parts[0], with: provinceWords) {
                candidate = parts[0]
            }
            // "Xứ đồng Cửa Mẫu" là tên khu ruộng, không phải thôn.
            guard var name = candidate, !starts(name, with: ["xứ đồng"]) else { return nil }
            let prefix = (locality?.hamletPrefix ?? "Thôn") + " "
            if name.lowercased().hasPrefix(prefix.lowercased()) { name = LandForm.tidy(String(name.dropFirst(prefix.count))) }
            return name.isEmpty ? nil : name
        }
        return parcelAddresses.lazy.compactMap { hamlet($0, mustName: false) }.first
            ?? hamlet(holderAddress, mustName: true) ?? ""
    }
}
