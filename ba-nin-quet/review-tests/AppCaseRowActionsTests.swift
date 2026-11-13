import AppKit
import Foundation
import SwiftUI
import Testing
@testable import SmartDocCore
@testable import ReviewedAppModel

/// Run only in an isolated AppModelReview harness with SMARTDOC_ROOT=.../CodexRouting-...,
/// one suite per process. Synthetic solid-color PDF pages contain no identity data.
///
/// Chuột phải và phím Delete của danh sách cả ngày đi qua `AppModel.delete(rows:)`: vùng chọn trải nhiều lô phải xóa
/// đúng hồ sơ ở từng lô, không đụng hồ sơ khác, và bước đang chờ quét cho hồ sơ bị xóa phải về rảnh.
@Suite(.serialized) struct AppCaseRowActionsTests {
    @MainActor private func prepare() async throws -> AppModel {
        let root = try #require(ProcessInfo.processInfo.environment["SMARTDOC_ROOT"])
        try #require(root.contains("CodexRouting-"))
        UserDefaults.standard.set(root + "/Export", forKey: "exportFolder")
        let model = AppModel.shared
        for _ in 0..<500 {
            if !model.batches.isEmpty && !model.isReceiving { break }
            try await Task.sleep(for: .milliseconds(10))
        }
        model.cancelStep()
        model.alert = nil
        return model
    }

    @MainActor private func newLot(_ name: String, in model: AppModel) async throws -> UUID {
        let batch = try await model.store.createBatch(name: name)
        await model.reload()
        return batch.id
    }

    private func pdf(gray: CGFloat) throws -> Data {
        let data = NSMutableData()
        var box = CGRect(x: 0, y: 0, width: 100, height: 140)
        let consumer = try #require(CGDataConsumer(data: data))
        let context = try #require(CGContext(consumer: consumer, mediaBox: &box, nil))
        context.beginPDFPage(nil)
        context.setFillColor(CGColor(gray: gray, alpha: 1))
        context.fill(box)
        context.endPDFPage()
        context.closePDF()
        return data as Data
    }

    /// Một hồ sơ mới trong lô `batch`, chỉ có GCN một trang. Trả về mã hồ sơ.
    @MainActor private func addCase(_ gray: CGFloat, to batch: UUID, in model: AppModel) async throws -> UUID {
        model.selection = .batch(batch)
        model.cancelStep()
        model.noteScanRequested()
        let board = NSPasteboard(name: .init("AppCaseRowActions-" + UUID().uuidString))
        defer { board.releaseGlobally() }
        board.clearContents()
        #expect(board.setData(try pdf(gray: gray), forType: .pdf))
        #expect(model.receive(pasteboard: board))
        for _ in 0..<500 {
            if !model.isReceiving { break }
            try await Task.sleep(for: .milliseconds(10))
        }
        #expect(!model.isReceiving)
        return try #require(model.selectedCase)
    }

    @MainActor private func cases(of batch: UUID, in model: AppModel) -> [UUID] {
        model.batches.first { $0.id == batch }?.cases.map(\.id) ?? []
    }

    @MainActor @Test func deletesSelectionSpanningTwoLots() async throws {
        let model = try await prepare()
        let first = try await newLot("rows-a", in: model)
        let second = try await newLot("rows-b", in: model)
        let kept = try await addCase(0.2, to: first, in: model)
        let goneA = try await addCase(0.4, to: first, in: model)
        let goneB = try await addCase(0.6, to: second, in: model)
        // Hồ sơ vừa quét GCN đang chờ GT: xóa nó thì bước quét không được trỏ vào hồ sơ đã mất.
        #expect(model.step == .gt(batchID: second, caseID: goneB))

        let rows: Set<DocumentRow> = [.record(batch: first, caseID: goneA), .record(batch: second, caseID: goneB),
                                      .report(source: .imported(UUID()), rowID: "khong-phai-ho-so")]
        let groups = model.workingRecords(in: rows)
        #expect(groups.count == 2, "Mỗi lô một nhóm, dòng PDF đã nhập không tính")
        #expect(Set(groups.flatMap(\.records).map(\.id)) == [goneA, goneB])

        model.delete(rows: rows)
        for _ in 0..<500 {
            if cases(of: first, in: model) == [kept] && cases(of: second, in: model).isEmpty { break }
            try await Task.sleep(for: .milliseconds(10))
        }
        #expect(cases(of: first, in: model) == [kept], "Hồ sơ không chọn của lô đầu phải còn nguyên")
        #expect(cases(of: second, in: model).isEmpty)
        #expect(model.step == .idle)
        for _ in 0..<200 {
            if model.notice == "Đã xóa 2 hồ sơ." { break }
            try await Task.sleep(for: .milliseconds(10))
        }
        #expect(model.notice == "Đã xóa 2 hồ sơ.")
        #expect(model.noticeTone == .done)

        // Trên đĩa cũng vậy, không chỉ trong bộ nhớ.
        let stored = try await model.store.batch(first)
        #expect(stored.cases.map(\.id) == [kept])
    }

    @MainActor @Test func deleteRequestNeedsAWorkingCase() async throws {
        let model = try await prepare()
        let lot = try await newLot("rows-c", in: model)
        let record = try await addCase(0.3, to: lot, in: model)
        model.cancelStep()

        var request = CaseDeleteRequest()
        request.ask([.report(source: .imported(UUID()), rowID: "pdf")], in: model)
        #expect(!request.isPresented, "Chỉ có dòng PDF đã nhập thì không có gì để xóa")
        request.ask([], in: model)
        #expect(!request.isPresented)

        let row = DocumentRow.record(batch: lot, caseID: record)
        request.ask([row], in: model)
        #expect(request.isPresented)
        #expect(request.rows == [row])
    }

    @MainActor @Test func unsupportedFileIsNamedInsteadOfIgnored() async throws {
        let model = try await prepare()
        let lot = try await newLot("rows-d", in: model)
        model.selection = .batch(lot)
        let before = cases(of: lot, in: model)
        model.open([URL(fileURLWithPath: "/nonexistent/ghi-chu.docx"), URL(fileURLWithPath: "/nonexistent/bang.xlsx")])
        let notice = try #require(model.notice)
        #expect(notice.contains("ghi-chu.docx"))
        #expect(notice.contains("1 file khác"))
        #expect(model.noticeTone == .info, "Việc chưa làm được không mang dấu tích")
        #expect(cases(of: lot, in: model) == before)

        model.say("Đã xong.")
        #expect(model.noticeTone == .done)
    }
}
