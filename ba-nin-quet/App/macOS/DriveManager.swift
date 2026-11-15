import SmartDocCore
import SwiftUI

/// Phần chạm mạng và Keychain. Tách ra để kiểm luồng xác nhận bằng bản giả.
struct DriveBackend {
    var isConfigured: @MainActor () -> Bool
    var isSignedIn: @MainActor () -> Bool
    var account: @MainActor () -> String?
    var verify: @MainActor (_ folderID: String, _ account: String) async throws -> DriveDestination
    /// Thư mục con để chọn làm gốc: `parent` nil là thư mục người khác chia sẻ, "root" là Drive của tôi.
    var folders: @MainActor (_ parent: String?) async throws -> [DriveItem]
    /// Mở trang đăng nhập Google trong trình duyệt, trả Gmail đã đăng nhập. `chooseAccount`: Google hỏi chọn Gmail.
    var signIn: @MainActor (_ chooseAccount: Bool) async throws -> String
    /// Xóa phiên đã lưu. Test phải thay hàm này để không đụng Keychain thật.
    var clearSession: @MainActor () -> Void
    var upload: @MainActor (_ plan: DriveUploadPlan, _ progress: @escaping @Sendable (UploadProgress) -> Void) async throws -> UploadReport
    /// Phiên đã lưu có quyền xem cả Drive. Cần để thấy thư mục ngày và thư mục thôn do người khác tạo: ở quyền tối thiểu
    /// app chỉ thấy thư mục nó tạo, sẽ tạo trùng "12/11" cạnh thư mục của đồng nghiệp.
    var hasFullAccess: @MainActor () -> Bool = { true }
}

/// Tải lô lên Google Drive, cùng cách với bản iPhone và Android: một thư mục gốc chọn ngay trong app (nhớ theo Gmail),
/// app tự vào thư mục ngày và thôn. Chạy khi người dùng bấm Tải lên Drive, hay lượt tự tải sau 18:00 (`DriveAutoUploader`).
@MainActor
final class DriveManager: NSObject, ObservableObject {
    static let shared = DriveManager()

    /// Lô chốt lúc bấm nút, kể cả khi còn phải đăng nhập hay chọn thư mục.
    struct LockedLot {
        let id: UUID
        let name: String
        let revision: Int
        /// Thôn của lô quét: file vào `<gốc>/<ngày>/<thôn>/`. Lô đơn để nil, mỗi đơn theo thôn của nó.
        var hamlet: String?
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
        /// `needsHamlet`: lô quét chưa biết thuộc thôn nào, hỏi trước khi đăng nhập hay gửi. `needsFolder`: bảng chọn
        /// thư mục gốc ngay trong app.
        enum Status: Equatable { case needsHamlet, needsFolder }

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
    /// Tên thư mục đích của lượt đang chạy, hiện trong tiến trình.
    @Published private(set) var activeFolder: String?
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

    /// Bản chạy với dữ liệu thử (`SMARTDOC_ROOT`) không đọc, ghi Keychain Drive, coi như chưa đăng nhập (như `LandFormSync`
    /// không mở cổng): bản thử ký khác bản cài nên đọc mục Keychain của bản cài là macOS bật hộp hỏi mật khẩu lên màn hình.
    private nonisolated static func keychainVault(account: String = "refresh-token") -> TokenVault {
        ProcessInfo.processInfo.environment["SMARTDOC_ROOT"] == nil ? KeychainVault(account: account) : NoKeychain()
    }

    private struct NoKeychain: TokenVault {
        func load() -> String? { nil }
        func save(_ refreshToken: String) throws {}
        func clear() {}
    }

    private let vault = DriveManager.keychainVault()
    private var session: DriveSession?
    private var sessionClientID = ""
    private let secretVault = DriveManager.keychainVault(account: "client-secret")
    private var uploadTask: Task<Void, Never>?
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

    /// Kết nối Google gửi cho iPhone đã ghép qua đồng bộ (`FormSyncHub.Backend.googleClient`): iPhone chỉ còn bấm Đăng
    /// nhập. Chưa có Client ID đúng dạng thì nil.
    var googleClientForPhone: FormSyncGoogleClient? {
        FormSyncGoogleClient(validID: clientID, clientSecret: clientSecret)
    }

    // MARK: Thư mục gốc

    // Một thư mục gốc cho cả hai loại lô, chọn một lần (ví dụ "Hồ Sơ Scan"). App tự vào thư mục ngày `d/m` của lô (chưa
    // có thì tạo), rồi lô quét vào `<thôn>/`, lô đơn vào `<thôn>_DKDD/<mã>/`. Khóa mới: thư mục của các bản trước là thư
    // mục thôn trong một ngày, dùng làm gốc sẽ đặt file sai chỗ.
    private static let rootKey = "driveRoot"

    private var storedFolderID: String? {
        guard let id = UserDefaults.standard.string(forKey: Self.rootKey + "ID"), !id.isEmpty else { return nil }
        return id
    }

    private var folderAccount: String? { UserDefaults.standard.string(forKey: Self.rootKey + "Account") }

    /// Thư mục gốc người dùng đã chọn. Không có giá trị mặc định: chưa chọn thì không gửi đi đâu cả.
    /// Thư mục của tài khoản khác không tính: một lần bấm là gửi, nên không được dùng nhầm thư mục của người trước.
    var chosenFolderID: String? {
        guard let id = storedFolderID else { return nil }
        if let owner = folderAccount, let current = backend.account(), !DriveFolderPicker.sameAccount(owner, current) { return nil }
        return id
    }

    var folderName: String? { chosenFolderID == nil ? nil : UserDefaults.standard.string(forKey: Self.rootKey + "Name") }

    private func remember(_ destination: DriveDestination) {
        UserDefaults.standard.set(destination.id, forKey: Self.rootKey + "ID")
        UserDefaults.standard.set(destination.account, forKey: Self.rootKey + "Account")
        UserDefaults.standard.set(destination.name, forKey: Self.rootKey + "Name")
        var list = recents
        list.note(destination)
        recents = list
    }

    /// Thư mục gốc đã chọn, riêng từng tài khoản (ví dụ một gốc cho mỗi xã). Chỉ là lối tắt trong menu, không cấp quyền gì.
    private var recents: DriveRecentFolders {
        get { DriveRecentFolders(data: UserDefaults.standard.data(forKey: Self.rootKey + "Recents")) }
        set {
            UserDefaults.standard.set(newValue.data, forKey: Self.rootKey + "Recents")
            objectWillChange.send()
        }
    }

    private func forget(_ folderID: String, account: String) {
        var list = recents
        list.remove(id: folderID, account: account)
        if list != recents { recents = list }
    }

    /// Menu cạnh nút: thư mục gốc vừa dùng của đúng tài khoản đang đăng nhập, mới nhất trước.
    /// Thư mục đang dùng luôn có mặt nếu biết tên.
    var folderChoices: [DriveDestination] {
        let account = backend.account()
        var list = recents.list(for: account)
        if let id = chosenFolderID, let name = folderName, !list.contains(where: { $0.id == id }) {
            list.insert(DriveDestination(id: id, name: name, account: account ?? folderAccount ?? ""), at: 0)
        }
        return list
    }

    /// Thư mục gốc đã dùng của tài khoản đang đăng nhập, trừ thư mục đang dùng: chạm một lần trong bảng chọn thư mục.
    var otherRecentFolders: [DriveDestination] {
        recents.list(for: backend.account()).filter { $0.id != chosenFolderID }
    }

    /// Tên mục mở bảng chọn thư mục gốc trong menu cạnh nút.
    var pickFolderTitle: String { chosenFolderID == nil ? "Chọn thư mục gốc trên Drive…" : "Chọn thư mục gốc khác…" }

    // MARK: Thôn của lô quét

    /// Thôn đã chọn cho từng lô quét, theo ID lô. Nằm ở cài đặt của app, không đổi lô (lô quét giữ nguyên dạng lưu).
    private var lotHamlets: [String: String] {
        get {
            (UserDefaults.standard.data(forKey: "driveLotHamlets"))
                .flatMap { try? JSONDecoder().decode([String: String].self, from: $0) } ?? [:]
        }
        set {
            UserDefaults.standard.set(try? JSONEncoder().encode(newValue), forKey: "driveLotHamlets")
            objectWillChange.send()
        }
    }

    /// Thôn chọn lần gần nhất: chọn sẵn khi hỏi thôn cho lô mới.
    var lastHamlet: String? { UserDefaults.standard.string(forKey: "driveLastHamlet") }

    /// Các thôn khai ở Cài đặt › Địa bàn, theo thứ tự khai, cộng thôn đã dùng mà không còn trong danh sách.
    var hamletChoices: [String] {
        var out: [String] = []
        let known = LandFormMemory.shared.localities.flatMap(\.hamlets) + [lastHamlet].compactMap { $0 } + Array(lotHamlets.values)
        for name in known.map(LandForm.tidy) where !name.isEmpty && !out.contains(where: { Self.sameHamlet($0, name) }) {
            out.append(name)
        }
        return out
    }

    static func sameHamlet(_ a: String, _ b: String) -> Bool {
        a.precomposedStringWithCanonicalMapping.caseInsensitiveCompare(b.precomposedStringWithCanonicalMapping) == .orderedSame
    }

    /// Thôn của lô quét: đã chọn cho lô này, không thì thôn có tên nằm trong tên lô ("12.11.26 An Đức", "06.11.26_TamKieu").
    /// Nil là phải hỏi.
    func hamlet(for batch: Batch) -> String? {
        if let chosen = lotHamlets[batch.id.uuidString], !chosen.isEmpty { return chosen }
        // Tên lô viết liền không dấu (`06.11.26_TamKieu`) cũng nhận ra thôn.
        return DriveLayout.hamlet(inLotName: batch.name, among: hamletChoices)
    }

    /// Chọn thôn cho một lô quét. Không gửi gì: lượt tải sau của lô này vào thư mục thôn đó.
    func setHamlet(_ name: String, for batchID: UUID) {
        let tidy = LandForm.tidy(name)
        guard !tidy.isEmpty else { return }
        var all = lotHamlets
        all[batchID.uuidString] = tidy
        lotHamlets = all
        UserDefaults.standard.set(tidy, forKey: "driveLastHamlet")
    }

    /// Nơi file của lô sẽ nằm, dưới thư mục gốc: `12/11/An Đức` hay `12/11/Trung Tâm_DKDD` (lô đơn nhiều thôn: `12/11`).
    /// Nil khi lô quét chưa có thôn hay lô đơn chưa có đơn nào chọn thôn.
    func place(for batch: Batch) -> String? {
        let day = DriveLayout.dayFolderName(for: batch)
        guard batch.isLandForm else { return hamlet(for: batch).map { "\(day)/\($0)" } }
        let hamlets = batch.cases.compactMap { $0.form?.tidyHamlet }.filter { !$0.isEmpty }
        var unique: [String] = []
        for name in hamlets where !unique.contains(where: { Self.sameHamlet($0, name) }) { unique.append(name) }
        switch unique.count {
        case 0: return nil
        case 1: return "\(day)/\(DriveLayout.formFolderName(hamlet: unique[0]))"
        default: return day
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
            folders: { [unowned self] parent in
                let client = try client()
                if let parent { return try await client.children(of: parent) }
                return try await client.sharedFolders()
            },
            signIn: { [unowned self] chooseAccount in try await liveSignIn(chooseAccount: chooseAccount) },
            clearSession: { [unowned self] in
                vault.clear()
                session = nil
                UserDefaults.standard.removeObject(forKey: "driveGrantedAccess")
            },
            upload: { [unowned self] plan, progress in
                let client = try client()
                let current = try await client.accountEmail()
                guard DriveFolderPicker.sameAccount(current, plan.destination.account) else { throw DriveError.accountMismatch(current) }
                let uploader = DriveUploader(client: client, rootFolderID: plan.destination.id, journalURL: journalURL)
                if !plan.tree.isEmpty { return try await uploader.uploadTree(files: plan.tree, progress: progress) }
                return try await uploader.uploadDirect(files: plan.files, progress: progress)
            },
            // Phiên đăng nhập từ bản trước chưa ghi mức quyền: coi như tối thiểu, phải đăng nhập lại một lần.
            hasFullAccess: { UserDefaults.standard.string(forKey: "driveGrantedAccess") == DriveAccess.full.rawValue })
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

    /// Mở trình duyệt hệ thống rồi nhận kết quả trên `127.0.0.1`. Luôn xin quyền `drive` như bản iPhone và Android: cần
    /// thấy thư mục ngày và thôn đồng nghiệp đã tạo (không tạo trùng) và để chọn thư mục gốc ngay trong app.
    private func liveSignIn(chooseAccount: Bool) async throws -> String {
        let turn = generation
        let oauth = try oauth()
        let verifier = GoogleOAuth.makeVerifier()
        let state = GoogleOAuth.makeVerifier()
        let server = try await LoopbackServer.start(expectedState: state)
        defer { server.stop() }
        let url = oauth.authorizationURL(challenge: GoogleOAuth.challenge(for: verifier), state: state,
                                         redirectURI: server.redirectURI, access: .full, chooseAccount: chooseAccount)
        NSWorkspace.shared.open(url)
        let items = try await server.waitForCallback(timeout: 300)
        NSApp.activate(ignoringOtherApps: true)
        let result = try oauth.callback(from: items, expectedState: state)
        let tokens = try await oauth.exchange(code: result.code, verifier: verifier, redirectURI: server.redirectURI)
        guard tokens.refreshToken != nil else { throw DriveError.signInFailed("Google không cấp quyền lâu dài") }
        guard tokens.grants(.full) else {
            throw DriveError.signInFailed("chưa cho phép app xem và sửa file trên Drive. Hãy đăng nhập lại và tích ô cho phép đó")
        }
        let email = try await DriveClient.signedInAccount(accessToken: tokens.accessToken)
        try await adopt(tokens, turn: turn)
        account = email
        UserDefaults.standard.set(email, forKey: "driveAccount")
        UserDefaults.standard.set(DriveAccess.full.rawValue, forKey: "driveGrantedAccess")
        return email
    }

    /// Đăng nhập xong thì làm gì.
    private enum AfterSignIn {
        /// Đi tiếp lô đã chốt lúc bấm Tải lên Drive.
        case upload(LockedLot)
        /// Mở bảng chọn thư mục gốc (menu cạnh nút khi chưa đăng nhập).
        case chooseFolder
        /// Đăng nhập từ Cài đặt: chỉ báo một dòng, thư mục chọn ở dòng Thư mục gốc.
        case nothing
    }

    private func beginSignIn(then next: AfterSignIn, chooseAccount: Bool = false) {
        // Bấm lại trong lúc chờ trình duyệt không mở lượt thứ hai: lượt mới dừng máy nhận của tab đang mở,
        // người dùng làm xong ở tab đó thì không có gì xảy ra.
        guard !isSigningIn else { return }
        let turn = UUID()
        signInTurn = turn
        isSigningIn = true
        signInTask = Task {
            do {
                let email = try await backend.signIn(chooseAccount)
                guard endSignIn(turn) else { return }
                AppModel.shared.say("Đã đăng nhập \(email).")
                switch next {
                case .upload(let lot): proceed(lot)
                case .chooseFolder: draft = UploadDraft(lot: nil, account: email)
                case .nothing: break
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

    func signIn() { beginSignIn(then: .nothing) }

    /// Nút Đổi Gmail (như bản Android): bỏ phiên đang dùng rồi mở đăng nhập, Google hỏi chọn Gmail. Thư mục gốc gắn với
    /// từng Gmail nên Gmail mới chọn thư mục riêng; quay lại Gmail cũ thì thư mục cũ vẫn còn.
    func switchAccount() {
        guard !isUploading else { return }
        signOut()
        beginSignIn(then: .nothing, chooseAccount: true)
    }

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
        autoTask?.cancel()
        // Thư mục từ 1.0.14 chưa gắn tài khoản: gắn trước khi mất thông tin, để người đăng nhập sau không dùng nhầm.
        if storedFolderID != nil, folderAccount == nil, let owner = backend.account() {
            UserDefaults.standard.set(owner, forKey: Self.rootKey + "Account")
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
        let check = BatchExporter.check(batch)
        guard check.canExport else {
            model.showBlockedBatch(batch, check: check, title: "Chưa tải được lô \(batch.name)")
            return
        }
        // Chưa kết nối Drive thì nói ngay, trước khi hỏi thôn: trả lời xong mới biết không gửi được là phí một bước.
        guard backend.isConfigured() else {
            model.alert = AppAlert(title: "Chưa kết nối Google Drive", message: DriveError.notConfigured.localizedDescription)
            return
        }
        // Cảnh báo mềm không chặn: hiện trong tiến trình và kết quả.
        let lot = LockedLot(id: batch.id, name: batch.name, revision: batch.revision, hamlet: batch.isLandForm ? nil : hamlet(for: batch))
        // Lô quét chưa biết thôn: hỏi trước, chưa đăng nhập hay mở trình duyệt gì.
        guard batch.isLandForm || lot.hamlet != nil else {
            draft = UploadDraft(lot: lot, account: backend.account() ?? "", status: .needsHamlet)
            return
        }
        proceed(lot)
    }

    private func proceed(_ lot: LockedLot) {
        guard draft == nil, !isUploading else { return }
        guard backend.isConfigured() else {
            AppModel.shared.alert = AppAlert(title: "Chưa kết nối Google Drive", message: DriveError.notConfigured.localizedDescription)
            return
        }
        guard backend.isSignedIn(), let account = backend.account() else {
            beginSignIn(then: .upload(lot))
            return
        }
        // Phiên của bản trước chỉ có quyền tối thiểu: không thấy thư mục ngày và thôn người khác tạo, sẽ tạo trùng.
        // Đăng nhập lại một lần rồi đi tiếp đúng lô đã chốt. Lượt vừa đăng nhập lại mà vẫn thiếu thì dừng, không mở mãi.
        guard backend.hasFullAccess() else {
            guard !lot.signedInAgain else {
                AppModel.shared.alert = AppAlert(title: "Chưa có quyền xem Drive",
                                                 message: "Google chưa cấp quyền xem thư mục trên Drive. Hãy nhấn Tải lên Drive và tích ô cho phép app xem, sửa file trên Drive.")
                return
            }
            signOut()
            var again = lot
            again.signedInAgain = true
            AppModel.shared.say("Cần đăng nhập lại Google một lần để app thấy thư mục ngày và thôn trên Drive.", tone: .info)
            beginSignIn(then: .upload(again))
            return
        }
        // Thử lại mà đã đổi tài khoản: thư mục đó là của người khác, phải chọn lại.
        if lot.folderID != nil, let owner = lot.folderAccount, !DriveFolderPicker.sameAccount(owner, account) {
            draft = UploadDraft(lot: LockedLot(id: lot.id, name: lot.name, revision: lot.revision, hamlet: lot.hamlet),
                                account: account, message: "Tài khoản Google đã đổi. Hãy chọn thư mục cho tài khoản này.")
            return
        }
        guard let folderID = lot.folderID ?? chosenFolderID else {
            draft = UploadDraft(lot: lot, account: account)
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

    /// Bảng hỏi thôn: nhớ thôn cho lô rồi đi tiếp đúng lô đã chốt.
    func chooseHamlet(_ name: String) {
        guard let current = draft, current.status == .needsHamlet, let lot = current.lot else { return }
        let tidy = LandForm.tidy(name)
        guard !tidy.isEmpty else { return }
        setHamlet(tidy, for: lot.id)
        draft = nil
        var next = lot
        next.hamlet = tidy
        proceed(next)
    }

    /// Menu cạnh nút: mở bảng chọn thư mục gốc ngay trong app, không gửi gì. Chưa đăng nhập thì đăng nhập trước rồi mở bảng.
    func changeFolder() {
        guard draft == nil, !isUploading else { return }
        guard backend.isConfigured() else {
            AppModel.shared.alert = AppAlert(title: "Chưa kết nối Google Drive", message: DriveError.notConfigured.localizedDescription)
            return
        }
        guard backend.isSignedIn(), let account = backend.account() else {
            beginSignIn(then: .chooseFolder)
            return
        }
        draft = UploadDraft(lot: nil, account: account)
    }

    /// Thư mục con trong bảng chọn thư mục gốc, xếp theo tên. `parent` nil là thư mục người khác chia sẻ; "root" là Drive
    /// của tôi.
    func folders(in parent: String?) async throws -> [DriveItem] {
        try await backend.folders(parent).filter(\.isFolder)
            .sorted { $0.name.localizedStandardCompare($1.name) == .orderedAscending }
    }

    /// Bảng chọn thư mục: kiểm thư mục (đúng tài khoản, là thư mục, ghi được; nhận cả link dán vào) rồi nhớ làm gốc. Bảng
    /// mở từ nút Tải lên Drive thì gửi luôn lô đang chờ vào đó. Lỗi ném ra để bảng hiện lý do và vẫn mở.
    func choose(folderID text: String) async throws {
        // Bảng hỏi thôn đang mở trên cửa sổ chính không phải bảng chọn thư mục: chọn từ Cài đặt không đụng tới nó.
        let current = draft?.status == .needsFolder ? draft : nil
        guard let account = backend.account() else { throw DriveError.needsSignIn }
        let id = DriveFolderPicker.folderID(fromLink: text)
        let destination: DriveDestination
        do {
            destination = try await backend.verify(id, account)
        } catch where Self.needsNewFolder(error) {
            // Thư mục đã dùng mà nay không còn dùng được thì bỏ khỏi Đã dùng. Sai tài khoản không phải lỗi của thư mục.
            if case DriveError.accountMismatch = error {} else { forget(id, account: account) }
            throw error
        }
        // Bảng đã đóng (Hủy, Đăng xuất, Đổi Gmail) trong lúc kiểm: không nhớ, không gửi gì.
        guard let now = backend.account(), DriveFolderPicker.sameAccount(now, account) else { return }
        if let current {
            guard draft?.id == current.id else { return }
            draft = nil
        }
        if let lot = current?.lot {
            run(lot, folderID: destination.id, account: account, verified: destination)
        } else {
            remember(destination)
            AppModel.shared.say("Sẽ tải vào \(destination.name).")
        }
    }

    /// Dừng hẳn: thư mục chọn muộn bị bỏ và không gửi gì.
    func cancelDraft() {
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
                activeFolder = nil
                uploadTask = nil
            }
            let model = AppModel.shared
            do {
                var destination = verified
                // Vừa chọn trong bảng chọn thư mục: nhớ ngay, để lượt này có dừng giữa chừng cũng không phải chọn lại.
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
                let outcome = try await send(lot, to: destination)
                result = outcome
                // Xong trọn vẹn thì chỉ báo một dòng. Còn trùng tên, lỗi hay cảnh báo thì bảng kết quả mới mở.
                if let line = outcome.doneLine { model.say(line) }
            } catch is CancellationError {
                model.say("Đã dừng tải lên.")
            } catch SmartDocError.unreadableExportPage(let filename, let number) {
                if let batch = model.batches.first(where: { $0.id == lot.id }) {
                    model.showUnreadableExport(batch, filename: filename, number: number, title: "Chưa tải lên Drive")
                }
            } catch let problem as DriveUploadProblem {
                model.alert = AppAlert(title: "Chưa tải lên", message: problem.localizedDescription)
            } catch DriveError.needsSignIn where !lot.signedInAgain && !Task.isCancelled {
                // Đã bấm Dừng hay Đăng xuất thì không tự mở đăng nhập.
                signInAgain(for: lot)
            } catch { handle(error) }
        }
    }

    /// Dựng PDF của revision đã chốt rồi gửi vào `destination`, chung cho nút Tải lên Drive và lượt tự tải. Lỗi ném ra để
    /// người gọi báo theo kiểu của mình (bảng, hay một dòng trong thông báo của lượt tự tải).
    private func send(_ lot: LockedLot, to destination: DriveDestination) async throws -> Result {
        let model = AppModel.shared
        let batch = model.batches.first { $0.id == lot.id }
        let empty = DriveUploadPlan(batchID: lot.id, revision: lot.revision, destination: destination, files: [])
        if let problem = empty.problem(batch: batch) { throw problem }
        guard let batch else { throw DriveUploadProblem.batchGone }
        let day = DriveLayout.dayFolderName(for: batch)
        let place = batch.isLandForm ? (self.place(for: batch) ?? day) : lot.hamlet.map { "\(day)/\($0)" } ?? day
        activeFolder = "\(destination.name)/\(place)"

        let notes = BatchExporter.check(batch).warnings
        warnings = notes
        phase = .rendering(0)
        progress = nil
        let rendering: @Sendable (Double) -> Void = { value in
            Task { @MainActor in
                if case .rendering = DriveManager.shared.phase { DriveManager.shared.phase = .rendering(value) }
            }
        }
        let plan: DriveUploadPlan
        if batch.isLandForm {
            // Lô đơn: `<ngày>/<thôn>_DKDD/<mã>/`, mỗi đơn theo thôn của nó.
            // Lô chưa đổi từ lúc xuất: dùng đúng file đã xuất, khớp với bản người dùng có thể đã tự chép lên Drive.
            let tree = try await BatchExporter.formUploadFiles(batch: batch, store: model.store,
                                                               exportsTo: model.formExportFolder, progress: rendering)
            plan = DriveUploadPlan(batchID: lot.id, revision: lot.revision, destination: destination, tree: tree)
        } else if let hamlet = lot.hamlet {
            // Lô quét: PDF phẳng trong `<ngày>/<thôn>/`.
            let files = try await BatchExporter.uploadFiles(batch: batch, store: model.store, progress: rendering)
            let sent = await BatchExporter.sentUploadChecksums(batch: batch, store: model.store)
            // Dấu nội dung đi kèm từng file: iPhone tải trước hay sau đều nhận ra cùng bản (`DriveContent`).
            plan = DriveUploadPlan(batchID: lot.id, revision: lot.revision, destination: destination,
                                   tree: await DriveContent.tree(files, folders: [day, hamlet], batch: batch, store: model.store,
                                                                 sent: sent))
        } else {
            // Người gọi đã hỏi thôn trước khi gửi.
            throw CancellationError()
        }
        // Lô đổi trong lúc dựng thì PDF này đã cũ.
        if let problem = plan.problem(batch: model.batches.first { $0.id == lot.id }) { throw problem }

        remember(destination)
        phase = .sending
        var report = try await backend.upload(plan) { value in
            Task { @MainActor in DriveManager.shared.progress = value }
        }
        // Báo theo nơi file nằm ("12/11/An Đức"), không theo thư mục gốc lúc nào cũng như nhau.
        report.folderName = place
        // Lô đổi trong lúc gửi thì bản trên Drive chưa phải bản hiện tại.
        let stale = plan.problem(batch: model.batches.first { $0.id == lot.id })
        if report.isComplete, stale == nil { model.noteUploaded(plan.batchID, revision: plan.revision) }
        return Result(report: report, batchID: plan.batchID, plan: plan, warnings: notes, stale: stale)
    }

    // MARK: Tự tải sau 18:00

    /// Lượt tự tải của `DriveAutoUploader`.
    private var autoTask: Task<DriveAutoUpload.Run, Never>?

    /// Gửi lần lượt các lô tới lượt, không hỏi gì, không mở bảng hay trình duyệt: lô thiếu thôn, lô bị chặn, file trùng
    /// tên khác nội dung thì bỏ qua và ghi vào kết quả. Thanh tiến độ và nút Dừng như khi bấm Tải lên Drive.
    /// Nil khi đang bận (đang tải, đang hỏi, đang đăng nhập, đang xuất): lượt sau thử lại.
    func runAuto(_ lots: [Batch]) async -> DriveAutoUpload.Run? {
        let model = AppModel.shared
        guard draft == nil, !isUploading, !isSigningIn, !model.isExporting, autoTask == nil else { return nil }
        typealias Stop = DriveAutoUpload.Stop
        // Chưa có Gmail thì dừng trước khi đọc Keychain (Client secret, phiên).
        guard backend.account() != nil else {
            return .init(stop: Stop("chưa đăng nhập Google (Cài đặt › Tài khoản).", isFinal: true))
        }
        guard backend.isConfigured() else { return .init(stop: Stop("chưa kết nối Google Drive.", isFinal: true)) }
        guard backend.isSignedIn(), let account = backend.account() else {
            return .init(stop: Stop("chưa đăng nhập Google (Cài đặt › Tài khoản).", isFinal: true))
        }
        guard backend.hasFullAccess() else {
            return .init(stop: Stop("cần đăng nhập lại Google một lần (Cài đặt › Tài khoản).", isFinal: true))
        }
        guard let folderID = chosenFolderID else {
            return .init(stop: Stop("chưa chọn thư mục gốc (Cài đặt › Tài khoản).", isFinal: true))
        }
        guard !lots.isEmpty else { return .init() }

        isUploading = true
        phase = .checking
        progress = nil
        warnings = []
        let work = Task { () -> DriveAutoUpload.Run in
            var run = DriveAutoUpload.Run()
            let destination: DriveDestination
            do {
                destination = try await backend.verify(folderID, account)
            } catch DriveError.needsSignIn {
                return .init(stop: Stop("phiên Google đã hết, đăng nhập lại ở Cài đặt › Tài khoản.", isFinal: true))
            } catch where Self.needsNewFolder(error) {
                return .init(stop: Stop("thư mục gốc không dùng được. \(error.localizedDescription)", isFinal: true))
            } catch is CancellationError {
                return .init(stop: .cancelled)
            } catch {
                return .init(stop: Stop(error.localizedDescription, isFinal: false))
            }
            for listed in lots {
                // Lô có thể đã đổi hay đã xóa từ lúc chọn.
                guard let batch = model.batches.first(where: { $0.id == listed.id }) else { continue }
                if Task.isCancelled {
                    run.stop = .cancelled
                    break
                }
                let check = BatchExporter.check(batch)
                if !check.canExport {
                    let reason = check.blockers.map { $0.trimmingCharacters(in: CharacterSet(charactersIn: ". ")) }
                        .joined(separator: ", ")
                    // Còn đang đọc số seri thì chỉ cần chờ: thử lại lượt sau.
                    run.results.append(.init(batch, check.readingSerialCount > 0 ? .retry(reason) : .blocked(reason)))
                    continue
                }
                let hamlet = batch.isLandForm ? nil : hamlet(for: batch)
                guard batch.isLandForm || hamlet != nil else {
                    run.results.append(.init(batch, .needsHamlet))
                    continue
                }
                let lot = LockedLot(id: batch.id, name: batch.name, revision: batch.revision, hamlet: hamlet)
                do {
                    let sent = try await send(lot, to: destination)
                    run.results.append(.init(batch, sent.stale == nil ? DriveAutoUpload.outcome(of: sent.report)
                                                                      : .retry("lô đổi trong lúc tải")))
                } catch is CancellationError {
                    run.stop = .cancelled
                    break
                } catch DriveError.needsSignIn {
                    run.stop = Stop("phiên Google đã hết, đăng nhập lại ở Cài đặt › Tài khoản.", isFinal: true)
                    break
                } catch SmartDocError.unreadableExportPage(let filename, let number) {
                    run.results.append(.init(batch, .blocked("trang \(number) của \(filename) không đọc được")))
                } catch {
                    run.results.append(.init(batch, .retry(error.localizedDescription)))
                }
            }
            return run
        }
        autoTask = work
        let run = await work.value
        autoTask = nil
        isUploading = false
        phase = nil
        progress = nil
        warnings = []
        activeFolder = nil
        return run
    }

    func cancel() {
        uploadTask?.cancel()
        autoTask?.cancel()
    }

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
        // Thôn của lượt vừa rồi nằm trong cây đã gửi: `<ngày>/<thôn>/<file>`.
        let hamlet = batch.isLandForm ? nil : plan.tree.first.flatMap { $0.folders.count == 2 ? $0.folders[1] : nil }
        proceed(LockedLot(id: batch.id, name: batch.name, revision: plan.revision, hamlet: hamlet,
                          folderID: plan.destination.id, folderAccount: plan.destination.account))
    }

    /// Phiên hết hạn ngay sau khi bấm Tải lên Drive: mở đăng nhập luôn rồi đi tiếp đúng lô đã chốt, như khi bấm
    /// lúc chưa đăng nhập. Không dừng ở thông báo bắt bấm Đóng rồi bấm Tải lên Drive lần nữa.
    private func signInAgain(for lot: LockedLot) {
        signOut()
        var lot = lot
        lot.signedInAgain = true
        AppModel.shared.say("Phiên Google đã hết, cần đăng nhập lại.", tone: .info)
        beginSignIn(then: .upload(lot))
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

/// Chỉ hiện khi phải hỏi: lô quét thuộc thôn nào, hoặc thư mục gốc trên Drive. Chọn xong app tự đi tiếp, Hủy là dừng.
struct DriveUploadSheet: View {
    @EnvironmentObject private var drive: DriveManager

    var body: some View {
        if let draft = drive.draft {
            if draft.status == .needsHamlet {
                DriveHamletSheet(draft: draft)
            } else {
                DriveFolderBrowser(lotName: draft.batchName, message: draft.message, close: { drive.cancelDraft() })
            }
        }
    }
}

/// Chọn thư mục gốc ngay trong app, như bản iPhone và Android: Drive của tôi, Được chia sẻ với tôi, thư mục đã dùng, hay
/// dán link thư mục. Không mở trình duyệt. Bấm một thư mục để vào trong, nút Chọn lấy thư mục đang mở.
struct DriveFolderBrowser: View {
    /// Lô đang chờ (mở từ nút Tải lên Drive): chọn xong là gửi lô đó.
    var lotName: String?
    var message: String?
    /// Hủy. Chọn được thì bảng tự đóng: mở từ nút tải lên thì do lô đi tiếp, mở từ Cài đặt thì gọi `close`.
    let close: () -> Void
    var closeOnChoose = false

    @EnvironmentObject private var drive: DriveManager
    @State private var trail: [Level] = []
    @State private var folders: [DriveItem]?
    @State private var problem: String?
    @State private var link = ""
    @State private var choosing = false

    struct Level: Hashable {
        /// Nil là thư mục được chia sẻ với tôi; "root" là Drive của tôi. Hai mục này không chọn làm gốc được.
        let id: String?
        let name: String
        var canChoose: Bool { id != nil && id != "root" }
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            header
            if let note = problem ?? message {
                Label(note, systemImage: "exclamationmark.triangle").foregroundStyle(.orange)
                    .fixedSize(horizontal: false, vertical: true)
            }
            Group {
                if let level = trail.last { folderList(level) } else { start }
            }
            .frame(maxHeight: .infinity)
            footer
        }
        .padding(22)
        .frame(width: 520, height: 460)
        .task(id: trail.last) { await load() }
    }

    private var header: some View {
        HStack(spacing: 8) {
            if !trail.isEmpty {
                Button { trail.removeLast() } label: { Image(systemName: "chevron.left") }
                    .help("Quay lại")
                    .keyboardShortcut(.leftArrow, modifiers: .command)
            }
            VStack(alignment: .leading, spacing: 2) {
                Text(trail.last?.name ?? "Chọn thư mục gốc trên Drive").font(.title2).lineLimit(1)
                Text(drive.account ?? "").foregroundStyle(.secondary).lineLimit(1).truncationMode(.middle)
            }
        }
    }

    private var start: some View {
        List {
            Section {
                row("Drive của tôi", "externaldrive") { trail.append(Level(id: "root", name: "Drive của tôi")) }
                row("Được chia sẻ với tôi", "person.2") { trail.append(Level(id: nil, name: "Được chia sẻ với tôi")) }
            }
            let recent = drive.otherRecentFolders
            if !recent.isEmpty {
                Section("Đã dùng") {
                    ForEach(recent, id: \.id) { folder in
                        row(folder.name, "clock.arrow.circlepath", chevron: false) { choose(folder.id) }
                    }
                }
            }
            Section("Hoặc dán link thư mục Drive") {
                HStack {
                    TextField("Link thư mục", text: $link, prompt: Text("https://drive.google.com/…"))
                        .textFieldStyle(.roundedBorder)
                        .onSubmit { if !link.isEmpty { choose(link) } }
                    Button("Dùng") { choose(link) }
                        .disabled(link.trimmingCharacters(in: .whitespaces).isEmpty || choosing)
                }
            }
        }
    }

    private func folderList(_ level: Level) -> some View {
        List(folders ?? [], id: \.id) { folder in
            row(folder.name, "folder") { trail.append(Level(id: folder.id, name: folder.name)) }
        }
        .overlay {
            if folders == nil, problem == nil {
                ProgressView()
            } else if folders?.isEmpty == true {
                Text("Không có thư mục con").foregroundStyle(.secondary)
            }
        }
    }

    private var footer: some View {
        HStack(alignment: .firstTextBaseline) {
            Spacer()
            if choosing { ProgressView().controlSize(.small) }
            Button("Hủy", role: .cancel) { close() }.keyboardShortcut(.cancelAction)
            if let level = trail.last, level.canChoose {
                Button("Chọn “\(level.name)”") { choose(level.id ?? "") }
                    .keyboardShortcut(.defaultAction)
                    .disabled(choosing)
            }
        }
    }

    private func row(_ title: String, _ symbol: String, chevron: Bool = true, action: @escaping () -> Void) -> some View {
        Button(action: action) {
            HStack {
                Label(title, systemImage: symbol)
                Spacer()
                if chevron { Image(systemName: "chevron.right").foregroundStyle(.tertiary) }
            }
            .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
        .disabled(choosing)
    }

    private func load() async {
        folders = nil
        problem = nil
        guard let level = trail.last else { return }
        do {
            let found = try await drive.folders(in: level.id)
            if trail.last == level { folders = found }
        } catch {
            if trail.last == level { problem = error.localizedDescription }
        }
    }

    private func choose(_ id: String) {
        guard !choosing else { return }
        choosing = true
        problem = nil
        Task {
            defer { choosing = false }
            do {
                try await drive.choose(folderID: id)
                if closeOnChoose { close() }
            } catch {
                problem = error.localizedDescription
            }
        }
    }
}

/// Hỏi một lần cho mỗi lô quét: lô này thuộc thôn nào. Chọn sẵn thôn vừa dùng, nên thường chỉ cần Enter.
private struct DriveHamletSheet: View {
    @EnvironmentObject private var drive: DriveManager
    let draft: DriveManager.UploadDraft
    @State private var choice = ""

    private var choices: [String] { drive.hamletChoices }

    var body: some View {
        VStack(alignment: .leading, spacing: 14) {
            Text("Lô \(draft.batchName ?? "") thuộc thôn nào?").font(.title2)
            if choices.isEmpty {
                TextField("Thôn", text: $choice, prompt: Text("Tên thôn"))
            } else {
                Picker("Thôn", selection: $choice) {
                    ForEach(choices, id: \.self) { Text($0).tag($0) }
                }
                .labelsHidden()
            }
            HStack {
                Spacer()
                Button("Hủy", role: .cancel) { drive.cancelDraft() }.keyboardShortcut(.cancelAction)
                Button("Tải lên") { drive.chooseHamlet(choice) }
                    .keyboardShortcut(.defaultAction)
                    .disabled(LandForm.tidy(choice).isEmpty)
            }
        }
        .padding(22)
        .frame(width: 420)
        .onAppear {
            let last = drive.lastHamlet.flatMap { last in choices.first { DriveManager.sameHamlet($0, last) } }
            choice = last ?? choices.first ?? ""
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
            if let name = drive.activeFolder { Text("Thư mục \(name)").font(.callout).foregroundStyle(.secondary).lineLimit(1) }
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
