import Foundation
import Testing
@testable import SmartDocCore

/// Nút giữ một bản của hồ sơ trùng seri trên iPhone: bản bỏ đi Mac xóa theo, khác xóa thường (Mac giữ, lô hôm nay tải về
/// lại). Mọi dữ liệu là hư cấu (`LandFormLot`).
extension FormSyncTests {
    private static let serial = Serial("DO 634112")

    /// Lô quét hôm nay có hai hồ sơ cùng seri trên cả hai máy: Mac đặt tên hồ sơ đầu, iPhone đặt cùng tên cho hồ sơ sau
    /// trước khi biết (như hai máy cùng chụp một GCN), đồng bộ gộp cả hai.
    @MainActor
    private static func duplicatePair() async throws -> (pair: Pair, batch: UUID, cases: [UUID]) {
        let pair = try Pair()
        let scan = try await scanLot(in: pair.mac, name: "17.11.26")
        _ = try await pair.sync()
        let ids = try await pair.mac.batch(scan.id).cases.map(\.id)
        _ = try await pair.mac.setSerial(batchID: scan.id, caseID: ids[0], serial: serial, status: .auto)
        _ = try await pair.phone.setSerial(batchID: scan.id, caseID: ids[1], serial: serial, status: .auto)
        _ = try await pair.sync()
        let mac = try await pair.mac.batch(scan.id)
        #expect(SerialDuplicates.group(of: ids[0], in: mac)?.map(\.id) == ids)
        #expect(try await pair.phone.batch(scan.id).cases == mac.cases)
        return (pair, scan.id, ids)
    }

    @Test("Giữ một bản trên iPhone: Mac xóa bản kia (cất thùng rác), hết trùng ở cả hai máy, thôi nhớ")
    @MainActor
    func keepingOneDuplicateRemovesTheOtherOnTheMac() async throws {
        let (pair, batch, ids) = try await Self.duplicatePair()
        try await pair.client.removeOnMac(batchID: batch, caseIDs: [ids[1]])
        _ = try await pair.phone.deleteCase(batchID: batch, caseID: ids[1])

        let report = try await pair.sync()
        #expect(report.changedThere == 1)
        #expect(try await pair.mac.batch(batch).cases.map(\.id) == [ids[0]])
        #expect(try await pair.phone.batch(batch).cases == pair.mac.batch(batch).cases)
        #expect(SerialDuplicates.groups(in: try await pair.mac.batch(batch)).isEmpty)
        #expect(await pair.client.loadRemovals().isEmpty)
        let trash = try FileManager.default.contentsOfDirectory(at: pair.mac.syncTrashRoot, includingPropertiesForKeys: nil)
        #expect(!trash.isEmpty, "Mac cất bản cũ của lô")
        #expect(try await pair.sync().isEmpty)
    }

    @Test("Bản chụp lặp chờ xác nhận (số gợi ý trùng): giữ bản nào trên iPhone thì Mac cũng xóa bản kia")
    @MainActor
    func suggestedDuplicateIsRemovedOnTheMacToo() async throws {
        for keepSuggested in [false, true] {
            let pair = try Pair()
            let scan = try await Self.scanLot(in: pair.mac, name: "17.11.26")
            _ = try await pair.sync()
            let ids = try await pair.mac.batch(scan.id).cases.map(\.id)
            // Như S 086190: bản đầu đã có tên, bản sau cùng GCN đọc ra cùng số nên chỉ còn là gợi ý.
            _ = try await pair.mac.setSerial(batchID: scan.id, caseID: ids[0], serial: Self.serial, status: .confirmed)
            _ = try await pair.phone.setSerial(batchID: scan.id, caseID: ids[1], serial: nil, status: .suggested, suggestion: Self.serial)
            _ = try await pair.sync()
            #expect(SerialDuplicates.group(of: ids[1], in: try await pair.mac.batch(scan.id))?.map(\.id) == ids)

            let (kept, dropped) = keepSuggested ? (ids[1], ids[0]) : (ids[0], ids[1])
            try await pair.client.removeOnMac(batchID: scan.id, caseIDs: [dropped])
            _ = try await pair.phone.deleteCase(batchID: scan.id, caseID: dropped)
            _ = try await pair.sync()
            #expect(try await pair.mac.batch(scan.id).cases.map(\.id) == [kept], "Giữ bản gợi ý: \(keepSuggested)")
            #expect(try await pair.phone.batch(scan.id).cases == pair.mac.batch(scan.id).cases)
            #expect(await pair.client.loadRemovals().isEmpty)
        }
    }

    @Test("Mac đã sửa bản bị bỏ trước khi iPhone gửi: Mac giữ, bản đó về lại iPhone, thôi nhớ")
    @MainActor
    func macEditWinsOverTheRemoval() async throws {
        let (pair, batch, ids) = try await Self.duplicatePair()
        try await pair.client.removeOnMac(batchID: batch, caseIDs: [ids[1]])
        _ = try await pair.phone.deleteCase(batchID: batch, caseID: ids[1])
        _ = try await pair.mac.setSerial(batchID: batch, caseID: ids[1], serial: Serial("DO 634113"), status: .confirmed)

        _ = try await pair.sync()
        let mac = try await pair.mac.batch(batch)
        #expect(mac.cases.map(\.id) == ids)
        #expect(mac.cases[1].serial == Serial("DO 634113"))
        #expect(try await pair.phone.batch(batch).cases == mac.cases)
        #expect(await pair.client.loadRemovals().isEmpty)

        // Lời nhắc đã hết: xóa thường sau đó vẫn chỉ xóa trên iPhone, hồ sơ về lại.
        _ = try await pair.phone.deleteCase(batchID: batch, caseID: ids[1])
        _ = try await pair.sync()
        #expect(try await pair.mac.batch(batch).cases.map(\.id) == ids)
        #expect(try await pair.phone.batch(batch).cases.map(\.id) == ids)
    }

    @Test("Ghi nhớ xong mà chưa kịp xóa trên iPhone: không đụng gì, lượt sau mới xóa trên Mac")
    @MainActor
    func removalWaitsForTheLocalDelete() async throws {
        let (pair, batch, ids) = try await Self.duplicatePair()
        try await pair.client.removeOnMac(batchID: batch, caseIDs: [ids[1]])
        #expect(try await pair.sync().isEmpty)
        #expect(try await pair.mac.batch(batch).cases.map(\.id) == ids)
        #expect(await pair.client.loadRemovals() == [batch: [ids[1]]])

        _ = try await pair.phone.deleteCase(batchID: batch, caseID: ids[1])
        _ = try await pair.sync()
        #expect(try await pair.mac.batch(batch).cases.map(\.id) == [ids[0]])
        #expect(await pair.client.loadRemovals().isEmpty)
    }

    @Test("Bỏ ghi nhớ khi xóa trên iPhone không được: xóa thường về sau vẫn chỉ ở iPhone")
    @MainActor
    func cancelledRemovalIsForgotten() async throws {
        let (pair, batch, ids) = try await Self.duplicatePair()
        try await pair.client.removeOnMac(batchID: batch, caseIDs: [ids[1]])
        await pair.client.cancelMacRemoval(batchID: batch, caseIDs: [ids[1]])
        #expect(await pair.client.loadRemovals().isEmpty)
        _ = try await pair.phone.deleteCase(batchID: batch, caseID: ids[1])
        _ = try await pair.sync()
        #expect(try await pair.mac.batch(batch).cases.map(\.id) == ids)
        #expect(try await pair.phone.batch(batch).cases.map(\.id) == ids)
    }

    @Test("Hai máy giữ hai bản khác nhau: máy về sau không xóa nốt bản cuối trên Mac, bản ấy về lại, thôi nhớ")
    @MainActor
    func twoPhonesKeepingDifferentCopiesLeaveOne() async throws {
        let (pair, batch, ids) = try await Self.duplicatePair()
        // Máy kia đã giữ bản sau: Mac không còn bản đầu.
        _ = try await pair.mac.deleteCase(batchID: batch, caseID: ids[0])
        // Máy này giữ bản đầu.
        try await pair.client.removeOnMac(batchID: batch, caseIDs: [ids[1]])
        _ = try await pair.phone.deleteCase(batchID: batch, caseID: ids[1])

        _ = try await pair.sync()
        #expect(try await pair.mac.batch(batch).cases.map(\.id) == [ids[1]])
        #expect(try await pair.phone.batch(batch).cases == pair.mac.batch(batch).cases)
        #expect(await pair.client.loadRemovals().isEmpty)
    }
}
