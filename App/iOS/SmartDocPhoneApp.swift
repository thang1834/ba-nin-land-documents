import SmartDocCore
import SwiftUI

@main
struct SmartDocPhoneApp: App {
    @StateObject private var model = PhoneModel.shared

    var body: some Scene {
        WindowGroup {
            RootView()
                .environmentObject(model)
        }
    }
}

/// Hai khu như bản Mac: Quét (GCN, GT hằng ngày) và Đơn đăng ký đất đai, cùng Cài đặt. Camera phủ toàn màn hình khi có đợt chụp.
struct RootView: View {
    @EnvironmentObject private var model: PhoneModel

    var body: some View {
        TabView {
            Tab("Quét", systemImage: "doc.viewfinder") {
                LotListView()
            }
            Tab("Đơn", systemImage: "doc.text") {
                FormListView()
            }
            Tab("Cài đặt", systemImage: "gearshape") {
                SettingsView()
            }
        }
        .overlay(alignment: .bottom) { BannerView() }
        .fullScreenCover(isPresented: Binding(get: { model.desk != nil }, set: { if !$0 { model.closeCamera() } })) {
            if let desk = model.desk { CameraScreen(session: desk) }
        }
    }
}

/// Dòng báo nổi phía trên thanh tab, tự ẩn sau vài giây; chạm để ẩn ngay.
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
                .padding(.bottom, 64)
                .onTapGesture { model.banner = nil }
                .task(id: banner.id) {
                    try? await Task.sleep(for: .seconds(banner.tone == .problem ? 6 : 3))
                    if model.banner?.id == banner.id { model.banner = nil }
                }
                .transition(.move(edge: .bottom).combined(with: .opacity))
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
