import AppKit
import PDFKit
import SwiftUI
import Testing
import os
@testable import ReviewedAppModel
import SmartDocCore

@MainActor @Suite(.serialized) struct AppRepairLoadingTests {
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
            for attr in ["accessibilityLabel", "accessibilityTitle", "accessibilityHelp", "accessibilityValue"] {
                let sel = NSSelectorFromString(attr)
                guard node.responds(to: sel), let raw = node.perform(sel)?.takeUnretainedValue() else { continue }
                let text = (raw as? NSAttributedString)?.string ?? (raw as? String) ?? ""
                if !text.isEmpty { all.append((node, role, text)) }
            }
            for child in (node.accessibilityChildren?() as [Any]?) ?? [] { walk(child as AnyObject, depth + 1) }
        }
        let content = try #require(window.contentView)
        walk(content, 0)
        for view in subviews(content) where String(describing: type(of: view)).contains("HostingView") { walk(view, 0) }
        return all
    }

    /// Hồ sơ giả trên đĩa. Tạm giữ một lần ghi ở lô khác để đo đúng lúc bản xem đang mở.
    enum Change: Int, CaseIterable { case switchTab, replaceOnSameTab, refreshAnotherBatch }
    @Test(.serialized, arguments: Change.allCases)
    func pageToolsWaitForTheSelectedPaperBeforeActing(_ change: Change) async throws {
        let root = try #require(ProcessInfo.processInfo.environment["SMARTDOC_ROOT"])
        try #require(root.contains("CodexDeskApp-"))
        let defaults = UserDefaults.standard
        let saved = defaults.volatileDomain(forName: UserDefaults.argumentDomain)
        var local = saved
        local["exportFolder"] = URL(fileURLWithPath: root).appendingPathComponent("Output").path
        defaults.setVolatileDomain(local, forName: UserDefaults.argumentDomain)
        defer { defaults.setVolatileDomain(saved, forName: UserDefaults.argumentDomain) }
        let model = AppModel.shared
        for _ in 0..<400 where model.selection == nil { try await Task.sleep(for: .milliseconds(10)) }
        NSApplication.shared.accessibilitySetValue(true, forAttribute: NSAccessibility.Attribute(rawValue: "AXEnhancedUserInterface"))
        let batch = try await model.store.createBatch(name: "\(5 + change.rawValue).12.39am")
        let bytes = NSMutableData()
        let consumer = try #require(CGDataConsumer(data: bytes))
        var rect = CGRect(x: 0, y: 0, width: 120, height: 160)
        let ctx = try #require(CGContext(consumer: consumer, mediaBox: &rect, nil))
        ctx.beginPDFPage(nil)
        ctx.setFillColor(gray: 0.3, alpha: 1)
        ctx.fill(rect)
        ctx.endPDFPage()
        ctx.closePDF()
        let good = PagePayload(data: bytes as Data, fileExtension: "pdf", width: 120, height: 160)
        let bad = PagePayload(data: Data("bad PDF #2".utf8), fileExtension: "pdf", width: 120, height: 160)
        let id = try await model.store.commit(pages: [good, good], to: .newCase(batchID: batch.id)).caseID
        _ = try await model.store.commit(pages: [good, change == .switchTab ? bad : good], to: .gt(batchID: batch.id, caseID: id))
        _ = try await model.store.setSerial(batchID: batch.id, caseID: id, serial: Serial("CD 220002"), status: .confirmed)
        await model.reload()
        model.selection = .batch(batch.id)
        model.selectedCase = id
        model.viewedKind = change == .switchTab ? .gcn : .gt
        let host = NSHostingController(rootView: ContentView().environmentObject(model).environmentObject(UpdateManager.shared)
            .environmentObject(DriveManager.shared).frame(minWidth: 1180, minHeight: 620))
        let window = NSWindow(contentViewController: host)
        window.alphaValue = 0
        window.isReleasedWhenClosed = false
        window.orderBack(nil)
        defer { window.orderOut(nil) }
        try await pump(window)
        let validDeadline = ContinuousClock.now + .seconds(4)
        while !((try controls(in: window)).contains { $0.title == "Trang 1/2" }) && ContinuousClock.now < validDeadline {
            try await pump(window, ticks: 1)
        }
        try #require((try controls(in: window)).contains { $0.title == "Trang 1/2" })
        if change == .refreshAnotherBatch {
            let content = try #require(window.contentView)
            let view = try #require(subviews(content).compactMap { $0 as? PDFView }.first)
            let second = try #require(view.document?.page(at: 1))
            view.go(to: second)
            try await pump(window)
            try #require((try controls(in: window)).contains { $0.title == "Trang 2/2" })
        }
        var before = try await model.store.batch(batch.id)
        if change == .replaceOnSameTab {
            let oldPage = try #require(before.cases[0].gtPages.last)
            _ = try await model.store.commit(pages: [bad], to: .recapture(batchID: batch.id, caseID: id, kind: .gt,
                                                                              pageID: oldPage.id, expectedPage: oldPage))
            before = try await model.store.batch(batch.id)
        }
        let different = try await model.store.createBatch(name: "\(25 + change.rawValue).12.41am")
        let reached = OSAllocatedUnfairLock(initialState: false)
        let release = DispatchSemaphore(value: 0)
        defer { release.signal() }
        await model.store.setFaultInjector { point in
            guard point == "beforeManifest" else { return }
            reached.withLock { $0 = true }
            _ = release.wait(timeout: .now() + 10)
        }
        let work = Task.detached { try await model.store.commit(pages: [good], to: .newCase(batchID: different.id)) }
        let isPending = change != .refreshAnotherBatch
        do {
            let deadline = ContinuousClock.now + .seconds(3)
            while !reached.withLock({ $0 }) && ContinuousClock.now < deadline { try await pump(window, ticks: 1) }
            try #require(reached.withLock { $0 })
            if change != .switchTab {
                if change == .replaceOnSameTab { model.batches = model.batches.map { $0.id == batch.id ? before : $0 } }
                model.previewVersion += 1
            } else {
                model.viewedKind = .gt
            }
            try await pump(window, ticks: 8)
            let loading = try controls(in: window)
            #expect(loading.contains { $0.title == "Đang mở GT…" } == isPending)
            let retake = loading.first { $0.role == "AXButton" && $0.title == "Quét lại trang" }?.node
            let enabled = retake?.isAccessibilityEnabled?() == true
            if isPending && enabled { _ = retake?.accessibilityPerformPress?() }
            #expect(enabled == !isPending, "Nút quét lại phải thuộc bản xem đang hiển thị.")
            #expect(model.step == .idle, "Nút quét lại đã chọn một trang trước khi mở được GT.")
        } catch {
            release.signal()
            _ = try? await work.value
            await model.store.setFaultInjector(nil)
            throw error
        }
        release.signal()
        _ = try await work.value
        await model.store.setFaultInjector(nil)
        model.cancelStep()
        let expected = isPending ? "Quét lại trang 2" : "Trang 2/2"
        for _ in 0..<60 {
            if try controls(in: window).contains(where: { $0.title == expected }) { break }
            try await pump(window, ticks: 1)
        }
        #expect(try controls(in: window).contains { $0.title == expected })
        #expect(try await model.store.batch(batch.id) == before)
    }
}
