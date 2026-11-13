import SmartDocCore
import SwiftUI

/// Khu Đơn, như danh sách lô của khu Quét: nút chụp trên thanh (chụp căn cước rồi mở đơn mới vào lô hôm nay), menu "…" cho
/// đơn trống, nhập đơn PDF, lô mới, chọn lô; dưới là các lô đơn như thư mục (mới nhất trước, lô hôm nay có nhãn).
/// Mở một lô (`FormLotView`) để thấy đơn, làm đơn vào đúng lô đó, xuất, tải lên Drive, chuyển đơn sang lô khác. Lô mới đặt
/// tên ngay; chọn nhiều lô để xóa. Ô tìm tìm đơn trong mọi lô theo họ tên, mã hồ sơ, số căn cước, thôn, số điện thoại.
/// Cài đặt đơn (địa bàn, AI đọc phiếu) nằm ở tab Cài đặt và ở "Khai địa bàn" trong đơn, không lặp ở đây.
struct FormListView: View {
    @ObservedObject private var phone = PhoneModel.shared
    @ObservedObject private var model = FormModel.shared
    @ObservedObject private var drive = PhoneDrive.shared
    @ObservedObject private var sync = PhoneSync.shared
    @ObservedObject private var imports = PhoneImports.shared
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
                .areaTitle("Đơn", subtitle: selecting ? nil : todaySummary)
                .debugTour("formsearch") { if let text = $0 { query = text } }
                .searchable(text: $query, placement: .navigationBarDrawer(displayMode: .always),
                            prompt: "Họ tên, mã hồ sơ, số căn cước")
                .autocorrectionDisabled()
                .tabBarHidden(selecting)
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
            // Đang nhập đơn PDF từ Tệp: đếm số file đã xong, đơn mới hiện trong lô hôm nay.
            if let progress = imports.formProgress {
                Section {
                    ProgressView(value: Double(progress.done), total: Double(max(progress.total, 1))) {
                        Text("Đang nhập đơn \(progress.done)/\(progress.total)")
                            .font(.subheadline)
                            .monospacedDigit()
                    }
                }
            }
            if lots.isEmpty {
                ContentUnavailableView("Chưa có đơn", systemImage: "doc.text",
                                       description: Text("Chạm nút chụp ở góc trên để chụp căn cước và làm đơn đầu tiên."))
                    .listRowBackground(Color.clear)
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
            SelectionToolbar(
                count: selectedLots.count, total: lots.count, noun: "lô",
                toggleAll: { selection = selectedLots.count == lots.count ? [] : Set(lots.map(\.id)) },
                done: endSelecting,
                delete: { deleting = Set(selectedLots.map(\.id)) },
                canDelete: !selectedLots.contains { isBusy($0.id) })
        } else if phone.loaded, !searching {
            ToolbarItem(placement: .topBarTrailing) { moreMenu }
            ToolbarItem(placement: .topBarTrailing) {
                Button { QuickActions.shared.cardForm() } label: {
                    Label("Chụp căn cước, mở đơn mới", systemImage: "person.text.rectangle")
                }
                .prominentToolbarButton()
                .disabled(model.creating || phone.desk != nil)
            }
        }
    }

    /// Đơn trống, nhập đơn PDF (như bản Mac), lô mới, chọn lô để xóa.
    private var moreMenu: some View {
        Menu {
            Button { QuickActions.shared.blankForm() } label: {
                Label("Đơn mới để trống", systemImage: "square.and.pencil")
            }
            .disabled(model.creating || phone.desk != nil)
            Button { QuickActions.shared.pick(.formPDFs) } label: {
                Label("Nhập đơn PDF", systemImage: "doc.badge.arrow.up")
            }
            .disabled(imports.formProgress != nil)
            Button {
                newLotName = model.suggestedLotName()
                naming = true
            } label: {
                Label("Lô mới", systemImage: "folder.badge.plus")
            }
            if !phone.formLots.isEmpty {
                Divider()
                Button { startSelecting() } label: {
                    Label("Chọn lô", systemImage: "checkmark.circle")
                }
            }
        } label: {
            Label("Tùy chọn", systemImage: "ellipsis")
        }
    }

    /// Lô đã chọn còn trong kho, theo thứ tự danh sách.
    private var selectedLots: [Batch] { phone.formLots.filter { selection.contains($0.id) } }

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

/// Một dòng đơn: ảnh mặt trước căn cước (chưa có thẻ thì hình tờ đơn), họ tên đậm, mã hồ sơ và thôn, rồi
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
