import AVFoundation
import SmartDocCore
import SwiftUI
import UIKit

/// Khu Cài đặt, xếp như Cài đặt của iOS: trên cùng là tài khoản Google Drive (chỗ thẻ Tài khoản Apple), dòng "Có bản cập
/// nhật phần mềm" khi Mac có bản mới, rồi kết nối (Đồng bộ với Mac), các mục chung (Chung, Camera, Giao diện), cuối là việc
/// làm đơn (Địa bàn, Đọc phiếu bằng AI). Việc ít dùng nằm trong trang con như iOS: Chung gom Giới thiệu, Cập nhật phần mềm,
/// Dung lượng, bản xuất, lô cũ; Giao diện gom sáng / tối và chủ đề. Trang gốc không có tiêu đề nhóm; mỗi dòng một biểu tượng
/// trên ô màu, giá trị đang dùng bên phải; dòng nào (hay trang con của nó) còn thiếu gì thì có dấu cảnh báo.
struct SettingsView: View {
    /// Trang con mở thẳng bằng `DebugTour` (chỉ bản Debug).
    @State private var tourPage = false
    @ObservedObject private var drive = PhoneDrive.shared
    @ObservedObject private var memory = FormMemory.shared
    @ObservedObject private var sync = PhoneSync.shared
    @ObservedObject private var update = PhoneUpdate.shared
    @ObservedObject private var central = CentralServer.shared
    @AppStorage(AppAppearance.key) private var appearance = AppAppearance.system
    @AppStorage(AppTheme.key) private var theme = AppTheme.christmas
    @Environment(\.scenePhase) private var scenePhase
    @State private var camera = AVCaptureDevice.authorizationStatus(for: .video)
    @State private var provider = FormAISettings.provider
    @State private var hasAIKey = true

    var body: some View {
        NavigationStack {
            ScrollViewReader { proxy in
            Form {
                accountSection
                // Như iOS báo "Có bản cập nhật phần mềm" ngay dưới thẻ tài khoản.
                if update.available != nil { updateBanner }
                Section {
                    syncRow
                    centralRow
                }
                generalSection.id(DebugTour.middle)
                formSection.id(DebugTour.end)
            }
            .debugScroll(proxy)
            }
            .debugTour("settings") { page in if page != nil { tourPage = true } }
            .navigationDestination(isPresented: $tourPage) { DebugTour.settingsPage }
            .areaTitle("Cài đặt")
            // Trang gốc không có ô tìm hay nút nào trên thanh: ẩn hẳn thanh cho thẻ tài khoản lên sát trên, không để một dải
            // trống. Trang con vẫn có thanh với nút quay lại.
            .toolbar(.hidden, for: .navigationBar)
            // Về lại từ màn con (đổi khóa) hay từ Cài đặt của iOS (cấp quyền camera): đọc lại giá trị.
            .onAppear(perform: refresh)
            .onChange(of: scenePhase) { _, phase in if phase == .active { refresh() } }
        }
    }

    private func refresh() {
        camera = AVCaptureDevice.authorizationStatus(for: .video)
        provider = FormAISettings.provider
        hasAIKey = !FormAIKeys.key(for: provider).isEmpty
    }

    // MARK: Tài khoản

    /// Thẻ tài khoản Google Drive, chỗ thẻ Tài khoản Apple của iOS: ảnh chữ cái đầu, tài khoản, thư mục gốc.
    private var accountSection: some View {
        Section {
            NavigationLink { DriveSettingsView() } label: {
                HStack(spacing: 14) {
                    avatar
                    VStack(alignment: .leading, spacing: 3) {
                        Text(drive.account ?? "Đăng nhập Google Drive")
                            .font(.title3.weight(.semibold))
                            .lineLimit(1)
                            .truncationMode(.middle)
                            .foregroundStyle(Color.primary)
                        if let accountDetail {
                            Text(accountDetail)
                                .font(.footnote)
                                .foregroundStyle(.secondary)
                                .lineLimit(1)
                        }
                    }
                }
                .padding(.vertical, 4)
            }
        }
    }

    /// Thư mục gốc dưới tài khoản; chưa đăng nhập thì không có dòng phụ.
    private var accountDetail: String? {
        guard drive.account != nil else { return nil }
        return "Google Drive · " + (drive.folderName ?? "Chưa chọn thư mục gốc")
    }

    private var avatar: some View {
        Group {
            if let first = drive.account?.first {
                Text(String(first).uppercased())
                    .font(.system(size: 26, weight: .semibold))
                    .foregroundStyle(.white)
                    .frame(width: 56, height: 56)
                    .background(Color.teal.gradient, in: Circle())
            } else {
                Image(systemName: "person.crop.circle.fill")
                    .font(.system(size: 56))
                    .foregroundStyle(Color(uiColor: .systemGray3))
            }
        }
        .accessibilityHidden(true)
    }

    private var updateBanner: some View {
        Section {
            NavigationLink { SoftwareUpdateView() } label: {
                LabeledContent {
                    UpdateBadge()
                } label: {
                    Text("Có bản cập nhật phần mềm").foregroundStyle(Color.primary)
                }
            }
        }
    }

    // MARK: Kết nối

    private var syncRow: some View {
        NavigationLink { PhoneSyncView() } label: {
            SettingsValueRow("Đồng bộ với Mac", symbol: "arrow.triangle.2.circlepath", tint: .indigo,
                             value: sync.summary, warning: sync.problem?.action)
        }
    }

    /// Máy chủ trung tâm Bá Nin: ghép, địa bàn, lấy bản đồ.
    private var centralRow: some View {
        NavigationLink { CentralServerView() } label: {
            SettingsValueRow("Máy chủ Bá Nin", symbol: "server.rack", tint: .teal,
                             value: central.account == nil ? "Chưa ghép" : central.summary)
        }
    }

    // MARK: Chung, Camera, Giao diện

    private var generalSection: some View {
        Section {
            NavigationLink { GeneralSettingsPage() } label: {
                LabeledContent {
                    HStack(spacing: 6) {
                        if InstallProfile.expiresSoon { FormWarningMark(label: "Sắp hết hạn cài đặt") }
                        if update.available != nil { UpdateBadge() }
                    }
                } label: {
                    SettingsLabel("Chung", symbol: "gear", tint: .gray)
                }
            }
            // Ảnh chụp luôn tự cắt theo giấy và tự làm rõ theo loại giấy, không có công tắc; dòng này chỉ còn quyền camera.
            Button(action: Self.openSystemSettings) {
                SettingsValueRow("Camera", symbol: "camera.fill", tint: .gray, value: cameraText,
                                 warning: cameraBlocked ? "Camera bị chặn" : nil, leavesApp: true)
            }
            .accessibilityHint("Mở Cài đặt của iOS cho Bá Nin Quét")
            NavigationLink { DisplaySettingsPage() } label: {
                SettingsValueRow("Giao diện", symbol: "sun.max.fill", tint: .blue,
                                 value: "\(appearance.title) · \(theme.title)")
            }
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

    // MARK: Đơn đất đai

    private var formSection: some View {
        Section {
            NavigationLink { FormSettingsView(part: .localities) } label: {
                SettingsValueRow("Địa bàn", symbol: "mappin.and.ellipse", tint: .green,
                                 value: memory.locality.map { $0.title.isEmpty ? "Chưa đặt tên" : $0.title } ?? "Chưa có",
                                 warning: localityProblem)
            }
            NavigationLink { FormSettingsView(part: .ai) } label: {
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
}

// MARK: - Chung

/// Trang Chung, như Cài đặt › Cài đặt chung của iOS: Giới thiệu và Cập nhật phần mềm; dung lượng và bản xuất; lô cũ (kiểm
/// tra, nhập dữ liệu cũ, xem dữ liệu đã nhập — việc ít dùng, bảng Tệp và bảng kết quả do gốc app mở, `quickActionPickers`).
struct GeneralSettingsPage: View {
    @EnvironmentObject private var model: PhoneModel
    @ObservedObject private var update = PhoneUpdate.shared
    @ObservedObject private var imports = PhoneImports.shared
    @State private var used: Int64?

    var body: some View {
        Form {
            Section {
                NavigationLink("Giới thiệu") { AboutPage() }
                NavigationLink { SoftwareUpdateView() } label: {
                    LabeledContent("Cập nhật phần mềm") {
                        if update.available != nil { UpdateBadge() }
                    }
                }
            }
            Section {
                NavigationLink { StorageView() } label: {
                    LabeledContent("Dung lượng", value: used.map(StorageUsage.text) ?? "")
                }
                Button(action: StorageUsage.openExports) {
                    LabeledContent {
                        Image(systemName: "arrow.up.forward").font(.footnote.weight(.semibold)).foregroundStyle(.tertiary)
                    } label: {
                        Text("Bản xuất trong Tệp").foregroundStyle(Color.primary)
                    }
                }
                .accessibilityHint("Mở app Tệp ở thư mục Bá Nin Quét")
            }
            Section {
                Button { QuickActions.shared.pick(.oldLot) } label: {
                    ActionRow("Kiểm tra lô cũ", value: imports.opening ? "Đang mở…" : "")
                }
                .disabled(imports.opening || imports.libraryProgress != nil)
                Button { QuickActions.shared.pick(.oldData) } label: {
                    ActionRow("Nhập dữ liệu cũ", value: imports.libraryProgress.map { "\(Int($0 * 100))%" } ?? "")
                }
                .disabled(imports.opening || imports.libraryProgress != nil)
                if !imports.libraryLots.isEmpty {
                    Button { imports.sheet = .library } label: {
                        ActionRow("Dữ liệu đã nhập", value: "\(imports.libraryLots.count) lô")
                    }
                }
            } header: {
                Text("Lô cũ")
            }
        }
        .navigationTitle("Chung")
        .navigationBarTitleDisplayMode(.inline)
        .task {
            let lots = Dictionary(model.batches.map { ($0.id, $0.isLandForm) }, uniquingKeysWith: { first, _ in first })
            used = await StorageUsage.measure(lots: lots).total
        }
    }
}

/// Dòng bấm để làm một việc (mở bảng Tệp, bảng kết quả): chữ thường như các dòng của Cài đặt iOS, không tô màu nhấn (đỏ của
/// chủ đề Giáng sinh, Tết trông như nút xóa).
private struct ActionRow: View {
    let title: String
    let value: String

    init(_ title: String, value: String) {
        self.title = title
        self.value = value
    }

    var body: some View {
        LabeledContent {
            Text(value).foregroundStyle(Color.secondary)
        } label: {
            Text(title).foregroundStyle(Color.primary)
        }
    }
}

/// Giới thiệu, như Cài đặt chung › Giới thiệu của iOS.
struct AboutPage: View {
    @ObservedObject private var sync = PhoneSync.shared

    var body: some View {
        Form {
            Section {
                LabeledContent("Tên", value: "Bá Nin Quét")
                LabeledContent("Phiên bản", value: PhoneUpdate.version)
                LabeledContent("Build", value: "\(PhoneUpdate.build)")
                if let peer = sync.peer { LabeledContent("Mac đã ghép", value: peer.name) }
            }
            if let expiry = InstallProfile.expiry {
                Section {
                    LabeledContent("Hạn cài đặt") {
                        HStack(spacing: 6) {
                            if InstallProfile.expiresSoon { FormWarningMark(label: "Sắp hết hạn cài đặt") }
                            Text(InstallProfile.text(expiry))
                        }
                    }
                }
            }
        }
        .navigationTitle("Giới thiệu")
        .navigationBarTitleDisplayMode(.inline)
    }
}

// MARK: - Giao diện

/// Giao diện, như Màn hình & Độ sáng của iOS: sáng, tối hay theo máy; chủ đề màu (Giáng sinh, Tết, Mặc định) kèm icon.
struct DisplaySettingsPage: View {
    @AppStorage(AppAppearance.key) private var appearance = AppAppearance.system
    @AppStorage(AppTheme.key) private var theme = AppTheme.christmas

    var body: some View {
        Form {
            Section("Giao diện") {
                Picker("Giao diện", selection: $appearance) {
                    ForEach(AppAppearance.allCases) { Text($0.title).tag($0) }
                }
                .pickerStyle(.inline)
                .labelsHidden()
            }
            Section {
                Picker("Chủ đề", selection: $theme) {
                    ForEach(AppTheme.allCases) { Label($0.title, systemImage: $0.symbol).tag($0) }
                }
                .pickerStyle(.inline)
                .labelsHidden()
            } header: {
                Text("Chủ đề")
            }
        }
        .navigationTitle("Giao diện")
        .navigationBarTitleDisplayMode(.inline)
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

    /// Còn dưới `renewWindow`: dòng Chung và Giới thiệu có dấu cảnh báo.
    static var expiresSoon: Bool { expiry.map { $0.timeIntervalSinceNow < renewWindow } ?? false }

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
