import ActivityKit
import Foundation

// Dùng chung cho app và phần mở rộng SmartDocLiveActivity (Dynamic Island, màn khóa): app gửi trạng thái, phần mở rộng vẽ.
// Đổi gì ở đây thì hai bên đổi cùng lúc vì cùng biên dịch file này.

/// Một việc chạy lâu của app: đồng bộ với Mac, AI đọc phiếu kê, tải lên Drive, xuất lô, gửi lệnh in.
struct JobActivityAttributes: ActivityAttributes {
    enum Kind: String, Codable, Hashable, CaseIterable {
        case sync, slip, drive, export, print
    }

    struct ContentState: Codable, Hashable {
        enum Stage: String, Codable, Hashable {
            case running, done, failed
        }

        var stage: Stage
        /// Dòng chính, ngắn: "Đang tải 3/12", "Đọc được 5 dòng".
        var status: String
        /// Dòng phụ: nơi file vào, đường mạng, việc phải làm tiếp.
        var detail: String?
        /// 0…1; nil khi không đo được (đồng bộ, AI đang đọc): hiện đồng hồ chạy thay vòng tiến độ.
        var progress: Double?
        /// Số đếm ngắn cạnh đảo: "3/12", "45%".
        var counter: String?
        /// Lúc dự kiến xong, `LiveJob` tự ước từ tiến độ và lúc bắt đầu: đảo đếm ngược tới đó.
        var eta: Date?
    }

    var kind: Kind
    /// Việc làm trên cái gì: tên lô, tên Mac, tên người trên đơn, máy in.
    var subject: String
    var startedAt: Date
}

extension JobActivityAttributes.Kind {
    /// Tên việc, hiện ở dòng đầu.
    var title: String {
        switch self {
        case .sync: "Đồng bộ với Mac"
        case .slip: "Đọc phiếu kê"
        case .drive: "Tải lên Drive"
        case .export: "Xuất lô"
        case .print: "In"
        }
    }

    var symbol: String {
        switch self {
        case .sync: "arrow.triangle.2.circlepath"
        case .slip: "sparkles"
        case .drive: "icloud.and.arrow.up"
        case .export: "archivebox"
        case .print: "printer"
        }
    }

    /// Nút trên đảo mở rộng và thẻ màn khóa.
    var openLabel: String {
        switch self {
        case .drive, .export: "Mở lô"
        case .slip: "Mở đơn"
        case .sync, .print: "Mở"
        }
    }

    /// Chạm vào đảo hay thẻ màn khóa: mở app ở đúng khu của việc. Dùng chung lược đồ `smartdoc-sync` của mã QR ghép (app đã
    /// đăng ký), máy chủ `job`: `smartdoc-sync://job/drive`.
    var link: URL { URL(string: "smartdoc-sync://job/\(rawValue)")! }

    init?(link url: URL) {
        guard url.scheme?.lowercased() == "smartdoc-sync", url.host()?.lowercased() == "job" else { return nil }
        self.init(rawValue: url.lastPathComponent)
    }
}
