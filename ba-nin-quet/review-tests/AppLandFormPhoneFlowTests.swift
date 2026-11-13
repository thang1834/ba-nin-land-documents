import AppKit
import Foundation
import Testing
@testable import ReviewedAppModel
@testable import SmartDocCore

/// Làm đơn bằng điện thoại ít bước nhất (12/11/2026, "tối ưu app ấn ít bước nhất có thể dạng automation"): đơn trên Mac đã
/// xong (khóa) hay chưa chọn đơn nào thì ảnh thẻ từ điện thoại tự mở đơn mới, không đè thẻ của người trước; In đơn là lưu và
/// khóa đơn; ảnh phiếu kê thửa gửi lên khi sheet chưa mở thì Mac tự mở sheet. Đi đúng đường cổng nhận gọi
/// (`LandFormLink.backend`), không mở cổng mạng, không gọi AI. Ảnh và tên đều hư cấu.
@MainActor
@Suite(.serialized) struct AppLandFormPhoneFlowTests {
    /// Bộ đọc thẻ giả: trả lần lượt các thẻ hư cấu theo chữ in trên ảnh giả.
    private static func installReader() {
        LandFormLink.readCardInfo = { images in
            images.isEmpty ? nil : CitizenCardInfo(number: "001099000009", fullName: "LÊ THỊ KẾ TIẾP", source: .qr)
        }
    }

    private static func restore() {
        LandFormLink.readCardInfo = { CitizenCard.read(data: $0) }
        LandFormLink.makeSlipModel = { LandFormSlipModel() }
    }

    private func cases(_ model: AppModel, _ batch: UUID) -> [CaseRecord] {
        model.batches.first { $0.id == batch }?.cases ?? []
    }

    @Test func aCardForAFinishedFormOpensTheNextFormInsteadOfReplacingTheCard() async throws {
        let model = try await LandFormBed.prepare()
        Self.installReader()
        defer { Self.restore() }
        let batch = try await LandFormBed.formBatch(model, name: "dien-thoai-don-moi")
        LandFormMemory.shared.upsert(LandFormBed.locality)
        LandFormMemory.shared.remember(hamlet: "Bãi Mẫu", for: LandFormBed.locality)
        let done = try await LandFormBed.addCase(model, batch: batch.id, form: LandFormBed.filledForm())
        _ = try LandFormBed.open(model, batch: batch.id, id: done)
        let lock = LandFormEditLock.shared
        lock.finish(done)
        let link = LandFormLink.shared

        // Đơn đã xong: điện thoại không thấy gì của người trước, ảnh kế tiếp mở đơn mới.
        let waiting = link.state
        #expect(waiting.next)
        #expect(waiting.form == FormLinkState.nextForm)
        #expect(waiting.items.isEmpty && waiting.name.isEmpty && !waiting.slip)

        var reply = await link.backend.receive(.front, LandFormBed.cardPhoto("MAT TRUOC"))
        #expect(reply.ok, "\(reply.message)")
        #expect(reply.message.hasPrefix(LandFormLink.opened))
        let made = try #require(model.selectedCase)
        #expect(made != done, "ảnh không vào đơn đã xong")
        #expect(cases(model, batch.id).count == 2)
        #expect(try LandFormBed.record(model, batch.id, done).gtPages.isEmpty, "đơn trước không bị đụng")
        #expect(try LandFormBed.record(model, batch.id, made).gtPages.count == 1)
        #expect(lock.isEditing(made), "đơn mới mở sẵn để gõ")
        #expect(LandFormCases.justCreated == made && LandFormCases.justCreatedFocus == .phone,
                "con trỏ vào ô Điện thoại: họ tên và số đọc từ thẻ")
        #expect(reply.state?.form == made.uuidString && reply.state?.next == false)
        #expect(model.notice?.contains("điện thoại") == true, "app nói vì sao có đơn mới")

        // Mặt sau đi vào chính đơn mới, không mở thêm đơn nào.
        reply = await link.backend.receive(.back, LandFormBed.cardPhoto("MAT SAU"))
        #expect(reply.ok, "\(reply.message)")
        #expect(!reply.message.hasPrefix(LandFormLink.opened))
        #expect(cases(model, batch.id).count == 2)
        #expect(try LandFormBed.record(model, batch.id, made).gtPages.count == 2)
        // Họ tên, số CCCD đọc từ thẻ vào đơn mới, viết hoa chữ đầu.
        try await LandFormBed.wait("điền họ tên từ thẻ") {
            ((try? await LandFormBed.stored(model, batch.id, made))?.form?.form.fullName ?? "") == "Lê Thị Kế Tiếp"
        }
        #expect(try LandFormBed.record(model, batch.id, done).form?.form.fullName == "Nguyễn Văn Mẫu")
        // Thôn chọn lần trước và địa chỉ theo thôn có trên đơn mới, dù họ tên từ thẻ về trước khi cột nhập mở đơn.
        let filled = try #require(try await LandFormBed.stored(model, batch.id, made).form)
        #expect(filled.hamlet == "Bãi Mẫu")
        #expect(filled.form.address == LandFormBed.locality.address(hamlet: "Bãi Mẫu"))
        LandFormCases.justCreated = nil
    }

    @Test func aFormBeingEditedKeepsTakingItsOwnCards() async throws {
        let model = try await LandFormBed.prepare()
        Self.installReader()
        defer { Self.restore() }
        let batch = try await LandFormBed.formBatch(model, name: "dien-thoai-dang-sua")
        let open = try await LandFormBed.addCase(model, batch: batch.id, form: LandFormBed.filledForm())
        _ = try LandFormBed.open(model, batch: batch.id, id: open)
        LandFormEditLock.shared.begin(open)
        defer { LandFormEditLock.shared.finish(open) }
        let link = LandFormLink.shared
        #expect(link.state.form == open.uuidString && !link.state.next)

        let reply = await link.backend.receive(.front, LandFormBed.cardPhoto("CHUP LAI"))
        #expect(reply.ok && !reply.message.hasPrefix(LandFormLink.opened))
        #expect(model.selectedCase == open)
        #expect(cases(model, batch.id).count == 1)
        #expect(try LandFormBed.record(model, batch.id, open).gtPages.count == 1)
    }

    @Test func withNoFormSelectedTheFirstCardOpensOne() async throws {
        let model = try await LandFormBed.prepare()
        Self.installReader()
        defer { Self.restore() }
        let batch = try await LandFormBed.formBatch(model, name: "dien-thoai-chua-chon")
        model.selectedCase = nil
        let link = LandFormLink.shared
        #expect(link.state.next, "đầu ngày, chưa chọn đơn: điện thoại chụp được ngay")

        // Ảnh phiếu không mở đơn: phiếu phải thuộc về một đơn đã có.
        var reply = await link.backend.receive(.slip, LandFormBed.slipPhoto())
        #expect(!reply.ok)
        #expect(cases(model, batch.id).isEmpty)

        reply = await link.backend.receive(.front, LandFormBed.cardPhoto("NGUOI DAU"))
        #expect(reply.ok, "\(reply.message)")
        let made = try #require(model.selectedCase)
        #expect(cases(model, batch.id).map(\.id) == [made])
        LandFormCases.justCreated = nil
    }

    @Test func printingSavesAndLocksTheFormBeingEdited() async throws {
        let model = try await LandFormBed.prepare()
        let batch = try await LandFormBed.formBatch(model, name: "in-la-luu")
        let id = try await LandFormBed.addCase(model, batch: batch.id, form: LandFormBed.filledForm())
        let draft = try LandFormBed.open(model, batch: batch.id, id: id)
        let lock = LandFormEditLock.shared
        lock.begin(id)
        draft.record.form.phone = "0912.345.678"
        let fresh = try #require(model.batches.first { $0.id == batch.id })
        await PrintCenter.shared.settleForms([(fresh, try LandFormBed.record(model, batch.id, id))])
        #expect(!lock.isEditing(id), "in xong là đơn đã khóa")
        #expect(try await LandFormBed.stored(model, batch.id, id).form?.form.phone == "0912.345.678", "chữ vừa gõ đã vào kho")
        // Đơn đã in: ảnh điện thoại kế tiếp mở đơn mới.
        #expect(LandFormLink.shared.state.next)
    }

    @Test func aSlipPhotoOpensTheSheetOfAMultiParcelFormAndReadsRightAway() async throws {
        let model = try await LandFormBed.prepare()
        defer { Self.restore() }
        let batch = try await LandFormBed.formBatch(model, name: "phieu-tu-mo")
        let multi = try await LandFormBed.addCase(model, batch: batch.id, form: LandFormBed.tableForm(count: 0))
        _ = try LandFormBed.open(model, batch: batch.id, id: multi)
        LandFormEditLock.shared.begin(multi)
        defer { LandFormEditLock.shared.finish(multi) }
        try LandFormAIKeys.save("khoa-gia", for: LandFormAISettings.provider)
        let reads = LockedCount()
        LandFormLink.makeSlipModel = {
            LandFormSlipModel(reader: { _, _, _, _ in
                reads.add()
                return ParcelSlipReading(rows: [ParcelSlipRow(sheet: "7", number: "12", area: "300,5")])
            })
        }
        let link = LandFormLink.shared
        let target = LandFormLink.Target(batchID: batch.id, caseID: multi)

        // Đơn nhiều thửa đang sửa: điện thoại có thẻ phiếu dù sheet chưa mở; câu trên cùng không giục chụp phiếu trước thẻ.
        var state = link.state(for: target)
        #expect(state.slip && !state.sheet)
        model.showsFormInfo = false

        let photo = LandFormBed.slipPhoto()
        let reply = await link.backend.receive(.slip, photo)
        #expect(reply.ok, "\(reply.message)")
        #expect(reply.message == LandFormLink.slipSent)
        let request = try #require(link.slipRequest)
        #expect(request.caseID == multi)
        #expect(request.model.image == photo)
        #expect(model.showsFormInfo, "cột hẹp: sang tab Thông tin, nơi mở sheet")
        try await LandFormBed.wait("AI đọc xong") { !request.model.isReading }
        #expect(reads.value == 1, "AI đọc ngay, không chờ bấm Đọc")
        #expect(request.model.rows.count == 1)
        state = link.state(for: target)
        #expect(state.items[FormLinkItem.slip.rawValue] == .init(cropped: true), "điện thoại thấy phiếu đã gửi")
        #expect(!state.sheet, "sheet chưa hiện trên Mac")

        // Sheet hiện lên (cột nhập nhận yêu cầu): đúng bản đó, dấu "đã gửi" còn nguyên.
        link.slipRequest = nil
        link.openSlip(request.model, caseID: multi)
        state = link.state(for: target)
        #expect(state.sheet && state.items[FormLinkItem.slip.rawValue] == .init(cropped: true))
        link.closeSlip(request.model)

        // Đơn một thửa hay đơn đã xong: không nhận phiếu, không mở gì.
        LandFormEditLock.shared.finish(multi)
        let refused = await link.receive(.slip, photo, for: target)
        #expect(!refused.ok && refused.message == LandFormLink.noSlip)
        #expect(link.slipRequest == nil)
    }
}

/// Đếm dùng được từ bộ đọc AI giả (chạy ngoài main actor).
final class LockedCount: @unchecked Sendable {
    private let lock = NSLock()
    private var count = 0
    var value: Int { lock.withLock { count } }
    func add() { lock.withLock { count += 1 } }
}
