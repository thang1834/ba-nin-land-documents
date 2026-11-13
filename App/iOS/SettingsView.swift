import AVFoundation
import SmartDocCore
import SwiftUI
import UIKit

/// Khu Cài đặt: chụp, khu Đơn (địa bàn, đọc phiếu bằng AI), nơi lưu (Drive, bản xuất, dung lượng), giao diện và quyền
/// camera, phiên bản và hạn cài đặt. Mỗi dòng một biểu tượng trên ô màu như Cài đặt của iOS, giá trị đang dùng nằm bên
/// phải để khỏi phải mở vào xem; dòng còn thiếu gì thì có dấu cảnh báo.
struct SettingsView: View {
    /// Trang con mở thẳng bằng `DebugTour` (chỉ bản Debug).
    @State private var tourPage = false
    @EnvironmentObject private var model: PhoneModel
    @ObservedObject private var drive = PhoneDrive.shared
    @ObservedObject private var memory = FormMemory.shared
    @ObservedObject private var sync = PhoneSync.shared
    @AppStorage(AppAppearance.key) private var appearance = AppAppearance.system
    @Environment(\.scenePhase) private var scenePhase
    @State private var camera = AVCaptureDevice.authorizationStatus(for: .video)
    @State private var provider = FormAISettings.provider
    @State private var hasAIKey = true
    @State private var used: Int64?

    var body: some View {
        NavigationStack {
            ScrollViewReader { proxy in
            Form {
                captureSection
                formSection
                storageSection.id(DebugTour.middle)
                appSection
                aboutSection.id(DebugTour.end)
            }
            .debugScroll(proxy)
            }
            .tabBarClearance()
            .debugTour("settings") { page in if page != nil { tourPage = true } }
            .navigationDestination(isPresented: $tourPage) { DebugTour.settingsPage }
            .areaTitle("Cài đặt")
            // Về lại từ màn con (đổi khóa, dọn tệp) hay từ Cài đặt của iOS (cấp quyền camera): đọc lại giá trị.
            .onAppear(perform: refresh)
            .onChange(of: scenePhase) { _, phase in if phase == .active { refresh() } }
        }
    }

    private func refresh() {
        camera = AVCaptureDevice.authorizationStatus(for: .video)
        provider = FormAISettings.provider
        hasAIKey = !FormAIKeys.key(for: provider).isEmpty
        let lots = Dictionary(model.batches.map { ($0.id, $0.isLandForm) }, uniquingKeysWith: { first, _ in first })
        Task { used = await StorageUsage.measure(lots: lots).total }
    }

    // MARK: Chụp

    private var captureSection: some View {
        Section {
            Toggle(isOn: $model.autoEnhance) {
                SettingsLabel("Làm rõ khi chụp", symbol: "wand.and.stars", tint: .purple)
            }
            Toggle(isOn: $model.autoSort) {
                SettingsLabel("Tự xếp thẻ vào GT", symbol: "person.text.rectangle", tint: .blue)
            }
        } header: {
            Text("Chụp")
        } footer: {
            Text("Thẻ căn cước tự vào GT, tờ giấy vào GCN theo ảnh vừa chụp.")
        }
    }

    // MARK: Đơn đất đai

    private var formSection: some View {
        Section("Đơn đất đai") {
            NavigationLink { FormSettingsView(part: .localities).tabBarClearance() } label: {
                SettingsValueRow("Địa bàn", symbol: "mappin.and.ellipse", tint: .green,
                                 value: memory.locality.map { $0.title.isEmpty ? "Chưa đặt tên" : $0.title } ?? "Chưa có",
                                 warning: localityProblem)
            }
            NavigationLink { FormSettingsView(part: .ai).tabBarClearance() } label: {
                SettingsValueRow("Đọc phiếu bằng AI", symbol: "sparkles", tint: .pink,
                                 value: hasAIKey ? provider.title : "Chưa có khóa",
                                 warning: hasAIKey ? nil : "Chưa có khóa API")
            }
        }
    }

    /// Địa bàn đang dùng còn thiếu gì cho dòng Kính gửi và mã hồ sơ.
    private var localityProblem: String? {
        guard let locality = memory.locality else { return "Chưa có địa bàn" }
        return locality.communeCode.filter(\.isNumber).count == 5 ? nil : "Chưa có mã xã"
    }

    // MARK: Lưu trữ

    private var storageSection: some View {
        Section("Lưu trữ") {
            // Lô đơn và lô quét cùng đồng bộ với Mac: đứng với Drive ở mục Lưu trữ.
            NavigationLink { PhoneSyncView().tabBarClearance() } label: {
                SettingsValueRow("Đồng bộ với Mac", symbol: "arrow.triangle.2.circlepath", tint: .indigo,
                                 value: sync.summary, warning: sync.problem?.action)
            }
            NavigationLink { DriveSettingsView().tabBarClearance() } label: {
                SettingsValueRow("Google Drive", symbol: "cloud.fill", tint: .teal,
                                 value: drive.account == nil ? "Chưa đăng nhập" : drive.folderName ?? "Chưa chọn thư mục")
            }
            Button(action: StorageUsage.openExports) {
                SettingsValueRow("Bản xuất trong Tệp", symbol: "folder.fill", tint: .blue, leavesApp: true)
            }
            .accessibilityHint("Mở app Tệp ở thư mục SmartDoc")
            NavigationLink { StorageView().tabBarClearance() } label: {
                SettingsValueRow("Dung lượng", symbol: "internaldrive.fill", tint: .gray,
                                 value: used.map(StorageUsage.text) ?? "")
            }
        }
    }

    // MARK: Ứng dụng

    private var appSection: some View {
        Section("Ứng dụng") {
            Picker(selection: $appearance) {
                ForEach(AppAppearance.allCases) { Text($0.title).tag($0) }
            } label: {
                SettingsLabel("Giao diện", symbol: "circle.lefthalf.filled", tint: .indigo)
            }
            Button(action: Self.openSystemSettings) {
                SettingsValueRow("Camera", symbol: "camera.fill", tint: .gray, value: cameraText,
                                 warning: cameraBlocked ? "Camera bị chặn" : nil, leavesApp: true)
            }
            .accessibilityHint("Mở Cài đặt của iOS cho SmartDoc")
        }
    }

    private var cameraBlocked: Bool { camera == .denied || camera == .restricted }

    private var cameraText: String {
        switch camera {
        case .authorized: "Đã cho phép"
        case .denied, .restricted: "Bị chặn"
        default: "Chưa hỏi"
        }
    }

    static func openSystemSettings() {
        guard let url = URL(string: UIApplication.openSettingsURLString) else { return }
        UIApplication.shared.open(url)
    }

    // MARK: Phiên bản

    private var aboutSection: some View {
        Section {
            SettingsValueRow("Phiên bản", symbol: "info.circle.fill", tint: .gray, value: Self.version)
            if let expiry = InstallProfile.expiry {
                let soon = expiry.timeIntervalSinceNow < InstallProfile.renewWindow
                SettingsValueRow("Hạn cài đặt", symbol: "calendar.badge.clock", tint: .orange,
                                 value: InstallProfile.text(expiry), warning: soon ? "Sắp hết hạn cài đặt" : nil)
            }
        } footer: {
            if InstallProfile.expiry != nil {
                Text("Mac tự cài lại trong 2 ngày trước hạn khi iPhone mở khóa và cùng Wi‑Fi.")
            }
        }
    }

    static var version: String {
        let info = Bundle.main.infoDictionary
        let short = info?["CFBundleShortVersionString"] as? String ?? "?"
        let build = info?["CFBundleVersion"] as? String ?? "?"
        return "\(short) (\(build))"
    }
}

// MARK: - Dòng cài đặt

/// Biểu tượng trắng trên ô màu bo góc, như Cài đặt của iOS.
struct SettingsIcon: View {
    let symbol: String
    let tint: Color

    var body: some View {
        Image(systemName: symbol)
            .font(.system(size: 15, weight: .semibold))
            .foregroundStyle(.white)
            .frame(width: 29, height: 29)
            .background(tint.gradient, in: RoundedRectangle(cornerRadius: 7, style: .continuous))
            .accessibilityHidden(true)
    }
}

/// Tên dòng kèm biểu tượng màu; dùng làm nhãn cho Toggle, Picker.
struct SettingsLabel: View {
    let title: String
    let symbol: String
    let tint: Color

    init(_ title: String, symbol: String, tint: Color) {
        self.title = title
        self.symbol = symbol
        self.tint = tint
    }

    var body: some View {
        Label {
            // Màu chữ thường, kể cả khi dòng là nút (nút trong danh sách tô chữ màu nhấn, `.primary` cũng thành màu nhấn).
            Text(title).foregroundStyle(Color.primary)
        } icon: {
            SettingsIcon(symbol: symbol, tint: tint)
        }
    }
}

/// Dòng có giá trị đang dùng bên phải (chữ phụ), dấu cảnh báo khi còn thiếu, mũi tên chéo khi bấm vào là rời app.
struct SettingsValueRow: View {
    let title: String
    let symbol: String
    let tint: Color
    var value = ""
    var warning: String?
    var leavesApp = false

    init(_ title: String, symbol: String, tint: Color, value: String = "", warning: String? = nil, leavesApp: Bool = false) {
        self.title = title
        self.symbol = symbol
        self.tint = tint
        self.value = value
        self.warning = warning
        self.leavesApp = leavesApp
    }

    var body: some View {
        LabeledContent {
            HStack(spacing: 6) {
                if let warning { FormWarningMark(label: warning) }
                if !value.isEmpty {
                    Text(value).lineLimit(1).truncationMode(.middle).foregroundStyle(Color.secondary)
                }
                if leavesApp {
                    Image(systemName: "arrow.up.forward")
                        .font(.footnote.weight(.semibold))
                        .foregroundStyle(.tertiary)
                        .accessibilityHidden(true)
                }
            }
        } label: {
            SettingsLabel(title, symbol: symbol, tint: tint)
        }
    }
}

// MARK: - Giao diện

/// Sáng, tối hay theo máy. Đặt trên cửa sổ (không qua `preferredColorScheme`, vì về lại "Theo máy" thì cách đó không đổi
/// ngay); màn camera vẫn luôn tối.
enum AppAppearance: String, CaseIterable, Identifiable {
    case system, light, dark

    static let key = "appearance"

    var id: Self { self }

    var title: String {
        switch self {
        case .system: "Theo máy"
        case .light: "Sáng"
        case .dark: "Tối"
        }
    }

    var style: UIUserInterfaceStyle {
        switch self {
        case .system: .unspecified
        case .light: .light
        case .dark: .dark
        }
    }

    @MainActor static func apply(_ value: AppAppearance) {
        for case let scene as UIWindowScene in UIApplication.shared.connectedScenes {
            for window in scene.windows { window.overrideUserInterfaceStyle = value.style }
        }
    }
}

// MARK: - Hạn cài đặt

/// Hạn của hồ sơ cài đặt đi kèm app. Apple ID miễn phí ký 7 ngày, hết hạn là app không mở được tới khi Mac cài lại. Nil
/// trên Simulator và bản không kèm hồ sơ.
enum InstallProfile {
    /// Script cài trên Mac cài lại khi còn dưới chừng này (`RENEW_BEFORE` của `scripts/iphone-install.sh`).
    static let renewWindow: TimeInterval = 48 * 3600

    static let expiry: Date? = {
        guard let url = Bundle.main.url(forResource: "embedded", withExtension: "mobileprovision"),
              let data = try? Data(contentsOf: url) else { return nil }
        return expiry(inProfile: data)
    }()

    /// Hồ sơ là plist bọc trong chữ ký CMS: lấy đoạn plist ở giữa rồi đọc `ExpirationDate`.
    static func expiry(inProfile data: Data) -> Date? {
        guard let start = data.range(of: Data("<?xml".utf8)),
              let end = data.range(of: Data("</plist>".utf8), in: start.lowerBound..<data.endIndex),
              let plist = try? PropertyListSerialization.propertyList(from: data.subdata(in: start.lowerBound..<end.upperBound),
                                                                       format: nil) as? [String: Any]
        else { return nil }
        return plist["ExpirationDate"] as? Date
    }

    /// "19/11 · còn 6 ngày"; ngày cuối thì đếm giờ.
    static func text(_ expiry: Date, now: Date = Date()) -> String {
        let formatter = DateFormatter()
        formatter.locale = Locale(identifier: "vi_VN")
        formatter.dateFormat = "dd/MM"
        let left = expiry.timeIntervalSince(now)
        if left <= 0 { return "Đã hết hạn" }
        let days = Int(left / 86_400)
        let remain = days >= 1 ? "còn \(days) ngày" : "còn \(max(1, Int(left / 3600))) giờ"
        return "\(formatter.string(from: expiry)) · \(remain)"
    }
}
