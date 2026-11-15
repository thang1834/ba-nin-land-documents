import Foundation
@testable import SmartDocCore
import Testing

/// Chụp liên tiếp trên iPhone: camera mở lại ngay khi bấm Dùng ảnh, ảnh chờ vào đợt chụp lần lượt qua `onSettled`, ảnh
/// sau khi ảnh trước đã lưu. Không dùng camera hay hồ sơ thật.
@Suite(.serialized) struct CameraShotQueueTests {
    // MARK: Hàng ảnh vào đợt chụp lần lượt

    @MainActor
    private final class QueueRig {
        let store: BatchStore
        let batchID: UUID
        var queue: [Int] = []
        var settled: [DeskPhase] = []
        var failSaves = 0
        /// Ảnh mang số này không đọc được (bước cắt báo lỗi).
        var unreadable: Set<Int> = []
        private(set) var session: DeskSession!
        /// Ảnh đang được đưa vào đợt chụp, `prepare` chốt nó lúc bấm.
        private var handed: Int?

        init(first kind: DocumentKind = .gcn) async throws {
            let root = FileManager.default.temporaryDirectory.appendingPathComponent("Queue-" + UUID().uuidString)
            store = try BatchStore(root: root)
            batchID = try await store.createBatch(name: "giả").id
            session = DeskSession(
                plan: DeskPlan(batchID: batchID, first: kind),
                capture: { Data([0]) },
                prepare: { [unowned self] in
                    let number = handed ?? 0
                    let broken = unreadable.contains(number)
                    return { _ in
                        if broken { throw DeskFault.camera }
                        // Cắt chậm hơn lưu: ảnh sau phải chờ ảnh trước lưu xong chứ không chen vào.
                        try await Task.sleep(for: .milliseconds(5))
                        return PagePayload(jpeg: Data([0xff, 0xd8, 0xff, 0xd9]), width: 100 + number, height: 200)
                    }
                },
                save: { [unowned self] page, target in
                    if failSaves > 0 {
                        failSaves -= 1
                        throw DeskFault.disk
                    }
                    return try await store.commit(pages: [page], to: target)
                },
                abandon: { _ in })
            session.autoSort = false
            session.onSettled = { [unowned self] in
                settled.append(session.phase)
                feed()
            }
        }

        /// Như hàng ảnh của app iPhone: đợt chụp rảnh thì đưa ảnh đầu hàng vào.
        func feed() {
            guard session.canShoot, let next = queue.first else { return }
            handed = next
            if session.shoot() { queue.removeFirst() }
            handed = nil
        }

        func take(_ number: Int) {
            queue.append(number)
            feed()
        }

        func drained() async {
            let deadline = ContinuousClock.now + .seconds(10)
            while !queue.isEmpty || session.isShotInFlight {
                guard ContinuousClock.now < deadline, session.phase != .unsaved else { return }
                try? await Task.sleep(for: .milliseconds(1))
            }
        }
    }

    @MainActor @Test func queuedShotsLandInOneNewCaseInShootingOrder() async throws {
        let rig = try await QueueRig()
        // Bấm Dùng ảnh ba lần liền, trang đầu chưa kịp lưu: cả ba vào cùng một hồ sơ mới, đúng thứ tự.
        rig.take(1)
        rig.take(2)
        rig.take(3)
        #expect(rig.queue == [2, 3])
        await rig.drained()
        let cases = try await rig.store.batch(rig.batchID).cases
        #expect(cases.count == 1)
        #expect(cases.first?.gcnPages.map(\.width) == [101, 102, 103])
        #expect(rig.session.savedCount == 3)
        #expect(rig.settled == [.ready, .ready, .ready])
    }

    @MainActor @Test func failedSaveHoldsTheQueueUntilTheUserDecides() async throws {
        let rig = try await QueueRig()
        rig.failSaves = 1
        rig.take(1)
        rig.take(2)
        await rig.drained()
        // Trang đầu chưa lưu được: ảnh sau chờ, không chen lên trước làm đảo thứ tự.
        #expect(rig.session.phase == .unsaved)
        #expect(rig.queue == [2])
        #expect(rig.settled == [.unsaved])
        rig.session.retry()
        await rig.drained()
        let cases = try await rig.store.batch(rig.batchID).cases
        #expect(cases.count == 1)
        #expect(cases.first?.gcnPages.map(\.width) == [101, 102])
        #expect(rig.settled == [.unsaved, .ready, .ready])
    }

    @MainActor @Test func discardingTheUnsavedPageLetsTheQueueGoOn() async throws {
        let rig = try await QueueRig()
        rig.failSaves = 1
        rig.take(1)
        rig.take(2)
        await rig.drained()
        rig.session.discardPending()
        await rig.drained()
        let cases = try await rig.store.batch(rig.batchID).cases
        #expect(cases.first?.gcnPages.map(\.width) == [102])
        #expect(rig.settled == [.unsaved, .ready, .ready])
    }

    @MainActor @Test func unreadableShotIsCountedAndTheQueueGoesOn() async throws {
        let rig = try await QueueRig()
        rig.unreadable = [2]
        rig.take(1)
        rig.take(2)
        rig.take(3)
        await rig.drained()
        // Ảnh 2 hỏng: lời báo của nó bị ảnh 3 thay ngay, nhưng số ảnh hỏng vẫn cho app biết.
        #expect(rig.session.failedShots == 1)
        let cases = try await rig.store.batch(rig.batchID).cases
        #expect(cases.count == 1)
        #expect(cases.first?.gcnPages.map(\.width) == [101, 103])
    }

    @MainActor @Test func closingWaitsForTheShotInFlightAndRefusesNewOnes() async throws {
        let rig = try await QueueRig()
        rig.take(1)
        #expect(rig.session.isShotInFlight)
        let finishing = Task { @MainActor in await rig.session.finish() }
        while !rig.session.isClosing { await Task.yield() }
        #expect(!rig.session.canShoot)
        rig.take(2)
        #expect(rig.queue == [2], "Đang đóng thì ảnh mới không vào đợt chụp")
        await finishing.value
        #expect(rig.session.phase == .finished)
        let cases = try await rig.store.batch(rig.batchID).cases
        #expect(cases.first?.gcnPages.count == 1)
    }
}
