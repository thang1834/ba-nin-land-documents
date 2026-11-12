import Foundation

/// Thư mục Drive đã kiểm: đúng tài khoản, là thư mục, ghi được.
public struct DriveDestination: Codable, Equatable, Sendable {
    public let id: String
    public let name: String
    public let account: String

    public init(id: String, name: String, account: String) {
        self.id = id
        self.name = name
        self.account = account
    }
}

public enum DriveUploadProblem: LocalizedError, Equatable {
    case batchGone
    case batchChanged

    public var errorDescription: String? {
        switch self {
        case .batchGone: return "Không còn lô này."
        case .batchChanged: return "Lô vừa thay đổi. Hãy nhấn Tải lên Drive để gửi bản mới nhất."
        }
    }
}

/// Một file tải theo cây: `folders` là các thư mục con dưới thư mục đích, ví dụ `["An Đức", "CHUACOGIAY_07519_12_34"]`.
public struct DriveTreeFile: Equatable, Sendable {
    public let folders: [String]
    public let file: URL

    public init(folders: [String], file: URL) {
        self.folders = folders
        self.file = file
    }
}

/// Những gì người dùng đã xác nhận. Mọi bước sau chỉ dùng bản này, không đọc lại cài đặt.
public struct DriveUploadPlan: Equatable, Sendable {
    public let batchID: UUID
    public let revision: Int
    public let destination: DriveDestination
    public let files: [URL]
    /// Lô đơn: từng file kèm thư mục con của nó. Rỗng là lô quét, mọi file nằm thẳng trong thư mục đích.
    public let tree: [DriveTreeFile]

    public init(batchID: UUID, revision: Int, destination: DriveDestination, files: [URL]) {
        self.batchID = batchID
        self.revision = revision
        self.destination = destination
        self.files = files
        self.tree = []
    }

    public init(batchID: UUID, revision: Int, destination: DriveDestination, tree: [DriveTreeFile]) {
        self.batchID = batchID
        self.revision = revision
        self.destination = destination
        self.files = tree.map(\.file)
        self.tree = tree
    }

    /// Đối chiếu với trạng thái hiện tại. Nil là PDF vẫn đúng với lô.
    public func problem(batch: Batch?) -> DriveUploadProblem? {
        guard let batch, batch.id == batchID else { return .batchGone }
        return batch.revision == revision ? nil : .batchChanged
    }
}

/// Đọc kết quả Google Picker. Chỉ đọc, không đổi phiên hay đích.
public enum DriveFolderPicker {
    public static func sameAccount(_ a: String, _ b: String) -> Bool { a.caseInsensitiveCompare(b) == .orderedSame }

    public static func verify(folderID: String, account: String, client: DriveClient) async throws -> DriveDestination {
        let item = try await client.item(id: folderID)
        guard item.id == folderID else { throw DriveError.folderNotFound }
        guard item.isFolder else { throw DriveError.notAFolder }
        guard item.capabilities?.canAddChildren == true else { throw DriveError.noWriteAccess }
        return DriveDestination(id: item.id, name: item.name, account: account)
    }

    /// Tài khoản kiểm trước thư mục: chọn nhầm tài khoản thì không đọc gì thêm.
    public static func resolve(_ callback: OAuthCallback, expectedAccount: String?, client: DriveClient) async throws -> DriveDestination {
        guard callback.pickedIDs.count == 1, let id = callback.pickedIDs.first else { throw DriveError.pickerEmpty }
        let account = try await client.accountEmail()
        if let expectedAccount, !sameAccount(expectedAccount, account) { throw DriveError.accountMismatch(account) }
        return try await verify(folderID: id, account: account, client: client)
    }
}
