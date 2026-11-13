import SmartDocCore
import SwiftUI

/// Nằm trong phần xem PDF, vì đó là lúc đang đối chiếu giấy tờ với số seri.
struct FileNameRepairBar: View {
    let item: CaseReport
    let lot: OpenedLot
    let page: Int
    @State private var repairing = false

    var body: some View {
        HStack(spacing: 10) {
            Label(item.serialOnCover == nil ? "Tên file chưa đúng mẫu" : "Số seri trong tên khác trên GCN", systemImage: "exclamationmark.circle.fill")
                .foregroundStyle(.orange)
            Spacer()
            Button("Sửa tên…") { repairing = true }
        }
        .font(.callout)
        .padding(.horizontal, 12)
        .padding(.vertical, 6)
        .sheet(isPresented: $repairing) { FileNameRepairSheet(item: item, lot: lot, page: page) }
    }
}

/// Luôn cho xem tên hiện tại và tên mới trước khi đổi. GCN và GT đổi cùng lúc để giữ thành một cặp.
private struct FileNameRepairSheet: View {
    @EnvironmentObject private var model: AppModel
    @Environment(\.dismiss) private var dismiss
    let item: CaseReport
    let lot: OpenedLot
    let page: Int
    @State private var text: String
    @State private var working = false

    init(item: CaseReport, lot: OpenedLot, page: Int) {
        self.item = item
        self.lot = lot
        self.page = page
        _text = State(initialValue: item.serialOnCover ?? item.serial?.description ?? item.key)
    }

    private var serial: Serial? { Serial(text) }
    private var renames: [FileRename] { serial.map(item.fileRenames) ?? [] }

    /// Thư viện kiểm lại lúc đổi tên. Ở đây chỉ để báo sớm.
    private var conflict: String? {
        func key(_ name: String) -> String { name.precomposedStringWithCanonicalMapping.lowercased() }
        let own = Set([item.gcn, item.gt].compactMap { $0.map { key($0.url.lastPathComponent) } })
        let others = Set((lot.report.cases.flatMap(\.fileNames) + lot.report.otherFiles).map(key)).subtracting(own)
        return renames.first { others.contains(key($0.proposed)) }?.proposed
    }

    private var problem: String? {
        if serial == nil { return "Số seri chưa đúng dạng." }
        if let conflict { return "Trong lô đã có \(conflict)." }
        if renames.isEmpty { return "Tên file đã đúng." }
        return model.isBusy && !working ? "App đang quét, xuất hoặc nhập. Hãy chờ xong rồi sửa tên." : nil
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 14) {
            Text("Sửa tên file").font(.headline)
            LabeledContent("Số seri") {
                TextField("Số seri", text: $text)
                    .textFieldStyle(.roundedBorder)
                    .font(.body.monospaced())
                    .labelsHidden()
            }
            if let read = item.serialOnCover {
                Text("Trên GCN đọc được \(read). Đối chiếu với bìa trước khi đổi tên.")
                    .font(.callout)
                    .foregroundStyle(.secondary)
            }
            Grid(alignment: .leading, horizontalSpacing: 10, verticalSpacing: 6) {
                GridRow {
                    Text("Tên hiện tại").foregroundStyle(.secondary)
                    Text("")
                    Text("Tên mới").foregroundStyle(.secondary)
                }
                ForEach(renames, id: \.self) { rename in
                    GridRow {
                        Text(rename.current).lineLimit(1).truncationMode(.middle)
                        Image(systemName: "arrow.right").foregroundStyle(.secondary)
                        Text(rename.proposed).lineLimit(1).truncationMode(.middle)
                    }
                    .font(.callout.monospaced())
                }
            }
            if let problem { Text(problem).foregroundStyle(.red) }
            Text(lot.isImported
                 ? "Nội dung PDF giữ nguyên, chỉ đổi tên trong Dữ liệu đã nhập."
                 : "Bản gốc ở \(lot.name) giữ nguyên. App lưu một bản vào Dữ liệu đã nhập, sửa tên trên bản đó và đóng lô đang mở.")
                .font(.callout)
                .foregroundStyle(.secondary)
                .fixedSize(horizontal: false, vertical: true)
            HStack {
                Spacer()
                Button("Hủy", role: .cancel) { dismiss() }
                    .keyboardShortcut(.cancelAction)
                    .disabled(working)
                Button(lot.isImported ? "Sửa tên" : "Lưu bản đã sửa") {
                    guard let serial else { return }
                    working = true
                    Task {
                        let done = await model.repairFileNames(of: item, serial: serial, page: page)
                        working = false
                        if done { dismiss() }
                    }
                }
                .keyboardShortcut(.defaultAction)
                .disabled(problem != nil || working)
            }
        }
        .padding(20)
        .frame(width: 520)
        .interactiveDismissDisabled(working)
    }
}
