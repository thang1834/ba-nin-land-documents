import AppKit
import PDFKit
import SwiftUI
import Testing
import SmartDocCore
@testable import ReviewedAppModel

@MainActor @Suite(.serialized) struct AppHeldScanCopyTests {
    private func pump(_ window: NSWindow, ticks: Int = 12) async throws {
        for _ in 0..<ticks {
            window.contentView?.superview?.layoutSubtreeIfNeeded()
            window.displayIfNeeded()
            try await Task.sleep(for: .milliseconds(20))
        }
    }

    private func subviews(_ view: NSView) -> [NSView] { view.subviews + view.subviews.flatMap(subviews) }

    private func controls(in window: NSWindow) throws -> [(node: AnyObject, role: String, title: String)] {
        var all: [(node: AnyObject, role: String, title: String)] = []
        func walk(_ node: AnyObject, _ depth: Int) {
            guard depth < 40 else { return }
            let role = (node.accessibilityRole?() as NSAccessibility.Role?)?.rawValue ?? ""
            if role == "AXButton" || role == "AXMenuButton" || role == "AXPopUpButton" {
                for attr in ["accessibilityLabel", "accessibilityTitle", "accessibilityHelp", "accessibilityValue"] {
                    let sel = NSSelectorFromString(attr)
                    guard node.responds(to: sel), let raw = node.perform(sel)?.takeUnretainedValue() else { continue }
                    let text = (raw as? NSAttributedString)?.string ?? (raw as? String) ?? ""
                    if !text.isEmpty { all.append((node, role, text)) }
                }
            }
            for child in (node.accessibilityChildren?() as [Any]?) ?? [] { walk(child as AnyObject, depth + 1) }
        }
        let content = try #require(window.contentView)
        walk(content, 0)
        for view in subviews(content) where String(describing: type(of: view)).contains("HostingView") { walk(view, 0) }
        return all
    }

    private func pdf(_ shades: [CGFloat]) throws -> Data {
        let data = NSMutableData()
        var rect = CGRect(x: 0, y: 0, width: 200, height: 140)
        let sink = try #require(CGDataConsumer(data: data))
        let c = try #require(CGContext(consumer: sink, mediaBox: &rect, nil))
        for shade in shades {
            c.beginPDFPage(nil); c.setFillColor(gray: shade, alpha: 1); c.fill(rect); c.endPDFPage()
        }
        c.closePDF()
        return data as Data
    }

    private func fixture(_ suffix: String) async throws -> (AppModel, FailedScan, Batch, Batch) {
        let path = try #require(ProcessInfo.processInfo.environment["SMARTDOC_ROOT"])
        try #require(path.contains("CodexDeskApp-"))
        var settings = UserDefaults.standard.volatileDomain(forName: UserDefaults.argumentDomain)
        settings["exportFolder"] = path + "-mock-export"
        UserDefaults.standard.setVolatileDomain(settings, forName: UserDefaults.argumentDomain)
        let model = AppModel.shared
        for _ in 0..<300 where model.selection == nil { try await Task.sleep(for: .milliseconds(10)) }
        model.failedScans.removeAll()
        model.alert = nil
        model.cancelStep()
        let source = try await model.store.createBatch(name: suffix + ".12.39am")
        let another = try await model.store.createBatch(name: suffix + ".12.39pm")
        let p = PagePayload(data: try pdf([0.65]), fileExtension: "pdf", width: 200, height: 140)
        let first = try await model.store.commit(pages: [p], to: .newCaseFromGT(batchID: source.id))
        let record = try #require(first.batch.cases.first)
        let page = try #require(record.gtPages.first)
        await model.reload()
        model.selection = .batch(source.id)
        model.selectedCase = record.id
        model.beginRecapture(record, kind: .gt, page: page)
        model.noteScanRequested()
        _ = try await model.store.rotatePage(batchID: source.id, caseID: record.id, kind: .gt, pageID: page.id)
        model.selection = .batch(another.id)
        let late = URL(fileURLWithPath: path).appendingPathComponent("late-\(suffix).pdf")
        try pdf([0.1, 0.9]).write(to: late)
        model.receive(files: [late]); await model.finishReceiving()
        let entry = try #require(model.failedScan)
        try #require(entry.pages.count == 2)
        model.alert = nil
        return (model, entry, try await model.store.batch(source.id), try await model.store.batch(another.id))
    }

    @Test func nativeCancelAndSaveWriteOnlyTheTwoPageCopy() async throws {
        let (model, item, src, other) = try await fixture("14")
        NSApplication.shared.accessibilitySetValue(true, forAttribute: NSAccessibility.Attribute(rawValue: "AXEnhancedUserInterface"))
        let window = NSWindow(contentViewController: NSHostingController(rootView: ScanBanner().environmentObject(model).frame(width: 900)))
        window.alphaValue = 0; window.isReleasedWhenClosed = false; window.orderBack(nil)
        defer { window.orderOut(nil) }
        try await pump(window)
        func click() throws {
            let all = try controls(in: window)
            let copy = try #require(all.first { $0.role == "AXButton" && $0.title == "Lưu bản sao PDF…" })
            try #require(copy.node.accessibilityPerformPress?() == true)
        }
        let out = FileManager.default.temporaryDirectory.appendingPathComponent("CodexDeskApp-copy-\(UUID()).pdf")
        defer { try? FileManager.default.removeItem(at: out) }
        var panelCalls = 0
        model.chooseHeldPDF = { _ in panelCalls += 1; return nil }
        try click(); try await pump(window); await model.finishReceiving()
        #expect(panelCalls == 1 && !FileManager.default.fileExists(atPath: out.path))
        let bytes = item.pages.map(\.data)
        model.chooseHeldPDF = { name in panelCalls += 1; return name.contains("GT") ? out : nil }
        try click(); try await pump(window); await model.finishReceiving()
        let doc = try #require(PDFDocument(url: out))
        #expect(panelCalls == 2 && doc.pageCount == 2)
        var shades: [CGFloat] = []
        for i in 0..<doc.pageCount {
            let page = try #require(doc.page(at: i))
            let img = page.thumbnail(of: CGSize(width: 60, height: 60), for: .mediaBox)
            let pixels = try #require(img.tiffRepresentation.flatMap { NSBitmapImageRep(data: $0) })
            let grey = try #require(pixels.colorAt(x: pixels.pixelsWide/2, y: pixels.pixelsHigh/2)?.usingColorSpace(.deviceGray))
            shades.append(grey.whiteComponent)
        }
        #expect(shades[0] < 0.4 && shades[1] > 0.65)
        #expect(model.failedScans.map(\.id) == [item.id] && model.failedScan?.pages.map(\.data) == bytes)
        #expect(try await model.store.batch(src.id) == src && model.selection == .batch(other.id))
        #expect(try await model.store.batch(other.id) == other)
    }

    @Test func choosingAForbiddenPathOrARejectedScanCannotClobberAFile() async throws {
        let (model, held, src, _) = try await fixture("15")
        let safeRoot = FileManager.default.temporaryDirectory.appendingPathComponent("CodexDeskApp-export-test-\(UUID())")
        let fm = FileManager.default
        try fm.createDirectory(at: safeRoot, withIntermediateDirectories: true)
        defer { try? fm.removeItem(at: safeRoot) }
        let target = safeRoot.appendingPathComponent("existing.pdf")
        let old = try pdf([0.4])
        try old.write(to: target)
        let invalid = FailedScan(pages: held.pages + [PagePayload(data: Data("unreadable PDF".utf8), fileExtension: "pdf", width: 120, height: 140)],
                                 target: held.target, sources: [])
        model.failedScans = [invalid]
        model.chooseHeldPDF = { _ in target }
        model.saveHeldPDF(invalid.id); await model.finishReceiving()
        #expect(try Data(contentsOf: target) == old && model.failedScan?.id == invalid.id)
        #expect(model.alert != nil)
        let alias = safeRoot.appendingPathComponent("alias")
        try fm.createSymbolicLink(at: alias, withDestinationURL: AppModel.supportRoot)
        let forbidden = alias.appendingPathComponent("new-backup.pdf")
        model.failedScans = [held]
        model.alert = nil
        model.chooseHeldPDF = { _ in forbidden }
        model.saveHeldPDF(held.id); await model.finishReceiving()
        #expect(!fm.fileExists(atPath: forbidden.path) && model.alert != nil)
        let raw = safeRoot.appendingPathComponent("scan-input.pdf")
        try old.write(to: raw)
        let sameInput = FailedScan(pages: held.pages, target: held.target, sources: [raw])
        model.failedScans = [sameInput]
        model.alert = nil
        model.chooseHeldPDF = { _ in raw }
        model.saveHeldPDF(sameInput.id); await model.finishReceiving()
        #expect(try Data(contentsOf: raw) == old && model.alert != nil)
        #expect(try await model.store.batch(src.id) == src && model.failedScan?.id == sameInput.id)
    }

    @Test func aRecoveryCopyCannotReenterThroughTheWatchedInbox() async throws {
        let (model, held, source, other) = try await fixture("17")
        model.cancelStep()
        let inbox = model.inboxFolder
        try #require(inbox.path.contains("CodexDeskApp-"))
        try FileManager.default.createDirectory(at: inbox, withIntermediateDirectories: true)
        let file = inbox.appendingPathComponent("separate-copy.pdf")
        model.chooseHeldPDF = { _ in file }
        model.saveHeldPDF(held.id)
        await model.finishReceiving()
        let created = FileManager.default.fileExists(atPath: file.path)
        // Cho bộ theo dõi thật đủ hai lần đọc kích thước ổn định.
        try await Task.sleep(for: .milliseconds(2400))
        await model.finishReceiving()
        let now = try await model.store.batch(other.id)
        #expect(!created && model.alert != nil)
        #expect(now == other && model.failedScan?.id == held.id)
        #expect(try await model.store.batch(source.id) == source)
    }

    @Test func changingTheExportFolderCannotTurnACopyIntoANewCase() async throws {
        let (model, item, original, selected) = try await fixture("18")
        model.cancelStep()
        let defaults = UserDefaults.standard
        let previous = defaults.volatileDomain(forName: UserDefaults.argumentDomain)
        let first = model.inboxFolder
        try FileManager.default.createDirectory(at: first, withIntermediateDirectories: true)
        let newFolder = first.deletingLastPathComponent().appendingPathComponent("second-export-folder")
        var settings = previous
        settings["exportFolder"] = newFolder.path
        defaults.setVolatileDomain(settings, forName: UserDefaults.argumentDomain)
        defer { defaults.setVolatileDomain(previous, forName: UserDefaults.argumentDomain) }
        let output = first.appendingPathComponent("copy-after-folder-change.pdf")
        model.chooseHeldPDF = { _ in output }
        model.saveHeldPDF(item.id)
        await model.finishReceiving()
        let accepted = FileManager.default.fileExists(atPath: output.path)
        try await Task.sleep(for: .milliseconds(2400))
        await model.finishReceiving()
        #expect(FileManager.default.fileExists(atPath: output.path) == accepted)
        if !accepted { #expect(model.alert != nil) }
        #expect(try await model.store.batch(selected.id) == selected)
        #expect(try await model.store.batch(original.id) == original)
        #expect(model.failedScans.map(\.id) == [item.id])
    }

    @Test func chooserCannotReplaceADiscardedScanWithTheNextOne() async throws {
        let (model, first, _, _) = try await fixture("16")
        let second = FailedScan(pages: first.pages, target: first.target, sources: [])
        model.failedScans.append(second)
        let output = FileManager.default.temporaryDirectory.appendingPathComponent("CodexDeskApp-stale-\(UUID()).pdf")
        defer { try? FileManager.default.removeItem(at: output) }
        model.chooseHeldPDF = { _ in model.discardFailedScan(); return output }
        model.saveHeldPDF(first.id); await model.finishReceiving()
        #expect(!FileManager.default.fileExists(atPath: output.path))
        #expect(model.failedScans.map(\.id) == [second.id])
    }
}
