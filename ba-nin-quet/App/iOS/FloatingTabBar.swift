import SwiftUI
import UIKit

/// Thanh dưới tự vẽ, thay thanh tab của hệ thống: viên kính nổi với bốn khu (Scan, Đơn, Bản đồ, Cài đặt) và nút chụp tròn
/// nhô lên ở giữa; tìm ở ô tìm đầu mỗi khu. Chuyển động như thanh dưới của các app lớn: khu được chọn đổi biểu tượng viền
/// sang đặc và nảy nhẹ, viên sáng trượt theo bằng lò xo, rung nhẹ khi đổi khu; chạm lại khu đang mở là về màn gốc của khu.
/// Bàn phím mở hay đang chọn nhiều (thanh Xóa của hệ thống ở đáy) thì thanh trượt xuống ẩn đi.
struct FloatingTabBar: View {
    /// Chiều cao viên kính.
    static let capsuleHeight: CGFloat = 58
    /// Nút chụp nhô lên khỏi mép trên viên kính chừng này.
    private static let raise: CGFloat = 14
    private static let bottomGap: CGFloat = 2
    /// Khoảng nội dung phải chừa dưới đáy để hàng cuối không nằm dưới thanh (cả nút chụp nhô lên).
    static let clearance: CGFloat = capsuleHeight + bottomGap + 12

    @Binding var selection: AppTab
    @Namespace private var highlight
    /// Mỗi lần chạm một khu thì tăng, để biểu tượng của khu đó nảy.
    @State private var bounces: [AppTab: Int] = [:]
    @ObservedObject private var update = PhoneUpdate.shared
    @Environment(\.accessibilityReduceMotion) private var reduceMotion

    private static let left: [AppTab] = [.scan, .forms]
    private static let right: [AppTab] = [.map, .settings]

    var body: some View {
        // Không dùng `GlassEffectContainer`: khối kính chung vẽ đè lên nút chụp, nút thành mờ như nằm dưới kính.
        ZStack(alignment: .bottom) {
            HStack(spacing: 2) {
                ForEach(Self.left) { item($0) }
                // Chỗ trống dưới nút chụp.
                Color.clear.frame(width: CenterCameraButton.side + 6)
                ForEach(Self.right) { item($0) }
            }
            .padding(4)
            .frame(height: Self.capsuleHeight)
            .modifier(BarGlass(shape: Capsule()))
            CenterCameraButton(tab: selection)
                .padding(.bottom, Self.capsuleHeight + Self.raise - CenterCameraButton.side)
        }
        .frame(maxWidth: 440)
        .padding(.horizontal, 14)
        .padding(.bottom, Self.bottomGap)
        .sensoryFeedback(.selection, trigger: selection)
    }

    private var spring: Animation {
        reduceMotion ? .easeInOut(duration: 0.2) : .spring(response: 0.34, dampingFraction: 0.78)
    }

    private func select(_ tab: AppTab) {
        bounces[tab, default: 0] += 1
        if tab == selection {
            QuickActions.shared.reselect(tab)
            // Cài đặt mở trang con bằng `NavigationLink` thường, không có đường đi để xóa như khu Scan, Đơn: về trang gốc
            // bằng ngăn của khu.
            if tab == .settings { AreaStack.popToRoot() }
        } else {
            withAnimation(spring) { selection = tab }
        }
    }

    private func item(_ tab: AppTab) -> some View {
        let selected = selection == tab
        return Button { select(tab) } label: {
            VStack(spacing: 3) {
                Image(systemName: tab.icon)
                    .symbolVariant(selected ? .fill : .none)
                    .contentTransition(.symbolEffect(.replace))
                    .symbolEffect(.bounce.down, options: .speed(1.4), value: bounces[tab, default: 0])
                    .font(.system(size: 19, weight: .semibold))
                    .frame(height: 24)
                    // Có bản cập nhật: chấm đỏ trên Cài đặt, như iOS báo trên icon Cài đặt.
                    .overlay(alignment: .topTrailing) {
                        if tab == .settings, update.available != nil {
                            Circle().fill(.red).frame(width: 8, height: 8).offset(x: 4, y: -1)
                        }
                    }
                Text(tab.title)
                    .font(.system(size: 10.5, weight: selected ? .bold : .semibold))
                    .lineLimit(1)
                    .minimumScaleFactor(0.75)
            }
            .foregroundStyle(selected ? AnyShapeStyle(.tint) : AnyShapeStyle(.secondary))
            .frame(maxWidth: .infinity, maxHeight: .infinity)
            .background {
                if selected {
                    Capsule()
                        .fill(Color.primary.opacity(0.09))
                        .matchedGeometryEffect(id: "highlight", in: highlight)
                }
            }
            // Cả ô nhận chạm, không chỉ viên bo tròn: chạm sát góc ô vẫn đổi khu.
            .contentShape(Rectangle())
        }
        .buttonStyle(PressScale())
        .accessibilityLabel(tab.title)
        .accessibilityAddTraits(selected ? .isSelected : [])
    }
}

/// Nút chụp tròn giữa thanh, theo khu đang mở, và là nút chụp duy nhất (màn một lô không có nút chụp riêng ở góc). Ở khu
/// Đơn: chạm là chụp căn cước rồi mở đơn mới, vào lô đơn đang mở hay lô hôm nay; giữ lâu chọn thêm đơn trống, nhập đơn
/// PDF, lô mới. Ở khu khác: chạm là quét sổ, vào lô quét đang mở hay lô hôm nay; giữ lâu chọn thêm nhập ảnh, nhập tệp.
/// Việc của khu Đơn không lẫn vào khu Scan và ngược lại. Biểu tượng đổi theo khu bằng hiệu ứng thay hình.
private struct CenterCameraButton: View {
    static let side: CGFloat = 62

    let tab: AppTab
    @ObservedObject private var actions = QuickActions.shared
    @ObservedObject private var phone = PhoneModel.shared
    @ObservedObject private var forms = FormModel.shared
    @State private var taps = 0

    var body: some View {
        let forForm = tab == .forms
        Menu {
            if forForm {
                Button(action: shoot) { Label("Chụp căn cước làm đơn", systemImage: "person.text.rectangle") }
                Section {
                    Button { actions.blankForm() } label: { Label("Đơn mới để trống", systemImage: "square.and.pencil") }
                    Button { actions.pick(.formPDFs) } label: { Label("Nhập đơn PDF", systemImage: "doc.badge.arrow.up") }
                    Button { actions.askNewFormLot() } label: { Label("Lô mới", systemImage: "folder.badge.plus") }
                }
            } else {
                Button(action: shoot) { Label("Quét sổ", systemImage: "doc.viewfinder") }
                Section {
                    Button { actions.pickingPhotos = true } label: { Label("Nhập ảnh", systemImage: "photo.on.rectangle") }
                    Button { actions.pick(.scanFiles) } label: { Label("Nhập tệp", systemImage: "folder") }
                }
            }
        } label: {
            // Đúng biểu tượng SF Symbols của Apple, không vẽ thêm dấu cộng kiểu CamScanner.
            Image(systemName: forForm ? "person.text.rectangle.fill" : "camera.fill")
                .font(.system(size: 24, weight: .semibold))
                .foregroundStyle(.white)
                .contentTransition(.symbolEffect(.replace))
                .accessibilityHidden(true)
                .frame(width: Self.side, height: Self.side)
                // Màu nhấn của chủ đề (đỏ Noel, xanh iOS), sáng dần lên phía trên như nút nổi của iOS.
                .background {
                    ZStack {
                        Circle().fill(.tint)
                        Circle().fill(LinearGradient(colors: [.white.opacity(0.24), .clear], startPoint: .top, endPoint: .bottom))
                    }
                }
                .overlay(Circle().strokeBorder(.white.opacity(0.28), lineWidth: 1))
                .shadow(color: .black.opacity(0.22), radius: 8, y: 4)
                .contentShape(Circle())
                .animation(.spring(response: 0.3, dampingFraction: 0.7), value: forForm)
        } primaryAction: {
            taps += 1
            shoot()
        }
        .sensoryFeedback(.impact(weight: .medium), trigger: taps)
        .disabled(phone.desk != nil || forms.creating)
        .accessibilityLabel(forForm ? "Chụp căn cước, mở đơn mới" : "Quét sổ")
        .accessibilityHint(actions.openLot[tab] == nil ? "Vào lô hôm nay. Giữ để chọn cách khác"
                                                      : "Vào lô đang mở. Giữ để chọn cách khác")
    }

    /// Chụp vào lô đang mở của khu (màn một lô), không có thì vào lô hôm nay.
    private func shoot() {
        let lot = actions.openLot[tab]
        if tab == .forms {
            if let lot { forms.create(camera: true, in: lot) } else { actions.cardForm() }
        } else {
            if let lot { phone.startScanning(batchID: lot) } else { actions.scanBook() }
        }
    }
}

/// Ngăn điều hướng của khu đang mở, tìm dưới `UITabBarController` của cửa sổ: chạm lại khu là lùi về trang gốc có hoạt
/// cảnh, như chạm lại tab của các app Apple. SwiftUI theo kịp như khi vuốt lùi.
@MainActor
private enum AreaStack {
    static func popToRoot() {
        let windows = UIApplication.shared.connectedScenes.compactMap { $0 as? UIWindowScene }.flatMap(\.windows)
        guard let root = windows.first(where: \.isKeyWindow)?.rootViewController,
              let tabs = first(UITabBarController.self, in: root),
              let area = tabs.selectedViewController,
              let stack = first(UINavigationController.self, in: area),
              stack.viewControllers.count > 1 else { return }
        stack.popToRootViewController(animated: true)
    }

    private static func first<T: UIViewController>(_ type: T.Type, in controller: UIViewController) -> T? {
        var queue = [controller]
        while !queue.isEmpty {
            let next = queue.removeFirst()
            if let found = next as? T { return found }
            queue += next.children
        }
        return nil
    }
}

/// Nút lún xuống khi đè, bật lại bằng lò xo.
private struct PressScale: ButtonStyle {
    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .scaleEffect(configuration.isPressed ? 0.88 : 1)
            .animation(.spring(response: 0.24, dampingFraction: 0.6), value: configuration.isPressed)
    }
}

/// Kính Liquid Glass trên iOS 26+; iOS 18 dùng nền mờ có viền mảnh và bóng.
private struct BarGlass<S: Shape>: ViewModifier {
    let shape: S

    func body(content: Content) -> some View {
        if #available(iOS 26.0, *) {
            content.glassEffect(.regular.interactive(), in: shape)
        } else {
            content
                .background(.regularMaterial, in: shape)
                .overlay(shape.stroke(Color.primary.opacity(0.08), lineWidth: 0.5))
                .shadow(color: .black.opacity(0.15), radius: 12, y: 4)
        }
    }
}

// MARK: - Hiện, ẩn thanh

/// Thanh dưới đang hiện hay không: ẩn khi bàn phím mở hay khi một màn đang chọn nhiều (`tabBarHidden(_:)`).
@MainActor
final class TabBarState: ObservableObject {
    static let shared = TabBarState()

    @Published private(set) var typing = false
    @Published private(set) var selecting = false

    var visible: Bool { !typing && !selecting }

    private var observers: [NSObjectProtocol] = []

    private init() {
        let center = NotificationCenter.default
        observers = [
            center.addObserver(forName: UIResponder.keyboardWillShowNotification, object: nil, queue: .main) { _ in
                MainActor.assumeIsolated { TabBarState.shared.set(typing: true) }
            },
            center.addObserver(forName: UIResponder.keyboardWillHideNotification, object: nil, queue: .main) { _ in
                MainActor.assumeIsolated { TabBarState.shared.set(typing: false) }
            },
        ]
    }

    func set(typing: Bool) {
        guard typing != self.typing else { return }
        withAnimation(.snappy) { self.typing = typing }
    }

    func set(selecting: Bool) {
        guard selecting != self.selecting else { return }
        withAnimation(.snappy) { self.selecting = selecting }
    }
}

extension View {
    /// Ẩn thanh dưới khi đang chọn nhiều (thanh chọn của hệ thống chiếm đáy, như app Tệp), hiện lại khi thôi hay khi rời màn.
    func tabBarHidden(_ hidden: Bool) -> some View { modifier(TabBarHiding(hidden: hidden)) }

    /// Ẩn thanh tab của hệ thống ở khu này và chừa đáy `bottom` cho thanh tự vẽ. Đặt khoảng chừa trên
    /// `UITabBarController` (vùng an toàn thêm) nên mọi màn đẩy vào trong khu, kể cả màn mới thêm sau này, đều tự chừa đúng.
    func floatingTabBarSpace(_ bottom: CGFloat) -> some View {
        toolbar(.hidden, for: .tabBar)
            .background(TabBarSpace(bottom: bottom).frame(width: 0, height: 0).accessibilityHidden(true))
    }
}

private struct TabBarHiding: ViewModifier {
    let hidden: Bool

    func body(content: Content) -> some View {
        content
            .onChange(of: hidden, initial: true) { _, now in TabBarState.shared.set(selecting: now) }
            .onDisappear { if hidden { TabBarState.shared.set(selecting: false) } }
    }
}

private struct TabBarSpace: UIViewControllerRepresentable {
    let bottom: CGFloat

    func makeUIViewController(context: Context) -> Controller { Controller() }

    func updateUIViewController(_ controller: Controller, context: Context) {
        controller.bottom = bottom
    }

    final class Controller: UIViewController {
        var bottom: CGFloat = 0 {
            didSet { if bottom != oldValue { apply(animated: true) } }
        }

        override func didMove(toParent parent: UIViewController?) {
            super.didMove(toParent: parent)
            apply(animated: false)
        }

        override func viewWillAppear(_ animated: Bool) {
            super.viewWillAppear(animated)
            apply(animated: false)
        }

        private func apply(animated: Bool) {
            guard let tabs = tabBarController, tabs.additionalSafeAreaInsets.bottom != bottom else { return }
            let change = {
                tabs.additionalSafeAreaInsets.bottom = self.bottom
                tabs.view.layoutIfNeeded()
            }
            if animated {
                UIView.animate(withDuration: 0.3, delay: 0, options: [.beginFromCurrentState, .curveEaseInOut], animations: change)
            } else {
                change()
            }
        }
    }
}
