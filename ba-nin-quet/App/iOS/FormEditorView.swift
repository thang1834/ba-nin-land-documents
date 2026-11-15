import SmartDocCore
import SwiftUI

/// Ô đang gõ của màn đơn: để đặt con trỏ, đi sang ô kế bằng bàn phím, và viết lại số khi rời ô.
enum FormFocus: Hashable {
    case name, idNumber, address, phone, email
    case number, sheet, area, since
    case cell(UUID, FormColumn)
}

/// Các màn phụ của đơn.
enum FormEditorSheet: String, Identifiable {
    case settings, slip, quickEntry, preview

    var id: String { rawValue }
}

/// Màn một đơn. Đơn đã có chữ mở ra khóa (xem được, không sửa nhầm); Sửa để mở, Lưu để ghi và khóa, In cũng là Lưu.
struct FormEditorView: View {
    let route: FormRoute
    @ObservedObject private var phone = PhoneModel.shared
    @ObservedObject private var model = FormModel.shared

    var body: some View {
        if let record = phone.record(route.batchID, route.caseID), record.form != nil {
            // Mỗi đơn một bản nháp và một cây view riêng: chữ đang gõ của đơn này không rơi sang đơn khác.
            FormEditorContent(route: route, record: record, draft: model.draft(batchID: route.batchID, record: record))
                .id(record.id)
                // Nút chụp giữa thanh dưới (người kế tiếp), Đơn mới để trống vào lô của đơn đang mở, như ở màn lô đơn.
                .onAppear { QuickActions.shared.lotShown(route.batchID, in: .forms) }
                .onDisappear { QuickActions.shared.lotHidden(route.batchID, in: .forms) }
        } else {
            ContentUnavailableView("Đơn đã bị xóa", systemImage: "doc.text")
        }
    }
}

struct FormEditorContent: View {
    let route: FormRoute
    let record: CaseRecord
    @ObservedObject var draft: FormDraft
    @ObservedObject private var model = FormModel.shared
    @ObservedObject private var memory = FormMemory.shared
    @ObservedObject private var phone = PhoneModel.shared
    @FocusState private var focus: FormFocus?
    @State private var sheet: FormEditorSheet?
    @State private var signing = false
    @State private var focusPhoneAfterCamera = false
    @State private var confirmsDelete = false
    @State private var confirmsCancel = false

    private var form: Binding<LandForm> { $draft.record.form }
    private var locked: Bool { !model.isEditing(record.id) }
    private var addressChoices: [String] { draft.record.locality?.addresses ?? [] }

    var body: some View {
        ScrollViewReader { proxy in editor(proxy) }
    }

    private func editor(_ proxy: ScrollViewProxy) -> some View {
        Form {
            header.disabled(locked)
            FormCardsSection(route: route, record: record) { signing = true }.disabled(locked)
            // Mục có tiêu đề: khóa từng dòng chứ không khóa cả mục (mục bị khóa thì iOS viết hoa toàn bộ tiêu đề).
            person
            if draft.record.form.template.hasParcelTable {
                FormParcelsSection(draft: draft, focus: $focus, locked: locked, addressChoices: addressChoices,
                                   onQuickEntry: { sheet = .quickEntry }, onSlip: { sheet = .slip })
                    .id(DebugTour.middle)
            } else {
                singleParcel.id(DebugTour.middle)
            }
            papers.id(DebugTour.end)
        }
        .textCase(nil)
        .debugScroll(proxy)
        .debugTour("formsheet") { name in
            if name == "sign" {
                signing = true
            } else if name == "edit" {
                model.begin(record.id)
            } else {
                sheet = name.flatMap(FormEditorSheet.init(rawValue:))
            }
        }
        .scrollDismissesKeyboard(.interactively)
        .navigationTitle(LandForm.tidy(draft.record.form.fullName).isEmpty ? "Đơn" : LandForm.tidy(draft.record.form.fullName))
        .navigationBarTitleDisplayMode(.inline)
        .toolbar { actions }
        .toolbar { keyboardBar }
        .sheet(item: $sheet) { item in sheetView(item) }
        // Khung ký phủ cả màn hình và xoay ngang, không phải tờ nổi.
        .fullScreenCover(isPresented: $signing) {
            FormSignaturePad(route: route, name: LandForm.tidy(draft.record.form.fullName))
        }
        .confirmationDialog("Xóa đơn này?", isPresented: $confirmsDelete, titleVisibility: .visible) {
            Button("Xóa đơn", role: .destructive) { model.delete(route) }
        }
        .confirmationDialog("Bỏ các thay đổi từ lúc bấm Sửa?", isPresented: $confirmsCancel, titleVisibility: .visible) {
            Button("Bỏ thay đổi", role: .destructive) { Task { await model.cancel(record.id) } }
        }
        .onAppear(perform: appeared)
        // Kho báo bản mới (đọc thẻ điền họ tên, lần ghi của chính nháp này): nháp tự quyết có nhận hay giữ chữ đang gõ.
        .onChange(of: record.form) { draft.sync(with: record.form) }
        .onChange(of: focus) { old, new in leaving(old, to: new) }
        .onChange(of: phone.desk == nil) { _, closed in
            // Camera chụp thẻ vừa đóng ở đơn mới mở bằng nút chụp thẻ: họ tên, số CCCD đọc từ thẻ, còn lại số điện thoại.
            guard closed, focusPhoneAfterCamera else { return }
            focusPhoneAfterCamera = false
            Task {
                try? await Task.sleep(for: .milliseconds(500))
                focus = .phone
            }
        }
    }

    // MARK: Mở đơn

    private func appeared() {
        draft.sync(with: record.form)
        // Đơn chưa gõ gì: không có gì để sửa nhầm, mở sẵn để gõ.
        if record.form?.isBlank != false, !model.isEditing(record.id) { model.begin(record.id) }
        if model.pendingCamera == record.id {
            model.pendingCamera = nil
            focusPhoneAfterCamera = true
            Task {
                try? await Task.sleep(for: .milliseconds(450))
                model.startCardCamera(route)
            }
        }
        if let just = model.justCreated, just.id == record.id {
            model.justCreated = nil
            guard just.focus != .phone else { return }
            let target: FormFocus = just.focus == .name ? .name : .number
            Task {
                try? await Task.sleep(for: .milliseconds(500))
                focus = target
            }
        }
    }

    // MARK: Thanh công cụ

    /// Thanh giữ ba nút: menu "…", In, rồi Sửa (đơn khóa) hay Lưu (đang sửa) ở cùng một chỗ như app Danh bạ. Việc phụ (Hủy
    /// sửa, nhân bản, chuyển lô, cài đặt đơn, xóa) nằm trong menu: bốn nút trên thanh làm họ tên ở giữa bị cắt còn vài chữ.
    @ToolbarContentBuilder private var actions: some ToolbarContent {
        ToolbarItemGroup(placement: .topBarTrailing) {
            moreMenu
            printButton
        }
        ToolbarItem(placement: .topBarTrailing) {
            if locked {
                // Chữ "Sửa" như nút Sửa của iOS: bút chì trơ cạnh máy in dễ hiểu nhầm là ký tên.
                Button("Sửa") { model.begin(record.id) }
                    .accessibilityLabel("Sửa đơn")
            } else {
                Button { Task { await model.save(record.id) } } label: { Label("Lưu đơn", systemImage: "checkmark") }
                    .prominentToolbarButton()
            }
        }
    }

    private var moreMenu: some View {
        Menu {
            if !locked, model.canCancel(record.id) {
                Section {
                    // Các ô về như lúc bấm Sửa, hỏi lại khi đã sửa gì. Quay lại hay In thì vẫn lưu như Lưu. Đơn vừa tạo không
                    // có mục này: bản lúc bấm Sửa là đơn trống.
                    Button {
                        if model.hasEdits(record.id) { confirmsCancel = true } else { Task { await model.cancel(record.id) } }
                    } label: {
                        Label("Hủy sửa", systemImage: "arrow.uturn.backward")
                    }
                }
            }
            Button { sheet = .preview } label: { Label("Xem đơn", systemImage: "doc.text.magnifyingglass") }
            if locked {
                Button { model.duplicate(route) } label: { Label("Nhân bản đơn", systemImage: "plus.square.on.square") }
                    .disabled(!model.canDuplicate(record))
            }
            // Làm nhầm vào lô khác (lô hôm qua): chuyển ngay tại đây, đơn vẫn mở và vẫn đang sửa.
            let others = model.otherLots(than: route.batchID)
            if !others.isEmpty {
                Menu {
                    ForEach(others) { other in
                        Button("\(other.name) (\(other.cases.count))") {
                            Task { await model.move([record.id], from: route.batchID, to: other.id) }
                        }
                    }
                } label: {
                    Label("Chuyển sang lô", systemImage: "folder")
                }
                .disabled(model.isReceiving(record.id) || PhoneDrive.shared.uploading == route.batchID)
            }
            // Địa bàn (cấp, mã xã, thôn) và AI đọc phiếu: cài đặt chung của khu Đơn, không riêng dòng Địa bàn.
            Button { sheet = .settings } label: { Label("Cài đặt đơn", systemImage: "gearshape") }
            Divider()
            Button(role: .destructive) { confirmsDelete = true } label: { Label("Xóa đơn", systemImage: "trash") }
        } label: {
            Image(systemName: "ellipsis.circle")
        }
        .accessibilityLabel("Thêm")
    }

    @ViewBuilder private var printButton: some View {
        if model.printing {
            ProgressView()
        } else {
            Button { model.print(route) } label: { Image(systemName: "printer") }
                .accessibilityLabel("In đơn")
                .disabled(phone.desk != nil)
        }
    }

    @ToolbarContentBuilder private var keyboardBar: some ToolbarContent {
        ToolbarItemGroup(placement: .keyboard) {
            Spacer()
            if next(after: focus) != nil {
                Button { advance() } label: { Image(systemName: "arrow.down.to.line") }
                    .accessibilityLabel("Ô kế tiếp")
            }
            Button {
                focus = nil
                FormModel.endTyping()
            } label: { Image(systemName: "keyboard.chevron.compact.down") }
                .accessibilityLabel("Ẩn bàn phím")
        }
    }

    @ViewBuilder private func sheetView(_ item: FormEditorSheet) -> some View {
        switch item {
        case .settings:
            NavigationStack {
                FormSettingsView()
                    .toolbar {
                        ToolbarItem(placement: .confirmationAction) {
                            Button { sheet = nil } label: { Image(systemName: "checkmark") }
                                .accessibilityLabel("Xong")
                        }
                    }
            }
        case .slip: FormSlipSheet(draft: draft)
        case .quickEntry: FormQuickEntrySheet(draft: draft)
        case .preview: FormPreviewView(route: route)
        }
    }

    // MARK: Đi giữa các ô

    /// Ô kế tiếp theo thứ tự gõ: người kê khai, thửa (Thửa → Tờ → Diện tích), bảng thửa (Tờ → Thửa → Diện tích → dòng kế).
    private func next(after current: FormFocus?) -> FormFocus? {
        switch current {
        case .name: return .idNumber
        case .idNumber: return .phone
        case .phone: return .email
        case .number: return .sheet
        case .sheet: return .area
        case .area: return .since
        case .cell(let id, let column):
            switch column {
            case .sheet: return .cell(id, .number)
            case .number: return .cell(id, .area)
            case .area:
                guard let index = draft.rows.firstIndex(where: { $0.id == id }), !draft.rows[index].isBlank else { return nil }
                return .cell(id, .area)
            }
        default: return nil
        }
    }

    private func advance() {
        if case .cell(let id, .area) = focus {
            if let row = draft.rowAfter(id) { focus = .cell(row, .sheet) }
            return
        }
        focus = next(after: focus)
    }

    /// Rời ô: diện tích, điện thoại viết lại theo cách viết số trên đơn; rời một dòng thửa là xong dòng đó.
    private func leaving(_ old: FormFocus?, to new: FormFocus?) {
        switch old {
        case .area:
            let tidied = LandForm.areaText(draft.record.form.parcel.area)
            if tidied != draft.record.form.parcel.area { draft.record.form.parcel.area = tidied }
        case .phone:
            let tidied = LandForm.phoneText(draft.record.form.phone)
            if tidied != draft.record.form.phone { draft.record.form.phone = tidied }
        case .cell(let id, let column):
            if column == .area { draft.tidyArea(id) }
            var sameRow = false
            if case .cell(let next, _) = new, next == id { sameRow = true }
            if !sameRow { draft.commitRow(id) }
        default:
            break
        }
    }

    // MARK: Mẫu, địa bàn, thôn

    private static func short(_ template: LandFormTemplate) -> String {
        switch template {
        case .residential: return "Đất ở"
        case .farmSingle: return "NN 1 thửa"
        case .farmMulti: return "NN nhiều thửa"
        }
    }

    /// Các địa bàn chọn được: danh sách đã nhớ, thêm địa bàn của chính đơn này nếu nó không còn trong danh sách.
    private var localities: [LandLocality] {
        var list = memory.localities
        if let own = draft.record.locality, !list.contains(where: { $0.id == own.id }) { list.append(own) }
        return list
    }

    /// Bản đã nhớ của địa bàn này khác bản chụp trong đơn (địa bàn được sửa sau khi làm đơn).
    private var newerLocality: LandLocality? {
        guard let own = draft.record.locality, let known = memory.localities.first(where: { $0.id == own.id }),
              known != own else { return nil }
        return known
    }

    /// Thôn lên đầu (việc chọn hằng ngày); xã không hiện khi máy chỉ có một địa bàn và địa bàn ấy không thiếu gì.
    private var header: some View {
        Section {
            hamletRow
            if let code = draft.record.code {
                // Mã hồ sơ: tên file khi xuất. Dài, nên nằm ở đây thay vì tiêu đề.
                Text(code)
                    .font(.callout.monospaced())
                    .lineLimit(1)
                    .minimumScaleFactor(0.7)
                    .textSelection(.enabled)
                    .accessibilityLabel("Mã hồ sơ \(code)")
            }
            Picker("Mẫu đơn", selection: form.template) {
                ForEach(LandFormTemplate.allCases) { Text(Self.short($0)).tag($0) }
            }
            .pickerStyle(.segmented)
            .accessibilityLabel("Mẫu đơn")
            if showsLocality { localityRow }
        }
    }

    /// Dòng xã chỉ cần khi chưa khai địa bàn, có nhiều địa bàn để chọn, đơn chưa có địa bàn, địa bàn thiếu mã xã hay có bản
    /// đã sửa mới hơn.
    private var showsLocality: Bool {
        guard localities.count == 1, let locality = draft.record.locality else { return true }
        return LandForm.tidy(locality.communeCode).isEmpty || newerLocality != nil
    }

    @ViewBuilder private var localityRow: some View {
        if localities.isEmpty {
            Button { sheet = .settings } label: { Label("Khai địa bàn", systemImage: "mappin.and.ellipse") }
        } else {
            HStack(spacing: 10) {
                Picker("Địa bàn", selection: Binding(get: { draft.record.locality?.id }, set: { id in
                    draft.chooseLocality(localities.first { $0.id == id })
                })) {
                    if draft.record.locality == nil { Text("Chọn").tag(UUID?.none) }
                    ForEach(localities) { Text($0.title.isEmpty ? "Chưa đặt tên" : $0.title).tag(Optional($0.id)) }
                }
                if let locality = draft.record.locality, LandForm.tidy(locality.communeCode).isEmpty {
                    Button { sheet = .settings } label: { FormWarningMark(label: "Địa bàn chưa có mã xã") }
                        .buttonStyle(.borderless)
                }
                if let newer = newerLocality {
                    Button { draft.chooseLocality(newer) } label: { Image(systemName: "arrow.triangle.2.circlepath") }
                        .buttonStyle(.borderless)
                        .accessibilityLabel("Dùng địa bàn đã sửa")
                }
                // Sửa danh sách địa bàn: "Cài đặt đơn" trong menu "…" (dấu cảnh báo mã xã ở trên cũng mở ra đó).
            }
        }
    }

    /// Lý do tên thôn không làm tên thư mục xuất được; nil khi dùng được.
    private static func hamletProblem(_ hamlet: String) -> String? {
        guard (try? LandFormCase.folderName(hamlet)) == nil else { return nil }
        return "Tên thôn không dùng làm tên thư mục được"
    }

    @ViewBuilder private var hamletRow: some View {
        let hamlets = draft.record.locality?.hamlets ?? []
        let word = draft.record.locality?.hamletPrefix ?? "Thôn"
        HStack(spacing: 10) {
            if hamlets.isEmpty {
                FormLabeled(label: word) {
                    TextField(word, text: Binding(get: { draft.record.hamlet },
                                                  set: { draft.chooseHamlet($0, fillsAddress: false) }))
                }
            } else {
                Picker(word, selection: Binding(get: { draft.record.hamlet }, set: { draft.chooseHamlet($0) })) {
                    Text("Chọn").tag("")
                    ForEach(hamlets, id: \.self) { Text($0).tag($0) }
                    if !draft.record.hamlet.isEmpty, !hamlets.contains(draft.record.hamlet) {
                        Text(draft.record.hamlet).tag(draft.record.hamlet)
                    }
                }
            }
            if draft.record.tidyHamlet.isEmpty {
                FormWarningMark(label: "Chưa chọn \(word.lowercased())")
            } else if let problem = Self.hamletProblem(draft.record.hamlet) {
                FormWarningMark(label: problem, blocking: true)
            }
        }
    }

    // MARK: Người sử dụng đất

    private var person: some View {
        Section {
            Group {
                FormLabeled(label: "Họ và tên") {
                    TextField("Họ và tên", text: form.fullName, prompt: Text(""))
                        .textInputAutocapitalization(.words)
                        .autocorrectionDisabled()
                        .focused($focus, equals: .name)
                        .submitLabel(.next)
                        .onSubmit { focus = .idNumber }
                }
                FormLabeled(label: "Số CCCD") {
                    TextField("Số CCCD", text: form.idNumber, prompt: Text(""))
                        .keyboardType(.numberPad)
                        .focused($focus, equals: .idNumber)
                }
                FormLabeled(label: "Địa chỉ") {
                    FormSuggestField(title: "Địa chỉ", text: form.address, choices: addressChoices)
                }
                FormLabeled(label: "Điện thoại") {
                    TextField("Điện thoại", text: form.phone, prompt: Text(""))
                        .keyboardType(.phonePad)
                        .focused($focus, equals: .phone)
                }
                FormLabeled(label: "Hộp thư điện tử") {
                    TextField("Hộp thư điện tử", text: form.email, prompt: Text(""))
                        .keyboardType(.emailAddress)
                        .textInputAutocapitalization(.never)
                        .autocorrectionDisabled()
                        .focused($focus, equals: .email)
                        .submitLabel(.done)
                }
            }
            .disabled(locked)
        } header: {
            FormHeader("1. Người sử dụng đất")
        }
        .headerProminence(.increased)
    }

    // MARK: Một thửa

    private var singleParcel: some View {
        Section {
            Group {
                HStack(alignment: .top, spacing: 16) {
                    FormLabeled(label: "Thửa đất số") {
                        TextField("Thửa đất số", text: form.parcel.number, prompt: Text(""))
                            .keyboardType(.numbersAndPunctuation)
                            .focused($focus, equals: .number)
                            .submitLabel(.next)
                            .onSubmit { focus = .sheet }
                    }
                    FormLabeled(label: "Tờ bản đồ số") {
                        TextField("Tờ bản đồ số", text: form.parcel.sheet, prompt: Text(""))
                            .keyboardType(.numbersAndPunctuation)
                            .focused($focus, equals: .sheet)
                            .submitLabel(.next)
                            .onSubmit { focus = .area }
                    }
                }
                HStack(alignment: .top, spacing: 16) {
                    let mark = draft.mapMarks[draft.record.form.parcel.id]
                    FormLabeled(label: "Diện tích (m²)") {
                        HStack(spacing: 6) {
                            TextField("Diện tích", text: form.parcel.area, prompt: Text(""))
                                .keyboardType(.decimalPad)
                                .focused($focus, equals: .area)
                                .foregroundStyle(mark?.mapArea == nil ? Color.primary : Color.orange)
                            if let area = mark?.mapArea {
                                FormMapMark(value: area, unit: "m²", label: "Diện tích trên bản đồ") {
                                    draft.takeMapValue(draft.record.form.parcel.id, landUse: false)
                                }
                            }
                        }
                    }
                    FormLabeled(label: "Loại đất") {
                        if let fixed = draft.record.form.template.fixedLandCode {
                            // Đơn đất ở chỉ một mã: hiện như chữ của đơn, không ô gõ.
                            Text(fixed)
                        } else {
                            HStack(spacing: 6) {
                                FormLandUseField(text: form.parcel.landUse,
                                                 codes: LandUseCatalog.codes(for: draft.record.form.template),
                                                 flagged: mark?.mapLandUse != nil)
                                if let code = mark?.mapLandUse {
                                    FormMapMark(value: code, label: "Loại đất trên bản đồ") {
                                        draft.takeMapValue(draft.record.form.parcel.id, landUse: true)
                                    }
                                }
                            }
                        }
                    }
                }
                FormLabeled(label: "Địa chỉ thửa đất") {
                    FormSuggestField(title: "Địa chỉ thửa đất", text: form.parcel.address, choices: addressChoices)
                }
                FormLabeled(label: "Sử dụng từ") {
                    TextField("Sử dụng từ", text: form.since, prompt: Text(""))
                        .keyboardType(.numbersAndPunctuation)
                        .focused($focus, equals: .since)
                }
                FormLabeled(label: "Thời hạn") {
                    FormSuggestField(title: "Thời hạn", text: form.parcel.term, choices: LandUseCatalog.terms)
                }
                FormLabeled(label: "Nguồn gốc") {
                    FormSuggestField(title: "Nguồn gốc", text: form.parcel.origin, choices: LandUseCatalog.origins)
                }
            }
            .disabled(locked)
        } header: {
            FormHeader("2. Thửa đất")
        }
        .headerProminence(.increased)
    }

    // MARK: Giấy tờ nộp kèm

    private func paper(_ index: Int) -> Binding<String> {
        Binding(
            get: { draft.record.form.attachments.indices.contains(index) ? draft.record.form.attachments[index] : "" },
            set: { value in
                var papers = draft.record.form.attachments
                while papers.count <= index { papers.append("") }
                papers[index] = value
                draft.record.form.attachments = papers
            })
    }

    private var papers: some View {
        Section {
            Group {
                ForEach(0..<3, id: \.self) { index in
                    HStack(spacing: 8) {
                        Text("(\(index + 1))").foregroundStyle(.secondary).monospacedDigit()
                        TextField("Giấy tờ \(index + 1)", text: paper(index), prompt: Text(""))
                    }
                }
            }
            .disabled(locked)
        } header: {
            FormHeader("3. Giấy tờ nộp kèm")
        }
        .headerProminence(.increased)
    }
}
