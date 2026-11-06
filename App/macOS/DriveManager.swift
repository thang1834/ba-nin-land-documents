import SmartDocCore
import SwiftUI

/// Phần chạm mạng và Keychain. Tách ra để kiểm luồng xác nhận bằng bản giả.
struct DriveBackend {
    struct SignIn {
        let account: String
        /// Thư mục chọn trong Picker lúc đăng nhập, đã kiểm.
        var folder: DriveDestination?
        /// Đã chọn nhưng không dùng được.
        var pickProblem: String?
    }

    var isConfigured: @MainActor () -> Bool
    var isSignedIn: @MainActor () -> Bool
    var account: @MainActor () -> String?
    var verify: @MainActor (_ folderID: String, _ account: String) async throws -> DriveDestination
    var pick: @MainActor (_ account: String) async throws -> DriveDestination
    var signIn: @MainActor () async throws -> SignIn
    /// Xóa phiên đã lưu. Test phải thay hàm này để không đụng Keychain thật.
    var clearSession: @MainActor () -> Void
    var upload: @MainActor (_ plan: DriveUploadPlan, _ progress: @escaping @Sendable (UploadProgress) -> Void) async throws -> UploadReport
}

/// Tải lô đã xuất lên Google Drive. Chỉ chạy khi người dùng bấm, và luôn hỏi lại trước khi gửi.
@MainActor
final class DriveManager: NSObject, ObservableObject {
    static let shared = DriveManager()
    static let defaultFolderID = "1j4ve1tBdi3_bnvCcGWVDCSLUZj7oESMw"

    struct Result: Identifiable {
        let id = UUID()
        let report: UploadReport
        let batchID: UUID
        /// Đúng lô, revision và đích của lượt này, để Thử lại không theo lô đang chọn hay cài đặt.
        let plan: DriveUploadPlan
    }

    /// Bản nháp đang chờ xác nhận. Chưa có file nào được gửi khi còn ở đây.
    struct UploadDraft: Identifiable {
        enum Status: Equatable { case checking, ready, needsFolder, picking }

        let id = UUID()
        let batchID: UUID
        let batchName: String
        let revision: Int
        let files: [URL]
        var account: String
        var destination: DriveDestination?
        var status: Status = .checking
        var message: String?
    }

    @Published var draft: UploadDraft?
    @Published var account: String? = UserDefaults.standard.string(forKey: "driveAccount")
    @Published var isUploading = false { didSet { AppModel.shared.uploadInProgress = isUploading } }
    @Published var progress: UploadProgress?
    @Published var result: Result?

    private let vault = KeychainVault()
    private var session: DriveSession?
    private var sessionClientID = ""
    private let secretVault = KeychainVault(account: "client-secret")
    private var uploadTask: Task<Void, Never>?
    private var checkTask: Task<Void, Never>?
    private var pickTask: Task<Void, Never>?
    /// Lượt chọn đang chờ. Kết quả của lượt khác bị bỏ.
    private var currentPick: UUID?
    private var signInTask: Task<Void, Never>?
    private var signInTurn: UUID?
    /// Tăng mỗi lần đăng xuất. Token nhận về từ lượt cũ không được ghi lại.
    private var generation = 0

    /// Lô chốt lúc bấm nút, kể cả khi còn phải đăng nhập.
    private struct LockedLot {
        let id: UUID
        let name: String
        let revision: Int
        let files: [URL]
        /// Thư mục cần kiểm thay cho thư mục đã nhớ, khi thử lại một lượt.
        var folderID: String?
    }

    lazy var backend = liveBackend()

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

    private func liveBackend() -> DriveBackend {
        DriveBackend(
            isConfigured: { [unowned self] in (try? oauth()) != nil },
            isSignedIn: { [unowned self] in isSignedIn },
            account: { [unowned self] in account },
            verify: { [unowned self] folderID, account in
                let client = try client()
                let current = try await client.accountEmail()
                guard DriveFolderPicker.sameAccount(current, account) else { throw DriveError.accountMismatch(current) }
                return try await DriveFolderPicker.verify(folderID: folderID, account: current, client: client)
            },
            pick: { [unowned self] account in try await pickFolder(account: account) },
            signIn: { [unowned self] in try await liveSignIn() },
            clearSession: { [unowned self] in
                vault.clear()
                session = nil
            },
            upload: { [unowned self] plan, progress in
                let client = try client()
                let current = try await client.accountEmail()
                guard DriveFolderPicker.sameAccount(current, plan.destination.account) else { throw DriveError.accountMismatch(current) }
                return try await DriveUploader(client: client, rootFolderID: plan.destination.id, journalURL: journalURL)
                    .uploadDirect(files: plan.files, progress: progress)
            })
    }

    /// Mở Google Picker. Token của lượt này chỉ dùng để kiểm kết quả; phiên đang dùng chỉ đổi khi
    /// cùng tài khoản và cùng mức quyền `drive.file`. Ở quyền toàn bộ, token bị bỏ để không hạ quyền.
    private func pickFolder(account: String) async throws -> DriveDestination {
        let turn = generation
        let oauth = try oauth()
        let verifier = GoogleOAuth.makeVerifier()
        let state = GoogleOAuth.makeVerifier()
        let server = try await LoopbackServer.start(expectedState: state)
        defer { server.stop() }
        NSWorkspace.shared.open(oauth.pickerURL(challenge: GoogleOAuth.challenge(for: verifier), state: state,
                                                redirectURI: server.redirectURI, loginHint: account))
        let items = try await server.waitForCallback(timeout: 300)
        NSApp.activate(ignoringOtherApps: true)
        let callback = try oauth.callback(from: items, expectedState: state)
        let tokens = try await oauth.exchange(code: callback.code, verifier: verifier, redirectURI: server.redirectURI)
        let once = DriveClient(token: { _ in tokens.accessToken })
        let destination = try await DriveFolderPicker.resolve(callback, expectedAccount: account, client: once)
        if access == .picked, tokens.refreshToken != nil { try await adopt(tokens, turn: turn) }
        return destination
    }

    /// Hủy hoặc đăng xuất có thể chen vào lúc đang chờ: không ghi token, và xóa nếu vừa ghi xong.
    private func adopt(_ tokens: OAuthTokens, turn: Int) async throws {
        try Task.checkCancellation()
        guard turn == generation else { throw CancellationError() }
        try await driveSession().adopt(tokens)
        guard turn == generation else {
            backend.clearSession()
            throw CancellationError()
        }
    }

    // MARK: Đăng nhập

    /// Mở trình duyệt hệ thống rồi nhận kết quả trên `127.0.0.1`. Không ghi đích: người gọi quyết định.
    /// Ở mức quyền tối thiểu, người dùng chọn thư mục đích trong Google Picker.
    private func liveSignIn() async throws -> DriveBackend.SignIn {
        let turn = generation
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
        guard access != .picked || !result.pickedIDs.isEmpty else { throw DriveError.signInFailed("chưa chọn thư mục Drive") }
        let once = DriveClient(token: { _ in tokens.accessToken })
        let email = try await once.accountEmail()
        var signedIn = DriveBackend.SignIn(account: email)
        if let picked = result.pickedIDs.first {
            do {
                signedIn.folder = try await DriveFolderPicker.verify(folderID: picked, account: email, client: once)
            } catch { signedIn.pickProblem = error.localizedDescription }
        }
        try await adopt(tokens, turn: turn)
        account = email
        UserDefaults.standard.set(email, forKey: "driveAccount")
        return signedIn
    }

    /// `lot` nil là đăng nhập từ Cài đặt: chưa có bước xác nhận nên đích chọn được nhớ luôn.
    private func beginSignIn(for lot: LockedLot?) {
        signInTask?.cancel()
        let turn = UUID()
        signInTurn = turn
        signInTask = Task {
            do {
                let signedIn = try await backend.signIn()
                guard signInTurn == turn else { return }
                signInTurn = nil
                AppModel.shared.say("Đã đăng nhập \(signedIn.account).")
                if let lot {
                    open(lot, account: signedIn.account, signedIn: signedIn)
                } else if let folder = signedIn.folder {
                    folderID = folder.id
                }
            } catch {
                guard signInTurn == turn else { return }
                signInTurn = nil
                if error is CancellationError || error as? DriveError == .pickerCancelled { return }
                AppModel.shared.show(error)
            }
        }
    }

    func signIn() { beginSignIn(for: nil) }

    /// Hủy mọi lượt đang chạy: đăng nhập, chọn thư mục, xác nhận và tải lên.
    func signOut() {
        generation += 1
        signInTurn = nil
        signInTask?.cancel()
        cancelDraft()
        uploadTask?.cancel()
        backend.clearSession()
        account = nil
        UserDefaults.standard.removeObject(forKey: "driveAccount")
        objectWillChange.send()
    }

    // MARK: Tải lên

    private func exportedFiles(of batch: Batch) -> [URL] {
        let folder = AppModel.shared.exportFolder.appendingPathComponent(Naming.sanitizedBatchName(batch.name))
        return ((try? FileManager.default.contentsOfDirectory(at: folder, includingPropertiesForKeys: nil)) ?? [])
            .filter { $0.pathExtension.lowercased() == "pdf" }
            .sorted { $0.lastPathComponent < $1.lastPathComponent }
    }

    /// Nút Tải lên Drive: kiểm tra đủ điều kiện rồi mở bước xác nhận. Không gửi gì ở đây.
    /// Lô được chốt ngay tại đây, đổi lô trong lúc đăng nhập không làm đổi lô sẽ tải.
    /// `retrying` mở lại đúng lô và thư mục của lượt đó. Lô đã xóa hay đã đổi thì báo, không gửi.
    func requestUpload(retrying plan: DriveUploadPlan? = nil) {
        let model = AppModel.shared
        guard draft == nil, !isUploading else { return }
        if let plan {
            let batch = model.batches.first { $0.id == plan.batchID }
            if let problem = plan.problem(batch: batch, files: batch.map(exportedFiles) ?? []) {
                model.alert = AppAlert(title: "Chưa tải lên", message: problem.localizedDescription)
                return
            }
        }
        let chosen = plan.map { plan in model.batches.first { $0.id == plan.batchID } } ?? model.currentBatch
        guard let batch = chosen else { return }
        guard !model.isExporting else { return }
        guard let revision = batch.exportedRevision else {
            model.alert = AppAlert(title: "Lô chưa xuất", message: "Hãy nhấn Xuất lô trước khi tải lên Drive.")
            return
        }
        if batch.changedSinceExport {
            model.alert = AppAlert(title: "Lô đã thay đổi sau lần xuất", message: "Hãy Xuất lô lại để bản trên Drive đúng với hồ sơ mới nhất.")
            return
        }
        let files = exportedFiles(of: batch)
        guard !files.isEmpty else {
            model.alert = AppAlert(title: "Không thấy file đã xuất", message: "Hãy Xuất lô lại rồi tải lên.")
            return
        }
        guard backend.isConfigured() else {
            model.alert = AppAlert(title: "Chưa kết nối Google Drive", message: DriveError.notConfigured.localizedDescription)
            return
        }
        let lot = LockedLot(id: batch.id, name: batch.name, revision: revision, files: files, folderID: plan?.destination.id)
        guard backend.isSignedIn(), let account = backend.account() else {
            beginSignIn(for: lot)
            return
        }
        open(lot, account: account)
    }

    /// Thư mục chọn lúc đăng nhập chỉ nằm trong bản nháp, tới khi xác nhận mới được nhớ.
    private func open(_ lot: LockedLot, account: String, signedIn: DriveBackend.SignIn? = nil) {
        guard draft == nil, !isUploading else { return }
        var next = UploadDraft(batchID: lot.id, batchName: lot.name, revision: lot.revision, files: lot.files, account: account)
        if let folder = signedIn?.folder {
            next.destination = folder
            next.status = .ready
        } else if let problem = signedIn?.pickProblem {
            next.status = .needsFolder
            next.message = problem
        }
        draft = next
        guard next.status == .checking else { return }
        let folderID = lot.folderID ?? folderID
        checkTask = Task { await check(next.id, folderID: folderID, account: account) }
    }

    /// Đích đã nhớ phải còn dùng được; không thì yêu cầu chọn lại, không tự sang thư mục khác.
    private func check(_ id: UUID, folderID: String, account: String) async {
        do {
            let destination = try await backend.verify(folderID, account)
            guard draft?.id == id, draft?.status == .checking else { return }
            draft?.destination = destination
            draft?.status = .ready
        } catch {
            guard draft?.id == id, draft?.status == .checking else { return }
            if case DriveError.needsSignIn = error {
                draft = nil
                handle(error)
                return
            }
            draft?.status = .needsFolder
            draft?.message = error.localizedDescription
        }
    }

    func chooseFolder() {
        guard let current = draft, current.status == .ready || current.status == .needsFolder else { return }
        let pick = UUID()
        currentPick = pick
        draft?.status = .picking
        draft?.message = nil
        pickTask = Task {
            do {
                let chosen = try await backend.pick(current.account)
                guard currentPick == pick, draft?.id == current.id else { return }
                currentPick = nil
                draft?.destination = chosen
                draft?.status = .ready
            } catch {
                guard currentPick == pick, draft?.id == current.id else { return }
                currentPick = nil
                restoreAfterPick()
                if case DriveError.needsSignIn = error {
                    draft = nil
                    handle(error)
                } else if !(error is CancellationError), error as? DriveError != .pickerCancelled {
                    draft?.message = error.localizedDescription
                }
            }
        }
    }

    /// Đích trước đó giữ nguyên.
    private func restoreAfterPick() {
        draft?.status = draft?.destination == nil ? .needsFolder : .ready
    }

    /// Dừng chờ trình duyệt. Có hiệu lực ngay, kết quả đến muộn bị bỏ.
    func cancelPick() {
        guard draft?.status == .picking else { return }
        currentPick = nil
        pickTask?.cancel()
        restoreAfterPick()
    }

    func cancelDraft() {
        currentPick = nil
        pickTask?.cancel()
        checkTask?.cancel()
        draft = nil
    }

    /// Chốt lô, revision, tài khoản và đích. Đọc lại trạng thái để không gửi bản đã cũ.
    func confirmUpload() {
        guard let current = draft, current.status == .ready, let destination = current.destination, !isUploading else { return }
        let model = AppModel.shared
        let batch = model.batches.first { $0.id == current.batchID }
        let plan = DriveUploadPlan(batchID: current.batchID, revision: current.revision, destination: destination, files: current.files)
        let problem = model.isExporting ? DriveUploadProblem.batchChanged : plan.problem(batch: batch, files: batch.map(exportedFiles) ?? [])
        draft = nil
        if let problem {
            model.alert = AppAlert(title: "Chưa tải lên", message: problem.localizedDescription)
            return
        }
        guard let signedIn = backend.account(), DriveFolderPicker.sameAccount(signedIn, destination.account) else {
            model.alert = AppAlert(title: "Chưa tải lên", message: "Tài khoản Google đã đổi. Hãy nhấn Tải lên Drive để kiểm tra lại.")
            return
        }
        folderID = destination.id
        start(plan)
    }

    /// Đích và các file lấy từ `plan`, không đọc lại cài đặt. Export bị khóa trong lúc tải nên file không đổi giữa chừng.
    private func start(_ plan: DriveUploadPlan) {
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
                let report = try await backend.upload(plan) { value in
                    Task { @MainActor in DriveManager.shared.progress = value }
                }
                if report.isComplete { AppModel.shared.noteUploaded(plan.batchID, revision: plan.revision) }
                result = Result(report: report, batchID: plan.batchID, plan: plan)
            } catch is CancellationError {
                AppModel.shared.say("Đã dừng tải lên. Tải lại sẽ đi tiếp từ chỗ dừng.")
            } catch { handle(error) }
        }
    }

    func cancel() { uploadTask?.cancel() }

    /// Mở lại bước xác nhận cho đúng lượt vừa rồi, thư mục được kiểm lại bằng phiên hiện tại.
    func retry() {
        guard let plan = result?.plan else { return }
        result = nil
        requestUpload(retrying: plan)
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

/// Bước xác nhận: đủ tài khoản, thư mục và số file trước khi gửi.
struct DriveUploadSheet: View {
    @EnvironmentObject private var drive: DriveManager

    @ViewBuilder private func folderLine(_ draft: DriveManager.UploadDraft) -> some View {
        switch draft.status {
        case .checking:
            HStack(spacing: 6) {
                ProgressView().controlSize(.small)
                Text("Đang kiểm tra thư mục…").foregroundStyle(.secondary)
            }
        case .picking:
            HStack(spacing: 6) {
                ProgressView().controlSize(.small)
                Text("Đang chờ chọn trong trình duyệt…").foregroundStyle(.secondary)
            }
        case .ready, .needsFolder:
            if let destination = draft.destination {
                Label(destination.name, systemImage: "folder.fill").lineLimit(2)
            } else {
                Text("Chưa chọn").foregroundStyle(.orange)
            }
        }
    }

    var body: some View {
        if let draft = drive.draft {
            VStack(alignment: .leading, spacing: 14) {
                Text("Tải lô \(draft.batchName) lên Drive").font(.title2)
                Grid(alignment: .leadingFirstTextBaseline, horizontalSpacing: 14, verticalSpacing: 8) {
                    GridRow {
                        Text("Số file").foregroundStyle(.secondary)
                        Text("\(draft.files.count) PDF").monospacedDigit()
                    }
                    GridRow {
                        Text("Tài khoản").foregroundStyle(.secondary)
                        Text(draft.account).lineLimit(1).truncationMode(.middle)
                    }
                    GridRow {
                        Text("Thư mục").foregroundStyle(.secondary)
                        folderLine(draft)
                    }
                }
                if let message = draft.message {
                    Label(message, systemImage: "exclamationmark.triangle").foregroundStyle(.orange)
                }
                Text("PDF nằm ngay trong thư mục này, không tạo thư mục con. File trên máy giữ nguyên, file đã có trên Drive không bị ghi đè.\(drive.access == .picked ? " Ở quyền tối thiểu, app chỉ so trùng với những file nó thấy được." : "")")
                    .font(.callout)
                    .foregroundStyle(.secondary)
                HStack {
                    if draft.status == .picking {
                        Button("Dừng chọn") { drive.cancelPick() }
                    } else {
                        Button(draft.destination == nil ? "Chọn thư mục…" : "Đổi thư mục…") { drive.chooseFolder() }
                            .disabled(draft.status == .checking)
                    }
                    Spacer()
                    Button("Hủy", role: .cancel) { drive.cancelDraft() }.keyboardShortcut(.cancelAction)
                    Button("Tải lên") { drive.confirmUpload() }
                        .keyboardShortcut(.defaultAction)
                        .disabled(draft.status != .ready)
                }
            }
            .padding(22)
            .frame(width: 480)
        }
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
                Text("Thư mục \(report.folderName): tải mới \(report.uploaded), đã có sẵn \(report.alreadyThere), trùng tên khác nội dung \(report.conflicts), lỗi \(report.failed).")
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
