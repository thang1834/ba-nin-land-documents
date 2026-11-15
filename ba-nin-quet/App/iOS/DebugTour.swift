import SmartDocCore
import SwiftUI

/// Chỉ có tác dụng trong bản Debug: mở thẳng một màn khi chạy trên máy ảo, để chụp màn hình mà không phải chạm. Bản
/// Release bỏ qua hết (các hàm dưới trả về `self` hay không làm gì).
///
///     SIMCTL_CHILD_SMARTDOC_TOUR=case:2 SIMCTL_CHILD_SMARTDOC_SCROLL=bottom xcrun simctl launch <máy> <mã gói>
///
/// Màn (`SMARTDOC_TOUR`), `n` đếm từ 0 với hồ sơ hay đơn mới nhất trước:
/// - Quét: `lots`, `lot`, `lotselect`, `case[:n]`, `page[:n]`, `crop[:n]`, `print[:n]`, `search[:chữ]`, `scan`, `scanshot`
/// - Đơn: `forms`, `formsearch:chữ`, `formlot`, `formselect`, `form[:n]`, `formsheet:preview|slip|quickEntry|settings|sign|edit`,
///   `formprint`, `cardform`
/// - Khác: `map`, `settings[:localities|ai|sync|drive|drivesigned|storage|general|about|display|update]` (`drivesigned`: màn Drive đã đăng nhập, tài
///   khoản giả)
///
/// `SMARTDOC_SCROLL=center|bottom` mở danh sách chính của màn ở giữa hay cuối. `scan`, `scanshot`, `cardform` cần thêm
/// `SMARTDOC_FAKE_CAMERA`; thêm `SMARTDOC_FAKE_AUTOSHOOT=<giây>` thì camera giả tự bấm chụp mỗi lần mở, hết ảnh thì thôi
/// (thử vòng chụp liên tục: camera mở lại ngay, ảnh cắt, lưu ở nền).
@MainActor
enum DebugTour {
    enum HomeStep {
        case lots
        case lot(LotRoute)
        case open(LotCaseRoute)
    }

    #if DEBUG
    private static var parts: [String] {
        (ProcessInfo.processInfo.environment["SMARTDOC_TOUR"] ?? "").split(separator: ":", maxSplits: 1).map(String.init)
    }
    #else
    private static var parts: [String] { [] }
    #endif

    /// Tên màn đang mở thẳng, nil khi chạy bình thường.
    static var screen: String? { parts.first }
    /// Phần sau dấu ":".
    static var argument: String? { parts.count > 1 ? parts[1] : nil }
    private static var index: Int { argument.flatMap(Int.init) ?? 0 }

    /// Mốc cuộn của `debugScroll(_:)`.
    static let middle = "tour-middle", end = "tour-end"

    static func wants(_ names: String...) -> Bool { screen.map(names.contains) ?? false }

    /// Chờ kho đọc xong rồi đổi khu, mở đơn hay bật camera; trả về các màn cần đẩy vào ngăn của khu Scan.
    static func start(_ model: PhoneModel) async -> [HomeStep] {
        guard let screen else { return [] }
        while !model.loaded { try? await Task.sleep(for: .milliseconds(100)) }
        try? await Task.sleep(for: .milliseconds(300))
        let actions = QuickActions.shared
        let forms = model.formLots.flatMap { lot in lot.cases.map { FormRoute(batchID: lot.id, caseID: $0.id) } }
        switch screen {
        case "lots": return [.lots]
        case "search": actions.tab = .scan
        case "lot", "lotselect":
            guard let lot = model.scanLots.first else { return [] }
            return [.lots, .lot(LotRoute(batchID: lot.id))]
        case "case", "page", "crop":
            let items = RecentCase.newest(in: model.scanLots, limit: index + 1)
            guard let item = items.last else { return [] }
            return [.open(item.route)]
        case "print":
            // Màn xem lại trước khi in (máy in, bản sao, hai mặt) của hồ sơ quét thứ n.
            let items = RecentCase.newest(in: model.scanLots, limit: index + 1)
            if let item = items.last {
                CasePrinter.shared.print([PrintItem(batchID: item.batch.id, caseID: item.record.id)], scope: .whole)
            }
        case "forms", "formsearch": actions.tab = .forms
        case "formlot", "formselect":
            actions.tab = .forms
            if let lot = model.formLots.first { FormModel.shared.path = [.lot(lot.id)] }
        case "form":
            actions.tab = .forms
            if forms.indices.contains(index) { FormModel.shared.open(forms[index]) }
        case "formsheet":
            actions.tab = .forms
            if let first = forms.first { FormModel.shared.open(first) }
        case "formprint":
            actions.tab = .forms
            if let first = forms.first {
                FormModel.shared.open(first)
                try? await Task.sleep(for: .seconds(1))
                FormModel.shared.print(first)
            }
        case "map": actions.tab = .map
        case "settings": actions.tab = .settings
        case "scan": actions.scanBook()
        case "scanshot":
            actions.scanBook()
            try? await Task.sleep(for: .seconds(3))
            if let data = FakeCamera.take() { model.shoot(with: .file(data)) }
        case "cardform": actions.cardForm()
        default: break
        }
        return []
    }

    /// Trang con của Cài đặt mở thẳng (`settings:<trang>`).
    @ViewBuilder static var settingsPage: some View {
        switch argument {
        case "localities": FormSettingsView(part: .localities)
        case "ai": FormSettingsView(part: .ai)
        case "sync": PhoneSyncView()
        case "drive": DriveSettingsView()
        #if DEBUG
        case "drivesigned": DriveSettingsView().onAppear { PhoneDrive.shared.tourSignIn("can.bo.dia.chinh@gmail.com") }
        #endif
        case "storage": StorageView()
        case "general": GeneralSettingsPage()
        case "about": AboutPage()
        case "display": DisplaySettingsPage()
        case "update": SoftwareUpdateView()
        default: EmptyView()
        }
    }
}

extension View {
    /// Gắn ở ngăn của khu Scan: chạy `DebugTour` một lần khi mở app.
    func debugTour(_ model: PhoneModel, push: @escaping (DebugTour.HomeStep) -> Void) -> some View {
        task {
            for step in await DebugTour.start(model) { push(step) }
        }
    }

    /// Việc của màn khi `DebugTour` mở thẳng màn `names`: chạy một lần sau khi màn hiện.
    func debugTour(_ names: String..., run: @escaping @MainActor (String?) -> Void) -> some View {
        task {
            guard let screen = DebugTour.screen, names.contains(screen) else { return }
            try? await Task.sleep(for: .milliseconds(700))
            run(DebugTour.argument)
        }
    }

    /// Mở `Form`/`List` ở mục `DebugTour.middle` hay `DebugTour.end` (`SMARTDOC_SCROLL=center|bottom`): `List` không
    /// theo `defaultScrollAnchor`.
    func debugScroll(_ proxy: ScrollViewProxy) -> some View {
        task {
            #if DEBUG
            let mode = ProcessInfo.processInfo.environment["SMARTDOC_SCROLL"]
            guard mode == "center" || mode == "bottom" else { return }
            try? await Task.sleep(for: .milliseconds(900))
            if mode == "center" { proxy.scrollTo(DebugTour.middle, anchor: .top) } else { proxy.scrollTo(DebugTour.end, anchor: .bottom) }
            #endif
        }
    }

    /// Mở danh sách chính ở giữa hay cuối (`SMARTDOC_SCROLL`), để chụp phần dưới của màn dài.
    @ViewBuilder func debugScroll() -> some View {
        #if DEBUG
        switch ProcessInfo.processInfo.environment["SMARTDOC_SCROLL"] {
        case "center": defaultScrollAnchor(.center)
        case "bottom": defaultScrollAnchor(.bottom)
        default: self
        }
        #else
        self
        #endif
    }
}
