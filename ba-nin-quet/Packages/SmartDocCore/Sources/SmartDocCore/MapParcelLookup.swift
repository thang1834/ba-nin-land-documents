import Foundation

// Tra thửa của đơn trên bản đồ đã có trên máy: gõ tờ + thửa thì lấy diện tích, mã loại đất ghi trên nhãn thửa để điền ô
// còn trống, và so với số đã gõ. Như ô Diện tích / Mục đích của trang Nhập đơn trên web (web tra bảng phân loại Bước 1,
// app tra nhãn thửa của bản đồ): ô người dùng gõ giữ nguyên, ô lệch thì đánh dấu.
//
// Xã của đơn quyết định tra ở đâu. Địa bàn là xã mới có bảng quy đổi tờ (`MapMergePlan`, Cẩm Lý): số tờ trên đơn là tờ
// 2 cấp, như ô Tờ bản đồ số của web và ô tìm của khu Bản đồ, tra mọi bản vẽ của tờ ấy. Không thì tra thư mục xã cùng tên.
// Không chắc xã nào, tờ / thửa không có trên bản đồ, hay nhiều bản vẽ ghi khác nhau: không trả gì.

/// Diện tích và mã loại đất ghi trên nhãn của một thửa.
public struct MapParcelFacts: Equatable, Hashable, Sendable {
    /// m².
    public var area: Double?
    /// Mã loại đất, có thể ghép ("ONT+CLN").
    public var landUse: String?

    public init(area: Double? = nil, landUse: String? = nil) {
        self.area = area
        self.landUse = landUse
    }

    /// Diện tích viết như trên đơn: "1.250,5".
    public var areaText: String? { area.map(MapParcelLookup.areaText) }
}

/// Việc phải làm với ô diện tích / loại đất của một thửa sau khi tra bản đồ.
public struct MapParcelReview: Equatable, Sendable {
    /// Chữ mới cho ô diện tích; nil là để nguyên.
    public var area: String?
    /// Chữ mới cho ô loại đất; nil là để nguyên.
    public var landUse: String?
    /// Ô diện tích có số khác bản đồ: số của bản đồ để người dùng lấy.
    public var mapArea: String?
    /// Ô loại đất có mã khác bản đồ: mã của bản đồ.
    public var mapLandUse: String?

    public init(area: String? = nil, landUse: String? = nil, mapArea: String? = nil, mapLandUse: String? = nil) {
        self.area = area
        self.landUse = landUse
        self.mapArea = mapArea
        self.mapLandUse = mapLandUse
    }

    public var changes: Bool { area != nil || landUse != nil }
    public var flagged: Bool { mapArea != nil || mapLandUse != nil }
}

public enum MapParcelLookup {
    /// Nơi tra thửa của một xã.
    public enum Scope: Sendable {
        /// Xã mới có bảng quy đổi: số tờ là tờ 2 cấp.
        case merged(MapMergedCatalog)
        /// Thư mục xã trong kho bản đồ (tên như trên đĩa).
        case commune(String)
    }

    /// Nơi tra cho xã `locality` của đơn; nil khi chưa biết xã hay kho không có bản đồ của xã ấy.
    public static func scope(locality: String?, files: [MapSheetFile], merged: MapMergedCatalog?) -> Scope? {
        let key = MapMergePlan.key(locality ?? "")
        guard !key.isEmpty else { return nil }
        if let merged, MapMergePlan.key(merged.plan.commune) == key { return .merged(merged) }
        if let folder = files.first(where: { !$0.commune.isEmpty && MapMergePlan.key($0.commune) == key })?.commune {
            return .commune(folder)
        }
        return nil
    }

    /// Diện tích, mã loại đất của thửa `number` tờ `sheet`; nil khi không có trên bản đồ, nhãn không ghi gì, hay các bản vẽ
    /// của tờ ghi khác nhau (không chắc thửa nào).
    public static func facts(in index: MapSearchIndex, scope: Scope, sheet: Int, number: Int) -> MapParcelFacts? {
        let found: [CadastralParcel]
        switch scope {
        case .merged(let catalog):
            found = catalog.places(of: sheet).compactMap { index.parcel(commune: $0.commune, sheet: $0.sheet, number: number)?.1 }
        case .commune(let folder):
            found = index.parcel(commune: folder, sheet: sheet, number: number).map { [$0.1] } ?? []
        }
        var facts = MapParcelFacts()
        for parcel in found {
            if let area = parcel.area, area > 0 {
                if let known = facts.area, !sameArea(known, area) { return nil }
                facts.area = facts.area ?? area
            }
            if let code = landCodes(parcel.landUse ?? ""), !code.isEmpty {
                if let known = facts.landUse, landCodes(known) != code { return nil }
                facts.landUse = facts.landUse ?? code.joined(separator: "+")
            }
        }
        return facts.area == nil && facts.landUse == nil ? nil : facts
    }

    /// Số tờ / số thửa gõ trên đơn: chỉ chữ số ("012" là 12); nil khi có chữ khác ("12a", "12-13").
    public static func number(_ text: String) -> Int? {
        let plain = LandForm.tidy(text)
        guard !plain.isEmpty, plain.count <= 6, plain.allSatisfy({ $0.isASCII && $0.isNumber }) else { return nil }
        return Int(plain)
    }

    /// Diện tích kiểu Việt Nam ("1.250,5", "670.1", "300 m²") thành số; nil khi không phải một con số.
    public static func areaValue(_ text: String) -> Double? {
        let written = LandForm.areaText(text)
        guard !written.isEmpty, written.allSatisfy({ $0.isASCII && ($0.isNumber || $0 == "." || $0 == ",") }) else {
            return nil
        }
        return Double(written.replacingOccurrences(of: ".", with: "").replacingOccurrences(of: ",", with: "."))
    }

    /// Diện tích viết như trên đơn, tối đa hai chữ số lẻ: 1250.5 → "1.250,5", 300 → "300".
    public static func areaText(_ value: Double) -> String {
        var plain = String(format: "%.2f", value)
        while plain.hasSuffix("0") { plain.removeLast() }
        if plain.hasSuffix(".") { plain.removeLast() }
        return LandForm.areaText(plain.replacingOccurrences(of: ".", with: ","))
    }

    static func sameArea(_ a: Double, _ b: Double) -> Bool { abs(a - b) < 0.005 }

    /// Các mã của một ô loại đất, chữ hoa, theo thứ tự đã gõ; nil khi có phần không phải mã (chữ gõ tự do).
    static func landCodes(_ text: String) -> [String]? {
        let parts = LandForm.tidy(text).split(separator: "+").map { $0.trimmingCharacters(in: .whitespaces).uppercased() }
        guard parts.allSatisfy({ !$0.isEmpty && $0.count <= 4 && $0.allSatisfy { $0.isASCII && $0.isLetter } }) else { return nil }
        return parts
    }

    static func sameLandUse(_ typed: String, _ map: String) -> Bool {
        guard let typed = landCodes(typed), let map = landCodes(map) else { return false }
        return Set(typed) == Set(map)
    }

    /// Ô diện tích, loại đất của một thửa sau khi tra bản đồ.
    ///
    /// Ô "của máy" là ô còn trống hay còn đúng chữ máy điền lần trước (`filledArea`, `filledLandUse`); ô loại đất còn theo
    /// dòng mẫu của bảng (`landUseFollows`) cũng vậy. Ô của máy nhận số của bản đồ; thửa không còn trên bản đồ (đổi tờ,
    /// thửa) thì ô của máy về trống (loại đất về `fallbackLandUse`). Ô người dùng gõ giữ nguyên, khác bản đồ thì trả số của
    /// bản đồ để đánh dấu. Mẫu có mã cố định (đất ở, `fixedLandUse`) không đụng ô loại đất. Mã bản đồ ngoài danh sách mã của
    /// mẫu (`allowedCodes`, rỗng là không giới hạn) không được điền mà chỉ đánh dấu.
    public static func review(area: String, landUse: String, facts: MapParcelFacts?, filledArea: String? = nil,
                              filledLandUse: String? = nil, landUseFollows: Bool = false, fallbackLandUse: String = "",
                              fixedLandUse: String? = nil, allowedCodes: Set<String> = []) -> MapParcelReview {
        var review = MapParcelReview()
        let typedArea = LandForm.tidy(area)
        let areaIsMachine = typedArea.isEmpty || (filledArea != nil && area == filledArea)
        if let mapArea = facts?.area {
            let text = areaText(mapArea)
            if areaIsMachine {
                if area != text { review.area = text }
            } else if let typed = areaValue(area), sameArea(typed, mapArea) {
                // Cùng số, viết khác ("300.5"): để nguyên, rời ô là ô tự viết lại.
            } else {
                review.mapArea = text
            }
        } else if let filledArea, !filledArea.isEmpty, area == filledArea {
            review.area = ""
        }

        guard fixedLandUse == nil else { return review }
        let typedCode = LandForm.tidy(landUse)
        let codeIsMachine = typedCode.isEmpty || (filledLandUse != nil && landUse == filledLandUse) || landUseFollows
        if let mapCode = facts?.landUse {
            let allowed = allowedCodes.isEmpty || (landCodes(mapCode) ?? []).allSatisfy(allowedCodes.contains)
            if sameLandUse(landUse, mapCode) {
                // Đã đúng mã.
            } else if codeIsMachine, allowed {
                review.landUse = mapCode
            } else {
                review.mapLandUse = mapCode
            }
        } else if let filledLandUse, !filledLandUse.isEmpty, landUse == filledLandUse, landUse != fallbackLandUse {
            review.landUse = fallbackLandUse
        }
        return review
    }
}
