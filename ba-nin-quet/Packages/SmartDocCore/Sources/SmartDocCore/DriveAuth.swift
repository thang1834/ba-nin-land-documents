import CryptoKit
import Foundation
import Security

public enum DriveError: LocalizedError, Equatable {
    case notConfigured
    case needsSignIn
    case needsClientSecret
    case signInTimedOut
    case signInFailed(String)
    case pickerCancelled
    case pickerEmpty
    case notAFolder
    case accountMismatch(String)
    case wrongParent
    case folderNotFound
    case noWriteAccess
    case forbidden
    case storageQuota
    case sessionExpired
    case network
    case server(Int)
    case badResponse
    case checksumMismatch
    case localFileMissing

    public var errorDescription: String? {
        switch self {
        case .notConfigured: return "Chưa có Google Client ID. Hãy nhập trong Cài đặt."
        case .needsSignIn: return "Cần đăng nhập Google."
        case .needsClientSecret: return "Google yêu cầu client secret. Hãy nhập trong Cài đặt."
        case .signInTimedOut: return "Quá thời gian đăng nhập. Hãy thử lại."
        case .signInFailed(let r): return "Đăng nhập Google không thành công: \(r)."
        case .pickerCancelled: return "Đã hủy chọn thư mục."
        case .pickerEmpty: return "Chưa chọn thư mục nào."
        case .notAFolder: return "Mục vừa chọn không phải thư mục."
        case .accountMismatch(let a): return "Bạn vừa chọn bằng tài khoản \(a), khác tài khoản đang dùng. Chưa đổi gì."
        case .wrongParent: return "File trên Drive không nằm trong thư mục đã chọn."
        case .folderNotFound: return "Không tìm thấy thư mục Drive, hoặc tài khoản này không có quyền xem."
        case .noWriteAccess: return "Tài khoản này không có quyền ghi vào thư mục Drive."
        case .forbidden: return "Drive từ chối yêu cầu."
        case .storageQuota: return "Tài khoản Drive đã hết dung lượng."
        case .sessionExpired: return "Phiên tải lên đã hết hạn."
        case .network: return "Mất kết nối mạng."
        case .server(let c): return "Drive báo lỗi \(c)."
        case .badResponse: return "Drive trả dữ liệu không đọc được."
        case .checksumMismatch: return "File trên Drive không khớp file trên máy."
        case .localFileMissing: return "Không tìm thấy file đã xuất trên máy."
        }
    }
}

public struct OAuthTokens: Codable, Equatable, Sendable {
    public let accessToken: String
    public let refreshToken: String?
    public let expiresIn: Int
    /// Các quyền Google thật sự cấp, cách nhau dấu cách. Người dùng có thể bỏ tích một quyền ở trang đồng ý.
    public var scope: String? = nil

    enum CodingKeys: String, CodingKey {
        case accessToken = "access_token"
        case refreshToken = "refresh_token"
        case expiresIn = "expires_in"
        case scope
    }

    /// Google có cấp quyền này không. Không trả danh sách thì coi như đã cấp đúng quyền xin.
    public func grants(_ access: DriveAccess) -> Bool {
        guard let scope else { return true }
        return scope.split(separator: " ").contains { $0 == access.scope }
    }
}

/// Mức quyền Drive. App cần quyền toàn bộ để thấy thư mục ngày và thôn do người khác tạo; tối thiểu là của các bản cũ.
public enum DriveAccess: String, Codable, CaseIterable, Sendable {
    /// `drive.file`: chỉ thư mục chọn qua Google Picker và file do app tạo.
    case picked
    /// `drive`: toàn bộ Drive, cần khi muốn so trùng với file của đồng nghiệp.
    case full

    public var scope: String {
        switch self {
        case .picked: return "https://www.googleapis.com/auth/drive.file"
        case .full: return "https://www.googleapis.com/auth/drive"
        }
    }
}

public struct OAuthCallback: Equatable, Sendable {
    public let code: String
    /// ID người dùng chọn trong Google Picker.
    public let pickedIDs: [String]
}

/// OAuth cho app Mac theo hướng dẫn của Google: client Desktop, trình duyệt hệ thống,
/// chuyển hướng về `127.0.0.1`, luôn dùng PKCE. App Mac là public client nên secret chỉ là tùy chọn.
public struct GoogleOAuth: Sendable {
    static let authURL = URL(string: "https://accounts.google.com/o/oauth2/v2/auth")!
    static let tokenURL = URL(string: "https://oauth2.googleapis.com/token")!

    public let clientID: String
    public let clientSecret: String?
    let session: URLSession

    public init?(clientID: String, clientSecret: String? = nil, session: URLSession = URLSession(configuration: .ephemeral)) {
        let trimmed = clientID.trimmingCharacters(in: .whitespacesAndNewlines)
        guard trimmed.hasSuffix(".apps.googleusercontent.com"), trimmed.count > 28 else { return nil }
        self.clientID = trimmed
        let secret = clientSecret?.trimmingCharacters(in: .whitespacesAndNewlines)
        self.clientSecret = secret?.isEmpty == false ? secret : nil
        self.session = session
    }

    public static func makeVerifier() -> String {
        var bytes = [UInt8](repeating: 0, count: 48)
        _ = SecRandomCopyBytes(kSecRandomDefault, bytes.count, &bytes)
        return base64URL(Data(bytes))
    }

    public static func challenge(for verifier: String) -> String {
        base64URL(Data(SHA256.hash(data: Data(verifier.utf8))))
    }

    static func base64URL(_ data: Data) -> String {
        data.base64EncodedString().replacingOccurrences(of: "+", with: "-")
            .replacingOccurrences(of: "/", with: "_").replacingOccurrences(of: "=", with: "")
    }

    /// `chooseAccount`: Google luôn hỏi chọn Gmail (nút Đổi Gmail), kể cả khi trình duyệt chỉ đăng nhập một tài khoản.
    public func authorizationURL(challenge: String, state: String, redirectURI: String, access: DriveAccess,
                                 chooseAccount: Bool = false) -> URL {
        var c = URLComponents(url: Self.authURL, resolvingAgainstBaseURL: false)!
        var items: [URLQueryItem] = [
            .init(name: "client_id", value: clientID),
            .init(name: "redirect_uri", value: redirectURI),
            .init(name: "response_type", value: "code"),
            .init(name: "scope", value: access.scope),
            .init(name: "code_challenge", value: challenge),
            .init(name: "code_challenge_method", value: "S256"),
            .init(name: "state", value: state),
            .init(name: "access_type", value: "offline"),
            .init(name: "prompt", value: chooseAccount ? "select_account consent" : "consent"),
        ]
        if access == .picked {
            items.append(.init(name: "trigger_onepick", value: "true"))
            items.append(.init(name: "allow_folder_selection", value: "true"))
        }
        c.queryItems = items
        return c.url!
    }

    /// Mở Google Picker để chọn thư mục. Google không cho `drive.file` đi cùng scope khác, nên URL này
    /// luôn dùng `drive.file`, không phụ thuộc mức quyền đang đăng nhập. `prompt=consent` là bắt buộc.
    public func pickerURL(challenge: String, state: String, redirectURI: String, loginHint: String?) -> URL {
        var c = URLComponents(url: authorizationURL(challenge: challenge, state: state, redirectURI: redirectURI, access: .picked),
                              resolvingAgainstBaseURL: false)!
        var items = c.queryItems ?? []
        items.append(.init(name: "mimetypes", value: DriveClient.folderType))
        if let loginHint, !loginHint.isEmpty { items.append(.init(name: "login_hint", value: loginHint)) }
        c.queryItems = items
        return c.url!
    }

    /// Đọc kết quả chuyển hướng. Sai `state` thì từ chối.
    public func callback(from items: [URLQueryItem], expectedState: String) throws -> OAuthCallback {
        func value(_ name: String) -> String? { items.first { $0.name == name }?.value }
        guard value("state") == expectedState else { throw DriveError.signInFailed("sai mã kiểm tra") }
        if let error = value("error") {
            throw error == "access_denied" ? DriveError.pickerCancelled : DriveError.signInFailed(error)
        }
        guard let code = value("code"), !code.isEmpty else { throw DriveError.signInFailed("thiếu mã") }
        let picked = (value("picked_file_ids") ?? "").split(separator: ",").map(String.init)
        return OAuthCallback(code: code, pickedIDs: picked)
    }

    /// `exchanging`: đổi mã vừa nhận lúc đăng nhập. Google từ chối thì báo đúng lý do Google trả (mã cắt cụt, sai
    /// redirect, client…) thay cho "Cần đăng nhập", vì người dùng vừa đăng nhập xong và câu chung không chỉ ra chỗ hỏng.
    private func token(_ fields: [String: String], exchanging: Bool = false) async throws -> OAuthTokens {
        var fields = fields
        if let clientSecret { fields["client_secret"] = clientSecret }
        var request = URLRequest(url: Self.tokenURL)
        request.httpMethod = "POST"
        request.setValue("application/x-www-form-urlencoded", forHTTPHeaderField: "Content-Type")
        var form = URLComponents()
        form.queryItems = fields.map { URLQueryItem(name: $0.key, value: $0.value) }
        request.httpBody = Data((form.percentEncodedQuery ?? "").replacingOccurrences(of: "+", with: "%2B").utf8)
        let data: Data, response: URLResponse
        do { (data, response) = try await session.data(for: request) } catch { throw DriveError.network }
        guard let http = response as? HTTPURLResponse else { throw DriveError.badResponse }
        if http.statusCode == 400 || http.statusCode == 401 {
            // Client Desktop có thể đòi secret: nói rõ để người dùng biết cần nhập thêm.
            if String(decoding: data, as: UTF8.self).contains("client_secret") { throw DriveError.needsClientSecret }
            if exchanging {
                throw DriveError.signInFailed("Google từ chối mã đăng nhập (\(Self.googleReason(data) ?? "HTTP \(http.statusCode)"))")
            }
            throw DriveError.needsSignIn
        }
        guard http.statusCode == 200, let tokens = try? JSONDecoder().decode(OAuthTokens.self, from: data) else {
            throw DriveError.server(http.statusCode)
        }
        return tokens
    }

    public func exchange(code: String, verifier: String, redirectURI: String) async throws -> OAuthTokens {
        try await token(["client_id": clientID, "code": code, "code_verifier": verifier,
                         "grant_type": "authorization_code", "redirect_uri": redirectURI], exchanging: true)
    }

    /// `{"error":"invalid_grant","error_description":"Bad Request"}` ra `invalid_grant: Bad Request`.
    static func googleReason(_ data: Data) -> String? {
        struct Body: Decodable {
            let error: String
            let error_description: String?
        }
        guard let body = try? JSONDecoder().decode(Body.self, from: data) else { return nil }
        return [body.error, body.error_description].compactMap { $0 }.filter { !$0.isEmpty }.joined(separator: ": ")
    }

    public func refresh(_ refreshToken: String) async throws -> OAuthTokens {
        try await token(["client_id": clientID, "refresh_token": refreshToken, "grant_type": "refresh_token"])
    }
}

public protocol TokenVault: Sendable {
    func load() -> String?
    func save(_ refreshToken: String) throws
    func clear()
}

/// Refresh token nằm trong Keychain của người dùng, không ghi ra file hay log.
public struct KeychainVault: TokenVault {
    let service: String
    let account: String

    public init(service: String = "com.stephhoang.smartdocscanner.drive", account: String = "refresh-token") {
        self.service = service
        self.account = account
    }

    private var base: [String: Any] {
        [kSecClass as String: kSecClassGenericPassword, kSecAttrService as String: service,
         kSecAttrAccount as String: account]
    }

    public func load() -> String? {
        var query = base
        query[kSecReturnData as String] = true
        query[kSecMatchLimit as String] = kSecMatchLimitOne
        var out: CFTypeRef?
        guard SecItemCopyMatching(query as CFDictionary, &out) == errSecSuccess, let data = out as? Data else { return nil }
        return String(data: data, encoding: .utf8)
    }

    public func save(_ refreshToken: String) throws {
        clear()
        var item = base
        item[kSecValueData as String] = Data(refreshToken.utf8)
        item[kSecAttrAccessible as String] = Self.accessible
        guard SecItemAdd(item as CFDictionary, nil) == errSecSuccess else {
            throw DriveError.signInFailed("không lưu được vào Keychain")
        }
    }

    public func clear() { SecItemDelete(base as CFDictionary) }

    /// iPhone: lượt tự tải lên Drive chạy nền lúc máy khóa (`BGProcessingTask`), nên phiên đọc được từ lần mở khóa đầu sau
    /// khi bật máy. Mac giữ như cũ (Keychain kiểu file của macOS không dùng mức này).
    #if os(iOS)
    private static let accessible = kSecAttrAccessibleAfterFirstUnlock
    #else
    private static let accessible = kSecAttrAccessibleWhenUnlocked
    #endif

    /// Phiên lưu từ bản trước chỉ đọc được khi máy mở khóa: đổi sang mức của `save`. Gọi lúc app đang mở (máy đã mở khóa).
    public func allowAfterFirstUnlock() {
        #if os(iOS)
        let change = [kSecAttrAccessible as String: Self.accessible]
        SecItemUpdate(base as CFDictionary, change as CFDictionary)
        #endif
    }
}

/// Cấp access token. Chỉ một lần làm mới tại một thời điểm.
public actor DriveSession {
    private let oauth: GoogleOAuth
    private let vault: TokenVault
    private var accessToken: String?
    private var expiry = Date.distantPast
    private var refreshing: Task<String, Error>?

    public init(oauth: GoogleOAuth, vault: TokenVault) {
        self.oauth = oauth
        self.vault = vault
    }

    public func adopt(_ tokens: OAuthTokens) throws {
        if let refresh = tokens.refreshToken { try vault.save(refresh) }
        accessToken = tokens.accessToken
        expiry = Date().addingTimeInterval(TimeInterval(tokens.expiresIn) - 60)
    }

    public func token(forceRefresh: Bool = false) async throws -> String {
        if !forceRefresh, let accessToken, Date() < expiry { return accessToken }
        if let refreshing { return try await refreshing.value }
        guard let refreshToken = vault.load() else { throw DriveError.needsSignIn }
        let oauth = oauth
        let task = Task { try await oauth.refresh(refreshToken) }
        let wrapper = Task<String, Error> {
            let tokens = try await task.value
            try self.adopt(tokens)
            return tokens.accessToken
        }
        refreshing = wrapper
        defer { refreshing = nil }
        return try await wrapper.value
    }
}
