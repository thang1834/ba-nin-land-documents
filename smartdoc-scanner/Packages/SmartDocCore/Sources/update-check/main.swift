import Foundation
import SmartDocCore

// Chạy đúng phần xác thực mà nút Cập nhật dùng, trên app thật.
// Dùng: update-check <app đang chạy> <app ứng viên>
//       update-check <app đang chạy> --install <gói.zip> <sha256>
guard CommandLine.arguments.count >= 3 else {
    print("Dùng: update-check <app đang chạy> <app ứng viên>")
    exit(2)
}
let running = URL(fileURLWithPath: CommandLine.arguments[1])
guard let bundle = Bundle(url: running), let id = bundle.bundleIdentifier else {
    print("Không đọc được app đang chạy")
    exit(2)
}
let identity = AppIdentity(bundleID: id,
                           version: bundle.object(forInfoDictionaryKey: "CFBundleShortVersionString") as? String ?? "0",
                           build: Int(bundle.object(forInfoDictionaryKey: "CFBundleVersion") as? String ?? "") ?? 0,
                           teamID: (try? AppUpdater.teamID(of: running)) ?? nil)
do {
    if CommandLine.arguments[2] == "--install" {
        let package = URL(fileURLWithPath: CommandLine.arguments[3])
        try AppUpdater.verifyChecksum(of: package, expected: CommandLine.arguments[4])
        let work = FileManager.default.temporaryDirectory.appendingPathComponent("update-check-\(UUID().uuidString)")
        defer { try? FileManager.default.removeItem(at: work) }
        let tool = Process()
        tool.executableURL = URL(fileURLWithPath: "/usr/bin/ditto")
        tool.arguments = ["-x", "-k", package.path, work.path]
        try tool.run()
        tool.waitUntilExit()
        let fresh = try AppUpdater.findApp(in: work)
        try AppUpdater.validate(app: fresh, running: identity)
        let backup = try AppUpdater.replace(app: running, with: fresh)
        print("ĐÃ THAY, bản sao lưu:", backup.lastPathComponent)
    } else {
        try AppUpdater.validate(app: URL(fileURLWithPath: CommandLine.arguments[2]), running: identity)
        print("NHẬN")
    }
} catch {
    print("TỪ CHỐI:", error.localizedDescription)
    exit(1)
}
