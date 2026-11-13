import AppKit
import Foundation
import ImageIO
import SwiftUI
import Testing
import UniformTypeIdentifiers
@testable import ReviewedAppModel
@testable import SmartDocCore

/// Chụp phiếu kê thửa bằng iPhone ngay trong sheet "Đọc phiếu bằng AI": nút iPhone (Continuity Camera, dùng lại
/// `ContinuityScanButton`) và mục "Phiếu kê thửa" trên trang điện thoại của mã QR (`LandFormLink`). Đường nào cũng vào
/// `LandFormSlipModel.load(image:)`. Không mở cổng mạng, không gọi AI, không đụng bộ nhớ tạm chung của máy.
@MainActor
@Suite(.serialized)
struct AppLandFormSlipPhoneTests {
    private func reader() -> LandFormSlipModel.Reader {
        { _, _, _, _ in ParcelSlipReading(rows: [ParcelSlipRow(sheet: "7", number: "12", area: "300,5")]) }
    }

    /// Bộ nhớ tạm riêng của ca, xóa khi xong: không đè thứ người dùng đang chép.
    private func pasteboard(_ fill: (NSPasteboard) -> Void) -> NSPasteboard {
        let board = NSPasteboard(name: NSPasteboard.Name("smartdoc-slip-\(UUID().uuidString)"))
        board.clearContents()
        fill(board)
        return board
    }

    private func picture(_ data: Data) throws -> CGImage {
        let source = try #require(CGImageSourceCreateWithData(data as CFData, nil))
        return try #require(CGImageSourceCreateImageAtIndex(source, 0, nil))
    }

    /// PDF như bản "Quét tài liệu" của iPhone: mỗi trang là một ảnh. Trang đầu dọc (phiếu), trang sau ngang.
    private func scannedPDF() throws -> Data {
        let output = NSMutableData()
        let consumer = try #require(CGDataConsumer(data: output as CFMutableData))
        let context = try #require(CGContext(consumer: consumer, mediaBox: nil, nil))
        let slip = try picture(LandFormBed.slipPhoto())
        var first = CGRect(x: 0, y: 0, width: 500, height: 650)
        context.beginPage(mediaBox: &first)
        context.draw(slip, in: first)
        context.endPage()
        var second = CGRect(x: 0, y: 0, width: 800, height: 600)
        context.beginPage(mediaBox: &second)
        context.draw(try picture(LandFormBed.cardPhoto("TRANG HAI")), in: second)
        context.endPage()
        context.closePDF()
        return output as Data
    }

    private func isJPEG(_ data: Data?) -> Bool { data?.prefix(3) == Data([0xFF, 0xD8, 0xFF]) }

    // MARK: Continuity Camera và PDF

    @Test func iPhoneScanOrPhotoBecomesThePicture() throws {
        LandFormBed.freshSettings()
        let model = LandFormSlipModel(reader: reader())
        let pdf = try scannedPDF()

        // Quét tài liệu: iPhone gửi PDF. Trang đầu dựng thành JPEG, đúng chiều dọc của phiếu.
        let scan = pasteboard { $0.setData(pdf, forType: .pdf) }
        defer { scan.releaseGlobally() }
        #expect(model.take(scan))
        #expect(isJPEG(model.image), "AI chỉ nhận ảnh: PDF thành JPEG")
        let shown = try #require(model.picture)
        #expect(shown.size.height > shown.size.width, "trang đầu (phiếu dọc), không phải trang ngang thứ hai")
        let rendered = try picture(try #require(model.image))
        #expect(max(rendered.width, rendered.height) == Int(LandFormSlipModel.pdfEdge))
        #expect(model.imageSerial == 1)
        #expect(model.phase == .idle)

        // Chụp ảnh: iPhone gửi JPEG; giữ nguyên dữ liệu.
        let photo = LandFormBed.slipPhoto()
        let shot = pasteboard { $0.setData(photo, forType: NSPasteboard.PasteboardType(UTType.jpeg.identifier)) }
        defer { shot.releaseGlobally() }
        #expect(model.take(shot))
        #expect(model.image == photo)
        #expect(model.imageSerial == 2)

        // iPhone không gửi gì dùng được: báo, ảnh đang có giữ nguyên.
        let empty = pasteboard { $0.setString("không phải ảnh", forType: .string) }
        defer { empty.releaseGlobally() }
        #expect(!model.take(empty))
        #expect(model.phase == .failed("Chưa nhận được ảnh từ iPhone. Chụp lại."))
        #expect(model.image == photo)
    }

    /// Những ảnh bộ đọc giả đã nhận.
    final class Sent: @unchecked Sendable {
        private let lock = NSLock()
        private var list: [Data] = []
        func add(_ data: Data) { lock.withLock { list.append(data) } }
        var all: [Data] { lock.withLock { list } }
    }

    @Test func pdfFromAnyPathIsSentAsAnImage() async throws {
        LandFormBed.freshSettings()
        let box = Sent()
        let model = LandFormSlipModel(reader: { image, _, _, _ in
            box.add(image)
            return ParcelSlipReading(rows: [ParcelSlipRow(sheet: "7", number: "12", area: "300,5")])
        })
        let pdf = try scannedPDF()
        // Kéo thả hay chọn file PDF.
        let folder = FileManager.default.temporaryDirectory.appendingPathComponent("slip-\(UUID().uuidString)")
        try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
        defer { try? FileManager.default.removeItem(at: folder) }
        let file = folder.appendingPathComponent("phieu.pdf")
        try pdf.write(to: file)
        #expect(model.load(file: file))
        #expect(isJPEG(model.image))
        // Chép file PDF ở Finder rồi dán.
        model.load(image: LandFormBed.cardPhoto("KHAC"))
        let copied = pasteboard { $0.writeObjects([file as NSURL]) }
        defer { copied.releaseGlobally() }
        #expect(model.paste(from: copied))
        #expect(isJPEG(model.image))
        // Bấm Đọc: thứ gửi đi là JPEG, không phải PDF.
        try LandFormAIKeys.save("khoa-gia", for: model.provider)
        model.read()
        try await LandFormBed.wait("đọc xong") { !model.isReading }
        let sent = box.all
        #expect(sent.count == 1)
        #expect(isJPEG(sent.first))
        #expect(sent.first == model.image)
        // PDF hỏng không làm mất ảnh đang có.
        let before = model.image
        #expect(!model.load(image: Data("%PDF-1.7 hỏng".utf8)))
        #expect(model.image == before)
    }

    // MARK: Điện thoại qua mã QR

    @Test func phoneSlipGoesIntoTheOpenSheetOfThatFormOnly() async throws {
        let app = try await LandFormBed.prepare()
        let batch = try await LandFormBed.formBatch(app, name: "phieu-dien-thoai")
        let first = try await LandFormBed.addCase(app, batch: batch.id, form: LandFormBed.tableForm(count: 2))
        let second = try await LandFormBed.addCase(app, batch: batch.id, form: LandFormBed.tableForm(count: 1))
        _ = try LandFormBed.open(app, batch: batch.id, id: first)
        let link = LandFormLink.shared
        let target = LandFormLink.Target(batchID: batch.id, caseID: first)
        let other = LandFormLink.Target(batchID: batch.id, caseID: second)
        let photo = LandFormBed.slipPhoto()

        // Đơn đã xong (khóa), chưa mở sheet: trang điện thoại không có thẻ phiếu, ảnh gửi tới bị từ chối có lời.
        #expect(!link.state(for: target).slip)
        var reply = await link.receive(.slip, photo, for: target)
        #expect(!reply.ok)
        #expect(reply.message == LandFormLink.noSlip)

        let sheet = LandFormSlipModel(reader: reader())
        link.openSlip(sheet, caseID: first)
        defer { link.closeSlip(sheet) }
        #expect(link.state(for: target).slip)
        #expect(link.state(for: target).items[FormLinkItem.slip.rawValue] == nil)
        #expect(!link.state(for: other).slip, "sheet của đơn này không nhận ảnh cho đơn khác")

        // Qua đúng đường hub gọi (đơn đang chọn trên Mac): ảnh vào thẳng sheet, nguyên dữ liệu.
        // Ca này chưa có khóa API: ảnh nằm chờ trong sheet, điện thoại được dặn nhập khóa trên Mac.
        reply = await link.backend.receive(.slip, photo)
        #expect(reply.ok)
        #expect(reply.message == LandFormLink.slipNeedsKey)
        #expect(sheet.image == photo)
        #expect(sheet.picture != nil)
        #expect(reply.state?.items[FormLinkItem.slip.rawValue] == .init(cropped: true))
        #expect(reply.state?.slip == true)
        #expect(reply.state?.form == first.uuidString)

        // Đơn khác, hay thứ không phải ảnh: không đụng ảnh trong sheet.
        reply = await link.receive(.slip, LandFormBed.cardPhoto("DON KHAC"), for: other)
        #expect(!reply.ok && reply.message == LandFormLink.noSlip)
        reply = await link.receive(.slip, Data("không phải ảnh".utf8), for: target)
        #expect(!reply.ok)
        #expect(sheet.image == photo)
        // Điện thoại không bỏ được ảnh phiếu: ảnh và kết quả nằm trên Mac.
        reply = await link.remove(.slip, for: target)
        #expect(!reply.ok)
        #expect(sheet.image == photo)

        // Trên Mac chọn ảnh khác: điện thoại thôi báo "Đã gửi", thẻ phiếu vẫn còn.
        sheet.load(image: LandFormBed.cardPhoto("ANH TREN MAC"))
        #expect(link.state(for: target).items[FormLinkItem.slip.rawValue] == nil)
        #expect(link.state(for: target).slip)

        // Hai mặt thẻ và chữ ký không đổi đường: vẫn vào hồ sơ như trước.
        let signed = await link.receive(.signature, LandFormBed.signature(), for: target)
        #expect(signed.ok)
        let stored = try await LandFormBed.stored(app, batch.id, first)
        #expect(stored.form?.signature != nil)

        // Sheet khác đóng không gỡ sheet đang mở; sheet này đóng thì hết chỗ nhận.
        link.closeSlip(LandFormSlipModel(reader: reader()))
        #expect(link.slipSheet(for: first) === sheet)
        link.closeSlip(sheet)
        #expect(!link.state(for: target).slip)
        reply = await link.receive(.slip, photo, for: target)
        #expect(!reply.ok && reply.message == LandFormLink.noSlip)
    }

    // MARK: Giao diện

    /// Nút AppKit trong cây view (nút iPhone là `ContinuityButton`).
    private func views<T: NSView>(_ type: T.Type, in view: NSView) -> [T] {
        view.subviews.compactMap { $0 as? T } + view.subviews.flatMap { views(type, in: $0) }
    }

    /// Nhãn trợ năng của các phần tử SwiftUI và AppKit trong cửa sổ, kèm tooltip (`accessibilityHelp`).
    private func helps(_ window: NSWindow) throws -> [String: String] {
        var out: [String: String] = [:]
        func walk(_ node: AnyObject, _ depth: Int) {
            guard depth < 40 else { return }
            if let label = node.accessibilityLabel?() as String?, !label.isEmpty, out[label] == nil {
                out[label] = (node.accessibilityHelp?() as String?) ?? ""
            }
            for child in (node.accessibilityChildren?() as [Any]?) ?? [] { walk(child as AnyObject, depth + 1) }
        }
        walk(try #require(window.contentView), 0)
        return out
    }

    @Test func anEmptySheetIsTheCaptureStepAndTheSourcesMoveUnderThePicture() async throws {
        let app = try await LandFormBed.prepare()
        // Cây trợ năng của SwiftUI chỉ dựng khi có trợ năng đang dùng.
        NSApplication.shared.accessibilitySetValue(true, forAttribute: NSAccessibility.Attribute(rawValue: "AXEnhancedUserInterface"))
        let batch = try await LandFormBed.formBatch(app, name: "phieu-giao-dien")
        let id = try await LandFormBed.addCase(app, batch: batch.id, form: LandFormBed.tableForm(count: 2))
        let draft = try LandFormBed.open(app, batch: batch.id, id: id)
        let model = LandFormSlipModel(reader: reader())
        let window = try await LandFormBed.host(LandFormSlipSheet(draft: draft, model: model), size: NSSize(width: 900, height: 600))
        defer { window.orderOut(nil) }
        let content = try #require(window.contentView)

        // Mở sheet là nhận ảnh phiếu từ điện thoại cho đúng đơn này.
        #expect(LandFormLink.shared.slipSheet(for: id) === model)
        #expect(LandFormLink.shared.state(for: .init(batchID: batch.id, caseID: id)).slip)

        // Chưa có ảnh: nút Chụp ảnh có chữ như ở khung Hồ sơ mới, ba cách khác chỉ biểu tượng, mỗi nút một tooltip.
        let found = try helps(window)
        for label in ["Chụp ảnh", "Chọn ảnh", "Dán ảnh", "Chụp bằng điện thoại qua mã QR"] {
            let help = try #require(found[label], "thiếu nút \(label); có: \(found.keys.sorted())")
            #expect(!help.isEmpty, "\(label) thiếu tooltip")
        }
        #expect(found["Chụp ảnh"]?.contains("Take Photo") == true)
        #expect(found["Chụp bằng điện thoại qua mã QR"]?.contains("mã QR") == true)
        #expect(found["Chụp lại"] == nil)
        let buttons = views(ContinuityButton.self, in: content)
        #expect(buttons.count == 1)
        let iPhone = try #require(buttons.first)
        #expect(iPhone.title == "Chụp ảnh")
        #expect(iPhone.imagePosition == .imageLeading, "nút có chữ cạnh biểu tượng")
        #expect(iPhone.controlSize == .large, "nút chính của chỗ chụp, cỡ lớn")
        #expect(iPhone.isEnabled)
        #expect(iPhone.keyEquivalent.isEmpty, "Enter không mở camera")
        #expect(iPhone.image != nil)
        let middle = iPhone.convert(iPhone.bounds, to: nil)
        #expect(abs(middle.midX - window.contentLayoutRect.midX) < 2, "nút Chụp ảnh ở giữa sheet")

        // AppKit hỏi nút có nhận ảnh không, rồi giao ảnh iPhone vừa quét (PDF) cho nút: ảnh vào sheet.
        #expect(iPhone.validRequestor(forSendType: nil, returnType: .pdf) as? ContinuityButton === iPhone)
        #expect(iPhone.validRequestor(forSendType: nil, returnType: NSPasteboard.PasteboardType(UTType.jpeg.identifier))
            as? ContinuityButton === iPhone)
        let scan = pasteboard { $0.setData(try! scannedPDF(), forType: .pdf) }
        defer { scan.releaseGlobally() }
        #expect(iPhone.readSelection(from: scan))
        #expect(isJPEG(model.image))
        try await LandFormBed.settle(window)

        // Đã có ảnh: Chụp lại và ba cách khác xuống chân sheet, cỡ thường, bên trái.
        let after = try helps(window)
        for label in ["Chụp lại", "Chọn ảnh", "Dán ảnh", "Chụp bằng điện thoại qua mã QR"] {
            #expect(after[label] != nil, "chân sheet thiếu \(label)")
        }
        #expect(after["Chụp ảnh"] == nil)
        let again = try #require(views(ContinuityButton.self, in: content).first)
        #expect(views(ContinuityButton.self, in: content).count == 1)
        #expect(again.title == "Chụp lại")
        #expect(again.controlSize == .regular)
        let bottom = again.convert(again.bounds, to: nil)
        #expect(bottom.minY < 60, "nút Chụp lại ở chân sheet")
        #expect(bottom.minX < 60, "bên trái, ngay dưới ảnh")

        // Đang đọc thì không đổi ảnh được.
        try LandFormAIKeys.save("khoa-gia", for: model.provider)
        let slow = LandFormSlipModel(reader: { _, _, _, _ in
            try await Task.sleep(for: .seconds(3))
            return ParcelSlipReading(rows: [])
        })
        let busy = try await LandFormBed.host(LandFormSlipSheet(draft: draft, model: slow), size: NSSize(width: 900, height: 600))
        defer { busy.orderOut(nil) }
        slow.load(image: LandFormBed.slipPhoto())
        slow.read()
        try await LandFormBed.settle(busy)
        let busyContent = try #require(busy.contentView)
        let locked = try #require(views(ContinuityButton.self, in: busyContent).first)
        #expect(!locked.isEnabled)
        slow.cancel()
        // Sheet mở sau thay sheet trước làm chỗ nhận.
        #expect(LandFormLink.shared.slipSheet(for: id) === slow)
        LandFormLink.shared.closeSlip(slow)
    }

    /// Sheet mở ra để chụp phiếu: nút Chụp ảnh nhận lượt tự mở camera một lần (tiến trình test không gắn menu Continuity nên
    /// không có menu nào bật lên). Sheet đã có ảnh thì không còn lượt nào.
    @Test func theCaptureButtonClaimsTheAutomaticCameraOnce() async throws {
        let app = try await LandFormBed.prepare()
        let batch = try await LandFormBed.formBatch(app, name: "phieu-tu-mo-camera")
        let id = try await LandFormBed.addCase(app, batch: batch.id, form: LandFormBed.tableForm(count: 1))
        let draft = try LandFormBed.open(app, batch: batch.id, id: id)
        #expect(!ContinuityMenu.shared.isReady)
        let model = LandFormSlipModel(reader: reader())
        model.opensCamera = true
        let window = try await LandFormBed.host(LandFormSlipSheet(draft: draft, model: model), size: NSSize(width: 900, height: 600))
        defer { window.orderOut(nil) }
        try await LandFormBed.wait("nút nhận lượt mở camera") { !model.opensCamera }
        #expect(!model.waitsForPhone, "menu không bật lên nên không có gì để chờ")
        defer { LandFormLink.shared.closeSlip(model) }

        let loaded = LandFormSlipModel(reader: reader())
        loaded.opensCamera = true
        #expect(loaded.load(image: LandFormBed.slipPhoto()))
        #expect(!loaded.opensCamera, "đã có ảnh thì không mở camera")
        #expect(!loaded.claimCamera())
    }

    @Test func closingTheSheetStopsTakingPhoneSlips() async throws {
        let app = try await LandFormBed.prepare()
        let batch = try await LandFormBed.formBatch(app, name: "phieu-dong-sheet")
        let id = try await LandFormBed.addCase(app, batch: batch.id, form: LandFormBed.tableForm(count: 1))
        let draft = try LandFormBed.open(app, batch: batch.id, id: id)
        let model = LandFormSlipModel(reader: reader())
        let window = try await LandFormBed.host(LandFormSlipSheet(draft: draft, model: model), size: NSSize(width: 900, height: 600))
        defer { window.orderOut(nil) }
        #expect(LandFormLink.shared.slipSheet(for: id) === model)
        // Gỡ sheet khỏi cửa sổ như khi bấm Đóng: SwiftUI gọi onDisappear.
        window.contentView = NSView()
        try await LandFormBed.wait("sheet đóng") { LandFormLink.shared.slipSheet(for: id) == nil }
        let reply = await LandFormLink.shared.receive(.slip, LandFormBed.slipPhoto(), for: .init(batchID: batch.id, caseID: id))
        #expect(!reply.ok)
        #expect(model.image == nil)
    }

    // MARK: Ảnh chụp để tự xem

    static let folder = ProcessInfo.processInfo.environment["LANDFORM_SHOTS"]

    @Test(.enabled(if: folder != nil)) func snapshots() async throws {
        let app = try await LandFormBed.prepare()
        try FileManager.default.createDirectory(atPath: Self.folder!, withIntermediateDirectories: true)
        let batch = try await LandFormBed.formBatch(app, name: "phieu-chup-anh")
        let id = try await LandFormBed.addCase(app, batch: batch.id, form: LandFormBed.tableForm(count: 2))
        let draft = try LandFormBed.open(app, batch: batch.id, id: id)
        func shoot(_ model: LandFormSlipModel, _ name: String) async throws {
            let window = try await LandFormBed.host(LandFormSlipSheet(draft: draft, model: model), size: NSSize(width: 900, height: 600))
            defer { window.orderOut(nil) }
            try await Task.sleep(for: .seconds(0.6))
            try await LandFormBed.settle(window, ticks: 8)
            let url = URL(fileURLWithPath: Self.folder!).appendingPathComponent("\(name).png")
            try LandFormBed.snapshot(window, to: url)
            print("ĐÃ CHỤP \(url.path)")
        }
        let empty = LandFormSlipModel(reader: reader())
        empty.provider = .openAI
        try await shoot(empty, "phieu-iphone-chua-co-anh")
        LandFormAISettings.provider = .claude
        try LandFormAIKeys.save("khoa-gia-chi-de-chup-anh", for: .claude)
        let waiting = LandFormSlipModel(reader: reader())
        waiting.cameraPresented(true)
        try await shoot(waiting, "phieu-iphone-dang-cho")
        let scanned = LandFormSlipModel(reader: reader())
        let scan = pasteboard { $0.setData(try! scannedPDF(), forType: .pdf) }
        defer { scan.releaseGlobally() }
        scanned.take(scan)
        try await shoot(scanned, "phieu-iphone-da-quet")
        LandFormLink.shared.closeSlip(scanned)
    }
}
