import AppKit
import Foundation
import SwiftUI
import Testing
@testable import SmartDocCore
@testable import ReviewedAppModel

/// Run only in an isolated AppModelReview harness with SMARTDOC_ROOT=.../CodexRouting-...,
/// one suite per process. Synthetic solid-color PDF pages contain no identity data.
///
/// Nút Xuất cho chọn lô: ngày gom nhiều lô thì xuất riêng được từng lô. Các ca ở đây dừng ở hộp hỏi hay hộp báo chặn,
/// không xuất thành công (xuất xong app gọi Finder lên trước, không được làm khi người dùng đang dùng máy).
@Suite(.serialized) struct AppExportLotChoiceTests {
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
        model.prompt = nil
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

    /// Một hồ sơ mới chỉ có GCN một trang trong lô `batch`; `serial` khác nil thì chốt tên luôn.
    @MainActor private func addCase(_ gray: CGFloat, to batch: UUID, serial: String?, in model: AppModel) async throws -> UUID {
        model.selection = .batch(batch)
        model.cancelStep()
        model.noteScanRequested()
        let board = NSPasteboard(name: .init("AppExportLotChoice-" + UUID().uuidString))
        defer { board.releaseGlobally() }
        board.clearContents()
        #expect(board.setData(try pdf(gray: gray), forType: .pdf))
        #expect(model.receive(pasteboard: board))
        for _ in 0..<500 {
            if !model.isReceiving { break }
            try await Task.sleep(for: .milliseconds(10))
        }
        let id = try #require(model.selectedCase)
        model.cancelStep()
        if let serial {
            _ = try await model.store.setSerial(batchID: batch, caseID: id, serial: try #require(Serial(serial)), status: .confirmed)
            await model.reload()
        }
        return id
    }

    @MainActor @Test func aDayWithSeveralLotsOffersEachLotThatHasCases() async throws {
        let model = try await prepare()
        let first = try await newLot("01.03.27", in: model)
        let second = try await newLot("01.03.27-2", in: model)
        let empty = try await newLot("01.03.27-3", in: model)
        let alone = try await newLot("02.03.27", in: model)
        _ = try await addCase(0.2, to: first, serial: "AB 100001", in: model)
        _ = try await addCase(0.4, to: second, serial: "AB 100002", in: model)
        _ = try await addCase(0.6, to: alone, serial: "AB 100003", in: model)

        model.selection = .batch(first)
        let day = try #require(model.selectedDay)
        #expect(day.sources.count == 3, "Ba lô cùng ngày, kể cả lô chưa có hồ sơ")
        #expect(Set(model.exportableLots.map(\.id)) == [first, second], "Lô chưa có hồ sơ không có gì để xuất")
        #expect(!model.exportableLots.contains { $0.id == empty })

        // Đứng ở lô nào của ngày thì danh sách cũng là các lô của cả ngày.
        model.selection = .batch(second)
        #expect(Set(model.exportableLots.map(\.id)) == [first, second])

        // Ngày chỉ có một lô: xuất ngày đã là xuất lô đó, không cần menu.
        model.selection = .batch(alone)
        #expect(model.exportableLots.isEmpty)
    }

    @MainActor @Test func exportingOneLotChecksThatLotOnly() async throws {
        let model = try await prepare()
        let ready = try await newLot("03.03.27", in: model)
        let blocked = try await newLot("03.03.27-2", in: model)
        _ = try await addCase(0.3, to: ready, serial: "AB 200001", in: model)
        let unnamed = try await addCase(0.5, to: blocked, serial: nil, in: model)
        // Chờ lượt đọc seri xong (trang một màu nên ra "chưa có tên"): lần đọc đầu của tiến trình có thể mất vài chục giây.
        for _ in 0..<900 {
            let status = model.batches.first { $0.id == blocked }?.cases.first { $0.id == unnamed }?.serialStatus
            if status != .pending { break }
            try await Task.sleep(for: .milliseconds(100))
        }
        #expect(model.batches.first { $0.id == blocked }?.cases.first { $0.id == unnamed }?.serialStatus == .missing)
        model.selection = .batch(ready)
        model.alert = nil
        model.prompt = nil

        // Lô đủ tên nhưng thiếu GT: chỉ là cảnh báo, app hỏi lại với tên đúng lô ấy. Lô kia chưa có tên không chặn nó.
        model.exportLot(ready)
        #expect(model.alert == nil, "Hồ sơ chưa có tên ở lô khác cùng ngày không được chặn lô này")
        #expect(model.prompt?.title == "Xuất lô 03.03.27?")
        #expect(!model.isExporting, "Chưa xác nhận thì chưa xuất")
        model.prompt = nil

        // Lô có hồ sơ chưa có tên: bị chặn, hộp báo nêu đúng lô và trỏ tới hồ sơ cần sửa.
        model.exportLot(blocked)
        #expect(model.prompt == nil)
        #expect(model.alert?.title == "Chưa xuất được lô 03.03.27-2")
        #expect(model.alert?.exportCase?.batchID == blocked)
        #expect(!model.isExporting)
        model.alert = nil

        // Cả ngày thì vẫn bị lô chưa xong chặn, như trước.
        model.exportCurrent()
        #expect(model.alert?.title == "Chưa xuất được ngày 03.03.27")
        model.alert = nil
    }
}
