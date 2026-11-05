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

final class AppDelegate: NSObject, NSApplicationDelegate {
    func applicationDidFinishLaunching(_ notification: Notification) {
        UpdateManager.removeOldBackups()
        // Không đăng ký thì AppKit không hỏi responder về ảnh và mục Continuity Camera không bật.
        let accepted = NSImage.imageTypes.map { NSPasteboard.PasteboardType(rawValue: $0) } + ScanImport.pasteboardTypes
        NSApp.registerServicesMenuSendTypes([], returnTypes: accepted)
        DispatchQueue.main.asyncAfter(deadline: .now() + 1) { ContinuityMenu.install() }
    }

    func applicationDidBecomeActive(_ notification: Notification) { ContinuityMenu.install() }

    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool { true }

    /// Mở bằng app từ Finder hoặc lệnh `open`: PDF/ảnh là bản quét, ZIP/thư mục là lô cần kiểm tra.
    func application(_ application: NSApplication, open urls: [URL]) {
        Task { @MainActor in AppModel.shared.open(urls) }
    }
}
