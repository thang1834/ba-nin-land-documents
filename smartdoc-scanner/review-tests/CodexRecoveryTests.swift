import AppKit
import Foundation
import Testing
@testable import SmartDocCore
@testable import ReviewedAppModel

@Suite(.serialized) struct CodexRecoveryTests {
    @MainActor @Test func successfulNewScanMustNotEraseAnUnrecoveredScan() async throws {
        let root = try #require(ProcessInfo.processInfo.environment["SMARTDOC_ROOT"])
        #expect(root.contains("CodexRouting-"))
        let previousExport = UserDefaults.standard.object(forKey: "exportFolder")
        UserDefaults.standard.set(root + "/Export", forKey: "exportFolder")
        defer {
            if let previousExport { UserDefaults.standard.set(previousExport, forKey: "exportFolder") }
            else { UserDefaults.standard.removeObject(forKey: "exportFolder") }
        }
        let model = AppModel.shared
        for _ in 0..<400 {
            if !model.batches.isEmpty { break }
            try await Task.sleep(for: .milliseconds(10))
        }
        let pdf = NSMutableData()
        var box = CGRect(x: 0, y: 0, width: 100, height: 140)
        let consumer = try #require(CGDataConsumer(data: pdf))
        let context = try #require(CGContext(consumer: consumer, mediaBox: &box, nil))
        context.beginPDFPage(nil)
        context.setFillColor(CGColor(gray: 0.4, alpha: 1))
        context.fill(box)
        context.endPDFPage()
        context.closePDF()
        let payloads = try ScanImport.payloads(fromPDF: pdf as Data)
        let a = try await model.store.createBatch(name: "recovery-A")
        let (withGCN, caseID) = try await model.store.addPages(batchID: a.id, caseID: nil, kind: .gcn, images: payloads)
        await model.reload()
        model.selection = .batch(a.id)
        model.beginGT(for: try #require(withGCN.cases.first))
        await model.store.setFaultInjector { point in
            if point == "beforeManifest" { throw SmartDocError.storageFull }
        }
        let board = NSPasteboard(name: .init("CodexRecovery-" + UUID().uuidString))
        defer { board.releaseGlobally() }
        #expect(board.setData(pdf as Data, forType: .pdf))
        #expect(model.receive(pasteboard: board))
        for _ in 0..<400 {
            if !model.isReceiving { break }
            try await Task.sleep(for: .milliseconds(10))
        }
        let failedID = try #require(model.failedScan?.id)
        #expect(model.failedScan?.target == .gt(batchID: a.id, caseID: caseID))
        await model.store.setFaultInjector(nil)
        // These actions remain available with the recovery banner showing.
        model.cancelStep()
        model.alert = nil
        #expect(model.receive(pasteboard: board))
        for _ in 0..<400 {
            if !model.isReceiving { break }
            try await Task.sleep(for: .milliseconds(10))
        }
        let stored = try await model.store.batch(a.id)
        #expect(stored.cases.count == 2, "Positive control: the later new scan committed successfully")
        #expect(stored.cases.first { $0.id == caseID }?.gtPages.count == 0)
        #expect(model.failedScan?.id == failedID, "A later success must not clear the sole recovery copy of the earlier failed GT")
    }
}
