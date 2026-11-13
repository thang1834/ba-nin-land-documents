#if os(macOS)
import CryptoKit
import Foundation
import Security

/// Nội dung `latest.json`.
public struct UpdateManifest: Codable, Equatable, Sendable {
    public let version: String
    public let build: Int
    /// Tên file gói nằm cùng thư mục với `latest.json`.
    public let file: String
    public let sha256: String
    public let notes: String?

    public init(version: String, build: Int, file: String, sha256: String, notes: String?) {
        self.version = version
        self.build = build
        self.file = file
        self.sha256 = sha256
        self.notes = notes
    }
}

public enum UpdateError: LocalizedError, Equatable {
    case noFeed
    case feedUnreachable
    case badManifest
    case unsafePackagePath
    case badScheme
    case checksumMismatch
    case packageHasNoApp
    case wrongBundleID
    case wrongArchitecture
    case notNewer
    case badSignature
    case wrongTeam
    case noTrustAnchor
    case notWritable
    case busy
    case installFailed(String)

    public var errorDescription: String? {
        switch self {
        case .noFeed: return "Chưa có nguồn cập nhật. Hãy chọn gói cập nhật từ file."
        case .feedUnreachable: return "Không đọc được nguồn cập nhật."
        case .badManifest: return "Thông tin cập nhật không hợp lệ."
        case .unsafePackagePath: return "Đường dẫn gói cập nhật không an toàn."
        case .badScheme: return "Nguồn cập nhật phải là file trên máy hoặc HTTPS."
        case .checksumMismatch: return "Gói cập nhật bị hỏng (sai SHA-256)."
        case .packageHasNoApp: return "Gói không chứa app."
        case .wrongBundleID: return "Gói này không phải của SmartDoc Scanner."
        case .wrongArchitecture: return "Gói không chạy được trên máy này."
        case .notNewer: return "Gói không mới hơn bản đang chạy."
        case .badSignature: return "Chữ ký của gói không hợp lệ."
        case .wrongTeam: return "Gói được ký bởi người khác."
        case .noTrustAnchor: return "Bản đang chạy chưa được ký nên không xác thực được gói cập nhật."
        case .notWritable: return "Không có quyền thay app ở vị trí hiện tại. Hãy chuyển app vào thư mục Applications."
        case .busy: return "Đang quét hoặc xuất lô. Hãy làm xong rồi cập nhật. Nếu vừa hủy quét trên iPhone, hãy thử lại sau 10 phút."
        case .installFailed(let reason): return "Không thay được app: \(reason). Bản cũ vẫn giữ nguyên."
        }
    }
}

public struct AppIdentity: Sendable {
    public let bundleID: String
    public let version: String
    public let build: Int
    /// Trống khi app chỉ ký ad-hoc; khi đó không có gì để xác thực gói nên không cập nhật được.
    public let teamID: String?

    public init(bundleID: String, version: String, build: Int, teamID: String?) {
        self.bundleID = bundleID
        self.version = version
        self.build = build
        self.teamID = teamID
    }
}

public enum AppUpdater {
    /// So phiên bản dạng `1.2.3`, rồi tới build.
    public static func isNewer(version: String, build: Int, than current: String, build currentBuild: Int) -> Bool {
        switch version.compare(current, options: .numeric) {
        case .orderedDescending: return true
        case .orderedAscending: return false
        case .orderedSame: return build > currentBuild
        }
    }

    public static func parse(_ data: Data) throws -> UpdateManifest {
        guard let manifest = try? JSONDecoder().decode(UpdateManifest.self, from: data),
              !manifest.version.isEmpty, manifest.sha256.count == 64,
              manifest.sha256.allSatisfy(\.isHexDigit) else { throw UpdateError.badManifest }
        return manifest
    }

    /// Gói chỉ được nằm cùng thư mục với `latest.json`: một tên file, không có đường dẫn.
    public static func packageURL(feed: URL, manifest: UpdateManifest) throws -> URL {
        guard feed.isFileURL || feed.scheme?.lowercased() == "https" else { throw UpdateError.badScheme }
        let name = manifest.file
        guard !name.isEmpty, name == (name as NSString).lastPathComponent, name != "..", name != ".",
              !name.contains("/"), !name.contains("\\"), !name.contains("%"), !name.contains("?"), !name.contains("#"),
              name.lowercased().hasSuffix(".zip") else { throw UpdateError.unsafePackagePath }
        return feed.deletingLastPathComponent().appendingPathComponent(name)
    }

    public static func sha256(of url: URL) throws -> String {
        let handle = try FileHandle(forReadingFrom: url)
        defer { try? handle.close() }
        var hasher = SHA256()
        while let part = try handle.read(upToCount: 1 << 20), !part.isEmpty { hasher.update(data: part) }
        return hasher.finalize().map { String(format: "%02x", $0) }.joined()
    }

    public static func verifyChecksum(of url: URL, expected: String) throws {
        guard try sha256(of: url) == expected.lowercased() else { throw UpdateError.checksumMismatch }
    }

    /// Tìm `.app` ở cấp đầu của thư mục đã giải nén gói.
    public static func findApp(in folder: URL) throws -> URL {
        let items = try FileManager.default.contentsOfDirectory(at: folder, includingPropertiesForKeys: nil)
        guard let app = items.first(where: { $0.pathExtension == "app" }) else { throw UpdateError.packageHasNoApp }
        return app
    }

    /// Mã Team trong chữ ký; nil khi app chỉ ký ad-hoc.
    public static func teamID(of app: URL) throws -> String? {
        var code: SecStaticCode?
        guard SecStaticCodeCreateWithPath(app as CFURL, [], &code) == errSecSuccess, let code else {
            throw UpdateError.badSignature
        }
        var info: CFDictionary?
        guard SecCodeCopySigningInformation(code, SecCSFlags(rawValue: kSecCSSigningInformation), &info) == errSecSuccess,
              let dict = info as? [String: Any] else { throw UpdateError.badSignature }
        return dict[kSecCodeInfoTeamIdentifier as String] as? String
    }

    /// SHA-256 chỉ phát hiện file hỏng; niềm tin nằm ở chữ ký đúng Team với bản đang chạy.
    /// Không có Team để đối chiếu thì từ chối: hai app ad-hoc không chứng minh cùng nhà phát hành.
    public static func verifySignature(of app: URL, expectedTeam: String?) throws {
        guard let expectedTeam, !expectedTeam.isEmpty else { throw UpdateError.noTrustAnchor }
        var code: SecStaticCode?
        guard SecStaticCodeCreateWithPath(app as CFURL, [], &code) == errSecSuccess, let code else {
            throw UpdateError.badSignature
        }
        var requirement: SecRequirement?
        let text = "anchor apple generic and certificate leaf[subject.OU] = \"\(expectedTeam)\""
        guard SecRequirementCreateWithString(text as CFString, [], &requirement) == errSecSuccess else {
            throw UpdateError.badSignature
        }
        let flags = SecCSFlags(rawValue: kSecCSCheckAllArchitectures | kSecCSCheckNestedCode | kSecCSStrictValidate)
        let status = SecStaticCodeCheckValidity(code, flags, requirement)
        if status == errSecCSReqFailed { throw UpdateError.wrongTeam }
        guard status == errSecSuccess else { throw UpdateError.badSignature }
        guard try teamID(of: app) == expectedTeam else { throw UpdateError.wrongTeam }
    }

    /// Kiểm tra gói trước khi thay. Thứ tự: danh tính, kiến trúc, phiên bản, chữ ký.
    public static func validate(app: URL, running: AppIdentity) throws {
        guard let bundle = Bundle(url: app), let id = bundle.bundleIdentifier else { throw UpdateError.packageHasNoApp }
        guard id == running.bundleID else { throw UpdateError.wrongBundleID }
        guard bundle.executableArchitectures?.contains(NSNumber(value: NSBundleExecutableArchitectureARM64)) == true else {
            throw UpdateError.wrongArchitecture
        }
        let version = bundle.object(forInfoDictionaryKey: "CFBundleShortVersionString") as? String ?? ""
        let build = Int(bundle.object(forInfoDictionaryKey: "CFBundleVersion") as? String ?? "") ?? 0
        guard isNewer(version: version, build: build, than: running.version, build: running.build) else {
            throw UpdateError.notNewer
        }
        try verifySignature(of: app, expectedTeam: running.teamID)
    }

    public static func canReplace(app: URL) -> Bool {
        let parent = app.deletingLastPathComponent()
        let fm = FileManager.default
        guard fm.isWritableFile(atPath: parent.path) else { return false }
        let probe = parent.appendingPathComponent(".smartdoc-write-test-\(UUID().uuidString)")
        guard fm.createFile(atPath: probe.path, contents: nil) else { return false }
        try? fm.removeItem(at: probe)
        return true
    }

    /// Đổi tên app cũ sang bản sao lưu, chuyển app mới vào. Lỗi thì khôi phục.
    /// `afterBackup` chỉ dùng trong test để mô phỏng lỗi. Trả về bản sao lưu; người gọi xóa sau khi app mới chạy được.
    @discardableResult
    public static func replace(app current: URL, with fresh: URL, afterBackup: (() throws -> Void)? = nil) throws -> URL {
        guard canReplace(app: current) else { throw UpdateError.notWritable }
        let fm = FileManager.default
        let backup = current.deletingLastPathComponent()
            .appendingPathComponent(".\(current.deletingPathExtension().lastPathComponent)-old-\(UUID().uuidString).app")
        do {
            try fm.moveItem(at: current, to: backup)
        } catch {
            throw UpdateError.installFailed(error.localizedDescription)
        }
        do {
            try afterBackup?()
            try fm.moveItem(at: fresh, to: current)
            return backup
        } catch {
            try? fm.removeItem(at: current)
            try? fm.moveItem(at: backup, to: current)
            throw UpdateError.installFailed(error.localizedDescription)
        }
    }
}
#endif
