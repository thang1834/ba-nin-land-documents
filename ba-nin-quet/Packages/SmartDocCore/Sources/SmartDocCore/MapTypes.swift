import Foundation

// Kiểu dữ liệu chung của chế độ Bản đồ: bản vẽ MicroStation (DGN V7 và V8) đã đọc ra, thửa đất dựng từ bản vẽ, sổ cấp
// giấy theo thôn (Excel) và danh mục file bản đồ. Bộ đọc, bộ dựng thửa và chỉ mục tra cứu nằm ở các file `Dgn*`,
// `Cadastral*`, `Map*` riêng; file này chỉ giữ kiểu để các phần ấy và giao diện dùng chung một ngôn ngữ.
//
// Toạ độ luôn tính bằng mét trong hệ toạ độ của chính file (bản đồ địa chính là VN-2000: x là hướng Đông, y là hướng
// Bắc), đã nhân đơn vị và cộng gốc toạ độ của file. Hai tờ cạnh nhau vì thế ghép khít khi vẽ chung.

// MARK: - Hình học

public struct MapPoint: Hashable, Sendable, Codable {
    public var x: Double
    public var y: Double

    public init(_ x: Double, _ y: Double) {
        self.x = x
        self.y = y
    }

    public static func + (a: MapPoint, b: MapPoint) -> MapPoint { MapPoint(a.x + b.x, a.y + b.y) }
    public static func - (a: MapPoint, b: MapPoint) -> MapPoint { MapPoint(a.x - b.x, a.y - b.y) }
    public func distance(to other: MapPoint) -> Double { hypot(x - other.x, y - other.y) }
}

public struct MapRect: Hashable, Sendable, Codable {
    public var minX: Double
    public var minY: Double
    public var maxX: Double
    public var maxY: Double

    public init(minX: Double, minY: Double, maxX: Double, maxY: Double) {
        self.minX = minX
        self.minY = minY
        self.maxX = maxX
        self.maxY = maxY
    }

    /// Khung rỗng: hợp với khung nào cũng ra chính khung đó.
    public static let empty = MapRect(minX: .infinity, minY: .infinity, maxX: -.infinity, maxY: -.infinity)

    public init<S: Sequence>(points: S) where S.Element == MapPoint {
        var rect = MapRect.empty
        for point in points { rect.include(point) }
        self = rect
    }

    public var isEmpty: Bool { !(minX <= maxX && minY <= maxY) }
    public var width: Double { isEmpty ? 0 : maxX - minX }
    public var height: Double { isEmpty ? 0 : maxY - minY }
    public var center: MapPoint { MapPoint((minX + maxX) / 2, (minY + maxY) / 2) }

    public mutating func include(_ point: MapPoint) {
        minX = Swift.min(minX, point.x)
        minY = Swift.min(minY, point.y)
        maxX = Swift.max(maxX, point.x)
        maxY = Swift.max(maxY, point.y)
    }

    public func union(_ other: MapRect) -> MapRect {
        if isEmpty { return other }
        if other.isEmpty { return self }
        return MapRect(minX: Swift.min(minX, other.minX), minY: Swift.min(minY, other.minY),
                       maxX: Swift.max(maxX, other.maxX), maxY: Swift.max(maxY, other.maxY))
    }

    public func contains(_ point: MapPoint) -> Bool {
        point.x >= minX && point.x <= maxX && point.y >= minY && point.y <= maxY
    }

    public func intersects(_ other: MapRect) -> Bool {
        !isEmpty && !other.isEmpty && minX <= other.maxX && other.minX <= maxX && minY <= other.maxY && other.minY <= maxY
    }

    public func insetBy(_ amount: Double) -> MapRect {
        isEmpty ? self : MapRect(minX: minX - amount, minY: minY - amount, maxX: maxX + amount, maxY: maxY + amount)
    }
}

// MARK: - Bản vẽ DGN

/// Hình của một phần tử sau khi đọc. Phần tử phức (complex chain/shape) đã nối thành một đường; cung, elip và đường
/// cong đã xấp xỉ bằng đoạn thẳng với sai lệch không quá 1 cm.
public enum DgnGeometry: Sendable, Equatable {
    /// Đường hở: line, line string, curve, arc, complex chain, elip hở.
    case polyline([MapPoint])
    /// Vùng kín: shape, complex shape, elip/tròn. Vòng không lặp lại điểm đầu ở cuối.
    case polygon([MapPoint])
    case text(DgnText)
    /// Điểm đơn: line có hai đầu trùng nhau.
    case point(MapPoint)
}

public struct DgnText: Sendable, Equatable {
    /// Điểm gốc của chữ như file lưu: góc dưới trái của dòng chữ, ở cả V7 lẫn V8 và với mọi `justification` (đo trên các
    /// tờ V8 chuyển từ V7: gốc trùng gốc V7 tới mm dù mã căn lề là gì).
    public var origin: MapPoint
    /// Chiều cao chữ, mét.
    public var height: Double
    /// Chiều rộng một ký tự, mét.
    public var width: Double
    /// Góc xoay, radian, ngược chiều kim đồng hồ.
    public var rotation: Double
    /// Mã justification thô của MicroStation: 0 trái-trên, 1 trái-giữa, 2 trái-dưới, 6 giữa-trên, 7 giữa-giữa,
    /// 8 giữa-dưới, 12 phải-trên, 13 phải-giữa, 14 phải-dưới. Chỉ để biết; `origin` đã là góc dưới trái.
    public var justification: Int
    public var font: Int
    /// Chữ thô như file lưu (bản đồ địa chính cũ dùng bảng mã TCVN3/ABC với phông .Vn...). Khi `unicode` khác nil, đây
    /// vẫn là byte gốc (có cả mã đầu `FF FE`): đọc chữ qua `VietnameseLegacyText.text(of:)`, đừng giải `bytes` trực tiếp.
    public var bytes: [UInt8]
    /// Chữ khi file lưu Unicode (V8 lưu UTF-16 hoặc Latin-1 sau mã đầu `FF FE`); nil khi chữ là 8 bit.
    public var unicode: String?

    public init(origin: MapPoint, height: Double, width: Double, rotation: Double, justification: Int, font: Int,
                bytes: [UInt8], unicode: String?) {
        self.origin = origin
        self.height = height
        self.width = width
        self.rotation = rotation
        self.justification = justification
        self.font = font
        self.bytes = bytes
        self.unicode = unicode
    }
}

public struct DgnElement: Sendable, Equatable {
    /// Mã loại phần tử MicroStation (3 line, 4 line string, 6 shape, 7 text node, 11 curve, 12 complex chain,
    /// 14 complex shape, 15 elip, 16 cung, 17 text). Thành phần của chain/shape đã gộp nên mang mã của phần tử gốc;
    /// thành phần của cell mang mã của chính nó và có `cell`.
    public var type: Int
    /// Level như người dùng thấy trong MicroStation: V7 là số 1...63; V8 là số level theo bảng level của file (file V8
    /// chuyển từ V7 giữ cùng số), không phải mã nội bộ.
    public var level: Int
    /// Chỉ số màu 0...255 trong bảng màu.
    public var color: Int
    /// Độ dày nét 0...31.
    public var weight: Int
    /// Kiểu nét 0...7.
    public var style: Int
    public var geometry: DgnGeometry
    /// Tên cell chứa phần tử, nếu phần tử là thành phần của một cell.
    public var cell: String?
    /// Graphic group, 0 là không thuộc nhóm nào.
    public var group: Int

    public init(type: Int, level: Int, color: Int, weight: Int, style: Int, geometry: DgnGeometry, cell: String? = nil,
                group: Int = 0) {
        self.type = type
        self.level = level
        self.color = color
        self.weight = weight
        self.style = style
        self.geometry = geometry
        self.cell = cell
        self.group = group
    }
}

public struct DgnDrawing: Sendable {
    /// 7 hoặc 8.
    public var version: Int
    /// Phần tử đồ hoạ theo thứ tự trong file, đã bỏ phần tử bị xoá.
    public var elements: [DgnElement]
    public var bounds: MapRect
    /// Tên level theo số level, nếu file có (V8).
    public var levelNames: [Int: String]
    /// 256 màu dạng 0xRRGGBB nếu file có bảng màu riêng; nil thì dùng bảng mặc định của MicroStation.
    public var colorTable: [UInt32]?
    /// Level đang tắt hiển thị trong file (MicroStation không vẽ), theo số level như `DgnElement.level`.
    public var hiddenLevels: Set<Int>

    public init(version: Int, elements: [DgnElement], bounds: MapRect, levelNames: [Int: String] = [:],
                colorTable: [UInt32]? = nil, hiddenLevels: Set<Int> = []) {
        self.version = version
        self.elements = elements
        self.bounds = bounds
        self.levelNames = levelNames
        self.colorTable = colorTable
        self.hiddenLevels = hiddenLevels
    }
}

public enum DgnReadError: LocalizedError, Equatable {
    case notDgn
    case unsupported(String)
    case corrupted(String)

    public var errorDescription: String? {
        switch self {
        case .notDgn: return "File không phải bản vẽ MicroStation (.dgn)."
        case .unsupported(let detail): return "Chưa đọc được kiểu bản vẽ này: \(detail)."
        case .corrupted(let detail): return "Bản vẽ bị hỏng: \(detail)."
        }
    }
}

// MARK: - Thửa đất

/// Một thửa trên tờ bản đồ địa chính: nhãn (số thửa, diện tích, loại đất, tên chủ nếu có) và ranh thửa.
public struct CadastralParcel: Sendable, Codable, Hashable {
    /// Số thửa.
    public var number: Int
    /// Diện tích ghi trên nhãn, m².
    public var area: Double?
    /// Mã loại đất ghi trên nhãn (ONT, LUC, CLN, ...).
    public var landUse: String?
    /// Tên chủ ghi trên bản đồ (một số tờ có), đã đổi sang Unicode.
    public var owner: String?
    /// Chỗ đặt nhãn số thửa.
    public var label: MapPoint
    /// Ranh thửa (vòng ngoài), rỗng khi không dựng được ranh quanh nhãn.
    public var ring: [MapPoint]
    /// Diện tích tính từ ranh, m²; nil khi không có ranh.
    public var ringArea: Double?
    /// Khung của ranh; không có ranh thì là khung nhỏ quanh nhãn.
    public var bounds: MapRect

    public init(number: Int, area: Double?, landUse: String?, owner: String?, label: MapPoint, ring: [MapPoint],
                ringArea: Double?, bounds: MapRect) {
        self.number = number
        self.area = area
        self.landUse = landUse
        self.owner = owner
        self.label = label
        self.ring = ring
        self.ringArea = ringArea
        self.bounds = bounds
    }
}

public struct CadastralSheetIndex: Sendable, Codable, Hashable {
    public var parcels: [CadastralParcel]
    public var bounds: MapRect

    public init(parcels: [CadastralParcel], bounds: MapRect) {
        self.parcels = parcels
        self.bounds = bounds
    }
}

// MARK: - Sổ cấp giấy theo thôn (Excel)

/// Một dòng của sổ theo dõi cấp GCN (file Excel mỗi xã, mỗi trang tính một thôn): STT, Số tờ, Số thửa, Hộ, Số phát
/// hành, Số vào sổ, Ngày vào sổ, Ghi chú. Cột nào thiếu thì để nil.
public struct ParcelRegisterEntry: Sendable, Codable, Hashable {
    /// Tên file Excel bỏ đuôi, thường là tên xã (Cẩm Lý).
    public var commune: String
    /// Tên trang tính, thường là tên thôn.
    public var hamlet: String
    /// Số dòng trong trang tính (1 là dòng đầu).
    public var row: Int
    public var sheet: Int?
    /// Các số thửa của dòng: ô có thể ghi nhiều thửa ("12, 13", "12+13", "12-13" là hai thửa).
    public var parcels: [Int]
    /// Chữ gốc của ô số thửa.
    public var parcelText: String
    /// Tên hộ / chủ sử dụng.
    public var holder: String
    /// Số phát hành (seri GCN) như ô ghi; chuẩn hoá thành "AB 123456" khi nhận ra.
    public var serial: String?
    public var bookNumber: String?
    public var bookDate: String?
    public var note: String?

    public init(commune: String, hamlet: String, row: Int, sheet: Int?, parcels: [Int], parcelText: String,
                holder: String, serial: String?, bookNumber: String?, bookDate: String?, note: String?) {
        self.commune = commune
        self.hamlet = hamlet
        self.row = row
        self.sheet = sheet
        self.parcels = parcels
        self.parcelText = parcelText
        self.holder = holder
        self.serial = serial
        self.bookNumber = bookNumber
        self.bookDate = bookDate
        self.note = note
    }
}

// MARK: - Danh mục file bản đồ

public struct MapSheetFile: Sendable, Codable, Hashable, Identifiable {
    public var id: String { relativePath }
    /// Đường dẫn so với thư mục gốc bản đồ, dùng "/".
    public var relativePath: String
    /// Thư mục cấp một dưới gốc (tên xã); "" khi file nằm thẳng ở gốc.
    public var commune: String
    /// Đường dẫn thư mục con dưới thư mục xã; "" khi file nằm thẳng trong thư mục xã.
    public var folder: String
    /// Số tờ đọc từ tên file ("DC 100" → 100, "dc129" → 129, "to 48" → 48, "DC 117-kx" → 117).
    public var sheet: Int?
    /// Tên file bỏ đuôi.
    public var title: String
    public var size: Int64
    public var modified: Date

    public init(relativePath: String, commune: String, folder: String, sheet: Int?, title: String, size: Int64,
                modified: Date) {
        self.relativePath = relativePath
        self.commune = commune
        self.folder = folder
        self.sheet = sheet
        self.title = title
        self.size = size
        self.modified = modified
    }
}

/// Một kết quả tra cứu: thửa trên bản đồ, dòng sổ cấp giấy, hoặc cả hai khi khớp được tờ/thửa.
public struct MapSearchHit: Sendable, Hashable, Identifiable {
    public var id: String
    /// File tờ bản đồ chứa thửa (nil khi chỉ có dòng sổ mà chưa thấy tờ).
    public var file: MapSheetFile?
    public var parcel: CadastralParcel?
    public var register: ParcelRegisterEntry?
    /// Dòng chính, ví dụ "Tờ 100 · Thửa 25".
    public var title: String
    /// Dòng phụ: tên chủ, diện tích, loại đất, seri.
    public var subtitle: String
    /// Tên chỉ gần giống câu tìm (sai một chữ cái ở một từ): không có tên nào khớp đúng nên đưa tên gần nhất ra.
    public var approximate: Bool

    public init(id: String, file: MapSheetFile?, parcel: CadastralParcel?, register: ParcelRegisterEntry?, title: String,
                subtitle: String, approximate: Bool = false) {
        self.id = id
        self.file = file
        self.parcel = parcel
        self.register = register
        self.title = title
        self.subtitle = subtitle
        self.approximate = approximate
    }
}
