import Foundation

// KHUNG TẠM: chữ ký API đã chốt, phần thân do gói "phiếu kê thửa" viết thay.

/// Một dòng của phiếu kê thửa (viết tay hay gõ nhanh): đủ để điền một dòng của bảng thửa trên đơn.
public struct ParcelSlipRow: Codable, Equatable, Sendable, Identifiable {
    public var id: UUID
    /// Số tờ bản đồ, số thửa, diện tích: chữ như trên phiếu ("773,4").
    public var sheet: String
    public var number: String
    public var area: String
    /// Xứ đồng hay tên khu ruộng ghi trên phiếu; rỗng khi phiếu không có.
    public var place: String
    public var note: String
    /// Dòng có chỗ đọc chưa chắc: giao diện tô lên để người dùng đối chiếu với ảnh.
    public var unsure: Bool

    public init(id: UUID = UUID(), sheet: String = "", number: String = "", area: String = "", place: String = "",
                note: String = "", unsure: Bool = false) {
        self.id = id
        self.sheet = sheet
        self.number = number
        self.area = area
        self.place = place
        self.note = note
        self.unsure = unsure
    }
}

/// Kết quả đọc một phiếu kê.
public struct ParcelSlipReading: Equatable, Sendable {
    public var rows: [ParcelSlipRow]
    /// Họ tên ghi trên phiếu, nếu đọc được.
    public var holderName: String
    /// Lời nhắn của bộ đọc cho người dùng (ví dụ "dòng 6 bị mờ"); rỗng khi không có gì.
    public var remarks: String

    public init(rows: [ParcelSlipRow], holderName: String = "", remarks: String = "") {
        self.rows = rows
        self.holderName = holderName
        self.remarks = remarks
    }
}

public enum ParcelQuickEntry {
    /// Gõ nhanh: mỗi dòng một thửa "tờ thửa diện tích [xứ đồng]", ngăn bằng dấu cách, tab hoặc dấu chấm phẩy.
    public static func parse(_ text: String) -> [ParcelSlipRow] { [] }
}

extension LandParcel {
    /// Một dòng phiếu thành một thửa của đơn; địa chỉ, loại đất, thời hạn, nguồn gốc lấy từ `defaults` (dòng mẫu).
    public init(row: ParcelSlipRow, defaults: LandParcel = LandParcel()) {
        self.init(number: row.number, sheet: row.sheet, address: defaults.address, area: row.area,
                  landUse: defaults.landUse, term: defaults.term, origin: defaults.origin)
    }
}

/// Đường gửi yêu cầu HTTP, tách ra để test không cần mạng.
public protocol ParcelSlipTransport: Sendable {
    func send(_ request: URLRequest) async throws -> (Data, HTTPURLResponse)
}

/// Đọc ảnh phiếu kê thửa viết tay bằng Claude (Anthropic Messages API). Ảnh rời máy khi gọi hàm này.
public enum ParcelSlipReader {
    public enum Failure: LocalizedError, Equatable {
        case missingKey
        case rejectedKey
        case refused
        case rateLimited
        case network(String)
        case unreadable(String)

        public var errorDescription: String? {
            switch self {
            case .missingKey: return "Chưa có khóa API. Nhập khóa trong Cài đặt rồi thử lại."
            case .rejectedKey: return "Khóa API không được chấp nhận. Kiểm tra lại khóa trong Cài đặt."
            case .refused: return "AI từ chối đọc ảnh này. Gõ tay các dòng của phiếu."
            case .rateLimited: return "Đang gọi AI quá nhanh hoặc hết hạn mức. Chờ một lát rồi thử lại."
            case .network(let reason): return "Không gọi được AI: \(reason)"
            case .unreadable(let reason): return "Không đọc được kết quả của AI: \(reason)"
            }
        }
    }

    public static let model = "claude-opus-5-5"

    /// Gửi ảnh (JPEG hoặc PNG) và nhận các dòng của phiếu. `transport` nil thì dùng `URLSession`.
    public static func read(image: Data, apiKey: String, transport: ParcelSlipTransport? = nil) async throws -> ParcelSlipReading {
        throw Failure.missingKey
    }
}
