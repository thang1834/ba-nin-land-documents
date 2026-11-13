import AppKit
import CoreGraphics
import ImageIO
import Testing
import UniformTypeIdentifiers
@testable import SmartDocCore
@testable import ReviewedAppModel

/// Run in AppModelReview with SMARTDOC_ROOT=.../CodexDeskApp-..., one suite per process. Ảnh giả, không camera, không cửa sổ.
///
/// Chụp bổ sung vào hồ sơ đã có qua mã QR, đi qua đúng `AppModel`: danh sách hồ sơ gửi xuống điện thoại, nút trên Mac,
/// trang về đúng hồ sơ cũ thay vì mở hồ sơ mới, và máy tự rời chế độ bổ sung khi hồ sơ đủ. Yêu cầu của điện thoại
/// gọi thẳng vào `hub.handle`, không qua mạng.
@MainActor private var startupFinished = false

@Suite(.serialized) struct AppPhoneSupplementTests {
    private struct Fixture {
        let batch: UUID
        /// GCN 2 trang, chưa có GT.
        let noGT: UUID
        /// GCN 1 trang, GT 2 mặt.
        let halfGCN: UUID
    }

    @MainActor private func prepare() async throws -> AppModel {
        let root = try #require(ProcessInfo.processInfo.environment["SMARTDOC_ROOT"])
        try #require(root.contains("CodexDeskApp-"))
        var defaults = UserDefaults.standard.volatileDomain(forName: UserDefaults.argumentDomain)
        defaults["exportFolder"] = root + "/Export"
        // Ảnh giả một màu: không để tự xếp đoán loại giấy, ca này đo đích lưu.
        defaults["deskAutoSort"] = false
        defaults["autoEnhance"] = false
        UserDefaults.standard.setVolatileDomain(defaults, forName: UserDefaults.argumentDomain)
        let model = AppModel.shared
        if !startupFinished {
            for _ in 0..<500 where model.selection == nil { try await Task.sleep(for: .milliseconds(10)) }
            await model.reloadLibrary()
            startupFinished = true
        }
        return model
    }

    private func photo() throws -> Data {
        let c = try #require(CGContext(data: nil, width: 600, height: 420, bitsPerComponent: 8, bytesPerRow: 0,
                                       space: CGColorSpace(name: CGColorSpace.sRGB)!, bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue))
        c.setFillColor(red: 0.93, green: 0.86, blue: 0.84, alpha: 1)
        c.fill(CGRect(x: 0, y: 0, width: 600, height: 420))
        let data = NSMutableData()
        let out = try #require(CGImageDestinationCreateWithData(data, UTType.jpeg.identifier as CFString, 1, nil))
        CGImageDestinationAddImage(out, try #require(c.makeImage()), nil)
        #expect(CGImageDestinationFinalize(out))
        return data as Data
    }

    @MainActor private func fixture(_ model: AppModel, name: String) async throws -> Fixture {
        let store = model.store
        let batch = try await store.createBatch(name: name)
        let page = PagePayload(jpeg: try photo(), width: 600, height: 420)
        let noGT = try await store.commit(pages: [page, page], to: .newCase(batchID: batch.id)).caseID
        _ = try await store.setSerial(batchID: batch.id, caseID: noGT, serial: Serial("AB 00000001"), status: .confirmed)
        let halfGCN = try await store.commit(pages: [page], to: .newCase(batchID: batch.id)).caseID
        _ = try await store.commit(pages: [page, page], to: .gt(batchID: batch.id, caseID: halfGCN))
        _ = try await store.setSerial(batchID: batch.id, caseID: halfGCN, serial: Serial("AB 00000002"), status: .confirmed)
        await model.reload()
        model.selection = .batch(batch.id)
        model.selectedCase = nil
        return Fixture(batch: batch.id, noGT: noGT, halfGCN: halfGCN)
    }

    @MainActor private func record(_ model: AppModel, _ batch: UUID, _ id: UUID) throws -> CaseRecord {
        try #require(model.batches.first { $0.id == batch }?.cases.first { $0.id == id })
    }

    @MainActor private func join(_ hub: PhoneLinkHub, name: String) async throws -> String {
        let reply = await hub.handle(HTTPRequest(method: "POST", path: "/join", query: ["t": hub.token, "name": name]))
        #expect(reply.status == 200)
        return try JSONDecoder().decode(PhoneLaneSnapshot.self, from: reply.body).lane
    }

    @MainActor private func upload(_ hub: PhoneLinkHub, lane: String, kind: String, _ data: Data) async throws -> PhoneLinkReply {
        let reply = await hub.handle(HTTPRequest(method: "POST", path: "/upload", query: ["t": hub.token, "lane": lane, "kind": kind],
                                                 headers: ["content-type": "image/jpeg"], body: data))
        return try JSONDecoder().decode(PhoneLinkReply.self, from: reply.body)
    }

    @MainActor @Test func phoneAndMacSupplementExistingCases() async throws {
        let model = try await prepare()
        let made = try await fixture(model, name: "bo-sung-tu-dien-thoai")
        await model.startPhoneLink()
        let hub = try #require(model.phoneLink)
        defer { model.stopPhoneLink() }
        hub.autoSort = false
        let lane = try await join(hub, name: "Lan")
        let image = try photo()

        // Điện thoại hỏi danh sách: cả hai hồ sơ đều còn thiếu, mới nhất trước, kèm đúng lời nói thiếu gì.
        let listed = await hub.handle(HTTPRequest(method: "GET", path: "/cases", query: ["t": hub.token, "lane": lane]))
        let cases = try JSONDecoder().decode(PhoneCaseList.self, from: listed.body).cases
        #expect(cases.map(\.id) == [made.halfGCN, made.noGT])
        #expect(cases.map(\.name) == ["AB 00000002", "AB 00000001"])
        #expect(cases.map(\.need) == ["GCN mới 1 trang", "thiếu GT"])

        // Nút trên Mac: ảnh sắp chụp của máy này vào hồ sơ thiếu GT, và Mac mở đúng hồ sơ ấy.
        let target = try record(model, made.batch, made.noGT)
        let laneState = try #require(hub.board.lane(lane))
        model.setPhoneSupplement(true, lane: laneState, batchID: made.batch, record: target)
        for _ in 0..<300 where hub.board.lane(lane)?.pinned != true { try await Task.sleep(for: .milliseconds(10)) }
        #expect(hub.board.lane(lane)?.caseID == made.noGT)
        #expect(hub.board.lane(lane)?.pinned == true)
        #expect(model.selectedCase == made.noGT)

        // Hai mặt GT về đúng hồ sơ cũ; mặt thứ hai làm hồ sơ đủ nên máy tự rời chế độ bổ sung.
        var reply = try await upload(hub, lane: lane, kind: "GT", image)
        #expect(reply.ok, "\(reply.message)")
        #expect(reply.lane?.pinned == true)
        reply = try await upload(hub, lane: lane, kind: "GT", image)
        #expect(reply.ok, "\(reply.message)")
        #expect(reply.lane?.pinned == false)
        #expect(reply.message.contains("hồ sơ đã đủ"))
        #expect(try record(model, made.batch, made.noGT).gtPages.count == 2)
        #expect(try record(model, made.batch, made.noGT).gcnPages.count == 2)
        #expect(model.batches.first { $0.id == made.batch }?.cases.count == 2)

        // Chọn trên điện thoại: hồ sơ đã có cả GCN lẫn GT. Luồng thường sẽ coi GCN tới là người tiếp theo;
        // đang bổ sung thì trang phải vào chính hồ sơ đó, thành trang 2.
        let attached = await hub.handle(HTTPRequest(method: "POST", path: "/attach",
                                                    query: ["t": hub.token, "lane": lane, "case": made.halfGCN.uuidString]))
        #expect(attached.status == 200)
        #expect(hub.board.lane(lane)?.caseID == made.halfGCN)
        reply = try await upload(hub, lane: lane, kind: "GCN", image)
        #expect(reply.ok, "\(reply.message)")
        #expect(try record(model, made.batch, made.halfGCN).gcnPages.count == 2)
        #expect(model.batches.first { $0.id == made.batch }?.cases.count == 2, "Không được mở hồ sơ mới")
        #expect(reply.lane?.pinned == false)
        // Tên đã xác nhận không bị đọc lại vì thêm trang.
        #expect(try record(model, made.batch, made.halfGCN).serial == Serial("AB 00000002"))

        // Hồ sơ nay đã đủ: GCN tiếp theo mới là hồ sơ của người sau.
        reply = try await upload(hub, lane: lane, kind: "GCN", image)
        #expect(reply.ok, "\(reply.message)")
        #expect(model.batches.first { $0.id == made.batch }?.cases.count == 3)
        model.selection = nil
    }

    @MainActor @Test func macCanEndASupplementAndUnknownCaseIsRefused() async throws {
        let model = try await prepare()
        let made = try await fixture(model, name: "bo-sung-thoi")
        await model.startPhoneLink()
        let hub = try #require(model.phoneLink)
        defer { model.stopPhoneLink() }
        hub.autoSort = false
        let lane = try await join(hub, name: "Minh")

        // Hồ sơ không còn trên Mac: trả lời rõ, không làm điện thoại mất phiên (409 chứ không phải 404).
        let refused = await hub.handle(HTTPRequest(method: "POST", path: "/attach",
                                                   query: ["t": hub.token, "lane": lane, "case": UUID().uuidString]))
        #expect(refused.status == 409)
        #expect(hub.board.lane(lane)?.pinned == false)

        let target = try record(model, made.batch, made.noGT)
        var laneState = try #require(hub.board.lane(lane))
        model.setPhoneSupplement(true, lane: laneState, batchID: made.batch, record: target)
        for _ in 0..<300 where hub.board.lane(lane)?.pinned != true { try await Task.sleep(for: .milliseconds(10)) }
        #expect(hub.board.lane(lane)?.pinned == true)

        // Tắt trên Mac: máy rời hồ sơ, ảnh sau mở hồ sơ mới chứ không vào hồ sơ vừa bổ sung dở.
        laneState = try #require(hub.board.lane(lane))
        model.setPhoneSupplement(false, lane: laneState, batchID: made.batch, record: target)
        #expect(hub.board.lane(lane)?.pinned == false)
        #expect(hub.board.lane(lane)?.caseID == nil)
        let reply = try await upload(hub, lane: lane, kind: "GCN", try photo())
        #expect(reply.ok, "\(reply.message)")
        #expect(try record(model, made.batch, made.noGT).gcnPages.count == 2)
        #expect(model.batches.first { $0.id == made.batch }?.cases.count == 3)
        model.selection = nil
    }
}
