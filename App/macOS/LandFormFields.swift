import AppKit
import SmartDocCore
import SwiftUI

// Các mảnh ô nhập của đơn, dùng lại từ cửa sổ Đơn của bản 1.0.71: hàng nhãn + ô, ô có gợi ý, ô mã loại đất, hộp khai địa bàn.

/// Một hàng "nhãn: ô nhập". Cột nhãn hẹp để cột nhập còn dùng được ở bề rộng 480 pt.
struct LandFormRow<Content: View>: View {
    static var labelWidth: CGFloat { 104 }

    let label: String
    @ViewBuilder var content: Content

    var body: some View {
        HStack(alignment: .firstTextBaseline, spacing: 8) {
            Text(label).foregroundStyle(.secondary).lineLimit(1).frame(width: Self.labelWidth, alignment: .trailing)
            content.frame(maxWidth: .infinity, alignment: .leading)
        }
    }
}

/// Ô gõ có danh sách gợi ý: gõ tự do, hoặc chọn một câu có sẵn ở mũi tên.
struct LandFormSuggestField: View {
    let title: String
    @Binding var text: String
    let choices: [String]

    var body: some View {
        HStack(spacing: 4) {
            TextField(title, text: $text).labelsHidden().textFieldStyle(.roundedBorder)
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

/// Ô mã loại đất: gõ mã ("ONT", "ODT+CLN") hoặc đánh dấu trong danh sách; nhiều mã ghép bằng dấu + theo thứ tự chọn.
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
            TextField("Mã loại đất", text: $text).labelsHidden().textFieldStyle(.roundedBorder)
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
                .help("Chọn mã loại đất. Chọn nhiều mã thì đơn in ghép bằng dấu +.")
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

/// Đầu cột nhập: mẫu đơn, địa bàn và thôn của hồ sơ.
struct LandFormHeader: View {
    @ObservedObject var draft: LandFormDraft
    @ObservedObject var memory: LandFormMemory
    let edit: (LandLocality) -> Void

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
        // Tên mẫu đầy đủ khi đủ chỗ, tên gọn ở cột hẹp.
        ViewThatFits(in: .horizontal) {
            templatePicker(short: false).fixedSize()
            templatePicker(short: true)
        }
        .frame(maxWidth: .infinity)
        .help("Mẫu đơn: Đất ở, Nông nghiệp 1 thửa, Nông nghiệp nhiều thửa. Đổi mẫu giữ các ô đã gõ.")

        LandFormRow(label: "Địa bàn") {
            HStack(spacing: 6) {
                if localities.isEmpty {
                    Button("Khai địa bàn…") { edit(LandLocality()) }
                        .help("Xã hay phường đang làm: dùng cho dòng Kính gửi, địa danh dòng ký, địa chỉ theo thôn và mã hồ sơ.")
                } else {
                    Picker("Địa bàn", selection: Binding(get: { draft.record.locality?.id }, set: { id in
                        draft.chooseLocality(localities.first { $0.id == id })
                    })) {
                        if draft.record.locality == nil { Text("Chọn địa bàn").tag(UUID?.none) }
                        ForEach(localities) { Text($0.title.isEmpty ? "Chưa đặt tên" : $0.title).tag(Optional($0.id)) }
                    }
                    .labelsHidden()
                    if let locality = draft.record.locality, LandForm.tidy(locality.communeCode).isEmpty {
                        Image(systemName: "exclamationmark.triangle.fill").foregroundStyle(.orange)
                            .help("Địa bàn chưa có mã xã nên đơn chưa có mã hồ sơ. Bấm bút để khai mã xã (5 chữ số).")
                    }
                    if let newer = newerLocality {
                        Button { draft.chooseLocality(newer) } label: {
                            Label("Dùng địa bàn đã sửa", systemImage: "arrow.triangle.2.circlepath")
                        }
                        .help("Địa bàn này đã được sửa sau khi làm đơn. Bấm để đơn dùng bản mới.")
                    }
                    Button { if let current = draft.record.locality { edit(current) } } label: {
                        Label("Sửa địa bàn", systemImage: "pencil")
                    }
                    .help("Sửa địa bàn: tên, tỉnh, mã xã, danh sách thôn.")
                    .disabled(draft.record.locality == nil)
                    Button { edit(LandLocality()) } label: { Label("Thêm địa bàn", systemImage: "plus") }
                        .help("Thêm địa bàn khác")
                }
            }
            .labelStyle(.iconOnly)
        }

        LandFormRow(label: "Thôn") {
            HStack(spacing: 6) {
                let hamlets = draft.record.locality?.hamlets ?? []
                if hamlets.isEmpty {
                    TextField("Thôn", text: Binding(get: { draft.record.hamlet }, set: { draft.chooseHamlet($0, fillsAddress: false) }),
                              prompt: Text("Tên thôn hoặc tổ dân phố"))
                        .labelsHidden()
                        .textFieldStyle(.roundedBorder)
                } else {
                    Picker("Thôn", selection: Binding(get: { draft.record.hamlet }, set: { draft.chooseHamlet($0) })) {
                        Text("Chọn thôn").tag("")
                        ForEach(hamlets, id: \.self) { Text($0).tag($0) }
                        if !draft.record.hamlet.isEmpty, !hamlets.contains(draft.record.hamlet) {
                            Text(draft.record.hamlet).tag(draft.record.hamlet)
                        }
                    }
                    .labelsHidden()
                }
                if draft.record.tidyHamlet.isEmpty {
                    Image(systemName: "exclamationmark.triangle.fill").foregroundStyle(.orange)
                        .help("Chưa chọn thôn của hồ sơ. Khi xuất, mỗi đơn nằm trong thư mục của thôn.")
                } else if let problem = Self.hamletProblem(draft.record.hamlet) {
                    // Tên thôn là tên thư mục khi xuất: báo ngay tại ô, không để tới lúc xuất mới chặn cả lô.
                    Image(systemName: "exclamationmark.triangle.fill").foregroundStyle(.red).help(problem)
                }
            }
        }
        .help("Thôn của hồ sơ: thư mục chứa đơn khi xuất.")
    }
}

/// Khai một địa bàn: cấp, tên, tỉnh, mã xã, danh sách thôn (mỗi dòng một thôn).
struct LandFormLocalityEditor: View {
    @ObservedObject var memory: LandFormMemory
    @State var draft: LandLocality
    /// Địa bàn vừa lưu, để hồ sơ đang mở dùng luôn.
    let saved: (LandLocality) -> Void
    @State private var hamletText = ""
    @Environment(\.dismiss) private var dismiss

    private var isKnown: Bool { memory.localities.contains { $0.id == draft.id } }

    static func cleaned(_ draft: LandLocality, hamlets: String) -> LandLocality {
        var made = draft
        made.name = LandForm.tidy(made.name)
        made.province = LandForm.tidy(made.province)
        made.communeCode = made.communeCode.filter(\.isNumber)
        made.hamlets = hamlets.split(whereSeparator: \.isNewline).map { LandForm.tidy(String($0)) }.filter { !$0.isEmpty }
        return made
    }

    var body: some View {
        let preview = Self.cleaned(draft, hamlets: hamletText)
        VStack(alignment: .leading, spacing: 12) {
            Text(isKnown ? "Sửa địa bàn" : "Thêm địa bàn").font(.headline)
            Form {
                Picker("Cấp", selection: $draft.level) {
                    ForEach(LandLocality.Level.allCases, id: \.self) { Text($0.rawValue).tag($0) }
                }
                .pickerStyle(.segmented)
                TextField("Tên", text: $draft.name, prompt: Text("Mẫu Sơn"))
                TextField("Tỉnh, thành phố", text: $draft.province, prompt: Text("Tỉnh Bắc Ninh"))
                TextField("Mã xã", text: $draft.communeCode, prompt: Text("5 chữ số, dùng cho mã hồ sơ"))
                LabeledContent("Thôn") {
                    TextEditor(text: $hamletText)
                        .font(.body)
                        .frame(height: 130)
                        .overlay(RoundedRectangle(cornerRadius: 5).strokeBorder(Color.secondary.opacity(0.3)))
                        .help("Mỗi dòng một thôn hay tổ dân phố, không cần gõ chữ Thôn.")
                }
            }
            if !preview.recipient.isEmpty {
                Text("Kính gửi: \(preview.recipient)").font(.caption).foregroundStyle(.secondary)
            }
            HStack {
                if isKnown {
                    Button("Xóa địa bàn", role: .destructive) {
                        memory.remove(locality: draft.id)
                        dismiss()
                    }
                    .help("Bỏ địa bàn khỏi danh sách. Đơn đã làm vẫn giữ địa bàn của nó.")
                }
                Spacer()
                Button("Thôi") { dismiss() }.keyboardShortcut(.cancelAction)
                Button("Lưu") {
                    memory.upsert(preview)
                    saved(preview)
                    dismiss()
                }
                .keyboardShortcut(.defaultAction)
                .disabled(preview.name.isEmpty)
            }
        }
        .padding(18)
        .frame(width: 440)
        .onAppear { hamletText = draft.hamlets.joined(separator: "\n") }
    }
}
