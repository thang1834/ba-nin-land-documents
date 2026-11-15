import AppIntents

// Lối tắt mở app vào thẳng việc chụp: nút Tác vụ, Trung tâm điều khiển, màn khóa, Spotlight, Phím tắt, Siri.
//
// File này thuộc cả app lẫn phần mở rộng widget (SmartDocLiveActivity): điều khiển ở Trung tâm điều khiển / màn khóa
// (`PhoneControls`) phải thấy được intent. Intent mở app (`openAppWhenRun`, từ iOS 26 `supportedModes`) nên `perform`
// chạy trong app và gửi việc cho `PhoneShortcutInbox`; trong phần mở rộng không ai nhận. Câu Siri và tên lối tắt ở
// `PhoneShortcuts` (chỉ app).

/// Việc của một lối tắt.
enum PhoneShortcut: String, Sendable {
    /// Quét hồ sơ: mở camera, hồ sơ mới vào lô quét hôm nay (`QuickActions.scanBook`).
    case scan
    /// Đơn mới từ căn cước: đơn mới trong lô đơn hôm nay, mở camera chụp căn cước (`QuickActions.cardForm`).
    case cardForm
}

/// Hộp nhận việc của lối tắt. App gắn người nhận lúc khởi động; intent tới trước đó (app vừa được mở bằng lối tắt) thì giữ
/// lại việc cuối, gắn xong là làm.
@MainActor
enum PhoneShortcutInbox {
    private static var handler: ((PhoneShortcut) -> Void)?
    private static var waiting: PhoneShortcut?

    static func attach(_ receive: @escaping (PhoneShortcut) -> Void) {
        handler = receive
        if let shortcut = waiting {
            waiting = nil
            receive(shortcut)
        }
    }

    static func post(_ shortcut: PhoneShortcut) {
        if let handler { handler(shortcut) } else { waiting = shortcut }
    }
}

struct ScanCaseIntent: AppIntent {
    static let title: LocalizedStringResource = "Quét hồ sơ"
    static let openAppWhenRun = true
    @available(iOS 26.0, *)
    static var supportedModes: IntentModes { .foreground }
    /// Chạy trong app, không trong phần mở rộng widget (file này thuộc cả hai).
    @available(iOS 27.0, *)
    static var allowedExecutionTargets: IntentExecutionTargets { .main }

    @MainActor
    func perform() async throws -> some IntentResult {
        PhoneShortcutInbox.post(.scan)
        return .result()
    }
}

struct CardFormIntent: AppIntent {
    static let title: LocalizedStringResource = "Đơn mới từ căn cước"
    static let openAppWhenRun = true
    @available(iOS 26.0, *)
    static var supportedModes: IntentModes { .foreground }
    /// Chạy trong app, không trong phần mở rộng widget (file này thuộc cả hai).
    @available(iOS 27.0, *)
    static var allowedExecutionTargets: IntentExecutionTargets { .main }

    @MainActor
    func perform() async throws -> some IntentResult {
        PhoneShortcutInbox.post(.cardForm)
        return .result()
    }
}
