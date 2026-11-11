import AppKit
import PDFKit
import SmartDocCore
import SwiftUI
import UniformTypeIdentifiers

// In giấy tờ như đem đi photo: GCN mỗi trang một tờ A4, thẻ căn cước đúng cỡ thật và hai mặt chung một tờ
// (`PrintLayout`). Dựng từ đúng các trang như bản xuất (xoay, làm rõ, căn mép), nên in ra giống cái đang thấy.

/// Phần nào của hồ sơ được in.
enum PrintScope: Equatable {
    case only(DocumentKind)
    case whole

    func kinds(of record: CaseRecord) -> [DocumentKind] {
        switch self {
        case .only(let kind): return record.pages(kind).isEmpty ? [] : [kind]
        case .whole: return [DocumentKind.gcn, .gt].filter { !record.pages($0).isEmpty }
        }
    }

    var name: String {
        switch self {
        case .only(let kind): return kind.rawValue
        case .whole: return "GCN và GT"
        }
    }
}

/// Một hồ sơ đem in, cùng lô của nó (danh sách cả ngày chọn được hồ sơ của nhiều lô).
typealias PrintItem = (batch: Batch, record: CaseRecord)

/// Bản in đã dựng xong, kèm tên để đặt cho lệnh in hay file PDF.
struct PreparedPrint {
    let data: Data
    let title: String
}

/// Giữ trạng thái đang dựng bản in (để nút không bấm chồng) và giữ tài liệu sống tới khi hộp in đóng.
@MainActor
final class PrintCenter: NSObject, ObservableObject {
    static let shared = PrintCenter()
    @Published private(set) var isPreparing = false
    /// Hộp in hay hộp lưu đang mở. Menu Tệp vẫn bấm được khi cửa sổ có sheet, nên ⌘P lần nữa phải bị chặn tới khi đóng.
    @Published private(set) var isShowingPanel = false
    private var printing: PDFDocument?

    var isBusy: Bool { isPreparing || isShowingPanel }

    /// Dựng bản in rồi mở hộp in của macOS (chọn máy in, số bản, xem trước, lưu PDF).
    func print(_ items: [PrintItem], scope: PrintScope, model: AppModel) {
        prepare(items, scope: scope, model: model) { [weak self] prepared in self?.showPrintPanel(prepared, model: model) }
    }

    /// Dựng bản in rồi hỏi chỗ lưu, để in sau hay gửi đi in nơi khác.
    func savePDF(_ items: [PrintItem], scope: PrintScope, model: AppModel) {
        prepare(items, scope: scope, model: model) { [weak self] prepared in self?.showSavePanel(prepared, model: model) }
    }

    /// `isPreparing` chỉ tắt sau khi hộp đã mở (`isShowingPanel` bật), nên giữa hai bước không có khe cho lần bấm thứ hai.
    private func prepare(_ items: [PrintItem], scope: PrintScope, model: AppModel, then: @escaping (PreparedPrint) -> Void) {
        guard !isBusy, model.hasPrintablePages(items, scope: scope) else { return }
        isPreparing = true
        Task {
            defer { isPreparing = false }
            if let prepared = await compose(items, scope: scope, model: model) { then(prepared) }
        }
    }

    /// Dựng bản in từ các trang đang lưu. Lỗi thì báo bằng hộp thông báo (trang không đọc được có nút mở đúng trang ấy)
    /// và trả nil.
    func compose(_ items: [PrintItem], scope: PrintScope, model: AppModel) async -> PreparedPrint? {
        let jobs = items.flatMap { item in scope.kinds(of: item.record).map { (batch: item.batch, record: item.record, kind: $0) } }
        guard !jobs.isEmpty else { return nil }
        var documents: [PrintComposer.Document] = []
        for job in jobs {
            var sources: [PDFComposer.Source] = []
            for page in job.record.pages(job.kind) {
                sources.append(.page(url: await model.store.pageURL(batchID: job.batch.id, page: page), rotation: page.rotation,
                                     enhancement: page.enhancement, fit: page.fitsPaper(in: job.kind)))
            }
            documents.append(PrintComposer.Document(kind: job.kind, sources: sources))
        }
        let list = documents
        let result = await Task.detached { Result { try PrintComposer.data(list) } }.value
        switch result {
        case .success(let data):
            return PreparedPrint(data: data, title: Self.title(jobs.map(\.record), scope: scope))
        case .failure(let problem as PrintComposer.UnreadablePage):
            let job = jobs[problem.document]
            let pages = job.record.pages(job.kind)
            let page = pages.indices.contains(problem.page - 1) ? pages[problem.page - 1] : nil
            model.alert = AppAlert(
                title: "Chưa in được",
                message: "Không đọc được trang \(problem.page) của \(job.kind.rawValue) hồ sơ \(job.record.displayName). Quét lại trang đó rồi in lại.",
                exportCase: (job.batch.id, job.record.id),
                exportPage: page.map { (job.kind, problem.page, $0) })
        case .failure(let error):
            model.show(error)
        }
        return nil
    }

    /// Một hồ sơ: "CU 677061 GT". Nhiều hồ sơ: "11 hồ sơ GT".
    static func title(_ records: [CaseRecord], scope: PrintScope) -> String {
        var seen = Set<UUID>()
        let unique = records.filter { seen.insert($0.id).inserted }
        let who = unique.count == 1 ? unique[0].displayName : "\(unique.count) hồ sơ"
        return scope == .whole ? who : "\(who) \(scope.name)"
    }

    /// Cửa sổ chính để gắn hộp in hay hộp lưu. Cửa sổ đang có sheet khác (cắt lại, đối chiếu seri) thì không gắn được:
    /// trả nil để hộp mở riêng.
    private static func hostWindow() -> NSWindow? {
        guard let window = NSApp.mainWindow ?? NSApp.keyWindow, window.attachedSheet == nil, window.sheetParent == nil else { return nil }
        return window
    }

    private func showPrintPanel(_ prepared: PreparedPrint, model: AppModel) {
        guard let document = PDFDocument(data: prepared.data) else {
            model.alert = AppAlert(title: "Chưa in được", message: "Không mở được bản in vừa dựng. Thử lại.")
            return
        }
        let info = (NSPrintInfo.shared.copy() as? NSPrintInfo) ?? NSPrintInfo()
        // Chọn đúng giấy A4 của máy in theo tên; chỉ đặt kích thước thì hộp in có thể hiện "Tùy chỉnh" và driver CUPS từ chối.
        let a4 = NSPrinter.PaperName("A4")
        if info.printer.pageSize(forPaper: a4) != .zero { info.paperName = a4 }
        else { info.paperSize = NSSize(width: PrintLayout.a4.width, height: PrintLayout.a4.height) }
        info.orientation = .portrait
        info.topMargin = 0
        info.bottomMargin = 0
        info.leftMargin = 0
        info.rightMargin = 0
        info.isHorizontallyCentered = true
        info.isVerticallyCentered = true
        // Không co giãn: thẻ phải ra đúng cỡ thật; tờ ngang (trang GCN nằm ngang) tự xoay theo giấy.
        guard let operation = document.printOperation(for: info, scalingMode: .pageScaleNone, autoRotate: true) else {
            model.alert = AppAlert(title: "Chưa in được", message: "macOS chưa mở được hộp in. Thử lại.")
            return
        }
        operation.jobTitle = prepared.title
        operation.showsPrintPanel = true
        operation.showsProgressPanel = true
        operation.printPanel.options.formUnion([.showsCopies, .showsPageRange, .showsPaperSize, .showsPreview])
        printing = document
        isShowingPanel = true
        if let window = Self.hostWindow() {
            operation.runModal(for: window, delegate: self, didRun: #selector(printDidRun(_:success:contextInfo:)), contextInfo: nil)
        } else {
            operation.run()
            printing = nil
            isShowingPanel = false
        }
    }

    @objc private func printDidRun(_ operation: NSPrintOperation, success: Bool, contextInfo: UnsafeMutableRawPointer?) {
        printing = nil
        isShowingPanel = false
    }

    private func showSavePanel(_ prepared: PreparedPrint, model: AppModel) {
        let panel = NSSavePanel()
        panel.allowedContentTypes = [.pdf]
        panel.canCreateDirectories = true
        panel.nameFieldStringValue = "\(Naming.sanitizedBatchName(prepared.title)) - bản in.pdf"
        isShowingPanel = true
        let save: (NSApplication.ModalResponse) -> Void = { [weak self] response in
            self?.isShowingPanel = false
            guard response == .OK, let url = panel.url else { return }
            do {
                try prepared.data.write(to: url, options: .atomic)
                model.say("Đã lưu bản in \(url.lastPathComponent).")
            } catch {
                model.show(error)
            }
        }
        if let window = Self.hostWindow() { panel.beginSheetModal(for: window, completionHandler: save) }
        else { save(panel.runModal()) }
    }
}

extension AppModel {
    /// Hồ sơ đang làm trong vùng chọn hiện tại: nhiều dòng thì cả vùng chọn, không thì hồ sơ đang xem (kể cả hồ sơ mở từ
    /// kết quả tìm, khi vùng chọn là dòng file). Dòng PDF đã nhập hay đã mở không in được từ đây.
    var printItems: [PrintItem] {
        let chosen = Self.printOrder(workingRecords(in: documentSelection))
        if chosen.isEmpty, multipleRows.isEmpty, let batch = currentBatch, let record = currentCase { return [(batch, record)] }
        return chosen
    }

    /// Như danh sách đang hiện: hồ sơ mới nhất trước, cùng giờ thì theo thứ tự hiện trong lô.
    static func printOrder(_ groups: [(batch: Batch, records: [CaseRecord])]) -> [PrintItem] {
        let all = groups.flatMap { group in group.records.reversed().map { (batch: group.batch, record: $0) } }
        return all.enumerated().sorted {
            let (first, second) = ($0.element.record.createdAt, $1.element.record.createdAt)
            return first == second ? $0.offset < $1.offset : first > second
        }.map(\.element)
    }

    /// Phần in mặc định: đang xem một hồ sơ thì đúng loại giấy đang xem (còn trống thì cả hồ sơ); chọn nhiều dòng thì cả
    /// hồ sơ, kể cả khi trong vùng chọn chỉ một dòng là hồ sơ đang làm.
    var defaultPrintScope: PrintScope {
        let items = printItems
        guard multipleRows.isEmpty, items.count == 1, !items[0].record.pages(viewedKind).isEmpty else { return .whole }
        return .only(viewedKind)
    }

    func hasPrintablePages(_ items: [PrintItem], scope: PrintScope) -> Bool {
        items.contains { !scope.kinds(of: $0.record).isEmpty }
    }
}

/// Mục In trong menu Tệp, thay mục In mặc định của macOS (không có gì để in).
struct PrintCommands: View {
    @ObservedObject private var model = AppModel.shared
    @ObservedObject private var printer = PrintCenter.shared
    @FocusedValue(\.landForm) private var landForm

    var body: some View {
        if let landForm {
            // Cửa sổ Đơn đăng ký ở trước: ⌘P in đơn đang xem, không in giấy tờ của cửa sổ chính.
            LandFormPrintCommands(form: landForm)
        } else {
            casePrintCommands
        }
    }

    @ViewBuilder private var casePrintCommands: some View {
        let items = model.printItems
        let scope = model.defaultPrintScope
        let blocked = printer.isBusy || model.updateInProgress
        Button(items.count > 1 ? "In \(items.count) hồ sơ…" : "In \(scope.name)…") { printer.print(items, scope: scope, model: model) }
            .keyboardShortcut("p")
            .disabled(blocked || !model.hasPrintablePages(items, scope: scope))
        if items.count == 1, scope != .whole {
            Button("In cả GCN và GT…") { printer.print(items, scope: .whole, model: model) }
                .keyboardShortcut("p", modifiers: [.command, .shift])
                .disabled(blocked)
        }
        Button("Lưu bản in thành PDF…") { printer.savePDF(items, scope: scope, model: model) }
            .keyboardShortcut("p", modifiers: [.command, .option])
            .disabled(blocked || !model.hasPrintablePages(items, scope: scope))
    }
}

/// Nút in ở đầu trang hồ sơ: bấm là in loại giấy đang xem, mũi tên để in loại kia, cả hồ sơ, hay lưu PDF.
struct PrintButton: View {
    @EnvironmentObject private var model: AppModel
    @ObservedObject private var printer = PrintCenter.shared
    let batch: Batch
    let record: CaseRecord
    let kind: DocumentKind

    private var items: [PrintItem] { [(batch, record)] }

    var body: some View {
        let primary: PrintScope = record.pages(kind).isEmpty ? .whole : .only(kind)
        let card = kind == .gt ? " Thẻ in đúng cỡ thật, hai mặt chung một tờ A4." : ""
        Group {
            if printer.isPreparing {
                ProgressView().controlSize(.small).frame(width: 28).help("Đang dựng bản in…")
            } else {
                Menu {
                    Button("In GCN") { printer.print(items, scope: .only(.gcn), model: model) }
                        .disabled(record.gcnPages.isEmpty)
                    Button("In GT") { printer.print(items, scope: .only(.gt), model: model) }
                        .disabled(record.gtPages.isEmpty)
                    Button("In cả GCN và GT") { printer.print(items, scope: .whole, model: model) }
                    Divider()
                    Button("Lưu bản in \(primary.name) thành PDF…") { printer.savePDF(items, scope: primary, model: model) }
                } label: {
                    Label("In \(primary.name)", systemImage: "printer")
                } primaryAction: {
                    printer.print(items, scope: primary, model: model)
                }
                .labelStyle(.iconOnly)
                .fixedSize()
                // Nút tách đôi chỉ biểu tượng không tự có tên cho trình đọc màn hình, chỉ có tooltip.
                .accessibilityLabel("In \(primary.name)")
                .help("In \(primary.name) (⌘P).\(card) Mũi tên: in loại kia, cả hồ sơ hay lưu PDF.")
                .disabled(record.gcnPages.isEmpty && record.gtPages.isEmpty || model.updateInProgress || printer.isShowingPanel)
            }
        }
    }
}

/// Mục in trong menu chuột phải của danh sách hồ sơ; chọn nhiều dòng là in liền một lượt, theo thứ tự đang hiện.
@MainActor @ViewBuilder
func casePrintMenu(model: AppModel, rows: Set<DocumentRow>) -> some View {
    let items = AppModel.printOrder(model.workingRecords(in: rows))
    let count = items.count
    let printer = PrintCenter.shared
    let blocked = printer.isBusy || model.updateInProgress
    if count > 0 {
        let who = count == 1 ? "" : " của \(count) hồ sơ"
        Button(count == 1 ? "In cả GCN và GT…" : "In \(count) hồ sơ…") { printer.print(items, scope: .whole, model: model) }
            .disabled(blocked || !model.hasPrintablePages(items, scope: .whole))
        Button("In GT\(who)…") { printer.print(items, scope: .only(.gt), model: model) }
            .disabled(blocked || !model.hasPrintablePages(items, scope: .only(.gt)))
        Button("In GCN\(who)…") { printer.print(items, scope: .only(.gcn), model: model) }
            .disabled(blocked || !model.hasPrintablePages(items, scope: .only(.gcn)))
        Button("Lưu bản in thành PDF…") { printer.savePDF(items, scope: .whole, model: model) }
            .disabled(blocked || !model.hasPrintablePages(items, scope: .whole))
        Divider()
    }
}
