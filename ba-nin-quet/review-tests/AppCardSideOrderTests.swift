import AppKit
import CoreGraphics
import Foundation
import ImageIO
import Testing
import UniformTypeIdentifiers
@testable import SmartDocCore
@testable import ReviewedAppModel

/// Run in AppModelReview with SMARTDOC_ROOT=.../CodexDeskApp-..., one suite per process. Ảnh giả đã đo sẵn mặt thẻ, không
/// camera, không cửa sổ, không Vision.
///
/// Lỡ chụp mặt sau thẻ trước mặt trước: đi qua đúng `AppModel` ở Camera trên bàn, iPhone qua mã QR và bản quét giữ lại
/// rồi lưu lại (cùng đường lưu với Quét bằng iPhone và thư mục nhận). GT ra mặt trước trước, dòng trạng thái nói một câu,
/// chụp đúng thứ tự thì không đổi gì.
@MainActor private var startupFinished = false

/// Hàng ảnh đã đo, lấy ra theo thứ tự chụp.
private final class Shots: @unchecked Sendable {
    private var pages: [PagePayload]
    private let lock = NSLock()
    init(_ pages: [PagePayload]) { self.pages = pages }
    func next() -> PagePayload {
        lock.lock()
        defer { lock.unlock() }
        return pages.removeFirst()
    }
}

@Suite(.serialized) struct AppCardSideOrderTests {
    @MainActor private func prepare() async throws -> AppModel {
        let root = try #require(ProcessInfo.processInfo.environment["SMARTDOC_ROOT"])
        try #require(root.contains("CodexDeskApp-"))
        var defaults = UserDefaults.standard.volatileDomain(forName: UserDefaults.argumentDomain)
        defaults["exportFolder"] = root + "/Export"
        // Ca này đo thứ tự mặt thẻ, không đo tự xếp loại giấy hay làm rõ.
        defaults["deskAutoSort"] = false
        defaults["autoEnhance"] = false
        UserDefaults.standard.setVolatileDomain(defaults, forName: UserDefaults.argumentDomain)
        let model = AppModel.shared
        if !startupFinished {
            for _ in 0..<500 where model.selection == nil { try await Task.sleep(for: .milliseconds(10)) }
            await model.reloadLibrary()
            startupFinished = true
        }
        if model.desk != nil { await model.closeDesk() }
        model.cancelStep()
        model.cancelWaiting()
        model.alert = nil
        return model
    }

    @MainActor private func wait(_ condition: @MainActor () -> Bool) async throws {
        for _ in 0..<1000 where !condition() { try await Task.sleep(for: .milliseconds(10)) }
        #expect(condition(), "AppModel did not settle")
    }

    /// JPEG thẻ một màu cỡ ID-1, để file trang mở được như ảnh thật.
    private static let card: Data = {
        let c = CGContext(data: nil, width: 1012, height: 638, bitsPerComponent: 8, bytesPerRow: 0,
                          space: CGColorSpace(name: CGColorSpace.sRGB)!, bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue)!
        c.setFillColor(red: 0.9, green: 0.93, blue: 0.96, alpha: 1)
        c.fill(CGRect(x: 0, y: 0, width: 1012, height: 638))
        let data = NSMutableData()
        let out = CGImageDestinationCreateWithData(data, UTType.jpeg.identifier as CFString, 1, nil)!
        CGImageDestinationAddImage(out, c.makeImage()!, nil)
        CGImageDestinationFinalize(out)
        return data as Data
    }()

    /// Số đo như `ScanOrientation.measure` trả: mặt trước có ảnh chân dung, mặt sau có dòng mã.
    private static func side(_ side: CardSide) -> PagePayload {
        var page = PagePayload(jpeg: card, width: 1012, height: 638, crop: .cropped)
        page.orientation = OrientationMeasure(rotation: 0, strength: 40, share: 1, isConfident: true,
                                              faces: side == .front ? 1 : 0, codeLines: side == .back ? 3 : 0)
        return page
    }

    @MainActor private func newBatch(_ model: AppModel, _ name: String) async throws -> UUID {
        let batch = try await model.store.createBatch(name: name)
        await model.reload()
        model.selection = .batch(batch.id)
        model.selectedCase = nil
        return batch.id
    }

    @MainActor private func gt(_ model: AppModel, _ batchID: UUID) async throws -> CaseRecord {
        try #require(try await model.store.batch(batchID).cases.first)
    }

    @MainActor private func shoot(_ session: DeskSession) async throws {
        #expect(session.shoot())
        try await wait { session.phase == .ready }
    }

    @MainActor @Test func deskBackThenFrontEndsFrontFirstAndReturnsToTheFront() async throws {
        let model = try await prepare()
        let batchID = try await newBatch(model, "The-mat-sau-truoc-ban")
        let shots = Shots([Self.side(.back), Self.side(.front)])
        let session = try #require(await model.openDesk(first: .gt, capture: { Self.card }, process: { _ in shots.next() }))
        try await shoot(session)
        #expect(session.notice == "Đã lưu trang 1 của GT.")
        try await shoot(session)
        #expect(session.notice == "Đã lưu trang 2 của GT. Đã đưa mặt trước lên trước.")
        let record = try await gt(model, batchID)
        #expect(record.gtPages.map(\.cardSide) == [.front, .back])
        let front = try #require(record.gtPages.first?.id)
        #expect(session.lastSavedPageID == front)
        // Đóng camera: cửa sổ chính mở đúng trang vừa chụp (nay là trang 1), không phải trang cuối.
        await model.closeDesk()
        #expect(model.selection == .batch(batchID) && model.selectedCase == record.id && model.viewedKind == .gt)
        #expect(model.pageFocus == .page(caseID: record.id, kind: .gt, pageID: front))
        #expect(model.failedScans.isEmpty)
    }

    @MainActor @Test func deskRightOrderChangesNothing() async throws {
        let model = try await prepare()
        let batchID = try await newBatch(model, "The-dung-thu-tu-ban")
        let shots = Shots([Self.side(.front), Self.side(.back)])
        let session = try #require(await model.openDesk(first: .gt, capture: { Self.card }, process: { _ in shots.next() }))
        try await shoot(session)
        try await shoot(session)
        #expect(session.notice == "Đã lưu trang 2 của GT.")
        let record = try await gt(model, batchID)
        #expect(record.gtPages.map(\.cardSide) == [.front, .back])
        await model.closeDesk()
        #expect(model.pageFocus == .last(caseID: record.id, kind: .gt))
    }

    @MainActor @Test func phoneBackThenFrontIsReorderedOnTheMacAndToldToThePhone() async throws {
        let model = try await prepare()
        let batchID = try await newBatch(model, "The-mat-sau-truoc-dien-thoai")
        let shots = Shots([Self.side(.back), Self.side(.front)])
        await model.startPhoneLink(process: { _ in shots.next() })
        let hub = try #require(model.phoneLink)
        defer { model.stopPhoneLink() }
        hub.autoSort = false
        let joined = await hub.handle(HTTPRequest(method: "POST", path: "/join", query: ["t": hub.token, "name": "Lan"]))
        let lane = try JSONDecoder().decode(PhoneLaneSnapshot.self, from: joined.body).lane
        func upload() async throws -> PhoneLinkReply {
            let reply = await hub.handle(HTTPRequest(method: "POST", path: "/upload", query: ["t": hub.token, "lane": lane, "kind": "GT"],
                                                     headers: ["content-type": "image/jpeg"], body: Self.card))
            return try JSONDecoder().decode(PhoneLinkReply.self, from: reply.body)
        }
        let first = try await upload()
        #expect(first.ok, "\(first.message)")
        #expect(model.notice == "Lan: trang 1 của GT.")
        let second = try await upload()
        #expect(second.ok, "\(second.message)")
        #expect(second.message.hasSuffix(PhoneLinkBoard.frontMovedNote), "\(second.message)")
        #expect(model.notice == "Lan: trang 2 của GT. Đã đưa mặt trước lên trước.")
        let record = try await gt(model, batchID)
        #expect(record.gtPages.map(\.cardSide) == [.front, .back])
        #expect(second.lane?.page?.id == record.gtPages.first?.id && second.lane?.page?.number == 1)
        #expect(model.selectedCase == record.id && model.viewedKind == .gt)
        // Bộ nhớ của app đi theo đĩa: danh sách đang vẽ cũng là mặt trước trước.
        #expect(model.batches.first { $0.id == batchID }?.cases.first?.gtPages.map(\.id) == record.gtPages.map(\.id))
    }

    /// Bản quét giữ lại rồi lưu lại đi qua cùng đường lưu với Quét bằng iPhone (Continuity) và thư mục nhận.
    @MainActor @Test func retriedScanOfTheFrontIsPutBeforeTheSavedBack() async throws {
        let model = try await prepare()
        let batchID = try await newBatch(model, "The-mat-sau-truoc-luu-lai")
        let back = try await model.store.commit(pages: [Self.side(.back)], to: .newCaseFromGT(batchID: batchID))
        await model.reload()
        model.failedScans.append(FailedScan(pages: [Self.side(.front)], target: .gt(batchID: batchID, caseID: back.caseID), sources: []))
        model.retryFailedScan()
        try await wait { !model.isReceiving && model.failedScans.isEmpty }
        #expect(model.notice == "Đã lưu GT 1 trang. Quét hồ sơ tiếp theo khi sẵn sàng. Đã đưa mặt trước lên trước.")
        let record = try await gt(model, batchID)
        #expect(record.gtPages.map(\.cardSide) == [.front, .back])
        #expect(record.gtPages.last?.id == back.pageIDs.first)
    }
}
