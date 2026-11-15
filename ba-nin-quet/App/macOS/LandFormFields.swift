import AppKit
import SmartDocCore
import SwiftUI

// Các mảnh ô nhập của đơn, dùng lại từ cửa sổ Đơn của bản 1.0.71: hàng nhãn + ô, ô có gợi ý, ô mã loại đất, ô chọn địa bàn và thôn.

/// Một hàng "nhãn: ô nhập". Nhãn bám mép trái như tiêu đề mục; cột nhãn hẹp để cột nhập còn dùng được ở bề rộng 480 pt.
struct LandFormRow<Content: View>: View {
    static var labelWidth: CGFloat { 104 }

    let label: String
    @ViewBuilder var content: Content

    var body: some View {
        HStack(alignment: .firstTextBaseline, spacing: 8) {
            Text(label).foregroundStyle(.secondary).lineLimit(1).frame(width: Self.labelWidth, alignment: .leading)
            content.frame(maxWidth: .infinity, alignment: .leading)
        }
    }
}

/// Ô gõ có danh sách gợi ý: gõ tự do, hoặc chọn một câu có sẵn ở mũi tên. Chữ dài (địa chỉ, nguồn gốc) xuống dòng, tối đa
/// ba dòng, thay vì bị cắt mất phần cuối.
struct LandFormSuggestField: View {
    let title: String
    @Binding var text: String
    let choices: [String]

    var body: some View {
        HStack(alignment: .firstTextBaseline, spacing: 4) {
            // Ô trống không có chữ mờ: nhãn đã đứng trước ô (thiếu `prompt` thì macOS lấy `title` làm chữ mờ).
            TextField(title, text: $text, prompt: Text(""), axis: .vertical).lineLimit(1...3).labelsHidden()
                .textFieldStyle(.roundedBorder).accessibilityLabel(title)
            if !choices.isEmpty {
                Menu {
                    ForEach(choices, id: \.self) { choice in Button(choice) { text = choice } }
                } label: {
                    Image(systemName: "chevron.down")
                }
                .menuStyle(.borderlessButton)
                .menuIndicator(.hidden)
                .fixedSize()
                .help("Chọn \(title.lowercased()) có sẵn")
            }
        }
    }
}

/// Ô tự viết lại chữ theo cách viết trên đơn khi rời ô hoặc bấm Enter: diện tích "670.1" → "670,1", điện thoại
/// "0912345678" → "0912.345.678", họ tên "nguyễn văn an" → "Nguyễn Văn An". Lúc đang gõ thì để nguyên, kẻo "1250" thành
/// "1.250" trước khi kịp gõ ",5". Ô trống không có chữ mờ: nhãn đứng trước ô; tên ô chỉ để đọc màn hình.
struct LandFormTidyField: View {
    let title: String
    @Binding var text: String
    let tidy: (String) -> String
    /// Đặt true để đưa con trỏ vào ô này (ô tự đặt lại false).
    var focusRequest: Binding<Bool> = .constant(false)
    @FocusState private var focused: Bool

    var body: some View {
        TextField(title, text: $text, prompt: Text("")).labelsHidden().textFieldStyle(.roundedBorder)
            .accessibilityLabel(title)
            .focused($focused)
            .onSubmit(apply)
            .onChange(of: focused) { _, now in if !now { apply() } }
            .onChange(of: focusRequest.wrappedValue) { _, now in
                guard now else { return }
                focused = true
                focusRequest.wrappedValue = false
            }
    }

    private func apply() {
        let tidied = tidy(text)
        if tidied != text { text = tidied }
    }

    /// Họ tên gõ chữ thường thành viết hoa chữ đầu mỗi tiếng ("nguyễn văn an" → "Nguyễn Văn An"), như bàn phím iPhone tự
    /// viết hoa ô này. Chỉ nâng chữ đầu: chữ đã viết hoa (cả họ tên in hoa) giữ nguyên, khoảng trắng không đổi.
    static func nameText(_ text: String) -> String {
        let vietnamese = Locale(identifier: "vi_VN")
        return text.split(separator: " ", omittingEmptySubsequences: false).map { word in
            guard let first = word.first else { return String(word) }
            return String(first).uppercased(with: vietnamese) + word.dropFirst()
        }.joined(separator: " ")
    }
}

/// Ô mã loại đất của mẫu nông nghiệp: gõ mã ("LUC", "LUC+CLN") hoặc đánh dấu trong danh sách; nhiều mã ghép bằng dấu +
/// theo thứ tự chọn. Mẫu đất ở không dùng ô này: mã cố định ONT.
struct LandFormUseField: View {
    @Binding var text: String
    let codes: [LandUseCode]

    private var chosen: [String] {
        text.split(separator: "+").map { $0.trimmingCharacters(in: .whitespaces).uppercased() }.filter { !$0.isEmpty }
    }

    private func toggle(_ code: String) {
        var list = chosen
        if let index = list.firstIndex(of: code) { list.remove(at: index) } else { list.append(code) }
        text = list.joined(separator: "+")
    }

    var body: some View {
        HStack(spacing: 4) {
            TextField("Mã loại đất", text: $text, prompt: Text("")).labelsHidden().textFieldStyle(.roundedBorder)
                .accessibilityLabel("Mã loại đất")
            if !codes.isEmpty {
                Menu {
                    ForEach(codes) { item in
                        Toggle("\(item.code) · \(item.name)",
                               isOn: Binding(get: { chosen.contains(item.code) }, set: { _ in toggle(item.code) }))
                    }
                } label: {
                    Image(systemName: "chevron.down")
                }
                .menuStyle(.borderlessButton)
                .menuIndicator(.hidden)
                .fixedSize()
                .help("Chọn mã loại đất")
            }
        }
    }
}

/// Lấy `NSWindow` đang chứa view, để gắn hộp chọn file vào đúng cửa sổ.
struct LandFormWindowReader: NSViewRepresentable {
    @Binding var window: NSWindow?

    func makeNSView(context: Context) -> NSView {
        let view = NSView()
        DispatchQueue.main.async { window = view.window }
        return view
    }

    func updateNSView(_ view: NSView, context: Context) {
        DispatchQueue.main.async { if window !== view.window { window = view.window } }
    }
}

// MARK: Mẫu, địa bàn, thôn

/// Đầu cột nhập: dòng địa chỉ (thôn, xã, tỉnh) rồi mẫu đơn, cả hai đứng giữa cột như hàng ô thẻ bên dưới.
struct LandFormHeader: View {
    @ObservedObject var draft: LandFormDraft
    @ObservedObject var memory: LandFormMemory
    @Environment(\.openSettings) private var openSettings

    /// Lý do tên thôn không làm tên thư mục xuất được (có "/", ":", bắt đầu bằng dấu chấm…); nil khi dùng được.
    static func hamletProblem(_ hamlet: String) -> String? {
        guard (try? LandFormCase.folderName(hamlet)) == nil else { return nil }
        return "Tên thôn này không làm tên thư mục xuất được: không có \"/\" hay \":\", không bắt đầu bằng dấu chấm. "
            + "Sửa lại tên thôn."
    }

    private static func short(_ template: LandFormTemplate) -> String {
        switch template {
        case .residential: return "Đất ở"
        case .farmSingle: return "NN 1 thửa"
        case .farmMulti: return "NN nhiều thửa"
        }
    }

    private func templatePicker(short: Bool) -> some View {
        Picker("Mẫu đơn", selection: $draft.record.form.template) {
            ForEach(LandFormTemplate.allCases) { Text(short ? Self.short($0) : $0.title).tag($0) }
        }
        .pickerStyle(.segmented)
        .labelsHidden()
    }

    /// Các địa bàn chọn được: danh sách đã nhớ, thêm địa bàn của chính đơn này nếu nó không còn trong danh sách.
    private var localities: [LandLocality] {
        var list = memory.localities
        if let own = draft.record.locality, !list.contains(where: { $0.id == own.id }) { list.append(own) }
        return list
    }

    /// Bản đã nhớ của địa bàn này khác bản chụp trong đơn (người dùng sửa địa bàn sau khi làm đơn).
    private var newerLocality: LandLocality? {
        guard let own = draft.record.locality, let known = memory.localities.first(where: { $0.id == own.id }),
              known != own else { return nil }
        return known
    }

    var body: some View {
        // Dòng đầu đọc như một địa chỉ, từ nhỏ tới lớn: [Thôn ▾] [Xã ▾] Thành phố Bắc Ninh ⚙. Khai, sửa địa bàn ở Cài đặt.
        HStack(spacing: 6) {
            hamletField
            localityField
            if !localities.isEmpty {
                Button { LandLocalitySettings.open(draft.record.locality?.id, memory: memory, with: openSettings) } label: {
                    Label("Cài đặt địa bàn", systemImage: "gearshape")
                }
                .buttonStyle(.borderless)
                .help("Cài đặt địa bàn")
            }
        }
        .labelStyle(.iconOnly)
        .frame(maxWidth: .infinity)

        // Tên mẫu đầy đủ khi đủ chỗ, tên gọn ở cột hẹp.
        ViewThatFits(in: .horizontal) {
            templatePicker(short: false).fixedSize()
            templatePicker(short: true).fixedSize()
            templatePicker(short: true)
        }
        .frame(maxWidth: .infinity)
        .help("Mẫu đơn")
    }

    /// Thôn của hồ sơ: chọn trong danh sách thôn của địa bàn, địa bàn chưa có danh sách thì gõ.
    @ViewBuilder private var hamletField: some View {
        let hamlets = draft.record.locality?.hamlets ?? []
        Group {
            if hamlets.isEmpty {
                TextField("Thôn", text: Binding(get: { draft.record.hamlet }, set: { draft.chooseHamlet($0, fillsAddress: false) }),
                          prompt: Text("Thôn"))
                    .textFieldStyle(.roundedBorder)
                    .frame(width: 130)
            } else {
                Picker("Thôn", selection: Binding(get: { draft.record.hamlet }, set: { draft.chooseHamlet($0) })) {
                    Text("Chọn thôn").tag("")
                    ForEach(hamlets, id: \.self) { Text($0).tag($0) }
                    if !draft.record.hamlet.isEmpty, !hamlets.contains(draft.record.hamlet) {
                        Text(draft.record.hamlet).tag(draft.record.hamlet)
                    }
                }
                .fixedSize()
            }
        }
        .labelsHidden()
        .help("Thôn")
        if draft.record.tidyHamlet.isEmpty {
            Image(systemName: "exclamationmark.triangle.fill").foregroundStyle(.orange)
                .help("Chưa chọn thôn")
        } else if let problem = Self.hamletProblem(draft.record.hamlet) {
            // Tên thôn là tên thư mục khi xuất: báo ngay tại ô, không để tới lúc xuất mới chặn cả lô.
            Image(systemName: "exclamationmark.triangle.fill").foregroundStyle(.red).help(problem)
        }
    }

    /// Xã, phường của đơn rồi tỉnh, thành phố của nó (chữ thường, không phải ô: tỉnh đi theo địa bàn).
    @ViewBuilder private var localityField: some View {
        if localities.isEmpty {
            Button("Khai địa bàn…") { LandLocalitySettings.open(nil, memory: memory, with: openSettings) }
        } else {
            Picker("Địa bàn", selection: Binding(get: { draft.record.locality?.id }, set: { id in
                draft.chooseLocality(localities.first { $0.id == id })
            })) {
                if draft.record.locality == nil { Text("Chọn địa bàn").tag(UUID?.none) }
                ForEach(localities) { Text($0.title.isEmpty ? "Chưa đặt tên" : $0.title).tag(Optional($0.id)) }
            }
            .labelsHidden()
            .fixedSize()
            .help("Địa bàn")
            if let locality = draft.record.locality {
                if LandForm.tidy(locality.communeCode).isEmpty {
                    Image(systemName: "exclamationmark.triangle.fill").foregroundStyle(.orange)
                        .help("Địa bàn chưa có mã xã nên đơn chưa có mã hồ sơ")
                }
                let province = LandForm.tidy(locality.province)
                if !province.isEmpty {
                    Text(province).lineLimit(1).truncationMode(.tail).layoutPriority(-1)
                }
            }
            if let newer = newerLocality {
                Button { draft.chooseLocality(newer) } label: {
                    Label("Dùng địa bàn đã sửa", systemImage: "arrow.triangle.2.circlepath")
                }
                .buttonStyle(.borderless)
                .help("Dùng địa bàn đã sửa")
            }
        }
    }
}
