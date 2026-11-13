import CoreGraphics
import Foundation
import Testing
@testable import SmartDocCore

@Suite(.serialized) struct ExportPageLocationTests {
    struct Fault: Sendable {
        let kind: DocumentKind
        let index: Int
        let fileExtension: String
        let remove: Bool
    }
    static let faults = [
        Fault(kind: .gcn, index: 0, fileExtension: "jpg", remove: false),
        Fault(kind: .gt, index: 1, fileExtension: "pdf", remove: false),
        Fault(kind: .gcn, index: 2, fileExtension: "pdf", remove: true),
        Fault(kind: .gt, index: 2, fileExtension: "jpg", remove: true)
    ]

    private func paper(_ level: CGFloat) throws -> PagePayload {
        let data = NSMutableData()
        let consumer = try #require(CGDataConsumer(data: data))
        var rect = CGRect(x: 0, y: 0, width: 240, height: 360)
        let ctx = try #require(CGContext(consumer: consumer, mediaBox: &rect, nil))
        ctx.beginPDFPage(nil)
        ctx.setFillColor(gray: level, alpha: 1)
        ctx.fill(rect)
        ctx.endPDFPage()
        ctx.closePDF()
        return PagePayload(data: data as Data, fileExtension: "pdf", width: 240, height: 360)
    }

    private func failure(_ action: () async throws -> Void) async throws -> String {
        do { try await action() } catch { return error.localizedDescription }
        Issue.record("Phải báo lỗi")
        return ""
    }

    @Test(.serialized, arguments: faults)
    func localizesFaultWithoutReplacingKnownGoodOutput(_ fault: Fault) async throws {
        let root = FileManager.default.temporaryDirectory.appendingPathComponent("CodexDeskApp-export-location-\(UUID())")
        defer { try? FileManager.default.removeItem(at: root) }
        let store = try BatchStore(root: root.appendingPathComponent("Batches"))
        let batch = try await store.createBatch(name: "9.11.39am")
        let good = try paper(0.2)
        var cases: [UUID] = []
        for serial in ["AB 110001", "CD 220002", "KH 440004"] {
            let id = try await store.commit(pages: [good, good, good], to: .newCase(batchID: batch.id)).caseID
            _ = try await store.commit(pages: [good, good, good], to: .gt(batchID: batch.id, caseID: id))
            _ = try await store.setSerial(batchID: batch.id, caseID: id, serial: Serial(serial), status: .confirmed)
            cases.append(id)
        }
        let complete = try await store.batch(batch.id)
        let output = root.appendingPathComponent("out")
        let saved = try await BatchExporter.export(batch: complete, store: store, destination: output)
        let zip = try Data(contentsOf: saved.zip)
        let files = try FileManager.default.contentsOfDirectory(at: saved.folder, includingPropertiesForKeys: nil)
        let bytes = try files.map { try Data(contentsOf: $0) }
        let id = cases[1]
        let record = try #require(complete.cases.first { $0.id == id })
        let page = record.pages(fault.kind)[fault.index]
        let broken = PagePayload(data: Data("synthetic invalid source".utf8), fileExtension: fault.fileExtension, width: 240, height: 360)
        let target = ScanTarget.recapture(batchID: batch.id, caseID: id, kind: fault.kind, pageID: page.id)
        let corrupt = try await store.commit(pages: [broken], to: target).batch
        let changed = try #require(corrupt.cases.first { $0.id == id }).pages(fault.kind)[fault.index]
        if fault.remove { try FileManager.default.removeItem(at: await store.pageURL(batchID: batch.id, page: changed)) }
        let before = try await store.batch(batch.id)
        let exportError = try await failure {
            _ = try await BatchExporter.export(batch: before, store: store, destination: output, conflict: .replace)
        }
        let driveError = try await failure {
            _ = try await BatchExporter.uploadFiles(batch: before, store: store)
        }
        for error in [exportError, driveError] {
            #expect(error.contains("CD 220002") && error.contains(fault.kind.rawValue))
            #expect(error.localizedStandardContains("trang \(fault.index + 1)"))
            #expect(!error.contains(root.path))
        }
        #expect(exportError == driveError)
        #expect(try Data(contentsOf: saved.zip) == zip)
        #expect(try files.map { try Data(contentsOf: $0) } == bytes)
        #expect(try await store.batch(batch.id) == before)
        #expect(try FileManager.default.contentsOfDirectory(atPath: output.path).sorted() == [saved.folder.lastPathComponent, saved.zip.lastPathComponent].sorted())
        let repaired = try await store.commit(pages: [try paper(0.8)], to: target).batch
        let fixedOutput = root.appendingPathComponent("fixed")
        #expect(try await BatchExporter.export(batch: repaired, store: store, destination: fixedOutput).fileCount == 6)
        #expect(try await BatchExporter.uploadFiles(batch: repaired, store: store).count == 6)
    }

    @Test func badDestinationAndLegacyWriterAreNotBlamedOnASourcePage() async throws {
        let root = FileManager.default.temporaryDirectory.appendingPathComponent("CodexDeskApp-export-control-\(UUID())")
        defer { try? FileManager.default.removeItem(at: root) }
        let store = try BatchStore(root: root.appendingPathComponent("Batches"))
        let batch = try await store.createBatch(name: "9.11.39pm")
        let good = try paper(0.6)
        let record = try await store.commit(pages: [good], to: .newCase(batchID: batch.id))
        _ = try await store.setSerial(batchID: batch.id, caseID: record.caseID, serial: Serial("AB 112233"), status: .confirmed)
        let ready = try await store.batch(batch.id)
        let notAFolder = root.appendingPathComponent("busy")
        try Data([1]).write(to: notAFolder)
        let storageError = try await failure {
            _ = try await BatchExporter.export(batch: ready, store: store, destination: notAFolder)
        }
        #expect(!storageError.contains("AB 112233") && !storageError.localizedStandardContains("trang 1"))
        let missing = root.appendingPathComponent("no-page.pdf")
        #expect(throws: SmartDocError.invalidImage) {
            try PDFComposer.write([.pdf(url: missing, rotation: 0)], to: root.appendingPathComponent("result.pdf"))
        }
    }
}
