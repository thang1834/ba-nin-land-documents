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
        Window("Bá Nin Quét", id: "main") {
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
                FindCommands()
            }
            // Menu Xem: đổi khu (như thanh dưới), Làm mới, rồi Ẩn / Hiện thanh bên (⌃⌘S) của hệ thống.
            CommandGroup(before: .sidebar) { WorkModeCommands() }
            SidebarCommands()
            // App không có sách trợ giúp: bỏ mục Trợ giúp chỉ mở hộp "Không có trợ giúp"; cách dùng ở docs/.
            CommandGroup(replacing: .help) {}
            // Sửa đơn, Lưu đơn (⌘S) của khu Đăng ký đất đai; giữ nguyên mục Đóng cửa sổ của nhóm này.
            CommandGroup(after: .saveItem) { LandFormEditCommands() }
            CommandGroup(replacing: .printItem) { PrintCommands() }
            CommandMenu("Trang") { PageCommandMenu() }
            CommandGroup(after: .appInfo) {
                Button(updater.available == nil ? "Cập nhật phần mềm…" : "Cập nhật phần mềm… (có bản mới)") { updater.check() }
            }
            // Cài đặt là một trang của cửa sổ chính như tab Cài đặt của iPhone, không còn cửa sổ riêng. Ngay dưới: Đồng bộ với
            // iPhone mở thẳng mục Đồng bộ, chỗ có mã QR ghép iPhone.
            CommandGroup(replacing: .appSettings) {
                Button("Cài đặt…") { AppModel.shared.openSettingsPage() }
                    .keyboardShortcut(",")
                LandFormSyncCommand()
            }
        }
    }
}
