import AppKit
import CoreGraphics
import Foundation
import Testing
import UniformTypeIdentifiers
@testable import ReviewedAppModel
@testable import SmartDocCore

/// Chụp ảnh (Take Photo) bằng iPhone qua Continuity: mỗi lượt chỉ một tấm, nên app đi theo từng tấm (`photoNext`): GCN chưa
/// đủ hai trang thì chụp tiếp GCN, thẻ mới một mặt thì chụp mặt sau, đủ rồi mới sang loại giấy còn trống; nút chính tự mở
/// lại camera đúng một lần cho mỗi tấm (`claimPhotoReopen`). Quét tài liệu (PDF nhiều trang) giữ luồng cũ. Đơn nhiều thửa đủ
/// hai mặt thẻ mà chưa có thửa thì tấm kế tiếp là phiếu kê thửa, vào sheet Đọc phiếu chứ không thành trang của hồ sơ. Không
/// gọi AI, không mở cổng mạng. Ảnh và tên đều hư cấu.
/// Chạy trong harness AppModelReview với SMARTDOC_ROOT=.../CodexDeskApp-... (`LandFormBed.prepare`).
@MainActor
@Suite(.serialized) struct AppPhotoCaptureFlowTests {
    private static let jpeg = NSPasteboard.PasteboardType(UTType.jpeg.identifier)
    private static let captureChoiceKey = "lastCaptureDesk"

    // MARK: Đồ dùng

    /// `noteScanRequested` ghi lựa chọn camera vào `UserDefaults` chuẩn: trả lại như cũ sau mỗi ca, không để lại khóa nào.
    private static func keepCaptureChoice() -> () -> Void {
        let before = UserDefaults.standard.object(forKey: captureChoiceKey)
        return {
            if let before { UserDefaults.standard.set(before, forKey: captureChoiceKey) }
            else { UserDefaults.standard.removeObject(forKey: captureChoiceKey) }
        }
    }

    /// Lô quét mới của riêng một ca, đang chọn.
    private static func scanBatch(_ model: AppModel, name: String) async throws -> Batch {
        let batch = try await model.store.createBatch(name: "\(name)-\(UUID().uuidString.prefix(4))")
        await model.reload()
        model.selection = .batch(batch.id)
        model.cancelStep()
        return batch
    }

    /// Continuity dán bản chụp lên pasteboard riêng; app đọc ngay trong lời gọi rồi lưu ở nền.
    private static func deliver(_ model: AppModel, _ data: Data, as type: NSPasteboard.PasteboardType? = nil) async throws {
        let type = type ?? jpeg
        let board = NSPasteboard(name: NSPasteboard.Name("smartdoc-photo-\(UUID().uuidString)"))
        defer { board.releaseGlobally() }
        board.clearContents()
        #expect(board.setData(data, forType: type))
        #expect(model.receive(pasteboard: board))
        await model.finishReceiving()
    }

    private static func cases(_ model: AppModel, _ batch: UUID) async throws -> [CaseRecord] {
        try await model.store.batch(batch).cases
    }

    /// Ảnh chụp giả một trang giấy sáng trên mặt bàn tối, cỡ nhỏ.
    private static func paperPhoto(_ caption: String) -> Data {
        let c = CGContext(data: nil, width: 900, height: 1200, bitsPerComponent: 8, bytesPerRow: 0,
                          space: CGColorSpace(name: CGColorSpace.sRGB)!, bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue)!
        c.setFillColor(CGColor(red: 0.18, green: 0.16, blue: 0.14, alpha: 1))
        c.fill(CGRect(x: 0, y: 0, width: 900, height: 1200))
        c.setFillColor(CGColor(red: 0.97, green: 0.95, blue: 0.9, alpha: 1))
        c.fill(CGRect(x: 120, y: 120, width: 660, height: 960))
        let font = CTFontCreateWithName("Helvetica" as CFString, 36, nil)
        for (index, line) in [caption, "GIAY MAU", "Du lieu hu cau"].enumerated() {
            c.textPosition = CGPoint(x: 170, y: 980 - CGFloat(index) * 70)
            CTLineDraw(CTLineCreateWithAttributedString(NSAttributedString(string: line, attributes: [
                .font: font, .foregroundColor: CGColor(gray: 0.1, alpha: 1),
            ])), c)
        }
        return LandFormBed.encode(c.makeImage()!, as: .jpeg)
    }

    /// PDF `count` trang như Quét tài liệu trả về.
    private static func scanPDF(pages count: Int) throws -> Data {
        let pdf = NSMutableData()
        var box = CGRect(x: 0, y: 0, width: 100, height: 140)
        let consumer = try #require(CGDataConsumer(data: pdf))
        let context = try #require(CGContext(consumer: consumer, mediaBox: &box, nil))
        for index in 0..<count {
            context.beginPDFPage(nil)
            context.setFillColor(CGColor(gray: 0.4 + 0.1 * CGFloat(index), alpha: 1))
            context.fill(box)
            context.endPDFPage()
        }
        context.closePDF()
        return pdf as Data
    }

    /// Hồ sơ dựng tay với số trang GCN, GT cho trước, để xét `photoNext` như một hàm thuần.
    private static func record(gcn: Int, gt: Int, form: Bool = false) -> CaseRecord {
        var record = CaseRecord()
        record.gcnPages = (0..<gcn).map { PageRecord(file: "GCN-\($0).jpg", width: 800, height: 1100) }
        record.gtPages = (0..<gt).map { PageRecord(file: "GT-\($0).jpg", width: 1012, height: 638) }
        if form { record.form = LandFormRecord() }
        return record
    }

    // MARK: photoNext

    @Test func photoNextAsksForWhatTheCaseStillMisses() async throws {
        let model = try await LandFormBed.prepare()
        let lot = UUID()
        func next(_ target: ScanTarget, _ record: CaseRecord, form: Bool = false) -> ScanTarget? {
            model.photoNext(after: target, record: record, form: form)
        }

        // Lô quét, GCN mới một trang: chụp tiếp GCN (mặt trong) của chính hồ sơ đó, không mở hồ sơ mới.
        let oneCover = Self.record(gcn: 1, gt: 0)
        #expect(next(.newCase(batchID: lot), oneCover) == .gcn(batchID: lot, caseID: oneCover.id))
        #expect(next(.gcn(batchID: lot, caseID: oneCover.id), oneCover) == .gcn(batchID: lot, caseID: oneCover.id))

        // GCN đủ hai trang, chưa có GT: sang GT. Bìa dài hơn hai trang cũng vậy.
        let cover = Self.record(gcn: 2, gt: 0)
        #expect(next(.gcn(batchID: lot, caseID: cover.id), cover) == .gt(batchID: lot, caseID: cover.id))
        #expect(next(.newCase(batchID: lot), cover) == .gt(batchID: lot, caseID: cover.id))
        let longCover = Self.record(gcn: 3, gt: 0)
        #expect(next(.gcn(batchID: lot, caseID: longCover.id), longCover) == .gt(batchID: lot, caseID: longCover.id))

        // Thẻ mới một mặt (GT lẻ): chụp mặt sau, kể cả khi đã có GCN.
        let front = Self.record(gcn: 0, gt: 1)
        #expect(next(.newCaseFromGT(batchID: lot), front) == .gt(batchID: lot, caseID: front.id))
        let thirdSide = Self.record(gcn: 2, gt: 3)
        #expect(next(.gt(batchID: lot, caseID: thirdSide.id), thirdSide) == .gt(batchID: lot, caseID: thirdSide.id))

        // GT chẵn mà chưa có GCN (lô quét): sang GCN của hồ sơ này để có tên.
        let cardOnly = Self.record(gcn: 0, gt: 2)
        #expect(next(.gt(batchID: lot, caseID: cardOnly.id), cardOnly) == .gcn(batchID: lot, caseID: cardOnly.id))
        #expect(next(.newCaseFromGT(batchID: lot), cardOnly) == .gcn(batchID: lot, caseID: cardOnly.id))

        // Đủ cả hai loại: hết việc.
        let full = Self.record(gcn: 2, gt: 2)
        #expect(next(.gt(batchID: lot, caseID: full.id), full) == nil)
        #expect(next(.gcn(batchID: lot, caseID: full.id), full) == nil)

        // Quét lại một trang: không có gì để chụp tiếp, dù hồ sơ còn thiếu.
        let page = oneCover.gcnPages[0]
        #expect(next(.recapture(batchID: lot, caseID: oneCover.id, kind: .gcn, pageID: page.id, expectedPage: page), oneCover) == nil)
        let side = front.gtPages[0]
        #expect(next(.recapture(batchID: lot, caseID: front.id, kind: .gt, pageID: side.id, expectedPage: side), front) == nil)

        // Lô đơn: đủ hai mặt thẻ là xong, không chờ tờ đơn (đã có bản app dựng); thẻ một mặt thì chụp mặt sau.
        let formCards = Self.record(gcn: 0, gt: 2, form: true)
        #expect(next(.newCaseFromGT(batchID: lot), formCards, form: true) == nil)
        #expect(next(.gt(batchID: lot, caseID: formCards.id), formCards, form: true) == nil)
        let formFront = Self.record(gcn: 0, gt: 1, form: true)
        #expect(next(.newCaseFromGT(batchID: lot), formFront, form: true) == .gt(batchID: lot, caseID: formFront.id))

        // Tờ đơn đã ký dài ngắn tùy số thửa: chụp tiếp tờ đơn tới khi người dùng bấm Xong, không tự sang GT.
        let signed = Self.record(gcn: 1, gt: 2, form: true)
        #expect(next(.gcn(batchID: lot, caseID: signed.id), signed, form: true) == .gcn(batchID: lot, caseID: signed.id))
        let longSigned = Self.record(gcn: 4, gt: 0, form: true)
        #expect(next(.gcn(batchID: lot, caseID: longSigned.id), longSigned, form: true) == .gcn(batchID: lot, caseID: longSigned.id))
        #expect(next(.newCase(batchID: lot), longSigned, form: true) == .gcn(batchID: lot, caseID: longSigned.id))
    }

    // MARK: Lô quét

    @Test func takePhotoInAScanLotWalksOneCaseShotByShot() async throws {
        let model = try await LandFormBed.prepare()
        let restoreChoice = Self.keepCaptureChoice()
        defer { restoreChoice() }
        let batch = try await Self.scanBatch(model, name: "chup-anh-lo-quet")
        defer { model.cancelStep() }
        #expect(model.step == .idle && !model.reopensPhoto)

        // Tấm 1: trang ngoài GCN, hồ sơ mới.
        model.noteScanRequested(first: .gcn)
        try await Self.deliver(model, Self.paperPhoto("GCN TRANG 1"))
        let made = try await Self.cases(model, batch.id)
        try #require(made.count == 1)
        let id = made[0].id
        #expect(made[0].gcnPages.count == 1)
        #expect(model.step == .gcn(batchID: batch.id, caseID: id), "GCN mới một trang: chụp tiếp mặt trong của chính hồ sơ này")
        #expect(model.reopensPhoto)
        #expect(model.claimPhotoReopen(), "nút chính tự mở lại camera")
        #expect(!model.claimPhotoReopen(), "mỗi tấm chỉ tự mở lại một lần")
        #expect(!model.reopensPhoto)
        #expect(model.step == .gcn(batchID: batch.id, caseID: id), "nhận lượt mở lại không đổi bước")

        // Tấm 2: trang trong GCN, vào cùng hồ sơ; GCN đủ hai trang thì sang GT.
        model.noteScanRequested(first: .gcn)
        try await Self.deliver(model, Self.paperPhoto("GCN TRANG 2"))
        #expect(model.step == .gt(batchID: batch.id, caseID: id))
        #expect(model.reopensPhoto)
        #expect(model.claimPhotoReopen())

        // Tấm 3: mặt trước thẻ; thẻ mới một mặt thì chụp tiếp mặt sau.
        model.noteScanRequested(first: .gcn)
        try await Self.deliver(model, LandFormBed.cardPhoto("MAT TRUOC"))
        #expect(model.step == .gt(batchID: batch.id, caseID: id))
        #expect(model.reopensPhoto)
        #expect(model.claimPhotoReopen())

        // Tấm 4: mặt sau; hồ sơ đủ, hết bước, không tự mở lại camera.
        model.noteScanRequested(first: .gcn)
        try await Self.deliver(model, LandFormBed.cardPhoto("MAT SAU"))
        #expect(model.step == .idle)
        #expect(!model.reopensPhoto)
        #expect(!model.claimPhotoReopen())

        let saved = try await Self.cases(model, batch.id)
        #expect(saved.count == 1, "bốn tấm vào cùng một hồ sơ")
        let record = try #require(saved.first { $0.id == id })
        #expect(record.gcnPages.count == 2)
        #expect(record.gtPages.count == 2)
        #expect(model.failedScans.isEmpty)
        #expect(model.alert == nil)
    }

    @Test func aDocumentScanPDFKeepsTheOldFlow() async throws {
        let model = try await LandFormBed.prepare()
        let restoreChoice = Self.keepCaptureChoice()
        defer { restoreChoice() }
        let batch = try await Self.scanBatch(model, name: "quet-tai-lieu")
        defer { model.cancelStep() }

        // Quét tài liệu trả PDF hai trang: GCN đủ trong một lượt, sang GT như trước, không tự mở lại camera.
        model.noteScanRequested(first: .gcn)
        try await Self.deliver(model, try Self.scanPDF(pages: 2), as: .pdf)
        let made = try await Self.cases(model, batch.id)
        try #require(made.count == 1)
        #expect(made[0].gcnPages.count == 2)
        #expect(model.step == .gt(batchID: batch.id, caseID: made[0].id))
        #expect(!model.reopensPhoto)
        #expect(!model.claimPhotoReopen())

        // PDF một trang cũng giữ luồng cũ: GT vào hồ sơ là xong, không chờ mặt sau.
        model.noteScanRequested(first: .gcn)
        try await Self.deliver(model, try Self.scanPDF(pages: 1), as: .pdf)
        #expect(model.step == .idle)
        #expect(!model.reopensPhoto)
        #expect(try await Self.cases(model, batch.id).first?.gtPages.count == 1)
    }

    @Test func theReopenBelongsToTheStepItWasGivenFor() async throws {
        let model = try await LandFormBed.prepare()
        let restoreChoice = Self.keepCaptureChoice()
        defer { restoreChoice() }
        let batch = try await Self.scanBatch(model, name: "mo-lai-camera")
        defer { model.cancelStep() }

        // Hủy bước: không còn lượt tự mở lại camera.
        model.noteScanRequested(first: .gcn)
        try await Self.deliver(model, Self.paperPhoto("GCN A"))
        let first = try #require(try await Self.cases(model, batch.id).first)
        #expect(model.step == .gcn(batchID: batch.id, caseID: first.id))
        #expect(model.reopensPhoto)
        model.cancelStep()
        #expect(!model.reopensPhoto)
        #expect(!model.claimPhotoReopen())

        // Người dùng tự chọn bước khác (Quét GT của hồ sơ trước): lượt mở lại của tấm vừa chụp không theo sang.
        model.noteScanRequested(first: .gcn)
        try await Self.deliver(model, Self.paperPhoto("GCN B"))
        let second = try #require(try await Self.cases(model, batch.id).first { $0.id != first.id })
        #expect(model.step == .gcn(batchID: batch.id, caseID: second.id))
        #expect(model.reopensPhoto)
        model.step = .gt(batchID: batch.id, caseID: first.id)
        #expect(!model.reopensPhoto)
        #expect(!model.claimPhotoReopen())
    }

    // MARK: Lô đơn

    @Test func aMultiParcelFormTakesBothCardSidesThenTheSlip() async throws {
        let model = try await LandFormBed.prepare()
        let restoreChoice = Self.keepCaptureChoice()
        defer { restoreChoice() }
        // Bộ đọc thẻ không thấy gì: đơn giữ trống, mẫu đơn là mẫu đã nhớ. Bộ đọc phiếu giả đếm số lần gọi.
        LandFormLink.readCardInfo = { _ in nil }
        let reads = LockedCount()
        LandFormLink.makeSlipModel = {
            LandFormSlipModel(reader: { _, _, _, _ in
                reads.add()
                return ParcelSlipReading(rows: [ParcelSlipRow(sheet: "7", number: "12", area: "300,5")])
            })
        }
        defer {
            LandFormLink.readCardInfo = { CitizenCard.read(data: $0) }
            LandFormLink.makeSlipModel = { LandFormSlipModel() }
        }
        // Mẫu dùng lần trước là Nông nghiệp nhiều thửa: đơn sinh ra từ lượt chụp thẻ là đơn nhiều thửa.
        LandFormMemory.shared.upsert(LandFormBed.locality)
        LandFormMemory.shared.template = .farmMulti
        let batch = try await LandFormBed.formBatch(model, name: "chup-anh-don-nhieu-thua")
        model.cancelStep()
        defer { model.cancelStep() }
        let link = LandFormLink.shared
        link.slipRequest = nil

        // Mặt trước (nút Quét GT trước): đơn mới, chụp tiếp mặt sau của chính đơn đó.
        model.noteScanRequested(first: .gt)
        try await Self.deliver(model, LandFormBed.cardPhoto("MAT TRUOC"))
        let made = try await Self.cases(model, batch.id)
        try #require(made.count == 1)
        let id = made[0].id
        defer { LandFormEditLock.shared.finish(id) }
        #expect(made[0].gtPages.count == 1)
        #expect(LandFormEditLock.shared.isEditing(id), "đơn sinh ra từ lượt chụp là đơn đang làm")
        #expect(model.step == .gt(batchID: batch.id, caseID: id))
        #expect(model.reopensPhoto)
        #expect(model.claimPhotoReopen())

        // Mặt sau: đủ hai mặt thẻ, chưa có thửa nào, nên tấm kế tiếp là phiếu kê thửa của đơn này. Khung quét xong việc,
        // sheet Đọc phiếu của đơn mở ra và tự mở camera iPhone; khung quét không mở camera lần nữa.
        model.noteScanRequested(first: .gt)
        try await Self.deliver(model, LandFormBed.cardPhoto("MAT SAU"))
        #expect(try await Self.cases(model, batch.id).first?.gtPages.count == 2)
        #expect(model.step == .idle, "phiếu không phải một bước của khung quét")
        #expect(!model.reopensPhoto, "khung quét không tự mở camera: sheet mở")
        #expect(!model.claimPhotoReopen())
        #expect(model.notice?.hasPrefix("Đã lưu hai mặt thẻ.") == true)
        let request = try #require(link.slipRequest, "yêu cầu mở sheet Đọc phiếu")
        #expect(request.caseID == id)
        #expect(request.model.opensCamera, "sheet hiện lên là mở camera iPhone")
        #expect(request.model.image == nil)
        #expect(link.slipSheet(for: id) === request.model, "sheet là chỗ nhận phiếu của đơn ngay từ lúc yêu cầu")
        #expect(model.showsFormInfo, "cột hẹp: sang tab Thông tin, nơi mở sheet")
        // Gọi lại khi sheet của đơn đã có: không mở sheet thứ hai.
        link.slipRequest = nil
        link.askForSlip(LandFormLink.Target(batchID: batch.id, caseID: id))
        #expect(link.slipRequest == nil)

        // Sheet hiện lên, nút iPhone nhận lượt tự mở camera đúng một lần.
        link.openSlip(request.model, caseID: id)
        #expect(request.model.claimCamera())
        #expect(!request.model.claimCamera())
        request.model.cameraPresented(true)
        #expect(request.model.waitsForPhone)

        // Phiếu về qua nút iPhone của sheet: vào sheet, không thành trang của hồ sơ nào.
        let board = NSPasteboard(name: NSPasteboard.Name("smartdoc-photo-\(UUID().uuidString)"))
        defer { board.releaseGlobally() }
        board.clearContents()
        #expect(board.setData(LandFormBed.slipPhoto(), forType: Self.jpeg))
        #expect(request.model.take(board))
        #expect(request.model.image != nil, "ảnh phiếu đã nạp vào sheet")
        #expect(!request.model.waitsForPhone)
        #expect(LandFormAISettings.slipByIPhone, "lần sau mở sheet là mở camera iPhone")
        let after = try await Self.cases(model, batch.id)
        #expect(after.count == 1, "phiếu không mở đơn mới")
        #expect(after.first?.gtPages.count == 2, "phiếu không thành trang GT")
        #expect(after.first?.gcnPages.isEmpty == true, "phiếu không thành tờ đơn")
        // Kho khóa giả còn trống: sheet chờ nhập khóa, không gọi AI.
        #expect(!request.model.isReading)
        #expect(reads.value == 0)
        #expect(model.alert == nil)

        link.closeSlip(request.model)
    }

    // MARK: Số thửa của dòng đơn

    @Test func parcelCountCountsOnlyFilledParcels() {
        // Mẫu nhiều thửa: chỉ dòng có chữ của bảng thửa; ô thửa riêng của mẫu một thửa không tính.
        var multi = LandForm(template: .farmMulti)
        #expect(FormRowCounts.parcelCount(multi) == 0)
        multi.parcels = [
            LandParcel(number: "12", sheet: "7", area: "300,5"), LandParcel(), LandParcel(number: "  ", area: " "),
            LandParcel(number: "15", sheet: "7"),
        ]
        #expect(FormRowCounts.parcelCount(multi) == 2)
        multi.parcel = LandParcel(number: "99", sheet: "1")
        #expect(FormRowCounts.parcelCount(multi) == 2)

        // Mẫu một thửa: một khi ô thửa có chữ, không khi còn trống; bảng thửa không tính.
        var single = LandForm(template: .farmSingle)
        #expect(FormRowCounts.parcelCount(single) == 0)
        single.parcels = [LandParcel(number: "1"), LandParcel(number: "2")]
        #expect(FormRowCounts.parcelCount(single) == 0)
        single.parcel = LandParcel(number: "123", sheet: "45")
        #expect(FormRowCounts.parcelCount(single) == 1)
        single.parcel = LandParcel(number: " ")
        #expect(FormRowCounts.parcelCount(single) == 0)
        // Đơn đất ở mới mở: mã ONT và địa chỉ thửa điền sẵn, chưa gõ số thửa, số tờ hay diện tích thì chưa là một thửa.
        var fresh = LandForm(template: .residential)
        fresh.parcel = LandParcel(address: "Thôn Mẫu", landUse: "ONT")
        #expect(FormRowCounts.parcelCount(fresh) == 0)
    }
}
