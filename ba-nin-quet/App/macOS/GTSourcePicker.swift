import PDFKit
import SwiftUI

struct GTSourcePicker: View {
    @EnvironmentObject private var model: AppModel
    @Environment(\.dismiss) private var dismiss
    let target: GTCaseID
    @State private var query = ""
    @State private var selection: GTSource?
    @State private var search = GTSourceSearch()
    @State private var sources: [GTSource] = []
    @State private var completed: GTSourceSearch.Request?
    @FocusState private var searching: Bool
    /// Bản xem luôn đi cùng đúng nguồn đã dựng ra nó, để kết quả cũ về muộn không hiện dưới dòng khác.
    @State private var shown: (source: GTSource, document: PDFDocument?)?
    @State private var previewPage = 0

    var body: some View {
        let batch = model.batches.first { $0.id == target.batchID }
        let recipient = batch?.cases.first { $0.id == target.caseID }
        let canReceive = recipient?.gtPages.isEmpty == true
        let request = GTSourceSearch.Request(batches: model.batches, target: target, text: query)
        let ready = completed == request
        let selected = ready ? selection : nil
        let viewed = verified(selected)
        VStack(alignment: .leading, spacing: 12) {
            if let recipient, let batch {
                Text("Dùng GT cho \(recipient.displayName)").font(.headline)
                Text("Lô đích: \(DayGroup.label(for: batch.name))").foregroundStyle(.secondary)
                    .help("Lô \(batch.name)")
            }
            TextField("Tìm seri hoặc tên lô đang làm", text: $query)
                .textFieldStyle(.roundedBorder)
                .focused($searching)
                .onChange(of: query) { selection = nil }
                // Chọn dòng ngay từ ô tìm, khỏi rời bàn phím: ↑↓ đổi dòng, ↩ là Dùng GT.
                .onKeyPress(.downArrow) { step(1) }
                .onKeyPress(.upArrow) { step(-1) }
            HStack(alignment: .top, spacing: 12) {
                List(ready ? sources : [], selection: $selection) { source in
                    VStack(alignment: .leading, spacing: 3) {
                        Text(source.name).font(.body.monospaced())
                        Text("\(DayGroup.label(for: source.otherBatch ?? batch?.name ?? "")) · \(source.pageCount) trang GT")
                            .font(.caption)
                            .foregroundStyle(.secondary)
                    }
                    .padding(.vertical, 2)
                    .help("Lô \(source.otherBatch ?? batch?.name ?? "")")
                    .tag(source)
                }
                .overlay {
                    if !ready {
                        ProgressView()
                    } else if sources.isEmpty {
                        ContentUnavailableView("Không tìm thấy hồ sơ có GT", systemImage: "magnifyingglass")
                    }
                }
                .frame(width: 300)
                preview(of: selected)
                    .frame(maxWidth: .infinity, maxHeight: .infinity)
            }
            HStack {
                Spacer()
                Button("Hủy") { dismiss() }.keyboardShortcut(.cancelAction)
                Button("Dùng GT") {
                    guard let viewed else { return }
                    model.reuseGT(from: viewed, for: target.caseID, in: target.batchID)
                    dismiss()
                }
                .keyboardShortcut(.defaultAction)
                .disabled(viewed == nil || !canReceive || model.updateInProgress || model.awaitingScan || model.isReceiving)
            }
        }
        .padding()
        .frame(width: 780, height: 480)
        .onAppear { searching = true }
        .task(id: request) {
            guard let matches = try? await search.results(for: request), !Task.isCancelled else { return }
            if let selection, !matches.contains(selection) { self.selection = nil }
            sources = matches
            completed = request
            // Dòng đầu (hồ sơ gần nhất, hay kết quả khớp nhất) chọn sẵn: bản xem hiện luôn, ↩ là dùng.
            if self.selection == nil { self.selection = matches.first }
        }
        // Theo dòng đang chọn, không theo `ready`: lô khác làm mới thì vẫn giữ bản xem và trang đang đọc.
        .task(id: selection) {
            shown = nil
            previewPage = 0
            guard let selected = selection else { return }
            let document = await model.previewGT(of: selected)
            // Hủy khi đổi dòng: bản dựng chậm của dòng trước không được ghi đè dòng mới.
            guard !Task.isCancelled else { return }
            shown = (selected, document)
        }
        .onChange(of: canReceive, initial: true) { _, ready in if !ready { dismiss() } }
    }

    /// Dời dòng đang chọn lên (`delta` âm) hay xuống trong kết quả của đúng chữ đang tìm.
    private func step(_ delta: Int) -> KeyPress.Result {
        guard completed?.text == query, !sources.isEmpty else { return .ignored }
        let index = selection.flatMap { sources.firstIndex(of: $0) }.map { $0 + delta } ?? 0
        selection = sources[min(max(index, 0), sources.count - 1)]
        return .handled
    }

    /// Chỉ chép khi đã xem được đúng GT của dòng đang chọn. Đang dựng hoặc dựng lỗi đều chưa được chép.
    private func verified(_ source: GTSource?) -> GTSource? {
        guard let source, let shown, shown.source == source, shown.document != nil else { return nil }
        return source
    }

    @ViewBuilder private func preview(of source: GTSource?) -> some View {
        if let source {
            if let shown, shown.source == source {
                if let document = shown.document {
                    VStack(spacing: 6) {
                        PDFKitView(document: document, pageIndex: $previewPage)
                        if document.pageCount > 1 {
                            HStack {
                                Button { previewPage -= 1 } label: { Image(systemName: "chevron.left") }
                                    .disabled(previewPage == 0)
                                    .help("Trang trước")
                                Text("Trang \(previewPage + 1)/\(document.pageCount)").font(.callout.monospacedDigit())
                                Button { previewPage += 1 } label: { Image(systemName: "chevron.right") }
                                    .disabled(previewPage + 1 >= document.pageCount)
                                    .help("Trang sau")
                            }
                        }
                    }
                } else {
                    ContentUnavailableView("Không mở được GT này", systemImage: "exclamationmark.triangle",
                                           description: Text("Chưa chép được. Hãy chọn nguồn khác."))
                }
            } else {
                ProgressView()
            }
        } else {
            ContentUnavailableView("Chọn một dòng để xem GT", systemImage: "doc.text")
        }
    }
}
