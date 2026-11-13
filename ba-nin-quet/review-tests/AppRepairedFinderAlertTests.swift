import AppKit
import CoreGraphics
import SwiftUI
import Testing
@testable import ReviewedAppModel
import SmartDocCore

@MainActor @Suite(.serialized) struct AppRepairedFinderAlertTests {
    enum Recovery: Int, CaseIterable { case sameFile, differentFile, newerAlert, userClosed }
    private func pdf(locked: Bool) throws -> Data {
        let bytes = NSMutableData()
        var frame = CGRect(x: 0, y: 0, width: 120, height: 160)
        let sink = try #require(CGDataConsumer(data: bytes))
        let options = [kCGPDFContextUserPassword: "synthetic-key", kCGPDFContextOwnerPassword: "synthetic-owner"] as CFDictionary
        let ctx = try #require(CGContext(consumer: sink, mediaBox: &frame, locked ? options : nil))
        for shade: CGFloat in [0.2, 0.8] {
            ctx.beginPDFPage(nil)
            ctx.setFillColor(gray: shade, alpha: 1)
            ctx.fill(frame)
            ctx.endPDFPage()
        }
        ctx.closePDF()
        return bytes as Data
    }

    private func until(_ check: @MainActor () -> Bool) async throws {
        let limit = ContinuousClock.now + .seconds(6)
        while !check() && ContinuousClock.now < limit { try await Task.sleep(for: .milliseconds(30)) }
        try #require(check())
    }

    @Test(.serialized, arguments: Recovery.allCases)
    func aValidReplacementMayDismissOnlyTheErrorForItsOwnSource(_ recovery: Recovery) async throws {
        let root = try #require(ProcessInfo.processInfo.environment["SMARTDOC_ROOT"])
        try #require(root.contains("CodexDeskApp-"))
        let defaults = UserDefaults.standard
        let savedSettings = defaults.volatileDomain(forName: UserDefaults.argumentDomain)
        defer { defaults.setVolatileDomain(savedSettings, forName: UserDefaults.argumentDomain) }
        var settings = savedSettings
        settings["exportFolder"] = root + "/FakeExport"
        defaults.setVolatileDomain(settings, forName: UserDefaults.argumentDomain)
        let model = AppModel.shared
        try await until { model.selection != nil && FileManager.default.fileExists(atPath: model.inboxFolder.path) }
        let batch = try await model.store.createBatch(name: "\(10 + recovery.rawValue).12.45am")
        await model.reload()
        model.selection = .batch(batch.id)
        model.cancelStep()
        model.alert = nil
        model.noteScanRequested(first: .gt)
        let window = NSWindow(contentViewController: NSHostingController(rootView: ContentView().environmentObject(model)
            .environmentObject(UpdateManager.shared).environmentObject(DriveManager.shared).frame(minWidth: 1180, minHeight: 620)))
        window.alphaValue = 0
        window.isReleasedWhenClosed = false
        window.orderBack(nil)
        defer {
            window.orderOut(nil)
            model.alert = nil
        }
        let blocked = model.inboxFolder.appendingPathComponent("source-\(recovery.rawValue).pdf")
        defer { try? FileManager.default.removeItem(at: blocked) }
        try pdf(locked: true).write(to: blocked, options: .atomic)
        try await until { model.alert != nil && window.attachedSheet != nil }
        let first = try #require(model.alert)
        #expect(first.message.localizedStandardContains("mật khẩu"))
        #expect(try await model.store.batch(batch.id).cases.isEmpty)
        let replacement: URL
        var remaining: UUID?
        switch recovery {
        case .differentFile:
            replacement = model.inboxFolder.appendingPathComponent("another-source.pdf")
            remaining = first.id
        case .newerAlert:
            model.alert = AppAlert(title: "Kiểm thử", message: "Thông báo mới cần được giữ")
            remaining = model.alert?.id
            replacement = blocked
        case .userClosed:
            model.alert = nil
            try await until { window.attachedSheet == nil }
            replacement = blocked
        case .sameFile:
            replacement = blocked
        }
        try pdf(locked: false).write(to: replacement, options: .atomic)
        try await until { !FileManager.default.fileExists(atPath: replacement.path) }
        await model.finishReceiving()
        let final = try await model.store.batch(batch.id)
        #expect(final.cases.count == 1 && final.cases.first?.gtPages.count == 2)
        try await Task.sleep(for: .milliseconds(350))
        #expect(model.alert?.id == remaining, "Thông báo phải còn đúng cho file đang lỗi.")
        #expect((window.attachedSheet != nil) == (remaining != nil))
        if recovery == .differentFile { #expect(FileManager.default.fileExists(atPath: blocked.path)) }
    }
}
