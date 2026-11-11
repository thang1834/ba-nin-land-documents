import SmartDocCore
import SwiftUI

/// Lệnh cho trang đang xem ở cửa sổ chính. `CaseDetailView` đưa lên qua `focusedSceneValue` để menu Trang dùng được
/// cùng một đường với hàng nút dưới trang; không có hồ sơ (hay camera đang mở) thì menu mờ hết.
struct PageCommands {
    var kind: DocumentKind
    var hasPage: Bool
    var canRecrop: Bool
    var canMoveEarlier: Bool
    var canMoveLater: Bool
    var enhanced: Bool
    var white: Bool
    var original: Bool
    /// nil khi trang không có lựa chọn này (chỉ PDF GCN từ iPhone, không cắt lại được).
    var keepsFullPage: Bool?
    var hasGT: Bool
    var rotate: () -> Void
    var crop: () -> Void
    var retakeOnDesk: () -> Void
    var retakeFromPhone: () -> Void
    var toggleEnhance: () -> Void
    var toggleWhite: () -> Void
    var toggleOriginal: () -> Void
    var enhanceAll: () -> Void
    var enhanceNone: () -> Void
    var whiteAll: () -> Void
    var moveToOther: () -> Void
    var moveAllToOther: () -> Void
    var moveEarlier: () -> Void
    var moveLater: () -> Void
    var moveToFront: () -> Void
    var swap: () -> Void
    var toggleKeep: () -> Void
    var deletePage: () -> Void
    var clearGT: () -> Void
}

private struct PageCommandsKey: FocusedValueKey {
    typealias Value = PageCommands
}

extension FocusedValues {
    var pageCommands: PageCommands? {
        get { self[PageCommandsKey.self] }
        set { self[PageCommandsKey.self] = newValue }
    }
}

/// Menu Trang trên thanh menu: mọi lệnh của hàng nút dưới trang kèm phím tắt, cùng các lệnh cho cả tài liệu không đáng
/// chiếm chỗ trên hàng nút (làm rõ tất cả, chuyển tất cả, đổi chỗ GCN và GT) và cách quét lại không phải cách dùng lần cuối.
/// Sắp xếp trang dùng ⌥⌘← ⌥⌘→: mũi tên không kèm phím bổ trợ đã là lật trang.
struct PageCommandMenu: View {
    @FocusedValue(\.pageCommands) private var page

    private func toggle(_ key: KeyPath<PageCommands, Bool>, _ flip: KeyPath<PageCommands, () -> Void>) -> Binding<Bool> {
        Binding(get: { page?[keyPath: key] ?? false }, set: { _ in page?[keyPath: flip]() })
    }

    var body: some View {
        let other = page?.kind == .gt ? "GCN" : "GT"
        Button("Xoay trang 90°") { page?.rotate() }
            .keyboardShortcut("r")
            .disabled(page?.hasPage != true)
        Button("Cắt lại…") { page?.crop() }
            .disabled(page?.canRecrop != true)
        Button("Chụp lại trang bằng camera trên bàn") { page?.retakeOnDesk() }
            .keyboardShortcut("r", modifiers: [.command, .shift])
            .disabled(page?.hasPage != true)
        Button("Quét lại trang từ iPhone") { page?.retakeFromPhone() }
            .disabled(page?.hasPage != true)
        Divider()
        Toggle("Làm rõ trang", isOn: toggle(\.enhanced, \.toggleEnhance))
            .keyboardShortcut("e")
            .disabled(page?.hasPage != true)
        Toggle("Trắng nền trang", isOn: toggle(\.white, \.toggleWhite))
            .keyboardShortcut("e", modifiers: [.command, .shift])
            .disabled(page?.hasPage != true)
        Toggle("Xem bản gốc", isOn: toggle(\.original, \.toggleOriginal))
            .keyboardShortcut("b", modifiers: [.command, .shift])
            .disabled(page?.hasPage != true)
        Divider()
        Button("Làm rõ tất cả trang") { page?.enhanceAll() }
            .disabled(page?.hasPage != true)
        Button("Tắt làm rõ tất cả trang") { page?.enhanceNone() }
            .disabled(page?.hasPage != true)
        Button("Trắng nền tất cả trang") { page?.whiteAll() }
            .disabled(page?.hasPage != true)
        Divider()
        Button("Đưa trang lên trước") { page?.moveEarlier() }
            .keyboardShortcut(.leftArrow, modifiers: [.command, .option])
            .disabled(page?.canMoveEarlier != true)
        Button("Đưa trang xuống sau") { page?.moveLater() }
            .keyboardShortcut(.rightArrow, modifiers: [.command, .option])
            .disabled(page?.canMoveLater != true)
        Button("Đưa lên trang 1") { page?.moveToFront() }
            .disabled(page?.canMoveEarlier != true)
        Button("Chuyển trang này sang \(other)") { page?.moveToOther() }
            .keyboardShortcut("m", modifiers: [.command, .shift])
            .disabled(page?.hasPage != true)
        Button("Chuyển tất cả sang \(other)") { page?.moveAllToOther() }
            .disabled(page?.hasPage != true)
        Button("Đổi chỗ GCN và GT") { page?.swap() }
            .disabled(page == nil)
        Toggle("Giữ khổ trang gốc", isOn: Binding(get: { page?.keepsFullPage ?? false }, set: { _ in page?.toggleKeep() }))
            .disabled(page?.keepsFullPage == nil)
        Divider()
        Button("Xóa trang…") { page?.deletePage() }
            .disabled(page?.hasPage != true)
        Button("Bỏ GT…") { page?.clearGT() }
            .disabled(page?.kind != .gt || page?.hasGT != true)
    }
}

/// Mục trong menu Tệp cho hồ sơ mới từ file; chỉ GCN từ file có nút trên thanh quét, GT từ file hiếm hơn nằm đây.
struct NewCaseFileCommands: View {
    @ObservedObject private var model = AppModel.shared

    private var blocked: Bool {
        model.currentBatch == nil || model.updateInProgress || model.isReceiving || model.desk != nil || model.awaitingScan
    }

    var body: some View {
        Button("Hồ sơ mới từ file GCN…") {
            if let batch = model.currentBatch { model.showDocumentFilePanel(batchID: batch.id, caseID: nil, kind: .gcn) }
        }
        .disabled(blocked)
        Button("Hồ sơ mới từ file GT…") {
            if let batch = model.currentBatch { model.showDocumentFilePanel(batchID: batch.id, caseID: nil, kind: .gt) }
        }
        .disabled(blocked)
    }
}
