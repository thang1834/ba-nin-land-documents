import AppKit
import Foundation
import SwiftUI
import Testing
@testable import ReviewedAppModel
@testable import SmartDocCore

/// Đọc phiếu kê ở nền (người dùng 13/11/2026: "trong lúc chatgpt đang đọc tờ kê tôi có thể chụp căn cước đơn mới"): đóng
/// sheet lúc AI còn đang đọc không hủy lượt đọc, kết quả chờ ở đơn; Chụp đơn mới giữ lượt đọc, lưu và khóa đơn, hẹn camera
/// iPhone cho người kế tiếp; quay lại đơn là sheet mở với kết quả; ảnh phiếu mới của đơn thay đúng lượt đang giữ.
@MainActor
@Suite(.serialized)
struct AppLandFormSlipBackgroundTests {
    /// Bộ đọc giả chậm như AI thật: đếm số lần gọi, trả `rows` dòng sau `delay`; bị hủy thì ném lỗi hủy.
    final class SlowReader: @unchecked Sendable {
        private let lock = NSLock()
        private var count = 0
        let delay: Duration
        let rows: Int

        init(delay: Duration = .milliseconds(2500), rows: Int = 4) {
            self.delay = delay
            self.rows = rows
        }

        var calls: Int { lock.withLock { count } }

        var reader: LandFormSlipModel.Reader {
            { [self] _, _, _, _ in
                lock.withLock { count += 1 }
                try await Task.sleep(for: delay)
                return ParcelSlipReading(rows: (0..<rows).map { ParcelSlipRow(sheet: "7", number: "\(10 + $0)", area: "30\($0),5") })
            }
        }
    }

    private let jobs = LandFormSlipJobs.shared

    /// Đơn nhiều thửa chưa có thửa, đang sửa, có khóa API giả.
    private func stage(_ name: String) async throws -> (AppModel, Batch, UUID, LandFormDraft) {
        let app = try await LandFormBed.prepare()
        try LandFormAIKeys.save("khoa-gia", for: LandFormAISettings.provider)
        let batch = try await LandFormBed.formBatch(app, name: name)
        let id = try await LandFormBed.addCase(app, batch: batch.id, form: LandFormBed.tableForm(count: 0))
        let draft = try LandFormBed.open(app, batch: batch.id, id: id)
        LandFormEditLock.shared.begin(id)
        return (app, batch, id, draft)
    }

    /// Bản sheet đã nạp ảnh phiếu, AI đang đọc.
    private func reading(_ slow: SlowReader) throws -> LandFormSlipModel {
        let model = LandFormSlipModel(reader: slow.reader)
        #expect(model.load(image: LandFormBed.slipPhoto()))
        #expect(model.isReading)
        return model
    }

    /// Phần tử trợ năng theo nhãn, kèm tooltip.
    private func element(_ label: String, in window: NSWindow) throws -> (node: AnyObject, help: String)? {
        var found: (AnyObject, String)?
        func walk(_ node: AnyObject, _ depth: Int) {
            guard found == nil, depth < 40 else { return }
            if node.accessibilityLabel?() as String? == label {
                found = (node, (node.accessibilityHelp?() as String?) ?? "")
                return
            }
            for child in (node.accessibilityChildren?() as [Any]?) ?? [] { walk(child as AnyObject, depth + 1) }
        }
        walk(try #require(window.contentView), 0)
        return found
    }

    private func enableAccessibility() {
        NSApplication.shared.accessibilitySetValue(true, forAttribute: NSAccessibility.Attribute(rawValue: "AXEnhancedUserInterface"))
    }

    @Test func closingTheSheetWhileReadingKeepsTheReadingAtTheForm() async throws {
        enableAccessibility()
        let (app, batch, id, draft) = try await stage("phieu-nen-dong")
        let slow = SlowReader()
        let model = try reading(slow)
        let window = try await LandFormBed.host(LandFormSlipSheet(draft: draft, model: model), size: NSSize(width: 900, height: 600))
        defer { window.orderOut(nil) }
        let close = try #require(try element("Đóng", in: window))
        #expect(close.help.contains("nền"), "tooltip của Đóng nói AI đọc tiếp ở nền")

        // Đóng sheet (Esc) giữa lúc AI đang đọc: SwiftUI gọi onDisappear.
        window.contentView = NSView()
        try await LandFormBed.wait("sheet đóng") { LandFormLink.shared.slipSheet(for: id) == nil }
        #expect(model.isReading, "lượt đọc không bị hủy")
        #expect(jobs.state(id) == .reading)
        #expect(!jobs.waitsToBeSeen(id))

        // Dòng đơn có dấu đang đọc ở chỗ số thửa.
        let record = try LandFormBed.record(app, batch.id, id)
        let row = try await LandFormBed.host(FormRowCounts(record: record, form: try #require(record.form)),
                                             size: NSSize(width: 200, height: 40))
        defer { row.orderOut(nil) }
        let spinner = try #require(try element("AI đang đọc phiếu kê", in: row), "dòng đơn thiếu dấu đang đọc")
        #expect(!spinner.help.isEmpty)

        try await LandFormBed.wait("đọc xong ở nền") { jobs.state(id) == .done(4) }
        #expect(jobs.waitsToBeSeen(id), "kết quả về khi sheet đã đóng: người dùng chưa xem")
        #expect(slow.calls == 1, "không gửi ảnh lần hai")
        try await LandFormBed.settle(row, ticks: 6)
        #expect(try element("Phiếu kê đã đọc xong", in: row) != nil, "dòng đơn đổi sang dấu đã đọc xong")

        // Mở lại là đúng lượt đó, kết quả còn nguyên; thôi giữ ở nền.
        #expect(jobs.take(id) === model)
        #expect(model.rows.count == 4)
        #expect(jobs.state(id) == nil)
        #expect(!jobs.waitsToBeSeen(id))
    }

    @Test func onlyUnfinishedOrUndeliveredSlipsAreKept() async throws {
        let (_, _, id, draft) = try await stage("phieu-nen-giu")
        // Chưa có ảnh: không có gì để giữ.
        #expect(!jobs.park(LandFormSlipModel(reader: SlowReader().reader), caseID: id))
        #expect(jobs.state(id) == nil)

        // Đọc xong mà đã đưa dòng vào đơn: không giữ.
        let fast = SlowReader(delay: .milliseconds(20))
        let delivered = try reading(fast)
        try await LandFormBed.wait("đọc xong") { !delivered.isReading }
        #expect(delivered.deliver(to: draft, replacing: false) == 4)
        #expect(!jobs.park(delivered, caseID: id))

        // Đọc xong, người dùng đã xem rồi đóng mà chưa đưa vào: giữ, nhưng quay lại đơn không tự mở.
        let seen = try reading(fast)
        try await LandFormBed.wait("đọc xong") { !seen.isReading }
        #expect(jobs.park(seen, caseID: id))
        #expect(jobs.state(id) == .done(4))
        #expect(!jobs.waitsToBeSeen(id))

        // Lượt khác của cùng đơn thay lượt cũ; bỏ (nút x) là hủy lượt đang đọc, kết quả về muộn không hiện.
        let slow = SlowReader(delay: .milliseconds(300))
        let other = try reading(slow)
        #expect(jobs.park(other, caseID: id))
        #expect(jobs.model(id) === other)
        jobs.drop(id)
        #expect(!other.isReading)
        #expect(jobs.state(id) == nil)
        try await Task.sleep(for: .milliseconds(450))
        #expect(other.rows.isEmpty)
        #expect(jobs.state(id) == nil)
    }

    @Test func nextFormLeavesTheReadingRunningSavesTheFormAndOpensTheCameraOnce() async throws {
        enableAccessibility()
        let (app, _, id, draft) = try await stage("phieu-nen-don-moi")
        let empty = LandFormSlipModel(reader: SlowReader().reader)
        let blank = try await LandFormBed.host(LandFormSlipSheet(draft: draft, model: empty), size: NSSize(width: 900, height: 600))
        #expect(try element("Chụp đơn mới", in: blank) == nil, "chưa có ảnh phiếu thì chưa sang người kế tiếp")
        blank.contentView = NSView()
        blank.orderOut(nil)

        LandFormAISettings.slipByIPhone = true
        let slow = SlowReader()
        let model = try reading(slow)
        let window = try await LandFormBed.host(LandFormSlipSheet(draft: draft, model: model), size: NSSize(width: 900, height: 600))
        defer { window.orderOut(nil) }
        let next = try #require(try element("Chụp đơn mới", in: window), "chân sheet thiếu nút Chụp đơn mới")
        #expect(next.help.contains("nền") && next.help.contains("căn cước"))
        #expect(!app.opensNewFormCamera)
        _ = next.node.accessibilityPerformPress?()
        // Cửa sổ thử không phải sheet thật nên `dismiss()` không gỡ gì: gỡ như khi sheet đóng.
        window.contentView = NSView()

        try await LandFormBed.wait("đơn lưu và khóa") { !LandFormEditLock.shared.isEditing(id) }
        #expect(jobs.state(id) == .reading)
        #expect(model.isReading, "AI đọc tiếp")
        #expect(app.opensNewFormCamera, "phiếu chụp bằng iPhone: camera mở cho người kế tiếp")
        #expect(app.claimNewFormCamera())
        #expect(!app.claimNewFormCamera(), "chỉ một lần")
        // Đơn đã xong với điện thoại: ảnh kế tiếp mở đơn mới.
        #expect(LandFormLink.shared.state(for: .init(batchID: draft.batchID, caseID: id)).form != id.uuidString)

        try await LandFormBed.wait("đọc xong ở nền") { jobs.state(id) == .done(4) }
        #expect(jobs.waitsToBeSeen(id), "rời sheet sang người kế tiếp: quay lại đơn là sheet tự mở")
        _ = jobs.take(id)

        // Phiếu không chụp bằng iPhone (điện thoại qua mã QR, file): không bật camera iPhone.
        LandFormEditLock.shared.begin(id)
        let phone = LandFormSlipModel(reader: SlowReader().reader)
        #expect(phone.load(other: LandFormBed.slipPhoto()))
        let second = try await LandFormBed.host(LandFormSlipSheet(draft: draft, model: phone), size: NSSize(width: 900, height: 600))
        defer { second.orderOut(nil) }
        _ = try #require(try element("Chụp đơn mới", in: second)).node.accessibilityPerformPress?()
        try await LandFormBed.wait("đơn lưu và khóa") { !LandFormEditLock.shared.isEditing(id) }
        #expect(!app.opensNewFormCamera)
        jobs.drop(id)
    }

    @Test func returningToTheFormOpensTheResultsAndUnlocksIt() async throws {
        enableAccessibility()
        let (app, batch, id, _) = try await stage("phieu-nen-quay-lai")
        let slow = SlowReader()
        let model = try reading(slow)
        #expect(jobs.park(model, caseID: id, unseen: true))
        LandFormEditLock.shared.finish(id)
        let record = try LandFormBed.record(app, batch.id, id)

        // Còn đang đọc: cột nhập có thanh trạng thái với nút Xem, không tự mở sheet.
        let editor = try await LandFormBed.host(LandFormEditorPanel(batchID: batch.id, record: record),
                                                size: NSSize(width: 560, height: 800))
        defer { editor.orderOut(nil) }
        let view = try #require(try element("Xem", in: editor), "thiếu thanh phiếu đang đọc")
        #expect(!view.help.isEmpty)
        #expect(try element("Hủy đọc phiếu", in: editor) != nil)
        #expect(jobs.state(id) == .reading)
        #expect(!LandFormEditLock.shared.isEditing(id))

        // Đọc xong lúc đang ở đơn: không tự mở (có thể đang gõ), nút đổi thành Xem và đưa vào đơn.
        try await LandFormBed.wait("đọc xong ở nền") { jobs.state(id) == .done(4) }
        try await LandFormBed.settle(editor, ticks: 8)
        #expect(jobs.model(id) === model)
        #expect(try element("Xem và đưa vào đơn", in: editor) != nil)
        #expect(try element("Bỏ kết quả", in: editor) != nil)
        editor.contentView = NSView()

        // Quay lại đơn (cột nhập hiện ra): sheet mở với đúng kết quả đó, đơn mở khóa để đưa dòng vào.
        let back = try await LandFormBed.host(LandFormEditorPanel(batchID: batch.id, record: record),
                                              size: NSSize(width: 560, height: 800))
        defer {
            back.attachedSheet.map { back.endSheet($0) }
            back.orderOut(nil)
        }
        try await LandFormBed.wait("sheet mở với kết quả") { jobs.state(id) == nil }
        #expect(LandFormEditLock.shared.isEditing(id))
        try await LandFormBed.wait("sheet nhận ảnh phiếu của đơn") { LandFormLink.shared.slipSheet(for: id) === model }
        #expect(model.rows.count == 4)
    }

    @Test func aNewPhonePhotoReplacesTheParkedReadingOfThatForm() async throws {
        let (_, batch, id, _) = try await stage("phieu-nen-dien-thoai")
        let link = LandFormLink.shared
        let target = LandFormLink.Target(batchID: batch.id, caseID: id)
        let slow = SlowReader()
        let model = try reading(slow)
        #expect(jobs.park(model, caseID: id))

        // Ảnh hỏng: lượt đang giữ không bị đụng.
        var reply = await link.receive(.slip, Data("không phải ảnh".utf8), for: target)
        #expect(!reply.ok)
        #expect(jobs.model(id) === model)
        #expect(model.isReading)

        // Ảnh phiếu mới cho đơn này: vào đúng lượt đó (thay ảnh, đọc lại), sheet mở với nó; không thành hai kết quả.
        reply = await link.receive(.slip, LandFormBed.cardPhoto("PHIEU MOI"), for: target)
        #expect(reply.ok)
        #expect(jobs.state(id) == nil)
        #expect(link.slipSheet(for: id) === model)
        #expect(link.slipRequest?.model === model)
        #expect(model.isReading)
        try await LandFormBed.wait("đọc xong") { !model.isReading }
        #expect(slow.calls == 2)
        link.slipRequest = nil
        link.closeSlip(model)

        // Lượt Chụp ảnh xong hai mặt thẻ mà đơn đã có phiếu đọc ở nền: mở lại lượt đó, không mở camera chụp phiếu mới.
        #expect(jobs.park(model, caseID: id))
        link.askForSlip(target)
        #expect(link.slipRequest?.model === model)
        #expect(!model.opensCamera)
        #expect(jobs.state(id) == nil)
        link.slipRequest = nil
        link.closeSlip(model)
    }
}
