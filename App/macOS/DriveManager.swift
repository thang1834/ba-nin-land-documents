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

    /// Lô chốt lúc bấm nút, kể cả khi còn phải đăng nhập hay chọn thư mục.
    struct LockedLot {
        let id: UUID
        let name: String
        let revision: Int
        /// Thư mục của lượt đang thử lại, thay cho thư mục đã nhớ.
        var folderID: String?
        var folderAccount: String?
        /// Lượt này đã tự mở đăng nhập lại một lần. Phiên hết hạn lần nữa thì dừng và báo, không mở mãi.
        var signedInAgain = false
    }

    enum UploadPhase: Equatable {
        case checking
        case rendering(Double)
        case sending
    }

    struct Result: Identifiable {
        let id = UUID()
        let report: UploadReport
        let batchID: UUID
        /// Đúng lô, revision và đích của lượt này, để Thử lại không theo lô đang chọn hay cài đặt.
        let plan: DriveUploadPlan
        /// Cảnh báo mềm của lô, không chặn việc tải.
        let warnings: [String]
        /// Lô đổi hoặc mất trong lúc gửi: bản trên Drive không phải bản hiện tại.
        var stale: DriveUploadProblem?

        /// Câu báo xong khi không còn gì phải xem. Nil thì phải mở bảng kết quả.
        var doneLine: String? {
            warnings.isEmpty && stale == nil ? report.doneLine(folder: plan.destination.name) : nil
        }
    }

    /// Đang cần người dùng chọn thư mục. `lot` nil là chỉ đổi thư mục, không gửi gì.
    struct UploadDraft: Identifiable {
        enum Status: Equatable { case needsFolder, picking }

        let id = UUID()
        let lot: LockedLot?
        var account: String
        var status: Status = .needsFolder
        var message: String?

        var batchID: UUID? { lot?.id }
        var batchName: String? { lot?.name }
    }

    @Published var draft: UploadDraft?
    @Published var phase: UploadPhase?
    /// Cảnh báo mềm của lượt đang chạy.
    @Published var warnings: [String] = []
    @Published var account: String? = UserDefaults.standard.string(forKey: "driveAccount")
    @Published var isUploading = false { didSet { AppModel.shared.uploadInProgress = isUploading } }
    @Published var progress: UploadProgress?
    /// Kết quả lượt vừa xong. Bảng kết quả đọc qua `resultSheet`.
    @Published var result: Result?
    /// Bảng kết quả chỉ mở khi có việc phải xem: trùng tên, lỗi, cảnh báo, lô đổi trong lúc gửi.
    /// Xong trọn vẹn thì đã báo một dòng, không bắt bấm Đóng.
    var resultSheet: Result? {
        get { result?.doneLine == nil ? result : nil }
        set { result = newValue }
    }
    /// Đang chờ người dùng đăng nhập Google trong trình duyệt (tối đa 5 phút).
    @Published private(set) var isSigningIn = false

    private let vault = KeychainVault()
    private var session: DriveSession?
    private var sessionClientID = ""
    private let secretVault = KeychainVault(account: "client-secret")
    private var uploadTask: Task<Void, Never>?
    private var pickTask: Task<Void, Never>?
    /// Lượt chọn đang chờ. Kết quả của lượt khác bị bỏ.
    private var currentPick: UUID?
    private var signInTask: Task<Void, Never>?
    private var signInTurn: UUID?
    /// Tăng mỗi lần đăng xuất. Token nhận về từ lượt cũ không được ghi lại.
    private var generation = 0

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

    private var storedFolderID: String? {
        guard let id = UserDefaults.standard.string(forKey: "driveFolderID"), !id.isEmpty else { return nil }
        return id
    }

    /// Tài khoản đã chọn thư mục. Bản 1.0.14 chưa ghi trường này.
    private var folderAccount: String? { UserDefaults.standard.string(forKey: "driveFolderAccount") }

    /// Thư mục người dùng đã chọn. Không có giá trị mặc định: chưa chọn thì không gửi đi đâu cả.
    /// Thư mục của tài khoản khác không tính: một lần bấm là gửi, nên không được dùng nhầm thư mục của người trước.
    var chosenFolderID: String? {
        guard let id = storedFolderID else { return nil }
        if let owner = folderAccount, let current = backend.account(), !DriveFolderPicker.sameAccount(owner, current) { return nil }
        return id
    }

    var folderID: String {
        get { chosenFolderID ?? "" }
        set {
            let id = newValue.trimmingCharacters(in: .whitespacesAndNewlines)
            if id != storedFolderID { UserDefaults.standard.removeObject(forKey: "driveFolderName") }
            if id.isEmpty {
                UserDefaults.standard.removeObject(forKey: "driveFolderID")
                UserDefaults.standard.removeObject(forKey: "driveFolderAccount")
            } else {
                UserDefaults.standard.set(id, forKey: "driveFolderID")
                UserDefaults.standard.set(backend.account(), forKey: "driveFolderAccount")
            }
            objectWillChange.send()
        }
    }

    var folderName: String? { chosenFolderID == nil ? nil : UserDefaults.standard.string(forKey: "driveFolderName") }

    private func remember(_ destination: DriveDestination) {
        folderID = destination.id
        UserDefaults.standard.set(destination.account, forKey: "driveFolderAccount")
        UserDefaults.standard.set(destination.name, forKey: "driveFolderName")
        var list = recents
        list.note(destination)
        recents = list
    }

    /// Thư mục đã chọn hoặc đã tải vào, riêng từng tài khoản. Chỉ là lối tắt trong menu, không cấp quyền gì.
    private var recents: DriveRecentFolders {
        get { DriveRecentFolders(data: UserDefaults.standard.data(forKey: "driveRecentFolders")) }
        set {
            UserDefaults.standard.set(newValue.data, forKey: "driveRecentFolders")
            objectWillChange.send()
        }
    }

    private func forget(_ folderID: String, account: String) {
        var list = recents
        list.remove(id: folderID, account: account)
        if list != recents { recents = list }
    }

    /// Menu cạnh nút: thư mục vừa dùng của đúng tài khoản đang đăng nhập, mới nhất trước.
    /// Thư mục đang dùng luôn có mặt nếu biết tên.
    var folderChoices: [DriveDestination] {
        let account = backend.account()
        var list = recents.list(for: account)
        if let id = chosenFolderID, let name = folderName, !list.contains(where: { $0.id == id }) {
            list.insert(DriveDestination(id: id, name: name, account: account ?? folderAccount ?? ""), at: 0)
        }
        return list
    }

    /// Tên mục mở Google Picker trong menu cạnh nút.
    var pickFolderTitle: String { chosenFolderID == nil ? "Chọn thư mục Drive…" : "Chọn thư mục khác…" }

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
        // Bấm lại trong lúc chờ trình duyệt không mở lượt thứ hai: lượt mới dừng máy nhận của tab đang mở,
        // người dùng làm xong ở tab đó thì không có gì xảy ra.
        guard !isSigningIn else { return }
        let turn = UUID()
        signInTurn = turn
        isSigningIn = true
        signInTask = Task {
            do {
                let signedIn = try await backend.signIn()
                guard endSignIn(turn) else { return }
                AppModel.shared.say("Đã đăng nhập \(signedIn.account).")
                switch (lot, signedIn.folder, signedIn.pickProblem) {
                case (let lot?, let folder?, _):
                    run(lot, folderID: folder.id, account: signedIn.account, verified: folder)
                case (let lot?, nil, let problem?):
                    draft = UploadDraft(lot: lot, account: signedIn.account, message: problem)
                case (let lot?, nil, nil):
                    proceed(lot)
                case (nil, let folder?, _):
                    remember(folder)
                case (nil, nil, let problem?):
                    // Thư mục chọn lúc đăng nhập không dùng được: nói rõ, không để người dùng tưởng đã chọn xong.
                    AppModel.shared.alert = AppAlert(title: "Chưa chọn được thư mục Drive",
                                                     message: "\(problem)\n\nBấm mũi tên cạnh nút Tải lên Drive → \(pickFolderTitle) để chọn lại.")
                case (nil, nil, nil):
                    break
                }
            } catch {
                guard endSignIn(turn) else { return }
                if error is CancellationError || error as? DriveError == .pickerCancelled { return }
                AppModel.shared.show(error)
            }
        }
    }

    /// Trả false nếu lượt này đã bị hủy hay thay; true thì đã tắt trạng thái đang đăng nhập.
    private func endSignIn(_ turn: UUID) -> Bool {
        guard signInTurn == turn else { return false }
        signInTurn = nil
        signInTask = nil
        isSigningIn = false
        return true
    }

    func signIn() { beginSignIn(for: nil) }

    /// Thôi chờ trình duyệt. Kết quả đến muộn bị bỏ, không ghi token.
    func cancelSignIn() {
        // Tăng lượt: token về đúng lúc hủy cũng bị `adopt` bỏ, không đăng nhập ngầm sau khi đã bấm Hủy.
        if isSigningIn { generation += 1 }
        signInTurn = nil
        signInTask?.cancel()
        signInTask = nil
        isSigningIn = false
    }

    /// Hủy mọi lượt đang chạy: đăng nhập, chọn thư mục, xác nhận và tải lên.
    func signOut() {
        generation += 1
        cancelSignIn()
        cancelDraft()
        uploadTask?.cancel()
        // Thư mục từ 1.0.14 chưa gắn tài khoản: gắn trước khi mất thông tin, để người đăng nhập sau không dùng nhầm.
        if storedFolderID != nil, folderAccount == nil, let owner = backend.account() {
            UserDefaults.standard.set(owner, forKey: "driveFolderAccount")
        }
        backend.clearSession()
        account = nil
        UserDefaults.standard.removeObject(forKey: "driveAccount")
        objectWillChange.send()
    }

    // MARK: Tải lên

    /// Nút Tải lên Drive: một lần bấm là gửi. Lô và revision chốt ở đây, không cần Xuất lô.
    func requestUpload() {
        let model = AppModel.shared
        guard draft == nil, !isUploading, !model.isExporting, let batch = model.currentBatch else { return }
        // Lô đơn chưa tải lên Drive ở bản này (nút đã khóa ở khu Đăng ký; chặn cả ở đây cho mọi đường gọi khác).
        guard !batch.isLandForm else { return }
        let check = BatchExporter.check(batch)
        guard check.canExport else {
            model.showBlockedBatch(batch, check: check, title: "Chưa tải được lô \(batch.name)")
            return
        }
        // Cảnh báo mềm không chặn: hiện trong tiến trình và kết quả.
        proceed(LockedLot(id: batch.id, name: batch.name, revision: batch.revision))
    }

    private func proceed(_ lot: LockedLot) {
        guard draft == nil, !isUploading else { return }
        guard backend.isConfigured() else {
            AppModel.shared.alert = AppAlert(title: "Chưa kết nối Google Drive", message: DriveError.notConfigured.localizedDescription)
            return
        }
        guard backend.isSignedIn(), let account = backend.account() else {
            beginSignIn(for: lot)
            return
        }
        // Thử lại mà đã đổi tài khoản: thư mục đó là của người khác, phải chọn lại.
        if lot.folderID != nil, let owner = lot.folderAccount, !DriveFolderPicker.sameAccount(owner, account) {
            draft = UploadDraft(lot: LockedLot(id: lot.id, name: lot.name, revision: lot.revision), account: account,
                                message: "Tài khoản Google đã đổi. Hãy chọn thư mục cho tài khoản này.")
            return
        }
        guard let folderID = lot.folderID ?? chosenFolderID else {
            draft = UploadDraft(lot: lot, account: account)
            chooseFolder()
            return
        }
        run(lot, folderID: folderID, account: account)
    }

    /// Menu cạnh nút: quay lại một thư mục vừa dùng bằng một lần bấm. Không mở trình duyệt, không gửi gì;
    /// lượt tải sau vẫn kiểm lại thư mục như mọi lần.
    func use(_ folder: DriveDestination) {
        guard draft == nil, !isUploading, !isSigningIn, folder.id != chosenFolderID else { return }
        // Chỉ nhận thư mục trong danh sách của đúng tài khoản đang đăng nhập.
        guard recents.list(for: backend.account()).contains(folder) else { return }
        remember(folder)
        AppModel.shared.say("Sẽ tải vào \(folder.name).")
    }

    /// Menu cạnh nút: chọn thư mục mới trong trình duyệt, không gửi gì.
    func changeFolder() {
        guard draft == nil, !isUploading else { return }
        guard backend.isConfigured() else {
            AppModel.shared.alert = AppAlert(title: "Chưa kết nối Google Drive", message: DriveError.notConfigured.localizedDescription)
            return
        }
        guard backend.isSignedIn(), let account = backend.account() else {
            beginSignIn(for: nil)
            return
        }
        draft = UploadDraft(lot: nil, account: account)
        chooseFolder()
    }

    func chooseFolder() {
        guard let current = draft, current.status == .needsFolder else { return }
        let pick = UUID()
        currentPick = pick
        draft?.status = .picking
        draft?.message = nil
        pickTask = Task {
            do {
                let chosen = try await backend.pick(current.account)
                guard currentPick == pick, draft?.id == current.id else { return }
                currentPick = nil
                draft = nil
                if let lot = current.lot {
                    run(lot, folderID: chosen.id, account: current.account, verified: chosen)
                } else {
                    remember(chosen)
                    AppModel.shared.say("Sẽ tải vào \(chosen.name).")
                }
            } catch {
                guard currentPick == pick, draft?.id == current.id else { return }
                currentPick = nil
                if error is CancellationError || error as? DriveError == .pickerCancelled {
                    draft = nil
                } else if case DriveError.needsSignIn = error {
                    draft = nil
                    handle(error)
                } else {
                    draft?.status = .needsFolder
                    draft?.message = error.localizedDescription
                }
            }
        }
    }

    /// Dừng hẳn: kết quả chọn đến muộn bị bỏ và không gửi gì.
    func cancelDraft() {
        currentPick = nil
        pickTask?.cancel()
        draft = nil
    }

    private static func needsNewFolder(_ error: Error) -> Bool {
        switch error as? DriveError {
        case .folderNotFound, .noWriteAccess, .notAFolder, .accountMismatch: return true
        default: return false
        }
    }

    /// Kiểm đích, lấy PDF của revision hiện tại rồi gửi. `isUploading` bật ngay nên bấm đúp
    /// không chạy hai lượt, và Xuất lô bị khóa trong lúc này.
    private func run(_ lot: LockedLot, folderID: String, account: String, verified: DriveDestination? = nil) {
        guard !isUploading else { return }
        isUploading = true
        phase = .checking
        progress = nil
        warnings = []
        uploadTask = Task {
            defer {
                isUploading = false
                phase = nil
                progress = nil
                warnings = []
                uploadTask = nil
            }
            let model = AppModel.shared
            do {
                var destination = verified
                // Vừa chọn trong trình duyệt: nhớ ngay, để lượt này có dừng giữa chừng cũng không phải chọn lại.
                if let verified { remember(verified) }
                if destination == nil {
                    do {
                        destination = try await backend.verify(folderID, account)
                    } catch where Self.needsNewFolder(error) {
                        // Thư mục không còn dùng được thì thôi mời trong menu. Sai tài khoản không phải lỗi của thư mục.
                        if case DriveError.accountMismatch = error {} else { forget(folderID, account: account) }
                        draft = UploadDraft(lot: lot, account: account, message: error.localizedDescription)
                        return
                    }
                }
                guard let destination else { return }
                try Task.checkCancellation()

                let batch = model.batches.first { $0.id == lot.id }
                let empty = DriveUploadPlan(batchID: lot.id, revision: lot.revision, destination: destination, files: [])
                if let problem = empty.problem(batch: batch) { throw problem }
                guard let batch else { return }

                let notes = BatchExporter.check(batch).warnings
                warnings = notes
                phase = .rendering(0)
                let files: [URL]
                do {
                    files = try await BatchExporter.uploadFiles(batch: batch, store: model.store) { value in
                        Task { @MainActor in
                            if case .rendering = DriveManager.shared.phase { DriveManager.shared.phase = .rendering(value) }
                        }
                    }
                } catch SmartDocError.unreadableExportPage(let filename, let number) {
                    model.showUnreadableExport(batch, filename: filename, number: number, title: "Chưa tải lên Drive")
                    return
                }
                // Lô đổi trong lúc dựng thì PDF này đã cũ.
                let plan = DriveUploadPlan(batchID: lot.id, revision: lot.revision, destination: destination, files: files)
                if let problem = plan.problem(batch: model.batches.first { $0.id == lot.id }) { throw problem }

                remember(destination)
                phase = .sending
                let report = try await backend.upload(plan) { value in
                    Task { @MainActor in DriveManager.shared.progress = value }
                }
                // Lô đổi trong lúc gửi thì bản trên Drive chưa phải bản hiện tại.
                let stale = plan.problem(batch: model.batches.first { $0.id == lot.id })
                if report.isComplete, stale == nil { model.noteUploaded(plan.batchID, revision: plan.revision) }
                let outcome = Result(report: report, batchID: plan.batchID, plan: plan, warnings: notes, stale: stale)
                result = outcome
                // Xong trọn vẹn thì chỉ báo một dòng. Còn trùng tên, lỗi hay cảnh báo thì bảng kết quả mới mở.
                if let line = outcome.doneLine { model.say(line) }
            } catch is CancellationError {
                model.say("Đã dừng tải lên. Tải lại sẽ đi tiếp từ chỗ dừng.")
            } catch let problem as DriveUploadProblem {
                model.alert = AppAlert(title: "Chưa tải lên", message: problem.localizedDescription)
            } catch DriveError.needsSignIn where !lot.signedInAgain && !Task.isCancelled {
                // Đã bấm Dừng hay Đăng xuất thì không tự mở đăng nhập.
                signInAgain(for: lot)
            } catch { handle(error) }
        }
    }

    func cancel() { uploadTask?.cancel() }

    /// Đúng lô và thư mục của lượt vừa rồi, không theo lô đang chọn hay cài đặt. Lô đã đổi thì
    /// không tự gửi bản mới: người dùng bấm nút chính khi muốn gửi.
    func retry() {
        guard let plan = result?.plan else { return }
        result = nil
        let model = AppModel.shared
        let batch = model.batches.first { $0.id == plan.batchID }
        if let problem = plan.problem(batch: batch) {
            model.alert = AppAlert(title: "Chưa tải lên", message: problem.localizedDescription)
            return
        }
        guard let batch else { return }
        proceed(LockedLot(id: batch.id, name: batch.name, revision: plan.revision, folderID: plan.destination.id,
                          folderAccount: plan.destination.account))
    }

    /// Phiên hết hạn ngay sau khi bấm Tải lên Drive: mở đăng nhập luôn rồi đi tiếp đúng lô đã chốt, như khi bấm
    /// lúc chưa đăng nhập. Không dừng ở thông báo bắt bấm Đóng rồi bấm Tải lên Drive lần nữa.
    private func signInAgain(for lot: LockedLot) {
        signOut()
        var lot = lot
        lot.signedInAgain = true
        AppModel.shared.say("Phiên Google đã hết, cần đăng nhập lại.", tone: .info)
        beginSignIn(for: lot)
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

/// Chỉ hiện khi phải chọn thư mục. Chọn xong app tự đi tiếp, Hủy là dừng.
struct DriveUploadSheet: View {
    @EnvironmentObject private var drive: DriveManager

    var body: some View {
        if let draft = drive.draft {
            VStack(alignment: .leading, spacing: 14) {
                Text(draft.batchName.map { "Chọn thư mục để tải lô \($0)" } ?? "Chọn thư mục Drive").font(.title2)
                Text("Tài khoản \(draft.account)").foregroundStyle(.secondary).lineLimit(1).truncationMode(.middle)
                if draft.status == .picking {
                    HStack(spacing: 6) {
                        ProgressView().controlSize(.small)
                        Text("Đang chờ chọn trong trình duyệt…").foregroundStyle(.secondary)
                    }
                }
                if let message = draft.message {
                    Label(message, systemImage: "exclamationmark.triangle").foregroundStyle(.orange)
                }
                Text("PDF nằm ngay trong thư mục này, không tạo thư mục con. File đã có trên Drive không bị ghi đè.\(drive.access == .picked ? " Ở quyền tối thiểu, app chỉ so trùng với những file nó thấy được." : "")")
                    .font(.callout)
                    .foregroundStyle(.secondary)
                HStack {
                    Spacer()
                    Button("Hủy", role: .cancel) { drive.cancelDraft() }.keyboardShortcut(.cancelAction)
                    if draft.status == .needsFolder {
                        Button("Chọn thư mục…") { drive.chooseFolder() }.keyboardShortcut(.defaultAction)
                    }
                }
            }
            .padding(22)
            .frame(width: 480)
        }
    }
}

struct DriveProgressView: View {
    @EnvironmentObject private var drive: DriveManager

    private var value: Double {
        if case .rendering(let part) = drive.phase { return part }
        return drive.progress?.fraction ?? 0
    }

    private var text: String {
        switch drive.phase {
        case .rendering: return "Đang dựng PDF…"
        case .sending:
            guard let progress = drive.progress else { return "Đang đối chiếu với Drive…" }
            return "Đang tải file \(progress.fileIndex)/\(progress.fileCount)"
        default: return "Đang kiểm tra thư mục Drive…"
        }
    }

    var body: some View {
        VStack(spacing: 10) {
            ProgressView(value: value).frame(width: 260)
            Text(text).monospacedDigit()
            if let name = drive.folderName { Text("Thư mục \(name)").font(.callout).foregroundStyle(.secondary).lineLimit(1) }
            ForEach(drive.warnings, id: \.self) { note in
                Label(note, systemImage: "exclamationmark.triangle").font(.callout).foregroundStyle(.orange)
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
                ForEach(drive.result?.warnings ?? [], id: \.self) { note in
                    Label(note, systemImage: "exclamationmark.triangle").foregroundStyle(.orange)
                }
                if let stale = drive.result?.stale {
                    Label(stale.localizedDescription, systemImage: "exclamationmark.triangle").foregroundStyle(.orange)
                }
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
