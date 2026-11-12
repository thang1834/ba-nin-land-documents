import SwiftUI

/// Các khu của app, theo thứ tự trên thanh dưới.
enum AppTab: String, CaseIterable, Identifiable {
    case scan, forms, map, settings

    var id: Self { self }

    var title: String {
        switch self {
        case .scan: "Quét"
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

/// Thanh tab nổi dạng viên thuốc, chỉ biểu tượng: mục đang chọn đậm hơn và nằm trên một viên sáng trượt theo khi đổi
/// khu. Thay thanh tab hệ thống để iOS 18 và iOS 26+ trông như nhau; iOS 26+ dùng kính Liquid Glass của hệ thống.
struct FloatingTabBar: View {
    /// Chiều cao thanh kể cả lề dưới, để các khu chừa đúng chỗ.
    static let height: CGFloat = 62

    @Binding var selection: AppTab
    @Namespace private var highlight

    var body: some View {
        HStack(spacing: 4) {
            ForEach(AppTab.allCases) { tab in
                item(tab)
            }
        }
        .padding(6)
        .frame(maxWidth: 360)
        .modifier(FloatingBarBackground())
        .padding(.horizontal, 24)
        .padding(.bottom, 2)
    }

    private func item(_ tab: AppTab) -> some View {
        let selected = selection == tab
        return Button {
            guard !selected else { return }
            UISelectionFeedbackGenerator().selectionChanged()
            withAnimation(.spring(response: 0.32, dampingFraction: 0.82)) { selection = tab }
        } label: {
            Image(systemName: tab.icon)
                .symbolVariant(selected ? .fill : .none)
                .font(.system(size: 21, weight: .semibold))
                .foregroundStyle(selected ? AnyShapeStyle(.primary) : AnyShapeStyle(.secondary))
                .frame(maxWidth: .infinity)
                .frame(height: 48)
                .background {
                    if selected {
                        Capsule()
                            .fill(.primary.opacity(0.12))
                            .matchedGeometryEffect(id: "highlight", in: highlight)
                    }
                }
                .contentShape(Capsule())
        }
        .buttonStyle(.plain)
        .accessibilityLabel(tab.title)
        .accessibilityAddTraits(selected ? .isSelected : [])
    }
}

private struct FloatingBarBackground: ViewModifier {
    func body(content: Content) -> some View {
        if #available(iOS 26.0, *) {
            content.glassEffect(.regular, in: .capsule)
        } else {
            content
                .background(.regularMaterial, in: Capsule())
                .overlay(Capsule().strokeBorder(.primary.opacity(0.08), lineWidth: 0.5))
                .shadow(color: .black.opacity(0.15), radius: 12, y: 4)
        }
    }
}

private struct TabBarClearanceKey: EnvironmentKey {
    static let defaultValue: CGFloat = 0
}

extension EnvironmentValues {
    /// Chiều cao thanh tab nổi mà nội dung phải chừa ra; 0 khi thanh đang ẩn (bàn phím mở).
    var tabBarClearance: CGFloat {
        get { self[TabBarClearanceKey.self] }
        set { self[TabBarClearanceKey.self] = newValue }
    }
}

private struct TabBarClearance: ViewModifier {
    @Environment(\.tabBarClearance) private var clearance

    func body(content: Content) -> some View {
        content.safeAreaInset(edge: .bottom, spacing: 0) { Color.clear.frame(height: clearance) }
    }
}

extension View {
    /// Chừa chỗ cho thanh tab nổi. Gắn ở nội dung bên trong `NavigationStack` (màn gốc và màn đẩy vào): khoảng chừa đặt
    /// bên ngoài stack không tới được nội dung, nên danh sách và nút nổi sẽ nằm dưới thanh.
    func tabBarClearance() -> some View { modifier(TabBarClearance()) }
}
