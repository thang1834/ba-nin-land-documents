import AppKit
import Foundation
import PDFKit
import Testing
@testable import SmartDocCore
@testable import ReviewedAppModel

/// Run in an isolated test target containing an unchanged copy of App/macOS/AppModel.swift.
/// SMARTDOC_ROOT must point to disposable test storage before AppModel.shared initializes.
@Suite(.serialized) struct CodexScanRoutingTests {
    @MainActor @Test func changingBatchMustNotDiscardReceivedGT() async throws {
        let configured = try #require(ProcessInfo.processInfo.environment["SMARTDOC_ROOT"])
        #expect(configured.contains("CodexRouting-"))
        let previousExport = UserDefaults.standard.object(forKey: "exportFolder")
        UserDefaults.standard.set(configured + "/Export", forKey: "exportFolder")
        defer {
            if let previousExport { UserDefaults.standard.set(previousExport, forKey: "exportFolder") }
            else { UserDefaults.standard.removeObject(forKey: "exportFolder") }
        }
        let model = AppModel.shared
        for _ in 0..<400 {
            if !model.batches.isEmpty { break }
            try await Task.sleep(for: .milliseconds(10))
        }
        #expect(!model.batches.isEmpty)

        let pdf = NSMutableData()
        var box = CGRect(x: 0, y: 0, width: 100, height: 140)
        let consumer = try #require(CGDataConsumer(data: pdf))
        let context = try #require(CGContext(consumer: consumer, mediaBox: &box, nil))
        context.beginPDFPage(nil)
        context.setFillColor(CGColor(gray: 0.5, alpha: 1))
        context.fill(box)
        context.endPDFPage()
        context.closePDF()
        let payload = try ScanImport.payloads(fromPDF: pdf as Data)

        let first = try await model.store.createBatch(name: "routing-A")
        let (withGCN, caseID) = try await model.store.addPages(batchID: first.id, caseID: nil, kind: .gcn, images: payload)
        let second = try await model.store.createBatch(name: "routing-B")
        await model.reload()
        model.selection = .batch(first.id)
        let record = try #require(withGCN.cases.first)
        model.beginGT(for: record)
        // Sidebar selection remains enabled while waiting for the GT scan.
        model.selection = .batch(second.id)
        model.alert = nil
        let pasteboard = NSPasteboard(name: .init("CodexRouting-" + UUID().uuidString))
        defer { pasteboard.releaseGlobally() }
        pasteboard.clearContents()
        #expect(pasteboard.setData(pdf as Data, forType: .pdf))
        #expect(model.receive(pasteboard: pasteboard))
        for _ in 0..<400 {
            if !model.isReceiving { break }
            try await Task.sleep(for: .milliseconds(10))
        }
        #expect(!model.isReceiving)
        let original = try await model.store.batch(first.id)
        let other = try await model.store.batch(second.id)
        let originalRecord = try #require(original.cases.first { $0.id == caseID })
        #expect(originalRecord.gtPages.count == 1, "Received GT must remain attached to its original case after switching the sidebar batch")
        #expect(other.cases.isEmpty)
        #expect(model.alert == nil, "The accepted scan must not end in caseNotFound and disappear from both batches")
    }
}
