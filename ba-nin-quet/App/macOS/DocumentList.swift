import AppKit
import SmartDocCore
import SwiftUI

enum DocumentRow: Hashable {
    case record(batch: UUID, caseID: UUID)
    case report(source: SidebarItem, rowID: String)
    case file(DocumentSearchResult)

    // Vùng chọn bám theo file. Kết quả hiển thị vẫn so cả nhãn để SwiftUI vẽ lại tên lô mới.
    private enum ID: Hashable {
        case record(UUID, UUID)
        case report(SidebarItem, String)
        case file(DocumentSearchResult.ID)
    }
    private var id: ID {
        switch self {
        case .record(let batch, let id): return .record(batch, id)
        case .report(let source, let rowID): return .report(source, rowID)
        case .file(let result): return .file(result.id)
        }
    }

    static func == (lhs: Self, rhs: Self) -> Bool { lhs.id == rhs.id }
    func hash(into hasher: inout Hasher) { hasher.combine(id) }

    var source: SidebarItem {
        switch self {
        case .record(let batch, _): return .batch(batch)
        case .report(let source, _): return source
        case .file(let hit): return hit.source
        }
    }

    /// GCN và GT trong kết quả tìm đều thuộc hàng hồ sơ của cùng một lô đang làm.
    var workingCaseRow: DocumentRow? {
        switch self {
        case .record: return self
        case .file(let hit):
            guard case .batch(let batch) = hit.source, let id = hit.caseID else { return nil }
            return .record(batch: batch, caseID: id)
        case .report: return nil
        }
    }
}

struct DocumentSelectionSummary {
    let rowCount: Int
    var cases = 0
    var gcn = 0
    var gt = 0
    var otherPDFs = 0
    /// Tờ đơn của hồ sơ đơn, đếm riêng với GCN.
    var forms = 0

    mutating func addFile(_ kind: DocumentKind?, form: Bool = false) {
        switch kind {
        case .gcn: if form { forms += 1 } else { gcn += 1 }
        case .gt: gt += 1
        case nil: otherPDFs += 1
        }
    }

    var title: String {
        let unit = cases == rowCount ? "hồ sơ" : cases == 0 ? "file" : "mục"
        return "Đã chọn \(rowCount) \(unit)"
    }
    var footer: String { cases == 0 ? title : "\(title) · \(gcn + forms + gt + otherPDFs) file" }
    var breakdown: String {
        // Vùng chọn chỉ gồm hồ sơ đơn thì không có GCN nào để đếm.
        var parts = forms > 0 && gcn == 0 ? ["\(forms) Đơn"] : forms > 0 ? ["\(gcn) GCN", "\(forms) Đơn"] : ["\(gcn) GCN"]
        parts.append("\(gt) GT")
        if otherPDFs > 0 { parts.append("\(otherPDFs) PDF khác") }
        return parts.joined(separator: " · ")
    }
}

extension AppModel {
    func reportLot(for source: SidebarItem) -> OpenedLot? {
        switch source {
        case .report(let url): return lots.first { $0.id == url }
        case .imported(let id): return importedReports[id]
        case .batch: return nil
        }
    }

    func documentRows(in source: SidebarItem) -> [DocumentRow] {
        if case .batch(let id) = source {
            return batches.first { $0.id == id }?.cases.reversed().map { .record(batch: id, caseID: $0.id) } ?? []
        }
        guard let lot = reportLot(for: source) else { return [] }
        return lot.report.cases.map { .report(source: source, rowID: $0.id) }
            + lot.report.otherFiles.map { .report(source: source, rowID: OpenedLot.looseID($0)) }
    }

    var documentSelection: Set<DocumentRow> {
        if !multipleRows.isEmpty { return multipleRows }
        if isSearching { return searchDocument.map { [.file($0)] } ?? [] }
        if case .batch(let batch) = selection, let selectedCase { return [.record(batch: batch, caseID: selectedCase)] }
        if let selection, let selectedReportCase { return [.report(source: selection, rowID: selectedReportCase)] }
        return []
    }

    func selectDocumentRows(_ rows: Set<DocumentRow>) {
        guard rows != documentSelection else { return }
        if rows.count == 1, let row = rows.first {
            multipleRows = []
            switch row {
            case .record(let batch, let caseID):
                selection = .batch(batch)
                selectedCase = caseID
            case .report(let source, let rowID):
                selection = source
                selectedReportCase = rowID
                searchDocument = nil
            case .file(let hit):
                selectSearchResult(hit)
            }
        } else {
            selectedCase = nil
            selectedReportCase = nil
            searchDocument = nil
            multipleRows = rows
        }
    }

    func summary(for rows: Set<DocumentRow>) -> DocumentSelectionSummary {
        var summary = DocumentSelectionSummary(rowCount: rows.count)
        if isSearching {
            for case .file(let hit) in rows { summary.addFile(hit.kind, form: hit.isForm) }
            return summary
        }
        for source in Set(rows.map(\.source)) {
            if case .batch(let id) = source, let batch = batches.first(where: { $0.id == id }) {
                for record in batch.cases where rows.contains(.record(batch: id, caseID: record.id)) {
                    summary.cases += 1
                    // Hồ sơ đơn luôn có tờ đơn: trang quét, hay bản app dựng.
                    if record.hasDocument(.gcn) { summary.addFile(.gcn, form: record.isForm) }
                    if !record.gtPages.isEmpty { summary.addFile(.gt) }
                }
            } else if let lot = reportLot(for: source) {
                for item in lot.report.cases where rows.contains(.report(source: source, rowID: item.id)) {
                    summary.cases += 1
                    for name in item.fileNames { summary.addFile(Naming.parse(fileName: name)?.kind) }
                }
                for name in lot.report.otherFiles where rows.contains(.report(source: source, rowID: OpenedLot.looseID(name))) {
                    summary.addFile(nil)
                }
            }
        }
        return summary
    }
}

/// Use the native list's range, toggle, keyboard and accessibility selection for every document list.
/// `menu` là menu chuột phải cho các dòng dưới con trỏ (cả vùng chọn khi bấm vào dòng đã chọn); phím Delete gọi `onDelete`
/// với vùng chọn đang hiện.
struct DocumentList<Rows: View, MenuItems: View>: View {
    @EnvironmentObject private var model: AppModel
    let items: [DocumentRow]
    var onDelete: ((Set<DocumentRow>) -> Void)? = nil
    /// Danh sách có dòng hồ sơ đang làm (`CaseRow`: ảnh bìa, tên với tên người ở dòng dưới): dòng cao theo `caseRowHeight`.
    var caseRows = false
    @ViewBuilder let rows: () -> Rows
    @ViewBuilder let menu: (Set<DocumentRow>) -> MenuItems

    /// Chiều cao mặc định của một dòng, không thấp hơn dòng hồ sơ một dòng chữ (`CaseRow`, `ReportRow`: 31,5 pt). Dòng thêm vào
    /// lúc đang mở một hồ sơ (Đơn mới, bản quét mới) có khi không được bảng đo lại và giữ chiều cao mặc định: mặc định
    /// 24 pt của bảng làm dòng đó thấp hơn các dòng khác, vùng chọn hụt và chữ lệch xuống.
    static var rowHeight: CGFloat { 32 }
    /// Như `rowHeight`, cho dòng hai tầng của `CaseRow` (số seri hay mã đơn, tên người bên dưới, ảnh bìa 36 pt): ô nội
    /// dung cao 43 pt.
    static var caseRowHeight: CGFloat { 44 }

    var body: some View {
        let visible = Set(items)
        let selected = model.documentSelection.intersection(visible)
        VStack(spacing: 0) {
            ScrollViewReader { proxy in
                List(selection: Binding(get: { model.documentSelection.intersection(visible) }, set: { new in
                    let updated = new.intersection(visible)
                    if updated != model.documentSelection.intersection(visible) { model.selectDocumentRows(updated) }
                })) { rows() }
                .environment(\.defaultMinListRowHeight, caseRows ? Self.caseRowHeight : Self.rowHeight)
                .contextMenu(forSelectionType: DocumentRow.self) { rows in menu(rows.intersection(visible)) }
                .onDeleteCommand {
                    if let onDelete, !selected.isEmpty { onDelete(selected) }
                }
                .background(DocumentClickSupport())
                .onChange(of: model.rowToReveal, initial: true) { _, row in
                    guard let row, visible.contains(row) else { return }
                    proxy.scrollTo(row, anchor: .center)
                    model.rowToReveal = nil
                }
            }
            // Chỉ khi chọn từ hai dòng: một dòng thì phần chi tiết đã là hồ sơ ấy, thêm thanh "Đã chọn 1 hồ sơ" chỉ chồng
            // lên thanh đáy của lô thành hai thanh.
            if selected.count > 1 {
                Divider()
                Text(model.summary(for: selected).footer)
                    .font(.callout.monospacedDigit())
                    .frame(maxWidth: .infinity, alignment: .leading)
                    .padding(.horizontal, 14)
                    .bottomBar()
            }
        }
        .onChange(of: items, initial: true) { _, newItems in
            guard !model.multipleRows.isEmpty else { return }
            let remaining = model.multipleRows.intersection(newItems)
            if remaining != model.multipleRows { model.selectDocumentRows(remaining) }
        }
    }
}

extension DocumentList where MenuItems == EmptyView {
    /// Danh sách không có menu chuột phải (lô đã mở để kiểm tra).
    init(items: [DocumentRow], @ViewBuilder rows: @escaping () -> Rows) {
        self.init(items: items, onDelete: nil, rows: rows, menu: { _ in EmptyView() })
    }
}

/// On document rows, Control-left-click has the same toggle semantics as Command-left-click.
/// Keep secondary clicks, the sidebar and every other window on their usual AppKit path.
private struct DocumentClickSupport: NSViewRepresentable {
    func makeNSView(context: Context) -> EventView { EventView() }
    func updateNSView(_ nsView: EventView, context: Context) {}
    static func dismantleNSView(_ nsView: EventView, coordinator: ()) { nsView.stopMonitoring() }

    final class EventView: NSView {
        private var monitor: Any?

        override func hitTest(_ point: NSPoint) -> NSView? { nil }

        override func viewDidMoveToWindow() {
            super.viewDidMoveToWindow()
            stopMonitoring()
            guard window != nil else { return }
            monitor = NSEvent.addLocalMonitorForEvents(matching: [.leftMouseDown, .leftMouseUp, .leftMouseDragged]) { [weak self] event in
                self?.handle(event) ?? event
            }
        }

        private func handle(_ event: NSEvent) -> NSEvent {
            guard let window, event.window === window, bounds.contains(convert(event.locationInWindow, from: nil)),
                  let content = window.contentView else { return event }
            var hit = content.hitTest(content.superview?.convert(event.locationInWindow, from: nil) ?? event.locationInWindow)
            while let view = hit, !(view is NSTableView) { hit = view.superview }
            guard let table = hit as? NSTableView else { return event }
            let row = table.row(at: table.convert(event.locationInWindow, from: nil))
            guard row >= 0, table.delegate?.tableView?(table, shouldSelectRow: row) != false else { return event }
            let flags = event.modifierFlags
            if flags.contains(.control) {
                return NSEvent.mouseEvent(with: event.type, location: event.locationInWindow,
                                          modifierFlags: flags.subtracting(.control).union(.command),
                                          timestamp: event.timestamp, windowNumber: event.windowNumber, context: nil,
                                          eventNumber: event.eventNumber, clickCount: event.clickCount, pressure: event.pressure) ?? event
            }
            // Open just the clicked row when returning from the multiple-selection summary.
            if event.type == .leftMouseDown, flags.isDisjoint(with: [.shift, .command, .option]),
               table.selectedRowIndexes.count > 1, table.isRowSelected(row) {
                table.selectRowIndexes(IndexSet(integer: row), byExtendingSelection: false)
            }
            return event
        }

        func stopMonitoring() {
            if let monitor { NSEvent.removeMonitor(monitor); self.monitor = nil }
        }
    }
}
