import AppKit
import SmartDocCore
import SwiftUI

// Khóa ô của đơn, để đơn đã làm không bị sửa nhầm (người dùng 12/11/2026: "phải có nút save cmd S và edit, ko thì hay bị
// sửa sai mất"). Đơn đã có chữ mở ra ở chế độ xem: các ô, thẻ, chữ ký, mẫu, thôn đều khóa. Bấm Sửa mới gõ được; Lưu (⌘S)
// ghi ngay và khóa lại; Hủy sửa trả các ô về như lúc bấm Sửa. Đơn mới, đơn vừa nhân bản, đơn chưa gõ gì thì sửa được ngay.
// Rời đơn đang sửa thì giữ chữ đã gõ (như bấm Lưu) và khóa lại: chữ đã gõ không bao giờ mất ngầm.
// Chế độ sửa chỉ sống trong phiên chạy app, không lưu vào kho: mở lại app thì mọi đơn đã có chữ đều đang khóa.

@MainActor
final class LandFormEditLock: ObservableObject {
    static let shared = LandFormEditLock()

    /// Các hồ sơ đơn đang mở khóa để sửa.
    @Published private(set) var editing: Set<UUID> = []
    /// Bản lúc bấm Sửa (hay lúc tạo đơn), để Hủy sửa trả về.
    private var snapshots: [UUID: LandFormRecord] = [:]

    func isEditing(_ caseID: UUID) -> Bool { editing.contains(caseID) }

    /// Mở khóa một đơn. `from`: bản để Hủy sửa trả về; mặc định là bản đang hiện (nháp nếu có, không thì bản của kho).
    func begin(_ caseID: UUID, from record: LandFormRecord? = nil) {
        let current = record ?? LandFormDrafts.shared.existing(caseID)?.record
            ?? AppModel.shared.batches.lazy.flatMap(\.cases).first { $0.id == caseID }?.form
        snapshots[caseID] = current.map(LandFormDraft.stored)
        editing.insert(caseID)
    }

    /// Lưu: đóng ô đang gõ (để chữ trong ô vào nháp), ghi nháp xuống kho rồi khóa. Ghi không được (đĩa đầy…) thì vẫn để
    /// mở: nháp đã báo lỗi, chữ còn đó để lưu lại. Trả về đã khóa hay chưa.
    @discardableResult
    func save(_ caseID: UUID) async -> Bool {
        endTyping()
        if let draft = LandFormDrafts.shared.existing(caseID) {
            await draft.flush()
            guard !draft.isDirty || draft.isGone else { return false }
        }
        finish(caseID)
        return true
    }

    /// Hủy sửa: các ô về như lúc bấm Sửa, ghi lại bản đó, rồi khóa. Thẻ và chữ ký là file, không nằm trong phần trả về.
    func cancel(_ caseID: UUID) async {
        endTyping()
        if let snapshot = snapshots[caseID], let draft = LandFormDrafts.shared.existing(caseID) {
            await draft.revert(to: snapshot)
            guard !draft.isDirty || draft.isGone else { return }
        }
        finish(caseID)
    }

    /// Đồng bộ với iPhone vừa ghi bản khác của một đơn đang mở sửa (`AppModel.adoptSynced`): Hủy sửa trả về bản đó, không về
    /// bản lúc bấm Sửa, kẻo đè mất phần iPhone vừa sửa. Đồng bộ thay cả hồ sơ bằng bản của một máy, nên chữ Mac đã lưu trước
    /// lúc đó cũng không còn trong kho để mà trả về.
    func rebase(_ caseID: UUID, to stored: LandFormRecord) {
        guard snapshots[caseID] != nil else { return }
        snapshots[caseID] = LandFormDraft.stored(stored)
    }

    /// Khóa lại mà không ghi gì thêm: rời đơn (nháp đã được ghi ở nơi gọi) hay đơn đã bị xóa.
    func finish(_ caseID: UUID) {
        snapshots[caseID] = nil
        LandFormDrafts.shared.existing(caseID)?.forgetUndo()
        if editing.contains(caseID) { editing.remove(caseID) }
    }

    /// Ô chữ đang gõ trả chữ về nháp trước khi lưu hay hủy: ô điện thoại, diện tích viết lại số lúc rời ô.
    private func endTyping() {
        guard let window = NSApp?.keyWindow, window.firstResponder is NSText else { return }
        window.makeFirstResponder(nil)
    }
}

extension AppModel {
    /// Hồ sơ đơn đang chọn ở cửa sổ chính kèm lô của nó; nil khi không phải đơn.
    var currentFormCase: (batch: Batch, record: CaseRecord)? {
        guard let batch = currentBatch, let record = currentCase, record.isForm else { return nil }
        return (batch, record)
    }

    /// Mở khóa đơn đang chọn để sửa.
    func editCurrentForm() {
        guard let record = currentFormCase?.record, !updateInProgress else { return }
        LandFormEditLock.shared.begin(record.id)
        // Cột hẹp: các ô nằm ở tab Thông tin, đưa người dùng tới đó.
        showsFormInfo = true
    }

    /// Lưu đơn đang chọn rồi khóa lại.
    func saveCurrentForm() {
        guard let record = currentFormCase?.record else { return }
        Task { await LandFormEditLock.shared.save(record.id) }
    }
}

/// Hai nút đứng sau nút In của hồ sơ đơn. Khóa: Nhân bản và Sửa (bút chì). Đang sửa: Hủy sửa và Lưu nổi bật (⌘S) thế
/// đúng hai chỗ ấy, nên hàng không dài ra và Lưu nằm ngay chỗ vừa bấm Sửa. Lúc đang sửa vẫn nhân bản được bằng ⌘D hay
/// chuột phải.
struct LandFormEditButtons: View {
    @EnvironmentObject private var model: AppModel
    @ObservedObject private var lock = LandFormEditLock.shared
    let batchID: UUID
    let record: CaseRecord

    var body: some View {
        Group {
            if lock.isEditing(record.id) {
                Button { Task { await lock.cancel(record.id) } } label: {
                    Label("Hủy sửa", systemImage: "arrow.uturn.backward")
                }
                .help("Hủy sửa: các ô về như lúc bấm Sửa, rồi khóa đơn lại.")
                Button { model.saveCurrentForm() } label: {
                    Label("Lưu đơn", systemImage: "checkmark")
                }
                .buttonStyle(.borderedProminent)
                .help("Lưu đơn (⌘S): ghi và khóa đơn lại, tránh sửa nhầm. In đơn cũng lưu và khóa.")
            } else {
                Button { model.duplicateForm(record, in: batchID) } label: {
                    Label("Nhân bản đơn", systemImage: "plus.square.on.square")
                }
                .disabled(!model.canDuplicateForm(record))
                .help("Nhân bản đơn (⌘D): đơn mới cùng người kê khai, căn cước và chữ ký; tờ, thửa, diện tích để trống.")
                Button { model.editCurrentForm() } label: {
                    Label("Sửa đơn", systemImage: "pencil")
                }
                .buttonStyle(.bordered)
                .disabled(model.updateInProgress)
                .help("Sửa đơn (⌥⌘E): đơn đang khóa để không sửa nhầm. Sửa xong bấm Lưu (⌘S).")
            }
        }
        .labelStyle(.iconOnly)
    }
}

/// Mục Sửa đơn, Lưu đơn trong menu Tệp, chỉ ở khu Đăng ký đất đai.
struct LandFormEditCommands: View {
    @ObservedObject private var model = AppModel.shared
    @ObservedObject private var lock = LandFormEditLock.shared

    var body: some View {
        if model.mode == .landForm {
            let record = model.currentFormCase?.record
            let editing = record.map { lock.isEditing($0.id) } ?? false
            Button("Sửa đơn") { model.editCurrentForm() }
                .keyboardShortcut("e", modifiers: [.command, .option])
                .disabled(record == nil || editing || model.updateInProgress)
            Button("Lưu đơn") { model.saveCurrentForm() }
                .keyboardShortcut("s")
                .disabled(!editing)
        }
    }
}
