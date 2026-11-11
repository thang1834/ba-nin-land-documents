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
    @State private var editing: LandLocality?
    @State private var showsQuickEntry = false
    @State private var showsSlip = false
    @FocusState private var nameFocused: Bool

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
        ScrollView {
            VStack(alignment: .leading, spacing: 6) {
                LandFormHeader(draft: draft, memory: memory, edit: { editing = $0 })
                LandFormAttachments(batchID: batchID, record: record).padding(.top, 4)

                heading("1. Người sử dụng đất")
                LandFormRow(label: "Họ và tên") {
                    TextField("Họ và tên", text: form.fullName).labelsHidden().textFieldStyle(.roundedBorder)
                        .focused($nameFocused)
                }
                field("Số CCCD", form.idNumber)
                LandFormRow(label: "Địa chỉ") {
                    LandFormSuggestField(title: "Địa chỉ", text: form.address, choices: addressChoices)
                }
                field("Điện thoại", form.phone)
                field("Hộp thư điện tử", form.email)

                parcelHeading
                if draft.record.form.template.hasParcelTable {
                    LandFormParcelTable(draft: draft, addressChoices: addressChoices)
                    if draft.record.form.filledParcels.isEmpty {
                        // Bảng còn trống: nói rõ hai cách nhập nhanh một lần; có thửa rồi thì chỉ còn hai nút ở đầu mục.
                        HStack(spacing: 14) {
                            Button("Dán / gõ nhanh…") { showsQuickEntry = true }
                            Button("Đọc phiếu bằng AI…") { showsSlip = true }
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
            .padding(14)
        }
        .background(Color(nsColor: .windowBackgroundColor))
        .onAppear {
            draft.sync(with: record.form)
            if LandFormCases.justCreated == record.id {
                LandFormCases.justCreated = nil
                // Đơn vừa tạo: con trỏ vào ô Họ và tên. Chờ một nhịp, vì ô vừa hiện chưa nhận được tiêu điểm ngay.
                DispatchQueue.main.asyncAfter(deadline: .now() + 0.15) { nameFocused = true }
            }
        }
        // Kho báo bản mới (đọc thẻ điền họ tên, lần ghi của chính nháp này…): nháp tự quyết có nhận hay giữ chữ đang gõ.
        .onChange(of: record.form) { draft.sync(with: record.form) }
        // Cột nhập khuất đi (sang tab Đơn, đổi khu, bỏ chọn): ghi ngay để bản xem trước và bản in đúng với chữ vừa gõ.
        .onDisappear { LandFormDrafts.shared.deactivate(draft.caseID) }
        .sheet(item: $editing) { locality in
            LandFormLocalityEditor(memory: memory, draft: locality) { saved in
                draft.chooseLocality(saved)
                Task { await LandFormCases.spread(saved, in: AppModel.shared) }
            }
        }
        .sheet(isPresented: $showsQuickEntry) { LandFormQuickEntrySheet(draft: draft) }
        .sheet(isPresented: $showsSlip) { LandFormSlipSheet(draft: draft) }
    }

    /// Đầu mục thửa đất; mẫu nhiều thửa có thêm hai nút nhập nhanh.
    private var parcelHeading: some View {
        HStack(alignment: .firstTextBaseline, spacing: 10) {
            Text("2. Thửa đất đăng ký").font(.headline)
            Spacer()
            if draft.record.form.template.hasParcelTable {
                Button { showsQuickEntry = true } label: { Label("Dán / gõ nhanh", systemImage: "keyboard") }
                    .help("Dán / gõ nhanh: mỗi dòng một thửa \"tờ thửa diện tích xứ đồng\", hoặc dán bảng từ Excel.")
                Button { showsSlip = true } label: { Label("Đọc phiếu bằng AI", systemImage: "text.viewfinder") }
                    .help("Đọc phiếu bằng AI: chọn ảnh phiếu kê thửa viết tay, AI đọc thành các dòng để đối chiếu rồi đưa vào đơn.")
            }
        }
        .labelStyle(.iconOnly)
        .padding(.top, 8)
    }

    @ViewBuilder private var singleParcel: some View {
        LandFormRow(label: "Thửa đất số") {
            HStack(spacing: 8) {
                TextField("Thửa đất số", text: form.parcel.number).labelsHidden().textFieldStyle(.roundedBorder)
                Text("Tờ số").foregroundStyle(.secondary).fixedSize()
                TextField("Tờ bản đồ số", text: form.parcel.sheet).labelsHidden().textFieldStyle(.roundedBorder)
            }
        }
        LandFormRow(label: "Diện tích (m²)") {
            HStack(spacing: 8) {
                TextField("Diện tích", text: form.parcel.area).labelsHidden().textFieldStyle(.roundedBorder)
                Text("Loại đất").foregroundStyle(.secondary).fixedSize()
                LandFormUseField(text: form.parcel.landUse, codes: LandUseCatalog.codes(for: draft.record.form.template))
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
