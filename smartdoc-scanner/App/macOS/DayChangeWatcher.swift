import AppKit

/// App để mở qua nửa đêm thì ngày mới phải tự hiện ở thanh bên, không cần thoát mở lại (`AppModel.refreshDay`).
/// Nghe đồng hồ qua ngày, máy thức dậy, phiên đăng nhập quay lại và app quay lại trước; thêm một lần xét mỗi phút, vì
/// thông báo có thể lỡ khi máy ngủ, và người dùng đang làm lúc qua ngày thì phải đợi họ rời app mới đưa sang lô mới.
/// Ghi lần cuối người dùng bấm, gõ hay cuộn trong app vào `AppModel.lastInteraction`. Sống cùng `AppModel.shared`.
@MainActor
final class DayChangeWatcher {
    private var observers: [(center: NotificationCenter, token: NSObjectProtocol)] = []
    private var timer: Timer?
    private var monitor: Any?

    init(model: AppModel) {
        let check: @Sendable (Notification) -> Void = { [weak model] _ in
            Task { @MainActor in await model?.refreshDay() }
        }
        let app = NotificationCenter.default
        let workspace = NSWorkspace.shared.notificationCenter
        observers = [
            (app, app.addObserver(forName: .NSCalendarDayChanged, object: nil, queue: .main, using: check)),
            (app, app.addObserver(forName: NSApplication.didBecomeActiveNotification, object: nil, queue: .main, using: check)),
            (workspace, workspace.addObserver(forName: NSWorkspace.didWakeNotification, object: nil, queue: .main, using: check)),
            (workspace, workspace.addObserver(forName: NSWorkspace.sessionDidBecomeActiveNotification, object: nil, queue: .main,
                                              using: check)),
        ]
        let timer = Timer(timeInterval: 60, repeats: true) { [weak model] _ in
            Task { @MainActor in await model?.refreshDay() }
        }
        timer.tolerance = 15
        RunLoop.main.add(timer, forMode: .common)
        self.timer = timer
        monitor = NSEvent.addLocalMonitorForEvents(matching: [.leftMouseDown, .rightMouseDown, .otherMouseDown, .keyDown, .scrollWheel]) {
            [weak model] event in
            MainActor.assumeIsolated { model?.lastInteraction = Date() }
            return event
        }
    }
}
