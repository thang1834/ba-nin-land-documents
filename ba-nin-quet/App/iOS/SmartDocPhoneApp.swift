import SmartDocCore
import SwiftUI

@main
struct SmartDocPhoneApp: App {
    @StateObject private var model = PhoneModel.shared
    /// Hướng màn hình cho phép đổi lúc chạy (khung ký khóa ngang).
    @UIApplicationDelegateAdaptor(PhoneAppDelegate.self) private var appDelegate

    init() {
        // Trước khi khu Đơn đọc địa bàn.
        MacSettingsImport.run()
        // Thẻ Dynamic Island của lần chạy trước (app bị tắt giữa chừng) không còn ai cập nhật.
        LiveJob.endLeftovers()
        // Lượt nền tự tải lên Drive sau 18:00: iOS đòi đăng ký trước khi app mở xong.
        PhoneDriveAuto.register()
        // iOS chỉ nhận đăng ký việc nền trước khi app khởi động xong.
        PhoneSyncBackground.register()
        // Lối tắt (nút Tác vụ, Trung tâm điều khiển, Spotlight…) mở app vào thẳng camera; app vừa được mở bằng lối tắt thì
        // việc chờ sẵn trong hộp được làm ngay đây.
        PhoneShortcutInbox.attach { QuickActions.shared.run($0) }
        // Nạp sẵn mô hình Vision ở nền ngay khi mở app: trang chụp đầu không phải chờ nạp.
        VisionWarmUp.start()
        #if DEBUG
        LiveJobDemo.runIfAsked()
        // Thử lối tắt trên máy ảo (không bấm được nút Tác vụ): SIMCTL_CHILD_SMARTDOC_SHORTCUT=scan|cardForm.
        if let raw = ProcessInfo.processInfo.environment["SMARTDOC_SHORTCUT"], let shortcut = PhoneShortcut(rawValue: raw) {
            PhoneShortcutInbox.post(shortcut)
        }
        #endif
    }

    var body: some Scene {
        WindowGroup {
            RootView()
                .environmentObject(model)
        }
    }
}

/// Các khu như bản Mac: Scan (quét GCN, GT hằng ngày, tìm hồ sơ), Đơn đăng ký đất đai, Bản đồ, Cài đặt.
/// Camera phủ toàn màn hình khi có đợt chụp.
///
/// Thanh tab của hệ thống được ẩn, thay bằng `FloatingTabBar` nổi trên nội dung (nút chụp tròn ở giữa).
/// Mỗi khu chừa đáy cho thanh (`floatingTabBarSpace`); bàn phím mở hay đang chọn nhiều thì thanh ẩn và thôi chừa. Khu đang
/// mở nằm ở `QuickActions`, vì các việc chụp và nhập có lúc phải đổi khu.
struct RootView: View {
    @EnvironmentObject private var model: PhoneModel
    @ObservedObject private var drive = PhoneDrive.shared
    @ObservedObject private var actions = QuickActions.shared
    @ObservedObject private var bar = TabBarState.shared
    @AppStorage(AppAppearance.key) private var appearance = AppAppearance.system
    @AppStorage(AppTheme.key) private var theme = AppTheme.christmas
    @Environment(\.scenePhase) private var scenePhase

    var body: some View {
        TabView(selection: $actions.tab) {
            Tab(value: AppTab.scan) { area(LotListView()) }
            Tab(value: AppTab.forms) { area(FormListView()) }
            Tab(value: AppTab.map) { area(MapListView()) }
            Tab(value: AppTab.settings) { area(SettingsView()) }
        }
        .overlay(alignment: .bottom) {
            if bar.visible {
                FloatingTabBar(selection: $actions.tab)
                    .transition(.move(edge: .bottom).combined(with: .opacity))
            }
        }
        .quickActionPickers()
        // Màu nhấn của chủ đề cho cả app: SwiftUI theo `.tint`, phần UIKit (hộp hỏi, menu) theo màu nhấn của cửa sổ.
        .tint(theme.accent)
        .onAppear {
            AppAppearance.apply(appearance)
            AppTheme.apply(theme)
        }
        .onChange(of: appearance) { _, value in AppAppearance.apply(value) }
        .onChange(of: theme) { _, value in
            AppTheme.apply(value)
            AppTheme.applyIcon(value)
        }
        // Dòng báo ở trên cùng như thông báo của iOS.
        .overlay(alignment: .top) { BannerView().padding(.top, 4) }
        // Rung như thông báo của iOS: xong việc (xuất, in, tải lên) rung nhẹ, lỗi rung báo lỗi; dòng báo thường thì im.
        .sensoryFeedback(trigger: model.banner) { _, banner in banner?.tone.feedback }
        .modifier(DrivePresenter())
        // PDF mở bằng Bá Nin Quét từ app khác: đơn có sẵn vào khu Đơn, PDF khác thành hồ sơ mới của lô quét hôm nay. Mã QR ghép
        // trên Mac (`smartdoc-sync://pair…`) quét bằng app Camera: ghép với Mac đó rồi đồng bộ ngay, như nút quét trong
        // Cài đặt › Đồng bộ với Mac.
        .onOpenURL { url in
            // Chạm vào thẻ Dynamic Island / màn khóa của một việc: về khu của việc đó.
            if let kind = JobActivityAttributes.Kind(link: url) {
                actions.tab = kind.area
                return
            }
            if url.scheme?.lowercased() == FormSync.pairScheme {
                if !PhoneSync.shared.pair(link: url) {
                    model.say("Mã QR này không ghép được. Quét lại mã trên Mac.", tone: .problem)
                }
                return
            }
            Task { if let area = await PhoneImports.shared.receive(url) { actions.tab = area } }
        }
        // Đồng bộ với Mac khi app ra trước, đều đặn khi đang mở; xuống nền thì xin iOS lượt nền (`PhoneSyncBackground`).
        .onChange(of: scenePhase, initial: true) { _, phase in
            PhoneSync.shared.scene(phase)
            // Tự tải lên Drive sau 18:00: mở app thì chạy bù mốc đã qua, xuống nền thì hẹn lượt nền.
            PhoneDriveAuto.shared.scene(phase)
            // Icon Giáng sinh, Tết hay thường theo chủ đề; chờ app hoạt động hẳn, iOS mới nhận đổi icon.
            if phase == .active {
                Task {
                    try? await Task.sleep(for: .milliseconds(600))
                    AppTheme.applyIcon(theme)
                }
            }
        }
        .fullScreenCover(isPresented: Binding(get: { model.desk != nil }, set: { if !$0 { model.closeCamera() } })) {
            // Nền trong: vuốt màn chụp xuống thì thấy app phía sau, như đóng ảnh trong app Ảnh.
            if let desk = model.desk { CameraScreen(session: desk).presentationBackground(.clear) }
        }
    }

    /// Trang chưa lưu và tiến độ tải lên Drive nổi ngay trên thanh dưới của khu đang mở (vùng an toàn của khu đã chừa thanh,
    /// và bàn phím khi đang gõ).
    private func area(_ content: some View) -> some View {
        content
            .floatingTabBarSpace(bar.visible ? FloatingTabBar.clearance : 0)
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

extension Banner.Tone {
    /// Kiểu rung khi dòng báo hiện; nil là không rung.
    var feedback: SensoryFeedback? {
        switch self {
        case .info: nil
        case .done: .success
        case .problem: .error
        }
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
