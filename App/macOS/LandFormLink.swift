import AppKit
import Combine
import SmartDocCore
import SwiftUI

// Căn cước và chữ ký của hồ sơ đơn: từ điện thoại qua mã QR (`FormLinkHub`, cổng 8788) hoặc từ file ảnh trên Mac. Mặt thẻ
// thành trang GT của hồ sơ theo đúng đường của một ảnh GT (cắt, đo chiều chữ, giữ ảnh gốc để cắt lại); chữ ký thành file
// PNG trong kho. Đích là hồ sơ đơn đang chọn lúc ảnh tới; ảnh xử lý xong muộn vẫn vào đúng hồ sơ đó theo mã. Ảnh phiếu kê
// thửa không vào kho: nó vào thẳng sheet "Đọc phiếu bằng AI" đang mở cho hồ sơ đó, chờ người dùng bấm Đọc.

@MainActor
final class LandFormLink: ObservableObject {
    static let shared = LandFormLink()

    struct Target: Equatable {
        let batchID: UUID
        let caseID: UUID
    }

    @Published private(set) var hub: FormLinkHub?
    @Published private(set) var isStarting = false
    /// Số ảnh đang xử lý của từng hồ sơ.
    @Published private(set) var receiving: [UUID: Int] = [:]
    /// Trang GT mà điện thoại (hay ô chọn file) đã gửi cho từng mặt thẻ trong phiên này, theo hồ sơ.
    private var sent: [UUID: [FormLinkItem: UUID]] = [:]
    /// Lời nhắc chụp lại của từng trang vừa nhận.
    private var warnings: [UUID: [String]] = [:]
    /// Thẻ đã đọc gần nhất của từng hồ sơ, để không điền đè chữ người dùng tự sửa.
    private var cardInfo: [UUID: CitizenCardInfo] = [:]
    private var modeWatcher: AnyCancellable?

    /// Bộ đọc họ tên và số trên ảnh thẻ (mã QR trước, chữ in sau). Test thay bằng bản giả để không phụ thuộc bộ đọc chữ.
    nonisolated(unsafe) static var readCardInfo: @Sendable ([Data]) -> CitizenCardInfo? = { CitizenCard.read(data: $0) }

    static let noForm = "Mac chưa mở đơn nào. Chọn một đơn trên máy tính rồi chụp."
    static let closed = "Đơn đã đóng trên máy tính."
    static let noSlip = "Mac chưa mở Đọc phiếu bằng AI cho đơn này. Mở trên Mac rồi chụp lại."
    static let slipSent = "Đã gửi phiếu sang Mac. Bấm Đọc trên Mac để AI đọc."

    /// Sheet Đọc phiếu đang mở và hồ sơ của nó. Giữ yếu: sheet đóng là hết chỗ nhận.
    private weak var slipSheet: LandFormSlipModel?
    private var slipCase: UUID?
    /// `imageSerial` của ảnh phiếu điện thoại đã gửi vào sheet: sheet còn hiện đúng ảnh đó thì điện thoại báo "Đã gửi".
    private var phoneSlip: Int?

    func isReceiving(_ caseID: UUID) -> Bool { (receiving[caseID] ?? 0) > 0 }

    // MARK: Hồ sơ đích

    /// Hồ sơ đơn đang chọn ở cửa sổ chính; nil khi không chọn hồ sơ đơn nào.
    var target: Target? {
        let model = AppModel.shared
        guard let batch = model.currentBatch, batch.isLandForm, let record = model.currentCase, record.form != nil else {
            return nil
        }
        return Target(batchID: batch.id, caseID: record.id)
    }

    private func find(_ target: Target) -> (batch: Batch, record: CaseRecord)? {
        guard let batch = AppModel.shared.batches.first(where: { $0.id == target.batchID }),
              let record = batch.cases.first(where: { $0.id == target.caseID }) else { return nil }
        return (batch, record)
    }

    /// Trang GT ứng với mặt trước và mặt sau của thẻ: trang điện thoại đã gửi cho từng mặt trong phiên này; còn lại lấy
    /// hai trang GT đầu, đặt theo mặt đã đo (`cardSide`), chưa đo thì theo thứ tự trang. Trang GT là tờ in cả hai mặt thẻ
    /// (đơn nhập từ file ba-nin) thì mặt trước và mặt sau cùng là tờ đó: mặt trên và mặt dưới của nó.
    func cards(of record: CaseRecord) -> [FormLinkItem: PageRecord] {
        var found: [FormLinkItem: PageRecord] = [:]
        for (item, id) in sent[record.id] ?? [:] {
            if let page = record.gtPages.first(where: { $0.id == id }) { found[item] = page }
        }
        var rest = record.gtPages.prefix(2).filter { page in !found.values.contains { $0.id == page.id } }
        if rest.count == 2, rest[0].cardSide == .back, rest[1].cardSide == .front { rest.swapAt(0, 1) }
        for page in rest {
            let wanted: FormLinkItem = page.cardSide == .back ? .back : .front
            let other: FormLinkItem = wanted == .front ? .back : .front
            if found[wanted] == nil { found[wanted] = page } else if found[other] == nil { found[other] = page }
        }
        if found[.back] == nil, let front = found[.front],
           let batch = AppModel.shared.batches.first(where: { $0.cases.contains { $0.id == record.id } }),
           (LandFormThumbnails.shared.sheetCards(batchID: batch.id, page: front) ?? 0) >= 2 {
            found[.back] = front
        }
        return found
    }

    /// Mặt trước và mặt sau nằm chung một trang GT (tờ in cả hai mặt thẻ).
    func sharesOneSheet(_ record: CaseRecord) -> Bool {
        let found = cards(of: record)
        guard let front = found[.front], let back = found[.back] else { return false }
        return front.id == back.id
    }

    /// Trạng thái gửi cho điện thoại. Mã đơn là mã hồ sơ: Mac sang hồ sơ khác thì điện thoại tự sang theo.
    func state(for target: Target?) -> FormLinkState {
        guard let target, let (batch, record) = find(target) else { return FormLinkState(form: "") }
        var items: [String: FormLinkState.Entry] = [:]
        for (item, page) in cards(of: record) {
            // Trang đã cắt giữ kèm ảnh gốc; trang PDF từ máy quét không qua bước cắt.
            items[item.rawValue] = .init(cropped: page.originalFile != nil || !page.canRecrop, warnings: warnings[page.id] ?? [])
        }
        if record.form?.signature != nil { items[FormLinkItem.signature.rawValue] = .init(cropped: true) }
        let sheet = slipSheet(for: record.id)
        if let sheet, sheet.image != nil, sheet.imageSerial == phoneSlip { items[FormLinkItem.slip.rawValue] = .init(cropped: true) }
        let info = cardInfo[record.id]
        return FormLinkState(form: record.id.uuidString, revision: batch.revision, items: items,
                             name: info?.fullName ?? "", number: info?.number ?? "", slip: sheet != nil)
    }

    // MARK: Phiếu kê thửa

    /// Sheet Đọc phiếu vừa mở cho hồ sơ `caseID`: từ giờ ảnh phiếu điện thoại gửi vào thẳng sheet này.
    func openSlip(_ sheet: LandFormSlipModel, caseID: UUID) {
        slipSheet = sheet
        slipCase = caseID
        phoneSlip = nil
    }

    /// Sheet đóng. Sheet khác đã mở thay thì giữ sheet đó.
    func closeSlip(_ sheet: LandFormSlipModel) {
        guard slipSheet === sheet else { return }
        slipSheet = nil
        slipCase = nil
        phoneSlip = nil
    }

    /// Sheet Đọc phiếu đang mở cho hồ sơ này, nếu có.
    func slipSheet(for caseID: UUID) -> LandFormSlipModel? { slipCase == caseID ? slipSheet : nil }

    var state: FormLinkState { state(for: target) }

    // MARK: Nhận ảnh

    /// Ảnh từ điện thoại: vào hồ sơ đơn đang chọn lúc ảnh tới.
    func receive(_ item: FormLinkItem, _ data: Data) async -> FormLinkReply {
        guard let target else { return FormLinkReply(ok: false, message: Self.noForm, state: state) }
        return await receive(item, data, for: target)
    }

    /// Lời nhắc chụp lại theo kết quả cắt, như `CitizenCardPhoto` của bản 1.0.71.
    static func cardWarnings(_ page: PagePayload) -> [String] {
        guard page.crop == .cropped, page.width > 0, page.height > 0 else { return [CitizenCardPhoto.unclearEdgesWarning] }
        var result: [String] = []
        if max(page.width, page.height) < 800 { result.append(CitizenCardPhoto.smallCardWarning) }
        let aspect = Double(max(page.width, page.height)) / Double(min(page.width, page.height))
        if abs(aspect / (85.6 / 54) - 1) > 0.12 { result.append(CitizenCardPhoto.partialCardWarning) }
        return result
    }

    /// Nhận một ảnh cho hồ sơ `target`. Đích chốt từ lúc gọi: cắt thẻ mất vài giây, Mac có sang hồ sơ khác thì trang vẫn
    /// vào hồ sơ này. Trả lời bằng câu hiện trên điện thoại, kèm trạng thái của hồ sơ Mac đang mở lúc trả lời.
    func receive(_ item: FormLinkItem, _ data: Data, for target: Target) async -> FormLinkReply {
        receiving[target.caseID, default: 0] += 1
        defer { receiving[target.caseID] = max((receiving[target.caseID] ?? 1) - 1, 0) }
        let model = AppModel.shared
        let store = model.store
        func reply(_ ok: Bool, _ message: String) -> FormLinkReply { FormLinkReply(ok: ok, message: message, state: state) }
        do {
            switch item {
            case .slip:
                guard let sheet = slipSheet(for: target.caseID) else { return reply(false, Self.noSlip) }
                guard sheet.load(image: data) else { return reply(false, "Ảnh phiếu không đọc được. Chụp lại.") }
                phoneSlip = sheet.imageSerial
                return reply(true, Self.slipSent)
            case .signature:
                let ink = try await Task.detached(priority: .userInitiated) { try SignatureInk.normalized(data) }.value
                LandFormCases.adopt(try await store.setSignature(batchID: target.batchID, caseID: target.caseID, png: ink), in: model)
                return reply(true, "Đã nhận chữ ký.")
            case .front, .back:
                let enhance = model.autoEnhance
                let page = try await Task.detached(priority: .userInitiated) { () -> PagePayload in
                    let oriented = try ScanImport.payload(fromImage: data).autoOriented()
                    return (enhance ? oriented.enhanced().page : oriented).suited(to: .gt)
                }.value
                // Mặt này đã có trang (chụp lại): thay đúng trang đó, không thêm trang thứ ba.
                let fresh = try await store.batch(target.batchID)
                guard let record = fresh.cases.first(where: { $0.id == target.caseID }) else { throw SmartDocError.caseNotFound }
                let notes = Self.cardWarnings(page)
                // Hai mặt đang chung một tờ in thẻ (đơn nhập từ file): thay cả tờ thì mất mặt kia. Mặt kia lấy ra từ tờ
                // thành trang riêng, ảnh mới vào chỗ của mặt được chụp lại. Thêm mặt sau trước rồi mới thay tờ bằng mặt
                // trước, nên hỏng giữa chừng thì tờ cũ vẫn còn, không mất mặt nào.
                if sharesOneSheet(record), let sheet = cards(of: record)[.front] {
                    let url = await store.pageURL(batchID: target.batchID, page: sheet)
                    let sides = await Task.detached(priority: .userInitiated) { LandFormImportCards.cards(inPDF: url) }.value
                    if let sides, sides.count >= 2 {
                        // Mặt lấy từ tờ đã là ảnh thẻ gọn: lưu kèm chính nó làm ảnh gốc, để nó tính là đã cắt (điện thoại
                        // không nhắc chụp lại) và Cắt lại vẫn có ảnh để làm.
                        func kept(_ side: PagePayload) -> PagePayload {
                            PagePayload(data: side.data, fileExtension: side.fileExtension, width: side.width, height: side.height,
                                        original: side.data)
                        }
                        let front = item == .front ? page : kept(sides[0]), back = item == .back ? page : kept(sides[1])
                        let appended = try await store.commit(pages: [back], to: .gt(batchID: target.batchID, caseID: target.caseID))
                        LandFormCases.adopt(appended.batch, in: model)
                        let replaced = try await store.commit(pages: [front], to: .recapture(
                            batchID: target.batchID, caseID: target.caseID, kind: .gt, pageID: sheet.id))
                        LandFormCases.adopt(replaced.batch, in: model)
                        sent[target.caseID, default: [:]][.front] = sheet.id
                        if let backID = appended.pageIDs.first { sent[target.caseID, default: [:]][.back] = backID }
                        if let pageID = item == .front ? sheet.id : appended.pageIDs.first { warnings[pageID] = notes }
                        await readCard(images: [data], for: target)
                        return reply(true, (["Đã nhận \(item.title.lowercased())."] + notes).joined(separator: " "))
                    }
                }
                let destination: ScanTarget = cards(of: record)[item].map {
                    .recapture(batchID: target.batchID, caseID: target.caseID, kind: .gt, pageID: $0.id)
                } ?? .gt(batchID: target.batchID, caseID: target.caseID)
                let saved = try await store.commit(pages: [page], to: destination)
                LandFormCases.adopt(saved.batch, in: model)
                if let pageID = saved.pageIDs.first {
                    sent[target.caseID, default: [:]][item] = pageID
                    warnings[pageID] = notes
                }
                // Mã QR dày: ảnh chụp gốc còn đủ điểm ảnh để giải, bản đã cắt có khi không.
                await readCard(images: [data], for: target)
                return reply(true, (["Đã nhận \(item.title.lowercased())."] + notes).joined(separator: " "))
            }
        } catch SmartDocError.gtAlreadyExists {
            return reply(false, "Hồ sơ này đang dùng lại GT của hồ sơ khác. Bỏ GT dùng lại trên máy tính rồi chụp.")
        } catch SmartDocError.caseNotFound, SmartDocError.batchNotFound {
            return reply(false, "Đơn này đã bị xóa trên máy tính.")
        } catch let error as SignatureInk.Failure {
            return reply(false, error.localizedDescription)
        } catch {
            return reply(false, item == .signature ? error.localizedDescription : "Ảnh không đọc được. Chụp lại.")
        }
    }

    /// Bỏ một ảnh đã gửi của hồ sơ đang chọn (điện thoại bấm bỏ).
    func remove(_ item: FormLinkItem) async -> FormLinkReply {
        guard let target else { return FormLinkReply(ok: false, message: Self.noForm, state: state) }
        return await remove(item, for: target)
    }

    /// Bỏ chữ ký, hoặc xóa trang GT của một mặt thẻ. Họ tên và số đã điền vẫn ở trên đơn.
    @discardableResult
    func remove(_ item: FormLinkItem, for target: Target) async -> FormLinkReply {
        let model = AppModel.shared
        do {
            switch item {
            case .slip:
                // Trang điện thoại không có nút bỏ ảnh phiếu: ảnh đó nằm trong sheet trên Mac, kết quả AI đọc có thể đã sửa.
                return FormLinkReply(ok: false, message: "Ảnh phiếu thay hay bỏ ngay trên Mac.", state: state)
            case .signature:
                LandFormCases.adopt(try await model.store.setSignature(batchID: target.batchID, caseID: target.caseID, png: nil),
                                    in: model)
            case .front, .back:
                guard let record = find(target)?.record, let page = cards(of: record)[item] else {
                    return FormLinkReply(ok: false, message: "Chưa có \(item.title.lowercased()) để bỏ.", state: state)
                }
                LandFormCases.adopt(try await model.store.deletePage(batchID: target.batchID, caseID: target.caseID, kind: .gt,
                                                                    pageID: page.id), in: model)
                sent[target.caseID]?[item] = nil
                warnings[page.id] = nil
                // Bỏ dấu "đã đọc" để thẻ chụp lại được đọc và điền lại.
                cardInfo[target.caseID] = nil
            }
            return FormLinkReply(ok: true, message: "Đã bỏ \(item.title.lowercased()).", state: state)
        } catch {
            return FormLinkReply(ok: false, message: error.localizedDescription, state: state)
        }
    }

    /// Mặt thẻ vừa vào hồ sơ đơn theo đường quét thường (iPhone, Camera trên bàn, nhiều iPhone, thư mục nhận, file): đọc
    /// và điền như ảnh gửi qua mã QR. `originals`: ảnh toàn khung của các trang vừa lưu, nếu có.
    func readScannedCard(originals: [Data], batchID: UUID, caseID: UUID) async {
        // Đọc thẻ mất vài giây: ô thẻ hiện vòng xoay như lúc nhận ảnh qua mã QR, để biết họ tên sắp tự điền.
        receiving[caseID, default: 0] += 1
        defer { receiving[caseID] = max((receiving[caseID] ?? 1) - 1, 0) }
        await readCard(images: originals, for: Target(batchID: batchID, caseID: caseID))
    }

    /// Đọc họ tên và số trên thẻ rồi điền vào đơn. Kết quả từ mã QR không bị chữ in đọc sau ghi đè. Chỉ điền ô còn trống
    /// hoặc còn đúng chữ lần đọc trước đã điền: chữ người dùng tự sửa thì giữ. Trang GT là PDF (Scan Documents không cắt
    /// được thẻ) thì dựng ra ảnh rồi đọc.
    private func readCard(images: [Data], for target: Target) async {
        let model = AppModel.shared
        var urls: [URL] = []
        if let record = find(target)?.record {
            for page in record.gtPages.prefix(2) {
                urls.append(await model.store.pageURL(batchID: target.batchID, page: page))
            }
        }
        let files = urls, reader = Self.readCardInfo
        let reading = Task.detached(priority: .userInitiated) {
            reader(images + files.compactMap { url in
                url.pathExtension.lowercased() == "pdf"
                    ? CitizenCardPhoto.rendered(fileURL: url, rotation: 0, enhancement: nil)
                    : try? Data(contentsOf: url)
            })
        }
        guard var read = await reading.value else { return }
        // Chữ in trên thẻ viết hoa toàn bộ ("NGUYỄN VĂN MẪU"); đơn và điện thoại nhận họ tên hoa chữ cái đầu mỗi tiếng.
        read.fullName = PersonName.capitalized(read.fullName)
        let known = cardInfo[target.caseID]
        if let known, known.source == .qr, read.source != .qr { return }
        guard read != known else { return }
        cardInfo[target.caseID] = read
        var filled: [String] = []
        await LandFormDrafts.shared.edit(batchID: target.batchID, caseID: target.caseID) { record in
            let name = record.form.fullName, number = record.form.idNumber
            if !read.fullName.isEmpty, name != read.fullName, LandForm.tidy(name).isEmpty || name == known?.fullName {
                record.form.fullName = read.fullName
                filled.append("họ tên")
            }
            if !read.number.isEmpty, number != read.number, LandForm.tidy(number).isEmpty || number == known?.number {
                record.form.idNumber = read.number
                filled.append("số CCCD")
            }
        }
        if !filled.isEmpty { model.say("Đã điền \(filled.joined(separator: " và ")) từ thẻ.") }
    }

    // MARK: File ảnh trên Mac

    /// Chọn file ảnh cho một mặt thẻ hay chữ ký (bản chụp sẵn, bản quét chữ ký trên giấy) của hồ sơ `target`.
    func pickFile(for item: FormLinkItem, target: Target, window: NSWindow?) {
        let panel = NSOpenPanel()
        panel.allowedContentTypes = [.image]
        panel.allowsMultipleSelection = false
        panel.prompt = "Chọn"
        panel.message = item == .signature ? "Chọn ảnh chữ ký (nét tối trên nền trắng hoặc nền trong suốt)."
            : "Chọn ảnh \(item.title.lowercased()) của thẻ."
        let pick: (NSApplication.ModalResponse) -> Void = { [weak self] response in
            guard response == .OK, let url = panel.url else { return }
            Task { await self?.add(file: url, for: item, target: target) }
        }
        if let window, window.attachedSheet == nil { panel.beginSheetModal(for: window, completionHandler: pick) }
        else { pick(panel.runModal()) }
    }

    func add(file url: URL, for item: FormLinkItem, target: Target) async {
        let title = "Chưa lấy được ảnh"
        guard let data = try? Data(contentsOf: url) else {
            AppModel.shared.alert = AppAlert(title: title, message: "Không đọc được file \(url.lastPathComponent).")
            return
        }
        let reply = await receive(item, data, for: target)
        if !reply.ok { AppModel.shared.alert = AppAlert(title: title, message: reply.message) }
    }

    // MARK: Cổng nhận

    /// Những gì cổng nhận cần từ app: nhận ảnh, bỏ ảnh, trạng thái của hồ sơ đơn đang chọn.
    var backend: FormLinkHub.Backend {
        FormLinkHub.Backend(
            receive: { [weak self] item, data in
                await self?.receive(item, data) ?? FormLinkReply(ok: false, message: Self.closed)
            },
            remove: { [weak self] item in
                await self?.remove(item) ?? FormLinkReply(ok: false, message: Self.closed)
            },
            state: { [weak self] in self?.state ?? FormLinkState(form: "") })
    }

    func start() async {
        guard hub == nil, !isStarting else { return }
        isStarting = true
        defer { isStarting = false }
        do {
            hub = try await FormLinkHub.start(backend: backend)
        } catch {
            AppModel.shared.alert = AppAlert(title: "Chưa mở được cổng nhận", message: error.localizedDescription)
            return
        }
        // Rời khu Đăng ký đất đai thì đóng cổng: không để một cổng mở khi không còn đơn nào để nhận.
        modeWatcher = AppModel.shared.$mode.sink { [weak self] mode in
            if mode != .landForm { self?.stop() }
        }
    }

    func stop() {
        hub?.stop()
        hub = nil
        modeWatcher = nil
    }
}

// MARK: Ảnh nhỏ của thẻ và chữ ký

/// Ảnh nhỏ của trang GT và chữ ký cho dải ba ô trong cột nhập. Nhớ theo file và cách hiện, nên xoay hay cắt lại là dựng lại.
@MainActor
final class LandFormThumbnails: ObservableObject {
    static let shared = LandFormThumbnails()

    @Published private var images: [String: NSImage] = [:]
    /// Số mặt thẻ trên trang GT là tờ in thẻ (đơn nhập từ file ba-nin), theo file trang; 0 khi không phải tờ in thẻ.
    @Published private var sheets: [String: Int] = [:]
    private var loading: Set<String> = []

    private func remember(_ key: String, _ image: NSImage?) {
        loading.remove(key)
        guard let image else { return }
        if images.count > 60 { images.removeAll() }
        images[key] = image
    }

    /// Ảnh nhỏ của một trang GT. `side`: trang là tờ in các mặt thẻ, lấy riêng mặt thứ `side` (0 là mặt trên) thay cho cả tờ.
    func card(batchID: UUID, page: PageRecord, side: Int? = nil) -> NSImage? {
        let key = "\(page.id)|\(page.file)|\(page.rotation)|\(page.enhancement?.rawValue ?? "")" + (side.map { "|mặt \($0)" } ?? "")
        if let image = images[key] { return image }
        guard loading.insert(key).inserted else { return nil }
        Task {
            let url = await AppModel.shared.store.pageURL(batchID: batchID, page: page)
            let rotation = page.rotation, enhancement = page.enhancement
            let data = await Task.detached(priority: .utility) { () -> Data? in
                if let side {
                    guard let cards = LandFormImportCards.cards(inPDF: url), cards.indices.contains(side) else { return nil }
                    return cards[side].data
                }
                return PhoneLinkThumbnail.jpeg(fileURL: url, rotation: rotation, enhancement: enhancement)
            }.value
            remember(key, data.flatMap(NSImage.init(data:)))
        }
        return nil
    }

    /// Số mặt thẻ trên trang GT nếu trang là tờ in thẻ (0 khi không phải); nil khi chưa đo xong. Đo ngầm một lần cho mỗi
    /// file trang, xong thì các ô vẽ lại. Trang đã xoay hay đã cắt lại là trang người dùng đã sửa: không coi là tờ in thẻ.
    func sheetCards(batchID: UUID, page: PageRecord) -> Int? {
        guard page.rotation == 0, page.originalFile == nil, page.file.lowercased().hasSuffix(".pdf") else { return 0 }
        if let count = sheets[page.file] { return count }
        let key = "tờ|\(page.file)"
        guard loading.insert(key).inserted else { return nil }
        Task {
            let url = await AppModel.shared.store.pageURL(batchID: batchID, page: page)
            let count = await Task.detached(priority: .utility) { LandFormImportCards.cardCount(inPDF: url) }.value
            loading.remove(key)
            sheets[page.file] = count
        }
        return nil
    }

    func signature(batchID: UUID, record: CaseRecord) -> NSImage? {
        guard let name = record.form?.signature else { return nil }
        let key = "ky|\(name)"
        if let image = images[key] { return image }
        guard loading.insert(key).inserted else { return nil }
        Task {
            let url = await AppModel.shared.store.signatureURL(batchID: batchID, record: record)
            let data = await Task.detached(priority: .utility) { url.flatMap { try? Data(contentsOf: $0) } }.value
            remember(key, data.flatMap(NSImage.init(data:)))
        }
        return nil
    }
}
