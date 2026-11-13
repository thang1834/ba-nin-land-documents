import SmartDocCore
import SwiftUI

/// Màn mở từ Trang chủ. Kiểu riêng để không đụng `navigationDestination` của các màn khác trong cùng ngăn.
enum HomeRoute: Hashable {
    /// Mọi lô quét theo ngày.
    case lots
}

/// Trang chủ, gốc của khu Quét: danh sách kiểu iOS. Nút chụp (quét sổ vào lô hôm nay) và nút xuất lô của hồ sơ mới nhất ở
/// thanh trên; trong danh sách là các việc khác (làm đơn, nhập, in, kiểm lô cũ) như dòng của app Cài đặt, rồi các hồ sơ quét
/// gần đây. "Xem tất cả" mở danh sách lô theo ngày. Tìm hồ sơ ở tab Tìm.
struct HomeView: View {
    @EnvironmentObject private var model: PhoneModel
    @ObservedObject private var actions = QuickActions.shared
    @ObservedObject private var drive = PhoneDrive.shared
    @ObservedObject private var imports = PhoneImports.shared
    @ObservedObject private var forms = FormModel.shared
    @ObservedObject private var printer = CasePrinter.shared

    @State private var path = NavigationPath()
    @State private var deleting: RecentCase?
    @State private var blocked: LotBlock?
    @State private var warned: LotWarning?
    @State private var shareURL: URL?
    /// Hồ sơ đang dựng PDF để chia sẻ.
    @State private var sharing: UUID?

    private static let recentLimit = 12

    var body: some View {
        NavigationStack(path: $path) {
            List {
                tasks
                recents
            }
            .listStyle(.insetGrouped)
            .debugScroll()
            .navigationTitle(AppTab.scan.title)
            .toolbar { toolbar }
            .navigationDestination(for: HomeRoute.self) { route in
                switch route {
                case .lots: LotListView(embedded: true)
                }
            }
            // Hồ sơ mở từ Gần đây hay từ màn lô ("Xem tất cả" không đăng ký lại kiểu này).
            .navigationDestination(for: LotCaseRoute.self) { CaseView(batchID: $0.batchID, caseID: $0.caseID) }
        }
        // Màn hồ sơ đẩy vào từ đây mở được cửa sổ chọn GT dùng lại và hộp hỏi bỏ GT.
        .gtReuseHost()
        // Tên người trên giấy tờ để tìm theo tên: đọc dần ở nền khi app rảnh.
        .task { PhoneHolderNames.shared.follow(model) }
        #if DEBUG
        .debugTour(model) { step in
            switch step {
            case .lots: path.append(HomeRoute.lots)
            case .lot(let route): path.append(route)
            case .open(let route): path.append(route)
            }
        }
        #endif
        .shareSheet(url: $shareURL)
        .confirmationDialog(deleting.map { "Xóa hồ sơ \($0.record.displayName)?" } ?? "",
                            isPresented: Binding(get: { deleting != nil }, set: { if !$0 { deleting = nil } }),
                            titleVisibility: .visible, presenting: deleting) { item in
            Button("Xóa hồ sơ", role: .destructive) { model.deleteCase(batchID: item.batch.id, caseID: item.record.id) }
            Button("Hủy", role: .cancel) {}
        } message: { _ in
            Text("Không hoàn tác được.")
        }
        .alert(blocked?.title ?? "", isPresented: Binding(get: { blocked != nil }, set: { if !$0 { blocked = nil } }),
               presenting: blocked) { block in
            if let route = block.route {
                Button("Mở hồ sơ cần xử lý") { path.append(route) }
            }
            Button("Đóng", role: .cancel) {}
        } message: { block in
            Text(block.message)
        }
        .confirmationDialog(warned.map { LotGoal.export.question($0.lotName) } ?? "",
                            isPresented: Binding(get: { warned != nil }, set: { if !$0 { warned = nil } }),
                            titleVisibility: .visible, presenting: warned) { warning in
            Button(LotGoal.export.anyway) { runExport(warning.batchID) }
            Button("Hủy", role: .cancel) {}
        } message: { warning in
            Text(warning.message)
        }
    }

    // MARK: Thanh trên

    /// Xuất lô của hồ sơ mới nhất (thường là lô hôm nay), rồi nút chụp nổi bật: quét sổ vào lô hôm nay.
    @ToolbarContentBuilder private var toolbar: some ToolbarContent {
        if let newest = RecentCase.newest(in: model.scanLots, limit: 1).first {
            ToolbarItem(placement: .topBarTrailing) { exportButton(newest.batch) }
        }
        ToolbarItem(placement: .topBarTrailing) {
            Button { actions.scanBook() } label: {
                Label("Quét sổ", systemImage: "camera")
            }
            .prominentToolbarButton()
            .disabled(model.desk != nil)
        }
    }

    @ViewBuilder private func exportButton(_ batch: Batch) -> some View {
        if model.exporting?.id == batch.id {
            ProgressView()
                .accessibilityLabel("Đang xuất lô \(batch.name)")
        } else {
            Button { startExport(batch) } label: {
                Label("Xuất lô \(batch.name)", systemImage: "square.and.arrow.up")
            }
            .disabled(batch.cases.isEmpty || model.exporting != nil || drive.uploading != nil)
        }
    }

    // MARK: Việc khác

    /// Làm đơn, nhập ảnh hay tệp, in, kiểm lô cũ: mỗi việc một dòng như app Cài đặt. Quét sổ ở nút chụp trên thanh, bản đồ
    /// ở tab Bản đồ.
    private var tasks: some View {
        Section {
            Button(action: actions.cardForm) {
                ActionLabel(title: "Làm đơn", icon: "person.text.rectangle", color: .green)
            }
            .disabled(model.desk != nil || forms.creating)
            Button { actions.pickingPhotos = true } label: {
                ActionLabel(title: "Nhập ảnh", icon: "photo.on.rectangle", color: .orange)
            }
            Button { actions.pick(.scanFiles) } label: {
                ActionLabel(title: "Nhập tệp", icon: "folder", color: .blue)
            }
            Menu {
                if let menu = printMenu { menu }
            } label: {
                ActionLabel(title: "In giấy tờ", icon: "printer", color: .indigo, menu: true)
            }
            .disabled(printMenu == nil)
            Menu {
                oldDataMenu
            } label: {
                ActionLabel(title: "Kiểm lô cũ", icon: "checklist", color: .purple, menu: true,
                            busy: imports.opening || imports.libraryProgress != nil)
            }
            .disabled(imports.opening || imports.libraryProgress != nil)
        }
    }

    /// "Kiểm lô cũ": kiểm tra một lô cũ (ZIP hay thư mục), nhập dữ liệu cũ vào thư viện, xem dữ liệu đã nhập; như nút "…" của
    /// danh sách lô (`ScanImportMenu`). Bảng kết quả do gốc app mở (`quickActionPickers`).
    @ViewBuilder private var oldDataMenu: some View {
        Button { actions.pick(.oldLot) } label: {
            Label("Kiểm tra lô cũ", systemImage: "doc.text.magnifyingglass")
        }
        Button { actions.pick(.oldData) } label: {
            Label("Nhập dữ liệu cũ", systemImage: "tray.and.arrow.down")
        }
        if !imports.libraryLots.isEmpty {
            Divider()
            Button { imports.sheet = .library } label: {
                Label("Dữ liệu đã nhập", systemImage: "archivebox")
            }
        }
    }

    /// "In giấy tờ": in hồ sơ quét mới nhất (thường là hồ sơ vừa chụp) hay cả lô của nó, như nút in trong hồ sơ và mục in
    /// cả lô trong màn lô. Chưa có hồ sơ nào thì dòng mờ.
    private var printMenu: AnyView? {
        guard let newest = RecentCase.newest(in: model.scanLots, limit: 1).first else { return nil }
        let lot = newest.batch
        return AnyView(Group {
            Section(newest.record.displayName) {
                PrintChoices(items: [PrintItem(batchID: lot.id, caseID: newest.record.id)])
            }
            Menu {
                PrintChoices(items: model.printItems(lot: lot.id), title: lot.name)
            } label: {
                Label("Cả lô \(lot.name)", systemImage: "tray.full")
            }
        })
    }

    // MARK: Gần đây

    private var recents: some View {
        Section {
            recentRows
        } header: {
            HStack(alignment: .firstTextBaseline) {
                Text("Gần đây")
                Spacer()
                NavigationLink(value: HomeRoute.lots) {
                    Text("Xem tất cả")
                        .font(.subheadline)
                        .textCase(nil)
                }
                .accessibilityLabel("Xem tất cả lô")
            }
        }
        .headerProminence(.increased)
    }

    @ViewBuilder private var recentRows: some View {
        if !model.loaded {
            ProgressView()
                .frame(maxWidth: .infinity)
                .padding(.vertical, 24)
        } else {
            let items = RecentCase.newest(in: model.scanLots, limit: Self.recentLimit)
            let busy = model.importing > 0 || actions.gathering > 0
            if busy {
                ProgressView()
                    .frame(maxWidth: .infinity)
                    .accessibilityLabel("Đang nhập ảnh")
            }
            if items.isEmpty && !busy {
                ContentUnavailableView("Chưa có hồ sơ", systemImage: "doc.viewfinder",
                                       description: Text("Chạm nút chụp ở góc trên để quét sổ."))
            } else {
                let review = toReview(items)
                ForEach(items) { item in
                    recentRow(item, needsReview: review.contains(item.record.id))
                }
            }
        }
    }

    /// Hồ sơ cần xem lại trong các lô có mặt ở Gần đây.
    private func toReview(_ items: [RecentCase]) -> Set<UUID> {
        var seen: Set<UUID> = []
        var review: Set<UUID> = []
        for item in items where seen.insert(item.batch.id).inserted {
            review.formUnion(model.exportCheck(item.batch).casesToReview)
        }
        return review
    }

    /// Chạm mở hồ sơ; vuốt phải để in, vuốt trái để xóa; giữ lâu để chia sẻ, xuất lô, in, xóa.
    private func recentRow(_ item: RecentCase, needsReview: Bool) -> some View {
        let hasPages = !item.record.gcnPages.isEmpty || !item.record.gtPages.isEmpty
        return NavigationLink(value: item.route) {
            RecentCaseRow(batchID: item.batch.id, record: item.record,
                          reading: model.readingCases.contains(item.record.id), needsReview: needsReview)
        }
        .swipeActions(edge: .trailing) {
            // Không dùng vai trò destructive: hàng sẽ trượt mất trước khi người dùng xác nhận.
            Button { deleting = item } label: { Label("Xóa", systemImage: "trash") }
                .tint(.red)
        }
        .swipeActions(edge: .leading) {
            if hasPages {
                Button { printCase(item) } label: { Label("In", systemImage: "printer") }
                    .tint(.indigo)
            }
        }
        .contextMenu {
            Button { printCase(item) } label: { Label("In hồ sơ", systemImage: "printer") }
                .disabled(!hasPages || printer.isBusy)
            Button { share(item) } label: { Label("Chia sẻ PDF", systemImage: "square.and.arrow.up") }
                .disabled(!hasPages || sharing != nil)
            Button { startExport(item.batch) } label: { Label("Xuất lô \(item.batch.name)", systemImage: "archivebox") }
                .disabled(model.exporting != nil || drive.uploading != nil)
            Divider()
            Button(role: .destructive) { deleting = item } label: { Label("Xóa hồ sơ", systemImage: "trash") }
        }
    }

    private func printCase(_ item: RecentCase) {
        printer.print([PrintItem(batchID: item.batch.id, caseID: item.record.id)], scope: .whole)
    }

    /// Một PDF của hồ sơ (GCN rồi GT) để gửi ngay, không phải xuất cả lô.
    private func share(_ item: RecentCase) {
        guard sharing == nil else { return }
        sharing = item.record.id
        Task {
            defer { sharing = nil }
            do {
                let file = try await CaseShare.pdf(batchID: item.batch.id, record: item.record, model: model)
                SharePresenter.shared.share(file) {
                    try? FileManager.default.removeItem(at: file.deletingLastPathComponent())
                }
            } catch {
                model.show(error)
            }
        }
    }

    // MARK: Xuất lô

    struct LotBlock {
        let title: String
        let message: String
        let route: LotCaseRoute?
    }

    struct LotWarning {
        let batchID: UUID
        let lotName: String
        let message: String
    }

    /// Cùng bước kiểm như nút Xuất trong màn lô: lỗi chặn thì báo kèm hồ sơ cần sửa, cảnh báo thì hỏi lại.
    private func startExport(_ batch: Batch) {
        let check = model.exportCheck(batch)
        guard check.canExport else {
            let caseID = batch.cases.last { check.casesToReview.contains($0.id) }?.id
            blocked = LotBlock(title: LotGoal.export.blockedTitle(batch.name), message: check.blockers.joined(separator: "\n"),
                               route: caseID.map { LotCaseRoute(batchID: batch.id, caseID: $0) })
            return
        }
        if check.warnings.isEmpty {
            runExport(batch.id)
        } else {
            warned = LotWarning(batchID: batch.id, lotName: batch.name, message: check.warnings.joined(separator: "\n"))
        }
    }

    private func runExport(_ batchID: UUID) {
        Task {
            if let zip = await model.export(batchID: batchID) { shareURL = zip }
        }
    }
}

/// Nhãn dòng việc như dòng của tab Cài đặt (`SettingsIcon`): biểu tượng trắng trên ô màu, rồi tên việc. Dòng mở menu có
/// dấu lên xuống ở cuối như ô chọn của iOS; đang chạy thì vòng quay thay biểu tượng.
struct ActionLabel: View {
    let title: String
    let icon: String
    let color: Color
    var menu = false
    var busy = false
    @Environment(\.isEnabled) private var enabled

    var body: some View {
        HStack(spacing: 14) {
            if busy {
                ProgressView()
                    .frame(width: 29, height: 29)
            } else {
                SettingsIcon(symbol: icon, tint: color)
                    .opacity(enabled ? 1 : 0.45)
            }
            // Màu chữ thường như tab Cài đặt, không theo màu nhấn của nút.
            Text(title)
                .foregroundStyle(enabled ? Color.primary : Color.secondary)
            Spacer(minLength: 0)
            if menu {
                Image(systemName: "chevron.up.chevron.down")
                    .font(.footnote.weight(.semibold))
                    .foregroundStyle(Color(.tertiaryLabel))
            }
        }
        .contentShape(Rectangle())
        .accessibilityElement(children: .combine)
    }
}

/// PDF của một hồ sơ quét để chia sẻ: trang GCN rồi GT, dựng như bản xuất, vào thư mục tạm riêng của lượt chia sẻ.
enum CaseShare {
    static func pdf(batchID: UUID, record: CaseRecord, model: PhoneModel) async throws -> URL {
        var sources: [PDFComposer.Source] = []
        for kind in DocumentKind.allCases {
            for page in record.pages(kind) {
                let url = await model.pageURL(batchID: batchID, page: page)
                sources.append(.page(url: url, rotation: page.rotation, enhancement: page.enhancement, fit: page.fitsPaper(in: kind)))
            }
        }
        let folder = FileManager.default.temporaryDirectory
            .appendingPathComponent("Chia sẻ", isDirectory: true)
            .appendingPathComponent(UUID().uuidString, isDirectory: true)
        try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
        let file = folder.appendingPathComponent("\(fileStem(record)).pdf")
        let list = sources
        try await Task.detached(priority: .userInitiated) {
            try PDFComposer.write(list, to: file)
        }.value
        return file
    }

    /// Số seri khi hồ sơ đã có tên, không thì "Hồ sơ <ngày giờ chụp>".
    private static func fileStem(_ record: CaseRecord) -> String {
        if let serial = record.serial, record.serialStatus.isNamed { return serial.description }
        let formatter = DateFormatter()
        formatter.locale = Locale(identifier: "vi_VN")
        formatter.dateFormat = "dd.MM.yy HH'h'mm"
        return "Hồ sơ \(formatter.string(from: record.createdAt))"
    }
}
