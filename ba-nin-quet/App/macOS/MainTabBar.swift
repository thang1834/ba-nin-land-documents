import AppKit
import SmartDocCore
import SwiftUI

/// Thanh dưới của cửa sổ chính, như thanh dưới của bản iPhone (`FloatingTabBar`): viên kính nổi giữa đáy cửa sổ với ba khu
/// (Scan, Đơn, Bản đồ) và Cài đặt (trang riêng trong cửa sổ, `SettingsView`), nút chụp tròn nhô lên ở giữa. Thay công tắc khu và nút Cập nhật trên thanh công cụ: có bản
/// mới thì chấm đỏ nằm trên Cài đặt như iPhone. Khu được chọn đổi biểu tượng viền sang đặc và nảy nhẹ, viên sáng trượt theo
/// bằng lò xo. Phím tắt đổi khu (⇧⌘H, ⇧⌘D, ⇧⌘K) vẫn ở menu Xem.
struct MainTabBar: View {
    /// Chiều cao viên kính.
    static let capsuleHeight: CGFloat = 46
    /// Nút chụp nhô lên khỏi mép trên viên kính chừng này.
    private static let raise: CGFloat = 8
    private static let bottomGap: CGFloat = 8
    /// Dải đáy cửa sổ dành cho thanh (cả nút chụp nhô lên): các cột chừa đúng chừng này.
    static let stripHeight: CGFloat = capsuleHeight + raise + bottomGap + 2

    @EnvironmentObject private var model: AppModel
    @EnvironmentObject private var updater: UpdateManager
    @Environment(\.accessibilityReduceMotion) private var reduceMotion
    @Namespace private var highlight
    /// Mỗi lần bấm một mục thì tăng, để biểu tượng của mục đó nảy.
    @State private var bounces: [Item: Int] = [:]
    @State private var hovering: Item?

    enum Item: Hashable {
        case area(WorkMode)
        case settings

        var title: String {
            switch self {
            case .area(.scan): "Scan"
            case .area(.landForm): "Đơn"
            case .area(.map): "Bản đồ"
            case .settings: "Cài đặt"
            }
        }

        var icon: String {
            switch self {
            case .area(let mode): mode.symbol
            case .settings: "gearshape"
            }
        }
    }

    private static let left: [Item] = [.area(.scan), .area(.landForm)]
    private static let right: [Item] = [.area(.map), .settings]

    var body: some View {
        ZStack(alignment: .bottom) {
            HStack(spacing: 2) {
                ForEach(Self.left, id: \.self) { item($0) }
                // Chỗ trống dưới nút chụp.
                Color.clear.frame(width: CenterCaptureButton.side + 8)
                ForEach(Self.right, id: \.self) { item($0) }
            }
            .padding(4)
            .frame(width: 380, height: Self.capsuleHeight)
            .modifier(BarGlass(shape: Capsule()))
            CenterCaptureButton()
                .padding(.bottom, Self.capsuleHeight + Self.raise - CenterCaptureButton.side)
        }
        .padding(.bottom, Self.bottomGap)
        .frame(maxWidth: .infinity)
    }

    private var spring: Animation {
        reduceMotion ? .easeInOut(duration: 0.2) : .spring(response: 0.34, dampingFraction: 0.78)
    }

    private func isSelected(_ item: Item) -> Bool { model.showsSettings ? item == .settings : item == .area(model.mode) }

    private func select(_ item: Item) {
        bounces[item, default: 0] += 1
        switch item {
        case .area(let mode):
            guard mode != model.mode || model.showsSettings else { return }
            withAnimation(spring) { model.setMode(mode) }
        case .settings:
            // Có bản mới: mở thẳng mục Chung, chỗ có dòng Cập nhật phần mềm.
            withAnimation(spring) { model.openSettingsPage(updater.available != nil ? .general : nil) }
        }
    }

    private func help(_ item: Item) -> String {
        switch item {
        case .area(let mode): "\(mode.title) (\(mode.shortcutHint))"
        case .settings: updater.available.map { "Cài đặt · có bản cập nhật \($0.version)" } ?? "Cài đặt (⌘,)"
        }
    }

    private func item(_ item: Item) -> some View {
        let selected = isSelected(item)
        let hovered = hovering == item && !selected
        return Button { select(item) } label: {
            VStack(spacing: 2) {
                Image(systemName: item.icon)
                    .symbolVariant(selected ? .fill : .none)
                    .contentTransition(.symbolEffect(.replace))
                    .symbolEffect(.bounce.down, options: .speed(1.4), value: bounces[item, default: 0])
                    .font(.system(size: 17, weight: .semibold))
                    .frame(height: 22)
                    .overlay(alignment: .topTrailing) {
                        if item == .settings, updater.available != nil {
                            Circle().fill(.red).frame(width: 8, height: 8).offset(x: 4, y: -1)
                        }
                    }
                Text(item.title)
                    .font(.system(size: 10.5, weight: selected ? .bold : .semibold))
                    .lineLimit(1)
            }
            .foregroundStyle(selected ? AnyShapeStyle(.tint) : AnyShapeStyle(.secondary))
            .frame(maxWidth: .infinity, maxHeight: .infinity)
            .background {
                if selected {
                    Capsule()
                        .fill(Color.primary.opacity(0.09))
                        .matchedGeometryEffect(id: "highlight", in: highlight)
                } else if hovered {
                    // Có chuột thì báo trước chỗ sẽ bấm, như mục thanh bên của Finder khi rê qua.
                    Capsule().fill(Color.primary.opacity(0.05))
                }
            }
            // Cả ô nhận cú bấm, không chỉ viên bo tròn.
            .contentShape(Rectangle())
        }
        .buttonStyle(PressScale())
        .onHover { inside in
            withAnimation(.easeOut(duration: 0.12)) { hovering = inside ? item : (hovering == item ? nil : hovering) }
        }
        .help(help(item))
        .accessibilityLabel(item.title)
        .accessibilityAddTraits(selected ? .isSelected : [])
    }
}

/// Nút chụp tròn giữa thanh: mở camera iPhone (Continuity Camera, Chụp ảnh), nút chụp chính của cửa sổ, theo khu
/// đang mở. Khu Scan: GCN của hồ sơ mới, hay đúng bước đang chờ (GT, trang GCN kế, quét lại). Khu Đơn: mặt trước căn cước
/// của đơn mới (cả lượt Chụp đơn mới của tấm Đọc phiếu). Khu Bản đồ: sang khu Scan rồi mở camera vào lô hôm nay. Giữ ⌥ khi bấm để chọn cách chụp
/// trong menu đủ của Apple.
extension Notification.Name {
    /// Mục Chụp GT trước của nút "…": nút chụp giữa thanh dưới mở camera iPhone cho hồ sơ mới bắt đầu bằng GT.
    static let captureGTFirst = Notification.Name("SmartDoc.captureGTFirst")
}

private struct CenterCaptureButton: View {
    static let side: CGFloat = 48

    @EnvironmentObject private var model: AppModel
    @State private var hovering = false

    var body: some View {
        let form = model.mode == .landForm
        let title = form ? "Chụp căn cước làm đơn" : "Chụp hồ sơ từ iPhone"
        ZStack {
            Image(systemName: form ? "person.text.rectangle.fill" : "camera.fill")
                .font(.system(size: 20, weight: .semibold))
                .foregroundStyle(.white)
                .contentTransition(.symbolEffect(.replace))
                .frame(width: Self.side, height: Self.side)
                // Màu nhấn của hệ thống, sáng dần lên phía trên như nút nổi của bản iPhone.
                .background {
                    ZStack {
                        Circle().fill(.tint)
                        Circle().fill(LinearGradient(colors: [.white.opacity(0.26), .clear], startPoint: .top, endPoint: .bottom))
                    }
                }
                .overlay(Circle().strokeBorder(.white.opacity(0.28), lineWidth: 1))
                .shadow(color: .black.opacity(0.25), radius: 7, y: 3)
                .animation(.spring(response: 0.3, dampingFraction: 0.7), value: form)
                .allowsHitTesting(false)
            // Nút AppKit trong suốt phủ lên: Continuity Camera trả ảnh về đúng nút đã mở menu (`ContinuityButton`).
            CaptureTrigger(model: model, title: title)
                .frame(width: Self.side, height: Self.side)
                .clipShape(Circle())
        }
        .scaleEffect(hovering && enabled ? 1.06 : 1)
        .animation(.spring(response: 0.25, dampingFraction: 0.7), value: hovering)
        .onHover { hovering = $0 }
        .opacity(enabled ? 1 : 0.45)
        .disabled(!enabled)
        .help(title)
    }

    private var enabled: Bool { !model.updateInProgress && model.desk == nil && !model.awaitingScan }
}

/// Nút trong suốt của nút chụp giữa: bấm là mở menu Continuity Camera vào thẳng Chụp ảnh.
private struct CaptureTrigger: NSViewRepresentable {
    let model: AppModel
    let title: String

    @MainActor final class Coordinator: NSObject {
        var model: AppModel?
        weak var button: ContinuityButton?
        /// Loại giấy đầu của lượt chụp kế, khi không phải loại mặc định của khu (Chụp GT trước ở nút "…").
        var nextFirst: DocumentKind?
        private var observer: NSObjectProtocol?

        override init() {
            super.init()
            observer = NotificationCenter.default.addObserver(forName: .captureGTFirst, object: nil, queue: .main) { [weak self] _ in
                MainActor.assumeIsolated { self?.openGTFirst() }
            }
        }

        deinit {
            if let observer { NotificationCenter.default.removeObserver(observer) }
        }

        /// Chụp GT trước (menu "…"): cùng nút này mở camera, hồ sơ mới bắt đầu bằng GT. Hẹn qua timer của run loop: menu vừa
        /// đóng, menu Continuity là một vòng run loop lồng.
        /// Menu chuột phải của nút chụp (Ctrl-bấm cũng được), như các nút có menu phụ của macOS: cách chụp khác của khu đang mở.
        func contextMenu() -> NSMenu {
            let menu = NSMenu()
            func add(_ title: String, _ symbol: String, _ action: Selector) {
                let item = NSMenuItem(title: title, action: action, keyEquivalent: "")
                item.target = self
                item.image = NSImage(systemSymbolName: symbol, accessibilityDescription: nil)
                menu.addItem(item)
            }
            if model?.mode == .landForm {
                add("Đơn mới để trống", "square.and.pencil", #selector(blankForm))
                add("Nhập đơn từ file PDF…", "square.and.arrow.down", #selector(importForms))
            } else {
                add("Chụp GT trước", "person.text.rectangle", #selector(gtFirst))
                add("Hồ sơ mới từ file…", "doc.badge.plus", #selector(fromFile))
            }
            return menu
        }

        @objc private func gtFirst() { openGTFirst() }
        @objc private func blankForm() { model?.newFormCase() }
        @objc private func importForms() { model?.showFormImportPanel() }

        @objc private func fromFile() {
            guard let model, model.mode != .landForm else { return }
            if model.mode == .map { model.setMode(.scan) }
            if let batch = model.currentBatch { model.showDocumentFilePanel(batchID: batch.id, caseID: nil, kind: .gcn) }
        }

        /// Hẹn bằng timer của run loop như `ContinuityScanButton.scheduleAutoOpen`: chờ tấm Đọc phiếu đóng hẳn, và chỉ lần
        /// đầu nhận được `claimNewFormCamera()` là mở.
        func scheduleNewFormCamera() {
            let timer = Timer(timeInterval: 0.8, repeats: false) { [weak self] _ in
                MainActor.assumeIsolated {
                    guard let self, let model = self.model, let button = self.button, button.window != nil, button.isEnabled,
                          ContinuityMenu.shared.isReady, model.claimNewFormCamera() else { return }
                    ContinuityMenu.note("tu mo camera cho don moi")
                    self.nextFirst = .gt
                    button.open(auto: true)
                }
            }
            RunLoop.main.add(timer, forMode: .default)
        }

        func openGTFirst() {
            let timer = Timer(timeInterval: 0.2, repeats: false) { [weak self] _ in
                MainActor.assumeIsolated {
                    guard let self, let button = self.button, button.window != nil, button.isEnabled else { return }
                    self.nextFirst = .gt
                    button.open(auto: false)
                }
            }
            RunLoop.main.add(timer, forMode: .default)
        }

        @objc func press(_ sender: ContinuityButton) {
            guard let model else { return }
            guard model.mode == .map else {
                sender.open(auto: false)
                return
            }
            // Bản đồ không có lô: sang khu Scan (mở lô hôm nay) rồi mới mở camera. Hẹn bằng timer của run loop như
            // `ContinuityScanButton.scheduleAutoOpen`: menu Continuity là một vòng run loop lồng.
            model.setMode(.scan)
            let timer = Timer(timeInterval: 0.5, repeats: false) { [weak sender] _ in
                MainActor.assumeIsolated {
                    guard let sender, sender.window != nil, sender.isEnabled, model.mode == .scan, model.currentBatch != nil else { return }
                    sender.open(auto: false)
                }
            }
            RunLoop.main.add(timer, forMode: .default)
        }
    }

    func makeCoordinator() -> Coordinator { Coordinator() }

    func makeNSView(context: Context) -> ContinuityButton {
        let button = ContinuityButton(frame: .zero)
        button.isBordered = false
        button.title = ""
        button.target = context.coordinator
        button.action = #selector(Coordinator.press(_:))
        button.onReceive = { [weak model] pasteboard in model?.receive(pasteboard: pasteboard) ?? false }
        // Hỏi khu lúc mở chứ không lúc dựng nút: nút ở lại suốt khi đổi khu.
        let coordinator = context.coordinator
        coordinator.button = button
        button.onOpen = { [weak model, weak coordinator] in
            guard let model else { return }
            let first = coordinator?.nextFirst ?? (model.mode == .landForm ? .gt : .gcn)
            coordinator?.nextFirst = nil
            model.noteScanRequested(first: first)
        }
        update(button, context: context)
        return button
    }

    func updateNSView(_ button: ContinuityButton, context: Context) { update(button, context: context) }

    private func update(_ button: ContinuityButton, context: Context) {
        context.coordinator.model = model
        button.isEnabled = context.environment.isEnabled
        button.setAccessibilityLabel(title)
        button.menu = context.coordinator.contextMenu()
        // Chụp đơn mới từ tấm Đọc phiếu (AI đọc phiếu người trước ở nền): nút này mở camera cho mặt trước thẻ người kế tiếp.
        if model.opensNewFormCamera { context.coordinator.scheduleNewFormCamera() }
        // Enter mở camera như nút Chụp GCN của bản trước, chỉ lúc rảnh ở khu Scan: đang gõ đơn, đang đối chiếu tên (Enter là
        // Xác nhận) hay đang ở một bước (thẻ bước có nút mặc định riêng) thì không.
        let idle = model.mode == .scan && model.step == .idle && model.desk == nil && model.multipleRows.isEmpty
            && model.currentCase?.serialStatus != .suggested
        button.keyEquivalent = idle ? "\r" : ""
    }
}

private struct MainWindowWidthKey: EnvironmentKey {
    static let defaultValue: CGFloat = 0
}

extension EnvironmentValues {
    /// Bề rộng cửa sổ chính (`ContentView` đo).
    var mainWindowWidth: CGFloat {
        get { self[MainWindowWidthKey.self] }
        set { self[MainWindowWidthKey.self] = newValue }
    }
}

/// Thanh dưới đứng giữa cửa sổ dù được gắn vào một cột (khung bản đồ): đổi khu thì thanh không nhảy chỗ.
struct WindowCenteredTabBar: View {
    @Environment(\.mainWindowWidth) private var windowWidth

    var body: some View {
        GeometryReader { proxy in
            let frame = proxy.frame(in: .global)
            MainTabBar()
                .frame(width: proxy.size.width, height: proxy.size.height, alignment: .bottom)
                .offset(x: windowWidth > 0 ? windowWidth / 2 - frame.midX : 0)
        }
        .frame(height: MainTabBar.stripHeight)
    }
}

extension View {
    /// Hàng nút nổi trong một viên kính (nút của trang dưới khung xem), cùng kiểu kính với thanh dưới.
    func floatingToolbar() -> some View {
        padding(.horizontal, 10)
            .padding(.vertical, 6)
            .modifier(BarGlass(shape: Capsule()))
            .padding(.horizontal, 10)
            .padding(.vertical, 8)
    }

    /// Chừa dải đáy cho thanh dưới: thanh đáy của cột (tổng số hồ sơ, hàng nút trang) đứng ngay trên thanh, không nằm dưới nó.
    func tabBarClearance() -> some View {
        safeAreaInset(edge: .bottom, spacing: 0) {
            Color.clear.frame(height: MainTabBar.stripHeight).allowsHitTesting(false)
        }
    }
}

/// Nút lún xuống khi đè, bật lại bằng lò xo.
private struct PressScale: ButtonStyle {
    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .scaleEffect(configuration.isPressed ? 0.9 : 1)
            .animation(.spring(response: 0.24, dampingFraction: 0.6), value: configuration.isPressed)
    }
}

/// Kính Liquid Glass trên macOS 26+; macOS 15 dùng nền mờ có viền mảnh và bóng.
struct BarGlass<S: Shape>: ViewModifier {
    let shape: S

    func body(content: Content) -> some View {
        if #available(macOS 26.0, *) {
            content.glassEffect(.regular.interactive(), in: shape)
        } else {
            content
                .background(.regularMaterial, in: shape)
                .overlay(shape.stroke(Color.primary.opacity(0.08), lineWidth: 0.5))
                .shadow(color: .black.opacity(0.15), radius: 12, y: 4)
        }
    }
}
