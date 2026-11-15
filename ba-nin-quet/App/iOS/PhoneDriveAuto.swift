import BackgroundTasks
import SmartDocCore
import SwiftUI
import UIKit
import UserNotifications

/// Tự tải lên Drive sau 18:00 trên iPhone (Cài đặt › Google Drive › Tự tải lên sau 18:00). Lô nào, lúc nào, thử lại ra sao:
/// `DriveAutoUpload` trong lõi; gửi bằng `PhoneDrive.runAuto`, cùng đường với nút tải lên.
///
/// iOS không cho hẹn đúng giờ, nên có hai đường:
/// - **Lượt nền** (`BGProcessingTask`, cần mạng): xin chạy không sớm hơn 18:00; iOS chọn lúc, thường khi máy rảnh hay đang
///   sạc. App bị vuốt tắt, tắt Làm mới ứng dụng trong nền hay Chế độ nguồn điện thấp thì iOS không gọi.
/// - **Chạy bù khi mở app:** mở app sau 18:00 mà mốc chưa chạy thì chạy luôn, có thanh tiến độ và Dynamic Island.
///
/// Mốc xong (hay dừng vì phải có người xử lý) thì báo một thông báo, hay dòng báo trong app khi app đang mở.
@MainActor
final class PhoneDriveAuto: ObservableObject {
    static let shared = PhoneDriveAuto()
    /// Phải khớp `BGTaskSchedulerPermittedIdentifiers` trong `Config/PhoneInfo.plist`.
    nonisolated static let taskID = "com.stephhoang.smartdoc.phone.drive-auto"
    private static let onKey = "driveAutoUpload"
    private static let stateKey = "driveAutoState"

    @Published private(set) var isOn = UserDefaults.standard.bool(forKey: onKey)
    private var running = false

    private var state: DriveAutoUpload.State {
        get { DriveAutoUpload.State(data: UserDefaults.standard.data(forKey: Self.stateKey)) ?? .enabled(at: Date()) }
        set { UserDefaults.standard.set(newValue.data, forKey: Self.stateKey) }
    }

    /// Gọi trong `SmartDocPhoneApp.init`: iOS đòi đăng ký trước khi app mở xong.
    nonisolated static func register() {
        BGTaskScheduler.shared.register(forTaskWithIdentifier: taskID, using: .main) { task in
            MainActor.assumeIsolated { PhoneDriveAuto.shared.runInBackground(task) }
        }
    }

    func setOn(_ on: Bool) {
        guard on != isOn else { return }
        isOn = on
        UserDefaults.standard.set(on, forKey: Self.onKey)
        guard on else {
            BGTaskScheduler.shared.cancel(taskRequestWithIdentifier: Self.taskID)
            return
        }
        state = .enabled(at: Date())
        KeychainVault().allowAfterFirstUnlock()
        UNUserNotificationCenter.current().requestAuthorization(options: [.alert, .sound]) { _, _ in }
        schedule()
        check()
    }

    /// App ra trước thì chạy bù mốc đã qua; xuống nền thì hẹn lượt nền.
    func scene(_ phase: ScenePhase) {
        guard isOn else { return }
        switch phase {
        case .active:
            // Phiên lưu từ bản trước chỉ đọc được khi máy mở khóa.
            KeychainVault().allowAfterFirstUnlock()
            check()
        case .background:
            schedule()
        default:
            break
        }
    }

    /// Hẹn lượt nền: mốc đang chờ (lỗi tạm, máy khóa) thì thử lại sau 15 phút, không thì không sớm hơn 18:00 tới.
    func schedule(now: Date = Date()) {
        guard isOn else { return }
        let request = BGProcessingTaskRequest(identifier: Self.taskID)
        request.earliestBeginDate = state.due(at: now) != nil
            ? now.addingTimeInterval(DriveAutoUpload.retryInterval) : DriveAutoUpload.nextSlot(after: now)
        request.requiresNetworkConnectivity = true
        request.requiresExternalPower = false
        try? BGTaskScheduler.shared.submit(request)
    }

    /// App đang mở: tới mốc thì chạy. Đang chụp thì để sau.
    func check(now: Date = Date()) {
        guard isOn, !running, state.due(at: now) != nil else { return }
        guard UIApplication.shared.applicationState == .active, PhoneModel.shared.desk == nil else { return }
        Task { await perform(now: now) }
    }

    private func runInBackground(_ task: BGTask) {
        task.expirationHandler = { Task { @MainActor in PhoneDrive.shared.expireAuto() } }
        Task {
            let finished = await perform(now: Date())
            schedule()
            task.setTaskCompleted(success: finished)
        }
    }

    /// Một lượt. True khi không còn gì phải thử lại cho mốc đang chờ.
    @discardableResult
    private func perform(now: Date) async -> Bool {
        guard isOn, !running, let slot = state.due(at: now) else { return true }
        running = true
        defer { running = false }
        let phone = PhoneModel.shared
        if !phone.loaded { await phone.reload() }
        let lots = DriveAutoUpload.lots(phone.batches, for: slot, state: state)
        guard let run = await PhoneDrive.shared.runAuto(lots) else { return false }
        var next = state
        next.record(run, slot: slot, at: Date(), present: Set(phone.batches.map(\.id)))
        state = next
        if run.finishesSlot, let line = run.summary {
            let clean = run.stop == nil && run.results.allSatisfy { if case .done = $0.outcome { true } else { false } }
            announce(line, clean: clean)
        }
        return run.finishesSlot
    }

    private func announce(_ line: String, clean: Bool) {
        if UIApplication.shared.applicationState == .active {
            PhoneModel.shared.say(line, tone: clean ? .done : .problem)
            return
        }
        let content = UNMutableNotificationContent()
        content.title = "Tải lên Drive"
        content.body = line
        UNUserNotificationCenter.current().add(UNNotificationRequest(identifier: "drive-auto", content: content, trigger: nil))
    }
}
