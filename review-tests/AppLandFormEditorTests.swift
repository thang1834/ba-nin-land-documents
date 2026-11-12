import AppKit
import Foundation
import PDFKit
import Testing
@testable import ReviewedAppModel
@testable import SmartDocCore

/// Nhập đơn trong cột chi tiết qua `AppModel` thật trên kho tạm: bản nháp ghi trễ và xả, kho không ghi đè chữ đang gõ, đổi
/// hồ sơ, đơn mới, chữ ký và thẻ từ điện thoại, bản dựng PDF. Mọi tên, số và ảnh đều hư cấu.
@MainActor
@Suite(.serialized)
struct AppLandFormEditorTests {
    private func name(_ model: AppModel, _ batch: UUID, _ id: UUID) async throws -> String {
        try await LandFormBed.stored(model, batch, id).form?.form.fullName ?? "<không có đơn>"
    }

    // MARK: Bản nháp

    @Test func typingIsWrittenAfterAPauseAndAtOnceWhenFlushed() async throws {
        let model = try await LandFormBed.prepare()
        let batch = try await LandFormBed.formBatch(model, name: "nhap-tre")
        let id = try await LandFormBed.addCase(model, batch: batch.id)
        LandFormDrafts.saveDelay = .milliseconds(500)
        let draft = try LandFormBed.open(model, batch: batch.id, id: id)
        draft.record.form.fullName = "Nguyễn Văn Mẫu"
        #expect(draft.isDirty)
        // Chưa hết nhịp chờ: chưa ghi gì xuống kho.
        try await Task.sleep(for: .milliseconds(120))
        let early = try await name(model, batch.id, id)
        #expect(early == "")
        try await LandFormBed.wait("ghi sau nhịp chờ") { (try? await name(model, batch.id, id)) == "Nguyễn Văn Mẫu" }
        try await LandFormBed.wait("model nhận bản mới") {
            (try? LandFormBed.record(model, batch.id, id))?.form?.form.fullName == "Nguyễn Văn Mẫu"
        }
        #expect(!draft.isDirty)
        #expect(try LandFormBed.record(model, batch.id, id).displayName == "Đơn · Nguyễn Văn Mẫu")

        // Xả: ghi ngay, không chờ nhịp.
        LandFormDrafts.saveDelay = .seconds(60)
        draft.record.form.idNumber = "001099000001"
        await LandFormDrafts.flush()
        let flushed = try await LandFormBed.stored(model, batch.id, id)
        #expect(flushed.form?.form.idNumber == "001099000001")
        #expect(!draft.isDirty)
    }

    @Test func aStoreUpdateNeverOverwritesWhatIsBeingTyped() async throws {
        let model = try await LandFormBed.prepare()
        let batch = try await LandFormBed.formBatch(model, name: "dang-go")
        let id = try await LandFormBed.addCase(model, batch: batch.id)
        LandFormDrafts.saveDelay = .seconds(60)
        let draft = try LandFormBed.open(model, batch: batch.id, id: id)
        draft.record.form.fullName = "Trần Thị Mẫu"

        // Bản quét thẻ về giữa chừng: kho ghi thêm trang GT, đơn trong kho vẫn là bản trước khi gõ.
        let page = try ScanImport.payload(fromImage: LandFormBed.cardPhoto("MAT TRUOC"))
        let saved = try await model.store.commit(pages: [page], to: .gt(batchID: batch.id, caseID: id))
        model.replace(saved.batch)
        draft.sync(with: try LandFormBed.record(model, batch.id, id).form)
        #expect(draft.record.form.fullName == "Trần Thị Mẫu", "bản từ kho không được ghi đè chữ đang gõ")
        #expect(draft.isDirty)
        await LandFormDrafts.flush()
        let kept = try await LandFormBed.stored(model, batch.id, id)
        #expect(kept.form?.form.fullName == "Trần Thị Mẫu")
        #expect(kept.gtPages.count == 1, "lần ghi của nháp không làm mất trang vừa quét")
        #expect(try LandFormBed.record(model, batch.id, id).gtPages.count == 1)

        // Nháp không còn gì chưa ghi: kho đổi đơn (đọc thẻ điền số) thì nháp nhận.
        var changed = try #require(kept.form)
        changed.form.idNumber = "001099000009"
        model.replace(try await model.store.setForm(batchID: batch.id, caseID: id, form: changed))
        draft.sync(with: try LandFormBed.record(model, batch.id, id).form)
        #expect(draft.record.form.idNumber == "001099000009")
        #expect(!draft.isDirty)

        // Đang gõ dở mà đơn trong kho bị việc khác đổi: chữ đang gõ thắng, và lần ghi tới đưa nó xuống kho.
        draft.record.form.phone = "0900000000"
        changed.form.idNumber = "001099000077"
        changed.form.phone = "0911111111"
        model.replace(try await model.store.setForm(batchID: batch.id, caseID: id, form: changed))
        draft.sync(with: try LandFormBed.record(model, batch.id, id).form)
        #expect(draft.record.form.phone == "0900000000", "ô đang gõ không bị bản của kho thay")
        #expect(draft.isDirty)
        await LandFormDrafts.flush()
        let last = try await LandFormBed.stored(model, batch.id, id)
        #expect(last.form?.form.phone == "0900000000")
        #expect(last.form?.form.fullName == "Trần Thị Mẫu")
        #expect(last.gtPages.count == 1)
    }

    @Test func eachCaseKeepsItsOwnDraftAndLeavingOneSavesIt() async throws {
        let model = try await LandFormBed.prepare()
        let batch = try await LandFormBed.formBatch(model, name: "doi-ho-so")
        let first = try await LandFormBed.addCase(model, batch: batch.id, form: LandFormBed.filledForm())
        let second = try await LandFormBed.addCase(model, batch: batch.id, form: LandFormBed.filledForm())
        LandFormDrafts.saveDelay = .seconds(60)
        let a = try LandFormBed.open(model, batch: batch.id, id: first)
        a.record.form.fullName = "Người Thứ Nhất"
        // Sang hồ sơ khác: nháp của hồ sơ trước được ghi ngay (nhịp chờ đang là 60 giây).
        let b = try LandFormBed.open(model, batch: batch.id, id: second)
        #expect(b.record.form.fullName == "Nguyễn Văn Mẫu", "chữ đang gõ của hồ sơ trước không rơi sang hồ sơ này")
        try await LandFormBed.wait("ghi khi rời hồ sơ") { (try? await name(model, batch.id, first)) == "Người Thứ Nhất" }
        b.record.form.fullName = "Người Thứ Hai"
        let again = try LandFormBed.open(model, batch: batch.id, id: first)
        #expect(again.record.form.fullName == "Người Thứ Nhất")
        try await LandFormBed.wait("ghi hồ sơ thứ hai") { (try? await name(model, batch.id, second)) == "Người Thứ Hai" }
        let firstName = try await name(model, batch.id, first)
        #expect(firstName == "Người Thứ Nhất")
    }

    @Test func quittingTheAppWritesWhatIsStillUnsaved() async throws {
        let model = try await LandFormBed.prepare()
        let batch = try await LandFormBed.formBatch(model, name: "thoat-app")
        let id = try await LandFormBed.addCase(model, batch: batch.id)
        LandFormDrafts.saveDelay = .seconds(60)
        let draft = try LandFormBed.open(model, batch: batch.id, id: id)
        draft.record.form.fullName = "Người Gõ Lúc Thoát"
        // Như lúc app nhận thông báo sắp thoát: hàm trả về là chữ đã nằm trên đĩa (đọc thẳng file, không qua kho).
        LandFormDrafts.shared.flushBeforeExit()
        let manifest = AppModel.supportRoot.appendingPathComponent("Batches/\(batch.id.uuidString)/manifest.json")
        let onDisk = String(decoding: try Data(contentsOf: manifest), as: UTF8.self)
        #expect(onDisk.contains("Người Gõ Lúc Thoát"))
    }

    @Test func viewingAFinishedFormWritesNothing() async throws {
        let model = try await LandFormBed.prepare()
        LandFormMemory.shared.upsert(LandFormBed.locality)
        let batch = try await LandFormBed.formBatch(model, name: "chi-xem")
        let single = try await LandFormBed.addCase(model, batch: batch.id, form: LandFormBed.filledForm())
        let multi = try await LandFormBed.addCase(model, batch: batch.id, form: LandFormBed.tableForm(count: 5))
        let before = try await model.store.batch(batch.id).revision
        LandFormDrafts.saveDelay = .milliseconds(40)
        let one = try LandFormBed.open(model, batch: batch.id, id: single)
        let many = try LandFormBed.open(model, batch: batch.id, id: multi)
        try await Task.sleep(for: .milliseconds(400))
        await LandFormDrafts.flush()
        #expect(!one.isDirty)
        #expect(!many.isDirty)
        let after = try await model.store.batch(batch.id).revision
        #expect(after == before, "chỉ mở xem thì lô không được đổi (lô đã xuất không thành 'có thay đổi')")
        // Lưới có sẵn đúng một dòng trống ở cuối để gõ tiếp, và dòng mẫu suy từ các thửa.
        #expect(many.rows.count == 6)
        #expect(many.rows.last?.isBlank == true)
        #expect(many.defaults.address == LandFormBed.address)
        #expect(many.defaults.landUse == "LUC")
        #expect(many.defaults.term == "50 năm")
    }

    @Test func aFormOpenedForTheFirstTimeTakesTheRememberedLocalityAndTemplate() async throws {
        let model = try await LandFormBed.prepare()
        LandFormMemory.shared.upsert(LandFormBed.locality)
        LandFormMemory.shared.template = .farmSingle
        let batch = try await LandFormBed.formBatch(model, name: "mo-lan-dau")
        // Quét thẻ trước khi gõ gì: kho tạo hồ sơ đơn với đơn trống, chưa có địa bàn.
        let page = try ScanImport.payload(fromImage: LandFormBed.cardPhoto("MAT TRUOC"))
        let scanned = try await model.store.commit(pages: [page], to: .newCaseFromGT(batchID: batch.id))
        model.replace(scanned.batch)
        #expect(try LandFormBed.record(model, batch.id, scanned.caseID).form?.locality == nil)
        let draft = try LandFormBed.open(model, batch: batch.id, id: scanned.caseID)
        #expect(draft.record.locality == LandFormBed.locality)
        #expect(draft.record.form.template == .farmSingle)
        #expect(draft.record.form.parcel.landUse == "")
        try await LandFormBed.wait("ghi địa bàn") {
            (try? await LandFormBed.stored(model, batch.id, scanned.caseID))?.form?.locality == LandFormBed.locality
        }
        let stored = try await LandFormBed.stored(model, batch.id, scanned.caseID)
        #expect(stored.gtPages.count == 1)
        #expect(stored.serialStatus == .confirmed)

        // Mẫu đất ở: loại đất luôn là ONT.
        LandFormMemory.shared.template = .residential
        let other = try await model.store.commit(pages: [page], to: .newCaseFromGT(batchID: batch.id))
        model.replace(other.batch)
        let second = try LandFormBed.open(model, batch: batch.id, id: other.caseID)
        #expect(second.record.form.template == .residential)
        #expect(second.record.form.parcel.landUse == "ONT")
    }

    @Test func templateLocalityAndHamletRules() async throws {
        let model = try await LandFormBed.prepare()
        LandFormMemory.shared.upsert(LandFormBed.locality)
        let batch = try await LandFormBed.formBatch(model, name: "luat-mau")
        let id = try await LandFormBed.addCase(model, batch: batch.id, form: LandFormDraft.blank(memory: .shared))
        LandFormDrafts.saveDelay = .seconds(60)
        let draft = try LandFormBed.open(model, batch: batch.id, id: id)
        #expect(draft.record.form.parcel.landUse == "ONT")
        draft.record.form.fullName = "Lê Văn Mẫu"
        draft.record.form.parcel.number = "12"
        draft.record.form.parcel.sheet = "3"
        draft.record.form.parcel.area = "100"

        // Đổi mẫu giữ các ô đã gõ; ONT của đất ở không theo sang mẫu nông nghiệp.
        draft.record.form.template = .farmSingle
        #expect(draft.record.form.fullName == "Lê Văn Mẫu")
        #expect(draft.record.form.parcel.number == "12")
        #expect(draft.record.form.parcel.landUse == "")
        #expect(LandFormMemory.shared.template == .farmSingle)
        // Như đơn trong ảnh của người dùng: chọn CLN ở mẫu nông nghiệp rồi đổi sang Đất ở. Đơn đất ở chỉ là ONT.
        draft.record.form.parcel.landUse = "CLN"
        draft.record.form.template = .residential
        #expect(draft.record.form.parcel.landUse == "ONT")
        draft.record.form.template = .farmSingle
        #expect(draft.record.form.parcel.landUse == "")
        // Sang mẫu nhiều thửa: thửa đã gõ thành dòng đầu của bảng, kèm các dòng trống để gõ tiếp (đơn mở ra chưa có thửa
        // nào nên bảng có sẵn 10 dòng).
        draft.record.form.template = .farmMulti
        try #require(draft.rows.count == LandFormParcels.startingRows)
        #expect(draft.rows[0].number == "12")
        #expect(draft.rows[0].sheet == "3")
        #expect(draft.rows[1].isBlank)
        draft.record.form.template = .residential
        #expect(draft.record.form.parcel.landUse == "ONT")

        // Thôn đoán theo địa chỉ thửa; người dùng tự chọn rồi thì thôi đoán.
        #expect(draft.record.hamlet == "")
        draft.record.form.parcel.address = "Thôn Bãi Mẫu, Xã Mẫu Sơn, Tỉnh Mẫu"
        #expect(draft.record.hamlet == "Bãi Mẫu")
        draft.chooseHamlet("Đồng Mẫu")
        draft.record.form.parcel.address = "Thôn Bãi Mẫu, Xã Mẫu Sơn, Tỉnh Mẫu."
        #expect(draft.record.hamlet == "Đồng Mẫu")

        // Đổi sang một phường: thôn của xã cũ bị bỏ; đơn đất ở vẫn là ONT, không đổi theo cấp địa bàn.
        let ward = LandLocality(level: .ward, name: "Mẫu Giang", province: "Tỉnh Mẫu", communeCode: "04321", hamlets: ["Số 1"])
        LandFormMemory.shared.upsert(ward)
        draft.chooseLocality(ward)
        #expect(draft.record.form.parcel.landUse == "ONT")
        #expect(draft.record.hamlet == "")
        #expect(LandFormMemory.shared.localityID == ward.id)
        // Mã khác đưa vào đơn đất ở (dán, đọc từ đâu đó) cũng về ONT.
        draft.record.form.parcel.landUse = "ODT+CLN"
        #expect(draft.record.form.parcel.landUse == "ONT")
        draft.chooseLocality(LandFormBed.locality)
        #expect(draft.record.form.parcel.landUse == "ONT")
        // Chọn thôn trong danh sách: địa chỉ thửa còn trống thì lấy địa chỉ của thôn.
        draft.record.form.parcel.address = ""
        draft.chooseHamlet("Bãi Mẫu")
        #expect(draft.record.form.parcel.address == "Thôn Bãi Mẫu, Xã Mẫu Sơn, Tỉnh Mẫu")
    }

    @Test func aResidentialFormSavedWithAnotherCodeBecomesONTAtTheNextEdit() async throws {
        // Đơn đất ở làm trước luật ONT (đổi từ mẫu nông nghiệp còn "CLN"). Mở ra không ghi gì (nháp sạch thì vẫn nhận bản
        // kho gửi về); lần sửa kế tiếp ghi ONT cùng chữ vừa sửa.
        let model = try await LandFormBed.prepare()
        let batch = try await LandFormBed.formBatch(model, name: "dat-o-cln")
        var old = LandFormBed.filledForm()
        old.form.parcel.landUse = "CLN"
        let id = try await LandFormBed.addCase(model, batch: batch.id, form: old)
        let draft = try LandFormBed.open(model, batch: batch.id, id: id)
        #expect(!draft.isDirty)
        draft.record.form.phone = "0911111111"
        #expect(draft.record.form.parcel.landUse == "ONT")
        try await LandFormBed.wait("ghi ONT") {
            (try? await LandFormBed.stored(model, batch.id, id))?.form?.form.parcel.landUse == "ONT"
        }
        let stored = try #require(try await LandFormBed.stored(model, batch.id, id).form)
        #expect(stored.form.phone == "0911111111")
        #expect(stored.form.fullName == old.form.fullName && stored.form.parcel.number == old.form.parcel.number)
    }

    // MARK: Đơn mới

    @Test func aNewFormGoesIntoTodaysFormLotAndAnAbandonedOneIsRemoved() async throws {
        let model = try await LandFormBed.prepare()
        LandFormMemory.shared.upsert(LandFormBed.locality)
        // Như lúc người dùng đang ở khu quét: đang chọn một lô quét, chưa chọn lô đơn nào. Kho dùng chung với các bộ test
        // khác trong cùng tiến trình, nên lô đơn của hôm nay có thể đã có hồ sơ: chỉ xét các hồ sơ ca này tạo ra.
        if !model.batches.contains(where: { !$0.isLandForm }) {
            _ = try await model.store.createBatch(name: "lo-quet-\(UUID().uuidString.prefix(6))")
            await model.reload()
        }
        let scan = try #require(model.batches.first { !$0.isLandForm })
        model.selection = .batch(scan.id)
        func scanLots() -> [[String]] { model.batches.filter { !$0.isLandForm }.map { [$0.id.uuidString, "\($0.revision)"] } }
        let scanBefore = scanLots()
        let formLotsBefore = model.batches.filter(\.isLandForm).count
        let first = try #require(await LandFormCases.create(in: model))
        let batch = try #require(model.currentBatch)
        #expect(batch.isLandForm)
        let today = Naming.batchName(for: Date())
        #expect(Naming.batchDate(from: batch.name) == Naming.batchDate(from: today), "đơn mới vào lô đơn của hôm nay")
        #expect(model.mode == .landForm)
        #expect(model.selection == .batch(batch.id))
        #expect(model.selectedCase == first)
        #expect(model.batches.filter(\.isLandForm).count <= formLotsBefore + 1)
        let scanAfter = scanLots()
        #expect(scanBefore.filter { !scanAfter.contains($0) }.isEmpty, "lô quét không bị đụng tới")
        let others = Set(batch.cases.map(\.id)).subtracting([first])
        let record = try LandFormBed.record(model, batch.id, first)
        #expect(record.form?.locality == LandFormBed.locality)
        #expect(record.form?.form.parcel.landUse == "ONT")
        #expect(record.serial == nil)
        #expect(record.serialStatus == .confirmed)
        let now = Calendar(identifier: .gregorian).dateComponents([.day, .month, .year], from: Date())
        #expect(record.form?.form.day == now.day)
        #expect(record.form?.form.year == now.year)
        #expect(record.isBlankForm, "đơn vừa tạo là đơn trống theo lõi: xuất lô bỏ qua nó")

        // Bấm Đơn mới lần nữa: đơn trống bỏ lại bị xóa, không chồng thêm dòng "Đơn chưa có tên".
        let second = try #require(await LandFormCases.create(in: model))
        #expect(model.selectedCase == second)
        try await LandFormBed.wait("dọn đơn trống") {
            model.batches.first { $0.id == batch.id }?.cases.contains { $0.id == first } == false
        }
        let onDisk = try await model.store.batch(batch.id)
        #expect(!onDisk.cases.contains { $0.id == first })
        #expect(onDisk.cases.contains { $0.id == second })

        // Đơn đã gõ (còn nằm trong nháp, chưa tới nhịp ghi) thì được ghi khi rời, không bị xóa.
        LandFormDrafts.saveDelay = .seconds(60)
        let draft = LandFormDrafts.shared.draft(batchID: batch.id, record: try LandFormBed.record(model, batch.id, second))
        draft.record.form.fullName = "Lê Văn Mẫu"
        let third = try #require(await LandFormCases.create(in: model))
        try await LandFormBed.wait("ghi đơn đã gõ") { (try? await name(model, batch.id, second)) == "Lê Văn Mẫu" }
        try await Task.sleep(for: .milliseconds(300))
        #expect(try await model.store.batch(batch.id).cases.contains { $0.id == second })

        // Đơn trống nhưng đã có trang (quét thẻ trước) cũng không bị xóa.
        let page = try ScanImport.payload(fromImage: LandFormBed.cardPhoto("MAT TRUOC"))
        model.replace(try await model.store.commit(pages: [page], to: .gt(batchID: batch.id, caseID: third)).batch)
        // Qua đúng hàm gói giao diện chính gọi.
        model.newFormCase()
        try await LandFormBed.wait("đơn mới thứ tư") { model.selectedCase != nil && model.selectedCase != third }
        let fourth = try #require(model.selectedCase)
        try await Task.sleep(for: .milliseconds(300))
        let last = try await model.store.batch(batch.id)
        #expect(last.cases.contains { $0.id == third })
        #expect(Set(last.cases.map(\.id)).subtracting(others) == [second, third, fourth])
        // Đơn mới tiếp theo vẫn vào lô đơn đang chọn.
        #expect(model.currentBatch?.id == batch.id)
    }

    // MARK: Điện thoại

    @Test func signatureAndCardsFromThePhoneBecomeFilesAndPagesOfTheCase() async throws {
        let model = try await LandFormBed.prepare()
        let batch = try await LandFormBed.formBatch(model, name: "dien-thoai")
        let id = try await LandFormBed.addCase(model, batch: batch.id)
        LandFormDrafts.saveDelay = .milliseconds(60)
        let draft = try LandFormBed.open(model, batch: batch.id, id: id)
        // Đơn đang mở sửa, như cột nhập mở sẵn đơn mới: ảnh và chữ ký điện thoại gửi đều vào đơn này.
        LandFormEditLock.shared.begin(id)
        defer { LandFormEditLock.shared.finish(id) }
        let link = LandFormLink.shared
        LandFormLink.readCardInfo = { _ in CitizenCardInfo(number: "001099000001", fullName: "Nguyễn Văn Mẫu", source: .qr) }
        defer { LandFormLink.readCardInfo = { CitizenCard.read(data: $0) } }

        let bad = await link.receive(.signature, Data("không phải ảnh".utf8))
        #expect(!bad.ok)
        #expect(try await LandFormBed.stored(model, batch.id, id).form?.signature == nil)

        let signed = await link.receive(.signature, LandFormBed.signature())
        #expect(signed.ok, "\(signed.message)")
        let withInk = try await LandFormBed.stored(model, batch.id, id)
        let inkURL = try #require(await model.store.signatureURL(batchID: batch.id, record: withInk))
        #expect(NSImage(contentsOf: inkURL) != nil, "chữ ký là file ảnh trong kho")
        #expect(inkURL.pathExtension == "png")

        let front = await link.receive(.front, LandFormBed.cardPhoto("MAT TRUOC"))
        #expect(front.ok, "\(front.message)")
        var stored = try await LandFormBed.stored(model, batch.id, id)
        #expect(stored.gtPages.count == 1)
        let frontRecord = try #require(stored.gtPages.first)
        #expect(frontRecord.originalFile != nil, "trang thẻ giữ ảnh gốc để cắt lại được")
        #expect(stored.serialStatus == .confirmed)
        let frontPage = frontRecord.id
        // Họ tên và số đọc từ thẻ được điền vào đơn (qua nháp đang mở).
        #expect(draft.record.form.fullName == "Nguyễn Văn Mẫu")
        #expect(draft.record.form.idNumber == "001099000001")
        try await LandFormBed.wait("ghi họ tên từ thẻ") { (try? await name(model, batch.id, id)) == "Nguyễn Văn Mẫu" }

        let back = await link.receive(.back, LandFormBed.cardPhoto("MAT SAU", tint: 0.85))
        #expect(back.ok, "\(back.message)")
        stored = try await LandFormBed.stored(model, batch.id, id)
        #expect(stored.gtPages.count == 2)
        let state = link.state
        #expect(state.form == id.uuidString)
        #expect(Set(state.items.keys) == ["truoc", "sau", "chu_ky"])
        #expect(state.name == "Nguyễn Văn Mẫu")
        #expect(state.number == "001099000001")

        // Người dùng sửa tên rồi mới chụp lại mặt trước: trang cũ được thay (không thêm trang thứ ba), tên đã sửa được giữ.
        draft.record.form.fullName = "Nguyễn Văn Mẫu Anh"
        LandFormLink.readCardInfo = { _ in CitizenCardInfo(number: "001099000001", fullName: "Nguyễn Văn Khác", source: .qr) }
        let again = await link.receive(.front, LandFormBed.cardPhoto("MAT TRUOC LAN HAI"))
        #expect(again.ok, "\(again.message)")
        stored = try await LandFormBed.stored(model, batch.id, id)
        #expect(stored.gtPages.count == 2)
        #expect(stored.gtPages.contains { $0.id == frontPage })
        #expect(draft.record.form.fullName == "Nguyễn Văn Mẫu Anh", "chữ người dùng đã sửa không bị thẻ đọc lại ghi đè")

        // Bỏ ảnh: trang GT của mặt đó bị xóa; bỏ chữ ký: file chữ ký bị xóa.
        let removed = await link.remove(.back)
        #expect(removed.ok)
        stored = try await LandFormBed.stored(model, batch.id, id)
        #expect(stored.gtPages.map(\.id) == [frontPage])
        #expect(link.state.items["sau"] == nil)
        let unsigned = await link.remove(.signature)
        #expect(unsigned.ok)
        #expect(try await LandFormBed.stored(model, batch.id, id).form?.signature == nil)
        #expect(!FileManager.default.fileExists(atPath: inkURL.path))
        #expect(link.state.items["chu_ky"] == nil)
    }

    @Test func aPhotoStillBeingProcessedLandsInTheCaseItWasSentFor() async throws {
        let model = try await LandFormBed.prepare()
        let batch = try await LandFormBed.formBatch(model, name: "anh-ve-muon")
        let old = try await LandFormBed.addCase(model, batch: batch.id, form: LandFormBed.filledForm())
        let next = try await LandFormBed.addCase(model, batch: batch.id, form: LandFormBed.filledForm())
        _ = try LandFormBed.open(model, batch: batch.id, id: old)
        // Hai đơn đang mở sửa: điện thoại theo đơn đang chọn (đơn đã xong thì nó chờ người kế tiếp, ca khác kiểm).
        LandFormEditLock.shared.begin(old)
        LandFormEditLock.shared.begin(next)
        defer { LandFormEditLock.shared.finish(old); LandFormEditLock.shared.finish(next) }
        let link = LandFormLink.shared
        LandFormLink.readCardInfo = { _ in nil }
        defer { LandFormLink.readCardInfo = { CitizenCard.read(data: $0) } }
        let photo = LandFormBed.cardPhoto("MAT TRUOC")
        let sending = Task { @MainActor in await link.receive(.front, photo) }
        try await LandFormBed.wait("ảnh bắt đầu xử lý") { link.isReceiving(old) }
        #expect(try LandFormBed.record(model, batch.id, old).gtPages.isEmpty,
                "ảnh phải còn đang xử lý lúc đổi hồ sơ, nếu không ca này không kiểm gì")
        // Mac sang hồ sơ khác trong lúc ảnh còn đang cắt.
        _ = try LandFormBed.open(model, batch: batch.id, id: next)
        let reply = await sending.value
        #expect(reply.ok, "\(reply.message)")
        #expect(try await LandFormBed.stored(model, batch.id, old).gtPages.count == 1, "trang vào đúng hồ sơ cũ")
        #expect(try await LandFormBed.stored(model, batch.id, next).gtPages.isEmpty, "không rơi vào hồ sơ đang chọn")
        #expect(reply.state?.form == next.uuidString, "điện thoại được báo Mac đã sang đơn khác")
        #expect(!link.isReceiving(old))
    }

    @Test func thePhoneFollowsTheSelectedFormThroughTheHub() async throws {
        let model = try await LandFormBed.prepare()
        let batch = try await LandFormBed.formBatch(model, name: "ma-don")
        // Đơn đã có chữ: đơn trống mà rời đi thì bị dọn, không còn để so.
        let first = try await LandFormBed.addCase(model, batch: batch.id, form: LandFormBed.filledForm())
        let second = try await LandFormBed.addCase(model, batch: batch.id, form: LandFormBed.filledForm())
        // Hai đơn đang mở sửa: điện thoại theo đơn đang chọn.
        LandFormEditLock.shared.begin(first)
        LandFormEditLock.shared.begin(second)
        defer { LandFormEditLock.shared.finish(first); LandFormEditLock.shared.finish(second) }
        let link = LandFormLink.shared
        let token = "ma-phien-gia"
        let hub = FormLinkHub(token: token, address: "127.0.0.1", backend: link.backend)
        func state() async throws -> FormLinkState {
            let response = await hub.handle(HTTPRequest(method: "GET", path: "/state", query: ["t": token]))
            return try JSONDecoder().decode(FormLinkState.self, from: response.body)
        }
        func upload(_ item: FormLinkItem, form: UUID, _ body: Data) async throws -> (status: Int, reply: FormLinkReply) {
            let request = HTTPRequest(method: "POST", path: "/upload", query: ["t": token, "item": item.rawValue, "form": form.uuidString],
                                      body: body)
            let response = await hub.handle(request)
            return (response.status, try JSONDecoder().decode(FormLinkReply.self, from: response.body))
        }

        model.selectedCase = first
        #expect(try await state().form == first.uuidString)
        model.selectedCase = second
        #expect(try await state().form == second.uuidString)
        // Điện thoại còn tưởng đang ở đơn trước: ảnh bị từ chối, không rơi vào đơn nào.
        let stale = try await upload(.signature, form: first, LandFormBed.signature())
        #expect(stale.status == 409)
        #expect(!stale.reply.ok)
        #expect(try await LandFormBed.stored(model, batch.id, first).form?.signature == nil)
        #expect(try await LandFormBed.stored(model, batch.id, second).form?.signature == nil)
        // Đúng đơn đang mở: nhận.
        let fresh = try await upload(.signature, form: second, LandFormBed.signature())
        #expect(fresh.status == 200)
        #expect(fresh.reply.ok)
        #expect(try await LandFormBed.stored(model, batch.id, second).form?.signature != nil)
        #expect(fresh.reply.state?.items["chu_ky"] != nil)
        // Không chọn hồ sơ đơn nào: điện thoại chờ người kế tiếp (ảnh đầu mở đơn mới); ảnh mang mã đơn cũ vẫn bị từ chối.
        model.selectedCase = nil
        let waiting = try await state()
        #expect(waiting.form == FormLinkState.nextForm && waiting.next)
        let none = try await upload(.signature, form: second, LandFormBed.signature())
        #expect(none.status == 409)
    }

    // MARK: Bản dựng

    @Test func theComposedDocumentFollowsTheStoredFormSignatureAndCards() async throws {
        let model = try await LandFormBed.prepare()
        let batch = try await LandFormBed.formBatch(model, name: "ban-dung")
        let id = try await LandFormBed.addCase(model, batch: batch.id, form: LandFormBed.filledForm())
        model.selectedCase = id
        var record = try LandFormBed.record(model, batch.id, id)
        let plain = try #require(await LandFormDocuments.document(batchID: batch.id, record: record, withCards: false))
        #expect(plain.pageCount == 1)
        let text = plain.string ?? ""
        #expect(text.contains("ĐƠN ĐĂNG KÝ ĐẤT ĐAI"))
        #expect(text.contains("NGUYỄN VĂN MẪU"))
        #expect(text.contains("Kính gửi: Ủy ban nhân dân xã Mẫu Sơn"))
        let plainData = try #require(await LandFormDocuments.pdf(batchID: batch.id, record: record, withCards: false))
        // Chưa có thẻ thì bản in kèm thẻ cũng chỉ là tờ đơn.
        let noCards = try #require(await LandFormDocuments.document(batchID: batch.id, record: record, withCards: true))
        #expect(noCards.pageCount == 1)

        let link = LandFormLink.shared
        LandFormLink.readCardInfo = { _ in nil }
        defer { LandFormLink.readCardInfo = { CitizenCard.read(data: $0) } }
        let target = LandFormLink.Target(batchID: batch.id, caseID: id)
        for (item, data) in [(FormLinkItem.signature, LandFormBed.signature()), (.front, LandFormBed.cardPhoto("MAT TRUOC")),
                             (.back, LandFormBed.cardPhoto("MAT SAU", tint: 0.85))] {
            let reply = await link.receive(item, data, for: target)
            #expect(reply.ok, "\(item.title): \(reply.message)")
        }
        record = try LandFormBed.record(model, batch.id, id)
        #expect(LandFormDocuments.cardPages(of: record).count == 2)
        let signedData = try #require(await LandFormDocuments.pdf(batchID: batch.id, record: record, withCards: false))
        #expect(signedData.count > plainData.count,
                "bản có chữ ký phải mang thêm ảnh chữ ký (không ký \(plainData.count) byte, có ký \(signedData.count) byte, file chữ ký \(record.form?.signature ?? "không có"))")
        #expect(PDFDocument(data: signedData)?.pageCount == 1)
        let printed = try #require(await LandFormDocuments.document(batchID: batch.id, record: record, withCards: true))
        #expect(printed.pageCount == 2, "bản in: tờ đơn và một trang hai mặt thẻ")
        // Cùng hồ sơ, chưa đổi gì: lấy lại đúng bản đã dựng.
        let again = try #require(await LandFormDocuments.pdf(batchID: batch.id, record: record, withCards: false))
        #expect(again == signedData)

        // Đơn đổi thì bản dựng đổi theo.
        var form = try #require(record.form)
        form.form.fullName = "Trần Thị Mẫu"
        model.replace(try await model.store.setForm(batchID: batch.id, caseID: id, form: form))
        record = try LandFormBed.record(model, batch.id, id)
        let renamed = try #require(await LandFormDocuments.document(batchID: batch.id, record: record, withCards: false))
        #expect(renamed.string?.contains("TRẦN THỊ MẪU") == true)

        // Chữ gõ trùng dấu ô giữ chỗ của mẫu: không dựng được, có lý do để hiện.
        form.form.fullName = "Trần {{Thị}} Mẫu"
        model.replace(try await model.store.setForm(batchID: batch.id, caseID: id, form: form))
        record = try LandFormBed.record(model, batch.id, id)
        let broken = await LandFormDocuments.document(batchID: batch.id, record: record, withCards: false)
        #expect(broken == nil)
        #expect(LandFormDocuments.problem(for: id) != nil)
        // Hồ sơ quét (không có đơn) không có bản dựng.
        let scan = await LandFormDocuments.document(batchID: batch.id, record: CaseRecord(), withCards: false)
        #expect(scan == nil)
    }

    // MARK: Địa bàn

    @Test func declaringTheCommuneCodeReachesEveryFormStillMissingIt() async throws {
        let model = try await LandFormBed.prepare()
        // Địa bàn mới chỉ có tên (như đơn nhập từ file): các đơn chưa có mã.
        var nameOnly = LandFormBed.locality
        nameOnly.communeCode = ""
        nameOnly.hamlets = []
        LandFormMemory.shared.upsert(nameOnly)
        let batch = try await LandFormBed.formBatch(model, name: "ma-xa")
        var form = LandFormBed.filledForm()
        form.locality = nameOnly
        form.hamlet = ""
        let waiting = try await LandFormBed.addCase(model, batch: batch.id, form: form)
        let other = try await LandFormBed.addCase(model, batch: batch.id, form: form)
        // Một đơn của địa bàn khác đã có mã riêng: không được đổi.
        var foreign = LandFormBed.filledForm()
        foreign.locality = LandLocality(level: .ward, name: "Mẫu Giang", province: "Tỉnh Mẫu", communeCode: "04321")
        let kept = try await LandFormBed.addCase(model, batch: batch.id, form: foreign)
        #expect(try LandFormBed.record(model, batch.id, waiting).form?.code == nil)

        LandFormDrafts.saveDelay = .milliseconds(60)
        let draft = try LandFormBed.open(model, batch: batch.id, id: waiting)
        // Người dùng bấm bút, khai mã xã và danh sách thôn, bấm Lưu.
        LandFormMemory.shared.upsert(LandFormBed.locality)
        draft.chooseLocality(LandFormBed.locality)
        await LandFormCases.spread(LandFormBed.locality, in: model)
        await LandFormDrafts.flush()
        let first = try await LandFormBed.stored(model, batch.id, waiting)
        #expect(first.form?.code == "CHUACOGIAY_01234_45_123")
        let second = try await LandFormBed.stored(model, batch.id, other)
        // Hai đơn chép cùng một bản nên cùng thửa: đơn sau mang " (2)" (đất chia cho hai người, xem `sameParcelNumber`).
        #expect(second.form?.code == "CHUACOGIAY_01234_45_123 (2)")
        #expect(second.form?.hamlet == "Đồng Mẫu", "thôn đoán theo địa chỉ thửa khi địa bàn có danh sách thôn")
        #expect(second.form?.isReady == true)
        let untouched = try await LandFormBed.stored(model, batch.id, kept)
        #expect(untouched.form?.locality?.communeCode == "04321")
    }
}
