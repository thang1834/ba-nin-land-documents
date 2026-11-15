import Combine
import SmartDocCore
import SwiftUI
import UIKit

/// Tải lô lên Google Drive từ iPhone, theo đúng bố cục của bản Mac: một thư mục gốc chọn một lần (ví dụ Hồ Sơ Scan),
/// app tự vào thư mục ngày `d/m` của lô (chưa có thì tạo), lô quét vào `<thôn>/`, lô đơn vào `<thôn>_DKDD/<mã>/`.
/// File đã có trên Drive cùng nội dung thì bỏ qua, cùng tên khác nội dung thì không ghi đè. "Cùng nội dung" của lô quét
/// gồm cả bản Mac đã tải: PDF mang dấu nội dung (`DriveContent`), nên máy nào tải trước cũng được, máy sau bỏ qua.
///
/// Lô quét sạch (đủ tên, không cảnh báo), biết thôn, đứng yên một lúc thì tự tải khi app đang mở (Cài đặt › Google Drive ›
/// Tự tải lên khi lô xong, mặc định bật). Xem phần Tự tải lên. Lượt nền sau 18:00 là `PhoneDriveAuto` (`runAuto`).
///
/// Refresh token nằm trong Keychain của iPhone. Chỉ gọi tới máy chủ OAuth và Drive của Google.
@MainActor
final class PhoneDrive: ObservableObject {
    static let shared = PhoneDrive()

    init() {
        // Sau lượt chạy hiện tại: `PhoneModel.shared` có thể đang dựng chính lúc này.
        Task { @MainActor [weak self] in self?.startAuto() }
    }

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
    private let macSecretVault = KeychainVault(account: "mac-client-secret")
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

    // Kết nối Google dùng để đăng nhập, theo thứ tự: Client ID nhập tay ở Nâng cao (client Google riêng), kết nối của Mac
    // đã ghép (nhận qua đồng bộ, `FormSyncGoogleClient`), rồi bản dựng sẵn (`SD_GOOGLE_CLIENT_ID`).

    /// Client ID nhập tay ở Cài đặt › Google Drive › Nâng cao. Trống là dùng kết nối của Mac hay bản dựng sẵn.
    var clientID: String {
        get { defaults.string(forKey: "driveClientID")?.trimmingCharacters(in: .whitespacesAndNewlines) ?? "" }
        set {
            let id = newValue.trimmingCharacters(in: .whitespacesAndNewlines)
            let before = activeKey
            if id.isEmpty { defaults.removeObject(forKey: "driveClientID") } else { defaults.set(id, forKey: "driveClientID") }
            changedSettings(from: before)
        }
    }

    var builtInClientID: String {
        ((Bundle.main.object(forInfoDictionaryKey: "SDGoogleClientID") as? String) ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
    }

    /// Secret nhập tay, chỉ client Desktop có. Có secret thì đăng nhập nhận mã qua `127.0.0.1`, không có thì theo client iOS.
    var clientSecret: String {
        get { secretVault.load() ?? "" }
        set {
            let secret = newValue.trimmingCharacters(in: .whitespacesAndNewlines)
            let before = activeKey
            if secret.isEmpty { secretVault.clear() } else { try? secretVault.save(secret) }
            changedSettings(from: before)
        }
    }

    /// Kết nối Google nhận từ Mac đã ghép.
    private var macClient: FormSyncGoogleClient? {
        guard let id = defaults.string(forKey: "driveMacClientID"), !id.isEmpty else { return nil }
        return FormSyncGoogleClient(clientID: id, clientSecret: macSecretVault.load())
    }

    enum ClientSource: Equatable {
        case typed
        /// Kết nối của Mac đã ghép, kèm tên Mac.
        case mac(String)
        case builtIn
        case none
    }

    /// Ô Nâng cao gõ đúng Client ID của Mac (bản cũ phải dán tay): dùng kết nối của Mac, vì secret gõ tay có thể đã cũ
    /// (14/11/2026 iPhone duow: Google báo `invalid_client`). Ô đó chỉ thắng khi là một client khác hẳn.
    private var typedIsMacClient: Bool {
        guard let mac = macClient else { return false }
        return clientID.caseInsensitiveCompare(mac.clientID) == .orderedSame
    }

    /// Kết nối đang dùng để đăng nhập (`oauth()` theo đúng thứ tự này).
    var clientSource: ClientSource {
        if !clientID.isEmpty, !typedIsMacClient { return .typed }
        if macClient != nil { return .mac(defaults.string(forKey: "driveMacClientName") ?? "Mac") }
        if !builtInClientID.isEmpty { return .builtIn }
        return .none
    }

    private var activeClient: (id: String, secret: String?) {
        switch clientSource {
        case .typed: (clientID, clientSecret)
        case .mac: (macClient?.clientID ?? "", macClient?.clientSecret)
        case .builtIn: (builtInClientID, clientSecret)
        case .none: ("", nil)
        }
    }

    private var activeKey: String {
        let active = activeClient
        return active.id + (active.secret == nil ? "" : "+secret")
    }

    var isConfigured: Bool { (try? oauth()) != nil }
    var isSignedIn: Bool {
        #if DEBUG
        if tourAccount { return account != nil }
        #endif
        return account != nil && vault.load() != nil
    }

    #if DEBUG
    /// `DebugTour` `settings:drivesigned`: vẽ màn đã đăng nhập bằng tài khoản giả, không token, không lưu, không gửi gì.
    private var tourAccount = false

    func tourSignIn(_ email: String) {
        tourAccount = true
        account = email
    }
    #endif
    /// Bấm Đăng nhập được: đã có kết nối, hoặc chưa có nhưng hỏi được Mac đã ghép.
    var canSignIn: Bool { isConfigured || PhoneSync.shared.peer != nil }

    /// Đổi kết nối Google đang dùng (`before` là khóa cũ). Phiên đã đăng nhập là của client cũ, client mới không làm mới
    /// được: đăng xuất luôn để màn Drive nói đúng, lần sau đăng nhập lại.
    private func changedSettings(from before: String? = nil) {
        session = nil
        // Đang trong lượt đăng nhập (vừa hỏi Mac) thì để lượt đó ghi phiên mới, không đăng xuất giữa chừng.
        if let before, before != activeKey, isSignedIn, !isSigningIn { signOut() }
        settingsVersion += 1
    }

    private func oauth() throws -> GoogleOAuth {
        let active = activeClient
        guard let oauth = GoogleOAuth(clientID: active.id, clientSecret: active.secret) else { throw DriveError.notConfigured }
        return oauth
    }

    // MARK: Kết nối Google của Mac

    /// Đã hỏi Mac trong lần mở app này: đồng bộ chỉ hỏi lại một lần mỗi lần mở app.
    private var askedMac = false
    /// Đang hỏi Mac kết nối Google (bấm Đăng nhập khi iPhone chưa có kết nối).
    @Published private(set) var gettingClient = false

    /// Lượt đồng bộ nên hỏi Mac kết nối Google: không dùng client riêng gõ tay và chưa hỏi trong lần mở app này.
    var wantsMacClient: Bool { clientSource != .typed && !askedMac }

    /// Kết nối Google vừa nhận từ Mac đã ghép. Mac chưa kết nối (nil) thì giữ cái đang có. `fromSync` false là kết nối
    /// `scripts/iphone-install.sh` chép từ Mac vào bản dựng (`MacSettingsImport`): không tính là đã hỏi Mac lần này.
    func adoptMacClient(_ client: FormSyncGoogleClient?, macName: String, fromSync: Bool = true) {
        if fromSync { askedMac = true }
        guard let client else { return }
        let before = activeKey
        defaults.set(macName, forKey: "driveMacClientName")
        guard client != macClient else {
            settingsVersion += 1
            return
        }
        defaults.set(client.clientID, forKey: "driveMacClientID")
        if let secret = client.clientSecret { try? macSecretVault.save(secret) } else { macSecretVault.clear() }
        changedSettings(from: before)
    }

    /// Chưa có kết nối Google: hỏi Mac đã ghép. True khi đã có kết nối dùng được.
    private func fetchMacClient() async throws -> Bool {
        guard let peer = PhoneSync.shared.peer else { return false }
        gettingClient = true
        defer { gettingClient = false }
        adoptMacClient(try await PhoneSync.shared.googleClient(), macName: peer.name)
        return isConfigured
    }

    private func driveSession() throws -> DriveSession {
        let oauth = try oauth()
        // Cùng Client ID mà secret khác (ô Nâng cao ↔ kết nối của Mac) là phiên khác: không dùng lại phiên cũ (chỉ trong bộ nhớ).
        let key = oauth.clientID + "+" + (oauth.clientSecret ?? "")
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
        // Thư mục vừa kiểm lại dùng được (chọn lại, hay lượt bấm tay đã qua): tự tải đi tiếp.
        autoPausedFolder = nil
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

    /// Link thư mục Drive ra ID (`DriveFolderPicker.folderID(fromLink:)`, chung với bản Mac).
    static func folderID(fromLink text: String) -> String { DriveFolderPicker.folderID(fromLink: text) }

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

    /// Thôn của lô quét: đã chọn cho lô này, không thì thôn có tên nằm trong tên lô (`06.11.26_TamKieu` là Tam Kiệu, xem
    /// `DriveLayout.hamlet(inLotName:among:)`). Nil là phải hỏi.
    func hamlet(for batch: Batch) -> String? {
        if let chosen = lotHamlets[batch.id.uuidString], !chosen.isEmpty { return chosen }
        return DriveLayout.hamlet(inLotName: batch.name, among: hamletChoices)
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
    /// iPhone chưa có kết nối Google mà đã ghép với Mac: hỏi Mac trước, rồi mở trang đăng nhập luôn.
    /// `chooseAccount`: Google hỏi chọn Gmail (nút Đổi Gmail), không tự lấy Gmail đang đăng nhập trong Safari.
    func signIn(for lot: LockedLot? = nil, chooseAccount: Bool = false) {
        guard !isSigningIn else { return }
        guard canSignIn else {
            ask = .setup(lot)
            return
        }
        let turn = UUID()
        signInTurn = turn
        isSigningIn = true
        signInTask = Task {
            do {
                if !isConfigured, try await !fetchMacClient() {
                    guard endSignIn(turn) else { return }
                    phone.say("Bá Nin Quét trên Mac chưa kết nối Google Drive. Kết nối ở Cài đặt › Google Drive trên Mac rồi thử lại.",
                              tone: .problem)
                    return
                }
                let email = try await liveSignIn(chooseAccount: chooseAccount)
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

    private func liveSignIn(chooseAccount: Bool) async throws -> String {
        let turn = generation
        let oauth = try oauth()
        let verifier = GoogleOAuth.makeVerifier()
        let state = GoogleOAuth.makeVerifier()
        let challenge = GoogleOAuth.challenge(for: verifier)
        // Luôn xin quyền xem Drive: cần thấy thư mục ngày và thôn do đồng nghiệp tạo, không thì tạo trùng.
        let (items, redirect) = try await DriveSignIn.authorize(oauth: oauth, state: state) { redirect in
            oauth.authorizationURL(challenge: challenge, state: state, redirectURI: redirect, access: .full,
                                   chooseAccount: chooseAccount)
        }
        let result = try oauth.callback(from: items, expectedState: state)
        let tokens = try await oauth.exchange(code: result.code, verifier: verifier, redirectURI: redirect)
        guard tokens.refreshToken != nil else { throw DriveError.signInFailed("Google không cấp quyền lâu dài") }
        guard tokens.grants(.full) else {
            throw DriveError.signInFailed("chưa cho phép app xem và sửa file trên Drive. Hãy đăng nhập lại và tích ô cho phép đó")
        }
        let email = try await DriveClient.signedInAccount(accessToken: tokens.accessToken)
        // Hủy hoặc đăng xuất chen vào lúc đang chờ: không ghi token, và xóa nếu vừa ghi xong.
        try Task.checkCancellation()
        guard turn == generation else { throw CancellationError() }
        try await driveSession().adopt(tokens)
        guard turn == generation else {
            clearSession()
            throw CancellationError()
        }
        // Phiên lưu xong mà đọc lại không được thì lượt gọi Drive sau sẽ báo "Cần đăng nhập": nói rõ ngay ở đây.
        guard vault.load() != nil else {
            clearSession()
            throw DriveError.signInFailed("iPhone không đọc lại được phiên vừa lưu trong Keychain")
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

    /// Nút Đổi Gmail (như bản Android): bỏ phiên đang dùng rồi mở đăng nhập, Google hỏi chọn Gmail. Thư mục gốc nhớ riêng
    /// cho từng Gmail: Gmail mới chọn thư mục của mình, quay lại Gmail cũ thì thư mục cũ vẫn còn.
    func switchAccount() {
        guard uploading == nil else { return }
        signOut()
        signIn(chooseAccount: true)
    }

    /// Hủy mọi lượt đang chạy rồi xóa phiên. Thư mục gốc vẫn nhớ, gắn với tài khoản cũ.
    func signOut() {
        generation += 1
        cancelSignIn()
        if case .folder = ask { ask = nil }
        uploadTask?.cancel()
        autoTask?.cancel()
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
        // Chưa kết nối thì nói trước khi hỏi thôn: trả lời xong mới biết không gửi được là phí một bước. Đã ghép Mac thì
        // lúc đăng nhập app hỏi kết nối của Mac.
        guard canSignIn else {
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
        guard canSignIn, uploading == nil, !isSigningIn else { return }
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
        guard canSignIn else {
            ask = .setup(lot)
            return
        }
        guard isConfigured, isSignedIn, let account else {
            signIn(for: lot)
            return
        }
        // Phiên thiếu quyền xem Drive (bản trước, hay bỏ tích ô cho phép): đăng nhập lại một lần rồi đi tiếp.
        guard defaults.string(forKey: "driveGrantedAccess") == DriveAccess.full.rawValue else {
            guard !lot.signedInAgain else {
                phone.say("Google chưa cấp quyền xem thư mục trên Drive. Hãy đăng nhập lại và tích ô cho phép app xem, sửa file.",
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
    /// `auto`: lượt tự tải. Không mở bảng nào, không hỏi; lỗi mạng thì lặng lẽ thử lại sau, chỉ báo khi người dùng phải
    /// làm gì (đăng nhập lại, chọn lại thư mục, chụp lại trang hỏng).
    private func run(_ lot: LockedLot, folderID: String, account: String, verified: DriveDestination? = nil, auto: Bool = false) {
        guard uploading == nil else { return }
        uploading = lot.id
        autoRun = auto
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
                autoRun = false
                stoppedByUser = false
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
                        if auto {
                            // Không tự mở bảng chọn thư mục giữa lúc người dùng làm việc khác: báo một lần rồi thôi tự tải
                            // tới khi thư mục được chọn lại.
                            autoPausedFolder = folderID
                            phone.say("Thư mục gốc trên Drive không dùng được nữa. Chọn lại ở Cài đặt › Google Drive.", tone: .problem)
                            return
                        }
                        var fresh = lot
                        fresh.folderID = nil
                        ask = .folder(fresh, message: error.localizedDescription)
                        return
                    }
                }
                guard let destination else { return }
                try Task.checkCancellation()
                let result = try await send(lot, to: destination, client: client)
                if auto {
                    ending = autoFinished(lot, result)
                } else if let line = result.doneLine {
                    phone.say(line, tone: .done)
                    ending = .done(line, detail: activePlace)
                } else {
                    outcome = result
                    ending = .failed(result.stale == nil ? "Còn file chưa tải được" : "Lô đã đổi trong lúc tải")
                }
            } catch is CancellationError {
                if auto {
                    // Người dùng bấm Dừng: thôi tự tải bản này. iOS hết cho chạy nền, đăng xuất giữa chừng: lượt sau đi tiếp
                    // từ nhật ký phiên.
                    if stoppedByUser { autoDone(lot) }
                    return
                }
                phone.say("Đã dừng tải lên.")
                if expired { ending = .failed("Đã dừng tải lên", detail: "Mở Bá Nin Quét, bấm tải lên để đi tiếp") }
            } catch let problem as DriveUploadProblem {
                // Lô đổi hay mất trong lúc dựng: lượt tự tải sau lấy bản mới khi lô đứng yên lại.
                if auto { return }
                phone.say(problem.localizedDescription, tone: .problem)
                ending = .failed("Chưa tải lên được", detail: problem.localizedDescription)
            } catch SmartDocError.unreadableExportPage(let name, let number) {
                if auto { autoDone(lot) }
                phone.say("Trang \(number) của \(name) không đọc được. Hãy chụp lại trang đó.", tone: .problem)
                ending = .failed("Trang \(number) của \(name) không đọc được", detail: "Chụp lại trang đó.")
            } catch DriveError.needsSignIn where auto {
                // Không tự mở trang đăng nhập Google giữa lúc người dùng làm việc khác. Đăng xuất thì tự tải dừng tới khi
                // người dùng đăng nhập lại.
                signOut()
                phone.say("Phiên Google đã hết. Đăng nhập lại ở Cài đặt › Google Drive.", tone: .problem)
                ending = .failed("Phiên Google đã hết", detail: "Đăng nhập lại ở Cài đặt › Google Drive.")
            } catch where auto && Self.isTransient(error) {
                autoLater()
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
                // Lượt tự tải: lỗi người dùng phải xử lý (hết dung lượng Drive, mất quyền…) báo một lần cho bản này.
                if auto { autoDone(lot) }
                phone.show(error)
                ending = .failed("Chưa tải lên được", detail: error.localizedDescription)
            }
        }
    }

    /// Dựng PDF của revision đã chốt rồi gửi vào `destination`, chung cho nút tải lên và lượt tự tải. Lỗi ném ra để người
    /// gọi báo theo kiểu của mình.
    private func send(_ lot: LockedLot, to destination: DriveDestination, client: DriveClient) async throws -> Outcome {
        let empty = DriveUploadPlan(batchID: lot.id, revision: lot.revision, destination: destination, files: [])
        if let problem = empty.problem(batch: phone.batch(lot.id)) { throw problem }
        guard let batch = phone.batch(lot.id) else { throw DriveUploadProblem.batchGone }
        let day = DriveLayout.dayFolderName(for: batch)
        let place = place(for: batch, hamlet: lot.hamlet)
        activePlace = "\(destination.name)/\(place)"

        phase = .rendering(0)
        progress = nil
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
        } else if let hamlet = lot.hamlet {
            let files = try await BatchExporter.uploadFiles(batch: batch, store: phone.store, progress: rendering)
            let sent = await BatchExporter.sentUploadChecksums(batch: batch, store: phone.store)
            // Dấu nội dung đi kèm từng file: Mac tải trước hay sau đều nhận ra cùng bản (`DriveContent`).
            plan = DriveUploadPlan(batchID: lot.id, revision: lot.revision, destination: destination,
                                   tree: await DriveContent.tree(files, folders: [day, hamlet], batch: batch, store: phone.store,
                                                                 sent: sent))
        } else {
            // Người gọi đã hỏi thôn trước khi gửi.
            throw CancellationError()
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
                // Đã có đủ trên Drive: PDF dành cho Drive hết việc, chỉ giữ MD5 để lần gửi lại vẫn so trùng được.
                await BatchExporter.releaseUploadFiles(batchID: plan.batchID, revision: plan.revision, store: phone.store)
            }
        }
        return Outcome(report: report, plan: plan, stale: stale)
    }

    func cancelUpload() {
        if uploadTask != nil { stoppedByUser = true }
        uploadTask?.cancel()
        autoTask?.cancel()
    }

    // MARK: Tự tải sau 18:00

    /// Lượt tự tải của `PhoneDriveAuto`.
    private var autoTask: Task<DriveAutoUpload.Run, Never>?
    /// iOS hết giờ cho lượt tự tải (không phải người dùng bấm Dừng): mốc chưa xong, lượt nền sau thử lại.
    private var autoExpired = false

    /// iOS dừng lượt nền (`BGProcessingTask` hết giờ).
    func expireAuto() {
        autoExpired = true
        autoTask?.cancel()
    }

    /// Gửi lần lượt các lô tới lượt, không hỏi gì, không mở bảng hay trang đăng nhập: lô thiếu thôn, lô bị chặn, file trùng
    /// tên khác nội dung thì bỏ qua và ghi vào kết quả. App đang mở thì có thanh tiến độ, nút Dừng và thẻ Dynamic Island
    /// như khi bấm tải lên. Nil khi đang bận (đang tải, đang hỏi, đang đăng nhập, đang xuất): lượt sau thử lại.
    func runAuto(_ lots: [Batch]) async -> DriveAutoUpload.Run? {
        guard uploading == nil, ask == nil, !isSigningIn, phone.exporting == nil, autoTask == nil else { return nil }
        typealias Stop = DriveAutoUpload.Stop
        guard isConfigured else { return .init(stop: Stop("chưa kết nối Google Drive.", isFinal: true)) }
        // Phiên đọc từ Keychain chỉ được sau lần mở khóa đầu: máy vừa bật lại chưa mở khóa thì chờ.
        if account != nil, vault.load() == nil, !UIApplication.shared.isProtectedDataAvailable {
            return .init(stop: Stop("iPhone đang khóa", isFinal: false))
        }
        guard isSignedIn, let account else {
            return .init(stop: Stop("chưa đăng nhập Google (Cài đặt › Google Drive).", isFinal: true))
        }
        guard defaults.string(forKey: "driveGrantedAccess") == DriveAccess.full.rawValue else {
            return .init(stop: Stop("cần đăng nhập lại Google một lần (Cài đặt › Google Drive).", isFinal: true))
        }
        guard let folderID = chosenFolderID else {
            return .init(stop: Stop("chưa chọn thư mục gốc (Cài đặt › Google Drive).", isFinal: true))
        }
        guard let first = lots.first else { return .init() }

        uploading = first.id
        phase = .checking
        progress = nil
        autoExpired = false
        expired = false
        let inFront = UIApplication.shared.applicationState == .active
        if inFront {
            live = LiveJob.start(.drive, subject: first.name, status: "Đang kiểm tra Drive…")
            beginBackground()
        }
        let work = Task { () -> DriveAutoUpload.Run in
            var run = DriveAutoUpload.Run()
            let stopped = { [unowned self] in
                autoExpired || expired ? Stop("iOS dừng giữa chừng", isFinal: false) : Stop.cancelled
            }
            let client: DriveClient
            let destination: DriveDestination
            do {
                client = try self.client()
                let current = try await client.accountEmail()
                guard DriveFolderPicker.sameAccount(current, account) else { throw DriveError.accountMismatch(current) }
                destination = try await DriveFolderPicker.verify(folderID: folderID, account: current, client: client)
            } catch DriveError.needsSignIn {
                return .init(stop: Stop("phiên Google đã hết, đăng nhập lại ở Cài đặt › Google Drive.", isFinal: true))
            } catch where Self.needsNewFolder(error) {
                return .init(stop: Stop("thư mục gốc không dùng được. \(error.localizedDescription)", isFinal: true))
            } catch is CancellationError {
                return .init(stop: stopped())
            } catch {
                return .init(stop: Stop(error.localizedDescription, isFinal: false))
            }
            for listed in lots {
                // Lô có thể đã đổi hay đã xóa từ lúc chọn.
                guard let batch = phone.batch(listed.id) else { continue }
                if Task.isCancelled {
                    run.stop = stopped()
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
                uploading = batch.id
                let lot = LockedLot(id: batch.id, name: batch.name, revision: batch.revision, hamlet: hamlet)
                do {
                    let sent = try await send(lot, to: destination, client: client)
                    run.results.append(.init(batch, sent.stale == nil ? DriveAutoUpload.outcome(of: sent.report)
                                                                      : .retry("lô đổi trong lúc tải")))
                } catch is CancellationError {
                    run.stop = stopped()
                    break
                } catch DriveError.needsSignIn {
                    run.stop = Stop("phiên Google đã hết, đăng nhập lại ở Cài đặt › Google Drive.", isFinal: true)
                    break
                } catch SmartDocError.unreadableExportPage(let name, let number) {
                    run.results.append(.init(batch, .blocked("trang \(number) của \(name) không đọc được")))
                } catch {
                    run.results.append(.init(batch, .retry(error.localizedDescription)))
                }
            }
            return run
        }
        autoTask = work
        let run = await work.value
        autoTask = nil
        if let summary = run.summary, run.finishesSlot {
            let clean = run.results.allSatisfy { if case .done = $0.outcome { true } else { false } }
            live?.end(clean ? .done(summary, detail: nil) : .failed("Chưa tải hết", detail: summary))
        } else {
            live?.end(.stopped)
        }
        live = nil
        uploading = nil
        phase = nil
        progress = nil
        activePlace = nil
        if inFront { endBackground() }
        return run
    }

    /// Lượt đang chạy bị dừng vì người dùng bấm Dừng (không phải vì iOS hết giờ chạy nền hay đăng xuất).
    private var stoppedByUser = false

    // MARK: Tự tải lên

    // Lô quét tự lên Drive khi đã sạch, không cần bấm. Chỉ lô quét: đơn hay được sửa sau khi tải, mà bản đã lên Drive thì
    // bản sửa không ghi đè được (cùng tên khác nội dung), nên tự tải sớm sẽ để Drive giữ bản nháp; lô đơn vẫn bấm tay.
    //
    // Mỗi lượt chọn một lô quét (mới nhất trước) thỏa: chưa tải bản (revision) này, mọi hồ sơ đã có tên, không còn lỗi
    // chặn hay cảnh báo khi xuất (`exportCheck`), không hồ sơ nào đang đọc seri, biết thôn (`hamlet(for:)`, thường từ tên
    // lô), và lô đứng yên `autoQuiet` giây (không đổi revision, camera đã đóng). Chỉ bắt đầu khi app đang mở, như mọi việc có
    // thẻ Dynamic Island; rời app giữa chừng thì chạy tiếp bằng thời gian nền như lượt bấm tay.

    private static let autoKey = "driveAutoWhenDone"
    private static let autoDoneKey = "driveAutoDone"
    /// Lô phải đứng yên bao lâu mới tự tải: đang chụp tiếp, đang xác nhận tên thì đợi.
    static let autoQuiet: TimeInterval = 45
    /// Nhịp kiểm lúc app đang mở.
    private static let autoTick: TimeInterval = 15

    /// Cài đặt › Google Drive › Tự tải lên khi lô xong. Mặc định bật.
    var autoUpload: Bool {
        get { defaults.object(forKey: Self.autoKey) as? Bool ?? true }
        set {
            defaults.set(newValue, forKey: Self.autoKey)
            settingsVersion += 1
            if newValue { autoCheck() }
        }
    }

    /// Lượt đang chạy là lượt tự tải.
    private var autoRun = false
    /// Revision từng lô quét thấy lần cuối, và lúc bắt đầu thấy revision ấy.
    private var autoSeen: [UUID: (revision: Int, since: Date)] = [:]
    /// Lỗi mạng hay máy chủ: chưa thử lại trước lúc này. Giãn dần tới 30 phút, về 0 khi một lượt qua được.
    private var autoRetryAt: Date?
    private var autoBackoff: TimeInterval = 0
    /// Thư mục gốc không dùng được ở lượt tự tải trước: thôi tự tải tới khi chọn lại (`remember`).
    private var autoPausedFolder: String?
    private var autoTicker: AnyCancellable?
    private var autoWatchers: Set<AnyCancellable> = []

    /// Bản (revision) của từng lô đã tự tải xong, hay đã gặp điều chỉ người dùng xử lý được: không tự thử lại tới khi lô đổi.
    private var autoDoneRevisions: [String: Int] {
        get { defaults.dictionary(forKey: Self.autoDoneKey) as? [String: Int] ?? [:] }
        set { defaults.set(newValue, forKey: Self.autoDoneKey) }
    }

    private func startAuto() {
        let center = NotificationCenter.default
        center.publisher(for: UIApplication.didBecomeActiveNotification)
            .sink { [weak self] _ in self?.appActive(true) }
            .store(in: &autoWatchers)
        center.publisher(for: UIApplication.willResignActiveNotification)
            .sink { [weak self] _ in self?.appActive(false) }
            .store(in: &autoWatchers)
        phone.$batches
            .sink { [weak self] batches in self?.noteBatches(batches) }
            .store(in: &autoWatchers)
        noteBatches(phone.batches)
        if UIApplication.shared.applicationState == .active { appActive(true) }
    }

    private func appActive(_ active: Bool) {
        autoTicker = nil
        guard active else { return }
        autoTicker = Timer.publish(every: Self.autoTick, tolerance: 3, on: .main, in: .common)
            .autoconnect()
            .sink { [weak self] _ in self?.autoCheck() }
        autoCheck()
    }

    /// Ghi lúc từng lô đổi revision; lô đã mất thì bỏ khỏi sổ.
    private func noteBatches(_ batches: [Batch]) {
        let now = Date()
        var seen: [UUID: (revision: Int, since: Date)] = [:]
        for batch in batches where !batch.isLandForm {
            if let known = autoSeen[batch.id], known.revision == batch.revision { seen[batch.id] = known } else {
                seen[batch.id] = (batch.revision, now)
            }
        }
        autoSeen = seen
        let alive = Set(batches.map(\.id.uuidString))
        let done = autoDoneRevisions
        if done.keys.contains(where: { !alive.contains($0) }), phone.loaded {
            autoDoneRevisions = done.filter { alive.contains($0.key) }
        }
    }

    /// Lô quét sẵn sàng tự tải lúc `now`. Xem phần đầu Tự tải lên.
    private func autoReady(_ batch: Batch, now: Date) -> Bool {
        guard !batch.isLandForm, !batch.cases.isEmpty, !batch.isUploaded,
              autoDoneRevisions[batch.id.uuidString] != batch.revision,
              let seen = autoSeen[batch.id], seen.revision == batch.revision,
              now.timeIntervalSince(seen.since) >= Self.autoQuiet,
              phone.readingCases.isDisjoint(with: batch.cases.map(\.id)),
              hamlet(for: batch) != nil else { return false }
        let check = phone.exportCheck(batch)
        return check.canExport && check.warnings.isEmpty
    }

    /// Nhịp kiểm: đủ điều kiện thì tự tải một lô. Thiếu gì (chưa đăng nhập, chưa chọn thư mục, lô chưa biết thôn) thì để đó,
    /// không hỏi.
    func autoCheck(now: Date = Date()) {
        guard autoUpload, UIApplication.shared.applicationState == .active else { return }
        guard uploading == nil, ask == nil, outcome == nil, setupLot == nil, !isSigningIn,
              phone.exporting == nil, phone.desk == nil else { return }
        if let autoRetryAt, now < autoRetryAt { return }
        guard isConfigured, isSignedIn, let account, let folderID = chosenFolderID, folderID != autoPausedFolder,
              defaults.string(forKey: "driveGrantedAccess") == DriveAccess.full.rawValue else { return }
        guard let batch = phone.scanLots.filter({ autoReady($0, now: now) }).max(by: { $0.createdAt < $1.createdAt }) else { return }
        let lot = LockedLot(id: batch.id, name: batch.name, revision: batch.revision, hamlet: hamlet(for: batch))
        run(lot, folderID: folderID, account: account, auto: true)
    }

    /// Kết quả lượt tự tải. Không mở bảng kết quả: file trùng tên mà khác nội dung (bản cũ trên Drive) để nguyên, không
    /// ghi đè, coi như đã có; file lỗi mạng thì lượt sau thử lại.
    private func autoFinished(_ lot: LockedLot, _ result: Outcome) -> LiveJob.Ending {
        if result.stale != nil { return .stopped }
        if result.report.failed > 0 {
            autoLater()
            return .stopped
        }
        autoBackoff = 0
        autoRetryAt = nil
        autoDone(lot)
        return result.doneLine.map { .done($0, detail: activePlace) } ?? .stopped
    }

    private func autoDone(_ lot: LockedLot) {
        var done = autoDoneRevisions
        done[lot.id.uuidString] = lot.revision
        autoDoneRevisions = done
    }

    /// Mạng chập chờn, máy chủ bận: thử lại sau 1, 2, 4… phút, tối đa 30 phút.
    private func autoLater() {
        autoBackoff = min(max(60, autoBackoff * 2), 1800)
        autoRetryAt = Date().addingTimeInterval(autoBackoff)
    }

    /// Lỗi tự qua được nếu thử lại sau: mạng, máy chủ, phiên tải hết hạn, phản hồi hỏng.
    private static func isTransient(_ error: Error) -> Bool {
        if error is URLError { return true }
        switch error as? DriveError {
        case .network, .server, .badResponse, .sessionExpired, .checksumMismatch: return true
        default: return false
        }
    }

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
                self?.autoTask?.cancel()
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
