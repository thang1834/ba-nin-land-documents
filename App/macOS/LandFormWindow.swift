import AppKit
import PDFKit
import SmartDocCore
import SwiftUI

// Cửa sổ Đơn đăng ký đất đai: form bên trái, bản xem trước đúng như sẽ in bên phải. Nút chỉ có biểu tượng, tên ở tooltip.

private struct LandFormFocusKey: FocusedValueKey {
    typealias Value = LandFormModel
}

extension FocusedValues {
    /// Cửa sổ Đơn đăng ký đang ở trước: ⌘P của menu Tệp in đơn, không in giấy tờ của cửa sổ chính.
    var landForm: LandFormModel? {
        get { self[LandFormFocusKey.self] }
        set { self[LandFormFocusKey.self] = newValue }
    }
}

/// Lấy `NSWindow` đang chứa view, để gắn hộp in và hộp lưu vào đúng cửa sổ này.
private struct WindowReader: NSViewRepresentable {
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

struct LandFormWindow: View {
    @EnvironmentObject private var app: AppModel
    @ObservedObject private var model = LandFormModel.shared
    @State private var window: NSWindow?
    @State private var showsLink = false
    @State private var editing: LandLocality?
    @State private var confirmsNew = false

    var body: some View {
        HSplitView {
            LandFormFields(model: model, edit: { editing = $0 })
                .frame(minWidth: 400, idealWidth: 470, maxWidth: 640, maxHeight: .infinity)
            LandFormPreview(model: model, window: window)
                .frame(minWidth: 420, maxWidth: .infinity, maxHeight: .infinity)
        }
        .toolbar { ToolbarItemGroup(placement: .primaryAction) { actions } }
        .background(WindowReader(window: $window))
        .focusedSceneValue(\.landForm, model)
        .overlay(alignment: .bottom) {
            if let notice = model.notice {
                Label(notice, systemImage: "checkmark.circle.fill")
                    .padding(.horizontal, 16)
                    .padding(.vertical, 10)
                    .background(.regularMaterial, in: RoundedRectangle(cornerRadius: 19, style: .continuous))
                    .shadow(radius: 4)
                    .frame(maxWidth: 560)
                    .padding(.bottom, 20)
                    .padding(.horizontal, 20)
                    .allowsHitTesting(false)
                    .transition(.move(edge: .bottom).combined(with: .opacity))
            }
        }
        .animation(.easeOut(duration: 0.2), value: model.notice)
        .alert(item: $model.alert) { item in
            Alert(title: Text(item.title), message: Text(item.message), dismissButton: .default(Text("Đóng")))
        }
        .confirmationDialog("Mở đơn mới?", isPresented: $confirmsNew) {
            Button("Đơn mới") { model.startNew() }
            Button("Hủy", role: .cancel) {}
        } message: {
            Text("Ảnh căn cước và chữ ký của đơn đang mở sẽ bị bỏ.")
        }
        .sheet(item: $model.savePrompt) { LandFormSaveSheet(model: model, prompt: $0) }
        .sheet(item: $editing) { LandLocalityEditor(model: model, draft: $0) }
        .onDisappear { model.stopLink() }
    }

    @ViewBuilder private var actions: some View {
        Group {
            Button { showsLink.toggle() } label: { Label("Chụp căn cước và ký trên điện thoại", systemImage: "qrcode") }
                .help("Mã QR cho điện thoại: chụp căn cước hai mặt và ký tên trên màn hình.")
                .popover(isPresented: $showsLink, arrowEdge: .bottom) { LandFormLinkPanel(model: model) }
            Button { Task { await model.useSelectedCase(app) } } label: {
                Label("Lấy căn cước của hồ sơ đang chọn", systemImage: "person.text.rectangle")
            }
            .help(model.canUseSelectedCase(app)
                ? "Lấy hai trang GT của hồ sơ \(app.currentCase?.displayName ?? "") đang chọn ở cửa sổ chính làm căn cước của đơn."
                : "Chọn một hồ sơ có GT ở cửa sổ chính để lấy căn cước cho đơn.")
            .disabled(!model.canUseSelectedCase(app) || model.isReadingCards)

            Button { model.print(window: window) } label: { Label("In đơn", systemImage: "printer") }
                .help("In đơn (⌘P). Có ảnh căn cước thì in kèm một trang hai mặt thẻ đúng cỡ thật.")
                .disabled(model.isBusy || model.preview == nil)
            Menu {
                Button("Word (.docx)") { model.export(.word, window: window) }
                Button(model.cards.isEmpty ? "PDF" : "PDF (đơn và căn cước)") { model.export(.pdf, window: window) }
            } label: {
                Label("Xuất file", systemImage: "square.and.arrow.up")
            }
            .help("Xuất file Word hoặc PDF")
            .disabled(model.isBusy || model.preview == nil)
            Button { model.askToSave() } label: { Label("Lưu vào hồ sơ", systemImage: "tray.and.arrow.down") }
                .help(model.isSigned
                    ? "Lưu đơn đã ký và căn cước thành hồ sơ đơn trong thư mục xuất."
                    : "Lưu vào hồ sơ: cần chữ ký và hai mặt căn cước.")
                .disabled(model.isBusy || model.preview == nil)
            Button {
                if model.signature != nil || !model.cards.isEmpty { confirmsNew = true } else { model.startNew() }
            } label: { Label("Đơn mới", systemImage: "doc.badge.plus") }
                .help("Đơn mới cho người kế tiếp. Giữ mẫu và địa bàn.")
                .disabled(!model.hasContent)
        }
        .labelStyle(.iconOnly)
    }
}

// MARK: Form

/// Ô gõ có danh sách gợi ý: gõ tự do, hoặc chọn một câu có sẵn ở mũi tên.
private struct SuggestField: View {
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
private struct LandUseField: View {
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
                        Toggle("\(item.code) · \(item.name)", isOn: Binding(get: { chosen.contains(item.code) }, set: { _ in toggle(item.code) }))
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

private struct LandFormFields: View {
    @ObservedObject var model: LandFormModel
    let edit: (LandLocality) -> Void

    private static let labelWidth: CGFloat = 132

    private func row<Content: View>(_ label: String, @ViewBuilder _ content: () -> Content) -> some View {
        HStack(alignment: .firstTextBaseline, spacing: 8) {
            Text(label).foregroundStyle(.secondary).frame(width: Self.labelWidth, alignment: .trailing)
            content().frame(maxWidth: .infinity, alignment: .leading)
        }
    }

    private func field(_ label: String, _ text: Binding<String>) -> some View {
        row(label) { TextField(label, text: text).labelsHidden().textFieldStyle(.roundedBorder) }
    }

    private func heading(_ text: String) -> some View {
        Text(text).font(.headline).frame(maxWidth: .infinity, alignment: .leading).padding(.top, 6)
    }

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 6) {
                Picker("Mẫu đơn", selection: $model.form.template) {
                    ForEach(LandFormTemplate.allCases) { Text($0.title).tag($0) }
                }
                .pickerStyle(.segmented)
                .labelsHidden()
                .help("Mẫu đơn. Đổi mẫu giữ các ô đã gõ.")
                localityRow

                heading("1. Người sử dụng đất")
                field("Họ và tên", $model.form.fullName)
                field("Số CCCD", $model.form.idNumber)
                row("Địa chỉ") { SuggestField(title: "Địa chỉ", text: $model.form.address, choices: model.addressChoices) }
                field("Điện thoại", $model.form.phone)
                field("Hộp thư điện tử", $model.form.email)

                heading("2. Thửa đất đăng ký")
                if model.form.template.hasParcelTable { parcelList } else { singleParcel }

                heading("3. Giấy tờ nộp kèm")
                ForEach(0..<3, id: \.self) { index in
                    field("(\(index + 1))", Binding(
                        get: { model.form.attachments.indices.contains(index) ? model.form.attachments[index] : "" },
                        set: { value in
                            while model.form.attachments.count <= index { model.form.attachments.append("") }
                            model.form.attachments[index] = value
                        }))
                }
            }
            .padding(16)
        }
        .background(Color(nsColor: .windowBackgroundColor))
    }

    @ViewBuilder private var localityRow: some View {
        row("Địa bàn") {
            HStack(spacing: 6) {
                if model.localities.isEmpty {
                    Button("Khai địa bàn…") { edit(LandLocality()) }
                        .help("Xã hay phường đang làm: dùng cho dòng Kính gửi, địa danh dòng ký, địa chỉ theo thôn và mã hồ sơ.")
                } else {
                    Picker("Địa bàn", selection: $model.localityID) {
                        ForEach(model.localities) { Text($0.title.isEmpty ? "Chưa đặt tên" : $0.title).tag(Optional($0.id)) }
                    }
                    .labelsHidden()
                    Button { if let current = model.locality { edit(current) } } label: { Label("Sửa địa bàn", systemImage: "pencil") }
                        .help("Sửa địa bàn: tên, tỉnh, mã xã, danh sách thôn.")
                    Button { edit(LandLocality()) } label: { Label("Thêm địa bàn", systemImage: "plus") }
                        .help("Thêm địa bàn khác")
                }
            }
            .labelStyle(.iconOnly)
        }
    }

    @ViewBuilder private var singleParcel: some View {
        row("Thửa đất số") {
            HStack(spacing: 8) {
                TextField("Thửa đất số", text: $model.form.parcel.number).labelsHidden().textFieldStyle(.roundedBorder)
                Text("Tờ số").foregroundStyle(.secondary).fixedSize()
                TextField("Tờ bản đồ số", text: $model.form.parcel.sheet).labelsHidden().textFieldStyle(.roundedBorder)
            }
        }
        row("Diện tích (m²)") {
            HStack(spacing: 8) {
                TextField("Diện tích", text: $model.form.parcel.area).labelsHidden().textFieldStyle(.roundedBorder)
                Text("Loại đất").foregroundStyle(.secondary).fixedSize()
                LandUseField(text: $model.form.parcel.landUse, codes: LandUseCatalog.codes(for: model.form.template))
            }
        }
        row("Địa chỉ thửa đất") {
            SuggestField(title: "Địa chỉ thửa đất", text: $model.form.parcel.address, choices: model.addressChoices)
        }
        row("Sử dụng từ") {
            TextField("Năm hoặc ngày/tháng/năm", text: $model.form.since).labelsHidden().textFieldStyle(.roundedBorder)
                .help("Sử dụng từ thời điểm: gõ năm (1993) hoặc ngày/tháng/năm (15/10/1993).")
        }
        row("Thời hạn đề nghị") { SuggestField(title: "Thời hạn", text: $model.form.parcel.term, choices: LandUseCatalog.terms) }
        row("Nguồn gốc sử dụng") { SuggestField(title: "Nguồn gốc", text: $model.form.parcel.origin, choices: LandUseCatalog.origins) }
    }

    @ViewBuilder private var parcelList: some View {
        let codes = LandUseCatalog.codes(for: model.form.template)
        ForEach($model.form.parcels) { $parcel in
            let number = (model.form.parcels.firstIndex { $0.id == parcel.id } ?? 0) + 1
            VStack(spacing: 6) {
                HStack(spacing: 6) {
                    Text("\(number)").font(.callout.monospacedDigit()).foregroundStyle(.secondary).frame(width: 18, alignment: .trailing)
                    TextField("Thửa", text: $parcel.number).textFieldStyle(.roundedBorder).help("Thửa đất số")
                    TextField("Tờ", text: $parcel.sheet).textFieldStyle(.roundedBorder).help("Tờ bản đồ số")
                    TextField("Diện tích", text: $parcel.area).textFieldStyle(.roundedBorder).help("Diện tích (m²)")
                    LandUseField(text: $parcel.landUse, codes: codes)
                    Button(role: .destructive) { model.form.parcels.removeAll { $0.id == parcel.id } } label: {
                        Label("Bỏ thửa \(number)", systemImage: "minus.circle")
                    }
                    .buttonStyle(.borderless)
                    .labelStyle(.iconOnly)
                    .help("Bỏ dòng thửa \(number)")
                }
                HStack(spacing: 6) {
                    Color.clear.frame(width: 18, height: 1)
                    SuggestField(title: "Địa chỉ thửa đất", text: $parcel.address, choices: model.addressChoices)
                }
                HStack(spacing: 6) {
                    Color.clear.frame(width: 18, height: 1)
                    SuggestField(title: "Thời hạn", text: $parcel.term, choices: LandUseCatalog.terms).frame(maxWidth: 150)
                    SuggestField(title: "Nguồn gốc", text: $parcel.origin, choices: LandUseCatalog.origins)
                }
            }
            .padding(8)
            .background(RoundedRectangle(cornerRadius: 8).fill(Color(nsColor: .controlBackgroundColor)))
        }
        Button { model.form.parcels.append(LandParcel()) } label: { Label("Thêm thửa", systemImage: "plus") }
            .help("Thêm một dòng thửa. Dòng để trống không in.")
    }
}

// MARK: Căn cước và chữ ký

/// Ba ô: mặt trước, mặt sau, chữ ký. Ô trống bấm để chọn file; ô có ảnh có nút bỏ.
private struct LandFormAttachments: View {
    @ObservedObject var model: LandFormModel
    let window: NSWindow?

    private func image(_ item: FormLinkItem) -> NSImage? {
        let data = item == .signature ? model.signature : model.cards[item]?.jpeg
        return data.flatMap(NSImage.init(data:))
    }

    private func slot(_ item: FormLinkItem) -> some View {
        let warnings = model.cards[item]?.warnings ?? []
        return ZStack(alignment: .topTrailing) {
            if let picture = image(item) {
                Image(nsImage: picture)
                    .resizable()
                    .aspectRatio(contentMode: .fit)
                    .padding(item == .signature ? 6 : 0)
                    .frame(maxWidth: .infinity, maxHeight: .infinity)
                    .background(Color.white)
                    .clipShape(RoundedRectangle(cornerRadius: 6))
                    .overlay(RoundedRectangle(cornerRadius: 6).strokeBorder(Color.secondary.opacity(0.3)))
                    .accessibilityLabel(item.title)
                HStack(spacing: 2) {
                    if !warnings.isEmpty {
                        Image(systemName: "exclamationmark.triangle.fill").foregroundStyle(.orange)
                            .help(warnings.joined(separator: "\n"))
                    }
                    Button { model.remove(item) } label: {
                        // Dấu × trắng trên nền tròn sẫm: thấy được cả trên ảnh thẻ sáng lẫn ô chữ ký nền trắng.
                        Label("Bỏ \(item.title.lowercased())", systemImage: "xmark.circle.fill")
                            .symbolRenderingMode(.palette)
                            .foregroundStyle(.white, .black.opacity(0.55))
                    }
                    .buttonStyle(.borderless)
                    .labelStyle(.iconOnly)
                    .help("Bỏ \(item.title.lowercased())")
                }
                .padding(3)
            } else {
                Button { model.pickFile(for: item, window: window) } label: {
                    VStack(spacing: 2) {
                        Image(systemName: item == .signature ? "signature" : "person.text.rectangle")
                        Text(item.title).font(.caption2)
                    }
                    .foregroundStyle(.secondary)
                    .frame(maxWidth: .infinity, maxHeight: .infinity)
                    .contentShape(Rectangle())
                }
                .buttonStyle(.plain)
                .background(RoundedRectangle(cornerRadius: 6).strokeBorder(Color.secondary.opacity(0.4), style: StrokeStyle(lineWidth: 1, dash: [4])))
                .help("\(item.title): chụp bằng điện thoại qua mã QR ở thanh công cụ, hoặc bấm để chọn file ảnh.")
            }
        }
        // Tỷ lệ của thẻ, để ba ô đều nhau và ảnh thẻ vừa khít.
        .frame(width: Self.height * 85.6 / 54, height: Self.height)
    }

    static let height: CGFloat = 58

    var body: some View {
        HStack(spacing: 8) {
            ForEach(FormLinkItem.allCases, id: \.self) { slot($0) }
            if model.isReadingCards || model.receiving > 0 {
                ProgressView().controlSize(.small).help("Đang xử lý ảnh vừa nhận…")
            }
        }
    }
}

/// Mã QR để điện thoại mở trang chụp căn cước và ký tên cho đơn đang mở.
private struct LandFormLinkPanel: View {
    @ObservedObject var model: LandFormModel

    var body: some View {
        VStack(alignment: .leading, spacing: 10) {
            if let hub = model.link {
                if let qr = hub.qr {
                    Image(decorative: qr, scale: 1)
                        .interpolation(.none)
                        .resizable()
                        .frame(width: 220, height: 220)
                        .clipShape(RoundedRectangle(cornerRadius: 8))
                        .frame(maxWidth: .infinity)
                }
                Text(hub.url)
                    .font(.callout.monospaced())
                    .textSelection(.enabled)
                    .frame(maxWidth: .infinity)
                Text("Điện thoại cùng Wi-Fi với Mac: mở Camera, quét mã, chụp hai mặt căn cước rồi ký trên màn hình. Xong người này bấm Đơn mới, điện thoại tự sang đơn kế tiếp.")
                    .font(.caption)
                    .foregroundStyle(.secondary)
                    .fixedSize(horizontal: false, vertical: true)
                HStack {
                    Button {
                        NSPasteboard.general.clearContents()
                        NSPasteboard.general.setString(hub.url, forType: .string)
                        model.say("Đã chép liên kết.")
                    } label: { Label("Chép liên kết", systemImage: "doc.on.doc") }
                        .help("Chép liên kết để gửi cho máy không quét được mã QR.")
                    Spacer()
                    Button(role: .destructive) { model.stopLink() } label: { Label("Dừng nhận", systemImage: "stop.circle") }
                        .help("Đóng cổng nhận. Ảnh đã gửi vẫn ở trên đơn.")
                }
            } else {
                HStack(spacing: 8) {
                    if model.isStartingLink { ProgressView().controlSize(.small) }
                    Button("Mở nhận từ điện thoại") { Task { await model.startLink() } }
                        .disabled(model.isStartingLink)
                }
                .frame(maxWidth: .infinity)
            }
        }
        .padding(14)
        .frame(width: 290)
        .task { await model.startLink() }
    }
}

// MARK: Xem trước

private struct LandFormPreview: View {
    @ObservedObject var model: LandFormModel
    let window: NSWindow?

    var body: some View {
        let count = model.preview?.pageCount ?? 0
        VStack(spacing: 0) {
            if let problem = model.problem {
                ContentUnavailableView("Chưa dựng được đơn", systemImage: "exclamationmark.triangle", description: Text(problem))
                    .frame(maxWidth: .infinity, maxHeight: .infinity)
            } else {
                PDFKitView(document: model.preview, pageIndex: $model.previewPage)
            }
            Divider()
            // Ảnh in kèm đơn nằm ngay dưới bản xem trước: thấy đủ hay thiếu mà không phải cuộn form.
            HStack(spacing: 10) {
                LandFormAttachments(model: model, window: window)
                Spacer(minLength: 8)
                if count > 1 {
                    ControlGroup {
                        Button { model.previewPage = max(model.previewPage - 1, 0) } label: { Label("Trang trước", systemImage: "chevron.left") }
                            .disabled(model.previewPage == 0)
                            .help("Trang trước")
                        Button { model.previewPage = min(model.previewPage + 1, count - 1) } label: { Label("Trang sau", systemImage: "chevron.right") }
                            .disabled(model.previewPage >= count - 1)
                            .help("Trang sau")
                    }
                    .labelStyle(.iconOnly)
                    .fixedSize()
                    Text("Trang \(model.previewPage + 1)/\(count)").font(.callout).foregroundStyle(.secondary).monospacedDigit().fixedSize()
                }
            }
            .padding(.horizontal, 12)
            .padding(.vertical, 8)
            .background(.bar)
        }
    }
}

// MARK: Hộp thoại

/// Lưu hồ sơ đơn: thiếu gì thì chỉ liệt kê; đủ thì chọn thôn rồi lưu.
private struct LandFormSaveSheet: View {
    @EnvironmentObject private var app: AppModel
    @ObservedObject var model: LandFormModel
    @State var prompt: LandFormSavePrompt
    @Environment(\.dismiss) private var dismiss

    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            Text("Lưu vào hồ sơ đơn").font(.headline)
            if prompt.missing.isEmpty {
                LabeledContent("Mã hồ sơ") { Text(prompt.code).font(.body.monospaced()).textSelection(.enabled) }
                if prompt.hamlets.isEmpty {
                    TextField("Thôn", text: $prompt.hamlet, prompt: Text("Tên thôn hoặc tổ dân phố"))
                } else {
                    Picker("Thôn", selection: $prompt.hamlet) {
                        Text("Chọn thôn").tag("")
                        ForEach(prompt.hamlets, id: \.self) { Text($0).tag($0) }
                    }
                }
                Text("Ghi \(prompt.code) - GCN.pdf (đơn đã ký) và \(prompt.code) - GT.pdf (căn cước) vào \(LandFormModel.caseFolderName)/\(prompt.hamlet.isEmpty ? "<thôn>" : prompt.hamlet) trong thư mục xuất.")
                    .font(.caption)
                    .foregroundStyle(.secondary)
                    .fixedSize(horizontal: false, vertical: true)
            } else {
                Text("Còn thiếu:").foregroundStyle(.secondary)
                ForEach(prompt.missing, id: \.self) { Label($0, systemImage: "circle").labelStyle(.titleAndIcon) }
            }
            HStack {
                Spacer()
                Button(prompt.missing.isEmpty ? "Thôi" : "Đóng") { dismiss() }.keyboardShortcut(.cancelAction)
                if prompt.missing.isEmpty {
                    Button("Lưu") {
                        let root = app.exportFolder.appendingPathComponent(LandFormModel.caseFolderName)
                        Task { await model.save(prompt, root: root) }
                    }
                        .keyboardShortcut(.defaultAction)
                        .disabled(LandForm.tidy(prompt.hamlet).isEmpty || model.isBusy)
                }
            }
        }
        .padding(18)
        .frame(width: 420)
    }
}

/// Khai một địa bàn: cấp, tên, tỉnh, mã xã, danh sách thôn (mỗi dòng một thôn).
private struct LandLocalityEditor: View {
    @ObservedObject var model: LandFormModel
    @State var draft: LandLocality
    @State private var hamletText = ""
    @Environment(\.dismiss) private var dismiss

    private var isKnown: Bool { model.localities.contains { $0.id == draft.id } }

    private var cleaned: LandLocality {
        var made = draft
        made.name = LandForm.tidy(made.name)
        made.province = LandForm.tidy(made.province)
        made.communeCode = made.communeCode.filter(\.isNumber)
        made.hamlets = hamletText.split(whereSeparator: \.isNewline).map { LandForm.tidy(String($0)) }.filter { !$0.isEmpty }
        return made
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            Text(isKnown ? "Sửa địa bàn" : "Thêm địa bàn").font(.headline)
            Form {
                Picker("Cấp", selection: $draft.level) {
                    ForEach(LandLocality.Level.allCases, id: \.self) { Text($0.rawValue).tag($0) }
                }
                .pickerStyle(.segmented)
                TextField("Tên", text: $draft.name, prompt: Text("Cẩm Lý"))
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
            let preview = cleaned
            if !preview.recipient.isEmpty {
                Text("Kính gửi: \(preview.recipient)").font(.caption).foregroundStyle(.secondary)
            }
            HStack {
                if isKnown {
                    Button("Xóa địa bàn", role: .destructive) {
                        model.remove(locality: draft.id)
                        dismiss()
                    }
                }
                Spacer()
                Button("Thôi") { dismiss() }.keyboardShortcut(.cancelAction)
                Button("Lưu") {
                    model.upsert(cleaned)
                    dismiss()
                }
                .keyboardShortcut(.defaultAction)
                .disabled(cleaned.name.isEmpty)
            }
        }
        .padding(18)
        .frame(width: 440)
        .onAppear { hamletText = draft.hamlets.joined(separator: "\n") }
    }
}

// MARK: Menu

/// Mục mở cửa sổ Đơn đăng ký trong menu Tệp.
struct LandFormCommand: View {
    @Environment(\.openWindow) private var openWindow

    var body: some View {
        Button("Đơn đăng ký đất đai…") { openWindow(id: LandFormModel.windowID) }
            .keyboardShortcut("d", modifiers: [.command, .shift])
    }
}

/// Mục In của menu Tệp khi cửa sổ Đơn đăng ký ở trước.
struct LandFormPrintCommands: View {
    @ObservedObject var form: LandFormModel

    var body: some View {
        let blocked = form.isBusy || form.preview == nil
        Button("In đơn…") { form.print(window: NSApp.keyWindow) }
            .keyboardShortcut("p")
            .disabled(blocked)
        Button("Xuất đơn thành PDF…") { form.export(.pdf, window: NSApp.keyWindow) }
            .keyboardShortcut("p", modifiers: [.command, .option])
            .disabled(blocked)
        Button("Xuất đơn thành Word…") { form.export(.word, window: NSApp.keyWindow) }
            .disabled(blocked)
    }
}
