import AppKit
import Foundation
import Testing
@testable import ReviewedAppModel
import SmartDocCore

/// Mô phỏng lỗi trên thư viện tạm để đi qua đường nhận, giữ bản quét và thử lại thật của app.
private final class RetryGate: @unchecked Sendable {
    private let lock = NSLock()
    private let resume = DispatchSemaphore(value: 0)
    private var hits = 0
    var count: Int { lock.withLock { hits } }

    func beforeManifest(block: Bool) {
        lock.withLock { hits += 1 }
        if block { _ = resume.wait(timeout: .now() + 3) }
    }
    func release() { resume.signal() }
}
@MainActor @Suite(.serialized) struct AppFailedScanRetryTests {
    enum Retry: Int, CaseIterable { case once, twice, discardQueued, twoDistinct }
    private func isolateInbox(_ root: String) {
        var settings = UserDefaults.standard.volatileDomain(forName: UserDefaults.argumentDomain)
        settings["exportFolder"] = URL(fileURLWithPath: root).appendingPathComponent("FakeExport").path
        UserDefaults.standard.setVolatileDomain(settings, forName: UserDefaults.argumentDomain)
    }
    private func pdf() throws -> Data {
        let data = NSMutableData()
        var rect = CGRect(x: 0, y: 0, width: 140, height: 200)
        let consumer = try #require(CGDataConsumer(data: data))
        let context = try #require(CGContext(consumer: consumer, mediaBox: &rect, nil))
        context.beginPDFPage(nil)
        context.setFillColor(gray: 0.4, alpha: 1)
        context.fill(rect)
        context.endPDFPage()
        context.closePDF()
        return data as Data
    }

    @Test func oneAttemptPerIdAndAnActiveWriteCannotBeDiscarded() async throws {
        let root = try #require(ProcessInfo.processInfo.environment["SMARTDOC_ROOT"])
        try #require(root.contains("CodexDeskApp-"))
        isolateInbox(root)
        let model = AppModel.shared
        for _ in 0..<300 where model.selection == nil { try await Task.sleep(for: .milliseconds(10)) }
        model.cancelStep()
        let batch = try await model.store.createBatch(name: "7.12.42am")
        await model.reload()
        model.selection = .batch(batch.id)
        // FailedScan chứa chính ảnh đã được giữ sau một lỗi lưu. Ca tham số bên dưới tạo lỗi từ đường nhận của app.
        let frame = PagePayload(data: try pdf(), fileExtension: "pdf", width: 140, height: 200)
        let item = FailedScan(pages: [frame], target: .newCaseFromGT(batchID: batch.id), sources: [])
        model.failedScans = [item]
        let attempts = RetryGate()
        await model.store.setFaultInjector { point in
            if point == "beforeManifest" {
                attempts.beforeManifest(block: true)
                throw SmartDocError.storageFull
            }
        }
        model.retryFailedScan()
        model.retryFailedScan()
        for _ in 0..<200 where attempts.count == 0 { try await Task.sleep(for: .milliseconds(5)) }
        try #require(attempts.count == 1)
        model.discardFailedScan()
        #expect(model.failedScan?.id == item.id)
        attempts.release()
        await model.finishReceiving()
        #expect(attempts.count == 1 && model.failedScan?.id == item.id)
        #expect(try await model.store.batch(batch.id).cases.isEmpty)
        await model.store.setFaultInjector(nil)
        model.retryFailedScan()
        await model.finishReceiving()
        #expect(try await model.store.batch(batch.id).cases.count == 1)
        #expect(model.failedScans.isEmpty)
    }
    @Test(.serialized, arguments: Retry.allCases)
    func eachFailedScanCanBeSavedAtMostOnce(_ operation: Retry) async throws {
        let root = try #require(ProcessInfo.processInfo.environment["SMARTDOC_ROOT"])
        try #require(root.contains("CodexDeskApp-"))
        isolateInbox(root)
        let model = AppModel.shared
        for _ in 0..<300 where model.selection == nil { try await Task.sleep(for: .milliseconds(10)) }
        model.cancelStep()
        model.alert = nil
        let b = try await model.store.createBatch(name: "\(operation.rawValue + 1).12.42am")
        await model.reload()
        model.selection = .batch(b.id)
        let data = try pdf()
        let file = URL(fileURLWithPath: root).appendingPathComponent("incoming.pdf")
        try data.write(to: file)
        await model.store.setFaultInjector { point in if point == "beforeManifest" { throw SmartDocError.storageFull } }
        for _ in 0..<(operation == .twoDistinct ? 2 : 1) {
            model.cancelStep()
            model.noteScanRequested(first: .gt)
            model.receive(files: [file])
            await model.finishReceiving()
        }
        let count = operation == .twoDistinct ? 2 : 1
        try #require(model.failedScans.count == count)
        let heldBytes = model.failedScans.map { $0.pages[0].data }
        let before = try await model.store.batch(b.id)
        try #require(before.cases.isEmpty)
        await model.store.setFaultInjector(nil)
        model.alert = nil
        model.retryFailedScan()
        if operation == .twice || operation == .twoDistinct { model.retryFailedScan() }
        if operation == .discardQueued { model.discardFailedScan() }
        await model.finishReceiving()
        let after = try await model.store.batch(b.id)
        let expected = operation == .discardQueued ? 0 : count
        #expect(after.cases.count == expected && after.revision == before.revision + expected)
        #expect(after.cases.allSatisfy { $0.gtPages.count == 1 })
        for (record, bytes) in zip(after.cases, heldBytes) {
            let page = try #require(record.gtPages.first)
            let url = await model.store.pageURL(batchID: b.id, page: page)
            #expect(try Data(contentsOf: url) == bytes)
        }
        #expect(model.failedScans.isEmpty)
    }
}
