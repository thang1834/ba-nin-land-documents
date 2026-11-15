import SmartDocCore
import SwiftUI

/// Cài đặt của khu Đơn: địa bàn (cấp, tên, tỉnh, mã xã, danh sách thôn) cho dòng Kính gửi, địa danh dòng ký, địa chỉ theo
/// thôn và mã hồ sơ; nhà cung cấp, model và khóa API của "Đọc phiếu bằng AI". Không có NavigationStack riêng: đặt trong
/// ngăn xếp của nơi mở nó. Khu Cài đặt mở riêng từng phần (hai dòng Địa bàn, Đọc phiếu bằng AI); tờ đơn mở cả hai.
struct FormSettingsView: View {
    enum Part {
        case all, localities, ai

        var title: String {
            switch self {
            case .all: "Cài đặt đơn"
            case .localities: "Địa bàn"
            case .ai: "Đọc phiếu bằng AI"
            }
        }
    }

    var part = Part.all

    @ObservedObject private var memory = FormMemory.shared
    @State private var opened: UUID?
    @State private var removing: LandLocality?
    @State private var provider = FormAISettings.provider
    @State private var choice = FormModelChoice.saver
    @State private var custom = ""

    var body: some View {
        Form {
            if part != .ai { localitySection }
            if part != .localities { aiSection }
        }
        .overlay {
            // Màn Địa bàn còn trống: nút thêm có chữ thay vì để trơ một nút "+".
            if part == .localities, memory.localities.isEmpty {
                ContentUnavailableView {
                    Label("Chưa có địa bàn", systemImage: "map")
                } actions: {
                    Button("Thêm địa bàn", action: addLocality)
                        .buttonStyle(.borderedProminent)
                }
            }
        }
        .navigationTitle(part.title)
        .navigationBarTitleDisplayMode(.inline)
        .navigationDestination(item: $opened) { id in FormLocalityEditor(id: id) }
        .confirmationDialog(removing.map { "Bỏ địa bàn \($0.title)?" } ?? "",
                            isPresented: Binding(get: { removing != nil }, set: { if !$0 { removing = nil } }),
                            titleVisibility: .visible, presenting: removing) { locality in
            Button("Bỏ địa bàn", role: .destructive) { memory.remove(locality: locality.id) }
        }
        .onAppear { (choice, custom) = FormAISettings.choice(for: provider) }
        .onChange(of: provider) { _, value in
            FormAISettings.provider = value
            (choice, custom) = FormAISettings.choice(for: value)
        }
        .onChange(of: choice) { _, value in FormAISettings.store(value, custom: custom, for: provider) }
        .onChange(of: custom) { _, value in FormAISettings.store(choice, custom: value, for: provider) }
    }

    private var localitySection: some View {
        Section {
            ForEach(memory.localities) { locality in
                Button { opened = locality.id } label: {
                    HStack {
                        VStack(alignment: .leading, spacing: 2) {
                            // Màu chữ thường dù dòng là nút (`.primary` trong nút thành màu nhấn).
                            Text(locality.title.isEmpty ? "Chưa đặt tên" : locality.title).foregroundStyle(Color.primary)
                            let detail = [LandForm.tidy(locality.province), locality.communeCode,
                                          locality.hamlets.isEmpty ? "" : "\(locality.hamlets.count) \(locality.hamletPrefix.lowercased())"]
                                .filter { !$0.isEmpty }.joined(separator: " · ")
                            if !detail.isEmpty { Text(detail).font(.subheadline).foregroundStyle(Color.secondary) }
                        }
                        Spacer()
                        if LandForm.tidy(locality.communeCode).isEmpty {
                            FormWarningMark(label: "Chưa có mã xã")
                        }
                        if memory.localityID == locality.id {
                            Image(systemName: "checkmark").foregroundStyle(Color.accentColor)
                                .accessibilityLabel("Dùng cho đơn mới")
                        }
                    }
                }
                .swipeActions(edge: .trailing) {
                    // Không dùng vai trò destructive: hàng sẽ trượt mất trước khi người dùng xác nhận.
                    Button { removing = locality } label: { Label("Bỏ", systemImage: "trash") }
                        .tint(.red)
                }
                .swipeActions(edge: .leading) {
                    Button { memory.choose(locality.id) } label: { Label("Dùng cho đơn mới", systemImage: "checkmark") }
                        .tint(.accentColor)
                }
            }
            // Thêm bằng một dòng có chữ cuối danh sách, như "Thêm tài khoản" của iOS, không đặt dấu "+" trên thanh hay tiêu
            // đề. Màn riêng Địa bàn còn trống thì nút nằm ở `ContentUnavailableView`.
            if part == .all || !memory.localities.isEmpty {
                Button(action: addLocality) {
                    Label("Thêm địa bàn", systemImage: "plus.circle.fill")
                }
            }
        } header: {
            // Màn riêng của địa bàn đã có tên trên thanh.
            if part == .all { FormHeader("Địa bàn") }
        }
    }

    /// Địa bàn mới, cùng tỉnh với địa bàn đang dùng (người làm thường ở một tỉnh).
    private func addLocality() {
        let fresh = LandLocality(province: memory.locality?.province ?? "")
        memory.upsert(fresh, choosing: memory.localities.isEmpty)
        opened = fresh.id
    }

    private var aiSection: some View {
        Section {
            Picker("Nhà cung cấp", selection: $provider) {
                ForEach(ParcelSlipProvider.allCases) { Text($0.title).tag($0) }
            }
            .pickerStyle(.segmented)
            .accessibilityLabel("Nhà cung cấp AI")
            Picker("Model", selection: $choice) {
                ForEach(FormModelChoice.allCases, id: \.self) { Text($0.title(provider)).tag($0) }
            }
            if choice == .other {
                TextField("Tên model", text: $custom, prompt: Text(provider.defaultModel))
                    .textInputAutocapitalization(.never)
                    .autocorrectionDisabled()
            }
            FormAIKeyRow(provider: provider)
        } header: {
            if part == .all { FormHeader("Đọc phiếu bằng AI") }
        }
    }
}

/// Ô nhập, đổi, xóa khóa API của một nhà cung cấp (Keychain của máy).
struct FormAIKeyRow: View {
    let provider: ParcelSlipProvider
    @State private var text = ""
    @State private var hasKey = false
    @State private var editing = false
    @State private var problem: String?
    @State private var confirmsClear = false
    @State private var loaded = false
    @FocusState private var focused: Bool

    private var typed: Bool { !text.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty }

    private func refresh() {
        hasKey = !FormAIKeys.key(for: provider).isEmpty
        editing = !hasKey
    }

    private func save() {
        // Ô trống mà bấm Return: thôi đổi, giữ khóa đang có (lưu chuỗi trống là xóa khóa không hỏi).
        guard typed else {
            refresh()
            return
        }
        do {
            try FormAIKeys.save(text, for: provider)
            text = ""
            problem = nil
            refresh()
        } catch {
            problem = error.localizedDescription
        }
    }

    var body: some View {
        Group {
            if editing {
                HStack(spacing: 0) {
                    SecureField("Khóa API của \(provider.title)", text: $text)
                        .textInputAutocapitalization(.never)
                        .autocorrectionDisabled()
                        .focused($focused)
                        .onSubmit(save)
                    // Chưa gõ gì thì không có nút lưu, không để nút mờ.
                    if typed {
                        Button(action: save) { RowIcon(symbol: "checkmark.circle") }
                            .buttonStyle(.borderless)
                            .accessibilityLabel("Lưu khóa")
                    }
                    if let page = URL(string: "https://\(provider.keyPage)") {
                        Link(destination: page) { RowIcon(symbol: "safari") }
                            .buttonStyle(.borderless)
                            .accessibilityLabel("Tạo khóa ở \(provider.keyPage)")
                    }
                }
            } else {
                HStack(spacing: 0) {
                    Label("Khóa API", systemImage: "key.fill")
                    Spacer()
                    // Vào sửa là con trỏ nằm sẵn trong ô, dán khóa mới luôn.
                    Button {
                        editing = true
                        Task { focused = true }
                    } label: { RowIcon(symbol: "pencil") }
                        .buttonStyle(.borderless)
                        .accessibilityLabel("Đổi khóa API")
                    Button(role: .destructive) { confirmsClear = true } label: { RowIcon(symbol: "trash") }
                        .buttonStyle(.borderless)
                        .accessibilityLabel("Xóa khóa API")
                        .confirmationDialog("Xóa khóa API của \(provider.title)?", isPresented: $confirmsClear,
                                            titleVisibility: .visible) {
                            Button("Xóa khóa", role: .destructive) {
                                FormAIKeys.clear(for: provider)
                                refresh()
                            }
                        }
                }
            }
            if let problem { Text(problem).font(.footnote).foregroundStyle(.red) }
        }
        .animation(.default, value: typed)
        // `Group` gắn sửa đổi vào từng dòng con: ô nhập hiện ra cũng chạy `onAppear`, nên chỉ đọc khóa lần đầu (trước đây nút
        // bút chì mở ô nhập rồi `refresh` đóng lại ngay).
        .onAppear {
            guard !loaded else { return }
            loaded = true
            refresh()
        }
        .onChange(of: provider) {
            text = ""
            problem = nil
            refresh()
        }
    }
}

/// Biểu tượng của nút nhỏ trong một dòng: hình cỡ chữ thường, vùng chạm nới ra hết chiều cao dòng (chừng 44 điểm như HIG)
/// mà dòng không cao thêm.
private struct RowIcon: View {
    let symbol: String

    var body: some View {
        Image(systemName: symbol)
            .frame(width: 44, height: 44)
            .contentShape(Rectangle())
            .padding(.vertical, -11)
    }
}

/// Một địa bàn: cấp, tên, tỉnh, mã xã và danh sách thôn. Sửa tới đâu ghi tới đó; đơn đã làm giữ bản chụp địa bàn của nó.
struct FormLocalityEditor: View {
    let id: UUID
    @ObservedObject private var memory = FormMemory.shared
    @State private var draft = LandLocality()
    @State private var rows: [Row] = []
    @State private var loaded = false
    @FocusState private var focusedRow: UUID?

    struct Row: Identifiable, Hashable {
        let id: UUID
        var name: String

        init(id: UUID = UUID(), name: String) {
            self.id = id
            self.name = name
        }
    }

    private static func fold(_ text: String) -> String {
        LandForm.tidy(text).precomposedStringWithCanonicalMapping.lowercased()
    }

    /// Bản ghi vào danh sách: bỏ dấu cách thừa, mã xã chỉ giữ chữ số, bỏ thôn trống và thôn trùng tên.
    private var cleaned: LandLocality {
        var made = draft
        made.id = id
        made.name = LandForm.tidy(made.name)
        made.province = LandForm.tidy(made.province)
        made.communeCode = made.communeCode.filter(\.isNumber)
        var seen = Set<String>()
        made.hamlets = rows.map { LandForm.tidy($0.name) }.filter { !$0.isEmpty && seen.insert(Self.fold($0)).inserted }
        return made
    }

    var body: some View {
        Form {
            Section {
                Picker("Cấp", selection: $draft.level) {
                    ForEach(LandLocality.Level.allCases, id: \.self) { Text($0.rawValue).tag($0) }
                }
                .pickerStyle(.segmented)
                .accessibilityLabel("Cấp")
                FormLabeled(label: "Tên \(draft.level.rawValue.lowercased())") {
                    TextField("Tên", text: $draft.name, prompt: Text("Cẩm Lý"))
                        .textInputAutocapitalization(.words)
                }
                FormLabeled(label: "Tỉnh, thành phố") {
                    TextField("Tỉnh, thành phố", text: $draft.province, prompt: Text("Tỉnh Bắc Ninh"))
                        .textInputAutocapitalization(.words)
                }
                FormLabeled(label: "Mã xã") {
                    HStack {
                        TextField("Mã xã", text: $draft.communeCode, prompt: Text("5 chữ số"))
                            .keyboardType(.numberPad)
                        let digits = draft.communeCode.filter(\.isNumber).count
                        if digits != 5 { FormWarningMark(label: "Mã xã cần đủ 5 chữ số") }
                    }
                }
                Button { memory.choose(id) } label: {
                    HStack {
                        Text("Dùng cho đơn mới")
                        Spacer()
                        if memory.localityID == id { Image(systemName: "checkmark") }
                    }
                }
            }
            Section {
                ForEach($rows) { $row in
                    TextField(draft.hamletPrefix, text: $row.name)
                        .textInputAutocapitalization(.words)
                        .focused($focusedRow, equals: row.id)
                        .submitLabel(.next)
                        .onSubmit { addRow(after: row.id) }
                }
                .onDelete { rows.remove(atOffsets: $0) }
                .onMove { rows.move(fromOffsets: $0, toOffset: $1) }
            } header: {
                HStack(spacing: 16) {
                    FormHeader(draft.hamletPrefix == "Thôn" ? "Thôn" : "Tổ dân phố")
                    Spacer()
                    PasteButton(payloadType: String.self) { texts in
                        Task { @MainActor in paste(texts.joined(separator: "\n")) }
                    }
                    .labelStyle(.iconOnly)
                    .buttonBorderShape(.circle)
                    .controlSize(.small)
                    Button { addRow(after: nil) } label: { Image(systemName: "plus") }
                        .accessibilityLabel("Thêm \(draft.hamletPrefix.lowercased())")
                }
            }
        }
        .textCase(nil)
        .navigationTitle(cleaned.title.isEmpty ? "Địa bàn" : cleaned.title)
        .navigationBarTitleDisplayMode(.inline)
        .toolbar { EditButton() }
        .onAppear(perform: load)
        .onChange(of: draft) { commit() }
        .onChange(of: rows) { commit() }
        .onDisappear(perform: leave)
    }

    private func load() {
        guard !loaded, let found = memory.localities.first(where: { $0.id == id }) else { return }
        draft = found
        rows = found.hamlets.map { Row(name: $0) }
        loaded = true
    }

    private func commit() {
        guard loaded else { return }
        memory.upsert(cleaned, choosing: false)
    }

    /// Rời địa bàn: còn trống hẳn thì bỏ; có mã xã thì điền vào các đơn còn thiếu mã của địa bàn này.
    private func leave() {
        let made = cleaned
        if LandForm.tidy(made.name).isEmpty, made.communeCode.isEmpty, made.hamlets.isEmpty {
            memory.remove(locality: id)
            return
        }
        if made.communeCode.count == 5, let saved = memory.localities.first(where: { $0.id == id }) {
            Task { await FormModel.shared.spread(saved) }
        }
    }

    private func addRow(after id: UUID?) {
        let row = Row(name: "")
        let index = id.flatMap { id in rows.firstIndex { $0.id == id } }.map { $0 + 1 } ?? rows.count
        rows.insert(row, at: index)
        focusedRow = row.id
    }

    /// Chữ đầu bảng hay gặp khi chép cả cột từ Excel.
    private static let headers: Set<String> = ["thôn", "tên thôn", "tổ dân phố", "tên tổ dân phố", "tdp", "thôn/tdp", "stt"]

    /// Dán danh sách thôn: mỗi dòng một thôn; dòng chép từ bảng lấy ô có chữ đầu tiên, bỏ cột số thứ tự; bỏ chữ "Thôn" đứng
    /// đầu, dòng tiêu đề, tên đã có.
    private func paste(_ text: String) {
        let prefix = draft.hamletPrefix.lowercased() + " "
        var seen = Set(rows.map { Self.fold($0.name) })
        var added: [Row] = []
        for line in text.split(whereSeparator: \.isNewline) {
            let cells = line.split(separator: "\t", omittingEmptySubsequences: false).map { LandForm.tidy(String($0)) }
            let numbered = cells.count > 1
            guard var name = cells.first(where: { cell in
                !cell.isEmpty && !(numbered && cell.allSatisfy { $0.isNumber || $0 == "." || $0 == ")" })
            }) else { continue }
            if name.lowercased().hasPrefix(prefix) { name = LandForm.tidy(String(name.dropFirst(prefix.count))) }
            let folded = Self.fold(name)
            guard !name.isEmpty, !Self.headers.contains(folded), seen.insert(folded).inserted else { continue }
            added.append(Row(name: name))
        }
        guard !added.isEmpty else { return }
        rows = rows.filter { !LandForm.tidy($0.name).isEmpty } + added
    }
}
