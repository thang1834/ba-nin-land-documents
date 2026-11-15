import AppKit
import Foundation
import SwiftUI
import Testing
@testable import ReviewedAppModel
@testable import SmartDocCore

/// Khóa đơn: đơn đã có chữ mở ra ở chế độ xem, Sửa mới gõ được, Lưu (⌘S) ghi và khóa, Hủy sửa trả về như lúc bấm Sửa, rời
/// đơn đang sửa thì giữ chữ và khóa lại. Đơn mới, đơn vừa nhân bản, đơn chưa gõ gì sửa được ngay. Mọi tên đều hư cấu.
@MainActor
@Suite(.serialized)
struct AppLandFormEditLockTests {
    private var lock: LandFormEditLock { .shared }

    private func fields(_ window: NSWindow) throws -> [NSTextField] {
        LandFormBed.subviews(of: try #require(window.contentView)).compactMap { $0 as? NSTextField }
            .filter { $0.isEditable && !$0.isHiddenOrHasHiddenAncestor }
    }

    private func nameField(_ window: NSWindow) throws -> NSTextField {
        try #require(try fields(window).first { $0.accessibilityLabel() == "Họ và tên" })
    }

    @Test func aFilledFormOpensLockedAndEditUnlocksIt() async throws {
        let model = try await LandFormBed.prepare()
        let batch = try await LandFormBed.formBatch(model, name: "khoa-mo")
        let id = try await LandFormBed.addCase(model, batch: batch.id, form: LandFormBed.filledForm())
        model.selectedCase = id
        let stage = LandFormStage(batchID: batch.id, record: try LandFormBed.record(model, batch.id, id))
        let window = try await LandFormBed.host(LandFormStageView(stage: stage), size: NSSize(width: 520, height: 900))
        defer { window.orderOut(nil) }

        #expect(!lock.isEditing(id))
        let locked = try fields(window)
        #expect(!locked.isEmpty)
        #expect(locked.allSatisfy { !$0.isEnabled }, "đơn đang khóa: không ô nào gõ được")
        #expect(try nameField(window).stringValue == "Nguyễn Văn Mẫu", "đơn khóa vẫn đọc được")

        model.editCurrentForm()
        #expect(lock.isEditing(id))
        try await LandFormBed.settle(window, ticks: 6)
        #expect(try fields(window).allSatisfy(\.isEnabled))
        #expect(try nameField(window).isEnabled)
    }

    @Test func saveWritesAndLocksAgain() async throws {
        let model = try await LandFormBed.prepare()
        LandFormDrafts.saveDelay = .seconds(60)
        let batch = try await LandFormBed.formBatch(model, name: "khoa-luu")
        let id = try await LandFormBed.addCase(model, batch: batch.id, form: LandFormBed.filledForm())
        let draft = try LandFormBed.open(model, batch: batch.id, id: id)
        model.editCurrentForm()
        draft.record.form.phone = "0911222333"
        #expect(try await LandFormBed.stored(model, batch.id, id).form?.form.phone == "0900000000", "chưa lưu thì kho chưa có")

        let saved = await lock.save(id)
        #expect(saved)
        #expect(!lock.isEditing(id))
        #expect(try await LandFormBed.stored(model, batch.id, id).form?.form.phone == "0911222333")
    }

    @Test func cancelPutsTheFieldsBackAsTheyWereWhenEditStarted() async throws {
        let model = try await LandFormBed.prepare()
        LandFormDrafts.saveDelay = .milliseconds(20)
        let batch = try await LandFormBed.formBatch(model, name: "khoa-huy")
        let id = try await LandFormBed.addCase(model, batch: batch.id, form: LandFormBed.tableForm(count: 2))
        let draft = try LandFormBed.open(model, batch: batch.id, id: id)
        model.editCurrentForm()
        // Sửa nhầm vài chỗ, nháp kịp ghi xuống kho.
        draft.record.form.fullName = "Tên Gõ Nhầm"
        draft.record.form.parcels[0].area = "9.999"
        draft.record.form.template = .residential
        try await LandFormBed.wait("nháp ghi chỗ sửa nhầm") {
            (try? await LandFormBed.stored(model, batch.id, id).form?.form.fullName) == "Tên Gõ Nhầm"
        }

        await lock.cancel(id)
        #expect(!lock.isEditing(id))
        #expect(draft.record.form.fullName == "Trần Thị Mẫu")
        #expect(draft.record.form.template == .farmMulti)
        #expect(draft.record.form.filledParcels.map(\.area) == ["300,5", "301,5"])
        let stored = try #require(try await LandFormBed.stored(model, batch.id, id).form)
        #expect(stored.form.fullName == "Trần Thị Mẫu")
        #expect(stored.form.template == .farmMulti)
        #expect(stored.form.parcels.map(\.area) == ["300,5", "301,5"])
    }

    @Test func leavingAFormWhileEditingKeepsTheTextAndLocksIt() async throws {
        let model = try await LandFormBed.prepare()
        LandFormDrafts.saveDelay = .seconds(60)
        let batch = try await LandFormBed.formBatch(model, name: "khoa-roi")
        let first = try await LandFormBed.addCase(model, batch: batch.id, form: LandFormBed.filledForm())
        let second = try await LandFormBed.addCase(model, batch: batch.id, form: LandFormBed.tableForm(count: 1))
        let draft = try LandFormBed.open(model, batch: batch.id, id: first)
        model.editCurrentForm()
        draft.record.form.email = "mau@example.com"

        _ = try LandFormBed.open(model, batch: batch.id, id: second)
        try await LandFormBed.wait("rời đơn thì khóa") { !lock.isEditing(first) }
        #expect(try await LandFormBed.stored(model, batch.id, first).form?.form.email == "mau@example.com")
        #expect(!lock.isEditing(second), "đơn đã có chữ mở ra đang khóa")
    }

    @Test func newCopiedAndBlankFormsAreEditableAtOnce() async throws {
        let model = try await LandFormBed.prepare()
        LandFormMemory.shared.upsert(LandFormBed.locality)
        let batch = try await LandFormBed.formBatch(model, name: "khoa-moi")

        let created = try #require(await LandFormCases.create(in: model))
        #expect(lock.isEditing(created))

        let source = try await LandFormBed.addCase(model, batch: batch.id, form: LandFormBed.filledForm())
        let copy = try #require(await LandFormCases.duplicate(batchID: batch.id, caseID: source, in: model))
        #expect(lock.isEditing(copy))
        #expect(!lock.isEditing(source))

        // Hồ sơ đơn chưa gõ gì (tạo ra khi quét thẻ trước): mở cột nhập là gõ được ngay.
        let page = try ScanImport.payload(fromImage: LandFormBed.cardPhoto("MAT TRUOC"))
        let scanned = try await model.store.commit(pages: [page], to: .newCaseFromGT(batchID: batch.id))
        model.replace(scanned.batch)
        let bare = try #require(scanned.batch.cases.last?.id)
        #expect(!lock.isEditing(bare))
        model.selectedCase = bare
        let stage = LandFormStage(batchID: batch.id, record: try LandFormBed.record(model, batch.id, bare))
        let window = try await LandFormBed.host(LandFormStageView(stage: stage), size: NSSize(width: 520, height: 900))
        defer { window.orderOut(nil) }
        #expect(lock.isEditing(bare))
        #expect(try nameField(window).isEnabled)
    }

    @Test func menuItemsFollowTheLock() async throws {
        let model = try await LandFormBed.prepare()
        let batch = try await LandFormBed.formBatch(model, name: "khoa-menu")
        let id = try await LandFormBed.addCase(model, batch: batch.id, form: LandFormBed.filledForm())
        model.selectedCase = id
        #expect(model.currentFormCase?.record.id == id)
        // Lưu khi đang khóa không làm gì; Sửa không mở khi app đang cập nhật.
        model.saveCurrentForm()
        #expect(!lock.isEditing(id))
        model.updateInProgress = true
        model.editCurrentForm()
        #expect(!lock.isEditing(id))
        model.updateInProgress = false
        model.editCurrentForm()
        #expect(lock.isEditing(id))
        model.saveCurrentForm()
        try await LandFormBed.wait("Lưu khóa đơn") { !lock.isEditing(id) }
    }
}
