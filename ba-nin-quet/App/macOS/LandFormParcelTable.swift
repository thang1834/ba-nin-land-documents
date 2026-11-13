import SmartDocCore
import SwiftUI

// Bảng nhiều thửa nhập bằng bàn phím: mỗi thửa một dòng (Tờ, Thửa, Diện tích), Tab sang ô kế, Enter xuống dòng kế; địa
// chỉ, loại đất, thời hạn, nguồn gốc gõ một lần ở dòng mẫu. Xứ đồng trên phiếu không vào đơn: địa chỉ thửa là địa chỉ chung.
// Đơn nhiều thửa thường 7–18 thửa: đây là chỗ gõ nhiều nhất. Kéo đầu cột để đổi chỗ Tờ, Thửa, Diện tích cho hợp thứ tự
// trên phiếu đang chép; Tab, Enter đi theo thứ tự đó, đơn in vẫn theo mẫu.

struct LandFormParcelTable: View {
    @ObservedObject var draft: LandFormDraft
    /// Địa chỉ theo thôn của địa bàn, để chọn nhanh.
    let addressChoices: [String]
    /// Thứ tự cột Tờ, Thửa, Diện tích người dùng đã kéo: nhớ cho mọi đơn.
    @ObservedObject private var memory: LandFormMemory
    @FocusState private var focus: ParcelCell?
    @State private var expanded: Set<UUID>
    /// Dòng đang có chuột: hiện nút của dòng đó.
    @State private var hovered: UUID?
    /// Cột đang được kéo ở đầu bảng: tô cả cột để thấy nó đi tới đâu.
    @State private var dragging: ParcelCell.Column?
    @State private var headerWidth: CGFloat = 0
    @Environment(\.undoManager) private var undoManager

    /// `expanded`: các dòng mở sẵn phần sửa riêng.
    init(draft: LandFormDraft, addressChoices: [String], expanded: Set<UUID> = []) {
        self.draft = draft
        self.addressChoices = addressChoices
        _memory = ObservedObject(wrappedValue: draft.memory)
        _expanded = State(initialValue: expanded)
    }

    private enum Width {
        static let index: CGFloat = 30
        static let tools: CGFloat = 50
    }

    private static let rule = Color(nsColor: .separatorColor)
    private static let headerSpace = "parcelHeader"

    private var columns: [ParcelCell.Column] { memory.parcelColumns }

    private var codes: [LandUseCode] { LandUseCatalog.codes(for: draft.record.form.template) }

    private func common(_ field: WritableKeyPath<LandParcel, String>) -> Binding<String> {
        Binding(get: { draft.defaults[keyPath: field] }, set: { draft.setDefault(field, to: $0) })
    }

    private func own(_ row: LandParcel, _ field: WritableKeyPath<LandParcel, String>) -> Binding<String> {
        Binding(get: { row[keyPath: field] }, set: { draft.setField(row.id, field, to: $0) })
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            defaultsBox
            grid
            if let undo = draft.parcelUndo { undoLine(undo) }
        }
        // ⌘Z (Sửa › Hoàn tác) của cửa sổ hoàn tác được việc bỏ thửa, dán thửa.
        .onAppear { draft.undoManager = undoManager }
        .onChange(of: focus) { old, new in
            // Rời ô diện tích thì viết lại kiểu Việt Nam ("670.1" → "670,1"); rời một dòng là xong dòng đó.
            if let old, old.column == .area, old != new { draft.tidyArea(old.row) }
            if let old, old.row != new?.row { draft.commitRow(old.row) }
        }
    }

    /// "Đã bỏ thửa 226 tờ 73 · Hoàn tác" ngay dưới bảng, tự ẩn sau vài giây.
    private func undoLine(_ undo: LandFormDraft.ParcelUndo) -> some View {
        HStack(spacing: 8) {
            Text(undo.title).foregroundStyle(.secondary)
            Button("Hoàn tác") { draft.undoParcelChange() }
                .buttonStyle(.link)
                .help("Trả lại như trước. ⌘Z cũng được.")
        }
        .font(.callout)
        .frame(maxWidth: .infinity, alignment: .trailing)
        .task(id: undo.id) {
            try? await Task.sleep(for: .seconds(15))
            draft.dismissParcelUndo(undo)
        }
    }

    // MARK: Dòng mẫu

    private var defaultsBox: some View {
        VStack(alignment: .leading, spacing: 6) {
            LandFormRow(label: "Địa chỉ chung") {
                LandFormSuggestField(title: "Địa chỉ thửa đất", text: common(\.address), choices: addressChoices)
            }
            LandFormRow(label: "Loại đất") {
                HStack(alignment: .firstTextBaseline, spacing: 8) {
                    LandFormUseField(text: common(\.landUse), codes: codes)
                    Text("Thời hạn").foregroundStyle(.secondary).fixedSize()
                    LandFormSuggestField(title: "Thời hạn", text: common(\.term), choices: LandUseCatalog.terms)
                }
            }
            LandFormRow(label: "Nguồn gốc") {
                LandFormSuggestField(title: "Nguồn gốc", text: common(\.origin), choices: LandUseCatalog.origins)
            }
        }
        .padding(10)
        .background(RoundedRectangle(cornerRadius: 8).fill(Color.primary.opacity(0.05)))
        .help("Dòng mẫu: gõ một lần, áp cho mọi thửa bên dưới. Thửa nào khác thì mở dòng đó để sửa riêng.")
    }

    // MARK: Lưới

    /// Bảng như một trang tính: tiêu đề cột, mỗi thửa một hàng có kẻ, ô số canh phải, tổng ở chân bảng.
    private var grid: some View {
        VStack(spacing: 0) {
            header
            ForEach(Array(draft.rows.enumerated()), id: \.element.id) { index, row in
                Self.rule.frame(height: 1)
                line(row, number: index + 1)
                if expanded.contains(row.id), !row.isBlank {
                    details(row, number: index + 1)
                }
            }
            let summary = LandFormParcels.summary(draft.rows)
            if !summary.isEmpty {
                Self.rule.frame(height: 1)
                Text(summary)
                    .font(.callout.monospacedDigit())
                    .foregroundStyle(.secondary)
                    .padding(.horizontal, 10)
                    .padding(.vertical, 6)
                    .frame(maxWidth: .infinity, alignment: .trailing)
                    .background(Color.primary.opacity(0.03))
                    .help("Tổng số thửa và tổng diện tích, để đối chiếu với phiếu kê.")
            }
        }
        .background(Color(nsColor: .textBackgroundColor).opacity(0.55))
        .clipShape(RoundedRectangle(cornerRadius: 8))
        .overlay(RoundedRectangle(cornerRadius: 8).strokeBorder(Self.rule))
    }

    private var header: some View {
        HStack(spacing: 0) {
            Text("#").frame(width: Width.index).frame(maxHeight: .infinity).ruled()
            ForEach(columns, id: \.self) { column in heading(column) }
            Color.clear.frame(width: Width.tools, height: 1)
        }
        .font(.caption.weight(.medium))
        .foregroundStyle(.secondary)
        .frame(height: 24)
        .background(Color.primary.opacity(0.05))
        .coordinateSpace(.named(Self.headerSpace))
        .onGeometryChange(for: CGFloat.self) { $0.size.width } action: { headerWidth = $0 }
    }

    /// Đầu một cột số liệu: kéo sang trái, phải để đổi chỗ cột (cột đi theo chuột như trang tính); chuột phải để đưa từng
    /// nấc hay về thứ tự chuẩn.
    private func heading(_ column: ParcelCell.Column) -> some View {
        let place = columns.firstIndex(of: column) ?? 0
        return Text(column.heading)
            .lineLimit(1)
            .padding(.horizontal, 8)
            .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: column == .area ? .trailing : .leading)
            .background(dragging == column ? Color.accentColor.opacity(0.18) : .clear)
            .contentShape(Rectangle())
            .ruled()
            .gesture(
                DragGesture(minimumDistance: 3, coordinateSpace: .named(Self.headerSpace))
                    .onChanged { drag in
                        dragging = column
                        move(column, to: slot(at: drag.location.x))
                    }
                    .onEnded { _ in dragging = nil }
            )
            .pointerStyle(dragging == column ? .grabActive : .grabIdle)
            .help("Kéo sang trái, phải để đổi chỗ cột \(column.name). Thứ tự này dùng cho mọi đơn.")
            .contextMenu {
                Button("Đưa sang trái") { move(column, to: place - 1) }.disabled(place == 0)
                Button("Đưa sang phải") { move(column, to: place + 1) }.disabled(place == columns.count - 1)
                Divider()
                Button("Về thứ tự Tờ, Thửa, Diện tích") {
                    withAnimation(.snappy(duration: 0.2)) { memory.arrangeParcelColumns(ParcelCell.Column.standard) }
                }
                .disabled(columns == ParcelCell.Column.standard)
            }
            .accessibilityHint("Kéo để đổi chỗ cột")
    }

    /// Chỗ của cột dưới chuột ở đầu bảng (các cột số liệu rộng bằng nhau, nằm giữa cột # và cột nút).
    private func slot(at x: CGFloat) -> Int {
        let each = (headerWidth - Width.index - Width.tools) / CGFloat(max(columns.count, 1))
        guard each > 0 else { return 0 }
        return min(max(Int(((x - Width.index) / each).rounded(.down)), 0), columns.count - 1)
    }

    private func move(_ column: ParcelCell.Column, to slot: Int) {
        let order = ParcelCell.Column.moving(column, to: slot, in: columns)
        guard order != columns else { return }
        withAnimation(.snappy(duration: 0.2)) { memory.arrangeParcelColumns(order) }
    }

    /// Một ô số liệu của lưới: chữ phẳng trong ô kẻ, ô đang gõ có viền màu nhấn. Ô Tờ, Thửa còn trống của một thửa đã có số
    /// tô cam nhạt. Ô trống không có chữ mờ (tên cột đã ở đầu bảng), trừ `prompt`; `title` chỉ để đọc màn hình.
    private func cell(_ row: LandParcel, _ column: ParcelCell.Column, _ title: String, prompt: String = "",
                      trailing: Bool = false, missing: Bool = false) -> some View {
        let here = ParcelCell(row: row.id, column: column)
        // Thiếu `prompt` thì macOS lấy `title` làm chữ mờ, nên luôn đưa một `Text`, kể cả rỗng.
        return TextField(title, text: Binding(get: { draft.text(row, column) }, set: { draft.setCell(row.id, column, to: $0) }),
                         prompt: Text(prompt))
            .labelsHidden()
            .textFieldStyle(.plain)
            .font(.body.monospacedDigit())
            .multilineTextAlignment(trailing ? .trailing : .leading)
            .focused($focus, equals: here)
            .onSubmit { focus = draft.submit(here) }
            .padding(.horizontal, 8)
            .frame(maxWidth: .infinity, minHeight: 30)
            // Bấm vào chỗ trống quanh chữ cũng vào ô.
            .background {
                (missing ? Color.orange.opacity(0.14) : dragging == column ? Color.accentColor.opacity(0.08) : Color.clear)
                    .contentShape(Rectangle())
                    .onTapGesture { focus = here }
            }
            .overlay {
                if focus == here {
                    RoundedRectangle(cornerRadius: 3).strokeBorder(Color.accentColor, lineWidth: 2).padding(1)
                }
            }
    }

    /// Ô của một cột trong dòng. Dòng chưa gõ gì để trống hẳn; dòng đã có số thì ô Tờ trống hiện mờ số tờ sẽ lấy của dòng
    /// trên.
    @ViewBuilder
    private func figure(_ row: LandParcel, _ column: ParcelCell.Column, filled: Bool, above: String) -> some View {
        switch column {
        case .sheet:
            cell(row, .sheet, "Tờ", prompt: filled ? above : "",
                 missing: filled && LandForm.tidy(row.sheet).isEmpty && above.isEmpty)
                .help(above.isEmpty ? "Tờ bản đồ số" : "Tờ bản đồ số. Bỏ trống thì lấy tờ \(above) của dòng trên.")
        case .number:
            cell(row, .number, "Thửa", missing: filled && LandForm.tidy(row.number).isEmpty)
                .help("Thửa đất số")
        case .area:
            cell(row, .area, "m²", trailing: true).help("Diện tích (m²), ví dụ 773,4")
        }
    }

    private func line(_ row: LandParcel, number: Int) -> some View {
        let custom = LandFormParcels.isCustom(row, defaults: draft.defaults)
        let open = expanded.contains(row.id)
        let above = draft.sheetAbove(row.id)
        let active = hovered == row.id || focus?.row == row.id
        let figures = !row.isBlank
        // Dòng đang gõ bỏ trống ô Tờ mà dòng trên có số tờ: chưa phải thiếu, rời dòng là lấy số đó. Dòng đã lưu thì vẫn tô,
        // vì bản in để trống ô đó.
        let inherits = focus?.row == row.id && LandForm.tidy(row.sheet).isEmpty && !above.isEmpty
            && !LandForm.tidy(row.number).isEmpty
        let incomplete = LandFormParcels.isIncomplete(row) && !inherits
        return HStack(spacing: 0) {
            Text("\(number)")
                .font(.callout.monospacedDigit())
                .foregroundStyle(incomplete ? Color.orange : .secondary)
                .opacity(row.isBlank ? 0.45 : 1)
                .frame(width: Width.index)
                .help(incomplete ? "Thửa \(number) còn thiếu số tờ hoặc số thửa." : "Thửa \(number)")
                .frame(minHeight: 30)
                .ruled()
            // Các ô theo thứ tự cột người dùng đã kéo; Tab đi theo đúng thứ tự trên màn hình.
            ForEach(columns, id: \.self) { column in
                figure(row, column, filled: figures, above: above).ruled()
            }
            HStack(spacing: 4) {
                // Thửa có ô khác dòng mẫu: nút mở luôn hiện, màu nhấn. Nút khác chỉ hiện ở dòng đang có chuột hay đang gõ.
                let showsOpen = figures && (active || open || custom)
                Button {
                    if open { expanded.remove(row.id) } else { expanded.insert(row.id) }
                } label: {
                    Label("Sửa riêng thửa \(number)", systemImage: open ? "chevron.up" : "chevron.down")
                        .foregroundStyle(custom ? Color.accentColor : .secondary)
                }
                .help(custom ? "Thửa \(number) có ô khác dòng mẫu. Mở để xem và sửa."
                    : "Sửa riêng địa chỉ, loại đất, thời hạn, nguồn gốc của thửa \(number).")
                .opacity(showsOpen ? 1 : 0)
                .allowsHitTesting(showsOpen)
                .disabled(!figures)
                .focusable(false)
                Button(role: .destructive) { draft.removeRow(row.id) } label: {
                    Label("Bỏ thửa \(number)", systemImage: "minus.circle")
                        .foregroundStyle(.secondary)
                }
                .help("Bỏ thửa \(number). Bấm nhầm thì Hoàn tác ngay dưới bảng hoặc ⌘Z.")
                .opacity(figures && active ? 1 : 0)
                .allowsHitTesting(figures && active)
                .disabled(!figures)
                // Nút của dòng không nhận Tab: Tab chỉ đi qua các ô số liệu.
                .focusable(false)
            }
            .frame(width: Width.tools)
        }
        .fixedSize(horizontal: false, vertical: true)
        .buttonStyle(.borderless)
        .labelStyle(.iconOnly)
        .background(focus?.row == row.id ? Color.accentColor.opacity(0.07) : hovered == row.id ? Color.primary.opacity(0.04) : .clear)
        .onHover { inside in
            if inside { hovered = row.id } else if hovered == row.id { hovered = nil }
        }
    }

    /// Phần mở rộng của một dòng: các ô lấy từ dòng mẫu, sửa riêng cho thửa này. Nằm ngay dưới dòng, trong khung riêng.
    private func details(_ row: LandParcel, number: Int) -> some View {
        let custom = LandFormParcels.isCustom(row, defaults: draft.defaults)
        return VStack(alignment: .leading, spacing: 6) {
            HStack(spacing: 6) {
                Text(custom ? "Thửa \(number) · khác dòng mẫu" : "Thửa \(number) · theo dòng mẫu")
                    .font(.caption.weight(.medium))
                    .foregroundStyle(custom ? Color.accentColor : .secondary)
                Spacer()
                if custom {
                    Button { draft.followDefaults(row.id) } label: {
                        Label("Theo dòng mẫu", systemImage: "arrow.uturn.backward")
                    }
                    .buttonStyle(.borderless)
                    .labelStyle(.iconOnly)
                    .help("Đưa thửa này về lại dòng mẫu")
                }
            }
            LandFormRow(label: "Địa chỉ") {
                LandFormSuggestField(title: "Địa chỉ thửa đất", text: own(row, \.address), choices: addressChoices)
            }
            LandFormRow(label: "Loại đất") {
                HStack(alignment: .firstTextBaseline, spacing: 8) {
                    LandFormUseField(text: own(row, \.landUse), codes: codes)
                    Text("Thời hạn").foregroundStyle(.secondary).fixedSize()
                    LandFormSuggestField(title: "Thời hạn", text: own(row, \.term), choices: LandUseCatalog.terms)
                }
            }
            LandFormRow(label: "Nguồn gốc") {
                LandFormSuggestField(title: "Nguồn gốc", text: own(row, \.origin), choices: LandUseCatalog.origins)
            }
        }
        .padding(10)
        .background(Color.accentColor.opacity(0.05))
        .overlay(alignment: .leading) { Color.accentColor.opacity(0.6).frame(width: 2) }
    }
}

private extension View {
    /// Vạch dọc bên phải một ô của bảng thửa. Nằm ở lớp phủ nên không làm hàng cao lên.
    func ruled() -> some View {
        overlay(alignment: .trailing) { Color(nsColor: .separatorColor).frame(width: 1) }
    }
}

// MARK: Dán / gõ nhanh

/// Ô chữ nhiều dòng: mỗi dòng một thửa "tờ thửa diện tích", hoặc dán cả bảng từ Excel (cột xứ đồng bị bỏ qua).
struct LandFormQuickEntrySheet: View {
    @ObservedObject var draft: LandFormDraft
    @State private var text: String
    @Environment(\.dismiss) private var dismiss

    init(draft: LandFormDraft, text: String = "") {
        self.draft = draft
        _text = State(initialValue: text)
    }

    /// Bộ tách dòng của lõi. Test thay được khi lõi chưa có thân thật.
    static var parse: (String) -> [ParcelSlipRow] = { ParcelQuickEntry.parse($0) }

    private func add(_ rows: [ParcelSlipRow], replacing: Bool) {
        draft.insert(rows, replacing: replacing)
        dismiss()
    }

    var body: some View {
        let rows = Self.parse(text)
        let unsure = rows.filter(\.unsure).count
        let hasRows = !draft.record.form.filledParcels.isEmpty
        VStack(alignment: .leading, spacing: 10) {
            Text("Dán / gõ nhanh nhiều thửa").font(.headline)
            Text("Mỗi dòng một thửa: tờ, thửa, diện tích. Ngăn bằng dấu cách, Tab hoặc dấu chấm phẩy. "
                + "Dán cả bảng từ Excel cũng được; cột xứ đồng bị bỏ qua.")
                .font(.callout)
                .foregroundStyle(.secondary)
                .fixedSize(horizontal: false, vertical: true)
            HStack(alignment: .top, spacing: 10) {
                TextEditor(text: $text)
                    .font(.body.monospaced())
                    .overlay(alignment: .topLeading) {
                        if text.isEmpty {
                            Text("7 12 300,5\n7 15 250\n9 3 1.120,4")
                                .font(.body.monospaced())
                                .foregroundStyle(.tertiary)
                                .padding(.leading, 5)
                                .allowsHitTesting(false)
                        }
                    }
                    .overlay(RoundedRectangle(cornerRadius: 5).strokeBorder(Color.secondary.opacity(0.3)))
                    .frame(minWidth: 250, minHeight: 240)
                ScrollView {
                    VStack(alignment: .leading, spacing: 3) {
                        ForEach(Array(rows.enumerated()), id: \.element.id) { index, row in
                            HStack(spacing: 8) {
                                Text("\(index + 1)").foregroundStyle(row.unsure ? Color.orange : .secondary)
                                    .frame(width: 22, alignment: .trailing)
                                Text(row.sheet.isEmpty ? "–" : row.sheet).frame(width: 44, alignment: .leading)
                                Text(row.number.isEmpty ? "–" : row.number).frame(width: 56, alignment: .leading)
                                Text(row.area.isEmpty ? "–" : row.area).frame(maxWidth: .infinity, alignment: .leading)
                            }
                            .font(.callout.monospacedDigit())
                            .help(row.note)
                        }
                    }
                    .padding(6)
                }
                .frame(minWidth: 250, minHeight: 240)
                .background(RoundedRectangle(cornerRadius: 5).fill(Color(nsColor: .controlBackgroundColor)))
                .help("Các thửa đọc được: tờ, thửa, diện tích. Dòng tô cam còn thiếu tờ, thửa hoặc diện tích; rê chuột vào dòng để xem thiếu gì.")
            }
            HStack(spacing: 10) {
                if unsure > 0 {
                    Label("\(unsure) dòng còn thiếu số", systemImage: "exclamationmark.triangle.fill")
                        .foregroundStyle(.orange)
                        .font(.callout)
                }
                Spacer()
                Button("Hủy") { dismiss() }.keyboardShortcut(.cancelAction)
                if hasRows {
                    Button("Thay các dòng đang có") { add(rows, replacing: true) }.disabled(rows.isEmpty)
                    Button("Thêm vào cuối") { add(rows, replacing: false) }.keyboardShortcut(.defaultAction).disabled(rows.isEmpty)
                } else {
                    Button(rows.isEmpty ? "Đưa vào đơn" : "Đưa \(rows.count) thửa vào đơn") { add(rows, replacing: false) }
                        .keyboardShortcut(.defaultAction)
                        .disabled(rows.isEmpty)
                }
            }
        }
        .padding(18)
        .frame(width: 620)
    }
}
