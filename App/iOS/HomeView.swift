import SmartDocCore
import SwiftUI

/// Màn mở từ Trang chủ. Kiểu riêng để không đụng `navigationDestination` của các màn khác trong cùng ngăn.
enum HomeRoute: Hashable {
    /// Mọi lô quét theo ngày.
    case lots
    case search
}

/// Trang chủ, gốc của khu Quét, theo bố cục CamScanner: ô tìm ở đầu, lưới việc hay làm, rồi các hồ sơ quét gần đây (hồ sơ
/// mới nhất có sẵn nút Chia sẻ, Xuất lô, Xem). "Xem tất cả" mở danh sách lô theo ngày như trước.
struct HomeView: View {
    @EnvironmentObject private var model: PhoneModel
    @ObservedObject private var actions = QuickActions.shared
    @ObservedObject private var drive = PhoneDrive.shared
    @ObservedObject private var imports = PhoneImports.shared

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
            ScrollView {
                VStack(alignment: .leading, spacing: 26) {
                    QuickActionGrid(items: quickItems)
                    recents
                }
                .padding(.horizontal, 16)
                .padding(.top, 10)
                .padding(.bottom, 16)
            }
            .background(Color(.systemGroupedBackground))
            .debugScroll()
            .modifier(HomeSearchBar { path.append(HomeRoute.search) })
            // Tên cho nút quay lại của các màn đẩy vào; Trang chủ không có thanh tiêu đề, ô tìm nằm ở đầu.
            .navigationTitle(AppTab.scan.title)
            .toolbar(.hidden, for: .navigationBar)
            .tabBarClearance()
            .navigationDestination(for: HomeRoute.self) { route in
                switch route {
                case .lots: LotListView(embedded: true)
                case .search: HomeSearchView()
                }
            }
            // Hồ sơ mở từ Gần đây, từ kết quả tìm, hay từ màn lô ("Xem tất cả" không đăng ký lại kiểu này).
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
            case .search: path.append(HomeRoute.search)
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

    // MARK: Việc hay làm

    /// Hàng đầu: chụp và nhập. Hàng sau: in, lô cũ, nhập đơn, bản đồ.
    private var quickItems: [QuickActionItem] {
        [
            QuickActionItem(title: "Quét sổ", icon: "doc.viewfinder", color: .blue, action: actions.scanBook),
            QuickActionItem(title: "Làm đơn", icon: "person.text.rectangle", color: .green, action: actions.cardForm),
            QuickActionItem(title: "Nhập ảnh", icon: "photo.on.rectangle", color: .orange) { actions.pickingPhotos = true },
            QuickActionItem(title: "Nhập tệp", icon: "folder", color: .cyan) { actions.pick(.scanFiles) },
            QuickActionItem(title: "In giấy tờ", icon: "printer", color: .indigo, action: nil, menu: printMenu),
            QuickActionItem(title: "Kiểm lô cũ", icon: "checklist", color: .purple, action: nil, menu: oldDataMenu,
                            busy: imports.opening || imports.libraryProgress != nil),
            QuickActionItem(title: "Nhập đơn PDF", icon: "doc.badge.arrow.up", color: .red, action: { actions.pick(.formPDFs) },
                            busy: imports.formProgress != nil),
            QuickActionItem(title: "Bản đồ", icon: "map", color: .mint) { actions.tab = .map },
        ]
    }

    /// "Kiểm lô cũ": kiểm tra một lô cũ (ZIP hay thư mục), nhập dữ liệu cũ vào thư viện, xem dữ liệu đã nhập; như nút "…" của
    /// danh sách lô (`ScanImportMenu`). Bảng kết quả do gốc app mở (`quickActionPickers`). Đang mở lô hay đang nhập thì chờ.
    private var oldDataMenu: AnyView? {
        guard !imports.opening, imports.libraryProgress == nil else { return nil }
        return AnyView(Group {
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
        })
    }

    /// "In giấy tờ": in hồ sơ quét mới nhất (thường là hồ sơ vừa chụp) hay cả lô của nó, như nút in trong hồ sơ và mục in
    /// cả lô trong màn lô. Chưa có hồ sơ nào thì nút mờ.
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
        VStack(alignment: .leading, spacing: 10) {
            HStack(alignment: .firstTextBaseline) {
                Text("Gần đây")
                    .font(.title3.weight(.bold))
                    .accessibilityAddTraits(.isHeader)
                Spacer()
                NavigationLink(value: HomeRoute.lots) {
                    HStack(spacing: 3) {
                        Text("Xem tất cả")
                        Image(systemName: "chevron.right")
                            .font(.footnote.weight(.semibold))
                    }
                    .font(.subheadline)
                }
                .accessibilityLabel("Xem tất cả lô")
            }
            recentList
        }
    }

    @ViewBuilder private var recentList: some View {
        if !model.loaded {
            ProgressView()
                .frame(maxWidth: .infinity)
                .padding(.vertical, 40)
        } else {
            let items = RecentCase.newest(in: model.scanLots, limit: Self.recentLimit)
            let busy = model.importing > 0 || actions.gathering > 0
            if items.isEmpty && !busy {
                Image(systemName: "tray")
                    .font(.largeTitle)
                    .foregroundStyle(.tertiary)
                    .frame(maxWidth: .infinity)
                    .padding(.vertical, 36)
                    .accessibilityLabel("Chưa có hồ sơ")
            } else {
                let review = toReview(items)
                VStack(spacing: 0) {
                    if busy {
                        ProgressView()
                            .frame(maxWidth: .infinity)
                            .padding(.vertical, 14)
                            .accessibilityLabel("Đang nhập ảnh")
                    }
                    ForEach(Array(items.enumerated()), id: \.element.id) { index, item in
                        if index > 0 || busy { Divider().padding(.leading, 84) }
                        recentRow(item, needsReview: review.contains(item.record.id), newest: index == 0)
                    }
                }
                .background(Color(.secondarySystemGroupedBackground), in: RoundedRectangle(cornerRadius: 16, style: .continuous))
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

    private func recentRow(_ item: RecentCase, needsReview: Bool, newest: Bool) -> some View {
        VStack(spacing: 12) {
            NavigationLink(value: item.route) {
                RecentCaseRow(batchID: item.batch.id, record: item.record,
                              reading: model.readingCases.contains(item.record.id), needsReview: needsReview)
            }
            .buttonStyle(RowPressStyle())
            if newest {
                HStack(spacing: 8) {
                    shareButton(item)
                    exportButton(item.batch)
                    NavigationLink(value: item.route) {
                        WideLabel(title: "Xem", icon: "eye")
                    }
                    .buttonStyle(PressableStyle())
                }
            }
        }
        .padding(.horizontal, 14)
        .padding(.vertical, 10)
        .contextMenu {
            Button { path.append(item.route) } label: { Label("Xem", systemImage: "eye") }
            Button { share(item) } label: { Label("Chia sẻ", systemImage: "square.and.arrow.up") }
                .disabled(sharing != nil || item.record.gcnPages.isEmpty && item.record.gtPages.isEmpty)
            Divider()
            Button(role: .destructive) { deleting = item } label: { Label("Xóa hồ sơ", systemImage: "trash") }
        }
    }

    // MARK: Nút dưới hồ sơ mới nhất

    private func shareButton(_ item: RecentCase) -> some View {
        Button { share(item) } label: {
            WideLabel(title: "Chia sẻ", icon: "square.and.arrow.up", busy: sharing == item.record.id)
        }
        .buttonStyle(PressableStyle())
        .disabled(sharing != nil || item.record.gcnPages.isEmpty && item.record.gtPages.isEmpty)
    }

    private func exportButton(_ batch: Batch) -> some View {
        Button { startExport(batch) } label: {
            WideLabel(title: "Xuất lô", icon: "archivebox", busy: model.exporting?.id == batch.id)
        }
        .buttonStyle(PressableStyle())
        .disabled(batch.cases.isEmpty || model.exporting != nil || drive.uploading != nil)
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

/// Nút rộng dưới hồ sơ mới nhất: biểu tượng và chữ trên nền xám bo góc; đang làm thì vòng quay thay biểu tượng.
private struct WideLabel: View {
    let title: String
    let icon: String
    var busy = false
    @Environment(\.isEnabled) private var enabled

    var body: some View {
        HStack(spacing: 6) {
            if busy {
                ProgressView()
                    .controlSize(.small)
            } else {
                Image(systemName: icon)
            }
            Text(title)
                .lineLimit(1)
                .minimumScaleFactor(0.8)
        }
        .font(.subheadline.weight(.semibold))
        .foregroundStyle(.primary)
        .frame(maxWidth: .infinity, minHeight: 38)
        .background(Color(.tertiarySystemFill), in: RoundedRectangle(cornerRadius: 10, style: .continuous))
        .opacity(enabled || busy ? 1 : 0.45)
        .contentShape(RoundedRectangle(cornerRadius: 10, style: .continuous))
    }
}

/// Dòng chạm được trong thẻ Gần đây: mờ nhẹ khi bấm, như dòng danh sách.
private struct RowPressStyle: ButtonStyle {
    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .opacity(configuration.isPressed ? 0.55 : 1)
    }
}

/// Ô tìm ở đầu Trang chủ, đứng yên khi cuộn. iOS 26+ có hiệu ứng mép cuộn của hệ thống; bản trước nền liền màu trang.
private struct HomeSearchBar: ViewModifier {
    let open: () -> Void

    func body(content: Content) -> some View {
        let field = HomeSearchField(open: open)
            .padding(.horizontal, 16)
            .padding(.top, 6)
            .padding(.bottom, 8)
        if #available(iOS 26.0, *) {
            content.safeAreaBar(edge: .top) { field }
        } else {
            content.safeAreaInset(edge: .top, spacing: 0) {
                field.background(Color(.systemGroupedBackground))
            }
        }
    }
}

private struct HomeSearchField: View {
    let open: () -> Void

    var body: some View {
        Button(action: open) {
            HStack(spacing: 8) {
                Image(systemName: "magnifyingglass")
                    .foregroundStyle(.secondary)
                Text("Tìm seri hoặc tên người")
                    .foregroundStyle(.secondary)
                    .lineLimit(1)
                Spacer(minLength: 0)
            }
            .font(.body)
            .padding(.horizontal, 14)
            .frame(minHeight: 44)
            .background(Color(.secondarySystemGroupedBackground), in: Capsule())
            .contentShape(Capsule())
        }
        .buttonStyle(RowPressStyle())
        .accessibilityLabel("Tìm hồ sơ")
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
