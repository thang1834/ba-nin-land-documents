import AppKit
import PDFKit
import SmartDocCore
import SwiftUI
import UniformTypeIdentifiers

// Đơn đăng ký đất đai cho người chưa có GCN: gõ thông tin, app điền vào mẫu Word, xem trước, in, xuất Word/PDF. Căn cước
// hai mặt và chữ ký lấy từ điện thoại qua mã QR (hoặc từ GT của hồ sơ đang chọn), in kèm đơn. Chuyển từ trang "Nhập đơn
// đăng ký" của ba-nin-land-documents; phần điền mẫu, dựng PDF, đọc thẻ nằm trong lõi (`LandForm*`, `Docx*`, `CitizenCard*`,
// `FormLink*`).

/// Một mặt thẻ đang gắn với đơn. Chỉ nằm trong bộ nhớ: bấm Đơn mới hay thoát app là mất.
struct LandFormCard: Equatable {
    var jpeg: Data
    var cropped: Bool
    var warnings: [String]
}

struct LandFormAlert: Identifiable {
    let id = UUID()
    let title: String
    let message: String
}

/// Hộp hỏi trước khi lưu hồ sơ đơn: mã hồ sơ, thôn, và những gì còn thiếu (có thiếu thì chưa lưu được).
struct LandFormSavePrompt: Identifiable {
    let id = UUID()
    var code: String
    var hamlet: String
    var hamlets: [String]
    var missing: [String]
}

@MainActor
final class LandFormModel: NSObject, ObservableObject {
    static let shared = LandFormModel()
    static let windowID = "land-form"
    /// Thư mục con của thư mục xuất, đúng dạng `<thôn>/<mã>/` mà bước đọc đơn của ba-nin nhận (`bieu_mau_da_ky`).
    static let caseFolderName = "Đơn đăng ký"

    @Published var form: LandForm {
        didSet {
            guard form != oldValue else { return }
            if form.template != oldValue.template { templateChanged(from: oldValue.template) }
            changed()
        }
    }
    @Published var localities: [LandLocality] {
        didSet {
            guard localities != oldValue else { return }
            storeLocalities()
            changed()
        }
    }
    @Published var localityID: UUID? {
        didSet {
            guard localityID != oldValue else { return }
            defaults.set(localityID?.uuidString, forKey: Keys.locality)
            localityChanged()
            changed()
        }
    }
    @Published private(set) var cards: [FormLinkItem: LandFormCard] = [:]
    @Published private(set) var signature: Data?
    @Published private(set) var cardInfo: CitizenCardInfo?
    @Published private(set) var preview: PDFDocument?
    @Published var previewPage = 0
    /// Lý do chưa dựng được đơn; hiện thay bản xem trước.
    @Published private(set) var problem: String?
    @Published private(set) var notice: String?
    @Published var alert: LandFormAlert?
    @Published var savePrompt: LandFormSavePrompt?
    @Published private(set) var link: FormLinkHub?
    @Published private(set) var isStartingLink = false
    /// Đang lấy ảnh thẻ từ hồ sơ đang chọn.
    @Published private(set) var isReadingCards = false
    /// Số ảnh (từ điện thoại hay từ file) đang được cắt, chuẩn hóa.
    @Published private(set) var receiving = 0
    @Published private(set) var isBusy = false

    private let defaults: UserDefaults
    private var output: LandFormOutput?
    /// Mã của đơn đang mở, để điện thoại biết Mac đã sang người kế tiếp.
    private var session = PhoneLinkID.random(8)
    private var revision = 0
    private var generation = 0
    private var renderTask: Task<Void, Never>?
    private var noticeTask: Task<Void, Never>?
    private var printing: PDFDocument?

    private enum Keys {
        static let localities = "landFormLocalities"
        static let locality = "landFormLocality"
        static let template = "landFormTemplate"
    }

    init(defaults: UserDefaults = .standard) {
        self.defaults = defaults
        let saved = defaults.data(forKey: Keys.localities).flatMap { try? JSONDecoder().decode([LandLocality].self, from: $0) } ?? []
        localities = saved
        let chosen = defaults.string(forKey: Keys.locality).flatMap(UUID.init(uuidString:))
        localityID = saved.contains { $0.id == chosen } ? chosen : saved.first?.id
        let template = defaults.string(forKey: Keys.template).flatMap(LandFormTemplate.init(rawValue:)) ?? .residential
        form = Self.blank(template: template, locality: saved.first { $0.id == (chosen ?? saved.first?.id) })
        super.init()
        changed()
    }

    // MARK: Địa bàn

    var locality: LandLocality? { localities.first { $0.id == localityID } }

    /// Địa chỉ theo thôn của địa bàn đang chọn, để chọn nhanh ở ô Địa chỉ.
    var addressChoices: [String] { locality?.addresses ?? [] }

    func upsert(_ locality: LandLocality) {
        if let index = localities.firstIndex(where: { $0.id == locality.id }) { localities[index] = locality }
        else { localities.append(locality) }
        localityID = locality.id
    }

    func remove(locality id: UUID) {
        localities.removeAll { $0.id == id }
        if localityID == id { localityID = localities.first?.id }
    }

    private func storeLocalities() {
        defaults.set(try? JSONEncoder().encode(localities), forKey: Keys.localities)
    }

    /// Đổi địa bàn: mã loại đất chọn sẵn của mẫu đất ở theo địa bàn mới, nếu người dùng chưa chọn mã khác.
    private func localityChanged() {
        guard form.template == .residential else { return }
        let known = Set(LandLocality.Level.allCases.compactMap { LandLocality(level: $0).defaultResidentialCode })
        if form.parcel.landUse.isEmpty || known.contains(form.parcel.landUse) {
            form.parcel.landUse = locality?.defaultResidentialCode ?? ""
        }
    }

    // MARK: Form

    private static func blank(template: LandFormTemplate, locality: LandLocality?) -> LandForm {
        var form = LandForm(template: template)
        if template == .residential { form.parcel.landUse = locality?.defaultResidentialCode ?? "" }
        if template.hasParcelTable { form.parcels = [LandParcel(), LandParcel()] }
        return form
    }

    /// Đổi mẫu giữ các ô đã gõ. Mẫu nhiều thửa mở sẵn hai dòng; mã chọn sẵn của mẫu đất ở không theo sang mẫu nông nghiệp.
    private func templateChanged(from old: LandFormTemplate) {
        defaults.set(form.template.rawValue, forKey: Keys.template)
        if form.template.hasParcelTable, form.parcels.isEmpty { form.parcels = [LandParcel(), LandParcel()] }
        let preset = locality?.defaultResidentialCode
        if old == .residential, form.template != .residential, form.parcel.landUse == preset { form.parcel.landUse = "" }
        if form.template == .residential, form.parcel.landUse.isEmpty { form.parcel.landUse = preset ?? "" }
    }

    /// Đơn như sẽ in: "Kính gửi" và địa danh dòng ký theo địa bàn, ngày làm đơn là hôm nay.
    var composedForm: LandForm {
        var filled = form
        filled.recipient = locality?.recipient ?? ""
        filled.place = locality?.place ?? ""
        let today = Calendar(identifier: .gregorian).dateComponents([.day, .month, .year], from: Date())
        filled.day = today.day ?? filled.day
        filled.month = today.month ?? filled.month
        filled.year = today.year ?? filled.year
        return filled
    }

    /// Người kế tiếp: ô người, thửa, giấy tờ về mặc định; bỏ ảnh thẻ và chữ ký. Giữ mẫu và địa bàn.
    func startNew() {
        cards = [:]
        signature = nil
        cardInfo = nil
        session = PhoneLinkID.random(8)
        revision = 0
        previewPage = 0
        form = Self.blank(template: form.template, locality: locality)
        changed()
    }

    /// Đã gõ gì đó hay đã có ảnh. So chữ của các ô, không so mã của từng dòng thửa (mỗi dòng mới có mã riêng).
    var hasContent: Bool {
        Self.typed(form) != Self.typed(Self.blank(template: form.template, locality: locality)) || !cards.isEmpty || signature != nil
    }

    private static func typed(_ form: LandForm) -> LandForm {
        var plain = form
        let same = UUID(uuid: (0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0))
        plain.parcel.id = same
        plain.parcels = plain.parcels.filter { !$0.isBlank }.map { parcel in
            var row = parcel
            row.id = same
            return row
        }
        return plain
    }

    // MARK: Dựng bản xem trước

    private var cardImages: [Data] { [FormLinkItem.front, .back].compactMap { cards[$0]?.jpeg } }

    /// Gõ liên tục thì chỉ dựng sau khi ngừng một nhịp; bản dựng cũ về muộn bị bỏ.
    private func changed() {
        generation += 1
        let wanted = generation
        renderTask?.cancel()
        renderTask = Task { [weak self] in
            try? await Task.sleep(for: .milliseconds(220))
            guard !Task.isCancelled else { return }
            await self?.render(wanted)
        }
    }

    private func render(_ wanted: Int) async {
        let form = composedForm
        let signature = signature
        let cards = cardImages
        let result = await Task.detached(priority: .userInitiated) {
            Result { try LandFormComposer.compose(form, signature: signature, cards: cards) }
        }.value
        guard wanted == generation else { return }
        switch result {
        case .success(let made):
            output = made
            problem = nil
            let document = PDFDocument(data: made.pdf)
            preview = document
            previewPage = min(previewPage, max((document?.pageCount ?? 1) - 1, 0))
        case .failure(let error):
            output = nil
            preview = nil
            problem = error.localizedDescription
        }
    }

    /// Bản dựng của đúng những gì đang có trên form lúc gọi (không chờ nhịp gõ). nil khi chưa dựng được.
    func currentOutput() async -> LandFormOutput? {
        renderTask?.cancel()
        generation += 1
        await render(generation)
        return output
    }

    // MARK: Thông báo

    func say(_ text: String) {
        notice = text
        noticeTask?.cancel()
        let seconds = min(10, max(4, Double(text.count) / 14))
        noticeTask = Task {
            try? await Task.sleep(for: .seconds(seconds))
            if !Task.isCancelled { notice = nil }
        }
    }

    private func fail(_ title: String, _ error: Error) {
        alert = LandFormAlert(title: title, message: error.localizedDescription)
    }

    // MARK: Ảnh thẻ và chữ ký

    private func bump() {
        revision += 1
        changed()
    }

    var linkState: FormLinkState {
        var items: [String: FormLinkState.Entry] = [:]
        for (item, card) in cards { items[item.rawValue] = .init(cropped: card.cropped, warnings: card.warnings) }
        if signature != nil { items[FormLinkItem.signature.rawValue] = .init(cropped: true) }
        return FormLinkState(form: session, revision: revision, items: items, name: cardInfo?.fullName ?? "", number: cardInfo?.number ?? "")
    }

    /// Câu trả lời cho ảnh về muộn: Mac đã bấm Đơn mới trong lúc ảnh còn đang xử lý.
    static let movedOn = "Máy tính đã sang đơn khác — xem lại rồi chụp tiếp."

    /// Ảnh từ điện thoại hoặc từ file. Trả lời bằng câu hiện trên điện thoại. Cắt thẻ mất vài giây: nếu trong lúc đó Mac
    /// đã sang đơn mới thì ảnh bị bỏ, không rơi vào đơn của người kế tiếp.
    func receive(_ item: FormLinkItem, _ data: Data) async -> FormLinkReply {
        let started = session
        receiving += 1
        defer { receiving -= 1 }
        switch item {
        case .signature:
            do {
                let ink = try await Task.detached { try SignatureInk.normalized(data) }.value
                guard started == session else { return FormLinkReply(ok: false, message: Self.movedOn, state: linkState) }
                signature = ink
                bump()
                return FormLinkReply(ok: true, message: "Đã nhận chữ ký.", state: linkState)
            } catch {
                return FormLinkReply(ok: false, message: error.localizedDescription, state: linkState)
            }
        case .front, .back:
            do {
                let scan = try await Task.detached { try CitizenCardPhoto.scan(data) }.value
                guard started == session else { return FormLinkReply(ok: false, message: Self.movedOn, state: linkState) }
                cards[item] = LandFormCard(jpeg: scan.jpeg, cropped: scan.cropped, warnings: scan.warnings)
                bump()
                // Mã QR dày: ảnh chụp gốc còn đủ điểm ảnh để giải, bản đã cắt có khi không.
                await readCard(extra: [data])
                let done = "Đã nhận \(item.title.lowercased())."
                return FormLinkReply(ok: true, message: ([done] + scan.warnings).joined(separator: " "), state: linkState)
            } catch {
                return FormLinkReply(ok: false, message: "Ảnh không đọc được. Chụp lại.", state: linkState)
            }
        }
    }

    @discardableResult
    func remove(_ item: FormLinkItem) -> FormLinkReply {
        switch item {
        case .signature:
            signature = nil
        case .front, .back:
            cards[item] = nil
            // Tên và số đã điền vẫn ở trên form; chỉ bỏ dấu "đã đọc" để thẻ chụp lại được đọc và điền lại.
            cardInfo = nil
        }
        bump()
        return FormLinkReply(ok: true, message: "Đã bỏ \(item.title.lowercased()).", state: linkState)
    }

    /// Đọc họ tên và số trên thẻ rồi điền vào form một lần. Kết quả từ mã QR không bị chữ in đọc sau ghi đè; người dùng sửa
    /// tay sau đó thì giữ, tới khi thẻ khác được đọc.
    private func readCard(extra: [Data] = []) async {
        let images = extra + cardImages
        guard !images.isEmpty else { return }
        let started = session
        let reading = Task.detached(priority: .userInitiated) { CitizenCard.read(data: images) }
        // Đọc xong mà Mac đã sang đơn mới: tên của người trước không được điền vào đơn của người sau.
        guard let read = await reading.value, started == session else { return }
        if let known = cardInfo, known.source == .qr, read.source != .qr { return }
        guard read != cardInfo else { return }
        cardInfo = read
        var filled: [String] = []
        if !read.fullName.isEmpty, form.fullName != read.fullName {
            form.fullName = read.fullName
            filled.append("họ tên")
        }
        if !read.number.isEmpty, form.idNumber != read.number {
            form.idNumber = read.number
            filled.append("số CCCD")
        }
        if !filled.isEmpty { say("Đã điền \(filled.joined(separator: " và ")) từ thẻ.") }
    }

    /// Chọn file ảnh cho một mặt thẻ hay chữ ký (bản chụp sẵn, bản quét chữ ký trên giấy).
    func pickFile(for item: FormLinkItem, window: NSWindow?) {
        let panel = NSOpenPanel()
        panel.allowedContentTypes = [.image]
        panel.allowsMultipleSelection = false
        panel.prompt = "Chọn"
        panel.message = item == .signature ? "Chọn ảnh chữ ký (nét tối trên nền trắng hoặc nền trong suốt)." : "Chọn ảnh \(item.title.lowercased()) của thẻ."
        let pick: (NSApplication.ModalResponse) -> Void = { [weak self] response in
            guard response == .OK, let url = panel.url else { return }
            Task { await self?.add(file: url, for: item) }
        }
        if let window { panel.beginSheetModal(for: window, completionHandler: pick) } else { pick(panel.runModal()) }
    }

    func add(file url: URL, for item: FormLinkItem) async {
        guard let data = try? Data(contentsOf: url) else {
            alert = LandFormAlert(title: "Chưa lấy được ảnh", message: "Không đọc được file \(url.lastPathComponent).")
            return
        }
        let reply = await receive(item, data)
        if !reply.ok { alert = LandFormAlert(title: "Chưa lấy được ảnh", message: reply.message) }
    }

    /// Hồ sơ đang chọn ở cửa sổ chính có GT: lấy hai trang đầu làm mặt trước và mặt sau, như sẽ in (xoay, làm rõ).
    func canUseSelectedCase(_ app: AppModel) -> Bool {
        app.currentBatch != nil && !(app.currentCase?.gtPages.isEmpty ?? true)
    }

    func useSelectedCase(_ app: AppModel) async {
        guard let batch = app.currentBatch, let record = app.currentCase else { return }
        let store = app.store
        await useCards(of: record) { page in await store.pageURL(batchID: batch.id, page: page) }
    }

    /// Hai trang GT đầu của một hồ sơ thành mặt trước và mặt sau của đơn. `pageURL` trả file của trang trong kho.
    func useCards(of record: CaseRecord, pageURL: (PageRecord) async -> URL) async {
        guard !record.gtPages.isEmpty else { return }
        let started = session
        var pages = Array(record.gtPages.prefix(2))
        // Lỡ chụp mặt sau trước mà app chưa đổi chỗ (trang lưu từ bản cũ, hay người dùng tự sắp): đặt đúng ô theo mặt đã đo.
        if pages.count == 2, pages[0].cardSide == .back, pages[1].cardSide == .front { pages.swapAt(0, 1) }
        isReadingCards = true
        defer { isReadingCards = false }
        var found: [FormLinkItem: LandFormCard] = [:]
        var sources: [Data] = []
        for (item, page) in zip([FormLinkItem.front, .back], pages) {
            let url = await pageURL(page)
            let rotation = page.rotation
            let enhancement = page.enhancement
            let rendering = Task.detached(priority: .userInitiated) {
                CitizenCardPhoto.rendered(fileURL: url, rotation: rotation, enhancement: enhancement)
            }
            guard let jpeg = await rendering.value else { continue }
            found[item] = LandFormCard(jpeg: jpeg, cropped: true, warnings: [])
            // File trang chưa làm rõ và chưa thu nhỏ: mã QR dày dễ đọc hơn trên bản này.
            if !url.pathExtension.lowercased().hasSuffix("pdf"), let raw = try? Data(contentsOf: url) { sources.append(raw) }
        }
        guard started == session else { return }
        guard !found.isEmpty else {
            alert = LandFormAlert(title: "Chưa lấy được thẻ", message: "Không đọc được trang GT của hồ sơ \(record.displayName). Mở hồ sơ đó kiểm tra lại trang.")
            return
        }
        // Thẻ của hồ sơ thay hẳn thẻ đang có: không để mặt sau của người trước đi cùng mặt trước của người này.
        cards = found
        cardInfo = nil
        bump()
        await readCard(extra: sources)
    }

    // MARK: Điện thoại

    func startLink() async {
        guard link == nil, !isStartingLink else { return }
        isStartingLink = true
        defer { isStartingLink = false }
        let backend = FormLinkHub.Backend(
            receive: { [weak self] item, data in
                await self?.receive(item, data) ?? FormLinkReply(ok: false, message: "Đơn đã đóng trên máy tính.")
            },
            remove: { [weak self] item in
                self?.remove(item) ?? FormLinkReply(ok: false, message: "Đơn đã đóng trên máy tính.")
            },
            state: { [weak self] in self?.linkState ?? FormLinkState(form: "") })
        do {
            link = try await FormLinkHub.start(backend: backend)
        } catch {
            fail("Chưa mở được cổng nhận", error)
        }
    }

    func stopLink() {
        link?.stop()
        link = nil
    }

    // MARK: In và xuất

    var fileStem: String { composedForm.fileStem }

    /// Mở hộp in của macOS với đơn đang xem (kèm trang CCCD khi có).
    func print(window: NSWindow?) {
        guard !isBusy else { return }
        isBusy = true
        Task {
            guard let made = await currentOutput(), let document = PDFDocument(data: made.pdf) else {
                isBusy = false
                alert = LandFormAlert(title: "Chưa in được", message: problem ?? "Chưa dựng được đơn.")
                return
            }
            let info = (NSPrintInfo.shared.copy() as? NSPrintInfo) ?? NSPrintInfo()
            // Chọn giấy A4 của máy in theo tên, như bản in giấy tờ: chỉ đặt kích thước thì hộp in có thể hiện "Tùy chỉnh".
            let a4 = NSPrinter.PaperName("A4")
            if info.printer.pageSize(forPaper: a4) != .zero { info.paperName = a4 }
            else { info.paperSize = NSSize(width: PrintLayout.a4.width, height: PrintLayout.a4.height) }
            info.orientation = .portrait
            info.topMargin = 0
            info.bottomMargin = 0
            info.leftMargin = 0
            info.rightMargin = 0
            info.isHorizontallyCentered = true
            info.isVerticallyCentered = true
            // Lề đã nằm trong trang PDF; không co giãn để thẻ ra đúng cỡ thật.
            guard let operation = document.printOperation(for: info, scalingMode: .pageScaleNone, autoRotate: false) else {
                isBusy = false
                alert = LandFormAlert(title: "Chưa in được", message: "macOS chưa mở được hộp in. Thử lại.")
                return
            }
            operation.jobTitle = fileStem
            operation.showsPrintPanel = true
            operation.showsProgressPanel = true
            operation.printPanel.options.formUnion([.showsCopies, .showsPageRange, .showsPaperSize, .showsPreview])
            printing = document
            if let window, window.attachedSheet == nil {
                operation.runModal(for: window, delegate: self, didRun: #selector(printDidRun(_:success:contextInfo:)), contextInfo: nil)
            } else {
                operation.run()
                printing = nil
                isBusy = false
            }
        }
    }

    @objc private func printDidRun(_ operation: NSPrintOperation, success: Bool, contextInfo: UnsafeMutableRawPointer?) {
        printing = nil
        isBusy = false
    }

    enum ExportKind {
        case word, pdf

        var type: UTType { self == .word ? UTType(filenameExtension: "docx") ?? .data : .pdf }
        var fileExtension: String { self == .word ? "docx" : "pdf" }
    }

    func export(_ kind: ExportKind, window: NSWindow?) {
        guard !isBusy else { return }
        isBusy = true
        Task {
            guard let made = await currentOutput() else {
                isBusy = false
                alert = LandFormAlert(title: "Chưa xuất được", message: problem ?? "Chưa dựng được đơn.")
                return
            }
            let panel = NSSavePanel()
            panel.allowedContentTypes = [kind.type]
            panel.canCreateDirectories = true
            panel.nameFieldStringValue = "\(fileStem).\(kind.fileExtension)"
            let save: (NSApplication.ModalResponse) -> Void = { response in
                self.isBusy = false
                guard response == .OK, let url = panel.url else { return }
                do {
                    try (kind == .word ? made.docx : made.pdf).write(to: url, options: .atomic)
                    self.say("Đã lưu \(url.lastPathComponent).")
                } catch {
                    self.fail("Chưa lưu được file", error)
                }
            }
            if let window, window.attachedSheet == nil { panel.beginSheetModal(for: window, completionHandler: save) }
            else { save(panel.runModal()) }
        }
    }

    // MARK: Lưu hồ sơ đơn

    var isSigned: Bool { signature != nil && cards[.front] != nil && cards[.back] != nil }

    /// Thôn mặc định: thôn có tên nằm trong địa chỉ thửa đất, không thì thôn trong địa chỉ người kê khai.
    private func guessedHamlet(_ hamlets: [String]) -> String {
        let parcelAddress = form.template.hasParcelTable ? (form.filledParcels.first?.address ?? "") : form.parcel.address
        for text in [parcelAddress, form.address] where !text.isEmpty {
            if let match = hamlets.first(where: { text.localizedCaseInsensitiveContains($0) }) { return match }
        }
        return ""
    }

    func askToSave() {
        var missing: [String] = []
        let communeCode = locality?.communeCode ?? ""
        let code = form.caseCode(communeCode: communeCode)
        if communeCode.isEmpty { missing.append("Mã xã của địa bàn (5 chữ số). Bấm biểu tượng bút cạnh ô Địa bàn để khai.") }
        else if code == nil { missing.append("Số tờ và số thửa (chỉ chữ số, có thể kèm một chữ cái).") }
        if signature == nil { missing.append("Chữ ký.") }
        if cards[.front] == nil { missing.append("Mặt trước căn cước.") }
        if cards[.back] == nil { missing.append("Mặt sau căn cước.") }
        let hamlets = locality?.hamlets ?? []
        savePrompt = LandFormSavePrompt(code: code ?? "", hamlet: guessedHamlet(hamlets), hamlets: hamlets, missing: missing)
    }

    /// `root` là thư mục chứa các thôn: `<thư mục xuất>/Đơn đăng ký`.
    func save(_ prompt: LandFormSavePrompt, root: URL) async {
        let hamlet = LandForm.tidy(prompt.hamlet)
        guard prompt.missing.isEmpty, !prompt.code.isEmpty, !hamlet.isEmpty, !isBusy else { return }
        isBusy = true
        defer { isBusy = false }
        guard let made = await currentOutput(), let formPDF = made.formPDF() else {
            alert = LandFormAlert(title: "Chưa lưu được hồ sơ", message: problem ?? "Chưa dựng được đơn.")
            return
        }
        let cardPDF = made.cardPDF()
        let code = prompt.code
        do {
            let folder = try await Task.detached {
                try LandFormCase.save(formPDF: formPDF, cardPDF: cardPDF, code: code, hamlet: hamlet, root: root)
            }.value
            savePrompt = nil
            lastSaved = folder
            say("Đã lưu hồ sơ \(code) vào \(Self.caseFolderName)/\(hamlet).")
        } catch {
            // Hộp báo lỗi gắn vào cửa sổ, nên đóng hộp hỏi trước rồi mới báo.
            savePrompt = nil
            fail("Chưa lưu được hồ sơ", error)
        }
    }

    /// Thư mục hồ sơ vừa lưu, để mở trong Finder.
    @Published private(set) var lastSaved: URL?

    func revealLastSaved() {
        if let lastSaved { NSWorkspace.shared.activateFileViewerSelecting([lastSaved]) }
    }
}
