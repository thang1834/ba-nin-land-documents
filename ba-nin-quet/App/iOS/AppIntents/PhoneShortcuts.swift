import AppIntents

/// Lối tắt có sẵn ngay khi cài app (không phải tự tạo trong Phím tắt): hiện trong Spotlight, app Phím tắt, chọn được cho nút
/// Tác vụ. Siri chưa nói tiếng Việt nên câu gọi chủ yếu để tìm; mỗi câu phải có tên app. Chỉ thuộc app, không thuộc phần
/// mở rộng widget.
struct PhoneShortcuts: AppShortcutsProvider {
    static var appShortcuts: [AppShortcut] {
        AppShortcut(intent: ScanCaseIntent(),
                    phrases: ["Quét hồ sơ bằng \(.applicationName)", "\(.applicationName) quét hồ sơ",
                              "Quét sổ bằng \(.applicationName)"],
                    shortTitle: "Quét hồ sơ",
                    systemImageName: "camera.fill")
        AppShortcut(intent: CardFormIntent(),
                    phrases: ["Đơn mới từ căn cước bằng \(.applicationName)", "\(.applicationName) chụp căn cước làm đơn"],
                    shortTitle: "Đơn mới từ căn cước",
                    systemImageName: "person.text.rectangle")
    }
}
