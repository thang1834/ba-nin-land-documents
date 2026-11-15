import SmartDocCore
import SwiftUI

/// Lệnh cho trang đang xem ở cửa sổ chính. `CaseDetailView` đưa lên qua `focusedSceneValue` để menu Trang dùng được
/// cùng một đường với hàng nút dưới trang; không có hồ sơ (hay camera đang mở) thì menu mờ hết.
struct PageCommands {
    var kind: DocumentKind
    /// Tên ô GCN của hồ sơ đang xem: "Đơn" với hồ sơ đơn.
    var gcnTitle = "GCN"
    var hasPage: Bool
    var canRecrop: Bool
    var canMoveEarlier: Bool
    var canMoveLater: Bool
    var original: Bool
    /// nil khi trang không có lựa chọn này (chỉ PDF GCN từ iPhone, không cắt lại được).
    var keepsFullPage: Bool?
    var hasGT: Bool
    var rotate: () -> Void
    var crop: () -> Void
    var retakeFromPhone: () -> Void
    var toggleOriginal: () -> Void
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

/// Menu Trang trên thanh menu: mọi lệnh của viên nút trang kèm phím tắt, cùng các lệnh không đáng chiếm chỗ trên viên nút
/// (sắp xếp trang, chuyển tất cả, đổi chỗ GCN và GT).
/// Sắp xếp trang dùng ⌥⌘← ⌥⌘→: mũi tên không kèm phím bổ trợ đã là lật trang.
struct PageCommandMenu: View {
    @FocusedValue(\.pageCommands) private var page
    @ObservedObject private var model = AppModel.shared

    private func toggle(_ key: KeyPath<PageCommands, Bool>, _ flip: KeyPath<PageCommands, () -> Void>) -> Binding<Bool> {
        Binding(get: { page?[keyPath: key] ?? false }, set: { _ in page?[keyPath: flip]() })
    }

    var body: some View {
        let gcn = page?.gcnTitle ?? "GCN"
        let other = page?.kind == .gt ? gcn : "GT"
        Button("Xoay trang 90°") { page?.rotate() }
            .keyboardShortcut("r")
            .disabled(page?.hasPage != true)
        Button("Cắt lại…") { page?.crop() }
            .disabled(page?.canRecrop != true)
        Button("Quét lại trang từ iPhone") { page?.retakeFromPhone() }
            .keyboardShortcut("r", modifiers: [.command, .shift])
            .disabled(page?.hasPage != true)
        Divider()
        // Ảnh luôn tự làm rõ theo loại giấy (không còn nút làm rõ tay, 15/11/2026): chỉ còn xem bản gốc để so.
        Toggle("Xem bản gốc", isOn: toggle(\.original, \.toggleOriginal))
            .keyboardShortcut("b", modifiers: [.command, .shift])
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
        Button("Đổi chỗ \(gcn) và GT") { page?.swap() }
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
/// Ở khu Đăng ký đất đai có thêm Đơn mới và Nhập đơn từ file PDF, và file "GCN" là file quét của tờ đơn đã ký.
struct NewCaseFileCommands: View {
    @ObservedObject private var model = AppModel.shared

    private var blocked: Bool {
        model.mode == .map || model.currentBatch == nil || model.updateInProgress || model.isReceiving || model.desk != nil || model.awaitingScan
    }

    var body: some View {
        let land = model.mode == .landForm
        if land {
            // ⌘N ở khu Đăng ký là Đơn mới, việc làm nhiều nhất; Lô mới nhường sang ⇧⌘N.
            Button("Đơn mới") { model.newFormCase() }
                .keyboardShortcut("n")
                .disabled(model.updateInProgress || model.desk != nil)
            // Một người làm nhiều đơn: đơn mới mang sẵn người kê khai, căn cước, chữ ký của đơn đang chọn.
            Button("Nhân bản đơn") {
                if let batch = model.currentBatch, let record = model.currentCase { model.duplicateForm(record, in: batch.id) }
            }
            .keyboardShortcut("d")
            .disabled(!model.canDuplicateForm(model.currentCase))
            Button("Nhập đơn từ file PDF…") { model.showFormImportPanel() }
                .disabled(model.updateInProgress)
        }
        Button(land ? "Hồ sơ mới từ file quét tờ đơn…" : "Hồ sơ mới từ file GCN…") {
            if let batch = model.currentBatch { model.showDocumentFilePanel(batchID: batch.id, caseID: nil, kind: .gcn) }
        }
        .disabled(blocked)
        Button("Hồ sơ mới từ file GT…") {
            if let batch = model.currentBatch { model.showDocumentFilePanel(batchID: batch.id, caseID: nil, kind: .gt) }
        }
        .disabled(blocked)
    }
}

/// Mục đầu menu Tệp: lô mới, mở lô để kiểm tra (chỉ khu quét), thêm file quét.
struct LotCommands: View {
    @ObservedObject private var model = AppModel.shared

    var body: some View {
        // Khu Bản đồ không có lô: các lệnh lô và hồ sơ tắt ở đó.
        Button("Lô mới") { model.newBatch() }
            .keyboardShortcut("n", modifiers: model.mode == .landForm ? [.command, .shift] : .command)
            .disabled(model.mode == .map)
        // Lô mở để kiểm tra thuộc khu quét: ở khu Đăng ký lệnh này ẩn, như mục ấy trong nút "…".
        if model.mode == .scan {
            Button("Mở ZIP hoặc thư mục…") { model.showOpenPanel() }
                .keyboardShortcut("o")
            Button("Nhập dữ liệu cũ…") { model.showImportPanel() }
                .disabled(model.isImporting || model.updateInProgress)
        }
        Button("Thêm file quét…") { model.showAddScanPanel() }
            .disabled(model.mode == .map)
    }
}

extension Notification.Name {
    /// Mục Tìm hồ sơ (⌘F): thanh bên đưa con trỏ vào ô tìm.
    static let focusCaseSearch = Notification.Name("SmartDoc.focusCaseSearch")
}

/// Đổi khu làm việc ở menu Xem, cùng việc với thanh dưới (`MainTabBar`). Mục của khu đang làm có dấu tích.
struct WorkModeCommands: View {
    @ObservedObject private var model = AppModel.shared

    var body: some View {
        Toggle(WorkMode.scan.title, isOn: Binding(get: { model.mode == .scan && !model.showsSettings }, set: { _ in model.setMode(.scan) }))
            .keyboardShortcut("h", modifiers: [.command, .shift])
        Toggle(WorkMode.landForm.title, isOn: Binding(get: { model.mode == .landForm && !model.showsSettings }, set: { _ in model.setMode(.landForm) }))
            .keyboardShortcut("d", modifiers: [.command, .shift])
        Toggle(WorkMode.map.title, isOn: Binding(get: { model.mode == .map && !model.showsSettings }, set: { _ in model.setMode(.map) }))
            .keyboardShortcut("k", modifiers: [.command, .shift])
        Divider()
        // Đọc lại danh sách từ đĩa; đã sang ngày mới thì đưa ngày mới lên và mở lô hôm nay. App vẫn tự làm việc này khi qua
        // ngày, lệnh chỉ để không phải chờ. ⌘R đã là Xoay trang.
        Button("Làm mới") {
            if model.mode == .map { MapModel.shared.refreshIndex() } else { Task { await model.refreshDay(manual: true) } }
        }
        .keyboardShortcut("r", modifiers: [.command, .option])
        Divider()
    }
}

/// Tìm hồ sơ (⌘F) ở menu Tệp.
struct FindCommands: View {
    @ObservedObject private var model = AppModel.shared

    var body: some View {
        // Khu Bản đồ dùng ô tìm riêng (không phải `.searchable`), nên ⌘F phải tự đưa con trỏ vào đó.
        if model.mode == .map {
            Button("Tìm trên bản đồ") { MapModel.shared.searchFocus.focus() }
                .keyboardShortcut("f")
        } else {
            // `.searchable` của thanh bên không tự nhận ⌘F (SwiftUI không thêm mục Tìm nào vào menu): tìm hồ sơ là việc
            // làm nhiều, không phải với chuột lên ô tìm.
            Button(model.mode == .landForm ? "Tìm đơn" : "Tìm hồ sơ") {
                NotificationCenter.default.post(name: .focusCaseSearch, object: nil)
            }
            .keyboardShortcut("f")
        }
    }
}
