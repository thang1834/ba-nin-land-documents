import SmartDocCore
import SwiftUI

@main
struct SmartDocApp: App {
    @NSApplicationDelegateAdaptor(AppDelegate.self) private var delegate
    @StateObject private var model = AppModel.shared
    @StateObject private var updater = UpdateManager.shared

    var body: some Scene {
        Window("SmartDoc Scanner", id: "main") {
            ContentView()
                .environmentObject(model)
                .environmentObject(updater)
                .frame(minWidth: 1040, minHeight: 620)
        }
        .defaultSize(width: 1280, height: 780)
        .commands {
            CommandGroup(replacing: .newItem) {
                Button("Lô mới") { model.newBatch() }
                    .keyboardShortcut("n")
                Button("Mở ZIP hoặc thư mục…") { model.showOpenPanel() }
                    .keyboardShortcut("o")
                Button("Thêm file quét…") { model.showAddScanPanel() }
            }
            CommandGroup(after: .appInfo) {
                Button("Cập nhật app…") { updater.check() }
            }
        }

        Settings {
            SettingsView()
                .environmentObject(model)
                .environmentObject(updater)
        }
    }
}

final class AppDelegate: NSObject, NSApplicationDelegate, NSServicesMenuRequestor {
    /// Cuối chuỗi responder: nhận scan cả khi người dùng chọn từ menu Tệp, không qua nút quét.
    @objc func validRequestor(forSendType sendType: NSPasteboard.PasteboardType?,
                              returnType: NSPasteboard.PasteboardType?) -> Any? {
        guard let returnType, ScanImport.pasteboardTypes.contains(returnType) || NSImage.imageTypes.contains(returnType.rawValue) else { return nil }
        return self
    }

    func readSelection(from pasteboard: NSPasteboard) -> Bool {
        MainActor.assumeIsolated { AppModel.shared.receive(pasteboard: pasteboard) }
    }

    func applicationDidFinishLaunching(_ notification: Notification) {
        UpdateManager.removeOldBackups()
        ContinuityMenu.keepInstalled()
    }

    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool { true }

    /// Mở bằng app từ Finder hoặc lệnh `open`: PDF/ảnh là bản quét, ZIP/thư mục là lô cần kiểm tra.
    func application(_ application: NSApplication, open urls: [URL]) {
        Task { @MainActor in AppModel.shared.open(urls) }
    }
}
