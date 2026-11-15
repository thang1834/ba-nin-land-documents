import SmartDocCore
import SwiftUI

/// Một danh sách cho cả ngày, mới nhất trước. Lô trên đĩa giữ nguyên, mỗi hàng vẫn trỏ về lô sở hữu nó.
struct DayView: View {
    @EnvironmentObject private var model: AppModel
    let day: DayGroup
    @State private var deletion = CaseDeleteRequest()

    private struct DayRecord: Identifiable {
        let batchID: UUID
        let lotName: String
        let record: CaseRecord
        var row: DocumentRow { .record(batch: batchID, caseID: record.id) }
        var id: DocumentRow { row }
    }

    /// Hồ sơ của mọi lô trong ngày theo giờ tạo. Trùng seri ở hai lô vẫn là hai hàng.
    private var records: [DayRecord] {
        let all = day.sources.flatMap { source -> [DayRecord] in
            guard case .batch(let id) = source.id, let batch = model.batches.first(where: { $0.id == id }) else { return [] }
            return batch.cases.reversed().map { DayRecord(batchID: id, lotName: batch.name, record: $0) }
        }
        return all.enumerated().sorted {
            let (first, second) = ($0.element.record.createdAt, $1.element.record.createdAt)
            return first == second ? $0.offset < $1.offset : first > second
        }.map(\.element)
    }

    var body: some View {
        let imports = day.sources.compactMap { source -> ImportedLot? in
            guard case .imported(let id) = source.id else { return nil }
            return model.importedLots.first { $0.id == id }
        }
        // Đếm cả ngày như danh sách (mọi lô đang làm cùng loại với lô đang dùng), không chỉ lô đang dùng: "6 hồ sơ" trên một
        // danh sách 26 dòng là sai lệch.
        let dayBatches = day.sources.compactMap { source -> Batch? in
            guard case .batch(let id) = source.id else { return nil }
            return model.batches.first { $0.id == id }
        }.filter { $0.isLandForm == (model.currentBatch?.isLandForm ?? false) }
        VStack(spacing: 0) {
            if model.currentBatch != nil {
                LotSummaryBar(batches: dayBatches, order: records.map(\.row), day: day)
            } else {
                DaySourceBar(day: day)
                if let lot = model.currentLot {
                    Divider()
                    LotSummary(lot: lot)
                }
            }
            Divider()
            // Chuột phải và phím Delete như danh sách một lô (`CaseRowActions.swift`); chỉ hồ sơ đang làm có lệnh, vùng chọn
            // trải nhiều lô vẫn xóa được.
            DocumentList(items: day.sources.flatMap { model.documentRows(in: $0.id) }, onDelete: { deletion.ask($0, in: model) },
                         caseRows: day.sources.contains(where: \.isBatch)) {
                if day.sources.allSatisfy({ $0.count == 0 }) {
                    Text("Chưa có hồ sơ").foregroundStyle(.secondary)
                }
                ForEach(records) { item in
                    CaseRow(batchID: item.batchID, record: item.record).tag(item.row).id(item.row)
                        .help("Lô \(item.lotName)")
                }
                ForEach(day.sources) { source in rows(for: source) }
            } menu: { rows in
                caseRowMenu(model: model, rows: rows) { deletion.ask($0, in: model) }
            }
            if model.currentBatch != nil { ScanBanner() }
        }
        .animation(.snappy(duration: 0.25), value: ScanBanner.isActive(model))
        .navigationTitle(day.title)
        .caseDeleteDialog($deletion)
        .task(id: imports) {
            for lot in imports { model.prepareImportedLot(lot.id) }
        }
    }

    /// PDF đã nhập hay đã mở không có giờ từng file, nên đứng sau hồ sơ đang làm theo thứ tự lô.
    @ViewBuilder private func rows(for source: DaySource) -> some View {
        switch source.id {
        case .batch:
            EmptyView()
        case .imported(let id):
            if let lot = model.importedReports[id] {
                reportRows(lot, source: source.id)
            } else {
                ImportLoadingView(id: id)
            }
        case .report(let url):
            if let lot = model.lots.first(where: { $0.id == url }) { reportRows(lot, source: source.id) }
        }
    }

    @ViewBuilder private func reportRows(_ lot: OpenedLot, source: SidebarItem) -> some View {
        ForEach(lot.report.cases) { item in
            ReportRow(item: item).tag(DocumentRow.report(source: source, rowID: item.id))
                .help("Lô \(lot.name)")
        }
        ForEach(lot.report.otherFiles, id: \.self) { name in
            Label(name, systemImage: "doc.richtext")
                .lineLimit(1).truncationMode(.middle)
                .tag(DocumentRow.report(source: source, rowID: OpenedLot.looseID(name)))
                .help("Lô \(lot.name)")
        }
    }
}

/// Cả ngày chỉ còn một danh sách, nhưng quét và tải lên vẫn đi vào đúng một lô. Khi đóng chỉ hiện ngày,
/// mở ra mới thấy từng lô. Lô chưa có hồ sơ không có hàng để bấm, nên được chọn ở đây.
private struct DaySourceBar: View {
    @EnvironmentObject private var model: AppModel
    let day: DayGroup

    var body: some View {
        HStack(spacing: 6) {
            Text("Lô đang dùng:").foregroundStyle(.secondary)
            // Tên lô đang dùng, không phải ngày: ngày đã là tiêu đề cửa sổ, và hai lô cùng ngày (15.11.26, 15.11.26-2) chỉ
            // khác nhau ở tên lô.
            Menu(day.sources.first { $0.id == model.selection }?.name ?? day.title) {
                ForEach(day.sources) { source in
                    Toggle("\(source.name) · \(source.typeName) · \(source.count) \(source.isBatch ? "hồ sơ" : "PDF")", isOn: Binding(
                        get: { model.selection == source.id },
                        set: { if $0 { model.selection = source.id } }))
                }
            }
            .menuStyle(.borderlessButton)
            .fixedSize()
            .help("Lô đang dùng")
            Spacer()
        }
        .font(.callout)
        .padding(.horizontal, 14)
        .padding(.vertical, 6)
    }
}

struct ImportLoadingView: View {
    @EnvironmentObject private var model: AppModel
    let id: UUID

    var body: some View {
        Group {
            if let error = model.importErrors[id] {
                VStack(alignment: .leading) {
                    Text(error).foregroundStyle(.secondary)
                    Button("Thử mở lại") { model.prepareImportedLot(id) }
                }
            } else {
                ProgressView("Đang mở lô…")
            }
        }
        .task(id: id) { model.prepareImportedLot(id) }
    }
}

struct DocumentResultsView: View {
    @EnvironmentObject private var model: AppModel

    var body: some View {
        DocumentResults(names: model.holderNames)
    }
}

/// Theo dõi cả phần đọc tên người ở nền: đọc xong hồ sơ nào thì kết quả đang hiện thêm hồ sơ đó.
private struct DocumentResults: View {
    @EnvironmentObject private var model: AppModel
    @ObservedObject var names: HolderNameCatalog

    var body: some View {
        let hits = model.documentSearchResults(for: model.searchText)
        Group {
            if hits.isEmpty {
                ContentUnavailableView("Không tìm thấy giấy tờ", systemImage: "doc.text.magnifyingglass",
                                       description: Text("Không có tên file hay tên người nào khớp với “\(model.searchText)”."))
                    .onAppear { if !model.multipleRows.isEmpty { model.selectDocumentRows([]) } }
            } else {
                DocumentList(items: hits.map(DocumentRow.file)) {
                    ForEach(hits) { hit in
                        VStack(alignment: .leading, spacing: 4) {
                            HStack(spacing: 8) {
                                Label(hit.filename, systemImage: "doc.richtext")
                                    .lineLimit(1).truncationMode(.middle)
                                    .layoutPriority(1)
                                if !hit.names.isEmpty {
                                    Text(hit.names.joined(separator: ", "))
                                        .foregroundStyle(.secondary)
                                        .lineLimit(1).truncationMode(.tail)
                                        .help("Tên đọc được trên giấy tờ: \(hit.names.joined(separator: ", "))")
                                }
                            }
                            Text(DayGroup.label(for: hit.sourceName) + " · " + hit.source.typeName)
                                .font(.caption).foregroundStyle(.secondary)
                                .help("Lô \(hit.sourceName)")
                        }
                        .tag(DocumentRow.file(hit))
                        .padding(.vertical, 2)
                    }
                }
                // SwiftUI đối chiếu từng hàng với bảng cũ, từ vài hàng lên vài nghìn hàng mất nhiều giây. Đổi từ khóa thì dựng bảng mới.
                .id(model.searchText)
            }
        }
        .navigationTitle("Tìm giấy tờ")
        // Hồ sơ cũ chưa đọc xong tên thì chưa tìm được theo tên: nói ra để không tưởng là không có.
        .navigationSubtitle(names.pending > 0 ? "Đang đọc tên người, còn \(names.pending) giấy tờ" : "")
    }
}
