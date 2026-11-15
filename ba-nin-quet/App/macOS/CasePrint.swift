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

    /// Hồ sơ đơn luôn có tờ đơn để in: trang quét của tờ đã ký, chưa quét thì bản app dựng.
    func kinds(of record: CaseRecord) -> [DocumentKind] {
        switch self {
        case .only(let kind): return record.hasDocument(kind) ? [kind] : []
        case .whole: return [DocumentKind.gcn, .gt].filter(record.hasDocument)
        }
    }

    var name: String { name(form: false) }

    /// `form`: mọi hồ sơ đem in là hồ sơ đơn, ô GCN của chúng là "Đơn".
    func name(form: Bool) -> String {
        switch self {
        case .only(let kind): return kind.title(form: form)
        case .whole: return "\(DocumentKind.gcn.title(form: form)) và GT"
        }
    }
}

extension Array where Element == PrintItem {
    /// Cả vùng in là hồ sơ đơn: nhãn dùng "Đơn" thay "GCN".
    var areForms: Bool { !isEmpty && allSatisfy(\.record.isForm) }
}

/// Một hồ sơ đem in, cùng lô của nó (danh sách cả ngày chọn được hồ sơ của nhiều lô).
typealias PrintItem = (batch: Batch, record: CaseRecord)

extension CaseRecord {
    /// Tờ đơn đem in là bản app dựng và đã thêm chữ ký vào: in được thêm bản để trống chỗ ký, cho người dân ký tay lên
    /// giấy. Tờ đơn đã quét thì chữ ký nằm trên giấy, không bỏ ra được.
    var printsAddedSignature: Bool { usesComposedForm(.gcn) && form?.signature != nil }
}

extension Array where Element == PrintItem {
    /// Có hồ sơ nào in ra kèm chữ ký đã thêm: chỉ khi đó mới có lệnh in đơn không chữ ký.
    var haveAddedSignature: Bool { contains { $0.record.printsAddedSignature } }
}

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

    /// Dựng bản in rồi mở hộp in của macOS (chọn máy in, số bản, xem trước, lưu PDF). `signed` false: tờ đơn app dựng ra
    /// trống chỗ ký dù đơn đã có chữ ký; chữ ký vẫn ở trong đơn cho lần in sau.
    func print(_ items: [PrintItem], scope: PrintScope, model: AppModel, signed: Bool = true) {
        prepare(items, scope: scope, model: model, signed: signed) { [weak self] prepared in
            self?.showPrintPanel(prepared, model: model)
        }
    }

    /// Dựng bản in rồi hỏi chỗ lưu, để in sau hay gửi đi in nơi khác.
    func savePDF(_ items: [PrintItem], scope: PrintScope, model: AppModel) {
        prepare(items, scope: scope, model: model) { [weak self] prepared in self?.showSavePanel(prepared, model: model) }
    }

    /// `isPreparing` chỉ tắt sau khi hộp đã mở (`isShowingPanel` bật), nên giữa hai bước không có khe cho lần bấm thứ hai.
    private func prepare(_ items: [PrintItem], scope: PrintScope, model: AppModel, signed: Bool = true,
                         then: @escaping (PreparedPrint) -> Void) {
        guard !isBusy, model.hasPrintablePages(items, scope: scope) else { return }
        isPreparing = true
        Task {
            defer { isPreparing = false }
            await settleForms(items)
            let fresh = items.map { item in item.record.isForm ? model.freshPrintItem(item) : item }
            if let prepared = await compose(fresh, scope: scope, model: model, signed: signed) { then(prepared) }
        }
    }

    /// Tờ đơn in ra phải có cả chữ vừa gõ: các ô của đơn ghi trễ, nên xả vào kho trước khi lấy bản mới nhất của hồ sơ.
    /// In là đơn đã xong: đơn đang sửa được lưu và khóa lại như bấm Lưu (⌘S), khỏi bấm thêm; ảnh điện thoại kế tiếp mở đơn
    /// mới thay vì đè thẻ của người vừa in. Muốn sửa tiếp thì bấm Sửa.
    func settleForms(_ items: [PrintItem]) async {
        guard items.contains(where: \.record.isForm) else { return }
        let lock = LandFormEditLock.shared
        for item in items where item.record.isForm && lock.isEditing(item.record.id) {
            await lock.save(item.record.id)
        }
        await LandFormDrafts.flush()
    }

    /// Dựng bản in từ các trang đang lưu. Lỗi thì báo bằng hộp thông báo (trang không đọc được có nút mở đúng trang ấy)
    /// và trả nil. `signed` false: tờ đơn app dựng không kèm chữ ký đã thêm.
    func compose(_ items: [PrintItem], scope: PrintScope, model: AppModel, signed: Bool = true) async -> PreparedPrint? {
        let unsigned = !signed && items.haveAddedSignature
        let chosen = signed ? items : items.map(Self.withoutSignature)
        let jobs = chosen.flatMap { item in scope.kinds(of: item.record).map { (batch: item.batch, record: item.record, kind: $0) } }
        guard !jobs.isEmpty else { return nil }
        let title = Self.title(jobs.map(\.record), scope: scope) + (unsigned ? " không chữ ký" : "")
        // Có tờ đơn app dựng trong lượt in: dựng từng phần rồi ghép. Không có thì đi nguyên đường cũ, một lần dựng.
        guard !jobs.contains(where: { $0.record.usesComposedForm($0.kind) }) else {
            return await composeWithForms(jobs, scope: scope, title: title, model: model)
        }
        var documents: [PrintComposer.Document] = []
        for job in jobs { documents.append(await document(for: job, model: model)) }
        let list = documents
        let result = await Task.detached { Result { try PrintComposer.data(list) } }.value
        switch result {
        case .success(let data):
            return PreparedPrint(data: data, title: title)
        case .failure(let problem as PrintComposer.UnreadablePage):
            report(problem, in: jobs[problem.document], model: model)
        case .failure(let error):
            model.show(error)
        }
        return nil
    }

    private typealias PrintJob = (batch: Batch, record: CaseRecord, kind: DocumentKind)

    /// Bản sao đem in của hồ sơ, bỏ chữ ký đã thêm: tờ đơn dựng ra để trống chỗ ký. Kho vẫn giữ chữ ký.
    static func withoutSignature(_ item: PrintItem) -> PrintItem {
        guard item.record.printsAddedSignature else { return item }
        var record = item.record
        record.form?.signature = nil
        return (item.batch, record)
    }

    private func document(for job: PrintJob, model: AppModel) async -> PrintComposer.Document {
        var sources: [PDFComposer.Source] = []
        for page in job.record.pages(job.kind) {
            sources.append(.page(url: await model.store.pageURL(batchID: job.batch.id, page: page), rotation: page.rotation,
                                 enhancement: page.enhancement, fit: page.fitsPaper(in: job.kind)))
        }
        return PrintComposer.Document(kind: job.kind, sources: sources)
    }

    private func report(_ problem: PrintComposer.UnreadablePage, in job: PrintJob, model: AppModel) {
        let pages = job.record.pages(job.kind)
        let page = pages.indices.contains(problem.page - 1) ? pages[problem.page - 1] : nil
        model.alert = AppAlert(
            title: "Chưa in được",
            message: "Không đọc được trang \(problem.page) của \(job.record.title(of: job.kind)) hồ sơ \(job.record.displayName). Quét lại trang đó rồi in lại.",
            exportCase: (job.batch.id, job.record.id),
            exportPage: page.map { (job.kind, problem.page, $0) })
    }

    /// Lượt in có tờ đơn app dựng. In riêng tờ đơn thì kèm trang thẻ (đơn và căn cước ra cùng một lượt, như bản in của
    /// đơn trước nay); in cả hồ sơ thì GT đã là một phần riêng, nên tờ đơn không kèm thẻ để thẻ không ra hai lần.
    private func composeWithForms(_ jobs: [PrintJob], scope: PrintScope, title: String, model: AppModel) async -> PreparedPrint? {
        let merged = PDFDocument()
        for job in jobs {
            let part: PDFDocument?
            if job.record.usesComposedForm(job.kind) {
                part = await model.composeFormDocument(job.batch.id, job.record, scope != .whole)
                if part == nil {
                    model.alert = AppAlert(title: "Chưa in được", message: "Chưa dựng được tờ đơn của hồ sơ \(job.record.displayName). Thử lại.",
                                           exportCase: (job.batch.id, job.record.id))
                    return nil
                }
            } else {
                let list = [await document(for: job, model: model)]
                switch await Task.detached(operation: { Result { try PrintComposer.data(list) } }).value {
                case .success(let data): part = PDFDocument(data: data)
                case .failure(let problem as PrintComposer.UnreadablePage):
                    report(problem, in: job, model: model)
                    return nil
                case .failure(let error):
                    model.show(error)
                    return nil
                }
            }
            guard let part else { continue }
            for index in 0..<part.pageCount {
                if let page = part.page(at: index)?.copy() as? PDFPage { merged.insert(page, at: merged.pageCount) }
            }
        }
        guard merged.pageCount > 0, let data = merged.dataRepresentation() else {
            model.alert = AppAlert(title: "Chưa in được", message: "Không ghép được bản in vừa dựng. Thử lại.")
            return nil
        }
        return PreparedPrint(data: data, title: title)
    }

    /// Một hồ sơ: "CU 677061 GT". Nhiều hồ sơ: "11 hồ sơ GT".
    static func title(_ records: [CaseRecord], scope: PrintScope) -> String {
        var seen = Set<UUID>()
        let unique = records.filter { seen.insert($0.id).inserted }
        let who = unique.count == 1 ? unique[0].displayName : "\(unique.count) hồ sơ"
        return scope == .whole ? who : "\(who) \(scope.name(form: !unique.isEmpty && unique.allSatisfy(\.isForm)))"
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
            // Lưu được thì thôi báo: file nằm đúng chỗ vừa chọn. Chỉ báo khi hỏng.
            do {
                try prepared.data.write(to: url, options: .atomic)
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
        guard multipleRows.isEmpty, items.count == 1, items[0].record.hasDocument(viewedKind) else { return .whole }
        return .only(viewedKind)
    }

    /// Bản mới nhất của một hồ sơ đem in, sau khi các ô của đơn đã xả vào kho. Hồ sơ đã bị xóa thì giữ bản cũ.
    func freshPrintItem(_ item: PrintItem) -> PrintItem {
        guard let batch = batches.first(where: { $0.id == item.batch.id }),
              let record = batch.cases.first(where: { $0.id == item.record.id }) else { return item }
        return (batch, record)
    }

    func hasPrintablePages(_ items: [PrintItem], scope: PrintScope) -> Bool {
        items.contains { !scope.kinds(of: $0.record).isEmpty }
    }
}

/// Mục In trong menu Tệp, thay mục In mặc định của macOS (không có gì để in).
struct PrintCommands: View {
    @ObservedObject private var model = AppModel.shared
    @ObservedObject private var printer = PrintCenter.shared

    var body: some View {
        let items = model.printItems
        let scope = model.defaultPrintScope
        let blocked = printer.isBusy || model.updateInProgress
        let form = items.areForms
        Button(items.count > 1 ? "In \(items.count) hồ sơ…" : "In \(scope.name(form: form))…") { printer.print(items, scope: scope, model: model) }
            .keyboardShortcut("p")
            .disabled(blocked || !model.hasPrintablePages(items, scope: scope))
        if items.count == 1, scope != .whole {
            Button("In cả \(PrintScope.whole.name(form: form))…") { printer.print(items, scope: .whole, model: model) }
                .keyboardShortcut("p", modifiers: [.command, .shift])
                .disabled(blocked)
        }
        if items.haveAddedSignature {
            Button(items.count > 1 ? "In Đơn không chữ ký của \(items.count) hồ sơ…" : "In Đơn không chữ ký…") {
                printer.print(items, scope: .only(.gcn), model: model, signed: false)
            }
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
        let primary: PrintScope = record.hasDocument(kind) ? .only(kind) : .whole
        let form = record.isForm
        let name = primary.name(form: form)
        let unsigned = record.printsAddedSignature
        Group {
            if printer.isPreparing {
                ProgressView().controlSize(.small).frame(width: 28).help("Đang dựng bản in…")
            } else {
                Menu {
                    Button("In \(record.title(of: .gcn))") { printer.print(items, scope: .only(.gcn), model: model) }
                        .disabled(!record.hasDocument(.gcn))
                    Button("In GT") { printer.print(items, scope: .only(.gt), model: model) }
                        .disabled(record.gtPages.isEmpty)
                    Button("In cả \(PrintScope.whole.name(form: form))") { printer.print(items, scope: .whole, model: model) }
                    if unsigned {
                        // Đơn đã có chữ ký thêm vào nhưng người dân muốn ký tay: in tờ đơn trống chỗ ký, chữ ký vẫn giữ.
                        Button("In Đơn không chữ ký") { printer.print(items, scope: .only(.gcn), model: model, signed: false) }
                    }
                    Divider()
                    Button("Lưu bản in \(name) thành PDF…") { printer.savePDF(items, scope: primary, model: model) }
                } label: {
                    Label("In \(name)", systemImage: "printer")
                } primaryAction: {
                    printer.print(items, scope: primary, model: model)
                }
                .labelStyle(.iconOnly)
                // Biểu tượng trơn như các nút cạnh nó: bấm là in loại đang xem, giữ chuột ra menu In GT, In cả hồ sơ, Lưu PDF
                // (cũng ở menu Tệp).
                .menuStyle(.button)
                .buttonStyle(.borderless)
                .menuIndicator(.hidden)
                .fixedSize()
                // Nút tách đôi chỉ biểu tượng không tự có tên cho trình đọc màn hình, chỉ có tooltip.
                .accessibilityLabel("In \(name)")
                .help("In \(name) (⌘P)")
                .disabled(!model.hasPrintablePages(items, scope: .whole) || model.updateInProgress || printer.isShowingPanel)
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
        let form = items.areForms
        Button(count == 1 ? "In cả \(PrintScope.whole.name(form: form))…" : "In \(count) hồ sơ…") { printer.print(items, scope: .whole, model: model) }
            .disabled(blocked || !model.hasPrintablePages(items, scope: .whole))
        Button("In GT\(who)…") { printer.print(items, scope: .only(.gt), model: model) }
            .disabled(blocked || !model.hasPrintablePages(items, scope: .only(.gt)))
        Button("In \(DocumentKind.gcn.title(form: form))\(who)…") { printer.print(items, scope: .only(.gcn), model: model) }
            .disabled(blocked || !model.hasPrintablePages(items, scope: .only(.gcn)))
        if items.haveAddedSignature {
            Button("In Đơn không chữ ký\(who)…") { printer.print(items, scope: .only(.gcn), model: model, signed: false) }
                .disabled(blocked)
        }
        Button("Lưu bản in thành PDF…") { printer.savePDF(items, scope: .whole, model: model) }
            .disabled(blocked || !model.hasPrintablePages(items, scope: .whole))
        Divider()
    }
}
