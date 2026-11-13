import SmartDocCore
import SwiftUI

/// Mở một lô trong ngăn điều hướng của khu Quét. Kiểu riêng để không đụng `navigationDestination` của màn hình khác.
struct LotRoute: Hashable {
    let batchID: UUID
}

/// Các lô quét theo ngày, mới nhất trước; mở từ "Xem tất cả" ở Trang chủ. Hồ sơ mới vào lô hôm nay bằng nút camera giữa
/// thanh dưới (tạo lô khi chụp trang đầu). Ô tìm tìm hồ sơ trong mọi lô theo seri, tên file hay tên người trên giấy tờ;
/// chọn nhiều lô để xóa một lần.
struct LotListView: View {
    /// Đẩy vào ngăn điều hướng của Trang chủ thay vì có ngăn riêng. Trang chủ đã mở `LotCaseRoute`, giữ `gtReuseHost` và đọc
    /// tên người cho ô tìm, nên màn này không lặp lại.
    var embedded = false

    @EnvironmentObject private var model: PhoneModel
    @State private var deleting: Batch?
    @State private var query = ""
    /// Đang chọn nhiều lô: danh sách ở chế độ sửa, thanh trên đổi sang nút của vùng chọn.
    @State private var selecting = false
    @State private var selection: Set<UUID> = []
    @State private var confirmDeleteSelection = false

    private var searching: Bool { !query.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty }

    var body: some View {
        if embedded {
            page
        } else {
            NavigationStack {
                page
                    // Hồ sơ mở từ màn lô hay từ kết quả tìm.
                    .navigationDestination(for: LotCaseRoute.self) { CaseView(batchID: $0.batchID, caseID: $0.caseID) }
            }
            .gtReuseHost()
            // Tên người trên giấy tờ để tìm theo tên: đọc dần ở nền khi app rảnh.
            .task { PhoneHolderNames.shared.follow(model) }
        }
    }

    private var page: some View {
        content
            .areaTitle(selecting ? selectionTitle : "Lô quét", subtitle: selecting ? nil : todaySummary)
            .navigationDestination(for: LotRoute.self) { LotView(batchID: $0.batchID) }
            .searchable(text: $query, placement: .navigationBarDrawer(displayMode: .always), prompt: "Seri hoặc tên người")
            .autocorrectionDisabled()
            .tabBarClearance()
            .toolbar { toolbar }
            .confirmationDialog(selectionDeleteTitle, isPresented: $confirmDeleteSelection, titleVisibility: .visible) {
                Button(selectedLots.count == 1 ? "Xóa lô" : "Xóa \(selectedLots.count) lô", role: .destructive) {
                    model.deleteLots(Set(selectedLots.map(\.id)))
                    endSelecting()
                }
                Button("Hủy", role: .cancel) {}
            } message: {
                Text(selectedLots.count == 1 ? "Mọi hồ sơ trong lô sẽ mất." : "Mọi hồ sơ trong các lô này sẽ mất.")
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
            let all = selectedLots.count == lots.count
            ToolbarItem(placement: .topBarLeading) {
                Button {
                    selection = all ? [] : Set(lots.map(\.id))
                } label: {
                    Label(all ? "Bỏ chọn tất cả" : "Chọn tất cả", systemImage: all ? "checklist.unchecked" : "checklist.checked")
                }
            }
            ToolbarItemGroup(placement: .topBarTrailing) {
                Button(role: .destructive) { confirmDeleteSelection = true } label: {
                    Label(selectedLots.isEmpty ? "Xóa lô đã chọn" : "Xóa \(selectedLots.count) lô", systemImage: "trash")
                }
                .tint(.red)
                .disabled(selectedLots.isEmpty || busyDeleting)
                Button { endSelecting() } label: {
                    Label("Xong", systemImage: "checkmark")
                }
            }
        } else {
            if model.loaded, !model.scanLots.isEmpty, !searching {
                ToolbarItem(placement: .topBarTrailing) {
                    Button { startSelecting() } label: {
                        Label("Chọn lô", systemImage: "checkmark.circle")
                    }
                }
            }
            // Kiểm tra lô cũ, nhập dữ liệu cũ, dữ liệu đã nhập. Đẩy vào từ Trang chủ thì các việc này nằm ở nút "Kiểm lô cũ"
            // của Trang chủ, và bảng kết quả do gốc app mở (`quickActionPickers`): không gắn thêm nơi mở bảng thứ hai.
            if !embedded {
                ToolbarItem(placement: .topBarTrailing) { ScanImportMenu() }
            }
        }
    }

    /// Lô đã chọn còn trong kho, theo thứ tự danh sách.
    private var selectedLots: [Batch] {
        model.scanLots.filter { selection.contains($0.id) }
    }

    /// Đang xuất hay tải lên một lô đã chọn thì chưa xóa được.
    private var busyDeleting: Bool {
        selectedLots.contains { $0.id == model.exporting?.id || $0.id == PhoneDrive.shared.uploading }
    }

    private var selectionTitle: String {
        selection.isEmpty ? "Chọn lô" : "Đã chọn \(selectedLots.count)"
    }

    private var selectionDeleteTitle: String {
        let lots = selectedLots
        return lots.count == 1 ? "Xóa lô \(lots[0].name)?" : "Xóa \(lots.count) lô?"
    }

    private func startSelecting() {
        selection = []
        withAnimation { selecting = true }
    }

    private func endSelecting() {
        withAnimation {
            selecting = false
            selection = []
        }
    }

    /// "Hôm nay · 3 hồ sơ" dưới tiêu đề; chưa chụp gì hôm nay thì không có dòng này.
    private var todaySummary: String? {
        let today = Naming.batchName(for: Date())
        guard let count = model.scanLots.first(where: { $0.name == today })?.cases.count, count > 0 else { return nil }
        return "Hôm nay · \(count) hồ sơ"
    }

    @ViewBuilder
    private var content: some View {
        if !model.loaded {
            ProgressView()
                .frame(maxWidth: .infinity, maxHeight: .infinity)
        } else if searching {
            SearchResultsView(query: query)
        } else if model.scanLots.isEmpty {
            ContentUnavailableView("Chưa có lô nào", systemImage: "tray")
        } else {
            lotList
        }
    }

    private var lotList: some View {
        let lots = model.scanLots
        // Đúng lô mà nút camera sẽ dùng: lô đầu tiên mang tên hôm nay.
        let todayName = Naming.batchName(for: Date())
        let todayID = lots.first { $0.name == todayName }?.id
        return List(selection: $selection) {
            ForEach(lots) { batch in
                NavigationLink(value: LotRoute(batchID: batch.id)) {
                    LotRow(batch: batch, isToday: batch.id == todayID, review: model.exportCheck(batch).casesToReview.count)
                }
                .swipeActions(edge: .trailing) {
                    // Không dùng vai trò destructive: hàng sẽ trượt mất trước khi người dùng xác nhận.
                    Button { deleting = batch } label: { Label("Xóa", systemImage: "trash") }
                        .tint(.red)
                }
            }
        }
        .listStyle(.insetGrouped)
        .environment(\.editMode, .constant(selecting ? .active : .inactive))
        .confirmationDialog(deleting.map { "Xóa lô \($0.name)?" } ?? "",
                            isPresented: Binding(get: { deleting != nil }, set: { if !$0 { deleting = nil } }),
                            titleVisibility: .visible, presenting: deleting) { batch in
            Button("Xóa lô", role: .destructive) { model.deleteLot(batch.id) }
            Button("Hủy", role: .cancel) {}
        } message: { _ in
            Text("Mọi hồ sơ trong lô sẽ mất.")
        }
    }
}

/// Một dòng lô: tên, số hồ sơ và trang (lô đơn: số đơn), dấu cần xem lại hoặc đã xuất. Dùng chung cho lô quét và lô đơn.
struct LotRow: View {
    let batch: Batch
    let isToday: Bool
    let review: Int

    private var exported: Bool { batch.exportedAt != nil && !batch.changedSinceExport }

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
                Text(batch.isLandForm ? "\(batch.cases.count) đơn" : "\(batch.cases.count) hồ sơ · \(batch.pageCount) trang")
                    .font(.subheadline)
                    .foregroundStyle(.secondary)
            }
            Spacer(minLength: 8)
            if review > 0 {
                Label("\(review)", systemImage: "exclamationmark.circle")
                    .font(.subheadline.weight(.medium))
                    .monospacedDigit()
                    .foregroundStyle(.orange)
                    .accessibilityLabel("\(review) \(batch.isLandForm ? "đơn" : "hồ sơ") cần xem lại")
            } else if exported {
                Image(systemName: "checkmark.circle")
                    .foregroundStyle(.secondary)
                    .accessibilityLabel("Đã xuất")
            }
        }
        .padding(.vertical, 2)
        .accessibilityElement(children: .combine)
    }
}
