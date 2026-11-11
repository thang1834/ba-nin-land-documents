import SmartDocCore
import SwiftUI

/// Cùng một file chạy được hai kiểu: app như thường lệ, hoặc tiến trình phụ chỉ đọc số seri của một bìa rồi thoát.
/// Tiến trình phụ thoát trước khi SwiftUI khởi động, nên không có cửa sổ, không có biểu tượng trên Dock.
@main
enum Launcher {
    @MainActor static func main() {
        SerialHelper.runIfRequested()
        if let executable = Bundle.main.executableURL {
            // Tiến trình phụ có bộ nhớ đệm mô hình riêng cạnh dữ liệu app: hỏng thì xóa được và biên dịch lại, điều
            // không làm được với đệm mà app đang dùng. (Nó vẫn bị macOS dọn khi ổ đĩa đầy như mọi đệm khác.)
            let home = AppModel.supportRoot.appendingPathComponent("OCRHelper")
            SerialRescue.run = { file, rotation in
                SerialHelper.readWithPrivateCache(executable: executable, file: file, rotation: rotation, home: home)
            }
        }
        SmartDocApp.main()
    }
}

struct SmartDocApp: App {
    @NSApplicationDelegateAdaptor(AppDelegate.self) private var delegate
    @StateObject private var model = AppModel.shared
    @StateObject private var updater = UpdateManager.shared
    @StateObject private var drive = DriveManager.shared

    var body: some Scene {
        Window("SmartDoc Scanner", id: "main") {
            ContentView()
                .environmentObject(model)
                .environmentObject(updater)
                .environmentObject(drive)
                .frame(minWidth: 1180, minHeight: 620)
        }
        .defaultSize(width: 1280, height: 780)
        .commands {
            CommandGroup(replacing: .newItem) {
                LotCommands()
                Divider()
                NewCaseFileCommands()
                Divider()
                // Bản xuất là thứ đem nộp, mà trong app chỉ thấy đường dẫn của nó ở Cài đặt.
                Button("Mở thư mục xuất") { model.showExportFolderInFinder() }
                Divider()
                WorkModeCommands()
            }
            CommandGroup(replacing: .printItem) { PrintCommands() }
            CommandMenu("Trang") { PageCommandMenu() }
            CommandGroup(after: .appInfo) {
                Button("Cập nhật app…") { updater.check() }
            }
        }

        // Camera trên bàn nằm ngay trong cột chi tiết của cửa sổ chính, không còn cửa sổ riêng.
        Settings {
            SettingsView()
                .environmentObject(model)
                .environmentObject(updater)
                .environmentObject(drive)
        }
    }
}

final class AppDelegate: NSObject, NSApplicationDelegate {
    func applicationDidFinishLaunching(_ notification: Notification) {
        UpdateManager.removeOldBackups()
        // Không đăng ký thì AppKit không hỏi responder về ảnh và mục Continuity Camera không bật.
        let accepted = NSImage.imageTypes.map { NSPasteboard.PasteboardType(rawValue: $0) } + ScanImport.pasteboardTypes
        NSApp.registerServicesMenuSendTypes([], returnTypes: accepted)
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.5) { ContinuityMenu.shared.register() }
    }

    func applicationShouldTerminate(_ sender: NSApplication) -> NSApplication.TerminateReply {
        // Khu Đăng ký: các ô của đơn ghi trễ, chữ vừa gõ có thể chưa vào kho, nên cũng đi đường chờ.
        let needsToFinish = MainActor.assumeIsolated {
            AppModel.shared.desk != nil || AppModel.shared.isReceiving || AppModel.shared.mode == .landForm
        }
        guard needsToFinish else { return confirmUnsavedScans() }
        Task { @MainActor in
            // TODO(editor): await LandFormDrafts.flush()
            await AppModel.shared.closeDesk()
            await AppModel.shared.finishReceiving()
            sender.reply(toApplicationShouldTerminate: confirmUnsavedScans() == .terminateNow)
        }
        return .terminateLater
    }

    /// Bản quét chưa lưu chỉ nằm trong bộ nhớ, và các iPhone đang gửi qua mã QR mất kết nối khi app thoát (đóng cửa sổ
    /// cũng là thoát), nên hỏi trước. App tự khởi động lại để cập nhật thì không hỏi về iPhone: người dùng đã chọn cập nhật.
    private func confirmUnsavedScans() -> NSApplication.TerminateReply {
        let (waiting, phones) = MainActor.assumeIsolated {
            let model = AppModel.shared
            return (model.failedScans.count, model.updateInProgress ? 0 : model.phoneLink?.board.lanes.count ?? 0)
        }
        guard waiting > 0 || phones > 0 else { return .terminateNow }
        let alert = NSAlert()
        alert.messageText = waiting > 0 ? "Còn \(waiting) bản quét chưa lưu" : "Đang nhận ảnh từ \(phones) iPhone"
        var lines: [String] = []
        if waiting > 0 { lines.append("Thoát bây giờ sẽ mất các bản quét này.") }
        if phones > 0 { lines.append("\(phones) iPhone đang gửi qua mã QR sẽ mất kết nối. Trang đã lưu vẫn giữ nguyên.") }
        alert.informativeText = lines.joined(separator: " ")
        alert.addButton(withTitle: "Ở lại")
        alert.addButton(withTitle: "Vẫn thoát")
        return alert.runModal() == .alertSecondButtonReturn ? .terminateNow : .terminateCancel
    }

    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool { true }

    /// Mở bằng app từ Finder hoặc lệnh `open`: PDF/ảnh là bản quét, ZIP/thư mục là lô cần kiểm tra.
    func application(_ application: NSApplication, open urls: [URL]) {
        Task { @MainActor in AppModel.shared.open(urls) }
    }
}
