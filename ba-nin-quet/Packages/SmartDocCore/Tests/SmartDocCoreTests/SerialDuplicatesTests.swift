import Foundation
import Testing
@testable import SmartDocCore

/// Hồ sơ trùng seri trong lô quét: nhóm và bản nên giữ. Mọi dữ liệu là hư cấu.
struct SerialDuplicatesTests {
    private func record(_ serial: String?, _ status: SerialStatus = .auto, gcn: Int = 2, gt: Int = 0,
                        copiedGT: Bool = false, minutes: Double = 0) -> CaseRecord {
        var record = CaseRecord(createdAt: Date(timeIntervalSinceReferenceDate: 800_000_000 + minutes * 60))
        record.serial = serial.flatMap(Serial.init)
        record.serialStatus = serial == nil ? .missing : status
        record.gcnPages = (0..<gcn).map { PageRecord(file: "gcn\($0).jpg", width: 800, height: 600) }
        record.gtPages = (0..<gt).map { PageRecord(file: "gt\($0).jpg", width: 800, height: 500) }
        if copiedGT {
            record.gtCopiedFrom = UUID()
            record.gtAutoCopied = true
        }
        return record
    }

    @Test("Nhóm theo seri, theo thứ tự lô; hồ sơ không trùng và chưa có tên không vào nhóm")
    func groupsFollowTheLotOrder() {
        let a1 = record("AB 111111", minutes: 1)
        let b1 = record("CD 222222", minutes: 2)
        let lone = record("EF 333333", minutes: 3)
        let a2 = record("AB 111111", minutes: 4)
        let unnamed = record(nil, minutes: 5)
        let b2 = record("CD 222222", minutes: 6)
        let a3 = record("AB 111111", minutes: 7)
        var batch = Batch(name: "17.11.26")
        batch.cases = [a1, b1, lone, a2, unnamed, b2, a3]
        let groups = SerialDuplicates.groups(in: batch)
        #expect(groups.map { $0.map(\.id) } == [[a1.id, a2.id, a3.id], [b1.id, b2.id]])
        #expect(SerialDuplicates.group(of: b2.id, in: batch)?.map(\.id) == [b1.id, b2.id])
        #expect(SerialDuplicates.group(of: lone.id, in: batch) == nil)
        #expect(BatchExporter.check(batch).casesToReview.isSuperset(of: [a1.id, a2.id, a3.id, b1.id, b2.id]))
    }

    @Test("Giữ bản có GT chụp thật hơn bản GT chép từ hồ sơ khác, dù chụp sau")
    func ownCardBeatsACopiedOne() {
        // Như lô 17.11.26: bản 14:22 có CCCD chụp riêng, bản 14:29 chụp lại GCN và app tự chép GT của hồ sơ khác.
        let first = record("DO 634112", gt: 2, minutes: 22)
        let again = record("DO 634112", gt: 2, copiedGT: true, minutes: 29)
        #expect(SerialDuplicates.keeper(of: [again, first])?.id == first.id)
        let late = record("DO 634112", gt: 2, minutes: 40)
        let early = record("DO 634112", gt: 2, copiedGT: true, minutes: 10)
        #expect(SerialDuplicates.keeper(of: [early, late])?.id == late.id)
    }

    @Test("Rồi nhiều trang GT hơn, tên đã xác nhận, GCN đủ hai trang, cuối cùng bản chụp trước")
    func tieBreakers() {
        #expect(SerialDuplicates.keeper(of: [record("AB 111111", gt: 2, minutes: 1), record("AB 111111", gt: 4, minutes: 2)])?.gtPages.count == 4)
        let confirmed = record("AB 111111", .confirmed, gt: 2, minutes: 2)
        #expect(SerialDuplicates.keeper(of: [record("AB 111111", gt: 2, minutes: 1), confirmed])?.id == confirmed.id)
        let full = record("AB 111111", gcn: 2, minutes: 2)
        #expect(SerialDuplicates.keeper(of: [record("AB 111111", gcn: 1, minutes: 1), full])?.id == full.id)
        let earlier = record("AB 111111", gt: 2, minutes: 1)
        #expect(SerialDuplicates.keeper(of: [record("AB 111111", gt: 2, minutes: 5), earlier])?.id == earlier.id)
        #expect(SerialDuplicates.keeper(of: []) == nil)
    }

    @Test("Lô đơn không có seri nên không có nhóm trùng")
    func formLotsHaveNoGroups() {
        var batch = Batch(name: "Đơn", kind: .landForm)
        batch.cases = [record("AB 111111"), record("AB 111111")]
        #expect(SerialDuplicates.groups(in: batch).isEmpty)
    }
}
