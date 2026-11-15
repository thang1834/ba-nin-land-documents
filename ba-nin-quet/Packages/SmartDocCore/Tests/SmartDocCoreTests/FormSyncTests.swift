import Foundation
import Testing
@testable import SmartDocCore

/// Đồng bộ lô đơn Mac–iPhone: luật gộp (hàm thuần), phần kho, và hai kho thật nối qua hub (gọi thẳng và qua HTTP loopback).
/// Mọi dữ liệu là hư cấu (`LandFormLot`).
@Suite("Đồng bộ lô đơn")
struct FormSyncTests {
    // MARK: Dựng

    /// Mac và iPhone, mỗi bên một kho riêng; iPhone gọi thẳng hub của Mac.
    @MainActor
    struct Pair {
        let mac: BatchStore
        let phone: BatchStore
        let hub: FormSyncHub
        let client: FormSyncClient
        let transport: FormSyncDirectTransport
        let changed: ChangeLog

        init(token: String = "macsynctoken1") throws {
            mac = try BatchStore(root: LandFormLot.tempDir().appendingPathComponent("Batches"))
            phone = try BatchStore(root: LandFormLot.tempDir().appendingPathComponent("Batches"))
            let log = ChangeLog()
            changed = log
            hub = FormSyncHub.detached(store: mac, device: UUID(), name: "Mac Mẫu", token: token,
                                       backend: .init(changed: { ids in log.ids.formUnion(ids) }))
            client = FormSyncClient(store: phone, ledgerDirectory: try LandFormLot.tempDir())
            let hub = hub
            transport = FormSyncDirectTransport(token: token, deviceName: "iPhone của Mẫu") { await hub.handle($0) }
        }

        func sync(now: Date = Date()) async throws -> FormSyncReport {
            try await client.sync(peer: hub.device, transport: transport, now: now)
        }
    }

    @MainActor
    final class ChangeLog {
        var ids: Set<UUID> = []
    }

    /// Lô đơn với một đơn đủ GT hai mặt và chữ ký.
    static func lot(in store: BatchStore, name: String = "13.11.26", people: [String], firstParcel: Int = 20) async throws
        -> (Batch, [UUID]) {
        let lot = try await store.createBatch(name: name, kind: .landForm)
        var ids: [UUID] = []
        for (index, person) in people.enumerated() {
            let (_, id) = try await store.addFormCase(batchID: lot.id,
                                                      form: LandFormLot.record(name: person, number: String(firstParcel + index)))
            _ = try await store.addPages(batchID: lot.id, caseID: id, kind: .gt,
                                         images: [LandFormLot.page(gray: 0.9), LandFormLot.page(gray: 0.8, original: true)])
            _ = try await store.setSignature(batchID: lot.id, caseID: id, png: LandFormLot.signature())
            ids.append(id)
        }
        return (try await store.batch(lot.id), ids)
    }

    static func landBatches(_ store: BatchStore) async -> [Batch] {
        await store.loadAll().batches.filter(\.isLandForm)
    }

    /// Mọi file trang mà manifest nhắc tới đều có trên đĩa. `originals` là false với lô quét trên iPhone: ảnh toàn khung
    /// của hồ sơ đã khớp với Mac ở lại Mac (`FormSyncOriginalsTests`).
    static func filesPresent(_ store: BatchStore, _ batch: Batch, originals: Bool = true) async -> Bool {
        let skipped = originals ? [] : Set(batch.cases.flatMap(\.originalFiles))
        for name in batch.cases.flatMap(\.allFiles) where !skipped.contains(name) {
            if await store.syncFileURL(batchID: batch.id, name: name) == nil { return false }
        }
        return true
    }

    static func names(_ batch: Batch) -> [String] { batch.cases.map { $0.form?.form.fullName ?? "" } }

    // MARK: Hai kho qua hub

    @Test("Hai lô hôm nay cùng tên gộp làm một, mang mã lô của Mac, đủ file ở cả hai máy")
    @MainActor
    func pairsSameNameLots() async throws {
        let pair = try Pair()
        let (macLot, _) = try await Self.lot(in: pair.mac, people: ["Trần Mẫu"])
        let (phoneLot, _) = try await Self.lot(in: pair.phone, people: ["Lê Mẫu", "Phạm Mẫu"], firstParcel: 30)

        let report = try await pair.sync()

        let macLots = await Self.landBatches(pair.mac)
        let phoneLots = await Self.landBatches(pair.phone)
        #expect(macLots.map(\.id) == [macLot.id])
        #expect(phoneLots.map(\.id) == [macLot.id])
        #expect(Self.names(macLots[0]) == ["Trần Mẫu", "Lê Mẫu", "Phạm Mẫu"])
        #expect(phoneLots[0].cases == macLots[0].cases)
        #expect(await Self.filesPresent(pair.mac, macLots[0]))
        #expect(await Self.filesPresent(pair.phone, phoneLots[0]))
        #expect(report.moved == [phoneLot.id: macLot.id])
        #expect(report.removedHere == [phoneLot.id])
        #expect(report.receivedForms == 1)
        #expect(report.sentForms == 2)
        #expect(pair.changed.ids == [macLot.id])

        // Không còn gì đổi: lần sau không ghi gì ở cả hai bên.
        let revisions = (macLots[0].revision, phoneLots[0].revision)
        let again = try await pair.sync()
        #expect(again.isEmpty)
        #expect(try await pair.mac.batch(macLot.id).revision == revisions.0)
        #expect(try await pair.phone.batch(macLot.id).revision == revisions.1)
    }

    @Test("Lô cùng tên mới tạo trên iPhone sau khi đã đồng bộ cũng gộp vào lô của Mac")
    @MainActor
    func foldsLateDuplicateLot() async throws {
        let pair = try Pair()
        let (macLot, _) = try await Self.lot(in: pair.mac, people: ["Một"])
        _ = try await pair.sync()
        let (duplicate, _) = try await Self.lot(in: pair.phone, people: ["Hai"], firstParcel: 30)
        #expect(await Self.landBatches(pair.phone).count == 2)

        let report = try await pair.sync()
        #expect(report.moved == [duplicate.id: macLot.id])
        let phoneLots = await Self.landBatches(pair.phone)
        #expect(phoneLots.map(\.id) == [macLot.id])
        #expect(Self.names(phoneLots[0]) == ["Một", "Hai"])
        #expect(Self.names(try await pair.mac.batch(macLot.id)) == ["Một", "Hai"])
        #expect(await Self.filesPresent(pair.mac, try await pair.mac.batch(macLot.id)))
        #expect(try await pair.sync().isEmpty)
    }

    @Test("Sửa một bên thì bên kia nhận; thêm đơn, xóa đơn đi cả hai chiều")
    @MainActor
    func editsAndDeletesFlowBothWays() async throws {
        let pair = try Pair()
        let (lot, ids) = try await Self.lot(in: pair.mac, name: "12.11.26", people: ["Một", "Hai", "Ba"])
        _ = try await pair.sync()
        #expect(Self.names(try await pair.phone.batch(lot.id)) == ["Một", "Hai", "Ba"])

        // Mac sửa đơn Một, iPhone xóa đơn Ba và thêm đơn Bốn.
        var edited = try #require(try await pair.mac.batch(lot.id).cases[0].form)
        edited.form.fullName = "Một Đã Sửa"
        _ = try await pair.mac.setForm(batchID: lot.id, caseID: ids[0], form: edited)
        _ = try await pair.phone.deleteCase(batchID: lot.id, caseID: ids[2])
        let (_, four) = try await pair.phone.addFormCase(batchID: lot.id, form: LandFormLot.record(name: "Bốn", number: "40"))
        _ = try await pair.phone.addPages(batchID: lot.id, caseID: four, kind: .gt, images: [LandFormLot.page(gray: 0.7)])

        let report = try await pair.sync()
        let mac = try await pair.mac.batch(lot.id)
        let phone = try await pair.phone.batch(lot.id)
        #expect(Self.names(mac) == ["Một Đã Sửa", "Hai", "Bốn"])
        #expect(phone.cases == mac.cases)
        #expect(await Self.filesPresent(pair.mac, mac))
        #expect(report.receivedForms == 1)
        #expect(report.sentForms == 1)
        // Đơn bị xóa được cất ở thùng rác đồng bộ của Mac, không mất hẳn.
        let trash = try FileManager.default.contentsOfDirectory(at: pair.mac.syncTrashRoot, includingPropertiesForKeys: nil)
        #expect(trash.count == 1)

        // Mac xóa cả lô: iPhone chưa sửa gì nên xóa theo, lô cũ vào thùng rác của iPhone.
        try await pair.mac.deleteBatch(lot.id)
        let removal = try await pair.sync()
        #expect(removal.removedHere == [lot.id])
        #expect(await Self.landBatches(pair.phone).isEmpty)
        let phoneTrash = try FileManager.default.contentsOfDirectory(at: pair.phone.syncTrashRoot, includingPropertiesForKeys: nil)
        #expect(phoneTrash.contains { $0.lastPathComponent.hasSuffix(lot.id.uuidString) })
    }

    @Test("Lần đầu với lô đã chép tay sang iPhone (cùng mã): gộp, không mất đơn nào, đơn sửa hai nơi không mốc thì theo Mac")
    @MainActor
    func firstSyncOfCopiedLot() async throws {
        let pair = try Pair()
        let (lot, ids) = try await Self.lot(in: pair.mac, name: "11.11.26", people: ["Một", "Hai", "Ba"])
        // Như bản chép bằng devicectl: cùng mã lô, cùng file, đơn chưa có mốc sửa (bản cũ).
        var copied = FormSyncContent(batch: lot)
        for index in copied.cases.indices { copied.cases[index].modifiedAt = nil }
        try await pair.phone.applySync(copied, expectedRevision: nil, sources: [pair.mac.syncPagesDir(lot.id)])
        try await pair.mac.applySync(copied, expectedRevision: try await pair.mac.batch(lot.id).revision)

        // Sau khi chép: iPhone sửa Một bằng bản cũ (không mốc) và thêm Bốn; Mac sửa Một và Hai, thêm Năm.
        var phoneLot = FormSyncContent(batch: try await pair.phone.batch(lot.id))
        phoneLot.cases[0].form?.form.fullName = "Một (iPhone)"
        try await pair.phone.applySync(phoneLot, expectedRevision: try await pair.phone.batch(lot.id).revision)
        _ = try await pair.phone.addFormCase(batchID: lot.id, form: LandFormLot.record(name: "Bốn", number: "44"))
        var macLot = FormSyncContent(batch: try await pair.mac.batch(lot.id))
        macLot.cases[0].form?.form.fullName = "Một (Mac)"
        try await pair.mac.applySync(macLot, expectedRevision: try await pair.mac.batch(lot.id).revision)
        var two = try #require(try await pair.mac.batch(lot.id).cases[1].form)
        two.form.fullName = "Hai (Mac)"
        _ = try await pair.mac.setForm(batchID: lot.id, caseID: ids[1], form: two)
        _ = try await pair.mac.addFormCase(batchID: lot.id, form: LandFormLot.record(name: "Năm", number: "55"))

        _ = try await pair.sync()
        let mac = try await pair.mac.batch(lot.id)
        #expect(Self.names(mac) == ["Một (Mac)", "Hai (Mac)", "Ba", "Bốn", "Năm"])
        #expect(try await pair.phone.batch(lot.id).cases == mac.cases)
        #expect(await Self.landBatches(pair.phone).count == 1)
    }

    @Test("Chuyển đơn giữa hai lô trên iPhone: Mac thấy đơn rời lô cũ, sang lô mới, đủ file, không trùng")
    @MainActor
    func movedFormsFollowToMac() async throws {
        let pair = try Pair()
        let (first, ids) = try await Self.lot(in: pair.mac, name: "12.11.26", people: ["Một", "Hai", "Ba"])
        let (second, _) = try await Self.lot(in: pair.mac, name: "13.11.26", people: ["Bốn"], firstParcel: 40)
        _ = try await pair.sync()

        _ = try await pair.phone.moveCases(fromBatch: first.id, caseIDs: [ids[1], ids[2]], toBatch: second.id)
        _ = try await pair.sync()
        let macFirst = try await pair.mac.batch(first.id)
        let macSecond = try await pair.mac.batch(second.id)
        #expect(Self.names(macFirst) == ["Một"])
        #expect(Set(Self.names(macSecond)) == ["Bốn", "Hai", "Ba"])
        #expect(macSecond.cases.filter { [ids[1], ids[2]].contains($0.id) }.count == 2)
        #expect(await Self.filesPresent(pair.mac, macSecond))
        #expect(try await pair.phone.batch(second.id).cases == macSecond.cases)
        #expect(try await pair.sync().isEmpty)

        // Chuyển ngược trên Mac thì iPhone theo.
        _ = try await pair.mac.moveCases(fromBatch: second.id, caseIDs: [ids[2]], toBatch: first.id)
        _ = try await pair.sync()
        #expect(Self.names(try await pair.phone.batch(first.id)) == ["Một", "Ba"])
        #expect(await Self.filesPresent(pair.phone, try await pair.phone.batch(first.id)))
    }

    @Test("Mac xóa lô mà iPhone vừa sửa: giữ lô của iPhone và tạo lại trên Mac")
    @MainActor
    func editedLotSurvivesRemoteDelete() async throws {
        let pair = try Pair()
        let (lot, ids) = try await Self.lot(in: pair.mac, name: "10.11.26", people: ["Một"])
        _ = try await pair.sync()
        try await pair.mac.deleteBatch(lot.id)
        var edited = try #require(try await pair.phone.batch(lot.id).cases[0].form)
        edited.hamlet = "An Mẫu"
        _ = try await pair.phone.setForm(batchID: lot.id, caseID: ids[0], form: edited)

        _ = try await pair.sync()
        let mac = try await pair.mac.batch(lot.id)
        #expect(mac.cases.first?.form?.hamlet == "An Mẫu")
        #expect(await Self.filesPresent(pair.mac, mac))
    }

    @Test("Hai máy cùng sửa một đơn: giữ bản sửa sau")
    @MainActor
    func concurrentEditKeepsNewer() async throws {
        let pair = try Pair()
        let (lot, ids) = try await Self.lot(in: pair.mac, people: ["Gốc"])
        _ = try await pair.sync()

        var onPhone = try #require(try await pair.phone.batch(lot.id).cases[0].form)
        onPhone.form.fullName = "Sửa Trên iPhone"
        _ = try await pair.phone.setForm(batchID: lot.id, caseID: ids[0], form: onPhone)
        try await Task.sleep(for: .milliseconds(1100))
        var onMac = try #require(try await pair.mac.batch(lot.id).cases[0].form)
        onMac.form.phone = "0911111111"
        onMac.form.fullName = "Sửa Trên Mac"
        _ = try await pair.mac.setForm(batchID: lot.id, caseID: ids[0], form: onMac)

        _ = try await pair.sync()
        #expect(Self.names(try await pair.phone.batch(lot.id)) == ["Sửa Trên Mac"])
        #expect(Self.names(try await pair.mac.batch(lot.id)) == ["Sửa Trên Mac"])

        try await Task.sleep(for: .milliseconds(1100))
        onMac.form.fullName = "Mac Lần Hai"
        _ = try await pair.mac.setForm(batchID: lot.id, caseID: ids[0], form: onMac)
        try await Task.sleep(for: .milliseconds(1100))
        var later = try #require(try await pair.phone.batch(lot.id).cases[0].form)
        later.form.fullName = "iPhone Sau Cùng"
        _ = try await pair.phone.setForm(batchID: lot.id, caseID: ids[0], form: later)
        _ = try await pair.sync()
        #expect(Self.names(try await pair.mac.batch(lot.id)) == ["iPhone Sau Cùng"])
    }

    /// Lô quét với một hồ sơ GT (chờ GCN) và một hồ sơ có bìa GCN.
    static func scanLot(in store: BatchStore, name: String = "13.11.26", date: Date = Date(), gray: CGFloat = 0.6)
        async throws -> Batch {
        let lot = try await store.createBatch(name: name, date: date)
        _ = try await store.addPages(batchID: lot.id, caseID: nil, kind: .gt, images: [LandFormLot.page(gray: gray)])
        _ = try await store.addPages(batchID: lot.id, caseID: nil, kind: .gcn,
                                     images: [LandFormLot.page(width: 600, height: 800, gray: gray, original: true)])
        return try await store.batch(lot.id)
    }

    @Test("Lô quét 7 ngày gần nhất đồng bộ, gộp theo tên cùng loại; lô quét cũ hơn ở yên")
    @MainActor
    func scanLotsInWindowSync() async throws {
        let pair = try Pair()
        let macScan = try await Self.scanLot(in: pair.mac, gray: 0.5)
        let old = try await Self.scanLot(in: pair.mac, name: "01.11.26", date: Date().addingTimeInterval(-10 * 86400))
        let (macForms, _) = try await Self.lot(in: pair.mac, people: ["Đơn Mac"])
        let phoneScan = try await Self.scanLot(in: pair.phone, gray: 0.7)
        let (phoneForms, _) = try await Self.lot(in: pair.phone, people: ["Đơn iPhone"], firstParcel: 30)

        let report = try await pair.sync()
        #expect(report.moved == [phoneScan.id: macScan.id, phoneForms.id: macForms.id])
        let phoneLots = await pair.phone.loadAll().batches
        #expect(Set(phoneLots.map(\.id)) == [macScan.id, macForms.id])
        let scan = try await pair.mac.batch(macScan.id)
        #expect(scan.kind == nil)
        #expect(scan.cases.count == 4)
        #expect(try await pair.phone.batch(macScan.id).cases == scan.cases)
        #expect(await Self.filesPresent(pair.mac, scan))
        #expect(await Self.filesPresent(pair.phone, try await pair.phone.batch(macScan.id), originals: false))
        #expect(Self.names(try await pair.mac.batch(macForms.id)) == ["Đơn Mac", "Đơn iPhone"])
        // Lô quét 10 ngày trước không sang iPhone, Mac vẫn giữ.
        #expect(try await pair.mac.batch(old.id).cases.count == 2)
        #expect(try await pair.sync().isEmpty)
    }

    @Test("Hồ sơ quét sửa ở một máy thì sang máy kia; cùng sửa ở hai máy thì giữ bản Mac")
    @MainActor
    func scanCaseEdits() async throws {
        let pair = try Pair()
        let scan = try await Self.scanLot(in: pair.mac)
        _ = try await pair.sync()
        let cover = try #require(scan.cases.first { !$0.gcnPages.isEmpty })
        _ = try await pair.phone.setSerial(batchID: scan.id, caseID: cover.id, serial: Serial("AB 111111"), status: .confirmed)
        _ = try await pair.sync()
        #expect(try await pair.mac.batch(scan.id).cases.first { $0.id == cover.id }?.serial == Serial("AB 111111"))

        _ = try await pair.phone.setSerial(batchID: scan.id, caseID: cover.id, serial: Serial("AB 222222"), status: .confirmed)
        _ = try await pair.mac.setSerial(batchID: scan.id, caseID: cover.id, serial: Serial("AB 333333"), status: .confirmed)
        _ = try await pair.sync()
        #expect(try await pair.phone.batch(scan.id).cases.first { $0.id == cover.id }?.serial == Serial("AB 333333"))
        #expect(try await pair.mac.batch(scan.id).cases.first { $0.id == cover.id }?.serial == Serial("AB 333333"))
    }

    @Test("Lô quét ra khỏi cửa sổ: thôi theo dõi, xóa ở iPhone không xóa trên Mac")
    @MainActor
    func scanLotLeavingWindowIsLeftAlone() async throws {
        let pair = try Pair()
        let scan = try await Self.scanLot(in: pair.mac)
        let other = try await Self.scanLot(in: pair.mac, name: "13.11.26-2", gray: 0.4)
        _ = try await pair.sync()
        #expect(try await pair.phone.batch(scan.id).cases.count == 2)
        #expect(try await pair.phone.batch(other.id).cases.count == 2)

        // Trong cửa sổ, xóa ở một máy thì máy kia xóa theo; ra ngoài cửa sổ thì không, cả hai chiều.
        let later = Date().addingTimeInterval(8 * 86400)
        try await pair.phone.deleteBatch(scan.id)
        try await pair.mac.deleteBatch(other.id)
        let report = try await pair.sync(now: later)
        #expect(report.isEmpty)
        #expect(try await pair.mac.batch(scan.id).cases.count == 2)
        #expect(try await pair.phone.batch(other.id).cases.count == 2)
        // Mac sửa lô cũ đó cũng không kéo nó về iPhone nữa.
        _ = try await pair.mac.addPages(batchID: scan.id, caseID: nil, kind: .gt, images: [LandFormLot.page(gray: 0.3)])
        #expect(try await pair.sync(now: later).isEmpty)
        #expect(await pair.phone.loadAll().batches.map(\.id) == [other.id])
    }

    @Test("Sai mã ghép, Mac khác, dữ liệu bản khác đều bị từ chối")
    @MainActor
    func refusals() async throws {
        let pair = try Pair()
        let wrong = FormSyncDirectTransport(token: "khongdungma1") { [hub = pair.hub] in await hub.handle($0) }
        await #expect(throws: FormSyncError.forbidden) { try await pair.client.sync(peer: pair.hub.device, transport: wrong) }
        await #expect(throws: FormSyncError.otherMac("Mac Mẫu")) {
            try await pair.client.sync(peer: UUID(), transport: pair.transport)
        }

        // Dấu băm không khớp nội dung: Mac hiểu thiếu dữ liệu → từ chối ghi.
        let (lot, _) = try await Self.lot(in: pair.phone, people: ["Một"])
        let content = FormSyncContent(batch: try await pair.phone.batch(lot.id))
        var body = try JSONSerialization.jsonObject(with: FormSync.encoder.encode(FormSyncApplyRequest(content: content, expectedRevision: nil))) as! [String: Any]
        body["digests"] = [["id": content.cases[0].id.uuidString, "hash": "khac"]]
        let reply = await pair.hub.handle(HTTPRequest(method: "POST", path: "/sync/apply",
                                                      headers: [FormSync.tokenHeader: "macsynctoken1"],
                                                      body: try JSONSerialization.data(withJSONObject: body)))
        #expect(reply.status == 422)
        #expect(await Self.landBatches(pair.mac).isEmpty)
    }

    @Test("Mac gửi kết nối Google cho iPhone đã ghép; Mac chưa kết nối thì không có; sai mã ghép thì từ chối")
    @MainActor
    func googleClient() async throws {
        let store = try BatchStore(root: LandFormLot.tempDir().appendingPathComponent("Batches"))
        var mac: FormSyncGoogleClient? = FormSyncGoogleClient(clientID: " 123-abc.apps.googleusercontent.com ",
                                                              clientSecret: "GOCSPX-mau")
        let hub = FormSyncHub.detached(store: store, device: UUID(), name: "Mac Mẫu", token: "macsynctoken1",
                                       backend: .init(googleClient: { mac }))
        let paired = FormSyncDirectTransport(token: "macsynctoken1") { await hub.handle($0) }
        let got = try await FormSyncClient.googleClient(transport: paired)
        #expect(got == FormSyncGoogleClient(clientID: "123-abc.apps.googleusercontent.com", clientSecret: "GOCSPX-mau"))

        // Client iOS không có secret: secret rỗng đi qua thành nil.
        mac = FormSyncGoogleClient(clientID: "123-abc.apps.googleusercontent.com", clientSecret: " ")
        #expect(try await FormSyncClient.googleClient(transport: paired)?.clientSecret == nil)

        mac = nil
        #expect(try await FormSyncClient.googleClient(transport: paired) == nil)

        // Mac gửi Client ID sai dạng: iPhone bỏ qua, không lưu thứ không đăng nhập được.
        mac = FormSyncGoogleClient(clientID: "khong-phai-client-id", clientSecret: nil)
        #expect(try await FormSyncClient.googleClient(transport: paired) == nil)
        #expect(FormSyncGoogleClient(validID: "khong-phai-client-id", clientSecret: nil) == nil)

        let wrong = FormSyncDirectTransport(token: "khongdungma1") { await hub.handle($0) }
        await #expect(throws: FormSyncError.forbidden) { try await FormSyncClient.googleClient(transport: wrong) }
    }

    @Test("Cập nhật phần mềm: iPhone hỏi bản mới trên Mac, nhờ Mac cài đúng bản đã thấy cho đúng máy")
    @MainActor
    func appUpdate() async throws {
        let store = try BatchStore(root: LandFormLot.tempDir().appendingPathComponent("Batches"))
        var published: FormSyncAppUpdate? = nil
        var asked: [FormSyncInstallRequest] = []
        var refuse: String? = nil
        let hub = FormSyncHub.detached(store: store, device: UUID(), name: "Mac Mẫu", token: "macsynctoken1",
                                       backend: .init(appUpdate: { published },
                                                      installUpdate: { asked.append($0); return refuse }))
        let paired = FormSyncDirectTransport(token: "macsynctoken1") { await hub.handle($0) }
        let udid = "00008130-0006751E0168001C"

        // Mac chưa có bản iPhone nào.
        #expect(try await FormSyncClient.appUpdate(transport: paired) == nil)
        await #expect(throws: FormSyncError.server("Mac chưa có bản iPhone nào để cập nhật.")) {
            try await FormSyncClient.requestInstall(.init(device: udid, version: "27.2", build: 1570), transport: paired)
        }

        published = FormSyncAppUpdate(version: "27.2", build: 1570, notes: " Chủ đề Tết \n")
        let got = try #require(try await FormSyncClient.appUpdate(transport: paired))
        #expect(got == FormSyncAppUpdate(version: "27.2", build: 1570, notes: "Chủ đề Tết"))
        #expect(got.isNewer(than: "1.0.109", build: 1567))
        #expect(got.isNewer(than: "27.2", build: 1569))
        #expect(!got.isNewer(than: "27.2", build: 1570))
        #expect(!got.isNewer(than: "27.10", build: 1))

        try await FormSyncClient.requestInstall(.init(device: udid, version: "27.2", build: 1570), transport: paired)
        #expect(asked == [FormSyncInstallRequest(device: udid, version: "27.2", build: 1570)])

        // iPhone thấy bản cũ hơn bản Mac đang giữ: không cài thứ người dùng chưa xem.
        await #expect(throws: FormSyncError.server("Mac vừa có bản khác. Mở lại Cập nhật phần mềm để xem bản mới.")) {
            try await FormSyncClient.requestInstall(.init(device: udid, version: "27.2", build: 1569), transport: paired)
        }
        await #expect(throws: (any Error).self) {
            try await FormSyncClient.requestInstall(.init(device: udid, version: "27.1", build: 1570), transport: paired)
        }
        // Mã máy lạ (có thể chen lệnh) bị từ chối trước khi tới Mac.
        await #expect(throws: (any Error).self) {
            try await FormSyncClient.requestInstall(.init(device: "abc; rm -rf ~", version: "27.2", build: 1570), transport: paired)
        }
        #expect(asked.count == 1)
        #expect(FormSyncInstallRequest.isDeviceID("00008030-001534A81104802E"))
        #expect(FormSyncInstallRequest.isDeviceID(String(repeating: "a1", count: 20)))
        #expect(!FormSyncInstallRequest.isDeviceID("iPhone"))

        // Mac không cài được (chưa bật cài iPhone, đang cài máy khác…): câu báo của Mac tới iPhone.
        refuse = "Mac đang cài cho máy khác. Thử lại sau ít phút."
        await #expect(throws: FormSyncError.server("Mac đang cài cho máy khác. Thử lại sau ít phút.")) {
            try await FormSyncClient.requestInstall(.init(device: udid, version: "27.2", build: 1570), transport: paired)
        }

        // Mac bản cũ chưa có đường này.
        let old = FormSyncDirectTransport(token: "macsynctoken1") { _ in .text("Không có yêu cầu này.", status: 404) }
        #expect(try await FormSyncClient.appUpdate(transport: old) == nil)
        await #expect(throws: (any Error).self) {
            try await FormSyncClient.requestInstall(.init(device: udid, version: "27.2", build: 1570), transport: old)
        }
    }

    @Test("Mac đổi lô giữa lúc iPhone gộp: Mac từ chối, lần sau gộp lại đúng")
    @MainActor
    func staleApplyIsRejected() async throws {
        let pair = try Pair()
        let (lot, ids) = try await Self.lot(in: pair.mac, people: ["Một"])
        _ = try await pair.sync()
        let seen = try await pair.mac.batch(lot.id)
        var edited = try #require(seen.cases[0].form)
        edited.form.fullName = "Mac Vừa Gõ"
        _ = try await pair.mac.setForm(batchID: lot.id, caseID: ids[0], form: edited)

        var content = FormSyncContent(batch: seen)
        content.name = "Tên Khác"
        let reply = await pair.hub.handle(HTTPRequest(
            method: "POST", path: "/sync/apply", headers: [FormSync.tokenHeader: "macsynctoken1"],
            body: try FormSync.encoder.encode(FormSyncApplyRequest(content: content, expectedRevision: seen.revision))))
        #expect(reply.status == 409)
        #expect(Self.names(try await pair.mac.batch(lot.id)) == ["Mac Vừa Gõ"])
        _ = try await pair.sync()
        #expect(Self.names(try await pair.phone.batch(lot.id)) == ["Mac Vừa Gõ"])
    }

    // MARK: HTTP thật

    @Test("Qua HTTP loopback: tìm Mac theo địa chỉ đã ghép rồi đồng bộ")
    @MainActor
    func overLoopbackHTTP() async throws {
        let mac = try BatchStore(root: LandFormLot.tempDir().appendingPathComponent("Batches"))
        let phone = try BatchStore(root: LandFormLot.tempDir().appendingPathComponent("Batches"))
        let hub = try await FormSyncHub.start(store: mac, device: UUID(), name: "Mac Mẫu", token: nil, port: 0,
                                              host: "127.0.0.1", advertise: false)
        defer { hub.stop() }
        let (lot, _) = try await Self.lot(in: mac, people: ["Một", "Hai"])

        let peer = try #require(FormSyncPeer(pairURL: hub.peer(hosts: ["10.255.255.1", "127.0.0.1"]).pairURL))
        #expect(peer.device == hub.device)
        #expect(peer.token == hub.token)
        let transport = try await FormSyncConnector.connect(to: peer, deviceName: "iPhone Mẫu", probeTimeout: 1)
        #expect(transport.host == "127.0.0.1")
        let client = FormSyncClient(store: phone, ledgerDirectory: try LandFormLot.tempDir())
        let report = try await client.sync(peer: peer.device, transport: transport)
        #expect(report.receivedForms == 2)
        let copy = try await phone.batch(lot.id)
        #expect(copy.cases == (try await mac.batch(lot.id)).cases)
        #expect(await Self.filesPresent(phone, copy))
        #expect(hub.lastVisitor?.name == "iPhone Mẫu")
    }

    // MARK: Kho

    @Test("Kho đặt mốc sửa cho đúng đơn vừa đổi, giữ mốc của bản nhận qua đồng bộ")
    func stampsModifiedCases() async throws {
        let store = try BatchStore(root: LandFormLot.tempDir().appendingPathComponent("Batches"))
        let (lot, ids) = try await Self.lot(in: store, people: ["Một", "Hai"])
        let before = try await store.batch(lot.id).cases.map(\.modifiedAt)
        #expect(before.allSatisfy { $0 != nil })
        try await Task.sleep(for: .milliseconds(1100))
        var edited = try #require(lot.cases[1].form)
        edited.form.fullName = "Hai Đã Sửa"
        _ = try await store.setForm(batchID: lot.id, caseID: ids[1], form: edited)
        let after = try await store.batch(lot.id).cases.map(\.modifiedAt)
        #expect(after[0] == before[0])
        #expect(after[1]! > before[1]!)

        // Bản nhận qua đồng bộ giữ mốc của máy đã sửa.
        var content = FormSyncContent(batch: try await store.batch(lot.id))
        let old = Date(timeIntervalSince1970: 1_700_000_000)
        content.cases[0].modifiedAt = old
        content.cases[0].form?.form.phone = "0922222222"
        let written = try await store.applySync(content, expectedRevision: try await store.batch(lot.id).revision)
        #expect(written.cases[0].modifiedAt == old)

        // Lô quét không mang mốc sửa: file lô quét ghi ra giống hệt bản trước.
        let scan = try await store.createBatch(name: "Quét")
        let (scanned, _) = try await store.addPages(batchID: scan.id, caseID: nil, kind: .gt, images: [LandFormLot.page()])
        #expect(scanned.cases.allSatisfy { $0.modifiedAt == nil })
    }

    @Test("Ghi bản gộp: thiếu file thì không đụng gì, lô đổi thì từ chối")
    func applyGuards() async throws {
        let store = try BatchStore(root: LandFormLot.tempDir().appendingPathComponent("Batches"))
        let (lot, _) = try await Self.lot(in: store, people: ["Một"])
        var content = FormSyncContent(batch: lot)
        content.cases[0].gtPages[0].file = "\(UUID().uuidString).jpg"
        await #expect(throws: FormSyncError.missingFile(content.cases[0].gtPages[0].file)) {
            try await store.applySync(content, expectedRevision: lot.revision)
        }
        #expect(try await store.batch(lot.id) == lot)
        await #expect(throws: FormSyncError.changedDuringSync) {
            try await store.applySync(FormSyncContent(batch: lot), expectedRevision: lot.revision - 1)
        }
        await #expect(throws: FormSyncError.changedDuringSync) {
            try await store.applySync(FormSyncContent(batch: lot), expectedRevision: nil)
        }
        var escaping = FormSyncContent(batch: lot)
        escaping.cases[0].gtPages[0].file = "../manifest.json"
        await #expect(throws: SmartDocError.damagedManifest) {
            try await store.applySync(escaping, expectedRevision: lot.revision)
        }
        #expect(await store.receiveSyncFileFails(name: "../x.jpg", batchID: lot.id))
    }

    @Test("Thùng rác đồng bộ: giữ 30 ngày rồi dọn")
    func purgesOldTrash() async throws {
        let store = try BatchStore(root: LandFormLot.tempDir().appendingPathComponent("Batches"))
        let (lot, _) = try await Self.lot(in: store, people: ["Một"])
        try await store.deleteSyncedBatch(lot.id, expectedRevision: lot.revision)
        #expect(await store.loadAll().batches.isEmpty)
        let fm = FileManager.default
        #expect(try fm.contentsOfDirectory(atPath: store.syncTrashRoot.path).count == 1)
        await store.purgeSyncLeftovers(now: Date().addingTimeInterval(29 * 24 * 3600))
        #expect(try fm.contentsOfDirectory(atPath: store.syncTrashRoot.path).count == 1)
        await store.purgeSyncLeftovers(now: Date().addingTimeInterval(31 * 24 * 3600))
        #expect(try fm.contentsOfDirectory(atPath: store.syncTrashRoot.path).isEmpty)
    }

    // MARK: Luật gộp

    static func batch(_ id: UUID = UUID(), name: String = "Lô", _ cases: [CaseRecord]) -> Batch {
        var batch = Batch(id: id, name: name, createdAt: Date(timeIntervalSince1970: 1_800_000_000), kind: .landForm)
        batch.cases = cases
        return batch
    }

    static func form(_ name: String, id: UUID = UUID(), at seconds: Double? = nil) -> CaseRecord {
        var record = CaseRecord(id: id, createdAt: Date(timeIntervalSince1970: 1_800_000_000))
        var form = LandFormRecord()
        form.form.fullName = name
        record.form = form
        record.modifiedAt = seconds.map { Date(timeIntervalSince1970: 1_800_000_000 + $0) }
        return record
    }

    static func hashes(_ batch: Batch?) -> [UUID: String] { batch.map { FormSyncBatchSummary(batch: $0).hashes } ?? [:] }

    static func entry(_ local: Batch, _ remote: Batch) -> FormSyncBase.Entry {
        .init(name: remote.name, kind: remote.kind, createdAt: remote.createdAt, local: hashes(local), remote: hashes(remote))
    }

    static func outcome(_ local: Batch?, _ remote: Batch?, base: FormSyncBase.Entry?) -> FormSyncMerge.Outcome {
        FormSyncMerge.outcome(local: local, localHashes: hashes(local), remote: remote, remoteHashes: hashes(remote), base: base)
    }

    @Test("Gộp: đơn mới chen đúng chỗ, giữ thứ tự của Mac")
    func mergeOrder() {
        let a = Self.form("A"), b = Self.form("B"), c = Self.form("C"), x = Self.form("X"), y = Self.form("Y")
        let id = UUID()
        let base = Self.entry(Self.batch(id, [a, b, c]), Self.batch(id, [a, b, c]))
        guard case .write(let merged, true, true) = Self.outcome(Self.batch(id, [a, x, b, c]), Self.batch(id, [a, b, c, y]),
                                                                 base: base) else {
            Issue.record("phải ghi cả hai bên")
            return
        }
        #expect(merged.cases.map(\.id) == [a.id, x.id, b.id, c.id, y.id])
    }

    @Test("Gộp: xóa một bên, bên kia chưa sửa thì xóa theo; đã sửa thì giữ")
    func mergeDeletes() {
        let a = Self.form("A"), b = Self.form("B")
        let id = UUID()
        let synced = Self.batch(id, [a, b])
        let base = Self.entry(synced, synced)
        // Mac xóa B, iPhone không đụng.
        guard case .write(let merged, true, false) = Self.outcome(synced, Self.batch(id, [a]), base: base) else {
            Issue.record("phải ghi bên iPhone")
            return
        }
        #expect(merged.cases.map(\.id) == [a.id])
        // Mac xóa B, iPhone đã sửa B: giữ B.
        var b2 = b
        b2.form?.hamlet = "An Mẫu"
        guard case .write(let kept, false, true) = Self.outcome(Self.batch(id, [a, b2]), Self.batch(id, [a]), base: base) else {
            Issue.record("phải gửi lại cho Mac")
            return
        }
        #expect(kept.cases.map(\.id) == [a.id, b.id])
        // Cả lô: Mac xóa, iPhone không đổi → xóa ở iPhone; iPhone đổi → tạo lại trên Mac.
        #expect(Self.outcome(synced, nil, base: base) == .deleteLocal)
        #expect(Self.outcome(nil, synced, base: base) == .deleteRemote)
        guard case .write(_, false, true) = Self.outcome(Self.batch(id, [a, b2]), nil, base: base) else {
            Issue.record("phải tạo lại trên Mac")
            return
        }
        // Chưa đồng bộ lần nào thì không bao giờ xóa.
        guard case .write(_, true, false) = Self.outcome(nil, synced, base: nil) else {
            Issue.record("phải chép về iPhone")
            return
        }
    }

    @Test("Gộp: cùng sửa một đơn thì giữ bản sửa sau; không đổi gì thì giữ nguyên")
    func mergeConflicts() {
        let id = UUID(), caseID = UUID()
        let original = Self.form("Gốc", id: caseID, at: 0)
        let synced = Self.batch(id, [original])
        let base = Self.entry(synced, synced)
        let phone = Self.batch(id, [Self.form("iPhone", id: caseID, at: 20)])
        let mac = Self.batch(id, [Self.form("Mac", id: caseID, at: 10)])
        guard case .write(let merged, false, true) = Self.outcome(phone, mac, base: base) else {
            Issue.record("bản iPhone mới hơn phải gửi lên Mac")
            return
        }
        #expect(merged.cases.first?.form?.form.fullName == "iPhone")
        #expect(Self.outcome(synced, synced, base: base) == .keep)
        // Đổi tên lô ở iPhone, Mac giữ tên cũ: lấy tên mới.
        var renamed = synced
        renamed.name = "Lô Mới"
        guard case .write(let named, false, true) = Self.outcome(renamed, synced, base: base) else {
            Issue.record("tên mới phải gửi lên Mac")
            return
        }
        #expect(named.name == "Lô Mới")
    }

    @Test("Đường dẫn ghép trong mã QR đọc lại đúng")
    func pairURLRoundTrip() throws {
        let peer = FormSyncPeer(device: UUID(), name: "Mac của Mẫu ✦", hosts: ["192.168.1.5", "10.0.0.2"], port: 8790,
                                token: "abcDEF123456")
        let url = peer.pairURL
        #expect(url.scheme == "smartdoc-sync")
        #expect(FormSyncPeer(pairURL: url) == peer)
        #expect(FormSyncPeer(pairURL: URL(string: "smartdoc-sync://pair?d=x&p=1&t=abcDEF123456")!) == nil)
        #expect(FormSyncPeer(pairURL: URL(string: "https://example.com/pair")!) == nil)
    }
}

extension BatchStore {
    /// Tên file có đường dẫn bị từ chối.
    func receiveSyncFileFails(name: String, batchID: UUID) -> Bool {
        (try? receiveSyncFile(batchID: batchID, name: name, data: Data([1]))) == nil
    }
}
