import AppKit
import Foundation
import SwiftUI
import Testing
@testable import SmartDocCore
@testable import ReviewedAppModel

/// Run only in an isolated AppModelReview harness with SMARTDOC_ROOT=.../CodexRouting-...,
/// one suite per process. Synthetic solid-color PDF pages contain no identity data.
@Suite(.serialized) struct AppViewedKindTests {
    @MainActor private func prepare(_ name: String) async throws -> (AppModel, UUID) {
        let root = try #require(ProcessInfo.processInfo.environment["SMARTDOC_ROOT"])
        try #require(root.contains("CodexRouting-"))
        UserDefaults.standard.set(root + "/Export", forKey: "exportFolder")
        let model = AppModel.shared
        for _ in 0..<500 {
            if !model.batches.isEmpty && !model.isReceiving { break }
            try await Task.sleep(for: .milliseconds(10))
        }
        model.cancelStep()
        model.alert = nil
        let batch = try await model.store.createBatch(name: name)
        await model.reload()
        model.selection = .batch(batch.id)
        model.selectedCase = nil
        return (model, batch.id)
    }

    private func pdf(gray: CGFloat) throws -> Data {
        let data = NSMutableData()
        var box = CGRect(x: 0, y: 0, width: 100, height: 140)
        let consumer = try #require(CGDataConsumer(data: data))
        let context = try #require(CGContext(consumer: consumer, mediaBox: &box, nil))
        context.beginPDFPage(nil)
        context.setFillColor(CGColor(gray: gray, alpha: 1))
        context.fill(box)
        context.endPDFPage()
        context.closePDF()
        return data as Data
    }

    @MainActor private func deliver(_ gray: CGFloat, to model: AppModel) async throws {
        let board = NSPasteboard(name: .init("AppViewedKind-" + UUID().uuidString))
        defer { board.releaseGlobally() }
        board.clearContents()
        #expect(board.setData(try pdf(gray: gray), forType: .pdf))
        #expect(model.receive(pasteboard: board))
        for _ in 0..<500 {
            if !model.isReceiving { break }
            try await Task.sleep(for: .milliseconds(10))
        }
        #expect(!model.isReceiving)
    }

    @MainActor @Test func firstScanOfBatchFromGTOpensGTThenGCN() async throws {
        let (model, batch) = try await prepare("first-gt")
        #expect(model.currentCase == nil, "The detail view does not exist yet when the first scan arrives")
        model.noteScanRequested(first: .gt)
        try await deliver(0.3, to: model)
        let record = try #require(model.currentCase)
        #expect(model.viewedKind == .gt, "A GT-first scan must open the GT tab")
        #expect(record.awaitsCover)

        model.noteScanRequested()
        try await deliver(0.6, to: model)
        #expect(model.currentBatch?.id == batch)
        #expect(model.currentBatch?.cases.count == 1)
        #expect(model.viewedKind == .gcn, "The GCN that just arrived must be on screen, the name comes from it")
        #expect(model.currentCase?.awaitsCover == false)
    }

    @MainActor @Test func gtFirstOpensGTWhileAnotherCaseIsOpen() async throws {
        let (model, _) = try await prepare("second-gt")
        model.noteScanRequested()
        try await deliver(0.2, to: model)
        #expect(model.viewedKind == .gcn)
        model.cancelStep()
        model.noteScanRequested(first: .gt)
        try await deliver(0.4, to: model)
        #expect(model.currentBatch?.cases.count == 2)
        #expect(model.viewedKind == .gt)
    }

    @MainActor @Test func newGCNLeavesGTTabOfPreviousCase() async throws {
        let (model, _) = try await prepare("back-to-gcn")
        model.noteScanRequested()
        try await deliver(0.2, to: model)
        model.viewedKind = .gt
        model.cancelStep()
        model.noteScanRequested()
        try await deliver(0.4, to: model)
        #expect(model.viewedKind == .gcn)
    }

    @MainActor @Test func selectingCaseOpensTabThatHasPages() async throws {
        let (model, _) = try await prepare("selection")
        model.noteScanRequested(first: .gt)
        try await deliver(0.3, to: model)
        let gtOnly = try #require(model.selectedCase)
        model.cancelStep()
        model.noteScanRequested()
        try await deliver(0.5, to: model)
        let withGCN = try #require(model.selectedCase)
        model.cancelStep()
        model.selectedCase = gtOnly
        #expect(model.viewedKind == .gt)
        model.selectedCase = withGCN
        #expect(model.viewedKind == .gcn)
        model.viewedKind = .gt
        model.selectedCase = gtOnly
        model.selectedCase = nil
        #expect(model.viewedKind == .gcn)
    }

    @MainActor @Test func userTabChoiceSurvivesUnrelatedRefresh() async throws {
        let (model, _) = try await prepare("keep-tab")
        model.noteScanRequested()
        try await deliver(0.2, to: model)
        model.viewedKind = .gt
        let same = model.selectedCase
        model.selectedCase = same
        #expect(model.viewedKind == .gt, "Reassigning the same selection must not reset the tab")
    }
}
