import PDFKit
import SmartDocCore
import SwiftUI
import UniformTypeIdentifiers

struct ContentView: View {
    @EnvironmentObject private var model: AppModel
    @EnvironmentObject private var updater: UpdateManager
    @EnvironmentObject private var drive: DriveManager
    @State private var dropTargeted = false

    var body: some View {
        NavigationSplitView {
            // Kiểu nhãn đặt trong từng cột. Đặt trên cả NavigationSplitView thì nút thu thanh bên của
            // hệ thống cũng hiện chữ, không đủ chỗ cạnh ba nút cửa sổ và bị đẩy vào ».
            SidebarView()
                .labelStyle(.titleAndIcon)
                .navigationSplitViewColumnWidth(min: 170, ideal: 200, max: 260)
        } content: {
            Group {
                if model.currentBatch != nil {
                    BatchView()
                } else if model.currentLot != nil {
                    LotView()
                } else if case .imported = model.selection {
                    ProgressView("Đang mở lô…")
                } else {
                    ContentUnavailableView("Chọn một lô", systemImage: "tray.2")
                }
            }
            .labelStyle(.titleAndIcon)
            .navigationSplitViewColumnWidth(min: 420, ideal: 500)
        } detail: {
            Group {
                if model.currentBatch != nil {
                    CaseDetailView()
                } else {
                    LotDetailView()
                }
            }
            .labelStyle(.titleAndIcon)
        }
        .overlay(alignment: .bottom) {
            if let notice = model.notice {
                Label(notice, systemImage: "checkmark.circle.fill")
                    .padding(.horizontal, 16)
                    .padding(.vertical, 10)
                    .background(.regularMaterial, in: Capsule())
                    .shadow(radius: 4)
                    .padding(.bottom, 18)
                    .transition(.move(edge: .bottom).combined(with: .opacity))
            }
        }
        .animation(.easeOut(duration: 0.2), value: model.notice)
        .onDrop(of: [.fileURL], isTargeted: $dropTargeted) { providers in
            for provider in providers {
                _ = provider.loadObject(ofClass: URL.self) { url, _ in
                    if let url { Task { @MainActor in model.open([url]) } }
                }
            }
            return true
        }
        .overlay {
            if dropTargeted {
                RoundedRectangle(cornerRadius: 12)
                    .strokeBorder(Color.accentColor, style: StrokeStyle(lineWidth: 3, dash: [8]))
                    .padding(6)
                    .allowsHitTesting(false)
            }
        }
        .alert(item: $model.alert) { item in
            Alert(title: Text(item.title), message: Text(item.message), dismissButton: .default(Text("Đóng")))
        }
        .confirmationDialog(model.prompt?.title ?? "", isPresented: Binding(get: { model.prompt != nil }, set: { if !$0 { model.prompt = nil } }), presenting: model.prompt) { prompt in
            Button(prompt.confirm) { prompt.action() }
            Button("Hủy", role: .cancel) {}
        } message: { prompt in
            Text(prompt.message)
        }
        .sheet(item: $updater.sheet) { _ in UpdateSheet() }
        .sheet(item: $drive.draft) { _ in DriveUploadSheet() }
        .sheet(item: $drive.result) { _ in DriveResultSheet() }
        .overlay {
            if model.isExporting {
                VStack(spacing: 10) {
                    ProgressView(value: model.exportProgress).frame(width: 220)
                    Text("Đang xuất lô…")
                }
                .padding(24)
                .background(.regularMaterial, in: RoundedRectangle(cornerRadius: 14))
            }
            if model.isImporting {
                VStack(spacing: 10) {
                    ProgressView(value: model.importProgress).frame(width: 220)
                    Text("Đang nhập dữ liệu cũ…")
                }
                .padding(24)
                .background(.regularMaterial, in: RoundedRectangle(cornerRadius: 14))
            }
            if drive.isUploading { DriveProgressView() }
        }
    }
}

// MARK: Thanh bên

/// Lệnh chính luôn hiện đủ ở thanh bên, nằm ngoài danh sách cuộn.
struct SidebarActions: View {
    @EnvironmentObject private var model: AppModel
    @EnvironmentObject private var updater: UpdateManager
    @EnvironmentObject private var drive: DriveManager

    private func action(_ title: String, _ symbol: String, _ run: @escaping () -> Void) -> some View {
        Button(action: run) {
            Label {
                Text(title)
            } icon: {
                // Icon rộng khác nhau, cố định cột để chữ thẳng hàng.
                Image(systemName: symbol).frame(width: 18)
            }
            .lineLimit(1)
            .frame(maxWidth: .infinity, alignment: .leading)
        }
    }

    /// Bấm là tải ngay; mũi tên để đổi thư mục trước khi gửi.
    private var uploadAction: some View {
        Menu {
            if let name = drive.folderName { Text("Đang dùng: \(name)") }
            Button(drive.chosenFolderID == nil ? "Chọn thư mục Drive…" : "Đổi thư mục Drive…") { drive.changeFolder() }
        } label: {
            Label {
                Text("Tải lên Drive")
            } icon: {
                Image(systemName: "icloud.and.arrow.up").frame(width: 18)
            }
            .lineLimit(1)
            .frame(maxWidth: .infinity, alignment: .leading)
        } primaryAction: {
            drive.requestUpload()
        }
    }

    var body: some View {
        VStack(spacing: 6) {
            action("Lô mới", "plus") { model.newBatch() }
            action("Mở lô", "folder") { model.showOpenPanel() }
            action("Nhập dữ liệu cũ", "tray.and.arrow.down") { model.showImportPanel() }
                .disabled(model.isImporting || model.updateInProgress)
            action("Xuất lô", "square.and.arrow.up") { model.exportCurrent() }
                .disabled(model.currentBatch == nil || model.isExporting || drive.isUploading)
            uploadAction
                .disabled(model.currentBatch == nil || drive.isUploading || model.isExporting)
            action("Cập nhật", "arrow.down.circle") { updater.check() }
        }
        .buttonStyle(.bordered)
        .controlSize(.large)
        .labelStyle(.titleAndIcon)
        .padding(10)
    }
}

struct SidebarView: View {
    @EnvironmentObject private var model: AppModel
    @State private var renaming: Batch?
    @State private var newName = ""
    @State private var deleting: Batch?

    /// Chỉ nhắc, không tự xóa: mất hồ sơ nghiêm trọng hơn giữ thêm vài ngày.
    private func isDueForCleanup(_ batch: Batch) -> Bool {
        guard let exported = batch.exportedAt else { return false }
        return Date().timeIntervalSince(exported) > 7 * 24 * 3600
    }

    var body: some View {
        VStack(spacing: 0) {
            batchList
            Divider()
            SidebarActions()
        }
        .alert("Đổi tên lô", isPresented: Binding(get: { renaming != nil }, set: { if !$0 { renaming = nil } })) {
            TextField("Tên lô", text: $newName)
            Button("Lưu") { if let renaming { model.rename(batch: renaming, to: newName) } }
            Button("Hủy", role: .cancel) {}
        }
        .confirmationDialog("Xóa lô \(deleting?.name ?? "")?", isPresented: Binding(get: { deleting != nil }, set: { if !$0 { deleting = nil } })) {
            Button("Xóa lô", role: .destructive) { if let deleting { model.delete(batch: deleting) } }
            Button("Hủy", role: .cancel) {}
        } message: {
            Text("Ảnh trong lô sẽ bị xóa. File đã xuất không bị ảnh hưởng.")
        }
    }

    private var batchList: some View {
        List(selection: $model.selection) {
            Section("Lô đang làm") {
                ForEach(model.batches) { batch in
                    HStack {
                        Label(batch.name, systemImage: batch.isUploaded ? "checkmark.icloud"
                              : batch.exportedAt == nil ? "tray.full"
                              : batch.changedSinceExport ? "arrow.clockwise.circle" : "checkmark.circle")
                            .help(batch.exportedAt != nil && batch.changedSinceExport ? "Lô đã đổi hoặc cần dựng lại PDF. Hãy xuất lại trước khi gửi." : "")
                        Spacer()
                        if isDueForCleanup(batch) {
                            Image(systemName: "trash.circle").foregroundStyle(.orange)
                                .help("Lô đã xuất hơn 7 ngày. Hãy xóa nếu không cần nữa.")
                        }
                        Text("\(batch.cases.count)").foregroundStyle(.secondary).monospacedDigit()
                    }
                    .tag(SidebarItem.batch(batch.id))
                    .contextMenu {
                        Button("Đổi tên lô…") {
                            newName = batch.name
                            renaming = batch
                        }
                        Button("Xóa lô…", role: .destructive) { deleting = batch }
                    }
                }
            }
            if !model.lots.isEmpty {
                Section("Đã mở để kiểm tra") {
                    ForEach(model.lots) { lot in
                        HStack {
                            Label(lot.name, systemImage: "doc.text.magnifyingglass")
                            Spacer()
                            if lot.report.errorCount > 0 {
                                Text("\(lot.report.errorCount)").foregroundStyle(.red).monospacedDigit()
                            }
                        }
                        .tag(SidebarItem.report(lot.folder))
                        .contextMenu { Button("Đóng") { model.close(lot: lot) } }
                    }
                }
            }
            if !model.importedLots.isEmpty {
                Section("Dữ liệu đã nhập") {
                    ForEach(model.importedLots) { lot in
                        HStack {
                            Label(lot.name, systemImage: "archivebox")
                            Spacer()
                            Text("\(lot.files.count)").foregroundStyle(.secondary).monospacedDigit()
                        }
                        .tag(SidebarItem.imported(lot.id))
                    }
                }
            }
            if let problem = model.libraryProblem {
                Section {
                    Label("Chưa dùng được dữ liệu đã nhập", systemImage: "exclamationmark.triangle")
                        .foregroundStyle(.red)
                        .help(problem)
                }
            }
            if model.damagedCount + model.damagedImportCount > 0 {
                Section {
                    Label("\(model.damagedCount + model.damagedImportCount) lô bị hỏng, chưa mở được", systemImage: "exclamationmark.triangle")
                        .foregroundStyle(.red)
                }
            }
        }
        .listStyle(.sidebar)
    }
}

// MARK: Lô đang làm

struct StatusBadge: View {
    let record: CaseRecord

    var body: some View {
        if record.awaitsCover {
            Image(systemName: "clock").foregroundStyle(.secondary).help("Chờ GCN")
        } else {
            icon
        }
    }

    @ViewBuilder private var icon: some View {
        switch record.serialStatus {
        case .pending: ProgressView().controlSize(.small).help("Đang đọc số seri")
        // Hai trạng thái cùng một dấu tích vì đều đã có tên; khác nhau ở mô tả và trợ năng.
        case .auto:
            Image(systemName: "checkmark.circle.fill").foregroundStyle(.green)
                .help("Tự đặt tên").accessibilityLabel("Tự đặt tên")
        case .confirmed:
            Image(systemName: "checkmark.circle.fill").foregroundStyle(.green)
                .help("Đã xác nhận").accessibilityLabel("Đã xác nhận")
        case .suggested: Image(systemName: "questionmark.circle.fill").foregroundStyle(.orange).help("Chờ xác nhận tên")
        case .missing: Image(systemName: "exclamationmark.triangle.fill").foregroundStyle(.red).help("Chưa có tên")
        }
    }
}

/// Nút dùng lại GT. Bấm là lấy hồ sơ gần nhất; mũi tên mở danh sách hồ sơ khác.
struct ReuseGTMenu: View {
    @EnvironmentObject private var model: AppModel
    let caseID: UUID
    let batchID: UUID

    var body: some View {
        let sources = model.gtSources(for: caseID, in: batchID)
        if let first = sources.first {
            Menu {
                ForEach(sources) { source in
                    Button(source.title) { model.reuseGT(from: source, for: caseID, in: batchID) }
                }
            } label: {
                Label("Dùng GT của \(first.name)", systemImage: "doc.on.doc")
            } primaryAction: {
                model.reuseGT(from: first, for: caseID, in: batchID)
            }
            .controlSize(.large)
            .fixedSize()
            .help("Dùng khi cùng một người có nhiều GCN. Mũi tên để chọn hồ sơ khác.")
            // Camera đang mở thì chờ bản quét về, tránh có hai nguồn GT cho một hồ sơ.
            .disabled(model.updateInProgress || model.awaitingScan)
        }
    }
}

struct ScanBanner: View {
    @EnvironmentObject private var model: AppModel
    @Environment(\.openWindow) private var openWindow

    /// Hồ sơ đang chờ quét có thể thuộc lô khác lô đang xem.
    private func caseName(_ batchID: UUID, _ caseID: UUID) -> String {
        guard let batch = model.batches.first(where: { $0.id == batchID }) else { return "" }
        let name = batch.cases.first { $0.id == caseID }?.displayName ?? ""
        return batch.id == model.currentBatch?.id ? name : "\(name) (lô \(batch.name))"
    }

    private func scanButton(_ title: String, symbol: String, prominent: Bool = true, first: DocumentKind = .gcn) -> some View {
        ContinuityScanButton(title: title, symbol: symbol, prominent: prominent,
                             onReceive: { model.receive(pasteboard: $0) },
                             onOpen: { model.noteScanRequested(first: first) })
            .disabled(model.updateInProgress || model.desk != nil)
    }

    private var enhanceToggle: some View {
        Toggle("Tự làm rõ màu", isOn: $model.autoEnhance)
            .toggleStyle(.switch)
            .controlSize(.small)
            .fixedSize()
            .help("Áp dụng cho lượt quét mới. Trang đã lưu không tự đổi, tắt lại được từng trang.")
    }

    private func deskButton(first: DocumentKind = .gcn) -> some View {
        Button {
            Task { if await model.openDesk(first: first) != nil { openWindow(id: "desk") } }
        } label: {
            Label("Camera trên bàn", systemImage: "camera.viewfinder")
        }
        .controlSize(.large)
        .disabled(model.updateInProgress || model.awaitingScan)
        .help("iPhone đặt cố định nhìn xuống giấy, xem trực tiếp trên Mac, nhấn phím cách để chụp.")
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            if !model.failedScans.isEmpty {
                HStack {
                    Label("\(model.failedScans.count) bản quét chưa lưu được", systemImage: "exclamationmark.triangle.fill").foregroundStyle(.red)
                    Spacer()
                    Button("Thử lại") { model.retryFailedScan() }
                    Button("Bỏ một bản") { model.discardFailedScan() }
                }
            }
            switch model.step {
            case .idle:
                HStack {
                    Text("Hồ sơ mới: chọn giấy quét trước").font(.headline)
                    Spacer()
                    enhanceToggle
                }
                HStack {
                    scanButton("Quét GCN", symbol: "doc.viewfinder")
                    scanButton("Quét GT trước", symbol: "person.text.rectangle", prominent: false, first: .gt)
                    deskButton()
                }
                Text("Số seri lấy từ mặt ngoài GCN. Quét xong nhấn Lưu trên iPhone.")
                    .font(.callout).foregroundStyle(.secondary)
                Button("Không thấy iPhone trong menu?") { model.showInboxInFinder() }
                    .buttonStyle(.link).font(.callout)
            case .gt(let batchID, let caseID):
                Text("Bước 2/2: Quét GT của \(caseName(batchID, caseID))").font(.headline)
                HStack {
                    scanButton("Quét GT", symbol: "person.text.rectangle")
                    deskButton()
                    ReuseGTMenu(caseID: caseID, batchID: batchID)
                    Button("Bỏ qua GT") { model.cancelStep() }.controlSize(.large)
                }
            case .gcn:
                Text("Bước 2/2: Quét GCN cho hồ sơ này").font(.headline)
                HStack {
                    scanButton("Quét GCN", symbol: "doc.viewfinder")
                    deskButton()
                    Button("Để sau") { model.cancelStep() }.controlSize(.large)
                }
                Text("Quét mặt ngoài GCN trước. App đọc số seri trên bìa, GT dùng chung số này.")
                    .font(.callout).foregroundStyle(.secondary)
            case .recapture:
                Text("Quét lại một trang").font(.headline)
                HStack {
                    scanButton("Quét lại", symbol: "arrow.clockwise")
                    Button("Hủy") { model.cancelStep() }.controlSize(.large)
                }
            }
            if model.desk != nil {
                Label("Camera trên bàn đang mở", systemImage: "camera.viewfinder")
                    .font(.callout).foregroundStyle(.secondary)
            }
            if model.awaitingScan {
                HStack(spacing: 8) {
                    ProgressView().controlSize(.small)
                    Text("Đang chờ bản quét từ iPhone").font(.callout).foregroundStyle(.secondary)
                    Button("Hủy chờ") { model.cancelWaiting() }.buttonStyle(.link).font(.callout)
                }
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .padding(14)
        .background(.quaternary.opacity(0.5))
    }
}

struct BatchView: View {
    @EnvironmentObject private var model: AppModel

    var body: some View {
        VStack(spacing: 0) {
            ScanBanner()
            Divider()
            if let batch = model.currentBatch {
                if batch.cases.isEmpty {
                    ContentUnavailableView {
                        Label("Lô \(batch.name) chưa có hồ sơ", systemImage: "doc.viewfinder")
                    } description: {
                        Text("Nhấn Quét hồ sơ mới. Bạn cũng có thể kéo PDF vào đây.")
                    }
                    .frame(maxHeight: .infinity)
                } else {
                    List(batch.cases.reversed(), selection: $model.selectedCase) { record in
                        CaseRow(record: record).tag(record.id)
                    }
                    Divider()
                    footer(batch)
                }
            }
        }
        .frame(maxHeight: .infinity, alignment: .top)
        .navigationTitle(model.currentBatch?.name ?? "")
    }

    private func footer(_ batch: Batch) -> some View {
        let awaiting = batch.cases.filter(\.awaitsCover).count
        let unnamed = batch.cases.filter { !$0.serialStatus.isNamed && !$0.awaitsCover }.count
        return HStack {
            Text("\(batch.cases.count) hồ sơ, \(batch.pageCount) trang").monospacedDigit()
            Spacer()
            if awaiting > 0 {
                Label("Chờ GCN: \(awaiting)", systemImage: "clock").foregroundStyle(.secondary)
            }
            if unnamed > 0 {
                Label("Cần xử lý tên: \(unnamed)", systemImage: "exclamationmark.circle").foregroundStyle(.orange)
            } else if awaiting == 0 {
                Label("Đã có đủ tên", systemImage: "checkmark.circle.fill").foregroundStyle(.green)
            }
        }
        .font(.callout)
        .padding(.horizontal, 14)
        .padding(.vertical, 8)
    }
}

struct CaseRow: View {
    let record: CaseRecord

    var body: some View {
        HStack(spacing: 10) {
            StatusBadge(record: record).frame(width: 20)
            Text(record.displayName).font(.body.monospaced()).lineLimit(1)
            Spacer()
            count("GCN", record.gcnPages.count, normal: record.gcnPages.count == 2)
            if record.gtCopiedFrom != nil {
                Image(systemName: "doc.on.doc").foregroundStyle(.secondary).help("GT dùng lại từ hồ sơ khác")
            }
            count("GT", record.gtPages.count, normal: !record.gtPages.isEmpty && record.gtPages.count % 2 == 0)
        }
        .padding(.vertical, 3)
    }

    private func count(_ label: String, _ value: Int, normal: Bool) -> some View {
        Text("\(label) \(value == 0 ? "–" : String(value))")
            .font(.callout.monospacedDigit())
            .foregroundStyle(normal ? Color.secondary : Color.orange)
            .frame(width: 58, alignment: .trailing)
    }
}

// MARK: Chi tiết hồ sơ

struct PDFKitView: NSViewRepresentable {
    let document: PDFDocument?
    @Binding var pageIndex: Int

    func makeCoordinator() -> Coordinator { Coordinator(self) }

    func makeNSView(context: Context) -> PDFView {
        let view = PDFView()
        view.autoScales = true
        view.displayMode = .singlePage
        view.displaysPageBreaks = false
        view.backgroundColor = .underPageBackgroundColor
        NotificationCenter.default.addObserver(context.coordinator, selector: #selector(Coordinator.pageChanged(_:)),
                                               name: .PDFViewPageChanged, object: view)
        return view
    }

    func updateNSView(_ view: PDFView, context: Context) {
        let coordinator = context.coordinator
        coordinator.parent = self
        coordinator.isApplying = true
        defer { coordinator.isApplying = false }
        if view.document !== document {
            view.document = document
            view.autoScales = true
        }
        if let document, let page = document.page(at: min(pageIndex, max(document.pageCount - 1, 0))), view.currentPage !== page {
            view.go(to: page)
        }
    }

    final class Coordinator: NSObject {
        var parent: PDFKitView
        /// Đang đưa state vào view. Gán tài liệu mới làm PDFView báo trang theo số trang cũ,
        /// thông báo lúc này không phải người dùng lật trang.
        var isApplying = false
        init(_ parent: PDFKitView) { self.parent = parent }

        @objc func pageChanged(_ note: Notification) {
            guard !isApplying, let view = note.object as? PDFView, let document = view.document,
                  document === parent.document, let page = view.currentPage else { return }
            let index = document.index(for: page)
            let expected = parent.pageIndex
            guard index != expected else { return }
            // Ghi sau lượt cập nhật hiện tại. Bỏ nếu tài liệu, trang hoặc state đã đổi trong lúc chờ.
            DispatchQueue.main.async {
                guard view.document === document, self.parent.document === document,
                      view.currentPage === page, self.parent.pageIndex == expected else { return }
                self.parent.pageIndex = index
            }
        }
    }
}

struct CaseDetailView: View {
    @EnvironmentObject private var model: AppModel
    @State private var serialText = ""
    @State private var document: PDFDocument?
    @State private var pageIndex = 0
    @State private var confirmDelete = false
    @State private var confirmDeletePage = false
    @State private var confirmClearGT = false
    @State private var cropTarget: CropTarget?
    /// Xem bản trước khi làm rõ. Chỉ đổi phần xem, không đổi lựa chọn đã lưu.
    @State private var showBefore = false
    @FocusState private var serialFocused: Bool

    private var kind: DocumentKind { model.viewedKind }

    var body: some View {
        // Đặt ngoài nhánh có hồ sơ: bản quét đầu tiên của lô về khi nhánh đó chưa hiện.
        detail
            .onChange(of: model.selectedCase) { pageIndex = 0; showBefore = false }
            .onChange(of: model.viewedKind) { pageIndex = 0 }
    }

    @ViewBuilder private var detail: some View {
        if let record = model.currentCase {
            VStack(spacing: 0) {
                serialBar(record)
                Divider()
                Picker("", selection: $model.viewedKind) {
                    Text("GCN (\(record.gcnPages.count))").tag(DocumentKind.gcn)
                    Text("GT (\(record.gtPages.count))").tag(DocumentKind.gt)
                }
                .pickerStyle(.segmented)
                .labelsHidden()
                .frame(width: 240)
                .padding(10)
                if kind == .gt, let source = record.gtCopiedFrom { copiedNote(source) }
                if showBefore {
                    Label("Đang xem bản trước khi làm rõ. File xuất vẫn theo lựa chọn Làm rõ.", systemImage: "eye")
                        .font(.callout)
                        .foregroundStyle(.secondary)
                        .padding(.bottom, 8)
                }
                if document == nil {
                    ContentUnavailableView {
                        Label("Chưa có \(kind.rawValue)", systemImage: "doc")
                    } actions: {
                        if kind == .gt {
                            Button("Quét GT") { model.beginGT(for: record) }
                            if let batch = model.currentBatch { ReuseGTMenu(caseID: record.id, batchID: batch.id) }
                        } else {
                            Button("Quét GCN") { model.beginGCN(for: record) }
                        }
                    }
                } else {
                    PDFKitView(document: document, pageIndex: $pageIndex)
                }
                Divider()
                toolbar(record)
            }
            .task(id: "\(record.id)-\(kind.rawValue)-\(model.previewVersion)-\(showBefore)") {
                serialText = record.serial?.description ?? record.suggestion?.description ?? ""
                let preview = await model.previewDocument(for: record, kind: kind, enhanced: !showBefore)
                guard !Task.isCancelled else { return }
                document = preview
                pageIndex = min(pageIndex, max((document?.pageCount ?? 1) - 1, 0))
            }
            .sheet(item: $cropTarget) { CropEditor(target: $0) }
            .confirmationDialog("Bỏ GT của hồ sơ này?", isPresented: $confirmClearGT) {
                Button("Bỏ GT", role: .destructive) { model.clearGT(record) }
                Button("Hủy", role: .cancel) {}
            } message: {
                Text("GT của hồ sơ khác không bị ảnh hưởng.")
            }
            .confirmationDialog("Xóa hồ sơ \(record.displayName)?", isPresented: $confirmDelete) {
                Button("Xóa hồ sơ", role: .destructive) { model.delete(record) }
                Button("Hủy", role: .cancel) {}
            }
            .confirmationDialog("Xóa trang này?", isPresented: $confirmDeletePage) {
                Button("Xóa trang", role: .destructive) {
                    if let page = currentPage(record) { model.delete(record, kind: kind, page: page) }
                }
                Button("Hủy", role: .cancel) {}
            }
        } else {
            ContentUnavailableView("Chọn một hồ sơ để xem", systemImage: "doc.text")
        }
    }

    private func currentPage(_ record: CaseRecord) -> PageRecord? {
        let pages = record.pages(kind)
        return pages.indices.contains(pageIndex) ? pages[pageIndex] : nil
    }

    /// Dòng trạng thái đứng riêng để thông báo dài xuống dòng mà không làm lệch hàng nhập tên.
    private func serialBar(_ record: CaseRecord) -> some View {
        VStack(alignment: .leading, spacing: 6) {
            // Không dùng fixedSize dọc: cột được đo ở bề rộng gần 0, thông báo dài sẽ cao hơn cả cửa sổ
            // và đẩy toàn bộ cửa sổ chính ra ngoài khung. Ưu tiên cao để không bị cắt chữ.
            Text(statusText(record))
                .font(.callout)
                .foregroundStyle(.secondary)
                .frame(maxWidth: .infinity, alignment: .leading)
                .layoutPriority(1)
            HStack(alignment: .center, spacing: 10) {
                StatusBadge(record: record)
                TextField("Số seri, ví dụ AB 123456", text: $serialText)
                    .textFieldStyle(.roundedBorder)
                    .font(.title3.monospaced())
                    .focused($serialFocused)
                    .onSubmit { model.setSerial(serialText, for: record) }
                Button(record.serialStatus == .suggested ? "Xác nhận" : "Lưu tên") { model.setSerial(serialText, for: record) }
                    .keyboardShortcut(record.serialStatus == .suggested ? .defaultAction : nil)
                    .disabled(serialText.isEmpty || (record.serial?.description == serialText && record.serialStatus.isNamed))
            }
        }
        .padding(12)
    }

    private func statusText(_ record: CaseRecord) -> String {
        if record.awaitsCover { return "Chờ GCN. Số seri sẽ đọc từ bìa GCN." }
        switch record.serialStatus {
        case .pending: return "Đang đọc số seri…"
        case .auto: return "Tự đặt tên. Kiểm tra lại nếu cần."
        case .confirmed: return "Đã xác nhận."
        case .suggested: return "Chưa chắc chắn. Đối chiếu với GCN rồi xác nhận."
        case .missing: return "Không đọc được số seri trên trang 1. Hãy nhập tay, hoặc quét lại với mặt ngoài GCN trước."
        }
    }

    private func copiedNote(_ source: UUID) -> some View {
        Label("GT dùng lại từ \(model.gtSourceName(source) ?? "hồ sơ đã xóa"). Hãy kiểm tra đúng người.", systemImage: "doc.on.doc")
            .font(.callout)
            .foregroundStyle(.secondary)
            .frame(maxWidth: .infinity, alignment: .leading)
            .padding(.horizontal, 12)
            .padding(.bottom, 8)
    }

    /// Sửa trang xếp nhầm, ví dụ quét căn cước khi app đang chờ GCN.
    private func moveMenu(_ record: CaseRecord) -> some View {
        let other = kind == .gcn ? "GT" : "GCN"
        return Menu {
            Button("Chuyển trang này sang \(other)") {
                if let page = currentPage(record) { model.move(record, kind: kind, pages: [page]) }
            }
            Button("Chuyển tất cả sang \(other)") { model.move(record, kind: kind, pages: record.pages(kind)) }
            Divider()
            Button("Đổi chỗ GCN và GT") { model.swapDocuments(record) }
            if kind == .gcn, let page = currentPage(record), !page.canRecrop {
                Divider()
                Toggle("Giữ khổ trang gốc", isOn: Binding(
                    get: { page.keepsFullPage == true },
                    set: { model.setKeepsFullPage($0, record: record, kind: kind, pages: [page]) }))
            }
        } label: {
            Label("Chuyển", systemImage: "arrow.left.arrow.right")
        }
        .fixedSize()
    }

    private func toolbar(_ record: CaseRecord) -> some View {
        HStack(spacing: 8) {
            // Cửa sổ hẹp thì chỉ còn biểu tượng, không để chữ bị cắt cụt.
            ViewThatFits(in: .horizontal) {
                pageTools(record).labelStyle(.titleAndIcon)
                pageTools(record).labelStyle(.iconOnly)
            }
            Spacer(minLength: 8)
            if document != nil {
                Text("Trang \(pageIndex + 1)/\(record.pages(kind).count)").font(.callout).foregroundStyle(.secondary).monospacedDigit().fixedSize()
            }
            Button(role: .destructive) { confirmDelete = true } label: { Text("Xóa hồ sơ") }
                .fixedSize()
        }
        .disabled(document == nil)
        .padding(10)
    }

    /// Bấm để bật hoặc tắt trang đang xem; mũi tên cho cả tài liệu và xem trước/sau.
    private func enhanceMenu(_ record: CaseRecord) -> some View {
        let page = currentPage(record)
        let isOn = page?.enhancement != nil
        return Menu {
            Button("Làm rõ tất cả trang") { model.setEnhancement(.color1, record: record, kind: kind, pages: record.pages(kind)) }
            Button("Tắt làm rõ tất cả trang") { model.setEnhancement(nil, record: record, kind: kind, pages: record.pages(kind)) }
            Divider()
            Toggle("Xem bản trước khi làm rõ", isOn: $showBefore)
        } label: {
            Label(isOn ? "Đang làm rõ" : "Làm rõ", systemImage: isOn ? "wand.and.stars.inverse" : "wand.and.stars")
        } primaryAction: {
            if let page { model.setEnhancement(isOn ? nil : .color1, record: record, kind: kind, pages: [page]) }
        }
        .fixedSize()
        .help("Bật hoặc tắt Làm rõ cho trang này. Ảnh lưu không đổi, tắt là về như cũ.")
    }

    private func pageTools(_ record: CaseRecord) -> some View {
        HStack(spacing: 8) {
            Button { if let page = currentPage(record) { model.rotate(record, kind: kind, page: page) } } label: {
                Label("Xoay", systemImage: "rotate.right")
            }
            .help("Xoay")
            Button { if let page = currentPage(record) { model.beginRecapture(record, kind: kind, page: page) } } label: {
                Label("Quét lại trang", systemImage: "arrow.clockwise")
            }
            .help("Quét lại trang")
            Button {
                if let page = currentPage(record), let batch = model.currentBatch {
                    cropTarget = CropTarget(batchID: batch.id, caseID: record.id, kind: kind, page: page)
                }
            } label: {
                Label("Cắt lại", systemImage: "crop")
            }
            .disabled(currentPage(record)?.canRecrop != true)
            .help("Chỉnh vùng cắt, hoặc về ảnh gốc. Bản quét PDF từ Scan Documents không cần cắt lại.")
            enhanceMenu(record)
            Button(role: .destructive) { confirmDeletePage = true } label: {
                Label("Xóa trang", systemImage: "trash")
            }
            .help("Xóa trang")
            if kind == .gt {
                Button(role: .destructive) { confirmClearGT = true } label: { Text("Bỏ GT") }
            }
            moveMenu(record)
        }
        .fixedSize()
    }
}

// MARK: Lô đã mở để kiểm tra

struct LotView: View {
    @EnvironmentObject private var model: AppModel

    var body: some View {
        if let lot = model.currentLot {
            VStack(spacing: 0) {
                summary(lot)
                Divider()
                List(selection: $model.selectedReportCase) {
                    ForEach(lot.report.cases) { item in
                        ReportRow(item: item).tag(item.id)
                    }
                    if lot.isImported, !lot.report.otherFiles.isEmpty {
                        Section("PDF rời") {
                            ForEach(lot.report.otherFiles, id: \.self) { name in
                                Label(name, systemImage: "doc.richtext")
                                    .lineLimit(1)
                                    .truncationMode(.middle)
                                    .tag(OpenedLot.looseID(name))
                            }
                        }
                    }
                }
            }
            .navigationTitle(lot.name)
        }
    }

    private func summary(_ lot: OpenedLot) -> some View {
        let report = lot.report
        return VStack(alignment: .leading, spacing: 6) {
            if lot.isImported, report.cases.isEmpty {
                Label("\(report.otherFiles.count) PDF", systemImage: "doc.richtext").font(.headline.monospacedDigit())
            } else {
                HStack(spacing: 14) {
                    Label("\(report.okCount) đạt", systemImage: "checkmark.circle.fill").foregroundStyle(.green)
                    Label("\(report.warningCount) cảnh báo", systemImage: "exclamationmark.circle.fill").foregroundStyle(.orange)
                    Label("\(report.errorCount) lỗi", systemImage: "xmark.octagon.fill").foregroundStyle(.red)
                }
                .font(.headline.monospacedDigit())
            }
            if lot.verifying {
                ProgressView("Đang đọc lại số seri \(lot.verified)/\(report.cases.count)", value: Double(lot.verified), total: Double(max(report.cases.count, 1)))
                    .font(.callout)
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .padding(14)
        .background(.quaternary.opacity(0.5))
    }
}

struct ReportRow: View {
    let item: CaseReport

    var body: some View {
        VStack(alignment: .leading, spacing: 3) {
            HStack(spacing: 10) {
                Image(systemName: item.hasError ? "xmark.octagon.fill" : item.hasWarning ? "exclamationmark.circle.fill" : "checkmark.circle.fill")
                    .foregroundStyle(item.hasError ? Color.red : item.hasWarning ? Color.orange : Color.green)
                    .frame(width: 20)
                Text(item.displayName).font(.body.monospaced()).lineLimit(1)
                Spacer()
                Text("GCN \(item.gcn.map { String($0.pageCount) } ?? "–")").font(.callout.monospacedDigit()).foregroundStyle(.secondary)
                Text("GT \(item.gt.map { String($0.pageCount) } ?? "–")").font(.callout.monospacedDigit()).foregroundStyle(.secondary)
            }
            ForEach(item.issues, id: \.self) { issue in
                Text(issue.message).font(.callout).foregroundStyle(issue.isError ? Color.red : Color.secondary).padding(.leading, 30)
            }
        }
        .padding(.vertical, 2)
    }
}

struct LotDetailView: View {
    @EnvironmentObject private var model: AppModel
    @State private var kind: DocumentKind = .gcn
    @State private var pageIndex = 0
    @State private var document: PDFDocument?

    private var item: CaseReport? {
        model.currentLot?.report.cases.first { $0.id == model.selectedReportCase }
    }

    private var loose: URL? { model.currentLot?.looseFile(model.selectedReportCase) }

    private var url: URL? { loose ?? (kind == .gcn ? item?.gcn?.url : item?.gt?.url) }

    private var title: String? { item?.displayName ?? loose?.lastPathComponent }

    /// PDFKitView hiện từng trang một, nên tài liệu nhiều trang cần nút chuyển.
    private var pager: some View {
        HStack(spacing: 12) {
            Button { pageIndex -= 1 } label: { Label("Trang trước", systemImage: "chevron.left") }
                .disabled(pageIndex == 0)
            Text("Trang \(pageIndex + 1)/\(document?.pageCount ?? 0)").font(.callout.monospacedDigit())
            Button { pageIndex += 1 } label: { Label("Trang sau", systemImage: "chevron.right") }
                .disabled(pageIndex + 1 >= document?.pageCount ?? 0)
        }
        .labelStyle(.iconOnly)
        .padding(8)
    }

    var body: some View {
        if let title {
            VStack(spacing: 0) {
                HStack {
                    Text(title).font(.title3.monospaced()).lineLimit(1).truncationMode(.middle)
                    Spacer()
                    if item != nil {
                        Picker("", selection: $kind) {
                            Text("GCN").tag(DocumentKind.gcn)
                            Text("GT").tag(DocumentKind.gt)
                        }
                        .pickerStyle(.segmented)
                        .labelsHidden()
                        .frame(width: 160)
                    }
                    if let url {
                        Button { NSWorkspace.shared.activateFileViewerSelecting([url]) } label: {
                            Label("Hiện trong Finder", systemImage: "folder")
                        }
                    }
                }
                .padding(12)
                Divider()
                if document == nil {
                    ContentUnavailableView(loose == nil ? "Không có \(kind.rawValue)" : "Không mở được PDF", systemImage: "doc")
                } else {
                    PDFKitView(document: document, pageIndex: $pageIndex)
                    if (document?.pageCount ?? 0) > 1 { pager }
                }
            }
            .task(id: url) {
                pageIndex = 0
                document = url.flatMap { PDFDocument(url: $0) }
            }
        } else {
            ContentUnavailableView("Chọn một hồ sơ để xem", systemImage: "doc.text")
        }
    }
}
