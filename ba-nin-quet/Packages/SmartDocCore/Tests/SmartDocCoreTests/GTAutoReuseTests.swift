import Foundation
import Testing
@testable import SmartDocCore

/// Tự dùng lại GT khi một người mang nhiều GCN. Tên người đều là tên giả.
@Suite struct GTAutoReuseTests {
    private let start = Date(timeIntervalSinceReferenceDate: 800_000_000)

    private func item(_ minute: Double, gt: Bool, gcn: [String] = [], holders: [String] = [],
                      id: UUID = UUID()) -> GTAutoReuse.Case {
        GTAutoReuse.Case(id: id, createdAt: start.addingTimeInterval(minute * 60), hasGT: gt, gcnNames: gcn,
                         gtNames: holders)
    }

    @Test func picksTheCardOfTheOwnerScannedJustBefore() {
        let source = item(0, gt: true, gcn: ["Nguyễn Văn Mẫu"], holders: ["NGUYỄN VĂN MẪU"])
        let target = item(1.5, gt: false, gcn: ["Nguyen Van Mau"])
        #expect(GTAutoReuse.source(for: target, among: [source, target]) == source.id)
    }

    @Test func coupleOnTheCertificateNeedsBothCards() {
        let both = item(0, gt: true, holders: ["Nguyễn Văn Mẫu", "Trần Thị Thử"])
        let husband = item(0.5, gt: true, holders: ["Nguyễn Văn Mẫu"])
        let target = item(2, gt: false, gcn: ["Nguyễn Văn Mẫu", "Trần Thị Thử"])
        #expect(GTAutoReuse.source(for: target, among: [husband, both]) == both.id)
        #expect(GTAutoReuse.source(for: target, among: [husband]) == nil)
    }

    @Test func sameOwnersOnBothCertificatesTakeTheApplicantCard() {
        // GCN đứng tên cha, GT là của người con đi nộp: GCN sau cùng tên cha dùng GT ấy.
        let first = item(0, gt: true, gcn: ["Lê Văn Cha"], holders: ["Lê Văn Con"])
        let target = item(3, gt: false, gcn: ["LÊ VĂN CHA"])
        #expect(GTAutoReuse.source(for: target, among: [first]) == first.id)
    }

    @Test func twoDifferentPeopleWithTheSameNameAreNotGuessed() {
        let one = item(0, gt: true, holders: ["Nguyễn Văn Mẫu"])
        let other = item(4, gt: true, holders: ["Nguyễn Văn Mẫu", "Phạm Thị Khác"])
        let target = item(2, gt: false, gcn: ["Nguyễn Văn Mẫu"])
        #expect(GTAutoReuse.source(for: target, among: [one, other]) == nil)
    }

    @Test func copiesOfTheSameCardCountAsOnePersonAndTheNearestWins() {
        let original = item(0, gt: true, holders: ["Nguyễn Văn Mẫu"])
        let copy = item(2, gt: true, holders: ["Nguyen Van Mau"])
        let target = item(3, gt: false, gcn: ["Nguyễn Văn Mẫu"])
        #expect(GTAutoReuse.source(for: target, among: [original, copy]) == copy.id)
    }

    @Test func outsideTheWindowOrWithoutNamesNothingIsChosen() {
        let early = item(-11, gt: true, holders: ["Nguyễn Văn Mẫu"])
        #expect(GTAutoReuse.source(for: item(0, gt: false, gcn: ["Nguyễn Văn Mẫu"]), among: [early]) == nil)
        let near = item(1, gt: true, holders: ["Nguyễn Văn Mẫu"])
        #expect(GTAutoReuse.source(for: item(0, gt: false), among: [near]) == nil)
        #expect(GTAutoReuse.source(for: item(0, gt: true, gcn: ["Nguyễn Văn Mẫu"]), among: [near]) == nil)
        // Người khác hẳn.
        let stranger = item(1, gt: true, gcn: ["Phạm Thị Khác"], holders: ["Phạm Thị Khác"])
        #expect(GTAutoReuse.source(for: item(0, gt: false, gcn: ["Nguyễn Văn Mẫu"]), among: [stranger]) == nil)
    }

    @Test func waitsWhileANearbyCardIsStillUnread() {
        let target = item(0, gt: false, gcn: ["Nguyễn Văn Mẫu"])
        #expect(GTAutoReuse.waitsForNames(target, among: [item(5, gt: true)]))
        #expect(!GTAutoReuse.waitsForNames(target, among: [item(15, gt: true), item(1, gt: false)]))
    }

    // MARK: Kho

    private func payload() -> PagePayload { PagePayload(jpeg: Data([0xff, 0xd8, 0xff, 0xd9]), width: 30, height: 40) }

    private func store() async throws -> (BatchStore, UUID, UUID, UUID) {
        let root = FileManager.default.temporaryDirectory.appendingPathComponent("GTAutoReuse-\(UUID().uuidString)")
        let store = try BatchStore(root: root)
        let batch = try await store.createBatch(name: "15.11.26")
        let (_, a) = try await store.addPages(batchID: batch.id, caseID: nil, kind: .gcn, images: [payload()])
        _ = try await store.addPages(batchID: batch.id, caseID: a, kind: .gt, images: [payload(), payload()])
        let (_, b) = try await store.addPages(batchID: batch.id, caseID: nil, kind: .gcn, images: [payload()])
        return (store, batch.id, a, b)
    }

    @Test func aRealScanReplacesTheAutomaticCopy() async throws {
        let (store, batchID, a, b) = try await store()
        let copied = try await store.copyGT(fromBatch: batchID, fromCase: a, toBatch: batchID, toCase: b, automatic: true)
        let guess = try #require(copied.cases.first { $0.id == b })
        #expect(guess.gtAutoCopied == true && guess.gtCopiedFrom == a && guess.gtPages.count == 2)
        let result = try await store.commit(pages: [payload()], to: .gt(batchID: batchID, caseID: b))
        let after = try #require(result.batch.cases.first { $0.id == b })
        #expect(after.gtPages.count == 1 && after.gtCopiedFrom == nil && after.gtAutoCopied == nil)
        for page in guess.gtPages {
            #expect(!FileManager.default.fileExists(atPath: await store.pageURL(batchID: batchID, page: page).path))
        }
        // GT của hồ sơ nguồn còn nguyên.
        #expect(result.batch.cases.first { $0.id == a }?.gtPages.count == 2)
    }

    @Test func addingPhotosReplacesTheAutomaticCopyToo() async throws {
        let (store, batchID, a, b) = try await store()
        _ = try await store.copyGT(fromBatch: batchID, fromCase: a, toBatch: batchID, toCase: b, automatic: true)
        let (batch, _) = try await store.addPages(batchID: batchID, caseID: b, kind: .gt, images: [payload()])
        let after = try #require(batch.cases.first { $0.id == b })
        #expect(after.gtPages.count == 1 && after.gtCopiedFrom == nil && after.gtAutoCopied == nil)
    }

    @Test func aCopyChosenByTheUserIsStillProtected() async throws {
        let (store, batchID, a, b) = try await store()
        _ = try await store.copyGT(fromBatch: batchID, fromCase: a, toBatch: batchID, toCase: b)
        await #expect(throws: SmartDocError.gtAlreadyExists) {
            try await store.commit(pages: [payload()], to: .gt(batchID: batchID, caseID: b))
        }
    }

    @Test func clearingTheCopyClearsTheMark() async throws {
        let (store, batchID, a, b) = try await store()
        _ = try await store.copyGT(fromBatch: batchID, fromCase: a, toBatch: batchID, toCase: b, automatic: true)
        let cleared = try await store.clearGT(batchID: batchID, caseID: b)
        #expect(cleared.cases.first { $0.id == b }?.gtAutoCopied == nil)
    }
}
