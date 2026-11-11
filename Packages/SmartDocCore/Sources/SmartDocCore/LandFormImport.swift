import Foundation

// KHUNG TẠM: chữ ký API đã chốt, phần thân do gói "nhập đơn có sẵn" viết thay.

/// Một file PDF đơn có sẵn đã tách thành hồ sơ đơn: thông tin đọc từ chữ của PDF, các trang giữ nguyên làm trang quét.
public struct LandFormImportResult: Sendable {
    public var record: LandFormRecord
    /// Các trang đơn (và trang danh sách thửa), mỗi trang là PDF một trang giữ nguyên dữ liệu gốc: vào ô Đơn của hồ sơ.
    public var formPages: [PagePayload]
    /// Trang căn cước (nếu file có): vào GT của hồ sơ.
    public var cardPages: [PagePayload]

    public init(record: LandFormRecord, formPages: [PagePayload], cardPages: [PagePayload]) {
        self.record = record
        self.formPages = formPages
        self.cardPages = cardPages
    }
}

public enum LandFormImport {
    public enum Failure: LocalizedError, Equatable {
        /// File không phải Đơn đăng ký đất đai (không có tiêu đề đơn trong lớp chữ).
        case notAForm(String)
        case unreadable(String)

        public var errorDescription: String? {
            switch self {
            case .notAForm(let name): return "\(name) không phải file Đơn đăng ký đất đai."
            case .unreadable(let name): return "Không đọc được \(name)."
            }
        }
    }

    /// File PDF có phải Đơn đăng ký đất đai không (xem lớp chữ của trang đầu).
    public static func looksLikeForm(pdf url: URL) -> Bool { false }

    /// Đọc một file PDF đơn (do trang Nhập đơn của ba-nin in ra, hoặc do app này xuất).
    public static func read(pdf url: URL) throws -> LandFormImportResult {
        throw Failure.unreadable(url.lastPathComponent)
    }
}
