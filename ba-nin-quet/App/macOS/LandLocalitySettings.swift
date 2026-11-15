import AppKit
import SmartDocCore
import SwiftUI

// Cài đặt › Địa bàn: chỗ khai địa bàn làm việc của khu Đăng ký đất đai (cấp, tên, tỉnh, mã xã, danh sách thôn), tách khỏi
// cột nhập đơn. Ô Địa bàn của đơn chỉ còn chọn, bánh răng cạnh nó mở thẳng tới đây. Sửa tới đâu ghi tới đó, không có nút
// Lưu; đơn đã làm giữ bản chụp địa bàn của nó như trước.

/// Các mục của trang Cài đặt. Ghi ở `UserDefaults` chuẩn để ô Địa bàn của đơn mở thẳng tới mục Địa bàn, mục menu Đồng bộ
/// với iPhone tới mục Đồng bộ.
enum SettingsTab: String, CaseIterable, Identifiable {
    case general
    case account
    case locality
    case sync
    case advanced

    static let key = "settingsTab"

    var id: Self { self }

    var title: String {
        switch self {
        case .general: "Chung"
        case .account: "Tài khoản"
        case .locality: "Địa bàn"
        case .sync: "Đồng bộ"
        case .advanced: "Nâng cao"
        }
    }

    var symbol: String {
        switch self {
        case .general: "gearshape.fill"
        case .account: "person.crop.circle.fill"
        case .locality: "map.fill"
        case .sync: "iphone"
        case .advanced: "gearshape.2.fill"
        }
    }

    /// Màu ô biểu tượng ở cột mục, như Cài đặt hệ thống.
    var tint: Color {
        switch self {
        case .general, .advanced: .gray
        case .account: .blue
        case .locality: .green
        case .sync: .orange
        }
    }
}

/// Trạng thái của tab Địa bàn: địa bàn đang chọn và các ô của nó đúng như đang gõ. Mỗi lần đổi ghi bản đã làm sạch vào
/// `LandFormMemory`, không đổi địa bàn mà đơn mới đang dùng.
@MainActor
final class LandLocalitySettingsModel: ObservableObject {
    /// Một dòng của bảng thôn.
    struct HamletRow: Identifiable, Hashable {
        let id: UUID
        var name: String
        /// Tên lúc mở địa bàn: các đơn đã làm ghi thôn theo tên này. Rỗng với dòng mới thêm.
        let loadedName: String

        init(id: UUID = UUID(), name: String, loadedName: String = "") {
            self.id = id
            self.name = name
            self.loadedName = loadedName
        }
    }

    /// Chỗ chưa ổn của một dòng thôn, hiện bằng dấu cảnh báo ở dòng đó.
    struct Problem: Equatable {
        /// Đỏ: không xuất được. Cam: dùng được nhưng nên xem lại.
        let blocking: Bool
        let text: String
    }

    /// Chờ bao lâu sau lần gõ cuối mới điền mã xã vào các đơn còn thiếu mã của địa bàn. Test đặt 0.
    static var spreadDelay: Duration = .milliseconds(800)

    let memory: LandFormMemory
    /// Hồ sơ đơn trong kho, để đếm đơn theo địa bàn và thôn. Test thay bằng danh sách riêng.
    private let forms: () -> [LandFormRecord]
    /// Điền mã xã vừa khai vào các đơn còn thiếu mã của địa bàn. Test thay để đếm số lần gọi.
    private let spread: (LandLocality) async -> Void

    @Published private(set) var selectedID: UUID?
    /// Địa bàn mới chưa có gì ngoài tỉnh: chỉ nằm ở đây, chưa vào ô chọn của đơn cho tới khi có tên, mã xã hay thôn.
    @Published private(set) var pending: LandLocality?
    /// Các ô của địa bàn đang chọn, đúng như đang gõ (chưa bỏ dấu cách thừa).
    @Published var draft = LandLocality() {
        didSet { if !loading { commit() } }
    }
    @Published var rows: [HamletRow] = [] {
        didSet { if !loading { commit() } }
    }
    /// Số đơn đã làm theo thôn (khóa: tên gấp hoa thường) của địa bàn đang chọn, đếm lúc mở địa bàn.
    @Published private(set) var counts: [String: Int] = [:]

    private var loading = false
    private var spreadTask: Task<Void, Never>?

    /// Bỏ trống thì dùng `LandFormMemory.shared`, các đơn trong kho của `AppModel.shared` và `LandFormCases.spread`.
    init(memory: LandFormMemory? = nil, forms: (() -> [LandFormRecord])? = nil,
         spread: ((LandLocality) async -> Void)? = nil) {
        self.memory = memory ?? .shared
        self.forms = forms ?? Self.storedForms
        self.spread = spread ?? { await LandFormCases.spread($0, in: AppModel.shared) }
    }

    static func storedForms() -> [LandFormRecord] {
        AppModel.shared.batches.filter(\.isLandForm).flatMap { $0.cases.compactMap(\.form) }
    }

    // MARK: Làm sạch, so tên

    /// Tên gấp để so: bỏ dấu cách thừa, cùng một cách ghi dấu, không phân biệt hoa thường.
    static func fold(_ text: String) -> String {
        LandForm.tidy(text).precomposedStringWithCanonicalMapping.lowercased()
    }

    /// Bản ghi vào danh sách: bỏ dấu cách thừa, mã xã chỉ giữ chữ số, bỏ dòng thôn trống và dòng trùng tên dòng trên.
    static func cleaned(_ draft: LandLocality, rows: [HamletRow]) -> LandLocality {
        var made = draft
        made.name = LandForm.tidy(made.name)
        made.province = LandForm.tidy(made.province)
        made.communeCode = made.communeCode.filter(\.isNumber)
        var seen = Set<String>()
        made.hamlets = rows.map { LandForm.tidy($0.name) }.filter { !$0.isEmpty && seen.insert(fold($0)).inserted }
        return made
    }

    /// Chưa khai gì ngoài tỉnh và cấp.
    static func isBlank(_ locality: LandLocality) -> Bool {
        LandForm.tidy(locality.name).isEmpty && LandForm.tidy(locality.communeCode).isEmpty && locality.hamlets.isEmpty
    }

    // MARK: Danh sách địa bàn

    /// Danh sách bên trái: các địa bàn đã nhớ, thêm địa bàn mới đang khai.
    var listed: [LandLocality] { memory.localities + (pending.map { [$0] } ?? []) }

    /// Bản đã làm sạch của địa bàn đang chọn, như sẽ in lên đơn.
    var preview: LandLocality { Self.cleaned(draft, rows: rows) }

    /// Số đơn trong kho đang dùng địa bàn này.
    func uses(_ id: UUID) -> Int { forms().filter { $0.locality?.id == id }.count }

    /// Tab hiện ra: tới địa bàn ô Địa bàn của đơn vừa xin, không thì địa bàn đang chọn, địa bàn đơn mới dùng, địa bàn đầu
    /// tiên. Chưa có địa bàn nào thì mở sẵn một địa bàn mới để khai.
    func appear() {
        let focus = memory.settingsFocus
        memory.settingsFocus = nil
        let known = Set(listed.map(\.id))
        if let target = [focus, selectedID, memory.localityID].compactMap({ $0 }).first(where: known.contains) ?? listed.first?.id {
            // Mở lại thì đọc lại từ danh sách: lúc tab khuất có thể đã có đơn mới, địa bàn mới nhập từ file.
            load(target)
        } else {
            addLocality()
        }
    }

    /// Tab khuất (đóng Cài đặt, sang tab khác): bỏ địa bàn mới còn trống, điền mã xã vào đơn ngay không chờ.
    func disappear() {
        leaveCurrent()
        if spreadTask != nil, let id = selectedID, let saved = memory.localities.first(where: { $0.id == id }) {
            spreadTask?.cancel()
            spreadTask = nil
            Task { await spread(saved) }
        }
    }

    /// Ô Địa bàn của đơn xin mở tới một địa bàn trong lúc tab đang hiện.
    func focus(_ id: UUID) {
        memory.settingsFocus = nil
        guard listed.contains(where: { $0.id == id }) else { return }
        select(id)
    }

    func select(_ id: UUID?) {
        guard id != selectedID else { return }
        leaveCurrent()
        load(id)
    }

    /// Địa bàn mới, cùng tỉnh với địa bàn đang chọn (người làm thường ở một tỉnh). Chưa vào danh sách của đơn cho tới khi
    /// khai tên, mã xã hay thôn.
    func addLocality() {
        let province = selectedID == nil ? (memory.locality?.province ?? "") : preview.province
        leaveCurrent()
        let fresh = LandLocality(province: province)
        pending = fresh
        load(fresh.id)
    }

    /// Bỏ địa bàn khỏi danh sách. Đơn đã làm giữ bản chụp địa bàn của nó.
    func removeLocality(_ id: UUID) {
        spreadTask?.cancel()
        spreadTask = nil
        if pending?.id == id { pending = nil } else { memory.remove(locality: id) }
        guard selectedID == id else { return }
        selectedID = nil
        load(memory.localityID ?? listed.first?.id)
    }

    /// Địa bàn đơn mới dùng.
    func useForNewForms(_ id: UUID) {
        guard memory.localities.contains(where: { $0.id == id }) else { return }
        memory.choose(id)
    }

    private func load(_ id: UUID?) {
        let found = id.flatMap { id in listed.first { $0.id == id } }
        loading = true
        defer { loading = false }
        selectedID = found?.id
        draft = found ?? LandLocality()
        rows = (found?.hamlets ?? []).map { HamletRow(name: $0, loadedName: $0) }
        var counts: [String: Int] = [:]
        if let id = found?.id {
            for form in forms() where form.locality?.id == id { counts[Self.fold(form.hamlet), default: 0] += 1 }
        }
        self.counts = counts
    }

    /// Rời địa bàn đang chọn: địa bàn mới chưa khai gì thì bỏ; địa bàn đã có bị xóa trắng mà chưa đơn nào dùng cũng bỏ.
    private func leaveCurrent() {
        guard let id = selectedID else { return }
        if pending?.id == id {
            pending = nil
        } else if Self.isBlank(preview), uses(id) == 0 {
            memory.remove(locality: id)
        }
    }

    /// Ghi bản đã làm sạch của địa bàn đang chọn.
    private func commit() {
        guard let id = selectedID else { return }
        var made = preview
        made.id = id
        if pending?.id == id {
            guard !Self.isBlank(made) else {
                pending = made
                return
            }
            pending = nil
        }
        memory.upsert(made, choosing: false)
        // Địa bàn đã biết mã (xã Cẩm Lý, Bắc Ninh): danh sách tự điền mã khi ô còn trống, ô hiện luôn mã đó.
        if draft.communeCode.filter(\.isNumber).isEmpty,
           let stored = memory.localities.first(where: { $0.id == id }), !stored.communeCode.isEmpty {
            loading = true
            draft.communeCode = stored.communeCode
            loading = false
        }
        scheduleSpread(id)
    }

    /// Đơn của địa bàn còn thiếu mã xã nhận mã vừa khai, khi mã đủ 5 chữ số và người dùng ngừng gõ.
    private func scheduleSpread(_ id: UUID) {
        spreadTask?.cancel()
        spreadTask = nil
        guard memory.localities.first(where: { $0.id == id })?.communeCode.count == 5 else { return }
        let delay = Self.spreadDelay
        spreadTask = Task { [weak self] in
            try? await Task.sleep(for: delay)
            guard !Task.isCancelled, let self, let latest = memory.localities.first(where: { $0.id == id }) else { return }
            spreadTask = nil
            await spread(latest)
        }
    }

    // MARK: Bảng thôn

    func binding(_ id: UUID) -> Binding<String> {
        Binding(get: { [weak self] in self?.rows.first { $0.id == id }?.name ?? "" },
                set: { [weak self] value in
                    guard let self, let index = rows.firstIndex(where: { $0.id == id }) else { return }
                    rows[index].name = value
                })
    }

    /// Số đơn đã làm ghi thôn của dòng (theo tên lúc mở, để đổi tên dòng vẫn thấy đơn của tên cũ).
    func formCount(_ row: HamletRow) -> Int {
        counts[Self.fold(row.loadedName.isEmpty ? row.name : row.loadedName)] ?? 0
    }

    func problem(_ row: HamletRow) -> Problem? {
        let name = LandForm.tidy(row.name)
        guard !name.isEmpty else { return nil }
        if let text = LandFormHeader.hamletProblem(name) { return Problem(blocking: true, text: text) }
        let folded = Self.fold(name)
        if let index = rows.firstIndex(where: { $0.id == row.id }),
           rows[..<index].contains(where: { Self.fold($0.name) == folded }) {
            return Problem(blocking: false, text: "Trùng tên với một thôn ở trên: dòng này không được lưu.")
        }
        let count = formCount(row)
        if !row.loadedName.isEmpty, Self.fold(row.loadedName) != folded, count > 0 {
            return Problem(blocking: false, text: "\(count) đơn đã làm vẫn ghi thôn \"\(row.loadedName)\"")
        }
        return nil
    }

    /// Thêm một dòng trống sau dòng chọn cuối cùng (không chọn dòng nào thì ở cuối bảng).
    @discardableResult
    func addHamlet(after selected: Set<UUID> = []) -> UUID {
        let row = HamletRow(name: "")
        let index = rows.lastIndex { selected.contains($0.id) }.map { $0 + 1 } ?? rows.count
        rows.insert(row, at: index)
        return row.id
    }

    func removeHamlets(_ ids: Set<UUID>) {
        rows.removeAll { ids.contains($0.id) }
    }

    func canMove(_ ids: Set<UUID>, by offset: Int) -> Bool {
        let indices = rows.indices.filter { ids.contains(rows[$0].id) }
        guard let first = indices.first, let last = indices.last else { return false }
        return offset < 0 ? first > 0 : last < rows.count - 1
    }

    /// Đưa các dòng chọn lên (offset âm) hay xuống một dòng, giữ thứ tự giữa chúng.
    func moveHamlets(_ ids: Set<UUID>, by offset: Int) {
        guard canMove(ids, by: offset) else { return }
        var list = rows
        let indices = list.indices.filter { ids.contains(list[$0].id) }
        if offset < 0 {
            for index in indices { list.swapAt(index, index - 1) }
        } else {
            for index in indices.reversed() { list.swapAt(index, index + 1) }
        }
        rows = list
    }

    /// Chữ đầu bảng hay gặp khi chép cả cột từ Excel.
    private static let headers: Set<String> = ["thôn", "tên thôn", "tổ dân phố", "tên tổ dân phố", "tdp", "thôn / tdp",
                                               "thôn/tdp", "thôn, tdp", "stt"]

    /// Dán danh sách thôn: mỗi dòng một thôn. Dòng chép từ bảng (cách bằng tab) lấy ô có chữ đầu tiên, bỏ cột số thứ tự;
    /// bỏ chữ "Thôn" (hay "Tổ dân phố") đứng đầu, dòng tiêu đề, tên đã có. Trả về mã các dòng vừa thêm.
    @discardableResult
    func pasteHamlets(_ text: String) -> [UUID] {
        let prefix = draft.hamletPrefix.lowercased() + " "
        var seen = Set(rows.map { Self.fold($0.name) })
        var added: [HamletRow] = []
        for line in text.split(whereSeparator: \.isNewline) {
            let cells = line.split(separator: "\t", omittingEmptySubsequences: false).map { LandForm.tidy(String($0)) }
            let numbered = cells.count > 1
            guard var name = cells.first(where: { cell in
                !cell.isEmpty && !(numbered && cell.allSatisfy { $0.isNumber || $0 == "." || $0 == ")" })
            }) else { continue }
            if name.lowercased().hasPrefix(prefix) { name = LandForm.tidy(String(name.dropFirst(prefix.count))) }
            let folded = Self.fold(name)
            guard !name.isEmpty, !Self.headers.contains(folded), seen.insert(folded).inserted else { continue }
            added.append(HamletRow(name: name))
        }
        guard !added.isEmpty else { return [] }
        // Dòng trống để gõ mà chưa gõ gì thì nhường chỗ cho danh sách dán.
        rows = rows.filter { !LandForm.tidy($0.name).isEmpty } + added
        return added.map(\.id)
    }
}

/// Tab Địa bàn của cửa sổ Cài đặt: danh sách địa bàn bên trái, các ô và bảng thôn của địa bàn đang chọn bên phải.
struct LandLocalitySettings: View {
    @ObservedObject var memory: LandFormMemory
    @StateObject private var model: LandLocalitySettingsModel
    @State private var hamletSelection: Set<UUID> = []
    @State private var removing: LandLocality?
    @FocusState private var focus: Field?

    enum Field: Hashable {
        case name
        case hamlet(UUID)
    }

    /// Bỏ trống `memory` thì dùng `LandFormMemory.shared`; `model` cho test và ảnh chụp.
    @MainActor init(memory: LandFormMemory? = nil, model: LandLocalitySettingsModel? = nil) {
        let memory = memory ?? .shared
        self.memory = memory
        _model = StateObject(wrappedValue: model ?? LandLocalitySettingsModel(memory: memory))
    }

    /// Mở trang Cài đặt › Địa bàn tới địa bàn `id` (nil hay địa bàn không còn trong danh sách: địa bàn đang dùng).
    @MainActor static func open(_ id: UUID?, memory: LandFormMemory) {
        memory.settingsFocus = id
        AppModel.shared.openSettingsPage(.locality)
    }

    var body: some View {
        HStack(spacing: 0) {
            sidebar.frame(width: 220)
            Divider()
            detail.frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topLeading)
        }
        .frame(width: 720, height: 500)
        .onAppear { model.appear() }
        .onDisappear { model.disappear() }
        .onChange(of: memory.settingsFocus) { _, id in if let id { model.focus(id) } }
        .onChange(of: model.selectedID) { _, _ in
            hamletSelection = []
            if model.pending?.id == model.selectedID { DispatchQueue.main.async { focus = .name } }
        }
        .confirmationDialog(removing.map { "Xóa \($0.title.isEmpty ? "địa bàn này" : $0.title)?" } ?? "",
                            isPresented: Binding(get: { removing != nil }, set: { if !$0 { removing = nil } }),
                            presenting: removing) { locality in
            Button("Xóa", role: .destructive) { model.removeLocality(locality.id) }
        }
    }

    // MARK: Danh sách địa bàn

    private var sidebar: some View {
        VStack(spacing: 0) {
            List(selection: Binding(get: { model.selectedID }, set: { model.select($0) })) {
                ForEach(model.listed) { locality in
                    localityRow(locality)
                        .tag(locality.id)
                        .contextMenu {
                            Button("Dùng cho đơn mới") { model.useForNewForms(locality.id) }
                                .disabled(memory.localityID == locality.id || model.pending?.id == locality.id)
                            Button("Xóa địa bàn…", role: .destructive) { removing = locality }
                        }
                }
            }
            .listStyle(.sidebar)
            .onDeleteCommand { removing = model.listed.first { $0.id == model.selectedID } }
            Divider()
            HStack(spacing: 2) {
                Button { model.addLocality() } label: { Image(systemName: "plus").frame(width: 22, height: 18) }
                    .help("Thêm địa bàn")
                Button { removing = model.listed.first { $0.id == model.selectedID } } label: {
                    Image(systemName: "minus").frame(width: 22, height: 18)
                }
                .help("Xóa địa bàn")
                .disabled(model.selectedID == nil)
                Spacer()
            }
            .buttonStyle(.borderless)
            .padding(.horizontal, 6)
            .padding(.vertical, 4)
        }
    }

    private func localityRow(_ locality: LandLocality) -> some View {
        let code = LandForm.tidy(locality.communeCode)
        let details = [LandForm.tidy(locality.province), code.isEmpty ? "chưa có mã xã" : code,
                       locality.hamlets.isEmpty ? "" : "\(locality.hamlets.count) \(locality.hamletPrefix.lowercased())"]
        return HStack(spacing: 6) {
            VStack(alignment: .leading, spacing: 2) {
                Text(locality.title.isEmpty ? "Địa bàn mới" : locality.title).lineLimit(1)
                Text(details.filter { !$0.isEmpty }.joined(separator: " · "))
                    .font(.caption)
                    .foregroundStyle(.secondary)
                    .lineLimit(1)
            }
            Spacer(minLength: 0)
            if memory.localityID == locality.id, model.pending?.id != locality.id {
                Image(systemName: "checkmark")
                    .font(.caption.weight(.semibold))
                    .foregroundStyle(.secondary)
                    .help("Đơn mới dùng địa bàn này")
            }
        }
        .padding(.vertical, 2)
    }

    // MARK: Chi tiết địa bàn

    @ViewBuilder private var detail: some View {
        if model.selectedID == nil {
            ContentUnavailableView {
                Label("Chưa có địa bàn", systemImage: "map")
            } actions: {
                Button("Thêm địa bàn") { model.addLocality() }
            }
        } else {
            VStack(alignment: .leading, spacing: 10) {
                fields
                hamletTable
                hamletBar
            }
            .padding(16)
        }
    }

    private func label(_ text: String) -> some View {
        Text(text).foregroundStyle(.secondary).gridColumnAlignment(.trailing)
    }

    private var fields: some View {
        let preview = model.preview
        let code = preview.communeCode
        return VStack(alignment: .leading, spacing: 8) {
            Grid(alignment: .leading, horizontalSpacing: 8, verticalSpacing: 8) {
                GridRow {
                    label("Cấp")
                    Picker("Cấp", selection: $model.draft.level) {
                        ForEach(LandLocality.Level.allCases, id: \.self) { Text($0.rawValue).tag($0) }
                    }
                    .pickerStyle(.segmented)
                    .labelsHidden()
                    .fixedSize()
                }
                GridRow {
                    label("Tên")
                    TextField("Tên", text: $model.draft.name, prompt: Text("Cẩm Lý"))
                        .labelsHidden()
                        .focused($focus, equals: .name)
                }
                GridRow {
                    label("Tỉnh, thành phố")
                    TextField("Tỉnh, thành phố", text: $model.draft.province, prompt: Text("Tỉnh Bắc Ninh")).labelsHidden()
                }
                GridRow {
                    label("Mã xã")
                    HStack(spacing: 6) {
                        TextField("Mã xã", text: Binding(get: { model.draft.communeCode },
                                                         set: { model.draft.communeCode = $0.filter(\.isNumber) }),
                                  prompt: Text("5 chữ số"))
                            .labelsHidden()
                            .frame(width: 90)
                            .help("Mã đơn vị hành chính cấp xã")
                        if code.isEmpty {
                            Image(systemName: "exclamationmark.triangle.fill").foregroundStyle(.orange)
                                .help("Chưa có mã xã")
                        } else if code.count != 5 {
                            Image(systemName: "exclamationmark.triangle.fill").foregroundStyle(.orange)
                                .help("Mã xã có 5 chữ số, đang có \(code.count).")
                        }
                    }
                }
            }
            .textFieldStyle(.roundedBorder)
            if !preview.recipient.isEmpty {
                Text("Kính gửi: \(preview.recipient)").font(.caption).foregroundStyle(.secondary)
            }
        }
    }

    private var hamletTable: some View {
        Table(model.rows, selection: $hamletSelection) {
            TableColumn(model.draft.hamletPrefix) { row in
                HStack(spacing: 4) {
                    TextField(model.draft.hamletPrefix, text: model.binding(row.id), prompt: Text("Tên"))
                        .textFieldStyle(.plain)
                        .labelsHidden()
                        .focused($focus, equals: .hamlet(row.id))
                        .onSubmit { nextHamlet(after: row.id) }
                    if let problem = model.problem(row) {
                        Image(systemName: "exclamationmark.triangle.fill")
                            .foregroundStyle(problem.blocking ? .red : .orange)
                            .help(problem.text)
                    }
                }
            }
            TableColumn("Đơn") { row in
                let count = model.formCount(row)
                Text(count == 0 ? "" : "\(count)")
                    .monospacedDigit()
                    .foregroundStyle(.secondary)
                    .frame(maxWidth: .infinity, alignment: .trailing)
                    .help("\(count) đơn đã làm ghi \(model.draft.hamletPrefix.lowercased()) này")
            }
            .width(44)
        }
        .tableStyle(.bordered(alternatesRowBackgrounds: true))
        .onDeleteCommand { removeSelectedHamlets() }
    }

    private var hamletBar: some View {
        HStack(spacing: 2) {
            Button { addHamlet() } label: { Image(systemName: "plus").frame(width: 22, height: 18) }
                .help("Thêm \(model.draft.hamletPrefix.lowercased())")
            Button { removeSelectedHamlets() } label: { Image(systemName: "minus").frame(width: 22, height: 18) }
                .help("Bỏ dòng đang chọn")
                .disabled(hamletSelection.isEmpty)
            Divider().frame(height: 14).padding(.horizontal, 4)
            Button { model.moveHamlets(hamletSelection, by: -1) } label: { Image(systemName: "arrow.up").frame(width: 22, height: 18) }
                .help("Lên trên")
                .disabled(!model.canMove(hamletSelection, by: -1))
            Button { model.moveHamlets(hamletSelection, by: 1) } label: { Image(systemName: "arrow.down").frame(width: 22, height: 18) }
                .help("Xuống dưới")
                .disabled(!model.canMove(hamletSelection, by: 1))
            Divider().frame(height: 14).padding(.horizontal, 4)
            Button { pasteHamlets() } label: { Image(systemName: "doc.on.clipboard").frame(width: 22, height: 18) }
                .help("Dán danh sách thôn")
            Spacer()
        }
        .buttonStyle(.borderless)
    }

    private func addHamlet() {
        let id = model.addHamlet(after: hamletSelection)
        hamletSelection = [id]
        DispatchQueue.main.async { focus = .hamlet(id) }
    }

    /// Enter ở một dòng thôn: xuống dòng dưới; dòng cuối đã có tên thì thêm dòng mới, gõ liền cả danh sách không cần chuột.
    private func nextHamlet(after id: UUID) {
        guard let index = model.rows.firstIndex(where: { $0.id == id }) else { return }
        if model.rows.indices.contains(index + 1) {
            let next = model.rows[index + 1].id
            hamletSelection = [next]
            DispatchQueue.main.async { focus = .hamlet(next) }
        } else if !LandForm.tidy(model.rows[index].name).isEmpty {
            hamletSelection = [id]
            addHamlet()
        }
    }

    private func removeSelectedHamlets() {
        model.removeHamlets(hamletSelection)
        hamletSelection = []
    }

    private func pasteHamlets() {
        guard let text = NSPasteboard.general.string(forType: .string) else { return NSSound.beep() }
        let added = model.pasteHamlets(text)
        if added.isEmpty { return NSSound.beep() }
        hamletSelection = Set(added)
    }
}
