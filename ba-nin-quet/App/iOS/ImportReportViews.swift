import PDFKit
import SmartDocCore
import SwiftUI

/// Bảng mở từ nút "…" của khu Quét: lô vừa mở để kiểm tra, hoặc Dữ liệu đã nhập. Mỗi bảng một ngăn điều hướng riêng: hồ
/// sơ, PDF và sửa tên đều mở ngay trong bảng.
struct ImportSheetView: View {
    let sheet: ImportSheet
    @ObservedObject private var imports = PhoneImports.shared
    @Environment(\.dismiss) private var dismiss

    var body: some View {
        NavigationStack {
            Group {
                switch sheet {
                case .check:
                    if let id = imports.openedID { ImportReportView(lotID: id) }
                case .library:
                    ImportLibraryView()
                }
            }
            .navigationDestination(for: ImportRoute.self) { route in
                switch route {
                case .lot(let id): ImportReportView(lotID: id)
                case .item(let lot, let key): ImportCaseView(lotID: lot, key: key)
                case .file(let lot, let name): ImportFileView(lotID: lot, name: name)
                }
            }
            .toolbar {
                ToolbarItem(placement: .cancellationAction) {
                    Button { dismiss() } label: { Image(systemName: "xmark") }
                        .accessibilityLabel("Đóng")
                }
            }
        }
    }
}

// MARK: Dữ liệu đã nhập

/// Các lô PDF cũ đã chép vào máy, lô vừa nhận thêm file trước. Lần nhập vừa xong hiện kết quả ở đầu bảng.
struct ImportLibraryView: View {
    @ObservedObject private var imports = PhoneImports.shared

    var body: some View {
        List {
            if let report = imports.lastImport {
                Section {
                    ForEach(PhoneImports.importSummary(report), id: \.self) { line in
                        Text(line).font(.subheadline)
                    }
                } header: {
                    Label(PhoneImports.importTitle(report),
                          systemImage: report.failure != nil ? "exclamationmark.triangle.fill" : "checkmark.circle.fill")
                        .foregroundStyle(report.failure != nil ? .orange : .green)
                }
            }
            if let problem = imports.libraryProblem {
                Section {
                    Label(problem, systemImage: "exclamationmark.triangle").foregroundStyle(.orange)
                }
            }
            Section {
                ForEach(imports.libraryLots) { lot in
                    NavigationLink(value: ImportRoute.lot(lot.id)) {
                        VStack(alignment: .leading, spacing: 3) {
                            Text(lot.name).font(.headline).monospacedDigit()
                            Text("\(lot.files.count) PDF")
                                .font(.subheadline)
                                .foregroundStyle(.secondary)
                        }
                        .padding(.vertical, 2)
                    }
                }
            } footer: {
                if imports.damagedLots > 0 {
                    Text("\(imports.damagedLots) lô hỏng sổ ghi, đã giữ nguyên để phục hồi.")
                }
            }
        }
        .overlay {
            if imports.libraryLots.isEmpty, imports.lastImport == nil, imports.libraryProblem == nil {
                ContentUnavailableView("Chưa có dữ liệu đã nhập", systemImage: "archivebox")
            }
        }
        .navigationTitle("Dữ liệu đã nhập")
        .navigationBarTitleDisplayMode(.inline)
    }
}

// MARK: Bảng kiểm tra một lô

/// Kết quả kiểm tra một lô: hồ sơ lỗi trước, rồi cảnh báo, rồi hồ sơ đạt; PDF không phải GCN/GT ở cuối. Chạm một hồ sơ để
/// xem PDF và sửa tên.
struct ImportReportView: View {
    let lotID: UUID
    @ObservedObject private var imports = PhoneImports.shared

    var body: some View {
        let lot = imports.reports[lotID]
        Group {
            if let lot {
                list(lot)
            } else if let problem = imports.reportErrors[lotID] {
                ContentUnavailableView("Không đọc được lô", systemImage: "exclamationmark.triangle", description: Text(problem))
            } else {
                ProgressView().frame(maxWidth: .infinity, maxHeight: .infinity)
            }
        }
        .navigationTitle(lot?.name ?? imports.libraryLots.first { $0.id == lotID }?.name ?? "")
        .navigationBarTitleDisplayMode(.inline)
        .task(id: imports.libraryLots.first { $0.id == lotID }) { imports.prepareLibraryLot(lotID) }
    }

    private func list(_ lot: CheckedLot) -> some View {
        let cases = lot.report.cases
        let errors = cases.filter(\.hasError), warnings = cases.filter(\.hasWarning), passed = cases.filter { $0.issues.isEmpty }
        return List {
            if lot.verifying {
                Section {
                    ProgressView(value: Double(lot.verified), total: Double(max(lot.toVerify, 1))) {
                        Text("Đang đọc lại số seri \(lot.verified)/\(lot.toVerify)")
                            .font(.subheadline)
                            .monospacedDigit()
                    }
                }
            }
            section("Lỗi", errors, lot: lot)
            section("Cảnh báo", warnings, lot: lot)
            section("Đạt", passed, lot: lot)
            if !lot.report.otherFiles.isEmpty {
                Section {
                    ForEach(lot.report.otherFiles, id: \.self) { name in
                        NavigationLink(value: ImportRoute.file(lot: lot.id, name: name)) {
                            Label(name, systemImage: "doc.richtext")
                                .lineLimit(1)
                                .truncationMode(.middle)
                        }
                    }
                } header: {
                    Text("PDF rời · \(lot.report.otherFiles.count)")
                }
            }
        }
    }

    @ViewBuilder private func section(_ title: String, _ items: [CaseReport], lot: CheckedLot) -> some View {
        if !items.isEmpty {
            Section {
                ForEach(items) { item in
                    NavigationLink(value: ImportRoute.item(lot: lot.id, key: item.key)) {
                        ImportReportRow(item: item)
                    }
                }
            } header: {
                Text("\(title) · \(items.count)")
            }
        }
    }
}

/// Một hồ sơ trong bảng kiểm tra: dấu tình trạng, số seri (hay mã đơn), số trang GCN và GT, rồi từng điều cần sửa.
struct ImportReportRow: View {
    let item: CaseReport

    var body: some View {
        HStack(alignment: .firstTextBaseline, spacing: 10) {
            Image(systemName: item.hasError ? "xmark.octagon.fill" : item.hasWarning ? "exclamationmark.circle.fill" : "checkmark.circle.fill")
                .foregroundStyle(item.hasError ? Color.red : item.hasWarning ? Color.orange : Color.green)
                .accessibilityHidden(true)
            VStack(alignment: .leading, spacing: 2) {
                Text(item.displayName)
                    .font(.body.monospaced())
                    .lineLimit(1)
                    .truncationMode(.middle)
                Text(pages)
                    .font(.caption.monospacedDigit())
                    .foregroundStyle(.secondary)
                ForEach(item.issues, id: \.self) { issue in
                    Text(issue.message)
                        .font(.subheadline)
                        .foregroundStyle(issue.isError ? Color.red : Color.secondary)
                }
            }
        }
        .padding(.vertical, 2)
        .accessibilityElement(children: .combine)
    }

    private var pages: String {
        func count(_ document: DocumentInfo?) -> String { document.map { "\($0.pageCount)" } ?? "–" }
        return "GCN \(count(item.gcn)) · GT \(count(item.gt))"
    }
}

// MARK: Một hồ sơ

/// PDF của một hồ sơ, GCN hoặc GT, cùng các điều cần sửa. Tên file chưa đúng thì có nút Sửa tên ngay trên trang.
struct ImportCaseView: View {
    @ObservedObject private var imports = PhoneImports.shared
    /// Lô và hồ sơ đang xem; đổi sang bản đã lưu sau khi sửa tên.
    @State private var lotID: UUID
    @State private var key: String
    @State private var kind: DocumentKind
    @State private var renaming: RenameTarget?

    /// Hồ sơ đang sửa tên, chốt lúc bấm: bảng sửa tên không đóng ngang khi lô đổi sang bản đã lưu.
    private struct RenameTarget: Identifiable {
        let id = UUID()
        let lot: CheckedLot
        let item: CaseReport
    }

    init(lotID: UUID, key: String) {
        _lotID = State(initialValue: lotID)
        _key = State(initialValue: key)
        let item = PhoneImports.shared.reports[lotID]?.report.cases.first { $0.key == key }
        _kind = State(initialValue: item?.gcn == nil && item?.gt != nil ? .gt : .gcn)
    }

    private var lot: CheckedLot? { imports.reports[lotID] }
    private var item: CaseReport? { lot?.report.cases.first { $0.key == key } }

    var body: some View {
        Group {
            if let lot, let item {
                content(item, lot: lot)
            } else {
                ContentUnavailableView("Không còn hồ sơ này", systemImage: "doc")
            }
        }
        .navigationTitle(item?.displayName ?? "")
        .navigationBarTitleDisplayMode(.inline)
        .sheet(item: $renaming) { target in
            ImportRenameSheet(lot: target.lot, item: target.item) { savedLot, savedKey in
                lotID = savedLot
                key = savedKey
            }
        }
    }

    private func content(_ item: CaseReport, lot: CheckedLot) -> some View {
        let url = kind == .gcn ? item.gcn?.url : item.gt?.url
        return VStack(spacing: 0) {
            Picker("Loại giấy", selection: $kind) {
                Text("GCN").tag(DocumentKind.gcn)
                Text("GT").tag(DocumentKind.gt)
            }
            .pickerStyle(.segmented)
            .padding(.horizontal, 16)
            .padding(.vertical, 8)
            if !item.issues.isEmpty {
                issues(item, lot: lot)
            }
            if let url {
                ImportPDFView(url: url)
                    .ignoresSafeArea(edges: .bottom)
            } else {
                ContentUnavailableView("Không có \(kind.rawValue)", systemImage: "doc")
                    .frame(maxHeight: .infinity)
            }
        }
    }

    private func issues(_ item: CaseReport, lot: CheckedLot) -> some View {
        VStack(alignment: .leading, spacing: 4) {
            ForEach(item.issues, id: \.self) { issue in
                Label(issue.message, systemImage: issue.isError ? "xmark.octagon.fill" : "exclamationmark.circle.fill")
                    .foregroundStyle(issue.isError ? Color.red : Color.orange)
            }
            if item.hasFileNameIssue {
                Button { renaming = RenameTarget(lot: lot, item: item) } label: {
                    Label("Sửa tên file", systemImage: "pencil")
                }
                .buttonStyle(.bordered)
                .disabled(imports.renaming || imports.libraryProgress != nil)
                .padding(.top, 2)
            }
        }
        .font(.subheadline)
        .frame(maxWidth: .infinity, alignment: .leading)
        .padding(.horizontal, 16)
        .padding(.bottom, 8)
    }
}

/// Một PDF không phải GCN hay GT của lô.
struct ImportFileView: View {
    let lotID: UUID
    let name: String
    @ObservedObject private var imports = PhoneImports.shared

    var body: some View {
        Group {
            if let folder = imports.reports[lotID]?.folder {
                ImportPDFView(url: folder.appendingPathComponent(name))
                    .ignoresSafeArea(edges: .bottom)
            } else {
                ContentUnavailableView("Không còn file này", systemImage: "doc")
            }
        }
        .navigationTitle(name)
        .navigationBarTitleDisplayMode(.inline)
    }
}

/// Xem một PDF, các trang nối nhau theo chiều dọc, vừa bề ngang màn hình.
struct ImportPDFView: UIViewRepresentable {
    let url: URL

    func makeUIView(context: Context) -> PDFView {
        let view = PDFView()
        view.displayMode = .singlePageContinuous
        view.displayDirection = .vertical
        view.backgroundColor = .secondarySystemBackground
        view.autoScales = true
        return view
    }

    func updateUIView(_ view: PDFView, context: Context) {
        guard view.document?.documentURL != url else { return }
        view.document = PDFDocument(url: url)
        view.autoScales = true
    }
}

// MARK: Sửa tên

/// Sửa tên GCN và GT của một hồ sơ theo số seri, xem tên hiện tại và tên mới trước khi đổi. Như bản Mac: lô trong Dữ liệu
/// đã nhập đổi tên tại chỗ; lô mở từ Tệp được lưu một bản vào thư viện rồi sửa trên bản đó.
struct ImportRenameSheet: View {
    let lot: CheckedLot
    let item: CaseReport
    let onDone: (UUID, String) -> Void
    @ObservedObject private var imports = PhoneImports.shared
    @Environment(\.dismiss) private var dismiss
    @State private var text: String
    @State private var working = false

    init(lot: CheckedLot, item: CaseReport, onDone: @escaping (UUID, String) -> Void) {
        self.lot = lot
        self.item = item
        self.onDone = onDone
        _text = State(initialValue: item.serialOnCover ?? item.serial?.description ?? item.key)
    }

    private var serial: Serial? { Serial(text) }
    private var renames: [FileRename] { serial.map(item.fileRenames) ?? [] }

    /// Thư viện kiểm lại lúc đổi tên; ở đây chỉ để báo sớm.
    private var conflict: String? {
        func key(_ name: String) -> String { name.precomposedStringWithCanonicalMapping.lowercased() }
        func names(_ item: CaseReport) -> [String] {
            var names = [item.gcn, item.gt].compactMap { $0?.url.lastPathComponent } + item.duplicateFiles
            for case .unreadable(let name) in item.issues { names.append(name) }
            return names
        }
        let own = Set([item.gcn, item.gt].compactMap { $0.map { key($0.url.lastPathComponent) } })
        let others = Set((lot.report.cases.flatMap(names) + lot.report.otherFiles).map(key)).subtracting(own)
        return renames.first { others.contains(key($0.proposed)) }?.proposed
    }

    private var problem: String? {
        if serial == nil { return "Số seri chưa đúng dạng." }
        if let conflict { return "Trong lô đã có \(conflict)." }
        if renames.isEmpty { return "Tên file đã đúng." }
        return nil
    }

    var body: some View {
        NavigationStack {
            Form {
                Section {
                    TextField("Số seri", text: $text)
                        .font(.body.monospaced())
                        .textInputAutocapitalization(.characters)
                        .autocorrectionDisabled()
                        .submitLabel(.done)
                } header: {
                    Text("Số seri")
                } footer: {
                    if let read = item.serialOnCover {
                        Text("Trên GCN đọc được \(read). Đối chiếu với bìa trước khi đổi tên.")
                    }
                }
                if !renames.isEmpty {
                    Section("Đổi tên") {
                        ForEach(renames, id: \.self) { rename in
                            VStack(alignment: .leading, spacing: 4) {
                                Text(rename.current)
                                    .foregroundStyle(.secondary)
                                    .strikethrough()
                                Label(rename.proposed, systemImage: "arrow.turn.down.right")
                            }
                            .font(.callout.monospaced())
                            .lineLimit(1)
                            .truncationMode(.middle)
                        }
                    }
                }
                Section {
                    if let problem {
                        Label(problem, systemImage: "exclamationmark.circle").foregroundStyle(.red)
                    }
                } footer: {
                    Text(lot.isLibrary
                         ? "Nội dung PDF giữ nguyên, chỉ đổi tên trong Dữ liệu đã nhập."
                         : "Bản gốc ở \(lot.name) giữ nguyên. App lưu một bản vào Dữ liệu đã nhập rồi sửa tên trên bản đó.")
                }
            }
            .navigationTitle("Sửa tên file")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) {
                    Button { dismiss() } label: { Image(systemName: "xmark") }
                        .accessibilityLabel("Hủy")
                        .disabled(working)
                }
                ToolbarItem(placement: .confirmationAction) {
                    if working {
                        ProgressView()
                    } else {
                        Button { save() } label: { Image(systemName: "checkmark") }
                            .accessibilityLabel(lot.isLibrary ? "Sửa tên" : "Lưu bản đã sửa")
                            .disabled(problem != nil || imports.renaming)
                    }
                }
            }
        }
        .presentationDetents([.medium, .large])
        .interactiveDismissDisabled(working)
    }

    private func save() {
        guard let serial, problem == nil else { return }
        working = true
        Task {
            let saved = await imports.repairFileNames(lotID: lot.id, item: item, serial: serial)
            working = false
            guard let saved else { return }
            onDone(saved, serial.compact)
            dismiss()
        }
    }
}
