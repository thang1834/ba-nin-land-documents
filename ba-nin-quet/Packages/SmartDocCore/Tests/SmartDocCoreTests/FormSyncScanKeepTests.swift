import Foundation
import Testing
@testable import SmartDocCore

/// Lô quét: Mac là kho chính. Xóa trên iPhone chỉ xóa ở iPhone; iPhone chỉ giữ lô quét hôm nay. Lô đơn vẫn đồng bộ hai chiều.
/// Mọi dữ liệu là hư cấu (`LandFormLot`).
extension FormSyncTests {
    private static var tomorrow: Date { Date().addingTimeInterval(86400) }

    private static func ids(_ store: BatchStore, _ id: UUID) async throws -> [UUID] {
        try await store.batch(id).cases.map(\.id)
    }

    @Test("Xóa lô quét trên iPhone: Mac giữ, iPhone không tải lại kể cả khi Mac sửa lô")
    @MainActor
    func phoneDeletingScanLotKeepsItOnMac() async throws {
        let pair = try Pair()
        let scan = try await Self.scanLot(in: pair.mac, name: "14.11.26")
        _ = try await pair.sync()
        #expect(try await pair.phone.batch(scan.id).cases.count == 2)

        try await pair.phone.deleteBatch(scan.id)
        let report = try await pair.sync()
        #expect(report.changedThere == 0)
        #expect(try await pair.mac.batch(scan.id).cases.count == 2, "Mac giữ nguyên")
        #expect(await pair.phone.loadAll().batches.isEmpty)

        _ = try await pair.mac.addPages(batchID: scan.id, caseID: nil, kind: .gt, images: [LandFormLot.page(gray: 0.3)])
        _ = try await pair.sync()
        #expect(await pair.phone.loadAll().batches.isEmpty, "không tải lại lô đã xóa")
        #expect(try await pair.mac.batch(scan.id).cases.count == 3)
    }

    @Test("Xóa hồ sơ quét trên iPhone: Mac giữ đúng chỗ, sửa khác vẫn lên Mac, Mac sửa hồ sơ đó cũng không tải lại")
    @MainActor
    func phoneDeletingScanCaseKeepsItOnMac() async throws {
        let pair = try Pair()
        let scan = try await Self.scanLot(in: pair.mac, name: "14.11.26")
        _ = try await pair.mac.addPages(batchID: scan.id, caseID: nil, kind: .gt, images: [LandFormLot.page(gray: 0.2)])
        _ = try await pair.sync()
        let all = try await Self.ids(pair.mac, scan.id)
        #expect(all.count == 3)
        #expect(try await Self.ids(pair.phone, scan.id) == all)

        // iPhone xóa hồ sơ đầu: chỉ mất ở iPhone.
        _ = try await pair.phone.deleteCase(batchID: scan.id, caseID: all[0])
        _ = try await pair.sync()
        #expect(try await Self.ids(pair.mac, scan.id) == all)
        #expect(try await Self.ids(pair.phone, scan.id) == Array(all.dropFirst()))

        // iPhone sửa hồ sơ khác: Mac nhận, hồ sơ iPhone đã xóa vẫn đứng đầu trên Mac.
        _ = try await pair.phone.setSerial(batchID: scan.id, caseID: all[1], serial: Serial("AB 123456"), status: .confirmed)
        let sent = try await pair.sync()
        #expect(sent.changedThere == 1)
        let mac = try await pair.mac.batch(scan.id)
        #expect(mac.cases.map(\.id) == all)
        #expect(mac.cases[1].serial == Serial("AB 123456"))

        // Mac sửa hồ sơ iPhone đã xóa: iPhone vẫn không có nó.
        _ = try await pair.mac.setSerial(batchID: scan.id, caseID: all[0], serial: Serial("AB 654321"), status: .confirmed)
        _ = try await pair.sync()
        #expect(try await Self.ids(pair.phone, scan.id) == Array(all.dropFirst()))
        #expect(try await pair.mac.batch(scan.id).cases.first?.serial == Serial("AB 654321"))
    }

    @Test("Xóa trên Mac thì iPhone vẫn xóa theo")
    @MainActor
    func macDeletingStillDeletesOnPhone() async throws {
        let pair = try Pair()
        let scan = try await Self.scanLot(in: pair.mac, name: "14.11.26")
        _ = try await pair.sync()
        let all = try await Self.ids(pair.mac, scan.id)
        _ = try await pair.mac.deleteCase(batchID: scan.id, caseID: all[0])
        _ = try await pair.sync()
        #expect(try await Self.ids(pair.phone, scan.id) == [all[1]])
        try await pair.mac.deleteBatch(scan.id)
        let report = try await pair.sync()
        #expect(report.removedHere == [scan.id])
        #expect(await pair.phone.loadAll().batches.isEmpty)
    }

    @Test("Lô quét ngày cũ: iPhone bỏ khi Mac đã đủ, giữ khi còn thay đổi chưa gửi; không tải lô cũ của Mac")
    @MainActor
    func oldScanLotsLeaveThePhoneOnceTheMacHasThem() async throws {
        let pair = try Pair()
        let phoneLot = try await Self.scanLot(in: pair.phone, name: "14.11.26")
        let macOnly = try await Self.scanLot(in: pair.mac, name: "14.11.26-mac", gray: 0.3)
        // Hôm sau: lô của iPhone chưa lên Mac lần nào thì giữ và gửi lên; lô chỉ có ở Mac (đã là ngày cũ) không tải về.
        var report = try await pair.sync(now: Self.tomorrow)
        #expect(report.removedHere.isEmpty)
        #expect(try await pair.mac.batch(phoneLot.id).cases.count == 2)
        #expect(await pair.phone.loadAll().batches.map(\.id) == [phoneLot.id])
        _ = macOnly

        // iPhone thêm trang sau lần đồng bộ: chưa bỏ, gửi trang mới lên trước.
        _ = try await pair.phone.addPages(batchID: phoneLot.id, caseID: nil, kind: .gt, images: [LandFormLot.page(gray: 0.1)])
        report = try await pair.sync(now: Self.tomorrow)
        #expect(report.removedHere.isEmpty)
        #expect(try await pair.mac.batch(phoneLot.id).cases.count == 3)

        // Mac đã đủ: lần sau bỏ khỏi iPhone, Mac giữ, và không tải lại.
        report = try await pair.sync(now: Self.tomorrow)
        #expect(report.removedHere == [phoneLot.id])
        #expect(await pair.phone.loadAll().batches.isEmpty)
        #expect(try await pair.mac.batch(phoneLot.id).cases.count == 3)
        #expect(try await pair.sync(now: Self.tomorrow).removedHere.isEmpty)
        #expect(await pair.phone.loadAll().batches.isEmpty)
    }

    @Test("Lô quét hôm nay ở lại iPhone; lô đơn không bỏ theo ngày")
    @MainActor
    func todayScanAndFormLotsStay() async throws {
        let pair = try Pair()
        let scan = try await Self.scanLot(in: pair.phone, name: "14.11.26")
        let (forms, _) = try await Self.lot(in: pair.phone, people: ["Đơn Mẫu"])
        _ = try await pair.sync()
        #expect(try await pair.sync().removedHere.isEmpty)
        #expect(Set(await pair.phone.loadAll().batches.map(\.id)) == [scan.id, forms.id])
        // Hôm sau: lô quét đi, lô đơn ở lại.
        let report = try await pair.sync(now: Self.tomorrow)
        #expect(report.removedHere == [scan.id])
        #expect(await pair.phone.loadAll().batches.map(\.id) == [forms.id])
    }

    @Test("Xóa lô quét hôm nay trên iPhone rồi chụp tiếp: lô mới gộp vào lô của Mac, hồ sơ cũ không về iPhone")
    @MainActor
    func reshootingAfterDeletingTodaysLotFoldsBack() async throws {
        let pair = try Pair()
        let scan = try await Self.scanLot(in: pair.mac, name: "14.11.26")
        _ = try await pair.sync()
        let old = try await Self.ids(pair.mac, scan.id)
        try await pair.phone.deleteBatch(scan.id)
        _ = try await pair.sync()

        let again = try await Self.scanLot(in: pair.phone, name: "14.11.26", gray: 0.9)
        let fresh = try await Self.ids(pair.phone, again.id)
        let report = try await pair.sync()
        #expect(report.moved == [again.id: scan.id])
        #expect(try await Self.ids(pair.phone, scan.id) == fresh)
        #expect(Set(try await Self.ids(pair.mac, scan.id)) == Set(old + fresh))
    }

    @Test("Chen lại hồ sơ ẩn đúng chỗ cũ trên Mac")
    func restoringHiddenKeepsMacOrder() {
        let a = CaseRecord(), b = CaseRecord(), c = CaseRecord(), d = CaseRecord()
        var mac = Batch(name: "14.11.26")
        mac.cases = [a, b, c]
        let merged = FormSyncContent(id: mac.id, name: mac.name, kind: nil, createdAt: mac.createdAt, cases: [b, d])
        let restored = FormSyncClient.restoring([a.id, c.id], into: merged, from: mac)
        #expect(restored.cases.map(\.id) == [a.id, b.id, c.id, d.id])
        #expect(FormSyncClient.restoring([], into: merged, from: mac) == merged)
    }
}
