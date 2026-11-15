import Foundation

public struct DriveItem: Codable, Equatable, Sendable {
    public struct Capabilities: Codable, Equatable, Sendable {
        public let canAddChildren: Bool?
    }

    public let id: String
    public let name: String
    public let mimeType: String?
    public let md5Checksum: String?
    public let size: String?
    public let ownedByMe: Bool?
    public let createdTime: String?
    public let capabilities: Capabilities?
    /// Drive có thể không trả trường này khi quyền bị giới hạn.
    public let parents: [String]?
    /// Thuộc tính công khai của file (`properties`): Bá Nin Quét ghi dấu nội dung PDF lô quét vào đây (`DriveContent`).
    public let properties: [String: String]?

    public var isFolder: Bool { mimeType == DriveClient.folderType }
}

public enum UploadStatus: Equatable, Sendable {
    case incomplete(offset: Int64)
    case complete(DriveItem)
}

/// Gọi Drive API v3. Chỉ dùng GET, POST, PUT: app không xóa và không sửa file sẵn có trên Drive.
public final class DriveClient: Sendable {
    public static let folderType = "application/vnd.google-apps.folder"
    static let api = "https://www.googleapis.com/drive/v3"
    static let uploadAPI = "https://www.googleapis.com/upload/drive/v3/files"
    static let fileFields = "id,name,mimeType,md5Checksum,size,ownedByMe,createdTime,capabilities/canAddChildren,parents,properties"
    static let chunkSize = 5 * 1024 * 1024

    public typealias TokenProvider = @Sendable (_ forceRefresh: Bool) async throws -> String
    public typealias Sleeper = @Sendable (_ seconds: Double) async throws -> Void

    private let session: URLSession
    private let token: TokenProvider
    private let sleeper: Sleeper
    private let maxAttempts: Int

    public init(session: URLSession = URLSession(configuration: .ephemeral), token: @escaping TokenProvider,
                maxAttempts: Int = 6,
                sleeper: @escaping Sleeper = { try await Task.sleep(for: .seconds($0)) }) {
        self.session = session
        self.token = token
        self.maxAttempts = maxAttempts
        self.sleeper = sleeper
    }

    private func backoff(_ attempt: Int) async throws {
        try await sleeper(min(pow(2, Double(attempt)), 32) + Double.random(in: 0...0.5))
    }

    private func authorized(_ request: URLRequest, force: Bool = false) async throws -> URLRequest {
        var request = request
        request.setValue("Bearer \(try await token(force))", forHTTPHeaderField: "Authorization")
        return request
    }

    /// Lỗi 403 của Drive: giới hạn tốc độ thì thử lại, hết dung lượng và thiếu quyền thì dừng.
    private func isRateLimited(_ data: Data) -> Bool {
        let text = String(decoding: data, as: UTF8.self)
        return text.contains("RateLimitExceeded") || text.contains("rateLimitExceeded")
    }

    private func classify403(_ data: Data) -> DriveError {
        String(decoding: data, as: UTF8.self).contains("storageQuotaExceeded") ? .storageQuota : .forbidden
    }

    /// Gửi yêu cầu có thử lại giới hạn khi mạng lỗi, 429, 5xx và token hết hạn.
    /// `idempotent` là false với thao tác tạo mới: máy chủ có thể đã làm xong dù phản hồi bị mất,
    /// nên không gửi lại mù mà để người gọi đọc lại trạng thái.
    private func send(_ request: URLRequest, body: Data? = nil, idempotent: Bool = true) async throws -> (Data, HTTPURLResponse) {
        var refreshed = false
        var attempt = 0
        while true {
            try Task.checkCancellation()
            let signed = try await authorized(request)
            do {
                let data: Data, response: URLResponse
                if let body {
                    (data, response) = try await session.upload(for: signed, from: body)
                } else {
                    (data, response) = try await session.data(for: signed)
                }
                guard let http = response as? HTTPURLResponse else { throw DriveError.badResponse }
                switch http.statusCode {
                case 401 where !refreshed:
                    refreshed = true
                    _ = try await token(true)
                    continue
                case 401:
                    throw DriveError.needsSignIn
                case 403 where !isRateLimited(data):
                    throw classify403(data)
                case 403, 429, 500, 502, 503, 504:
                    guard idempotent, attempt + 1 < maxAttempts else { throw DriveError.server(http.statusCode) }
                default:
                    return (data, http)
                }
            } catch let error as URLError where error.code != .cancelled {
                guard idempotent, attempt + 1 < maxAttempts else { throw DriveError.network }
            }
            try await backoff(attempt)
            attempt += 1
        }
    }

    private func decode<T: Decodable>(_ type: T.Type, _ data: Data) throws -> T {
        guard let value = try? JSONDecoder().decode(type, from: data) else { throw DriveError.badResponse }
        return value
    }

    /// Gmail của phiên vừa đăng nhập. Drive không nhận token vừa cấp thì báo đúng chỗ đó, không gộp vào "Cần đăng nhập".
    public static func signedInAccount(accessToken: String, session: URLSession = URLSession(configuration: .ephemeral)) async throws -> String {
        do {
            return try await DriveClient(session: session, token: { _ in accessToken }).accountEmail()
        } catch DriveError.needsSignIn {
            throw DriveError.signInFailed("Drive không nhận phiên vừa đăng nhập")
        }
    }

    public func accountEmail() async throws -> String {
        struct About: Decodable {
            struct User: Decodable { let emailAddress: String }
            let user: User
        }
        var c = URLComponents(string: "\(Self.api)/about")!
        c.queryItems = [.init(name: "fields", value: "user(emailAddress)")]
        let (data, http) = try await send(URLRequest(url: c.url!))
        guard http.statusCode == 200 else { throw DriveError.server(http.statusCode) }
        return try decode(About.self, data).user.emailAddress
    }

    /// ID có thể đến từ ô nhập tay hoặc chuyển hướng, nên không ghép thẳng vào URL.
    static func isValidID(_ id: String) -> Bool {
        !id.isEmpty && id.allSatisfy { $0.isASCII && ($0.isLetter || $0.isNumber || $0 == "-" || $0 == "_") }
    }

    public func item(id: String) async throws -> DriveItem {
        guard Self.isValidID(id) else { throw DriveError.folderNotFound }
        var c = URLComponents(string: "\(Self.api)/files/\(id)")!
        c.queryItems = [.init(name: "fields", value: Self.fileFields), .init(name: "supportsAllDrives", value: "true")]
        let (data, http) = try await send(URLRequest(url: c.url!))
        if http.statusCode == 404 { throw DriveError.folderNotFound }
        guard http.statusCode == 200 else { throw DriveError.server(http.statusCode) }
        return try decode(DriveItem.self, data)
    }

    /// Mọi mục trực tiếp trong thư mục. Tên được lọc ở phía app, không đưa vào câu truy vấn.
    public func children(of parent: String) async throws -> [DriveItem] {
        guard Self.isValidID(parent) else { throw DriveError.folderNotFound }
        return try await files(matching: "'\(parent)' in parents and trashed = false")
    }

    /// Thư mục người khác chia sẻ trực tiếp cho tài khoản này. App iPhone không có Google Picker: người dùng duyệt
    /// thư mục ngay trong app để chọn thư mục gốc, và gốc chung của cả xã thường nằm ở đây.
    public func sharedFolders() async throws -> [DriveItem] {
        try await files(matching: "sharedWithMe = true and mimeType = '\(Self.folderType)' and trashed = false")
    }

    /// Mọi trang kết quả của một câu truy vấn cố định. Không ghép chữ người dùng gõ vào `query`.
    private func files(matching query: String) async throws -> [DriveItem] {
        struct Page: Decodable {
            let files: [DriveItem]
            let nextPageToken: String?
        }
        var out: [DriveItem] = []
        var pageToken: String?
        repeat {
            var c = URLComponents(string: "\(Self.api)/files")!
            c.queryItems = [
                .init(name: "q", value: query),
                .init(name: "fields", value: "nextPageToken,files(\(Self.fileFields))"),
                .init(name: "pageSize", value: "1000"),
                .init(name: "supportsAllDrives", value: "true"),
                .init(name: "includeItemsFromAllDrives", value: "true"),
            ]
            if let pageToken { c.queryItems?.append(.init(name: "pageToken", value: pageToken)) }
            let (data, http) = try await send(URLRequest(url: c.url!))
            if http.statusCode == 404 { throw DriveError.folderNotFound }
            guard http.statusCode == 200 else { throw DriveError.server(http.statusCode) }
            let page = try decode(Page.self, data)
            out += page.files
            pageToken = page.nextPageToken
        } while pageToken != nil
        return out
    }

    public func createFolder(name: String, parent: String) async throws -> DriveItem {
        var c = URLComponents(string: "\(Self.api)/files")!
        c.queryItems = [.init(name: "fields", value: Self.fileFields), .init(name: "supportsAllDrives", value: "true")]
        var request = URLRequest(url: c.url!)
        request.httpMethod = "POST"
        request.setValue("application/json; charset=UTF-8", forHTTPHeaderField: "Content-Type")
        let body = try JSONSerialization.data(withJSONObject: ["name": name, "mimeType": Self.folderType, "parents": [parent]])
        let (data, http) = try await send(request, body: body, idempotent: false)
        guard http.statusCode == 200 else { throw DriveError.server(http.statusCode) }
        return try decode(DriveItem.self, data)
    }

    /// Mở phiên tải lên, trả về URL phiên. URL này tự mang quyền ghi nên không được log.
    /// `properties`: thuộc tính công khai gắn vào file mới (dấu nội dung, `DriveContent`); nil hay rỗng là không gắn gì.
    public func startUpload(name: String, parent: String, size: Int64, properties: [String: String]? = nil) async throws -> URL {
        var c = URLComponents(string: Self.uploadAPI)!
        c.queryItems = [.init(name: "uploadType", value: "resumable"), .init(name: "supportsAllDrives", value: "true"),
                        .init(name: "fields", value: "id,name,md5Checksum,size,parents")]
        var request = URLRequest(url: c.url!)
        request.httpMethod = "POST"
        request.setValue("application/json; charset=UTF-8", forHTTPHeaderField: "Content-Type")
        request.setValue("application/pdf", forHTTPHeaderField: "X-Upload-Content-Type")
        request.setValue(String(size), forHTTPHeaderField: "X-Upload-Content-Length")
        var meta: [String: Any] = ["name": name, "parents": [parent]]
        if let properties, !properties.isEmpty { meta["properties"] = properties }
        let body = try JSONSerialization.data(withJSONObject: meta)
        let (_, http) = try await send(request, body: body)
        guard http.statusCode == 200, let location = http.value(forHTTPHeaderField: "Location"), let url = URL(string: location) else {
            throw DriveError.server(http.statusCode)
        }
        return url
    }

    private func offset(from http: HTTPURLResponse) -> Int64 {
        guard let range = http.value(forHTTPHeaderField: "Range"), let last = range.split(separator: "-").last,
              let end = Int64(last) else { return 0 }
        return end + 1
    }

    /// Hỏi trạng thái phiên. Dùng sau khi mất phản hồi để không tải trùng.
    public func status(of session: URL, total: Int64) async throws -> UploadStatus {
        var request = URLRequest(url: session)
        request.httpMethod = "PUT"
        request.setValue("bytes */\(total)", forHTTPHeaderField: "Content-Range")
        let (data, http) = try await send(request, body: Data())
        switch http.statusCode {
        case 200, 201: return .complete(try decode(DriveItem.self, data))
        case 308: return .incomplete(offset: offset(from: http))
        case 404, 410: throw DriveError.sessionExpired
        default: throw DriveError.server(http.statusCode)
        }
    }

    /// Tải file theo từng phần, tiếp tục từ `start`. Lỗi giữa chừng thì hỏi trạng thái rồi đi tiếp.
    public func upload(file: URL, to sessionURL: URL, total: Int64, from start: Int64,
                       progress: @Sendable (Int64) -> Void) async throws -> DriveItem {
        guard let handle = try? FileHandle(forReadingFrom: file) else { throw DriveError.localFileMissing }
        defer { try? handle.close() }
        var offset = start
        var failures = 0
        var refreshed = false

        func recover() async throws -> DriveItem? {
            failures += 1
            guard failures < maxAttempts else { throw DriveError.network }
            try await backoff(failures)
            switch try await status(of: sessionURL, total: total) {
            case .complete(let item): return item
            case .incomplete(let next):
                guard next <= total else { throw DriveError.badResponse }
                offset = next
                return nil
            }
        }

        while true {
            try Task.checkCancellation()
            try handle.seek(toOffset: UInt64(offset))
            let chunk = try handle.read(upToCount: Self.chunkSize) ?? Data()
            guard !chunk.isEmpty else { throw DriveError.localFileMissing }
            var request = URLRequest(url: sessionURL)
            request.httpMethod = "PUT"
            request.setValue("bytes \(offset)-\(offset + Int64(chunk.count) - 1)/\(total)", forHTTPHeaderField: "Content-Range")
            do {
                let signed = try await authorized(request)
                let (data, response) = try await session.upload(for: signed, from: chunk)
                guard let http = response as? HTTPURLResponse else { throw DriveError.badResponse }
                switch http.statusCode {
                case 200, 201:
                    progress(total)
                    return try decode(DriveItem.self, data)
                case 308:
                    let next = self.offset(from: http)
                    guard next <= total else { throw DriveError.badResponse }
                    if next > offset {
                        offset = next
                        failures = 0
                        progress(offset)
                    } else {
                        // Máy chủ không nhận thêm byte nào. 308 đã là trạng thái mới nhất nên không cần hỏi lại;
                        // tính là lỗi để không lặp vô hạn. Nhật ký phiên được giữ để lần sau đi tiếp.
                        failures += 1
                        guard failures < maxAttempts else { throw DriveError.network }
                        try await backoff(failures)
                    }
                case 401 where !refreshed:
                    refreshed = true
                    _ = try await token(true)
                case 401:
                    throw DriveError.needsSignIn
                case 404, 410:
                    throw DriveError.sessionExpired
                case 403 where !isRateLimited(data):
                    throw classify403(data)
                case 403, 429, 500, 502, 503, 504:
                    if let done = try await recover() { return done }
                default:
                    throw DriveError.server(http.statusCode)
                }
            } catch let error as URLError where error.code != .cancelled {
                if let done = try await recover() { return done }
            }
        }
    }
}
