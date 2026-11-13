import AppKit
import SmartDocCore
import SwiftUI

// Chuột phải và phím Delete trên dòng hồ sơ đang làm, dùng chung cho danh sách một lô (`BatchView`) và danh sách cả
// ngày (`DayView`): ngày có từ hai lô trở lên không được mất các lệnh này. Dòng PDF đã nhập hay đã mở không có lệnh nào.

extension AppModel {
    /// Đang nhận, xuất hay cập nhật thì không xóa hồ sơ từ danh sách.
    var blocksCaseDeletion: Bool { updateInProgress || isReceiving || isExporting }
}

/// Vùng chọn đang chờ hỏi xóa.
struct CaseDeleteRequest {
    var rows: Set<DocumentRow> = []
    var isPresented = false

    /// Hỏi lại trước khi xóa. Vùng chọn không có hồ sơ đang làm nào thì không hỏi gì.
    @MainActor mutating func ask(_ rows: Set<DocumentRow>, in model: AppModel) {
        guard !model.workingRecords(in: rows).isEmpty, !model.blocksCaseDeletion else { return }
        self.rows = rows
        isPresented = true
    }
}

/// Menu chuột phải. Một dòng: quét tiếp GCN hay GT cho đúng hồ sơ đó (vào bước 2/2 như sau khi quét bìa), chép tên;
/// mọi trường hợp có hồ sơ đang làm: in (cả vùng chọn một lượt), chuyển sang lô khác và xóa. Là hàm thay vì View để dùng model của nơi gọi,
/// không trông vào môi trường của menu.
@MainActor @ViewBuilder
func caseRowMenu(model: AppModel, rows: Set<DocumentRow>, askToDelete: @escaping (Set<DocumentRow>) -> Void) -> some View {
    let groups = model.workingRecords(in: rows)
    let records = groups.flatMap(\.records)
    let busy = model.blocksCaseDeletion
    if rows.count == 1, let batch = groups.first?.batch, let record = records.first {
        // Chọn đúng dòng này trước: bước quét lấy lô đang chọn, mà danh sách cả ngày có thể đang đứng ở lô khác.
        let row = DocumentRow.record(batch: batch.id, caseID: record.id)
        // Ô GCN của hồ sơ đơn là tờ đơn đã ký quét lại; chưa quét thì đã có bản app dựng nên không gọi là "thêm".
        let gcn = record.title(of: .gcn)
        Button(record.gcnPages.isEmpty ? "Quét \(gcn) cho hồ sơ này" : "Quét thêm \(gcn) cho hồ sơ này") {
            model.selectDocumentRows([row])
            model.beginGCN(for: record)
        }
        .disabled(busy || model.desk != nil)
        Button(record.gtPages.isEmpty ? "Quét GT cho hồ sơ này" : "Quét thêm GT cho hồ sơ này") {
            model.selectDocumentRows([row])
            model.beginGT(for: record)
        }
        .disabled(busy || model.desk != nil)
        if record.isForm {
            Button("Nhân bản đơn") { model.duplicateForm(record, in: batch.id) }
                .disabled(!model.canDuplicateForm(record))
                .help("Đơn mới cùng người kê khai, căn cước và chữ ký; tờ, thửa, diện tích để trống.")
        }
        if let code = record.form?.code {
            Button("Sao chép mã \(code)") {
                NSPasteboard.general.clearContents()
                NSPasteboard.general.setString(code, forType: .string)
            }
        } else if !record.isForm, let serial = record.serial, record.serialStatus.isNamed {
            Button("Sao chép tên \(serial.description)") {
                NSPasteboard.general.clearContents()
                NSPasteboard.general.setString(serial.description, forType: .string)
            }
        }
        Divider()
    }
    casePrintMenu(model: model, rows: rows)
    caseMoveMenu(model: model, rows: rows)
    if !records.isEmpty {
        Button(records.count == 1 ? "Xóa hồ sơ…" : "Xóa \(records.count) hồ sơ…", role: .destructive) { askToDelete(rows) }
            .disabled(busy)
    }
}

/// Hộp hỏi lại trước khi xóa hồ sơ; Enter xác nhận như mọi hộp thoại xóa khác.
private struct CaseDeleteDialog: ViewModifier {
    @EnvironmentObject private var model: AppModel
    @Binding var request: CaseDeleteRequest

    func body(content: Content) -> some View {
        let groups = model.workingRecords(in: request.rows)
        let records = groups.flatMap(\.records)
        content.confirmationDialog(title(records), isPresented: $request.isPresented) {
            Button(records.count == 1 ? "Xóa hồ sơ" : "Xóa \(records.count) hồ sơ", role: .destructive) {
                model.delete(rows: request.rows)
            }
            .keyboardShortcut(.defaultAction)
            Button("Hủy", role: .cancel) {}
        } message: {
            Text(message(groups))
        }
    }

    private func title(_ records: [CaseRecord]) -> String {
        records.count == 1 ? "Xóa hồ sơ \(records[0].displayName)?" : "Xóa \(records.count) hồ sơ?"
    }

    /// Nói rõ hồ sơ nào, thuộc lô nào: thanh bên chỉ hiện ngày, và vùng chọn của cả ngày có thể trải nhiều lô.
    private func message(_ groups: [(batch: Batch, records: [CaseRecord])]) -> String {
        let names = groups.flatMap(\.records).map(\.displayName)
        let listed = names.count > 1 ? names.prefix(4).joined(separator: ", ") + (names.count > 4 ? "…" : "") + ". " : ""
        let lots = groups.map(\.batch.name)
        let owner = lots.count == 1 ? "Thuộc lô \(lots[0])" : "Thuộc \(lots.count) lô: \(lots.joined(separator: ", "))"
        // Hồ sơ đơn không có số seri để trùng.
        if groups.allSatisfy(\.batch.isLandForm) { return "\(listed)\(owner). Không hoàn tác được." }
        return "\(listed)\(owner); hồ sơ trùng seri ở lô khác giữ nguyên. Không hoàn tác được."
    }
}

extension View {
    func caseDeleteDialog(_ request: Binding<CaseDeleteRequest>) -> some View {
        modifier(CaseDeleteDialog(request: request))
    }
}
