import Foundation
import Testing
@testable import ReviewedAppModel
@testable import SmartDocCore

/// Nhân bản đơn: một người làm nhiều đơn, đơn mới mang sẵn người kê khai, địa bàn, thôn, căn cước và chữ ký của đơn gốc;
/// tờ, thửa, diện tích để trống. Mọi tên, số, ảnh đều hư cấu.
@MainActor
@Suite(.serialized)
struct AppLandFormDuplicateTests {
    /// Đơn gốc có hai trang GT (mặt trước, mặt sau) và chữ ký.
    private func source(_ model: AppModel, _ batch: UUID, form: LandFormRecord) async throws -> UUID {
        let id = try await LandFormBed.addCase(model, batch: batch, form: form)
        let pages = ["MAT TRUOC", "MAT SAU"].map {
            PagePayload(data: LandFormBed.cardPhoto($0), fileExtension: "jpg", width: 1600, height: 1200)
        }
        _ = try await model.store.addPages(batchID: batch, caseID: id, kind: .gt, images: pages)
        _ = try await model.store.rotatePage(batchID: batch, caseID: id, kind: .gt,
                                             pageID: try await LandFormBed.stored(model, batch, id).gtPages[1].id, degrees: 180)
        model.replace(try await model.store.setSignature(batchID: batch, caseID: id, png: LandFormBed.signature()))
        return id
    }

    @Test func theCopyKeepsThePersonAndClearsTheParcelNumbers() {
        var form = LandFormBed.filledForm()
        form.form.email = "mau@example.com"
        form.form.attachments = ["CCCD", "Sổ hộ khẩu mẫu", ""]
        form.form.recipient = "Ủy ban nhân dân xã Mẫu Sơn"
        form.form.place = "Mẫu Sơn"
        form.form.day = 3
        form.form.month = 2
        form.form.year = 2025
        form.signature = "chu-ky.png"
        let today = Calendar(identifier: .gregorian).dateComponents([.day, .month, .year], from: Date())

        let copy = LandFormCases.copied(form)
        #expect(copy.form.template == .residential)
        #expect(copy.form.fullName == "Nguyễn Văn Mẫu")
        #expect(copy.form.idNumber == "001099000001")
        #expect(copy.form.address == LandFormBed.address)
        #expect(copy.form.phone == "0900000000")
        #expect(copy.form.email == "mau@example.com")
        #expect(copy.form.attachments == ["CCCD", "Sổ hộ khẩu mẫu", ""])
        #expect(copy.form.recipient == "Ủy ban nhân dân xã Mẫu Sơn")
        #expect(copy.form.place == "Mẫu Sơn")
        #expect(copy.form.since == "1993")
        #expect(copy.locality == LandFormBed.locality)
        #expect(copy.hamlet == "Đồng Mẫu")
        // Các ô thường giống nhau giữa các thửa của một người thì giữ; tờ, thửa, diện tích thì bỏ.
        #expect(copy.form.parcel.address == LandFormBed.address)
        #expect(copy.form.parcel.landUse == "ONT")
        #expect(copy.form.parcel.term == "Lâu dài")
        #expect(copy.form.parcel.origin == "Nhận chuyển nhượng")
        #expect(copy.form.parcel.number == "")
        #expect(copy.form.parcel.sheet == "")
        #expect(copy.form.parcel.area == "")
        #expect(copy.form.parcel.id != form.form.parcel.id)
        #expect(copy.code == nil, "chưa có tờ, thửa thì chưa có mã: hai đơn không trùng mã")
        // Ngày làm đơn là hôm nay; chữ ký là file của hồ sơ, kho chép riêng.
        #expect(copy.form.day == today.day && copy.form.month == today.month && copy.form.year == today.year)
        #expect(copy.signature == nil)

        // Mẫu nhiều thửa: bảng thửa để trống.
        let table = LandFormCases.copied(LandFormBed.tableForm(count: 3))
        #expect(table.form.template == .farmMulti)
        #expect(table.form.fullName == "Trần Thị Mẫu")
        #expect(table.form.parcels.isEmpty)
    }

    @Test func duplicatingMakesANewFormWithTheSameCardAndSignature() async throws {
        let model = try await LandFormBed.prepare()
        LandFormMemory.shared.upsert(LandFormBed.locality)
        LandFormDrafts.saveDelay = .seconds(60)
        let batch = try await LandFormBed.formBatch(model, name: "nhan-ban")
        let id = try await source(model, batch.id, form: LandFormBed.filledForm())
        let original = try await LandFormBed.stored(model, batch.id, id)
        // Chữ vừa gõ ở đơn gốc, nháp chưa kịp ghi: đơn mới vẫn mang chữ đó.
        let draft = try LandFormBed.open(model, batch: batch.id, id: id)
        draft.record.form.phone = "0911222333"
        #expect(model.canDuplicateForm(try LandFormBed.record(model, batch.id, id)))

        let copyID = try #require(await LandFormCases.duplicate(batchID: batch.id, caseID: id, in: model))
        #expect(copyID != id)
        #expect(model.selection == .batch(batch.id))
        #expect(model.selectedCase == copyID)
        #expect(LandFormCases.justCopied == copyID)
        #expect(model.notice?.contains("Đã nhân bản đơn") == true)

        let copy = try await LandFormBed.stored(model, batch.id, copyID)
        let form = try #require(copy.form)
        #expect(form.form.fullName == "Nguyễn Văn Mẫu")
        #expect(form.form.phone == "0911222333")
        #expect(form.form.parcel.number == "" && form.form.parcel.sheet == "" && form.form.parcel.area == "")
        #expect(form.hamlet == "Đồng Mẫu")
        #expect(copy.gcnPages.isEmpty)
        // Căn cước chép thành file riêng, cùng thứ tự, cùng độ xoay: xóa đơn gốc không ảnh hưởng đơn mới.
        #expect(copy.gtPages.count == 2)
        #expect(copy.gtPages.map(\.rotation) == original.gtPages.map(\.rotation))
        #expect(Set(copy.gtPages.map(\.file)).isDisjoint(with: original.gtPages.map(\.file)))
        for (mine, theirs) in zip(copy.gtPages, original.gtPages) {
            let a = try Data(contentsOf: await model.store.pageURL(batchID: batch.id, page: mine))
            let b = try Data(contentsOf: await model.store.pageURL(batchID: batch.id, page: theirs))
            #expect(a == b)
        }
        // Chữ ký cũng là file riêng.
        let mySignature = try #require(await model.store.signatureURL(batchID: batch.id, record: copy))
        let theirSignature = try #require(await model.store.signatureURL(batchID: batch.id, record: original))
        #expect(mySignature != theirSignature)
        #expect(try Data(contentsOf: mySignature) == Data(contentsOf: theirSignature))

        // Đơn gốc giữ nguyên tờ, thửa (và chữ vừa gõ đã được ghi).
        let after = try await LandFormBed.stored(model, batch.id, id)
        #expect(after.form?.form.parcel.number == "123")
        #expect(after.form?.form.phone == "0911222333")
        #expect(after.gtPages == original.gtPages)

        // Đơn mới đã có người kê khai: rời nó đi không bị dọn như đơn bỏ không.
        model.selectedCase = id
        try await Task.sleep(for: .milliseconds(200))
        #expect(try await model.store.batch(batch.id).cases.contains { $0.id == copyID })

        // Xóa đơn gốc: đơn mới vẫn mở được căn cước và chữ ký.
        model.replace(try await model.store.deleteCase(batchID: batch.id, caseID: id))
        for page in copy.gtPages {
            #expect(FileManager.default.fileExists(atPath: await model.store.pageURL(batchID: batch.id, page: page).path))
        }
        #expect(FileManager.default.fileExists(atPath: mySignature.path))
    }

    @Test func aFormWithoutCardOrSignatureCopiesOnlyTheFields() async throws {
        let model = try await LandFormBed.prepare()
        LandFormMemory.shared.upsert(LandFormBed.locality)
        let batch = try await LandFormBed.formBatch(model, name: "nhan-ban-tron")
        let id = try await LandFormBed.addCase(model, batch: batch.id, form: LandFormBed.tableForm(count: 2))

        let copyID = try #require(await LandFormCases.duplicate(batchID: batch.id, caseID: id, in: model))
        let copy = try await LandFormBed.stored(model, batch.id, copyID)
        #expect(copy.gtPages.isEmpty)
        #expect(copy.form?.signature == nil)
        #expect(copy.form?.form.template == .farmMulti)
        #expect(copy.form?.form.fullName == "Trần Thị Mẫu")
        #expect(copy.form?.form.parcels.isEmpty == true)
        #expect(model.notice?.contains("các thửa") == true)
    }

    @Test func blankFormsAndScanCasesCannotBeDuplicated() async throws {
        let model = try await LandFormBed.prepare()
        let batch = try await LandFormBed.formBatch(model, name: "nhan-ban-trong")
        let blank = try await LandFormBed.addCase(model, batch: batch.id, form: LandFormDraft.blank(memory: .shared))
        #expect(!model.canDuplicateForm(try LandFormBed.record(model, batch.id, blank)))
        #expect(!model.canDuplicateForm(nil))
        var scan = CaseRecord()
        scan.serialStatus = .confirmed
        #expect(!model.canDuplicateForm(scan))

        let filled = try await LandFormBed.addCase(model, batch: batch.id, form: LandFormBed.filledForm())
        let record = try LandFormBed.record(model, batch.id, filled)
        #expect(model.canDuplicateForm(record))
        model.updateInProgress = true
        #expect(!model.canDuplicateForm(record))
        model.updateInProgress = false
    }

    @Test func aFailedCopyLeavesNoHalfMadeForm() async throws {
        let model = try await LandFormBed.prepare()
        LandFormMemory.shared.upsert(LandFormBed.locality)
        let batch = try await LandFormBed.formBatch(model, name: "nhan-ban-loi")
        let id = try await source(model, batch.id, form: LandFormBed.filledForm())
        let before = try await model.store.batch(batch.id).cases.map(\.id)
        // File chữ ký mất trên đĩa: chép chữ ký hỏng sau khi đơn mới và GT đã ghi.
        let signature = try #require(await model.store.signatureURL(batchID: batch.id,
                                                                    record: try await LandFormBed.stored(model, batch.id, id)))
        try FileManager.default.removeItem(at: signature)
        model.alert = nil

        let made = await LandFormCases.duplicate(batchID: batch.id, caseID: id, in: model)
        #expect(made == nil)
        #expect(model.alert != nil)
        #expect(try await model.store.batch(batch.id).cases.map(\.id) == before)
        #expect(model.batches.first { $0.id == batch.id }?.cases.map(\.id) == before)
    }
}
