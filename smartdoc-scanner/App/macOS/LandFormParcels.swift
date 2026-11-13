import Foundation
import SmartDocCore

/// Một ô của lưới nhiều thửa, để biết con trỏ đang ở đâu và Enter đi tới đâu. Lưới chỉ có tờ, thửa, diện tích: địa chỉ
/// thửa là địa chỉ chung của dòng mẫu (xứ đồng trên phiếu không vào đơn), thửa nào khác thì sửa riêng ở phần mở rộng.
struct ParcelCell: Hashable {
    enum Column: Int, CaseIterable {
        case sheet, number, area

        /// Thứ tự như trên đơn in và trên phiếu kê.
        static let standard: [Column] = [.sheet, .number, .area]

        /// Tên ngắn của cột ("Tờ", "Thửa", "Diện tích").
        var name: String {
            switch self {
            case .sheet: return "Tờ"
            case .number: return "Thửa"
            case .area: return "Diện tích"
            }
        }

        /// Tên ở đầu bảng thửa, có đơn vị.
        var heading: String { self == .area ? "Diện tích (m²)" : name }

        /// Tên lưu trong cài đặt thứ tự cột.
        var key: String {
            switch self {
            case .sheet: return "sheet"
            case .number: return "number"
            case .area: return "area"
            }
        }

        /// Thứ tự cột đã lưu ("number,sheet,area"). Tên lạ, tên lặp bỏ qua; cột còn thiếu thêm vào cuối theo thứ tự chuẩn,
        /// nên chữ hỏng hay bản sau có thêm cột cũng không mất cột nào.
        static func order(stored: String?) -> [Column] {
            var order: [Column] = []
            for key in (stored ?? "").split(separator: ",") {
                if let column = allCases.first(where: { $0.key == key.trimmingCharacters(in: .whitespaces) }),
                   !order.contains(column) {
                    order.append(column)
                }
            }
            return order + standard.filter { !order.contains($0) }
        }

        static func stored(_ order: [Column]) -> String { order.map(\.key).joined(separator: ",") }

        /// Đưa `column` tới chỗ thứ `slot` (0 là bên trái nhất); các cột khác giữ thứ tự với nhau.
        static func moving(_ column: Column, to slot: Int, in order: [Column]) -> [Column] {
            guard let from = order.firstIndex(of: column) else { return order }
            var moved = order
            moved.remove(at: from)
            moved.insert(column, at: min(max(slot, 0), moved.count))
            return moved
        }
    }

    var row: UUID
    var column: Column
}

/// Phép tính của bảng nhiều thửa, tách khỏi giao diện để thử được: suy dòng mẫu từ các dòng đang có, cộng diện tích, và
/// đọc địa chỉ "Xứ đồng …, <địa chỉ chung>" của đơn làm từ bản trước (bản đó có cột xứ đồng).
enum LandFormParcels {
    static let placeWord = "Xứ đồng"

    /// Dòng đã có số liệu của thửa (tờ, thửa hoặc diện tích). Dòng chỉ mang chữ của dòng mẫu chưa phải một thửa.
    static func hasFigures(_ parcel: LandParcel) -> Bool {
        [parcel.sheet, parcel.number, parcel.area].contains { !LandForm.tidy($0).isEmpty }
    }

    /// Địa chỉ của một thửa có xứ đồng đứng trước địa chỉ chung (đơn làm từ bản trước). Không sửa gì chữ đã có.
    static func address(place: String, base: String) -> String {
        guard !place.isEmpty else { return base }
        let named = "\(placeWord) \(place)"
        return base.isEmpty ? named : "\(named), \(base)"
    }

    /// Phần xứ đồng của một địa chỉ ghép theo `base`; "" khi địa chỉ chính là `base` (hoặc còn trống). Nil khi địa chỉ là
    /// chữ riêng của thửa đó, không theo dòng mẫu.
    static func place(of address: String, base: String) -> String? {
        if address.isEmpty || address == base { return "" }
        let prefix = placeWord + " "
        guard address.hasPrefix(prefix) else { return nil }
        var rest = String(address.dropFirst(prefix.count))
        if !base.isEmpty {
            let suffix = ", " + base
            guard rest.hasSuffix(suffix) else { return nil }
            rest.removeLast(suffix.count)
        }
        return rest
    }

    /// Địa chỉ chung nằm sau phần xứ đồng của một địa chỉ ("Xứ đồng Cửa, Thôn A, Xã B" → "Thôn A, Xã B").
    private static func baseAddress(of address: String) -> String {
        guard address.hasPrefix(placeWord + " ") else { return address }
        guard let comma = address.range(of: ", ") else { return "" }
        return String(address[comma.upperBound...])
    }

    /// Giá trị gặp nhiều nhất, bỏ ô trống; bằng nhau thì lấy cái gặp trước.
    private static func common(_ values: [String]) -> String {
        var counts: [String: Int] = [:]
        var order: [String] = []
        for value in values where !value.isEmpty {
            if counts[value] == nil { order.append(value) }
            counts[value, default: 0] += 1
        }
        return order.max { counts[$0]! < counts[$1]! } ?? ""
    }

    /// Dòng mẫu suy từ các thửa đang có: địa chỉ chung, loại đất, thời hạn, nguồn gốc gặp nhiều nhất. Nil khi chưa có thửa.
    static func defaults(from parcels: [LandParcel]) -> LandParcel? {
        let used = parcels.filter(hasFigures)
        guard !used.isEmpty else { return nil }
        return LandParcel(address: common(used.map { baseAddress(of: $0.address) }), landUse: common(used.map(\.landUse)),
                          term: common(used.map(\.term)), origin: common(used.map(\.origin)))
    }

    /// Thửa có ô khác dòng mẫu (địa chỉ khác địa chỉ chung, kể cả địa chỉ có xứ đồng của đơn cũ; loại đất, thời hạn hay
    /// nguồn gốc khác). Lưới không có cột địa chỉ nên đây là chỗ duy nhất người dùng thấy thửa đó khác.
    static func isCustom(_ parcel: LandParcel, defaults: LandParcel) -> Bool {
        guard !parcel.isBlank else { return false }
        return parcel.address != defaults.address || parcel.landUse != defaults.landUse
            || parcel.term != defaults.term || parcel.origin != defaults.origin
    }

    /// Số dòng bảng mở sẵn cho đơn chưa có thửa nào: gõ một mạch như trên phiếu kê. Đơn đã có thửa thì bảng vừa số thửa.
    static let startingRows = 10

    /// Luôn có dòng trống ở cuối để gõ tiếp (Tab từ ô cuối của thửa cuối rơi vào đó), và ít nhất `minimum` dòng. Dòng
    /// trống thừa ở cuối, quá số đó, thì bỏ.
    static func withTrailingBlank(_ parcels: [LandParcel], minimum: Int = 1) -> [LandParcel] {
        var rows = parcels
        while rows.count > max(minimum, 1), rows[rows.count - 1].isBlank, rows[rows.count - 2].isBlank { rows.removeLast() }
        if rows.last?.isBlank != true { rows.append(LandParcel()) }
        while rows.count < minimum { rows.append(LandParcel()) }
        return rows
    }

    /// Diện tích gõ kiểu Việt Nam thành số: "773,4", "1.250,5", "520". Dấu chấm đứng trước đúng ba chữ số là dấu ngăn
    /// nghìn ("1.250"); còn lại coi là dấu thập phân ("773.4"). Nil khi không phải số.
    static func area(_ text: String) -> Double? {
        var plain = LandForm.tidy(text).replacingOccurrences(of: " ", with: "")
        guard !plain.isEmpty else { return nil }
        if plain.contains(",") {
            plain = plain.replacingOccurrences(of: ".", with: "").replacingOccurrences(of: ",", with: ".")
        } else {
            let parts = plain.split(separator: ".", omittingEmptySubsequences: false)
            if parts.count > 1, parts.dropFirst().allSatisfy({ $0.count == 3 }) { plain = parts.joined() }
        }
        guard plain.allSatisfy({ $0.isASCII && ($0.isNumber || $0 == ".") }), let value = Double(plain) else { return nil }
        return value
    }

    private static let areaFormat: NumberFormatter = {
        let format = NumberFormatter()
        format.locale = Locale(identifier: "vi_VN")
        format.numberStyle = .decimal
        format.maximumFractionDigits = 2
        return format
    }()

    /// "7 thửa · 3.456,7 m²" để đối chiếu với dòng tổng trên phiếu. Có diện tích không cộng được thì chỉ nói số thửa.
    static func summary(_ parcels: [LandParcel]) -> String {
        let used = parcels.filter(hasFigures)
        guard !used.isEmpty else { return "" }
        let areas = used.map { area($0.area) }
        guard !areas.contains(where: { $0 == nil }),
              let total = areaFormat.string(from: NSNumber(value: areas.compactMap { $0 }.reduce(0, +))) else {
            return "\(used.count) thửa"
        }
        return "\(used.count) thửa · \(total) m²"
    }

    /// Thửa còn thiếu số tờ hoặc số thửa: lưới tô số thứ tự để người dùng thấy.
    static func isIncomplete(_ parcel: LandParcel) -> Bool {
        hasFigures(parcel) && (LandForm.tidy(parcel.sheet).isEmpty || LandForm.tidy(parcel.number).isEmpty)
    }
}
