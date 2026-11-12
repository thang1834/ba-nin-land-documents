import SwiftUI

/// Các khu của app, theo thứ tự trên thanh dưới. Nửa đầu nằm bên trái nút camera, nửa sau bên phải.
enum AppTab: String, CaseIterable, Identifiable {
    case scan, forms, map, settings

    var id: Self { self }

    var title: String {
        switch self {
        case .scan: "Trang chủ"
        case .forms: "Đơn"
        case .map: "Bản đồ"
        case .settings: "Cài đặt"
        }
    }

    var icon: String {
        switch self {
        case .scan: "house"
        case .forms: "doc.text"
        case .map: "map"
        case .settings: "gearshape"
        }
    }
}

/// Thanh dưới kiểu CamScanner: viên thuốc nổi với bốn khu (biểu tượng và nhãn nhỏ, khu đang chọn nằm trên một viên sáng
/// trượt theo), nút camera tròn to nhô lên ở giữa. Thay thanh tab hệ thống để iOS 18 và iOS 26+ trông như nhau; iOS 26+
/// dùng kính Liquid Glass của hệ thống.
struct FloatingTabBar: View {
    /// Chiều cao viên thuốc.
    private static let capsuleHeight: CGFloat = 58
    /// Nút camera nhô lên khỏi mép trên viên thuốc chừng này.
    private static let raise: CGFloat = 14
    private static let bottomGap: CGFloat = 2
    /// Chiều cao thanh kể cả nút camera nhô lên và lề dưới, để các khu chừa đúng chỗ.
    static let height: CGFloat = capsuleHeight + raise + bottomGap

    @Binding var selection: AppTab
    @Namespace private var highlight

    var body: some View {
        let tabs = AppTab.allCases
        let half = tabs.count / 2
        ZStack(alignment: .bottom) {
            HStack(spacing: 2) {
                ForEach(tabs[..<half]) { item($0) }
                // Chỗ trống dưới nút camera.
                Color.clear.frame(width: CenterCameraButton.side + 8)
                ForEach(tabs[half...]) { item($0) }
            }
            .padding(4)
            .frame(height: Self.capsuleHeight)
            .modifier(FloatingBarBackground())
            CenterCameraButton(tab: selection)
                .padding(.bottom, Self.capsuleHeight + Self.raise - CenterCameraButton.side)
        }
        .frame(maxWidth: 420)
        .padding(.horizontal, 16)
        .padding(.bottom, Self.bottomGap)
    }

    private func item(_ tab: AppTab) -> some View {
        let selected = selection == tab
        return Button {
            guard !selected else { return }
            UISelectionFeedbackGenerator().selectionChanged()
            withAnimation(.spring(response: 0.32, dampingFraction: 0.82)) { selection = tab }
        } label: {
            VStack(spacing: 3) {
                Image(systemName: tab.icon)
                    .symbolVariant(selected ? .fill : .none)
                    .font(.system(size: 19, weight: .semibold))
                    .frame(height: 22)
                Text(tab.title)
                    .font(.system(size: 10.5, weight: .semibold))
                    .lineLimit(1)
                    .minimumScaleFactor(0.8)
            }
            .foregroundStyle(selected ? AnyShapeStyle(.tint) : AnyShapeStyle(.secondary))
            .frame(maxWidth: .infinity, maxHeight: .infinity)
            .background {
                if selected {
                    Capsule()
                        .fill(.primary.opacity(0.1))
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

/// Nút chụp tròn giữa thanh. Chạm: ở khu Đơn là chụp căn cước rồi mở đơn mới, ở khu khác là quét sổ vào lô hôm nay. Giữ
/// lâu: chọn quét sổ, chụp căn cước làm đơn, nhập ảnh hay nhập tệp.
private struct CenterCameraButton: View {
    static let side: CGFloat = 62

    let tab: AppTab
    @ObservedObject private var actions = QuickActions.shared
    @ObservedObject private var phone = PhoneModel.shared
    @ObservedObject private var forms = FormModel.shared

    var body: some View {
        let forForm = tab == .forms
        Menu {
            Button { actions.scanBook() } label: { Label("Quét sổ", systemImage: "doc.viewfinder") }
            Button { actions.cardForm() } label: { Label("Chụp căn cước làm đơn", systemImage: "person.text.rectangle") }
            Section {
                Button { actions.pickingPhotos = true } label: { Label("Nhập ảnh", systemImage: "photo.on.rectangle") }
                Button { actions.pickingFiles = true } label: { Label("Nhập tệp", systemImage: "folder") }
            }
        } label: {
            CameraGlyph(symbol: forForm ? "person.text.rectangle.fill" : "camera.fill", size: 24)
                .frame(width: Self.side, height: Self.side)
                .background(Circle().fill(.tint))
                .overlay(Circle().strokeBorder(.white.opacity(0.25), lineWidth: 1))
                .shadow(color: .black.opacity(0.25), radius: 8, y: 4)
                .contentShape(Circle())
        } primaryAction: {
            UIImpactFeedbackGenerator(style: .medium).impactOccurred()
            if forForm { actions.cardForm() } else { actions.scanBook() }
        }
        .disabled(phone.desk != nil || forms.creating)
        .accessibilityLabel(forForm ? "Chụp căn cước, mở đơn mới" : "Quét sổ")
        .accessibilityHint("Giữ để chọn cách khác")
    }
}

/// Biểu tượng chụp có dấu cộng nhỏ ở góc, như nút camera của CamScanner.
struct CameraGlyph: View {
    let symbol: String
    var size: CGFloat = 24

    var body: some View {
        Image(systemName: symbol)
            .font(.system(size: size, weight: .semibold))
            .foregroundStyle(.white)
            .overlay(alignment: .topTrailing) {
                Image(systemName: "plus")
                    .font(.system(size: size * 0.42, weight: .heavy))
                    .foregroundStyle(.white)
                    .padding(size * 0.08)
                    .background(Circle().fill(.tint))
                    .offset(x: size * 0.42, y: -size * 0.36)
            }
            .accessibilityHidden(true)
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
