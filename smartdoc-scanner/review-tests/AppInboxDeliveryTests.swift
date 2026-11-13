import AppKit
import CoreGraphics
import Foundation
import os
import Testing
@testable import ReviewedAppModel
import SmartDocCore

@MainActor @Suite(.serialized) struct AppInboxDeliveryTests {
    private func pdf(_ gray: CGFloat, paddedTo length: Int = 12000) throws -> Data {
        let data = NSMutableData()
        var box = CGRect(x: 0, y: 0, width: 120, height: 160)
        let sink = try #require(CGDataConsumer(data: data))
        let context = try #require(CGContext(consumer: sink, mediaBox: &box, nil))
        context.beginPDFPage(nil)
        context.setFillColor(gray: gray, alpha: 1)
        context.fill(box)
        context.endPDFPage()
        context.closePDF()
        var bytes = data as Data
        try #require(bytes.count <= length)
        bytes.append(Data(repeating: 0x20, count: length - bytes.count))
        return bytes
    }

    private func fixture(_ day: Int) async throws -> (AppModel, Batch, URL) {
        let root = try #require(ProcessInfo.processInfo.environment["SMARTDOC_ROOT"])
        try #require(root.contains("CodexDeskApp-"))
        var settings = UserDefaults.standard.volatileDomain(forName: UserDefaults.argumentDomain)
        settings["exportFolder"] = URL(fileURLWithPath: root).appendingPathComponent("FakeExport").path
        UserDefaults.standard.setVolatileDomain(settings, forName: UserDefaults.argumentDomain)
        let model = AppModel.shared
        for _ in 0..<300 where model.selection == nil || !FileManager.default.fileExists(atPath: model.inboxFolder.path) {
            try await Task.sleep(for: .milliseconds(10))
        }
        model.cancelStep()
        model.alert = nil
        let batch = try await model.store.createBatch(name: "\(day).12.40am")
        await model.reload()
        model.selection = .batch(batch.id)
        model.noteScanRequested(first: .gt)
        return (model, batch, model.inboxFolder.appendingPathComponent("Scanner-\(day).pdf"))
    }

    private func pages(_ batch: Batch) -> [PageRecord] { batch.cases.flatMap { $0.gtPages + $0.gcnPages } }

    private func waitPages(_ count: Int, _ batch: UUID, _ model: AppModel) async throws -> Batch {
        let deadline = ContinuousClock.now + .seconds(4)
        var snapshot = try await model.store.batch(batch)
        while pages(snapshot).count < count && ContinuousClock.now < deadline {
            try await Task.sleep(for: .milliseconds(35))
            snapshot = try await model.store.batch(batch)
        }
        return snapshot
    }

    private func shade(_ page: PageRecord, _ model: AppModel, _ batch: UUID) async throws -> Double {
        let file = await model.store.pageURL(batchID: batch, page: page)
        let doc = try #require(CGPDFDocument(file as CFURL))
        let pdfPage = try #require(doc.page(at: 1))
        var pixel = [UInt8](repeating: 0, count: 4)
        let bitmap = try #require(CGContext(data: &pixel, width: 1, height: 1, bitsPerComponent: 8,
                                            bytesPerRow: 4, space: CGColorSpaceCreateDeviceRGB(),
                                            bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue))
        bitmap.scaleBy(x: 1 / 120.0, y: 1 / 160.0)
        bitmap.drawPDFPage(pdfPage)
        return Double(pixel[0]) / 255
    }

    // Giữ thiết lập thật ngoài bài thử, kể cả khi quay qua thư mục khác.
    private func revisit(_ model: AppModel) {
        let defaults = UserDefaults.standard
        let first = model.exportFolder
        let initialDomain = defaults.volatileDomain(forName: UserDefaults.argumentDomain)
        var withoutExport = initialDomain
        withoutExport.removeValue(forKey: "exportFolder")
        defaults.setVolatileDomain(withoutExport, forName: UserDefaults.argumentDomain)
        let previous = defaults.object(forKey: "exportFolder")
        defer {
            if let previous { defaults.set(previous, forKey: "exportFolder") } else { defaults.removeObject(forKey: "exportFolder") }
            defaults.setVolatileDomain(initialDomain, forName: UserDefaults.argumentDomain)
        }
        for next in [first.deletingLastPathComponent().appendingPathComponent("second-export"), first] {
            var settings = initialDomain
            settings["exportFolder"] = next.path
            defaults.setVolatileDomain(settings, forName: UserDefaults.argumentDomain)
            model.exportFolder = next
        }
    }

    @Test(.serialized, arguments: [false, true])
    func returningToAFolderDoesNotEnqueueItsActiveOrHeldScanAgain(held: Bool) async throws {
        let (model, initial, input) = try await fixture(held ? 11 : 12)
        let reachedManifest = OSAllocatedUnfairLock(initialState: false)
        let finishManifest = DispatchSemaphore(value: 0)
        defer { finishManifest.signal() }
        await model.store.setFaultInjector { point in
            guard point == "beforeManifest" else { return }
            if held { throw SmartDocError.storageFull }
            reachedManifest.withLock { $0 = true }
            _ = finishManifest.wait(timeout: .now() + 8)
        }
        try pdf(0.35).write(to: input, options: .atomic)
        let deadline = ContinuousClock.now + .seconds(5)
        if held {
            while model.failedScan == nil && ContinuousClock.now < deadline { try await Task.sleep(for: .milliseconds(25)) }
            try #require(model.failedScans.count == 1)
        } else {
            while !reachedManifest.withLock({ $0 }) && ContinuousClock.now < deadline {
                try await Task.sleep(for: .milliseconds(25))
            }
            try #require(reachedManifest.withLock { $0 })
        }
        let firstID = model.failedScan?.id
        revisit(model)
        try await Task.sleep(for: .milliseconds(2400))
        finishManifest.signal()
        await model.finishReceiving()
        await model.store.setFaultInjector(nil)
        if let firstID {
            #expect(model.failedScans.map(\.id) == [firstID])
            model.retryFailedScan()
            await model.finishReceiving()
        }
        #expect(try pages(await model.store.batch(initial.id)).count == 1)
        #expect(model.failedScans.isEmpty && !FileManager.default.fileExists(atPath: input.path))
    }

    @Test func emptyFileCanFinishBeingWrittenWithoutAnotherDirectoryEvent() async throws {
        let (model, batch, input) = try await fixture(16)
        try Data().write(to: input)
        try await Task.sleep(for: .milliseconds(1900))
        #expect(try pages(await model.store.batch(batch.id)).isEmpty)
        let handle = try FileHandle(forWritingTo: input)
        try handle.write(contentsOf: pdf(0.8))
        try handle.close()
        let stored = try await waitPages(1, batch.id, model)
        await model.finishReceiving()
        try #require(pages(stored).count == 1)
        #expect(try await shade(pages(stored)[0], model, batch.id) > 0.65)
        #expect(!FileManager.default.fileExists(atPath: input.path))
    }

    @Test(.serialized, arguments: [false, true])
    func reopeningReadOnlyInboxRecognizesOnlyTheVersionAlreadySaved(overwritten: Bool) async throws {
        let (model, batch, input) = try await fixture(overwritten ? 14 : 13)
        let fm = FileManager.default
        let folder = input.deletingLastPathComponent()
        let attrs = try fm.attributesOfItem(atPath: folder.path)
        let mode = try #require(attrs[.posixPermissions] as? NSNumber)
        defer {
            try? fm.setAttributes([.posixPermissions: mode], ofItemAtPath: folder.path)
            try? fm.removeItem(at: input)
        }
        let original = try pdf(0.25)
        try original.write(to: input, options: .atomic)
        try fm.setAttributes([.posixPermissions: 0o555], ofItemAtPath: folder.path)
        let written = try await waitPages(1, batch.id, model)
        await model.finishReceiving()
        try #require(pages(written).count == 1)
        try #require(try Data(contentsOf: input) == original)
        let current = overwritten ? try pdf(0.8) : original
        if overwritten {
            let handle = try FileHandle(forWritingTo: input)
            try handle.write(contentsOf: current)
            try handle.close()
        }
        revisit(model)
        try await Task.sleep(for: .milliseconds(2900))
        await model.finishReceiving()
        let actual = try pages(await model.store.batch(batch.id))
        try #require(actual.count == (overwritten ? 2 : 1))
        #expect(try await shade(actual[0], model, batch.id) < 0.35)
        if overwritten { #expect(try await shade(actual[1], model, batch.id) > 0.65) }
        #expect(try Data(contentsOf: input) == current)
    }

    enum Scenario: Int, CaseIterable {
        case nameReusedAfterSave, newerFileDuringRetry, identicalNewFile, overwritePreservingModificationDate
        var holdsFirst: Bool { self == .newerFileDuringRetry || self == .overwritePreservingModificationDate }
    }

    @Test(.serialized, arguments: Scenario.allCases)
    func eachGenerationOfAFinderScanIsConsumedOnce(_ scenario: Scenario) async throws {
        let (model, initial, input) = try await fixture(scenario.rawValue + 18)
        let dark = try pdf(0.15), light = try pdf(0.85)
        if scenario.holdsFirst {
            await model.store.setFaultInjector { phase in
                if phase == "beforeManifest" { throw SmartDocError.storageFull }
            }
        }
        try dark.write(to: input, options: .atomic)
        let preservedDate = Date(timeIntervalSince1970: 1_700_000_000)
        if scenario == .overwritePreservingModificationDate {
            try FileManager.default.setAttributes([.modificationDate: preservedDate], ofItemAtPath: input.path)
        }
        if scenario.holdsFirst {
            let deadline = ContinuousClock.now + .seconds(5)
            while model.failedScan == nil && ContinuousClock.now < deadline { try await Task.sleep(for: .milliseconds(25)) }
            await model.store.setFaultInjector(nil)
            try #require(model.failedScan != nil)
            #expect(try Data(contentsOf: input) == dark)
        } else {
            let first = try await waitPages(1, initial.id, model)
            try #require(pages(first).count == 1)
            await model.finishReceiving()
            try #require(!FileManager.default.fileExists(atPath: input.path))
        }
        let second = scenario == .identicalNewFile ? dark : light
        if scenario == .overwritePreservingModificationDate {
            let handle = try FileHandle(forWritingTo: input)
            try handle.write(contentsOf: second)
            try handle.close()
            try FileManager.default.setAttributes([.modificationDate: preservedDate], ofItemAtPath: input.path)
            try #require(try Data(contentsOf: input) == light)
        } else {
            try second.write(to: input, options: .atomic)
        }
        if scenario.holdsFirst {
            model.retryFailedScan()
            await model.finishReceiving()
        }
        let end = try await waitPages(2, initial.id, model)
        await model.finishReceiving()
        let originals = pages(end)
        try #require(originals.count == 2, "Cả hai bản cùng tên đều phải được lưu")
        var grays: [Double] = []
        for p in originals { grays.append(try await shade(p, model, initial.id)) }
        #expect(grays[0] < 0.35 && (scenario == .identicalNewFile ? grays[1] < 0.35 : grays[1] > 0.65))
        #expect(!FileManager.default.fileExists(atPath: input.path))
        #expect(model.failedScans.isEmpty)
        try await Task.sleep(for: .milliseconds(1000))
        #expect(try pages(await model.store.batch(initial.id)).count == 2)
    }
}
