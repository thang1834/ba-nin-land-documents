import CoreGraphics
import Foundation
import ImageIO
import Testing
import UniformTypeIdentifiers
@testable import SmartDocCore

@Suite(.serialized) struct CodexDeskSessionTests {
    @MainActor private final class Gate {
        var calls = 0
        var waiting: CheckedContinuation<Data, any Error>?
        func capture() async throws -> Data {
            calls += 1
            return try await withCheckedThrowingContinuation { waiting = $0 }
        }
        func release(_ data: Data) {
            let continuation = waiting
            waiting = nil
            continuation?.resume(returning: data)
        }
    }

    private func photo(_ gray: CGFloat) throws -> Data {
        let context = try #require(CGContext(data: nil, width: 120, height: 160,
                                            bitsPerComponent: 8, bytesPerRow: 480,
                                            space: CGColorSpaceCreateDeviceRGB(),
                                            bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue))
        context.setFillColor(CGColor(gray: gray, alpha: 1))
        context.fill(CGRect(x: 0, y: 0, width: 120, height: 160))
        let data = NSMutableData()
        let destination = try #require(CGImageDestinationCreateWithData(data, UTType.png.identifier as CFString, 1, nil))
        CGImageDestinationAddImage(destination, try #require(context.makeImage()), nil)
        #expect(CGImageDestinationFinalize(destination))
        return data as Data
    }

    private func root() throws -> URL {
        let url = FileManager.default.temporaryDirectory.appendingPathComponent("CodexDeskSession-" + UUID().uuidString)
        try FileManager.default.createDirectory(at: url, withIntermediateDirectories: true)
        return url
    }

    @MainActor private func until(_ condition: @MainActor () -> Bool) async throws {
        for _ in 0..<500 {
            if condition() { return }
            try await Task.sleep(for: .milliseconds(10))
        }
        #expect(condition(), "Camera callback did not settle within the test deadline")
    }

    @MainActor @Test func repeatedShotsStayInSameCaseAndGTFirstGetsOneLaterGCN() async throws {
        let folder = try root()
        defer { try? FileManager.default.removeItem(at: folder) }
        let store = try BatchStore(root: folder)
        let batch = try await store.createBatch(name: "Desk-GT-first")
        let other = try await store.createBatch(name: "Unrelated")
        let data = try photo(0.2)
        var calls = 0
        let session = DeskSession(plan: DeskPlan(batchID: batch.id, first: .gt), capture: {
            calls += 1
            return data
        }, process: { try ScanImport.payload(fromImage: $0, crop: false) }, save: {
            try await store.commit(pages: [$0], to: $1)
        }, abandon: { _ in Issue.record("Successful shots must not be abandoned") })
        for number in 1...2 {
            #expect(session.shoot())
            try await until { session.phase == .ready }
            #expect(session.savedCount == number)
        }
        let firstID = try #require(session.plan.caseID)
        let waiting = try await store.batch(batch.id)
        #expect(waiting.cases.count == 1)
        #expect(waiting.cases[0].gtPages.count == 2 && waiting.cases[0].gcnPages.isEmpty)
        #expect(waiting.cases[0].serial == nil && waiting.cases[0].awaitsCover)
        #expect(session.show(.gcn))
        #expect(session.shoot())
        try await until { session.phase == .ready }
        #expect(session.plan.caseID == firstID)
        #expect(session.nextCase())
        #expect(session.plan.kind == .gt)
        #expect(session.shoot())
        try await until { session.phase == .ready }
        let saved = try await store.batch(batch.id)
        #expect(saved.cases.count == 2)
        let first = try #require(saved.cases.first { $0.id == firstID })
        #expect(first.gcnPages.count == 1 && first.gtPages.count == 2)
        #expect(saved.cases.first { $0.id != firstID }?.gtPages.count == 1)
        #expect(try await store.batch(other.id).cases.isEmpty)
        #expect(calls == 4 && session.savedCount == 4)
        await session.finish()
    }

    @MainActor @Test func delayedPhotoCannotChangeTargetAndDisconnectDoesNotDropIt() async throws {
        let folder = try root()
        defer { try? FileManager.default.removeItem(at: folder) }
        let store = try BatchStore(root: folder)
        let batch = try await store.createBatch(name: "Pinned-camera")
        let gate = Gate()
        let data = try photo(0.8)
        var targets: [ScanTarget] = []
        let session = DeskSession(plan: DeskPlan(batchID: batch.id), capture: {
            try await gate.capture()
        }, process: { try ScanImport.payload(fromImage: $0, crop: false) }, save: { page, target in
            targets.append(target)
            return try await store.commit(pages: [page], to: target)
        }, abandon: { _ in Issue.record("A late valid photo must be saved") })
        #expect(session.shoot())
        try await until { gate.waiting != nil }
        for _ in 0..<30 { #expect(!session.shoot()) }
        #expect(!session.show(.gt) && !session.nextCase())
        session.cameraDidDisappear()
        gate.release(data)
        try await until { session.phase == .cameraLost }
        #expect(targets == [.newCase(batchID: batch.id)])
        #expect(gate.calls == 1 && session.savedCount == 1)
        #expect(!session.shoot())
        session.cameraDidReturn()
        #expect(session.canShoot)
        let saved = try await store.batch(batch.id)
        #expect(saved.cases.count == 1 && saved.cases[0].gcnPages.count == 1)
        #expect(saved.cases[0].gtPages.isEmpty)
        await session.finish()
    }

    @MainActor @Test func failedFirstShotRetriesWithoutRecaptureOrDuplicateCase() async throws {
        let folder = try root()
        defer { try? FileManager.default.removeItem(at: folder) }
        let store = try BatchStore(root: folder)
        let batch = try await store.createBatch(name: "Fault-first-frame")
        let data = try photo(0.4)
        var captures = 0
        let session = DeskSession(plan: DeskPlan(batchID: batch.id, first: .gt), capture: {
            captures += 1
            return data
        }, process: { try ScanImport.payload(fromImage: $0, crop: false) }, save: {
            try await store.commit(pages: [$0], to: $1)
        }, abandon: { _ in Issue.record("Retry must save the retained image") })
        await store.setFaultInjector { point in if point == "beforeManifest" { throw SmartDocError.storageFull } }
        #expect(session.shoot())
        try await until { session.phase == .unsaved }
        let retained = try #require(session.pending)
        #expect(session.savedCount == 0 && session.plan.caseID == nil)
        #expect(try await store.batch(batch.id).cases.isEmpty)
        #expect(!session.shoot() && !session.show(.gcn) && !session.nextCase())
        await store.setFaultInjector(nil)
        session.retry()
        session.retry()
        try await until { session.phase == .ready }
        let saved = try await store.batch(batch.id)
        #expect(saved.cases.count == 1 && saved.cases[0].gtPages.count == 1)
        let page = try #require(saved.cases[0].gtPages.first)
        let url = await store.pageURL(batchID: batch.id, page: page)
        #expect(try Data(contentsOf: url) == retained.page.data)
        #expect(captures == 1 && session.savedCount == 1 && session.pending == nil)
        await session.finish()
    }

    @MainActor @Test func closingWaitsForLatePhotoAndTransfersFailedPageExactlyOnce() async throws {
        let folder = try root()
        defer { try? FileManager.default.removeItem(at: folder) }
        let store = try BatchStore(root: folder)
        let batch = try await store.createBatch(name: "Close-during-shutter")
        let gate = Gate()
        let data = try photo(0.6)
        var abandoned: [DeskPendingShot] = []
        let session = DeskSession(plan: DeskPlan(batchID: batch.id), capture: {
            try await gate.capture()
        }, process: { try ScanImport.payload(fromImage: $0, crop: false) }, save: { _, _ in
            throw SmartDocError.storageFull
        }, abandon: { abandoned.append($0) })
        #expect(session.shoot())
        try await until { gate.waiting != nil }
        let closing = Task { await session.finish() }
        await Task.yield()
        #expect(!session.canShoot)
        #expect(abandoned.isEmpty && session.phase != .finished)
        gate.release(data)
        await closing.value
        #expect(session.phase == .finished && abandoned.count == 1)
        #expect(abandoned.first?.target == .newCase(batchID: batch.id))
        #expect(abandoned.first?.page.width == 120 && abandoned.first?.page.height == 160)
        #expect(session.savedCount == 0)
        await session.finish()
        session.cameraDidReturn()
        #expect(abandoned.count == 1 && !session.shoot())
        #expect(!session.show(.gt) && !session.nextCase())
    }

    @Test func spacePolicyPreventsRepeatsTextEntryAndBackgroundShots() {
        #expect(ShutterKey.decide(keyCode: 49, isRepeat: false, hasModifiers: false, cameraWindowActive: true, isEnteringText: false) == .shoot)
        #expect(ShutterKey.decide(keyCode: 49, isRepeat: true, hasModifiers: false, cameraWindowActive: true, isEnteringText: false) == .swallow)
        #expect(ShutterKey.decide(keyCode: 49, isRepeat: false, hasModifiers: false, cameraWindowActive: true, isEnteringText: true) == .pass)
        #expect(ShutterKey.decide(keyCode: 49, isRepeat: false, hasModifiers: false, cameraWindowActive: false, isEnteringText: false) == .pass)
        #expect(ShutterKey.decide(keyCode: 49, isRepeat: false, hasModifiers: true, cameraWindowActive: true, isEnteringText: false) == .pass)
        #expect(ShutterKey.decide(keyCode: 36, isRepeat: false, hasModifiers: false, cameraWindowActive: true, isEnteringText: false) == .pass)
    }
}
