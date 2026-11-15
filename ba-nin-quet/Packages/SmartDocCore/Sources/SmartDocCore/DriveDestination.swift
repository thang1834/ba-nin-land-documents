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
    /// Dấu nội dung (`DriveContent`): file cùng tên trên Drive mang đúng dấu này là cùng bản, dù PDF do máy khác dựng
    /// nên khác MD5. Nil là chỉ so MD5 (lô đơn, cách cũ).
    public let contentKey: String?
    /// MD5 các bản đã gửi trước đó của cùng nội dung (`BatchExporter.sentUploadChecksums`): file cùng tên trên Drive mang một
    /// trong các MD5 này là "đã có", dù `file` vừa dựng lại ra byte khác.
    public let sent: Set<String>

    public init(folders: [String], file: URL, contentKey: String? = nil, sent: Set<String> = []) {
        self.folders = folders
        self.file = file
        self.contentKey = contentKey
        self.sent = sent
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

    /// Link thư mục dán vào bảng chọn thư mục: `https://drive.google.com/drive/folders/<id>?…`, `…/drive/u/0/folders/<id>`
    /// hay kiểu cũ `…/open?id=<id>` ra `<id>`; chữ khác (ID gõ thẳng) giữ nguyên.
    public static func folderID(fromLink text: String) -> String {
        let trimmed = text.trimmingCharacters(in: .whitespacesAndNewlines)
        if let range = trimmed.range(of: "/folders/") {
            return String(trimmed[range.upperBound...].prefix { $0.isLetter || $0.isNumber || $0 == "-" || $0 == "_" })
        }
        if let items = URLComponents(string: trimmed)?.queryItems, let id = items.first(where: { $0.name == "id" })?.value {
            return id
        }
        return trimmed
    }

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
