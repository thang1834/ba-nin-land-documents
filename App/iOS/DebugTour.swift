#if DEBUG
import SmartDocCore
import SwiftUI

/// Chỉ có trong bản Debug: mở thẳng một màn khi chạy trên máy ảo, để chụp màn hình mà không phải chạm.
///
///     SIMCTL_CHILD_SMARTDOC_TOUR=case:2 xcrun simctl launch <máy> com.stephhoang.smartdoc.phone
///
/// Màn: `lots`, `lot`, `case[:n]`, `print[:n]`, `search`, `forms`, `formlot`, `form[:n]`, `map`, `settings`, `scan`,
/// `cardform`
/// (`scan`/`cardform` cần thêm `SMARTDOC_FAKE_CAMERA`). `n` đếm từ 0, hồ sơ hay đơn mới nhất trước.
@MainActor
enum DebugTour {
    enum HomeStep {
        case lots, search
        case lot(LotRoute)
        case open(LotCaseRoute)
    }

    private static var parts: [String] {
        (ProcessInfo.processInfo.environment["SMARTDOC_TOUR"] ?? "").split(separator: ":").map(String.init)
    }

    private static var index: Int { parts.count > 1 ? Int(parts[1]) ?? 0 : 0 }

    /// Chờ kho đọc xong rồi đổi khu, mở đơn hay bật camera; trả về các màn cần đẩy vào ngăn Trang chủ.
    static func start(_ model: PhoneModel) async -> [HomeStep] {
        guard let screen = parts.first else { return [] }
        while !model.loaded { try? await Task.sleep(for: .milliseconds(100)) }
        try? await Task.sleep(for: .milliseconds(300))
        let actions = QuickActions.shared
        switch screen {
        case "lots": return [.lots]
        case "search": return [.search]
        case "lot":
            guard let lot = model.scanLots.first else { return [] }
            return [.lots, .lot(LotRoute(batchID: lot.id))]
        case "case":
            let items = RecentCase.newest(in: model.scanLots, limit: index + 1)
            guard let item = items.last else { return [] }
            return [.open(item.route)]
        case "forms": actions.tab = .forms
        case "formlot":
            actions.tab = .forms
            if let lot = model.formLots.first { FormModel.shared.path = [.lot(lot.id)] }
        case "form":
            actions.tab = .forms
            let forms = model.formLots.flatMap { lot in lot.cases.map { FormRoute(batchID: lot.id, caseID: $0.id) } }
            if forms.indices.contains(index) { FormModel.shared.open(forms[index]) }
        case "print":
            // Màn xem lại trước khi in (máy in, bản sao, hai mặt) của hồ sơ quét thứ n.
            let items = RecentCase.newest(in: model.scanLots, limit: index + 1)
            if let item = items.last {
                CasePrinter.shared.print([PrintItem(batchID: item.batch.id, caseID: item.record.id)], scope: .whole)
            }
        case "map": actions.tab = .map
        case "settings": actions.tab = .settings
        case "scan": actions.scanBook()
        case "cardform": actions.cardForm()
        default: break
        }
        return []
    }
}

extension View {
    /// Gắn ở ngăn Trang chủ: chạy `DebugTour` một lần khi mở app.
    func debugTour(_ model: PhoneModel, push: @escaping (DebugTour.HomeStep) -> Void) -> some View {
        task {
            for step in await DebugTour.start(model) { push(step) }
        }
    }
}
#endif
