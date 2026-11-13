import AppKit
import OSLog
@testable import ReviewedAppModel
@testable import SmartDocCore

/// Thoát để cập nhật khi đang ở khu Đăng ký đất đai, với đúng `AppDelegate` của app: delegate trả `.terminateLater` rồi
/// chờ một `Task` trên main actor ghi nốt đơn. Tới 1.0.76 lệnh thoát chạy trong một khối `DispatchQueue.main`, `Task` ấy
/// không bao giờ chạy và app treo tới khi người dùng buộc thoát (nhật ký: `applicationShouldTerminate: NSTerminateLater`
/// rồi im lặng). Probe gọi `UpdateManager.quitForRelaunch` từ trong một `Task` trên main actor, đúng chỗ `install` gọi.
///
/// Chạy riêng một tiến trình (`.build/debug/AppUpdateQuitProbe`), không có cửa sổ. Đạt: dòng `PASS` và mã thoát 0.
/// Hạn của probe là 8 s, ngắn hơn hạn chót 15 s của app, để đường thoát cưỡng bức không che lỗi. Đường chờ được xác nhận
/// bằng chính dòng nhật ký AppKit ghi khi delegate trả `.terminateLater`.
@main @MainActor struct AppUpdateQuitProbe {
    static func main() {
        setvbuf(stdout, nil, _IONBF, 0)
        let root = FileManager.default.temporaryDirectory.appendingPathComponent("CodexDeskApp-quit-" + UUID().uuidString)
        try? FileManager.default.createDirectory(at: root, withIntermediateDirectories: true)
        setenv("SMARTDOC_ROOT", root.path, 1)
        UserDefaults.standard.setVolatileDomain(["exportFolder": root.appendingPathComponent("Export").path],
                                                forName: UserDefaults.argumentDomain)
        let app = NSApplication.shared
        app.setActivationPolicy(.prohibited)
        let delegate = AppDelegate()
        app.delegate = delegate
        let started = Date()
        // Hạn 8 s chỉ tính tới lúc app bắt đầu thoát: đọc nhật ký (hỏi `logd`) có lần mất vài giây.
        let quitting = OSAllocatedUnfairLock(initialState: false)
        NotificationCenter.default.addObserver(forName: NSApplication.willTerminateNotification, object: nil, queue: nil) { _ in
            quitting.withLock { $0 = true }
            let seconds = Date().timeIntervalSince(started)
            try? FileManager.default.removeItem(at: root)
            guard waited(since: started) else {
                print("FAIL quit without the land form area asking to finish first (probe tested nothing)")
                exit(1)
            }
            print(String(format: "PASS quit for the update in %.1f s after the land form area asked to finish first", seconds))
        }
        let limit = Double(ProcessInfo.processInfo.environment["PROBE_LIMIT"] ?? "") ?? 8
        DispatchQueue.global().asyncAfter(deadline: .now() + limit) {
            guard !quitting.withLock({ $0 }) else { return }
            print("FAIL still running \(Int(limit)) s after the update asked the app to quit")
            try? FileManager.default.removeItem(at: root)
            _exit(1)
        }
        Task { @MainActor in
            AppModel.shared.mode = .landForm
            UpdateManager.quitForRelaunch()
        }
        app.run()
    }

    /// AppKit ghi `applicationShouldTerminate: NSTerminateLater` khi delegate chọn đường chờ.
    nonisolated static func waited(since start: Date) -> Bool {
        guard let store = try? OSLogStore(scope: .currentProcessIdentifier),
              let entries = try? store.getEntries(at: store.position(date: start)) else { return false }
        return entries.contains { ($0 as? OSLogEntryLog)?.composedMessage.contains("applicationShouldTerminate: NSTerminateLater") == true }
    }
}
