import CoreGraphics
import Foundation
import SmartDocCore
import Testing

@Suite struct CodexEnhancementIntegrityTests {
    private func fixtures() -> URL {
        if let directory = ProcessInfo.processInfo.environment["SMARTDOC_ENHANCE_FIXTURES"] {
            return URL(fileURLWithPath: directory)
        }
        return URL(fileURLWithPath: #filePath).deletingLastPathComponent().appendingPathComponent("Fixtures")
    }

    @Test func changingColourKeepsCropSourceNameRotationAndOCRVersion() async throws {
        let tmp = FileManager.default.temporaryDirectory.appendingPathComponent("Codex-Enhance-\(UUID())")
        defer { try? FileManager.default.removeItem(at: tmp) }
        let store = try BatchStore(root: tmp)
        let batch = try await store.createBatch(name: "SYNTHETIC")
        let data = try Data(contentsOf: fixtures().appendingPathComponent("desk-card-left.jpg"))
        let capture = try ScanImport.payload(fromImage: data, crop: true)
        let originalBytes = try #require(capture.original)
        let result = try await store.commit(pages: [capture], to: .newCase(batchID: batch.id))
        let firstPage = try #require(result.batch.cases.first?.gcnPages.first)
        _ = try await store.rotatePage(batchID: batch.id, caseID: result.caseID, kind: .gcn, pageID: firstPage.id)
        let named = try await store.setSerial(batchID: batch.id, caseID: result.caseID,
                                              serial: Serial("AB 123456"), status: .confirmed)
        let baseline = try await store.markExported(batch.id, revision: named.revision)
        let base = try #require(baseline.cases.first)
        let styled = try await store.setEnhancement(.color1, batchID: batch.id, caseID: result.caseID,
                                                     kind: .gcn, pageIDs: [firstPage.id])
        #expect(styled.changed == 1 && styled.blocked.isEmpty)
        #expect(styled.batch.changedSinceExport)
        let twice = try await store.setEnhancement(.color1, batchID: batch.id, caseID: result.caseID,
                                                    kind: .gcn, pageIDs: [firstPage.id])
        #expect(twice.changed == 0 && twice.batch.revision == styled.batch.revision)
        let reopened = try BatchStore(root: tmp)
        let record = try #require(try await reopened.batch(batch.id).cases.first)
        let page = try #require(record.gcnPages.first)
        #expect(page.enhancement == .color1 && page.rotation == 90)
        #expect(record.gcnVersion == base.gcnVersion && record.serial == base.serial && record.serialStatus == .confirmed)
        #expect(page.file == firstPage.file && page.originalFile == firstPage.originalFile)
        let croppedURL = await reopened.pageURL(batchID: batch.id, page: page)
        let fullURL = await reopened.baseURL(batchID: batch.id, page: page)
        #expect(try Data(contentsOf: croppedURL) == capture.data)
        #expect(try Data(contentsOf: fullURL) == originalBytes)
        let undo = try await reopened.setEnhancement(nil, batchID: batch.id, caseID: result.caseID,
                                                     kind: .gcn, pageIDs: [page.id])
        let cleared = try #require(undo.batch.cases.first?.gcnPages.first)
        #expect(cleared.enhancement == nil && cleared.rotation == 90 && cleared.originalFile == page.originalFile)
        #expect(try Data(contentsOf: fullURL) == originalBytes)
    }

    @Test func partialWriteNeverCertifiesOrDropsPages() async throws {
        let root = FileManager.default.temporaryDirectory.appendingPathComponent("Codex-Enhance-Atomic-\(UUID())")
        defer { try? FileManager.default.removeItem(at: root) }
        let store = try BatchStore(root: root)
        let batch = try await store.createBatch(name: "SYNTHETIC")
        let data = try Data(contentsOf: fixtures().appendingPathComponent("enhance-colour-sheet.jpg"))
        let shot = try ScanImport.payload(fromImage: data, crop: false)
        let result = try await store.commit(pages: [shot, shot], to: .newCaseFromGT(batchID: batch.id))
        let pages = try #require(result.batch.cases.first?.gtPages)
        try #require(pages.count == 2)
        let ids = pages.map(\.id)
        await store.setFaultInjector { stage in
            if stage == "beforeManifest" { throw CocoaError(.fileWriteUnknown) }
        }
        var failed = false
        do { _ = try await store.setEnhancement(.color1, batchID: batch.id, caseID: result.caseID, kind: .gt, pageIDs: ids) }
        catch { failed = true }
        #expect(failed)
        let fresh = try BatchStore(root: root)
        let unchanged = try await fresh.batch(batch.id)
        #expect(unchanged.revision == result.batch.revision && unchanged.cases.first?.gtPages == pages)
        let retry = try await fresh.setEnhancement(.color1, batchID: batch.id, caseID: result.caseID, kind: .gt, pageIDs: ids)
        #expect(retry.changed == 2 && retry.batch.cases.first?.gtPages.map(\.id) == ids)
        #expect(retry.batch.schemaVersion >= 3)
    }
}
