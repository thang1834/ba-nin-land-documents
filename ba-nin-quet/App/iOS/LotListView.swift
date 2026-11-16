import SmartDocCore
import SwiftUI

/// Mở một lô trong ngăn điều hướng của khu Quét. Kiểu riêng để không đụng `navigationDestination` của màn hình khác.
struct LotRoute: Hashable {
    let batchID: UUID
}

/// Gốc của khu Scan: chỉ các lô quét theo ngày, mới nhất trước, như khu Đơn. Hồ sơ mới vào lô hôm nay bằng nút chụp giữa thanh
/// dưới (tạo lô khi chụp trang đầu). Ô tìm ở đầu màn tìm hồ sơ trong mọi lô theo seri, tên file hay tên người trên giấy tờ.
/// Không có nút trên thanh để ô tìm sát trên cùng: nhập ảnh, nhập tệp ở nút chụp giữ lâu; kiểm lô cũ ở Cài đặt › Lưu trữ;
/// giữ lâu một lô để chọn nhiều lô hay xóa. Chạm lại Scan trên thanh dưới là về màn gốc.
struct LotListView: View {
    @EnvironmentObject private var model: PhoneModel
    @ObservedObject private var actions = QuickActions.shared
    @AppStorage(AppTheme.key) private var theme = AppTheme.christmas
    @State private var path = NavigationPath()
    @State private var deleting: Batch?
    @State private var query = ""
    /// Đang chọn nhiều lô: danh sách ở chế độ sửa, thanh trên đổi sang nút của vùng chọn.
    @State private var selecting = false
    @State private var selection: Set<UUID> = []
    @State private var confirmDeleteSelection = false

    private var searching: Bool { !query.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty }

    var body: some View {
        NavigationStack(path: $path) {
            page
                // Hồ sơ mở từ màn lô hay từ kết quả tìm.
                .navigationDestination(for: LotCaseRoute.self) { CaseView(batchID: $0.batchID, caseID: $0.caseID) }
        }
        // Màn hồ sơ đẩy vào từ đây mở được cửa sổ chọn GT dùng lại và hộp hỏi bỏ GT.
        .gtReuseHost()
        // Tên người trên giấy tờ để tìm theo tên: đọc dần ở nền khi app rảnh.
        .task { PhoneHolderNames.shared.follow(model) }
        #if DEBUG
        .debugTour(model) { step in
            switch step {
            case .lots: break
            case .lot(let route): path.append(route)
            case .open(let route): path.append(route)
            }
        }
        #endif
        .onChange(of: actions.reselected) { _, again in
            if again.tab == .scan { path = NavigationPath() }
        }
    }

    private var page: some View {
        content
            .areaTitle(AppTab.scan.title)
            .debugTour("search") { if let text = $0 { query = text } }
            .tabBarHidden(selecting)
            .navigationDestination(for: LotRoute.self) { LotView(batchID: $0.batchID) }
            .searchable(text: $query, placement: .navigationBarDrawer(displayMode: .always), prompt: "Seri hoặc tên người")
            .autocorrectionDisabled()
            .toolbar { toolbar }
            .confirmationDialog(selectionDeleteTitle, isPresented: $confirmDeleteSelection, titleVisibility: .visible) {
                Button(selectedLots.count == 1 ? "Xóa lô" : "Xóa \(selectedLots.count) lô", role: .destructive) {
                    model.deleteLots(Set(selectedLots.map(\.id)))
                    endSelecting()
                }
                Button("Hủy", role: .cancel) {}
            } message: {
                Text(PhoneSync.scanDeleteMessage(selectedLots.count == 1 ? "Mọi hồ sơ trong lô sẽ mất."
                                                                         : "Mọi hồ sơ trong các lô này sẽ mất.",
                                                 created: selectedLots.map(\.createdAt)))
            }
            .onChange(of: searching) { _, now in
                if now, selecting { endSelecting() }
            }
            .onChange(of: model.scanLots.map(\.id)) { _, ids in
                selection.formIntersection(ids)
                if ids.isEmpty { selecting = false }
            }
    }

    // MARK: Chọn nhiều

    @ToolbarContentBuilder
    private var toolbar: some ToolbarContent {
        if selecting {
            let lots = model.scanLots
            SelectionToolbar(
                count: selectedLots.count, total: lots.count, noun: "lô",
                toggleAll: { selection = selectedLots.count == lots.count ? [] : Set(lots.map(\.id)) },
                done: endSelecting,
                delete: { confirmDeleteSelection = true },
                canDelete: !busyDeleting)
        }
        // Không có nút trên thanh: ô tìm lên sát trên cùng. Nhập ảnh, nhập tệp ở nút chụp giữ lâu; kiểm tra lô cũ, nhập dữ liệu
        // cũ ở Cài đặt › Lưu trữ; chọn nhiều lô ở menu giữ lâu của một lô.
    }

    /// Lô đã chọn còn trong kho, theo thứ tự danh sách.
    private var selectedLots: [Batch] {
        model.scanLots.filter { selection.contains($0.id) }
    }

    /// Đang xuất hay tải lên một lô đã chọn thì chưa xóa được.
    private var busyDeleting: Bool {
        selectedLots.contains { $0.id == model.exporting?.id || $0.id == PhoneDrive.shared.uploading }
    }

    private var selectionDeleteTitle: String {
        let lots = selectedLots
        return lots.count == 1 ? "Xóa lô \(lots[0].name)?" : "Xóa \(lots.count) lô?"
    }

    /// Vào chế độ chọn nhiều, chọn sẵn lô vừa giữ lâu.
    private func startSelecting(_ first: UUID? = nil) {
        selection = first.map { [$0] } ?? []
        withAnimation { selecting = true }
    }

    private func endSelecting() {
        withAnimation {
            selecting = false
            selection = []
        }
    }

    @ViewBuilder
    private var content: some View {
        if !model.loaded {
            ProgressView()
                .frame(maxWidth: .infinity, maxHeight: .infinity)
        } else if searching {
            SearchResultsView(query: query)
        } else if model.scanLots.isEmpty {
            ContentUnavailableView("Chưa có lô nào", systemImage: "doc.viewfinder")
        } else {
            lotList
        }
    }

    private var lotList: some View {
        let lots = model.scanLots
        // Đúng lô mà nút camera sẽ dùng: lô của thôn vừa đọc hôm nay, không thì lô mang tên hôm nay.
        let todayID = model.todayLotID
        return List(selection: $selection) {
            // Đang lấy ảnh từ Ảnh hay đang nhập tệp vào lô hôm nay (menu "…", nút chụp giữ lâu).
            if model.importing > 0 || actions.gathering > 0 {
                ProgressView()
                    .frame(maxWidth: .infinity)
                    .accessibilityLabel("Đang nhập ảnh")
            }
            ForEach(lots) { batch in
                NavigationLink(value: LotRoute(batchID: batch.id)) {
                    LotRow(batch: batch, isToday: batch.id == todayID, review: model.exportCheck(batch).casesToReview.count)
                }
                .swipeActions(edge: .trailing) {
                    // Không dùng vai trò destructive: hàng sẽ trượt mất trước khi người dùng xác nhận.
                    Button { deleting = batch } label: { Label("Xóa", systemImage: "trash") }
                        .tint(.red)
                }
                .contextMenu {
                    Button { startSelecting(batch.id) } label: { Label("Chọn nhiều lô", systemImage: "checkmark.circle") }
                    Divider()
                    Button(role: .destructive) { deleting = batch } label: { Label("Xóa lô", systemImage: "trash") }
                }
            }
        }
        .listStyle(.insetGrouped)
        .syncRefreshable()
        // Chủ đề Giáng sinh, Tết: tuyết hay hoa đào rơi thưa ở đầu màn, nhạt dần xuống dưới, không che chạm.
        .overlay(alignment: .top) {
            if let fall = theme.fall {
                ThemeFall(kind: fall)
                    .frame(height: 300)
                    .mask(LinearGradient(colors: [.black, .black.opacity(0.6), .clear], startPoint: .top, endPoint: .bottom))
                    .ignoresSafeArea(edges: .top)
            }
        }
        .environment(\.editMode, .constant(selecting ? .active : .inactive))
        .confirmationDialog(deleting.map { "Xóa lô \($0.name)?" } ?? "",
                            isPresented: Binding(get: { deleting != nil }, set: { if !$0 { deleting = nil } }),
                            titleVisibility: .visible, presenting: deleting) { batch in
            Button("Xóa lô", role: .destructive) { model.deleteLot(batch.id) }
            Button("Hủy", role: .cancel) {}
        } message: { batch in
            Text(PhoneSync.scanDeleteMessage("Mọi hồ sơ trong lô sẽ mất.", created: [batch.createdAt]))
        }
    }
}

/// Một dòng lô: tên, số hồ sơ và trang (lô đơn: số đơn), số cần xem lại tô cam ngay trong dòng đó (một dấu chấm than với
/// con số trơ không ai hiểu). Không có dấu đã xuất: người dùng chốt bỏ. Dùng chung cho lô quét và lô đơn.
struct LotRow: View {
    let batch: Batch
    let isToday: Bool
    let review: Int

    var body: some View {
        HStack(spacing: 12) {
            VStack(alignment: .leading, spacing: 3) {
                HStack(alignment: .firstTextBaseline, spacing: 8) {
                    Text(batch.name)
                        .font(.headline)
                        .monospacedDigit()
                    if isToday {
                        Text("Hôm nay")
                            .font(.caption.weight(.semibold))
                            .foregroundStyle(.tint)
                    }
                }
                (Text(batch.isLandForm ? "\(batch.cases.count) đơn" : "\(batch.cases.count) hồ sơ · \(batch.pageCount) trang")
                    + Text(review > 0 ? " · \(review) cần xem lại" : "").foregroundStyle(.orange))
                    .font(.subheadline)
                    .foregroundStyle(.secondary)
            }
            Spacer(minLength: 8)
        }
        .padding(.vertical, 2)
        .accessibilityElement(children: .combine)
    }
}
