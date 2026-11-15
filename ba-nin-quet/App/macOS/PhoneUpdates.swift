import Foundation
import SmartDocCore

/// Bản app iPhone Mac này giữ cho các iPhone đã ghép tự cập nhật (Cài đặt › Cập nhật phần mềm trên iPhone).
///
/// `scripts/update-all.sh` dựng bản iPhone vào kho cài iPhone của máy này (`~/Library/Application Support/
/// SmartDocPhoneInstall`, chung với `scripts/iphone-install.sh`) và ghi `published.json`, không cài lên máy nào. iPhone hỏi
/// qua đồng bộ (`GET /sync/app-update`); người dùng bấm Cập nhật ngay thì iPhone nhờ Mac (`POST /sync/app-update`) và Mac
/// chạy `iphone-install.sh --install <UDID>` ở nền: dựng cho đúng máy ấy rồi cài qua cáp hay Wi‑Fi như lần cài đầu. App
/// iPhone bị đóng khi cài xong; Mac báo bằng thông báo của macOS.
@MainActor
enum PhoneUpdates {
    static let state = FileManager.default.homeDirectoryForCurrentUser
        .appendingPathComponent("Library/Application Support/SmartDocPhoneInstall")

    private struct Published: Decodable {
        let version: String
        let build: Int
        let notes: String?
    }

    /// Bản iPhone mới nhất đã gửi tới Mac này; nil khi chưa gửi bản nào (hay bản ghi hỏng).
    static func latest() -> FormSyncAppUpdate? {
        guard let data = try? Data(contentsOf: state.appendingPathComponent("published.json")),
              let published = try? JSONDecoder().decode(Published.self, from: data),
              !published.version.isEmpty, published.build > 0 else { return nil }
        return FormSyncAppUpdate(version: published.version, build: published.build, notes: published.notes)
    }

    /// Lượt cài đang chạy theo từng máy: iPhone bấm lại trong lúc Mac đang cài thì không mở lượt thứ hai.
    private static var running: [String: Process] = [:]

    /// Nhận việc cài cho một iPhone. Nil là đã nhận (cài ở nền); còn không là câu báo cho iPhone.
    static func install(_ request: FormSyncInstallRequest) -> String? {
        guard FormSyncInstallRequest.isDeviceID(request.device) else { return "Mã máy không hợp lệ." }
        let script = state.appendingPathComponent("bin/iphone-install.sh")
        guard FileManager.default.fileExists(atPath: script.path), latest() != nil else {
            return "Mac chưa có bản iPhone để cài. Trên Mac chạy scripts/update-all.sh."
        }
        if let task = running[request.device], task.isRunning { return nil }
        let task = Process()
        task.executableURL = URL(fileURLWithPath: "/bin/bash")
        task.arguments = [script.path, "--install", request.device]
        // Nhật ký chi tiết script tự ghi ở install.log; đây chỉ giữ phần in ra màn hình của lượt gần nhất.
        let output = state.appendingPathComponent("request.log")
        FileManager.default.createFile(atPath: output.path, contents: nil)
        if let handle = try? FileHandle(forWritingTo: output) {
            task.standardOutput = handle
            task.standardError = handle
        }
        task.terminationHandler = { _ in
            Task { @MainActor in running[request.device] = nil }
        }
        do {
            try task.run()
        } catch {
            return "Mac không chạy được lệnh cài: \(error.localizedDescription)"
        }
        running[request.device] = task
        return nil
    }
}
