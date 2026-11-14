import PDFKit
import SmartDocCore
import SwiftUI

/// Các lựa chọn in cho một nhóm hồ sơ (một hồ sơ, cả lô, hay các hồ sơ đang chọn), như menu in của bản Mac: một loại
/// giấy hay cả hồ sơ, và xem trước để chia sẻ file PDF. Đặt trong một `Menu`.
struct PrintChoices: View {
    let items: [PrintItem]
    /// Tên lệnh in thay cho tên tự đặt, ví dụ tên lô khi in cả lô.
    var title: String?

    @EnvironmentObject private var model: PhoneModel
    @ObservedObject private var printer = CasePrinter.shared

    var body: some View {
        let records = model.printRecords(items).map(\.record)
        let form = !records.isEmpty && records.allSatisfy(\.isForm)
        let gcn = PrintScope.title(.gcn, form: form)
        let blocked = printer.isBusy
        if records.count == 1 {
            choice("In \(gcn)", icon: "doc", scope: .only(.gcn), blocked: blocked)
            choice("In GT", icon: "person.text.rectangle", scope: .only(.gt), blocked: blocked)
            choice("In cả \(PrintScope.whole.name(form: form))", icon: "printer", scope: .whole, blocked: blocked)
        } else {
            let who = " của \(records.count) hồ sơ"
            choice("In \(records.count) hồ sơ", icon: "printer", scope: .whole, blocked: blocked)
            choice("In GT\(who)", icon: "person.text.rectangle", scope: .only(.gt), blocked: blocked)
            choice("In \(gcn)\(who)", icon: "doc", scope: .only(.gcn), blocked: blocked)
        }
        Divider()
        Button { printer.preview(items, scope: .whole, title: title) } label: {
            Label("Xem trước bản in", systemImage: "doc.text.magnifyingglass")
        }
        .disabled(blocked || !model.hasPrintablePages(items, scope: .whole))
    }

    /// GT in thẻ đúng cỡ thật, hai mặt chung một tờ A4; GCN mỗi trang một tờ.
    private func choice(_ name: String, icon: String, scope: PrintScope, blocked: Bool) -> some View {
        Button { printer.print(items, scope: scope, title: title) } label: { Label(name, systemImage: icon) }
        .disabled(blocked || !model.hasPrintablePages(items, scope: scope))
    }
}

/// Nút in trên thanh công cụ của hồ sơ: chạm để chọn in GCN, GT hay cả hồ sơ.
struct CasePrintButton: View {
    let batchID: UUID
    let caseID: UUID

    @EnvironmentObject private var model: PhoneModel
    @ObservedObject private var printer = CasePrinter.shared

    var body: some View {
        let items = [PrintItem(batchID: batchID, caseID: caseID)]
        Menu {
            PrintChoices(items: items)
        } label: {
            Label("In hồ sơ", systemImage: "printer")
        }
        .accessibilityLabel("In hồ sơ")
        .disabled(printer.isBusy || !model.hasPrintablePages(items, scope: .whole))
    }
}

/// Mục in cả lô trong menu "…" của lô, theo thứ tự hồ sơ trong lô.
struct LotPrintMenu: View {
    let batch: Batch

    @EnvironmentObject private var model: PhoneModel
    @ObservedObject private var printer = CasePrinter.shared

    var body: some View {
        let items = model.printItems(lot: batch.id)
        Menu {
            PrintChoices(items: items, title: batch.name)
        } label: {
            Label("In cả lô", systemImage: "printer")
        }
        .disabled(printer.isBusy || !model.hasPrintablePages(items, scope: .whole))
    }
}

/// Bản in đang dựng cho màn xem trước: tên có ngay, file PDF có khi dựng xong.
@MainActor
final class PendingPrint: ObservableObject {
    let title: String
    @Published private(set) var prepared: PreparedPrint?
    /// Lý do không dựng được bản in.
    @Published private(set) var problem: String?

    init(title: String) { self.title = title }

    func load(_ prepared: PreparedPrint) { self.prepared = prepared }
    func fail(_ problem: String) { self.problem = problem }
}

/// Bản in như sẽ ra giấy: xem từng tờ, chia sẻ hay lưu file PDF, hoặc in. Mở ngay khi bấm; các tờ hiện khi dựng xong.
struct PrintSheetPreview: View {
    @ObservedObject var pending: PendingPrint
    let onClose: () -> Void
    let onPrint: (PreparedPrint) -> Void

    var body: some View {
        NavigationStack {
            Group {
                if let prepared = pending.prepared {
                    FormPDFView(data: prepared.data).ignoresSafeArea(edges: .bottom)
                } else if let problem = pending.problem {
                    ContentUnavailableView("Chưa in được", systemImage: "exclamationmark.triangle", description: Text(problem))
                } else {
                    ProgressView("Đang dựng bản in…")
                }
            }
            .navigationTitle(pending.title)
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) {
                    Button(action: onClose) { Image(systemName: "xmark") }
                        .accessibilityLabel("Đóng")
                }
                ToolbarItemGroup(placement: .primaryAction) {
                    if let prepared = pending.prepared {
                        ShareLink(item: prepared.file) { Image(systemName: "square.and.arrow.up") }
                            .accessibilityLabel("Chia sẻ PDF")
                        Button { onPrint(prepared) } label: { Image(systemName: "printer") }
                            .accessibilityLabel("In")
                    } else {
                        // Chưa dựng xong: hai nút vẫn ở chỗ cũ nhưng tắt, thanh công cụ không nhảy.
                        Button {} label: { Image(systemName: "square.and.arrow.up") }
                            .accessibilityLabel("Chia sẻ PDF")
                            .disabled(true)
                        Button {} label: { Image(systemName: "printer") }
                            .accessibilityLabel("In")
                            .disabled(true)
                    }
                }
            }
        }
    }
}
