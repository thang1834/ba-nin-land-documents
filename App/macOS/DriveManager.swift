import SmartDocCore
import SwiftUI

/// Tải lô đã xuất lên Google Drive. Chỉ chạy khi người dùng bấm, và luôn hỏi lại trước khi gửi.
@MainActor
final class DriveManager: NSObject, ObservableObject {
    static let shared = DriveManager()
    static let defaultFolderID = "1j4ve1tBdi3_bnvCcGWVDCSLUZj7oESMw"

    struct Result: Identifiable {
        let id = UUID()
        let report: UploadReport
        let batchID: UUID
    }

    @Published var account: String? = UserDefaults.standard.string(forKey: "driveAccount")
    @Published var isUploading = false { didSet { AppModel.shared.uploadInProgress = isUploading } }
    @Published var progress: UploadProgress?
    @Published var result: Result?

    private let vault = KeychainVault()
    private var session: DriveSession?
    private var sessionClientID = ""
    private let secretVault = KeychainVault(account: "client-secret")
    private var uploadTask: Task<Void, Never>?

    var isSignedIn: Bool { account != nil && vault.load() != nil }

    var clientID: String {
        get {
            UserDefaults.standard.string(forKey: "driveClientID")
                ?? (Bundle.main.object(forInfoDictionaryKey: "SDGoogleClientID") as? String) ?? ""
        }
        set {
            UserDefaults.standard.set(newValue, forKey: "driveClientID")
            objectWillChange.send()
        }
    }

    /// Không bắt buộc: Google coi app Mac là public client, nhưng có thể đòi secret của client Desktop.
    var clientSecret: String {
        get { secretVault.load() ?? "" }
        set {
            if newValue.isEmpty { secretVault.clear() } else { try? secretVault.save(newValue) }
            session = nil
            objectWillChange.send()
        }
    }

    var folderID: String {
        get { UserDefaults.standard.string(forKey: "driveFolderID") ?? Self.defaultFolderID }
        set {
            UserDefaults.standard.set(newValue, forKey: "driveFolderID")
            objectWillChange.send()
        }
    }

    /// Mặc định là quyền tối thiểu. Đổi mức quyền phải đăng nhập lại.
    var access: DriveAccess {
        get { DriveAccess(rawValue: UserDefaults.standard.string(forKey: "driveAccess") ?? "") ?? .picked }
        set {
            guard newValue != access else { return }
            UserDefaults.standard.set(newValue.rawValue, forKey: "driveAccess")
            signOut()
        }
    }

    private var journalURL: URL {
        AppModel.supportRoot.appendingPathComponent("Drive/uploads.json")
    }

    private func oauth() throws -> GoogleOAuth {
        guard let oauth = GoogleOAuth(clientID: clientID, clientSecret: clientSecret) else { throw DriveError.notConfigured }
        return oauth
    }

    private func driveSession() throws -> DriveSession {
        let oauth = try oauth()
        if let session, sessionClientID == oauth.clientID { return session }
        let fresh = DriveSession(oauth: oauth, vault: vault)
        session = fresh
        sessionClientID = oauth.clientID
        return fresh
    }

    private func client() throws -> DriveClient {
        let session = try driveSession()
        return DriveClient(token: { force in try await session.token(forceRefresh: force) })
    }

    // MARK: Đăng nhập

    /// Mở trình duyệt hệ thống rồi nhận kết quả trên `127.0.0.1`.
    /// Ở mức quyền tối thiểu, người dùng chọn thư mục đích trong Google Picker.
    func signIn(then next: (@MainActor () -> Void)? = nil) {
        Task {
            do {
                let oauth = try oauth()
                let access = access
                let verifier = GoogleOAuth.makeVerifier()
                let state = GoogleOAuth.makeVerifier()
                let server = try await LoopbackServer.start(expectedState: state)
                defer { server.stop() }
                let url = oauth.authorizationURL(challenge: GoogleOAuth.challenge(for: verifier), state: state,
                                                 redirectURI: server.redirectURI, access: access)
                NSWorkspace.shared.open(url)
                let items = try await server.waitForCallback(timeout: 300)
                NSApp.activate(ignoringOtherApps: true)
                let result = try oauth.callback(from: items, expectedState: state)
                let tokens = try await oauth.exchange(code: result.code, verifier: verifier, redirectURI: server.redirectURI)
                guard tokens.refreshToken != nil else { throw DriveError.signInFailed("Google không cấp quyền lâu dài") }
                try await driveSession().adopt(tokens)
                if access == .picked {
                    guard let picked = result.pickedIDs.first else { throw DriveError.signInFailed("chưa chọn thư mục Drive") }
                    folderID = picked
                }
                let email = try await client().accountEmail()
                account = email
                UserDefaults.standard.set(email, forKey: "driveAccount")
                AppModel.shared.say("Đã đăng nhập \(email).")
                next?()
            } catch { AppModel.shared.show(error) }
        }
    }

    func signOut() {
        vault.clear()
        session = nil
        account = nil
        UserDefaults.standard.removeObject(forKey: "driveAccount")
        objectWillChange.send()
    }

    // MARK: Tải lên

    /// Nút Tải lên Drive: kiểm tra đủ điều kiện rồi hỏi lại, nêu rõ thư mục và tài khoản.
    func requestUpload() {
        let model = AppModel.shared
        guard let batch = model.currentBatch else { return }
        guard !model.isExporting else { return }
        guard let revision = batch.exportedRevision else {
            model.alert = AppAlert(title: "Lô chưa xuất", message: "Hãy nhấn Xuất lô trước khi tải lên Drive.")
            return
        }
        if batch.changedSinceExport {
            model.alert = AppAlert(title: "Lô đã thay đổi sau lần xuất", message: "Hãy Xuất lô lại để bản trên Drive đúng với hồ sơ mới nhất.")
            return
        }
        let folder = model.exportFolder.appendingPathComponent(Naming.sanitizedBatchName(batch.name))
        let files = ((try? FileManager.default.contentsOfDirectory(at: folder, includingPropertiesForKeys: nil)) ?? [])
            .filter { $0.pathExtension.lowercased() == "pdf" }
            .sorted { $0.lastPathComponent < $1.lastPathComponent }
        guard !files.isEmpty else {
            model.alert = AppAlert(title: "Không thấy file đã xuất", message: "Hãy Xuất lô lại rồi tải lên.")
            return
        }
        guard (try? oauth()) != nil else {
            model.alert = AppAlert(title: "Chưa kết nối Google Drive", message: DriveError.notConfigured.localizedDescription)
            return
        }
        guard isSignedIn else {
            signIn { [weak self] in self?.requestUpload() }
            return
        }
        let day = DriveLayout.dayFolderName(batchName: batch.name, createdAt: batch.createdAt)
        Task {
            do {
                let uploader = try makeUploader()
                let root = try await uploader.checkAccess()
                let limit = access == .picked ? " Ở quyền tối thiểu, app chỉ so trùng với những file nó thấy được." : ""
                model.prompt = ExportPrompt(
                    title: "Tải lô \(batch.name) lên Drive?",
                    message: "\(files.count) file vào \(root.name) / \(day), tài khoản \(account ?? ""). File trên máy được giữ nguyên, file đã có trên Drive không bị ghi đè.\(limit)",
                    confirm: "Tải lên") { [weak self] in self?.start(batch: batch, revision: revision, files: files, day: day) }
            } catch { handle(error) }
        }
    }

    private func makeUploader() throws -> DriveUploader {
        DriveUploader(client: try client(), rootFolderID: folderID, journalURL: journalURL)
    }

    /// `revision` là bản đã xuất ra các file này. Export bị khóa trong lúc tải nên file không đổi giữa chừng.
    private func start(batch: Batch, revision: Int, files: [URL], day: String) {
        guard !isUploading else { return }
        isUploading = true
        progress = nil
        uploadTask = Task {
            defer {
                isUploading = false
                progress = nil
                uploadTask = nil
            }
            do {
                let report = try await makeUploader().upload(files: files, dayName: day) { value in
                    Task { @MainActor in DriveManager.shared.progress = value }
                }
                if report.isComplete { AppModel.shared.noteUploaded(batch.id, revision: revision) }
                result = Result(report: report, batchID: batch.id)
            } catch is CancellationError {
                AppModel.shared.say("Đã dừng tải lên. Tải lại sẽ đi tiếp từ chỗ dừng.")
            } catch { handle(error) }
        }
    }

    func cancel() { uploadTask?.cancel() }

    func retry() {
        result = nil
        requestUpload()
    }

    private func handle(_ error: Error) {
        if case DriveError.needsSignIn = error {
            signOut()
            AppModel.shared.alert = AppAlert(title: "Cần đăng nhập lại Google", message: "Phiên đăng nhập đã hết. Nhấn Tải lên Drive để đăng nhập.")
            return
        }
        AppModel.shared.show(error)
    }
}

struct DriveProgressView: View {
    @EnvironmentObject private var drive: DriveManager

    var body: some View {
        VStack(spacing: 10) {
            ProgressView(value: drive.progress?.fraction ?? 0).frame(width: 260)
            if let progress = drive.progress {
                Text("Đang tải file \(progress.fileIndex)/\(progress.fileCount)").monospacedDigit()
            } else {
                Text("Đang kiểm tra thư mục Drive…")
            }
            Button("Dừng") { drive.cancel() }
        }
        .padding(24)
        .background(.regularMaterial, in: RoundedRectangle(cornerRadius: 14))
    }
}

struct DriveResultSheet: View {
    @EnvironmentObject private var drive: DriveManager
    @Environment(\.dismiss) private var dismiss

    private var problems: [(String, String)] {
        guard let report = drive.result?.report else { return [] }
        return report.names.compactMap { name in
            switch report.outcomes[name] {
            case .conflict: return (name, "Trên Drive có file cùng tên nhưng khác nội dung. Chưa tải.")
            case .failed(let reason): return (name, reason)
            default: return nil
            }
        }
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            if let report = drive.result?.report {
                Label(report.isComplete ? "Đã có đủ trên Drive" : "Chưa tải xong",
                      systemImage: report.isComplete ? "checkmark.icloud.fill" : "exclamationmark.icloud.fill")
                    .font(.title2)
                    .foregroundStyle(report.isComplete ? Color.green : Color.orange)
                Text("Thư mục \(report.dayFolderName): tải mới \(report.uploaded), đã có sẵn \(report.alreadyThere), trùng tên khác nội dung \(report.conflicts), lỗi \(report.failed).")
                    .monospacedDigit()
                if !problems.isEmpty {
                    List(problems, id: \.0) { item in
                        VStack(alignment: .leading) {
                            Text(item.0).font(.body.monospaced())
                            Text(item.1).font(.callout).foregroundStyle(.secondary)
                        }
                    }
                    .frame(height: 180)
                }
            }
            HStack {
                Spacer()
                if drive.result?.report.failed ?? 0 > 0 {
                    Button("Thử lại") { drive.retry() }
                }
                Button("Đóng") { dismiss() }.keyboardShortcut(.defaultAction)
            }
        }
        .padding(22)
        .frame(width: 480)
    }
}
