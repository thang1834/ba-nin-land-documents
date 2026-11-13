import SwiftUI

/// Các khu của app trên thanh tab của hệ thống. `search` là tab Tìm của iOS: iOS 26+ vẽ thành nút tròn riêng ở cuối thanh,
/// chạm là mở ô tìm ngay.
enum AppTab: String, CaseIterable, Identifiable {
    case scan, forms, map, settings, search

    var id: Self { self }

    var title: String {
        switch self {
        case .scan: "Trang chủ"
        case .forms: "Đơn"
        case .map: "Bản đồ"
        case .settings: "Cài đặt"
        case .search: "Tìm"
        }
    }

    var icon: String {
        switch self {
        case .scan: "house"
        case .forms: "doc.text"
        case .map: "map"
        case .settings: "gearshape"
        case .search: "magnifyingglass"
        }
    }
}

extension View {
    /// Nút việc chính trên thanh điều hướng (chụp): nền màu nhấn như nút chính của các app Apple, kính Liquid Glass trên
    /// iOS 26+.
    @ViewBuilder func prominentToolbarButton() -> some View {
        if #available(iOS 26.0, *) {
            buttonStyle(.glassProminent)
        } else {
            buttonStyle(.borderedProminent).buttonBorderShape(.circle)
        }
    }

    /// iOS 26+: chạm tab Tìm là mở ô tìm và bàn phím ngay, như tab Tìm của Nhạc, Ảnh.
    @ViewBuilder func searchTabOpensField() -> some View {
        if #available(iOS 26.0, *) {
            tabViewSearchActivation(.searchTabSelection)
        } else {
            self
        }
    }
}
