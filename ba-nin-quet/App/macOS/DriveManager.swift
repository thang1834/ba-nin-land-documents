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
    /// Phiên đã lưu có quyền xem cả Drive. Cần để thấy thư mục ngày và thư mục thôn do người khác tạo: ở quyền tối thiểu
    /// app chỉ thấy thư mục nó tạo, sẽ tạo trùng "12/11" cạnh thư mục của đồng nghiệp.
    var hasFullAccess: @MainActor () -> Bool = { true }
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
        /// `needsHamlet`: lô quét chưa biết thuộc thôn nào, hỏi trước khi đăng nhập hay gửi.
        enum Status: Equatable { case needsHamlet, needsFolder, picking }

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

    /// Ô Thư mục gốc trong Cài đặt: nhận ID hoặc cả đường link thư mục Drive dán vào.
    var folderID: String {
        get { chosenFolderID ?? "" }
        set {
            let id = Self.folderID(fromLink: newValue)
            if id != storedFolderID { UserDefaults.standard.removeObject(forKey: Self.rootKey + "Name") }
            if id.isEmpty {
                UserDefaults.standard.removeObject(forKey: Self.rootKey + "ID")
                UserDefaults.standard.removeObject(forKey: Self.rootKey + "Account")
            } else {
                UserDefaults.standard.set(id, forKey: Self.rootKey + "ID")
                UserDefaults.standard.set(backend.account(), forKey: Self.rootKey + "Account")
            }
            objectWillChange.send()
        }
    }

    /// `https://drive.google.com/drive/folders/<id>?…` hoặc `…/drive/u/0/folders/<id>` ra `<id>`; chữ khác giữ nguyên.
    static func folderID(fromLink text: String) -> String {
        let trimmed = text.trimmingCharacters(in: .whitespacesAndNewlines)
        guard let range = trimmed.range(of: "/folders/") else { return trimmed }
        let rest = trimmed[range.upperBound...]
        return String(rest.prefix { $0.isLetter || $0.isNumber || $0 == "-" || $0 == "_" })
    }

    private func remember(_ destination: DriveDestination) {
        folderID = destination.id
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

    /// Tên mục mở Google Picker trong menu cạnh nút.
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

    /// Mặc định là quyền xem Drive: tự tìm thư mục ngày và thôn cần thấy cả thư mục do người khác tạo. Đổi mức quyền phải
    /// đăng nhập lại.
    var access: DriveAccess {
        get { DriveAccess(rawValue: UserDefaults.standard.string(forKey: "driveAccess") ?? "") ?? .full }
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
        guard tokens.grants(access) else {
            throw DriveError.signInFailed("chưa cho phép app xem và sửa file trên Drive. Hãy đăng nhập lại và tích ô cho phép đó")
        }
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
        UserDefaults.standard.set(access.rawValue, forKey: "driveGrantedAccess")
        return signedIn
    }

    /// `lot` nil là đăng nhập từ Cài đặt hay từ menu đổi thư mục: chưa có bước xác nhận nên đích chọn được nhớ luôn.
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
            beginSignIn(for: lot)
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
            UserDefaults.standard.set(DriveAccess.full.rawValue, forKey: "driveAccess")
            signOut()
            var again = lot
            again.signedInAgain = true
            AppModel.shared.say("Cần đăng nhập lại Google một lần để app thấy thư mục ngày và thôn trên Drive.", tone: .info)
            beginSignIn(for: again)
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
                activeFolder = nil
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
                let day = DriveLayout.dayFolderName(for: batch)
                let place = batch.isLandForm ? (self.place(for: batch) ?? day) : lot.hamlet.map { "\(day)/\($0)" } ?? day
                activeFolder = "\(destination.name)/\(place)"

                let notes = BatchExporter.check(batch).warnings
                warnings = notes
                phase = .rendering(0)
                let plan: DriveUploadPlan
                do {
                    let rendering: @Sendable (Double) -> Void = { value in
                        Task { @MainActor in
                            if case .rendering = DriveManager.shared.phase { DriveManager.shared.phase = .rendering(value) }
                        }
                    }
                    if batch.isLandForm {
                        // Lô đơn: `<ngày>/<thôn>_DKDD/<mã>/`, mỗi đơn theo thôn của nó.
                        // Lô chưa đổi từ lúc xuất: dùng đúng file đã xuất, khớp với bản người dùng có thể đã tự chép lên Drive.
                        let tree = try await BatchExporter.formUploadFiles(batch: batch, store: model.store,
                                                                           exportsTo: model.formExportFolder, progress: rendering)
                        plan = DriveUploadPlan(batchID: lot.id, revision: lot.revision, destination: destination, tree: tree)
                    } else {
                        // Lô quét: PDF phẳng trong `<ngày>/<thôn>/`.
                        guard let hamlet = lot.hamlet else { return }
                        let files = try await BatchExporter.uploadFiles(batch: batch, store: model.store, progress: rendering)
                        plan = DriveUploadPlan(batchID: lot.id, revision: lot.revision, destination: destination,
                                               tree: files.map { DriveTreeFile(folders: [day, hamlet], file: $0) })
                    }
                } catch SmartDocError.unreadableExportPage(let filename, let number) {
                    model.showUnreadableExport(batch, filename: filename, number: number, title: "Chưa tải lên Drive")
                    return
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

/// Chỉ hiện khi phải hỏi: lô quét thuộc thôn nào, hoặc thư mục gốc trên Drive. Chọn xong app tự đi tiếp, Hủy là dừng.
struct DriveUploadSheet: View {
    @EnvironmentObject private var drive: DriveManager

    var body: some View {
        if let draft = drive.draft {
            if draft.status == .needsHamlet {
                DriveHamletSheet(draft: draft)
            } else {
                folderSheet(draft)
            }
        }
    }

    private func folderSheet(_ draft: DriveManager.UploadDraft) -> some View {
        VStack(alignment: .leading, spacing: 14) {
            Text("Chọn thư mục gốc trên Drive").font(.title2)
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
            Text("Chọn một lần thư mục chứa các thư mục ngày, ví dụ Hồ Sơ Scan. App tự vào thư mục ngày của lô, chưa có thì tạo; "
                 + "hồ sơ quét vào thư mục thôn, đơn đăng ký vào <thôn>_DKDD. File đã có trên Drive không bị ghi đè.")
                .font(.callout)
                .foregroundStyle(.secondary)
                .fixedSize(horizontal: false, vertical: true)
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
                TextField("Thôn", text: $choice, prompt: Text("Tên thôn, ví dụ An Đức"))
            } else {
                Picker("Thôn", selection: $choice) {
                    ForEach(choices, id: \.self) { Text($0).tag($0) }
                }
                .labelsHidden()
            }
            Text("File vào thư mục ngày rồi thư mục thôn này trên Drive. Lần sau lô này tải thẳng; đổi thôn ở mũi tên cạnh nút Tải lên Drive.")
                .font(.callout)
                .foregroundStyle(.secondary)
                .fixedSize(horizontal: false, vertical: true)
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
