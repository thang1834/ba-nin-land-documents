import SmartDocCore
import SwiftUI

/// Khu Đơn, bố cục như tab Files của CamScanner và danh sách lô của khu Quét: ba thẻ mở việc ở đầu (chụp căn cước rồi mở
/// đơn mới, đơn trống, nhập đơn PDF; đều vào lô hôm nay), rồi các lô đơn như thư mục (mới nhất trước, lô hôm nay có nhãn).
/// Mở một lô (`FormLotView`) để thấy đơn, làm đơn vào đúng lô đó, xuất, tải lên Drive, chuyển đơn sang lô khác. Lô mới đặt
/// tên ngay; chọn nhiều lô để xóa. Ô tìm tìm đơn trong mọi lô theo họ tên, mã hồ sơ, số căn cước, thôn, số điện thoại.
/// Cài đặt đơn (địa bàn, AI đọc phiếu) nằm ở tab Cài đặt và ở "Khai địa bàn" trong đơn, không lặp ở đây.
struct FormListView: View {
    @ObservedObject private var phone = PhoneModel.shared
    @ObservedObject private var model = FormModel.shared
    @ObservedObject private var drive = PhoneDrive.shared
    @ObservedObject private var sync = PhoneSync.shared
    @Environment(\.scenePhase) private var scenePhase
    @StateObject private var export = FormLotExport()
    @State private var query = ""
    /// Lô chờ xác nhận xóa: một lô (vuốt, giữ lâu) hay các lô đã chọn.
    @State private var deleting: Set<UUID> = []
    @State private var selecting = false
    @State private var selection: Set<UUID> = []
    @State private var naming = false
    @State private var newLotName = ""
    @State private var renaming: Batch?
    @State private var newName = ""

    private var searching: Bool { !query.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty }

    var body: some View {
        NavigationStack(path: $model.path) {
            content
                .tabBarClearance()
                .areaTitle(selecting ? selectionTitle : "Đơn", subtitle: selecting ? nil : todaySummary)
                .debugTour("formsearch") { if let text = $0 { query = text } }
                .searchable(text: $query, placement: .navigationBarDrawer(displayMode: .always),
                            prompt: "Họ tên, mã hồ sơ, số căn cước")
                .autocorrectionDisabled()
                .toolbar { toolbar }
                .navigationDestination(for: FormNav.self) { nav in
                    switch nav {
                    case .lot(let id): FormLotView(batchID: id, export: export)
                    case .form(let route): FormEditorView(route: route)
                    }
                }
        }
        // Gắn ngoài ngăn điều hướng: xuất xong khi đã mở một lô hay một đơn thì bảng chia sẻ vẫn hiện.
        .formLotExport(export)
        .onChange(of: scenePhase) { _, phase in
            if phase != .active { Task { await model.flushAll() } }
        }
        .onChange(of: searching) { _, now in
            if now, selecting { endSelecting() }
        }
        .onChange(of: phone.formLots.map(\.id)) { _, ids in
            selection.formIntersection(ids)
            if ids.isEmpty { selecting = false }
        }
        .confirmationDialog(deleteTitle, isPresented: Binding(get: { !deleting.isEmpty }, set: { if !$0 { deleting = [] } }),
                            titleVisibility: .visible) {
            Button(deleting.count > 1 ? "Xóa \(deleting.count) lô" : "Xóa lô", role: .destructive) {
                model.deleteLots(deleting)
                endSelecting()
            }
            Button("Hủy", role: .cancel) {}
        } message: {
            Text(deleteMessage)
        }
        .alert("Lô mới", isPresented: $naming) {
            TextField("Tên lô", text: $newLotName)
            Button("Tạo") {
                let name = newLotName
                Task {
                    if let made = await model.createLot(named: name) { model.path = [.lot(made.id)] }
                }
            }
            Button("Hủy", role: .cancel) {}
        }
        .alert("Đổi tên lô", isPresented: Binding(get: { renaming != nil }, set: { if !$0 { renaming = nil } }),
               presenting: renaming) { lot in
            TextField("Tên lô", text: $newName)
            Button("Lưu") {
                let name = newName.trimmingCharacters(in: .whitespacesAndNewlines)
                if !name.isEmpty, name != lot.name { phone.renameLot(lot.id, to: name) }
            }
            .disabled(newName.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty)
            Button("Hủy", role: .cancel) {}
        }
    }

    @ViewBuilder private var content: some View {
        if !phone.loaded {
            ProgressView()
                .frame(maxWidth: .infinity, maxHeight: .infinity)
        } else if searching {
            FormSearchResults(query: query)
        } else {
            lotList
        }
    }

    // MARK: Danh sách lô

    private var lotList: some View {
        let lots = phone.formLots
        let todayID = model.todayLotID
        return List(selection: $selection) {
            if !selecting {
                Section {
                    FormStartCards(creating: model.creating || phone.desk != nil)
                        .listRowInsets(EdgeInsets(top: 0, leading: 0, bottom: 2, trailing: 0))
                        .listRowBackground(Color.clear)
                }
            }
            if lots.isEmpty {
                Image(systemName: "folder")
                    .font(.largeTitle)
                    .foregroundStyle(.tertiary)
                    .frame(maxWidth: .infinity)
                    .padding(.vertical, 36)
                    .listRowBackground(Color.clear)
                    .accessibilityLabel("Chưa có lô đơn")
            } else {
                Section {
                    ForEach(lots) { lot in
                        lotRow(lot, isToday: lot.id == todayID)
                    }
                }
            }
        }
        .listStyle(.insetGrouped)
        .listSectionSpacing(.compact)
        .environment(\.editMode, .constant(selecting ? .active : .inactive))
    }

    private func lotRow(_ lot: Batch, isToday: Bool) -> some View {
        NavigationLink(value: FormNav.lot(lot.id)) {
            LotRow(batch: lot, isToday: isToday, review: phone.exportCheck(lot).casesToReview.count)
        }
        .swipeActions(edge: .trailing) {
            // Không dùng vai trò destructive: hàng sẽ trượt mất trước khi người dùng xác nhận.
            Button { deleting = [lot.id] } label: { Label("Xóa", systemImage: "trash") }
                .tint(.red)
                .disabled(isBusy(lot.id))
        }
        .contextMenu {
            Button { export.start(lot.id) } label: { Label("Xuất và chia sẻ", systemImage: "square.and.arrow.up") }
                .disabled(lot.cases.isEmpty || export.isBusy)
            Button { export.start(lot.id, goal: .upload) } label: { Label("Tải lên Drive", systemImage: "icloud.and.arrow.up") }
                .disabled(lot.cases.isEmpty || export.isBusy || drive.isSigningIn)
            Button {
                newName = lot.name
                renaming = lot
            } label: { Label("Đổi tên lô", systemImage: "pencil") }
            Divider()
            Button(role: .destructive) { deleting = [lot.id] } label: { Label("Xóa lô", systemImage: "trash") }
                .disabled(isBusy(lot.id))
        }
    }

    /// Lô đang xuất hay đang tải lên thì chưa xóa được.
    private func isBusy(_ id: UUID) -> Bool { export.isExporting(id) || drive.uploading == id }

    // MARK: Thanh công cụ, chọn nhiều

    @ToolbarContentBuilder private var toolbar: some ToolbarContent {
        if selecting {
            let lots = phone.formLots
            let all = !lots.isEmpty && selectedLots.count == lots.count
            ToolbarItem(placement: .topBarLeading) {
                Button {
                    selection = all ? [] : Set(lots.map(\.id))
                } label: {
                    Label(all ? "Bỏ chọn tất cả" : "Chọn tất cả", systemImage: all ? "checklist.unchecked" : "checklist.checked")
                }
            }
            ToolbarItemGroup(placement: .topBarTrailing) {
                Button(role: .destructive) { deleting = Set(selectedLots.map(\.id)) } label: {
                    Label(selectedLots.isEmpty ? "Xóa lô đã chọn" : "Xóa \(selectedLots.count) lô", systemImage: "trash")
                }
                .tint(.red)
                .disabled(selectedLots.isEmpty || selectedLots.contains { isBusy($0.id) })
                Button { endSelecting() } label: {
                    Label("Xong", systemImage: "checkmark")
                }
            }
        } else if phone.loaded, !searching {
            ToolbarItemGroup(placement: .topBarTrailing) {
                Button {
                    newLotName = model.suggestedLotName()
                    naming = true
                } label: {
                    Label("Lô mới", systemImage: "folder.badge.plus")
                }
                if !phone.formLots.isEmpty {
                    Button { startSelecting() } label: {
                        Label("Chọn lô", systemImage: "checkmark.circle")
                    }
                }
            }
        }
    }

    /// Lô đã chọn còn trong kho, theo thứ tự danh sách.
    private var selectedLots: [Batch] { phone.formLots.filter { selection.contains($0.id) } }

    private var selectionTitle: String {
        selection.isEmpty ? "Chọn lô" : "Đã chọn \(selectedLots.count)"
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

    private var deleteTitle: String {
        let lots = phone.formLots.filter { deleting.contains($0.id) }
        return lots.count == 1 ? "Xóa lô \(lots[0].name)?" : "Xóa \(lots.count) lô?"
    }

    /// Số đơn sẽ mất; đã ghép với Mac thì nói rõ lô trên Mac cũng bị xóa ở lần đồng bộ sau.
    private var deleteMessage: String {
        let count = phone.formLots.filter { deleting.contains($0.id) }.reduce(0) { $0 + $1.cases.count }
        var text = count == 0 ? "Lô trống." : "\(count) đơn cùng ảnh căn cước và chữ ký sẽ mất hẳn."
        if sync.peer != nil { text += " Lô trên Mac cũng bị xóa khi đồng bộ." }
        return text
    }

    /// "Hôm nay · 3 đơn" dưới tiêu đề; hôm nay chưa có đơn thì không có dòng này.
    private var todaySummary: String? {
        guard let id = model.todayLotID, let count = phone.batch(id)?.cases.count, count > 0 else { return nil }
        return "Hôm nay · \(count) đơn"
    }
}

/// Đơn tìm được trong mọi lô, theo lô (mới nhất trước); quay lại từ đơn là về kết quả tìm.
private struct FormSearchResults: View {
    let query: String
    @ObservedObject private var phone = PhoneModel.shared
    @AppStorage("formListOrder") private var order: FormOrder = .newest

    var body: some View {
        let words = query.split(whereSeparator: \.isWhitespace).map { SearchText.fold(String($0)) }.filter { !$0.isEmpty }
        let hits = phone.formLots.compactMap { lot -> (Batch, [CaseRecord])? in
            let found = lot.cases.filter { record in
                let key = Self.key(record)
                return words.allSatisfy { key.contains($0) }
            }
            return found.isEmpty ? nil : (lot, order.sorted(found))
        }
        if hits.isEmpty {
            ContentUnavailableView.search(text: query)
        } else {
            List {
                ForEach(hits, id: \.0.id) { lot, records in
                    Section(lot.name) {
                        ForEach(records) { record in
                            NavigationLink(value: FormNav.form(FormRoute(batchID: lot.id, caseID: record.id))) {
                                FormRow(record: record, batchID: lot.id)
                            }
                        }
                    }
                }
            }
            .listStyle(.insetGrouped)
        }
    }

    /// Họ tên, mã hồ sơ, số căn cước, thôn và số điện thoại của đơn, đã bỏ dấu để so.
    private static func key(_ record: CaseRecord) -> String {
        guard let form = record.form else { return "" }
        let parts = [form.form.fullName, form.code ?? "", form.form.idNumber, form.tidyHamlet, form.form.phone]
        return SearchText.fold(parts.joined(separator: " "))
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
/// ngày giờ tạo và số trang (tờ đơn và các trang căn cước). Đơn chưa xuất được (thiếu mã, chưa chọn thôn) có dấu cam.
struct FormRow: View {
    let record: CaseRecord
    /// Lô của đơn, để vẽ ảnh thẻ; nil thì chỉ có hình tờ đơn.
    var batchID: UUID?
    var needsReview = false

    var body: some View {
        let form = record.form
        let name = LandForm.tidy(form?.form.fullName ?? "")
        let detail = [form.map(Self.parcelText) ?? "", form?.tidyHamlet ?? ""].filter { !$0.isEmpty }.joined(separator: " · ")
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
                }
                // Đơn chưa xuất được: nói thiếu gì thay cho ngày giờ.
                if needsReview {
                    ReviewNote(text: ReviewReason.form(record), font: .caption)
                } else {
                    DateAndPages(date: record.createdAt, pages: pages, font: .caption)
                }
            }
            Spacer(minLength: 0)
        }
        .padding(.vertical, 2)
        .accessibilityElement(children: .combine)
    }

    /// "Tờ 5 · Thửa 317" thay cho mã CHUACOGIAY_… bị cắt giữa trên màn hẹp: mã xã giống nhau ở mọi đơn, chỉ tờ và thửa là
    /// khác. Đơn nhiều thửa thêm "+2" cho các thửa sau; đơn sau cùng thửa giữ hậu tố " (2)" như mã.
    static func parcelText(_ record: LandFormRecord) -> String {
        let form = record.form
        let parcels = form.template.hasParcelTable ? form.filledParcels : [form.parcel]
        guard let first = parcels.first else { return "" }
        let sheet = LandForm.tidy(first.sheet), number = LandForm.tidy(first.number)
        var parts: [String] = []
        if !sheet.isEmpty { parts.append("Tờ \(sheet)") }
        if !number.isEmpty { parts.append("Thửa \(number)") }
        guard !parts.isEmpty else { return "" }
        var text = parts.joined(separator: " · ")
        if let same = record.sameParcelNumber, same >= 2 { text += " (\(same))" }
        if parcels.count > 1 { text += " +\(parcels.count - 1)" }
        return text
    }
}
