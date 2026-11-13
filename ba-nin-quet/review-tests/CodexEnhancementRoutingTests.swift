import AppKit
import Foundation
import SmartDocCore
import Testing
@testable import ReviewedAppModel

@Suite(.serialized) struct CodexEnhancementRoutingTests {
    @MainActor private func setup() async throws -> (AppModel, Batch, Batch, Data) {
        let path = try #require(ProcessInfo.processInfo.environment["SMARTDOC_ROOT"])
        try #require(path.contains("CodexRouting-"))
        let source = try #require(ProcessInfo.processInfo.environment["SMARTDOC_FAKE_SCAN_PDF"])
        let data = try Data(contentsOf: URL(fileURLWithPath: source))
        let model = AppModel.shared
        let deadline = ContinuousClock.now + .seconds(12)
        while model.batches.isEmpty || model.isReceiving {
            try #require(ContinuousClock.now < deadline)
            try await Task.sleep(for: .milliseconds(5))
        }
        model.cancelStep()
        let a = try await model.store.createBatch(name: "SYNTHETIC-A")
        let b = try await model.store.createBatch(name: "SYNTHETIC-B")
        await model.reload()
        model.selection = .batch(a.id)
        model.autoEnhance = true
        model.noteScanRequested(first: .gt)
        return (model, a, b, data)
    }

    @MainActor private func accept(_ data: Data, in model: AppModel) throws {
        let pb = NSPasteboard(name: .init("Codex-Enhance-" + UUID().uuidString))
        defer { pb.releaseGlobally() }
        try #require(pb.setData(data, forType: .pdf))
        try #require(model.receive(pasteboard: pb), "The Mac has accepted the scan")
        try #require(model.isReceiving)
    }

    @MainActor private func settle(_ model: AppModel) async throws {
        let deadline = ContinuousClock.now + .seconds(12)
        while model.isReceiving {
            try #require(ContinuousClock.now < deadline)
            try await Task.sleep(for: .milliseconds(5))
        }
    }

    @MainActor @Test func acceptedEnhancedGTStaysWithOriginalCitizenAfterCancelWaiting() async throws {
        let (model, a, b, data) = try await setup()
        try accept(data, in: model)
        model.cancelWaiting()
        model.selection = .batch(b.id)
        model.autoEnhance = false
        try await settle(model)
        let actualA = try await model.store.batch(a.id)
        let actualB = try await model.store.batch(b.id)
        #expect(actualB.cases.isEmpty, "The next citizen must never receive a previously accepted scan")
        let record = try #require(actualA.cases.first)
        #expect(record.gcnPages.isEmpty && record.gtPages.count == 1)
        #expect(record.gtPages.first?.enhancement == .color1, "Use the setting at scan time")
    }

    @MainActor @Test func completingFirstScanDoesNotDisarmSecondRequest() async throws {
        let (model, a, b, data) = try await setup()
        try accept(data, in: model)
        model.selection = .batch(b.id)
        model.autoEnhance = false
        model.noteScanRequested(first: .gcn)
        try await settle(model)
        #expect(model.awaitingScan && model.armed == .newCase(batchID: b.id), "B is still awaiting its own camera result")
        try accept(data, in: model)
        try await settle(model)
        let first = try #require(try await model.store.batch(a.id).cases.first)
        let second = try #require(try await model.store.batch(b.id).cases.first)
        #expect(first.gtPages.count == 1 && first.gcnPages.isEmpty && first.gtPages.first?.enhancement == .color1)
        #expect(second.gcnPages.count == 1 && second.gtPages.isEmpty && second.gcnPages.first?.enhancement == nil)
    }

    @MainActor private func importFile(_ data: Data, in model: AppModel) throws {
        let root = try #require(ProcessInfo.processInfo.environment["SMARTDOC_ROOT"])
        let file = URL(fileURLWithPath: root).appendingPathComponent(UUID().uuidString + ".pdf")
        try data.write(to: file)
        model.receive(files: [file])
        try #require(model.isReceiving)
    }

    @MainActor @Test func fileAcceptedBeforeSwitchMustStayInItsSelectedBatch() async throws {
        let (model, a, b, data) = try await setup()
        model.cancelStep()
        model.selection = .batch(a.id)
        try importFile(data, in: model)
        model.selection = .batch(b.id)
        try await settle(model)
        let original = try await model.store.batch(a.id)
        let next = try await model.store.batch(b.id)
        #expect(original.cases.first?.gcnPages.count == 1)
        #expect(next.cases.isEmpty, "An accepted imported file must not follow a later sidebar selection")
    }

    @MainActor @Test func twoUnarmedImportsForAStayInOneCaseWhenMovingToB() async throws {
        let (model, a, b, data) = try await setup()
        model.cancelStep()
        model.selection = .batch(a.id)
        try importFile(data, in: model)
        try importFile(data, in: model)
        model.selection = .batch(b.id)
        try await settle(model)
        let records = try await model.store.batch(a.id).cases
        let next = try await model.store.batch(b.id)
        #expect(next.cases.isEmpty)
        #expect(records.count == 1)
        let record = try #require(records.first)
        #expect(record.gcnPages.count == 1 && record.gtPages.count == 1)
    }

    @MainActor @Test func quickImportsIntoTwoBatchesStartTwoIndependentCases() async throws {
        let (model, a, b, data) = try await setup()
        model.cancelStep()
        model.selection = .batch(a.id)
        try importFile(data, in: model)
        model.selection = .batch(b.id)
        try importFile(data, in: model)
        try await settle(model)
        for id in [a.id, b.id] {
            let records = try await model.store.batch(id).cases
            #expect(records.count == 1)
            let record = try #require(records.first)
            #expect(record.gcnPages.count == 1 && record.gtPages.isEmpty)
        }
    }
}
