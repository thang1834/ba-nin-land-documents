import SmartDocCore
import SwiftUI

// Dùng lại GT của hồ sơ khác (một người có nhiều GCN), như nút "Dùng GT của…" và cửa sổ "Tìm hồ sơ có GT" của bản Mac.
// Màn hồ sơ có hai chỗ vào: ô cạnh ô "+" của mục GT, và mục trong menu "Tùy chọn hồ sơ". Menu đóng ngay khi bấm nên không
// tự giữ được cửa sổ nào: cửa sổ chọn nguồn và hộp hỏi bỏ GT do màn gốc của khu Quét mở (`gtReuseHost`).

/// Hai việc màn gốc mở hộ: chọn nguồn GT (có tìm), và hỏi trước khi bỏ GT đã dùng lại.
struct GTReuseActions {
    let pick: (GTReuseTarget) -> Void
    let clear: (GTReuseTarget) -> Void
}

extension EnvironmentValues {
    /// Nil ngoài khu Quét: các chỗ vào tự ẩn.
    @Entry var gtReuse: GTReuseActions? = nil
}

extension View {
    /// Gắn ở `NavigationStack` của khu Quét: mọi màn hồ sơ đẩy vào đều mở được cửa sổ chọn GT và hộp hỏi bỏ GT.
    func gtReuseHost() -> some View { modifier(GTReuseHost()) }
}

private struct GTReuseHost: ViewModifier {
    @EnvironmentObject private var model: PhoneModel
    @State private var picking: GTReuseTarget?
    @State private var clearing: GTReuseTarget?

    func body(content: Content) -> some View {
        content
            .environment(\.gtReuse, GTReuseActions(pick: { picking = $0 }, clear: { clearing = $0 }))
            .sheet(item: $picking) { target in
                GTSourcePicker(target: target)
                    .environmentObject(model)
            }
            .confirmationDialog("Bỏ GT đã dùng lại?",
                                isPresented: Binding(get: { clearing != nil }, set: { if !$0 { clearing = nil } }),
                                titleVisibility: .visible, presenting: clearing) { target in
                Button("Bỏ GT", role: .destructive) { model.clearGT(batchID: target.batchID, caseID: target.caseID) }
                Button("Bỏ GT rồi chụp GT riêng") {
                    model.clearGT(batchID: target.batchID, caseID: target.caseID, thenScan: true)
                }
                Button("Hủy", role: .cancel) {}
            } message: { target in
                Text(clearMessage(target))
            }
    }

    private func clearMessage(_ target: GTReuseTarget) -> String {
        let origin = model.record(target.batchID, target.caseID).flatMap(model.gtOriginName(of:))
        return origin.map { "GT của hồ sơ \($0) giữ nguyên." } ?? "GT của hồ sơ gốc giữ nguyên."
    }
}

// MARK: Chỗ vào

/// Nguồn gần nhất để chép ngay (như menu của nút trên bản Mac), rồi mục tìm trong mọi lô.
private struct GTReuseMenuContent: View {
    let target: GTReuseTarget
    let actions: GTReuseActions

    @EnvironmentObject private var model: PhoneModel

    var body: some View {
        Section {
            ForEach(model.gtSources(for: target, limit: 5, names: PhoneHolderNames.shared)) { source in
                Button { model.reuseGT(from: source, to: target) } label: {
                    Text(source.name)
                    Text(source.menuDetail)
                }
            }
        }
        Button { actions.pick(target) } label: {
            Label("Tìm hồ sơ có GT", systemImage: "magnifyingglass")
        }
    }
}

/// Mục trong menu "Tùy chọn hồ sơ": chưa có GT thì dùng GT của hồ sơ khác; GT đang là bản dùng lại thì bỏ nó.
struct GTReuseMenuItems: View {
    let batchID: UUID
    let record: CaseRecord

    @EnvironmentObject private var model: PhoneModel
    @Environment(\.gtReuse) private var actions

    var body: some View {
        if let actions {
            let target = GTReuseTarget(batchID: batchID, caseID: record.id)
            if record.gtCopiedFrom != nil {
                Button(role: .destructive) { actions.clear(target) } label: {
                    Label("Bỏ GT đã dùng lại", systemImage: "rectangle.badge.xmark")
                }
            } else if record.gtPages.isEmpty, model.hasGTSource(for: target) {
                Menu {
                    GTReuseMenuContent(target: target, actions: actions)
                } label: {
                    Label("Dùng GT của hồ sơ khác", systemImage: "doc.on.doc")
                }
            }
        }
    }
}

/// Ô trong lưới GT của màn hồ sơ. Chưa có GT: ô dùng GT của hồ sơ khác, cạnh ô chụp. GT đang là bản dùng lại: ô bỏ GT ấy,
/// thay cho ô chụp thêm vì lõi không trộn ảnh chụp mới vào GT dùng lại.
struct GTReuseTile: View {
    let batchID: UUID
    let record: CaseRecord
    let aspect: CGFloat

    @EnvironmentObject private var model: PhoneModel
    @Environment(\.gtReuse) private var actions

    var body: some View {
        if let actions {
            let target = GTReuseTarget(batchID: batchID, caseID: record.id)
            if record.gtCopiedFrom != nil {
                Button { actions.clear(target) } label: { tile("rectangle.badge.xmark") }
                    .buttonStyle(.plain)
                    .accessibilityLabel("Bỏ GT đã dùng lại")
            } else if record.gtPages.isEmpty, model.hasGTSource(for: target) {
                Menu {
                    GTReuseMenuContent(target: target, actions: actions)
                } label: {
                    tile("doc.on.doc")
                }
                .accessibilityLabel("Dùng GT của hồ sơ khác")
            }
        }
    }

    /// Cùng hình ô "+" của màn hồ sơ: viền nét đứt, một biểu tượng.
    private func tile(_ symbol: String) -> some View {
        Color.clear
            .aspectRatio(aspect, contentMode: .fit)
            .overlay {
                RoundedRectangle(cornerRadius: 8, style: .continuous)
                    .strokeBorder(Color.secondary.opacity(0.5), style: StrokeStyle(lineWidth: 1.5, dash: [5, 4]))
                    .overlay {
                        Image(systemName: symbol)
                            .font(.title2)
                            .foregroundStyle(.tint)
                    }
                    .contentShape(Rectangle())
            }
    }
}

// MARK: Chọn nguồn

/// Tìm hồ sơ có GT trong mọi lô theo seri, tên người hay tên lô; chạm một hồ sơ để xem GT của nó rồi mới chép.
struct GTSourcePicker: View {
    let target: GTReuseTarget

    @EnvironmentObject private var model: PhoneModel
    @ObservedObject private var names = PhoneHolderNames.shared
    @Environment(\.dismiss) private var dismiss
    @State private var query = ""

    var body: some View {
        let recipient = model.record(target.batchID, target.caseID)
        let sources = model.gtSources(for: target, matching: query, names: names)
        NavigationStack {
            List(sources) { source in
                NavigationLink(value: source) { GTSourceRow(source: source) }
            }
            .listStyle(.insetGrouped)
            .overlay {
                if sources.isEmpty {
                    ContentUnavailableView("Không tìm thấy hồ sơ có GT", systemImage: "magnifyingglass")
                }
            }
            .navigationTitle(recipient.map { "Dùng GT cho \($0.displayName)" } ?? "Dùng GT")
            .navigationBarTitleDisplayMode(.inline)
            .searchable(text: $query, placement: .navigationBarDrawer(displayMode: .always), prompt: "Seri, tên người hoặc lô")
            .autocorrectionDisabled()
            .toolbar {
                ToolbarItem(placement: .cancellationAction) {
                    Button { dismiss() } label: { Label("Hủy", systemImage: "xmark") }
                }
            }
            .navigationDestination(for: GTReuseSource.self) { source in
                GTSourcePreview(source: source) {
                    model.reuseGT(from: source, to: target)
                    dismiss()
                }
            }
        }
        // Hồ sơ nhận đã có GT (chụp ở nơi khác, hay vừa chép xong) hay đã bị xóa: không còn gì để chọn.
        .onChange(of: recipient?.gtPages.isEmpty == true, initial: true) { _, canReceive in
            if !canReceive { dismiss() }
        }
    }
}

private struct GTSourceRow: View {
    let source: GTReuseSource

    @ScaledMetric(relativeTo: .body) private var thumbWidth: CGFloat = 52

    var body: some View {
        HStack(spacing: 12) {
            if let page = source.pages.first {
                let width = min(thumbWidth, 78)
                ThumbnailView(batchID: source.batchID, page: page, maxPixel: 200)
                    .frame(width: width, height: width / 1.586)
            }
            VStack(alignment: .leading, spacing: 3) {
                Text(source.name)
                    .font(.body.weight(.medium))
                    .monospacedDigit()
                    .lineLimit(1)
                if !source.names.isEmpty {
                    Text(source.names.joined(separator: ", "))
                        .font(.subheadline)
                        .lineLimit(1)
                }
                Text(source.detail)
                    .font(.subheadline)
                    .foregroundStyle(.secondary)
            }
        }
        .padding(.vertical, 2)
        .accessibilityElement(children: .combine)
    }
}

/// GT của nguồn, đúng các trang đã liệt kê. "Dùng GT" chép rồi đóng cửa sổ.
private struct GTSourcePreview: View {
    let source: GTReuseSource
    let use: () -> Void

    var body: some View {
        ScrollView {
            LazyVStack(spacing: 16) {
                ForEach(source.pages) { page in
                    ThumbnailView(batchID: source.batchID, page: page, maxPixel: 1400)
                        .frame(maxWidth: 560)
                }
            }
            .padding()
        }
        .background(Color(uiColor: .systemGroupedBackground))
        .navigationTitle(source.name)
        .navigationBarTitleDisplayMode(.inline)
        .toolbar {
            ToolbarItem(placement: .confirmationAction) {
                Button("Dùng GT", action: use)
            }
        }
    }
}
