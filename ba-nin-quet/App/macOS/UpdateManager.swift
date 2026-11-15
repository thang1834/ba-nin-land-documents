import AppKit
import SmartDocCore
import SwiftUI
import UniformTypeIdentifiers

/// Cập nhật app. Tách hẳn khỏi luồng tài liệu: chạy khi người dùng bấm hoặc khi `scripts/update-all.sh` trên máy này bảo
/// (`listenForInstallRequests`), không gửi dữ liệu hồ sơ.
@MainActor
final class UpdateManager: ObservableObject {
    static let shared = UpdateManager()

    enum Phase: Equatable {
        case checking
        case upToDate
        case available(UpdateManifest, feed: URL)
        case installing(String)
        case failed(String)
        case noFeed
    }

    struct Sheet: Identifiable {
        let id = UUID()
    }

    @Published var sheet: Sheet?
    @Published var phase: Phase = .checking
    /// Bản mới tìm thấy ở lần kiểm gần nhất (kể cả lần tự kiểm ở nền): chấm đỏ trên nút Cập nhật, dòng Cập nhật phần mềm
    /// trong Cài đặt và số 1 trên icon Dock, như Cài đặt hệ thống của macOS báo có bản cập nhật. Nil là đang mới nhất.
    @Published private(set) var available: UpdateManifest? {
        didSet { NSApp.dockTile.badgeLabel = available == nil ? nil : "1" }
    }

    private static let session = URLSession(configuration: .ephemeral)

    /// Chỉ một lượt cập nhật tại một thời điểm; trong lúc đó không mở lượt quét mới.
    private var isInstalling = false {
        didSet { AppModel.shared.updateInProgress = isInstalling }
    }

    /// App đã được thay và đang chờ thoát: khóa quét giữ nguyên tới khi tiến trình kết thúc.
    private var isRestarting = false

    /// Chỉ nhả khóa khi cập nhật không đi tới bước thay app.
    private func finishInstall() {
        if !isRestarting { isInstalling = false }
    }

    /// Giữ chỗ cho một lượt cập nhật, trả false nếu không được bắt đầu.
    private func beginInstall() -> Bool {
        guard !isInstalling else { return false }
        guard !AppModel.shared.isBusy else {
            phase = .failed(UpdateError.busy.localizedDescription)
            return false
        }
        isInstalling = true
        return true
    }

    /// Đọc một lần: đọc chữ ký là việc nặng trên luồng chính, mà hộp Cập nhật và Cài đặt vẽ lại nhiều lần.
    /// Bản đang chạy không đổi danh tính trong suốt tiến trình, kể cả sau khi gói của nó đã bị thay trên đĩa.
    private(set) lazy var identity: AppIdentity = {
        let info = Bundle.main.infoDictionary ?? [:]
        return AppIdentity(bundleID: Bundle.main.bundleIdentifier ?? "",
                           version: info["CFBundleShortVersionString"] as? String ?? "0",
                           build: Int(info["CFBundleVersion"] as? String ?? "") ?? 0,
                           teamID: (try? AppUpdater.teamID(of: Bundle.main.bundleURL)) ?? nil)
    }()

    var versionText: String { "\(identity.version) (\(identity.build))" }

    /// Trạng thái ngắn cho dòng Cập nhật phần mềm trong Cài đặt.
    var statusText: String {
        if let available { return "Có bản mới: \(available.version) (\(available.build))" }
        if lastCheck == nil { return "Chưa kiểm tra" }
        return "Đang dùng bản mới nhất"
    }

    /// Trong Cài đặt người dùng đặt được nguồn khác; mặc định lấy từ lúc build.
    var feedText: String {
        get {
            UserDefaults.standard.string(forKey: "updateFeed")
                ?? (Bundle.main.object(forInfoDictionaryKey: "SDUpdateFeedURL") as? String) ?? ""
        }
        set {
            UserDefaults.standard.set(newValue, forKey: "updateFeed")
            objectWillChange.send()
        }
    }

    private var feedURL: URL? {
        let text = feedText.trimmingCharacters(in: .whitespaces)
        return text.isEmpty ? nil : URL(string: text)
    }

    func check() {
        phase = .checking
        sheet = Sheet()
        Task { await performCheck() }
    }

    // MARK: Tự kiểm

    @Published private(set) var lastCheck: Date?
    private var timer: Timer?

    /// Như Cập nhật phần mềm của macOS: app tự xem nguồn cập nhật lúc mở, 30 phút một lần và khi được dùng lại sau một
    /// lúc, có bản mới thì chỉ báo (chấm đỏ, số trên Dock), không tự cài; người dùng bấm Cập nhật ngay khi tiện.
    func startAutoCheck() {
        Task {
            try? await Task.sleep(for: .seconds(8))
            await quietCheck()
        }
        timer = Timer.scheduledTimer(withTimeInterval: 30 * 60, repeats: true) { _ in
            Task { @MainActor in await UpdateManager.shared.quietCheck() }
        }
        // `scripts/update-all.sh` vừa gửi bản mới (tên ở khóa `SDCheckRequest` của Info.plist): kiểm ngay cho chấm đỏ hiện liền.
        if let name = Bundle.main.object(forInfoDictionaryKey: "SDCheckRequest") as? String, !name.isEmpty {
            _ = DistributedNotificationCenter.default().addObserver(forName: Notification.Name(name), object: nil,
                                                                    queue: .main) { _ in
                Task { @MainActor in await UpdateManager.shared.quietCheck() }
            }
        }
        NotificationCenter.default.addObserver(forName: NSApplication.didBecomeActiveNotification, object: nil,
                                               queue: .main) { _ in
            MainActor.assumeIsolated {
                let manager = UpdateManager.shared
                guard (manager.lastCheck.map { Date().timeIntervalSince($0) > 10 * 60 }) ?? false else { return }
                Task { await manager.quietCheck() }
            }
        }
    }

    /// Kiểm không mở hộp. Hộp Cập nhật đang mở hay đang cài thì để yên, không đè trạng thái người dùng đang xem.
    private func quietCheck() async {
        guard sheet == nil, !isInstalling else { return }
        await performCheck()
    }

    /// Tên thông báo `scripts/update-all.sh` gửi khi đã dựng xong bản Mac, lấy ở khóa `SDInstallRequest` của Info.plist.
    /// Script đọc cùng khóa ở app đang cài: không có là bản cũ chưa biết lệnh này, script nhắc bấm tay.
    nonisolated static var installRequest: Notification.Name? {
        guard let name = Bundle.main.object(forInfoDictionaryKey: "SDInstallRequest") as? String, !name.isEmpty else { return nil }
        return Notification.Name(name)
    }

    /// Nghe lệnh cập nhật của `scripts/update-all.sh` (thông báo phân tán của macOS, chỉ tiến trình trên máy này gửi được).
    /// Nhận lệnh thì làm đúng như bấm Cập nhật app… rồi Cập nhật ngay: gói phải mới hơn, cùng bundle ID, chữ ký cùng team;
    /// ghi nốt đơn; đang quét thì dừng ở hộp Cập nhật báo bận. Nhờ vậy Mac lên bản mới cùng lúc với iPhone, đồng bộ đơn
    /// không gặp lỗi khác bản.
    func listenForInstallRequests() {
        guard let name = Self.installRequest else { return }
        _ = DistributedNotificationCenter.default().addObserver(forName: name, object: nil, queue: .main) { _ in
            MainActor.assumeIsolated { UpdateManager.shared.checkAndInstall() }
        }
    }

    /// Đọc nguồn cập nhật, có bản mới thì cài luôn (hộp Cập nhật mở để thấy tiến độ hay lỗi).
    func checkAndInstall() {
        guard !isInstalling else { return }
        phase = .checking
        sheet = Sheet()
        Task {
            await performCheck()
            installAvailable()
        }
    }

    private func read(_ url: URL) async throws -> Data {
        // Đọc ngoài luồng chính: file trong Documents có thể phải chờ hộp thoại quyền của macOS.
        if url.isFileURL { return try await Task.detached { try Data(contentsOf: url) }.value }
        guard url.scheme?.lowercased() == "https" else { throw UpdateError.badScheme }
        let (data, response) = try await Self.session.data(from: url)
        guard (response as? HTTPURLResponse)?.statusCode == 200 else { throw UpdateError.feedUnreachable }
        return data
    }

    private func performCheck() async {
        lastCheck = Date()
        guard let feed = feedURL else {
            phase = .noFeed
            available = nil
            return
        }
        do {
            let data: Data
            do { data = try await read(feed) } catch let e as UpdateError { throw e } catch { throw UpdateError.feedUnreachable }
            let manifest = try AppUpdater.parse(data)
            _ = try AppUpdater.packageURL(feed: feed, manifest: manifest)
            let me = identity
            if AppUpdater.isNewer(version: manifest.version, build: manifest.build, than: me.version, build: me.build) {
                phase = .available(manifest, feed: feed)
                available = manifest
            } else {
                phase = .upToDate
                available = nil
            }
        } catch {
            phase = .failed(error.localizedDescription)
        }
    }

    func installAvailable() {
        guard case .available(let manifest, let feed) = phase, beginInstall() else { return }
        Task {
            defer { finishInstall() }
            do {
                phase = .installing("Đang tải gói cập nhật…")
                let package = try AppUpdater.packageURL(feed: feed, manifest: manifest)
                try await Self.withWorkspace { work in
                    let local = work.appendingPathComponent("package.zip")
                    if package.isFileURL {
                        try await Task.detached { try FileManager.default.copyItem(at: package, to: local) }.value
                    } else {
                        let (tmp, response) = try await Self.session.download(from: package)
                        guard (response as? HTTPURLResponse)?.statusCode == 200 else { throw UpdateError.feedUnreachable }
                        try FileManager.default.moveItem(at: tmp, to: local)
                    }
                    try AppUpdater.verifyChecksum(of: local, expected: manifest.sha256)
                    try await install(package: local, work: work)
                }
            } catch {
                phase = .failed(error.localizedDescription)
            }
        }
    }

    /// Gói cục bộ: không có checksum đi kèm, niềm tin nằm ở chữ ký.
    func chooseLocalPackage() {
        guard beginInstall() else { return }
        let panel = NSOpenPanel()
        panel.allowedContentTypes = [.zip]
        panel.prompt = "Cập nhật"
        guard panel.runModal() == .OK, let url = panel.url else {
            isInstalling = false
            return
        }
        Task {
            defer { finishInstall() }
            do {
                try await Self.withWorkspace { work in try await install(package: url, work: work) }
            } catch {
                phase = .failed(error.localizedDescription)
            }
        }
    }

    private nonisolated static let workspacePrefix = "smartdoc-update-"

    /// Thư mục tạm của một lượt cập nhật (gói tải về, bản giải nén). Xóa khi lượt ấy xong, được hay không: trước đây
    /// mỗi lượt để lại gói vài MB trong thư mục tạm.
    private static func withWorkspace(_ body: (URL) async throws -> Void) async throws {
        let dir = FileManager.default.temporaryDirectory.appendingPathComponent(workspacePrefix + UUID().uuidString)
        try FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        defer { try? FileManager.default.removeItem(at: dir) }
        try await body(dir)
    }

    private func install(package: URL, work: URL) async throws {
        phase = .installing("Đang kiểm tra gói…")
        let unpacked = work.appendingPathComponent("unpacked")
        let identity = identity
        let current = Bundle.main.bundleURL
        guard AppUpdater.canReplace(app: current) else { throw UpdateError.notWritable }
        let fresh: URL = try await Task.detached {
            let tool = Process()
            tool.executableURL = URL(fileURLWithPath: "/usr/bin/ditto")
            tool.arguments = ["-x", "-k", package.path, unpacked.path]
            try tool.run()
            tool.waitUntilExit()
            guard tool.terminationStatus == 0 else { throw UpdateError.packageHasNoApp }
            let app = try AppUpdater.findApp(in: unpacked)
            try AppUpdater.validate(app: app, running: identity)
            return app
        }.value
        // Ghi nốt đơn đất đai đang gõ khi hàng đợi chính còn rảnh, để tới bước thoát không còn gì phải chờ.
        await LandFormDrafts.flush()
        // Người dùng có thể đã bắt đầu quét trong lúc tải gói. Không có `await` nào sau dòng này
        // nên không có bản quét nào chen vào giữa bước kiểm tra và bước thay app.
        guard !AppModel.shared.isBusy else { throw UpdateError.busy }
        phase = .installing("Đang thay app…")
        try AppUpdater.replace(app: current, with: fresh)
        UserDefaults.standard.set(true, forKey: Self.cleanupKey)
        relaunch(current)
    }

    /// AppKit từ chối thoát khi còn sheet đang mở, nên đóng sheet trước.
    /// Script mở lại chờ tiến trình cũ thoát hẳn, nếu không `open` chỉ kích hoạt lại bản cũ; chờ lâu hơn hạn chót của
    /// `quitForRelaunch` để luôn mở được bản mới.
    private func relaunch(_ app: URL) {
        let task = Process()
        task.executableURL = URL(fileURLWithPath: "/bin/sh")
        let script = "for i in $(seq 1 150); do kill -0 \"$1\" 2>/dev/null || break; sleep 0.2; done; /usr/bin/open \"$0\""
        task.arguments = ["-c", script, app.path, String(ProcessInfo.processInfo.processIdentifier)]
        try? task.run()
        isRestarting = true
        sheet = nil
        Self.quitForRelaunch()
    }

    /// Thoát để bản mới mở lên.
    ///
    /// `terminate` đi qua bộ hẹn giờ của run loop, không qua `DispatchQueue.main` hay một `Task`: ở khu Đăng ký (và khi
    /// camera trên bàn, nhận ảnh còn mở) app trả `.terminateLater` rồi chờ một `Task` trên main actor ghi nốt. Gọi
    /// `terminate` từ trong một khối của hàng đợi chính thì hàng đợi ấy bị giữ suốt lúc chờ, `Task` không bao giờ chạy và
    /// app treo tới khi người dùng buộc thoát (mọi lần cập nhật tới 1.0.76; phương án `exit(0)` cũ cũng nằm trên hàng
    /// đợi đó nên không chạy). Hạn chót cuối cùng chạy ngoài luồng chính, vì chính luồng chính có thể là chỗ kẹt; lúc đó
    /// gói đã thay xong và đơn đã ghi ở `install`.
    static func quitForRelaunch(after delay: TimeInterval = 0.5, deadline: TimeInterval = 15) {
        NSApp.perform(#selector(NSApplication.terminate(_:)), with: nil, afterDelay: delay, inModes: [.common])
        DispatchQueue.global(qos: .utility).asyncAfter(deadline: .now() + deadline) { _exit(0) }
    }

    private nonisolated static let cleanupKey = "pendingBackupCleanup"

    /// Bản sao lưu của lần cập nhật trước; xóa khi app mới đã mở được.
    /// Chỉ quét sau một lần cập nhật: đọc thư mục chứa app có thể bật hộp thoại xin quyền của macOS.
    nonisolated static func removeOldBackups() {
        guard UserDefaults.standard.bool(forKey: cleanupKey) else { return }
        UserDefaults.standard.removeObject(forKey: cleanupKey)
        let parent = Bundle.main.bundleURL.deletingLastPathComponent()
        let name = Bundle.main.bundleURL.deletingPathExtension().lastPathComponent
        for item in (try? FileManager.default.contentsOfDirectory(atPath: parent.path)) ?? []
        where item.hasPrefix(".\(name)-old-") && item.hasSuffix(".app") {
            try? FileManager.default.removeItem(at: parent.appendingPathComponent(item))
        }
        // Thư mục tạm các bản trước để lại; bản cũ đã thoát nên không còn lượt nào đang dùng. Thư mục tạm có thể rất
        // đông, nên đọc ngoài luồng chính.
        DispatchQueue.global(qos: .utility).async {
            let temp = FileManager.default.temporaryDirectory
            for item in (try? FileManager.default.contentsOfDirectory(atPath: temp.path)) ?? [] where item.hasPrefix(workspacePrefix) {
                try? FileManager.default.removeItem(at: temp.appendingPathComponent(item))
            }
        }
    }
}

struct UpdateSheet: View {
    @EnvironmentObject private var updater: UpdateManager
    @Environment(\.dismiss) private var dismiss

    private var installing: Bool {
        if case .installing = updater.phase { return true }
        return false
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 14) {
            Label("Cập nhật phần mềm", systemImage: "gear.badge").font(.title2)
            Text("Phiên bản đang dùng: \(updater.versionText)").foregroundStyle(.secondary)
            content
            HStack {
                Button("Chọn gói cập nhật…") { updater.chooseLocalPackage() }.disabled(installing)
                Spacer()
                if case .available = updater.phase {
                    Button("Cập nhật ngay") { updater.installAvailable() }.keyboardShortcut(.defaultAction)
                }
                // Esc đóng hộp như mọi hộp thoại khác của app; đang cài thì không.
                Button("Đóng") { dismiss() }.keyboardShortcut(.cancelAction).disabled(installing)
            }
        }
        .padding(22)
        .frame(width: 440)
        .interactiveDismissDisabled(installing)
    }

    @ViewBuilder private var content: some View {
        switch updater.phase {
        case .checking:
            ProgressView("Đang kiểm tra…")
        case .upToDate:
            Label("Bạn đang dùng bản mới nhất.", systemImage: "checkmark.circle.fill").foregroundStyle(.green)
        case .available(let manifest, _):
            VStack(alignment: .leading, spacing: 6) {
                Text("Bá Nin Quét \(manifest.version) (\(manifest.build))").font(.headline)
                if let notes = manifest.notes { Text(notes).font(.callout) }
            }
        case .installing(let text):
            ProgressView(text)
        case .failed(let text):
            Label(text, systemImage: "exclamationmark.triangle.fill").foregroundStyle(.red)
        case .noFeed:
            Text(UpdateError.noFeed.localizedDescription).foregroundStyle(.secondary)
        }
    }
}

/// Trang Cài đặt trong cửa sổ chính (mục Cài đặt của thanh dưới, ⌘,), như tab Cài đặt của iPhone và Cài đặt hệ thống của Mac:
/// cột mục bên trái có ô biểu tượng màu — Chung (cập nhật phần mềm, thư mục, chủ đề), Tài khoản (Google Drive), Địa bàn của
/// khu Đăng ký đất đai, Đồng bộ (ghép iPhone), Nâng cao (nguồn cập nhật, ứng dụng Google) — nội dung bên phải. Mục đang mở ghi
/// ở `UserDefaults` chuẩn, để ô Địa bàn của đơn hay Đồng bộ với iPhone… mở thẳng tới đúng mục.
struct SettingsView: View {
    @AppStorage(SettingsTab.key) private var tab = SettingsTab.general

    var body: some View {
        // Hai cột thường, không phải `NavigationSplitView`: cây chia cột thứ hai trong cửa sổ (sau khu vừa rời) làm cột mục
        // đè lên thanh tiêu đề như từng gặp ở khu Bản đồ, và trang này không cần nút thu cột.
        HStack(spacing: 0) {
            List(selection: Binding(get: { Optional(tab) }, set: { if let new = $0 { tab = new } })) {
                ForEach(SettingsTab.allCases) { item in
                    Label {
                        Text(item.title)
                    } icon: {
                        Image(systemName: item.symbol)
                            .font(.system(size: 12, weight: .semibold))
                            .foregroundStyle(.white)
                            .frame(width: 22, height: 22)
                            .background(item.tint.gradient, in: RoundedRectangle(cornerRadius: 6, style: .continuous))
                    }
                    .tag(item)
                }
            }
            .listStyle(.sidebar)
            .frame(width: 220)
            Divider()
            ScrollView {
                pane
                    .frame(maxWidth: .infinity)
                    .padding(.top, 8)
                    // Chừa đáy cho thanh dưới: mục cuối cuộn lên được khỏi nó.
                    .padding(.bottom, MainTabBar.stripHeight + 12)
            }
        }
        .navigationTitle(tab.title)
        .overlay(alignment: .bottom) { WindowCenteredTabBar() }
    }

    @ViewBuilder private var pane: some View {
        switch tab {
        case .general: GeneralSettingsView()
        case .account: AccountSettingsView()
        case .locality: LandLocalitySettings()
        case .sync: LandFormSyncSettings()
        case .advanced: AdvancedSettingsView()
        }
    }
}

extension View {
    /// Mục của trang Cài đặt cao vừa nội dung, rộng cố định như Cài đặt hệ thống; trang cuộn chung một lượt, không có ô cuộn
    /// lồng trong ô cuộn.
    func settingsPane() -> some View {
        frame(width: 520).scrollDisabled(true).fixedSize(horizontal: false, vertical: true)
    }
}

/// Tab Chung: Cập nhật phần mềm ở đầu như Cài đặt chung của macOS, rồi thư mục làm việc, rồi chủ đề.
struct GeneralSettingsView: View {
    @EnvironmentObject private var model: AppModel
    @EnvironmentObject private var updater: UpdateManager
    @AppStorage(AppTheme.key) private var theme = AppTheme.built

    var body: some View {
        Form {
            Section {
                // Như dòng Cập nhật phần mềm trong Cài đặt hệ thống: có bản mới thì biểu tượng có chấm đỏ.
                LabeledContent {
                    Button(updater.available == nil ? "Kiểm tra…" : "Cập nhật…") { updater.check() }
                } label: {
                    Label {
                        Text("Cập nhật phần mềm")
                    } icon: {
                        Image(systemName: updater.available == nil ? "gear" : "gear.badge")
                            .symbolRenderingMode(.multicolor)
                    }
                    Text(updater.statusText)
                }
                LabeledContent("Phiên bản", value: updater.versionText)
            }
            Section("Thư mục") {
                LabeledContent("Thư mục xuất lô") {
                    HStack {
                        Text(model.exportFolder.path).lineLimit(1).truncationMode(.middle)
                        Button("Chọn…") {
                            let panel = NSOpenPanel()
                            panel.canChooseDirectories = true
                            panel.canChooseFiles = false
                            panel.canCreateDirectories = true
                            panel.prompt = "Chọn"
                            if panel.runModal() == .OK, let url = panel.url { model.exportFolder = url }
                        }
                        Button { model.showExportFolderInFinder() } label: { Label("Mở trong Finder", systemImage: "folder") }
                            .labelStyle(.iconOnly)
                            .help("Mở thư mục xuất trong Finder")
                    }
                }
                MapFolderSetting()
            }
            Section {
                // Icon trên Dock theo mùa; icon trong Finder là icon lúc dựng, không đổi được khi app đang chạy.
                Picker("Chủ đề", selection: $theme) {
                    ForEach(AppTheme.allCases) { Label($0.title, systemImage: $0.symbol).tag($0) }
                }
                .onChange(of: theme) { _, value in AppTheme.apply(value) }
            } header: {
                Text("Giao diện")
            }
        }
        .formStyle(.grouped)
        .settingsPane()
    }
}

/// Tab Tài khoản: tài khoản Google Drive và thư mục gốc chứa các thư mục ngày.
struct AccountSettingsView: View {
    @EnvironmentObject private var drive: DriveManager
    @ObservedObject private var auto = DriveAutoUploader.shared

    var body: some View {
        Form {
            Section {
                LabeledContent("Tài khoản") {
                    HStack {
                        // Đăng nhập làm ở trình duyệt và có thể chờ vài phút: nói đang chờ gì và cho thôi, vì bấm lại
                        // trong lúc chờ không mở lượt mới.
                        if drive.isSigningIn {
                            ProgressView().controlSize(.small)
                            Text("Đang chờ đăng nhập trong trình duyệt…").foregroundStyle(.secondary).lineLimit(1)
                            Button("Hủy") { drive.cancelSignIn() }
                        } else {
                            Text(drive.account ?? "Chưa đăng nhập").lineLimit(1).truncationMode(.middle)
                            if drive.isSignedIn {
                                Button("Đổi Gmail") { drive.switchAccount() }
                                    .disabled(drive.isUploading)
                                Button("Đăng xuất") { drive.signOut() }
                            } else {
                                Button("Đăng nhập") { drive.signIn() }
                            }
                        }
                    }
                }
                // Thư mục gốc chứa các thư mục ngày, chọn ngay trong app (Drive của tôi, Được chia sẻ, đã dùng, dán link).
                // Thư mục gốc nhớ riêng cho từng Gmail.
                LabeledContent("Thư mục gốc") {
                    HStack {
                        Text(drive.folderName ?? "Chưa chọn").lineLimit(1)
                            .foregroundStyle(drive.folderName == nil ? .secondary : .primary)
                        Button("Chọn…") { choosingFolder = true }
                            .disabled(!drive.isSignedIn || drive.isUploading)
                    }
                }
                // Cách chạy (launchd lúc 18:00, chạy bù khi máy thức, lô nào được gửi): docs/quick-start.vi.md.
                Toggle("Tự tải lên sau 18:00", isOn: Binding(get: { auto.isOn }, set: { auto.setOn($0) }))
                    .disabled(!auto.isOn && (!drive.isSignedIn || drive.folderName == nil))
            } header: {
                Text("Google Drive")
            }
        }
        .formStyle(.grouped)
        .settingsPane()
        .sheet(isPresented: $choosingFolder) {
            DriveFolderBrowser(close: { choosingFolder = false }, closeOnChoose: true)
                .environmentObject(drive)
        }
    }

    @State private var choosingFolder = false
}

/// Tab Nâng cao: những ô hiếm khi đổi — nguồn cập nhật của app, ứng dụng Google (OAuth client) dùng để đăng nhập Drive.
struct AdvancedSettingsView: View {
    @EnvironmentObject private var updater: UpdateManager
    @EnvironmentObject private var drive: DriveManager

    var body: some View {
        Form {
            Section("Cập nhật phần mềm") {
                TextField("Nguồn cập nhật", text: Binding(get: { updater.feedText }, set: { updater.feedText = $0 }),
                          prompt: Text("Đường dẫn tới latest.json"))
            }
            Section {
                TextField("Client ID", text: Binding(get: { drive.clientID }, set: { drive.clientID = $0 }),
                          prompt: Text("….apps.googleusercontent.com"))
                    // Mã dài hơn dòng: cắt giữa, không tràn qua mép khung.
                    .lineLimit(1)
                    .truncationMode(.middle)
                SecureField("Client secret", text: Binding(get: { drive.clientSecret }, set: { drive.clientSecret = $0 }))
            } header: {
                Text("Ứng dụng Google")
            }
        }
        .formStyle(.grouped)
        .settingsPane()
    }
}
