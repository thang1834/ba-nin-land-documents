import SwiftUI

extension View {
    /// Tiêu đề ở gốc mỗi khu: chữ lớn cùng hàng với các nút (như Mail, Ghi chú trên iOS 26), không chiếm riêng một khoảng
    /// trống trên đầu danh sách. iOS 26+ có thêm dòng tóm tắt nhỏ ngay dưới tiêu đề.
    func areaTitle(_ title: String, subtitle: String? = nil) -> some View {
        modifier(AreaTitle(title: title, subtitle: subtitle))
    }
}

private struct AreaTitle: ViewModifier {
    let title: String
    let subtitle: String?

    func body(content: Content) -> some View {
        let titled = content
            .navigationTitle(title)
            .toolbarTitleDisplayMode(.inlineLarge)
        if #available(iOS 26.0, *), let subtitle {
            titled.navigationSubtitle(subtitle)
        } else {
            titled
        }
    }
}
