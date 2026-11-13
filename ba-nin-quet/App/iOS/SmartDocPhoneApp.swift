import SmartDocCore
import SwiftUI

@main
struct SmartDocPhoneApp: App {
    @StateObject private var model = PhoneModel.shared

    init() {
        // Trước khi khu Đơn đọc địa bàn.
        MacSettingsImport.run()
        // Thẻ Dynamic Island của lần chạy trước (app bị tắt giữa chừng) không còn ai cập nhật.
        LiveJob.endLeftovers()
        #if DEBUG
        LiveJobDemo.runIfAsked()
        #endif
    }

    var body: some Scene {
        WindowGroup {
            RootView()
                .environmentObject(model)
        }
    }
}

/// Các khu như bản Mac: Trang chủ (quét GCN, GT hằng ngày), Đơn đăng ký đất đai, Bản đồ, Cài đặt, cùng tab Tìm hồ sơ.
/// Camera phủ toàn màn hình khi có đợt chụp.
///
/// Thanh tab của hệ thống (Liquid Glass trên iOS 26+); nút chụp nằm trên thanh điều hướng của từng khu. Khu đang mở nằm ở
/// `QuickActions`, vì các việc chụp và nhập có lúc phải đổi khu.
struct RootView: View {
    @EnvironmentObject private var model: PhoneModel
    @ObservedObject private var drive = PhoneDrive.shared
    @ObservedObject private var actions = QuickActions.shared
    @AppStorage(AppAppearance.key) private var appearance = AppAppearance.system
    @Environment(\.scenePhase) private var scenePhase

    var body: some View {
        TabView(selection: $actions.tab) {
            Tab(AppTab.scan.title, systemImage: AppTab.scan.icon, value: AppTab.scan) { area(HomeView()) }
            Tab(AppTab.forms.title, systemImage: AppTab.forms.icon, value: AppTab.forms) { area(FormListView()) }
            Tab(AppTab.map.title, systemImage: AppTab.map.icon, value: AppTab.map) { area(MapListView()) }
            Tab(AppTab.settings.title, systemImage: AppTab.settings.icon, value: AppTab.settings) { area(SettingsView()) }
            Tab(value: AppTab.search, role: .search) { area(SearchTab()) }
        }
        .searchTabOpensField()
        .quickActionPickers()
        .onAppear { AppAppearance.apply(appearance) }
        .onChange(of: appearance) { _, value in AppAppearance.apply(value) }
        // Dòng báo ở trên cùng như thông báo của iOS.
        .overlay(alignment: .top) { BannerView().padding(.top, 4) }
        .modifier(DrivePresenter())
        // PDF mở bằng Bá Nin Quét từ app khác: đơn có sẵn vào khu Đơn, PDF khác thành hồ sơ mới của lô quét hôm nay. Mã QR ghép
        // trên Mac (`smartdoc-sync://pair…`) quét bằng app Camera: ghép với Mac đó rồi đồng bộ ngay, như nút quét trong
        // Cài đặt › Đồng bộ với Mac.
        .onOpenURL { url in
            if url.scheme?.lowercased() == FormSync.pairScheme {
                if !PhoneSync.shared.pair(link: url) {
                    model.say("Mã QR này không ghép được. Quét lại mã trên Mac.", tone: .problem)
                }
                return
            }
            Task { if let area = await PhoneImports.shared.receive(url) { actions.tab = area } }
        }
        // Đồng bộ đơn với Mac khi app ra trước, đều đặn khi đang mở; xuống nền thì thôi.
        .onChange(of: scenePhase, initial: true) { _, phase in PhoneSync.shared.scene(phase) }
        .fullScreenCover(isPresented: Binding(get: { model.desk != nil }, set: { if !$0 { model.closeCamera() } })) {
            if let desk = model.desk { CameraScreen(session: desk) }
        }
    }

    /// Trang chưa lưu và tiến độ tải lên Drive nổi ngay trên thanh tab của khu đang mở (vùng an toàn của tab đã trừ thanh
    /// tab, và bàn phím khi đang gõ).
    private func area(_ content: some View) -> some View {
        content
            .overlay(alignment: .bottom) {
                VStack(spacing: 8) {
                    UnsavedShotsBar()
                    DriveProgressBar()
                }
                .padding(.bottom, 8)
                .animation(.default, value: drive.uploading)
            }
    }
}

/// Tab Tìm: tìm hồ sơ quét trong mọi lô (seri, tên người), mở hồ sơ ngay trong tab.
private struct SearchTab: View {
    var body: some View {
        NavigationStack {
            HomeSearchView()
                .navigationDestination(for: LotCaseRoute.self) { CaseView(batchID: $0.batchID, caseID: $0.caseID) }
        }
        // Màn hồ sơ mở từ kết quả tìm cũng chọn được GT dùng lại.
        .gtReuseHost()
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
