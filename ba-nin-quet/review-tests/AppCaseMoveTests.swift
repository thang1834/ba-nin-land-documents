import AppKit
import Foundation
import Testing
@testable import ReviewedAppModel
@testable import SmartDocCore

/// Chuyển đơn làm nhầm vào lô hôm qua sang lô hôm nay, từ menu chuột phải của danh sách. Đơn đang gõ dở hay đang sửa phải
/// sang đủ chữ vừa gõ (nháp ghi trước khi chuyển), kèm thẻ và chữ ký; xong thì cửa sổ mở lô mới với đúng đơn đó.
@MainActor
@Suite(.serialized)
struct AppCaseMoveTests {
    private func lots(_ model: AppModel) async throws -> (yesterday: Batch, today: Batch) {
        let tag = UUID().uuidString.prefix(6)
        let today = try await LandFormBed.formBatch(model, name: "chuyen-den-\(tag)")
        let yesterday = try await LandFormBed.formBatch(model, name: "chuyen-di-\(tag)")
        return (yesterday, today)
    }

    @Test func aFormTypedIntoYesterdaysLotMovesWithWhatWasJustTyped() async throws {
        let model = try await LandFormBed.prepare()
        model.alert = nil
        let (yesterday, today) = try await lots(model)
        let id = try await LandFormBed.addCase(model, batch: yesterday.id, form: LandFormBed.filledForm())
        let stays = try await LandFormBed.addCase(model, batch: yesterday.id, form: LandFormBed.filledForm())
        model.replace(try await model.store.setSignature(batchID: yesterday.id, caseID: id,
                                                         png: try SignatureInk.normalized(LandFormBed.signature())))
        LandFormDrafts.saveDelay = .seconds(60)
        defer { LandFormDrafts.saveDelay = .milliseconds(120) }
        let draft = try LandFormBed.open(model, batch: yesterday.id, id: id)
        LandFormEditLock.shared.begin(id)
        draft.record.form.fullName = "Bùi Thị Gõ Dở"
        #expect(draft.isDirty, "chữ còn nằm trong nháp lúc bấm chuyển")

        let row = DocumentRow.record(batch: yesterday.id, caseID: id)
        let targets = model.moveTargets(for: [row])
        #expect(targets.contains { $0.id == today.id })
        #expect(!targets.contains { $0.id == yesterday.id }, "không chuyển vào chính lô đang chứa")
        let kinds = Set(targets.map(\.isLandForm))
        #expect(kinds == [true], "đơn chỉ sang lô đơn")
        model.move(rows: [row], to: today.id)
        try await LandFormBed.wait("đơn sang lô hôm nay") {
            model.batches.first { $0.id == today.id }?.cases.contains { $0.id == id } == true && model.selectedCase == id
        }
        #expect(model.alert == nil, "\(model.alert?.title ?? ""): \(model.alert?.message ?? "")")

        // Lô cũ chỉ còn đơn không chuyển; đơn sang đủ chữ vừa gõ và chữ ký, đã lưu và khóa như bấm Lưu.
        #expect(model.batches.first { $0.id == yesterday.id }?.cases.map(\.id) == [stays])
        let moved = try await LandFormBed.stored(model, today.id, id)
        #expect(moved.form?.form.fullName == "Bùi Thị Gõ Dở")
        let signature = try #require(await model.store.signatureURL(batchID: today.id, record: moved))
        #expect(FileManager.default.fileExists(atPath: signature.path))
        #expect(!LandFormEditLock.shared.isEditing(id))
        #expect(LandFormDrafts.shared.existing(id) == nil || LandFormDrafts.shared.existing(id)?.batchID == today.id,
                "nháp gắn với lô cũ không còn")
        // Cửa sổ mở lô mới, chọn đúng đơn vừa chuyển, và nói đã chuyển đi đâu.
        #expect(model.selection == .batch(today.id))
        #expect(model.notice?.contains("sang lô \(today.name)") == true, "\(model.notice ?? "không có lời báo")")
    }

    @Test func onlyLotsOfTheSameKindAreOffered() async throws {
        let model = try await LandFormBed.prepare()
        let (yesterday, today) = try await lots(model)
        let scans = try await model.store.createBatch(name: "quet-\(UUID().uuidString.prefix(6))", kind: nil)
        await model.reload()
        let id = try await LandFormBed.addCase(model, batch: yesterday.id, form: LandFormBed.filledForm())
        let targets = model.moveTargets(for: [.record(batch: yesterday.id, caseID: id)])
        #expect(!targets.contains { $0.id == scans.id }, "lô quét không nhận đơn")
        #expect(targets.contains { $0.id == today.id })
        #expect(!targets.contains { $0.id == yesterday.id })
        #expect(targets.count <= AppModel.moveTargetLimit)
        #expect(targets == targets.sorted { $0.createdAt > $1.createdAt }, "lô mới nhất trước")
        #expect(model.moveTargets(for: []).isEmpty)
    }
}
