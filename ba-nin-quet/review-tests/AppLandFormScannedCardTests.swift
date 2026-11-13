import AppKit
import CoreGraphics
import Foundation
import Testing
@testable import ReviewedAppModel
@testable import SmartDocCore

/// Căn cước quét bằng iPhone (Scan Documents qua Continuity, trả trang PDF) hay chọn từ file cho hồ sơ đơn: thành ảnh thẻ đã
/// cắt và tự điền họ tên, số CCCD, như ảnh gửi qua mã QR. Lô quét GCN thường giữ nguyên trang PDF. Ảnh và tên đều hư cấu.
@MainActor
@Suite(.serialized) struct AppLandFormScannedCardTests {
    /// Trang PDF như Scan Documents trả khi không nhận ra tấm thẻ: cả khung máy, thẻ nằm giữa nền tối.
    private static func scanPDF(_ caption: String) throws -> Data {
        let photo = LandFormBed.cardPhoto(caption)
        let image = try #require(ImageTools.decode(photo, maxEdge: 4096))
        let output = NSMutableData()
        var box = CGRect(x: 0, y: 0, width: CGFloat(image.width) / 2, height: CGFloat(image.height) / 2)
        let context = try #require(CGContext(consumer: CGDataConsumer(data: output as CFMutableData)!, mediaBox: &box, nil))
        context.beginPDFPage(nil)
        context.draw(image, in: box)
        context.endPDFPage()
        context.closePDF()
        return output as Data
    }

    /// Bộ đọc thẻ giả: đếm số ảnh được đưa vào, trả một thẻ hư cấu.
    private final class Reader: @unchecked Sendable {
        private let lock = NSLock()
        private var counts: [Int] = []
        var calls: [Int] { lock.withLock { counts } }

        func install() {
            LandFormLink.readCardInfo = { [self] images in
                lock.withLock { counts.append(images.count) }
                return CitizenCardInfo(number: "001099000003", fullName: "Lê Thị Mẫu", source: .qr)
            }
        }
    }

    private static func restoreReader() { LandFormLink.readCardInfo = { CitizenCard.read(data: $0) } }

    /// Trang thẻ đã cắt: ảnh JPEG cỡ tấm thẻ (1012 × 638 trong khung 1600 × 1200), giữ ảnh toàn khung để Cắt lại.
    private static func expectCutCard(_ page: PageRecord) {
        #expect(page.file.hasSuffix(".jpg"), "trang thẻ là ảnh đã cắt, không còn là trang PDF cả khung")
        #expect(page.originalFile != nil)
        #expect(abs(page.width - 1012) <= 24 && abs(page.height - 638) <= 24, "\(page.width)×\(page.height)")
    }

    @Test func aCardScannedOnTheIPhoneIsCutAndFillsTheNameLikeTheQRPath() async throws {
        let model = try await LandFormBed.prepare()
        let batch = try await LandFormBed.formBatch(model, name: "quet-iphone")
        let reader = Reader()
        reader.install()
        defer { Self.restoreReader() }
        model.cancelStep()
        // Nút "Quét GT trước" của lô đơn rồi Lưu trên iPhone: Continuity dán trang PDF lên pasteboard.
        model.noteScanRequested(first: .gt)
        let board = NSPasteboard(name: NSPasteboard.Name("smartdoc-test-\(UUID().uuidString)"))
        defer { board.releaseGlobally() }
        board.clearContents()
        board.setData(try Self.scanPDF("MAT TRUOC"), forType: .pdf)
        #expect(model.receive(pasteboard: board))
        await model.finishReceiving()

        let saved = try await model.store.batch(batch.id)
        try #require(saved.cases.count == 1)
        let record = saved.cases[0]
        try #require(record.gtPages.count == 1)
        Self.expectCutCard(record.gtPages[0])
        try await LandFormBed.wait("điền họ tên từ thẻ quét") {
            (try? await LandFormBed.stored(model, batch.id, record.id))?.form?.form.fullName == "Lê Thị Mẫu"
        }
        let form = try #require(try await LandFormBed.stored(model, batch.id, record.id).form?.form)
        #expect(form.idNumber == "001099000003")
        // Bộ đọc nhận cả ảnh toàn khung lẫn trang đã cắt: mã QR dày cần nhiều điểm ảnh.
        #expect(reader.calls.first == 2, "\(reader.calls)")
        try await LandFormBed.wait("hết vòng xoay đọc thẻ") { !LandFormLink.shared.isReceiving(record.id) }
    }

    @Test func aCardPickedFromAFileFillsTheNameButKeepsWhatWasTyped() async throws {
        let model = try await LandFormBed.prepare()
        let batch = try await LandFormBed.formBatch(model, name: "file-the")
        let reader = Reader()
        reader.install()
        defer { Self.restoreReader() }
        let folder = FileManager.default.temporaryDirectory.appendingPathComponent("scanned-card-\(UUID().uuidString)")
        try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
        defer { try? FileManager.default.removeItem(at: folder) }
        let file = folder.appendingPathComponent("the.pdf")
        try Self.scanPDF("MAT TRUOC").write(to: file)

        // Đơn trống: họ tên và số được điền.
        let blank = try await LandFormBed.addCase(model, batch: batch.id)
        model.addDocumentFiles([file], batchID: batch.id, caseID: blank, kind: .gt)
        await model.finishReceiving()
        Self.expectCutCard(try #require(try await LandFormBed.stored(model, batch.id, blank).gtPages.first))
        try await LandFormBed.wait("điền họ tên từ file thẻ") {
            (try? await LandFormBed.stored(model, batch.id, blank))?.form?.form.fullName == "Lê Thị Mẫu"
        }

        // Đơn đã gõ tên: thẻ đọc được không ghi đè chữ người dùng.
        let typed = try await LandFormBed.addCase(model, batch: batch.id, form: LandFormBed.filledForm())
        let calls = reader.calls.count
        model.addDocumentFiles([file], batchID: batch.id, caseID: typed, kind: .gt)
        await model.finishReceiving()
        try await LandFormBed.wait("đọc thẻ của đơn đã gõ") { reader.calls.count > calls }
        try await LandFormBed.wait("hết vòng xoay đọc thẻ") { !LandFormLink.shared.isReceiving(typed) }
        let form = try #require(try await LandFormBed.stored(model, batch.id, typed).form?.form)
        #expect(form.fullName == "Nguyễn Văn Mẫu")
        #expect(form.idNumber == "001099000001")
    }

    @Test func aScanLotKeepsItsGTScanAsItCame() async throws {
        let model = try await LandFormBed.prepare()
        let batch = try await model.store.createBatch(name: "lo-quet-\(UUID().uuidString.prefix(4))")
        await model.reload()
        model.selection = .batch(batch.id)
        let reader = Reader()
        reader.install()
        defer { Self.restoreReader() }
        model.cancelStep()
        model.noteScanRequested(first: .gt)
        let board = NSPasteboard(name: NSPasteboard.Name("smartdoc-test-\(UUID().uuidString)"))
        defer { board.releaseGlobally() }
        board.clearContents()
        board.setData(try Self.scanPDF("MAT TRUOC"), forType: .pdf)
        #expect(model.receive(pasteboard: board))
        await model.finishReceiving()
        let saved = try await model.store.batch(batch.id)
        let page = try #require(saved.cases.first?.gtPages.first)
        #expect(page.file.hasSuffix(".pdf"), "GT của lô quét giữ đúng bản quét của iPhone")
        #expect(page.originalFile == nil)
        try await Task.sleep(for: .milliseconds(300))
        #expect(reader.calls.isEmpty, "lô quét không có đơn để điền")
        model.cancelStep()
    }
}
