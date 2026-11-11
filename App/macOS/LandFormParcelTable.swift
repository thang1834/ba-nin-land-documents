import SmartDocCore
import SwiftUI

// Bảng nhiều thửa nhập bằng bàn phím: mỗi thửa một dòng (Tờ, Thửa, Diện tích, Xứ đồng), Tab sang ô kế, Enter xuống dòng
// kế; địa chỉ, loại đất, thời hạn, nguồn gốc gõ một lần ở dòng mẫu. Đơn nhiều thửa thường 7–18 thửa: đây là chỗ gõ nhiều nhất.

struct LandFormParcelTable: View {
    @ObservedObject var draft: LandFormDraft
    /// Địa chỉ theo thôn của địa bàn, để chọn nhanh.
    let addressChoices: [String]
    @FocusState private var focus: ParcelCell?
    @State private var expanded: Set<UUID>
    @Environment(\.undoManager) private var undoManager

    /// `expanded`: các dòng mở sẵn phần sửa riêng.
    init(draft: LandFormDraft, addressChoices: [String], expanded: Set<UUID> = []) {
        self.draft = draft
        self.addressChoices = addressChoices
        _expanded = State(initialValue: expanded)
    }

    private enum Width {
        static let index: CGFloat = 20
        static let sheet: CGFloat = 50
        static let number: CGFloat = 58
        static let area: CGFloat = 78
        static let tool: CGFloat = 18
    }

    private var codes: [LandUseCode] { LandUseCatalog.codes(for: draft.record.form.template) }

    private func common(_ field: WritableKeyPath<LandParcel, String>) -> Binding<String> {
        Binding(get: { draft.defaults[keyPath: field] }, set: { draft.setDefault(field, to: $0) })
    }

    private func own(_ row: LandParcel, _ field: WritableKeyPath<LandParcel, String>) -> Binding<String> {
        Binding(get: { row[keyPath: field] }, set: { draft.setField(row.id, field, to: $0) })
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 5) {
            defaultsBox
            header
            ForEach(Array(draft.rows.enumerated()), id: \.element.id) { index, row in
                line(row, number: index + 1)
                if expanded.contains(row.id), !row.isBlank { details(row) }
            }
            let summary = LandFormParcels.summary(draft.rows)
            if !summary.isEmpty {
                Text(summary).font(.callout.monospacedDigit()).foregroundStyle(.secondary)
                    .frame(maxWidth: .infinity, alignment: .trailing)
                    .help("Tổng số thửa và tổng diện tích, để đối chiếu với phiếu kê.")
            }
            if let undo = draft.parcelUndo { undoLine(undo) }
        }
        // ⌘Z (Sửa › Hoàn tác) của cửa sổ hoàn tác được việc bỏ thửa, dán thửa.
        .onAppear { draft.undoManager = undoManager }
        .onChange(of: focus) { old, new in
            // Rời một dòng là xong dòng đó.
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
        VStack(alignment: .leading, spacing: 5) {
            LandFormRow(label: "Địa chỉ chung") {
                LandFormSuggestField(title: "Địa chỉ thửa đất", text: common(\.address), choices: addressChoices)
            }
            LandFormRow(label: "Loại đất") {
                HStack(spacing: 8) {
                    LandFormUseField(text: common(\.landUse), codes: codes)
                    Text("Thời hạn").foregroundStyle(.secondary).fixedSize()
                    LandFormSuggestField(title: "Thời hạn", text: common(\.term), choices: LandUseCatalog.terms)
                }
            }
            LandFormRow(label: "Nguồn gốc") {
                LandFormSuggestField(title: "Nguồn gốc", text: common(\.origin), choices: LandUseCatalog.origins)
            }
        }
        .padding(.vertical, 7)
        .padding(.trailing, 8)
        .background(RoundedRectangle(cornerRadius: 8).fill(Color.primary.opacity(0.06)))
        .help("Dòng mẫu: gõ một lần, áp cho mọi thửa bên dưới. Thửa nào khác thì mở dòng đó để sửa riêng.")
    }

    // MARK: Lưới

    private var header: some View {
        HStack(spacing: 6) {
            Color.clear.frame(width: Width.index, height: 1)
            Text("Tờ").frame(width: Width.sheet, alignment: .leading)
            Text("Thửa").frame(width: Width.number, alignment: .leading)
            Text("Diện tích (m²)").lineLimit(1).frame(width: Width.area, alignment: .leading)
            Text("Xứ đồng").frame(maxWidth: .infinity, alignment: .leading)
            Color.clear.frame(width: Width.tool * 2 + 6, height: 1)
        }
        .font(.caption)
        .foregroundStyle(.secondary)
        .padding(.top, 3)
    }

    private func cell(_ row: LandParcel, _ column: ParcelCell.Column, _ title: String, prompt: String = "") -> some View {
        let here = ParcelCell(row: row.id, column: column)
        return TextField(title, text: Binding(get: { draft.text(row, column) }, set: { draft.setCell(row.id, column, to: $0) }),
                         prompt: prompt.isEmpty ? nil : Text(prompt))
            .labelsHidden()
            .textFieldStyle(.roundedBorder)
            .focused($focus, equals: here)
            .onSubmit { focus = draft.submit(here) }
    }

    private func line(_ row: LandParcel, number: Int) -> some View {
        let incomplete = LandFormParcels.isIncomplete(row)
        let custom = LandFormParcels.isCustom(row, defaults: draft.defaults)
        let above = draft.sheetAbove(row.id)
        return HStack(spacing: 6) {
            Text("\(number)")
                .font(.callout.monospacedDigit())
                .foregroundStyle(incomplete ? Color.orange : .secondary)
                .opacity(row.isBlank ? 0.45 : 1)
                .frame(width: Width.index, alignment: .trailing)
                .help(incomplete ? "Thửa \(number) còn thiếu số tờ hoặc số thửa." : "Thửa \(number)")
            cell(row, .sheet, "Tờ", prompt: above)
                .frame(width: Width.sheet)
                .help(above.isEmpty ? "Tờ bản đồ số" : "Tờ bản đồ số. Bỏ trống thì lấy tờ \(above) của dòng trên.")
            cell(row, .number, "Thửa").frame(width: Width.number).help("Thửa đất số")
            cell(row, .area, "m²").frame(width: Width.area).help("Diện tích (m²), ví dụ 773,4")
            cell(row, .place, "Xứ đồng")
                .help(custom ? "Địa chỉ riêng của thửa này" : "Xứ đồng (tên khu ruộng), ghi trước địa chỉ chung. Bỏ trống cũng được.")
            Button {
                if expanded.contains(row.id) { expanded.remove(row.id) } else { expanded.insert(row.id) }
            } label: {
                Label("Sửa riêng thửa \(number)", systemImage: expanded.contains(row.id) ? "chevron.up" : "chevron.down")
                    .foregroundStyle(custom ? Color.accentColor : .secondary)
            }
            .frame(width: Width.tool)
            .help(custom ? "Thửa \(number) có ô khác dòng mẫu. Mở để xem và sửa."
                : "Sửa riêng địa chỉ, loại đất, thời hạn, nguồn gốc của thửa \(number).")
            .disabled(row.isBlank)
            .focusable(false)
            Button(role: .destructive) { draft.removeRow(row.id) } label: {
                Label("Bỏ thửa \(number)", systemImage: "minus.circle")
            }
            .frame(width: Width.tool)
            .help("Bỏ dòng thửa \(number)")
            .disabled(row.isBlank)
            // Nút của dòng không nhận Tab: Tab chỉ đi qua các ô số liệu.
            .focusable(false)
        }
        .buttonStyle(.borderless)
        .labelStyle(.iconOnly)
    }

    /// Phần mở rộng của một dòng: các ô lấy từ dòng mẫu, sửa riêng cho thửa này.
    private func details(_ row: LandParcel) -> some View {
        VStack(alignment: .leading, spacing: 5) {
            LandFormRow(label: "Địa chỉ") {
                LandFormSuggestField(title: "Địa chỉ thửa đất", text: own(row, \.address), choices: addressChoices)
            }
            LandFormRow(label: "Loại đất") {
                HStack(spacing: 8) {
                    LandFormUseField(text: own(row, \.landUse), codes: codes)
                    Text("Thời hạn").foregroundStyle(.secondary).fixedSize()
                    LandFormSuggestField(title: "Thời hạn", text: own(row, \.term), choices: LandUseCatalog.terms)
                }
            }
            LandFormRow(label: "Nguồn gốc") {
                HStack(spacing: 6) {
                    LandFormSuggestField(title: "Nguồn gốc", text: own(row, \.origin), choices: LandUseCatalog.origins)
                    if LandFormParcels.isCustom(row, defaults: draft.defaults) {
                        Button { draft.followDefaults(row.id) } label: {
                            Label("Theo dòng mẫu", systemImage: "arrow.uturn.backward")
                        }
                        .buttonStyle(.borderless)
                        .labelStyle(.iconOnly)
                        .help("Đưa thửa này về lại dòng mẫu")
                    }
                }
            }
        }
        .padding(.vertical, 6)
        .padding(.trailing, 8)
        .overlay(alignment: .leading) { Rectangle().fill(Color.accentColor.opacity(0.5)).frame(width: 2).padding(.leading, 9) }
    }
}

// MARK: Dán / gõ nhanh

/// Ô chữ nhiều dòng: mỗi dòng một thửa "tờ thửa diện tích [xứ đồng]", hoặc dán cả bảng từ Excel.
struct LandFormQuickEntrySheet: View {
    @ObservedObject var draft: LandFormDraft
    @State private var text: String
    @State private var placeInAddress = LandFormMemory.shared.placeInAddress
    @Environment(\.dismiss) private var dismiss

    init(draft: LandFormDraft, text: String = "") {
        self.draft = draft
        _text = State(initialValue: text)
    }

    /// Bộ tách dòng của lõi. Test thay được khi lõi chưa có thân thật.
    static var parse: (String) -> [ParcelSlipRow] = { ParcelQuickEntry.parse($0) }

    private func add(_ rows: [ParcelSlipRow], replacing: Bool) {
        LandFormMemory.shared.placeInAddress = placeInAddress
        draft.insert(rows, replacing: replacing, placeInAddress: placeInAddress)
        dismiss()
    }

    var body: some View {
        let rows = Self.parse(text)
        let unsure = rows.filter(\.unsure).count
        let hasRows = !draft.record.form.filledParcels.isEmpty
        VStack(alignment: .leading, spacing: 10) {
            Text("Dán / gõ nhanh nhiều thửa").font(.headline)
            Text("Mỗi dòng một thửa: tờ, thửa, diện tích, rồi xứ đồng nếu có. Ngăn bằng dấu cách, Tab hoặc dấu chấm phẩy. "
                + "Dán cả bảng từ Excel cũng được.")
                .font(.callout)
                .foregroundStyle(.secondary)
                .fixedSize(horizontal: false, vertical: true)
            HStack(alignment: .top, spacing: 10) {
                TextEditor(text: $text)
                    .font(.body.monospaced())
                    .overlay(alignment: .topLeading) {
                        if text.isEmpty {
                            Text("7 12 300,5 Đồng Cửa\n7 15 250\n9 3 1.120,4 Bãi Mẫu")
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
                                Text(row.sheet.isEmpty ? "–" : row.sheet).frame(width: 34, alignment: .leading)
                                Text(row.number.isEmpty ? "–" : row.number).frame(width: 44, alignment: .leading)
                                Text(row.area).frame(width: 64, alignment: .leading)
                                Text(row.place).lineLimit(1).frame(maxWidth: .infinity, alignment: .leading)
                            }
                            .font(.callout.monospacedDigit())
                            .help(row.note)
                        }
                    }
                    .padding(6)
                }
                .frame(minWidth: 250, minHeight: 240)
                .background(RoundedRectangle(cornerRadius: 5).fill(Color(nsColor: .controlBackgroundColor)))
                .help("Các thửa đọc được: tờ, thửa, diện tích, xứ đồng. Dòng tô cam còn thiếu tờ, thửa hoặc diện tích; rê chuột vào dòng để xem thiếu gì.")
            }
            HStack(spacing: 12) {
                Toggle("Ghi xứ đồng vào địa chỉ thửa", isOn: $placeInAddress)
                    .help("Bật: địa chỉ thửa là \"Xứ đồng …, <địa chỉ chung>\". Tắt: mọi thửa dùng địa chỉ chung.")
                if unsure > 0 {
                    Label("\(unsure) dòng còn thiếu số", systemImage: "exclamationmark.triangle.fill")
                        .foregroundStyle(.orange)
                        .font(.callout)
                }
                Spacer()
            }
            HStack(spacing: 10) {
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
