import PDFKit
import SmartDocCore
import SwiftUI

// Cột nhập thông tin của một hồ sơ đơn (Đơn đăng ký đất đai) trong cột chi tiết của cửa sổ chính. Đơn là `record.form` của
// hồ sơ trong kho: gõ tới đâu lưu tới đó qua bản nháp (`LandFormDrafts`), thẻ căn cước là các trang GT của hồ sơ, chữ ký là
// file trong kho. Bản dựng PDF để xem trước và in nằm ở `LandFormDocuments`.

/// Cột nhập thông tin của hồ sơ đơn đang chọn, đặt cạnh khung xem tài liệu trong cột chi tiết. Gõ tới đâu lưu tới đó.
struct LandFormEditorPanel: View {
    let batchID: UUID
    let record: CaseRecord

    var body: some View {
        if record.form != nil {
            // Mỗi hồ sơ một bản nháp và một cây view riêng: chữ đang gõ của hồ sơ này không rơi sang hồ sơ khác.
            LandFormEditor(draft: LandFormDrafts.shared.draft(batchID: batchID, record: record), batchID: batchID, record: record)
                .id(record.id)
        } else {
            Color.clear
        }
    }
}

extension AppModel {
    /// Hồ sơ đơn mới trong lô đang chọn của khu Đăng ký đất đai, rồi chọn nó.
    func newFormCase() {
        Task { await LandFormCases.create(in: self) }
    }

    /// Nhân bản được khi hồ sơ là đơn đã có gì để chép và app không bận nhận, quét hay cập nhật.
    func canDuplicateForm(_ record: CaseRecord?) -> Bool {
        guard let record, record.form != nil, !record.isBlankForm else { return false }
        return !updateInProgress && !isReceiving && desk == nil
    }

    /// Đơn mới cho cùng người kê khai của một hồ sơ đơn, trong cùng lô, rồi chọn nó. Xem `LandFormCases.duplicate`.
    func duplicateForm(_ record: CaseRecord, in batchID: UUID) {
        guard canDuplicateForm(record) else { return }
        Task { await LandFormCases.duplicate(batchID: batchID, caseID: record.id, in: self) }
    }

    /// Nhập các file PDF đơn có sẵn thành hồ sơ đơn (mỗi file vào lô đơn của ngày sửa file); báo số đã nhập và file bị bỏ qua.
    func importForms(from urls: [URL]) async {
        await LandFormCases.importForms(urls, in: self)
    }
}

/// Các ô của một hồ sơ đơn.
struct LandFormEditor: View {
    @ObservedObject var draft: LandFormDraft
    let batchID: UUID
    let record: CaseRecord
    @ObservedObject private var memory = LandFormMemory.shared
    @ObservedObject private var lock = LandFormEditLock.shared
    @ObservedObject private var slipJobs = LandFormSlipJobs.shared
    @State private var showsQuickEntry = false
    @State private var showsSlip = false
    /// Bản của sheet Đọc phiếu đang mở: bản ảnh điện thoại vừa gửi (đã nạp ảnh, AI đang đọc), bản chờ chụp phiếu sau hai
    /// mặt thẻ, hay bản người dùng tự mở.
    @State private var slipModel: LandFormSlipModel?
    @State private var phoneFocus = false
    @FocusState private var nameFocused: Bool
    @FocusState private var parcelFocused: Bool

    private var form: Binding<LandForm> { $draft.record.form }

    /// Địa chỉ theo thôn của địa bàn của đơn, để chọn nhanh ở các ô địa chỉ.
    private var addressChoices: [String] { draft.record.locality?.addresses ?? [] }

    private func field(_ label: String, _ text: Binding<String>, prompt: String = "") -> some View {
        LandFormRow(label: label) {
            TextField(label, text: text, prompt: prompt.isEmpty ? nil : Text(prompt)).labelsHidden().textFieldStyle(.roundedBorder)
        }
    }

    private func heading(_ text: String) -> some View {
        Text(text).font(.headline).frame(maxWidth: .infinity, alignment: .leading).padding(.top, 8)
    }

    var body: some View {
        // Đơn đang khóa: xem được, cuộn được, không gõ hay bấm được gì. Bấm Sửa để mở. Mã QR điện thoại ở khung Hồ sơ mới,
        // không theo khóa của đơn.
        let locked = !lock.isEditing(record.id)
        ScrollView {
            VStack(alignment: .leading, spacing: 6) {
                // Ngoài phần khóa: đơn đã khóa (rời đơn để chụp người kế tiếp) vẫn bấm Xem được.
                slipJobBar
                LandFormHeader(draft: draft, memory: memory).disabled(locked)
                LandFormAttachments(batchID: batchID, record: record, locked: locked).padding(.top, 4)
                fields.disabled(locked)
            }
            .padding(14)
        }
        .background(Color(nsColor: .windowBackgroundColor))
        .onAppear {
            draft.sync(with: record.form)
            // Đơn chưa gõ gì (hồ sơ tạo ra khi quét thẻ trước): không có gì để sửa nhầm, mở sẵn để gõ.
            if record.form?.isBlank != false, !lock.isEditing(record.id) { lock.begin(record.id) }
            if LandFormCases.justCreated == record.id {
                LandFormCases.justCreated = nil
                // Đơn vừa tạo: con trỏ vào ô Họ và tên; đơn mở từ ảnh thẻ điện thoại thì vào ô Điện thoại, vì họ tên và số
                // CCCD đọc từ thẻ. Chờ một nhịp, vì ô vừa hiện chưa nhận được tiêu điểm ngay.
                let phone = LandFormCases.justCreatedFocus == .phone
                DispatchQueue.main.asyncAfter(deadline: .now() + 0.15) {
                    if phone { phoneFocus = true } else { nameFocused = true }
                }
            } else if LandFormCases.justCopied == record.id {
                LandFormCases.justCopied = nil
                // Đơn vừa nhân bản: người đã có, chỉ còn thửa. Mẫu nhiều thửa thì bảng thửa trống đã ở ngay đó.
                if !draft.record.form.template.hasParcelTable {
                    DispatchQueue.main.asyncAfter(deadline: .now() + 0.15) { parcelFocused = true }
                }
            }
            // Quay lại đơn có phiếu đã đọc ở nền mà chưa xem (rời sheet để chụp người kế tiếp): sheet mở với kết quả. Đọc xong
            // lúc đang ở đơn này thì không tự mở (có thể đang gõ): thanh trên cùng có nút Xem.
            if slipJobs.waitsToBeSeen(record.id) { showParkedSlip() }
        }
        // Kho báo bản mới (đọc thẻ điền họ tên, lần ghi của chính nháp này…): nháp tự quyết có nhận hay giữ chữ đang gõ.
        .onChange(of: record.form) { draft.sync(with: record.form) }
        // Cột nhập khuất đi (sang tab Đơn, đổi khu, bỏ chọn): ghi ngay để bản xem trước và bản in đúng với chữ vừa gõ.
        .onDisappear { LandFormDrafts.shared.deactivate(draft.caseID) }
        .sheet(isPresented: $showsQuickEntry) { LandFormQuickEntrySheet(draft: draft) }
        .sheet(isPresented: $showsSlip, onDismiss: slipClosed) { LandFormSlipSheet(draft: draft, model: slipModel) }
        // Ảnh phiếu điện thoại gửi cho đơn này khi sheet chưa mở (mở sheet với ảnh đó, khỏi bấm Đọc phiếu bằng AI), hay vừa
        // chụp xong hai mặt thẻ bằng Chụp ảnh (mở sheet, camera iPhone tự mở để chụp phiếu).
        .onReceive(LandFormLink.shared.$slipRequest) { request in
            guard let request, request.caseID == record.id, !showsSlip, !showsQuickEntry else { return }
            LandFormLink.shared.slipRequest = nil
            slipModel = request.model
            showsSlip = true
        }
    }

    /// Người dùng mở sheet Đọc phiếu: phiếu đang đọc ở nền (hay đã đọc mà chưa đưa vào) thì mở lại đúng lượt đó; không thì
    /// lần trước chụp phiếu bằng iPhone (hay chưa lần nào) là camera iPhone mở luôn.
    private func openSlip() {
        if slipJobs.state(record.id) != nil { return showParkedSlip() }
        let sheet = LandFormLink.makeSlipModel()
        sheet.opensCamera = LandFormAISettings.slipByIPhone
        slipModel = sheet
        showsSlip = true
    }

    /// Mở sheet với phiếu đọc ở nền của đơn này: kết quả để đối chiếu, hay lượt còn đang đọc. Đơn đã khóa (đã rời để chụp
    /// người kế tiếp) thì mở khóa: đưa dòng vào là sửa đơn, rồi còn số điện thoại và In.
    private func showParkedSlip() {
        guard !showsSlip, !showsQuickEntry, let parked = slipJobs.take(record.id) else { return }
        if !lock.isEditing(record.id) { lock.begin(record.id) }
        slipModel = parked
        showsSlip = true
    }

    /// Phiếu của đơn này đang đọc ở nền, hay đã đọc mà chưa đưa vào: một hàng nói trạng thái, nút Xem mở sheet, nút x bỏ.
    @ViewBuilder private var slipJobBar: some View {
        if let state = slipJobs.state(record.id), !showsSlip {
            HStack(spacing: 8) {
                switch state {
                case .reading:
                    ProgressView().controlSize(.small)
                    Text("AI đang đọc phiếu kê…").foregroundStyle(.secondary)
                case .done(let rows):
                    Image(systemName: "text.viewfinder").foregroundStyle(.tint)
                    Text("Phiếu kê đã đọc: \(rows) dòng")
                case .failed:
                    Image(systemName: "exclamationmark.triangle.fill").foregroundStyle(.orange)
                    Text("Chưa đọc được phiếu kê")
                }
                Spacer(minLength: 6)
                Button(state.finished ? "Xem và đưa vào đơn" : "Xem", action: showParkedSlip)
                    .help(state.finished ? "Mở kết quả bên cạnh ảnh phiếu để đối chiếu, rồi đưa các dòng vào đơn (⌘↩)."
                        : "Mở sheet Đọc phiếu, xem AI đang đọc.")
                Button(role: .destructive) { slipJobs.drop(record.id) } label: {
                    Label(state.finished ? "Bỏ kết quả" : "Hủy đọc phiếu", systemImage: "xmark.circle")
                }
                .buttonStyle(.borderless)
                .labelStyle(.iconOnly)
                .help(state.finished ? "Bỏ kết quả đọc phiếu, không đưa vào đơn." : "Hủy lượt AI đang đọc phiếu.")
            }
            .font(.callout)
            .padding(.horizontal, 10)
            .padding(.vertical, 6)
            .background(RoundedRectangle(cornerRadius: 8).fill(Color(nsColor: .controlBackgroundColor)))
        }
    }

    /// Sheet đóng sau khi đưa dòng vào đơn: việc gõ tay còn lại thường là số điện thoại, con trỏ vào ô đó khi còn trống.
    private func slipClosed() {
        let delivered = (slipModel?.delivered ?? 0) > 0
        slipModel = nil
        guard delivered, LandForm.tidy(draft.record.form.phone).isEmpty, lock.isEditing(record.id) else { return }
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.15) { phoneFocus = true }
    }

    /// Các mục của đơn dưới ba ô thẻ: người sử dụng đất, thửa đất, giấy tờ nộp kèm.
    @ViewBuilder private var fields: some View {
        heading("1. Người sử dụng đất")
        LandFormRow(label: "Họ và tên") {
            TextField("Họ và tên", text: form.fullName).labelsHidden().textFieldStyle(.roundedBorder)
                .focused($nameFocused)
        }
        field("Số CCCD", form.idNumber)
        LandFormRow(label: "Địa chỉ") {
            LandFormSuggestField(title: "Địa chỉ", text: form.address, choices: addressChoices)
        }
        LandFormRow(label: "Điện thoại") {
            LandFormTidyField(title: "Điện thoại", text: form.phone, tidy: LandForm.phoneText, focusRequest: $phoneFocus)
        }
        field("Hộp thư điện tử", form.email)

        parcelHeading
        if draft.record.form.template.hasParcelTable {
            LandFormParcelTable(draft: draft, addressChoices: addressChoices)
            if draft.record.form.filledParcels.isEmpty {
                // Bảng còn trống: nói rõ hai cách nhập nhanh một lần; có thửa rồi thì chỉ còn hai nút ở đầu mục.
                HStack(spacing: 14) {
                    Button("Dán / gõ nhanh…") { showsQuickEntry = true }
                    Button("Đọc phiếu bằng AI…", action: openSlip)
                }
                .buttonStyle(.link)
                .frame(maxWidth: .infinity, alignment: .trailing)
            }
        } else {
            singleParcel
        }

        heading("3. Giấy tờ nộp kèm")
        ForEach(0..<3, id: \.self) { index in
            field("(\(index + 1))", Binding(
                get: { draft.record.form.attachments.indices.contains(index) ? draft.record.form.attachments[index] : "" },
                set: { value in
                    var papers = draft.record.form.attachments
                    while papers.count <= index { papers.append("") }
                    papers[index] = value
                    draft.record.form.attachments = papers
                }))
        }
    }

    /// Đầu mục thửa đất; mẫu nhiều thửa có thêm hai nút nhập nhanh.
    private var parcelHeading: some View {
        HStack(alignment: .firstTextBaseline, spacing: 10) {
            Text("2. Thửa đất đăng ký").font(.headline)
            Spacer()
            if draft.record.form.template.hasParcelTable {
                Button { showsQuickEntry = true } label: { Label("Dán / gõ nhanh", systemImage: "keyboard") }
                    .help("Dán / gõ nhanh: mỗi dòng một thửa \"tờ thửa diện tích\", hoặc dán bảng từ Excel.")
                Button(action: openSlip) { Label("Đọc phiếu bằng AI", systemImage: "text.viewfinder") }
                    .help("Đọc phiếu bằng AI: chụp phiếu kê thửa viết tay bằng iPhone, AI đọc thành các dòng để đối chiếu rồi đưa vào đơn.")
            }
        }
        .labelStyle(.iconOnly)
        .padding(.top, 8)
    }

    @ViewBuilder private var singleParcel: some View {
        LandFormRow(label: "Thửa đất số") {
            HStack(spacing: 8) {
                TextField("Thửa đất số", text: form.parcel.number).labelsHidden().textFieldStyle(.roundedBorder)
                    .focused($parcelFocused)
                Text("Tờ số").foregroundStyle(.secondary).fixedSize()
                TextField("Tờ bản đồ số", text: form.parcel.sheet).labelsHidden().textFieldStyle(.roundedBorder)
            }
        }
        LandFormRow(label: "Diện tích (m²)") {
            HStack(spacing: 8) {
                LandFormTidyField(title: "Diện tích", text: form.parcel.area, tidy: LandForm.areaText)
                    .help("Diện tích (m²), ví dụ 773,4. Gõ 773.4 hay 1250 cũng được, rời ô là thành 773,4 và 1.250.")
                Text("Loại đất").foregroundStyle(.secondary).fixedSize()
                if let fixed = draft.record.form.template.fixedLandCode {
                    // Đơn đất ở chỉ một mã: hiện như chữ của đơn, không ô gõ, không danh sách chọn.
                    Text(fixed)
                        .padding(.horizontal, 6)
                        .fixedSize()
                        .help("Đơn đất ở luôn ghi loại đất \(fixed) (đất ở tại nông thôn). Loại đất khác thì chọn mẫu NN.")
                } else {
                    LandFormUseField(text: form.parcel.landUse, codes: LandUseCatalog.codes(for: draft.record.form.template))
                }
            }
        }
        LandFormRow(label: "Địa chỉ thửa") {
            LandFormSuggestField(title: "Địa chỉ thửa đất", text: form.parcel.address, choices: addressChoices)
        }
        LandFormRow(label: "Sử dụng từ") {
            TextField("Sử dụng từ", text: form.since, prompt: Text("Năm hoặc ngày/tháng/năm"))
                .labelsHidden()
                .textFieldStyle(.roundedBorder)
                .help("Sử dụng từ thời điểm: gõ năm (1993) hoặc ngày/tháng/năm (15/10/1993).")
        }
        LandFormRow(label: "Thời hạn") {
            LandFormSuggestField(title: "Thời hạn", text: form.parcel.term, choices: LandUseCatalog.terms)
        }
        .help("Thời hạn đề nghị được sử dụng đất")
        LandFormRow(label: "Nguồn gốc") {
            LandFormSuggestField(title: "Nguồn gốc", text: form.parcel.origin, choices: LandUseCatalog.origins)
        }
        .help("Nguồn gốc sử dụng đất")
    }
}
