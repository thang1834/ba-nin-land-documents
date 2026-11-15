import SmartDocCore
import SwiftUI

/// Mẫu nhiều thửa: dòng mẫu (địa chỉ chung, loại đất, thời hạn, nguồn gốc gõ một lần) rồi bảng thửa, mỗi thửa một dòng Tờ,
/// Thửa, Diện tích. Nút "ô kế tiếp" của bàn phím đi Tờ → Thửa → Diện tích → dòng kế; dòng trống cuối bảng luôn có sẵn.
struct FormParcelsSection: View {
    @ObservedObject var draft: FormDraft
    var focus: FocusState<FormFocus?>.Binding
    let locked: Bool
    let addressChoices: [String]
    let onQuickEntry: () -> Void
    let onSlip: () -> Void
    @State private var expanded: Set<UUID> = []

    private var codes: [LandUseCode] { LandUseCatalog.codes(for: draft.record.form.template) }

    private func common(_ field: WritableKeyPath<LandParcel, String>) -> Binding<String> {
        Binding(get: { draft.defaults[keyPath: field] }, set: { draft.setDefault(field, to: $0) })
    }

    private func own(_ id: UUID, _ field: WritableKeyPath<LandParcel, String>) -> Binding<String> {
        Binding(get: { draft.rows.first { $0.id == id }?[keyPath: field] ?? "" },
                set: { draft.setField(id, field, to: $0) })
    }

    private func cell(_ id: UUID, _ column: FormColumn) -> Binding<String> {
        Binding(get: { draft.rows.first { $0.id == id }.map { draft.text($0, column) } ?? "" },
                set: { draft.setCell(id, column, to: $0) })
    }

    var body: some View {
        Section {
            defaultRows.disabled(locked)
        } header: {
            HStack(spacing: 16) {
                FormHeader("2. Thửa đất")
                Spacer()
                Group {
                    Button(action: onQuickEntry) { Image(systemName: "keyboard") }
                        .accessibilityLabel("Dán hoặc gõ nhanh nhiều thửa")
                    Button(action: onSlip) { Image(systemName: "text.viewfinder") }
                        .accessibilityLabel("Đọc phiếu kê thửa bằng AI")
                }
                .disabled(locked)
            }
            .imageScale(.large)
        }
        .headerProminence(.increased)
        Section {
            tableRows.disabled(locked)
        }
    }

    @ViewBuilder private var defaultRows: some View {
        FormLabeled(label: "Địa chỉ chung") {
            FormSuggestField(title: "Địa chỉ thửa đất", text: common(\.address), choices: addressChoices)
        }
        FormLabeled(label: "Loại đất") {
            FormLandUseField(text: common(\.landUse), codes: codes)
        }
        FormLabeled(label: "Thời hạn") {
            FormSuggestField(title: "Thời hạn", text: common(\.term), choices: LandUseCatalog.terms)
        }
        FormLabeled(label: "Nguồn gốc") {
            FormSuggestField(title: "Nguồn gốc", text: common(\.origin), choices: LandUseCatalog.origins)
        }
    }

    @ViewBuilder private var tableRows: some View {
        columnTitles
        ForEach(Array(draft.rows.enumerated()), id: \.element.id) { index, row in
            VStack(alignment: .leading, spacing: 8) {
                line(row, number: index + 1)
                if expanded.contains(row.id), !row.isBlank { details(row, number: index + 1) }
            }
            .swipeActions(edge: .trailing) {
                if !row.isBlank, !locked {
                    Button(role: .destructive) { draft.removeRow(row.id) } label: {
                        Label("Bỏ thửa", systemImage: "trash")
                    }
                }
            }
        }
        let summary = FormParcels.summary(draft.rows)
        if !summary.isEmpty {
            Text(summary)
                .font(.callout.monospacedDigit())
                .foregroundStyle(.secondary)
                .frame(maxWidth: .infinity, alignment: .trailing)
        }
        if let undo = draft.parcelUndo { undoLine(undo) }
    }

    private var columnTitles: some View {
        HStack(spacing: 8) {
            Text("#").frame(width: 24, alignment: .trailing)
            Text("Tờ").frame(maxWidth: .infinity, alignment: .leading)
            Text("Thửa").frame(maxWidth: .infinity, alignment: .leading)
            Text("Diện tích").frame(maxWidth: .infinity, alignment: .trailing)
            Color.clear.frame(width: 28, height: 1)
        }
        .font(.caption)
        .foregroundStyle(.secondary)
    }

    private func line(_ row: LandParcel, number: Int) -> some View {
        let above = draft.sheetAbove(row.id)
        let custom = FormParcels.isCustom(row, defaults: draft.defaults)
        var typingHere = false
        if case .cell(let id, _) = focus.wrappedValue, id == row.id { typingHere = true }
        // Dòng đang gõ bỏ trống ô Tờ mà dòng trên có số tờ: chưa phải thiếu, rời dòng là lấy số đó.
        let inherits = typingHere && LandForm.tidy(row.sheet).isEmpty && !above.isEmpty
        let incomplete = FormParcels.isIncomplete(row) && !inherits
        let mark = draft.mapMarks[row.id]
        return HStack(spacing: 8) {
            Text("\(number)")
                .font(.callout.monospacedDigit())
                .foregroundStyle(incomplete ? Color.orange : .secondary)
                .opacity(row.isBlank ? 0.45 : 1)
                .frame(width: 24, alignment: .trailing)
            TextField("Tờ", text: cell(row.id, .sheet), prompt: Text(row.isBlank ? "" : above))
                .keyboardType(.numbersAndPunctuation)
                .focused(focus, equals: .cell(row.id, .sheet))
                .frame(maxWidth: .infinity)
            TextField("Thửa", text: cell(row.id, .number), prompt: Text(""))
                .keyboardType(.numbersAndPunctuation)
                .focused(focus, equals: .cell(row.id, .number))
                .frame(maxWidth: .infinity)
            HStack(spacing: 4) {
                if let area = mark?.mapArea {
                    FormMapMark(value: area, unit: "m²", label: "Diện tích thửa \(number) trên bản đồ") {
                        draft.takeMapValue(row.id, landUse: false)
                    }
                    .buttonStyle(.borderless)
                }
                TextField("Diện tích", text: cell(row.id, .area), prompt: Text(""))
                    .keyboardType(.decimalPad)
                    .multilineTextAlignment(.trailing)
                    .focused(focus, equals: .cell(row.id, .area))
                    .foregroundStyle(mark?.mapArea == nil ? Color.primary : Color.orange)
            }
            .frame(maxWidth: .infinity)
            Button {
                if expanded.contains(row.id) { expanded.remove(row.id) } else { expanded.insert(row.id) }
            } label: {
                Image(systemName: expanded.contains(row.id) ? "chevron.up.circle" : "chevron.down.circle")
                    .foregroundStyle(mark?.mapLandUse != nil ? Color.orange : custom ? Color.accentColor : .secondary)
            }
            .buttonStyle(.borderless)
            .frame(width: 28)
            .opacity(row.isBlank ? 0 : 1)
            .disabled(row.isBlank)
            .accessibilityLabel("Sửa riêng thửa \(number)")
        }
        .font(.body.monospacedDigit())
    }

    /// Các ô lấy từ dòng mẫu, sửa riêng cho một thửa.
    private func details(_ row: LandParcel, number: Int) -> some View {
        let custom = FormParcels.isCustom(row, defaults: draft.defaults)
        return VStack(alignment: .leading, spacing: 8) {
            if custom {
                HStack {
                    Spacer()
                    Button { draft.followDefaults(row.id) } label: { Image(systemName: "arrow.uturn.backward.circle") }
                        .buttonStyle(.borderless)
                        .accessibilityLabel("Đưa thửa \(number) về dòng mẫu")
                }
            }
            FormLabeled(label: "Địa chỉ") {
                FormSuggestField(title: "Địa chỉ thửa đất", text: own(row.id, \.address), choices: addressChoices)
            }
            FormLabeled(label: "Loại đất") {
                HStack(spacing: 6) {
                    FormLandUseField(text: own(row.id, \.landUse), codes: codes,
                                     flagged: draft.mapMarks[row.id]?.mapLandUse != nil)
                    if let code = draft.mapMarks[row.id]?.mapLandUse {
                        FormMapMark(value: code, label: "Loại đất thửa \(number) trên bản đồ") {
                            draft.takeMapValue(row.id, landUse: true)
                        }
                        .buttonStyle(.borderless)
                    }
                }
            }
            FormLabeled(label: "Thời hạn") {
                FormSuggestField(title: "Thời hạn", text: own(row.id, \.term), choices: LandUseCatalog.terms)
            }
            FormLabeled(label: "Nguồn gốc") {
                FormSuggestField(title: "Nguồn gốc", text: own(row.id, \.origin), choices: LandUseCatalog.origins)
            }
        }
        .padding(.leading, 32)
        .padding(.vertical, 4)
        .overlay(alignment: .leading) { Color.accentColor.opacity(0.6).frame(width: 2).padding(.leading, 14) }
    }

    /// "Đã bỏ thửa 226 tờ 73" kèm nút hoàn tác, tự ẩn sau vài giây.
    private func undoLine(_ undo: FormDraft.ParcelUndo) -> some View {
        HStack(spacing: 8) {
            Text(undo.title).foregroundStyle(.secondary)
            Spacer()
            Button { draft.undoParcelChange() } label: { Image(systemName: "arrow.uturn.backward") }
                .buttonStyle(.borderless)
                .accessibilityLabel("Hoàn tác")
        }
        .font(.callout)
        .task(id: undo.id) {
            try? await Task.sleep(for: .seconds(15))
            draft.dismissParcelUndo(undo)
        }
    }
}

// MARK: Dán / gõ nhanh

/// Ô chữ nhiều dòng: mỗi dòng một thửa "tờ thửa diện tích", hoặc dán cả bảng từ Excel (cột xứ đồng bị bỏ qua).
struct FormQuickEntrySheet: View {
    @ObservedObject var draft: FormDraft
    @State private var text = ""
    @State private var asksHow = false
    @FocusState private var typing: Bool
    @Environment(\.dismiss) private var dismiss

    private func add(_ rows: [ParcelSlipRow], replacing: Bool) {
        draft.insert(rows, replacing: replacing)
        dismiss()
    }

    var body: some View {
        let rows = ParcelQuickEntry.parse(text)
        NavigationStack {
            List {
                Section {
                    TextEditor(text: $text)
                        .font(.body.monospaced())
                        .keyboardType(.numbersAndPunctuation)
                        .autocorrectionDisabled()
                        .frame(minHeight: 160)
                        .focused($typing)
                        .overlay(alignment: .topLeading) {
                            if text.isEmpty {
                                Text("7 12 300,5\n7 15 250\n9 3 1.120,4")
                                    .font(.body.monospaced())
                                    .foregroundStyle(.tertiary)
                                    .padding(.top, 8)
                                    .padding(.leading, 5)
                                    .allowsHitTesting(false)
                            }
                        }
                } header: {
                    // Thứ tự cột phải rõ trước khi gõ: chỗ giữ chỗ mờ chỉ có số.
                    Text("Tờ · Thửa · Diện tích (m²)")
                }
                if !rows.isEmpty {
                    Section {
                        ForEach(Array(rows.enumerated()), id: \.element.id) { index, row in
                            HStack(spacing: 8) {
                                Text("\(index + 1)")
                                    .foregroundStyle(row.unsure ? Color.orange : .secondary)
                                    .frame(width: 24, alignment: .trailing)
                                Text(row.sheet.isEmpty ? "–" : row.sheet).frame(maxWidth: .infinity, alignment: .leading)
                                Text(row.number.isEmpty ? "–" : row.number).frame(maxWidth: .infinity, alignment: .leading)
                                Text(row.area.isEmpty ? "–" : row.area).frame(maxWidth: .infinity, alignment: .trailing)
                            }
                            .font(.callout.monospacedDigit())
                            .accessibilityHint(row.note)
                        }
                    } header: {
                        // Tên cột thẳng hàng với các cột bên dưới, để thấy ngay số nào app hiểu là tờ, thửa, diện tích.
                        HStack(spacing: 8) {
                            Color.clear.frame(width: 24, height: 1)
                            Text("Tờ").frame(maxWidth: .infinity, alignment: .leading)
                            Text("Thửa").frame(maxWidth: .infinity, alignment: .leading)
                            Text("Diện tích").frame(maxWidth: .infinity, alignment: .trailing)
                        }
                        .accessibilityElement(children: .ignore)
                        .accessibilityLabel("\(rows.count) thửa: tờ, thửa, diện tích")
                    }
                }
            }
            .textCase(nil)
            .navigationTitle("Gõ nhanh")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) {
                    Button { dismiss() } label: { Image(systemName: "xmark") }
                        .accessibilityLabel("Đóng")
                }
                ToolbarItem(placement: .confirmationAction) {
                    Button {
                        if draft.record.form.filledParcels.isEmpty { add(rows, replacing: false) } else { asksHow = true }
                    } label: { Image(systemName: "checkmark") }
                        .accessibilityLabel("Đưa \(rows.count) thửa vào đơn")
                        .fontWeight(.semibold)
                        .disabled(rows.isEmpty)
                }
            }
            .confirmationDialog("Bảng thửa đã có dòng", isPresented: $asksHow, titleVisibility: .visible) {
                Button("Thêm vào cuối") { add(rows, replacing: false) }
                Button("Thay các dòng đang có", role: .destructive) { add(rows, replacing: true) }
            }
            .onAppear { typing = true }
        }
        // Đã gõ hay dán dòng nào thì vuốt xuống không đóng (lỡ tay là mất cả bảng); đóng bằng nút ×.
        .interactiveDismissDisabled(!text.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty)
    }
}
