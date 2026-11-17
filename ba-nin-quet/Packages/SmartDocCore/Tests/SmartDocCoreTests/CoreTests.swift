import AppKit
import CoreGraphics
import CoreText
import Foundation
import ImageIO
import Testing
import UniformTypeIdentifiers
import Vision
@testable import SmartDocCore

// Mọi dữ liệu trong test đều giả.

private func tempDir() throws -> URL {
    let url = FileManager.default.temporaryDirectory.appendingPathComponent("smartdoc-\(UUID().uuidString)")
    try FileManager.default.createDirectory(at: url, withIntermediateDirectories: true)
    return url
}

private func jpeg(width: Int = 400, height: Int = 300, text: String? = nil, scale: CGFloat = 60,
                  background: CGColor = CGColor(red: 1, green: 1, blue: 1, alpha: 1)) -> PagePayload {
    let ctx = CGContext(data: nil, width: width, height: height, bitsPerComponent: 8, bytesPerRow: 0,
                        space: CGColorSpace(name: CGColorSpace.sRGB)!,
                        bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue)!
    ctx.setFillColor(background)
    ctx.fill(CGRect(x: 0, y: 0, width: width, height: height))
    if let text {
        let font = CTFontCreateWithName("Helvetica-Bold" as CFString, scale, nil)
        let attrs: [NSAttributedString.Key: Any] = [
            NSAttributedString.Key(kCTFontAttributeName as String): font,
            NSAttributedString.Key(kCTForegroundColorAttributeName as String): CGColor(red: 0, green: 0, blue: 0, alpha: 1),
        ]
        let line = CTLineCreateWithAttributedString(NSAttributedString(string: text, attributes: attrs))
        ctx.textPosition = CGPoint(x: CGFloat(width) * 0.08, y: CGFloat(height) * 0.45)
        CTLineDraw(line, ctx)
    }
    let data = NSMutableData()
    let dest = CGImageDestinationCreateWithData(data, UTType.jpeg.identifier as CFString, 1, nil)!
    CGImageDestinationAddImage(dest, ctx.makeImage()!, [kCGImageDestinationLossyCompressionQuality: 0.9] as CFDictionary)
    CGImageDestinationFinalize(dest)
    return PagePayload(jpeg: data as Data, width: width, height: height)
}

private func run(_ path: String, _ args: [String]) throws -> (Int32, String) {
    let p = Process()
    p.executableURL = URL(fileURLWithPath: path)
    p.arguments = args
    let pipe = Pipe()
    p.standardOutput = pipe
    p.standardError = pipe
    try p.run()
    let out = pipe.fileHandleForReading.readDataToEndOfFile()
    p.waitUntilExit()
    return (p.terminationStatus, String(decoding: out, as: UTF8.self))
}

@Suite struct NamingTests {
    @Test func canonicalNames() {
        let s = Serial("ab123456")!
        #expect(s.description == "AB 123456")
        #expect(Naming.fileName(serial: s, kind: .gcn) == "AB 123456-GCN.pdf")
        #expect(Naming.fileName(serial: Serial("Q 616000")!, kind: .gt) == "Q 616000-GT.pdf")
        #expect(Serial("AB 12345678")?.digits == "12345678")
        #expect(Serial("đa 123456")?.letters == "ĐA")
    }

    @Test func rejectsBadSerials() {
        for bad in ["", "123456", "ABC 123456", "AB 12345", "AB 123456789", "AB", "A B 123456"] {
            #expect(Serial(bad) == nil, "\(bad)")
        }
    }

    @Test func parsesBothStyles() {
        let new = Naming.parse(fileName: "AB 123456-GCN.pdf")!
        #expect(new.isCanonical && new.kind == .gcn && new.serial?.compact == "AB123456")
        let old = Naming.parse(fileName: "AB 123456 - GT.pdf")!
        #expect(!old.isCanonical && old.kind == .gt && old.serial?.compact == "AB123456")
        #expect(Naming.parse(fileName: "ghi chu.pdf") == nil)
        #expect(Naming.parse(fileName: "AB 123456-GCN.jpg") == nil)
    }

    @Test func batchNames() {
        var cal = Calendar(identifier: .gregorian)
        cal.timeZone = TimeZone(secondsFromGMT: 7 * 3600)!
        func at(_ d: Int, _ m: Int, _ h: Int) -> Date {
            cal.date(from: DateComponents(year: 2026, month: m, day: d, hour: h))!
        }
        #expect(Naming.batchName(for: at(6, 11, 8), calendar: cal) == "06.11.26")
        #expect(Naming.batchName(for: at(6, 11, 14), calendar: cal) == "06.11.26")
        for name in ["06.11.26", "6.11.26", "6.11.26am", "6.11.26PM-2", "06.11.2026-3"] {
            #expect(Naming.batchDate(from: name, calendar: cal) == at(6, 11, 0))
        }
        for name in ["31.2.26am", "6.13.26", "6.11.26pm-copy", "Tài liệu khác"] {
            #expect(Naming.batchDate(from: name, calendar: cal) == nil)
        }
    }

    @Test func sanitizesBatchName() {
        #expect(Naming.sanitizedBatchName("../x") == "-x")
        #expect(Naming.sanitizedBatchName("/etc/x") == "-etc-x")
        #expect(Naming.sanitizedBatchName("a:b") == "a-b")
        #expect(Naming.sanitizedBatchName(".an") == "an")
        #expect(Naming.sanitizedBatchName("  6.11.26am ") == "6.11.26am")
        #expect(Naming.sanitizedBatchName("   ") == "lo-chua-dat-ten")
        #expect(Naming.sanitizedBatchName("") == "lo-chua-dat-ten")
    }
}

@Suite struct PolicyTests {
    private func c(_ s: String, _ v: Int, _ conf: Float = 1) -> SerialCandidate {
        SerialCandidate(serial: Serial(s)!, votes: v, confidence: conf)
    }

    @Test func autoOnlyWhenUniqueStrongConfident() {
        #expect(SerialPolicy.decide([c("AB 123456", 2)]).0 == .auto)
        #expect(SerialPolicy.decide([c("AB 123456", 1)]).0 == .suggested)
        #expect(SerialPolicy.decide([c("AB 123456", 3, 0.5)]).0 == .suggested)
        #expect(SerialPolicy.decide([]).0 == .missing)
    }

    @Test func twoCandidatesNeverAuto() {
        let (status, serial, suggestion) = SerialPolicy.decide([c("AB 123456", 6), c("AB 123457", 1)])
        #expect(status == .suggested)
        #expect(serial == nil)
        #expect(suggestion?.compact == "AB123456")
    }

    @Test func singleLetterIsNeverAuto() {
        #expect(SerialPolicy.decide([c("Q 123456", 8)]).0 == .suggested)
        #expect(SerialPolicy.decide([c("Q 123456", 8)]).2?.compact == "Q123456")
        #expect(SerialPolicy.decide([c("AB 123456", 2)]).0 == .auto)
    }

    @Test func suggestionNeverNamesTheCase() {
        #expect(SerialPolicy.decide([c("AB 123456", 1)]).1 == nil)
        #expect(!SerialStatus.suggested.isNamed && !SerialStatus.missing.isNamed && !SerialStatus.pending.isNamed)
    }
}

@Suite struct ReaderTests {
    @Test func readsFakeSerialEndToEnd() throws {
        let page = jpeg(width: 1800, height: 1200, text: "AB 123456", scale: 150)
        let reading = try #require(SerialReader().read(jpeg: page.data))
        #expect(reading.candidates.contains { $0.serial == Serial("AB 123456") })
        #expect(reading.variantsRun == SerialReader.variants.count)
    }

    @Test func noSerialMeansMissing() throws {
        let page = jpeg(width: 1200, height: 800, text: "HELLO", scale: 120)
        let reading = try #require(SerialReader().read(jpeg: page.data))
        #expect(reading.status == .missing)
        #expect(reading.serial == nil)
    }
}

@Suite struct StoreTests {
    enum Crash: Error { case now }

    @Test func persistsAcrossReopen() async throws {
        let root = try tempDir()
        let store = try BatchStore(root: root)
        let batch = try await store.createBatch(name: "6.11.26am")
        let (b, id) = try await store.addPages(batchID: batch.id, caseID: nil, kind: .gcn, images: [jpeg(), jpeg()])
        #expect(b.cases.count == 1)
        _ = try await store.addPages(batchID: batch.id, caseID: id, kind: .gt, images: [jpeg()])
        let reopened = await (try BatchStore(root: root)).loadAll()
        #expect(reopened.batches.first?.cases.first?.gcnPages.count == 2)
        #expect(reopened.batches.first?.cases.first?.gtPages.count == 1)
    }

    @Test func crashAtEveryPointLeavesValidBatch() async throws {
        for point in ["afterStaging", "afterMove", "beforeManifest"] {
            let root = try tempDir()
            let store = try BatchStore(root: root)
            let batch = try await store.createBatch(name: "a")
            let (_, id) = try await store.addPages(batchID: batch.id, caseID: nil, kind: .gcn, images: [jpeg()])
            await store.setFaultInjector { if $0 == point { throw Crash.now } }
            await #expect(throws: Crash.self) {
                _ = try await store.addPages(batchID: batch.id, caseID: id, kind: .gt, images: [jpeg(), jpeg()])
            }
            let reopened = try BatchStore(root: root)
            let result = await reopened.loadAll()
            let loaded = try #require(result.batches.first)
            #expect(result.damaged.isEmpty)
            #expect(loaded.cases[0].gcnPages.count == 1)
            #expect(loaded.cases[0].gtPages.isEmpty)
            let pages = root.appendingPathComponent(batch.id.uuidString).appendingPathComponent("pages")
            #expect(try FileManager.default.contentsOfDirectory(atPath: pages.path).count == 1, "\(point)")
            let staged = root.appendingPathComponent(batch.id.uuidString).appendingPathComponent("staging")
            #expect(try FileManager.default.contentsOfDirectory(atPath: staged.path).isEmpty)
        }
    }

    @Test func crashAfterManifestKeepsNewPages() async throws {
        let root = try tempDir()
        let store = try BatchStore(root: root)
        let batch = try await store.createBatch(name: "a")
        await store.setFaultInjector { if $0 == "afterManifest" { throw Crash.now } }
        await #expect(throws: Crash.self) {
            _ = try await store.addPages(batchID: batch.id, caseID: nil, kind: .gcn, images: [jpeg()])
        }
        let result = await (try BatchStore(root: root)).loadAll()
        #expect(result.batches.first?.cases.count == 1)
    }

    @Test func failedRecaptureKeepsOldPage() async throws {
        let root = try tempDir()
        let store = try BatchStore(root: root)
        let batch = try await store.createBatch(name: "a")
        let (b, id) = try await store.addPages(batchID: batch.id, caseID: nil, kind: .gcn, images: [jpeg()])
        let old = b.cases[0].gcnPages[0]
        await store.setFaultInjector { if $0 == "beforeManifest" { throw Crash.now } }
        await #expect(throws: Crash.self) {
            _ = try await store.replacePage(batchID: batch.id, caseID: id, kind: .gcn, pageID: old.id, image: jpeg(width: 800, height: 600))
        }
        let result = await (try BatchStore(root: root)).loadAll()
        let page = try #require(result.batches.first?.cases.first?.gcnPages.first)
        #expect(page.file == old.file)
        let url = await store.pageURL(batchID: batch.id, page: page)
        #expect(FileManager.default.fileExists(atPath: url.path))
    }

    @Test func recaptureReplacesFileAndKeepsPosition() async throws {
        let store = try BatchStore(root: tempDir())
        let batch = try await store.createBatch(name: "a")
        let (b, id) = try await store.addPages(batchID: batch.id, caseID: nil, kind: .gcn, images: [jpeg(), jpeg()])
        let first = b.cases[0].gcnPages[0]
        let after = try await store.replacePage(batchID: batch.id, caseID: id, kind: .gcn, pageID: first.id, image: jpeg(width: 800, height: 600))
        #expect(after.cases[0].gcnPages[0].id == first.id)
        #expect(after.cases[0].gcnPages[0].width == 800)
        let oldURL = await store.pageURL(batchID: batch.id, page: first)
        #expect(!FileManager.default.fileExists(atPath: oldURL.path))
    }

    @Test func blocksDuplicateSerial() async throws {
        let store = try BatchStore(root: tempDir())
        let batch = try await store.createBatch(name: "a")
        let (_, a) = try await store.addPages(batchID: batch.id, caseID: nil, kind: .gcn, images: [jpeg()])
        let (_, b) = try await store.addPages(batchID: batch.id, caseID: nil, kind: .gcn, images: [jpeg()])
        let serial = Serial("AB 123456")
        _ = try await store.setSerial(batchID: batch.id, caseID: a, serial: serial, status: .auto)
        await #expect(throws: SmartDocError.duplicateSerial("AB 123456")) {
            _ = try await store.setSerial(batchID: batch.id, caseID: b, serial: serial, status: .confirmed)
        }
        let loaded = try await store.batch(batch.id)
        #expect(loaded.cases.first { $0.id == b }?.serial == nil)
    }

    @Test func damagedManifestIsKeptNotOverwritten() async throws {
        let root = try tempDir()
        let store = try BatchStore(root: root)
        let batch = try await store.createBatch(name: "a")
        let manifest = root.appendingPathComponent(batch.id.uuidString).appendingPathComponent("manifest.json")
        try Data("hỏng".utf8).write(to: manifest)
        let result = await (try BatchStore(root: root)).loadAll()
        #expect(result.batches.isEmpty)
        #expect(result.damaged.count == 1)
        #expect(String(decoding: try Data(contentsOf: manifest), as: UTF8.self) == "hỏng")
    }

    @Test func newerSchemaIsRefused() async throws {
        let root = try tempDir()
        let store = try BatchStore(root: root)
        let batch = try await store.createBatch(name: "a")
        let manifest = root.appendingPathComponent(batch.id.uuidString).appendingPathComponent("manifest.json")
        var text = String(decoding: try Data(contentsOf: manifest), as: UTF8.self)
        text = text.replacingOccurrences(of: "\"schemaVersion\" : \(Batch.currentSchema)", with: "\"schemaVersion\" : 99")
        try Data(text.utf8).write(to: manifest)
        let result = await (try BatchStore(root: root)).loadAll()
        #expect(result.damaged.count == 1)
    }

    @Test func deleteInterruptedIsFinishedOnReopen() async throws {
        let root = try tempDir()
        let store = try BatchStore(root: root)
        let batch = try await store.createBatch(name: "a")
        try FileManager.default.moveItem(at: root.appendingPathComponent(batch.id.uuidString),
                                         to: root.appendingPathComponent(".trash-\(batch.id.uuidString)"))
        _ = await (try BatchStore(root: root)).loadAll()
        #expect(try FileManager.default.contentsOfDirectory(atPath: root.path).isEmpty)
    }

    @Test func rootExcludedFromBackup() throws {
        let root = try tempDir()
        _ = try BatchStore(root: root)
        #expect(try root.resourceValues(forKeys: [.isExcludedFromBackupKey]).isExcludedFromBackup == true)
    }
}

@Suite struct PDFAndZipTests {
    @Test func layoutKeepsAspectAndOrientation() {
        let (page, frame) = PDFComposer.layout(contentSize: CGSize(width: 4000, height: 3000))
        #expect(page.width > page.height)
        #expect(abs(frame.width / frame.height - 4.0 / 3.0) < 0.001)
        let (tall, _) = PDFComposer.layout(contentSize: CGSize(width: 3000, height: 4000))
        #expect(tall.height > tall.width)
        #expect(frame.minX >= PDFComposer.margin - 0.01 && frame.minY >= PDFComposer.margin - 0.01)
    }

    @Test func writesA4PdfWithoutTextLayer() throws {
        let dir = try tempDir()
        let image = dir.appendingPathComponent("a.jpg")
        try jpeg(width: 800, height: 600).data.write(to: image)
        let portrait = dir.appendingPathComponent("b.jpg")
        try jpeg(width: 600, height: 800).data.write(to: portrait)
        let out = dir.appendingPathComponent("AB 123456-GCN.pdf")
        try PDFComposer.write([.jpeg(url: image, rotation: 0), .jpeg(url: portrait, rotation: 0), .jpeg(url: image, rotation: 90)], to: out)
        let doc = try #require(CGPDFDocument(out as CFURL))
        #expect(doc.numberOfPages == 3)
        #expect(doc.page(at: 1)!.getBoxRect(.mediaBox).width > doc.page(at: 1)!.getBoxRect(.mediaBox).height)
        #expect(doc.page(at: 2)!.getBoxRect(.mediaBox).height > doc.page(at: 2)!.getBoxRect(.mediaBox).width)
        #expect(doc.page(at: 3)!.getBoxRect(.mediaBox).height > doc.page(at: 3)!.getBoxRect(.mediaBox).width)
    }

    @Test func zipIsFlatValidAndKeepsVietnamese() throws {
        let dir = try tempDir()
        var files: [URL] = []
        for name in ["AB 123456-GCN.pdf", "ĐA 123456-GT.pdf", "Hồ sơ.pdf"] {
            let f = dir.appendingPathComponent(name)
            try Data(repeating: 7, count: 2_500_000).write(to: f)
            files.append(f)
        }
        let zip = dir.appendingPathComponent("6.11.26am.zip")
        try ZipWriter.write(files: files, to: zip)
        let (code, output) = try run("/usr/bin/unzip", ["-t", zip.path])
        #expect(code == 0, "\(output)")
        let out = dir.appendingPathComponent("x")
        let (dcode, doutput) = try run("/usr/bin/ditto", ["-x", "-k", zip.path, out.path])
        #expect(dcode == 0, "\(doutput)")
        let names = try FileManager.default.contentsOfDirectory(atPath: out.path).map(\.precomposedStringWithCanonicalMapping).sorted()
        #expect(names == ["AB 123456-GCN.pdf", "Hồ sơ.pdf", "ĐA 123456-GT.pdf"].map(\.precomposedStringWithCanonicalMapping).sorted())
    }

    @Test func emptyZipIsValid() throws {
        let dir = try tempDir()
        let zip = dir.appendingPathComponent("rong.zip")
        try ZipWriter.write(files: [], to: zip)
        #expect(FileManager.default.fileExists(atPath: zip.path))
    }
}

@Suite struct ExportTests {
    private func makeBatch(_ store: BatchStore, named: Bool = true, gt: Bool = true) async throws -> Batch {
        let batch = try await store.createBatch(name: "6.11.26am")
        let (_, id) = try await store.addPages(batchID: batch.id, caseID: nil, kind: .gcn, images: [jpeg(), jpeg()])
        if gt { _ = try await store.addPages(batchID: batch.id, caseID: id, kind: .gt, images: [jpeg(), jpeg()]) }
        if named { _ = try await store.setSerial(batchID: batch.id, caseID: id, serial: Serial("AB 123456"), status: .auto) }
        return try await store.batch(batch.id)
    }

    @Test func exportsCanonicalBatch() async throws {
        let dest = try tempDir()
        let store = try BatchStore(root: tempDir())
        let batch = try await makeBatch(store)
        let result = try await BatchExporter.export(batch: batch, store: store, destination: dest)
        #expect(result.fileCount == 2)
        #expect(result.folder.lastPathComponent == "6.11.26am")
        #expect(result.zip.lastPathComponent == "6.11.26am.zip")
        let names = try FileManager.default.contentsOfDirectory(atPath: result.folder.path).sorted()
        #expect(names == ["AB 123456-GCN.pdf", "AB 123456-GT.pdf"])
        let (code, _) = try run("/usr/bin/unzip", ["-t", result.zip.path])
        #expect(code == 0)
        #expect(try FileManager.default.contentsOfDirectory(atPath: dest.path).filter { $0.hasPrefix(".") }.isEmpty)
        let report = try BatchValidator.validate(folder: result.folder)
        #expect(report.cases.count == 1)
        #expect(report.cases[0].issues.filter { if case .lowResolution = $0 { return false } else { return true } }.isEmpty)
    }

    @Test func unnamedBlocksExport() async throws {
        let store = try BatchStore(root: tempDir())
        let batch = try await makeBatch(store, named: false)
        #expect(!BatchExporter.check(batch).canExport)
        await #expect(throws: SmartDocError.self) {
            _ = try await BatchExporter.export(batch: batch, store: store, destination: try tempDir())
        }
    }

    @Test func suggestedDoesNotCountAsNamed() async throws {
        let store = try BatchStore(root: tempDir())
        var batch = try await makeBatch(store, named: false)
        batch = try await store.setSerial(batchID: batch.id, caseID: batch.cases[0].id, serial: nil, status: .suggested, suggestion: Serial("AB 123456"))
        #expect(!BatchExporter.check(batch).canExport)
    }

    @Test func missingGTOnlyWarns() async throws {
        let store = try BatchStore(root: tempDir())
        let batch = try await makeBatch(store, gt: false)
        let check = BatchExporter.check(batch)
        #expect(check.canExport)
        #expect(check.warnings.contains { $0.contains("GT") })
    }
}

@Suite struct ValidatorTests {
    @Test func findsMissingPairAndOldNames() throws {
        let dir = try tempDir()
        let image = dir.appendingPathComponent("a.jpg")
        try jpeg().data.write(to: image)
        let two: [PDFComposer.Source] = [.jpeg(url: image, rotation: 0), .jpeg(url: image, rotation: 0)]
        let lot = dir.appendingPathComponent("lot")
        try FileManager.default.createDirectory(at: lot, withIntermediateDirectories: true)
        try PDFComposer.write(two, to: lot.appendingPathComponent("AB 123456-GCN.pdf"))
        try PDFComposer.write(two, to: lot.appendingPathComponent("AB 123456-GT.pdf"))
        try PDFComposer.write(two, to: lot.appendingPathComponent("AB 123457-GCN.pdf"))
        try PDFComposer.write(two, to: lot.appendingPathComponent("AB 123458 - GCN.pdf"))
        try PDFComposer.write(two, to: lot.appendingPathComponent("AB 123458 - GT.pdf"))
        try Data("không phải pdf".utf8).write(to: lot.appendingPathComponent("AB 123459-GT.pdf"))
        let report = try BatchValidator.validate(folder: lot)
        #expect(report.cases.count == 4)
        let byKey = Dictionary(uniqueKeysWithValues: report.cases.map { ($0.key, $0) })
        #expect(byKey["AB123457"]?.issues.contains(.missing(.gt)) == true)
        #expect(byKey["AB123458"]?.issues.contains(.nonCanonicalName(.gcn)) == true)
        #expect(byKey["AB123459"]?.hasError == true)
    }
}

@Suite struct StaleReadingTests {
    private func setup() async throws -> (BatchStore, UUID, UUID) {
        let store = try BatchStore(root: tempDir())
        let batch = try await store.createBatch(name: "a")
        let (_, id) = try await store.addPages(batchID: batch.id, caseID: nil, kind: .gcn, images: [jpeg()])
        return (store, batch.id, id)
    }

    @Test func manualEditWinsOverLateOCR() async throws {
        let (store, b, c) = try await setup()
        let v = try await store.batch(b).cases[0]
        _ = try await store.setSerial(batchID: b, caseID: c, serial: Serial("AB 111111"), status: .confirmed)
        let result = try await store.applyReading(batchID: b, caseID: c, gcnVersion: v.gcnVersion, serialVersion: v.serialVersion,
                                                  status: .auto, serial: Serial("AB 222222"), suggestion: nil)
        #expect(result == nil)
        #expect(try await store.batch(b).cases[0].serial == Serial("AB 111111"))
    }

    @Test func recaptureWinsOverLateOCR() async throws {
        let (store, b, c) = try await setup()
        let v = try await store.batch(b).cases[0]
        _ = try await store.replacePage(batchID: b, caseID: c, kind: .gcn, pageID: v.gcnPages[0].id, image: jpeg(width: 500, height: 400))
        let result = try await store.applyReading(batchID: b, caseID: c, gcnVersion: v.gcnVersion, serialVersion: v.serialVersion,
                                                  status: .auto, serial: Serial("AB 222222"), suggestion: nil)
        #expect(result == nil)
        #expect(try await store.batch(b).cases[0].serial == nil)
    }

    @Test func deletedCaseIsNotRecreated() async throws {
        let (store, b, c) = try await setup()
        let v = try await store.batch(b).cases[0]
        _ = try await store.deleteCase(batchID: b, caseID: c)
        let result = try await store.applyReading(batchID: b, caseID: c, gcnVersion: v.gcnVersion, serialVersion: v.serialVersion,
                                                  status: .auto, serial: Serial("AB 222222"), suggestion: nil)
        #expect(result == nil)
        #expect(try await store.batch(b).cases.isEmpty)
    }

    @Test func deletedBatchIsNotRecreated() async throws {
        let (store, b, c) = try await setup()
        try await store.deleteBatch(b)
        let result = try await store.applyReading(batchID: b, caseID: c, gcnVersion: 1, serialVersion: 0,
                                                  status: .auto, serial: Serial("AB 222222"), suggestion: nil)
        #expect(result == nil)
    }

    @Test func freshReadingApplies() async throws {
        let (store, b, c) = try await setup()
        let v = try await store.batch(b).cases[0]
        let result = try await store.applyReading(batchID: b, caseID: c, gcnVersion: v.gcnVersion, serialVersion: v.serialVersion,
                                                  status: .auto, serial: Serial("AB 222222"), suggestion: nil)
        #expect(result?.cases[0].serialStatus == .auto)
    }

    @Test func autoDuplicateBecomesSuggestion() async throws {
        let (store, b, c) = try await setup()
        _ = try await store.setSerial(batchID: b, caseID: c, serial: Serial("AB 222222"), status: .confirmed)
        let (_, other) = try await store.addPages(batchID: b, caseID: nil, kind: .gcn, images: [jpeg()])
        let v = try await store.batch(b).cases.first { $0.id == other }!
        let result = try await store.applyReading(batchID: b, caseID: other, gcnVersion: v.gcnVersion, serialVersion: v.serialVersion,
                                                  status: .auto, serial: Serial("AB 222222"), suggestion: nil)
        let saved = result?.cases.first { $0.id == other }
        #expect(saved?.serialStatus == .suggested)
        #expect(saved?.serial == nil)
        // Bản hạ xuống gợi ý vẫn là bản trùng của hồ sơ kia: app phải đặt hai bìa cạnh nhau, không chỉ báo chờ xác nhận.
        let batch = try #require(result)
        #expect(SerialDuplicates.group(of: other, in: batch)?.map(\.id) == [c, other])
        #expect(BatchExporter.check(batch).blockers.contains("Số seri bị trùng: AB 222222."))
    }
}

@Suite struct PolicyEvidenceTests {
    private func c(_ s: String, _ v: Int) -> SerialCandidate { SerialCandidate(serial: Serial(s)!, votes: v, confidence: 1) }

    @Test func failedVariantBlocksAuto() {
        #expect(SerialPolicy.decide([c("AB 123456", 7)], complete: false).0 == .suggested)
    }

    @Test func orderDoesNotMatter() {
        let a = SerialPolicy.decide([c("AB 123456", 3), c("AC 123456", 1)])
        let b = SerialPolicy.decide([c("AC 123456", 1), c("AB 123456", 3)])
        #expect(a.0 == b.0 && a.2 == b.2 && a.0 == .suggested)
    }
}

@Suite struct ExportStatusTests {
    @Test func onlyAutoAndConfirmedExport() async throws {
        let store = try BatchStore(root: tempDir())
        var batch = try await store.createBatch(name: "a")
        let (_, id) = try await store.addPages(batchID: batch.id, caseID: nil, kind: .gcn, images: [jpeg(), jpeg()])
        batch = try await store.batch(batch.id)
        #expect(!BatchExporter.check(batch).canExport, "pending")
        batch = try await store.setSerial(batchID: batch.id, caseID: id, serial: nil, status: .suggested, suggestion: Serial("AB 123456"))
        #expect(!BatchExporter.check(batch).canExport, "suggested")
        batch = try await store.setSerial(batchID: batch.id, caseID: id, serial: nil, status: .missing)
        #expect(!BatchExporter.check(batch).canExport, "missing")
        batch = try await store.setSerial(batchID: batch.id, caseID: id, serial: Serial("AB 123456"), status: .confirmed)
        #expect(BatchExporter.check(batch).canExport)
    }
}

@Suite struct ScanImportTests {
    private func pdf(pages: Int, landscape: Bool = true) throws -> Data {
        let dir = try tempDir()
        var sources: [PDFComposer.Source] = []
        for i in 0..<pages {
            let f = dir.appendingPathComponent("\(i).jpg")
            try jpeg(width: landscape ? 800 : 600, height: landscape ? 600 : 800, text: "TRANG \(i + 1)", scale: 50).data.write(to: f)
            sources.append(.jpeg(url: f, rotation: 0))
        }
        let out = dir.appendingPathComponent("scan.pdf")
        try PDFComposer.write(sources, to: out)
        return try Data(contentsOf: out)
    }

    @Test(arguments: [1, 2, 3, 4]) func keepsEveryPage(count: Int) throws {
        let payloads = try ScanImport.payloads(fromPDF: pdf(pages: count))
        #expect(payloads.count == count)
        #expect(payloads.allSatisfy { $0.fileExtension == "pdf" })
    }

    @Test func keepsOrderAndContentThroughExport() async throws {
        let payloads = try ScanImport.payloads(fromPDF: pdf(pages: 3))
        let store = try BatchStore(root: tempDir())
        var batch = try await store.createBatch(name: "a")
        let (_, id) = try await store.addPages(batchID: batch.id, caseID: nil, kind: .gcn, images: payloads)
        batch = try await store.setSerial(batchID: batch.id, caseID: id, serial: Serial("AB 123456"), status: .auto)
        let result = try await BatchExporter.export(batch: batch, store: store, destination: tempDir())
        let doc = try #require(CGPDFDocument(result.folder.appendingPathComponent("AB 123456-GCN.pdf") as CFURL))
        #expect(doc.numberOfPages == 3)
        for i in 1...3 {
            let image = try #require(ImageTools.render(page: doc.page(at: i)!, maxEdge: 1600))
            var texts: [String] = []
            let request = VNRecognizeTextRequestProbe.run(image)
            texts = request
            #expect(texts.contains { $0.contains("TRANG \(i)") }, "trang \(i)")
        }
    }

    @Test func pasteboardPrefersPDFAndKeepsAllPages() throws {
        let board = NSPasteboard(name: NSPasteboard.Name("smartdoc-test-\(UUID().uuidString)"))
        board.clearContents()
        let item = NSPasteboardItem()
        item.setData(try pdf(pages: 3), forType: .pdf)
        item.setData(jpeg().data, forType: NSPasteboard.PasteboardType(UTType.jpeg.identifier))
        board.writeObjects([item])
        #expect(try ScanImport.payloads(from: board).count == 3)
        board.releaseGlobally()
    }

    @Test func pasteboardImageItemsKeepOrder() throws {
        let board = NSPasteboard(name: NSPasteboard.Name("smartdoc-test-\(UUID().uuidString)"))
        board.clearContents()
        var items: [NSPasteboardItem] = []
        for w in [400, 500] {
            let item = NSPasteboardItem()
            item.setData(jpeg(width: w, height: 300).data, forType: NSPasteboard.PasteboardType(UTType.jpeg.identifier))
            items.append(item)
        }
        board.writeObjects(items)
        let pages = try ScanImport.payloads(from: board)
        #expect(pages.map(\.width) == [400, 500])
        board.releaseGlobally()
    }

    @Test func emptyPasteboardIsAnError() {
        let board = NSPasteboard(name: NSPasteboard.Name("smartdoc-test-\(UUID().uuidString)"))
        board.clearContents()
        #expect(throws: SmartDocError.noScanData) { try ScanImport.payloads(from: board) }
        board.releaseGlobally()
    }
}

enum VNRecognizeTextRequestProbe {
    static func run(_ image: CGImage) -> [String] {
        let r = VNRecognizeTextRequest()
        r.recognitionLevel = .accurate
        try? VNImageRequestHandler(cgImage: image, options: [:]).perform([r])
        return (r.results ?? []).compactMap { $0.topCandidates(1).first?.string }
    }
}

@Suite struct ZipReaderTests {
    private func sample(_ dir: URL, _ name: String = "a.pdf", bytes: Int = 2000) throws -> URL {
        let f = dir.appendingPathComponent(name)
        try Data(repeating: 65, count: bytes).write(to: f)
        return f
    }

    private func leftovers(_ dir: URL) throws -> [String] {
        try FileManager.default.contentsOfDirectory(atPath: dir.path)
    }

    @Test func readsStore() throws {
        let dir = try tempDir()
        let zip = dir.appendingPathComponent("6.11.26am.zip")
        try ZipWriter.write(files: [sample(dir, "AB 123456-GCN.pdf"), sample(dir, "ĐA 123456-GT.pdf")], to: zip)
        let out = try tempDir()
        let result = try ZipReader.extractPDFs(zip: zip, into: out)
        #expect(result.pdfFiles.count == 2)
        #expect(result.folder.lastPathComponent == "6.11.26am")
        #expect(try Data(contentsOf: result.pdfFiles[0]).count == 2000)
    }

    @Test func readsDeflateAndIgnoresJunk() throws {
        let dir = try tempDir()
        _ = try sample(dir, "AB 123456 - GCN.pdf", bytes: 500_000)
        _ = try sample(dir, "ghi-chu.txt")
        let zip = dir.appendingPathComponent("cu.zip")
        let (code, text) = try run("/usr/bin/zip", ["-q", "-j", zip.path, dir.appendingPathComponent("AB 123456 - GCN.pdf").path, dir.appendingPathComponent("ghi-chu.txt").path])
        #expect(code == 0, "\(text)")
        let result = try ZipReader.extractPDFs(zip: zip, into: try tempDir())
        #expect(result.pdfFiles.count == 1)
        #expect(result.ignored == 1)
        #expect(try Data(contentsOf: result.pdfFiles[0]).count == 500_000)
    }

    @Test func rejectsTraversalAndLeavesNothing() throws {
        let dir = try tempDir()
        let zip = dir.appendingPathComponent("xau.zip")
        try ZipWriter.write(entries: [("../thoat.pdf", sample(dir))], to: zip)
        let out = try tempDir()
        #expect(throws: ZipError.unsafePath) { try ZipReader.extractPDFs(zip: zip, into: out) }
        #expect(try leftovers(out).isEmpty)
        #expect(!FileManager.default.fileExists(atPath: out.deletingLastPathComponent().appendingPathComponent("thoat.pdf").path))
    }

    @Test func rejectsAbsoluteAndBackslash() throws {
        let dir = try tempDir()
        for bad in ["/tmp/thoat.pdf", "..\\thoat.pdf"] {
            let zip = dir.appendingPathComponent("\(UUID().uuidString).zip")
            try ZipWriter.write(entries: [(bad, sample(dir))], to: zip)
            #expect(throws: ZipError.unsafePath) { try ZipReader.extractPDFs(zip: zip, into: try tempDir()) }
        }
    }

    @Test func rejectsDuplicateAfterFolding() throws {
        let dir = try tempDir()
        let zip = dir.appendingPathComponent("trung.zip")
        try ZipWriter.write(entries: [("a/AB 123456-GCN.pdf", sample(dir)), ("b/ab 123456-gcn.PDF", sample(dir))], to: zip)
        let out = try tempDir()
        #expect(throws: ZipError.duplicateEntry) { try ZipReader.extractPDFs(zip: zip, into: out) }
        #expect(try leftovers(out).isEmpty)
    }

    @Test func rejectsSymlink() throws {
        let dir = try tempDir()
        let target = try sample(dir, "that.pdf")
        let link = dir.appendingPathComponent("lien-ket.pdf")
        try FileManager.default.createSymbolicLink(at: link, withDestinationURL: target)
        let zip = dir.appendingPathComponent("link.zip")
        let p = Process()
        p.executableURL = URL(fileURLWithPath: "/usr/bin/zip")
        p.currentDirectoryURL = dir
        p.arguments = ["-q", "-y", zip.path, "lien-ket.pdf"]
        try p.run()
        p.waitUntilExit()
        #expect(throws: ZipError.symlink) { try ZipReader.extractPDFs(zip: zip, into: try tempDir()) }
    }

    @Test func rejectsCorruptedData() throws {
        let dir = try tempDir()
        let zip = dir.appendingPathComponent("hong.zip")
        try ZipWriter.write(files: [sample(dir)], to: zip)
        var bytes = try Data(contentsOf: zip)
        bytes[100] ^= 0xFF
        try bytes.write(to: zip)
        let out = try tempDir()
        #expect(throws: ZipError.crcMismatch) { try ZipReader.extractPDFs(zip: zip, into: out) }
        #expect(try leftovers(out).isEmpty)
    }

    @Test func enforcesLimitsOnRealData() throws {
        let dir = try tempDir()
        let zip = dir.appendingPathComponent("lon.zip")
        try ZipWriter.write(files: [sample(dir, bytes: 5000)], to: zip)
        var small = ZipLimits()
        small.maxEntryBytes = 1000
        #expect(throws: ZipError.tooLarge) { try ZipReader.extractPDFs(zip: zip, into: try tempDir(), limits: small) }
        var few = ZipLimits()
        few.maxEntries = 0
        #expect(throws: ZipError.tooManyEntries) { try ZipReader.extractPDFs(zip: zip, into: try tempDir(), limits: few) }
    }

    /// Header khai nhỏ nhưng dữ liệu thực bung ra lớn hơn: phải bị chặn theo dữ liệu thực.
    @Test func headerLyingAboutSizeIsCaught() throws {
        let dir = try tempDir()
        _ = try sample(dir, "bom.pdf", bytes: 3_000_000)
        let zip = dir.appendingPathComponent("bom.zip")
        let (code, _) = try run("/usr/bin/zip", ["-q", "-j", zip.path, dir.appendingPathComponent("bom.pdf").path])
        #expect(code == 0)
        var bytes = try Data(contentsOf: zip)
        let sig = Data([0x50, 0x4B, 0x01, 0x02])
        let at = try #require(bytes.range(of: sig)?.lowerBound)
        for i in 0..<4 { bytes[at + 24 + i] = [0xE8, 0x03, 0, 0][i] } // khai 1000 byte
        try bytes.write(to: zip)
        var limits = ZipLimits()
        limits.maxEntryBytes = 100_000
        let out = try tempDir()
        #expect(throws: ZipError.tooLarge) { try ZipReader.extractPDFs(zip: zip, into: out, limits: limits) }
        #expect(try leftovers(out).isEmpty)
    }

    @Test func notAZip() throws {
        let dir = try tempDir()
        let f = dir.appendingPathComponent("x.zip")
        try Data("không phải zip".utf8).write(to: f)
        #expect(throws: ZipError.self) { try ZipReader.extractPDFs(zip: f, into: try tempDir()) }
    }
}

@Suite struct UpdaterTests {
    private let digest = String(repeating: "a", count: 64)

    @Test func versionComparison() {
        #expect(AppUpdater.isNewer(version: "1.0.10", build: 1, than: "1.0.9", build: 9))
        #expect(!AppUpdater.isNewer(version: "1.0.0", build: 1, than: "1.0.0", build: 1))
        #expect(AppUpdater.isNewer(version: "1.0.0", build: 2, than: "1.0.0", build: 1))
        #expect(!AppUpdater.isNewer(version: "0.9.9", build: 99, than: "1.0.0", build: 1))
    }

    @Test func parsesManifest() throws {
        let json = #"{"version":"1.0.1","build":2,"file":"a.zip","sha256":"\#(digest)","notes":"x"}"#
        #expect(try AppUpdater.parse(Data(json.utf8)).version == "1.0.1")
        #expect(throws: UpdateError.badManifest) { try AppUpdater.parse(Data("{}".utf8)) }
        let short = #"{"version":"1.0.1","build":2,"file":"a.zip","sha256":"abc","notes":null}"#
        #expect(throws: UpdateError.badManifest) { try AppUpdater.parse(Data(short.utf8)) }
    }

    @Test func packageMustSitBesideFeed() throws {
        let feed = URL(fileURLWithPath: "/tmp/r/latest.json")
        func m(_ f: String) -> UpdateManifest { UpdateManifest(version: "1", build: 1, file: f, sha256: digest, notes: nil) }
        #expect(try AppUpdater.packageURL(feed: feed, manifest: m("a.zip")).path == "/tmp/r/a.zip")
        for bad in ["../a.zip", "/etc/a.zip", "b/a.zip", "..", "a.dmg", "", "%2e%2e/a.zip", "a.zip?x=1", "https://evil.example/a.zip"] {
            #expect(throws: UpdateError.unsafePackagePath, "\(bad)") { try AppUpdater.packageURL(feed: feed, manifest: m(bad)) }
        }
        let http = URL(string: "http://example.com/latest.json")!
        #expect(throws: UpdateError.badScheme) { try AppUpdater.packageURL(feed: http, manifest: m("a.zip")) }
        #expect(throws: UpdateError.badScheme) { try AppUpdater.packageURL(feed: URL(string: "ftp://x/latest.json")!, manifest: m("a.zip")) }
    }

    @Test func checksum() throws {
        let dir = try tempDir()
        let f = dir.appendingPathComponent("a.zip")
        try Data("abc".utf8).write(to: f)
        let good = "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
        try AppUpdater.verifyChecksum(of: f, expected: good)
        try AppUpdater.verifyChecksum(of: f, expected: good.uppercased())
        #expect(throws: UpdateError.checksumMismatch) { try AppUpdater.verifyChecksum(of: f, expected: digest) }
    }

    private func fakeApp(_ dir: URL, name: String, marker: String) throws -> URL {
        let app = dir.appendingPathComponent(name)
        try FileManager.default.createDirectory(at: app.appendingPathComponent("Contents"), withIntermediateDirectories: true)
        try Data(marker.utf8).write(to: app.appendingPathComponent("Contents/marker"))
        return app
    }

    private func marker(_ app: URL) throws -> String {
        String(decoding: try Data(contentsOf: app.appendingPathComponent("Contents/marker")), as: UTF8.self)
    }

    @Test func replacesAndKeepsBackup() throws {
        let dir = try tempDir()
        let current = try fakeApp(dir, name: "A.app", marker: "cu")
        let fresh = try fakeApp(tempDir(), name: "A.app", marker: "moi")
        let backup = try AppUpdater.replace(app: current, with: fresh)
        #expect(try marker(current) == "moi")
        #expect(try marker(backup) == "cu")
    }

    @Test func failureRestoresOldApp() throws {
        struct Boom: Error {}
        let dir = try tempDir()
        let current = try fakeApp(dir, name: "A.app", marker: "cu")
        let fresh = try fakeApp(tempDir(), name: "A.app", marker: "moi")
        #expect(throws: UpdateError.self) { try AppUpdater.replace(app: current, with: fresh, afterBackup: { throw Boom() }) }
        #expect(try marker(current) == "cu")
        #expect(try FileManager.default.contentsOfDirectory(atPath: dir.path) == ["A.app"])
    }

    @Test func readOnlyFolderIsRefused() throws {
        let dir = try tempDir()
        let current = try fakeApp(dir, name: "A.app", marker: "cu")
        try FileManager.default.setAttributes([.posixPermissions: 0o555], ofItemAtPath: dir.path)
        defer { try? FileManager.default.setAttributes([.posixPermissions: 0o755], ofItemAtPath: dir.path) }
        #expect(!AppUpdater.canReplace(app: current))
        let fresh = try fakeApp(tempDir(), name: "A.app", marker: "moi")
        #expect(throws: UpdateError.notWritable) { try AppUpdater.replace(app: current, with: fresh) }
        #expect(try marker(current) == "cu")
    }
}


@Suite struct ExportConflictTests {
    private func ready() async throws -> (BatchStore, Batch) {
        let store = try BatchStore(root: tempDir())
        let batch = try await store.createBatch(name: "6.11.26am")
        let (_, id) = try await store.addPages(batchID: batch.id, caseID: nil, kind: .gcn, images: [jpeg()])
        return (store, try await store.setSerial(batchID: batch.id, caseID: id, serial: Serial("AB 123456"), status: .confirmed))
    }

    private func priorExport(in dest: URL) throws -> (keep: URL, zip: URL) {
        let folder = dest.appendingPathComponent("6.11.26am")
        try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
        let keep = folder.appendingPathComponent("KEEP.txt")
        try Data("cu".utf8).write(to: keep)
        let zip = dest.appendingPathComponent("6.11.26am.zip")
        try Data("zip cu".utf8).write(to: zip)
        return (keep, zip)
    }

    @Test func refusesWhenOnlyZipExists() async throws {
        let (store, batch) = try await ready()
        let dest = try tempDir()
        let zip = dest.appendingPathComponent("6.11.26am.zip")
        try Data("zip cu".utf8).write(to: zip)
        await #expect(throws: SmartDocError.destinationExists("6.11.26am.zip")) {
            _ = try await BatchExporter.export(batch: batch, store: store, destination: dest)
        }
        #expect(String(decoding: try Data(contentsOf: zip), as: UTF8.self) == "zip cu")
        #expect(try FileManager.default.contentsOfDirectory(atPath: dest.path) == ["6.11.26am.zip"])
    }

    @Test func confirmedReplacePublishesNew() async throws {
        let (store, batch) = try await ready()
        let dest = try tempDir()
        let prior = try priorExport(in: dest)
        let result = try await BatchExporter.export(batch: batch, store: store, destination: dest, conflict: .replace)
        #expect(!FileManager.default.fileExists(atPath: prior.keep.path))
        #expect(FileManager.default.fileExists(atPath: result.folder.appendingPathComponent("AB 123456-GCN.pdf").path))
        #expect(try FileManager.default.contentsOfDirectory(atPath: dest.path).filter { $0.hasPrefix(".") }.isEmpty)
    }

    /// Lỗi giữa hai bước công bố: bản xuất cũ và dữ liệu lô đều còn nguyên.
    @Test func failureBetweenPublishStepsRestoresOldExport() async throws {
        struct Boom: Error {}
        let (store, batch) = try await ready()
        let dest = try tempDir()
        let prior = try priorExport(in: dest)
        await #expect(throws: Boom.self) {
            _ = try await BatchExporter.export(batch: batch, store: store, destination: dest, conflict: .replace,
                                               publishFault: { throw Boom() })
        }
        #expect(FileManager.default.fileExists(atPath: prior.keep.path))
        #expect(String(decoding: try Data(contentsOf: prior.zip), as: UTF8.self) == "zip cu")
        #expect(!FileManager.default.fileExists(atPath: dest.appendingPathComponent("6.11.26am/AB 123456-GCN.pdf").path))
        #expect(try await store.batch(batch.id).cases.count == 1)
        #expect(try FileManager.default.contentsOfDirectory(atPath: dest.path).filter { $0.hasPrefix(".") }.isEmpty)
    }

    @Test func failureWithoutPriorLeavesNothing() async throws {
        struct Boom: Error {}
        let (store, batch) = try await ready()
        let dest = try tempDir()
        await #expect(throws: Boom.self) {
            _ = try await BatchExporter.export(batch: batch, store: store, destination: dest, publishFault: { throw Boom() })
        }
        #expect(try FileManager.default.contentsOfDirectory(atPath: dest.path).isEmpty)
    }
}

@Suite struct ManifestIdentityTests {
    private func tamper(_ url: URL, _ edit: (inout [String: Any]) -> Void) throws {
        var object = try JSONSerialization.jsonObject(with: Data(contentsOf: url)) as! [String: Any]
        edit(&object)
        try JSONSerialization.data(withJSONObject: object).write(to: url)
    }

    @Test func pagePathEscapeIsQuarantined() async throws {
        let root = try tempDir()
        let store = try BatchStore(root: root)
        let batch = try await store.createBatch(name: "a")
        _ = try await store.addPages(batchID: batch.id, caseID: nil, kind: .gcn, images: [jpeg()])
        let outside = root.appendingPathComponent("outside.jpg")
        try Data("x".utf8).write(to: outside)
        let manifest = root.appendingPathComponent(batch.id.uuidString).appendingPathComponent("manifest.json")
        try tamper(manifest) { object in
            var cases = object["cases"] as! [[String: Any]]
            var pages = cases[0]["gcnPages"] as! [[String: Any]]
            pages[0]["file"] = "../../outside.jpg"
            cases[0]["gcnPages"] = pages
            object["cases"] = cases
        }
        let result = await (try BatchStore(root: root)).loadAll()
        #expect(result.damaged.count == 1)
        #expect(result.batches.isEmpty)
        #expect(FileManager.default.fileExists(atPath: outside.path))
    }

    @Test func damagedBatchKeepsItsOwnPages() async throws {
        let root = try tempDir()
        let store = try BatchStore(root: root)
        let batch = try await store.createBatch(name: "a")
        let (b, _) = try await store.addPages(batchID: batch.id, caseID: nil, kind: .gcn, images: [jpeg()])
        let page = await store.pageURL(batchID: batch.id, page: b.cases[0].gcnPages[0])
        let manifest = root.appendingPathComponent(batch.id.uuidString).appendingPathComponent("manifest.json")
        try tamper(manifest) { $0["id"] = UUID().uuidString }
        _ = await (try BatchStore(root: root)).loadAll()
        #expect(FileManager.default.fileExists(atPath: page.path))
    }
}


/// Hồi quy: trang PDF nhỏ phải được phóng lên kín khung, không nằm bé trong góc.
@Suite struct RenderScaleTests {
    private func blackPagePDF(width: CGFloat, height: CGFloat) throws -> URL {
        let url = try tempDir().appendingPathComponent("den.pdf")
        var box = CGRect(x: 0, y: 0, width: width, height: height)
        let ctx = try #require(CGContext(url as CFURL, mediaBox: &box, nil))
        ctx.beginPDFPage(nil)
        ctx.setFillColor(CGColor(red: 0, green: 0, blue: 0, alpha: 1))
        ctx.fill(box)
        ctx.endPDFPage()
        ctx.closePDF()
        return url
    }

    /// Tỷ lệ điểm tối trong ảnh.
    private func darkShare(_ image: CGImage) throws -> Double {
        let w = 64, h = 64
        var data = [UInt8](repeating: 255, count: w * h)
        let ctx = try #require(CGContext(data: &data, width: w, height: h, bitsPerComponent: 8, bytesPerRow: w,
                                         space: CGColorSpaceCreateDeviceGray(), bitmapInfo: CGImageAlphaInfo.none.rawValue))
        ctx.draw(image, in: CGRect(x: 0, y: 0, width: w, height: h))
        return Double(data.filter { $0 < 128 }.count) / Double(w * h)
    }

    @Test func renderFillsCanvasWhenPageIsSmall() throws {
        let url = try blackPagePDF(width: 300, height: 200)
        let page = try #require(CGPDFDocument(url as CFURL)?.page(at: 1))
        let image = try #require(ImageTools.render(page: page, maxEdge: 3000))
        #expect(image.width == 3000 && image.height == 2000)
        #expect(try darkShare(image) > 0.99)
    }

    @Test func smallScanPageFillsA4OnExport() throws {
        let source = try blackPagePDF(width: 300, height: 200)
        let out = try tempDir().appendingPathComponent("out.pdf")
        try PDFComposer.write([.pdf(url: source, rotation: 0)], to: out)
        let page = try #require(CGPDFDocument(out as CFURL)?.page(at: 1))
        let image = try #require(ImageTools.render(page: page, maxEdge: 1600))
        #expect(try darkShare(image) > 0.85)
    }

    @Test func largeScanPageShrinksToA4() throws {
        let source = try blackPagePDF(width: 2000, height: 1500)
        let out = try tempDir().appendingPathComponent("out.pdf")
        try PDFComposer.write([.pdf(url: source, rotation: 90)], to: out)
        let page = try #require(CGPDFDocument(out as CFURL)?.page(at: 1))
        #expect(page.getBoxRect(.mediaBox).height > page.getBoxRect(.mediaBox).width)
        let image = try #require(ImageTools.render(page: page, maxEdge: 1600))
        #expect(try darkShare(image) > 0.85)
    }
}


@Suite struct ScanTargetTests {
    private func setup() async throws -> (BatchStore, Batch, Batch, UUID) {
        let store = try BatchStore(root: tempDir())
        let a = try await store.createBatch(name: "A")
        let (updated, id) = try await store.addPages(batchID: a.id, caseID: nil, kind: .gcn, images: [jpeg(), jpeg()])
        let b = try await store.createBatch(name: "B")
        return (store, updated, b, id)
    }

    @Test func gtStaysWithItsCaseWhateverIsSelected() async throws {
        let (store, a, b, id) = try await setup()
        let result = try await store.commit(pages: [jpeg()], to: .gt(batchID: a.id, caseID: id))
        #expect(result.caseID == id && !result.needsReading)
        #expect(try await store.batch(a.id).cases[0].gtPages.count == 1)
        #expect(try await store.batch(b.id).cases.isEmpty)
    }

    @Test func recapturingCoverRereads() async throws {
        let (store, a, _, id) = try await setup()
        _ = try await store.setSerial(batchID: a.id, caseID: id, serial: Serial("AB 123456"), status: .auto)
        let cover = a.cases[0].gcnPages[0]
        let result = try await store.commit(pages: [jpeg()], to: .recapture(batchID: a.id, caseID: id, kind: .gcn, pageID: cover.id))
        #expect(result.needsReading)
        #expect(try await store.batch(a.id).cases[0].serial == nil)
    }

    @Test func recapturingCoverKeepsConfirmedName() async throws {
        let (store, a, _, id) = try await setup()
        _ = try await store.setSerial(batchID: a.id, caseID: id, serial: Serial("AB 123456"), status: .confirmed)
        let cover = a.cases[0].gcnPages[0]
        let result = try await store.commit(pages: [jpeg()], to: .recapture(batchID: a.id, caseID: id, kind: .gcn, pageID: cover.id))
        #expect(!result.needsReading)
        #expect(try await store.batch(a.id).cases[0].serial == Serial("AB 123456"))
    }

    @Test func recapturingInnerPageDoesNotTouchName() async throws {
        let (store, a, _, id) = try await setup()
        _ = try await store.setSerial(batchID: a.id, caseID: id, serial: Serial("AB 123456"), status: .auto)
        let inner = a.cases[0].gcnPages[1]
        let result = try await store.commit(pages: [jpeg()], to: .recapture(batchID: a.id, caseID: id, kind: .gcn, pageID: inner.id))
        #expect(!result.needsReading)
        #expect(try await store.batch(a.id).cases[0].serialStatus == .auto)
    }

    @Test func missingCaseFailsWithoutSideEffects() async throws {
        let (store, a, _, _) = try await setup()
        await #expect(throws: SmartDocError.caseNotFound) {
            _ = try await store.commit(pages: [jpeg()], to: .gt(batchID: a.id, caseID: UUID()))
        }
        #expect(try await store.batch(a.id).cases.count == 1)
    }
}


/// Trang nội dung bị quét lên đầu không được cấp tên, kể cả khi đọc rõ một mã đúng dạng.
@Suite struct CoverCheckTests {
    @Test func foldsVietnamese() {
        #expect(CoverCheck.markers(in: "Thửa đất số 12, Tờ bản đồ số 5") == ["thua dat", "to ban do"])
        #expect(CoverCheck.markers(in: "GIẤY CHỨNG NHẬN QUYỀN SỬ DỤNG ĐẤT").isEmpty)
    }

    @Test func policyRefusesContentPage() {
        let list = [SerialCandidate(serial: Serial("AB 123456")!, votes: 8, confidence: 1)]
        let (status, serial, suggestion) = SerialPolicy.decide(list, contentPage: true)
        #expect(status == .missing && serial == nil && suggestion == nil)
        #expect(SerialPolicy.decide(list).0 == .auto)
    }

    @Test func fakeContentPageIsNotNamed() throws {
        let page = jpeg(width: 2400, height: 1600, text: "THUA DAT TO BAN DO DIEN TICH AB 123456", scale: 90)
        let reading = try #require(SerialReader().read(jpeg: page.data))
        #expect(reading.isContentPage)
        #expect(reading.status == .missing && reading.serial == nil)
    }
}


@Suite struct ExportFreshnessTests {
    private func setup() async throws -> (BatchStore, Batch, UUID) {
        let store = try BatchStore(root: tempDir())
        var batch = try await store.createBatch(name: "a")
        let (_, id) = try await store.addPages(batchID: batch.id, caseID: nil, kind: .gcn, images: [jpeg()])
        batch = try await store.setSerial(batchID: batch.id, caseID: id, serial: Serial("AB 123456"), status: .confirmed)
        return (store, batch, id)
    }

    @Test func marksDoNotCountAsChanges() async throws {
        let (store, batch, _) = try await setup()
        #expect(batch.changedSinceExport)
        var marked = try await store.markExported(batch.id, revision: batch.revision)
        #expect(!marked.changedSinceExport)
        marked = try await store.markUploaded(batch.id, revision: batch.revision)
        #expect(!marked.changedSinceExport && marked.isUploaded)
    }

    /// Sửa tên trong lúc xuất: PDF trên đĩa vẫn là tên cũ nên phải báo đã đổi.
    @Test func editDuringExportStaysVisible() async throws {
        let (store, snapshot, id) = try await setup()
        _ = try await store.setSerial(batchID: snapshot.id, caseID: id, serial: Serial("CD 123456"), status: .confirmed)
        let marked = try await store.markExported(snapshot.id, revision: snapshot.revision)
        #expect(marked.changedSinceExport)
    }

    /// Sửa trong cùng một giây vẫn nhận ra, cả sau khi đọc lại từ đĩa.
    @Test func sameSecondEditSurvivesReload() async throws {
        let root = try tempDir()
        let store = try BatchStore(root: root)
        var batch = try await store.createBatch(name: "a")
        let (_, id) = try await store.addPages(batchID: batch.id, caseID: nil, kind: .gcn, images: [jpeg()])
        batch = try await store.batch(batch.id)
        batch = try await store.markExported(batch.id, revision: batch.revision)
        _ = try await store.setSerial(batchID: batch.id, caseID: id, serial: Serial("AB 123456"), status: .confirmed)
        let reloaded = try #require(await (try BatchStore(root: root)).loadAll().batches.first)
        #expect(reloaded.changedSinceExport)
    }

    @Test func uploadOfOldRevisionIsNotCurrent() async throws {
        let (store, batch, id) = try await setup()
        _ = try await store.markExported(batch.id, revision: batch.revision)
        _ = try await store.setSerial(batchID: batch.id, caseID: id, serial: Serial("CD 123456"), status: .confirmed)
        let marked = try await store.markUploaded(batch.id, revision: batch.revision)
        #expect(!marked.isUploaded)
    }

    @Test func oldManifestStillLoads() async throws {
        let root = try tempDir()
        let store = try BatchStore(root: root)
        let batch = try await store.createBatch(name: "a")
        let manifest = root.appendingPathComponent(batch.id.uuidString).appendingPathComponent("manifest.json")
        var object = try JSONSerialization.jsonObject(with: Data(contentsOf: manifest)) as! [String: Any]
        object["revision"] = nil
        try JSONSerialization.data(withJSONObject: object).write(to: manifest)
        let result = await (try BatchStore(root: root)).loadAll()
        #expect(result.damaged.isEmpty && result.batches.count == 1)
    }
}

/// Một người có nhiều GCN: dùng lại GT thay vì quét lại.
@Suite struct GTReuseTests {
    enum Crash: Error { case now }

    private func setup(root: URL? = nil) async throws -> (BatchStore, Batch, UUID, UUID) {
        let store = try BatchStore(root: root ?? tempDir())
        let batch = try await store.createBatch(name: "a")
        let (_, a) = try await store.addPages(batchID: batch.id, caseID: nil, kind: .gcn, images: [jpeg()])
        _ = try await store.addPages(batchID: batch.id, caseID: a, kind: .gt, images: [jpeg(width: 500), jpeg(width: 600)])
        let (_, b) = try await store.addPages(batchID: batch.id, caseID: nil, kind: .gcn, images: [jpeg()])
        return (store, try await store.batch(batch.id), a, b)
    }

    private func record(_ batch: Batch, _ id: UUID) throws -> CaseRecord { try #require(batch.cases.first { $0.id == id }) }

    @Test func copiesIntoSeparateFilesKeepingOrderAndRotation() async throws {
        let (store, batch, a, b) = try await setup()
        let source = try record(batch, a)
        _ = try await store.rotatePage(batchID: batch.id, caseID: a, kind: .gt, pageID: source.gtPages[1].id)
        let updated = try await store.copyGT(fromBatch: batch.id, fromCase: a, toBatch: batch.id, toCase: b)
        let target = try record(updated, b)
        let original = try record(updated, a)
        #expect(target.gtPages.map(\.width) == [500, 600])
        #expect(target.gtPages.map(\.rotation) == [0, 90])
        #expect(target.gtCopiedFrom == a)
        #expect(Set(target.gtPages.map(\.file)).isDisjoint(with: original.gtPages.map(\.file)))
        #expect(Set(target.gtPages.map(\.id)).isDisjoint(with: original.gtPages.map(\.id)))
        for (x, y) in zip(original.gtPages, target.gtPages) {
            let left = await store.pageURL(batchID: batch.id, page: x)
            let right = await store.pageURL(batchID: batch.id, page: y)
            #expect(try Data(contentsOf: left) == Data(contentsOf: right))
        }
    }

    @Test func worksAcrossBatches() async throws {
        let (store, batch, a, _) = try await setup()
        let other = try await store.createBatch(name: "b")
        let (_, c) = try await store.addPages(batchID: other.id, caseID: nil, kind: .gcn, images: [jpeg()])
        let updated = try await store.copyGT(fromBatch: batch.id, fromCase: a, toBatch: other.id, toCase: c)
        #expect(try record(updated, c).gtPages.count == 2)
        for page in try record(updated, c).gtPages {
            let url = await store.pageURL(batchID: other.id, page: page)
            #expect(FileManager.default.fileExists(atPath: url.path))
        }
    }

    @Test func deletingSourceLeavesCopyIntact() async throws {
        let (store, batch, a, b) = try await setup()
        _ = try await store.copyGT(fromBatch: batch.id, fromCase: a, toBatch: batch.id, toCase: b)
        let after = try await store.deleteCase(batchID: batch.id, caseID: a)
        for page in try record(after, b).gtPages {
            let url = await store.pageURL(batchID: batch.id, page: page)
            #expect(FileManager.default.fileExists(atPath: url.path))
        }
    }

    @Test func deletingSeveralCasesAtOnceRemovesThemAndTheirFiles() async throws {
        let (store, batch, a, b) = try await setup()
        let before = try await store.batch(batch.id)
        let pages = try record(before, a).gcnPages + (try record(before, a)).gtPages + (try record(before, b)).gcnPages
        var urls: [URL] = []
        for page in pages { urls.append(await store.pageURL(batchID: batch.id, page: page)) }
        #expect(!urls.isEmpty && urls.allSatisfy { FileManager.default.fileExists(atPath: $0.path) })
        // Hồ sơ không còn trong lô (vùng chọn cũ) được bỏ qua.
        let after = try await store.deleteCases(batchID: batch.id, caseIDs: [a, b, UUID()])
        #expect(after.cases.isEmpty)
        #expect(try await store.batch(batch.id).cases.isEmpty, "manifest đã ghi")
        for url in urls { #expect(!FileManager.default.fileExists(atPath: url.path)) }
        await #expect(throws: (any Error).self) { _ = try await store.deleteCases(batchID: batch.id, caseIDs: [UUID()]) }
    }

    @Test func neverOverwritesExistingGT() async throws {
        let (store, batch, a, b) = try await setup()
        _ = try await store.addPages(batchID: batch.id, caseID: b, kind: .gt, images: [jpeg(width: 700)])
        await #expect(throws: SmartDocError.gtAlreadyExists) {
            _ = try await store.copyGT(fromBatch: batch.id, fromCase: a, toBatch: batch.id, toCase: b)
        }
        #expect(try record(try await store.batch(batch.id), b).gtPages.map(\.width) == [700])
    }

    @Test func refusesEmptySourceAndSameCase() async throws {
        let (store, batch, a, b) = try await setup()
        await #expect(throws: SmartDocError.noGTToCopy) {
            _ = try await store.copyGT(fromBatch: batch.id, fromCase: b, toBatch: batch.id, toCase: a)
        }
        await #expect(throws: SmartDocError.sameCase) {
            _ = try await store.copyGT(fromBatch: batch.id, fromCase: a, toBatch: batch.id, toCase: a)
        }
        await #expect(throws: SmartDocError.caseNotFound) {
            _ = try await store.copyGT(fromBatch: batch.id, fromCase: UUID(), toBatch: batch.id, toCase: b)
        }
    }

    @Test func missingSourceFileChangesNothing() async throws {
        let (store, batch, a, b) = try await setup()
        let page = try record(batch, a).gtPages[1]
        try FileManager.default.removeItem(at: await store.pageURL(batchID: batch.id, page: page))
        await #expect(throws: SmartDocError.pageNotFound) {
            _ = try await store.copyGT(fromBatch: batch.id, fromCase: a, toBatch: batch.id, toCase: b)
        }
        #expect(try record(try await store.batch(batch.id), b).gtPages.isEmpty)
    }

    @Test func crashWhileCopyingLeavesTargetEmptyAndNoOrphans() async throws {
        for point in ["afterStaging", "afterMove", "beforeManifest"] {
            let root = try tempDir()
            let (store, batch, a, b) = try await setup(root: root)
            await store.setFaultInjector { if $0 == point { throw Crash.now } }
            await #expect(throws: Crash.self) {
                _ = try await store.copyGT(fromBatch: batch.id, fromCase: a, toBatch: batch.id, toCase: b)
            }
            let loaded = try #require(await (try BatchStore(root: root)).loadAll().batches.first)
            let target = try record(loaded, b)
            #expect(target.gtPages.isEmpty && target.gtCopiedFrom == nil, "\(point)")
            let pages = root.appendingPathComponent(batch.id.uuidString).appendingPathComponent("pages")
            #expect(try FileManager.default.contentsOfDirectory(atPath: pages.path).count == 4, "\(point)")
        }
    }

    @Test func exportWritesOneGTFilePerCase() async throws {
        let (store, batch, a, b) = try await setup()
        _ = try await store.setSerial(batchID: batch.id, caseID: a, serial: Serial("AB 111111"), status: .confirmed)
        _ = try await store.setSerial(batchID: batch.id, caseID: b, serial: Serial("AB 222222"), status: .confirmed)
        let ready = try await store.copyGT(fromBatch: batch.id, fromCase: a, toBatch: batch.id, toCase: b)
        let result = try await BatchExporter.export(batch: ready, store: store, destination: tempDir())
        #expect(result.fileCount == 4)
        let doc = try #require(CGPDFDocument(result.folder.appendingPathComponent("AB 222222-GT.pdf") as CFURL))
        #expect(doc.numberOfPages == 2)
    }

    @Test func copyCountsAsChangeAfterExport() async throws {
        let (store, batch, a, b) = try await setup()
        _ = try await store.markExported(batch.id, revision: batch.revision)
        let updated = try await store.copyGT(fromBatch: batch.id, fromCase: a, toBatch: batch.id, toCase: b)
        #expect(updated.changedSinceExport)
    }

    @Test func noteClearsWhenGTChanges() async throws {
        let (store, batch, a, b) = try await setup()
        var updated = try await store.copyGT(fromBatch: batch.id, fromCase: a, toBatch: batch.id, toCase: b)
        let first = try record(updated, b).gtPages[0]
        updated = try await store.replacePage(batchID: batch.id, caseID: b, kind: .gt, pageID: first.id, image: jpeg(width: 800))
        #expect(try record(updated, b).gtCopiedFrom == nil)
        updated = try await store.clearGT(batchID: batch.id, caseID: b)
        updated = try await store.copyGT(fromBatch: batch.id, fromCase: a, toBatch: batch.id, toCase: b)
        let (again, _) = try await store.addPages(batchID: batch.id, caseID: b, kind: .gt, images: [jpeg()])
        #expect(try record(again, b).gtCopiedFrom == nil)
    }

    @Test func clearRemovesOnlyThisCaseFiles() async throws {
        let (store, batch, a, b) = try await setup()
        let copied = try await store.copyGT(fromBatch: batch.id, fromCase: a, toBatch: batch.id, toCase: b)
        let gone = try record(copied, b).gtPages
        let cleared = try await store.clearGT(batchID: batch.id, caseID: b)
        #expect(try record(cleared, b).gtPages.isEmpty && record(cleared, b).gtCopiedFrom == nil)
        for page in gone {
            let url = await store.pageURL(batchID: batch.id, page: page)
            #expect(!FileManager.default.fileExists(atPath: url.path))
        }
        #expect(try record(cleared, a).gtPages.count == 2)
    }

    @Test func manifestWithoutTheFieldStillLoads() async throws {
        let root = try tempDir()
        let (_, batch, _, _) = try await setup(root: root)
        let manifest = root.appendingPathComponent(batch.id.uuidString).appendingPathComponent("manifest.json")
        let text = String(decoding: try Data(contentsOf: manifest), as: UTF8.self)
        #expect(!text.contains("gtCopiedFrom"))
        let result = await (try BatchStore(root: root)).loadAll()
        #expect(result.damaged.isEmpty && result.batches.first?.cases.count == 2)
    }
}

/// Quét GT trước GCN và sửa trang xếp nhầm. Mọi trang đều là dữ liệu giả.
@Suite struct DocumentOrderTests {
    enum Crash: Error { case now }

    private func store() async throws -> (BatchStore, Batch) {
        let store = try BatchStore(root: tempDir())
        return (store, try await store.createBatch(name: "a"))
    }

    private func record(_ batch: Batch, _ id: UUID) throws -> CaseRecord { try #require(batch.cases.first { $0.id == id }) }

    @Test func gtFirstCreatesCaseWaitingForGCN() async throws {
        let (store, batch) = try await store()
        let result = try await store.commit(pages: [jpeg(), jpeg()], to: .newCaseFromGT(batchID: batch.id))
        let saved = try record(result.batch, result.caseID)
        #expect(!result.needsReading)
        #expect(saved.gtPages.count == 2 && saved.gcnPages.isEmpty)
        #expect(saved.serialStatus == .missing && saved.serial == nil)
        #expect(saved.displayName == "Chờ GCN")
        #expect(!BatchExporter.check(result.batch).canExport)
    }

    @Test func gcnJoinsTheSameCaseAndIsRead() async throws {
        let (store, batch) = try await store()
        let first = try await store.commit(pages: [jpeg()], to: .newCaseFromGT(batchID: batch.id))
        let second = try await store.commit(pages: [jpeg(), jpeg()], to: .gcn(batchID: batch.id, caseID: first.caseID))
        #expect(second.caseID == first.caseID && second.needsReading)
        #expect(second.batch.cases.count == 1)
        let saved = try record(second.batch, first.caseID)
        #expect(saved.gcnPages.count == 2 && saved.gtPages.count == 1 && saved.serialStatus == .pending)
    }

    @Test func gtFirstExportsSharedSerial() async throws {
        let (store, batch) = try await store()
        let first = try await store.commit(pages: [jpeg()], to: .newCaseFromGT(batchID: batch.id))
        let second = try await store.commit(pages: [jpeg()], to: .gcn(batchID: batch.id, caseID: first.caseID))
        let saved = try record(second.batch, first.caseID)
        let named = try #require(try await store.applyReading(batchID: batch.id, caseID: first.caseID, gcnVersion: saved.gcnVersion,
                                                              serialVersion: saved.serialVersion, status: .auto,
                                                              serial: Serial("AB 123456"), suggestion: nil))
        let result = try await BatchExporter.export(batch: named, store: store, destination: tempDir())
        let names = try FileManager.default.contentsOfDirectory(atPath: result.folder.path).sorted()
        #expect(names == ["AB 123456-GCN.pdf", "AB 123456-GT.pdf"])
    }

    @Test func reorderedPageKeepsFilesAndInvalidatesCoverOnlyWhenPageOneChanges() async throws {
        let (store, batch) = try await store()
        let start = try await store.commit(pages: [jpeg(width: 400), jpeg(width: 500), jpeg(width: 600)], to: .newCase(batchID: batch.id))
        let id = start.caseID
        let pages = try record(start.batch, id).gcnPages
        _ = try await store.rotatePage(batchID: batch.id, caseID: id, kind: .gcn, pageID: pages[2].id)
        let before = try record(try await store.batch(batch.id), id)
        // Trang 3 xuống trang 2: bìa giữ nguyên, phiên bản GCN vẫn tăng để kết quả đọc dở bị bỏ.
        let middle = try await store.reorderPage(batchID: batch.id, caseID: id, kind: .gcn, pageID: pages[2].id, to: 1)
        let afterMiddle = try record(middle.batch, id)
        #expect(afterMiddle.gcnPages.map(\.width) == [400, 600, 500])
        #expect(afterMiddle.gcnPages[1].rotation == 90, "độ xoay đi theo trang")
        #expect(afterMiddle.gcnPages.map(\.file) == [pages[0].file, pages[2].file, pages[1].file])
        #expect(afterMiddle.gcnVersion == before.gcnVersion + 1)
        #expect(afterMiddle.serialStatus == before.serialStatus)
        // Trang cuối lên trang 1: bìa đổi.
        let front = try await store.reorderPage(batchID: batch.id, caseID: id, kind: .gcn, pageID: pages[1].id, to: 0)
        let afterFront = try record(front.batch, id)
        #expect(afterFront.gcnPages.map(\.width) == [500, 400, 600])
        #expect(afterFront.gcnVersion == afterMiddle.gcnVersion + 1)
        #expect(afterFront.serialStatus == .pending && front.needsReading)
        for page in afterFront.gcnPages {
            let url = await store.pageURL(batchID: batch.id, page: page)
            #expect(FileManager.default.fileExists(atPath: url.path))
        }
        // Vị trí ngoài dải bị kẹp; đưa về đúng chỗ cũ thì không ghi gì.
        let clamped = try await store.reorderPage(batchID: batch.id, caseID: id, kind: .gcn, pageID: pages[1].id, to: 99)
        #expect(try record(clamped.batch, id).gcnPages.map(\.width) == [400, 600, 500])
        let same = try await store.reorderPage(batchID: batch.id, caseID: id, kind: .gcn, pageID: pages[1].id, to: 2)
        let versionBefore = try record(clamped.batch, id).gcnVersion
        let versionAfter = try record(same.batch, id).gcnVersion
        #expect(versionAfter == versionBefore)
        #expect(!same.needsReading)
        await #expect(throws: SmartDocError.pageNotFound) {
            _ = try await store.reorderPage(batchID: batch.id, caseID: id, kind: .gt, pageID: pages[1].id, to: 0)
        }
    }

    @Test func movedPageKeepsFileRotationAndOrder() async throws {
        let (store, batch) = try await store()
        let start = try await store.commit(pages: [jpeg(width: 400), jpeg(width: 500), jpeg(width: 600)], to: .newCase(batchID: batch.id))
        let id = start.caseID
        let pages = try record(start.batch, id).gcnPages
        _ = try await store.rotatePage(batchID: batch.id, caseID: id, kind: .gcn, pageID: pages[2].id)
        let moved = try await store.movePages(batchID: batch.id, caseID: id, pageIDs: [pages[2].id, pages[1].id], from: .gcn)
        let saved = try record(moved.batch, id)
        #expect(saved.gcnPages.map(\.width) == [400])
        #expect(saved.gtPages.map(\.width) == [500, 600], "Giữ thứ tự gốc, không theo thứ tự chọn")
        #expect(saved.gtPages[1].rotation == 90)
        #expect(saved.gtPages.map(\.file) == [pages[1].file, pages[2].file])
        for page in saved.gtPages {
            let url = await store.pageURL(batchID: batch.id, page: page)
            #expect(FileManager.default.fileExists(atPath: url.path))
        }
    }

    @Test func movingInnerPageKeepsNameAndCover() async throws {
        let (store, batch) = try await store()
        let start = try await store.commit(pages: [jpeg(), jpeg()], to: .newCase(batchID: batch.id))
        let named = try await store.setSerial(batchID: batch.id, caseID: start.caseID, serial: Serial("AB 123456"), status: .auto)
        let before = try record(named, start.caseID)
        let moved = try await store.movePages(batchID: batch.id, caseID: start.caseID, pageIDs: [before.gcnPages[1].id], from: .gcn)
        let saved = try record(moved.batch, start.caseID)
        #expect(!moved.needsReading && saved.serialStatus == .auto && saved.gcnVersion == before.gcnVersion)
    }

    @Test func movingCoverDropsNameReadFromIt() async throws {
        let (store, batch) = try await store()
        let start = try await store.commit(pages: [jpeg(), jpeg()], to: .newCase(batchID: batch.id))
        let named = try await store.setSerial(batchID: batch.id, caseID: start.caseID, serial: Serial("AB 123456"), status: .auto)
        let before = try record(named, start.caseID)
        let moved = try await store.movePages(batchID: batch.id, caseID: start.caseID, pageIDs: [before.gcnPages[0].id], from: .gcn)
        let saved = try record(moved.batch, start.caseID)
        #expect(moved.needsReading && saved.serial == nil && saved.serialStatus == .pending)
        #expect(saved.gcnVersion == before.gcnVersion + 1)
        #expect(moved.batch.revision > named.revision)
    }

    @Test func staleReadingIsRejectedAfterCoverMoves() async throws {
        let (store, batch) = try await store()
        let start = try await store.commit(pages: [jpeg(), jpeg()], to: .newCase(batchID: batch.id))
        let before = try record(start.batch, start.caseID)
        _ = try await store.movePages(batchID: batch.id, caseID: start.caseID, pageIDs: [before.gcnPages[0].id], from: .gcn)
        let result = try await store.applyReading(batchID: batch.id, caseID: start.caseID, gcnVersion: before.gcnVersion,
                                                  serialVersion: before.serialVersion, status: .auto,
                                                  serial: Serial("AB 123456"), suggestion: nil)
        #expect(result == nil)
    }

    @Test func movingAllOutOfGCNWaitsForGCN() async throws {
        let (store, batch) = try await store()
        let start = try await store.commit(pages: [jpeg(), jpeg()], to: .newCase(batchID: batch.id))
        let pages = try record(start.batch, start.caseID).gcnPages.map(\.id)
        let moved = try await store.movePages(batchID: batch.id, caseID: start.caseID, pageIDs: pages, from: .gcn)
        let saved = try record(moved.batch, start.caseID)
        #expect(!moved.needsReading && saved.serialStatus == .missing && saved.displayName == "Chờ GCN")
    }

    @Test func swapFixesScanningInTheWrongOrder() async throws {
        let (store, batch) = try await store()
        let first = try await store.commit(pages: [jpeg(width: 400), jpeg(width: 410)], to: .newCase(batchID: batch.id))
        let both = try await store.commit(pages: [jpeg(width: 500)], to: .gt(batchID: batch.id, caseID: first.caseID))
        let before = try record(both.batch, first.caseID)
        let swapped = try await store.swapDocuments(batchID: batch.id, caseID: first.caseID)
        let saved = try record(swapped.batch, first.caseID)
        #expect(swapped.needsReading)
        #expect(saved.gcnPages == before.gtPages && saved.gtPages == before.gcnPages)
        #expect(saved.gcnVersion == before.gcnVersion + 1)
    }

    @Test func confirmedNameSurvivesCoverChange() async throws {
        let (store, batch) = try await store()
        let first = try await store.commit(pages: [jpeg()], to: .newCase(batchID: batch.id))
        _ = try await store.commit(pages: [jpeg()], to: .gt(batchID: batch.id, caseID: first.caseID))
        _ = try await store.setSerial(batchID: batch.id, caseID: first.caseID, serial: Serial("AB 123456"), status: .confirmed)
        let swapped = try await store.swapDocuments(batchID: batch.id, caseID: first.caseID)
        #expect(!swapped.needsReading)
        #expect(try record(swapped.batch, first.caseID).serial == Serial("AB 123456"))
    }

    @Test func movingClearsCopiedNote() async throws {
        let (store, batch) = try await store()
        let source = try await store.commit(pages: [jpeg()], to: .newCaseFromGT(batchID: batch.id))
        let target = try await store.commit(pages: [jpeg()], to: .newCase(batchID: batch.id))
        let copied = try await store.copyGT(fromBatch: batch.id, fromCase: source.caseID, toBatch: batch.id, toCase: target.caseID)
        let page = try record(copied, target.caseID).gtPages[0]
        let moved = try await store.movePages(batchID: batch.id, caseID: target.caseID, pageIDs: [page.id], from: .gt)
        #expect(try record(moved.batch, target.caseID).gtCopiedFrom == nil)
    }

    @Test func wrongPageChangesNothing() async throws {
        let (store, batch) = try await store()
        let start = try await store.commit(pages: [jpeg()], to: .newCase(batchID: batch.id))
        await #expect(throws: SmartDocError.pageNotFound) {
            _ = try await store.movePages(batchID: batch.id, caseID: start.caseID, pageIDs: [UUID()], from: .gcn)
        }
        let page = try record(start.batch, start.caseID).gcnPages[0]
        await #expect(throws: SmartDocError.pageNotFound) {
            _ = try await store.movePages(batchID: batch.id, caseID: start.caseID, pageIDs: [page.id, UUID()], from: .gcn)
        }
        #expect(try await store.batch(batch.id).revision == start.batch.revision)
    }

    @Test func crashBeforeManifestLeavesEverythingInPlace() async throws {
        let root = try tempDir()
        let store = try BatchStore(root: root)
        let batch = try await store.createBatch(name: "a")
        let start = try await store.commit(pages: [jpeg(), jpeg()], to: .newCase(batchID: batch.id))
        let page = try record(start.batch, start.caseID).gcnPages[0]
        await store.setFaultInjector { if $0 == "beforeManifest" { throw Crash.now } }
        await #expect(throws: Crash.self) {
            _ = try await store.movePages(batchID: batch.id, caseID: start.caseID, pageIDs: [page.id], from: .gcn)
        }
        let loaded = try #require(await (try BatchStore(root: root)).loadAll().batches.first)
        #expect(loaded.cases[0].gcnPages.count == 2 && loaded.cases[0].gtPages.isEmpty)
        let url = await store.pageURL(batchID: batch.id, page: page)
        #expect(FileManager.default.fileExists(atPath: url.path))
    }

    /// Bản GT về muộn sau khi đã dùng lại GT không được trộn với GT dùng lại.
    @Test func lateScanDoesNotMixWithCopiedGT() async throws {
        let (store, batch) = try await store()
        let source = try await store.commit(pages: [jpeg()], to: .newCaseFromGT(batchID: batch.id))
        let target = try await store.commit(pages: [jpeg()], to: .newCase(batchID: batch.id))
        _ = try await store.copyGT(fromBatch: batch.id, fromCase: source.caseID, toBatch: batch.id, toCase: target.caseID)
        await #expect(throws: SmartDocError.gtAlreadyExists) {
            _ = try await store.commit(pages: [jpeg()], to: .gt(batchID: batch.id, caseID: target.caseID))
        }
        #expect(try record(try await store.batch(batch.id), target.caseID).gtPages.count == 1)
    }
}

/// Mỗi thao tác đổi trang chỉ được ghi manifest một lần: lỗi giữa hai lần ghi sẽ báo thất bại cho thay đổi đã lưu.
@Suite struct SingleManifestWriteTests {
    final class Writes: @unchecked Sendable {
        let lock = NSLock()
        var count = 0
        func note(_ phase: String) {
            guard phase == "beforeManifest" else { return }
            lock.lock(); count += 1; lock.unlock()
        }
    }

    private func page() -> PagePayload { PagePayload(jpeg: Data([0xff, 0xd8, 0xff, 0xd9]), width: 30, height: 40) }

    private func writes(_ store: BatchStore, _ body: () async throws -> Void) async throws -> Int {
        let counter = Writes()
        await store.setFaultInjector { counter.note($0) }
        try await body()
        await store.setFaultInjector(nil)
        return counter.count
    }

    private func fixture() async throws -> (BatchStore, UUID, UUID, CaseRecord) {
        let root = FileManager.default.temporaryDirectory.appendingPathComponent("SingleWrite-" + UUID().uuidString)
        let store = try BatchStore(root: root)
        let batch = try await store.createBatch(name: "giả")
        let made = try await store.commit(pages: [page(), page()], to: .newCase(batchID: batch.id))
        _ = try await store.setSerial(batchID: batch.id, caseID: made.caseID, serial: Serial("AB 111111"), status: .auto)
        let record = try #require(try await store.batch(batch.id).cases.first)
        return (store, batch.id, made.caseID, record)
    }

    @Test func everyScanTargetWritesOnce() async throws {
        let (store, b, c, record) = try await fixture()
        let cover = record.gcnPages[0].id
        let targets: [ScanTarget] = [.newCase(batchID: b), .newCaseFromGT(batchID: b), .gt(batchID: b, caseID: c),
                                     .gcn(batchID: b, caseID: c), .recapture(batchID: b, caseID: c, kind: .gcn, pageID: cover)]
        for target in targets {
            let count = try await writes(store) { _ = try await store.commit(pages: [page()], to: target) }
            #expect(count == 1, "\(target)")
        }
    }

    @Test func recaptureOfCoverDropsNameInOneWrite() async throws {
        let (store, b, c, record) = try await fixture()
        var result: ScanCommit?
        let count = try await writes(store) {
            result = try await store.commit(pages: [page()], to: .recapture(batchID: b, caseID: c, kind: .gcn, pageID: record.gcnPages[0].id))
        }
        #expect(count == 1)
        #expect(result?.needsReading == true)
        let saved = try #require(try await store.batch(b).cases.first)
        #expect(saved.serial == nil && saved.serialStatus == .pending)
    }

    @Test func recaptureOfOtherPageKeepsName() async throws {
        let (store, b, c, record) = try await fixture()
        let result = try await store.commit(pages: [page()], to: .recapture(batchID: b, caseID: c, kind: .gcn, pageID: record.gcnPages[1].id))
        #expect(!result.needsReading)
        #expect(try await store.batch(b).cases.first?.serial == Serial("AB 111111"))
    }

    @Test func recaptureDuringReadingReadsAgain() async throws {
        // Trang GCN đổi làm kết quả đọc dở bị bỏ; không đọc lại thì hồ sơ kẹt ở trạng thái đang đọc.
        let root = FileManager.default.temporaryDirectory.appendingPathComponent("SingleWrite-" + UUID().uuidString)
        let store = try BatchStore(root: root)
        let batch = try await store.createBatch(name: "giả")
        let made = try await store.commit(pages: [page(), page()], to: .newCase(batchID: batch.id))
        let second = try #require(made.batch.cases.first?.gcnPages[1].id)
        let result = try await store.commit(pages: [page()], to: .recapture(batchID: batch.id, caseID: made.caseID, kind: .gcn, pageID: second))
        #expect(result.needsReading)
    }

    @Test func deletingCoverDropsNameInOneWrite() async throws {
        let (store, b, c, record) = try await fixture()
        let count = try await writes(store) {
            _ = try await store.deletePage(batchID: b, caseID: c, kind: .gcn, pageID: record.gcnPages[0].id)
        }
        #expect(count == 1)
        let saved = try #require(try await store.batch(b).cases.first)
        #expect(saved.serial == nil && saved.serialStatus == .pending && saved.gcnPages.count == 1)
    }

    @Test func deletingLastGCNPageWaitsForCover() async throws {
        let (store, b, c, record) = try await fixture()
        _ = try await store.commit(pages: [page()], to: .gt(batchID: b, caseID: c))
        for item in record.gcnPages { _ = try await store.deletePage(batchID: b, caseID: c, kind: .gcn, pageID: item.id) }
        let saved = try #require(try await store.batch(b).cases.first)
        #expect(saved.serialStatus == .missing && saved.awaitsCover)
        #expect(saved.preferredKind == .gt)
    }

    @Test func confirmedNameSurvivesDeletingCover() async throws {
        let (store, b, c, record) = try await fixture()
        _ = try await store.setSerial(batchID: b, caseID: c, serial: Serial("AB 222222"), status: .confirmed)
        _ = try await store.deletePage(batchID: b, caseID: c, kind: .gcn, pageID: record.gcnPages[0].id)
        #expect(try await store.batch(b).cases.first?.serial == Serial("AB 222222"))
    }

    @Test func gtFirstWaitsForCoverUntilGCNArrives() async throws {
        let root = FileManager.default.temporaryDirectory.appendingPathComponent("SingleWrite-" + UUID().uuidString)
        let store = try BatchStore(root: root)
        let batch = try await store.createBatch(name: "giả")
        let first = try await store.commit(pages: [page()], to: .newCaseFromGT(batchID: batch.id))
        let waiting = try #require(first.batch.cases.first)
        #expect(!first.needsReading)
        #expect(waiting.awaitsCover && waiting.serialStatus == .missing && waiting.preferredKind == .gt)
        let second = try await store.commit(pages: [page()], to: .gcn(batchID: batch.id, caseID: first.caseID))
        let covered = try #require(second.batch.cases.first)
        #expect(second.needsReading)
        #expect(!covered.awaitsCover && covered.serialStatus == .pending && covered.preferredKind == .gcn)
    }

    @Test func failedReadingIsNotWaitingForCover() async throws {
        let (store, b, c, _) = try await fixture()
        let updated = try await store.setSerial(batchID: b, caseID: c, serial: nil, status: .missing)
        #expect(updated.cases.first?.awaitsCover == false)
    }

    @Test func typedNameOnGTOnlyCaseIsNotWaiting() async throws {
        let root = FileManager.default.temporaryDirectory.appendingPathComponent("SingleWrite-" + UUID().uuidString)
        let store = try BatchStore(root: root)
        let batch = try await store.createBatch(name: "giả")
        let made = try await store.commit(pages: [page()], to: .newCaseFromGT(batchID: batch.id))
        let updated = try await store.setSerial(batchID: batch.id, caseID: made.caseID, serial: Serial("AB 333333"), status: .confirmed)
        #expect(updated.cases.first?.awaitsCover == false)
    }

    @Test func scanTargetKnowsItsKind() {
        let id = UUID()
        #expect(ScanTarget.newCase(batchID: id).kind == .gcn)
        #expect(ScanTarget.newCaseFromGT(batchID: id).kind == .gt)
        #expect(ScanTarget.gt(batchID: id, caseID: id).kind == .gt)
        #expect(ScanTarget.gcn(batchID: id, caseID: id).kind == .gcn)
        #expect(ScanTarget.recapture(batchID: id, caseID: id, kind: .gt, pageID: id).kind == .gt)
    }
}
