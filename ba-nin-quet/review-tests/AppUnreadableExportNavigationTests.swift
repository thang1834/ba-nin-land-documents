import os
import AppKit
import CoreGraphics
import SwiftUI
import Testing
@testable import ReviewedAppModel
import SmartDocCore

/// Tất cả ảnh và lô đều dựng dưới SMARTDOC_ROOT tạm. Các nút được bấm trên hộp thoại của app.
@MainActor @Suite(.serialized) struct AppUnreadableExportNavigationTests {
    enum Choice: Int, CaseIterable { case open, dismiss, pageMoved, anotherLot, caseRenamed, destinationIsAFile, twoBadCases, newSearchWhileOpening }

    private func paint() throws -> PagePayload {
        let bytes = NSMutableData()
        var box = CGRect(x: 0, y: 0, width: 120, height: 160)
        let sink = try #require(CGDataConsumer(data: bytes))
        let ctx = try #require(CGContext(consumer: sink, mediaBox: &box, nil))
        ctx.beginPDFPage(nil)
        ctx.setFillColor(gray: 0.3, alpha: 1)
        ctx.fill(box)
        ctx.endPDFPage()
        ctx.closePDF()
        return PagePayload(data: bytes as Data, fileExtension: "pdf", width: 120, height: 160)
    }

    private func pump(_ window: NSWindow) async throws {
        window.contentView?.superview?.layoutSubtreeIfNeeded()
        window.displayIfNeeded()
        try await Task.sleep(for: .milliseconds(20))
    }

    private func all(_ view: NSView) -> [NSView] { view.subviews + view.subviews.flatMap(all) }

    private func repairButton(in window: NSWindow) -> AnyObject? {
        func find(_ node: AnyObject, depth: Int) -> AnyObject? {
            guard depth < 40 else { return nil }
            if node.accessibilityRole?() == .button, node.accessibilityLabel?() == "Quét lại trang 2" { return node }
            for child in (node.accessibilityChildren?() as [Any]?) ?? [] {
                if let result = find(child as AnyObject, depth: depth + 1) { return result }
            }
            return nil
        }
        guard let root = window.contentView else { return nil }
        if let button = find(root, depth: 0) { return button }
        for view in all(root) where String(describing: type(of: view)).contains("HostingView") {
            if let button = find(view, depth: 0) { return button }
        }
        return nil
    }

    @Test(.serialized, arguments: Choice.allCases)
    func theExportAlertOffersTheExactDocumentWithoutStartingACamera(_ choice: Choice) async throws {
        let root = try #require(ProcessInfo.processInfo.environment["SMARTDOC_ROOT"])
        try #require(root.contains("CodexDeskApp-"))
        let defaults = UserDefaults.standard
        let old = defaults.volatileDomain(forName: UserDefaults.argumentDomain)
        var isolated = old
        let output = URL(fileURLWithPath: root).appendingPathComponent(choice == .destinationIsAFile ? "NotAFolder" : "Export")
        if choice == .destinationIsAFile { try Data("file used as output destination".utf8).write(to: output) }
        isolated["exportFolder"] = output.path
        defaults.setVolatileDomain(isolated, forName: UserDefaults.argumentDomain)
        defer { defaults.setVolatileDomain(old, forName: UserDefaults.argumentDomain) }
        NSApplication.shared.accessibilitySetValue(true, forAttribute: NSAccessibility.Attribute(rawValue: "AXEnhancedUserInterface"))
        let model = AppModel.shared
        for _ in 0..<400 where model.selection == nil { try await Task.sleep(for: .milliseconds(10)) }
        model.alert = nil
        model.prompt = nil
        model.cancelStep()
        let b = try await model.store.createBatch(name: "\(10 + choice.rawValue).12.41am")
        let good = try paint()
        let bad = PagePayload(data: Data("synthetic-corrupt-page".utf8), fileExtension: "pdf", width: 120, height: 160)
        let other = try await model.store.commit(pages: [good, good], to: .newCase(batchID: b.id)).caseID
        _ = try await model.store.commit(pages: [good, good], to: .gt(batchID: b.id, caseID: other))
        let wanted = try await model.store.commit(pages: [good, good], to: .newCase(batchID: b.id)).caseID
        _ = try await model.store.commit(pages: [good, bad], to: .gt(batchID: b.id, caseID: wanted))
        _ = try await model.store.setSerial(batchID: b.id, caseID: other, serial: Serial("AB 100001"), status: .confirmed)
        let source = try await model.store.setSerial(batchID: b.id, caseID: wanted, serial: Serial("AB 100002"), status: .confirmed)
        let target = try #require(source.cases.first { $0.id == wanted })
        var third: UUID?
        if choice == .twoBadCases {
            let id = try await model.store.commit(pages: [good, bad], to: .newCase(batchID: b.id)).caseID
            _ = try await model.store.commit(pages: [good, good], to: .gt(batchID: b.id, caseID: id))
            _ = try await model.store.setSerial(batchID: b.id, caseID: id, serial: Serial("AB 100003"), status: .confirmed)
            third = id
        }
        await model.reload()
        model.selection = .batch(b.id)
        model.selectedCase = other
        model.viewedKind = .gcn
        model.searchText = "100001"
        let host = NSHostingController(rootView: ContentView().environmentObject(model).environmentObject(UpdateManager.shared)
            .environmentObject(DriveManager.shared).frame(minWidth: 1180, minHeight: 620))
        let win = NSWindow(contentViewController: host)
        win.alphaValue = 0
        win.isReleasedWhenClosed = false
        win.orderBack(nil)
        defer {
            win.orderOut(nil)
            model.alert = nil
            model.searchText = ""
        }
        for _ in 0..<10 { try await pump(win) }
        model.exportCurrent()
        for _ in 0..<200 where win.attachedSheet == nil { try await pump(win) }
        let alert = try #require(model.alert)
        let sheet = try #require(win.attachedSheet?.contentView)
        let buttons = all(sheet).compactMap { $0 as? NSButton }
        if choice == .destinationIsAFile {
            #expect(buttons.map(\.title) == ["Đóng"])
            #expect(model.selectedCase == other && model.isSearching)
            #expect(!alert.message.contains("AB 100002-GT.pdf"))
            #expect(try await model.store.batch(b.id).exportedRevision == nil)
            return
        }
        #expect(alert.message.contains("AB 100002-GT.pdf") && alert.message.contains("trang 2"))
        let open = try #require(buttons.first { $0.title == "Mở trang lỗi" }, "Các nút đang có: \(buttons.map(\.title))")
        try #require(model.selectedCase == other && model.isSearching && model.step == .idle)
        var current = b.id
        switch choice {
        case .pageMoved:
            // Không làm mới model: hành động từ lỗi cũ phải kiểm tra lại nội dung đang lưu.
            _ = try await model.store.deletePage(batchID: b.id, caseID: wanted, kind: .gt, pageID: target.gtPages[0].id)
        case .anotherLot:
            current = try await model.store.createBatch(name: "23.12.41am").id
            await model.reload()
            model.selection = .batch(current)
        case .caseRenamed:
            _ = try await model.store.setSerial(batchID: b.id, caseID: wanted, serial: Serial("AB 200002"), status: .confirmed)
        default: break
        }
        let snapshot = try await model.store.batch(b.id)
        let action = choice == .dismiss ? try #require(buttons.first { $0.title == "Đóng" }) : open
        if choice == .newSearchWhileOpening {
            let secondLot = try await model.store.createBatch(name: "29.12.41am")
            let reached = OSAllocatedUnfairLock(initialState: false)
            let resume = DispatchSemaphore(value: 0)
            defer { resume.signal() }
            await model.store.setFaultInjector { point in
                guard point == "beforeManifest" else { return }
                reached.withLock { $0 = true }
                _ = resume.wait(timeout: .now() + 8)
            }
            let writer = Task.detached { try await model.store.commit(pages: [good], to: .newCase(batchID: secondLot.id)) }
            for _ in 0..<150 where !reached.withLock({ $0 }) { try await pump(win) }
            try #require(reached.withLock { $0 })
            action.performClick(nil)
            for _ in 0..<10 { try await pump(win) }
            model.searchText = "a different active search"
            resume.signal()
            _ = try await writer.value
            await model.store.setFaultInjector(nil)
        } else { action.performClick(nil) }
        for _ in 0..<30 { try await pump(win) }
        #expect(model.selection == .batch(current) && model.step == .idle)
        switch choice {
        case .open, .caseRenamed, .twoBadCases:
            #expect(model.selectedCase == wanted && model.viewedKind == .gt && !model.isSearching)
            #expect(model.documentSelection == [.record(batch: b.id, caseID: wanted)])
        case .pageMoved, .dismiss:
            #expect(model.selectedCase == other && model.isSearching)
        case .anotherLot:
            #expect(model.selectedCase == nil)
        case .newSearchWhileOpening:
            #expect(model.selectedCase == other && model.searchText == "a different active search")
        case .destinationIsAFile: break
        }
        #expect(try await model.store.batch(b.id) == snapshot)
        #expect(win.attachedSheet == nil)
        if choice == .open || choice == .twoBadCases {
            let go = try #require(repairButton(in: win))
            try #require(go.accessibilityPerformPress?() == true)
            try #require(model.step == .recapture(batchID: b.id, caseID: wanted, kind: .gt, page: target.gtPages[1]))
            model.noteScanRequested()
            let scan = URL(fileURLWithPath: root).appendingPathComponent("single-replacement.pdf")
            try good.data.write(to: scan)
            model.receive(files: [scan])
            await model.finishReceiving()
            let fixed = try await model.store.batch(b.id)
            let repaired = try #require(fixed.cases.first { $0.id == wanted })
            #expect(repaired.gtPages[0] == target.gtPages[0] && repaired.gtPages[1].id == target.gtPages[1].id)
            #expect(repaired.gtPages[1].file != target.gtPages[1].file && repaired.gcnPages == target.gcnPages)
            #expect(fixed.cases.first { $0.id == other } == snapshot.cases.first { $0.id == other })
            var outputBatch = fixed
            if let third {
                model.exportCurrent()
                for _ in 0..<200 where win.attachedSheet == nil { try await pump(win) }
                let nextProblem = try #require(model.alert)
                #expect(nextProblem.message.contains("AB 100003-GCN.pdf") && nextProblem.message.contains("trang 2"))
                let sheet = try #require(win.attachedSheet?.contentView)
                let btn = try #require(all(sheet).compactMap { $0 as? NSButton }.first { $0.title == "Mở trang lỗi" })
                btn.performClick(nil)
                for _ in 0..<30 { try await pump(win) }
                try #require(model.selectedCase == third && model.viewedKind == .gcn && model.step == .idle)
                let secondRepair = try #require(repairButton(in: win))
                try #require(secondRepair.accessibilityPerformPress?() == true)
                model.noteScanRequested()
                model.receive(files: [scan])
                await model.finishReceiving()
                outputBatch = try await model.store.batch(b.id)
                #expect(outputBatch.cases.first { $0.id == wanted } == repaired)
                #expect(outputBatch.cases.first { $0.id == other } == snapshot.cases.first { $0.id == other })
                #expect(outputBatch.revision == snapshot.revision + 2)
            }
            let result = try await BatchExporter.export(batch: outputBatch, store: model.store,
                                                        destination: URL(fileURLWithPath: root).appendingPathComponent("Final"))
            #expect(result.fileCount == (third == nil ? 4 : 6) && FileManager.default.fileExists(atPath: result.zip.path))
        }
    }
}
