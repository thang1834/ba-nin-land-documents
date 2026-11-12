import SmartDocCore
import SwiftUI

@main
struct SmartDocPhoneApp: App {
    @StateObject private var model = PhoneModel.shared

    init() {
        // Trước khi khu Đơn đọc địa bàn.
        MacSettingsImport.run()
    }

    var body: some Scene {
        WindowGroup {
            RootView()
                .environmentObject(model)
        }
    }
}

/// Hai khu như bản Mac: Quét (GCN, GT hằng ngày) và Đơn đăng ký đất đai, cùng Cài đặt. Camera phủ toàn màn hình khi có đợt chụp.
///
/// Thanh tab của hệ thống được ẩn, thay bằng `FloatingTabBar` nổi trên nội dung; danh sách cuộn được ra sau thanh. Bàn phím
/// mở thì thanh ẩn đi để không chắn ô đang gõ.
struct RootView: View {
    @EnvironmentObject private var model: PhoneModel
    @ObservedObject private var drive = PhoneDrive.shared
    @State private var tab: AppTab = .scan
    @State private var typing = false

    var body: some View {
        TabView(selection: $tab) {
            Tab(value: AppTab.scan) { area(LotListView()) }
            Tab(value: AppTab.forms) { area(FormListView()) }
            Tab(value: AppTab.map) { area(MapListView()) }
            Tab(value: AppTab.settings) { area(SettingsView()) }
        }
        .overlay(alignment: .bottom) {
            if !typing { FloatingTabBar(selection: $tab) }
        }
        .onReceive(NotificationCenter.default.publisher(for: UIResponder.keyboardWillShowNotification)) { _ in typing = true }
        .onReceive(NotificationCenter.default.publisher(for: UIResponder.keyboardWillHideNotification)) { _ in typing = false }
        .overlay(alignment: .bottom) {
            VStack(spacing: 8) {
                UnsavedShotsBar()
                DriveProgressBar()
            }
            .padding(.bottom, typing ? 8 : FloatingTabBar.height + 10)
            .animation(.default, value: drive.uploading)
        }
        // Dòng báo ở trên cùng như thông báo của iOS: dưới đáy đã có thanh tab nổi và nút camera nổi.
        .overlay(alignment: .top) { BannerView().padding(.top, 4) }
        .modifier(DrivePresenter())
        // PDF mở bằng SmartDoc từ app khác: đơn có sẵn vào khu Đơn, PDF khác thành hồ sơ mới của lô quét hôm nay.
        .onOpenURL { url in
            Task { if let area = await PhoneImports.shared.receive(url) { tab = area } }
        }
        .fullScreenCover(isPresented: Binding(get: { model.desk != nil }, set: { if !$0 { model.closeCamera() } })) {
            if let desk = model.desk { CameraScreen(session: desk) }
        }
    }

    /// Ẩn thanh tab hệ thống; từng màn tự chừa chỗ cho thanh nổi bằng `tabBarClearance()` theo chiều cao truyền xuống.
    private func area(_ content: some View) -> some View {
        content
            .toolbar(.hidden, for: .tabBar)
            .environment(\.tabBarClearance, typing ? 0 : FloatingTabBar.height)
    }
}

/// Dòng báo nổi ở đầu màn hình, tự ẩn sau vài giây; chạm để ẩn ngay.
struct BannerView: View {
    @EnvironmentObject private var model: PhoneModel

    var body: some View {
        if let banner = model.banner {
            Label(banner.text, systemImage: icon(banner.tone))
                .font(.callout)
                .padding(.horizontal, 14)
                .padding(.vertical, 10)
                .background(.regularMaterial, in: Capsule())
                .padding(.horizontal, 16)
                .onTapGesture { model.banner = nil }
                .task(id: banner.id) {
                    try? await Task.sleep(for: .seconds(banner.tone == .problem ? 6 : 3))
                    if model.banner?.id == banner.id { model.banner = nil }
                }
                .transition(.move(edge: .top).combined(with: .opacity))
                .animation(.default, value: banner.id)
        }
    }

    private func icon(_ tone: Banner.Tone) -> String {
        switch tone {
        case .info: "info.circle"
        case .done: "checkmark.circle"
        case .problem: "exclamationmark.triangle"
        }
    }
}
