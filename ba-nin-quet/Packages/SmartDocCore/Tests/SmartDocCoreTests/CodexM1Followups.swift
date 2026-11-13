import Foundation
import CoreGraphics
import ImageIO
import UniformTypeIdentifiers
import Testing
@testable import SmartDocCore

private func reviewM1Directory() throws -> URL {
    let url = FileManager.default.temporaryDirectory.appendingPathComponent("Codex-M1-" + UUID().uuidString)
    try FileManager.default.createDirectory(at: url, withIntermediateDirectories: true)
    return url
}

private func reviewM1Image() -> PagePayload {
    let context = CGContext(data: nil, width: 64, height: 64, bitsPerComponent: 8, bytesPerRow: 0,
        space: CGColorSpaceCreateDeviceRGB(), bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue)!
    context.setFillColor(CGColor(gray: 1, alpha: 1))
    context.fill(CGRect(x: 0, y: 0, width: 64, height: 64))
    let bytes = NSMutableData()
    let destination = CGImageDestinationCreateWithData(bytes, UTType.jpeg.identifier as CFString, 1, nil)!
    CGImageDestinationAddImage(destination, context.makeImage()!, nil)
    precondition(CGImageDestinationFinalize(destination))
    return PagePayload(jpeg: bytes as Data, width: 64, height: 64)
}

private func reviewM1Contains(_ bytes: Data, in folder: URL) -> Bool {
    guard let enumerator = FileManager.default.enumerator(at: folder, includingPropertiesForKeys: [.isRegularFileKey]) else { return false }
    for case let file as URL in enumerator {
        if (try? file.resourceValues(forKeys: [.isRegularFileKey]).isRegularFile) == true,
           (try? Data(contentsOf: file)) == bytes { return true }
    }
    return false
}

@Suite struct CodexM1Followups {
    @Test func rollbackMustRetainBackupIfRestoreIsBlocked() async throws {
        struct Interrupted: Error {}
        let root = try reviewM1Directory()
        defer { try? FileManager.default.removeItem(at: root) }
        let store = try BatchStore(root: root.appendingPathComponent("store"))
        let batch = try await store.createBatch(name: "6.11.26am")
        let (_, id) = try await store.addPages(batchID: batch.id, caseID: nil, kind: .gcn, images: [reviewM1Image()])
        let ready = try await store.setSerial(batchID: batch.id, caseID: id, serial: Serial("AB 123456"), status: .confirmed)
        let destination = root.appendingPathComponent("output")
        let folder = destination.appendingPathComponent("6.11.26am")
        try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
        try Data("old folder".utf8).write(to: folder.appendingPathComponent("KEEP.txt"))
        let zip = destination.appendingPathComponent("6.11.26am.zip")
        let oldZip = Data("UNIQUE OLD ZIP CONTENT".utf8)
        try oldZip.write(to: zip)
        var failed = false
        do {
            _ = try await BatchExporter.export(batch: ready, store: store, destination: destination,
                conflict: .replace, publishFault: {
                    try Data("concurrent writer".utf8).write(to: zip)
                    throw Interrupted()
                })
        } catch { failed = true }
        let retainedOldZip = reviewM1Contains(oldZip, in: destination)
        #expect(failed)
        #expect(retainedOldZip, "Rollback failure must retain the old ZIP in recovery storage")
    }

    @Test func adHocSignatureDoesNotEstablishPublisherTrust() throws {
        let root = try reviewM1Directory()
        defer { try? FileManager.default.removeItem(at: root) }
        let app = root.appendingPathComponent("Untrusted.app")
        let executable = app.appendingPathComponent("Contents/MacOS/ReviewStub")
        try FileManager.default.createDirectory(at: executable.deletingLastPathComponent(), withIntermediateDirectories: true)
        try FileManager.default.copyItem(at: URL(fileURLWithPath: "/usr/bin/true"), to: executable)
        let info: [String: Any] = ["CFBundleIdentifier": "local.codex.smartdoc-review", "CFBundleExecutable": "ReviewStub",
            "CFBundlePackageType": "APPL", "CFBundleShortVersionString": "999.0.0", "CFBundleVersion": "999"]
        try PropertyListSerialization.data(fromPropertyList: info, format: .xml, options: 0)
            .write(to: app.appendingPathComponent("Contents/Info.plist"))
        let process = Process()
        process.executableURL = URL(fileURLWithPath: "/usr/bin/codesign")
        process.arguments = ["--force", "--sign", "-", app.path]
        process.standardOutput = FileHandle.nullDevice
        process.standardError = FileHandle.nullDevice
        try process.run()
        process.waitUntilExit()
        #expect(process.terminationStatus == 0)
        let current = AppIdentity(bundleID: "local.codex.smartdoc-review", version: "1.0.0", build: 1, teamID: nil)
        var refused = false
        do { try AppUpdater.validate(app: app, running: current) } catch { refused = true }
        #expect(refused, "An untrusted ad-hoc package must not become trusted because both Team IDs are nil")
        #expect(throws: UpdateError.self) { try AppUpdater.verifySignature(of: app, expectedTeam: "NOT_THE_SIGNER") }
    }
    @Test func readsSmallArchiveWithZIP64Sizes() throws {
        let root = try reviewM1Directory()
        defer { try? FileManager.default.removeItem(at: root) }
        let zip = root.appendingPathComponent("apple-style.zip")
        let fixture = Data(base64Encoded: "UEsDBC0AAAgIAAAAAABT+uVm//////////8RABQAQUIgMTIzNDU2LUdDTi5wZGYBABAALQAAAAAAAAAvAAAAAAAAAFMNcHHTNdQz4QqO9AvxcA3xdFYIcg3zdA1XcPOMCAkNclXw9/OJ5FJVdfV34wIAUEsBAi0DLQAACAgAAAAAAFP65Wb//////////xEAFAAAAAAAAAAAAICBAAAAAEFCIDEyMzQ1Ni1HQ04ucGRmAQAQAC0AAAAAAAAALwAAAAAAAABQSwUGAAAAAAEAAQBTAAAAcgAAAAAA")!
        try fixture.write(to: zip)
        let extraction = try ZipReader.extractPDFs(zip: zip, into: root.appendingPathComponent("out"))
        #expect(extraction.pdfFiles.count == 1)
        #expect(try Data(contentsOf: extraction.pdfFiles[0]) == Data("%PDF-1.4\nSYNTHETIC REVIEW FIXTURE ONLY\n%%EOF\n".utf8))
    }

}
