import AppKit
import CoreGraphics
import CoreText
import ImageIO
import Testing
import UniformTypeIdentifiers
@testable import SmartDocCore
@testable import ReviewedAppModel

/// Run in AppModelReview with SMARTDOC_ROOT=.../CodexDeskApp-..., one suite per process. Ảnh giả, không camera, không cửa sổ.
///
/// Ngày 10/11/2026 bộ đọc chữ của macOS hỏng trong app đang chạy: mọi bìa thành "không đọc được" dù bìa rõ, và không có
/// cách nào bảo app đọc lại ngoài chụp lại. Nút Đọc lại đưa hồ sơ chưa có tên về chờ đọc rồi đọc đúng bìa đang có.
@MainActor private var startupFinished = false

@Suite(.serialized) struct AppSerialRereadTests {
    private static let printed = "AB 123456"

    @MainActor private func prepare() async throws -> AppModel {
        let root = try #require(ProcessInfo.processInfo.environment["SMARTDOC_ROOT"])
        try #require(root.contains("CodexDeskApp-"))
        var defaults = UserDefaults.standard.volatileDomain(forName: UserDefaults.argumentDomain)
        defaults["exportFolder"] = root + "/Export"
        UserDefaults.standard.setVolatileDomain(defaults, forName: UserDefaults.argumentDomain)
        let model = AppModel.shared
        if !startupFinished {
            for _ in 0..<500 where model.selection == nil { try await Task.sleep(for: .milliseconds(10)) }
            await model.reloadLibrary()
            startupFinished = true
        }
        return model
    }

    /// Bìa giả có đúng một mã in rõ, như ca đọc được của bộ test lõi.
    private func cover(_ text: String?) throws -> PagePayload {
        let width = 1800, height = 1200
        let c = try #require(CGContext(data: nil, width: width, height: height, bitsPerComponent: 8, bytesPerRow: 0,
                                       space: CGColorSpace(name: CGColorSpace.sRGB)!, bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue))
        c.setFillColor(red: 1, green: 1, blue: 1, alpha: 1)
        c.fill(CGRect(x: 0, y: 0, width: width, height: height))
        if let text {
            let attrs: [NSAttributedString.Key: Any] = [
                NSAttributedString.Key(kCTFontAttributeName as String): CTFontCreateWithName("Helvetica-Bold" as CFString, 150, nil),
                NSAttributedString.Key(kCTForegroundColorAttributeName as String): CGColor(red: 0, green: 0, blue: 0, alpha: 1),
            ]
            c.textPosition = CGPoint(x: CGFloat(width) * 0.08, y: CGFloat(height) * 0.45)
            CTLineDraw(CTLineCreateWithAttributedString(NSAttributedString(string: text, attributes: attrs)), c)
        }
        let data = NSMutableData()
        let out = try #require(CGImageDestinationCreateWithData(data, UTType.jpeg.identifier as CFString, 1, nil))
        CGImageDestinationAddImage(out, try #require(c.makeImage()), [kCGImageDestinationLossyCompressionQuality: 0.9] as CFDictionary)
        #expect(CGImageDestinationFinalize(out))
        return PagePayload(jpeg: data as Data, width: width, height: height)
    }

    /// Một hồ sơ có bìa, trạng thái tên đặt sẵn như sau một lượt đọc hỏng.
    @MainActor private func fixture(_ model: AppModel, name: String, cover page: PagePayload, status: SerialStatus,
                                    serial: String? = nil) async throws -> (batch: UUID, record: CaseRecord) {
        let store = model.store
        let batch = try await store.createBatch(name: name)
        let id = try await store.commit(pages: [page], to: .newCase(batchID: batch.id)).caseID
        let loaded = try await store.batch(batch.id)
        let fresh = try #require(loaded.cases.first)
        if status == .confirmed {
            _ = try await store.setSerial(batchID: batch.id, caseID: id, serial: serial.flatMap { Serial($0) }, status: .confirmed)
        } else {
            _ = try await store.applyReading(batchID: batch.id, caseID: id, gcnVersion: fresh.gcnVersion, serialVersion: fresh.serialVersion,
                                             status: status, serial: nil, suggestion: nil)
        }
        await model.reload()
        model.selection = .batch(batch.id)
        model.selectedCase = id
        let record = try #require(model.currentBatch?.cases.first { $0.id == id })
        #expect(record.serialStatus == status)
        return (batch.id, record)
    }

    @MainActor private func settled(_ model: AppModel, batch: UUID, id: UUID) async throws -> CaseRecord {
        // Lần đọc đầu của tiến trình mất tới vài chục giây vì Vision khởi động.
        for _ in 0..<1200 {
            if let record = model.batches.first(where: { $0.id == batch })?.cases.first(where: { $0.id == id }),
               record.serialStatus != .pending { return record }
            try await Task.sleep(for: .milliseconds(100))
        }
        return try #require(model.batches.first { $0.id == batch }?.cases.first { $0.id == id })
    }

    @MainActor @Test func rereadNamesACaseLeftMissing() async throws {
        let model = try await prepare()
        let made = try await fixture(model, name: "doc-lai-co-ma", cover: try cover(Self.printed), status: .missing)
        model.rereadSerial(made.record)
        // Hồ sơ phải rời trạng thái "không đọc được" ngay khi bấm, rồi mới có kết quả.
        var sawPending = false
        for _ in 0..<200 where !sawPending {
            sawPending = model.batches.first { $0.id == made.batch }?.cases.first?.serialStatus == .pending
            if !sawPending { try await Task.sleep(for: .milliseconds(10)) }
        }
        let record = try await settled(model, batch: made.batch, id: made.record.id)
        #expect(record.serialStatus != .missing, "Bìa có mã in rõ thì đọc lại phải ra tên hoặc đề xuất")
        #expect(record.serial == Serial(Self.printed) || record.suggestion == Serial(Self.printed))
        #expect(!model.engineFailedCases.contains(record.id))
        model.selection = nil
    }

    @MainActor @Test func rereadOfABlankCoverStaysMissingWithoutBlamingTheEngine() async throws {
        let model = try await prepare()
        let made = try await fixture(model, name: "doc-lai-bia-trang", cover: try cover(nil), status: .missing)
        model.rereadSerial(made.record)
        try await Task.sleep(for: .milliseconds(300))
        let record = try await settled(model, batch: made.batch, id: made.record.id)
        #expect(record.serialStatus == .missing)
        #expect(record.serialVersion == made.record.serialVersion + 1, "Đã thật sự đọc lại, không phải bỏ qua")
        #expect(!model.engineFailedCases.contains(record.id), "Bìa trắng không phải lỗi của bộ đọc chữ")
        model.selection = nil
    }

    @MainActor @Test func rereadLeavesAConfirmedNameAlone() async throws {
        let model = try await prepare()
        let made = try await fixture(model, name: "doc-lai-da-chot", cover: try cover(Self.printed), status: .confirmed, serial: "XZ 654321")
        model.rereadSerial(made.record)
        try await Task.sleep(for: .seconds(1))
        let record = try #require(model.batches.first { $0.id == made.batch }?.cases.first)
        #expect(record.serialStatus == .confirmed)
        #expect(record.serial == Serial("XZ 654321"))
        #expect(record.serialVersion == made.record.serialVersion)
        model.selection = nil
    }
}
