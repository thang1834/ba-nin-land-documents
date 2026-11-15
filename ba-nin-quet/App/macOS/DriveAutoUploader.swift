import AppKit
import SmartDocCore
import UserNotifications

/// Tự tải lên Drive sau 18:00 (Cài đặt › Tài khoản › Tự tải lên sau 18:00). Lô nào, lúc nào, thử lại ra sao: `DriveAutoUpload`
/// trong lõi; gửi bằng `DriveManager.runAuto`, cùng đường với nút Tải lên Drive.
///
/// Hai đường gọi:
/// - **App đang mở:** xét mỗi phút và khi máy thức. Người dùng đang thao tác trong app thì chờ họ rời app hay ngừng tay hai
///   phút, để thanh tiến độ không hiện giữa lúc đang gõ.
/// - **App đang tắt:** việc launchd của người dùng (`DriveAutoAgent`) mở app ẩn lúc 18:00 với `--tu-tai-drive`; máy ngủ lúc
///   đó thì launchd chạy khi máy thức. Tải xong mà người dùng chưa mở cửa sổ thì app tự thoát.
///
/// Mốc xong (hay dừng vì phải có người xử lý) thì báo một thông báo của macOS, hay một dòng trong app khi app đang ở trước.
@MainActor
final class DriveAutoUploader: ObservableObject {
    static let shared = DriveAutoUploader()
    /// Đối số launchd truyền khi mở app lúc 18:00.
    static let launchArgument = "--tu-tai-drive"
    private static let onKey = "driveAutoUpload"
    private static let stateKey = "driveAutoState"
    /// Người dùng đang thao tác thì chờ họ ngừng tay chừng này.
    private static let idleBeforeRun: TimeInterval = 120
    /// Mở để tự tải mà mãi chưa xong (mạng hỏng): thôi sau chừng này, mốc sau thử lại.
    private static let launchedRunLimit: TimeInterval = 3 * 60 * 60

    @Published private(set) var isOn = UserDefaults.standard.bool(forKey: onKey)
    private(set) var isRunning = false
    private var launchedForAuto = false
    private let launchedAt = Date()
    private var timer: Timer?
    private var wake: NSObjectProtocol?

    private var state: DriveAutoUpload.State {
        get { DriveAutoUpload.State(data: UserDefaults.standard.data(forKey: Self.stateKey)) ?? .enabled(at: Date()) }
        set { UserDefaults.standard.set(newValue.data, forKey: Self.stateKey) }
    }

    /// Gọi một lần lúc app mở (`AppDelegate`).
    func start(launchedForAuto: Bool) {
        self.launchedForAuto = launchedForAuto
        // Việc launchd trỏ đúng bản app đang chạy (app thay chỗ khi cập nhật vẫn cùng đường dẫn).
        DriveAutoAgent.sync(on: isOn)
        let timer = Timer(timeInterval: 60, repeats: true) { _ in Task { @MainActor in DriveAutoUploader.shared.check() } }
        timer.tolerance = 15
        RunLoop.main.add(timer, forMode: .common)
        self.timer = timer
        wake = NSWorkspace.shared.notificationCenter.addObserver(forName: NSWorkspace.didWakeNotification, object: nil,
                                                                 queue: .main) { _ in
            Task { @MainActor in DriveAutoUploader.shared.check() }
        }
        // Danh sách lô đọc xong thì xét ngay, không chờ hết phút đầu.
        Task {
            for _ in 0..<30 where !AppModel.shared.listsLoaded { try? await Task.sleep(for: .milliseconds(500)) }
            check()
        }
    }

    func setOn(_ on: Bool) {
        guard on != isOn else { return }
        isOn = on
        UserDefaults.standard.set(on, forKey: Self.onKey)
        if on {
            state = .enabled(at: Date())
            UNUserNotificationCenter.current().requestAuthorization(options: [.alert, .sound]) { _, _ in }
        }
        DriveAutoAgent.sync(on: on)
        if on { check() }
    }

    /// Tới mốc thì chạy một lượt. Gọi mỗi phút, khi máy thức và lúc app mở.
    func check(now: Date = Date()) {
        guard !isRunning else { return }
        guard isOn, let slot = state.due(at: now) else {
            quitIfLaunchedForAuto()
            return
        }
        let model = AppModel.shared
        guard model.listsLoaded else { return }
        guard !NSApp.isActive || now.timeIntervalSince(model.lastInteraction) >= Self.idleBeforeRun else { return }
        isRunning = true
        Task {
            defer {
                isRunning = false
                quitIfLaunchedForAuto()
            }
            let lots = DriveAutoUpload.lots(model.batches, for: slot, state: state)
            // Đang bận (đang tải tay, đang hỏi, đang xuất): phút sau xét lại.
            guard let run = await DriveManager.shared.runAuto(lots) else { return }
            var next = state
            next.record(run, slot: slot, at: Date(), present: Set(model.batches.map(\.id)))
            state = next
            if run.finishesSlot, let line = run.summary { announce(line, isProblem: run.results.contains { $0.outcome.isProblem }
                                                                          || (run.stop.map { $0 != .cancelled } ?? false)) }
        }
    }

    private func announce(_ line: String, isProblem: Bool) {
        if NSApp.isActive {
            AppModel.shared.say(line, tone: isProblem ? .info : .done)
            return
        }
        let content = UNMutableNotificationContent()
        content.title = "Tải lên Drive"
        content.body = line
        let request = UNNotificationRequest(identifier: "drive-auto", content: content, trigger: nil)
        UNUserNotificationCenter.current().add(request)
    }

    /// Mở ẩn để tự tải (launchd): xong mốc mà người dùng chưa mở cửa sổ thì thoát, như chưa từng mở.
    private func quitIfLaunchedForAuto() {
        guard launchedForAuto, !isRunning, NSApp.isHidden else { return }
        let model = AppModel.shared
        // Người dùng đã bấm vào app, hay còn việc mà thoát sẽ hỏi lại (bản quét chưa lưu, iPhone đang gửi): để app mở.
        guard model.lastInteraction <= launchedAt.addingTimeInterval(5), model.failedScans.isEmpty,
              model.phoneLink?.board.lanes.isEmpty ?? true, !model.isExporting, !DriveManager.shared.isUploading else { return }
        // Công tắc đã tắt (việc launchd cũ chưa kịp gỡ) cũng là xong.
        let finished = !isOn || state.due(at: Date()) == nil
        guard finished || Date().timeIntervalSince(launchedAt) > Self.launchedRunLimit else { return }
        launchedForAuto = false
        // Qua run loop, không gọi thẳng trong Task của main actor (xem `AppDelegate.applicationShouldTerminate`).
        NSApp.perform(#selector(NSApplication.terminate(_:)), with: nil, afterDelay: 1, inModes: [.common])
    }
}

private extension DriveAutoUpload.Outcome {
    var isProblem: Bool {
        if case .done = self { return false }
        return true
    }
}

/// Việc launchd của người dùng mở app lúc 18:00 khi app đang tắt (app đang mở thì đồng hồ trong app lo). File
/// `~/Library/LaunchAgents/<mã gói>.drive-auto.plist`, bật / tắt theo công tắc. Máy ngủ lúc 18:00 thì launchd chạy khi máy
/// thức. App đang chạy thì không mở thêm, không đưa app lên trước.
enum DriveAutoAgent {
    static var label: String { (Bundle.main.bundleIdentifier ?? "com.stephhoang.smartdocscanner") + ".drive-auto" }

    static var plistURL: URL {
        FileManager.default.homeDirectoryForCurrentUser
            .appendingPathComponent("Library/LaunchAgents/\(label).plist")
    }

    /// `$1` là đường dẫn app. Đang chạy (cả tiến trình đọc seri của nó) thì thôi; không thì mở ẩn, không lên trước.
    static let script = #"pgrep -f "$1/Contents/MacOS/" >/dev/null || exec /usr/bin/open -g -j -a "$1" --args "#
        + DriveAutoUploader.launchArgument

    static func plist(appPath: String) -> [String: Any] {
        [
            "Label": label,
            "ProgramArguments": ["/bin/sh", "-c", script, "sh", appPath],
            "StartCalendarInterval": ["Hour": DriveAutoUpload.hour, "Minute": 0],
        ]
    }

    /// Bản chạy thử (`SMARTDOC_ROOT`) không đụng launchd của máy.
    static func sync(on: Bool) {
        guard ProcessInfo.processInfo.environment["SMARTDOC_ROOT"] == nil else { return }
        let appPath = Bundle.main.bundlePath
        Task.detached(priority: .utility) { on ? install(appPath: appPath) : remove() }
    }

    private static func install(appPath: String) {
        guard let data = try? PropertyListSerialization.data(fromPropertyList: plist(appPath: appPath), format: .xml, options: 0)
        else { return }
        let url = plistURL
        let same = (try? Data(contentsOf: url)) == data
        if same, launchctl(["print", "\(domain)/\(label)"]) == 0 { return }
        try? FileManager.default.createDirectory(at: url.deletingLastPathComponent(), withIntermediateDirectories: true)
        guard (try? data.write(to: url, options: .atomic)) != nil else { return }
        _ = launchctl(["bootout", "\(domain)/\(label)"])
        _ = launchctl(["bootstrap", domain, url.path])
    }

    private static func remove() {
        _ = launchctl(["bootout", "\(domain)/\(label)"])
        try? FileManager.default.removeItem(at: plistURL)
    }

    private static var domain: String { "gui/\(getuid())" }

    @discardableResult
    private static func launchctl(_ arguments: [String]) -> Int32 {
        let process = Process()
        process.executableURL = URL(fileURLWithPath: "/bin/launchctl")
        process.arguments = arguments
        process.standardOutput = FileHandle.nullDevice
        process.standardError = FileHandle.nullDevice
        do { try process.run() } catch { return -1 }
        process.waitUntilExit()
        return process.terminationStatus
    }
}
