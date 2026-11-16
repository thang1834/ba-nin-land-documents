import Foundation
import Testing
@testable import SmartDocCore

/// Lô quét: Mac là kho chính, giữ tất cả. iPhone chỉ giữ lô quét hôm nay và lô đó luôn đúng như Mac: xóa trên iPhone không
/// xóa trên Mac, lần đồng bộ sau tải về lại. Lô đơn vẫn đồng bộ hai chiều. Mọi dữ liệu là hư cấu (`LandFormLot`).
extension FormSyncTests {
    private static var tomorrow: Date { Date().addingTimeInterval(86400) }

    private static func ids(_ store: BatchStore, _ id: UUID) async throws -> [UUID] {
        try await store.batch(id).cases.map(\.id)
    }

    @Test("Xóa lô quét hôm nay trên iPhone: Mac giữ, lần đồng bộ sau iPhone có lại đúng như Mac")
    @MainActor
    func phoneDeletingTodaysScanLotGetsItBack() async throws {
        let pair = try Pair()
        let scan = try await Self.scanLot(in: pair.mac, name: "14.11.26")
        _ = try await pair.sync()
        let all = try await Self.ids(pair.mac, scan.id)
        #expect(try await Self.ids(pair.phone, scan.id) == all)

        try await pair.phone.deleteBatch(scan.id)
        let report = try await pair.sync()
        #expect(report.changedThere == 0)
        #expect(try await Self.ids(pair.mac, scan.id) == all, "Mac giữ nguyên")
        #expect(try await pair.phone.batch(scan.id).cases == pair.mac.batch(scan.id).cases, "iPhone có lại lô")

        _ = try await pair.mac.addPages(batchID: scan.id, caseID: nil, kind: .gt, images: [LandFormLot.page(gray: 0.3)])
        _ = try await pair.sync()
        #expect(try await pair.mac.batch(scan.id).cases.count == 3)
        #expect(try await pair.phone.batch(scan.id).cases == pair.mac.batch(scan.id).cases)
        #expect(await Self.filesPresent(pair.phone, try await pair.phone.batch(scan.id), originals: false))
    }

    @Test("Xóa hồ sơ quét hôm nay trên iPhone: Mac giữ, hồ sơ về lại đúng chỗ; sửa khác vẫn lên Mac")
    @MainActor
    func phoneDeletingTodaysScanCaseGetsItBack() async throws {
        let pair = try Pair()
        let scan = try await Self.scanLot(in: pair.mac, name: "14.11.26")
        _ = try await pair.mac.addPages(batchID: scan.id, caseID: nil, kind: .gt, images: [LandFormLot.page(gray: 0.2)])
        _ = try await pair.sync()
        let all = try await Self.ids(pair.mac, scan.id)
        #expect(all.count == 3)
        #expect(try await Self.ids(pair.phone, scan.id) == all)

        // iPhone xóa hồ sơ giữa và sửa hồ sơ cuối: Mac không mất gì, nhận bản sửa; iPhone có lại hồ sơ đã xóa.
        _ = try await pair.phone.deleteCase(batchID: scan.id, caseID: all[1])
        _ = try await pair.phone.setSerial(batchID: scan.id, caseID: all[2], serial: Serial("AB 123456"), status: .confirmed)
        _ = try await pair.sync()
        let mac = try await pair.mac.batch(scan.id)
        #expect(mac.cases.map(\.id) == all)
        #expect(mac.cases[2].serial == Serial("AB 123456"))
        #expect(try await pair.phone.batch(scan.id).cases == mac.cases)
        #expect(await Self.filesPresent(pair.phone, try await pair.phone.batch(scan.id), originals: false))
        #expect(try await pair.sync().isEmpty)
    }

    @Test("Ghi nhớ của bản cũ (hồ sơ ẩn, lô đã bỏ) ở lô hôm nay: tải về lại, Mac không đổi")
    @MainActor
    func oldHiddenMarksOnTodaysLotAreForgotten() async throws {
        let pair = try Pair()
        let scan = try await Self.scanLot(in: pair.mac, name: "14.11.26")
        let other = try await Self.scanLot(in: pair.mac, name: "14.11.26-2", gray: 0.4)
        _ = try await pair.sync()
        let all = try await Self.ids(pair.mac, scan.id)

        // Như bản trước: iPhone xóa hồ sơ đầu của lô này và cả lô kia, ghi nhớ giữ chúng là ẩn / đã bỏ.
        _ = try await pair.phone.deleteCase(batchID: scan.id, caseID: all[0])
        try await pair.phone.deleteBatch(other.id)
        var base = await pair.client.loadBase(pair.hub.device)
        var entry = try #require(base[scan.id])
        entry.local[all[0].uuidString] = nil
        entry.remote[all[0].uuidString] = nil
        entry.hidden = [all[0].uuidString]
        base[scan.id] = entry
        var gone = try #require(base[other.id])
        gone.drop()
        base[other.id] = gone
        let url = await pair.client.ledgerDirectory.appendingPathComponent("base-\(pair.hub.device.uuidString).json")
        try FormSync.encoder.encode(base).write(to: url)

        let report = try await pair.sync()
        #expect(report.changedThere == 0)
        #expect(try await pair.phone.batch(scan.id).cases == pair.mac.batch(scan.id).cases)
        #expect(try await pair.phone.batch(other.id).cases == pair.mac.batch(other.id).cases)
        #expect(try await Self.ids(pair.mac, scan.id) == all)
        let after = await pair.client.loadBase(pair.hub.device)
        #expect(after[scan.id]?.hidden == nil)
        #expect(after[other.id]?.isDropped == false)
    }

    @Test("Lô quét ngày cũ còn trên iPhone mà iPhone xóa bớt: Mac giữ, không tải lại, rồi bỏ khỏi iPhone")
    @MainActor
    func phoneDeletingInOldScanLotKeepsItOnMacOnly() async throws {
        let pair = try Pair()
        let scan = try await Self.scanLot(in: pair.mac, name: "14.11.26")
        _ = try await pair.sync()
        let all = try await Self.ids(pair.mac, scan.id)

        _ = try await pair.phone.deleteCase(batchID: scan.id, caseID: all[0])
        var report = try await pair.sync(now: Self.tomorrow)
        #expect(report.changedThere == 0)
        #expect(try await Self.ids(pair.mac, scan.id) == all)
        #expect(try await Self.ids(pair.phone, scan.id) == [all[1]])

        report = try await pair.sync(now: Self.tomorrow)
        #expect(report.removedHere == [scan.id])
        #expect(await pair.phone.loadAll().batches.isEmpty)
        #expect(try await Self.ids(pair.mac, scan.id) == all)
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

    @Test("Xóa lô quét hôm nay trên iPhone rồi chụp tiếp: lô mới gộp vào lô của Mac, hồ sơ cũ về lại iPhone")
    @MainActor
    func reshootingAfterDeletingTodaysLotFoldsBack() async throws {
        let pair = try Pair()
        let scan = try await Self.scanLot(in: pair.mac, name: "14.11.26")
        _ = try await pair.sync()
        let old = try await Self.ids(pair.mac, scan.id)
        try await pair.phone.deleteBatch(scan.id)

        let again = try await Self.scanLot(in: pair.phone, name: "14.11.26", gray: 0.9)
        let fresh = try await Self.ids(pair.phone, again.id)
        let report = try await pair.sync()
        #expect(report.moved == [again.id: scan.id])
        #expect(try await Self.ids(pair.mac, scan.id) == old + fresh)
        #expect(try await pair.phone.batch(scan.id).cases == pair.mac.batch(scan.id).cases)
        #expect(try await pair.sync().isEmpty)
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
