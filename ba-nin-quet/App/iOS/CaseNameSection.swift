import SmartDocCore
import SwiftUI

/// Tên của hồ sơ: ô số seri điền sẵn số đã đọc (hay số đề xuất), nút Xác nhận/Lưu tên chỉ hiện khi có gì để lưu.
/// Chưa có GCN thì chưa có gì để đọc: chỉ hiện Chờ GCN.
struct CaseNameSection: View {
    let batchID: UUID
    let record: CaseRecord

    @EnvironmentObject private var model: PhoneModel
    /// Tên người đọc ở nền (`PhoneHolderNames`) hiện dưới ô seri để đối chiếu với giấy đang cầm.
    @ObservedObject private var names = PhoneHolderNames.shared
    @State private var text = ""
    @State private var invalid = false
    /// Số vừa lưu, để rời ô ngay sau Lưu không ghi lại lần nữa khi hồ sơ chưa kịp cập nhật.
    @State private var saved: String?
    @FocusState private var focused: Bool

    private var reading: Bool { model.readingCases.contains(record.id) }
    private var suggested: Bool { record.serialStatus == .suggested }

    /// Chữ điền sẵn: số đã đặt, hay số đề xuất đang chờ xác nhận.
    private var prefill: String {
        if let serial = record.serial { return serial.description }
        if suggested, let suggestion = record.suggestion { return suggestion.description }
        return ""
    }

    /// Đọc lại chỉ có ý nghĩa khi bìa chưa cho tên chắc chắn; tên đã chốt thì bộ đọc không đụng tới. Hồ sơ còn chờ đọc mà
    /// không lượt đọc nào đang chạy (lượt trước lỗi) cũng đọc lại được, không kẹt ở đó.
    private var canReread: Bool {
        guard !reading else { return false }
        switch record.serialStatus {
        case .missing, .suggested, .pending: return true
        default: return false
        }
    }

    private var canSave: Bool {
        let clean = text.trimmingCharacters(in: .whitespaces)
        guard !clean.isEmpty else { return false }
        if suggested { return true }
        return !(record.serialStatus.isNamed && Serial(clean) == record.serial)
    }

    var body: some View {
        Section {
            if record.gcnPages.isEmpty {
                Label("Chờ GCN", systemImage: "hourglass")
                    .foregroundStyle(.secondary)
            } else {
                HStack(spacing: 12) {
                    TextField("Số seri", text: $text)
                        .font(.title3.monospacedDigit())
                        .textInputAutocapitalization(.characters)
                        .autocorrectionDisabled()
                        .submitLabel(.done)
                        .focused($focused)
                        .onSubmit(save)
                    if reading {
                        ProgressView()
                            .accessibilityLabel("Đang đọc số seri")
                    } else if canReread {
                        Button { model.reread(batchID: batchID, caseID: record.id) } label: {
                            Image(systemName: "arrow.clockwise")
                        }
                        .buttonStyle(.borderless)
                        .accessibilityLabel("Đọc lại")
                    }
                    if canSave {
                        Button(suggested ? "Xác nhận" : "Lưu tên", action: save)
                            .buttonStyle(.borderedProminent)
                            .buttonBorderShape(.capsule)
                            .fixedSize()
                    }
                }
            }
        } footer: {
            if invalid {
                Text("Số seri không hợp lệ")
                    .foregroundStyle(.red)
            } else if let holder = holderName(record) {
                Label(holder, systemImage: "person")
                    .accessibilityLabel("Người trên giấy tờ: \(holder)")
            }
        }
        .onAppear { text = prefill }
        // Bộ đọc xong, hay tên vừa lưu: cập nhật ô, trừ khi người dùng đang gõ dở.
        .onChange(of: prefill) { _, value in
            guard !focused else { return }
            text = value
            invalid = false
        }
        .onChange(of: text) { _, value in
            let upper = value.uppercased()
            if upper != value { text = upper }
            invalid = false
        }
        // Gõ số rồi chạm ra ngoài hay bấm Quay lại: số hợp lệ vẫn được lưu, không mất chữ vừa gõ.
        .onChange(of: focused) { _, now in
            if !now { keepTyped() }
        }
        .onDisappear(perform: keepTyped)
    }

    /// Lưu số người dùng đã gõ khác số điền sẵn khi rời ô. Số đề xuất chưa sửa thì không tự xác nhận; số sai thì để nguyên
    /// ô (rời màn rồi thì không còn chỗ báo).
    private func keepTyped() {
        let clean = text.trimmingCharacters(in: .whitespaces)
        guard !clean.isEmpty, clean != prefill, clean != saved, let serial = Serial(clean), canSave else { return }
        if model.setSerial(clean, batchID: batchID, caseID: record.id) {
            saved = serial.description
            text = serial.description
        }
    }

    private func save() {
        let clean = text.trimmingCharacters(in: .whitespaces)
        guard !clean.isEmpty else {
            text = prefill
            focused = false
            return
        }
        guard canSave else {
            focused = false
            return
        }
        if model.setSerial(clean, batchID: batchID, caseID: record.id) {
            if let serial = Serial(clean) { text = serial.description }
            saved = text
            invalid = false
            focused = false
        } else {
            invalid = true
            focused = true
        }
    }
}
