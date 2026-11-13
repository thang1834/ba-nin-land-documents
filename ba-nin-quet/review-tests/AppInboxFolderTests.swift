import AppKit
import CoreGraphics
import Testing
@testable import ReviewedAppModel
import SmartDocCore

/// Quét qua Finder thật trong các thư mục tạm. Không dùng thư mục Documents hoặc dữ liệu của người dùng.
@MainActor @Suite(.serialized) struct AppInboxFolderTests {
    private func pdf(_ gray: CGFloat) throws -> Data {
        let data = NSMutableData()
        var rect = CGRect(x: 0, y: 0, width: 120, height: 160)
        let sink = try #require(CGDataConsumer(data: data))
        let context = try #require(CGContext(consumer: sink, mediaBox: &rect, nil))
        context.beginPDFPage(nil)
        context.setFillColor(gray: gray, alpha: 1)
        context.fill(rect)
        context.endPDFPage()
        context.closePDF()
        return data as Data
    }

    @Test(.serialized, arguments: [false, true]) func onlyTheLastChosenFolderFeedsTheBatch(switchTwice: Bool) async throws {
        let root = try #require(ProcessInfo.processInfo.environment["SMARTDOC_ROOT"])
        try #require(root.contains("CodexDeskApp-"))
        let defaults = UserDefaults.standard
        let previous = defaults.object(forKey: "exportFolder")
        let savedDomain = defaults.volatileDomain(forName: UserDefaults.argumentDomain)
        defer {
            if let previous { defaults.set(previous, forKey: "exportFolder") } else { defaults.removeObject(forKey: "exportFolder") }
            defaults.setVolatileDomain(savedDomain, forName: UserDefaults.argumentDomain)
        }
        let base = URL(fileURLWithPath: root).appendingPathComponent(switchTwice ? "rapid" : "single")
        let first = base.appendingPathComponent("A")
        func overrideFolder(_ url: URL) {
            var settings = savedDomain
            settings["exportFolder"] = url.path
            defaults.setVolatileDomain(settings, forName: UserDefaults.argumentDomain)
        }
        overrideFolder(first)
        let model = AppModel.shared
        for _ in 0..<300 where model.selection == nil { try await Task.sleep(for: .milliseconds(10)) }
        model.cancelStep()
        model.exportFolder = first
        let batch = try await model.store.createBatch(name: switchTwice ? "6.12.42am" : "5.12.42am")
        await model.reload()
        model.selection = .batch(batch.id)
        let folders = switchTwice ? ["A", "B", "C"] : ["A", "B"]
        for name in folders.dropFirst() {
            let new = base.appendingPathComponent(name)
            overrideFolder(new)
            model.exportFolder = new
        }
        // Chọn lại cùng đích không được nhân đôi bộ theo dõi.
        model.exportFolder = base.appendingPathComponent(try #require(folders.last))
        model.noteScanRequested(first: .gt)
        let fm = FileManager.default
        var inputs: [URL] = []
        for (index, name) in folders.enumerated() {
            let inbox = base.appendingPathComponent(name).appendingPathComponent("Nhận từ iPhone")
            try fm.createDirectory(at: inbox, withIntermediateDirectories: true)
            let input = inbox.appendingPathComponent("Scanner.pdf")
            try pdf(index == folders.count - 1 ? 0.85 : 0.15).write(to: input)
            inputs.append(input)
        }
        let last = try #require(inputs.last)
        let deadline = ContinuousClock.now + .seconds(5)
        while fm.fileExists(atPath: last.path) && ContinuousClock.now < deadline { try await Task.sleep(for: .milliseconds(40)) }
        try await Task.sleep(for: .milliseconds(900))
        await model.finishReceiving()
        for old in inputs.dropLast() { #expect(fm.fileExists(atPath: old.path)) }
        #expect(!fm.fileExists(atPath: last.path))
        let saved = try await model.store.batch(batch.id)
        #expect(saved.cases.count == 1 && saved.cases.first?.gtPages.count == 1)
    }
}
