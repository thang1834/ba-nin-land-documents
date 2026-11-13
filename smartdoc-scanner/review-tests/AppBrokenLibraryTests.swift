import AppKit
import CoreGraphics
import Foundation
import Testing
@testable import SmartDocCore
@testable import ReviewedAppModel

private func write(_ folder: URL, _ name: String) throws {
    try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
    let data = NSMutableData()
    var box = CGRect(x: 0, y: 0, width: 595, height: 842)
    let consumer = try #require(CGDataConsumer(data: data))
    let context = try #require(CGContext(consumer: consumer, mediaBox: &box, nil))
    context.beginPDFPage(nil)
    context.endPDFPage()
    context.closePDF()
    try (data as Data).write(to: folder.appendingPathComponent(name))
}

private func settle(_ condition: @MainActor () -> Bool) async throws {
    let deadline = ContinuousClock.now + .seconds(15)
    while await !condition() {
        try #require(ContinuousClock.now < deadline, "Timed out")
        try await Task.sleep(for: .milliseconds(5))
    }
}

/// Run alone: file `Imported` phải có trước khi AppModel khởi tạo.
@Suite(.serialized) struct AppBrokenLibraryTests {
    @MainActor @Test func theAppOpensAndScanningWorksWithABrokenLibrary() async throws {
        let root = try #require(ProcessInfo.processInfo.environment["SMARTDOC_ROOT"])
        try #require(root.contains("CodexDeskApp-"))
        UserDefaults.standard.set(root + "/Export", forKey: "exportFolder")
        let blocker = URL(fileURLWithPath: root).appendingPathComponent("Imported")
        try Data("file co san".utf8).write(to: blocker)

        let model = AppModel.shared
        try await settle { model.libraryProblem != nil }
        #expect(model.importedLots.isEmpty)

        // Phần quét vẫn chạy.
        let batch = try await model.store.createBatch(name: "lo-gia-van-quet")
        await model.reload()
        #expect(model.batches.contains { $0.id == batch.id })

        let source = URL(fileURLWithPath: root).appendingPathComponent("nguon")
        try write(source, "NP 111111-GCN.pdf")
        #expect(await model.importOldData(from: source) == nil)
        #expect(model.alert?.message == SmartDocError.libraryUnavailable.errorDescription)
        model.alert = nil
        #expect(!model.isImporting)
        #expect(FileManager.default.fileExists(atPath: blocker.path), "Không xóa file có sẵn")

        // Sửa xong thì nhập lại là thử lại.
        try FileManager.default.removeItem(at: blocker)
        let report = try #require(await model.importOldData(from: source))
        #expect(report.filesAdded == 1)
        #expect(model.libraryProblem == nil)
        model.alert = nil
    }
}
