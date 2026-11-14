import SwiftUI

/// Các khu của app trên thanh dưới (`FloatingTabBar`): Scan, Đơn hai bên trái nút chụp, Bản đồ, Cài đặt bên phải. Tìm nằm
/// ở ô tìm đầu mỗi khu, không có nút riêng.
enum AppTab: String, CaseIterable, Identifiable {
    case scan, forms, map, settings

    var id: Self { self }

    var title: String {
        switch self {
        case .scan: "Scan"
        case .forms: "Đơn"
        case .map: "Bản đồ"
        case .settings: "Cài đặt"
        }
    }

    var icon: String {
        switch self {
        case .scan: "doc.viewfinder"
        case .forms: "doc.text"
        case .map: "map"
        case .settings: "gearshape"
        }
    }
}

extension View {
    /// Nút việc chính trên thanh điều hướng (chụp vào đúng lô đang xem): nền màu nhấn như nút chính của các app Apple,
    /// kính Liquid Glass trên iOS 26+.
    @ViewBuilder func prominentToolbarButton() -> some View {
        if #available(iOS 26.0, *) {
            buttonStyle(.glassProminent)
        } else {
            buttonStyle(.borderedProminent).buttonBorderShape(.circle)
        }
    }
}
