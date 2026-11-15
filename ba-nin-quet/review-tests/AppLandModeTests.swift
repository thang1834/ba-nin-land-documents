import AppKit
import PDFKit
import SwiftUI
import Testing
@testable import SmartDocCore
@testable import ReviewedAppModel

/// Run in AppModelReview with SMARTDOC_ROOT=.../CodexDeskApp-..., one suite per process. Dữ liệu hư cấu, trang PDF một
/// màu; không camera, không hộp in, không mở Finder (các chỗ ấy được thay bằng bản ghi lại).
///
/// Hai khu làm việc trong một cửa sổ: khu Quét hồ sơ và khu Đăng ký đất đai dùng chung giao diện nhưng tách hẳn lô.
/// Bộ này giữ các luật: mỗi khu chỉ thấy lô của mình; khu đi theo lô đang chọn; bản quét về muộn vào đúng lô đã xin nó;
/// hồ sơ đơn không có số seri, ô GCN của nó là "Đơn" (trang quét hay bản app dựng); xuất riêng, tìm riêng.
private final class LandHiddenWindow: NSWindow {
    override func constrainFrameRect(_ frameRect: NSRect, to screen: NSScreen?) -> NSRect { frameRect }
    override var canBecomeKey: Bool { false }
    override var canBecomeMain: Bool { false }
}

@MainActor private var landStartupFinished = false

/// Các lần gọi tới chỗ nối đã thay bằng bản giả.
@MainActor private final class LandCalls {
    var composed: [(caseID: UUID, withCards: Bool)] = []
    var exports: [(batchID: UUID, destination: URL)] = []
    var opened: [URL] = []
}

@Suite(.serialized) struct AppLandModeTests {
    static let code = "CHUACOGIAY_01234_45_123"

    @MainActor private func prepare() async throws -> (AppModel, LandCalls) {
        let root = try #require(ProcessInfo.processInfo.environment["SMARTDOC_ROOT"])
        try #require(root.contains("CodexDeskApp-"))
        var settings = UserDefaults.standard.volatileDomain(forName: UserDefaults.argumentDomain)
        settings["exportFolder"] = root + "/Export"
        // Các tiến trình test dùng chung một miền UserDefaults: khu đã nhớ của lần chạy khác không được quyết định khu ở đây.
        settings["workMode"] = WorkMode.scan.rawValue
        UserDefaults.standard.setVolatileDomain(settings, forName: UserDefaults.argumentDomain)
        let model = AppModel.shared
        if !landStartupFinished {
            for _ in 0..<500 where model.selection == nil { try await Task.sleep(for: .milliseconds(10)) }
            await model.reloadLibrary()
            landStartupFinished = true
        }
        try await settle(model)
        model.cancelStep()
        model.alert = nil
        model.prompt = nil
        model.searchText = ""
        // Mỗi ca bắt đầu ở lô hôm nay của khu quét, như lúc mở app.
        if model.mode != .scan { model.setMode(.scan) }
        try await wait("lô hôm nay của khu quét") { model.defaultBatch(for: Date()) != nil }
        model.selection = (model.defaultBatch(for: Date())?.id).map { .batch($0) }
        model.selectedCase = nil
        let calls = LandCalls()
        model.openInFinder = { calls.opened.append($0) }
        model.composeFormDocument = { _, record, withCards in
            calls.composed.append((record.id, withCards))
            return Self.document(pages: withCards ? 3 : 2)
        }
        model.exportRunner = { batch, _, destination, _, _ in
            await MainActor.run { calls.exports.append((batch.id, destination)) }
            // Dừng ở hộp hỏi thay bản cũ: không đánh dấu đã xuất, không mở Finder.
            throw SmartDocError.destinationExists(batch.name)
        }
        return (model, calls)
    }

    @MainActor private func wait(_ what: String, until done: () -> Bool) async throws {
        for _ in 0..<500 where !done() { try await Task.sleep(for: .milliseconds(10)) }
        try #require(done(), "Chờ quá lâu: \(what)")
    }

    @MainActor private func settle(_ model: AppModel) async throws {
        try await wait("hàng đợi nhận rảnh") { !model.isReceiving }
    }

    private static func pdfData(pages: Int, gray: CGFloat = 0.5) -> Data {
        let data = NSMutableData()
        var box = CGRect(x: 0, y: 0, width: 100, height: 140)
        let context = CGContext(consumer: CGDataConsumer(data: data)!, mediaBox: &box, nil)!
        for _ in 0..<pages {
            context.beginPDFPage(nil)
            context.setFillColor(CGColor(gray: gray, alpha: 1))
            context.fill(box)
            context.endPDFPage()
        }
        context.closePDF()
        return data as Data
    }

    private static func document(pages: Int) -> PDFDocument? { PDFDocument(data: pdfData(pages: pages)) }

    /// Bản quét về qua đúng đường của Continuity Camera.
    @MainActor private func deliver(_ gray: CGFloat, to model: AppModel) async throws {
        let board = NSPasteboard(name: .init("AppLandMode-" + UUID().uuidString))
        defer { board.releaseGlobally() }
        board.clearContents()
        #expect(board.setData(Self.pdfData(pages: 1, gray: gray), forType: .pdf))
        #expect(model.receive(pasteboard: board))
        try await settle(model)
    }

    @MainActor private func lot(_ name: String, form: Bool, in model: AppModel) async throws -> UUID {
        let batch = try await model.store.createBatch(name: name, kind: form ? .landForm : nil)
        await model.reload()
        return batch.id
    }

    /// Đơn đủ mã và thôn (xuất được) khi `complete`; không thì chỉ có họ tên. Mã mặc định là `Self.code`.
    private func form(name: String, complete: Bool = true, id: String = "001099000001", sheet: String = "45", number: String = "123") -> LandFormRecord {
        var form = LandForm(template: .residential)
        form.fullName = name
        form.idNumber = id
        guard complete else { return LandFormRecord(form: form) }
        form.parcel = LandParcel(number: number, sheet: sheet, address: "Thôn Đồng Mẫu, Xã Mẫu Sơn, Tỉnh Mẫu", area: "250,5")
        let locality = LandLocality(level: .commune, name: "Mẫu Sơn", province: "Tỉnh Mẫu", communeCode: "01234", hamlets: ["Đồng Mẫu"])
        return LandFormRecord(form: form, locality: locality, hamlet: "Đồng Mẫu")
    }

    @MainActor private func addForm(_ form: LandFormRecord, to batch: UUID, in model: AppModel) async throws -> UUID {
        let (updated, id) = try await model.store.addFormCase(batchID: batch, form: form)
        model.replace(updated)
        return id
    }

    @MainActor private func record(_ model: AppModel, _ batch: UUID, _ id: UUID) throws -> CaseRecord {
        try #require(model.batches.first { $0.id == batch }?.cases.first { $0.id == id })
    }

    @MainActor private func enterForms(_ model: AppModel) async throws -> UUID {
        model.setMode(.landForm)
        try await wait("lô hôm nay của khu Đăng ký") { model.currentBatch?.isLandForm == true }
        return try #require(model.currentBatch?.id)
    }

    @MainActor private func sources(_ model: AppModel) -> [SidebarItem] { model.dayGroups.flatMap(\.sources).map(\.id) }

    // MARK: Hai khu, lô riêng

    @MainActor @Test func eachAreaListsOnlyItsOwnLotsAndFollowsTheSelectedLot() async throws {
        let (model, _) = try await prepare()
        let root = try #require(ProcessInfo.processInfo.environment["SMARTDOC_ROOT"])
        // Lô quét và lô đơn cùng ngày trùng tên.
        let scan = try await lot("03.02.26", form: false, in: model)
        let land = try await lot("03.02.26", form: true, in: model)
        let day = try #require(Naming.batchDate(from: "03.02.26"))
        #expect(model.batches.first { $0.id == scan }?.kind == nil)
        #expect(model.batches.first { $0.id == land }?.kind == .landForm)

        model.selection = .batch(scan)
        #expect(model.mode == .scan)
        #expect(sources(model).contains(.batch(scan)) && !sources(model).contains(.batch(land)), "Khu quét không được thấy lô đơn")
        #expect(model.defaultBatch(for: day)?.id == scan)
        let scanOnly = model.modeBatches.filter(\.isLandForm).isEmpty
        #expect(scanOnly)

        // Chọn một lô đơn (kết quả tìm, bản quét về, đợt chụp kết thúc…) là sang khu Đăng ký.
        model.selection = .batch(land)
        #expect(model.mode == .landForm, "Khu phải đi theo lô đang chọn")
        #expect(sources(model).contains(.batch(land)) && !sources(model).contains(.batch(scan)), "Khu Đăng ký không được thấy lô quét")
        #expect(model.defaultBatch(for: day)?.id == land)
        let formsOnly = model.modeBatches.filter { !$0.isLandForm }.isEmpty
        #expect(formsOnly)

        // Lô mở để kiểm tra chỉ có ở khu quét, và chọn nó là về khu quét.
        let folder = URL(fileURLWithPath: root + "/mo-de-kiem")
        model.lots.insert(OpenedLot(folder: folder, name: "03.02.26", report: BatchReport(name: "03.02.26", folder: folder, cases: [], otherFiles: ["khac.pdf"]),
                                    temporary: false), at: 0)
        #expect(!sources(model).contains(.report(folder)), "Khu Đăng ký không liệt kê lô mở để kiểm tra")
        model.selection = .report(folder)
        #expect(model.mode == .scan)
        #expect(sources(model).contains(.report(folder)))
        model.lots.removeAll { $0.folder == folder }

        // Chọn một dòng hồ sơ của lô đơn từ khu quét cũng đưa sang đúng khu.
        let id = try await addForm(form(name: "Nguyễn Văn Mẫu"), to: land, in: model)
        model.selection = .batch(scan)
        model.selectDocumentRows([.record(batch: land, caseID: id)])
        #expect(model.mode == .landForm)
        #expect(model.selectedCase == id)
        model.setMode(.scan)
    }

    @MainActor @Test func newLotsTakeTheKindOfTheAreaAndAreNumberedWithinIt() async throws {
        let (model, _) = try await prepare()
        let today = Naming.batchName(for: Date())
        func names(form: Bool) -> [String] {
            model.batches.filter { $0.isLandForm == form && Naming.batchDate(from: $0.name) == Naming.batchDate(from: today) }.map(\.name)
        }
        func next(_ used: [String]) -> String {
            var n = 2
            while used.contains(where: { $0.hasSuffix("-\(n)") }) { n += 1 }
            return used.isEmpty ? today : "\(today)-\(n)"
        }
        let first = try await enterForms(model)
        #expect(model.currentBatch?.kind == .landForm)
        #expect(model.currentBatch?.schemaVersion == Batch.landFormSchema)
        #expect(names(form: true).contains(today) && names(form: false).contains(today), "Lô đơn và lô quét cùng ngày trùng tên")

        // Lô mới ở khu Đăng ký là lô đơn, đánh số theo các lô đơn của ngày.
        let expectedForm = next(names(form: true))
        model.newBatch()
        try await wait("lô đơn mới") { model.currentBatch.map { $0.id != first } == true }
        #expect(model.currentBatch?.kind == .landForm)
        #expect(model.currentBatch?.name == expectedForm)
        #expect(model.mode == .landForm)

        // Lô mới ở khu quét vẫn là lô quét như trước nay, và số của nó không bị lô đơn cùng ngày chiếm.
        model.setMode(.scan)
        let before = try #require(model.currentBatch?.id)
        let expectedScan = next(names(form: false))
        model.newBatch()
        try await wait("lô quét mới") { model.currentBatch.map { $0.id != before } == true }
        #expect(model.currentBatch?.kind == nil, "Lô quét mới không được mang loại nào")
        #expect(model.currentBatch?.schemaVersion == Batch.currentSchema, "Lô quét giữ schema cũ")
        #expect(model.currentBatch?.name == expectedScan)
        #expect(model.mode == .scan)
    }

    @MainActor @Test func switchingAreaOpensTodaysLotOnceAndDropsTheOldSearch() async throws {
        let (model, _) = try await prepare()
        let today = Naming.batchName(for: Date())
        // Chưa có lô đơn nào của hôm nay.
        for batch in model.batches where batch.isLandForm && Naming.batchDate(from: batch.name) == Naming.batchDate(from: today) {
            try await model.store.deleteBatch(batch.id)
        }
        await model.reload()
        let scan = try #require(model.currentBatch)
        model.searchText = "tìm ở khu quét"
        model.multipleRows = [.record(batch: scan.id, caseID: UUID()), .record(batch: scan.id, caseID: UUID())]

        model.setMode(.landForm)
        #expect(model.mode == .landForm)
        #expect(model.searchText.isEmpty && model.multipleRows.isEmpty, "Tìm kiếm và vùng chọn của khu cũ phải bỏ")
        // Vừa đổi khu đã bấm Đơn mới và thả file đơn: cả ba nơi cần lô hôm nay cùng lúc, chỉ được tạo một lô.
        async let one = model.ensureBatch()
        async let two = model.ensureBatch()
        let (a, b) = await (one, two)
        try await wait("lô hôm nay của khu Đăng ký") { model.currentBatch?.isLandForm == true }
        let made = model.batches.filter { $0.isLandForm && $0.name == today }
        #expect(made.count == 1, "Tạo \(made.count) lô đơn trùng tên cho hôm nay")
        #expect(a?.id == made.first?.id && b?.id == made.first?.id)
        #expect(model.currentBatch?.id == made.first?.id)

        // Về khu quét là về lô hôm nay của khu quét, không tạo thêm gì.
        let count = model.batches.count
        model.setMode(.scan)
        #expect(model.currentBatch?.id == scan.id)
        #expect(model.batches.count == count)

        // Nhập file đơn từ khu quét: sang khu Đăng ký, có sẵn lô hôm nay.
        model.importFormFiles([URL(fileURLWithPath: "/khong-co/Don_mau.pdf")])
        #expect(model.mode == .landForm)
        try await wait("lô hôm nay sau khi nhập") { model.currentBatch?.id == made.first?.id }
        #expect(model.batches.filter { $0.isLandForm && $0.name == today }.count == 1)
    }

    // MARK: Bản quét và bước quét khi đổi khu

    @MainActor @Test func aLateScanGoesToTheLotThatAskedForItInEitherDirection() async throws {
        let (model, _) = try await prepare()
        let scan = try await lot("quet-ve-muon", form: false, in: model)
        model.selection = .batch(scan)
        // Mở camera ở khu quét, rồi sang khu Đăng ký trước khi bản quét về.
        model.noteScanRequested()
        let land = try await enterForms(model)
        let formsBefore = model.batches.first { $0.id == land }?.cases.count ?? 0
        try await deliver(0.3, to: model)
        #expect(model.batches.first { $0.id == scan }?.cases.count == 1, "Bản quét phải vào lô quét đã xin nó")
        #expect(model.batches.first { $0.id == scan }?.cases.first?.form == nil)
        #expect(model.batches.first { $0.id == land }?.cases.count == formsBefore, "Bản quét của khu quét rơi nhầm vào lô đơn")
        #expect(model.mode == .landForm && model.selection == .batch(land), "Không kéo người dùng về khu cũ")

        // Chiều ngược lại: mở camera cho một hồ sơ đơn mới (bắt đầu bằng GT), rồi về khu quét.
        model.noteScanRequested(first: .gt)
        model.setMode(.scan)
        let scanned = model.modeBatches.reduce(0) { $0 + $1.cases.count }
        try await deliver(0.6, to: model)
        let forms = model.batches.first { $0.id == land }?.cases ?? []
        #expect(forms.count == formsBefore + 1)
        #expect(forms.last?.form != nil && forms.last?.gtPages.count == 1 && forms.last?.serialStatus == .confirmed)
        #expect(model.modeBatches.reduce(0) { $0 + $1.cases.count } == scanned, "Thẻ của hồ sơ đơn rơi nhầm vào lô quét")
        #expect(model.mode == .scan)
    }

    @MainActor @Test func aPendingStepIsParkedWhileAwayAndComesBackOnlyIfStillWaiting() async throws {
        let (model, _) = try await prepare()
        let scan = try await lot("buoc-dang-do", form: false, in: model)
        model.selection = .batch(scan)
        model.noteScanRequested()
        try await deliver(0.3, to: model)
        let caseID = try #require(model.selectedCase)
        #expect(model.step == .gt(batchID: scan, caseID: caseID), "Sau bìa GCN là bước GT của hồ sơ ấy")

        // Sang khu Đăng ký: khung quét ở đó không được giữ đích của khu quét.
        _ = try await enterForms(model)
        #expect(model.step == .idle, "Khung quét của khu Đăng ký còn giữ bước của khu quét")
        model.setMode(.scan)
        #expect(model.step == .gt(batchID: scan, caseID: caseID), "Về khu quét phải thấy lại bước đang dở")

        // Camera đã mở cho GT ấy; người dùng lại sang khu Đăng ký; GT về trong lúc đi vắng.
        model.noteScanRequested()
        let land = try await enterForms(model)
        let formsBefore = model.batches.first { $0.id == land }?.cases.count
        try await deliver(0.6, to: model)
        let waited = try record(model, scan, caseID)
        #expect(waited.gtPages.count == 1, "GT phải vào đúng hồ sơ đã chờ nó")
        #expect(model.batches.first { $0.id == land }?.cases.count == formsBefore, "GT của khu quét rơi nhầm vào lô đơn")
        model.setMode(.scan)
        #expect(model.step == .idle, "GT đã về thì bước ấy xong, không hiện lại")
    }

    // MARK: Quét vào lô đơn, không số seri

    @MainActor @Test func scanningIntoAFormLotNeverWaitsForACoverOrReadsASerial() async throws {
        let (model, _) = try await prepare()
        _ = try await enterForms(model)
        let land = try await lot("quet-vao-lo-don", form: true, in: model)
        model.selection = .batch(land)
        // Hồ sơ đơn mới bắt đầu bằng căn cước.
        model.noteScanRequested(first: .gt)
        try await deliver(0.3, to: model)
        let caseID = try #require(model.selectedCase)
        var saved = try record(model, land, caseID)
        #expect(saved.form != nil && saved.serial == nil && saved.serialStatus == .confirmed)
        #expect(saved.gtPages.count == 1 && saved.gcnPages.isEmpty)
        #expect(model.step == .idle, "Hồ sơ đơn không có bước Quét GCN sau GT")
        #expect(model.notice?.contains("GCN") == false, "Lời báo còn nhắc quét GCN: \(model.notice ?? "")")
        #expect(model.viewedKind == .gt && !model.showsFormInfo, "Trang vừa quét phải hiện ra để kiểm")
        #expect(saved.displayName == "Đơn chưa có tên")

        // Quét tờ đơn đã ký cho hồ sơ ấy: vào ô Đơn, không đọc số seri.
        model.beginGCN(for: saved)
        model.noteScanRequested()
        try await deliver(0.6, to: model)
        saved = try record(model, land, caseID)
        #expect(saved.gcnPages.count == 1 && saved.serial == nil && saved.serialStatus == .confirmed)
        #expect(model.step == .idle)
        #expect(model.notice?.contains("Đơn") == true && model.notice?.contains("seri") == false, "Lời báo: \(model.notice ?? "")")

        // Không ô seri, không đọc lại, không đối chiếu.
        model.setSerial("AB 123456", for: saved)
        model.rereadSerial(saved)
        try await Task.sleep(for: .milliseconds(300))
        saved = try record(model, land, caseID)
        #expect(saved.serial == nil && saved.serialStatus == .confirmed, "Hồ sơ đơn không được nhận số seri")
        #expect(model.alert == nil)
        #expect(model.serialReviewTarget == nil)

        // Hồ sơ mới từ file GT trong lô đơn cũng không chờ bìa.
        let file = URL(fileURLWithPath: try #require(ProcessInfo.processInfo.environment["SMARTDOC_ROOT"]) + "/the-mau.pdf")
        try Self.pdfData(pages: 1, gray: 0.4).write(to: file)
        model.selectedCase = nil
        model.addDocumentFiles([file], batchID: land, caseID: nil, kind: .gt)
        try await settle(model)
        #expect(model.step == .idle)
        #expect(model.currentCase?.form != nil && model.currentCase?.gtPages.count == 1)
        #expect(model.notice?.contains("trang GT") == true)

        // Chuyển hết GT sang ô Đơn rồi đổi chỗ lại: hồ sơ đơn không bao giờ rơi vào bước chờ GCN.
        let moved = try #require(model.currentCase)
        model.beginGT(for: moved)
        model.swapDocuments(moved)
        try await wait("đổi chỗ Đơn và GT") { model.currentCase?.gcnPages.count == 1 }
        #expect(model.notice == "Đã đổi chỗ Đơn và GT.")
        model.swapDocuments(try #require(model.currentCase))
        try await wait("đổi chỗ lại") { model.currentCase?.gtPages.count == 1 }
        #expect(model.step == .idle, "Hồ sơ đơn có GT rồi thì không chờ bìa GCN: \(model.step)")
        model.cancelStep()
        model.setMode(.scan)
    }

    // MARK: Nhãn

    @MainActor @Test func theGCNSlotOfAFormCaseIsCalledDon() async throws {
        let (model, _) = try await prepare()
        let land = try await lot("nhan-don", form: true, in: model)
        let scan = try await lot("nhan-gcn", form: false, in: model)
        let ready = try await addForm(form(name: "Nguyễn Văn Mẫu"), to: land, in: model)
        let draft = try await addForm(form(name: "Trần Thị Mẫu", complete: false), to: land, in: model)
        let readyRecord = try record(model, land, ready), draftRecord = try record(model, land, draft)
        #expect(readyRecord.title(of: .gcn) == "Đơn" && readyRecord.title(of: .gt) == "GT")
        #expect(readyRecord.displayName == Self.code)
        #expect(draftRecord.displayName == "Đơn · Trần Thị Mẫu")
        #expect(readyRecord.exportFileName(.gcn) == "\(Self.code)_GCN.pdf" && readyRecord.exportFileName(.gt) == "\(Self.code)_GT.pdf")
        #expect(draftRecord.exportFileName(.gcn) == nil)
        #expect(PrintScope.only(.gcn).name(form: true) == "Đơn" && PrintScope.whole.name(form: true) == "Đơn và GT")
        #expect(PrintScope.only(.gcn).name == "GCN" && PrintScope.whole.name == "GCN và GT", "Nhãn của khu quét giữ nguyên")
        #expect(PrintCenter.title([readyRecord], scope: .only(.gcn)) == "\(Self.code) Đơn")

        // Dấu trạng thái nói còn thiếu gì.
        #expect(readyRecord.form?.missingParts == [])
        #expect(draftRecord.form?.missingParts == ["địa bàn", "số tờ", "số thửa", "thôn"])
        var noCode = form(name: "Lê Văn Mẫu")
        noCode.locality?.communeCode = ""
        noCode.hamlet = ""
        #expect(noCode.missingParts == ["mã xã", "thôn"])
        var wrong = form(name: "Lê Văn Mẫu")
        wrong.locality?.communeCode = "12"
        #expect(wrong.missingParts == ["mã xã đủ 5 chữ số, số tờ và số thửa là số"])
        // Đơn vừa mở chưa gõ gì không bị đếm là thiếu: xuất lô bỏ qua nó.
        let blank = try await addForm(LandFormRecord(), to: land, in: model)
        let blankRecord = try record(model, land, blank)
        #expect(blankRecord.isBlankForm && !readyRecord.isBlankForm && !draftRecord.isBlankForm)
        #expect(model.batches.first { $0.id == land }?.unreadyFormCount == 1, "Chỉ đơn đang gõ dở mới tính là chưa đủ")

        // Chọn nhiều dòng: đếm tờ đơn, không gọi là GCN.
        model.selection = .batch(land)
        let rows: Set<DocumentRow> = [.record(batch: land, caseID: ready), .record(batch: land, caseID: draft)]
        #expect(model.summary(for: rows).breakdown == "2 Đơn · 0 GT")
        #expect(model.summary(for: rows).footer == "Đã chọn 2 hồ sơ · 2 file")

        // Khu quét không đổi một chữ.
        model.selection = .batch(scan)
        model.noteScanRequested()
        try await deliver(0.3, to: model)
        let scanned = try #require(model.currentCase)
        #expect(scanned.title(of: .gcn) == "GCN" && scanned.form == nil)
        let scanRows: Set<DocumentRow> = [.record(batch: scan, caseID: scanned.id), .record(batch: scan, caseID: UUID())]
        #expect(model.summary(for: scanRows).breakdown == "1 GCN · 0 GT")
        model.cancelStep()
    }

    // MARK: Tờ đơn app dựng: xem và in

    @MainActor @Test func aFormWithoutScannedPagesShowsAndPrintsTheComposedForm() async throws {
        let (model, calls) = try await prepare()
        let land = try await lot("don-dung-san", form: true, in: model)
        let ready = try await addForm(form(name: "Nguyễn Văn Mẫu"), to: land, in: model)
        let draft = try await addForm(form(name: "Trần Thị Mẫu", complete: false), to: land, in: model)
        model.selection = .batch(land)

        // Đơn chưa đủ mã mở sẵn đoạn Thông tin; đơn đủ rồi mở tờ đơn.
        model.selectedCase = draft
        #expect(model.showsFormInfo && model.viewedKind == .gcn)
        model.selectedCase = ready
        #expect(!model.showsFormInfo && model.viewedKind == .gcn)

        var item = try record(model, land, ready)
        #expect(item.usesComposedForm(.gcn) && !item.usesComposedForm(.gt))
        guard case .ready(let preview) = await model.casePreview(for: item, kind: .gcn, enhanced: true, original: nil) else {
            Issue.record("Tab Đơn chưa có trang quét phải hiện bản app dựng")
            return
        }
        #expect(preview.pageCount == 2)
        #expect(calls.composed.count == 1 && calls.composed.last?.caseID == ready && calls.composed.last?.withCards == false)
        guard case .unavailable = await model.casePreview(for: item, kind: .gt, enhanced: true, original: nil) else {
            Issue.record("GT trống thì không có gì để xem")
            return
        }
        #expect(calls.composed.count == 1)

        // In: ô Đơn luôn in được; in riêng tờ đơn thì kèm trang thẻ.
        #expect(PrintScope.only(.gcn).kinds(of: item) == [.gcn] && PrintScope.whole.kinds(of: item) == [.gcn])
        #expect(model.defaultPrintScope == .only(.gcn))
        #expect(model.hasPrintablePages(model.printItems, scope: .only(.gcn)))
        var prepared = try #require(await PrintCenter.shared.compose(model.printItems, scope: .only(.gcn), model: model))
        #expect(PDFDocument(data: prepared.data)?.pageCount == 3, "In Đơn: tờ đơn kèm trang thẻ")
        #expect(prepared.title == "\(Self.code) Đơn")
        #expect(calls.composed.last?.withCards == true)

        // In cả hồ sơ: GT là phần riêng (mọi trang, thẻ cỡ thật), nên tờ đơn không kèm thẻ.
        model.replace(try await model.store.commit(pages: try ScanImport.payloads(fromPDF: Self.pdfData(pages: 1)), to: .gt(batchID: land, caseID: ready)).batch)
        item = try record(model, land, ready)
        #expect(PrintScope.whole.kinds(of: item) == [.gcn, .gt])
        var batch = try #require(model.currentBatch)
        prepared = try #require(await PrintCenter.shared.compose([(batch, item)], scope: .whole, model: model))
        #expect(PDFDocument(data: prepared.data)?.pageCount == 3, "Tờ đơn 2 trang rồi một tờ GT")
        #expect(prepared.title == Self.code)
        #expect(calls.composed.last?.withCards == false)

        // Có trang quét của tờ đã ký thì dùng trang quét, không dựng nữa.
        let composedBefore = calls.composed.count
        model.replace(try await model.store.commit(pages: try ScanImport.payloads(fromPDF: Self.pdfData(pages: 1)), to: .gcn(batchID: land, caseID: ready)).batch)
        item = try record(model, land, ready)
        #expect(!item.usesComposedForm(.gcn))
        guard case .ready(let scanned) = await model.casePreview(for: item, kind: .gcn, enhanced: true, original: nil) else {
            Issue.record("Trang quét của tờ đơn phải mở được")
            return
        }
        #expect(scanned.pageCount == 1)
        batch = try #require(model.currentBatch)
        prepared = try #require(await PrintCenter.shared.compose([(batch, item)], scope: .only(.gcn), model: model))
        #expect(PDFDocument(data: prepared.data)?.pageCount == 1)
        #expect(calls.composed.count == composedBefore, "Đã có trang quét mà vẫn dựng tờ đơn")

        // Chưa dựng được thì báo, không in tờ trắng.
        model.composeFormDocument = { _, _, _ in nil }
        let blank = try record(model, land, draft)
        let nothing = await PrintCenter.shared.compose([(batch, blank)], scope: .only(.gcn), model: model)
        #expect(nothing == nil)
        #expect(model.alert?.title == "Chưa in được")
        model.alert = nil
    }

    /// Gõ vào đơn thì tờ đơn dựng lại sau mỗi lần lưu. PDFView vẽ trang mới ở nền nên gán thẳng tài liệu mới là trang trắng
    /// vài khung hình (nháy theo từng lần lưu). Khung xem phải giữ đúng PDFView đó, phủ ảnh trang mới ngay lượt thay, giữ
    /// mức phóng to đang xem; mở hồ sơ khác thì là giấy tờ khác, không phủ và vừa lại cả trang.
    @MainActor @Test func savingTypedTextRefreshesTheComposedFormWithoutFlashing() async throws {
        let (model, _) = try await prepare()
        // Ảnh phủ sống nửa giây; tiến trình test bận có lúc tới lượt kiểm thì đã quá. Kéo dài để không đua giờ.
        let lifetime = SteadyPDFView.coverLifetime
        SteadyPDFView.coverLifetime = 2
        defer { SteadyPDFView.coverLifetime = lifetime }
        let land = try await enterForms(model)
        let ready = try await addForm(form(name: "Nguyễn Văn Mẫu"), to: land, in: model)
        let other = try await addForm(form(name: "Trần Thị Mẫu", id: "001099000002", number: "124"), to: land, in: model)
        model.selectedCase = ready
        #expect(!model.showsFormInfo && model.viewedKind == .gcn)
        let window = try await openWindow(model, width: 1500)
        defer { window.orderOut(nil) }
        let frameView = try #require(window.contentView?.superview)
        func viewer() -> SteadyPDFView? { views(SteadyPDFView.self, in: frameView).first }
        try await wait("khung xem hiện tờ đơn") { viewer()?.document != nil }
        let pdf = try #require(viewer())
        let shown = try #require(pdf.document)
        pdf.scaleFactor *= 1.5
        let zoom = pdf.scaleFactor

        // Lưu chữ vừa gõ: lô đổi, khung xem dựng lại tờ đơn.
        let item = try record(model, land, ready)
        var typed = try #require(item.form)
        typed.form.phone = "0912345678"
        model.replace(try await model.store.setForm(batchID: land, caseID: ready, form: typed))
        for _ in 0..<300 where viewer()?.document === shown {
            frameView.layoutSubtreeIfNeeded()
            window.displayIfNeeded()
            try await Task.sleep(for: .milliseconds(5))
        }
        let refreshed = try #require(viewer())
        #expect(refreshed === pdf, "Khung xem dựng lại cả PDFView")
        #expect(refreshed.document !== shown, "Lưu đơn mà tờ đơn không dựng lại")
        #expect(refreshed.coverImageView != nil, "Thay tài liệu mà không phủ ảnh trang mới: PDFView trắng tới khi vẽ xong")
        #expect(!refreshed.autoScales && abs(refreshed.scaleFactor - zoom) < 0.001,
                "Mức phóng to \(zoom) về \(refreshed.scaleFactor) sau khi lưu")
        try await Task.sleep(for: .milliseconds(Int(SteadyPDFView.coverLifetime * 1000) + 300))
        #expect(refreshed.coverImageView == nil, "Ảnh phủ phải bỏ khi PDFView đã vẽ xong")

        // Hồ sơ khác: thay thường, vừa cả trang.
        let before = refreshed.document
        model.selectedCase = other
        try await wait("khung xem hiện tờ đơn của hồ sơ khác") {
            frameView.layoutSubtreeIfNeeded()
            return viewer()?.document != nil && viewer()?.document !== before
        }
        let next = try #require(viewer())
        #expect(next.coverImageView == nil && next.autoScales, "Mở hồ sơ khác vẫn giữ ảnh phủ hay mức phóng của hồ sơ trước")
    }

    @MainActor @Test func aScanCaseWithoutACoverStillHasNothingToShowOrPrint() async throws {
        let (model, calls) = try await prepare()
        let scan = try await lot("quet-khong-bia", form: false, in: model)
        model.selection = .batch(scan)
        model.noteScanRequested(first: .gt)
        try await deliver(0.3, to: model)
        let item = try #require(model.currentCase)
        #expect(item.form == nil && item.gcnPages.isEmpty)
        #expect(PrintScope.only(.gcn).kinds(of: item) == [] && PrintScope.whole.kinds(of: item) == [.gt])
        guard case .unavailable = await model.casePreview(for: item, kind: .gcn, enhanced: true, original: nil) else {
            Issue.record("Hồ sơ quét chưa có GCN thì không có gì để xem")
            return
        }
        #expect(calls.composed.isEmpty, "Hồ sơ quét không bao giờ dựng tờ đơn")
        #expect(model.step == .gcn(batchID: scan, caseID: item.id), "Hồ sơ quét bắt đầu bằng GT vẫn chờ GCN như trước")
        #expect(model.notice?.contains("Quét GCN") == true)
        model.cancelStep()
    }

    // MARK: Tìm

    @MainActor @Test func searchFindsFormsByCodeNameAndNumberAndStaysInsideTheArea() async throws {
        let (model, _) = try await prepare()
        // Tên, mã và seri riêng của ca này: tìm đi qua mọi lô của khu, kể cả lô của các ca khác trong cùng tiến trình.
        let code = "CHUACOGIAY_01234_77_88"
        let serial = try #require(Serial("AB 87654321"))
        let scan = try await lot("tim-khu-quet", form: false, in: model)
        let land = try await lot("tim-khu-don", form: true, in: model)
        model.selection = .batch(scan)
        model.noteScanRequested()
        try await deliver(0.3, to: model)
        let scanned = try #require(model.selectedCase)
        model.replace(try await model.store.setSerial(batchID: scan, caseID: scanned, serial: serial, status: .confirmed))
        model.cancelStep()
        let ready = try await addForm(form(name: "Phạm Văn Kiếm", id: "001099000077", sheet: "77", number: "88"), to: land, in: model)
        let draft = try await addForm(form(name: "Đỗ Thị Dở", complete: false, id: ""), to: land, in: model)
        let empty = try await addForm(LandFormRecord(), to: land, in: model)

        model.selection = .batch(land)
        #expect(model.mode == .landForm)
        func found(_ text: String) -> [DocumentSearchResult] { model.documentSearchResults(for: text) }
        let byCode = found(code)
        #expect(byCode.map(\.filename) == ["\(code)_GCN.pdf"], "Tìm theo mã ra tờ đơn: \(byCode.map(\.filename))")
        #expect(byCode.first?.caseID == ready && byCode.first?.isForm == true && byCode.first?.kind == .gcn)
        #expect(byCode.first?.names == ["Phạm Văn Kiếm"])
        #expect(found("pham van kiem").map(\.caseID) == [ready], "Tìm theo họ tên trên đơn")
        #expect(found("001099000077").map(\.caseID) == [ready], "Tìm theo số giấy tờ trên đơn")
        #expect(found("chuacogiay 01234 77 88 gcn").map(\.caseID) == [ready], "Tìm theo tên file khi xuất")
        // Đơn đang gõ dở chưa có mã vẫn tìm được theo tên người; đơn chưa gõ gì, chưa có trang nào thì không có gì để tìm.
        #expect(found("do thi do").map(\.filename) == ["Đơn · Đỗ Thị Dở"])
        #expect(found("do thi do").first?.caseID == draft)
        let blankHits = found("don chua co ten").filter { $0.caseID == empty }
        #expect(blankHits.isEmpty, "Đơn trống không được hiện trong kết quả tìm")
        #expect(found("AB 87654321").isEmpty, "Khu Đăng ký không tìm ra hồ sơ quét")
        let readyRecord = try record(model, land, ready)
        #expect(model.holderNames.persons(for: readyRecord).map(\.name) == ["Phạm Văn Kiếm"])

        // Mở một kết quả là mở đúng giấy tờ ấy.
        model.searchText = "do thi do"
        let draftHit = try #require(found("do thi do").first), codeHit = try #require(byCode.first)
        model.selectSearchResult(draftHit)
        #expect(model.selectedCase == draft && !model.showsFormInfo && model.viewedKind == .gcn)
        #expect(model.summary(for: [.file(draftHit), .file(codeHit)]).breakdown == "2 Đơn · 0 GT")
        model.searchText = ""

        model.selection = .batch(scan)
        #expect(model.mode == .scan)
        #expect(found("AB 87654321").map(\.filename) == [Naming.fileName(serial: serial, kind: .gcn)])
        #expect(found("pham van kiem").isEmpty && found(code).isEmpty, "Khu quét không tìm ra đơn")
    }

    // MARK: Xuất, Drive

    @MainActor @Test func formLotsExportOneLotAtATimeIntoTheirOwnFolder() async throws {
        let (model, calls) = try await prepare()
        let land = try await lot("05.02.26", form: true, in: model)
        let second = try await lot("05.02.26-2", form: true, in: model)
        let scan = try await lot("05.02.26", form: false, in: model)
        let draft = try await addForm(form(name: "Trần Thị Mẫu", complete: false), to: land, in: model)
        _ = try await addForm(form(name: "Nguyễn Văn Mẫu"), to: second, in: model)
        let formFolder = model.exportFolder.appendingPathComponent("Đơn đăng ký")
        #expect(model.exportDestination(for: try #require(model.batches.first { $0.id == land })) == formFolder)
        #expect(model.exportDestination(for: try #require(model.batches.first { $0.id == scan })) == model.exportFolder)

        // Lệnh xuất của lõi nhận đúng lô, đúng đích.
        model.export(try #require(model.batches.first { $0.id == land }), conflict: .refuse)
        try await wait("xuất lô đơn") { !model.isExporting && calls.exports.count == 1 }
        #expect(calls.exports[0].batchID == land && calls.exports[0].destination == formFolder)
        #expect(model.prompt?.title == "Đã có lô 05.02.26 ở thư mục xuất", "Hộp hỏi thay bản cũ dùng lại")
        model.prompt = nil
        model.export(try #require(model.batches.first { $0.id == scan }), conflict: .refuse)
        try await wait("xuất lô quét") { !model.isExporting && calls.exports.count == 2 }
        #expect(calls.exports[1].batchID == scan && calls.exports[1].destination == model.exportFolder, "Lô quét vẫn xuất ra thư mục xuất")
        model.prompt = nil

        // Nút Xuất ở khu Đăng ký: từng lô, không gom ngày. Lô có đơn chưa đủ mã bị chặn và mở đúng đơn ấy.
        model.selection = .batch(land)
        #expect(model.mode == .landForm)
        let offered = Set(model.exportableLots.map(\.id))
        #expect(offered == [land, second], "Ngày có hai lô đơn: nút Xuất cho chọn từng lô")
        model.exportCurrent()
        try await wait("kiểm lô đơn") { model.alert != nil }
        #expect(model.alert?.title == "Chưa xuất được lô 05.02.26", "Khu Đăng ký không xuất theo ngày: \(model.alert?.title ?? "")")
        #expect(model.alert?.exportCase?.batchID == land && model.alert?.exportCase?.caseID == draft)
        #expect(calls.exports.count == 2)
        model.openExportCase(batchID: land, caseID: draft)
        #expect(model.selectedCase == draft && model.showsFormInfo, "Đơn thiếu thông tin thì mở đoạn Thông tin để sửa")
        model.alert = nil

        // Trang hỏng khi dựng file: tìm đúng hồ sơ đơn theo tên file của nó, kể cả khi lõi báo cả đường dẫn con.
        let ready = try #require(model.batches.first { $0.id == second }?.cases.first)
        let page = try await model.store.commit(pages: try ScanImport.payloads(fromPDF: Self.pdfData(pages: 1)), to: .gt(batchID: second, caseID: ready.id))
        model.replace(page.batch)
        model.showUnreadableExport(page.batch, filename: "Đồng Mẫu/\(Self.code)/\(Self.code)_GT.pdf", number: 1)
        #expect(model.alert?.exportCase?.caseID == ready.id && model.alert?.exportPage?.kind == .gt)
        model.alert = nil

        // Mở thư mục xuất theo khu.
        model.showExportFolderInFinder()
        #expect(calls.opened.last == formFolder)
        model.selection = .batch(scan)
        model.showExportFolderInFinder()
        #expect(calls.opened.last == model.exportFolder)

        // Khu quét vẫn xuất theo ngày như trước.
        model.noteScanRequested(first: .gt)
        try await deliver(0.3, to: model)
        model.cancelStep()
        model.exportCurrent()
        try await wait("kiểm ngày quét") { model.alert != nil }
        #expect(model.alert?.title == "Chưa xuất được ngày 05.02.26", "Khu quét phải xuất theo ngày như trước: \(model.alert?.title ?? "")")
        model.alert = nil
    }

    /// Từ 1.0.92 lô đơn tải lên Drive theo `<ngày>/<thôn>_DKDD/<mã>/` (luồng gửi kiểm ở AppDriveLayoutTests với Drive giả;
    /// ca này không gọi `requestUpload` vì `DriveManager.shared` ở đây là bản thật). Tải xong thì lô được đánh dấu như lô quét.
    @MainActor @Test func formLotsAreMarkedUploadedAfterDrive() async throws {
        let (model, _) = try await prepare()
        let land = try await lot("len-drive", form: true, in: model)
        _ = try await addForm(form(name: "Nguyễn Văn Mẫu"), to: land, in: model)
        model.selection = .batch(land)
        let revision = try #require(model.currentBatch?.revision)
        model.noteUploaded(land, revision: revision)
        try await wait("đánh dấu đã tải") { model.batches.first { $0.id == land }?.isUploaded == true }
        let stored = try await model.store.batch(land)
        #expect(stored.isUploaded && stored.uploadedRevision == revision)
        model.setMode(.scan)
    }

    // MARK: Điện thoại qua mã QR

    @MainActor @Test func thePhonePageCallsTheGCNSlotDonWhileTheFormAreaIsOpen() async throws {
        let (model, _) = try await prepare()
        _ = try await enterForms(model)
        await model.startPhoneLink()
        let hub = try #require(model.phoneLink)
        defer { model.stopPhoneLink() }
        #expect(hub.gcnTitle == PhoneLinkBoard.formTitle, "Mở cổng ở khu Đăng ký: nút chụp trên điện thoại phải là Đơn")
        // Chưa máy nào nối thì đổi khu chỉ đổi nhãn, không nhắc gì.
        model.notice = nil
        model.setMode(.scan)
        #expect(hub.gcnTitle == DocumentKind.gcn.rawValue)
        #expect(model.notice == nil)
        // Có máy đang nối: trang của nó giữ nhãn cũ tới khi tải lại, nên phải nói ra.
        let joined = await hub.handle(HTTPRequest(method: "POST", path: "/join", query: ["t": hub.token, "name": "Máy mẫu"]))
        #expect(joined.status == 200)
        _ = try await enterForms(model)
        #expect(hub.gcnTitle == PhoneLinkBoard.formTitle)
        #expect(model.notice?.contains("tải lại trang") == true, "Lời nhắc: \(model.notice ?? "")")
        model.setMode(.scan)
    }

    // MARK: Cửa sổ

    @MainActor private func openWindow(_ model: AppModel, width: CGFloat) async throws -> NSWindow {
        let view = ContentView().environmentObject(model).environmentObject(UpdateManager.shared).environmentObject(DriveManager.shared)
        let controller = NSHostingController(rootView: view)
        controller.sceneBridgingOptions = [.toolbars, .title]
        let visible = try #require(NSScreen.main).visibleFrame
        let frame = NSRect(x: visible.minX + 10, y: visible.minY + 10, width: width, height: 700)
        let window = LandHiddenWindow(contentRect: frame, styleMask: [.titled, .closable, .miniaturizable, .resizable, .fullSizeContentView],
                                      backing: .buffered, defer: false)
        window.alphaValue = 0
        window.ignoresMouseEvents = true
        window.isReleasedWhenClosed = false
        window.isExcludedFromWindowsMenu = true
        window.appearance = NSAppearance(named: .aqua)
        window.contentViewController = controller
        window.setFrame(frame, display: false)
        window.orderBack(nil)
        try await pump(window)
        return window
    }

    @MainActor private func pump(_ window: NSWindow, ticks: Int = 30) async throws {
        let frameView = try #require(window.contentView?.superview)
        for _ in 0..<ticks {
            frameView.needsLayout = true
            frameView.layoutSubtreeIfNeeded()
            window.displayIfNeeded()
            try await Task.sleep(for: .milliseconds(20))
        }
    }

    private func views<T: NSView>(_ type: T.Type, in root: NSView) -> [T] {
        root.subviews.flatMap { ($0 as? T).map { [$0] } ?? [] } + root.subviews.flatMap { views(type, in: $0) }
    }

    private func hasClass(_ text: String, in root: NSView) -> Bool {
        String(describing: Swift.type(of: root)).contains(text) || root.subviews.contains { hasClass(text, in: $0) }
    }

    @MainActor private func segments(_ window: NSWindow) throws -> [[String]] {
        let frameView = try #require(window.contentView?.superview)
        return views(NSSegmentedControl.self, in: frameView).map { control in
            (0..<control.segmentCount).map { control.label(forSegment: $0) ?? control.toolTip(forSegment: $0) ?? "" }
        }
    }

    @MainActor private func modeSwitch(_ window: NSWindow) throws -> NSSegmentedControl {
        let frameView = try #require(window.contentView?.superview)
        return try #require(views(NSSegmentedControl.self, in: frameView).first { $0.toolTip(forSegment: 1)?.contains("Đăng ký đất đai") == true },
                            "Thanh công cụ thiếu công tắc khu")
    }

    @MainActor private func toolbarLabels(_ window: NSWindow) -> [String] { window.toolbar?.items.map(\.label) ?? [] }

    /// Hồ sơ đơn: hàng tab chỉ còn tab (Đơn, GT; cột hẹp thêm Thông tin), đứng giữa phía trên tờ đơn. Các nút của đơn (Thêm
    /// từ file, Quét tờ đơn đã ký, In, Nhân bản, Sửa hay Hủy sửa và Lưu) và mã QR điện thoại ở khung Hồ sơ mới. Mọi nút nằm
    /// trọn trong cột chi tiết: hàng rộng hơn cột thì SwiftUI căn giữa rồi cắt cả hai mép, tab mất chữ đầu và nút cuối ra
    /// ngoài. Các nút chỉ biểu tượng tìm theo tên trợ năng (nút có viền của SwiftUI không phải NSControl), khung tính theo
    /// tọa độ màn hình.
    @MainActor private func expectFormRowFits(_ window: NSWindow, _ what: String, buttons: [String], absent: [String] = []) throws {
        NSApplication.shared.accessibilitySetValue(true, forAttribute: NSAccessibility.Attribute(rawValue: "AXEnhancedUserInterface"))
        let frameView = try #require(window.contentView?.superview)
        let tabs = try #require(views(NSSegmentedControl.self, in: frameView).first { $0.label(forSegment: 0)?.hasPrefix("Đơn") == true },
                                "\(what): không thấy tab Đơn")
        let split = try #require(views(NSSplitView.self, in: frameView).first)
        let pane = try #require(split.arrangedSubviews.last)
        let column = window.convertToScreen(pane.convert(pane.bounds, to: nil))
        let band = window.convertToScreen(tabs.convert(tabs.bounds, to: nil))
        var all: [(name: String, frame: NSRect)] = []
        func walk(_ node: AnyObject, _ depth: Int) {
            guard depth < 40 else { return }
            let role = (node.accessibilityRole?() as NSAccessibility.Role?)?.rawValue ?? ""
            if role.contains("Button") || role == "AXRadioGroup", let frame = node.accessibilityFrame?() as NSRect?, !frame.isEmpty {
                let label = (node.accessibilityLabel?() as String?) ?? (node.accessibilityTitle?() as String?) ?? role
                all.append((label, frame))
            }
            for child in (node.accessibilityChildren?() as [Any]?) ?? [] { walk(child as AnyObject, depth + 1) }
        }
        walk(pane, 0)
        let edges = "cột \(Int(column.minX))…\(Int(column.maxX))"
        let wanted = all.filter { buttons.contains($0.name) }
        let found = wanted.map { "\($0.name) \(Int($0.frame.minX))…\(Int($0.frame.maxX))" }
        for button in buttons {
            #expect(wanted.contains { $0.name == button }, "\(what): thiếu nút \(button), \(edges): \(found)")
        }
        for button in absent {
            #expect(!all.contains { $0.name == button }, "\(what): không được có nút \(button)")
        }
        // Hàng rộng hơn cột trừ lề 10 pt thì không bị cắt ngay mà ăn vào lề trước, và cả cột (dòng tên phía trên, thanh
        // đáy) lệch theo: giữ đủ lề hai bên, cho cả tab lẫn các nút.
        let outside = (wanted + [("tab", band)]).filter { $0.1.minX < column.minX + 9 || $0.1.maxX > column.maxX - 9 }
        #expect(outside.isEmpty, "\(what): nút tràn hay mất lề, \(edges): \(found), tab \(Int(band.minX))…\(Int(band.maxX))")
        // Hàng tab không còn nút của đơn.
        let onTabRow = wanted.filter { abs($0.frame.midY - band.midY) < band.height / 2 && $0.frame.maxX > band.minX - 120
            && $0.frame.minX < band.maxX + 120 }
        #expect(onTabRow.isEmpty, "\(what): nút của đơn còn cạnh tab: \(onTabRow.map(\.name))")
        // Tab đứng giữa tờ đơn đang hiện.
        if let pdf = views(PDFView.self, in: frameView).first(where: { !$0.isHiddenOrHasHiddenAncestor && $0.bounds.width > 50 }) {
            let sheet = window.convertToScreen(pdf.convert(pdf.bounds, to: nil))
            #expect(abs(sheet.midX - band.midX) < 3, "\(what): tab \(Int(band.midX)) không giữa tờ đơn \(Int(sheet.midX))")
        }
        let copies = views(NSSegmentedControl.self, in: frameView).filter { $0.label(forSegment: 0)?.hasPrefix("Đơn") == true }
        #expect(copies.count == 1, "\(what): \(copies.count) hàng tab trong cửa sổ")
        // Tab bị ép hẹp hơn chữ của nó thì chữ bị cắt dù cả hàng vẫn trong cột.
        #expect(tabs.frame.width >= tabs.intrinsicContentSize.width - 1,
                "\(what): tab bị ép \(Int(tabs.frame.width)) < \(Int(tabs.intrinsicContentSize.width)): \(found)")
    }

    /// Thanh công cụ không được tràn: không nút nào bị đẩy vào ».
    @MainActor private func expectNoOverflow(_ window: NSWindow, _ what: String) throws {
        let toolbar = try #require(window.toolbar)
        let frameView = try #require(window.contentView?.superview)
        #expect(!hasClass("NSToolbarClippedItemsIndicator", in: frameView), "\(what): thanh công cụ có nút »")
        // Vạch ngăn theo cột của NavigationSplitView là một mục của thanh công cụ nhưng không bao giờ "hiện".
        let visible = toolbar.visibleItems ?? []
        let pushed = toolbar.items.filter { item in !visible.contains(item) && !item.itemIdentifier.rawValue.contains("Separator") }
            .map { "\($0.label)[\($0.itemIdentifier.rawValue.suffix(24))]" }
        #expect(pushed.isEmpty, "\(what): bị đẩy vào »: \(pushed)")
        let widest = views(NSSegmentedControl.self, in: frameView).filter { $0.toolTip(forSegment: 1)?.contains("Đăng ký đất đai") == true }
        // Mỗi khu một nút chỉ biểu tượng, khoảng 38 pt: hai khu 76, ba khu (thêm Bản đồ từ 1.0.76) 114.
        let limit = 38 * CGFloat(widest.first?.segmentCount ?? 2)
        #expect(widest.count == 1 && (widest.first?.frame.width ?? 999) <= limit, "\(what): công tắc khu \(widest.map(\.frame.width)), tối đa \(limit)")
    }

    /// Có SMARTDOC_SHOT_DIR thì lưu ảnh cửa sổ (ghép lên nền cửa sổ, vẽ lại trang PDF đang hiện) để xem bố cục.
    @MainActor private func save(_ window: NSWindow, _ name: String) throws {
        guard let folder = ProcessInfo.processInfo.environment["SMARTDOC_SHOT_DIR"] else { return }
        let frame = try #require(window.contentView?.superview)
        let rep = try #require(frame.bitmapImageRepForCachingDisplay(in: frame.bounds))
        frame.cacheDisplay(in: frame.bounds, to: rep)
        let flat = NSImage(size: frame.bounds.size)
        flat.lockFocus()
        NSColor.windowBackgroundColor.setFill()
        NSRect(origin: .zero, size: frame.bounds.size).fill()
        rep.draw(in: NSRect(origin: .zero, size: frame.bounds.size))
        for pdf in views(PDFView.self, in: frame) {
            guard let page = pdf.currentPage else { continue }
            let whole = pdf.convert(page.bounds(for: .mediaBox), from: page)
            var target = pdf.convert(whole.intersection(pdf.bounds), to: frame)
            if frame.isFlipped { target.origin.y = frame.bounds.height - target.maxY }
            guard whole.width > 1, pdf.bounds.contains(whole.insetBy(dx: 1, dy: 1)) else { continue }
            page.thumbnail(of: NSSize(width: target.width * 2, height: target.height * 2), for: .mediaBox).draw(in: target)
        }
        flat.unlockFocus()
        let tiff = try #require(flat.tiffRepresentation)
        let png = try #require(NSBitmapImageRep(data: tiff)?.representation(using: .png, properties: [:]))
        try FileManager.default.createDirectory(atPath: folder, withIntermediateDirectories: true)
        try png.write(to: URL(fileURLWithPath: "\(folder)/\(name).png"))
    }

    /// Khu đã nhớ trên đĩa, không qua lớp ghi đè của tiến trình test.
    private func rememberedMode() -> String? {
        CFPreferencesAppSynchronize(kCFPreferencesCurrentApplication)
        return CFPreferencesCopyValue("workMode" as CFString, kCFPreferencesCurrentApplication, kCFPreferencesCurrentUser, kCFPreferencesAnyHost) as? String
    }

    /// 1180 là cửa sổ nhỏ nhất; thanh bên 260 là rộng nhất, lúc cột chi tiết (nơi đặt các lệnh) hẹp nhất.
    @MainActor @Test(arguments: [(CGFloat(1180), CGFloat(200)), (1180, 260), (1500, 200)])
    func theSwitchFitsTheToolbarAndEachAreaShowsItsOwnCommands(width: CGFloat, sidebar: CGFloat) async throws {
        let (model, _) = try await prepare()
        // Mỗi khu có vài hồ sơ để ảnh chụp giống lúc làm việc.
        if model.currentBatch?.cases.contains(where: { $0.serial != nil }) != true {
            model.noteScanRequested()
            try await deliver(0.8, to: model)
            let scanned = try #require(model.selectedCase), batch = try #require(model.currentBatch?.id)
            model.replace(try await model.store.setSerial(batchID: batch, caseID: scanned, serial: Serial("AB 12345678"), status: .confirmed))
            model.cancelStep()
        }
        let land = try await enterForms(model)
        // Các ca khác trong cùng tiến trình cũng thêm đơn vào lô này (có ca thêm "Trần Thị Mẫu" đủ mã, có ca thêm đơn đủ mã
        // chưa có GT), nên tìm đúng loại hồ sơ cần chứ không chỉ theo tên.
        func isDraft(_ c: CaseRecord) -> Bool { c.formHolderName == "Trần Thị Mẫu" && c.form?.isReady != true }
        func isReadyWithCards(_ c: CaseRecord) -> Bool { c.form?.isReady == true && c.gtPages.count == 2 }
        if model.currentBatch?.cases.contains(where: isDraft) != true {
            _ = try await addForm(form(name: "Trần Thị Mẫu", complete: false), to: land, in: model)
        }
        if model.currentBatch?.cases.contains(where: isReadyWithCards) != true {
            let ready = try await addForm(form(name: "Nguyễn Văn Mẫu"), to: land, in: model)
            model.replace(try await model.store.commit(pages: try ScanImport.payloads(fromPDF: Self.pdfData(pages: 2, gray: 0.85)),
                                                       to: .gt(batchID: land, caseID: ready)).batch)
        }
        model.setMode(.scan)
        model.selectedCase = model.currentBatch?.cases.last { $0.serial != nil }?.id

        let window = try await openWindow(model, width: width)
        defer { window.orderOut(nil) }
        let frameView = try #require(window.contentView?.superview)
        try #require(views(NSSplitView.self, in: frameView).first).setPosition(sidebar, ofDividerAt: 0)
        try await pump(window)
        let name = sidebar == 200 ? "\(Int(width))" : "\(Int(width))-thanh-ben-\(Int(sidebar))"

        // Khu quét: đủ sáu lệnh cũ, thêm công tắc khu, không tràn.
        try expectNoOverflow(window, "Khu quét \(name)")
        for label in ["Lô mới", "Mở lô", "Nhập dữ liệu cũ", "Tải lên Drive", "Cập nhật"] {
            #expect(toolbarLabels(window).contains(label), "Khu quét thiếu \(label): \(toolbarLabels(window))")
        }
        let control = try modeSwitch(window)
        #expect(control.selectedSegment == 0)
        #expect(control.toolTip(forSegment: 0) == "Quét hồ sơ (⇧⌘H)" && control.toolTip(forSegment: 1) == "Đăng ký đất đai (⇧⌘D)",
                "Nút chỉ có biểu tượng thì phải có tên khi rê chuột")
        try save(window, "quet-\(name)")

        // Bấm ô thứ hai của công tắc: sang khu Đăng ký, cửa sổ nhớ khu.
        control.selectedSegment = 1
        _ = control.sendAction(control.action, to: control.target)
        try await wait("sang khu Đăng ký") { model.currentBatch?.id == land }
        try await pump(window)
        #expect(model.mode == .landForm)
        // Cửa sổ ghi khu đang làm ở lượt vẽ kế tiếp: chờ tới khi thấy trên đĩa.
        try await wait("app nhớ khu Đăng ký") { rememberedMode() == WorkMode.landForm.rawValue }
        try expectNoOverflow(window, "Khu Đăng ký \(name)")
        let after = try modeSwitch(window)
        #expect(after.selectedSegment == 1)
        let labels = toolbarLabels(window)
        #expect(!labels.contains("Mở lô") && !labels.contains("Nhập dữ liệu cũ"), "Khu Đăng ký không có lệnh của khu quét: \(labels)")
        #expect(labels.contains("Lô mới") && labels.contains("Tải lên Drive") && labels.contains("Cập nhật"))
        let upload = try #require(window.toolbar?.items.first { $0.label == "Tải lên Drive" })
        #expect(upload.toolTip?.hasPrefix("Tải lên Drive") == true, "Khu Đăng ký tải đơn lên Drive: \(upload.toolTip ?? "")")

        // Đơn chưa đủ mã: cột hẹp mở tab Thông tin; cột rộng thì Thông tin đứng cạnh khung xem, không còn là tab.
        let draft = try #require(model.currentBatch?.cases.first(where: isDraft))
        model.selectedCase = draft.id
        try await pump(window)
        var all = try segments(window)
        let tabs = try #require(all.first { $0.first?.hasPrefix("Đơn") == true }, "Hồ sơ đơn phải có tab Đơn: \(all)")
        if width < 1500 {
            #expect(tabs == ["Đơn", "GT (0)", "Thông tin"], "Cột hẹp: Thông tin là một tab: \(tabs)")
            #expect(model.showsFormInfo)
        } else {
            #expect(tabs == ["Đơn", "GT (0)"], "Cửa sổ rộng: Thông tin đứng cạnh khung xem: \(tabs)")
        }
        try save(window, "dang-ky-\(name)-don-chua-du")

        // Đơn đã đủ mã: mở tờ đơn (bản app dựng), có thẻ ở GT.
        let ready = try #require(model.currentBatch?.cases.first(where: isReadyWithCards))
        model.selectedCase = ready.id
        try await pump(window, ticks: 40)
        #expect(!model.showsFormInfo)
        all = try segments(window)
        #expect(all.contains { $0.first == "Đơn" && $0.dropFirst().first == "GT (2)" }, "Tab của đơn đủ mã: \(all)")
        try save(window, "dang-ky-\(name)-don-du-ma")
        // Nhân bản và Sửa đứng cạnh nút In; lúc đang sửa, Hủy sửa và Lưu thế đúng hai chỗ ấy. Hàng rộng nhất là đơn đủ mã
        // ở tab Đơn (có thêm nút Thêm từ file), và vẫn phải vừa cột chi tiết hẹp nhất. Hàng đòi rộng hơn cột thì
        // NavigationSplitView có khi ép thanh bên hẹp lại thay vì tràn: thanh bên phải giữ đúng bề rộng đã kéo.
        func sidebarWidth() -> CGFloat { views(NSSplitView.self, in: frameView).first?.arrangedSubviews.first?.frame.width ?? 0 }
        #expect(abs(sidebarWidth() - sidebar) < 2, "Đơn khóa \(name): thanh bên \(sidebarWidth()), đã kéo \(sidebar)")
        // Nút đổi chỗ hai cột ở khung Hồ sơ mới, chỉ khi tờ đơn và phần điền đơn đứng cạnh nhau (cửa sổ rộng).
        let swap = "Đổi chỗ tờ đơn và phần điền đơn"
        let shared = ["Chụp căn cước và ký trên điện thoại", "Quét tờ đơn đã ký", "Thêm Đơn từ file…"] + (width >= 1500 ? [swap] : [])
        let noSwap = width >= 1500 ? [] : [swap]
        try expectFormRowFits(window, "Đơn khóa \(name)", buttons: shared + ["Nhân bản đơn", "Sửa đơn"], absent: noSwap)
        LandFormEditLock.shared.begin(ready.id)
        defer { LandFormEditLock.shared.finish(ready.id) }
        try await pump(window)
        try expectFormRowFits(window, "Đơn đang sửa \(name)", buttons: shared + ["Hủy sửa", "Lưu đơn"], absent: noSwap)
        #expect(abs(sidebarWidth() - sidebar) < 2, "Đơn đang sửa \(name): thanh bên \(sidebarWidth()), đã kéo \(sidebar)")
        try save(window, "dang-ky-\(name)-don-dang-sua")
        if width >= 1500 {
            // Đổi chỗ hai cột: tờ đơn sang phải, phần điền đơn sang trái; ô đang gõ vẫn là ô đó (không dựng lại), tab vẫn
            // giữa tờ đơn. Lựa chọn được nhớ, nên trả lại như cũ ở cuối.
            func nameField() -> NSTextField? { views(NSTextField.self, in: frameView).first { $0.accessibilityLabel() == "Họ và tên" } }
            func screen(_ view: NSView) -> NSRect { window.convertToScreen(view.convert(view.bounds, to: nil)) }
            func sheet() -> NSView? { views(PDFView.self, in: frameView).first { !$0.isHiddenOrHasHiddenAncestor && $0.bounds.width > 50 } }
            let field = try #require(nameField(), "không thấy ô Họ và tên")
            let pdf = try #require(sheet())
            #expect(screen(pdf).maxX <= screen(field).minX, "Mặc định tờ đơn bên trái phần điền đơn")
            UserDefaults.standard.set(true, forKey: "landFormInfoLeading")
            defer { UserDefaults.standard.removeObject(forKey: "landFormInfoLeading") }
            try await pump(window, ticks: 40)
            let moved = try #require(nameField())
            #expect(moved === field, "Đổi chỗ dựng lại ô đang gõ")
            let swapped = try #require(sheet())
            #expect(screen(swapped).minX >= screen(moved).maxX, "Đổi chỗ: tờ đơn sang phải phần điền đơn")
            try expectFormRowFits(window, "Đơn đang sửa, đã đổi chỗ \(name)", buttons: shared + ["Hủy sửa", "Lưu đơn"])
            try save(window, "dang-ky-\(name)-doi-cho")
            UserDefaults.standard.removeObject(forKey: "landFormInfoLeading")
            try await pump(window)
        }
        LandFormEditLock.shared.finish(ready.id)
        try await pump(window)
        model.viewedKind = .gt
        try await pump(window, ticks: 40)
        try save(window, "dang-ky-\(name)-gt")

        // Về khu quét bằng công tắc: lệnh cũ trở lại, khu nhớ theo.
        let back = try modeSwitch(window)
        back.selectedSegment = 0
        _ = back.sendAction(back.action, to: back.target)
        try await pump(window)
        #expect(model.mode == .scan && model.currentBatch?.isLandForm == false)
        try await wait("app nhớ khu quét") { rememberedMode() == WorkMode.scan.rawValue }
        #expect(toolbarLabels(window).contains("Mở lô") && toolbarLabels(window).contains("Nhập dữ liệu cũ"))
        try expectNoOverflow(window, "Về khu quét \(name)")
    }
}
