import Foundation
import Testing
@testable import SmartDocCore

/// Chuyển hồ sơ sang lô khác (đơn làm nhầm vào lô hôm qua): hồ sơ sang đủ trang, ảnh gốc, chữ ký; lô cũ không còn gì của
/// nó; app chết ở giữa không làm mất hồ sơ, và chuyển lại thì gọn về một bản.
@Suite struct CaseMoveTests {
    private struct Bed {
        let store: BatchStore
        let root: URL
        let yesterday: Batch
        let today: Batch
    }

    private func bed(kind: BatchKind? = .landForm) async throws -> Bed {
        let root = try LandFormLot.tempDir()
        let store = try BatchStore(root: root)
        let yesterday = try await store.createBatch(name: "12.11.26", kind: kind)
        let today = try await store.createBatch(name: "13.11.26", kind: kind)
        return Bed(store: store, root: root, yesterday: yesterday, today: today)
    }

    /// Đơn đã gõ, có hai trang GT (một trang kèm ảnh gốc) và chữ ký.
    private func signedForm(in bed: Bed, batchID: UUID, sheet: String = "75", number: String = "516") async throws -> UUID {
        let (_, id) = try await bed.store.addFormCase(batchID: batchID, form: LandFormLot.record(sheet: sheet, number: number))
        _ = try await bed.store.addPages(batchID: batchID, caseID: id, kind: .gt,
                                         images: [LandFormLot.page(original: true), LandFormLot.page(gray: 0.8)])
        _ = try await bed.store.setSignature(batchID: batchID, caseID: id, png: LandFormLot.signature())
        return id
    }

    @Test func aFormMovesWithItsPagesOriginalsAndSignature() async throws {
        let bed = try await bed()
        let id = try await signedForm(in: bed, batchID: bed.yesterday.id)
        let stay = try await bed.store.addFormCase(batchID: bed.yesterday.id, form: LandFormLot.record(number: "9")).1
        let before = try await bed.store.batch(bed.yesterday.id)
        let record = try #require(before.cases.first { $0.id == id })
        #expect(record.allFiles.count == 4, "hai trang GT, một ảnh gốc, một chữ ký")
        let sourceFiles = try LandFormLot.pageFiles(bed.root, bed.yesterday.id)
        let targetBefore = try await bed.store.batch(bed.today.id)

        let (source, target) = try await bed.store.moveCases(fromBatch: bed.yesterday.id, caseIDs: [id], toBatch: bed.today.id)

        #expect(source.cases.map(\.id) == [stay], "lô cũ chỉ còn đơn không chuyển")
        let moved = try #require(target.cases.first { $0.id == id })
        #expect(moved == record, "đơn sang nguyên vẹn: id, ngày tạo, ô đã gõ, trang, chữ ký")
        #expect(target.revision > targetBefore.revision && source.revision > before.revision, "cả hai lô phải xuất lại")
        // File của đơn có ở lô mới, đúng nội dung; lô cũ không còn file nào của nó.
        let targetFiles = try LandFormLot.pageFiles(bed.root, bed.today.id)
        #expect(Set(record.allFiles).isSubset(of: targetFiles))
        let left = try LandFormLot.pageFiles(bed.root, bed.yesterday.id)
        #expect(left.isDisjoint(with: record.allFiles))
        #expect(left == sourceFiles.subtracting(record.allFiles))
        for page in record.gtPages {
            let old = try Data(contentsOf: bed.root.appendingPathComponent(bed.today.id.uuidString).appendingPathComponent("pages")
                .appendingPathComponent(page.file))
            #expect(!old.isEmpty)
        }
        let signature = try #require(await bed.store.signatureURL(batchID: bed.today.id, record: moved))
        #expect(try Data(contentsOf: signature).count > 0)
        // Mở lại kho: hai lô đọc được, đơn chỉ ở lô mới, không file nào bị dọn nhầm.
        let reopened = await (try BatchStore(root: bed.root)).loadAll()
        #expect(reopened.damaged.isEmpty)
        let lots = Dictionary(uniqueKeysWithValues: reopened.batches.map { ($0.id, $0) })
        #expect(lots[bed.yesterday.id]?.cases.contains { $0.id == id } == false)
        #expect(lots[bed.today.id]?.cases.contains { $0.id == id } == true)
        #expect(try LandFormLot.pageFiles(bed.root, bed.today.id) == targetFiles)
    }

    @Test func aFormForTheSameParcelIsNumberedInItsNewLot() async throws {
        let bed = try await bed()
        _ = try await bed.store.addFormCase(batchID: bed.today.id, form: LandFormLot.record(sheet: "75", number: "516"))
        let id = try await bed.store.addFormCase(batchID: bed.yesterday.id, form: LandFormLot.record(sheet: "75", number: "516")).1
        let code = try #require(try await bed.store.batch(bed.yesterday.id).cases.first?.form?.code)
        #expect(!code.hasSuffix(")"), "một mình trong lô cũ thì chưa có số")
        let (_, target) = try await bed.store.moveCases(fromBatch: bed.yesterday.id, caseIDs: [id], toBatch: bed.today.id)
        #expect(target.cases.first { $0.id == id }?.form?.code == "\(code) (2)", "đơn chia đất thứ hai trong lô mới mã (2)")
    }

    @Test func movesBetweenKindsOrIntoTheSameLotAreRefused() async throws {
        let bed = try await bed()
        let id = try await signedForm(in: bed, batchID: bed.yesterday.id)
        let scans = try await bed.store.createBatch(name: "13.11.26", kind: nil)
        await #expect(throws: SmartDocError.moveToOtherKind(form: true)) {
            try await bed.store.moveCases(fromBatch: bed.yesterday.id, caseIDs: [id], toBatch: scans.id)
        }
        await #expect(throws: SmartDocError.moveToSameBatch) {
            try await bed.store.moveCases(fromBatch: bed.yesterday.id, caseIDs: [id], toBatch: bed.yesterday.id)
        }
        await #expect(throws: SmartDocError.caseNotFound) {
            try await bed.store.moveCases(fromBatch: bed.yesterday.id, caseIDs: [UUID()], toBatch: bed.today.id)
        }
        #expect(try await bed.store.batch(bed.yesterday.id).cases.map(\.id) == [id])
        #expect(try LandFormLot.pageFiles(bed.root, scans.id).isEmpty)
    }

    @Test func aScanWhoseSerialIsTakenInTheTargetStaysPut() async throws {
        let bed = try await bed(kind: nil)
        let serial = try #require(Serial("CU 677061"))
        let (_, taken) = try await bed.store.addPages(batchID: bed.today.id, caseID: nil, kind: .gcn, images: [LandFormLot.page()])
        _ = try await bed.store.setSerial(batchID: bed.today.id, caseID: taken, serial: serial, status: .confirmed)
        let (_, id) = try await bed.store.addPages(batchID: bed.yesterday.id, caseID: nil, kind: .gcn, images: [LandFormLot.page()])
        _ = try await bed.store.setSerial(batchID: bed.yesterday.id, caseID: id, serial: serial, status: .confirmed)
        let (_, free) = try await bed.store.addPages(batchID: bed.yesterday.id, caseID: nil, kind: .gcn, images: [LandFormLot.page()])
        let targetFiles = try LandFormLot.pageFiles(bed.root, bed.today.id)

        await #expect(throws: SmartDocError.duplicateSerial(serial.description)) {
            try await bed.store.moveCases(fromBatch: bed.yesterday.id, caseIDs: [id, free], toBatch: bed.today.id)
        }
        #expect(Set(try await bed.store.batch(bed.yesterday.id).cases.map(\.id)) == [id, free], "từ chối thì không chuyển gì")
        #expect(try LandFormLot.pageFiles(bed.root, bed.today.id) == targetFiles)
        // Hồ sơ không trùng seri thì chuyển được.
        let (_, target) = try await bed.store.moveCases(fromBatch: bed.yesterday.id, caseIDs: [free], toBatch: bed.today.id)
        #expect(Set(target.cases.map(\.id)) == [taken, free])
    }

    /// App chết sau khi chép file, trước khi ghi lô đích: không lô nào đổi; file chép dở là mồ côi, mở lại thì dọn; chuyển
    /// lại vẫn được.
    @Test func dyingBeforeTheTargetIsWrittenChangesNothing() async throws {
        let bed = try await bed()
        let id = try await signedForm(in: bed, batchID: bed.yesterday.id)
        await bed.store.setFaultInjector { point in if point == "afterMoveStaging" { throw SmartDocError.storageFull } }
        await #expect(throws: SmartDocError.storageFull) {
            try await bed.store.moveCases(fromBatch: bed.yesterday.id, caseIDs: [id], toBatch: bed.today.id)
        }
        await bed.store.setFaultInjector(nil)
        #expect(try await bed.store.batch(bed.yesterday.id).cases.map(\.id) == [id])
        #expect(try await bed.store.batch(bed.today.id).cases.isEmpty)
        let (_, target) = try await bed.store.moveCases(fromBatch: bed.yesterday.id, caseIDs: [id], toBatch: bed.today.id)
        #expect(target.cases.map(\.id) == [id])
    }

    /// App chết giữa hai lần ghi manifest: đơn có ở cả hai lô, mỗi bên đủ file; chuyển lại thì chỉ bỏ bản ở lô cũ.
    @Test func dyingBetweenTheTwoWritesKeepsTheFormAndARetryTidiesUp() async throws {
        let bed = try await bed()
        let id = try await signedForm(in: bed, batchID: bed.yesterday.id)
        let record = try #require(try await bed.store.batch(bed.yesterday.id).cases.first)
        await bed.store.setFaultInjector { point in if point == "afterMoveTarget" { throw SmartDocError.storageFull } }
        await #expect(throws: SmartDocError.storageFull) {
            try await bed.store.moveCases(fromBatch: bed.yesterday.id, caseIDs: [id], toBatch: bed.today.id)
        }
        await bed.store.setFaultInjector(nil)
        let reopened = try BatchStore(root: bed.root)
        let lots = await reopened.loadAll().batches
        #expect(lots.filter { $0.cases.contains { $0.id == id } }.count == 2, "không mất đơn: có ở cả hai lô")
        #expect(Set(record.allFiles).isSubset(of: try LandFormLot.pageFiles(bed.root, bed.yesterday.id)))
        #expect(Set(record.allFiles).isSubset(of: try LandFormLot.pageFiles(bed.root, bed.today.id)))

        let (source, target) = try await reopened.moveCases(fromBatch: bed.yesterday.id, caseIDs: [id], toBatch: bed.today.id)
        #expect(source.cases.isEmpty)
        #expect(target.cases.map(\.id) == [id])
        #expect(try LandFormLot.pageFiles(bed.root, bed.yesterday.id).isDisjoint(with: record.allFiles))
        #expect(Set(record.allFiles).isSubset(of: try LandFormLot.pageFiles(bed.root, bed.today.id)))
    }
}
