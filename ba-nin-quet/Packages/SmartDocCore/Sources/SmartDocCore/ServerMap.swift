import Foundation

// Bản đồ lấy từ máy chủ trung tâm Bá Nin (cùng tuyến với app Android, `trung_tam/ban_do.py` dien_thoai_ds / dien_thoai_to):
// `GET /api/v1/dia-ban/{id}/ban-do/dien-thoai` trả cách xem mặc định (tờ 2 cấp khi địa bàn có bảng xã cũ, không thì bộ chính) và
// mỗi tờ một `phien_ban`; `GET …/dien-thoai/to?so_to=a,b,…` trả `{"to": [{to, nhan, bo, to_cu, loi, phien_ban, thua: […]}]}`, thửa
// có ranh VN-2000 `vn2000` = [[Đông, Bắc], …] (cùng trục `MapPoint`: x hướng Đông, y hướng Bắc), số thửa, loại đất, diện tích,
// `chu` = chủ đã ghép (xác minh → Bước 1 + quy chủ → bản vẽ).
//
// Mỗi tờ lưu nguyên văn thành một file `<tờ>.bnto` trong thư mục xã của kho bản đồ (`MapCatalog` nhận cả đuôi này): danh mục,
// chỉ mục tìm kiếm, màn xem tờ dùng chung với tờ .dgn qua `MapSheetReader` — tờ máy chủ vẽ thành ranh thửa + số thửa.

public enum ServerMapError: LocalizedError, Equatable {
    case badData(String)

    public var errorDescription: String? {
        switch self {
        case .badData(let what): "Máy chủ trả dữ liệu bản đồ lạ (\(what))."
        }
    }
}

/// Một tờ của máy chủ đã đọc.
public struct ServerMapSheet: Sendable, Equatable {
    public struct Parcel: Sendable, Equatable {
        /// nil khi đa giác không có số thửa.
        public var number: Int?
        public var otherNumber: String
        public var landUse: String
        public var area: Double?
        /// Chủ đã ghép của máy chủ.
        public var owner: String
        /// Chủ ghi trên bản vẽ.
        public var mapOwner: String
        public var address: String
        /// Ranh VN-2000, không lặp điểm đầu ở cuối.
        public var ring: [MapPoint]
    }

    /// Đuôi file tờ máy chủ trong kho bản đồ.
    public static let fileExtension = "bnto"

    /// Số tờ như máy chủ gọi ("25").
    public var sheet: String
    /// Nhãn tờ của máy chủ (tờ 2 cấp: "25 · Nam Giả 5"); "" khi không có.
    public var label: String
    /// Lỗi đọc bản vẽ máy chủ ghi kèm; "" khi không có.
    public var error: String
    public var parcels: [Parcel]

    // MARK: Đọc

    public static func read(url: URL) throws -> ServerMapSheet {
        try read(Data(contentsOf: url))
    }

    /// Đọc một tờ (object trong mảng `to` của `dien-thoai/to`, như đã lưu ra file).
    public static func read(_ data: Data) throws -> ServerMapSheet {
        guard let object = try? JSONSerialization.jsonObject(with: data) as? [String: Any] else {
            throw ServerMapError.badData("tờ không phải JSON")
        }
        var parcels: [Parcel] = []
        for case let item as [String: Any] in object["thua"] as? [Any] ?? [] {
            var ring: [MapPoint] = []
            for case let pair as [Any] in item["vn2000"] as? [Any] ?? [] {
                guard pair.count >= 2, let x = number(pair[0]), let y = number(pair[1]) else { continue }
                ring.append(MapPoint(x, y))
            }
            if let first = ring.first, let last = ring.last, ring.count > 1, first.distance(to: last) < 0.0005 { ring.removeLast() }
            guard ring.count >= 3 else { continue }
            parcels.append(Parcel(number: number(item["so_thua"]).flatMap { $0 > 0 ? Int($0) : nil },
                                  otherNumber: text(item["so_khac"]), landUse: text(item["ma_loai_dat"]),
                                  area: number(item["dien_tich"]), owner: text(item["chu"]), mapOwner: text(item["chu_ban_do"]),
                                  address: text(item["dia_chi"]), ring: ring))
        }
        return ServerMapSheet(sheet: text(object["to"]), label: text(object["nhan"]), error: text(object["loi"]), parcels: parcels)
    }

    static func number(_ value: Any?) -> Double? {
        switch value {
        case let n as NSNumber where CFGetTypeID(n) != CFBooleanGetTypeID(): n.doubleValue
        case let s as String: Double(s.replacingOccurrences(of: ",", with: "."))
        default: nil
        }
    }

    static func text(_ value: Any?) -> String {
        switch value {
        case let s as String: s.trimmingCharacters(in: .whitespacesAndNewlines)
        case let n as NSNumber where CFGetTypeID(n) != CFBooleanGetTypeID():
            n.doubleValue == n.doubleValue.rounded() ? String(Int(n.doubleValue)) : n.stringValue
        default: ""
        }
    }

    // MARK: Dùng như tờ .dgn

    /// Thửa cho chỉ mục tìm kiếm và chạm chọn thửa (bỏ đa giác không có số thửa).
    public var index: CadastralSheetIndex {
        var list: [CadastralParcel] = []
        for parcel in parcels {
            guard let number = parcel.number else { continue }
            let bounds = MapRect(points: parcel.ring)
            list.append(CadastralParcel(number: number, area: parcel.area, landUse: parcel.landUse.isEmpty ? nil : parcel.landUse,
                                        owner: parcel.owner.isEmpty ? nil : parcel.owner, label: Self.centroid(parcel.ring),
                                        ring: parcel.ring, ringArea: Self.area(parcel.ring), bounds: bounds))
        }
        return CadastralSheetIndex(parcels: list, bounds: bounds)
    }

    /// Bản vẽ để `MapScene` vẽ: ranh thửa (level 1) và số thửa ở giữa thửa (level 2), màu 0 như nét chính của tờ địa chính.
    public var drawing: DgnDrawing {
        var elements: [DgnElement] = []
        elements.reserveCapacity(parcels.count * 2)
        for parcel in parcels {
            elements.append(DgnElement(type: 6, level: 1, color: 0, weight: 0, style: 0, geometry: .polygon(parcel.ring)))
        }
        for parcel in parcels {
            guard let number = parcel.number else { continue }
            let label = String(number)
            let height = min(max(Self.area(parcel.ring).squareRoot() * 0.12, 0.6), 2.5)
            let center = Self.centroid(parcel.ring)
            // Gốc chữ là góc dưới trái: lùi nửa bề rộng ước theo chữ số Arial (~0,78 chiều cao mỗi chữ) và nửa chiều cao.
            let origin = MapPoint(center.x - Double(label.count) * height * 0.39, center.y - height / 2)
            let text = DgnText(origin: origin, height: height, width: height * 0.6, rotation: 0, justification: 2, font: 0,
                               bytes: Array(label.utf8), unicode: label)
            elements.append(DgnElement(type: 17, level: 2, color: 0, weight: 0, style: 0, geometry: .text(text)))
        }
        return DgnDrawing(version: 8, elements: elements, bounds: bounds, levelNames: [1: "Ranh thửa", 2: "Số thửa"])
    }

    public var bounds: MapRect { MapRect(points: parcels.flatMap(\.ring)) }

    /// Diện tích theo ranh (công thức dây giày), m².
    static func area(_ ring: [MapPoint]) -> Double {
        guard ring.count >= 3 else { return 0 }
        var sum = 0.0
        for i in ring.indices {
            let a = ring[i], b = ring[(i + 1) % ring.count]
            sum += a.x * b.y - b.x * a.y
        }
        return abs(sum) / 2
    }

    /// Trọng tâm đa giác; đa giác suy biến thì trung bình đỉnh.
    static func centroid(_ ring: [MapPoint]) -> MapPoint {
        guard !ring.isEmpty else { return MapPoint(0, 0) }
        // Tính quanh đỉnh đầu cho khỏi mất chính xác với toạ độ cỡ triệu mét.
        let o = ring[0]
        var a = 0.0, cx = 0.0, cy = 0.0
        for i in ring.indices {
            let p = ring[i] - o, q = ring[(i + 1) % ring.count] - o
            let cross = p.x * q.y - q.x * p.y
            a += cross
            cx += (p.x + q.x) * cross
            cy += (p.y + q.y) * cross
        }
        if abs(a) < 1e-9 {
            let n = Double(ring.count)
            return MapPoint(ring.reduce(0.0) { $0 + $1.x } / n, ring.reduce(0.0) { $0 + $1.y } / n)
        }
        return MapPoint(o.x + cx / (3 * a), o.y + cy / (3 * a))
    }

    // MARK: Tên file

    /// Tên file của tờ trong thư mục xã: "<tờ>.bnto"; nil khi số tờ không dùng làm tên file được.
    public static func fileName(forSheet sheet: String) -> String? {
        let name = sheet.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !name.isEmpty, name.count <= 60, !name.hasPrefix("."),
              name.rangeOfCharacter(from: CharacterSet(charactersIn: "/\\:")) == nil else { return nil }
        return "\(name).\(fileExtension)"
    }

    /// Số tờ của file tờ máy chủ ("25.bnto" → 25); tờ không phải số thì nil.
    public static func sheetNumber(fromFileName name: String) -> Int? {
        let stem = (name as NSString).deletingPathExtension.trimmingCharacters(in: .whitespaces)
        return Int(stem).flatMap { $0 > 0 ? $0 : nil }
    }

    public static func isSheetFile(_ name: String) -> Bool {
        (name as NSString).pathExtension.lowercased() == fileExtension
    }
}

/// Danh sách `dien-thoai`: cách xem đang dùng và các tờ kèm phiên bản.
public struct ServerMapList: Sendable, Equatable {
    public struct Sheet: Sendable, Equatable {
        public var sheet: String
        public var label: String
        public var version: String
    }

    /// "Tờ 2 cấp" hay tên bộ.
    public var viewName: String
    public var sheets: [Sheet]

    public static func read(_ data: Data) throws -> ServerMapList {
        guard let object = try? JSONSerialization.jsonObject(with: data) as? [String: Any] else {
            throw ServerMapError.badData("danh sách tờ không phải JSON")
        }
        let view = object["xem"] as? [String: Any]
        var sheets: [Sheet] = []
        for case let item as [String: Any] in object["to"] as? [Any] ?? [] {
            let sheet = ServerMapSheet.text(item["to"])
            guard !sheet.isEmpty else { continue }
            sheets.append(Sheet(sheet: sheet, label: ServerMapSheet.text(item["nhan"]), version: ServerMapSheet.text(item["phien_ban"])))
        }
        return ServerMapList(viewName: ServerMapSheet.text(view?["ten"]), sheets: sheets)
    }

    /// Tách lô tờ của `dien-thoai/to` thành từng tờ (giữ nguyên văn để lưu ra file), theo số tờ.
    public static func splitSheets(_ data: Data) throws -> [String: Data] {
        guard let object = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
              let items = object["to"] as? [Any] else { throw ServerMapError.badData("lô tờ không phải JSON") }
        var out: [String: Data] = [:]
        for case let item as [String: Any] in items {
            let sheet = ServerMapSheet.text(item["to"])
            guard !sheet.isEmpty, let data = try? JSONSerialization.data(withJSONObject: item) else { continue }
            out[sheet] = data
        }
        return out
    }
}

/// Việc phải làm để thư mục tờ máy chủ trên máy khớp danh sách: tải tờ mới / đổi phiên bản / thiếu file, xóa tờ máy chủ thôi có.
public struct ServerMapPlan: Sendable, Equatable {
    /// Số tờ cần tải, theo thứ tự danh sách.
    public var download: [String]
    /// Số tờ cần xóa (có trong sổ, không còn trong danh sách).
    public var remove: [String]
    /// Tờ có số không dùng làm tên file được: bỏ qua.
    public var skipped: [String]

    public var isEmpty: Bool { download.isEmpty && remove.isEmpty }

    /// `held`: sổ tờ đã tải (số tờ → phiên bản); `present`: file của tờ còn trên máy không.
    public static func make(list: ServerMapList, held: [String: String], present: (String) -> Bool) -> ServerMapPlan {
        var download: [String] = [], skipped: [String] = []
        var wanted = Set<String>()
        for sheet in list.sheets {
            guard ServerMapSheet.fileName(forSheet: sheet.sheet) != nil else { skipped.append(sheet.sheet); continue }
            guard wanted.insert(sheet.sheet).inserted else { continue }
            if held[sheet.sheet] != sheet.version || !present(sheet.sheet) { download.append(sheet.sheet) }
        }
        let remove = held.keys.filter { !wanted.contains($0) }.sorted()
        return ServerMapPlan(download: download, remove: remove, skipped: skipped)
    }
}

/// Đọc một tờ của kho bản đồ, .dgn hay tờ máy chủ (.bnto), cho màn xem tờ và chỉ mục tìm kiếm.
public enum MapSheetReader {
    /// Bản vẽ và (khi `index` true) thửa của tờ; với .dgn chỉ dựng thửa khi cần vì `CadastralIndex.build` tốn thời gian.
    public static func read(url: URL, index: Bool) throws -> (drawing: DgnDrawing, index: CadastralSheetIndex?) {
        if ServerMapSheet.isSheetFile(url.lastPathComponent) {
            let sheet = try ServerMapSheet.read(url: url)
            return (sheet.drawing, index ? sheet.index : nil)
        }
        let drawing = try DgnReader.read(url: url)
        return (drawing, index ? CadastralIndex.build(drawing) : nil)
    }

    /// Thửa của tờ.
    public static func index(url: URL) throws -> CadastralSheetIndex {
        if ServerMapSheet.isSheetFile(url.lastPathComponent) { return try ServerMapSheet.read(url: url).index }
        return CadastralIndex.build(try DgnReader.read(url: url))
    }
}

/// Liên kết / mã ghép của máy chủ trung tâm: trang Tiếp nhận hay Nhập đơn trên máy tính hiện mã QR `https://<máy chủ>/?ghep=<mã>`
/// (hay `/lam-viec/chup?ghep=<mã>`); dán nguyên mã cũng được.
public struct CentralPairLink: Sendable, Equatable {
    /// Gốc máy chủ trong liên kết ("https://banin.id.vn"); nil khi chỉ dán mã.
    public var server: URL?
    public var code: String

    public init?(_ text: String) {
        let trimmed = text.trimmingCharacters(in: .whitespacesAndNewlines)
        if let components = URLComponents(string: trimmed), let scheme = components.scheme?.lowercased(),
           scheme == "https" || scheme == "http", let host = components.host, !host.isEmpty {
            guard let code = components.queryItems?.first(where: { $0.name == "ghep" })?.value, Self.isCode(code) else { return nil }
            var root = URLComponents()
            root.scheme = scheme
            root.host = host
            root.port = components.port
            server = root.url
            self.code = code
            return
        }
        guard Self.isCode(trimmed) else { return nil }
        server = nil
        code = trimmed
    }

    /// Mã máy chủ phát (`secrets.token_urlsafe(24)`, 32 ký tự); máy chủ nhận 20–100 ký tự.
    static func isCode(_ text: String) -> Bool {
        (20...100).contains(text.count) && text.unicodeScalars.allSatisfy {
            CharacterSet.alphanumerics.contains($0) && $0.isASCII || $0 == "-" || $0 == "_"
        }
    }
}
