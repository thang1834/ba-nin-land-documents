import AppKit
import SmartDocCore
import SwiftUI
import UniformTypeIdentifiers

/// Ô nhập, đổi, xóa khóa API của một nhà cung cấp. Dùng trong sheet Đọc phiếu, và dùng lại được ở Cài đặt.
struct LandFormAIKeyField: View {
    let provider: ParcelSlipProvider
    /// Gọi sau khi khóa được lưu hoặc xóa.
    var onChange: () -> Void = {}
    @State private var text = ""
    @State private var problem: String?
    @State private var hasKey = false

    private func refresh() { hasKey = !LandFormAIKeys.key(for: provider).isEmpty }

    private func save() {
        do {
            try LandFormAIKeys.save(text, for: provider)
            text = ""
            problem = nil
            refresh()
            onChange()
        } catch {
            problem = error.localizedDescription
        }
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 5) {
            HStack(spacing: 6) {
                SecureField("Khóa API", text: $text,
                            prompt: Text(hasKey ? "Đã có khóa. Dán khóa mới để đổi." : "Dán khóa API của \(provider.title)"))
                    .labelsHidden()
                    .textFieldStyle(.roundedBorder)
                    .onSubmit(save)
                Button("Lưu", action: save)
                    .disabled(text.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty)
                if hasKey {
                    Button(role: .destructive) {
                        LandFormAIKeys.clear(for: provider)
                        text = ""
                        refresh()
                        onChange()
                    } label: { Label("Xóa khóa", systemImage: "trash") }
                        .labelStyle(.iconOnly)
                        .help("Xóa khóa API của \(provider.title) khỏi Keychain của máy này")
                }
            }
            Group {
                if let problem {
                    Text(problem).foregroundStyle(.red)
                } else {
                    // Trang tạo khóa là liên kết, bấm là mở trình duyệt.
                    let page = "[\(provider.keyPage)](https://\(provider.keyPage))"
                    let note = "Khóa của \(provider.title) lưu trong Keychain của máy này. Tạo khóa tại \(page)."
                    Text((try? AttributedString(markdown: note)) ?? AttributedString(note)).foregroundStyle(.secondary)
                }
            }
            .font(.caption)
            .fixedSize(horizontal: false, vertical: true)
        }
        .onAppear(perform: refresh)
        .onChange(of: provider) { text = ""; problem = nil; refresh() }
    }
}

/// Sheet "Đọc phiếu bằng AI": ảnh phiếu bên trái, bảng kết quả sửa được bên phải. Ảnh phiếu lấy từ file, bộ nhớ tạm, iPhone
/// (Continuity Camera) hay điện thoại qua mã QR; đường nào cũng vào `LandFormSlipModel.load(image:)`.
struct LandFormSlipSheet: View {
    @ObservedObject var draft: LandFormDraft
    @StateObject private var model: LandFormSlipModel
    @State private var dropTargeted = false
    @State private var zoomed = false
    @State private var asksHow = false
    @State private var showsLink = false
    @AppStorage(ContinuityCapture.storageKey) private var capture = ContinuityCapture.preferred
    @Environment(\.dismiss) private var dismiss

    init(draft: LandFormDraft, model: LandFormSlipModel? = nil) {
        self.draft = draft
        _model = StateObject(wrappedValue: model ?? LandFormSlipModel())
    }

    private var hasRows: Bool { !draft.record.form.filledParcels.isEmpty }

    private func deliver(replacing: Bool) {
        model.deliver(to: draft, replacing: replacing)
        dismiss()
    }

    private func pickImage() {
        let panel = NSOpenPanel()
        panel.allowedContentTypes = [.image, .pdf]
        panel.allowsMultipleSelection = false
        panel.prompt = "Chọn"
        panel.message = "Chọn ảnh phiếu kê thửa (HEIC, JPEG, PNG) hoặc bản quét PDF."
        panel.begin { response in
            guard response == .OK, let url = panel.url else { return }
            model.load(file: url)
        }
    }

    private func drop(_ providers: [NSItemProvider]) -> Bool {
        guard let provider = providers.first else { return false }
        if provider.hasItemConformingToTypeIdentifier(UTType.fileURL.identifier) {
            _ = provider.loadObject(ofClass: URL.self) { url, _ in
                guard let url else { return }
                Task { @MainActor in model.load(file: url) }
            }
            return true
        }
        guard provider.hasItemConformingToTypeIdentifier(UTType.image.identifier) else { return false }
        _ = provider.loadDataRepresentation(forTypeIdentifier: UTType.image.identifier) { data, _ in
            guard let data else { return }
            Task { @MainActor in model.load(image: data) }
        }
        return true
    }

    var body: some View {
        VStack(spacing: 0) {
            HStack(spacing: 12) {
                Text("Đọc phiếu bằng AI").font(.headline)
                // Đã có ảnh: các cách lấy ảnh khác lên đầu sheet, để chụp lại mà không mất bảng kết quả khỏi tầm mắt.
                if model.picture != nil { sources }
                Spacer()
                Picker("Nhà cung cấp", selection: $model.provider) {
                    ForEach(ParcelSlipProvider.allCases) { Text($0.title).tag($0) }
                }
                .pickerStyle(.segmented)
                .labelsHidden()
                .fixedSize()
                .disabled(model.isReading)
                .help("AI đọc phiếu: Claude (Anthropic), ChatGPT (OpenAI) hoặc Grok (xAI). Mỗi nhà một khóa API riêng.")
            }
            .padding(.horizontal, 16)
            .padding(.vertical, 10)
            Divider()
            HStack(spacing: 0) {
                imagePane.frame(minWidth: 320, maxWidth: .infinity, maxHeight: .infinity)
                Divider()
                resultPane.frame(width: 430).frame(maxHeight: .infinity)
            }
            Divider()
            footer.padding(.horizontal, 16).padding(.vertical, 10)
        }
        .frame(minWidth: 820, idealWidth: 900, minHeight: 540, idealHeight: 600)
        .confirmationDialog("Bảng thửa của đơn đã có dòng", isPresented: $asksHow) {
            Button("Thêm vào cuối") { deliver(replacing: false) }
            Button("Thay các dòng đang có", role: .destructive) { deliver(replacing: true) }
            Button("Hủy", role: .cancel) {}
        } message: {
            Text("Đưa \(model.rows.count) dòng đọc được vào sau các dòng đang có, hay thay hẳn các dòng đó?")
        }
        // Ảnh phiếu điện thoại gửi qua mã QR vào thẳng sheet này, chừng nào sheet còn mở.
        .onAppear { LandFormLink.shared.openSlip(model, caseID: draft.caseID) }
        .onDisappear {
            model.cancel()
            LandFormLink.shared.closeSlip(model)
        }
        // Ảnh mới tới (thường là từ điện thoại): đóng ô mã QR để thấy ảnh.
        .onChange(of: model.imageSerial) { showsLink = false }
    }

    // MARK: Ảnh

    /// Nhãn chỉ biểu tượng, khung biểu tượng cao bằng nhau: biểu tượng dán (`doc.on.clipboard`) cao hơn các biểu tượng
    /// khác, để tự nhiên thì nút dán nhô hơn cả hàng.
    private func icon(_ title: String, _ symbol: String) -> some View {
        Label { Text(title) } icon: { Image(systemName: symbol).frame(height: 16) }
    }

    /// Các cách lấy ảnh phiếu, chỉ biểu tượng: file trên Mac, bộ nhớ tạm, iPhone qua Continuity Camera, điện thoại qua mã QR.
    private var sources: some View {
        HStack(spacing: 6) {
            Button(action: pickImage) { icon("Chọn ảnh", "photo") }
                .help("Chọn ảnh hoặc PDF trên Mac")
            Button { model.paste() } label: { icon("Dán ảnh", "doc.on.clipboard") }
                .help("Dán ảnh từ bộ nhớ tạm")
            // Một iPhone thì vào thẳng cách chụp đang chọn ở khung quét (Quét tài liệu hay Chụp ảnh); giữ ⌥ để chọn cách khác.
            ContinuityScanButton(title: "Chụp bằng iPhone", symbol: "iphone.rear.camera", prominent: false,
                                 onReceive: { model.take($0) }, onOpen: {}, iconOnly: true, capture: capture)
                .help(capture == .photo
                    ? "Chụp bằng iPhone (Continuity Camera): chụp một tấm ảnh. Giữ ⌥ khi bấm để chọn Quét tài liệu."
                    : "Chụp bằng iPhone (Continuity Camera): quét tài liệu, tự cắt và nắn thẳng. Giữ ⌥ khi bấm để chọn Chụp ảnh.")
            Button { showsLink.toggle() } label: { icon("Chụp bằng điện thoại qua mã QR", "qrcode") }
                .help("Chụp bằng điện thoại qua mã QR (cùng Wi-Fi)")
                .popover(isPresented: $showsLink, arrowEdge: .bottom) { LandFormLinkPanel(link: .shared, purpose: .slip) }
        }
        .labelStyle(.iconOnly)
        .disabled(model.isReading)
    }

    private var imagePane: some View {
        ZStack {
            Color(nsColor: .underPageBackgroundColor)
            if let picture = model.picture {
                GeometryReader { proxy in
                    ScrollView([.horizontal, .vertical]) {
                        Image(nsImage: picture)
                            .resizable()
                            .aspectRatio(contentMode: .fit)
                            .frame(width: proxy.size.width * (zoomed ? 2 : 1), height: proxy.size.height * (zoomed ? 2 : 1))
                            .accessibilityLabel("Ảnh phiếu kê thửa")
                    }
                }
                .onTapGesture { zoomed.toggle() }
                .help(zoomed ? "Bấm để thu nhỏ" : "Bấm vào ảnh để phóng to")
            } else {
                VStack(spacing: 12) {
                    Image(systemName: "doc.text.viewfinder").font(.system(size: 34)).foregroundStyle(.secondary)
                    Text("Thả ảnh phiếu kê thửa vào đây").foregroundStyle(.secondary)
                    sources.controlSize(.large)
                }
                .padding(20)
            }
            if dropTargeted {
                RoundedRectangle(cornerRadius: 8).strokeBorder(Color.accentColor, lineWidth: 3).padding(6)
            }
        }
        .onDrop(of: [.fileURL, .image], isTargeted: $dropTargeted, perform: drop)
        .onPasteCommand(of: [.image, .pdf, .fileURL]) { _ in model.paste() }
    }

    // MARK: Kết quả

    @ViewBuilder private var resultPane: some View {
        VStack(alignment: .leading, spacing: 10) {
            sendBox
            if case .failed(let message) = model.phase {
                Label(message, systemImage: "exclamationmark.triangle.fill")
                    .foregroundStyle(.orange)
                    .font(.callout)
                    .fixedSize(horizontal: false, vertical: true)
            }
            if model.suggestsStronger, !model.isReading {
                HStack(spacing: 8) {
                    Text(model.rows.isEmpty ? "Loại kỹ hơn có thể đọc được." : "Nhiều dòng chưa chắc.")
                        .font(.callout)
                        .foregroundStyle(.secondary)
                    Button("Đọc lại bằng loại kỹ hơn") { model.read(stronger: true) }
                        .help("Gửi lại ảnh này, đọc bằng \(model.provider.strongerModel) (tốn hơn). Lựa chọn Model không đổi.")
                }
            }
            if !model.rows.isEmpty { results }
            Spacer(minLength: 0)
        }
        .padding(14)
    }

    /// Câu báo gửi ảnh, nút Đọc, model và khóa của nhà đang chọn.
    @ViewBuilder private var sendBox: some View {
        VStack(alignment: .leading, spacing: 8) {
            HStack(spacing: 8) {
                if model.isReading {
                    ProgressView().controlSize(.small)
                    Text("Đang đọc bằng \(model.provider.title)…").foregroundStyle(.secondary)
                    Spacer()
                    Button("Hủy") { model.cancel() }
                } else {
                    Label(model.sendNotice, systemImage: "arrow.up.forward.circle")
                        .font(.callout)
                        .fixedSize(horizontal: false, vertical: true)
                    Spacer(minLength: 4)
                    if model.hasKey {
                        // Ảnh vào sheet là đọc ngay; nút này để đọc lại. Không gán phím Return: gửi lại ảnh ra khỏi máy
                        // phải là một lần bấm có chủ ý, không phải do lỡ nhấn Return khi đang sửa một ô.
                        Button(model.rows.isEmpty ? "Đọc" : "Đọc lại") { model.read() }
                            .disabled(model.image == nil)
                            .help(model.image == nil ? "Chọn ảnh phiếu trước."
                                : "Gửi ảnh cho \(model.provider.company) và đọc các dòng của phiếu.")
                    } else {
                        Button("Nhập khóa API…") { model.editsKey = true }
                            .help("Cần khóa API của \(model.provider.title) để đọc phiếu.")
                    }
                }
            }
            Divider()
            aiSettings
            if model.editsKey {
                LandFormAIKeyField(provider: model.provider) { model.refreshKey() }
            }
        }
        .padding(10)
        .background(RoundedRectangle(cornerRadius: 8).fill(Color(nsColor: .controlBackgroundColor)))
    }

    /// Chữ trên nút menu model: mức đang chọn và tên model sẽ gọi, để biết ngay đang dùng loại rẻ hay loại tốn hơn.
    private var modelTitle: String {
        switch model.modelChoice {
        case .saver: return "Tiết kiệm · \(model.provider.defaultModel)"
        case .stronger: return "Kỹ hơn · \(model.provider.strongerModel)"
        case .other: return "Model khác"
        }
    }

    private func menuTitle(_ choice: LandFormAIModelChoice) -> String {
        switch choice {
        case .saver: return "Tiết kiệm · \(model.provider.defaultModel)"
        case .stronger: return "Kỹ hơn · \(model.provider.strongerModel) (tốn hơn)"
        case .other: return "Model khác…"
        }
    }

    /// Model và khóa API của nhà đang chọn, gọn trong một dòng luôn thấy (thay cho mục Tùy chọn phải mở ra): menu model,
    /// ô tên model khi chọn Khác, nút chìa khóa mở hay đóng ô khóa.
    private var aiSettings: some View {
        HStack(spacing: 8) {
            Menu {
                // Toggle chứ không phải Picker kiểu inline: Picker inline thêm vạch ngăn ở đầu và cuối menu.
                ForEach([LandFormAIModelChoice.saver, .stronger, .other], id: \.self) { choice in
                    Toggle(menuTitle(choice), isOn: Binding(get: { model.modelChoice == choice },
                                                            set: { if $0 { model.modelChoice = choice } }))
                }
            } label: {
                Label(modelTitle, systemImage: "cpu")
            }
            .menuStyle(.button)
            .buttonStyle(.borderless)
            .fixedSize()
            .help("Model \(model.provider.title) đọc phiếu. Tiết kiệm đủ cho phần lớn phiếu; Kỹ hơn đọc chữ khó tốt hơn nhưng tốn hơn.")
            if model.modelChoice == .other {
                TextField("Tên model", text: $model.customModel, prompt: Text(model.provider.defaultModel))
                    .labelsHidden()
                    .textFieldStyle(.roundedBorder)
                    .frame(maxWidth: 200)
                    .help("Tên model của \(model.provider.title). Để trống thì dùng loại tiết kiệm.")
            }
            Spacer(minLength: 0)
            Toggle(isOn: $model.editsKey) {
                Label("Khóa API", systemImage: model.hasKey ? "key.fill" : "key")
            }
            .toggleStyle(.button)
            .buttonStyle(.borderless)
            .labelStyle(.iconOnly)
            .help(model.hasKey ? "Đổi hoặc xóa khóa API của \(model.provider.title)" : "Nhập khóa API của \(model.provider.title)")
        }
        .font(.callout)
        .disabled(model.isReading)
    }

    private static func path(_ column: ParcelCell.Column) -> WritableKeyPath<ParcelSlipRow, String> {
        switch column {
        case .sheet: return \.sheet
        case .number: return \.number
        case .area: return \.area
        }
    }

    private func field(_ row: Binding<ParcelSlipRow>, _ path: WritableKeyPath<ParcelSlipRow, String>, _ title: String) -> some View {
        TextField(title, text: row[dynamicMember: path]).labelsHidden().textFieldStyle(.roundedBorder)
    }

    @ViewBuilder private var results: some View {
        if !model.holderName.isEmpty {
            Text("Tên trên phiếu: \(model.holderName)").font(.callout).textSelection(.enabled)
        }
        if !model.remarks.isEmpty {
            Label(model.remarks, systemImage: "info.circle").font(.callout).foregroundStyle(.secondary)
                .fixedSize(horizontal: false, vertical: true)
        }
        // Cột theo đúng thứ tự người dùng đã xếp ở bảng thửa của đơn.
        let columns = draft.memory.parcelColumns
        HStack(spacing: 6) {
            Color.clear.frame(width: 20, height: 1)
            ForEach(columns, id: \.self) { Text($0.name).frame(maxWidth: .infinity, alignment: .leading) }
            Color.clear.frame(width: 18, height: 1)
        }
        .font(.caption)
        .foregroundStyle(.secondary)
        ScrollView {
            VStack(alignment: .leading, spacing: 4) {
                ForEach($model.rows) { $row in
                    let number = (model.rows.firstIndex { $0.id == row.id } ?? 0) + 1
                    VStack(alignment: .leading, spacing: 2) {
                        HStack(spacing: 6) {
                            Text("\(number)").font(.callout.monospacedDigit())
                                .foregroundStyle(row.unsure ? Color.orange : .secondary)
                                .frame(width: 20, alignment: .trailing)
                            ForEach(columns, id: \.self) { column in
                                field($row, Self.path(column), column.name).frame(maxWidth: .infinity)
                            }
                            Button(role: .destructive) { model.rows.removeAll { $0.id == row.id } } label: {
                                Label("Bỏ dòng \(number)", systemImage: "minus.circle")
                            }
                            .buttonStyle(.borderless)
                            .labelStyle(.iconOnly)
                            .frame(width: 18)
                            .help("Bỏ dòng \(number), không đưa vào đơn")
                        }
                        if row.unsure || !row.note.isEmpty {
                            Text(row.note.isEmpty ? "Chưa chắc: đối chiếu với ảnh." : row.note)
                                .font(.caption)
                                .foregroundStyle(row.unsure ? Color.orange : .secondary)
                                .padding(.leading, 26)
                        }
                    }
                    .padding(.vertical, 2)
                    .background(row.unsure ? RoundedRectangle(cornerRadius: 5).fill(Color.orange.opacity(0.12)) : nil)
                }
            }
        }
    }

    // MARK: Chân

    private var footer: some View {
        HStack(spacing: 10) {
            Spacer()
            Button("Đóng") { dismiss() }.keyboardShortcut(.cancelAction)
            Button(model.rows.isEmpty ? "Đưa vào đơn" : "Đưa \(model.rows.count) dòng vào đơn") {
                if hasRows { asksHow = true } else { deliver(replacing: false) }
            }
            // ⌘↩ chứ không phải ↩: Return đang dùng để sửa các ô kết quả.
            .keyboardShortcut(.return, modifiers: .command)
            .disabled(model.rows.isEmpty || model.isReading)
            .help("Thêm các dòng này vào bảng thửa của đơn (⌘↩), áp dòng mẫu (địa chỉ, loại đất, thời hạn, nguồn gốc).")
        }
    }
}
