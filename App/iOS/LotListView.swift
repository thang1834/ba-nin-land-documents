import SmartDocCore
import SwiftUI

/// Mở một lô trong ngăn điều hướng của khu Quét. Kiểu riêng để không đụng `navigationDestination` của màn hình khác.
struct LotRoute: Hashable {
    let batchID: UUID
}

/// Khu Quét: các lô quét, mới nhất trước. Nút camera mở hồ sơ mới trong lô hôm nay (tạo lô khi chụp trang đầu).
struct LotListView: View {
    @EnvironmentObject private var model: PhoneModel
    @State private var deleting: Batch?

    var body: some View {
        NavigationStack {
            content
                .areaTitle("Quét", subtitle: todaySummary)
                .navigationDestination(for: LotRoute.self) { LotView(batchID: $0.batchID) }
                .safeAreaInset(edge: .bottom, alignment: .trailing) {
                    if model.loaded {
                        LotCameraButton { model.startScanning() }
                    }
                }
                .tabBarClearance()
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
        } else if model.scanLots.isEmpty {
            ContentUnavailableView("Chưa có lô nào", systemImage: "tray",
                                   description: Text("Bấm nút camera để chụp hồ sơ đầu tiên."))
        } else {
            lotList
        }
    }

    private var lotList: some View {
        let lots = model.scanLots
        // Đúng lô mà nút camera sẽ dùng: lô đầu tiên mang tên hôm nay.
        let todayName = Naming.batchName(for: Date())
        let todayID = lots.first { $0.name == todayName }?.id
        return List {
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

/// Một dòng lô: tên, số hồ sơ và trang, dấu cần xem lại hoặc đã xuất.
private struct LotRow: View {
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
                Text("\(batch.cases.count) hồ sơ · \(batch.pageCount) trang")
                    .font(.subheadline)
                    .foregroundStyle(.secondary)
            }
            Spacer(minLength: 8)
            if review > 0 {
                Label("\(review)", systemImage: "exclamationmark.circle")
                    .font(.subheadline.weight(.medium))
                    .monospacedDigit()
                    .foregroundStyle(.orange)
                    .accessibilityLabel("\(review) hồ sơ cần xem lại")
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
