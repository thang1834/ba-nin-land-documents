import Foundation

/// Các thư mục Drive đã chọn hoặc đã tải vào, mới nhất trước, riêng từng tài khoản Google.
///
/// Chỉ để đổi nhanh thư mục đích mà không mở trình duyệt. Không cấp thêm quyền gì: thư mục vẫn được
/// kiểm lại trước mỗi lượt tải, hỏng thì bị bỏ khỏi danh sách.
public struct DriveRecentFolders: Equatable, Sendable {
    /// Số thư mục giữ cho mỗi tài khoản.
    public static let limit = 8

    public private(set) var folders: [DriveDestination] = []

    public init() {}

    /// Đọc bản đã lưu. Dữ liệu hỏng coi như chưa có gì; dòng trùng, thiếu tên hay vượt giới hạn bị bỏ.
    public init(data: Data?) {
        guard let data, let saved = try? JSONDecoder().decode([DriveDestination].self, from: data) else { return }
        for folder in saved.reversed() { note(folder) }
    }

    public var data: Data { (try? JSONEncoder().encode(folders)) ?? Data() }

    /// Thư mục của đúng tài khoản này, mới nhất trước. Chưa đăng nhập thì không có gì:
    /// thư mục của người này không bao giờ được mời cho người khác.
    public func list(for account: String?) -> [DriveDestination] {
        guard let account, !account.isEmpty else { return [] }
        return folders.filter { DriveFolderPicker.sameAccount($0.account, account) }
    }

    /// Đưa thư mục vừa dùng lên đầu. Cùng ID trong cùng tài khoản chỉ giữ một dòng, theo tên mới nhất.
    public mutating func note(_ folder: DriveDestination) {
        guard !folder.id.isEmpty, !folder.name.isEmpty, !folder.account.isEmpty else { return }
        remove(id: folder.id, account: folder.account)
        folders.insert(folder, at: 0)
        // Cắt riêng từng tài khoản: người này dùng nhiều không đẩy mất thư mục của người kia.
        var kept = 0
        folders = folders.filter { item in
            guard DriveFolderPicker.sameAccount(item.account, folder.account) else { return true }
            kept += 1
            return kept <= Self.limit
        }
    }

    public mutating func remove(id: String, account: String) {
        folders.removeAll { $0.id == id && DriveFolderPicker.sameAccount($0.account, account) }
    }
}

extension UploadReport {
    /// Một dòng báo xong khi mọi file đã nằm trên Drive đúng nội dung. Nil là còn trùng tên, còn lỗi
    /// hoặc không có file nào: khi đó phải mở bảng kết quả, không báo gọn.
    public func doneLine(folder: String) -> String? {
        guard isComplete, !outcomes.isEmpty else { return nil }
        let name = [folderName, folder].first { !$0.isEmpty } ?? "Drive"
        if uploaded == 0 { return "\(name) đã có đủ \(alreadyThere) file." }
        if alreadyThere == 0 { return "Đã tải \(uploaded) file lên \(name)." }
        return "Đã tải \(uploaded) file lên \(name), \(alreadyThere) file đã có sẵn."
    }
}
