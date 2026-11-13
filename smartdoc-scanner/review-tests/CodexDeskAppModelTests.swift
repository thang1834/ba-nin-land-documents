import CoreGraphics
import Foundation
import ImageIO
import Testing
import UniformTypeIdentifiers
@testable import SmartDocCore
@testable import ReviewedAppModel

/// Run in AppModelReview with its own SMARTDOC_ROOT, never the installed app's data directory.
@Suite(.serialized) struct CodexDeskAppModelTests {
    @MainActor private func wait(_ condition: @MainActor () -> Bool) async throws {
        for _ in 0..<500 {
            if condition() { return }
            try await Task.sleep(for: .milliseconds(10))
        }
        #expect(condition(), "AppModel camera operation did not settle")
    }

    @MainActor private func prepare() async throws -> AppModel {
        let path = try #require(ProcessInfo.processInfo.environment["SMARTDOC_ROOT"])
        #expect(path.contains("CodexDeskApp-"))
        UserDefaults.standard.set(path + "/Export", forKey: "exportFolder")
        let model = AppModel.shared
        try await wait { !model.batches.isEmpty && !model.isReceiving }
        if model.desk != nil { await model.closeDesk() }
        model.cancelStep()
        model.cancelWaiting()
        model.alert = nil
        model.updateInProgress = false
        return model
    }

    private func photo() throws -> Data {
        let context = try #require(CGContext(data: nil, width: 180, height: 240, bitsPerComponent: 8,
                                            bytesPerRow: 720, space: CGColorSpaceCreateDeviceRGB(),
                                            bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue))
        context.setFillColor(CGColor(gray: 0.65, alpha: 1))
        context.fill(CGRect(x: 0, y: 0, width: 180, height: 240))
        let data = NSMutableData()
        let output = try #require(CGImageDestinationCreateWithData(data, UTType.png.identifier as CFString, 1, nil))
        CGImageDestinationAddImage(output, try #require(context.makeImage()), nil)
        #expect(CGImageDestinationFinalize(output))
        return data as Data
    }

    @MainActor @Test func deskShotsStayPinnedAcrossSidebarChangesAndKeepSameCase() async throws {
        let model = try await prepare()
        let batch = try await model.store.createBatch(name: "Desk-App-Origin")
        let other = try await model.store.createBatch(name: "Desk-App-Unrelated")
        await model.reload()
        model.selection = .batch(batch.id)
        let data = try photo()
        let session = try #require(await model.openDesk(first: .gt, capture: { data }))
        #expect(model.isBusy, "Updater must remain blocked even before the first photo")
        model.selection = .batch(other.id)
        for _ in 0..<2 {
            #expect(session.shoot())
            try await wait { session.phase == .ready }
        }
        let caseID = try #require(session.plan.caseID)
        #expect(session.show(.gcn))
        model.selection = .batch(other.id)
        #expect(session.shoot())
        try await wait { session.phase == .ready }
        await model.closeDesk()
        #expect(model.desk == nil)
        let original = try await model.store.batch(batch.id)
        #expect(original.cases.count == 1 && original.cases[0].id == caseID)
        #expect(original.cases[0].gtPages.count == 2 && original.cases[0].gcnPages.count == 1)
        #expect(try await model.store.batch(other.id).cases.isEmpty)
        #expect(model.failedScans.isEmpty)
    }

    @MainActor @Test func closeAfterSaveFailureKeepsPhotoForRetryInOriginalBatch() async throws {
        let model = try await prepare()
        let batch = try await model.store.createBatch(name: "Desk-App-Recovery")
        let other = try await model.store.createBatch(name: "Desk-App-Recovery-Other")
        await model.reload()
        model.selection = .batch(batch.id)
        let data = try photo()
        var captureCount = 0
        let session = try #require(await model.openDesk(first: .gt, capture: {
            captureCount += 1
            return data
        }))
        await model.store.setFaultInjector { point in if point == "beforeManifest" { throw SmartDocError.storageFull } }
        #expect(session.shoot())
        try await wait { session.phase == .unsaved }
        let pending = try #require(session.pending)
        await model.closeDesk()
        #expect(model.desk == nil && model.failedScans.count == 1 && model.isBusy)
        let retained = try #require(model.failedScans.first)
        #expect(retained.target == .newCaseFromGT(batchID: batch.id))
        #expect(retained.pages.count == 1 && retained.pages[0].data == pending.page.data)
        await model.store.setFaultInjector(nil)
        model.selection = .batch(other.id)
        model.retryFailedScan()
        try await wait { !model.isReceiving }
        let saved = try await model.store.batch(batch.id)
        #expect(saved.cases.count == 1 && saved.cases[0].gtPages.count == 1)
        #expect(saved.cases[0].gcnPages.isEmpty && saved.cases[0].serial == nil)
        #expect(try await model.store.batch(other.id).cases.isEmpty)
        #expect(captureCount == 1 && model.failedScans.isEmpty)
    }

    @MainActor @Test func installingUpdateCannotOpenAnotherCameraSession() async throws {
        let model = try await prepare()
        let data = try photo()
        model.updateInProgress = true
        let session = await model.openDesk(first: .gcn, capture: { data })
        #expect(session == nil && model.desk == nil)
        model.updateInProgress = false
    }
}
