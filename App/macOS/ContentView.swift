import PDFKit
import SmartDocCore
import SwiftUI
import UniformTypeIdentifiers

struct ContentView: View {
    @EnvironmentObject private var model: AppModel
    @EnvironmentObject private var updater: UpdateManager
    @EnvironmentObject private var drive: DriveManager
    @State private var dropTargeted = false
    // Ô sửa có thể tạm ẩn khi tìm tên hoặc mở rộng vùng chọn.
    @State private var serialText = ""
    @State private var serialBase = StoredSerial.empty

    private var storedSerial: StoredSerial {
        guard let batch = model.currentBatch else { return .empty }
        var id = model.selectedCase
        // Khi cột chi tiết nhường chỗ cho thông tin nhóm, tiếp tục theo dõi đúng hồ sơ vừa sửa.
        if id == nil, case let .record(source, previous) = serialBase.row, source == batch.id,
           model.multipleRows.contains(where: { $0.workingCaseRow == serialBase.row }) {
            id = previous
        }
        guard let id, let record = batch.cases.first(where: { $0.id == id }) else { return .empty }
        return StoredSerial(row: .record(batch: batch.id, caseID: id), text: record.serial?.description ?? record.suggestion?.description ?? "",
                            version: record.serialVersion)
    }

    /// Chỉ lấy tên đã lưu khi đổi hồ sơ, ô chưa sửa, hoặc người dùng vừa lưu chính bản nháp này.
    private func syncSerial(_ stored: StoredSerial) {
        if stored.row != serialBase.row || serialText == serialBase.text || Serial(serialText)?.description == stored.text {
            serialText = stored.text
        }
        serialBase = stored
    }

    private func leavesEditedCase(_ item: AppAlert) -> Bool {
        guard let target = item.exportCase, let row = serialBase.row else { return false }
        return serialText != serialBase.text && row == storedSerial.row && row != .record(batch: target.batchID, caseID: target.caseID)
    }

    private var exportAlert: AppAlert? { model.alert?.exportCase == nil ? nil : model.alert }

    // Một lỗi mới có thể đến trong lúc hộp xuất đang mở. Đóng hộp cũ chỉ xóa thông báo của chính nó.
    private var generalAlert: Binding<AppAlert?> {
        Binding(get: { model.alert?.exportCase == nil ? model.alert : nil },
                set: { if model.alert?.exportCase == nil { model.alert = $0 } })
    }

    private var exportAlertPresenter: some View {
        let item = exportAlert
        let showingExportAlert = Binding(get: { exportAlert != nil }, set: { visible in
            if !visible, let item, model.alert?.id == item.id { model.alert = nil }
        })
        return Color.clear
            .alert(item?.title ?? "", isPresented: showingExportAlert, presenting: item) { item in
                if let target = item.exportCase {
                    let open: () -> Void = {
                        guard item.exportPage != nil else {
                            model.openExportCase(batchID: target.batchID, caseID: target.caseID)
                            return
                        }
                        let search = model.searchText, rows = model.documentSelection, kind = model.viewedKind
                        let selected = model.selectedCase, draft = serialText == serialBase.text ? nil : serialText
                        Task {
                            await model.openExportAlert(item) {
                                model.searchText == search && model.documentSelection == rows && model.viewedKind == kind
                                    && model.selectedCase == selected && (serialText == serialBase.text ? nil : serialText) == draft
                            }
                        }
                    }
                    if leavesEditedCase(item) {
                        Button("Bỏ nháp và mở hồ sơ", role: .destructive, action: open)
                    } else {
                        Button(item.exportPage == nil ? "Mở hồ sơ cần xử lý" : "Mở trang lỗi", action: open)
                    }
                    Button("Đóng", role: .cancel) {}.keyboardShortcut(.cancelAction)
                }
            } message: { item in
                Text(leavesEditedCase(item) ? item.message + "\n\nChọn Đóng để tiếp tục sửa số seri đang gõ." : item.message)
            }
    }

    var body: some View {
        let groups = model.dayGroups
        let day = groups.first { $0.sources.contains { $0.id == model.selection } }
        NavigationSplitView {
            // Kiểu nhãn đặt trong từng cột. Đặt trên cả NavigationSplitView thì nút thu thanh bên của
            // hệ thống cũng hiện chữ, không đủ chỗ cạnh ba nút cửa sổ và bị đẩy vào ».
            SidebarView(groups: groups)
                .labelStyle(.titleAndIcon)
                .navigationSplitViewColumnWidth(min: 170, ideal: 200, max: 260)
        } content: {
            Group {
                if model.isSearching {
                    DocumentResultsView()
                } else if let day, day.sources.count > 1 {
                    DayView(day: day)
                } else if model.currentBatch != nil {
                    BatchView()
                } else if model.currentLot != nil {
                    LotView()
                } else if case .imported(let id) = model.selection {
                    ImportLoadingView(id: id)
                } else {
                    ContentUnavailableView("Chọn một lô", systemImage: "tray.2")
                }
            }
            .labelStyle(.titleAndIcon)
            .navigationSplitViewColumnWidth(min: 420, ideal: 500)
        } detail: {
            Group {
                // Camera trên bàn thế chỗ phần xem hồ sơ; thanh bên và danh sách vẫn thấy để biết ảnh vào đâu.
                if let session = model.desk {
                    DeskView(session: session, camera: model.deskCamera)
                } else if !model.multipleRows.isEmpty {
                    let summary = model.summary(for: model.multipleRows)
                    ContentUnavailableView(summary.title, systemImage: "doc.on.doc", description: Text(summary.breakdown))
                } else if model.isSearching && model.searchDocument == nil {
                    ContentUnavailableView("Chọn một giấy tờ để xem", systemImage: "doc.text.magnifyingglass")
                } else if model.currentBatch != nil {
                    CaseDetailView(serialText: $serialText)
                } else if model.currentLot == nil, case .imported(let id) = model.selection, model.searchDocument != nil {
                    ImportLoadingView(id: id)
                } else {
                    LotDetailView()
                }
            }
            .labelStyle(.titleAndIcon)
        }
        .toolbar {
            ToolbarItemGroup(placement: .primaryAction) { MainActions() }
        }
        .overlay(alignment: .bottom) {
            if let notice = model.notice {
                // Dấu tích chỉ cho việc đã xong; lời nhắn về việc đang làm hay chưa làm được mang chữ i.
                Label(notice, systemImage: model.noticeTone == .done ? "checkmark.circle.fill" : "info.circle.fill")
                    .padding(.horizontal, 16)
                    .padding(.vertical, 10)
                    // Bo 19 pt: một dòng trông như viên thuốc, câu dài xuống dòng vẫn gọn.
                    .background(.regularMaterial, in: RoundedRectangle(cornerRadius: 19, style: .continuous))
                    .shadow(radius: 4)
                    .frame(maxWidth: 640)
                    // Nằm trên dải thanh đáy 48 pt và không nhận chuột: không che, không nuốt cú bấm vào hàng nút trang.
                    .padding(.bottom, 58)
                    .padding(.horizontal, 20)
                    .allowsHitTesting(false)
                    .transition(.move(edge: .bottom).combined(with: .opacity))
            }
        }
        .animation(.easeOut(duration: 0.2), value: model.notice)
        .onDrop(of: [.fileURL], isTargeted: $dropTargeted) { providers in
            // Mỗi provider trả URL ở luồng riêng, không theo thứ tự. Gom đủ rồi mới mở theo đúng thứ tự kéo vào: file quét
            // đầu là GCN, file sau là GT của cùng hồ sơ, nên đảo thứ tự là đảo loại giấy.
            let dropped = DroppedFiles(count: providers.count)
            let group = DispatchGroup()
            for (index, provider) in providers.enumerated() {
                group.enter()
                _ = provider.loadObject(ofClass: URL.self) { url, _ in
                    dropped.set(url, at: index)
                    group.leave()
                }
            }
            group.notify(queue: .main) {
                MainActor.assumeIsolated { for url in dropped.urls { model.open([url]) } }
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
        .onChange(of: storedSerial, initial: true) { _, stored in syncSerial(stored) }
        .alert(item: generalAlert) { item in
            Alert(title: Text(item.title), message: Text(item.message), dismissButton: .default(Text("Đóng")))
        }
        .background { exportAlertPresenter }
        .confirmationDialog(model.prompt?.title ?? "", isPresented: Binding(get: { model.prompt != nil }, set: { if !$0 { model.prompt = nil } }), presenting: model.prompt) { prompt in
            Button(prompt.confirm) { prompt.action() }
            Button("Hủy", role: .cancel) {}
        } message: { prompt in
            Text(prompt.message)
        }
        .sheet(item: $updater.sheet) { _ in UpdateSheet() }
        .sheet(item: $drive.draft) { _ in DriveUploadSheet() }
        .sheet(item: $drive.resultSheet) { _ in DriveResultSheet() }
        .overlay {
            if model.isExporting {
                VStack(spacing: 10) {
                    ProgressView(value: model.exportProgress).frame(width: 220)
                    Text("Đang xuất…")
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
            // Bấm Tải lên Drive khi chưa đăng nhập thì trình duyệt mở, còn cửa sổ này trước đây không hiện gì và bấm lại
            // không có tác dụng: nói đang chờ gì, kèm nút thôi.
            if drive.isSigningIn, !drive.isUploading {
                VStack(spacing: 10) {
                    ProgressView()
                    Text("Đang chờ đăng nhập Google trong trình duyệt…")
                    Button("Hủy") { drive.cancelSignIn() }
                }
                .padding(24)
                .background(.regularMaterial, in: RoundedRectangle(cornerRadius: 14))
            }
        }
    }
}

/// URL của các file vừa thả, giữ đúng vị trí kéo vào dù callback về lệch thứ tự và ở luồng khác nhau.
private final class DroppedFiles: @unchecked Sendable {
    private let lock = NSLock()
    private var slots: [URL?]

    init(count: Int) { slots = Array(repeating: nil, count: count) }

    func set(_ url: URL?, at index: Int) {
        lock.withLock { slots[index] = url }
    }

    var urls: [URL] { lock.withLock { slots.compactMap { $0 } } }
}

// MARK: Lệnh chính

/// Sáu lệnh chính ở góc trên bên phải, chỉ có biểu tượng. Tên hiện khi rê chuột và cho trình đọc màn hình.
struct MainActions: View {
    @EnvironmentObject private var model: AppModel
    @EnvironmentObject private var updater: UpdateManager
    @EnvironmentObject private var drive: DriveManager
    @Environment(\.openWindow) private var openWindow

    private func action(_ title: String, _ symbol: String, _ run: @escaping () -> Void) -> some View {
        Button(action: run) { Label(title, systemImage: symbol) }
            .help(title)
    }

    /// Bấm là tải ngay; mũi tên để đổi thư mục trước khi gửi. Thư mục đang dùng có dấu tích, thư mục vừa dùng
    /// đổi bằng một lần bấm, chỉ thư mục mới mới phải chọn trong trình duyệt.
    private var uploadAction: some View {
        let folders = drive.folderChoices
        let current = drive.chosenFolderID
        return Menu {
            ForEach(folders, id: \.id) { folder in
                Toggle(folder.name, isOn: Binding(get: { folder.id == current }, set: { _ in drive.use(folder) }))
            }
            if !folders.isEmpty { Divider() }
            Button(drive.pickFolderTitle) { drive.changeFolder() }
        } label: {
            Label("Tải lên Drive", systemImage: "icloud.and.arrow.up")
        } primaryAction: {
            drive.requestUpload()
        }
        .help("Tải lên Drive")
        // Nút tách đôi dựng menu ở lần mở đầu rồi giữ nguyên: danh sách đổi thì dựng nút mới, để dấu tích và
        // thư mục vừa dùng luôn đúng với hiện tại.
        .id(folders.map { "\($0.id)\n\($0.name)" } + [current ?? ""])
    }

    /// Ngày gom từ hai nguồn trở lên: bấm là xuất cả ngày như cũ, mũi tên để xuất riêng một lô (thư mục và ZIP mang tên
    /// lô ấy). Ngày một lô thì vẫn là nút thường, vì xuất ngày đã là xuất lô đó.
    @ViewBuilder private var exportAction: some View {
        let title = model.selectedDay == nil ? "Xuất lô" : "Xuất ngày"
        let lots = model.exportableLots
        if lots.isEmpty {
            action(title, "square.and.arrow.up") { model.exportCurrent() }
        } else {
            Menu {
                Button("Cả ngày \(model.selectedDay?.title ?? "")") { model.exportCurrent() }
                Divider()
                ForEach(lots) { lot in
                    Button("Chỉ lô \(lot.name) · \(lot.cases.count) hồ sơ") { model.exportLot(lot.id) }
                }
            } label: {
                Label(title, systemImage: "square.and.arrow.up")
            } primaryAction: {
                model.exportCurrent()
            }
            .help(title)
            // Nút tách đôi dựng menu ở lần mở đầu rồi giữ nguyên: danh sách lô đổi thì dựng nút mới.
            .id(lots.map { "\($0.id)\n\($0.name)\n\($0.cases.count)" })
        }
    }

    var body: some View {
        Group {
            action("Lô mới", "plus") { model.newBatch() }
            action("Mở lô", "folder") { model.showOpenPanel() }
            action("Nhập dữ liệu cũ", "tray.and.arrow.down") { model.showImportPanel() }
                .disabled(model.isImporting || model.updateInProgress)
            exportAction
                .disabled((model.currentBatch == nil && model.selectedDay == nil) || !model.multipleRows.isEmpty || model.isExporting || model.isImporting || drive.isUploading)
            uploadAction
                .disabled(model.currentBatch == nil || !model.multipleRows.isEmpty || drive.isUploading || model.isExporting)
            action("Đơn đăng ký đất đai", "doc.text") { openWindow(id: LandFormModel.windowID) }
            action("Cập nhật", "arrow.down.circle") { updater.check() }
        }
        .labelStyle(.iconOnly)
    }
}

// MARK: Thanh bên

struct SidebarView: View {
    @EnvironmentObject private var model: AppModel
    let groups: [DayGroup]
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
                .searchable(text: $model.searchText, placement: .sidebar, prompt: "Tìm seri hoặc tên người")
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
            Text(deleting.map(deleteMessage) ?? "")
        }
    }

    /// Thanh bên chỉ hiện ngày, nên phải nói rõ phần nào bị xóa và phần nào còn lại.
    private func deleteMessage(_ batch: Batch) -> String {
        let shared = groups.first { $0.sources.contains { $0.id == .batch(batch.id) } }.map { $0.sources.count > 1 } ?? false
        let others = shared ? " Các lô khác cùng ngày giữ nguyên." : ""
        return "\(batch.cases.count) hồ sơ và ảnh của riêng lô \(batch.name) sẽ bị xóa.\(others) File đã xuất không bị ảnh hưởng."
    }

    private var batchList: some View {
        let dated = groups.filter(\.isDated)
        let undated = groups.filter { !$0.isDated }
        let selectedDay = Binding<DayGroup.ID?>(
            get: { model.isSearching ? nil : groups.first { $0.sources.contains { $0.id == model.selection } }?.id },
            set: { id in
                guard let group = groups.first(where: { $0.id == id }) else { return }
                if !group.sources.contains(where: { $0.id == model.selection }) {
                    model.selection = group.sources.first?.id
                }
                model.searchText = ""
            })
        return List(selection: selectedDay) {
            if !dated.isEmpty {
                Section("Theo ngày") { ForEach(dated) { groupRow($0) } }
            }
            if !undated.isEmpty {
                Section("Lô khác") {
                    ForEach(undated) { group in groupRow(group) }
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

    private func groupRow(_ group: DayGroup) -> some View {
        let working = group.sources.filter(\.isBatch)
        let records = working.reduce(0) { $0 + $1.count }
        let archives = group.sources.filter { !$0.isBatch }
        let files = archives.reduce(0) { $0 + $1.count }
        let mixed = !working.isEmpty && !archives.isEmpty
        let count = mixed ? "\(records) HS · \(files) PDF" : String(working.isEmpty ? files : records)
        let cleanup = working.contains { source in
            model.batches.contains { .batch($0.id) == source.id && isDueForCleanup($0) }
        }
        return VStack(alignment: .leading, spacing: 2) {
            HStack {
                Label(group.title, systemImage: group.icon)
                    .lineLimit(1)
                Spacer(minLength: 2)
                if cleanup {
                    Image(systemName: "trash.circle").foregroundStyle(.orange)
                        .help("Có lô đã xuất hơn 7 ngày. Không cần nữa thì bấm chuột phải để xóa lô.")
                }
                if !mixed { Text(count).foregroundStyle(.secondary).monospacedDigit() }
            }
            if mixed {
                Text(count)
                    .font(.caption.monospacedDigit())
                    .foregroundStyle(.secondary)
                    .padding(.leading, 22)
            }
        }
        .help(group.sources.map(\.summary).joined(separator: "\n"))
        .tag(group.id)
        .contextMenu {
            if group.sources.count == 1 {
                sourceActions(group.sources[0])
            } else {
                ForEach(group.sources) { source in
                    Menu("\(source.name) · \(source.typeName) · \(source.count) \(source.isBatch ? "hồ sơ" : "PDF")") { sourceActions(source) }
                }
            }
        }
    }

    @ViewBuilder private func sourceActions(_ source: DaySource) -> some View {
        Button("Chọn lô") {
            model.searchText = ""
            model.selection = source.id
        }
        switch source.id {
        case .batch(let id):
            if let batch = model.batches.first(where: { $0.id == id }) {
                // Chỉ hiện khi lô còn trang làm rõ bằng công thức đời trước (ví dụ trang bị loang vì bóng trước 1.0.63).
                let older = batch.olderEnhancementCount
                if older > 0 {
                    Button("Làm rõ lại \(older) trang theo công thức mới") { model.refreshEnhancement(batch: batch) }
                        .disabled(model.updateInProgress || model.isExporting || model.uploadInProgress)
                }
                Button("Đổi tên lô…") { newName = batch.name; renaming = batch }
                Button("Xóa lô…", role: .destructive) { deleting = batch }
            }
        case .report(let url):
            if let lot = model.lots.first(where: { $0.id == url }) {
                Button("Đóng") { model.close(lot: lot) }
            }
        case .imported: EmptyView()
        }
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
    @State private var searchTarget: GTCaseID?

    var body: some View {
        let sources = model.gtSources(for: caseID, in: batchID)
        if let first = sources.first {
            Menu {
                ForEach(sources) { source in
                    Button(source.title) { model.reuseGT(from: source, for: caseID, in: batchID) }
                }
                Divider()
                Button("Tìm hồ sơ có GT…") { searchTarget = GTCaseID(batchID: batchID, caseID: caseID) }
            } label: {
                Label("Dùng GT của \(first.name)", systemImage: "doc.on.doc")
            } primaryAction: {
                model.reuseGT(from: first, for: caseID, in: batchID)
            }
            .controlSize(.large)
            // Cùng bo góc với các nút AppKit trên khung quét (`ScanButtonStyle`); cỡ lớn của SwiftUI mặc định bo viên thuốc.
            .buttonBorderShape(.roundedRectangle)
            .fixedSize()
            .help("Dùng khi cùng một người có nhiều GCN. Mũi tên để chọn hồ sơ khác.")
            // Camera đang mở thì chờ bản quét về, tránh có hai nguồn GT cho một hồ sơ.
            .disabled(model.updateInProgress || model.awaitingScan)
            .sheet(item: $searchTarget) { target in
                GTSourcePicker(target: target)
            }
            .onChange(of: GTCaseID(batchID: batchID, caseID: caseID)) { searchTarget = nil }
        }
    }
}

struct ScanBanner: View {
    @EnvironmentObject private var model: AppModel
    @State private var showPhoneLink = false
    /// Bản quét chưa lưu đang được hỏi bỏ: chốt đúng bản lúc bấm, vì hàng đợi có thể đổi trong lúc hộp hỏi mở.
    @State private var discarding: UUID?
    @State private var showScanTips = false

    /// Phần chi tiết đang có nút Xác nhận là nút mặc định (tên chờ xác nhận). Nút chụp nhường phím Enter, để một cửa
    /// sổ không có hai nút mặc định cùng lúc và Enter không mở camera khi đang đối chiếu tên.
    private var yieldsReturn: Bool {
        model.desk == nil && model.multipleRows.isEmpty && !(model.isSearching && model.searchDocument == nil)
            && model.currentCase?.serialStatus == .suggested
    }

    /// Hồ sơ đang chờ quét có thể thuộc lô khác lô đang xem.
    private func caseName(_ batchID: UUID, _ caseID: UUID) -> String {
        guard let batch = model.batches.first(where: { $0.id == batchID }) else { return "" }
        let name = batch.cases.first { $0.id == caseID }?.displayName ?? ""
        return batch.id == model.currentBatch?.id ? name : "\(name) (lô \(batch.name))"
    }

    /// Trang nào, loại gì, hồ sơ nào: để biết ảnh mới sẽ thay vào đâu.
    private func recaptureTitle(_ batchID: UUID, _ caseID: UUID, _ kind: DocumentKind, _ page: PageRecord) -> String {
        let pages = model.batches.first { $0.id == batchID }?.cases.first { $0.id == caseID }?.pages(kind) ?? []
        let number = pages.firstIndex { $0.id == page.id }.map { " \($0 + 1)" } ?? ""
        return "Quét lại trang\(number) của \(kind.rawValue) · \(caseName(batchID, caseID))"
    }

    /// Một dòng tiêu đề nói đang ở bước nào; cách làm nằm trong tooltip của từng nút, không thành dòng chữ riêng.
    private var title: String {
        switch model.step {
        case .idle: return "Hồ sơ mới"
        case .gt(let batchID, let caseID): return "Bước 2/2 · GT của \(caseName(batchID, caseID))"
        case .gcn: return "Bước 2/2 · GCN"
        case .recapture(let batchID, let caseID, let kind, let page): return recaptureTitle(batchID, caseID, kind, page)
        }
    }

    /// Các nút chụp cùng hàng chia đều bề rộng khung quét (mỗi nút không rộng quá mức này), cùng một kiểu nút AppKit
    /// nên bo góc giống nhau; xem `ScanButtonStyle`.
    private static let captureButtonWidth: CGFloat = 200

    /// Quét qua iPhone (Continuity Camera); menu chọn máy là của hệ thống. Nút mặc định (Enter) là cách chụp dùng lần cuối.
    private func scanButton(_ title: String, symbol: String, help: String, first: DocumentKind = .gcn, main: Bool = false) -> some View {
        ContinuityScanButton(title: title, symbol: symbol, prominent: main && !model.prefersDeskCapture && !yieldsReturn,
                             onReceive: { model.receive(pasteboard: $0) },
                             onOpen: { model.noteScanRequested(first: first) })
            .frame(maxWidth: Self.captureButtonWidth)
            .help(help)
            .disabled(model.updateInProgress || model.desk != nil)
    }

    private func deskButton(first: DocumentKind = .gcn) -> some View {
        PushButton(title: "Camera trên bàn", symbol: "camera.viewfinder", prominent: model.prefersDeskCapture && !yieldsReturn) {
            Task { await model.openDesk(first: first) }
        }
        .frame(maxWidth: Self.captureButtonWidth)
        .disabled(model.updateInProgress || model.awaitingScan || model.desk != nil)
        .help("iPhone đặt cố định nhìn xuống giấy, xem trực tiếp ngay trong cửa sổ này, nhấn phím cách để chụp.")
    }

    /// Việc phụ của hồ sơ mới, chỉ biểu tượng: từ file, quét bằng Finder khi không thấy iPhone, tự làm rõ màu.
    private var secondaryControls: some View {
        HStack(spacing: 6) {
            if let batch = model.currentBatch {
                Button { model.showDocumentFilePanel(batchID: batch.id, caseID: nil, kind: .gcn) } label: {
                    Label("Hồ sơ mới từ file", systemImage: "doc.badge.plus")
                }
                .help("Hồ sơ mới từ file PDF hay ảnh của GCN. Bắt đầu bằng file GT: menu Tệp.")
                .disabled(model.updateInProgress || model.isReceiving || model.desk != nil || model.awaitingScan)
            }
            Button { model.showInboxInFinder() } label: {
                Label("Không thấy iPhone trong menu?", systemImage: "questionmark.circle")
            }
            .help("Không thấy iPhone trong menu quét? Mở thư mục Nhận từ iPhone để quét bằng Finder.")
            Toggle(isOn: $model.autoEnhance) { Label("Tự làm rõ màu", systemImage: "wand.and.stars") }
                .toggleStyle(.button)
                .help("Tự làm rõ màu cho lượt quét mới. Trang đã lưu không đổi, tắt lại được từng trang.")
        }
        .labelStyle(.iconOnly)
    }

    /// Nhận từ nhiều iPhone qua Wi-Fi: bật là mở máy chủ và hiện mã QR. Đang bật thì bấm lại chỉ mở popover; Dừng nằm
    /// trong đó, để một cú bấm nhầm không cắt mạng của cả phòng.
    private var phoneLinkButton: some View {
        Toggle(isOn: Binding(get: { model.phoneLink != nil }, set: { on in
            if on {
                Task {
                    await model.startPhoneLink()
                    showPhoneLink = model.phoneLink != nil
                }
            } else {
                showPhoneLink = true
            }
        })) { Label("Quét từ nhiều iPhone", systemImage: "qrcode") }
        .toggleStyle(.button)
        .labelStyle(.iconOnly)
        .help(model.phoneLink == nil
            ? "Quét từ nhiều iPhone: hiện mã QR, mỗi máy quét mã rồi chụp trong Safari, ảnh về đây thành hồ sơ riêng."
            : "Đang nhận từ iPhone. Bấm để xem mã QR, danh sách máy hoặc dừng.")
        .disabled(model.updateInProgress)
        .overlay(alignment: .topTrailing) {
            if let hub = model.phoneLink { PhoneLinkBadge(hub: hub) }
        }
        .popover(isPresented: $showPhoneLink, arrowEdge: .bottom) {
            if let hub = model.phoneLink { PhoneLinkPanel(hub: hub) }
        }
        // Dừng nhận thì đóng luôn popover, không để lại một bong bóng rỗng.
        .onChange(of: model.phoneLink == nil) { _, stopped in
            if stopped { showPhoneLink = false }
        }
    }

    /// Nút rời bước đang dở, cùng cỡ và bo góc với các nút chụp AppKit.
    private func stepButton(_ title: String) -> some View {
        Button(title) { model.cancelStep() }.controlSize(.large).buttonBorderShape(.roundedRectangle)
    }

    /// Các nút chụp nằm trong một HStack riêng để chia đều bề rộng với nhau; nếu đứng chung với nút cố định thì HStack chia
    /// chỗ còn lại không đều (đo bằng probe: 152 và 200). Nút khác của bước (Dùng GT của…, Bỏ qua, Để sau, Hủy) đứng cạnh
    /// khi đủ chỗ, không thì xuống hàng dưới: hàng dài hơn cột thì SwiftUI căn giữa cả cột rồi cắt hai mép, tiêu đề mất chữ
    /// đầu, nút cuối và cột GT của danh sách mất chữ cuối (đo bằng probe: hàng bước GT rộng 598 trong cột 517).
    private func stepRows<Capture: View, Extras: View>(@ViewBuilder capture: () -> Capture,
                                                       @ViewBuilder extras: () -> Extras) -> some View {
        let captureRow = HStack { capture() }
        let extraRow = HStack { extras() }
        return ViewThatFits(in: .horizontal) {
            HStack { captureRow; extraRow }
            VStack(alignment: .leading, spacing: 8) { captureRow; extraRow }
        }
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            if !model.failedScans.isEmpty {
                // Cột hẹp thì các nút xuống dưới dòng cảnh báo, không để hàng dài hơn cột (xem `stepRows`).
                let warning = Label("\(model.failedScans.count) bản quét chưa lưu được", systemImage: "exclamationmark.triangle.fill")
                    .foregroundStyle(.red)
                let actions = HStack {
                    Button("Thử lại") { model.retryFailedScan() }
                    if let item = model.failedScan, case .recapture = item.target {
                        Button("Lưu bản sao PDF…") { model.saveHeldPDF(item.id) }
                            .disabled(model.savingFailedScan == item.id)
                    }
                    // Bản quét chỉ còn trong bộ nhớ, bỏ là mất: hỏi lại như khi thoát app.
                    Button("Bỏ một bản", role: .destructive) { discarding = model.failedScan?.id }
                        .disabled(model.savingFailedScan == model.failedScan?.id)
                }
                ViewThatFits(in: .horizontal) {
                    HStack { warning; Spacer(); actions }
                    VStack(alignment: .leading, spacing: 6) { warning; actions }
                }
            }
            HStack {
                Text(title).font(.headline).lineLimit(1)
                Spacer()
                if model.step == .idle { secondaryControls }
                phoneLinkButton
            }
            switch model.step {
            case .idle:
                HStack {
                    deskButton()
                    scanButton("Quét GCN", symbol: "doc.viewfinder",
                               help: "Quét mặt ngoài GCN trước bằng iPhone: app đọc số seri trên bìa. Quét xong nhấn Lưu trên iPhone.", main: true)
                    scanButton("Quét GT trước", symbol: "person.text.rectangle",
                               help: "Hồ sơ mới bắt đầu bằng căn cước, GCN quét sau.", first: .gt)
                }
            case .gt(let batchID, let caseID):
                stepRows {
                    deskButton()
                    scanButton("Quét GT", symbol: "person.text.rectangle", help: "Quét căn cước của hồ sơ này bằng iPhone.", main: true)
                } extras: {
                    ReuseGTMenu(caseID: caseID, batchID: batchID)
                    stepButton("Bỏ qua GT")
                }
            case .gcn:
                stepRows {
                    deskButton()
                    scanButton("Quét GCN", symbol: "doc.viewfinder",
                               help: "Quét mặt ngoài GCN trước bằng iPhone: app đọc số seri trên bìa, GT dùng chung số này.", main: true)
                } extras: {
                    stepButton("Để sau")
                }
            case .recapture(_, _, let kind, _):
                stepRows {
                    deskButton(first: kind)
                    scanButton("Quét lại", symbol: "arrow.triangle.2.circlepath.camera",
                               help: "Quét lại trang này bằng iPhone, ảnh mới thay vào đúng chỗ.", main: true)
                } extras: {
                    stepButton("Hủy")
                }
            }
            if model.awaitingScan {
                HStack(spacing: 8) {
                    ProgressView().controlSize(.small)
                    Text("Đang chờ bản quét từ iPhone").font(.callout).foregroundStyle(.secondary)
                    Button("Hủy chờ") { model.cancelWaiting() }.buttonStyle(.link).font(.callout)
                    // Máy quét trên iPhone là của Apple: nó không nhận ra giấy thì app không biết và không có gì trả về.
                    // Cách xử lý nằm sau một dấu hỏi, không thành dòng chữ thường trực.
                    Button { showScanTips.toggle() } label: { Label("iPhone không nhận ra giấy?", systemImage: "questionmark.circle") }
                        .labelStyle(.iconOnly)
                        .buttonStyle(.borderless)
                        .help("iPhone không tự nhận ra giấy? Bấm để xem cách xử lý.")
                        .popover(isPresented: $showScanTips, arrowEdge: .bottom) { ScanTips() }
                }
            } else if model.isReceiving {
                HStack(spacing: 8) {
                    ProgressView().controlSize(.small)
                    Text("Đang xử lý bản quét…").font(.callout)
                }
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .padding(14)
        .background(.quaternary.opacity(0.5))
        .confirmationDialog("Bỏ bản quét chưa lưu?", isPresented: Binding(get: { discarding != nil }, set: { if !$0 { discarding = nil } })) {
            Button("Bỏ bản quét", role: .destructive) {
                // Bản đầu hàng đã đổi (vừa lưu được, hay đã bỏ) thì không bỏ nhầm bản khác.
                if model.failedScan?.id == discarding { model.discardFailedScan() }
            }
            .keyboardShortcut(.defaultAction)
            Button("Hủy", role: .cancel) {}
        } message: {
            Text(discardMessage)
        }
    }

    private var discardMessage: String {
        guard let item = model.failedScans.first(where: { $0.id == discarding }) else { return "" }
        return "\(item.pages.count) trang \(item.target.kind.rawValue) này chỉ còn trong bộ nhớ, chưa nằm trong lô nào. Bỏ rồi không lấy lại được."
    }
}

/// Việc làm được ngay khi màn hình quét của iPhone (Scan Documents của Apple) không tự nhận ra tờ giấy. Nhật ký thật cho
/// thấy ca hay gặp: iPhone đang gắn trên giá ở xa, tờ giấy quá nhỏ trong khung nên máy quét không bắt được.
struct ScanTips: View {
    private func tip(_ symbol: String, _ text: String) -> some View {
        Label(text, systemImage: symbol)
            .font(.callout)
            .fixedSize(horizontal: false, vertical: true)
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 10) {
            Text("iPhone không tự nhận ra giấy?").font(.headline)
            tip("hand.tap", "Bấm nút chụp trên iPhone, kéo bốn góc vào mép giấy, chọn Giữ bản quét rồi Lưu.")
            tip("arrow.up.left.and.arrow.down.right", "Đưa iPhone lại gần để tờ giấy chiếm phần lớn khung, trên nền khác màu giấy và không chói.")
            tip("camera.viewfinder", "iPhone đang gắn trên giá: dùng Camera trên bàn hoặc mã QR, hai cách này do app tự tìm mép giấy.")
            tip("photo", "Giữ Option khi bấm nút Quét để chọn Take Photo: ảnh nét hơn, app tự cắt.")
        }
        .padding(14)
        .frame(width: 340)
    }
}

/// Số iPhone đang gửi, đè lên góc nút QR; theo hub nên đổi ngay khi máy mới tham gia.
struct PhoneLinkBadge: View {
    @ObservedObject var hub: PhoneLinkHub

    var body: some View {
        let count = hub.board.lanes.count
        if count > 0 {
            Text("\(count)")
                .font(.system(size: 9, weight: .bold))
                .foregroundStyle(.white)
                .padding(.horizontal, 4)
                .padding(.vertical, 1)
                .background(Capsule().fill(Color.accentColor))
                .offset(x: 6, y: -6)
                .allowsHitTesting(false)
        }
    }
}

/// Mã QR để từng iPhone quét, liên kết dự phòng, và từng máy đang gửi với hồ sơ đang gom của nó.
struct PhoneLinkPanel: View {
    @EnvironmentObject private var model: AppModel
    @ObservedObject var hub: PhoneLinkHub

    private func status(_ lane: PhoneLane) -> String {
        guard lane.caseID != nil else { return "Chưa gửi ảnh" }
        var parts = ["GCN \(lane.gcnCount) · GT \(lane.gtCount)"]
        if let serial = lane.serial { parts.append(serial) }
        // Người chụp đang thay một trang: người ở Mac biết để không sửa đúng trang ấy lúc này.
        if lane.retake, let page = lane.page { parts.append("đang chụp lại trang \(page.number) \(page.kind.rawValue)") }
        // Máy này không gom hồ sơ mới mà đang chụp thêm vào một hồ sơ có sẵn.
        if lane.pinned { parts.append("đang bổ sung") }
        return parts.joined(separator: " · ")
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 10) {
            if let qr = hub.qr {
                Image(decorative: qr, scale: 1)
                    .interpolation(.none)
                    .resizable()
                    .frame(width: 220, height: 220)
                    .clipShape(RoundedRectangle(cornerRadius: 8))
                    .frame(maxWidth: .infinity)
            }
            Text(hub.url)
                .font(.callout.monospaced())
                .textSelection(.enabled)
                .frame(maxWidth: .infinity)
            Text("iPhone cùng Wi-Fi với Mac: mở Camera, quét mã, chụp trong Safari. Mỗi máy một hồ sơ riêng.")
                .font(.caption)
                .foregroundStyle(.secondary)
            if !hub.board.lanes.isEmpty {
                Divider()
                ForEach(hub.board.lanes) { lane in
                    HStack(spacing: 8) {
                        Image(systemName: "iphone").foregroundStyle(.secondary)
                        VStack(alignment: .leading, spacing: 1) {
                            Text(lane.name).font(.callout)
                            Text(status(lane)).font(.caption).foregroundStyle(.secondary).lineLimit(1)
                        }
                        Spacer()
                        if lane.busy { ProgressView().controlSize(.small) }
                    }
                }
            }
            HStack {
                Button {
                    NSPasteboard.general.clearContents()
                    NSPasteboard.general.setString(hub.url, forType: .string)
                    model.say("Đã chép liên kết.")
                } label: { Label("Chép liên kết", systemImage: "doc.on.doc") }
                    .help("Chép liên kết để gửi cho máy không quét được mã QR.")
                Spacer()
                Button(role: .destructive) { model.stopPhoneLink() } label: { Label("Dừng nhận", systemImage: "stop.circle") }
                    .help("Đóng cổng nhận. Ảnh đã gửi vẫn được lưu.")
            }
        }
        .padding(14)
        .frame(width: 290)
    }
}

/// Chụp bổ sung mặt GCN hay GT còn thiếu bằng điện thoại đang nối qua mã QR: ảnh sắp chụp của máy ấy vào hồ sơ đang xem.
/// Chỉ hiện khi có máy đang nối. Một máy thì là công tắc; nhiều máy thì mở danh sách để chọn máy.
struct PhoneSupplementButton: View {
    @EnvironmentObject private var model: AppModel
    @ObservedObject var hub: PhoneLinkHub
    let batchID: UUID
    let record: CaseRecord

    private func isHere(_ lane: PhoneLane) -> Bool { lane.pinned && lane.caseID == record.id }

    private func binding(_ lane: PhoneLane) -> Binding<Bool> {
        Binding(get: { hub.board.lane(lane.id).map(isHere) ?? false },
                set: { model.setPhoneSupplement($0, lane: lane, batchID: batchID, record: record) })
    }

    var body: some View {
        // Máy đang bổ sung hồ sơ này luôn hiện để còn tắt được, kể cả khi trang web trên máy ấy vừa ngủ.
        let active = hub.activeLanes()
        let lanes = active + hub.board.lanes.filter { lane in isHere(lane) && !active.contains { $0.id == lane.id } }
        let label = Label("Chụp bổ sung từ iPhone", systemImage: "iphone.and.arrow.forward")
        if lanes.count == 1, let lane = lanes.first {
            Toggle(isOn: binding(lane)) { label }
                .toggleStyle(.button)
                .labelStyle(.iconOnly)
                .help(isHere(lane) ? "\(lane.name) đang chụp bổ sung vào hồ sơ này. Bấm để thôi: ảnh sau vào hồ sơ mới."
                                   : "Chụp bổ sung từ \(lane.name): ảnh sắp chụp vào hồ sơ này, GCN hay GT theo nút bấm trên điện thoại.")
        } else if lanes.count > 1 {
            Menu {
                ForEach(lanes) { lane in Toggle(lane.name, isOn: binding(lane)) }
            } label: { label }
            .labelStyle(.iconOnly)
            .fixedSize()
            .help("Chụp bổ sung từ iPhone: ảnh sắp chụp của máy được chọn vào hồ sơ này.")
        }
    }
}

struct BatchView: View {
    @EnvironmentObject private var model: AppModel
    @State private var deletion = CaseDeleteRequest()

    var body: some View {
        VStack(spacing: 0) {
            ScanBanner()
            Divider()
            if let batch = model.currentBatch {
                if batch.cases.isEmpty {
                    ContentUnavailableView {
                        Label("Lô \(DayGroup.label(for: batch.name)) chưa có hồ sơ", systemImage: "doc.viewfinder")
                    } description: {
                        Text("Bấm Camera trên bàn hoặc Quét GCN ở khung trên. Cũng có thể kéo PDF hay ảnh vào đây.")
                    }
                    .frame(maxHeight: .infinity)
                    .onAppear { if !model.multipleRows.isEmpty { model.selectDocumentRows([]) } }
                } else {
                    // Chuột phải và phím Delete dùng chung với danh sách cả ngày, xem `CaseRowActions.swift`.
                    DocumentList(items: model.documentRows(in: .batch(batch.id)), onDelete: { deletion.ask($0, in: model) }) {
                        ForEach(batch.cases.reversed()) { record in
                            let row = DocumentRow.record(batch: batch.id, caseID: record.id)
                            CaseRow(record: record).tag(row).id(row)
                        }
                    } menu: { rows in
                        caseRowMenu(model: model, rows: rows) { deletion.ask($0, in: model) }
                    }
                    if model.multipleRows.isEmpty {
                        Divider()
                        BatchFooter(batch: batch)
                    }
                }
            }
        }
        .frame(maxHeight: .infinity, alignment: .top)
        .navigationTitle(DayGroup.label(for: model.currentBatch?.name ?? ""))
        .caseDeleteDialog($deletion)
    }
}

struct BatchFooter: View {
    let batch: Batch

    var body: some View {
        let check = BatchExporter.check(batch)
        return HStack {
            Text("\(batch.cases.count) hồ sơ, \(batch.pageCount) trang").monospacedDigit()
            Spacer()
            if check.missingCoverCount > 0 {
                Label("Chờ GCN: \(check.missingCoverCount)", systemImage: "clock").foregroundStyle(.secondary)
            }
            if check.nameReviewCount > 0 {
                Label("Cần xử lý tên: \(check.nameReviewCount)", systemImage: "exclamationmark.circle").foregroundStyle(.orange)
            } else if check.readingSerialCount > 0 {
                Label("Đang đọc: \(check.readingSerialCount)", systemImage: "text.viewfinder").foregroundStyle(.secondary)
            } else if check.missingCoverCount == 0 && !batch.cases.isEmpty {
                Label("Đã có đủ tên", systemImage: "checkmark.circle.fill").foregroundStyle(.green)
            }
        }
        .font(.callout)
        .lineLimit(1)
        .padding(.horizontal, 14)
        .bottomBar()
    }
}

extension View {
    /// Mọi thanh đáy cao bằng nhau để đường kẻ phía trên thẳng hàng giữa các cột.
    func bottomBar() -> some View { frame(height: 48) }
}

struct CaseRow: View {
    let record: CaseRecord

    var body: some View {
        HStack(spacing: 10) {
            StatusBadge(record: record).frame(width: 20)
            // Số seri dùng chữ đơn cách; "Chưa có tên", "Chờ GCN" là trạng thái nên nhạt và chữ thường.
            Text(record.displayName)
                .font(record.serialStatus.isNamed ? .body.monospaced() : .body)
                .foregroundStyle(record.serialStatus.isNamed ? Color.primary : Color.secondary)
                .lineLimit(1)
            Spacer()
            PageCounts(gcn: record.gcnPages.count, gt: record.gtPages.count, gcnNormal: record.gcnPages.count == 2,
                       gtNormal: !record.gtPages.isEmpty && record.gtPages.count % 2 == 0)
        }
        .padding(.vertical, 3)
    }
}

/// Cột số trang của mọi danh sách hồ sơ. Mỗi ô có bề rộng cố định để hai cột thẳng hàng giữa các hàng.
struct PageCounts: View {
    let gcn: Int
    let gt: Int
    var gcnNormal = true
    var gtNormal = true

    var body: some View {
        HStack(spacing: 10) {
            count("GCN", gcn, normal: gcnNormal, note: gcn == 0 ? "Chưa có GCN." : "GCN thường có 2 trang: mặt ngoài và mặt trong.")
            count("GT", gt, normal: gtNormal, note: gt == 0 ? "Chưa có GT." : "GT thường có số trang chẵn: hai mặt mỗi thẻ.")
        }
    }

    /// Số trang lạ tô cam; rê chuột để biết vì sao, không chỉ báo bằng màu.
    private func count(_ label: String, _ value: Int, normal: Bool, note: String) -> some View {
        Text("\(label) \(value == 0 ? "–" : String(value))")
            .font(.callout.monospacedDigit())
            .foregroundStyle(normal ? Color.secondary : Color.orange)
            .frame(width: 58, alignment: .trailing)
            .help(normal ? "" : note)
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

/// Giá trị ô seri lấy từ hồ sơ. `version` tăng mỗi lần lưu, kể cả khi lưu lại đúng số cũ.
private struct StoredSerial: Equatable {
    static let empty = StoredSerial(row: nil, text: "", version: 0)
    let row: DocumentRow?
    let text: String
    let version: Int
}

/// Bản xem thuộc về đúng lô, hồ sơ, loại giấy và các bản ghi trang này. Đổi tab hay thay trang cùng UUID đều là nguồn khác.
private struct PreviewSource: Hashable {
    let batchID: UUID?
    let caseID: UUID
    let kind: DocumentKind
    let pages: [PageRecord]
}

private struct PreviewRequest: Hashable {
    let source: PreviewSource
    let version: Int
    let showBefore: Bool
    let original: UUID?
}

struct CaseDetailView: View {
    @EnvironmentObject private var model: AppModel
    @Binding var serialText: String
    @State private var document: PDFDocument?
    @State private var loadedSource: PreviewSource?
    @State private var unreadablePage: (page: PageRecord, number: Int)?
    @State private var pageIndex = 0
    @State private var confirmDelete = false
    @State private var confirmDeletePage = false
    @State private var confirmClearGT = false
    @State private var cropTarget: CropTarget?
    @State private var serialReview: SerialReviewTarget?
    /// Xem bản trước khi làm rõ. Chỉ đổi phần xem, không đổi lựa chọn đã lưu.
    @State private var showBefore = false
    /// Đang chờ kho dời một trang. Thứ tự trên màn hình chưa đổi nên lần bấm tiếp sẽ tính từ chỗ cũ: khóa nút tới khi xong.
    @State private var movingPage = false
    @FocusState private var serialFocused: Bool

    private var kind: DocumentKind { model.viewedKind }

    /// Những gì quyết định trang đang xem được căn mép ra sao. Đổi là chế độ so không còn đúng nữa, gồm cả thay
    /// nguồn cùng chỗ và lưu Giữ khổ trang gốc. Xoay và làm rõ không đổi điều đó nên không nằm ở đây.
    private var fitSource: String? {
        model.currentCase.flatMap(currentPage).map { "\($0.id)-\($0.file)-\($0.fitsPaper(in: kind))" }
    }

    var body: some View {
        // Đặt ngoài nhánh có hồ sơ: bản quét đầu tiên của lô về khi nhánh đó chưa hiện.
        detail
            // Phím mũi tên lật trang liền cả hồ sơ, như ‹ ›. Camera mở thì phần này không hiện nên không tranh phím với nó.
            .background(PageKeyCatcher { delta in if let record = model.currentCase { turnPage(record, by: delta) } })
            .onChange(of: model.selectedCase) { pageIndex = 0; showBefore = false }
            .onChange(of: model.viewedKind) { pageIndex = 0 }
            .onChange(of: fitSource) { model.originalPreviewPage = nil }
            // Hồ sơ, bìa hay đề xuất đổi trong lúc sheet mở: nội dung đang xem không còn đúng nữa.
            .onChange(of: model.serialReviewTarget) { _, now in if serialReview != now { serialReview = nil } }
    }

    @ViewBuilder private var detail: some View {
        if let record = model.currentCase {
            let source = previewSource(record)
            VStack(spacing: 0) {
                serialBar(record)
                Divider()
                HStack(spacing: 12) {
                    Picker("", selection: $model.viewedKind) {
                        Text("GCN (\(record.gcnPages.count))").tag(DocumentKind.gcn)
                        Text("GT (\(record.gtPages.count))").tag(DocumentKind.gt)
                    }
                    .pickerStyle(.segmented)
                    .labelsHidden()
                    .frame(maxWidth: 240)
                    if let batch = model.currentBatch {
                        Button {
                            model.showDocumentFilePanel(batchID: batch.id, caseID: record.id, kind: kind)
                        } label: {
                            Label("Thêm \(kind.rawValue) từ file…", systemImage: "doc.badge.plus")
                        }
                        .fixedSize()
                        .disabled(model.updateInProgress || model.isReceiving)
                        if let hub = model.phoneLink { PhoneSupplementButton(hub: hub, batchID: batch.id, record: record) }
                        PrintButton(batch: batch, record: record, kind: kind)
                    }
                }
                .padding(10)
                if showBefore {
                    Label("Đang xem bản trước khi làm rõ. File xuất vẫn theo lựa chọn Làm rõ.", systemImage: "eye")
                        .font(.callout)
                        .foregroundStyle(.secondary)
                        .padding(.bottom, 8)
                }
                if let page = currentPage(record), model.originalPreviewPage == page.id, page.fitsPaper(in: kind) {
                    HStack(spacing: 8) {
                        Label("Đang xem trang trước khi căn mép. File xuất vẫn theo bản đã căn.", systemImage: "eye")
                            .foregroundStyle(.secondary)
                        // Chỉ tắt chế độ này. "Xem bản trước khi làm rõ" là điều khiển riêng và có thể đang bật.
                        Button("Về bản đã căn") { model.originalPreviewPage = nil }
                            .buttonStyle(.link)
                    }
                    .font(.callout)
                    .padding(.bottom, 8)
                }
                Group {
                    if record.pages(kind).isEmpty {
                        VStack(spacing: 10) {
                            Label("Chưa có \(kind.rawValue)", systemImage: "doc")
                                .font(.headline)
                                .foregroundStyle(.secondary)
                            ViewThatFits(in: .horizontal) {
                                HStack(spacing: 8) { emptyDocumentActions(record) }
                                VStack(spacing: 8) { emptyDocumentActions(record) }
                            }
                        }
                        .padding(12)
                    } else if loadedSource != source {
                        ProgressView("Đang mở \(kind.rawValue)…").padding(12)
                    } else if let document {
                        PDFKitView(document: document, pageIndex: $pageIndex)
                    } else if let issue = unreadablePage, record.pages(kind).contains(issue.page) {
                        VStack(spacing: 8) {
                            Label("Không đọc được trang \(issue.number) của \(kind.rawValue).", systemImage: "exclamationmark.triangle")
                            Button("Quét lại trang \(issue.number)") {
                                guard model.currentCase?.id == record.id, model.currentCase?.pages(kind).contains(issue.page) == true,
                                      !model.isBusy, !model.updateInProgress else { return }
                                model.beginRecapture(record, kind: kind, page: issue.page)
                            }
                            .disabled(model.isBusy || model.updateInProgress)
                        }
                        .padding(12)
                    } else {
                        Label("Không mở được \(kind.rawValue)", systemImage: "doc")
                            .foregroundStyle(.secondary).padding(12)
                    }
                }
                .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .top)
                Divider()
                toolbar(record)
            }
            .task(id: PreviewRequest(source: source, version: model.previewVersion, showBefore: showBefore, original: model.originalPreviewPage)) {
                let preview = await model.casePreview(for: record, kind: kind, enhanced: !showBefore, original: model.originalPreviewPage)
                guard !Task.isCancelled else { return }
                document = nil
                unreadablePage = nil
                switch preview {
                case .ready(let pdf): document = pdf
                case .unreadable(let page, let number): unreadablePage = (page, number)
                case .unavailable: break
                }
                loadedSource = source
                let last = max((document?.pageCount ?? 1) - 1, 0)
                // Vừa chụp xong trên bàn thì mở đúng trang cuối để kiểm ngay, một lần cho đúng hồ sơ và loại giấy đó.
                switch model.pageFocus {
                case .last(let caseID, let focusKind) where caseID == record.id && focusKind == kind && document != nil:
                    pageIndex = last
                    model.pageFocus = nil
                case .page(let caseID, let focusKind, let pageID) where caseID == record.id && focusKind == kind && document != nil:
                    pageIndex = min(record.pages(kind).firstIndex { $0.id == pageID } ?? last, last)
                    model.pageFocus = nil
                case .page(let caseID, let focusKind, _) where caseID == record.id && focusKind == kind:
                    // Bản xem không mở được: thôi đi theo trang, để lần mở sau không nhảy tới nó.
                    pageIndex = min(pageIndex, last)
                    model.pageFocus = nil
                default:
                    pageIndex = min(pageIndex, last)
                }
            }
            .task(id: "\(String(describing: currentPage(record)))-\(kind.rawValue)") { await model.checkAutoFit(of: currentPage(record), kind: kind) }
            .focusedSceneValue(\.pageCommands, commands(record))
            .sheet(item: $cropTarget) { CropEditor(target: $0) }
            .sheet(item: $serialReview) { SerialReviewSheet(target: $0) }
            // Nút xóa mang vai trò destructive nên không tự là mặc định; gán Enter để không phải với chuột.
            .confirmationDialog("Bỏ GT của hồ sơ này?", isPresented: $confirmClearGT) {
                Button("Bỏ GT", role: .destructive) { model.clearGT(record) }.keyboardShortcut(.defaultAction)
                Button("Hủy", role: .cancel) {}
            } message: {
                Text("GT của hồ sơ khác không bị ảnh hưởng.")
            }
            .confirmationDialog("Xóa hồ sơ \(record.displayName)?", isPresented: $confirmDelete) {
                Button("Xóa hồ sơ", role: .destructive) { model.delete(record) }.keyboardShortcut(.defaultAction)
                Button("Hủy", role: .cancel) {}
            } message: {
                Text("Hồ sơ này thuộc lô \(model.currentBatch?.name ?? ""). Hồ sơ trùng seri ở lô khác giữ nguyên. Không hoàn tác được.")
            }
            // Nói rõ trang nào: hộp hỏi che mất số trang ở hàng nút.
            .confirmationDialog("Xóa trang \(pageIndex + 1) của \(kind.rawValue)?", isPresented: $confirmDeletePage) {
                Button("Xóa trang", role: .destructive) {
                    if let page = currentPage(record) { model.delete(record, kind: kind, page: page) }
                }
                .keyboardShortcut(.defaultAction)
                Button("Hủy", role: .cancel) {}
            }
        } else {
            ContentUnavailableView("Chọn một hồ sơ để xem", systemImage: "doc.text")
        }
    }

    /// Cùng điều kiện khóa với menu chuột phải của danh sách: đang nhận hay cập nhật thì không đổi bước quét.
    @ViewBuilder private func emptyDocumentActions(_ record: CaseRecord) -> some View {
        let busy = model.updateInProgress || model.isReceiving
        if kind == .gt {
            Button("Quét GT") { model.beginGT(for: record) }
                .disabled(busy)
                .help("Đặt hồ sơ này làm đích, rồi chụp bằng nút ở khung quét.")
            if let batch = model.currentBatch { ReuseGTMenu(caseID: record.id, batchID: batch.id) }
        } else {
            Button("Quét GCN") { model.beginGCN(for: record) }
                .disabled(busy)
                .help("Đặt hồ sơ này làm đích, rồi chụp bằng nút ở khung quét.")
        }
    }

    private func previewSource(_ record: CaseRecord) -> PreviewSource {
        PreviewSource(batchID: model.currentBatch?.id, caseID: record.id, kind: kind, pages: record.pages(kind))
    }

    /// Công cụ trang chỉ dùng được khi bản đang hiện đúng là các trang đó, nếu không sẽ tác động lên trang không thấy.
    private func showsPages(of record: CaseRecord) -> Bool {
        document != nil && loadedSource == previewSource(record)
    }

    private func currentPage(_ record: CaseRecord) -> PageRecord? {
        let pages = record.pages(kind)
        return pages.indices.contains(pageIndex) ? pages[pageIndex] : nil
    }

    /// Trang cách trang đang xem một bước khi đọc liền GCN rồi GT; nil khi đã ở đầu hay cuối hồ sơ.
    private func neighbour(_ record: CaseRecord, by delta: Int) -> CasePosition? {
        CasePager.step(from: CasePosition(kind: kind, index: pageIndex), by: delta,
                       gcnCount: record.gcnPages.count, gtCount: record.gtPages.count)
    }

    /// Sang trang trước/sau; qua loại giấy kia thì đổi tab và mở trang đầu hay trang cuối của nó.
    private func turnPage(_ record: CaseRecord, by delta: Int) {
        guard record.pages(kind).isEmpty || showsPages(of: record), let next = neighbour(record, by: delta) else { return }
        if next.kind == kind {
            pageIndex = next.index
            return
        }
        // Đổi tab đưa chỉ số về 0; trang cuối của loại kia phải đợi bản xem tải xong rồi mới chọn được.
        if next.index > 0 { model.pageFocus = .last(caseID: record.id, kind: next.kind) }
        model.viewedKind = next.kind
    }

    private func turnTitle(_ next: CasePosition?, _ title: String, keys: String) -> String {
        guard let next, next.kind != kind else { return "\(title) (\(keys))" }
        return "Sang \(next.kind.rawValue) (\(keys))"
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
                    // Mỗi hồ sơ một ô riêng: có lúc SwiftUI đổi `serialText` mà ô AppKit vẫn hiện chữ của hồ sơ trước.
                    .id(record.id)
                if record.serialStatus == .missing, !record.gcnPages.isEmpty {
                    Button { model.rereadSerial(record) } label: {
                        Label("Đọc lại", systemImage: "arrow.clockwise")
                    }
                    .labelStyle(.iconOnly)
                    .help("Đọc lại số seri từ bìa GCN")
                }
                if let target = model.serialReviewTarget {
                    Button { serialReview = target } label: {
                        Label("Đối chiếu seri", systemImage: "doc.text.magnifyingglass")
                    }
                    .fixedSize()
                }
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
        case .missing:
            // Bìa không có lỗi gì: lời nhắc quét lại sẽ làm người dùng chụp lại vô ích.
            if model.engineFailedCases.contains(record.id) {
                return "Bộ đọc chữ của macOS đang lỗi nên chưa đọc được bìa này. Bấm Đọc lại, hoặc nhập tay."
            }
            return "Không đọc được số seri trên trang 1. Hãy nhập tay, bấm Đọc lại, hoặc quét lại với mặt ngoài GCN trước."
        }
    }

    /// Chỉ biểu tượng, tên và hướng dẫn nằm ở tooltip; nhóm theo việc: sửa trang, làm rõ, xóa, chuyển; bên phải là lật trang và xóa hồ sơ.
    private func toolbar(_ record: CaseRecord) -> some View {
        // Cột chi tiết hẹp (cửa sổ nhỏ nhất, hay kéo rộng cột giữa): bớt số trang trước, rồi nút Đưa lên trang 1 (vẫn ở
        // menu Trang), thay vì để hàng nút tràn ra và bị cắt cả hai mép.
        ViewThatFits(in: .horizontal) {
            toolbarRow(record, counter: true, toFront: true)
            toolbarRow(record, counter: false, toFront: true)
            toolbarRow(record, counter: false, toFront: false)
        }
        .labelStyle(.iconOnly)
        .padding(.horizontal, 10)
        .bottomBar()
    }

    private func toolbarRow(_ record: CaseRecord, counter: Bool, toFront: Bool) -> some View {
        let count = record.pages(kind).count
        return HStack(spacing: 10) {
            pageTools(record, toFront: toFront)
            Spacer(minLength: 8)
            if showsPages(of: record) {
                // Lật liền cả hồ sơ: hết GCN là sang GT và ngược lại, tab đổi theo; phím mũi tên cũng vậy.
                let previous = neighbour(record, by: -1), next = neighbour(record, by: 1)
                ControlGroup {
                    Button { turnPage(record, by: -1) } label: { Label("Trang trước", systemImage: "chevron.left") }
                        .disabled(previous == nil)
                        .help(turnTitle(previous, "Trang trước", keys: "← ↑"))
                    Button { turnPage(record, by: 1) } label: { Label("Trang sau", systemImage: "chevron.right") }
                        .disabled(next == nil)
                        .help(turnTitle(next, "Trang sau", keys: "→ ↓"))
                }
                .fixedSize()
                if counter {
                    Text("Trang \(pageIndex + 1)/\(count)").font(.callout).foregroundStyle(.secondary).monospacedDigit().fixedSize()
                }
            }
        }
    }

    private func tool(_ title: String, _ symbol: String, help: String, run: @escaping () -> Void) -> some View {
        Button(action: run) { Label(title, systemImage: symbol) }.help(help)
    }

    /// Mỗi biểu tượng một việc, không nút kéo xuống; gom theo việc: sửa trang, làm rõ, sắp xếp, xóa (trang, GT, cả hồ sơ,
    /// theo phạm vi tăng dần). Lệnh cho cả tài liệu và cách quét lại còn lại nằm ở menu Trang (xem `PageCommandMenu`),
    /// tooltip ghi phím tắt. Nút trên trang chỉ dùng được khi bản đang hiện đúng là các trang đó (`live`), nếu không sẽ tác
    /// động lên trang không thấy; Xóa hồ sơ không đụng trang nào nên hồ sơ rỗng vẫn xóa được.
    private func pageTools(_ record: CaseRecord, toFront: Bool = true) -> some View {
        let page = currentPage(record)
        let other = kind == .gcn ? "GT" : "GCN"
        let live = showsPages(of: record)
        return HStack(spacing: 10) {
            ControlGroup {
                tool("Xoay", "rotate.right", help: "Xoay trang 90° (⌘R)") { rotate(record) }
                tool("Cắt lại", "crop", help: "Chỉnh vùng cắt, hoặc về ảnh gốc. PDF từ Scan Documents không cần cắt lại.") { crop(record) }
                    .disabled(page?.canRecrop != true)
                tool("Quét lại trang", "arrow.triangle.2.circlepath.camera",
                     help: model.prefersDeskCapture ? "Chụp lại trang này bằng camera trên bàn, ảnh mới thay vào đúng chỗ (⇧⌘R). Quét lại từ iPhone: menu Trang."
                                                    : "Quét lại trang này từ iPhone, ảnh mới thay vào đúng chỗ (⇧⌘R). Chụp lại bằng camera trên bàn: menu Trang.") { recapture(record) }
                    .disabled(model.updateInProgress)
            }
            .fixedSize()
            .disabled(!live)
            ControlGroup {
                Toggle(isOn: Binding(get: { page?.enhancement != nil }, set: { _ in toggleEnhance(record) })) { Label("Làm rõ", systemImage: "wand.and.stars") }
                    .help("Làm rõ màu trang này (⌘E). Ảnh lưu không đổi, tắt là về như cũ.")
                Toggle(isOn: Binding(get: { page?.enhancement == .white1 }, set: { _ in toggleWhite(record) })) { Label("Trắng nền", systemImage: "eraser.line.dashed") }
                    .help("Trắng nền cho giấy trắng (⇧⌘E). Tắt là về Làm rõ giữ màu.")
                Toggle(isOn: Binding(get: { showsOriginal(page) }, set: { setOriginal($0, page: page) })) { Label("Xem bản gốc", systemImage: "eye") }
                    .help("Xem bản gốc trước khi làm rõ và căn mép (⇧⌘B). File xuất không đổi.")
            }
            .fixedSize()
            .disabled(!live || page == nil)
            ControlGroup {
                tool("Chuyển sang \(other)", "arrow.left.arrow.right", help: "Chuyển trang này sang \(other) (⇧⌘M). Cả tài liệu, đổi chỗ GCN và GT: menu Trang.") { moveToOther(record) }
                    .disabled(page == nil)
                // Lỡ chụp mặt sau thẻ (hay trang 2) trước: đổi chỗ với trang kề bên, như ở cửa sổ camera.
                tool("Lên trước", "arrow.left", help: "Đưa trang này lên trước một trang (⌥⌘←), khi lỡ chụp mặt sau trước.") { shift(record, by: -1) }
                    .disabled(page == nil || pageIndex == 0 || movingPage)
                tool("Xuống sau", "arrow.right", help: "Đưa trang này xuống sau một trang (⌥⌘→).") { shift(record, by: 1) }
                    .disabled(page == nil || pageIndex + 1 >= record.pages(kind).count || movingPage)
                // Trang chụp bổ sung luôn vào cuối; mặt ngoài GCN bổ sung sau phải lên trang 1 thì app mới đọc số seri từ nó.
                if toFront {
                    tool("Đưa lên trang 1", "arrow.left.to.line",
                         help: kind == .gcn ? "Đưa trang này lên trang 1. Trang 1 của GCN là mặt ngoài, nơi app đọc số seri."
                                            : "Đưa trang này lên trang 1 của GT.") { moveToFront(record) }
                        .disabled(page == nil || pageIndex == 0 || movingPage)
                }
                if kind == .gcn, let page, !page.canRecrop {
                    Toggle(isOn: Binding(get: { page.keepsFullPage == true },
                                         set: { model.setKeepsFullPage($0, record: record, kind: kind, pages: [page]) })) {
                        Label("Giữ khổ trang gốc", systemImage: "rectangle.dashed")
                    }
                    .help("Giữ cả mép trang vào bản xuất thay vì căn theo mép giấy. Lô đã xuất thì xuất lại.")
                }
            }
            .fixedSize()
            .disabled(!live)
            ControlGroup {
                Button(role: .destructive) { confirmDeletePage = true } label: {
                    Label("Xóa trang", systemImage: "trash")
                }
                .disabled(!live || page == nil)
                .help("Xóa trang đang xem. App hỏi lại, Enter để xác nhận.")
                if kind == .gt {
                    Button(role: .destructive) { confirmClearGT = true } label: {
                        Label("Bỏ GT", systemImage: "rectangle.badge.xmark")
                    }
                    .disabled(!live)
                    .help("Bỏ toàn bộ GT của hồ sơ này. App hỏi lại, Enter để xác nhận.")
                }
                // Khóa khi app đang nhận, xuất hay cập nhật; vẫn hỏi lại trước khi xóa.
                Button(role: .destructive) { confirmDelete = true } label: {
                    Label("Xóa hồ sơ", systemImage: "folder.badge.minus")
                }
                .disabled(model.updateInProgress || model.isReceiving || model.isExporting)
                .help("Xóa hồ sơ \(record.displayName). App hỏi lại, Enter để xác nhận.")
            }
            .fixedSize()
        }
        .fixedSize()
    }

    // MARK: Lệnh trên trang đang xem, dùng chung cho hàng nút và menu Trang

    private func rotate(_ record: CaseRecord) {
        if let page = currentPage(record) { model.rotate(record, kind: kind, page: page) }
    }

    private func crop(_ record: CaseRecord) {
        guard let page = currentPage(record), page.canRecrop, let batch = model.currentBatch else { return }
        cropTarget = CropTarget(batchID: batch.id, caseID: record.id, kind: kind, page: page)
    }

    /// `onDesk` nil: theo cách chụp dùng lần cuối.
    private func recapture(_ record: CaseRecord, onDesk: Bool? = nil) {
        guard let page = currentPage(record), !model.updateInProgress else { return }
        if onDesk ?? model.prefersDeskCapture {
            model.recaptureOnDesk(record, kind: kind, page: page)
        } else {
            model.beginRecapture(record, kind: kind, page: page)
        }
    }

    private func toggleEnhance(_ record: CaseRecord) {
        guard let page = currentPage(record) else { return }
        model.setEnhancement(page.enhancement == nil ? PageEnhancement.standard(for: kind) : nil, record: record, kind: kind, pages: [page])
    }

    /// Bỏ trắng nền là về Làm rõ giữ màu, không tắt hẳn.
    private func toggleWhite(_ record: CaseRecord) {
        guard let page = currentPage(record) else { return }
        model.setEnhancement(page.enhancement == .white1 ? PageEnhancement.standard(for: kind) : .white1, record: record, kind: kind, pages: [page])
    }

    /// Một công tắc cho cả hai bản gốc: trước khi làm rõ, và trước khi căn mép với trang PDF GCN đã tự căn.
    private func showsOriginal(_ page: PageRecord?) -> Bool {
        showBefore || (page != nil && model.originalPreviewPage == page?.id)
    }

    private func setOriginal(_ on: Bool, page: PageRecord?) {
        showBefore = on
        model.originalPreviewPage = on && page != nil && model.autoFittedPage == page?.id ? page?.id : nil
    }

    private func moveToOther(_ record: CaseRecord) {
        if let page = currentPage(record) { model.move(record, kind: kind, pages: [page]) }
    }

    /// Phần xem đi theo trang vừa đưa lên, để thấy ngay nó đã là trang 1.
    private func moveToFront(_ record: CaseRecord) {
        guard pageIndex > 0 else { return }
        move(record, to: 0)
    }

    /// Đổi chỗ trang đang xem với trang kề bên trong cùng loại giấy. Phần xem đi theo trang vừa dời khi bản mới mở xong,
    /// để thấy ngay nó đã đứng đúng chỗ (đổi ngay chỉ số trang thì bản cũ còn hiện sẽ nhảy sang trang khác).
    private func shift(_ record: CaseRecord, by delta: Int) {
        move(record, to: pageIndex + delta)
    }

    private func move(_ record: CaseRecord, to index: Int) {
        guard let page = currentPage(record), let batch = model.currentBatch, showsPages(of: record), !movingPage,
              index != pageIndex, record.pages(kind).indices.contains(index) else { return }
        movingPage = true
        model.pageFocus = .page(caseID: record.id, kind: kind, pageID: page.id)
        model.movePage(record, inBatch: batch.id, kind: kind, page: page, to: index) { movingPage = false }
    }

    private func commands(_ record: CaseRecord) -> PageCommands {
        let page = currentPage(record)
        let fitChoice = kind == .gcn && page?.canRecrop == false
        let live = showsPages(of: record)
        return PageCommands(
            kind: kind, hasPage: page != nil, canRecrop: page?.canRecrop == true,
            canMoveEarlier: live && !movingPage && page != nil && pageIndex > 0,
            canMoveLater: live && !movingPage && page != nil && pageIndex + 1 < record.pages(kind).count,
            enhanced: page?.enhancement != nil, white: page?.enhancement == .white1, original: showsOriginal(page),
            keepsFullPage: fitChoice ? page?.keepsFullPage == true : nil, hasGT: !record.gtPages.isEmpty,
            rotate: { rotate(record) }, crop: { crop(record) },
            retakeOnDesk: { recapture(record, onDesk: true) }, retakeFromPhone: { recapture(record, onDesk: false) },
            toggleEnhance: { toggleEnhance(record) }, toggleWhite: { toggleWhite(record) },
            toggleOriginal: { setOriginal(!showsOriginal(page), page: page) },
            enhanceAll: { model.setEnhancement(PageEnhancement.standard(for: kind), record: record, kind: kind, pages: record.pages(kind)) },
            enhanceNone: { model.setEnhancement(nil, record: record, kind: kind, pages: record.pages(kind)) },
            whiteAll: { model.setEnhancement(.white1, record: record, kind: kind, pages: record.pages(kind)) },
            moveToOther: { moveToOther(record) },
            moveAllToOther: { model.move(record, kind: kind, pages: record.pages(kind)) },
            moveEarlier: { shift(record, by: -1) }, moveLater: { shift(record, by: 1) },
            moveToFront: { moveToFront(record) },
            swap: { model.swapDocuments(record) },
            toggleKeep: { if let page, fitChoice { model.setKeepsFullPage(page.keepsFullPage != true, record: record, kind: kind, pages: [page]) } },
            deletePage: { if page != nil { confirmDeletePage = true } },
            clearGT: { if !record.gtPages.isEmpty { confirmClearGT = true } })
    }
}

// MARK: Lô đã mở để kiểm tra

struct LotView: View {
    @EnvironmentObject private var model: AppModel

    var body: some View {
        if let lot = model.currentLot, let source = model.selection {
            VStack(spacing: 0) {
                LotSummary(lot: lot)
                Divider()
                DocumentList(items: model.documentRows(in: source)) {
                    ForEach(lot.report.cases) { item in
                        ReportRow(item: item).tag(DocumentRow.report(source: source, rowID: item.id))
                    }
                    if !lot.report.otherFiles.isEmpty {
                        Section("PDF rời") {
                            ForEach(lot.report.otherFiles, id: \.self) { name in
                                Label(name, systemImage: "doc.richtext")
                                    .lineLimit(1)
                                    .truncationMode(.middle)
                                    .tag(DocumentRow.report(source: source, rowID: OpenedLot.looseID(name)))
                            }
                        }
                    }
                }
            }
            .navigationTitle(DayGroup.label(for: lot.name))
        }
    }

}

struct LotSummary: View {
    let lot: OpenedLot

    var body: some View {
        let report = lot.report
        return VStack(alignment: .leading, spacing: 6) {
            if report.cases.isEmpty {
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
                PageCounts(gcn: item.gcn?.pageCount ?? 0, gt: item.gt?.pageCount ?? 0)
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
    private var kind: DocumentKind { model.reportKind }
    @State private var pageIndex = 0
    @State private var document: PDFDocument?

    private var item: CaseReport? {
        model.currentLot?.report.cases.first { $0.id == model.selectedReportCase }
    }

    private var loose: URL? { model.currentLot?.looseFile(model.selectedReportCase) }

    /// Khi báo cáo có hai file cùng seri và loại, dùng chính file đã chọn trong kết quả tìm.
    private var exactFile: URL? {
        guard let lot = model.currentLot, let hit = model.searchDocument,
              hit.source == model.selection, hit.reportID == model.selectedReportCase,
              hit.kind == nil || hit.kind == kind else { return nil }
        return lot.folder.appendingPathComponent(hit.filename)
    }

    private var url: URL? { exactFile ?? loose ?? (kind == .gcn ? item?.gcn?.url : item?.gt?.url) }
    private var title: String? { exactFile?.lastPathComponent ?? item?.displayName ?? loose?.lastPathComponent }

    /// PDFKitView hiện từng trang một, nên tài liệu nhiều trang cần nút chuyển.
    private var pager: some View {
        HStack(spacing: 12) {
            Button { turnPage(by: -1) } label: { Label("Trang trước", systemImage: "chevron.left") }
                .disabled(pageIndex == 0)
                .help("Trang trước (← ↑)")
            Text("Trang \(pageIndex + 1)/\(document?.pageCount ?? 0)").font(.callout.monospacedDigit())
            Button { turnPage(by: 1) } label: { Label("Trang sau", systemImage: "chevron.right") }
                .disabled(pageIndex + 1 >= document?.pageCount ?? 0)
                .help("Trang sau (→ ↓)")
        }
        .labelStyle(.iconOnly)
        .padding(.horizontal, 8)
        .bottomBar()
    }

    /// Dùng chung cho hai nút và phím mũi tên; đứng yên ở trang đầu và trang cuối.
    private func turnPage(by delta: Int) {
        let last = max((document?.pageCount ?? 1) - 1, 0)
        pageIndex = min(max(pageIndex + delta, 0), last)
    }

    var body: some View {
        if let title {
            VStack(spacing: 0) {
                HStack {
                    Text(title).font(.title3.monospaced()).lineLimit(1).truncationMode(.middle)
                    Spacer()
                    if item != nil {
                        Picker("", selection: $model.reportKind) {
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
                if let item, item.hasFileNameIssue, let lot = model.currentLot {
                    FileNameRepairBar(item: item, lot: lot, page: pageIndex)
                    Divider()
                }
                if document == nil {
                    Label(url == nil ? "Không có \(kind.rawValue)" : "Không mở được PDF", systemImage: "doc")
                        .font(.headline)
                        .foregroundStyle(.secondary)
                        .padding(12)
                        .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .top)
                } else {
                    PDFKitView(document: document, pageIndex: $pageIndex)
                    if (document?.pageCount ?? 0) > 1 {
                        Divider()
                        pager
                    }
                }
            }
            // Phím mũi tên lật trang như ở hồ sơ đang làm (`PageKeyCatcher`): danh sách đang nhận phím thì ↑ ↓ vẫn là đổi dòng.
            .background(PageKeyCatcher { delta in turnPage(by: delta) })
            .task(id: url) {
                let restored = url.map(model.takePageAfterRepair) ?? 0
                let loaded = url.flatMap { PDFDocument(url: $0) }
                pageIndex = min(restored, max((loaded?.pageCount ?? 1) - 1, 0))
                document = loaded
            }
        } else {
            ContentUnavailableView("Chọn một hồ sơ để xem", systemImage: "doc.text")
        }
    }
}
