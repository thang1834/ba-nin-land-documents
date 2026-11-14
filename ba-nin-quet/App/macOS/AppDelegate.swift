import AppKit
import SmartDocCore

/// Tách khỏi `SmartDocApp.swift` (nơi có `@main`) để probe dựng được đúng delegate này mà thử đường thoát.
final class AppDelegate: NSObject, NSApplicationDelegate {
    func applicationDidFinishLaunching(_ notification: Notification) {
        UpdateManager.removeOldBackups()
        MainActor.assumeIsolated { UpdateManager.shared.listenForInstallRequests() }
        // Không đăng ký thì AppKit không hỏi responder về ảnh và mục Continuity Camera không bật.
        let accepted = NSImage.imageTypes.map { NSPasteboard.PasteboardType(rawValue: $0) } + ScanImport.pasteboardTypes
        NSApp.registerServicesMenuSendTypes([], returnTypes: accepted)
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.5) { ContinuityMenu.shared.register() }
        // Cổng nhận ảnh căn cước của khu Đăng ký đang mở lần trước thì mở lại với cùng mã QR.
        DispatchQueue.main.async { MainActor.assumeIsolated { LandFormLink.shared.keepAcrossLaunches() } }
        // Cổng đồng bộ đơn với iPhone mở suốt lúc app chạy, ở mọi khu, để iPhone đã ghép tự đồng bộ.
        DispatchQueue.main.async { MainActor.assumeIsolated { LandFormSync.shared.launch() } }
    }

    /// Đường chờ (`.terminateLater`) trả lời từ một `Task` trên main actor, mà việc của main actor chạy qua hàng đợi chính.
    /// Vì vậy đừng gọi `NSApp.terminate` từ bên trong `DispatchQueue.main` hay một `Task` trên main actor: hàng đợi đang bị
    /// giữ, `Task` không bao giờ chạy và app treo. Gọi qua run loop như `UpdateManager.quitForRelaunch`.
    func applicationShouldTerminate(_ sender: NSApplication) -> NSApplication.TerminateReply {
        // Khu Đăng ký: các ô của đơn ghi trễ, chữ vừa gõ có thể chưa vào kho, nên cũng đi đường chờ.
        let needsToFinish = MainActor.assumeIsolated {
            AppModel.shared.desk != nil || AppModel.shared.isReceiving || AppModel.shared.mode == .landForm
        }
        guard needsToFinish else { return confirmUnsavedScans() }
        Task { @MainActor in
            await LandFormDrafts.flush()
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
