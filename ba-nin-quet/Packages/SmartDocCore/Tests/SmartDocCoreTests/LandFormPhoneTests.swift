import CryptoKit
import Foundation
import JavaScriptCore
import Testing
@testable import SmartDocCore

private func formCase(_ form: LandFormRecord, gcn: Int = 0, gt: Int = 0) -> CaseRecord {
    var record = CaseRecord()
    record.form = form
    record.serialStatus = .confirmed
    record.gcnPages = (0..<gcn).map { PageRecord(file: "d\($0).jpg", width: 1200, height: 1700) }
    record.gtPages = (0..<gt).map { PageRecord(file: "t\($0).jpg", width: 1000, height: 630) }
    return record
}

private func sha(_ text: String) -> String {
    SHA256.hash(data: Data(text.utf8)).map { String(format: "%02x", $0) }.joined()
}

/// Điện thoại với hồ sơ đơn: tên là mã của đơn, ô GCN mang nhãn "Đơn". Trang và lời nhắc của khu quét giữ nguyên từng chữ.
@Suite struct LandFormPhoneTests {
    private let token = "k7m2p9q4"

    // MARK: Hồ sơ trong danh sách bổ sung

    @Test func aFormCaseIsListedByItsCodeAndWhatItStillNeeds() {
        var signed = LandFormLot.record()
        signed.signature = "ky.png"
        var named = LandFormRecord()
        named.form.fullName = "Nguyễn Văn Mẫu"

        // Chưa ký, chưa có trang quét: cần chụp tờ đơn đã ký.
        var info = PhoneCaseInfo.make(formCase(LandFormLot.record()))
        #expect(info.name == "CHUACOGIAY_09876_7_10" && info.need == "thiếu Đơn · thiếu GT")
        // Đã ký trên điện thoại: tờ đơn app dựng là đủ, chỉ còn thiếu thẻ.
        info = PhoneCaseInfo.make(formCase(signed))
        #expect(info.need == "thiếu GT" && info.gcn == 0)
        // Một trang đơn đã ký là đủ: không có luật "hai trang" của GCN.
        #expect(PhoneCaseInfo.make(formCase(LandFormLot.record(), gcn: 1, gt: 2)).need == nil)
        #expect(PhoneCaseInfo.make(formCase(LandFormLot.record(), gcn: 1, gt: 1)).need == "GT lẻ mặt")
        #expect(PhoneCaseInfo.make(formCase(signed, gt: 2)).need == nil)
        // Chưa đủ mã thì hiện họ tên; chưa gõ gì cũng có tên để bấm.
        #expect(PhoneCaseInfo.make(formCase(named)).name == "Đơn · Nguyễn Văn Mẫu")
        #expect(PhoneCaseInfo.make(formCase(LandFormRecord())).name == "Đơn chưa có tên")

        // Hồ sơ còn thiếu vẫn đứng trước, mới nhất trước.
        let list = PhoneCaseInfo.list([formCase(LandFormLot.record(number: "1"), gcn: 1, gt: 2), formCase(LandFormLot.record(number: "2")),
                                       formCase(signed, gt: 2), formCase(LandFormLot.record(number: "3"), gt: 2)])
        #expect(list.map(\.name) == ["CHUACOGIAY_09876_7_3", "CHUACOGIAY_09876_7_2", "CHUACOGIAY_09876_7_10", "CHUACOGIAY_09876_7_1"])
        #expect(list.map(\.need) == ["thiếu Đơn", "thiếu Đơn · thiếu GT", nil, nil])
    }

    @Test func scanCasesAreListedExactlyAsBefore() {
        var pending = CaseRecord()
        pending.gcnPages = [PageRecord(file: "a.jpg", width: 10, height: 10)]
        #expect(PhoneCaseInfo.make(pending) == PhoneCaseInfo(id: pending.id, name: nil, gcn: 1, gt: 0, need: "GCN mới 1 trang · thiếu GT"))
        var named = pending
        named.serial = Serial("AB 123456")
        named.serialStatus = .auto
        #expect(PhoneCaseInfo.make(named).name == "AB 123456")
        for gcn in 0...3 {
            for gt in 0...4 {
                #expect(PhoneCaseInfo.need(gcn: gcn, gt: gt) == PhoneCaseInfo.need(gcn: gcn, gt: gt, wanted: 2, title: "GCN"))
            }
        }
        #expect(PhoneCaseInfo.need(gcn: 0, gt: 0) == "thiếu GCN · thiếu GT")
        #expect(PhoneCaseInfo.need(gcn: 1, gt: 3) == "GCN mới 1 trang · GT lẻ mặt")
        #expect(PhoneCaseInfo.need(gcn: 2, gt: 2) == nil)
    }

    @MainActor @Test func theHubNamesAFormCaseByItsTitle() {
        #expect(PhoneLinkHub.name(of: formCase(LandFormLot.record())) == "CHUACOGIAY_09876_7_10")
        #expect(PhoneLinkHub.name(of: formCase(LandFormRecord())) == "Đơn chưa có tên")
        // Hồ sơ quét: chỉ báo tên khi đã dùng được để xuất.
        var scan = CaseRecord()
        #expect(PhoneLinkHub.name(of: scan) == nil && PhoneLinkHub.name(of: nil) == nil)
        scan.serial = Serial("AB 123456")
        scan.serialStatus = .suggested
        #expect(PhoneLinkHub.name(of: scan) == nil)
        scan.serialStatus = .confirmed
        #expect(PhoneLinkHub.name(of: scan) == "AB 123456")
    }

    // MARK: Trang web

    /// Trang của khu quét không đổi một byte nào so với bản 1.0.71 (băm chốt từ trang trước khi có nhãn), ngoài tên app:
    /// chốt lại 13/11/2026 khi đổi SmartDoc → Bá Nin Quét (thay ngược tên thì ra đúng 18028 byte và hai băm cũ
    /// 72f7263c… / 2e75d8e9…).
    @Test func theScanPageIsByteForByteTheOldPage() {
        let page = PhoneLinkPage.html(token: token)
        #expect(page.utf8.count == 18058)
        #expect(sha(page) == "9d2377e9a68dd7c071165014fd4292a9946af26d0c421979b73e6e210a39afd2")
        #expect(PhoneLinkPage.html(token: token, gcnTitle: "GCN") == page)
        let idle = PhoneLinkPage.html(token: nil)
        #expect(sha(idle) == "99e977384d100cb4b19e20ba9ca3496ccd50f567ed05540c6b6f3e3fa008a3e5")
        #expect(PhoneLinkPage.html(token: nil, gcnTitle: "Đơn") == idle)
    }

    @Test func theFormPageSaysDonButStillSendsGCN() {
        let scan = PhoneLinkPage.html(token: token)
        let page = PhoneLinkPage.html(token: token, gcnTitle: PhoneLinkBoard.formTitle)
        for needle in ["data-k=\"GCN\">Chụp Đơn<small>Tờ đơn đã ký</small>", "data-k=\"GCN\">Thêm Đơn từ Ảnh</button>",
                       "c.textContent=\"Đơn \"+(s.gcn||0)+\" · GT \"", "s.textContent=\"Đơn \"+(c.gcn||0)+\" · GT \"",
                       "\" của \"+(kindOf(p)===\"GT\"?\"GT\":\"Đơn\");}"] {
            #expect(page.contains(needle), "thiếu \(needle)")
        }
        for gone in ["Chụp GCN", "Thêm GCN từ Ảnh", "Giấy chứng nhận", "\"GCN \"+"] {
            #expect(!page.contains(gone), "còn \(gone)")
        }
        // Loại giấy gửi về Mac và mã các ô chọn ảnh không đổi: Mac vẫn nhận "GCN"/"GT".
        for wire in ["id=\"bGCN\" data-k=\"GCN\"", "id=\"pGCN\" data-k=\"GCN\"", "id=\"cGCN\"", "id=\"fGCN\"",
                     "function kindOf(p){return p&&p.kind===\"GT\"?\"GT\":\"GCN\";}", "$(\"c\"+kindOf(p)).click()",
                     "Chụp GT<small>Giấy tờ tùy thân</small>", "Thêm GT từ Ảnh"] {
            #expect(page.contains(wire) && scan.contains(wire), "thiếu \(wire)")
        }
        #expect(page.components(separatedBy: token).count == 2)
        #expect(!page.contains("http://") && !page.contains("https://") && !page.contains("innerHTML"))
        #expect(page.utf8.count < 24_000)
    }

    /// Kịch bản của trang vẫn là JavaScript hợp lệ với mọi nhãn, và gọi tên trang theo nhãn đó.
    @Test func thePageScriptParsesAndNamesPagesByTheLabel() throws {
        for (title, expected) in [("GCN", "trang 2 của GCN"), ("Đơn", "trang 2 của Đơn"), ("a\"</script><b>&'\\\n", "trang 2 của a\"</script><b>&'\\\n")] {
            let page = PhoneLinkPage.html(token: token, gcnTitle: title)
            let start = try #require(page.range(of: "<script>")), end = try #require(page.range(of: "</script>"))
            let body = String(page[start.upperBound..<end.lowerBound])
            let context = try #require(JSContext())
            context.setObject(body, forKeyedSubscript: "source" as NSString)
            context.evaluateScript("new Function(source)")
            #expect(context.exception == nil, "\(title): \(context.exception?.toString() ?? "")")
            // Hai hàm đặt tên trang, lấy nguyên từ trang.
            let functions = body.split(separator: "\n").map { $0.trimmingCharacters(in: .whitespaces) }
                .filter { $0.hasPrefix("function kindOf(p)") || $0.hasPrefix("function nameOf(p)") }
            #expect(functions.count == 2)
            context.evaluateScript(functions.joined(separator: "\n"))
            #expect(context.evaluateScript("nameOf({number:2,kind:'GCN'})")?.toString() == expected)
            #expect(context.evaluateScript("nameOf({number:1,kind:'GT'})")?.toString() == "trang 1 của GT")
            #expect(context.evaluateScript("kindOf({kind:'GCN'})")?.toString() == "GCN")
        }
    }

    @Test func aHostileLabelCannotBreakOutOfThePage() {
        let page = PhoneLinkPage.html(token: token, gcnTitle: "a\"</script><b>&'")
        #expect(page.components(separatedBy: "</script>").count == 2)
        #expect(!page.contains("<b>"))
        #expect(page.contains("Chụp a&quot;&lt;/script&gt;&lt;b&gt;&amp;'<small>"))
        #expect(PhoneLinkPage.htmlText("Đơn") == "Đơn")
    }

    // MARK: Lời nhắc

    @Test func scanMessagesAreWordForWordTheOldOnes() {
        var board = PhoneLinkBoard()
        #expect(board.gcnTitle == "GCN")
        let lane = board.join(name: "Lan")
        #expect(lane.message == "Sẵn sàng · chụp GCN để mở hồ sơ." && lane.message == PhoneLinkBoard.firstMessage)
        #expect(lane.gcnWanted == 2)
        board.startNewCase(lane.id)
        #expect(board.lane(lane.id)?.message == "Hồ sơ mới · chụp GCN trước.")
        #expect(PhoneLinkBoard.newCaseMessage == "Hồ sơ mới · chụp GCN trước.")
        #expect(PhoneLinkBoard.feedback(kind: .gcn, pageCount: 1, newCase: true, caseNumber: 2, autoSorted: nil)
            == "Hồ sơ 2 · đã nhận GCN trang 1 · chụp tiếp GCN hoặc chụp GT.")
        #expect(PhoneLinkBoard.feedback(kind: .gcn, pageCount: 3, newCase: false, caseNumber: 2, autoSorted: .gcn)
            == "Đã nhận GCN trang 3 · chụp tiếp hoặc chụp GT. Mac tự xếp vào GCN.")
        #expect(PhoneLinkBoard.feedback(kind: .gt, pageCount: 1, newCase: true, caseNumber: 2, autoSorted: nil)
            == "Hồ sơ 2 · đã nhận GT · chụp GCN để đặt tên.")
        #expect(PhoneLinkBoard.feedback(kind: .gt, pageCount: 3, newCase: false, caseNumber: 2, autoSorted: .gt)
            == "Đã nhận GT mặt 3 · chụp mặt sau hoặc GCN của người tiếp theo. Mac tự xếp vào GT.")
        #expect(PhoneLinkBoard.supplementFeedback(kind: .gcn, pageCount: 3, name: "AB 123456", complete: true, autoSorted: nil)
            == "Đã thêm GCN trang 3 vào AB 123456 · hồ sơ đã đủ. Chụp GCN là sang hồ sơ mới.")
        #expect(PhoneLinkBoard.supplementFeedback(kind: .gt, pageCount: 3, name: nil, complete: false, autoSorted: .gcn)
            == "Đã thêm GT mặt 3 vào hồ sơ này · chụp tiếp, hoặc bấm Xong. Mac tự xếp vào GCN.")
        board.attach(lane.id, batchID: UUID(), caseID: UUID(), gcnCount: 1, gtCount: 2, serial: "AB 123456")
        #expect(board.lane(lane.id)?.message == "Bổ sung AB 123456 · chụp GCN hoặc GT còn thiếu.")
        #expect(board.lane(lane.id)?.pinnedUntilComplete == true && board.lane(lane.id)?.gcnWanted == 2)
    }

    @Test func formMessagesCallTheSlotDon() {
        var board = PhoneLinkBoard()
        board.gcnTitle = PhoneLinkBoard.formTitle
        let lane = board.join(name: "Lan")
        #expect(lane.message == "Sẵn sàng · chụp Đơn để mở hồ sơ.")
        board.startNewCase(lane.id)
        #expect(board.lane(lane.id)?.message == "Hồ sơ mới · chụp Đơn trước.")
        #expect(PhoneLinkBoard.feedback(kind: .gcn, pageCount: 1, newCase: true, caseNumber: 2, autoSorted: nil, gcnTitle: "Đơn")
            == "Hồ sơ 2 · đã nhận Đơn trang 1 · chụp tiếp Đơn hoặc chụp GT.")
        #expect(PhoneLinkBoard.feedback(kind: .gcn, pageCount: 3, newCase: false, caseNumber: 2, autoSorted: .gcn, gcnTitle: "Đơn")
            == "Đã nhận Đơn trang 3 · chụp tiếp hoặc chụp GT. Mac tự xếp vào Đơn.")
        // Chụp tờ đơn không đặt tên cho hồ sơ đơn, nên không hứa "để đặt tên".
        #expect(PhoneLinkBoard.feedback(kind: .gt, pageCount: 1, newCase: true, caseNumber: 2, autoSorted: nil, gcnTitle: "Đơn")
            == "Hồ sơ 2 · đã nhận GT · chụp mặt sau hoặc chụp Đơn.")
        #expect(PhoneLinkBoard.feedback(kind: .gt, pageCount: 3, newCase: false, caseNumber: 2, autoSorted: .gt, gcnTitle: "Đơn")
            == "Đã nhận GT mặt 3 · chụp mặt sau hoặc Đơn của người tiếp theo. Mac tự xếp vào GT.")
        #expect(PhoneLinkBoard.supplementFeedback(kind: .gcn, pageCount: 1, name: "CHUACOGIAY_09876_7_10", complete: true,
                                                  autoSorted: nil, gcnTitle: "Đơn")
            == "Đã thêm Đơn trang 1 vào CHUACOGIAY_09876_7_10 · hồ sơ đã đủ. Chụp Đơn là sang hồ sơ mới.")
    }
}

/// Hub nối với kho thật: ảnh từ điện thoại vào một lô đơn đi đúng đường của mọi bản quét mà không bao giờ đòi đọc seri.
@MainActor @Suite struct LandFormPhoneHubTests {
    private static let token = "abcdefghjk"

    @MainActor private final class Rig {
        let store: BatchStore
        var batch: Batch
        var needsReading = false

        init(kind: BatchKind?) async throws {
            store = try BatchStore(root: LandFormLot.tempDir())
            batch = try await store.createBatch(name: "11.11.26", kind: kind)
        }

        func hub() -> PhoneLinkHub {
            let backend = PhoneLinkHub.Backend(
                process: { _ in LandFormLot.page(width: 1200, height: 900) },
                save: { [unowned self] page, target, _ in
                    let commit = try await store.commit(pages: [page], to: target)
                    batch = commit.batch
                    needsReading = needsReading || commit.needsReading
                    return commit
                },
                delete: { [unowned self] batchID, caseID, kind, pageID in
                    batch = try await store.deletePage(batchID: batchID, caseID: caseID, kind: kind, pageID: pageID)
                    return batch
                },
                pageFile: { [unowned self] batchID, page in await store.pageURL(batchID: batchID, page: page) },
                batch: { [unowned self] in batch.id },
                lookup: { [unowned self] batchID, caseID in batchID == batch.id ? batch.cases.first { $0.id == caseID } : nil },
                cases: { [unowned self] batchID in batchID == batch.id ? batch.cases : [] })
            let hub = PhoneLinkHub(token: LandFormPhoneHubTests.token, address: "192.168.1.5", backend: backend)
            hub.autoSort = false
            return hub
        }

        func addForm(_ record: LandFormRecord, signed: Bool = false) async throws -> UUID {
            let (_, id) = try await store.addFormCase(batchID: batch.id, form: record)
            batch = try await store.batch(batch.id)
            if signed { batch = try await store.setSignature(batchID: batch.id, caseID: id, png: LandFormLot.signature()) }
            return id
        }
    }

    private func post(_ hub: PhoneLinkHub, _ path: String, _ query: [String: String] = [:]) async -> HTTPResponse {
        var query = query
        query["t"] = Self.token
        return await hub.handle(HTTPRequest(method: "POST", path: path, query: query, headers: ["content-type": "image/jpeg"],
                                            body: Data([1, 2, 3])))
    }

    private func join(_ hub: PhoneLinkHub) async throws -> PhoneLaneSnapshot {
        try JSONDecoder().decode(PhoneLaneSnapshot.self, from: await post(hub, "/join", ["name": "Lan"]).body)
    }

    private func upload(_ hub: PhoneLinkHub, _ lane: String, _ kind: String) async throws -> PhoneLinkReply {
        let response = await post(hub, "/upload", ["lane": lane, "kind": kind])
        #expect(response.status == 200)
        return try JSONDecoder().decode(PhoneLinkReply.self, from: response.body)
    }

    @Test func aPhoneOpensAFormCaseThatNeverWaitsForASerial() async throws {
        let rig = try await Rig(kind: .landForm)
        let hub = rig.hub()
        hub.gcnTitle = PhoneLinkBoard.formTitle
        #expect(hub.board.gcnTitle == "Đơn")
        let page = await hub.handle(HTTPRequest(method: "GET", path: "/", query: ["t": Self.token]))
        #expect(String(decoding: page.body, as: UTF8.self).contains("Chụp Đơn<small>"))

        let lane = try await join(hub)
        #expect(lane.message == "Sẵn sàng · chụp Đơn để mở hồ sơ.")
        var reply = try await upload(hub, lane.lane, "GCN")
        #expect(reply.ok && reply.message == "Hồ sơ 1 · đã nhận Đơn trang 1 · chụp tiếp Đơn hoặc chụp GT.")
        // Hồ sơ mở từ điện thoại là hồ sơ đơn ngay, tên hiện được trên điện thoại dù chưa gõ gì.
        #expect(reply.lane?.serial == "Đơn chưa có tên" && reply.lane?.gcn == 1)
        #expect(!rig.needsReading)

        // Chụp lại và bỏ trang gọi ô đó là "Đơn".
        reply = try await upload(hub, lane.lane, "GCN")
        #expect(reply.message == "Đã nhận Đơn trang 2 · chụp tiếp hoặc chụp GT.")
        let armed = try JSONDecoder().decode(PhoneLaneSnapshot.self, from: await post(hub, "/retake", ["lane": lane.lane]).body)
        #expect(armed.message == "Chụp lại trang 2 của Đơn · ảnh tiếp theo thay trang này.")
        reply = try await upload(hub, lane.lane, "GT")
        #expect(reply.message == "Đã thay trang 2 của Đơn · chụp tiếp hoặc chụp GT.")
        let pageID = try #require(reply.lane?.page?.id)
        let dropped = try JSONDecoder().decode(PhoneLaneSnapshot.self,
                                               from: await post(hub, "/delete", ["lane": lane.lane, "page": pageID.uuidString]).body)
        #expect(dropped.message == "Đã bỏ trang 2 của Đơn.")
        reply = try await upload(hub, lane.lane, "GT")
        #expect(reply.message == "Đã nhận GT mặt 1 · chụp mặt sau hoặc Đơn của người tiếp theo.")

        let record = try #require(rig.batch.cases.first)
        #expect(rig.batch.cases.count == 1 && record.gcnPages.count == 1 && record.gtPages.count == 1)
        #expect(record.form != nil && record.serial == nil && record.serialStatus == .confirmed)
        #expect(!rig.needsReading)

        // Danh sách bổ sung gọi hồ sơ bằng tên của đơn.
        let listed = await hub.handle(HTTPRequest(method: "GET", path: "/cases", query: ["t": Self.token, "lane": lane.lane]))
        let cases = try JSONDecoder().decode(PhoneCaseList.self, from: listed.body).cases
        #expect(cases.map(\.name) == ["Đơn chưa có tên"] && cases.map(\.need) == ["GT lẻ mặt"])
    }

    @Test func supplementingAFormCaseIsCompleteWithOneSignedPage() async throws {
        let rig = try await Rig(kind: .landForm)
        let unsigned = try await rig.addForm(LandFormLot.record(number: "10"))
        let signed = try await rig.addForm(LandFormLot.record(number: "11"), signed: true)
        let hub = rig.hub()
        hub.gcnTitle = PhoneLinkBoard.formTitle
        let lane = try await join(hub).lane

        // Đơn chưa ký: cần hai mặt thẻ và một trang đơn đã ký.
        var snapshot = try JSONDecoder().decode(PhoneLaneSnapshot.self,
                                                from: await post(hub, "/attach", ["lane": lane, "case": unsigned.uuidString]).body)
        #expect(snapshot.pinned && snapshot.serial == "CHUACOGIAY_09876_7_10")
        #expect(snapshot.message == "Bổ sung CHUACOGIAY_09876_7_10 · chụp Đơn hoặc GT còn thiếu.")
        #expect(hub.board.lane(lane)?.gcnWanted == 1)
        _ = try await upload(hub, lane, "GT")
        var reply = try await upload(hub, lane, "GT")
        #expect(reply.lane?.pinned == true)
        reply = try await upload(hub, lane, "GCN")
        #expect(reply.lane?.pinned == false)
        #expect(reply.message == "Đã thêm Đơn trang 1 vào CHUACOGIAY_09876_7_10 · hồ sơ đã đủ. Chụp Đơn là sang hồ sơ mới.")

        // Đơn đã ký trên điện thoại: đủ hai mặt thẻ là xong, không đòi chụp tờ đơn.
        snapshot = try JSONDecoder().decode(PhoneLaneSnapshot.self,
                                            from: await post(hub, "/attach", ["lane": lane, "case": signed.uuidString]).body)
        #expect(snapshot.serial == "CHUACOGIAY_09876_7_11" && hub.board.lane(lane)?.gcnWanted == 0)
        reply = try await upload(hub, lane, "GT")
        #expect(reply.lane?.pinned == true)
        reply = try await upload(hub, lane, "GT")
        #expect(reply.lane?.pinned == false && reply.message.contains("hồ sơ đã đủ"))
        // Thôi ghim thì máy trở về luật thường.
        _ = await post(hub, "/new", ["lane": lane])
        #expect(hub.board.lane(lane)?.gcnWanted == 2)

        let cases = rig.batch.cases
        #expect(cases.first { $0.id == unsigned }?.gcnPages.count == 1 && cases.first { $0.id == unsigned }?.gtPages.count == 2)
        #expect(cases.first { $0.id == signed }?.gcnPages.isEmpty == true && cases.first { $0.id == signed }?.gtPages.count == 2)
        #expect(cases.allSatisfy { $0.form != nil && $0.serial == nil && $0.serialStatus == .confirmed })
        #expect(!rig.needsReading)
    }

    /// App chưa kịp đặt nhãn (hay Mac đổi khu khi cổng đang mở): lời nhắc vẫn theo loại hồ sơ vừa nhận trang.
    @Test func theWordsFollowTheKindOfCaseThatTookThePage() async throws {
        let forms = try await Rig(kind: .landForm)
        var hub = forms.hub()
        var lane = try await join(hub)
        #expect(lane.message == "Sẵn sàng · chụp GCN để mở hồ sơ.")
        var reply = try await upload(hub, lane.lane, "GCN")
        #expect(reply.message == "Hồ sơ 1 · đã nhận Đơn trang 1 · chụp tiếp Đơn hoặc chụp GT.")
        #expect(hub.gcnTitle == "Đơn")
        let fresh = await post(hub, "/new", ["lane": lane.lane])
        #expect(try JSONDecoder().decode(PhoneLaneSnapshot.self, from: fresh.body).message == "Hồ sơ mới · chụp Đơn trước.")

        // Ngược lại: nhãn còn là "Đơn" mà trang vào một hồ sơ quét.
        let scan = try await Rig(kind: nil)
        hub = scan.hub()
        hub.gcnTitle = PhoneLinkBoard.formTitle
        lane = try await join(hub)
        #expect(lane.message == "Sẵn sàng · chụp Đơn để mở hồ sơ.")
        reply = try await upload(hub, lane.lane, "GCN")
        #expect(reply.message == "Hồ sơ 1 · đã nhận GCN trang 1 · chụp tiếp GCN hoặc chụp GT.")
        #expect(hub.gcnTitle == "GCN" && scan.needsReading)
        // Ghim vào một hồ sơ cũng vậy.
        let other = try await Rig(kind: .landForm)
        let typed = try await other.addForm(LandFormLot.record())
        hub = other.hub()
        lane = try await join(hub)
        let pinned = await post(hub, "/attach", ["lane": lane.lane, "case": typed.uuidString])
        #expect(try JSONDecoder().decode(PhoneLaneSnapshot.self, from: pinned.body).message
            == "Bổ sung CHUACOGIAY_09876_7_10 · chụp Đơn hoặc GT còn thiếu.")
    }

    /// Cùng hub đó với một lô quét và nhãn mặc định: trang, lời nhắc và việc đọc seri như trước nay.
    @Test func aScanLotKeepsTheOldWordsAndStillAsksForReading() async throws {
        let rig = try await Rig(kind: nil)
        let hub = rig.hub()
        #expect(hub.gcnTitle == "GCN")
        let page = await hub.handle(HTTPRequest(method: "GET", path: "/", query: ["t": Self.token]))
        #expect(String(decoding: page.body, as: UTF8.self) == PhoneLinkPage.html(token: Self.token))
        let lane = try await join(hub)
        #expect(lane.message == "Sẵn sàng · chụp GCN để mở hồ sơ.")
        let reply = try await upload(hub, lane.lane, "GCN")
        #expect(reply.message == "Hồ sơ 1 · đã nhận GCN trang 1 · chụp tiếp GCN hoặc chụp GT.")
        #expect(reply.lane?.serial == nil)
        #expect(rig.needsReading && rig.batch.cases.first?.serialStatus == .pending && rig.batch.cases.first?.form == nil)
    }
}

/// Bộ kiểm lô nhận tên `CHUACOGIAY_…_GCN.pdf` (và tên `CHUACOGIAY_… - GCN.pdf` của bản 1.0.71) là tên đúng của một đơn,
/// không đòi số seri và không mời sửa tên.
@Suite struct LandFormValidatorTests {
    private func cards(_ folder: URL, _ name: String, pages: Int = 2) throws {
        let image = folder.appendingPathComponent(".the-\(UUID().uuidString).jpg")
        try LandFormLot.page(width: 1012, height: 638, gray: 0.8).data.write(to: image)
        defer { try? FileManager.default.removeItem(at: image) }
        try PDFComposer.write((0..<pages).map { _ in .jpeg(url: image, rotation: 0) }, to: folder.appendingPathComponent(name))
    }

    @Test func caseCodesAreRecognised() throws {
        for code in ["CHUACOGIAY_09876_7_10", "CHUACOGIAY_00001_12345_1", "CHUACOGIAY_09876_7a_12B"] {
            #expect(LandForm.isCaseCode(code), "\(code)")
        }
        for other in ["AB 123456", "CHUACOGIAY_9876_7_10", "CHUACOGIAY_09876_7", "CHUACOGIAY_09876_7_10_2", "chuacogiay_09876_7_10",
                      "CHUACOGIAY_09876_123456_1", " CHUACOGIAY_09876_7_10", "CHUACOGIAY_09876_7_10 - GCN", ""] {
            #expect(!LandForm.isCaseCode(other), "\(other)")
        }
        // Mã do đơn tự dựng luôn qua được chính phép kiểm đó.
        let made = try #require(LandFormLot.record(number: "12a").code)
        #expect(made == "CHUACOGIAY_09876_7_12a" && LandForm.isCaseCode(made))
    }

    @Test func aFormFolderHasNoSerialOrNameIssue() throws {
        let folder = try LandFormLot.tempDir()
        // Tờ đơn app dựng có chữ ký: một trang chữ, ảnh duy nhất là chữ ký nhỏ.
        let signed = try LandFormComposer.compose(LandFormLot.record(), signature: LandFormLot.signature()).pdf
        try signed.write(to: folder.appendingPathComponent("CHUACOGIAY_09876_7_10_GCN.pdf"))
        try cards(folder, "CHUACOGIAY_09876_7_10_GT.pdf")
        // Đơn lưu từ bản 1.0.71: GT là một trang in cả hai mặt thẻ; tên viết liền, chữ thường vẫn là đơn đó.
        try signed.write(to: folder.appendingPathComponent("chuacogiay_09876_7_12a-GCN.pdf"))
        try cards(folder, "chuacogiay_09876_7_12a-GT.pdf", pages: 1)
        // Đơn chưa có thẻ, tên kiểu " - " của bản 1.0.71.
        try signed.write(to: folder.appendingPathComponent("CHUACOGIAY_09876_7_13 - GCN.pdf"))
        // Hồ sơ quét bên cạnh vẫn theo luật seri; tên gần giống mã mà sai dạng vẫn là tên sai.
        try cards(folder, "AB 123456 - GCN.pdf")
        try cards(folder, "AB 123456 - GT.pdf")
        try cards(folder, "CHUACOGIAY_9876_7_10 - GCN.pdf")
        try cards(folder, "CHUACOGIAY_9876_7_10 - GT.pdf")

        let report = try BatchValidator.validate(folder: folder)
        let byKey = Dictionary(uniqueKeysWithValues: report.cases.map { ($0.key, $0) })
        #expect(report.cases.count == 5 && report.otherFiles.isEmpty)

        let form = try #require(byKey["CHUACOGIAY_09876_7_10"])
        #expect(form.formCode == "CHUACOGIAY_09876_7_10" && form.serial == nil && form.displayName == "CHUACOGIAY_09876_7_10")
        #expect(form.issues.isEmpty, "\(form.issues.map(\.message))")
        #expect(!form.hasError && !form.hasFileNameIssue)
        // Không có số seri nào để đọc lại và so.
        #expect(BatchValidator.verifySerial(form, reader: SerialReader()) == nil)

        let old = try #require(byKey["CHUACOGIAY_09876_7_12A"])
        #expect(old.formCode != nil && old.issues.isEmpty && !old.hasFileNameIssue, "\(old.issues.map(\.message))")

        let alone = try #require(byKey["CHUACOGIAY_09876_7_13"])
        #expect(alone.issues == [.missing(.gt)] && !alone.hasFileNameIssue)

        let scan = try #require(byKey["AB123456"])
        #expect(scan.formCode == nil && scan.issues.contains(.nonCanonicalName(.gcn)) && scan.hasFileNameIssue)
        let wrong = try #require(byKey["CHUACOGIAY_9876_7_10"])
        #expect(wrong.formCode == nil && wrong.issues.contains(.invalidSerial) && wrong.hasError && wrong.hasFileNameIssue)
    }
}
