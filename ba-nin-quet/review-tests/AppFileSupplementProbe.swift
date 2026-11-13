import AppKit
import ImageIO
import PDFKit
import SwiftUI
import UniformTypeIdentifiers
@testable import ReviewedAppModel
@testable import SmartDocCore

/// Run as an AppModelReview executable. Only the file chooser is substituted.
@main @MainActor struct AppFileSupplementProbe {
    struct Failure: Error { let reason: String }

    static func check(_ ok: Bool, _ reason: String) throws {
        if !ok { throw Failure(reason: reason) }
    }

    static func wait(_ reason: String, until ready: () -> Bool) async throws {
        for _ in 0..<300 {
            if ready() { return }
            try await Task.sleep(for: .milliseconds(20))
        }
        throw Failure(reason: reason)
    }

    static func main() {
        let app = NSApplication.shared
        app.setActivationPolicy(.prohibited)
        app.accessibilitySetValue(true, forAttribute: .init(rawValue: "AXEnhancedUserInterface"))
        Task {
            do { try await run(); print("PASS external GCN/GT attachment and file-first cases"); exit(0) }
            catch { print("FAIL", error); exit(1) }
        }
        app.run()
    }

    static func button(_ label: String, in node: AnyObject, depth: Int = 0) -> AnyObject? {
        guard depth < 40 else { return nil }
        if node.accessibilityRole?() == .button, (node.accessibilityLabel?() as String?) == label { return node }
        for child in node.accessibilityChildren?() ?? [] {
            if let match = button(label, in: child as AnyObject, depth: depth + 1) { return match }
        }
        return nil
    }

    static func run() async throws {
        let root = FileManager.default.temporaryDirectory.appendingPathComponent("CodexDeskApp-attach-" + UUID().uuidString)
        try FileManager.default.createDirectory(at: root, withIntermediateDirectories: true)
        defer { try? FileManager.default.removeItem(at: root) }
        setenv("SMARTDOC_ROOT", root.path, 1)
        UserDefaults.standard.setVolatileDomain(["exportFolder": root.appendingPathComponent("export").path, "autoEnhance": false],
                                               forName: UserDefaults.argumentDomain)
        let url = root.appendingPathComponent("test.pdf")
        let bytes = NSMutableData()
        var box = CGRect(x: 0, y: 0, width: 250, height: 350)
        let pdf = CGContext(consumer: CGDataConsumer(data: bytes)!, mediaBox: &box, nil)!
        for i in 0..<2 {
            pdf.beginPDFPage(nil)
            pdf.fill(CGRect(x: 10, y: 10, width: 40+i, height: 50))
            pdf.endPDFPage()
        }
        pdf.closePDF()
        try (bytes as Data).write(to: url)
        let tiff = root.appendingPathComponent("test.tiff")
        let tif = CGImageDestinationCreateWithURL(tiff as CFURL, UTType.tiff.identifier as CFString, 2, nil)!
        for width in [81, 129] {
            let image = CGContext(data: nil, width: width, height: 90, bitsPerComponent: 8, bytesPerRow: 0,
                                  space: CGColorSpaceCreateDeviceRGB(), bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue)!
            image.fill(CGRect(x: 0, y: 0, width: width, height: 90))
            CGImageDestinationAddImage(tif, image.makeImage()!, nil)
        }
        try check(CGImageDestinationFinalize(tif), "TIFF fixture")
        let tiffBytes = try Data(contentsOf: tiff)
        let model = AppModel.shared
        try await wait("Startup") { model.currentBatch != nil }
        let batch = model.currentBatch!
        let pages = try ScanImport.payloads(fromFile: url)
        let a = try await model.store.commit(pages: pages, to: .newCase(batchID: batch.id)).caseID
        let b = try await model.store.commit(pages: pages, to: .newCase(batchID: batch.id)).caseID
        _ = try await model.store.setSerial(batchID: batch.id, caseID: a, serial: Serial("AB 123456"), status: .confirmed)
        await model.reload()
        model.selectedCase = a
        model.viewedKind = .gt
        let host = NSHostingController(rootView: ContentView().environmentObject(model)
            .environmentObject(DriveManager.shared).environmentObject(UpdateManager.shared))
        host.sceneBridgingOptions = [.toolbars, .title]
        let window = NSWindow(contentRect: CGRect(x: -4000, y: -4000, width: 1180, height: 620),
                              styleMask: [.titled, .resizable, .fullSizeContentView], backing: .buffered, defer: false)
        window.contentViewController = host
        window.alphaValue = 0
        window.ignoresMouseEvents = true
        window.orderBack(nil)
        defer { window.orderOut(nil) }
        func click(_ label: String) async throws {
            try await wait(label) { button(label, in: host.view) != nil }
            _ = button(label, in: host.view)?.accessibilityPerformPress?()
            try await wait("File processing finished") { !model.isReceiving }
        }
        var picked = false
        model.chooseScanFiles = { prompt in
            picked = prompt.contains("GT") && prompt.contains("AB 123456")
            return [url, tiff]
        }
        try await click("Thêm GT từ file…")
        let first = model.currentCase!
        try check(picked && first.id == a && first.gcnPages.count == 2 && first.gtPages.count == 4, "Append to empty GT of selected case")
        try check(first.gtPages.map { ($0.file as NSString).pathExtension } == ["pdf", "pdf", "jpg", "jpg"], "Selected file order")
        try check(first.gtPages[2].width < first.gtPages[3].width, "Both TIFF pages in order")
        let preview = await model.previewDocument(for: first, kind: .gt)
        try check(preview?.pageCount == 4, "View all appended pages")

        // Another camera delivery is pending for B. Clicking Add GCN on A must not consume its target.
        model.viewedKind = .gcn
        model.step = .gt(batchID: batch.id, caseID: b)
        model.noteScanRequested()
        model.chooseScanFiles = { _ in model.selectedCase = b; return [url] }
        try await click("Thêm GCN từ file…")
        let stored = await model.store.loadAll().batches.first { $0.id == batch.id }!
        let updated = stored.cases.first { $0.id == a }!
        try check(updated.gcnPages.count == 4 && updated.gcnPages.prefix(2).map(\.id) == first.gcnPages.map(\.id), "Append, preserving old GCN pages")
        try check(updated.serial == first.serial && updated.gtPages == first.gtPages && stored.cases.count == 2, "Confirmed serial and GT unchanged")
        try check(model.selectedCase == b && model.step == .gt(batchID: batch.id, caseID: b) && model.awaitingScan, "Preserve selection and pending camera")
        model.receive(files: [url])
        try await wait("Camera delivery") { !model.isReceiving }
        try check(model.currentCase?.id == b && model.currentCase?.gtPages.count == 2, "Camera still delivers to B")

        let revision = model.currentBatch!.revision
        let bad = root.appendingPathComponent("broken.pdf")
        try Data("not a PDF".utf8).write(to: bad)
        model.chooseScanFiles = { _ in [url, bad] }
        model.showDocumentFilePanel(batchID: batch.id, caseID: b, kind: .gt)
        try await wait("Invalid file rejected") { !model.isReceiving && model.alert != nil }
        try check(model.currentBatch?.revision == revision && model.alert!.message.contains("broken.pdf"), "Multi-file failure is atomic")
        model.alert = nil
        model.chooseScanFiles = { _ in [] }
        model.showDocumentFilePanel(batchID: batch.id, caseID: b, kind: .gt)
        try check(model.currentBatch?.revision == revision && !model.isReceiving, "Cancel leaves the case alone")

        model.chooseScanFiles = { _ in [url] }
        model.showDocumentFilePanel(batchID: batch.id, caseID: nil, kind: .gt)
        try await wait("GT-first case") { !model.isReceiving && model.currentCase?.awaitsCover == true }
        let newID = model.selectedCase!
        try check(model.step == .gcn(batchID: batch.id, caseID: newID), "GT-first follow-up stays on the new case")
        model.noteScanRequested()
        model.showDocumentFilePanel(batchID: batch.id, caseID: newID, kind: .gcn)
        try await wait("First GCN") { !model.isReceiving && model.currentCase?.gcnPages.count == 2 }
        try check(model.currentCase?.gtPages.count == 2 && model.currentBatch?.cases.count == 3 && model.step == .idle, "Complete same case")
        try check(model.armed == .gcn(batchID: batch.id, caseID: newID), "Completing a step by file preserves any late camera delivery")
        model.cancelWaiting()

        // Supplementing reused GT changes only the destination copy.
        let copyID = try await model.store.commit(pages: pages, to: .newCase(batchID: batch.id)).caseID
        _ = try await model.store.copyGT(fromBatch: batch.id, fromCase: a, toBatch: batch.id, toCase: copyID)
        await model.reload()
        model.showDocumentFilePanel(batchID: batch.id, caseID: copyID, kind: .gt)
        try await wait("Supplement copied GT") { !model.isReceiving }
        let copy = model.currentBatch!.cases.first { $0.id == copyID }!
        try check(copy.gtCopiedFrom == nil && copy.gtPages.count == 6, "Independent GT copy can be extended")
        try check(model.currentBatch!.cases.first { $0.id == a }?.gtPages == first.gtPages, "GT source untouched")

        let locked = root.appendingPathComponent("locked.pdf")
        let lockedPDF = CGContext(locked as CFURL, mediaBox: &box, [kCGPDFContextUserPassword: "fixture",
                                                                    kCGPDFContextOwnerPassword: "owner"] as CFDictionary)!
        lockedPDF.beginPDFPage(nil)
        lockedPDF.fill(box)
        lockedPDF.endPDFPage()
        lockedPDF.closePDF()
        model.chooseScanFiles = { _ in [locked] }
        let beforeLocked = model.currentBatch!.revision
        model.showDocumentFilePanel(batchID: batch.id, caseID: copyID, kind: .gt)
        try await wait("Locked PDF rejected") { !model.isReceiving && model.alert?.message.contains("mật khẩu") == true }
        try check(model.currentBatch?.revision == beforeLocked, "Locked PDF leaves the case intact")
        let finalPDF = try Data(contentsOf: url)
        let finalTIFF = try Data(contentsOf: tiff)
        try check(finalPDF == bytes as Data && finalTIFF == tiffBytes, "User's files preserved byte-for-byte")
    }
}
