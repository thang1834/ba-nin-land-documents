import SmartDocCore
import SwiftUI
import UIKit

/// Tải lô lên Google Drive từ iPhone, theo đúng bố cục của bản Mac: một thư mục gốc chọn một lần (ví dụ Hồ Sơ Scan),
/// app tự vào thư mục ngày `d/m` của lô (chưa có thì tạo), lô quét vào `<thôn>/`, lô đơn vào `<thôn>_DKDD/<mã>/`.
/// File đã có trên Drive cùng nội dung thì bỏ qua, cùng tên khác nội dung thì không ghi đè.
///
/// Refresh token nằm trong Keychain của iPhone. Chỉ gọi tới máy chủ OAuth và Drive của Google.
@MainActor
final class PhoneDrive: ObservableObject {
    static let shared = PhoneDrive()

    /// Lô chốt lúc bấm nút, kể cả khi còn phải hỏi thôn, đăng nhập hay chọn thư mục.
    struct LockedLot: Equatable {
        let id: UUID
        let name: String
        let revision: Int
        /// Thôn của lô quét: file vào `<gốc>/<ngày>/<thôn>/`. Lô đơn để nil, mỗi đơn theo thôn của nó.
        var hamlet: String?
        /// Thư mục gốc của lượt đang thử lại, thay cho thư mục đã nhớ.
        var folderID: String?
        var folderAccount: String?
        /// Lượt này đã tự mở đăng nhập lại một lần. Phiên hết hạn lần nữa thì dừng và báo, không mở mãi.
        var signedInAgain = false
    }

    enum Phase: Equatable {
        case checking
        case rendering(Double)
        case sending
    }

    /// Kết quả một lượt. Chỉ mở bảng kết quả khi còn việc phải xem; xong trọn vẹn thì báo một dòng.
    struct Outcome: Identifiable {
        let id = UUID()
        let report: UploadReport
        let plan: DriveUploadPlan
        /// Lô đổi hoặc mất trong lúc gửi: bản trên Drive không phải bản hiện tại.
        let stale: DriveUploadProblem?

        var doneLine: String? { stale == nil ? report.doneLine(folder: plan.destination.name) : nil }
    }

    /// Điều app đang hỏi người dùng, hiện thành bảng.
    enum Ask: Identifiable, Equatable {
        /// Lô quét chưa biết thuộc thôn nào.
        case hamlet(LockedLot)
        /// Chưa có thư mục gốc, hoặc thư mục cũ không dùng được (`message`). `lot` nil là chỉ đổi thư mục.
        case folder(LockedLot?, message: String?)
        /// Chưa có Google Client ID: mở phần cài đặt Drive, xong thì đi tiếp lô đã bấm.
        case setup(LockedLot?)

        var id: String {
            switch self {
            case .hamlet: "hamlet"
            case .folder: "folder"
            case .setup: "setup"
            }
        }
    }

    @Published private(set) var account: String? = UserDefaults.standard.string(forKey: "driveAccount")
    @Published private(set) var isSigningIn = false
    /// Lô đang tải; nil là không có lượt nào.
    @Published private(set) var uploading: UUID?
    @Published private(set) var phase: Phase? { didSet { pushLive() } }
    @Published private(set) var progress: UploadProgress? { didSet { pushLive() } }
    /// Nơi file của lượt đang chạy nằm, ví dụ `Hồ Sơ Scan/12/11/An Đức`.
    @Published private(set) var activePlace: String? { didSet { pushLive() } }
    @Published var outcome: Outcome?
    @Published var ask: Ask? {
        didSet { if case .setup(let lot) = ask { setupLot = lot } }
    }
    /// Lô đang chờ trong lúc bảng cài đặt mở từ nút tải lên.
    private var setupLot: LockedLot?
    /// Đổi khi cài đặt Drive đổi (Client ID, thư mục gốc), để các màn đang mở vẽ lại.
    @Published private(set) var settingsVersion = 0

    private let vault = KeychainVault()
    private let secretVault = KeychainVault(account: "client-secret")
    private var session: DriveSession?
    private var sessionKey = ""
    private var uploadTask: Task<Void, Never>?
    private var signInTask: Task<Void, Never>?
    private var signInTurn: UUID?
    /// Tăng mỗi lần đăng xuất. Token nhận về từ lượt cũ không được ghi lại.
    private var generation = 0
    private var background: UIBackgroundTaskIdentifier = .invalid
    /// iOS hết cho chạy nền giữa lượt tải: thẻ Dynamic Island nói đã dừng, không tắt lặng lẽ như khi người dùng bấm Dừng.
    private var expired = false
    /// Thẻ Dynamic Island và màn khóa của lượt đang tải.
    private var live: LiveJob?

    private var phone: PhoneModel { PhoneModel.shared }
    private let defaults = UserDefaults.standard

    // MARK: Cấu hình Google

    /// Client ID dán trong Cài đặt, không thì bản dựng sẵn (`SD_GOOGLE_CLIENT_ID`).
    var clientID: String {
        get {
            let typed = defaults.string(forKey: "driveClientID")?.trimmingCharacters(in: .whitespacesAndNewlines) ?? ""
            return typed.isEmpty ? builtInClientID : typed
        }
        set {
            let id = newValue.trimmingCharacters(in: .whitespacesAndNewlines)
            if id.isEmpty { defaults.removeObject(forKey: "driveClientID") } else { defaults.set(id, forKey: "driveClientID") }
            changedSettings()
        }
    }

    var builtInClientID: String {
        ((Bundle.main.object(forInfoDictionaryKey: "SDGoogleClientID") as? String) ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
    }

    /// Chỉ client Desktop (dùng chung với bản Mac) có secret. Có secret thì đăng nhập nhận mã qua `127.0.0.1`,
    /// không có thì theo client iOS.
    var clientSecret: String {
        get { secretVault.load() ?? "" }
        set {
            let secret = newValue.trimmingCharacters(in: .whitespacesAndNewlines)
            if secret.isEmpty { secretVault.clear() } else { try? secretVault.save(secret) }
            changedSettings()
        }
    }

    var isConfigured: Bool { (try? oauth()) != nil }
    var isSignedIn: Bool { account != nil && vault.load() != nil }

    private func changedSettings() {
        session = nil
        settingsVersion += 1
    }

    private func oauth() throws -> GoogleOAuth {
        guard let oauth = GoogleOAuth(clientID: clientID, clientSecret: clientSecret) else { throw DriveError.notConfigured }
        return oauth
    }

    private func driveSession() throws -> DriveSession {
        let oauth = try oauth()
        let key = oauth.clientID + (oauth.clientSecret == nil ? "" : "+secret")
        if let session, sessionKey == key { return session }
        let fresh = DriveSession(oauth: oauth, vault: vault)
        session = fresh
        sessionKey = key
        return fresh
    }

    private func client() throws -> DriveClient {
        let session = try driveSession()
        return DriveClient(token: { force in try await session.token(forceRefresh: force) })
    }

    // MARK: Thư mục gốc

    // Cùng khóa với bản Mac: một thư mục gốc cho cả hai loại lô, gắn với tài khoản đã chọn nó.
    private static let rootKey = "driveRoot"

    private var storedFolderID: String? {
        guard let id = defaults.string(forKey: Self.rootKey + "ID"), !id.isEmpty else { return nil }
        return id
    }

    private var folderAccount: String? { defaults.string(forKey: Self.rootKey + "Account") }

    /// Thư mục gốc đã chọn của đúng tài khoản đang đăng nhập. Thư mục của tài khoản khác không tính: một lần bấm là gửi.
    var chosenFolderID: String? {
        guard let id = storedFolderID else { return nil }
        if let owner = folderAccount, let current = account, !DriveFolderPicker.sameAccount(owner, current) { return nil }
        return id
    }

    var folderName: String? { chosenFolderID == nil ? nil : defaults.string(forKey: Self.rootKey + "Name") }

    private func remember(_ destination: DriveDestination) {
        defaults.set(destination.id, forKey: Self.rootKey + "ID")
        defaults.set(destination.account, forKey: Self.rootKey + "Account")
        defaults.set(destination.name, forKey: Self.rootKey + "Name")
        var list = recents
        list.note(destination)
        recents = list
        settingsVersion += 1
    }

    private var recents: DriveRecentFolders {
        get { DriveRecentFolders(data: defaults.data(forKey: Self.rootKey + "Recents")) }
        set { defaults.set(newValue.data, forKey: Self.rootKey + "Recents") }
    }

    private func forget(_ folderID: String, account: String) {
        var list = recents
        list.remove(id: folderID, account: account)
        recents = list
    }

    /// Thư mục gốc đã dùng của tài khoản này (ví dụ một gốc cho mỗi xã), mới nhất trước, trừ thư mục đang dùng.
    var otherRecentFolders: [DriveDestination] {
        recents.list(for: account).filter { $0.id != chosenFolderID }
    }

    /// `https://drive.google.com/drive/folders/<id>?…` hoặc `…/drive/u/0/folders/<id>` ra `<id>`; chữ khác giữ nguyên.
    static func folderID(fromLink text: String) -> String {
        let trimmed = text.trimmingCharacters(in: .whitespacesAndNewlines)
        if let range = trimmed.range(of: "/folders/") {
            return String(trimmed[range.upperBound...].prefix { $0.isLetter || $0.isNumber || $0 == "-" || $0 == "_" })
        }
        // Link mở thư mục kiểu cũ: `…/open?id=<id>`.
        if let items = URLComponents(string: trimmed)?.queryItems, let id = items.first(where: { $0.name == "id" })?.value {
            return id
        }
        return trimmed
    }

    // MARK: Duyệt thư mục

    /// Thư mục con để chọn làm gốc. `parent` nil là thư mục người khác chia sẻ; "root" là Drive của tôi.
    func folders(in parent: String?) async throws -> [DriveItem] {
        let client = try client()
        let items: [DriveItem]
        if let parent { items = try await client.children(of: parent) } else { items = try await client.sharedFolders() }
        return items.filter(\.isFolder)
            .sorted { $0.name.localizedStandardCompare($1.name) == .orderedAscending }
    }

    /// Kiểm rồi nhớ thư mục gốc: đúng tài khoản, là thư mục, ghi được. Đang chờ một lô thì đi tiếp lô đó.
    func choose(folderID: String) async throws {
        guard let account else { throw DriveError.needsSignIn }
        let client = try client()
        let current = try await client.accountEmail()
        guard DriveFolderPicker.sameAccount(current, account) else { throw DriveError.accountMismatch(current) }
        let destination = try await DriveFolderPicker.verify(folderID: Self.folderID(fromLink: folderID), account: current, client: client)
        remember(destination)
        if case .folder(let lot?, _) = ask {
            ask = nil
            run(lot, folderID: destination.id, account: current, verified: destination)
        } else if case .folder = ask {
            ask = nil
        }
    }

    /// Quay lại một thư mục gốc đã dùng. Lượt tải sau vẫn kiểm lại thư mục như mọi lần.
    func use(_ folder: DriveDestination) {
        guard recents.list(for: account).contains(folder) else { return }
        remember(folder)
    }

    // MARK: Thôn của lô quét

    /// Thôn đã chọn cho từng lô quét, theo ID lô (cùng khóa với bản Mac).
    private var lotHamlets: [String: String] {
        get { defaults.data(forKey: "driveLotHamlets").flatMap { try? JSONDecoder().decode([String: String].self, from: $0) } ?? [:] }
        set { defaults.set(try? JSONEncoder().encode(newValue), forKey: "driveLotHamlets") }
    }

    var lastHamlet: String? { defaults.string(forKey: "driveLastHamlet") }

    /// Các thôn khai ở khu Đơn › Địa bàn, theo thứ tự khai, cộng thôn đã dùng mà không còn trong danh sách.
    var hamletChoices: [String] {
        var out: [String] = []
        let known = FormMemory.shared.localities.flatMap(\.hamlets) + [lastHamlet].compactMap { $0 } + Array(lotHamlets.values)
        for name in known.map(LandForm.tidy) where !name.isEmpty && !out.contains(where: { Self.sameHamlet($0, name) }) {
            out.append(name)
        }
        return out
    }

    static func sameHamlet(_ a: String, _ b: String) -> Bool {
        a.precomposedStringWithCanonicalMapping.caseInsensitiveCompare(b.precomposedStringWithCanonicalMapping) == .orderedSame
    }

    /// Thôn của lô quét: đã chọn cho lô này, không thì thôn có tên nằm trong tên lô. Nil là phải hỏi.
    func hamlet(for batch: Batch) -> String? {
        if let chosen = lotHamlets[batch.id.uuidString], !chosen.isEmpty { return chosen }
        let name = batch.name.precomposedStringWithCanonicalMapping
        return hamletChoices
            .filter { name.range(of: $0.precomposedStringWithCanonicalMapping, options: [.caseInsensitive, .diacriticInsensitive]) != nil }
            .max { $0.count < $1.count }
    }

    func setHamlet(_ name: String, for batchID: UUID) {
        let tidy = LandForm.tidy(name)
        guard !tidy.isEmpty else { return }
        var all = lotHamlets
        all[batchID.uuidString] = tidy
        lotHamlets = all
        defaults.set(tidy, forKey: "driveLastHamlet")
        settingsVersion += 1
    }

    /// Nơi file của lô nằm dưới thư mục gốc: `12/11/An Đức`, `12/11/Trung Tâm_DKDD` (lô đơn nhiều thôn: `12/11`).
    func place(for batch: Batch, hamlet: String?) -> String {
        let day = DriveLayout.dayFolderName(for: batch)
        guard batch.isLandForm else { return hamlet.map { "\(day)/\($0)" } ?? day }
        var unique: [String] = []
        for name in batch.cases.compactMap({ $0.form?.tidyHamlet }) where !name.isEmpty && !unique.contains(where: { Self.sameHamlet($0, name) }) {
            unique.append(name)
        }
        return unique.count == 1 ? "\(day)/\(DriveLayout.formFolderName(hamlet: unique[0]))" : day
    }

    // MARK: Đăng nhập

    /// Mở trang đăng nhập Google. `lot` khác nil là đang trên đường tải lô đó: đăng nhập xong thì đi tiếp.
    func signIn(for lot: LockedLot? = nil) {
        guard !isSigningIn else { return }
        guard isConfigured else {
            ask = .setup(lot)
            return
        }
        let turn = UUID()
        signInTurn = turn
        isSigningIn = true
        signInTask = Task {
            do {
                let email = try await liveSignIn()
                guard endSignIn(turn) else { return }
                if case .setup = ask { ask = nil }
                setupLot = nil
                if let lot {
                    proceed(lot)
                } else if chosenFolderID == nil {
                    // Lần đầu: đăng nhập xong thì chọn luôn thư mục gốc.
                    ask = .folder(nil, message: nil)
                } else {
                    phone.say("Đã đăng nhập \(email).", tone: .done)
                }
            } catch {
                guard endSignIn(turn) else { return }
                if error is CancellationError || error as? DriveError == .pickerCancelled { return }
                phone.show(error)
            }
        }
    }

    private func endSignIn(_ turn: UUID) -> Bool {
        guard signInTurn == turn else { return false }
        signInTurn = nil
        signInTask = nil
        isSigningIn = false
        return true
    }

    /// Thôi chờ trang đăng nhập. Kết quả đến muộn bị bỏ, không ghi token.
    func cancelSignIn() {
        if isSigningIn { generation += 1 }
        signInTurn = nil
        signInTask?.cancel()
        signInTask = nil
        DriveSignIn.cancel()
        isSigningIn = false
    }

    private func liveSignIn() async throws -> String {
        let turn = generation
        let oauth = try oauth()
        let verifier = GoogleOAuth.makeVerifier()
        let state = GoogleOAuth.makeVerifier()
        let challenge = GoogleOAuth.challenge(for: verifier)
        // Luôn xin quyền xem Drive: cần thấy thư mục ngày và thôn do đồng nghiệp tạo, không thì tạo trùng.
        let (items, redirect) = try await DriveSignIn.authorize(oauth: oauth, state: state) { redirect in
            oauth.authorizationURL(challenge: challenge, state: state, redirectURI: redirect, access: .full)
        }
        let result = try oauth.callback(from: items, expectedState: state)
        let tokens = try await oauth.exchange(code: result.code, verifier: verifier, redirectURI: redirect)
        guard tokens.refreshToken != nil else { throw DriveError.signInFailed("Google không cấp quyền lâu dài") }
        guard tokens.grants(.full) else {
            throw DriveError.signInFailed("chưa cho phép SmartDoc xem và sửa file trên Drive. Hãy đăng nhập lại và tích ô cho phép đó")
        }
        let email = try await DriveClient(token: { _ in tokens.accessToken }).accountEmail()
        // Hủy hoặc đăng xuất chen vào lúc đang chờ: không ghi token, và xóa nếu vừa ghi xong.
        try Task.checkCancellation()
        guard turn == generation else { throw CancellationError() }
        try await driveSession().adopt(tokens)
        guard turn == generation else {
            clearSession()
            throw CancellationError()
        }
        account = email
        defaults.set(email, forKey: "driveAccount")
        defaults.set(DriveAccess.full.rawValue, forKey: "driveGrantedAccess")
        settingsVersion += 1
        return email
    }

    private func clearSession() {
        vault.clear()
        session = nil
        defaults.removeObject(forKey: "driveGrantedAccess")
    }

    /// Hủy mọi lượt đang chạy rồi xóa phiên. Thư mục gốc vẫn nhớ, gắn với tài khoản cũ.
    func signOut() {
        generation += 1
        cancelSignIn()
        if case .folder = ask { ask = nil }
        uploadTask?.cancel()
        clearSession()
        account = nil
        defaults.removeObject(forKey: "driveAccount")
        settingsVersion += 1
    }

    // MARK: Tải lên

    /// Người gọi đã qua bước kiểm lô (lỗi chặn, cảnh báo) như khi xuất. Chốt lô và revision tại đây.
    /// `askHamlet`: hỏi lại thôn của lô quét dù đã nhớ, để sửa thôn chọn nhầm.
    func upload(_ batch: Batch, askHamlet: Bool = false) {
        guard uploading == nil, ask == nil, phone.exporting == nil else { return }
        let lot = LockedLot(id: batch.id, name: batch.name, revision: batch.revision,
                            hamlet: batch.isLandForm ? nil : hamlet(for: batch))
        // Chưa kết nối thì nói trước khi hỏi thôn: trả lời xong mới biết không gửi được là phí một bước.
        guard isConfigured else {
            ask = .setup(lot)
            return
        }
        guard batch.isLandForm || (lot.hamlet != nil && !askHamlet) else {
            ask = .hamlet(lot)
            return
        }
        proceed(lot)
    }

    /// Bảng hỏi thôn: nhớ thôn cho lô rồi đi tiếp đúng lô đã chốt.
    func chooseHamlet(_ name: String) {
        guard case .hamlet(let lot) = ask else { return }
        let tidy = LandForm.tidy(name)
        guard !tidy.isEmpty else { return }
        setHamlet(tidy, for: lot.id)
        ask = nil
        var next = lot
        next.hamlet = tidy
        proceed(next)
    }

    /// Một bảng vừa đóng. Bảng cài đặt mở từ nút tải lên mà đã đủ cấu hình thì đi tiếp lô đó.
    func askDismissed() {
        guard ask == nil, let lot = setupLot else { return }
        setupLot = nil
        guard isConfigured, uploading == nil, !isSigningIn else { return }
        guard lot.hamlet != nil || phone.batch(lot.id)?.isLandForm == true else {
            ask = .hamlet(lot)
            return
        }
        proceed(lot)
    }

    /// Chọn thư mục gốc khi chưa có (từ Cài đặt). Chưa đăng nhập thì đăng nhập trước.
    func chooseFolder() {
        guard isSignedIn else {
            signIn()
            return
        }
        ask = .folder(nil, message: nil)
    }

    private func proceed(_ lot: LockedLot) {
        guard uploading == nil else { return }
        guard isConfigured else {
            ask = .setup(lot)
            return
        }
        guard isSignedIn, let account else {
            signIn(for: lot)
            return
        }
        // Phiên thiếu quyền xem Drive (bản trước, hay bỏ tích ô cho phép): đăng nhập lại một lần rồi đi tiếp.
        guard defaults.string(forKey: "driveGrantedAccess") == DriveAccess.full.rawValue else {
            guard !lot.signedInAgain else {
                phone.say("Google chưa cấp quyền xem thư mục trên Drive. Hãy đăng nhập lại và tích ô cho phép SmartDoc xem, sửa file.",
                          tone: .problem)
                return
            }
            signOut()
            var again = lot
            again.signedInAgain = true
            signIn(for: again)
            return
        }
        // Thử lại mà đã đổi tài khoản: thư mục đó là của người khác, phải chọn lại.
        if lot.folderID != nil, let owner = lot.folderAccount, !DriveFolderPicker.sameAccount(owner, account) {
            var fresh = lot
            fresh.folderID = nil
            fresh.folderAccount = nil
            ask = .folder(fresh, message: "Tài khoản Google đã đổi. Hãy chọn thư mục gốc cho tài khoản này.")
            return
        }
        guard let folderID = lot.folderID ?? chosenFolderID else {
            ask = .folder(lot, message: nil)
            return
        }
        run(lot, folderID: folderID, account: account)
    }

    private static func needsNewFolder(_ error: Error) -> Bool {
        switch error as? DriveError {
        case .folderNotFound, .noWriteAccess, .notAFolder, .accountMismatch: return true
        default: return false
        }
    }

    /// Kiểm đích, dựng PDF của revision đã chốt rồi gửi. `uploading` bật ngay nên bấm đúp không chạy hai lượt.
    private func run(_ lot: LockedLot, folderID: String, account: String, verified: DriveDestination? = nil) {
        guard uploading == nil else { return }
        uploading = lot.id
        live = LiveJob.start(.drive, subject: lot.name, status: "Đang kiểm tra Drive…")
        phase = .checking
        progress = nil
        beginBackground()
        uploadTask = Task {
            var ending = LiveJob.Ending.stopped
            defer {
                live?.end(ending)
                live = nil
                uploading = nil
                phase = nil
                progress = nil
                activePlace = nil
                uploadTask = nil
                endBackground()
            }
            do {
                let client = try client()
                var destination = verified
                if destination == nil {
                    do {
                        let current = try await client.accountEmail()
                        guard DriveFolderPicker.sameAccount(current, account) else { throw DriveError.accountMismatch(current) }
                        destination = try await DriveFolderPicker.verify(folderID: folderID, account: current, client: client)
                    } catch where Self.needsNewFolder(error) {
                        if case DriveError.accountMismatch = error {} else { forget(folderID, account: account) }
                        var fresh = lot
                        fresh.folderID = nil
                        ask = .folder(fresh, message: error.localizedDescription)
                        return
                    }
                }
                guard let destination else { return }
                try Task.checkCancellation()

                let empty = DriveUploadPlan(batchID: lot.id, revision: lot.revision, destination: destination, files: [])
                if let problem = empty.problem(batch: phone.batch(lot.id)) { throw problem }
                guard let batch = phone.batch(lot.id) else { return }
                let day = DriveLayout.dayFolderName(for: batch)
                let place = place(for: batch, hamlet: lot.hamlet)
                activePlace = "\(destination.name)/\(place)"

                phase = .rendering(0)
                let rendering: @Sendable (Double) -> Void = { value in
                    Task { @MainActor in
                        let drive = PhoneDrive.shared
                        if case .rendering = drive.phase { drive.phase = .rendering(value) }
                    }
                }
                let plan: DriveUploadPlan
                if batch.isLandForm {
                    // Lô chưa đổi từ lúc xuất: dùng đúng file đã xuất, khớp bản có thể đã chép lên Drive bằng tay.
                    let exports = PhoneModel.exportRoot.appendingPathComponent(LandFormExport.folderName, isDirectory: true)
                    let tree = try await BatchExporter.formUploadFiles(batch: batch, store: phone.store, exportsTo: exports,
                                                                       progress: rendering)
                    plan = DriveUploadPlan(batchID: lot.id, revision: lot.revision, destination: destination, tree: tree)
                } else {
                    guard let hamlet = lot.hamlet else { return }
                    let files = try await BatchExporter.uploadFiles(batch: batch, store: phone.store, progress: rendering)
                    plan = DriveUploadPlan(batchID: lot.id, revision: lot.revision, destination: destination,
                                           tree: files.map { DriveTreeFile(folders: [day, hamlet], file: $0) })
                }
                // Lô đổi trong lúc dựng thì PDF này đã cũ.
                if let problem = plan.problem(batch: phone.batch(lot.id)) { throw problem }

                remember(destination)
                phase = .sending
                let journal = PhoneModel.supportRoot.appendingPathComponent("Drive/uploads.json")
                let uploader = DriveUploader(client: client, rootFolderID: destination.id, journalURL: journal)
                var report = try await uploader.uploadTree(files: plan.tree) { value in
                    Task { @MainActor in PhoneDrive.shared.progress = value }
                }
                report.folderName = place
                let stale = plan.problem(batch: phone.batch(lot.id))
                if report.isComplete, stale == nil {
                    if let marked = try? await phone.store.markUploaded(plan.batchID, revision: plan.revision,
                                                                         layout: PaperFit.layoutVersion) {
                        phone.replace(marked)
                    }
                }
                let result = Outcome(report: report, plan: plan, stale: stale)
                if let line = result.doneLine {
                    phone.say(line, tone: .done)
                    ending = .done(line, detail: activePlace)
                } else {
                    outcome = result
                    ending = .failed(stale == nil ? "Còn file chưa tải được" : "Lô đã đổi trong lúc tải",
                                     detail: "Mở SmartDoc để xem")
                }
            } catch is CancellationError {
                phone.say("Đã dừng tải lên. Tải lại sẽ đi tiếp từ chỗ dừng.")
                if expired { ending = .failed("Đã dừng tải lên", detail: "Mở SmartDoc, bấm tải lên để đi tiếp") }
            } catch let problem as DriveUploadProblem {
                phone.say(problem.localizedDescription, tone: .problem)
                ending = .failed("Chưa tải lên được", detail: problem.localizedDescription)
            } catch SmartDocError.unreadableExportPage(let name, let number) {
                phone.say("Trang \(number) của \(name) không đọc được. Hãy chụp lại trang đó.", tone: .problem)
                ending = .failed("Trang \(number) của \(name) không đọc được", detail: "Chụp lại trang đó.")
            } catch DriveError.needsSignIn where !lot.signedInAgain && !Task.isCancelled {
                // Phiên hết hạn: đăng nhập lại một lần rồi đi tiếp đúng lô đã chốt. Đã bấm Dừng thì thôi.
                signOut()
                var again = lot
                again.signedInAgain = true
                signIn(for: again)
            } catch DriveError.needsSignIn {
                signOut()
                phone.say("Phiên Google đã hết. Bấm tải lên để đăng nhập lại.", tone: .problem)
                ending = .failed("Phiên Google đã hết", detail: "Bấm tải lên để đăng nhập lại.")
            } catch {
                phone.show(error)
                ending = .failed("Chưa tải lên được", detail: error.localizedDescription)
            }
        }
    }

    func cancelUpload() { uploadTask?.cancel() }

    /// Dynamic Island theo đúng dòng chữ và tiến độ của thanh tải trong app.
    private func pushLive() {
        guard let live, let phase else { return }
        let place = activePlace, fraction = fraction
        let counter = phase == .sending ? progress.map { "\($0.fileIndex)/\($0.fileCount)" } : nil
        // Số file đã nằm ở bên phải đảo: dòng chính khỏi lặp lại.
        let status = counter == nil ? phaseText : "Đang tải lên"
        live.update {
            $0.status = status
            $0.detail = place
            $0.progress = phase == .checking ? nil : fraction
            $0.counter = counter
        }
    }

    /// Đúng lô và thư mục của lượt vừa rồi. Lô đã đổi thì không tự gửi bản mới: người dùng bấm nút khi muốn gửi.
    func retry() {
        guard let plan = outcome?.plan else { return }
        outcome = nil
        if let problem = plan.problem(batch: phone.batch(plan.batchID)) {
            phone.say(problem.localizedDescription, tone: .problem)
            return
        }
        guard let batch = phone.batch(plan.batchID) else { return }
        // Thôn của lượt vừa rồi nằm trong cây đã gửi: `<ngày>/<thôn>/<file>`.
        let hamlet = batch.isLandForm ? nil : plan.tree.first.flatMap { $0.folders.count == 2 ? $0.folders[1] : nil }
        proceed(LockedLot(id: batch.id, name: batch.name, revision: plan.revision, hamlet: hamlet,
                          folderID: plan.destination.id, folderAccount: plan.destination.account))
    }

    // MARK: Chạy nền

    /// Xin thêm thời gian khi người dùng rời app giữa chừng. Hết giờ thì iOS dừng; lần sau đi tiếp từ nhật ký phiên.
    private func beginBackground() {
        endBackground()
        expired = false
        background = UIApplication.shared.beginBackgroundTask(withName: "Drive") { [weak self] in
            Task { @MainActor in
                self?.expired = true
                self?.uploadTask?.cancel()
                self?.endBackground()
            }
        }
    }

    private func endBackground() {
        guard background != .invalid else { return }
        UIApplication.shared.endBackgroundTask(background)
        background = .invalid
    }
}
