import AppKit
import CoreGraphics
import Testing
@testable import ReviewedAppModel
import SmartDocCore

/// Chỉ dùng thư viện tạm và ảnh giả. Đi từ bước chọn quét lại đến hàng đợi ghi của app.
@MainActor @Suite(.serialized) struct AppRecaptureIntegrityTests {
    enum Change: Int, CaseIterable {
        case replaceBeforeCamera, replaceDuringCamera, rotateSelected, removeSelected, otherPage, lotName
        var invalidatesSelection: Bool { self != .otherPage && self != .lotName }
    }

    private func pdf(_ shades: [CGFloat]) throws -> Data {
        let data = NSMutableData()
        var rect = CGRect(x: 0, y: 0, width: 120, height: 160)
        let sink = try #require(CGDataConsumer(data: data))
        let context = try #require(CGContext(consumer: sink, mediaBox: &rect, nil))
        for shade in shades {
            context.beginPDFPage(nil)
            context.setFillColor(gray: shade, alpha: 1)
            context.fill(rect)
            context.endPDFPage()
        }
        context.closePDF()
        return data as Data
    }

    private func page(_ shade: CGFloat) throws -> PagePayload {
        PagePayload(data: try pdf([shade]), fileExtension: "pdf", width: 120, height: 160)
    }

    private func model(in root: String) throws -> AppModel {
        try #require(root.contains("CodexDeskApp-"))
        var overrides = UserDefaults.standard.volatileDomain(forName: UserDefaults.argumentDomain)
        overrides["exportFolder"] = URL(fileURLWithPath: root).appendingPathComponent("Output").path
        UserDefaults.standard.setVolatileDomain(overrides, forName: UserDefaults.argumentDomain)
        return AppModel.shared
    }

    @Test func anExplicitRetakeInAQueueStillTargetsItsChosenPage() async throws {
        let root = try #require(ProcessInfo.processInfo.environment["SMARTDOC_ROOT"])
        let model = try model(in: root)
        for _ in 0..<300 where model.selection == nil { try await Task.sleep(for: .milliseconds(10)) }
        model.cancelStep()
        model.failedScans.removeAll()
        let origin = try await model.store.createBatch(name: "22.11.38am")
        let other = try await model.store.createBatch(name: "22.11.38pm")
        let record = try await model.store.commit(pages: [try page(0.3), try page(0.6)], to: .newCaseFromGT(batchID: origin.id))
        let source = try #require(record.batch.cases.first)
        let chosen = source.gtPages[1]
        let inputs = URL(fileURLWithPath: root)
        let newGt = inputs.appendingPathComponent("queued-new.pdf")
        let retake = inputs.appendingPathComponent("queued-retake.pdf")
        try pdf([0.2]).write(to: newGt)
        try pdf([0.85]).write(to: retake)
        await model.reload()
        model.selection = .batch(origin.id)
        model.selectedCase = source.id
        model.noteScanRequested(first: .gt)
        model.receive(files: [newGt])
        // Cả hai lượt đang chờ: file thứ hai đã có đích rõ ràng dù người dùng chưa mở camera.
        model.beginRecapture(source, kind: .gt, page: chosen)
        model.receive(files: [retake])
        model.selection = .batch(other.id)
        await model.finishReceiving()
        let end = try await model.store.batch(origin.id)
        let original = try #require(end.cases.first { $0.id == source.id })
        let added = try #require(end.cases.first { $0.id != source.id })
        #expect(end.cases.count == 2 && original.gtPages.count == 2)
        #expect(original.gtPages[0] == source.gtPages[0])
        #expect(original.gtPages[1].id == chosen.id && original.gtPages[1].file != chosen.file,
                "File quét lại phải thay đúng trang đã chọn trước khi rời lô")
        #expect(added.gtPages.count == 1 && added.gcnPages.isEmpty, "Lượt mới không được nhận nhầm file quét lại làm bìa GCN")
        #expect(try await model.store.batch(other.id).cases.isEmpty)
        #expect(model.selection == .batch(other.id))
    }

    @Test func ordinaryQueuedScansStillAdvanceToTheNextCase() async throws {
        let root = try #require(ProcessInfo.processInfo.environment["SMARTDOC_ROOT"])
        let model = try model(in: root)
        for _ in 0..<300 where model.selection == nil { try await Task.sleep(for: .milliseconds(10)) }
        model.cancelStep()
        let batch = try await model.store.createBatch(name: "24.11.38am")
        let commit = try await model.store.commit(pages: [try page(0.15)], to: .newCase(batchID: batch.id))
        let record = try #require(commit.batch.cases.first)
        _ = try await model.store.setSerial(batchID: batch.id, caseID: record.id, serial: Serial("KH 123456"), status: .confirmed)
        await model.reload()
        model.selection = .batch(batch.id)
        model.selectedCase = record.id
        model.beginGT(for: record)
        let folder = URL(fileURLWithPath: root)
        let gt = folder.appendingPathComponent("regular-gt.pdf")
        let cover = folder.appendingPathComponent("regular-cover.pdf")
        try pdf([0.7]).write(to: gt)
        try pdf([0.2]).write(to: cover)
        model.receive(files: [gt])
        model.receive(files: [cover])
        await model.finishReceiving()
        let saved = try await model.store.batch(batch.id)
        try #require(saved.cases.count == 2)
        let old = try #require(saved.cases.first { $0.id == record.id })
        let new = try #require(saved.cases.first { $0.id != record.id })
        #expect(old.gtPages.count == 1 && new.gcnPages.count == 1 && new.gtPages.isEmpty)
    }

    @Test func aStaleRetakeReturnsTheCurrentPageForANewChoice() async throws {
        let root = try #require(ProcessInfo.processInfo.environment["SMARTDOC_ROOT"])
        let model = try model(in: root)
        for _ in 0..<300 where model.selection == nil { try await Task.sleep(for: .milliseconds(10)) }
        model.cancelStep()
        model.failedScans.removeAll()
        model.alert = nil
        let lot = try await model.store.createBatch(name: "23.11.38am")
        let result = try await model.store.commit(pages: [try page(0.3)], to: .newCaseFromGT(batchID: lot.id))
        let record = try #require(result.batch.cases.first)
        let chosen = try #require(record.gtPages.first)
        await model.reload()
        model.selection = .batch(lot.id)
        model.selectedCase = record.id
        model.beginRecapture(record, kind: .gt, page: chosen)
        model.noteScanRequested()
        _ = try await model.store.replacePage(batchID: lot.id, caseID: record.id, kind: .gt, pageID: chosen.id, image: try page(0.9))
        let changed = try await model.store.batch(lot.id)
        let fresh = try #require(changed.cases.first?.gtPages.first)
        let file = URL(fileURLWithPath: root).appendingPathComponent("retry-from-new-choice.pdf")
        try pdf([0.1]).write(to: file)
        model.receive(files: [file])
        await model.finishReceiving()
        #expect(model.step == .idle, "Không giữ bước quét dựa trên trang đã cũ")
        #expect(model.currentCase?.gtPages.first == fresh, "Người dùng phải chọn được ngay phiên bản mới")
        let held = try #require(model.failedScan)
        try #require(try await model.store.batch(lot.id) == changed)
        // Thử lại bản cũ trong lúc một yêu cầu mới đang đợi không được hủy yêu cầu mới.
        let now = try #require(model.currentCase)
        model.beginRecapture(now, kind: .gt, page: fresh)
        model.retryFailedScan()
        await model.finishReceiving()
        #expect(model.step != .idle && model.failedScan?.id == held.id)
        model.noteScanRequested()
        model.receive(files: [file])
        await model.finishReceiving()
        #expect(try await model.store.batch(lot.id).revision == changed.revision + 1)
        #expect(model.failedScan?.id == held.id)
    }

    @Test(.serialized, arguments: Change.allCases)
    func onlyTheOriginallyChosenPageMayBeReplaced(_ change: Change) async throws {
        let root = try #require(ProcessInfo.processInfo.environment["SMARTDOC_ROOT"])
        let model = try model(in: root)
        for _ in 0..<300 where model.selection == nil { try await Task.sleep(for: .milliseconds(10)) }
        model.cancelStep()
        model.failedScans.removeAll()
        model.alert = nil
        let day = change.rawValue + 10
        let origin = try await model.store.createBatch(name: "\(day).11.38am")
        let other = try await model.store.createBatch(name: "\(day).11.38pm")
        let created = try await model.store.commit(pages: [try page(0.2), try page(0.4)], to: .newCaseFromGT(batchID: origin.id))
        let record = try #require(created.batch.cases.first)
        let chosen = record.gtPages[1]
        await model.reload()
        model.selection = .batch(origin.id)
        model.selectedCase = record.id
        model.beginRecapture(record, kind: .gt, page: chosen)
        if change != .replaceBeforeCamera { model.noteScanRequested() }

        switch change {
        case .replaceBeforeCamera, .replaceDuringCamera, .otherPage:
            let id = change == .otherPage ? record.gtPages[0].id : chosen.id
            _ = try await model.store.replacePage(batchID: origin.id, caseID: record.id, kind: .gt, pageID: id, image: try page(0.9))
        case .rotateSelected:
            _ = try await model.store.rotatePage(batchID: origin.id, caseID: record.id, kind: .gt, pageID: chosen.id)
        case .removeSelected:
            _ = try await model.store.deletePage(batchID: origin.id, caseID: record.id, kind: .gt, pageID: chosen.id)
        case .lotName:
            _ = try await model.store.renameBatch(origin.id, name: "20.11.38am")
        }
        await model.reload()
        if change == .replaceBeforeCamera { model.noteScanRequested() }
        try #require(model.awaitingScan)
        model.selection = .batch(other.id)
        let before = try await model.store.batch(origin.id)
        let caseBefore = try #require(before.cases.first)
        let otherBefore = try await model.store.batch(other.id)
        var originalBytes: [URL: Data] = [:]
        for stored in caseBefore.gtPages {
            let url = await model.store.pageURL(batchID: origin.id, page: stored)
            originalBytes[url] = try Data(contentsOf: url)
        }

        let lateFile = URL(fileURLWithPath: root).appendingPathComponent("late-\(day).pdf")
        try pdf([0.5, 0.7]).write(to: lateFile)
        model.receive(files: [lateFile])
        await model.finishReceiving()
        let end = try await model.store.batch(origin.id)
        if change.invalidatesSelection {
            #expect(end == before, "Trang đến muộn đã ghi đè phiên bản mới")
            let held = try #require(model.failedScan)
            #expect(held.target.batchID == origin.id && held.target.kind == .gt && held.pages.count == 2)
            #expect(held.pages.allSatisfy { !$0.data.isEmpty })
            model.retryFailedScan()
            await model.finishReceiving()
            #expect(try await model.store.batch(origin.id) == before)
            #expect(model.failedScans.map(\.id) == [held.id])
            for (url, bytes) in originalBytes { #expect(try Data(contentsOf: url) == bytes) }
        } else {
            #expect(end.revision == before.revision + 1)
            let gt = try #require(end.cases.first?.gtPages)
            try #require(gt.count == 2)
            #expect(gt[0] == caseBefore.gtPages[0])
            #expect(gt[1].id == chosen.id && gt[1].file != chosen.file)
            #expect(model.failedScans.isEmpty)
        }
        #expect(try await model.store.batch(other.id) == otherBefore)
        #expect(model.selection == .batch(other.id))
    }
}
