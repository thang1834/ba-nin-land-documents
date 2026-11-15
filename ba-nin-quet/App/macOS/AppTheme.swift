import AppKit

/// Chủ đề của app Mac, chọn ở Cài đặt › Chung › Chủ đề: icon trên Dock, bảng ⌘Tab và hộp Giới thiệu theo mùa — Giáng sinh
/// (mũ Noel), Tết (nền đỏ, cành đào) hay thường. Cùng ba bộ icon với iPhone, vẽ bằng `scripts/make-icon.swift`.
///
/// Mac giữ màu nhấn của hệ thống như mọi app Mac (Cài đặt hệ thống › Giao diện), chỉ icon đổi. Icon trong Finder, Launchpad
/// và trên Dock lúc app chưa mở là icon chính lúc dựng (`ASSETCATALOG_COMPILER_APPICON_NAME`): Mac không có
/// `setAlternateIconName` như iOS, ghi icon riêng vào gói app (`NSWorkspace.setIcon`) thì hỏng chữ ký. Chưa chọn thì chủ đề
/// theo icon chính đó, nên Dock không đổi gì.
enum AppTheme: String, CaseIterable, Identifiable {
    case christmas, tet, standard

    static let key = "theme"

    var id: Self { self }

    var title: String {
        switch self {
        case .christmas: "Giáng sinh"
        case .tet: "Tết"
        case .standard: "Mặc định"
        }
    }

    var symbol: String {
        switch self {
        case .christmas: "tree.fill"
        case .tet: "fireworks"
        case .standard: "paintpalette.fill"
        }
    }

    /// Bộ icon trong `Assets.xcassets`; dựng với `ASSETCATALOG_COMPILER_INCLUDE_ALL_APPICON_ASSETS` để cả ba bộ vào gói app.
    var iconName: String {
        switch self {
        case .christmas: "AppIcon-GiangSinh"
        case .tet: "AppIcon-Tet"
        case .standard: "AppIcon"
        }
    }

    /// Chủ đề của icon chính lúc dựng: mặc định khi người dùng chưa chọn.
    static var built: AppTheme {
        let name = Bundle.main.object(forInfoDictionaryKey: "CFBundleIconName") as? String
        return allCases.first { $0.iconName == name } ?? .standard
    }

    static var current: AppTheme {
        UserDefaults.standard.string(forKey: key).flatMap(AppTheme.init(rawValue:)) ?? built
    }

    /// Đặt icon Dock theo chủ đề. Trùng icon chính thì trả về icon của gói app.
    @MainActor static func apply(_ theme: AppTheme) {
        let image = theme == built ? nil : NSImage(named: theme.iconName)
        NSApp.applicationIconImage = image ?? NSImage(named: NSImage.applicationIconName)
    }
}
