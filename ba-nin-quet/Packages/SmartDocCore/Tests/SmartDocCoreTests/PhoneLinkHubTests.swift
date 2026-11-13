import CoreGraphics
import Foundation
import ImageIO
import Testing
import UniformTypeIdentifiers
@testable import SmartDocCore

/// Kho giả trong bộ nhớ: đủ để hub xếp trang vào hồ sơ theo `ScanTarget`, thay và bỏ trang, mà không cần đĩa thật
/// ngoài một ảnh JPEG mẫu cho ảnh xem trước.
@MainActor
private final class FakeStore {
    var batch = Batch(name: "2026-11-09")
    var saved: [(lane: String, kind: DocumentKind, bytes: Data)] = []
    var failNext = false
    let sample: URL

    init() throws {
        let dir = FileManager.default.temporaryDirectory.appendingPathComponent("phonelink-hub-\(UUID().uuidString)")
        try FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        sample = dir.appendingPathComponent("sample.jpg")
        let context = try #require(CGContext(data: nil, width: 1200, height: 900, bitsPerComponent: 8, bytesPerRow: 0,
                                             space: CGColorSpaceCreateDeviceRGB(),
                                             bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue))
        context.setFillColor(CGColor(red: 0.95, green: 0.93, blue: 0.86, alpha: 1))
        context.fill(CGRect(x: 0, y: 0, width: 1200, height: 900))
        context.setFillColor(CGColor(red: 0.1, green: 0.1, blue: 0.1, alpha: 1))
        context.fill(CGRect(x: 100, y: 400, width: 1000, height: 40))
        let image = try #require(context.makeImage())
        let dest = try #require(CGImageDestinationCreateWithURL(sample as CFURL, UTType.jpeg.identifier as CFString, 1, nil))
        CGImageDestinationAddImage(dest, image, nil)
        #expect(CGImageDestinationFinalize(dest))
    }

    func save(_ page: PagePayload, _ target: ScanTarget, _ lane: PhoneLane) throws -> ScanCommit {
        if failNext {
            failNext = false
            throw SmartDocError.batchNotFound
        }
        let record = PageRecord(file: "p\(saved.count).jpg", width: page.width, height: page.height)
        let caseID: UUID
        switch target {
        case .newCase:
            var created = CaseRecord()
            created.gcnPages = [record]
            batch.cases.append(created)
            caseID = created.id
        case .newCaseFromGT:
            var created = CaseRecord()
            created.gtPages = [record]
            batch.cases.append(created)
            caseID = created.id
        case .gcn(_, let id):
            let index = try #require(batch.cases.firstIndex { $0.id == id })
            batch.cases[index].gcnPages.append(record)
            caseID = id
        case .gt(_, let id):
            let index = try #require(batch.cases.firstIndex { $0.id == id })
            batch.cases[index].gtPages.append(record)
            caseID = id
        case .recapture(_, let id, let kind, let pageID, _):
            let index = try #require(batch.cases.firstIndex { $0.id == id })
            var pages = batch.cases[index].pages(kind)
            let p = try #require(pages.firstIndex { $0.id == pageID })
            pages[p] = PageRecord(id: pageID, file: record.file, width: record.width, height: record.height)
            batch.cases[index].setPages(pages, kind: kind)
            caseID = id
        }
        saved.append((lane.id, target.kind, page.data))
        return ScanCommit(batch: batch, caseID: caseID, needsReading: target.kind == .gcn)
    }

    func delete(_ batchID: UUID, _ caseID: UUID, _ kind: DocumentKind, _ pageID: UUID) throws -> Batch {
        let index = try #require(batch.cases.firstIndex { $0.id == caseID })
        var pages = batch.cases[index].pages(kind)
        let p = try #require(pages.firstIndex { $0.id == pageID })
        pages.remove(at: p)
        batch.cases[index].setPages(pages, kind: kind)
        return batch
    }

    func record(_ batchID: UUID, _ caseID: UUID) -> CaseRecord? {
        batchID == batch.id ? batch.cases.first { $0.id == caseID } : nil
    }
}

@MainActor
@Suite struct PhoneLinkHubTests {
    private let token = "abcdefghjk"

    private enum Shape { case sheet, card, lowRes, keptWhole }

    /// Ảnh giả: 2000×2800 là tờ giấy đủ nét (5,6 MP), 1000×1600 là tỷ lệ thẻ, 1000×1000 là ít điểm ảnh với GCN (ngưỡng 2 MP);
    /// `delay` để thử thứ tự.
    private func makeHub(store: FakeStore, shape: Shape = .sheet, process: PhoneLinkHub.Process? = nil,
                         delay: @escaping @Sendable (Data) async -> Void = { _ in }) -> PhoneLinkHub {
        let backend = PhoneLinkHub.Backend(
            process: process ?? { data in
                await delay(data)
                switch shape {
                case .sheet: return PagePayload(jpeg: data, width: 2000, height: 2800, crop: .cropped)
                case .card: return PagePayload(jpeg: data, width: 1000, height: 1600, crop: .cropped)
                case .lowRes: return PagePayload(jpeg: data, width: 1000, height: 1000, crop: .cropped)
                case .keptWhole: return PagePayload(jpeg: data, width: 3000, height: 4000, crop: .keptWhole(.noEdges))
                }
            },
            save: { page, target, lane in try store.save(page, target, lane) },
            delete: { batchID, caseID, kind, pageID in try store.delete(batchID, caseID, kind, pageID) },
            pageFile: { _, _ in store.sample },
            batch: { store.batch.id },
            lookup: { store.record($0, $1) })
        let hub = PhoneLinkHub(token: token, address: "192.168.1.5", backend: backend)
        hub.autoSort = false
        return hub
    }

    private func get(_ path: String, _ query: [String: String]) -> HTTPRequest {
        HTTPRequest(method: "GET", path: path, query: query)
    }

    private func post(_ path: String, _ query: [String: String], body: Data = Data()) -> HTTPRequest {
        HTTPRequest(method: "POST", path: path, query: query, headers: ["content-type": "image/jpeg"], body: body)
    }

    private func join(_ hub: PhoneLinkHub, name: String? = nil) async throws -> String {
        var query = ["t": token]
        if let name { query["name"] = name }
        let response = await hub.handle(post("/join", query))
        #expect(response.status == 200)
        return try JSONDecoder().decode(PhoneLaneSnapshot.self, from: response.body).lane
    }

    private func upload(_ hub: PhoneLinkHub, lane: String, kind: String, bytes: Data) async throws -> PhoneLinkReply {
        let response = await hub.handle(post("/upload", ["t": token, "lane": lane, "kind": kind], body: bytes))
        #expect(response.status == 200)
        return try JSONDecoder().decode(PhoneLinkReply.self, from: response.body)
    }

    private func snapshot(_ response: HTTPResponse) throws -> PhoneLaneSnapshot {
        try JSONDecoder().decode(PhoneLaneSnapshot.self, from: response.body)
    }

    private func query(ofThumb thumb: String) throws -> [String: String] {
        let items = try #require(URLComponents(string: "http://mac" + thumb)?.queryItems)
        return Dictionary(uniqueKeysWithValues: items.map { ($0.name, $0.value ?? "") })
    }

    @Test func pageOnlyWorksWithTheToken() async throws {
        let hub = makeHub(store: try FakeStore())
        let bare = await hub.handle(get("/", [:]))
        #expect(bare.status == 200)
        #expect(!String(decoding: bare.body, as: UTF8.self).contains("/upload"))
        let armed = await hub.handle(get("/", ["t": token]))
        #expect(String(decoding: armed.body, as: UTF8.self).contains("/upload"))
    }

    @Test func wrongTokenIsForbidden() async throws {
        let hub = makeHub(store: try FakeStore())
        let response = await hub.handle(get("/state", ["t": "nope", "lane": "ab2c3d"]))
        #expect(response.status == 403)
    }

    @Test func unknownLaneIsGone() async throws {
        let hub = makeHub(store: try FakeStore())
        let response = await hub.handle(get("/state", ["t": token, "lane": "zz9zz9"]))
        #expect(response.status == 404)
    }

    @Test func gcnThenGTThenNextPersonsGCN() async throws {
        let store = try FakeStore()
        let hub = makeHub(store: store)
        let lane = try await join(hub, name: "Lan")
        let first = try await upload(hub, lane: lane, kind: "GCN", bytes: Data([1]))
        #expect(first.ok)
        #expect(first.lane?.gcn == 1 && first.lane?.cases == 1)
        #expect(first.message.contains("GCN"))
        let second = try await upload(hub, lane: lane, kind: "gt", bytes: Data([2]))
        #expect(second.lane?.gt == 1 && second.lane?.cases == 1)
        #expect(store.batch.cases.count == 1)
        #expect(store.batch.cases[0].gcnPages.count == 1 && store.batch.cases[0].gtPages.count == 1)
        let third = try await upload(hub, lane: lane, kind: "GCN", bytes: Data([3]))
        #expect(third.lane?.cases == 2 && third.lane?.gcn == 1 && third.lane?.gt == 0)
        #expect(store.batch.cases.count == 2)
        #expect(hub.lanes.first?.name == "Lan")
    }

    @Test func gtFirstCaseTakesTheFollowingGCN() async throws {
        let store = try FakeStore()
        let hub = makeHub(store: store)
        let lane = try await join(hub)
        _ = try await upload(hub, lane: lane, kind: "GT", bytes: Data([1]))
        let reply = try await upload(hub, lane: lane, kind: "GCN", bytes: Data([2]))
        #expect(reply.lane?.cases == 1 && reply.lane?.gcn == 1 && reply.lane?.gt == 1)
        #expect(store.batch.cases.count == 1)
    }

    @Test func twoPhonesKeepSeparateCases() async throws {
        let store = try FakeStore()
        let hub = makeHub(store: store)
        let lan = try await join(hub, name: "Lan")
        let minh = try await join(hub, name: "Minh")
        _ = try await upload(hub, lane: lan, kind: "GCN", bytes: Data([1]))
        _ = try await upload(hub, lane: minh, kind: "GCN", bytes: Data([2]))
        let reply = try await upload(hub, lane: lan, kind: "GT", bytes: Data([3]))
        #expect(store.batch.cases.count == 2)
        #expect(store.batch.cases[0].gtPages.count == 1 && store.batch.cases[1].gtPages.isEmpty)
        #expect(reply.lane?.name == "Lan")
    }

    @Test func uploadsOfOnePhoneKeepTheirOrder() async throws {
        let store = try FakeStore()
        // Ảnh đầu xử lý chậm hơn ảnh sau; ảnh sau vẫn phải vào sau.
        let hub = makeHub(store: store, delay: { data in
            if data == Data([1]) { try? await Task.sleep(for: .milliseconds(150)) }
        })
        let lane = try await join(hub)
        async let first = upload(hub, lane: lane, kind: "GCN", bytes: Data([1]))
        try? await Task.sleep(for: .milliseconds(20))
        async let second = upload(hub, lane: lane, kind: "GCN", bytes: Data([2]))
        _ = try await (first, second)
        #expect(store.saved.map(\.bytes) == [Data([1]), Data([2])])
        #expect(store.batch.cases.count == 1 && store.batch.cases[0].gcnPages.count == 2)
    }

    @Test func serialReadLaterShowsUpInState() async throws {
        let store = try FakeStore()
        let hub = makeHub(store: store)
        let lane = try await join(hub)
        let reply = try await upload(hub, lane: lane, kind: "GCN", bytes: Data([1]))
        #expect(reply.lane?.serial == nil)
        store.batch.cases[0].serial = Serial("AB 123456")
        store.batch.cases[0].serialStatus = .auto
        let state = try snapshot(await hub.handle(get("/state", ["t": token, "lane": lane])))
        #expect(state.serial == "AB 123456")
        // Đề xuất chưa chắc thì không gửi xuống.
        store.batch.cases[0].serialStatus = .suggested
        let again = try snapshot(await hub.handle(get("/state", ["t": token, "lane": lane])))
        #expect(again.serial == nil)
    }

    @Test func failedSaveIsReportedAndLaneIsFreed() async throws {
        let store = try FakeStore()
        let hub = makeHub(store: store)
        let lane = try await join(hub)
        store.failNext = true
        let reply = try await upload(hub, lane: lane, kind: "GCN", bytes: Data([1]))
        #expect(!reply.ok)
        #expect(reply.message.contains("chưa lưu được"))
        #expect(reply.lane?.busy == false)
        #expect(store.batch.cases.isEmpty)
        let retry = try await upload(hub, lane: lane, kind: "GCN", bytes: Data([1]))
        #expect(retry.ok && store.batch.cases.count == 1)
    }

    @Test func unreadableImageIsReported() async throws {
        let store = try FakeStore()
        let hub = makeHub(store: store, process: { _ in throw SmartDocError.invalidImage })
        let lane = try await join(hub)
        let reply = try await upload(hub, lane: lane, kind: "GCN", bytes: Data([1]))
        #expect(!reply.ok && reply.message.contains("không đọc được"))
        #expect(store.saved.isEmpty)
    }

    @Test func cardPressedAsGCNIsSortedIntoGT() async throws {
        let store = try FakeStore()
        let hub = makeHub(store: store, shape: .card)
        hub.autoSort = true
        let lane = try await join(hub)
        let reply = try await upload(hub, lane: lane, kind: "GCN", bytes: Data([1]))
        #expect(reply.ok)
        #expect(reply.lane?.gt == 1 && reply.lane?.gcn == 0)
        #expect(store.batch.cases[0].gtPages.count == 1)
        #expect(reply.message.contains("GT"))
        #expect(reply.lane?.page?.kind == .gt)
    }

    @Test func newCaseFromThePhoneStartsOver() async throws {
        let store = try FakeStore()
        let hub = makeHub(store: store)
        let lane = try await join(hub)
        _ = try await upload(hub, lane: lane, kind: "GCN", bytes: Data([1]))
        let fresh = try snapshot(await hub.handle(post("/new", ["t": token, "lane": lane])))
        #expect(fresh.gcn == 0 && fresh.page == nil)
        let reply = try await upload(hub, lane: lane, kind: "GCN", bytes: Data([2]))
        #expect(reply.lane?.cases == 2 && store.batch.cases.count == 2)
    }

    @Test func urlCarriesAddressPortAndToken() throws {
        let hub = makeHub(store: try FakeStore())
        #expect(hub.url == "http://192.168.1.5:0/?t=\(token)")
    }

    // MARK: Xem lại trang vừa chụp

    @Test func uploadReturnsThePageAndItsThumbnail() async throws {
        let store = try FakeStore()
        let hub = makeHub(store: store)
        let lane = try await join(hub)
        let reply = try await upload(hub, lane: lane, kind: "GCN", bytes: Data([1]))
        let page = try #require(reply.lane?.page)
        #expect(page.kind == .gcn && page.number == 1 && page.level == "ok")
        #expect(page.verdict.contains("Đã cắt theo giấy") && page.verdict.contains("5,6 MP"))
        #expect(page.thumb.hasPrefix("/thumb?t=\(token)&lane=\(lane)&page="))
        #expect(reply.lane?.retake == false)
        let thumb = await hub.handle(get("/thumb", try query(ofThumb: page.thumb)))
        #expect(thumb.status == 200)
        #expect(thumb.headers.contains { $0.name == "Content-Type" && $0.value == "image/jpeg" })
        let image = try #require(ImageTools.decode(thumb.body, maxEdge: 10_000))
        #expect(image.width <= 640 && image.height <= 640 && image.width > 100)
        // Ảnh mẫu nằm ngang 4:3 nên bản nhỏ cũng nằm ngang.
        #expect(image.width > image.height)
    }

    @Test func thumbnailOfAnotherPageIsRefused() async throws {
        let store = try FakeStore()
        let hub = makeHub(store: store)
        let lane = try await join(hub)
        _ = try await upload(hub, lane: lane, kind: "GCN", bytes: Data([1]))
        let other = await hub.handle(get("/thumb", ["t": token, "lane": lane, "page": UUID().uuidString]))
        #expect(other.status == 404)
    }

    @Test func retakeReplacesTheLastPageWhateverButtonWasPressed() async throws {
        let store = try FakeStore()
        let hub = makeHub(store: store)
        let lane = try await join(hub)
        let first = try await upload(hub, lane: lane, kind: "GCN", bytes: Data([1]))
        let original = try #require(first.lane?.page)
        let armed = try snapshot(await hub.handle(post("/retake", ["t": token, "lane": lane])))
        #expect(armed.retake && armed.message.contains("Chụp lại trang 1 của GCN"))
        let replaced = try await upload(hub, lane: lane, kind: "GT", bytes: Data([2]))
        #expect(replaced.ok)
        let page = try #require(replaced.lane?.page)
        #expect(page.id == original.id && page.kind == .gcn && page.number == 1)
        #expect(page.thumb != original.thumb)
        #expect(replaced.lane?.retake == false && replaced.lane?.gcn == 1 && replaced.lane?.gt == 0)
        #expect(replaced.message.contains("Đã thay trang 1 của GCN"))
        #expect(store.batch.cases.count == 1 && store.batch.cases[0].gcnPages.count == 1)
        #expect(store.batch.cases[0].gcnPages[0].file == "p1.jpg")
    }

    @Test func cancelledRetakeGoesBackToNormal() async throws {
        let store = try FakeStore()
        let hub = makeHub(store: store)
        let lane = try await join(hub)
        _ = try await upload(hub, lane: lane, kind: "GCN", bytes: Data([1]))
        _ = await hub.handle(post("/retake", ["t": token, "lane": lane]))
        let cancelled = try snapshot(await hub.handle(post("/retake", ["t": token, "lane": lane, "cancel": "1"])))
        #expect(!cancelled.retake)
        let reply = try await upload(hub, lane: lane, kind: "GT", bytes: Data([2]))
        #expect(reply.lane?.gcn == 1 && reply.lane?.gt == 1)
    }

    @Test func retakeWithoutAPageIsRefused() async throws {
        let hub = makeHub(store: try FakeStore())
        let lane = try await join(hub)
        let response = await hub.handle(post("/retake", ["t": token, "lane": lane]))
        #expect(response.status == 400)
    }

    @Test func deleteRemovesOnlyTheLastPage() async throws {
        let store = try FakeStore()
        let hub = makeHub(store: store)
        let lane = try await join(hub)
        let first = try await upload(hub, lane: lane, kind: "GCN", bytes: Data([1]))
        let second = try await upload(hub, lane: lane, kind: "GCN", bytes: Data([2]))
        let firstID = try #require(first.lane?.page?.id), secondID = try #require(second.lane?.page?.id)
        let stale = await hub.handle(post("/delete", ["t": token, "lane": lane, "page": firstID.uuidString]))
        #expect(stale.status == 400)
        let removed = try snapshot(await hub.handle(post("/delete", ["t": token, "lane": lane, "page": secondID.uuidString])))
        #expect(removed.page == nil && removed.gcn == 1)
        #expect(removed.message.contains("Đã bỏ trang 2 của GCN"))
        #expect(store.batch.cases[0].gcnPages.map(\.id) == [firstID])
        let again = await hub.handle(post("/delete", ["t": token, "lane": lane, "page": secondID.uuidString]))
        #expect(again.status == 400)
    }

    @Test func fewPixelsAndWholePhotoAreWarned() async throws {
        let low = makeHub(store: try FakeStore(), shape: .lowRes)
        var lane = try await join(low)
        let small = try await upload(low, lane: lane, kind: "GCN", bytes: Data([1]))
        #expect(small.lane?.page?.level == "warn")
        #expect(small.lane?.page?.verdict.contains("Còn 1,0 MP") == true)
        let whole = makeHub(store: try FakeStore(), shape: .keptWhole)
        lane = try await join(whole)
        let kept = try await upload(whole, lane: lane, kind: "GCN", bytes: Data([1]))
        #expect(kept.lane?.page?.level == "warn")
        #expect(kept.lane?.page?.verdict == CropKeepReason.noEdges.message)
    }
}
