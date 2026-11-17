import PDFKit
import SmartDocCore
import SwiftUI
import UniformTypeIdentifiers

struct ContentView: View {
    @EnvironmentObject private var model: AppModel
    @EnvironmentObject private var updater: UpdateManager
    @EnvironmentObject private var drive: DriveManager
    @State private var dropTargeted = false
    /// Bề rộng cửa sổ, để thanh dưới luôn đứng giữa cửa sổ dù gắn vào cột nào (`WindowCenteredTabBar`).
    @State private var windowWidth: CGFloat = 0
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
                Text(item.message)
            }
    }

    var body: some View {
        Group {
            if model.showsSettings {
                SettingsView()
            } else if model.mode == .map {
                MapWorkspace()
            } else {
                scanWorkspace
            }
        }
        // Thanh dưới như bản iPhone, nổi trên đáy cửa sổ. Cột danh sách và cột chi tiết chừa dải đáy (`tabBarClearance`) để
        // thanh đáy của chúng không nằm dưới nó. Khu Bản đồ và trang Cài đặt gắn thanh vào cột nội dung của chúng (`MapDetail`,
        // `SettingsView`): lớp phủ đặt ngoài cây chia cột có ô thông tin bên phải làm thanh bên đè lên thanh tiêu đề.
        .overlay(alignment: .bottom) { if model.mode != .map && !model.showsSettings { WindowCenteredTabBar() } }
        .onGeometryChange(for: CGFloat.self) { $0.size.width } action: { windowWidth = $0 }
        .environment(\.mainWindowWidth, windowWidth)
        .toolbar {
            ToolbarItemGroup(placement: .primaryAction) { MainActions() }
        }
        .modifier(MainWindowChrome(dropTargeted: $dropTargeted, generalAlert: generalAlert, exportAlertPresenter: exportAlertPresenter))
        .onChange(of: storedSerial, initial: true) { _, stored in syncSerial(stored) }
        // App nhớ khu đang làm cho lần mở sau. Ghi ở cửa sổ chính chứ không ở model: xem chú thích của `AppModel.mode`.
        .onChange(of: model.mode) { _, mode in UserDefaults.standard.set(mode.rawValue, forKey: "workMode") }
    }

    /// Hai khu có lô (Quét hồ sơ, Đăng ký đất đai): thanh bên theo ngày, danh sách hồ sơ, chi tiết hồ sơ.
    @ViewBuilder private var scanWorkspace: some View {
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
            .tabBarClearance()
            .navigationSplitViewColumnWidth(min: 420, ideal: 500)
            // Hai khu cùng một giao diện, lô cùng ngày lại trùng tên: dòng dưới tiêu đề nói đang ở khu Đăng ký. Khu quét
            // để trống như trước nay.
            .navigationSubtitle(model.mode == .landForm ? WorkMode.landForm.title : "")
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
            .tabBarClearance()
        }
    }
}

/// Phần chung của cửa sổ chính ở mọi khu: lời nhắn, thả file, các hộp thoại, tiến độ xuất/nhập/tải lên.
private struct MainWindowChrome: ViewModifier {
    @EnvironmentObject private var model: AppModel
    @EnvironmentObject private var updater: UpdateManager
    @EnvironmentObject private var drive: DriveManager
    @Binding var dropTargeted: Bool
    let generalAlert: Binding<AppAlert?>
    let exportAlertPresenter: AnyView

    init(dropTargeted: Binding<Bool>, generalAlert: Binding<AppAlert?>, exportAlertPresenter: some View) {
        _dropTargeted = dropTargeted
        self.generalAlert = generalAlert
        self.exportAlertPresenter = AnyView(exportAlertPresenter)
    }

    func body(content: Content) -> some View {
        content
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
                    // Nằm trên thanh dưới và dải thanh đáy 48 pt của các cột, không nhận chuột: không che, không nuốt cú bấm vào
                    // hàng nút trang.
                    .padding(.bottom, 58 + MainTabBar.stripHeight)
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

/// Các lệnh chính ở góc trên bên phải, chỉ có biểu tượng. Tên hiện khi rê chuột và cho trình đọc màn hình. Khu Đăng ký
/// đất đai không có Mở lô và Nhập dữ liệu cũ (hai việc của khu quét), nên thanh công cụ ở khu ấy còn ngắn hơn. Đổi khu và
/// Cập nhật phần mềm nằm ở thanh dưới (`MainTabBar`).
struct MainActions: View {
    @EnvironmentObject private var model: AppModel
    @EnvironmentObject private var updater: UpdateManager
    @EnvironmentObject private var drive: DriveManager

    private func action(_ title: String, _ symbol: String, _ run: @escaping () -> Void) -> some View {
        Button(action: run) { Label(title, systemImage: symbol) }
            .help(title)
    }

    /// Bấm là tải ngay vào `<gốc>/<ngày>/<thôn>` (lô quét) hay `<gốc>/<ngày>/<thôn>_DKDD/<mã>` (lô đơn); thư mục ngày và
    /// thôn chưa có thì app tạo. Mũi tên: thôn của lô quét (dấu tích là thôn đang dùng), rồi thư mục gốc. Thư mục gốc chọn
    /// một lần, ngay trong app (bảng `DriveFolderBrowser`).
    private func uploadAction() -> some View {
        let batch = model.currentBatch
        let folders = drive.folderChoices
        let current = drive.chosenFolderID
        let hamlets = batch.map { $0.isLandForm ? [] : drive.hamletChoices } ?? []
        let lotHamlet = batch.flatMap { $0.isLandForm ? nil : drive.hamlet(for: $0) }
        let place = batch.flatMap { drive.place(for: $0) }
        let help = place.map { "Tải lên Drive: \([drive.folderName, $0].compactMap { $0 }.joined(separator: "/"))" } ?? "Tải lên Drive"
        return Menu {
            if let batch, !hamlets.isEmpty {
                Section("Thôn của lô \(batch.name)") {
                    ForEach(hamlets, id: \.self) { name in
                        Toggle(name, isOn: Binding(get: { lotHamlet.map { DriveManager.sameHamlet($0, name) } ?? false },
                                                   set: { _ in drive.setHamlet(name, for: batch.id) }))
                    }
                }
            }
            if folders.count > 1 {
                Section("Thư mục gốc") {
                    ForEach(folders, id: \.id) { folder in
                        Toggle(folder.name, isOn: Binding(get: { folder.id == current }, set: { _ in drive.use(folder) }))
                    }
                }
            } else if !hamlets.isEmpty {
                Divider()
            }
            Button(drive.folderName.map { folders.count > 1 ? drive.pickFolderTitle : "Thư mục gốc: \($0)…" } ?? drive.pickFolderTitle) {
                drive.changeFolder()
            }
        } label: {
            Label("Tải lên Drive", systemImage: "icloud.and.arrow.up")
        } primaryAction: {
            drive.requestUpload()
        }
        .help(help)
        // Nút tách đôi dựng menu ở lần mở đầu rồi giữ nguyên: danh sách đổi thì dựng nút mới, để dấu tích và
        // thư mục, thôn luôn đúng với hiện tại.
        .id(folders.map { "\($0.id)\n\($0.name)" } + [current ?? "", batch?.id.uuidString ?? "", lotHamlet ?? ""] + hamlets)
    }

    /// Ngày gom từ hai nguồn trở lên: bấm là xuất cả ngày như cũ, mũi tên để xuất riêng một lô (thư mục và ZIP mang tên
    /// lô ấy). Ngày một lô thì vẫn là nút thường, vì xuất ngày đã là xuất lô đó.
    /// Khu Đăng ký không xuất theo ngày: bấm là xuất lô đơn đang dùng vào thư mục riêng của đơn, mũi tên chọn lô khác
    /// cùng ngày.
    @ViewBuilder private var exportAction: some View {
        let land = model.mode == .landForm
        let title = land ? "Xuất lô đơn (thư mục \(AppModel.formExportFolderName))" : model.selectedDay == nil ? "Xuất lô" : "Xuất ngày"
        let lots = model.exportableLots
        if lots.isEmpty {
            action(title, "square.and.arrow.up") { model.exportCurrent() }
        } else {
            Menu {
                if !land {
                    Button("Cả ngày \(model.selectedDay?.title ?? "")") { model.exportCurrent() }
                    Divider()
                }
                ForEach(lots) { lot in
                    Button(land ? "Lô \(lot.name) · \(lot.cases.count) đơn" : "Chỉ lô \(lot.name) · \(lot.cases.count) hồ sơ") { model.exportLot(lot.id) }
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
        let land = model.mode == .landForm
        if model.showsSettings {
            // Trang Cài đặt không có lệnh nào trên thanh công cụ.
            EmptyView()
        } else if model.mode == .map {
            MapActions().labelStyle(.iconOnly)
        } else {
            scanActions(land: land)
        }
    }

    /// Có gì để Xuất: ngày đang chọn có hồ sơ, PDF đã nhập hay đã mở (xuất ngày gom cả ba); khu Đăng ký và lô không ghi
    /// ngày thì xuất lô đang chọn.
    private var hasExport: Bool {
        guard model.mode == .scan, let day = model.selectedDay else { return model.currentBatch?.cases.isEmpty == false }
        return day.sources.contains { $0.count > 0 }
    }

    private func scanActions(land: Bool) -> some View {
        Group {
            if land {
                // Việc làm nhiều nhất của khu Đăng ký: Đơn mới ở thanh trên (⌘N), như nút soạn thư của Mail.
                Button { model.newFormCase() } label: { Label("Đơn mới", systemImage: "square.and.pencil") }
                    .help("Đơn mới (⌘N)")
                    .disabled(model.updateInProgress || model.desk != nil)
            }
            // Chưa có gì để xuất hay tải lên (lô hôm nay lúc mới mở app, chưa chọn lô): ẩn, không để nút bấm ra lời báo lỗi.
            if hasExport {
                exportAction
                    .disabled(!model.multipleRows.isEmpty || model.isExporting || model.isImporting || drive.isUploading)
            }
            if model.currentBatch?.cases.isEmpty == false {
                uploadAction()
                    .disabled(!model.multipleRows.isEmpty || drive.isUploading || model.isExporting)
            }
            moreMenu(land: land)
        }
        .labelStyle(.iconOnly)
    }

    /// Nút "…" như bản iPhone: cách chụp khác (nút tròn giữa thanh dưới là Chụp GCN qua iPhone), thêm từ file, việc với lô.
    private func moreMenu(land: Bool) -> some View {
        let blocked = model.currentBatch == nil || model.updateInProgress || model.isReceiving || model.desk != nil || model.awaitingScan
        return Menu {
            Section {
                if land {
                    Button { model.showFormImportPanel() } label: { Label("Nhập đơn từ file PDF…", systemImage: "square.and.arrow.down") }
                        .disabled(model.updateInProgress)
                } else {
                    Button { NotificationCenter.default.post(name: .captureGTFirst, object: nil) } label: {
                        Label("Chụp GT trước", systemImage: "person.text.rectangle")
                    }
                    .disabled(blocked || model.step != .idle)
                    Button {
                        if let batch = model.currentBatch { model.showDocumentFilePanel(batchID: batch.id, caseID: nil, kind: .gcn) }
                    } label: { Label("Hồ sơ mới từ file…", systemImage: "doc.badge.plus") }
                        .disabled(blocked)
                }
            }
            Section {
                Button { model.newBatch() } label: { Label("Lô mới", systemImage: "folder.badge.plus") }
                if !land {
                    Button { model.showOpenPanel() } label: { Label("Mở ZIP hoặc thư mục…", systemImage: "folder") }
                    Button { model.showImportPanel() } label: { Label("Nhập dữ liệu cũ…", systemImage: "tray.and.arrow.down") }
                        .disabled(model.isImporting || model.updateInProgress)
                }
            }
            if !land {
                // Không thấy iPhone trong menu chụp: ảnh AirDrop hay Tệp thả vào thư mục này cũng vào hồ sơ.
                Button { model.showInboxInFinder() } label: { Label("Mở thư mục Nhận từ iPhone", systemImage: "folder.badge.questionmark") }
            }
        } label: {
            Label("Thêm", systemImage: "ellipsis.circle")
        }
        .menuIndicator(.hidden)
        .help("Thêm")
    }
}

// MARK: Thanh bên

struct SidebarView: View {
    @EnvironmentObject private var model: AppModel
    let groups: [DayGroup]
    @State private var renaming: Batch?
    @State private var newName = ""
    @State private var deleting: Batch?
    /// Ô tìm của thanh bên nhận con trỏ khi chọn Tìm hồ sơ (⌘F) ở menu Tệp.
    @FocusState private var searchFocused: Bool

    var body: some View {
        VStack(spacing: 0) {
            batchList
                .searchable(text: $model.searchText, placement: .sidebar,
                            prompt: model.mode == .landForm ? "Tìm mã đơn, tên người" : "Tìm seri hoặc tên người")
                .searchFocused($searchFocused)
        }
        .onReceive(NotificationCenter.default.publisher(for: .focusCaseSearch)) { _ in searchFocused = true }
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

    /// Thanh bên chỉ hiện ngày, nên phải nói rõ phần nào bị xóa.
    private func deleteMessage(_ batch: Batch) -> String {
        "\(batch.cases.count) hồ sơ và ảnh của riêng lô \(batch.name) sẽ bị xóa."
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
            // Dữ liệu đã nhập chỉ có ở khu quét: khu Đăng ký không nhắc về nó.
            if model.mode == .scan, let problem = model.libraryProblem {
                Section {
                    Label("Chưa dùng được dữ liệu đã nhập", systemImage: "exclamationmark.triangle")
                        .foregroundStyle(.red)
                        .help(problem)
                }
            }
            let damaged = model.damagedCount + (model.mode == .scan ? model.damagedImportCount : 0)
            if damaged > 0 {
                Section {
                    Label("\(damaged) lô bị hỏng, chưa mở được", systemImage: "exclamationmark.triangle")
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
        return VStack(alignment: .leading, spacing: 2) {
            HStack {
                Label(group.title, systemImage: group.icon)
                    .lineLimit(1)
                Spacer(minLength: 2)
                // Ngày chưa có gì thì để trống như số thư chưa đọc của Mail, không ghi "0".
                if !mixed, records + files > 0 { Text(count).foregroundStyle(.secondary).monospacedDigit() }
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
                sourceActions(group.sources[0], choosable: false)
            } else {
                ForEach(group.sources) { source in
                    Menu("\(source.name) · \(source.typeName) · \(source.count) \(source.isBatch ? "hồ sơ" : "PDF")") { sourceActions(source) }
                }
            }
        }
    }

    /// `choosable`: ngày có từ hai lô mới cần Chọn lô; ngày một lô thì bấm hàng đã là chọn lô ấy.
    @ViewBuilder private func sourceActions(_ source: DaySource, choosable: Bool = true) -> some View {
        if choosable {
            Button("Chọn lô") {
                model.searchText = ""
                model.selection = source.id
            }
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
        if let form = record.form {
            // Hồ sơ đơn không có số seri: dấu tích khi đơn đã có mã và thôn (xuất được), còn thiếu gì thì nói rõ. Đơn vừa mở
            // chưa gõ gì thì chưa có gì để nhắc: xuất lô cũng bỏ qua nó.
            if record.isBlankForm {
                Image(systemName: "square.and.pencil").foregroundStyle(.secondary)
                    .help("Đơn mới, chưa gõ gì").accessibilityLabel("Đơn mới, chưa gõ gì")
            } else if form.isReady {
                Image(systemName: "checkmark.circle.fill").foregroundStyle(.green)
                    .help("Đơn đã đủ mã và thôn").accessibilityLabel("Đơn đã đủ mã và thôn")
            } else {
                let missing = "Còn thiếu: \(form.missingParts.joined(separator: ", "))."
                Image(systemName: "exclamationmark.triangle.fill").foregroundStyle(.orange)
                    .help(missing).accessibilityLabel(missing)
            }
        } else if record.awaitsCover {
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
            // Camera đang mở thì chờ bản quét về, tránh có hai nguồn GT cho một hồ sơ.
            .disabled(model.updateInProgress || model.awaitingScan)
            .sheet(item: $searchTarget) { target in
                GTSourcePicker(target: target)
            }
            .onChange(of: GTCaseID(batchID: batchID, caseID: caseID)) { searchTarget = nil }
        }
    }
}

/// Bước chụp đang dở, như thẻ "đang phát" nằm trên thanh dưới của các app iOS: thẻ kính ở đáy cột danh sách, chỉ hiện khi
/// có việc — đang ở một bước (mặt sau thẻ, GT của hồ sơ vừa chụp, trang GCN kế, quét lại một trang, tờ đơn đã ký), có bản
/// quét chưa lưu được, hay đang chờ iPhone gửi về. Lúc rảnh không có gì: chụp hồ sơ mới bằng nút tròn giữa thanh dưới,
/// cách chụp khác ở nút "…" trên thanh công cụ.
struct ScanBanner: View {
    @EnvironmentObject private var model: AppModel
    /// Bản quét chưa lưu đang được hỏi bỏ: chốt đúng bản lúc bấm, vì hàng đợi có thể đổi trong lúc hộp hỏi mở.
    @State private var discarding: UUID?
    @State private var showScanTips = false
    /// Nút iPhone vào thẳng Chụp ảnh (Take Photo) của Continuity Camera; Quét tài liệu thì giữ ⌥ khi bấm để chọn trong menu
    /// của Apple.
    private let capture = ContinuityCapture.preferred

    /// Thẻ có gì để hiện.
    static func isActive(_ model: AppModel) -> Bool {
        model.step != .idle || !model.failedScans.isEmpty || model.awaitingScan || model.isReceiving
    }

    /// Phần chi tiết đang có nút Xác nhận là nút mặc định (tên chờ xác nhận). Nút chụp nhường phím Enter, để một cửa
    /// sổ không có hai nút mặc định cùng lúc và Enter không mở camera khi đang đối chiếu tên.
    private var yieldsReturn: Bool {
        model.desk == nil && model.multipleRows.isEmpty && !(model.isSearching && model.searchDocument == nil)
            && model.currentCase?.serialStatus == .suggested
    }

    /// Tiêu đề bước kèm tên hồ sơ đang chờ quét: "Bước 2/2 · GT của AB 123456". Hồ sơ chưa có tên thì bỏ phần tên: "Đang
    /// đọc số seri…", "Chưa có tên" là trạng thái, ghép vào thành "GT của Đang đọc số seri…". Hồ sơ có thể thuộc lô khác lô
    /// đang xem: thêm tên lô.
    private func heading(_ head: String, of joiner: String, _ batchID: UUID, _ caseID: UUID) -> String {
        guard let batch = model.batches.first(where: { $0.id == batchID }) else { return head }
        let record = batch.cases.first { $0.id == caseID }
        let named = record.map { $0.isForm || $0.serialStatus.isNamed || ($0.serialStatus == .suggested && $0.suggestion != nil) } ?? false
        var text = head
        if named, let record { text += joiner + record.displayName }
        if batch.id != model.currentBatch?.id { text += named ? " (lô \(batch.name))" : " · lô \(batch.name)" }
        return text
    }

    /// Trang nào, loại gì, hồ sơ nào: để biết ảnh mới sẽ thay vào đâu.
    private func recaptureTitle(_ batchID: UUID, _ caseID: UUID, _ kind: DocumentKind, _ page: PageRecord) -> String {
        let pages = model.batches.first { $0.id == batchID }?.cases.first { $0.id == caseID }?.pages(kind) ?? []
        let number = pages.firstIndex { $0.id == page.id }.map { " \($0 + 1)" } ?? ""
        return heading("Quét lại trang\(number) của \(kind.title(form: model.isFormBatch(batchID)))", of: " · ", batchID, caseID)
    }

    /// Hồ sơ đang chờ quét, có thể thuộc lô khác lô đang xem.
    private func record(_ batchID: UUID, _ caseID: UUID) -> CaseRecord? {
        model.batches.first { $0.id == batchID }?.cases.first { $0.id == caseID }
    }

    /// Một dòng tiêu đề nói đang ở bước nào; không có dòng hướng dẫn (tooltip chỉ là tên nút). Chụp ảnh đi từng tấm, nên
    /// bước có thể là trang tiếp của chính loại giấy vừa chụp.
    private var title: String {
        switch model.step {
        case .idle: return ""
        case .gt(let batchID, let caseID) where (record(batchID, caseID)?.gtPages.count ?? 0) % 2 == 1:
            return heading("Mặt sau thẻ · GT", of: " của ", batchID, caseID)
        case .gt(let batchID, let caseID): return heading("Bước 2/2 · GT", of: " của ", batchID, caseID)
        // Hồ sơ đơn không có bước hai bắt buộc: đây là quét tờ đơn đã ký cho một đơn đã có.
        case .gcn(let batchID, let caseID) where model.isFormBatch(batchID): return heading("Tờ đơn đã ký", of: " của ", batchID, caseID)
        case .gcn(let batchID, let caseID) where !(record(batchID, caseID)?.gcnPages.isEmpty ?? true):
            return heading("GCN trang \((record(batchID, caseID)?.gcnPages.count ?? 0) + 1)", of: " · ", batchID, caseID)
        case .gcn: return "Bước 2/2 · GCN"
        case .recapture(let batchID, let caseID, let kind, let page): return recaptureTitle(batchID, caseID, kind, page)
        }
    }

    /// Lô đang chọn là lô đơn: người dùng đang gõ đơn, Enter không được mở camera.
    private var formLot: Bool { model.currentBatch?.isLandForm == true }

    /// Quét qua iPhone (Continuity Camera); menu chọn máy là của hệ thống. Nút mặc định (Enter) là cách chụp dùng lần cuối.
    /// `what` là thứ được chụp ("GCN", "GT", "lại"): nhãn là "Quét …" hay "Chụp …" theo cách chụp đang chọn. Chụp ảnh đi
    /// từng tấm: tấm vừa về mà hồ sơ còn thiếu thì nút của bước kế tiếp tự mở lại camera iPhone, để chụp liền (GCN hai trang
    /// rồi hai mặt thẻ; đơn: hai mặt thẻ rồi phiếu kê) mà không phải quay về Mac bấm.
    private func scanButton(_ what: String, symbol: String, first: DocumentKind = .gcn) -> some View {
        ContinuityScanButton(title: "\(capture.verb) \(what)", symbol: symbol,
                             prominent: !yieldsReturn && !formLot,
                             onReceive: { model.receive(pasteboard: $0) },
                             onOpen: { model.noteScanRequested(first: first) },
                             compact: true, capture: capture,
                             autoOpen: model.reopensPhoto ? { model.claimPhotoReopen() } : nil)
            .disabled(model.updateInProgress || model.desk != nil)
    }

    /// Nút rời bước đang dở; Esc cũng vậy, như nút Hủy của hộp thoại Mac.
    private func stepButton(_ title: String) -> some View {
        Button(title) { model.cancelStep() }
            .keyboardShortcut(.cancelAction)
    }

    /// Các nút của bước trên một hàng khi đủ chỗ, không thì xuống hàng dưới: hàng dài hơn cột thì SwiftUI căn giữa cả cột
    /// rồi cắt hai mép.
    private func stepRows<Capture: View, Extras: View>(@ViewBuilder capture: () -> Capture,
                                                       @ViewBuilder extras: () -> Extras) -> some View {
        let captureRow = HStack(spacing: 8) { capture() }
        let extraRow = HStack(spacing: 8) { extras() }
        return ViewThatFits(in: .horizontal) {
            HStack(spacing: 8) { captureRow; Spacer(minLength: 8); extraRow }
            VStack(alignment: .leading, spacing: 8) { captureRow; extraRow }
        }
    }

    var body: some View {
        if Self.isActive(model) {
            card
                .transition(.move(edge: .bottom).combined(with: .opacity))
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
    }

    private var card: some View {
        VStack(alignment: .leading, spacing: 10) {
            if !model.failedScans.isEmpty {
                // Cột hẹp thì các nút xuống dưới dòng cảnh báo, không để hàng dài hơn cột.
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
            if model.step != .idle {
                Text(title).font(.headline).lineLimit(1)
                steps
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
                        .help("iPhone không nhận ra giấy?")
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
        .padding(12)
        .background(.regularMaterial, in: RoundedRectangle(cornerRadius: 14, style: .continuous))
        .overlay(RoundedRectangle(cornerRadius: 14, style: .continuous).strokeBorder(Color.primary.opacity(0.08)))
        .shadow(color: .black.opacity(0.14), radius: 10, y: 3)
        .padding(.horizontal, 10)
        .padding(.vertical, 8)
    }

    @ViewBuilder private var steps: some View {
        switch model.step {
        case .idle:
            EmptyView()
        case .gt(let batchID, let caseID):
            stepRows {
                scanButton("GT", symbol: "person.text.rectangle")
            } extras: {
                // Đã có mặt thẻ (Chụp ảnh đang chờ mặt sau): không còn là bỏ qua GT, mà là xong.
                let started = !(record(batchID, caseID)?.gtPages.isEmpty ?? true)
                if !started { ReuseGTMenu(caseID: caseID, batchID: batchID) }
                stepButton(started ? "Xong" : "Bỏ qua GT")
            }
        case .gcn(let batchID, let caseID) where model.isFormBatch(batchID):
            stepRows {
                scanButton("Đơn", symbol: "doc.viewfinder")
            } extras: {
                stepButton(record(batchID, caseID)?.gcnPages.isEmpty ?? true ? "Để sau" : "Xong")
            }
        case .gcn(let batchID, let caseID):
            stepRows {
                scanButton("GCN", symbol: "doc.viewfinder")
            } extras: {
                // Chụp ảnh đã có trang GCN mà GCN chỉ có một trang: sang GT luôn, không phải bỏ bước rồi tìm nút Quét GT.
                if let saved = record(batchID, caseID), !saved.gcnPages.isEmpty, saved.gtPages.isEmpty {
                    Button("Sang GT") { model.step = .gt(batchID: batchID, caseID: caseID) }
                }
                stepButton("Để sau")
            }
        case .recapture:
            stepRows {
                scanButton("lại", symbol: "arrow.triangle.2.circlepath.camera")
            } extras: {
                stepButton("Hủy")
            }
        }
    }

    private var discardMessage: String {
        guard let item = model.failedScans.first(where: { $0.id == discarding }) else { return "" }
        let label = item.target.kind.title(form: model.isFormBatch(item.target.batchID))
        return "\(item.pages.count) trang \(label) chưa lưu. Bỏ rồi không lấy lại được."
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
            tip("photo", "Giữ Option khi bấm nút Quét để chọn Take Photo: ảnh nét hơn, app tự cắt.")
        }
        .padding(14)
        .frame(width: 340)
    }
}

struct BatchView: View {
    @EnvironmentObject private var model: AppModel
    @State private var deletion = CaseDeleteRequest()

    var body: some View {
        VStack(spacing: 0) {
            if let batch = model.currentBatch {
                if batch.cases.isEmpty {
                    ContentUnavailableView("Lô \(DayGroup.label(for: batch.name)) chưa có \(batch.isLandForm ? "đơn" : "hồ sơ")",
                                           systemImage: batch.isLandForm ? "doc.text" : "doc.viewfinder")
                    .frame(maxHeight: .infinity)
                    .onAppear { if !model.multipleRows.isEmpty { model.selectDocumentRows([]) } }
                } else {
                    LotSummaryBar(batch: batch)
                    Divider()
                    // Chuột phải và phím Delete dùng chung với danh sách cả ngày, xem `CaseRowActions.swift`.
                    DocumentList(items: model.documentRows(in: .batch(batch.id)), onDelete: { deletion.ask($0, in: model) },
                                 caseRows: true) {
                        ForEach(batch.cases.reversed()) { record in
                            let row = DocumentRow.record(batch: batch.id, caseID: record.id)
                            CaseRow(batchID: batch.id, record: record).tag(row).id(row)
                        }
                    } menu: { rows in
                        caseRowMenu(model: model, rows: rows) { deletion.ask($0, in: model) }
                    }
                }
            }
            ScanBanner()
        }
        .frame(maxHeight: .infinity, alignment: .top)
        .animation(.snappy(duration: 0.25), value: ScanBanner.isActive(model))
        .navigationTitle(DayGroup.label(for: model.currentBatch?.name ?? ""))
        .caseDeleteDialog($deletion)
    }
}

/// Dòng đầu danh sách, như dòng phụ dưới tiêu đề của app iOS: đếm hồ sơ, trang, và những hồ sơ còn việc (bấm là mở hồ sơ
/// kế tiếp của nhóm đó). Đếm đúng những lô danh sách đang hiện: một lô, hay mọi lô của ngày (`DayView`), để số khớp số dòng.
/// Ngày có hai lô trở lên thì lô đang dùng (nơi bản quét mới vào) chọn ở đầu dòng.
struct LotSummaryBar: View {
    @EnvironmentObject private var model: AppModel
    let batches: [Batch]
    /// Thứ tự dòng của danh sách, để bấm số đếm đi từ dòng đang xem xuống dưới.
    let order: [DocumentRow]
    var day: DayGroup? = nil

    init(batch: Batch) {
        batches = [batch]
        order = batch.cases.reversed().map { .record(batch: batch.id, caseID: $0.id) }
    }

    init(batches: [Batch], order: [DocumentRow], day: DayGroup) {
        self.batches = batches
        self.order = order
        self.day = day
    }

    private var isLandForm: Bool { batches.first?.isLandForm == true }
    private var caseCount: Int { batches.reduce(0) { $0 + $1.cases.count } }

    var body: some View {
        HStack(spacing: 8) {
            if let day, day.sources.count > 1 { lotMenu(day) }
            if isLandForm { formSummary } else { scanSummary }
        }
        .font(.callout)
        .foregroundStyle(.secondary)
        .lineLimit(1)
        .padding(.horizontal, 14)
        .frame(height: 34)
    }

    /// Lô đang dùng của ngày: bản quét mới, Xuất lô, Tải lên đi vào lô này. Tên lô, không phải ngày: ngày đã là tiêu đề cửa sổ,
    /// hai lô cùng ngày (15.11.26, 15.11.26-2) chỉ khác nhau ở tên lô.
    private func lotMenu(_ day: DayGroup) -> some View {
        Menu {
            ForEach(day.sources) { source in
                Toggle("\(source.name) · \(source.typeName) · \(source.count) \(source.isBatch ? "hồ sơ" : "PDF")", isOn: Binding(
                    get: { model.selection == source.id },
                    set: { if $0 { model.selection = source.id } }))
            }
        } label: {
            Label(day.sources.first { $0.id == model.selection }?.name ?? day.title, systemImage: "tray.full")
        }
        .menuStyle(.button)
        .buttonStyle(.bordered)
        .controlSize(.small)
        .fixedSize()
        .help("Lô đang dùng")
    }

    /// Lô đơn không có bìa hay số seri để chờ: chỉ đếm đơn còn thiếu mã hay thôn, là thứ chặn xuất. Đếm đơn và thửa, không
    /// đếm trang quét: đơn in từ bản app dựng nên "0 trang quét" chỉ là nhiễu.
    private var formSummary: some View {
        let waiting = batches.reduce(0) { $0 + $1.unreadyFormCount }
        let parcels = batches.flatMap(\.cases).reduce(0) { $0 + ($1.form.map { FormRowCounts.parcelCount($0.form) } ?? 0) }
        return HStack {
            Text("\(caseCount) đơn" + (parcels > 0 ? " · \(parcels) thửa" : "")).monospacedDigit()
            Spacer()
            if waiting > 0 {
                Label("Chưa đủ mã hay thôn: \(waiting)", systemImage: "exclamationmark.circle").foregroundStyle(.orange)
            } else if caseCount > 0 {
                Label("Đã đủ mã", systemImage: "checkmark.circle.fill").foregroundStyle(.green)
            }
        }
    }

    private var scanSummary: some View {
        let checks = batches.map { ($0, BatchExporter.check($0)) }
        let pages = batches.reduce(0) { $0 + $1.pageCount }
        let missingCover = checks.reduce(0) { $0 + $1.1.missingCoverCount }
        let nameReview = checks.reduce(0) { $0 + $1.1.nameReviewCount }
        let reading = checks.reduce(0) { $0 + $1.1.readingSerialCount }
        let waitingCover = Set(checks.flatMap { batch, _ in batch.cases.filter(\.gcnPages.isEmpty).map { row(batch, $0) } })
        let toReview = Set(checks.flatMap { batch, check in
            batch.cases.filter { check.casesToReview.contains($0.id) && !$0.gcnPages.isEmpty }.map { row(batch, $0) }
        })
        return HStack {
            Text("\(caseCount) hồ sơ · \(pages) trang").monospacedDigit()
            Spacer()
            if missingCover > 0 {
                jump(Label("Chờ GCN: \(missingCover)", systemImage: "clock").foregroundStyle(.secondary),
                     to: waitingCover, name: "Mở hồ sơ chờ GCN")
            }
            if nameReview > 0 {
                jump(Label("Cần xử lý tên: \(nameReview)", systemImage: "exclamationmark.circle").foregroundStyle(.orange),
                     to: toReview, name: "Mở hồ sơ cần xử lý tên")
            } else if reading > 0 {
                Label("Đang đọc: \(reading)", systemImage: "text.viewfinder").foregroundStyle(.secondary)
            } else if missingCover == 0 && caseCount > 0 {
                Label("Đã có đủ tên", systemImage: "checkmark.circle.fill").foregroundStyle(.green)
            }
        }
    }

    private func row(_ batch: Batch, _ record: CaseRecord) -> DocumentRow { .record(batch: batch.id, caseID: record.id) }

    /// Số đếm bấm được: mở hồ sơ kế tiếp của nhóm đó, theo thứ tự danh sách tính từ hồ sơ đang xem, hết thì vòng lại đầu.
    /// Bấm lại là sang hồ sơ sau, nên đi hết các hồ sơ cần xử lý mà không phải dò danh sách.
    private func jump(_ label: some View, to rows: Set<DocumentRow>, name: String) -> some View {
        Button { openNext(in: rows) } label: { label }
            .buttonStyle(.plain)
            .pointerStyle(.link)
            .help(name)
            .accessibilityLabel(name)
    }

    private func openNext(in rows: Set<DocumentRow>) {
        let current = model.selectedCase.flatMap { id in
            order.firstIndex { row in if case .record(_, let caseID) = row { caseID == id } else { false } }
        }
        let ordered = current.map { Array(order[($0 + 1)...] + order[...$0]) } ?? order
        guard let next = ordered.first(where: rows.contains) else { return }
        model.selectDocumentRows([next])
        model.rowToReveal = next
    }
}

extension View {
    /// Mọi thanh đáy cao bằng nhau để đường kẻ phía trên thẳng hàng giữa các cột.
    func bottomBar() -> some View { frame(height: 48) }
}

/// Một dòng hồ sơ, như dòng lô của bản iPhone: dấu trạng thái, ảnh bìa, tên (số seri hay mã đơn) với tên người ở dòng
/// dưới, rồi số trang. Mọi dòng cao bằng khuôn hai dòng chữ (`DocumentList.caseRowHeight`), có tên người hay chưa.
struct CaseRow: View {
    /// Lô của hồ sơ, để lấy ảnh bìa; nil thì dòng không có ảnh (ảnh chụp thử của bảng).
    var batchID: UUID? = nil
    let record: CaseRecord
    /// Tên người đọc ở nền: đọc xong tên nào thì dòng ấy hiện tên.
    @ObservedObject private var names = AppModel.shared.holderNames

    var body: some View {
        HStack(spacing: 10) {
            StatusBadge(record: record).frame(width: 20)
            if let batchID { CaseThumbnail(batchID: batchID, record: record) }
            if let form = record.form {
                formName(form)
                Spacer()
                FormRowCounts(record: record, form: form)
            } else {
                scanName
                Spacer()
                PageCounts(gcn: record.gcnPages.count, gt: record.gtPages.count, gcnNormal: record.gcnPages.count == 2,
                           gtNormal: !record.gtPages.isEmpty && record.gtPages.count % 2 == 0)
            }
        }
    }

    /// Số seri bằng chữ đơn cách; "Chưa có tên", "Chờ GCN" là trạng thái nên nhạt và chữ thường. Tên người đọc trên GT
    /// (hay chủ sử dụng trên GCN) ở dòng dưới, như bản iPhone: người tiếp dân nhận ra hồ sơ theo tên người.
    @ViewBuilder private var scanName: some View {
        let holder = names.persons(for: record).first?.name
        let lines = ZStack(alignment: .leading) {
            Self.twoLines.hidden()
            VStack(alignment: .leading, spacing: Self.lineGap) {
                Text(record.displayName)
                    .font(record.serialStatus.isNamed ? .body.monospaced() : .body)
                    .foregroundStyle(record.serialStatus.isNamed ? Color.primary : Color.secondary)
                    .lineLimit(1)
                if let holder {
                    Text(holder).font(.callout).foregroundStyle(.secondary).lineLimit(1)
                }
            }
        }
        if let holder { lines.help(holder) } else { lines }
    }

    /// Mã của đơn bằng chữ đơn cách như số seri, họ tên người kê khai ở dòng dưới (người tiếp dân nhận ra đơn theo tên
    /// người, không theo mã). Tên có trọn bề rộng cột nên đọc được đủ, và mọi tên bắt đầu cùng một chỗ dù mã dài ngắn khác
    /// nhau. Đơn chưa đủ mã hiện họ tên đang gõ ở dòng trên. Dòng đơn nào cũng cao bằng khuôn hai dòng chữ (dòng chỉ có một
    /// dòng chữ thì căn giữa), để đơn mới thêm vào không làm danh sách cao thấp lệch nhau, xem `DocumentList.formRowHeight`.
    @ViewBuilder private func formName(_ form: LandFormRecord) -> some View {
        let coded = form.code != nil
        let holder = record.formHolderName
        let lines = ZStack(alignment: .leading) {
            Self.twoLines.hidden()
            VStack(alignment: .leading, spacing: Self.lineGap) {
                Text(form.title)
                    .font(coded ? .body.monospaced() : .body)
                    .foregroundStyle(coded || holder != nil ? Color.primary : Color.secondary)
                    .lineLimit(1)
                if coded, let holder {
                    Text(holder).font(.callout).foregroundStyle(.secondary).lineLimit(1)
                }
            }
        }
        // Cột hẹp tới mức tên vẫn bị cắt: tên đầy đủ ở tooltip.
        if coded, let holder { lines.help(holder) } else { lines }
    }

    private static let lineGap: CGFloat = 1

    /// Khuôn hai dòng chữ của dòng đơn (mã, họ tên), chỉ để giữ chiều cao.
    private static var twoLines: some View {
        VStack(alignment: .leading, spacing: lineGap) {
            Text(" ").font(.body.monospaced())
            Text(" ").font(.callout)
        }
    }
}

/// Hai cột bên phải của dòng đơn, mỗi ô bề rộng cố định để thẳng hàng giữa các dòng: số thửa của đơn nhiều thửa (đơn
/// một thửa thì trống, luôn là một), và GT. Tờ đơn không có cột số trang: chưa quét tờ đã ký là chuyện thường (in, xuất bằng
/// bản app dựng), "Đơn –" ở mọi dòng chỉ là nhiễu; đã quét thì có dấu chữ ký cạnh cột GT. Đơn vừa mở chưa gõ gì thì không
/// hiện gì, không nhắc thiếu GT.
struct FormRowCounts: View {
    let record: CaseRecord
    let form: LandFormRecord
    @ObservedObject private var slipJobs = LandFormSlipJobs.shared

    /// Số thửa đã điền của một đơn: các dòng có chữ của bảng thửa, hay một thửa của mẫu một thửa khi đã gõ số thửa, số tờ
    /// hay diện tích (đơn đất ở mới mở đã có sẵn mã ONT, chưa phải là một thửa).
    static func parcelCount(_ form: LandForm) -> Int {
        guard !form.template.hasParcelTable else { return form.filledParcels.count }
        let parcel = form.parcel
        return [parcel.number, parcel.sheet, parcel.area].contains { !LandForm.tidy($0).isEmpty } ? 1 : 0
    }

    var body: some View {
        let blank = record.isBlankForm
        let parcels = form.form.template.hasParcelTable ? form.form.filledParcels.count : 0
        let signed = record.gcnPages.count
        let gt = record.gtPages.count
        let gtNormal = gt > 0 && gt % 2 == 0
        HStack(spacing: 10) {
            Group {
                if parcels == 0, let slip = slipJobs.state(record.id) {
                    slipMark(slip)
                } else {
                    Text(parcels > 0 ? "\(parcels) thửa" : "")
                }
            }
            .frame(width: 58, alignment: .trailing)
            HStack(spacing: 4) {
                if signed > 0 {
                    Image(systemName: "signature")
                        .help("Đã quét tờ đơn đã ký (\(signed) trang)")
                        .accessibilityLabel("Đã quét tờ đơn đã ký")
                }
                Text(blank ? "" : "GT \(gt)")
                    .foregroundStyle(blank || gtNormal ? Color.secondary : Color.orange)
                    .help(blank ? "" : gt == 0 ? "Chưa có ảnh căn cước" : gtNormal ? "" : "GT số trang lẻ")
            }
            .frame(width: 58, alignment: .trailing)
        }
        .font(.callout.monospacedDigit())
        .foregroundStyle(.secondary)
    }

    /// Phiếu kê của đơn đang đọc ở nền (`LandFormSlipJobs`), ở chỗ số thửa: thửa chưa vào đơn thì cột này còn trống.
    @ViewBuilder private func slipMark(_ state: LandFormSlipJobs.State) -> some View {
        switch state {
        case .reading:
            ProgressView()
                .controlSize(.small)
                .help("AI đang đọc phiếu kê")
                .accessibilityLabel("AI đang đọc phiếu kê")
        case .done(let rows):
            Image(systemName: "text.viewfinder")
                .foregroundStyle(.tint)
                .help("Phiếu kê đã đọc xong: \(rows) dòng")
                .accessibilityLabel("Phiếu kê đã đọc xong")
        case .failed:
            Image(systemName: "exclamationmark.triangle.fill")
                .foregroundStyle(.orange)
                .help("Chưa đọc được phiếu kê")
                .accessibilityLabel("Chưa đọc được phiếu kê")
        }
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
            count("GCN", gcn, normal: gcnNormal, note: gcn == 0 ? "Chưa có GCN" : "GCN không phải 2 trang")
            count("GT", gt, normal: gtNormal, note: gt == 0 ? "Chưa có GT" : "GT số trang lẻ")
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
    /// Giấy tờ mà `document` là bản xem. Tài liệu mới cùng nguồn với tài liệu đang hiện là bản dựng lại của chính nó (tờ đơn
    /// vừa lưu chữ gõ thêm): thay không nháy trắng, giữ mức phóng to. nil: mỗi tài liệu là một giấy tờ khác.
    var source: AnyHashable? = nil

    func makeCoordinator() -> Coordinator { Coordinator(self) }

    func makeNSView(context: Context) -> SteadyPDFView {
        let view = SteadyPDFView()
        view.autoScales = true
        view.displayMode = .singlePage
        view.displaysPageBreaks = false
        view.backgroundColor = .underPageBackgroundColor
        NotificationCenter.default.addObserver(context.coordinator, selector: #selector(Coordinator.pageChanged(_:)),
                                               name: .PDFViewPageChanged, object: view)
        return view
    }

    func updateNSView(_ view: SteadyPDFView, context: Context) {
        let coordinator = context.coordinator
        coordinator.parent = self
        coordinator.isApplying = true
        defer { coordinator.isApplying = false }
        if view.document !== document {
            if let document, view.document != nil, let source, source == coordinator.shownSource {
                view.refresh(with: document, pageAt: pageIndex)
            } else {
                view.document = document
                view.autoScales = true
            }
        }
        coordinator.shownSource = source
        if let document, let page = document.page(at: min(pageIndex, max(document.pageCount - 1, 0))), view.currentPage !== page {
            view.go(to: page)
        }
    }

    final class Coordinator: NSObject {
        var parent: PDFKitView
        /// Đang đưa state vào view. Gán tài liệu mới làm PDFView báo trang theo số trang cũ,
        /// thông báo lúc này không phải người dùng lật trang.
        var isApplying = false
        /// Nguồn của tài liệu đang hiện trong view.
        var shownSource: AnyHashable?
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
    /// Khung xem đang nhường chỗ cho đoạn Thông tin của hồ sơ đơn: chưa cần dựng gì.
    var hidden = false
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
    /// Trang chọn xóa từ menu chuột phải của cột trang (có thể không phải trang đang xem).
    @State private var deletingPage: (kind: DocumentKind, page: PageRecord)?
    @State private var confirmClearGT = false
    @State private var cropTarget: CropTarget?
    @State private var serialReview: SerialReviewTarget?
    /// Xem bản trước khi làm rõ. Chỉ đổi phần xem, không đổi lựa chọn đã lưu.
    @State private var showBefore = false
    /// Đang chờ kho dời một trang. Thứ tự trên màn hình chưa đổi nên lần bấm tiếp sẽ tính từ chỗ cũ: khóa nút tới khi xong.
    @State private var movingPage = false
    @FocusState private var serialFocused: Bool
    /// Cột chi tiết đủ rộng để đoạn Thông tin của hồ sơ đơn đứng cạnh khung xem thay vì thành một tab. Chỉ là có/không,
    /// để kéo giãn cửa sổ không dựng lại cả cột ở mỗi điểm ảnh.
    @State private var roomForInfo = false
    /// Cột đủ rộng để đầu hồ sơ đơn (mã, tab, các nút của đơn) nằm trên một hàng.
    @State private var roomForFormHeader = true
    /// Số trang của tờ đơn app dựng lần gần nhất, theo hồ sơ: để từ GT lật ngược về đúng trang cuối của tờ đơn.
    @State private var composedPages: (caseID: UUID, count: Int)?
    /// Cột rộng của hồ sơ đơn: phần điền đơn đứng bên trái, tờ đơn bên phải (mặc định ngược lại). Nhớ giữa các lần mở app.
    @AppStorage("landFormInfoLeading") private var infoLeading = false

    /// Đoạn Thông tin rộng cố định khi đứng cạnh khung xem: bề rộng nhỏ nhất mà các ô của đơn được thiết kế. Khung xem cần
    /// ít nhất 300 pt nữa mới đáng chia đôi (cửa sổ khoảng 1500 pt với hai cột trái ở cỡ mặc định).
    static let infoWidth: CGFloat = 480
    static let splitWidth: CGFloat = infoWidth + 300
    static let formHeaderWidth: CGFloat = 900

    private var kind: DocumentKind { model.viewedKind }

    /// Lô (hay cả ngày) đang xem có hồ sơ nào để chọn.
    private var lotHasCases: Bool {
        let groups = model.dayGroups
        if let day = groups.first(where: { $0.sources.contains { $0.id == model.selection } }) {
            return day.sources.contains { $0.count > 0 }
        }
        return model.currentBatch?.cases.isEmpty == false
    }

    /// Thông tin đứng cạnh khung xem (cột rộng).
    private func showsInfoBeside(_ record: CaseRecord) -> Bool { record.isForm && roomForInfo }

    /// Thông tin thế chỗ khung xem (cột hẹp, đang ở tab Thông tin): không trang nào đang hiện.
    private func showsInfoOnly(_ record: CaseRecord) -> Bool { record.isForm && !roomForInfo && model.showsFormInfo }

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
            .onGeometryChange(for: Bool.self) { $0.size.width >= Self.splitWidth } action: { roomForInfo = $0 }
            .onGeometryChange(for: Bool.self) { $0.size.width >= Self.formHeaderWidth } action: { roomForFormHeader = $0 }
            .onChange(of: model.selectedCase) { pageIndex = 0; showBefore = false }
            .onChange(of: model.viewedKind) { pageIndex = 0 }
            .onChange(of: fitSource) { model.originalPreviewPage = nil }
            // Hồ sơ, bìa hay đề xuất đổi trong lúc sheet mở: nội dung đang xem không còn đúng nữa.
            .onChange(of: model.serialReviewTarget) { _, now in if serialReview != now { serialReview = nil } }
    }

    @ViewBuilder private var detail: some View {
        if let record = model.currentCase {
            let source = previewSource(record)
            let infoOnly = showsInfoOnly(record)
            VStack(spacing: 0) {
                header(record, infoOnly: infoOnly)
                Divider()
                if showBefore, !infoOnly {
                    Label("Đang xem bản trước khi làm rõ", systemImage: "eye")
                        .font(.callout)
                        .foregroundStyle(.secondary)
                        .padding(.top, 8)
                }
                if let page = currentPage(record), model.originalPreviewPage == page.id, page.fitsPaper(in: kind) {
                    HStack(spacing: 8) {
                        Label("Đang xem trang trước khi căn mép", systemImage: "eye")
                            .foregroundStyle(.secondary)
                        // Chỉ tắt chế độ này. "Xem bản trước khi làm rõ" là điều khiển riêng và có thể đang bật.
                        Button("Về bản đã căn") { model.originalPreviewPage = nil }
                            .buttonStyle(.link)
                    }
                    .font(.callout)
                    .padding(.top, 8)
                }
                if !record.isForm, let batch = model.currentBatch {
                    // Cột ảnh mọi trang của hồ sơ cạnh khung xem, như Preview: thay tab GCN | GT và nút lật trang.
                    HStack(spacing: 0) {
                        pageStrip(record, batchID: batch.id, beside: false)
                        Divider()
                        viewer(record, source: source)
                    }
                } else if let batch = model.currentBatch {
                    // Hồ sơ đơn: cột rộng thì các ô của đơn đứng cạnh khung xem (nhìn thẻ mà gõ), cột hẹp thì là ô Thông tin.
                    // Một chỗ đặt duy nhất cho cả hai kiểu, để kéo giãn cửa sổ qua ngưỡng không dựng lại các ô đang gõ.
                    // Đổi chỗ hai cột chỉ dời khung xem từ trước ra sau: phần điền đơn giữ nguyên chỗ trong cây view, chữ đang
                    // gõ và con trỏ không mất.
                    let beside = showsInfoBeside(record)
                    let infoFirst = beside && infoLeading
                    HStack(spacing: 0) {
                        // Cột trang của đơn: Đơn, GT, Chữ ký; cột hẹp thêm ô Thông tin (thay tab Đơn · GT · Thông tin).
                        pageStrip(record, batchID: batch.id, beside: beside)
                        Divider()
                        if !infoOnly && !infoFirst {
                            viewer(record, source: source)
                            if beside { Divider() }
                        }
                        if beside || infoOnly {
                            LandFormEditorPanel(batchID: batch.id, record: record)
                                .frame(width: beside ? Self.infoWidth : nil)
                                .frame(maxWidth: beside ? nil : .infinity, maxHeight: .infinity, alignment: .top)
                        }
                        if infoFirst {
                            Divider()
                            viewer(record, source: source)
                        }
                    }
                }
            }
            .task(id: PreviewRequest(source: source, version: model.previewVersion, showBefore: showBefore,
                                     original: model.originalPreviewPage, hidden: infoOnly)) {
                // Khung xem đang ẩn sau đoạn Thông tin: mỗi chữ gõ vào đơn không phải dựng lại tờ đơn không ai thấy.
                guard !infoOnly else { return }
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
                if record.usesComposedForm(kind), let pdf = document { composedPages = (record.id, pdf.pageCount) }
                if !showBefore, model.originalPreviewPage == nil { model.prefetchPreviews(around: record, kind: kind) }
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
            .focusedSceneValue(\.pageCommands, infoOnly ? nil : commands(record))
            .sheet(item: $cropTarget) { CropEditor(target: $0) }
            .sheet(item: $serialReview) { SerialReviewSheet(target: $0, confirm: reviewConfirm(record, $0)) }
            // Nút xóa mang vai trò destructive nên không tự là mặc định; gán Enter để không phải với chuột.
            .confirmationDialog("Bỏ GT của hồ sơ này?", isPresented: $confirmClearGT) {
                Button("Bỏ GT", role: .destructive) { model.clearGT(record) }.keyboardShortcut(.defaultAction)
                Button("Hủy", role: .cancel) {}
            }
            .confirmationDialog("Xóa hồ sơ \(record.displayName)?", isPresented: $confirmDelete) {
                Button("Xóa hồ sơ", role: .destructive) { model.delete(record) }.keyboardShortcut(.defaultAction)
                Button("Hủy", role: .cancel) {}
            } message: {
                Text("Không hoàn tác được.")
            }
            // Nói rõ trang nào: hộp hỏi che mất số trang ở hàng nút.
            .confirmationDialog(deletingPage.map { item in
                "Xóa trang \((record.pages(item.kind).firstIndex(of: item.page) ?? 0) + 1) của \(record.title(of: item.kind))?"
            } ?? "", isPresented: Binding(get: { deletingPage != nil }, set: { if !$0 { deletingPage = nil } })) {
                Button("Xóa trang", role: .destructive) {
                    if let item = deletingPage, record.pages(item.kind).contains(item.page) {
                        model.delete(record, kind: item.kind, page: item.page)
                    }
                }
                .keyboardShortcut(.defaultAction)
                Button("Hủy", role: .cancel) {}
            }
            .confirmationDialog("Xóa trang \(pageIndex + 1) của \(record.title(of: kind))?", isPresented: $confirmDeletePage) {
                Button("Xóa trang", role: .destructive) {
                    if let page = currentPage(record) { model.delete(record, kind: kind, page: page) }
                }
                .keyboardShortcut(.defaultAction)
                Button("Hủy", role: .cancel) {}
            }
        } else if lotHasCases {
            // Lô chưa có hồ sơ thì cột danh sách đã nói thế: ở đây không mời chọn thứ không có.
            ContentUnavailableView(model.currentBatch?.isLandForm == true ? "Chọn một đơn để xem" : "Chọn một hồ sơ để xem",
                                   systemImage: "doc.text")
        } else {
            Color.clear
        }
    }

    /// Khung xem của loại giấy đang chọn: trang đã quét, hay bản app dựng của tờ đơn chưa có trang quét.
    private func viewer(_ record: CaseRecord, source: PreviewSource) -> some View {
        let label = record.title(of: kind)
        return Group {
            if !record.hasDocument(kind) {
                VStack(spacing: 10) {
                    Label("Chưa có \(label)", systemImage: "doc")
                        .font(.headline)
                        .foregroundStyle(.secondary)
                    ViewThatFits(in: .horizontal) {
                        HStack(spacing: 8) { emptyDocumentActions(record) }
                        VStack(spacing: 8) { emptyDocumentActions(record) }
                    }
                }
                .padding(12)
            } else if loadedSource != source {
                // Bản đã dựng sẵn mở trong một nhịp: vòng quay chỉ hiện khi phải chờ thật, không chớp ở mỗi dòng lướt qua.
                DelayedProgress(title: "Đang mở \(label)…").padding(12)
            } else if let document {
                // Cùng nguồn mà tài liệu mới (lưu chữ vừa gõ vào đơn, đổi làm rõ): thay êm, không nháy trắng.
                PDFKitView(document: document, pageIndex: $pageIndex, source: loadedSource)
            } else if let issue = unreadablePage, record.pages(kind).contains(issue.page) {
                VStack(spacing: 8) {
                    Label("Không đọc được trang \(issue.number) của \(label).", systemImage: "exclamationmark.triangle")
                    Button("Quét lại trang \(issue.number)") {
                        guard model.currentCase?.id == record.id, model.currentCase?.pages(kind).contains(issue.page) == true,
                              !model.isBusy, !model.updateInProgress else { return }
                        model.beginRecapture(record, kind: kind, page: issue.page)
                    }
                    .disabled(model.isBusy || model.updateInProgress)
                }
                .padding(12)
            } else if record.usesComposedForm(kind) {
                // Chưa dựng được tờ đơn từ thông tin đã gõ: vẫn còn đường quét tờ đã ký.
                VStack(spacing: 10) {
                    Label("Chưa dựng được tờ đơn", systemImage: "doc")
                        .font(.headline)
                        .foregroundStyle(.secondary)
                    emptyDocumentActions(record)
                }
                .padding(12)
            } else {
                Label("Không mở được \(label)", systemImage: "doc")
                    .foregroundStyle(.secondary).padding(12)
            }
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .top)
        // Nút của trang nổi trên đáy khung xem như thanh công cụ của app Ảnh: trang cuộn được xuống dưới viên kính.
        .overlay(alignment: .bottom) { pageToolsBar(record) }
    }

    /// Cùng điều kiện khóa với menu chuột phải của danh sách: đang nhận hay cập nhật thì không đổi bước quét.
    @ViewBuilder private func emptyDocumentActions(_ record: CaseRecord) -> some View {
        let busy = model.updateInProgress || model.isReceiving
        if kind == .gt {
            Button("Quét GT") { model.beginGT(for: record) }
                .disabled(busy)
            if let batch = model.currentBatch { ReuseGTMenu(caseID: record.id, batchID: batch.id) }
        } else if record.isForm {
            Button("Quét tờ đơn đã ký") { model.beginGCN(for: record) }
                .disabled(busy)
        } else {
            Button("Quét GCN") { model.beginGCN(for: record) }
                .disabled(busy)
        }
    }

    private func previewSource(_ record: CaseRecord) -> PreviewSource {
        PreviewSource(batchID: model.currentBatch?.id, caseID: record.id, kind: kind, pages: record.pages(kind))
    }

    /// Bản đang hiện đúng là giấy tờ của hồ sơ và loại giấy này (trang đã quét, hay tờ đơn app dựng).
    private func showsDocument(of record: CaseRecord) -> Bool {
        document != nil && loadedSource == previewSource(record)
    }

    /// Công cụ trang chỉ dùng được khi bản đang hiện đúng là các trang đó, nếu không sẽ tác động lên trang không thấy.
    /// Tờ đơn app dựng không có trang nào trong kho để xoay, cắt, làm rõ hay xóa.
    private func showsPages(of record: CaseRecord) -> Bool {
        showsDocument(of: record) && !record.usesComposedForm(kind)
    }

    /// Số trang của ô GCN để lật liền qua GT. Tờ đơn app dựng tính theo bản dựng gần nhất (chưa dựng lần nào thì coi là một).
    private func gcnPageCount(_ record: CaseRecord) -> Int {
        guard record.usesComposedForm(.gcn) else { return record.gcnPages.count }
        if kind == .gcn, showsDocument(of: record), let document { return document.pageCount }
        return composedPages.flatMap { $0.caseID == record.id ? $0.count : nil } ?? 1
    }

    private func currentPage(_ record: CaseRecord) -> PageRecord? {
        let pages = record.pages(kind)
        return pages.indices.contains(pageIndex) ? pages[pageIndex] : nil
    }

    /// Xác nhận từ bảng Đối chiếu seri: chỉ khi tên còn chờ xác nhận và ô seri vẫn là đúng số đề xuất đang đối chiếu.
    /// Người dùng đã gõ số khác thì bảng chỉ để xem; số gõ ấy lưu bằng nút ở hàng tên như trước.
    private func reviewConfirm(_ record: CaseRecord, _ target: SerialReviewTarget) -> (() -> Void)? {
        guard record.serialStatus == .suggested, target.caseID == record.id, let suggestion = target.suggestion,
              Serial(serialText) == suggestion else { return nil }
        return { model.setSerial(suggestion.description, for: record) }
    }

    /// Trang cách trang đang xem một bước khi đọc liền GCN rồi GT; nil khi đã ở đầu hay cuối hồ sơ.
    private func neighbour(_ record: CaseRecord, by delta: Int) -> CasePosition? {
        CasePager.step(from: CasePosition(kind: kind, index: pageIndex), by: delta,
                       gcnCount: gcnPageCount(record), gtCount: record.gtPages.count)
    }

    /// Sang trang trước/sau; qua loại giấy kia thì đổi tab và mở trang đầu hay trang cuối của nó.
    private func turnPage(_ record: CaseRecord, by delta: Int) {
        // Đang ở tab Thông tin của hồ sơ đơn thì không trang nào đang hiện để lật.
        guard !showsInfoOnly(record) else { return }
        guard !record.hasDocument(kind) || showsDocument(of: record), let next = neighbour(record, by: delta) else { return }
        if next.kind == kind {
            pageIndex = next.index
            return
        }
        // Đổi tab đưa chỉ số về 0; trang cuối của loại kia phải đợi bản xem tải xong rồi mới chọn được.
        if next.index > 0 { model.pageFocus = .last(caseID: record.id, kind: next.kind) }
        model.viewedKind = next.kind
    }


    // MARK: Đầu hồ sơ

    /// Đầu hồ sơ một hàng, như thanh trên của màn chi tiết ở app iOS: tên (ô số seri và tên người, hay mã đơn) bên trái, tab
    /// loại giấy và các nút của hồ sơ bên phải. Cột hẹp thì tab và nút xuống hàng dưới; đổi kiểu bằng `AnyLayout` nên ô seri
    /// đang gõ không bị dựng lại. Seri trùng hồ sơ khác trong lô thì thêm hàng Trùng seri (`DuplicateSerialBar`).
    private func header(_ record: CaseRecord, infoOnly: Bool) -> some View {
        // Hồ sơ quét chỉ còn ô seri, tên và hai nút (loại giấy chọn ở cột trang): luôn vừa một hàng.
        let wide = record.isForm ? roomForFormHeader : true
        let layout = wide ? AnyLayout(HStackLayout(alignment: .center, spacing: 12))
                          : AnyLayout(VStackLayout(alignment: .leading, spacing: 8))
        return VStack(alignment: .leading, spacing: 6) {
            // Tên đã chốt (tự đặt, đã xác nhận) thì dấu tích xanh đã nói đủ: dòng trạng thái chỉ hiện khi còn việc (đang đọc,
            // chưa chắc, chưa có tên, chờ GCN). Không dùng fixedSize dọc: cột được đo ở bề rộng gần 0, thông báo dài sẽ cao hơn
            // cả cửa sổ và đẩy toàn bộ cửa sổ chính ra ngoài khung. Ưu tiên cao để không bị cắt chữ.
            if !record.isForm, record.awaitsCover || !record.serialStatus.isNamed {
                Text(statusText(record))
                    .font(.callout)
                    .foregroundStyle(.secondary)
                    .frame(maxWidth: .infinity, alignment: .leading)
                    .layoutPriority(1)
            }
            if record.isForm && !wide {
                // Đơn ở cột hẹp: nút của đơn cùng hàng với mã đơn, mã và tên co lại. Đơn · GT · Thông tin chọn ở cột trang.
                HStack(spacing: 10) {
                    formTitle(record)
                    Spacer(minLength: 8)
                    documentButtons(record, infoOnly: infoOnly)
                }
            } else {
                layout {
                    if record.isForm { formTitle(record) } else { serialRow(record) }
                    if wide { Spacer(minLength: 8) }
                    documentButtons(record, infoOnly: infoOnly)
                }
            }
            if !record.isForm, let batch = model.batch(containing: record.id),
               let group = SerialDuplicates.group(of: record.id, in: batch) {
                DuplicateSerialBar(record: record, batchID: batch.id, group: group)
            }
        }
        .padding(.horizontal, 12)
        .padding(.vertical, 10)
    }

    /// Các nút của hồ sơ, chỉ biểu tượng (tên ở tooltip): Thêm từ file vào loại đang xem, In; hồ sơ đơn có thêm đổi chỗ hai
    /// cột, Quét tờ đơn đã ký, Nhân bản và Sửa.
    private func documentButtons(_ record: CaseRecord, infoOnly: Bool) -> some View {
        // Biểu tượng trơn, không khung, như hàng nút trên của app iOS và bản vẽ đã chốt; rê chuột có tên ở tooltip.
        HStack(spacing: 16) {
            if let batch = model.currentBatch {
                Group {
                    if record.isForm, showsInfoBeside(record) { swapButton }
                    // Ở tab Thông tin không loại giấy nào đang hiện, nên không có "thêm vào loại đang xem".
                    if !infoOnly {
                        Button { model.showDocumentFilePanel(batchID: batch.id, caseID: record.id, kind: kind) } label: {
                            Label("Thêm \(record.title(of: kind)) từ file…", systemImage: "doc.badge.plus")
                        }
                        .disabled(model.updateInProgress || model.isReceiving)
                        .help("Thêm \(record.title(of: kind)) từ file")
                    }
                    if record.isForm, record.gcnPages.isEmpty {
                        Button { model.beginGCN(for: record) } label: { Label("Quét tờ đơn đã ký", systemImage: "signature") }
                            .disabled(model.updateInProgress || model.isReceiving)
                            .help("Quét tờ đơn đã ký")
                    }
                    PrintButton(batch: batch, record: record, kind: kind)
                    // Nhân bản, Sửa (hay Hủy sửa, Lưu) ngay sau nút In: các lệnh làm trên cả tờ đơn chung một hàng, và vẫn
                    // thấy ở tab Thông tin, nơi gõ đơn.
                    if record.isForm { LandFormEditButtons(batchID: batch.id, record: record) }
                    // Ở tab Thông tin không có khung xem (và viên nút trang): Xóa hồ sơ đứng cuối hàng này.
                    if infoOnly { deleteCaseButton(record) }
                }
                .labelStyle(.iconOnly)
                .buttonStyle(.borderless)
                .font(.system(size: 15))
            }
        }
        .fixedSize()
    }

    // MARK: Hồ sơ đơn

    private var swapButton: some View {
        Button { infoLeading.toggle() } label: {
            Label("Đổi chỗ tờ đơn và phần điền đơn", systemImage: "rectangle.2.swap")
        }
        .help("Đổi chỗ tờ đơn và phần điền đơn")
    }

    /// Tên của hồ sơ đơn, thế chỗ ô số seri: mã của đơn (hay họ tên khi chưa đủ mã), không có ô nhập vì tên đi theo thông tin
    /// đã gõ. Còn thiếu gì nằm ở tooltip dấu trạng thái; đơn của ai, thôn nào ở tooltip tên.
    private func formTitle(_ record: CaseRecord) -> some View {
        let form = record.form ?? LandFormRecord()
        return HStack(alignment: .center, spacing: 10) {
            StatusBadge(record: record)
            Text(form.title)
                .font(form.code != nil ? .title3.monospaced() : .title3)
                .lineLimit(1)
                .truncationMode(.middle)
                .textSelection(.enabled)
                .help(formStatus(record, form))
            if form.code != nil, let holder = record.formHolderName {
                Text(holder).font(.title3).foregroundStyle(.secondary).lineLimit(1)
            }
        }
    }

    private func formStatus(_ record: CaseRecord, _ form: LandFormRecord) -> String {
        guard form.isReady else {
            if record.isBlankForm { return "Đơn mới, chưa gõ gì" }
            return "Còn thiếu: \(form.missingParts.joined(separator: ", "))"
        }
        return [record.formHolderName, form.tidyHamlet].compactMap { $0 }.joined(separator: " · ")
    }

    /// Khóa khi app đang nhận, xuất hay cập nhật; vẫn hỏi lại trước khi xóa.
    private func deleteCaseButton(_ record: CaseRecord) -> some View {
        Button(role: .destructive) { confirmDelete = true } label: {
            Label("Xóa hồ sơ", systemImage: "folder.badge.minus")
        }
        .disabled(model.updateInProgress || model.isReceiving || model.isExporting)
        .help("Xóa hồ sơ")
    }

    /// Ô số seri, các nút đi với nó (Đọc lại, Đối chiếu seri, Xác nhận / Lưu tên) và tên người.
    private func serialRow(_ record: CaseRecord) -> some View {
        HStack(alignment: .center, spacing: 10) {
            StatusBadge(record: record)
            // Số seri chỉ chín, mười ký tự: ô vừa chữ, tên người đứng ngay sau như dòng của danh sách.
            TextField("Số seri", text: $serialText)
                .textFieldStyle(.roundedBorder)
                .font(.title3.monospaced())
                .frame(width: 170)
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
            // Chỉ hiện khi có gì để lưu (chờ xác nhận, hay ô vừa sửa): tên đã chốt mà ô chưa đổi thì không để nút mờ cạnh ô.
            if !serialText.isEmpty && !(record.serial?.description == serialText && record.serialStatus.isNamed) {
                Button(record.serialStatus == .suggested ? "Xác nhận" : "Lưu tên") { model.setSerial(serialText, for: record) }
                    .keyboardShortcut(record.serialStatus == .suggested ? .defaultAction : nil)
            }
            HolderNameLabel(record: record)
        }
    }

    private func statusText(_ record: CaseRecord) -> String {
        if record.awaitsCover { return "Chờ GCN" }
        switch record.serialStatus {
        case .pending: return "Đang đọc số seri…"
        case .auto: return "Tự đặt tên"
        case .confirmed: return "Đã xác nhận"
        case .suggested: return "Chưa chắc chắn"
        case .missing:
            // Bìa không có lỗi gì: lời nhắc quét lại sẽ làm người dùng chụp lại vô ích.
            if model.engineFailedCases.contains(record.id) {
                return "Bộ đọc chữ của macOS đang lỗi nên chưa đọc được bìa này. Bấm Đọc lại, hoặc nhập tay."
            }
            return "Không đọc được số seri trên trang 1. Hãy nhập tay, bấm Đọc lại, hoặc quét lại với mặt ngoài GCN trước."
        }
    }

    // MARK: Nút trang

    /// Nút của trang đang xem trong một viên kính nổi dưới khung xem, như thanh công cụ của app Ảnh: chỉ biểu tượng, tên và
    /// phím tắt ở tooltip; nhóm theo việc (sửa trang, làm rõ, sắp xếp, xóa), cuối viên là lật trang. Cột hẹp thì bớt số trang
    /// trước, rồi nút Đưa lên trang 1 (vẫn ở menu Trang), thay vì để viên tràn ra và bị cắt cả hai mép.
    private func pageToolsBar(_ record: CaseRecord) -> some View {
        pageTools(record)
            .labelStyle(.iconOnly)
            .floatingToolbar()
            .frame(maxWidth: .infinity)
    }

    private func tool(_ title: String, _ symbol: String, help: String, run: @escaping () -> Void) -> some View {
        Button(action: run) { Label(title, systemImage: symbol) }.help(help)
    }

    /// Mỗi biểu tượng một việc, không nút kéo xuống; gom theo việc: sửa trang, xem bản gốc, chuyển loại, xóa (trang, GT, cả hồ sơ,
    /// theo phạm vi tăng dần). Lệnh cho cả tài liệu và cách quét lại còn lại nằm ở menu Trang (xem `PageCommandMenu`),
    /// tooltip ghi phím tắt. Nút trên trang chỉ dùng được khi bản đang hiện đúng là các trang đó (`live`), nếu không sẽ tác
    /// động lên trang không thấy; Xóa hồ sơ không đụng trang nào nên hồ sơ rỗng vẫn xóa được.
    private func pageTools(_ record: CaseRecord) -> some View {
        let page = currentPage(record)
        let other = kind == .gcn ? "GT" : record.title(of: .gcn)
        let live = showsPages(of: record)
        return HStack(spacing: 10) {
            ControlGroup {
                tool("Xoay", "rotate.right", help: "Xoay (⌘R)") { rotate(record) }
                tool("Cắt lại", "crop", help: "Cắt lại") { crop(record) }
                    .disabled(page?.canRecrop != true)
                tool("Quét lại trang", "arrow.triangle.2.circlepath.camera", help: "Quét lại trang (⇧⌘R)") { recapture(record) }
                    .disabled(model.updateInProgress)
            }
            .fixedSize()
            .disabled(!live)
            // Ảnh đã tự làm rõ theo loại giấy lúc lưu: không có nút làm rõ tay, chỉ xem bản gốc để so.
            Toggle(isOn: Binding(get: { showsOriginal(page) }, set: { setOriginal($0, page: page) })) { Label("Xem bản gốc", systemImage: "eye") }
                .toggleStyle(.button)
                .help("Xem bản gốc (⇧⌘B)")
                .disabled(!live || page == nil)
            ControlGroup {
                tool("Chuyển sang \(other)", "arrow.left.arrow.right", help: "Chuyển sang \(other) (⇧⌘M)") { moveToOther(record) }
                    .disabled(page == nil)
                // Sắp trang bằng kéo thả ở cột trang (và ⌥⌘← ⌥⌘→, Đưa lên trang 1 ở menu Trang); lật trang ở cột trang và phím
                // mũi tên.
                if kind == .gcn, let page, !page.canRecrop {
                    Toggle(isOn: Binding(get: { page.keepsFullPage == true },
                                         set: { model.setKeepsFullPage($0, record: record, kind: kind, pages: [page]) })) {
                        Label("Giữ khổ trang gốc", systemImage: "rectangle.dashed")
                    }
                    .help("Giữ khổ trang gốc")
                }
            }
            .fixedSize()
            .disabled(!live)
            ControlGroup {
                Button(role: .destructive) { confirmDeletePage = true } label: {
                    Label("Xóa trang", systemImage: "trash")
                }
                .disabled(!live || page == nil)
                .help("Xóa trang")
                if kind == .gt {
                    Button(role: .destructive) { confirmClearGT = true } label: {
                        Label("Bỏ GT", systemImage: "rectangle.badge.xmark")
                    }
                    .disabled(!live)
                    .help("Bỏ GT")
                }
                deleteCaseButton(record)
            }
            .fixedSize()
        }
        .fixedSize()
    }

    // MARK: Cột trang

    private func pageStrip(_ record: CaseRecord, batchID: UUID, beside: Bool) -> some View {
        PageStrip(batchID: batchID, record: record, kind: kind, index: pageIndex,
                  select: { showPage(record, kind: $0, index: $1) },
                  reorder: { reorder(record, kind: $0, page: $1, to: $2) },
                  moveToOther: { source, page in model.move(record, kind: source, pages: [page]) },
                  menu: { section, page in AnyView(stripMenu(record, batchID: batchID, kind: section, page: page)) },
                  info: record.isForm && !beside ? (model.showsFormInfo, { model.showsFormInfo = true }) : nil,
                  signature: record.isForm ? AnyView(FormSignatureSlot(batchID: batchID, record: record)) : nil)
    }

    /// Xem trang `index` của loại `target`. Đổi loại thì khung xem dựng bản mới rồi mới đứng đúng trang (`pageFocus`).
    private func showPage(_ record: CaseRecord, kind target: DocumentKind, index: Int) {
        model.showsFormInfo = false
        if target == kind {
            pageIndex = index
            return
        }
        let pages = record.pages(target)
        if pages.indices.contains(index) { model.pageFocus = .page(caseID: record.id, kind: target, pageID: pages[index].id) }
        model.viewedKind = target
    }

    /// Kéo thả trong cột trang: trang sang chỗ `index` của cùng loại; khung xem đi theo trang vừa dời.
    private func reorder(_ record: CaseRecord, kind section: DocumentKind, page: PageRecord, to index: Int) {
        guard let batch = model.currentBatch, !movingPage, let from = record.pages(section).firstIndex(of: page), from != index
        else { return }
        movingPage = true
        model.pageFocus = .page(caseID: record.id, kind: section, pageID: page.id)
        if section != kind { model.viewedKind = section }
        model.movePage(record, inBatch: batch.id, kind: section, page: page, to: index) { movingPage = false }
    }

    /// Chuột phải một ảnh trong cột trang: lệnh cho đúng trang ấy, không cần mở nó trước.
    @ViewBuilder private func stripMenu(_ record: CaseRecord, batchID: UUID, kind section: DocumentKind, page: PageRecord) -> some View {
        let other = section == .gcn ? "GT" : record.title(of: .gcn)
        let busy = model.updateInProgress || model.isReceiving
        Button("Xoay trang 90°") { model.rotate(record, kind: section, page: page) }
            .disabled(busy)
        Button("Cắt lại…") { cropTarget = CropTarget(batchID: batchID, caseID: record.id, kind: section, page: page) }
            .disabled(!page.canRecrop || busy)
        Button("Quét lại trang từ iPhone") { model.beginRecapture(record, kind: section, page: page) }
            .disabled(busy)
        Divider()
        Button("Chuyển sang \(other)") { model.move(record, kind: section, pages: [page]) }
            .disabled(busy)
        Divider()
        Button("Xóa trang…", role: .destructive) { deletingPage = (section, page) }
            .disabled(busy)
    }

    // MARK: Lệnh trên trang đang xem, dùng chung cho hàng nút và menu Trang

    private func rotate(_ record: CaseRecord) {
        if let page = currentPage(record) { model.rotate(record, kind: kind, page: page) }
    }

    private func crop(_ record: CaseRecord) {
        guard let page = currentPage(record), page.canRecrop, let batch = model.currentBatch else { return }
        cropTarget = CropTarget(batchID: batch.id, caseID: record.id, kind: kind, page: page)
    }

    /// Quét lại trang bằng iPhone (Continuity Camera): ảnh mới thay đúng trang đang xem.
    private func recapture(_ record: CaseRecord) {
        guard let page = currentPage(record), !model.updateInProgress else { return }
        model.beginRecapture(record, kind: kind, page: page)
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
            kind: kind, gcnTitle: record.title(of: .gcn), hasPage: page != nil, canRecrop: page?.canRecrop == true,
            canMoveEarlier: live && !movingPage && page != nil && pageIndex > 0,
            canMoveLater: live && !movingPage && page != nil && pageIndex + 1 < record.pages(kind).count,
            original: showsOriginal(page),
            keepsFullPage: fitChoice ? page?.keepsFullPage == true : nil, hasGT: !record.gtPages.isEmpty,
            rotate: { rotate(record) }, crop: { crop(record) },
            retakeFromPhone: { recapture(record) },
            toggleOriginal: { setOriginal(!showsOriginal(page), page: page) },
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
