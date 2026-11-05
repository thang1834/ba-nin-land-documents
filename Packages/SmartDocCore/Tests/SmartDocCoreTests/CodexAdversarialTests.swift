import Foundation
import CoreGraphics
import ImageIO
import UniformTypeIdentifiers
import Testing
@testable import SmartDocCore

private func codexDirectory() throws -> URL {
    let url = FileManager.default.temporaryDirectory.appendingPathComponent("Codex-SmartDoc-" + UUID().uuidString)
    try FileManager.default.createDirectory(at: url, withIntermediateDirectories: true)
    return url
}

private func codexImage() -> PagePayload {
    let context = CGContext(data: nil, width: 64, height: 64, bitsPerComponent: 8, bytesPerRow: 0,
                            space: CGColorSpaceCreateDeviceRGB(), bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue)!
    context.setFillColor(CGColor(gray: 1, alpha: 1))
    context.fill(CGRect(x: 0, y: 0, width: 64, height: 64))
    let data = NSMutableData()
    let destination = CGImageDestinationCreateWithData(data, UTType.jpeg.identifier as CFString, 1, nil)!
    CGImageDestinationAddImage(destination, context.makeImage()!, nil)
    precondition(CGImageDestinationFinalize(destination))
    return PagePayload(jpeg: data as Data, width: 64, height: 64)
}

@Suite struct CodexAdversarialTests {
    @Test func exportMustNotDeletePreexistingFolder() async throws {
        let root = try codexDirectory()
        defer { try? FileManager.default.removeItem(at: root) }
        let store = try BatchStore(root: root.appendingPathComponent("store"))
        let batch = try await store.createBatch(name: "6.11.26am")
        let (_, id) = try await store.addPages(batchID: batch.id, caseID: nil, kind: .gcn, images: [codexImage()])
        let ready = try await store.setSerial(batchID: batch.id, caseID: id, serial: Serial("AB 123456"), status: .confirmed)
        let destination = root.appendingPathComponent("output")
        let existing = destination.appendingPathComponent("6.11.26am")
        try FileManager.default.createDirectory(at: existing, withIntermediateDirectories: true)
        let sentinel = existing.appendingPathComponent("KEEP.txt")
        try Data("previous export must survive".utf8).write(to: sentinel)
        var refused = false
        do { _ = try await BatchExporter.export(batch: ready, store: store, destination: destination) }
        catch { refused = true }
        #expect(refused, "Existing export requires an explicit overwrite policy")
        #expect(FileManager.default.fileExists(atPath: sentinel.path), "Existing destination content must survive")
    }

    @Test func manifestIdentityMismatchMustNotDeleteAnotherBatch() async throws {
        let root = try codexDirectory()
        defer { try? FileManager.default.removeItem(at: root) }
        let store = try BatchStore(root: root)
        let first = try await store.createBatch(name: "first")
        let second = try await store.createBatch(name: "second")
        _ = try await store.addPages(batchID: first.id, caseID: nil, kind: .gcn, images: [codexImage()])
        let (secondWithPages, _) = try await store.addPages(batchID: second.id, caseID: nil, kind: .gcn, images: [codexImage()])
        let originalPage = await store.pageURL(batchID: second.id, page: secondWithPages.cases[0].gcnPages[0])
        let firstManifest = root.appendingPathComponent(first.id.uuidString).appendingPathComponent("manifest.json")
        var object = try JSONSerialization.jsonObject(with: Data(contentsOf: firstManifest)) as! [String: Any]
        object["id"] = second.id.uuidString
        try JSONSerialization.data(withJSONObject: object).write(to: firstManifest)
        let reopened = try BatchStore(root: root)
        let result = await reopened.loadAll()
        #expect(FileManager.default.fileExists(atPath: originalPage.path), "Corrupt manifest must not delete another batch's page")
        #expect(result.damaged.count == 1, "Mismatched folder/manifest identity must be quarantined")
    }
}
