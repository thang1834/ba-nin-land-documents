import SmartDocCore
import SwiftUI

/// Khu Đơn, bố cục như tab Files của CamScanner: ba thẻ mở việc ở đầu (chụp căn cước rồi mở đơn mới, đơn trống, nhập đơn
/// PDF), dòng "Tất cả (N)" để lọc theo lô ngày, sắp xếp và chọn nhiều đơn, rồi đơn theo từng lô (mỗi ngày một lô, hôm nay
/// trên cùng). Đầu mục của lô có nút xuất (chia sẻ ZIP) và tải lên Drive. Cài đặt đơn (địa bàn, AI đọc phiếu) nằm ở tab
/// Cài đặt và ở "Khai địa bàn" trong đơn, không lặp ở đây.
struct FormListView: View {
    @ObservedObject private var phone = PhoneModel.shared
    @ObservedObject private var model = FormModel.shared
    @Environment(\.scenePhase) private var scenePhase
    @StateObject private var export = FormLotExport()
    /// Đơn chờ xác nhận xóa: một đơn (vuốt, giữ lâu) hay các đơn đã chọn.
    @State private var deleting: [FormRoute] = []
    /// Lô đang lọc; nil là mọi lô.
    @State private var lotFilter: UUID?
    @AppStorage("formListOrder") private var order: FormOrder = .newest
    @State private var selecting = false
    @State private var selection: Set<FormRoute> = []

    var body: some View {
        NavigationStack(path: $model.path) {
            list
                .tabBarClearance()
                .areaTitle(selecting ? selectionTitle : "Đơn", subtitle: selecting ? nil : todaySummary)
                .toolbar { selectionBar }
                .navigationDestination(for: FormRoute.self) { route in
                    FormEditorView(route: route)
                }
        }
        // Gắn ngoài ngăn điều hướng: xuất xong khi đã mở một đơn thì bảng chia sẻ vẫn hiện.
        .formLotExport(export)
        .onChange(of: scenePhase) { _, phase in
            if phase != .active { Task { await model.flushAll() } }
        }
    }

    // MARK: Danh sách

    private var list: some View {
        let lots = phone.formLots.filter { !$0.cases.isEmpty }
        let filtered = lots.filter { $0.id == lotFilter }
        let shown = filtered.isEmpty ? lots : filtered
        return List {
            Section {
                VStack(spacing: 18) {
                    FormStartCards(creating: model.creating || phone.desk != nil)
                    if !lots.isEmpty { header(lots, shown: shown) }
                }
                .listRowInsets(EdgeInsets(top: 0, leading: 0, bottom: 2, trailing: 0))
                .listRowBackground(Color.clear)
            }
            if lots.isEmpty {
                Image(systemName: "doc.text")
                    .font(.largeTitle)
                    .foregroundStyle(.tertiary)
                    .frame(maxWidth: .infinity)
                    .padding(.vertical, 36)
                    .listRowBackground(Color.clear)
                    .accessibilityLabel("Chưa có đơn")
            }
            ForEach(shown) { lot in
                Section {
                    ForEach(order.sorted(lot.cases)) { record in
                        row(record, in: lot)
                    }
                } header: {
                    HStack(spacing: 14) {
                        Text(lot.name)
                        Spacer()
                        FormLotExportButton(lot: lot, export: export)
                        DriveUploadButton(batch: lot) { export.start(lot.id, goal: .upload) }
                            .buttonStyle(.borderless)
                    }
                }
            }
        }
        .listStyle(.insetGrouped)
        .listSectionSpacing(.compact)
        .onChange(of: lots.map(\.id)) { _, ids in
            // Lô đang lọc vừa hết đơn (xóa đơn cuối): về Tất cả.
            if let lotFilter, !ids.contains(lotFilter) { self.lotFilter = nil }
        }
        // Đổi lô đang lọc thì chỉ giữ đơn còn thấy trong vùng chọn: không xóa nhầm đơn đã khuất.
        .onChange(of: lotFilter) { selection.formIntersection(visibleRoutes) }
        .confirmationDialog(deleting.count > 1 ? "Xóa \(deleting.count) đơn?" : "Xóa đơn này?",
                            isPresented: Binding(get: { !deleting.isEmpty }, set: { if !$0 { deleting = [] } }),
                            titleVisibility: .visible) {
            Button(deleting.count > 1 ? "Xóa \(deleting.count) đơn" : "Xóa đơn", role: .destructive) { delete(deleting) }
        } message: {
            Text(deleting.count > 1 ? "Các đơn, ảnh căn cước và chữ ký sẽ mất hẳn." : "Đơn, ảnh căn cước và chữ ký của đơn sẽ mất hẳn.")
        }
    }

    /// "Tất cả (24) ▾" (chọn lô ngày), rồi nút sắp xếp và nút chọn nhiều ở bên phải.
    private func header(_ lots: [Batch], shown: [Batch]) -> some View {
        let total = lots.reduce(0) { $0 + $1.cases.count }
        let title = shown.count == 1 && lotFilter != nil
            ? "\(shown[0].name) (\(shown[0].cases.count))"
            : "Tất cả (\(total))"
        return HStack(spacing: 18) {
            Menu {
                Picker("Lô", selection: $lotFilter) {
                    Text("Tất cả (\(total))").tag(UUID?.none)
                    ForEach(lots) { lot in
                        Text("\(lot.name) (\(lot.cases.count))").tag(Optional(lot.id))
                    }
                }
            } label: {
                HStack(spacing: 4) {
                    Text(title)
                        .font(.headline)
                        .monospacedDigit()
                        .foregroundStyle(.primary)
                    Image(systemName: "chevron.down")
                        .font(.caption.weight(.bold))
                        .foregroundStyle(.secondary)
                }
            }
            // Chữ thường như tiêu đề danh sách, không tô màu nhấn của nút.
            .tint(.primary)
            .accessibilityLabel("Lọc theo lô, đang xem \(title)")
            Spacer()
            Menu {
                Picker("Sắp xếp", selection: $order) {
                    ForEach(FormOrder.allCases, id: \.self) { order in
                        Label(order.title, systemImage: order.icon).tag(order)
                    }
                }
            } label: {
                Image(systemName: "arrow.up.arrow.down")
            }
            .accessibilityLabel("Sắp xếp")
            Button {
                withAnimation { toggleSelecting() }
            } label: {
                Image(systemName: selecting ? "checkmark.circle.fill" : "checkmark.circle")
            }
            .accessibilityLabel(selecting ? "Thôi chọn" : "Chọn nhiều đơn")
        }
        .font(.body.weight(.medium))
        .buttonStyle(.borderless)
        .padding(.horizontal, 20)
    }

    private func row(_ record: CaseRecord, in lot: Batch) -> some View {
        let route = FormRoute(batchID: lot.id, caseID: record.id)
        return Group {
            if selecting {
                let chosen = selection.contains(route)
                Button { toggle(route) } label: {
                    HStack(spacing: 12) {
                        FormRow(record: record, batchID: lot.id)
                        Image(systemName: chosen ? "checkmark.circle.fill" : "circle")
                            .font(.title3)
                            .foregroundStyle(chosen ? AnyShapeStyle(.tint) : AnyShapeStyle(.tertiary))
                    }
                    .contentShape(Rectangle())
                }
                .buttonStyle(.plain)
                .accessibilityAddTraits(chosen ? .isSelected : [])
            } else {
                NavigationLink(value: route) {
                    FormRow(record: record, batchID: lot.id)
                }
                .swipeActions(edge: .trailing) {
                    // Không dùng vai trò destructive: hàng sẽ trượt mất trước khi người dùng xác nhận.
                    Button { deleting = [route] } label: { Label("Xóa", systemImage: "trash") }
                        .tint(.red)
                }
                .contextMenu {
                    Button { model.duplicate(route) } label: { Label("Nhân bản đơn", systemImage: "plus.square.on.square") }
                        .disabled(!model.canDuplicate(record))
                    Divider()
                    Button(role: .destructive) { deleting = [route] } label: { Label("Xóa đơn", systemImage: "trash") }
                }
            }
        }
    }

    // MARK: Chọn nhiều

    /// Như chọn nhiều ở danh sách lô và màn lô: chọn hết hay bỏ hết bên trái, xóa và Xong bên phải.
    @ToolbarContentBuilder private var selectionBar: some ToolbarContent {
        if selecting {
            let visible = visibleRoutes
            let all = !visible.isEmpty && visible.isSubset(of: selection)
            ToolbarItem(placement: .topBarLeading) {
                Button {
                    selection = all ? [] : visible
                } label: {
                    Label(all ? "Bỏ chọn tất cả" : "Chọn tất cả", systemImage: all ? "checklist.unchecked" : "checklist.checked")
                }
            }
            ToolbarItemGroup(placement: .topBarTrailing) {
                Button(role: .destructive) { deleting = Array(selection) } label: {
                    Label(selection.isEmpty ? "Xóa đơn đã chọn" : "Xóa \(selection.count) đơn", systemImage: "trash")
                }
                .tint(.red)
                .disabled(selection.isEmpty)
                Button { withAnimation { toggleSelecting() } } label: {
                    Label("Xong", systemImage: "checkmark")
                }
            }
        }
    }

    private var selectionTitle: String {
        selection.isEmpty ? "Chọn đơn" : "Đã chọn \(selection.count)"
    }

    /// Đơn đang hiện (theo lô đang lọc), để "Chọn tất cả" không chọn cả đơn bị lọc đi.
    private var visibleRoutes: Set<FormRoute> {
        let lots = phone.formLots.filter { !$0.cases.isEmpty }
        let filtered = lots.filter { $0.id == lotFilter }
        return Set((filtered.isEmpty ? lots : filtered).flatMap { lot in
            lot.cases.map { FormRoute(batchID: lot.id, caseID: $0.id) }
        })
    }

    private func toggleSelecting() {
        selecting.toggle()
        selection = []
    }

    private func toggle(_ route: FormRoute) {
        if selection.remove(route) == nil { selection.insert(route) }
    }

    private func delete(_ routes: [FormRoute]) {
        for route in routes { model.delete(route) }
        selection.subtract(routes)
        if selecting, selection.isEmpty { selecting = false }
    }

    /// "Hôm nay · 3 đơn" dưới tiêu đề; hôm nay chưa có đơn thì không có dòng này.
    private var todaySummary: String? {
        let today = Naming.batchName(for: Date())
        guard let count = phone.formLots.first(where: { $0.name == today })?.cases.count, count > 0 else { return nil }
        return "Hôm nay · \(count) đơn"
    }
}

/// Thứ tự đơn trong mỗi lô.
enum FormOrder: String, CaseIterable {
    case newest, oldest, name

    var title: String {
        switch self {
        case .newest: "Mới nhất trước"
        case .oldest: "Cũ nhất trước"
        case .name: "Theo họ tên"
        }
    }

    var icon: String {
        switch self {
        case .newest: "arrow.down"
        case .oldest: "arrow.up"
        case .name: "textformat"
        }
    }

    func sorted(_ cases: [CaseRecord]) -> [CaseRecord] {
        switch self {
        case .newest: return cases.sorted { $0.createdAt > $1.createdAt }
        case .oldest: return cases.sorted { $0.createdAt < $1.createdAt }
        case .name:
            let vietnamese = Locale(identifier: "vi_VN")
            func name(_ record: CaseRecord) -> String { LandForm.tidy(record.form?.form.fullName ?? "") }
            // Đơn chưa có tên xuống cuối.
            return cases.sorted { a, b in
                let left = name(a), right = name(b)
                if left.isEmpty != right.isEmpty { return right.isEmpty }
                return left.compare(right, options: [.caseInsensitive], range: nil, locale: vietnamese) == .orderedAscending
            }
        }
    }
}

/// Ba thẻ mở việc ở đầu khu Đơn, như hàng Import Files / Import Images / Create Folder của CamScanner.
private struct FormStartCards: View {
    /// Đang tạo đơn hay camera đang mở: hai thẻ tạo đơn chờ.
    let creating: Bool

    @ObservedObject private var imports = PhoneImports.shared

    var body: some View {
        HStack(spacing: 10) {
            card("Chụp căn cước", icon: "person.text.rectangle", color: .blue) { QuickActions.shared.cardForm() }
                .disabled(creating)
            card("Đơn mới", icon: "square.and.pencil", color: .green) { QuickActions.shared.blankForm() }
                .disabled(creating)
            // Đơn có sẵn (PDF) từ Tệp, như bản Mac; đang nhập thì thẻ đếm số file đã xong.
            if let progress = imports.formProgress {
                card("\(progress.done)/\(progress.total)", icon: nil, color: .red, action: nil,
                     label: "Đang nhập đơn, xong \(progress.done) trên \(progress.total) file")
            } else {
                card("Nhập đơn PDF", icon: "doc.badge.arrow.up", color: .red) { QuickActions.shared.pick(.formPDFs) }
            }
        }
    }

    /// `icon` nil: vòng chờ thay biểu tượng; `action` nil: thẻ không bấm được.
    private func card(_ title: String, icon: String?, color: Color, action: (@MainActor () -> Void)?,
                      label: String? = nil) -> some View {
        Button { action?() } label: {
            VStack(spacing: 8) {
                Group {
                    if let icon {
                        Image(systemName: icon)
                            .font(.title2.weight(.semibold))
                            .foregroundStyle(color)
                    } else {
                        ProgressView()
                    }
                }
                .frame(height: 30)
                Text(title)
                    .font(.footnote.weight(.semibold))
                    .monospacedDigit()
                    .foregroundStyle(.primary)
                    .lineLimit(1)
                    .minimumScaleFactor(0.8)
            }
            .frame(maxWidth: .infinity, minHeight: 84)
            .padding(.horizontal, 4)
            .background(Color(.secondarySystemGroupedBackground), in: RoundedRectangle(cornerRadius: 16, style: .continuous))
            .contentShape(RoundedRectangle(cornerRadius: 16, style: .continuous))
        }
        .buttonStyle(PressableStyle())
        .accessibilityLabel(label ?? title)
    }
}

/// Một dòng đơn kiểu CamScanner: ảnh mặt trước căn cước (chưa có thẻ thì hình tờ đơn), họ tên đậm, mã hồ sơ và thôn, rồi
/// ngày giờ tạo và số trang (tờ đơn và các trang căn cước).
struct FormRow: View {
    let record: CaseRecord
    /// Lô của đơn, để vẽ ảnh thẻ; nil thì chỉ có hình tờ đơn.
    var batchID: UUID?

    var body: some View {
        let form = record.form
        let name = LandForm.tidy(form?.form.fullName ?? "")
        let detail = [form?.code ?? "", form?.tidyHamlet ?? ""].filter { !$0.isEmpty }.joined(separator: " · ")
        let pages = max(record.gcnPages.count, 1) + record.gtPages.count
        HStack(spacing: 12) {
            if let batchID {
                DocThumb(batchID: batchID, page: FormModel.shared.cards(of: record)[.front] ?? record.gtPages.first,
                         placeholder: "doc.text")
            }
            VStack(alignment: .leading, spacing: 3) {
                Text(name.isEmpty ? "Đơn chưa có tên" : name)
                    .font(.body.weight(.semibold))
                    .foregroundStyle(name.isEmpty ? .secondary : .primary)
                    .lineLimit(1)
                if !detail.isEmpty {
                    Text(detail)
                        .font(.subheadline.monospacedDigit())
                        .foregroundStyle(.secondary)
                        .lineLimit(1)
                        .truncationMode(.middle)
                }
                DateAndPages(date: record.createdAt, pages: pages, font: .caption)
            }
            Spacer(minLength: 0)
        }
        .padding(.vertical, 2)
    }
}
