import Foundation
import Testing
@testable import ReviewedAppModel
@testable import SmartDocCore

/// Ô Thôn của đơn nhớ lượt chọn trước: đơn mới lấy sẵn thôn chọn lần trước ở địa bàn của nó (kèm địa chỉ theo thôn), mỗi
/// địa bàn nhớ một thôn, đơn đang làm dở không bị đổi, đơn mới bỏ không vẫn được dọn. Mọi tên đều hư cấu.
@MainActor
@Suite(.serialized)
struct AppLandFormHamletMemoryTests {
    private static let other = LandLocality(level: .commune, name: "Mẫu Hà", province: "Tỉnh Mẫu", communeCode: "05678",
                                            hamlets: ["Bến Mẫu", "Gò Mẫu"])
    private static let unremembered = LandLocality(level: .commune, name: "Mẫu Lâm", province: "Tỉnh Mẫu", hamlets: ["Xóm Mẫu"])

    /// Đơn trống chưa qua phần điền sẵn thôn (như đơn làm ở bản cũ): mẫu và địa bàn vừa dùng, chưa có thôn, địa chỉ.
    private static func unfilled() -> LandFormRecord {
        LandFormRecord(form: LandForm(template: LandFormMemory.shared.template), locality: LandFormMemory.shared.locality)
    }

    private func address(_ hamlet: String, _ locality: LandLocality = LandFormBed.locality) -> String {
        locality.address(hamlet: hamlet)
    }

    /// Đơn mới như bấm Đơn mới: mẫu, địa bàn vừa dùng; mở bản nháp như cột nhập.
    private func newForm(_ model: AppModel, _ batch: UUID) async throws -> (UUID, LandFormDraft) {
        let id = try await LandFormBed.addCase(model, batch: batch, form: LandFormDraft.blank(memory: .shared))
        return (id, try LandFormBed.open(model, batch: batch, id: id))
    }

    @Test func aNewFormStartsWithTheHamletChosenLastTime() async throws {
        let model = try await LandFormBed.prepare()
        LandFormMemory.shared.upsert(LandFormBed.locality)
        LandFormDrafts.saveDelay = .seconds(60)
        let batch = try await LandFormBed.formBatch(model, name: "nho-thon")

        // Chưa chọn thôn lần nào: đơn mới chưa có thôn, ô địa chỉ trống.
        let (_, first) = try await newForm(model, batch.id)
        #expect(first.record.hamlet == "")
        #expect(first.record.form.address == "")
        first.chooseHamlet("Bãi Mẫu")
        #expect(LandFormMemory.shared.hamlet(for: LandFormBed.locality) == "Bãi Mẫu")

        // Đơn kế tiếp lấy sẵn thôn đó, địa chỉ điền theo thôn như khi chọn trong danh sách.
        let (id, second) = try await newForm(model, batch.id)
        #expect(second.record.hamlet == "Bãi Mẫu")
        #expect(second.record.form.address == address("Bãi Mẫu"))
        #expect(second.record.form.parcel.address == address("Bãi Mẫu"))
        await LandFormDrafts.flush()
        let stored = try await LandFormBed.stored(model, batch.id, id)
        #expect(stored.form?.hamlet == "Bãi Mẫu")
        #expect(stored.isBlankForm, "thôn và địa chỉ app điền sẵn không làm đơn hết trống: xuất lô bỏ qua, bỏ không thì dọn")

        // Đổi thôn của đơn này: địa chỉ đổi theo, và thôn mới thành thôn được nhớ.
        second.chooseHamlet("Đồng Mẫu")
        #expect(second.record.form.address == address("Đồng Mẫu"))
        #expect(LandFormMemory.shared.hamlet(for: LandFormBed.locality) == "Đồng Mẫu")
        // Bỏ chọn thôn không xóa thôn đã nhớ; gõ tên thôn từng chữ (địa bàn chưa có danh sách) không phải lượt chọn.
        second.chooseHamlet("")
        second.chooseHamlet("Bãi", fillsAddress: false)
        #expect(LandFormMemory.shared.hamlet(for: LandFormBed.locality) == "Đồng Mẫu")

        // Mở lại app: thôn đã nhớ vẫn còn.
        let reopened = LandFormMemory(defaults: LandFormMemory.shared.defaults)
        #expect(reopened.hamlet(for: LandFormBed.locality) == "Đồng Mẫu")
        #expect(reopened.hamlet(for: Self.other) == nil)
        #expect(reopened.hamlet(for: nil) == nil)
    }

    @Test func eachCommuneRemembersItsOwnHamlet() async throws {
        let model = try await LandFormBed.prepare()
        let memory = LandFormMemory.shared
        memory.upsert(LandFormBed.locality)
        memory.upsert(Self.other, choosing: false)
        memory.upsert(Self.unremembered, choosing: false)
        memory.remember(hamlet: "Bãi Mẫu", for: LandFormBed.locality)
        memory.remember(hamlet: "Gò Mẫu", for: Self.other)
        // Thôn không có trong danh sách của địa bàn thì không nhớ.
        memory.remember(hamlet: "Bãi Mẫu", for: Self.other)
        #expect(memory.hamlet(for: Self.other) == "Gò Mẫu")
        LandFormDrafts.saveDelay = .seconds(60)
        let batch = try await LandFormBed.formBatch(model, name: "nho-thon-xa")

        let (_, draft) = try await newForm(model, batch.id)
        #expect(draft.record.hamlet == "Bãi Mẫu")
        // Sang xã khác: thôn chọn lần trước ở xã đó, ô địa chỉ app điền theo thôn cũ đổi theo.
        draft.chooseLocality(Self.other)
        #expect(draft.record.hamlet == "Gò Mẫu")
        #expect(draft.record.form.address == address("Gò Mẫu", Self.other))
        #expect(draft.record.form.parcel.address == address("Gò Mẫu", Self.other))
        // Xã chưa nhớ thôn nào: không có thôn, địa chỉ của xã trước không ở lại.
        draft.chooseLocality(Self.unremembered)
        #expect(draft.record.hamlet == "")
        #expect(draft.record.form.address == "")
        #expect(draft.record.form.parcel.address == "")
        // Ô địa chỉ đã gõ tay giữ nguyên khi đổi xã.
        draft.chooseLocality(Self.other)
        draft.record.form.address = "Số 5, Thôn Bến Mẫu, Xã Mẫu Hà"
        draft.chooseLocality(LandFormBed.locality)
        #expect(draft.record.hamlet == "Bãi Mẫu")
        #expect(draft.record.form.address == "Số 5, Thôn Bến Mẫu, Xã Mẫu Hà")
        #expect(draft.record.form.parcel.address == address("Bãi Mẫu"))
        // Chọn lại xã trước đó: không đổi gì, không nhớ nhầm sang xã kia.
        #expect(memory.hamlet(for: Self.other) == "Gò Mẫu")

        // Gỡ địa bàn: thôn đã nhớ của nó bỏ theo.
        memory.remove(locality: Self.other.id)
        #expect(memory.hamlet(for: Self.other) == nil)
    }

    @Test func aFormAlreadyStartedKeepsItsOwnHamlet() async throws {
        let model = try await LandFormBed.prepare()
        LandFormMemory.shared.upsert(LandFormBed.locality)
        LandFormMemory.shared.remember(hamlet: "Bãi Mẫu", for: LandFormBed.locality)
        LandFormDrafts.saveDelay = .seconds(60)
        let batch = try await LandFormBed.formBatch(model, name: "nho-thon-don-cu")

        // Đơn đã có thôn (nhập từ file, làm hôm trước) giữ thôn đó.
        let done = try await LandFormBed.addCase(model, batch: batch.id, form: LandFormBed.filledForm())
        let doneDraft = try LandFormBed.open(model, batch: batch.id, id: done)
        #expect(doneDraft.record.hamlet == "Đồng Mẫu")
        #expect(!doneDraft.isDirty)

        // Đơn đang gõ dở chưa có thôn (làm trước khi có thôn nhớ): không bị điền thôn hay địa chỉ khi mở lại.
        var started = Self.unfilled()
        started.form.fullName = "Lê Văn Mẫu"
        let half = try await LandFormBed.addCase(model, batch: batch.id, form: started)
        let halfDraft = try LandFormBed.open(model, batch: batch.id, id: half)
        #expect(halfDraft.record.hamlet == "")
        #expect(halfDraft.record.form.address == "")
        #expect(!halfDraft.isDirty)

        // Đơn mới mà địa chỉ đã chỉ một thôn (đoán theo địa chỉ) thì theo địa chỉ, không theo thôn đã nhớ.
        var typed = Self.unfilled()
        typed.form.parcel.address = address("Đồng Mẫu")
        typed.form.parcel.number = "12"
        let guessed = try await LandFormBed.addCase(model, batch: batch.id, form: typed)
        #expect(try LandFormBed.open(model, batch: batch.id, id: guessed).record.hamlet == "Đồng Mẫu")

        // Thôn đã nhớ nay không còn trong danh sách của địa bàn: đơn mới không có thôn.
        var renamed = LandFormBed.locality
        renamed.hamlets = ["Đồng Mẫu", "Bãi Mẫu Mới"]
        LandFormMemory.shared.upsert(renamed)
        let (_, fresh) = try await newForm(model, batch.id)
        #expect(fresh.record.hamlet == "")
        #expect(fresh.record.form.address == "")
    }

    @Test func aManyParcelFormTakesTheAddressOnItsTemplateRow() async throws {
        let model = try await LandFormBed.prepare()
        LandFormMemory.shared.upsert(LandFormBed.locality)
        LandFormMemory.shared.template = .farmMulti
        LandFormMemory.shared.remember(hamlet: "Bãi Mẫu", for: LandFormBed.locality)
        LandFormDrafts.saveDelay = .seconds(60)
        let batch = try await LandFormBed.formBatch(model, name: "nho-thon-nhieu-thua")

        let (_, draft) = try await newForm(model, batch.id)
        #expect(draft.record.form.template == .farmMulti)
        #expect(draft.record.hamlet == "Bãi Mẫu")
        #expect(draft.defaults.address == address("Bãi Mẫu"))
        #expect(draft.record.form.address == address("Bãi Mẫu"))
        let row = try #require(draft.rows.first)
        draft.setCell(row.id, .number, to: "7")
        #expect(draft.rows.first?.address == address("Bãi Mẫu"))
    }

    /// Đơn mở bằng mẫu nhiều thửa rồi đổi sang Đất ở hay NN 1 thửa: ô địa chỉ thửa có sẵn địa chỉ của thôn như ô địa chỉ
    /// người kê khai, kể cả khi thôn đổi lúc đang ở mẫu kia. Đơn trống làm ở bản cũ (ô địa chỉ thửa trống) cũng được điền khi
    /// mở; đơn đã có chữ thì không bị đụng.
    @Test func aOneParcelTemplateAlwaysHasTheHamletAddressForItsParcel() async throws {
        let model = try await LandFormBed.prepare()
        LandFormMemory.shared.upsert(LandFormBed.locality)
        LandFormMemory.shared.template = .farmMulti
        LandFormMemory.shared.remember(hamlet: "Bãi Mẫu", for: LandFormBed.locality)
        LandFormDrafts.saveDelay = .seconds(60)
        let batch = try await LandFormBed.formBatch(model, name: "doi-mau-dia-chi-thua")

        let (id, draft) = try await newForm(model, batch.id)
        #expect(draft.record.form.template == .farmMulti)
        draft.record.form.template = .residential
        #expect(draft.record.form.parcel.address == address("Bãi Mẫu"), "Đất ở: \(draft.record.form.parcel.address)")
        draft.record.form.template = .farmSingle
        #expect(draft.record.form.parcel.address == address("Bãi Mẫu"), "NN 1 thửa: \(draft.record.form.parcel.address)")
        // Đổi thôn lúc đang ở mẫu nhiều thửa: sang mẫu một thửa là địa chỉ của thôn mới.
        draft.record.form.template = .farmMulti
        draft.chooseHamlet("Đồng Mẫu")
        draft.record.form.template = .residential
        #expect(draft.record.form.parcel.address == address("Đồng Mẫu"))
        // Ngược lại: đổi thôn ở mẫu một thửa thì dòng mẫu của bảng nhiều thửa cũng theo.
        draft.chooseHamlet("Bãi Mẫu")
        draft.record.form.template = .farmMulti
        #expect(draft.defaults.address == address("Bãi Mẫu"))
        await LandFormDrafts.flush()
        #expect(try await LandFormBed.stored(model, batch.id, id).isBlankForm, "địa chỉ app điền theo thôn không làm đơn hết trống")

        // Đơn trống làm ở bản cũ: mẫu nhiều thửa đổi sang Đất ở, ô địa chỉ thửa còn trống. Mở ra là có địa chỉ của thôn.
        var old = LandFormRecord(form: LandForm(template: .residential), locality: LandFormBed.locality)
        old.hamlet = "Bãi Mẫu"
        old.form.address = address("Bãi Mẫu")
        old.form.parcel.landUse = "ONT"
        let legacy = try await LandFormBed.addCase(model, batch: batch.id, form: old)
        let opened = try LandFormBed.open(model, batch: batch.id, id: legacy)
        #expect(opened.record.form.parcel.address == address("Bãi Mẫu"))

        // Đơn đã có chữ, ô địa chỉ thửa để trống: mở ra không đổi gì.
        var typed = old
        typed.form.fullName = "Lê Văn Mẫu"
        let kept = try await LandFormBed.addCase(model, batch: batch.id, form: typed)
        let keptDraft = try LandFormBed.open(model, batch: batch.id, id: kept)
        #expect(keptDraft.record.form.parcel.address == "")
        #expect(!keptDraft.isDirty)
    }

    @Test func anAbandonedNewFormWithTheRememberedHamletIsStillRemoved() async throws {
        let model = try await LandFormBed.prepare()
        LandFormMemory.shared.upsert(LandFormBed.locality)
        LandFormMemory.shared.remember(hamlet: "Đồng Mẫu", for: LandFormBed.locality)
        LandFormDrafts.saveDelay = .seconds(60)

        let first = try #require(await LandFormCases.create(in: model))
        let batch = try #require(model.currentBatch)
        // Cột nhập mở bản nháp của đơn vừa tạo: thôn điền sẵn, ghi xuống kho.
        let draft = LandFormDrafts.shared.draft(batchID: batch.id, record: try LandFormBed.record(model, batch.id, first))
        #expect(draft.record.hamlet == "Đồng Mẫu")
        await LandFormDrafts.flush()
        try await LandFormBed.wait("kho có thôn điền sẵn") {
            (try? await LandFormBed.stored(model, batch.id, first))?.form?.hamlet == "Đồng Mẫu"
        }
        try await LandFormBed.wait("model nhận bản có thôn") {
            (try? LandFormBed.record(model, batch.id, first))?.form?.hamlet == "Đồng Mẫu"
        }
        #expect(try LandFormBed.record(model, batch.id, first).isBlankForm)

        // Bấm Đơn mới lần nữa: đơn trước chưa gõ gì nên bị dọn, dù đã mang thôn và địa chỉ điền sẵn.
        let second = try #require(await LandFormCases.create(in: model))
        #expect(model.selectedCase == second)
        try await LandFormBed.wait("dọn đơn trống") {
            model.batches.first { $0.id == batch.id }?.cases.contains { $0.id == first } == false
        }
        #expect(try await model.store.batch(batch.id).cases.contains { $0.id == second })
    }

    @Test func theHamletAndAddressAreFilledEvenWhenTheCardIsReadBeforeTheFormOpens() async throws {
        let model = try await LandFormBed.prepare()
        LandFormMemory.shared.upsert(LandFormBed.locality)
        LandFormMemory.shared.remember(hamlet: "Đồng Mẫu", for: LandFormBed.locality)
        LandFormMemory.shared.template = .farmMulti
        LandFormDrafts.saveDelay = .seconds(60)
        let batch = try await LandFormBed.formBatch(model, name: "the-ve-truoc")

        // Đơn mới (bấm Đơn mới, hay điện thoại tự mở): kho có sẵn thôn và địa chỉ ngay lúc tạo, đơn vẫn tính là trống.
        let made = try #require(await LandFormCases.create(in: model))
        let fresh = try #require(try await LandFormBed.stored(model, batch.id, made).form)
        #expect(fresh.hamlet == "Đồng Mẫu")
        #expect(fresh.form.address == address("Đồng Mẫu"))
        #expect(try await LandFormBed.stored(model, batch.id, made).isBlankForm)
        LandFormCases.justCreated = nil

        // Đơn sinh ra từ lượt quét (Quét GT trước): kho tạo đơn trống, chưa có địa bàn, cột nhập chưa mở nó (cột hẹp đang
        // ở tab GT). Họ tên đọc từ thẻ về trước: ghi thẳng xuống kho, kèm phần điền sẵn như cột nhập sẽ làm.
        let id = try await LandFormBed.addCase(model, batch: batch.id, form: LandFormRecord())
        #expect(LandFormDrafts.shared.existing(id) == nil)
        await LandFormDrafts.shared.edit(batchID: batch.id, caseID: id) { $0.form.fullName = "Lê Thị Mẫu" }
        let form = try #require(try await LandFormBed.stored(model, batch.id, id).form)
        #expect(form.form.fullName == "Lê Thị Mẫu")
        #expect(form.locality?.id == LandFormBed.locality.id)
        #expect(form.form.template == .farmMulti, "mẫu vừa dùng, không phải mẫu mặc định")
        #expect(form.hamlet == "Đồng Mẫu")
        #expect(form.form.address == address("Đồng Mẫu"))
        // Cột nhập mở đơn sau đó: địa chỉ còn đó, dòng mẫu của bảng thửa lấy địa chỉ của thôn.
        let draft = try LandFormBed.open(model, batch: batch.id, id: id)
        #expect(draft.record.form.address == address("Đồng Mẫu"))
        #expect(draft.defaults.address == address("Đồng Mẫu"))

        // Đơn đã có chữ (người dùng gõ địa chỉ khác, bỏ thôn) thì không bị đụng.
        var typed = LandFormBed.filledForm()
        typed.hamlet = ""
        typed.form.address = "Số 5, ngõ Mẫu"
        let other = try await LandFormBed.addCase(model, batch: batch.id, form: typed)
        await LandFormDrafts.shared.edit(batchID: batch.id, caseID: other) { $0.form.idNumber = "001099000777" }
        let kept = try #require(try await LandFormBed.stored(model, batch.id, other).form)
        #expect(kept.hamlet == "" && kept.form.address == "Số 5, ngõ Mẫu")
        #expect(kept.form.idNumber == "001099000777")
    }
}
