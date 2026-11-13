import CoreGraphics
import Foundation
import ImageIO
import Testing
import UniformTypeIdentifiers
@testable import SmartDocCore
@testable import ReviewedAppModel

/// Run in AppModelReview with SMARTDOC_ROOT=.../CodexDeskApp-..., one suite per process.
/// Uses a fake access answer and a fake photo source: no real camera, no permission dialog.
@Suite(.serialized) struct AppDeskLifecycleTests {
    @MainActor final class Gate {
        private var waiter: CheckedContinuation<Bool, Never>?
        var isWaiting: Bool { waiter != nil }
        func wait() async -> Bool { await withCheckedContinuation { waiter = $0 } }
        func answer(_ value: Bool) {
            waiter?.resume(returning: value)
            waiter = nil
        }
    }

    @MainActor private func settle(_ condition: @MainActor () -> Bool) async throws {
        let deadline = ContinuousClock.now + .seconds(10)
        while !condition() {
            try #require(ContinuousClock.now < deadline, "Timed out")
            try await Task.sleep(for: .milliseconds(2))
        }
    }

    @MainActor private func prepare() async throws -> AppModel {
        let path = try #require(ProcessInfo.processInfo.environment["SMARTDOC_ROOT"])
        try #require(path.contains("CodexDeskApp-"))
        UserDefaults.standard.set(path + "/Export", forKey: "exportFolder")
        let model = AppModel.shared
        try await settle { !model.batches.isEmpty && !model.isReceiving }
        await model.closeDesk()
        model.cancelStep()
        model.alert = nil
        return model
    }

    private func photo() throws -> Data {
        let context = try #require(CGContext(data: nil, width: 120, height: 160, bitsPerComponent: 8, bytesPerRow: 0,
                                            space: CGColorSpaceCreateDeviceRGB(),
                                            bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue))
        context.setFillColor(CGColor(gray: 0.6, alpha: 1))
        context.fill(CGRect(x: 0, y: 0, width: 120, height: 160))
        let data = NSMutableData()
        let output = try #require(CGImageDestinationCreateWithData(data, UTType.jpeg.identifier as CFString, 1, nil))
        CGImageDestinationAddImage(output, try #require(context.makeImage()), nil)
        #expect(CGImageDestinationFinalize(output))
        return data as Data
    }

    @MainActor @Test func closingWhilePermissionIsAskedKeepsCameraClosed() async throws {
        let gate = Gate()
        let camera = DeskCameraController(askForAccess: { await gate.wait() })
        let starting = Task { await camera.start() }
        try await settle { gate.isWaiting }
        camera.stop()
        gate.answer(true)
        await starting.value
        #expect(camera.devices.isEmpty, "A late permission answer must not list or open cameras")
        #expect(camera.selectedID == nil)
        #expect(camera.access == .unknown)
    }

    @MainActor @Test func reopeningAfterAStaleAnswerOnlyHonoursTheNewRequest() async throws {
        let first = Gate(), second = Gate()
        var gates = [first, second]
        let camera = DeskCameraController(askForAccess: { await gates.removeFirst().wait() })
        let old = Task { await camera.start() }
        try await settle { first.isWaiting }
        camera.stop()
        let fresh = Task { await camera.start() }
        try await settle { second.isWaiting }
        first.answer(false)
        await old.value
        #expect(camera.access == .unknown, "The first answer belongs to a closed window")
        second.answer(false)
        await fresh.value
        #expect(camera.access == .denied)
        camera.stop()
    }

    @MainActor @Test func lateCloseOfOldWindowLeavesNewSessionOpen() async throws {
        let model = try await prepare()
        let data = try photo()
        let old = try #require(await model.openDesk(first: .gcn, capture: { data }))
        await model.closeDesk()
        let fresh = try #require(await model.openDesk(first: .gcn, capture: { data }))
        await model.closeDesk(old)
        #expect(model.desk === fresh)
        #expect(fresh.canShoot)
        await model.closeDesk(fresh)
        #expect(model.desk == nil)
    }

    @MainActor @Test func twoClosesTogetherFinishOnce() async throws {
        let model = try await prepare()
        let data = try photo()
        var release: CheckedContinuation<Void, Never>?
        let session = try #require(await model.openDesk(first: .gcn, capture: {
            await withCheckedContinuation { release = $0 }
            return data
        }))
        #expect(session.shoot())
        try await settle { release != nil }
        let first = Task { await model.closeDesk() }
        let second = Task { await model.closeDesk(session) }
        await Task.yield()
        release?.resume()
        await first.value
        await second.value
        #expect(model.desk == nil)
        #expect(session.phase == .finished)
        #expect(session.savedCount == 1)
        #expect(model.failedScans.isEmpty)
    }

    @MainActor @Test func settingsChangedAfterShutterDoNotAffectThatPhoto() async throws {
        let model = try await prepare()
        let data = try photo()
        let camera = model.deskCamera
        camera.rotation = 0
        var release: CheckedContinuation<Void, Never>?
        let session = try #require(await model.openDesk(first: .gcn, capture: {
            await withCheckedContinuation { release = $0 }
            return data
        }))
        #expect(session.shoot())
        try await settle { release != nil }
        camera.rotation = 90
        release?.resume()
        try await settle { session.phase == .ready }
        let record = try #require(model.deskRecord)
        #expect(record.gcnPages.first?.width == 120, "Rotation chosen after the shutter must not turn this photo")
        #expect(record.gcnPages.first?.height == 160)
        release = nil
        #expect(session.shoot())
        try await settle { release != nil }
        release?.resume()
        try await settle { session.phase == .ready }
        let updated = try #require(model.deskRecord)
        #expect(updated.gcnPages.last?.width == 160, "The next photo uses the new rotation")
        camera.rotation = 0
        await model.closeDesk()
    }
}
