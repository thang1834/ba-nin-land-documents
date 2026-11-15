import BackgroundTasks
import Foundation

/// Đồng bộ với Mac đã ghép khi app ở nền: hồ sơ chụp ngoài hiện trường, đơn sửa rồi rời app, tự sang Mac khi iPhone về cùng
/// Wi-Fi, không phải mở app. Hai việc nền của iOS, cùng một lượt đồng bộ như lúc app mở (`PhoneSync.backgroundTurn`):
/// - làm mới (`BGAppRefreshTask`): iOS tự chọn lúc chạy theo thói quen dùng máy, sớm nhất 15 phút sau khi xin, mỗi lần
///   khoảng 30 giây;
/// - lúc cắm sạc (`BGProcessingTask`, cần mạng và nguồn): được chạy lâu hơn, đủ cho lô nhiều ảnh.
/// Xin lại sau mỗi lượt và mỗi lần app xuống nền; chưa ghép Mac thì bỏ lượt đã xin. Lượt nền im lặng: không thẻ Dynamic
/// Island, không báo; không thấy Mac là chuyện thường. iOS báo hết giờ thì hủy lượt (kho không ghi dở: gộp từng lô, lô
/// đổi giữa chừng thì từ chối) và báo xong ngay. Máy ảo không chạy việc nền.
enum PhoneSyncBackground {
    static let refreshID = "com.stephhoang.smartdoc.phone.sync"
    static let chargingID = "com.stephhoang.smartdoc.phone.sync-charging"
    static let interval: TimeInterval = 15 * 60

    /// Gọi trong `SmartDocPhoneApp.init`.
    static func register() {
        for id in [refreshID, chargingID] {
            BGTaskScheduler.shared.register(forTaskWithIdentifier: id, using: nil) { task in run(task) }
        }
    }

    /// Xin lượt nền kế tiếp (thay lượt đã xin). Chưa ghép Mac thì bỏ các lượt đã xin.
    @MainActor
    static func schedule() {
        guard PhoneSync.shared.peer != nil else {
            BGTaskScheduler.shared.cancel(taskRequestWithIdentifier: refreshID)
            BGTaskScheduler.shared.cancel(taskRequestWithIdentifier: chargingID)
            return
        }
        let refresh = BGAppRefreshTaskRequest(identifier: refreshID)
        refresh.earliestBeginDate = Date(timeIntervalSinceNow: interval)
        let charging = BGProcessingTaskRequest(identifier: chargingID)
        charging.requiresNetworkConnectivity = true
        charging.requiresExternalPower = true
        charging.earliestBeginDate = Date(timeIntervalSinceNow: interval)
        // Máy ảo, hay người dùng tắt Làm mới ứng dụng trong nền: iOS từ chối, thôi.
        try? BGTaskScheduler.shared.submit(refresh)
        try? BGTaskScheduler.shared.submit(charging)
    }

    private static func run(_ task: BGTask) {
        let end = TaskEnd(task)
        let work = Task { @MainActor in
            schedule()
            let ok = await PhoneSync.shared.backgroundTurn()
            end.finish(ok)
        }
        task.expirationHandler = {
            work.cancel()
            end.finish(false)
        }
    }

    /// Báo iOS xong việc nền đúng một lần, dù lượt xong trước hay iOS báo hết giờ trước.
    private final class TaskEnd: @unchecked Sendable {
        private let lock = NSLock()
        private var task: BGTask?

        init(_ task: BGTask) { self.task = task }

        func finish(_ success: Bool) {
            lock.lock()
            let task = self.task
            self.task = nil
            lock.unlock()
            task?.setTaskCompleted(success: success)
        }
    }
}
