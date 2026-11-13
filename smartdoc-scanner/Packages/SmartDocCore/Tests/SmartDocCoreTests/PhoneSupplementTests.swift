import Foundation
import Testing
@testable import SmartDocCore

/// Hồ sơ có sẵn số trang cho trước, như một hồ sơ quét từ trước còn thiếu mặt.
private func caseRecord(gcn: Int, gt: Int, serial: String? = nil, status: SerialStatus = .pending) -> CaseRecord {
    var record = CaseRecord()
    record.gcnPages = (0..<gcn).map { PageRecord(file: "gcn\($0).jpg", width: 2000, height: 2800) }
    record.gtPages = (0..<gt).map { PageRecord(file: "gt\($0).jpg", width: 1000, height: 1600) }
    if let serial { record.serial = Serial(serial) }
    record.serialStatus = status
    return record
}

@Suite struct PhoneSupplementBoardTests {
    private let batch = UUID()

    private func page(_ kind: DocumentKind = .gcn, number: Int = 1) -> PhonePageInfo {
        let id = UUID()
        return PhonePageInfo(id: id, kind: kind, number: number, level: "ok", verdict: "x",
                             thumb: "/thumb?t=tok&lane=ab&page=\(id.uuidString)&v=1")
    }

    /// Một máy đã ghim vào hồ sơ `caseID` có số trang cho trước.
    private func pinned(gcn: Int, gt: Int, serial: String? = "AB 123456") -> (board: PhoneLinkBoard, lane: String, caseID: UUID) {
        var board = PhoneLinkBoard()
        let lane = board.join(name: "Lan").id
        let caseID = UUID()
        board.attach(lane, batchID: batch, caseID: caseID, gcnCount: gcn, gtCount: gt, serial: serial)
        return (board, lane, caseID)
    }

    @Test func attachMovesTheLaneOntoTheCase() throws {
        var board = PhoneLinkBoard()
        let id = board.join(name: "Lan").id
        // Máy đang dở hồ sơ riêng, có trang chờ chụp lại và đang bận: ghim phải dọn hết.
        board.didSave(id, target: .newCase(batchID: UUID()), caseID: UUID(), pageCount: 1, serial: "CS 000111",
                      autoSorted: nil, page: page())
        board.armRetake(id)
        board.setBusy(id, true)
        let caseID = UUID()
        board.attach(id, batchID: batch, caseID: caseID, gcnCount: 1, gtCount: 2, serial: "AB 123456")
        let lane = try #require(board.lane(id))
        #expect(lane.caseID == caseID && lane.batchID == batch)
        #expect(lane.gcnCount == 1 && lane.gtCount == 2 && lane.serial == "AB 123456")
        #expect(lane.page == nil && !lane.retake && !lane.busy && lane.pinned)
        #expect(lane.message == "Bổ sung AB 123456 · chụp GCN hoặc GT còn thiếu.")
        // Bổ sung không phải hồ sơ mới của máy.
        #expect(lane.caseCount == 1)
        #expect(lane.snapshot.pinned)
    }

    @Test func attachToAnUnnamedCaseSaysSo() {
        let s = pinned(gcn: 1, gt: 0, serial: nil)
        #expect(s.board.lane(s.lane)?.message == "Bổ sung hồ sơ chưa có tên · chụp GCN hoặc GT còn thiếu.")
        #expect(s.board.lane(s.lane)?.serial == nil)
    }

    @Test func attachIgnoresAnUnknownLane() {
        var board = PhoneLinkBoard()
        _ = board.join(name: nil)
        let before = board
        board.attach("zzzzzz", batchID: batch, caseID: UUID(), gcnCount: 1, gtCount: 0, serial: nil)
        #expect(board == before)
    }

    @Test func pinnedGCNStaysOnTheCaseEvenWhenItHasBoth() {
        // Luồng thường thì GCN sau khi đã có cả GCN lẫn GT là người tiếp theo; đang bổ sung thì không.
        let s = pinned(gcn: 1, gt: 2)
        #expect(s.board.target(for: s.lane, kind: .gcn, batchID: batch) == .gcn(batchID: batch, caseID: s.caseID))
        #expect(s.board.target(for: s.lane, kind: .gt, batchID: batch) == .gt(batchID: batch, caseID: s.caseID))
    }

    @Test func pinnedTargetUsesTheLanesBatch() {
        let s = pinned(gcn: 1, gt: 0)
        let other = UUID()
        #expect(s.board.target(for: s.lane, kind: .gcn, batchID: other) == .gcn(batchID: batch, caseID: s.caseID))
        #expect(s.board.target(for: s.lane, kind: .gt, batchID: other) == .gt(batchID: batch, caseID: s.caseID))
    }

    @Test func startNewCaseUnpins() throws {
        var s = pinned(gcn: 1, gt: 0)
        #expect(s.board.lane(s.lane)?.pinnedUntilComplete == true)
        s.board.startNewCase(s.lane)
        let lane = try #require(s.board.lane(s.lane))
        #expect(!lane.pinned && !lane.pinnedUntilComplete && lane.caseID == nil && !lane.snapshot.pinned)
        #expect(s.board.target(for: s.lane, kind: .gcn, batchID: batch) == .newCase(batchID: batch))
        #expect(s.board.target(for: s.lane, kind: .gt, batchID: batch) == .newCaseFromGT(batchID: batch))
    }

    @Test func pinnedSaveSaysWhereThePageWentWithoutCountingACase() throws {
        // Hồ sơ đã đủ từ đầu (thêm trang ngoài lệ): ghim tới khi bấm Xong.
        var s = pinned(gcn: 2, gt: 2)
        s.board.setBusy(s.lane, true)
        let saved = page(number: 3)
        s.board.didSave(s.lane, target: .gcn(batchID: batch, caseID: s.caseID), caseID: s.caseID, pageCount: 3, serial: nil,
                        autoSorted: nil, page: saved)
        var lane = try #require(s.board.lane(s.lane))
        #expect(lane.pinned && lane.caseCount == 0 && lane.caseID == s.caseID && lane.batchID == batch)
        #expect(lane.gcnCount == 3 && lane.gtCount == 2 && !lane.busy && lane.page == saved)
        #expect(lane.message == "Đã thêm GCN trang 3 vào AB 123456 · chụp tiếp, hoặc bấm Xong.")

        s.board.didSave(s.lane, target: .gt(batchID: batch, caseID: s.caseID), caseID: s.caseID, pageCount: 3, serial: nil,
                        autoSorted: nil)
        lane = try #require(s.board.lane(s.lane))
        #expect(lane.pinned && lane.caseCount == 0 && lane.gtCount == 3)
        #expect(lane.message == "Đã thêm GT mặt 3 vào AB 123456 · chụp tiếp, hoặc bấm Xong.")
    }

    @Test func pinnedSaveWithoutANameAndAutoSorted() throws {
        var s = pinned(gcn: 2, gt: 2, serial: nil)
        // Bấm GCN nhưng Mac thấy là thẻ: đếm vào GT và nói rõ.
        s.board.didSave(s.lane, target: .gt(batchID: batch, caseID: s.caseID), caseID: s.caseID, pageCount: 3, serial: nil,
                        autoSorted: .gt)
        var lane = try #require(s.board.lane(s.lane))
        #expect(lane.gcnCount == 2 && lane.gtCount == 3)
        #expect(lane.message == "Đã thêm GT mặt 3 vào hồ sơ này · chụp tiếp, hoặc bấm Xong. Mac tự xếp vào GT.")
        // Seri đọc xong giữa chừng thì lời báo dùng luôn tên mới.
        s.board.didSave(s.lane, target: .gcn(batchID: batch, caseID: s.caseID), caseID: s.caseID, pageCount: 3,
                        serial: "DA 765432", autoSorted: nil)
        lane = try #require(s.board.lane(s.lane))
        #expect(lane.serial == "DA 765432")
        #expect(lane.message == "Đã thêm GCN trang 3 vào DA 765432 · chụp tiếp, hoặc bấm Xong.")
    }

    @Test func retakeStillWinsOverPinned() throws {
        var s = pinned(gcn: 1, gt: 1)
        let saved = page(.gt, number: 2)
        s.board.didSave(s.lane, target: .gt(batchID: batch, caseID: s.caseID), caseID: s.caseID, pageCount: 2, serial: nil,
                        autoSorted: nil, page: saved)
        let armed = s.board.armRetake(s.lane)
        #expect(armed)
        let target = try #require(s.board.target(for: s.lane, kind: .gcn, batchID: UUID()))
        #expect(target == .recapture(batchID: batch, caseID: s.caseID, kind: .gt, pageID: saved.id, expectedPage: nil))
        // Thay trang xong vẫn đang bổ sung hồ sơ ấy.
        s.board.didSave(s.lane, target: target, caseID: s.caseID, pageCount: 2, serial: nil, autoSorted: nil, page: saved)
        let lane = try #require(s.board.lane(s.lane))
        #expect(lane.pinned && !lane.retake && lane.caseCount == 0 && lane.gtCount == 2)
        #expect(lane.message.contains("Đã thay trang 2 của GT"))
    }

    // MARK: Tự thôi ghim khi hồ sơ vừa đủ

    @Test func attachRemembersWhetherTheCaseWasIncomplete() {
        #expect(pinned(gcn: 2, gt: 0).board.lanes[0].pinnedUntilComplete)
        #expect(pinned(gcn: 1, gt: 2).board.lanes[0].pinnedUntilComplete)
        #expect(pinned(gcn: 0, gt: 1).board.lanes[0].pinnedUntilComplete)
        #expect(!pinned(gcn: 2, gt: 2).board.lanes[0].pinnedUntilComplete)
        #expect(!pinned(gcn: 3, gt: 4).board.lanes[0].pinnedUntilComplete)
    }

    @Test func secondGTSideCompletesTheCaseAndUnpins() throws {
        var s = pinned(gcn: 2, gt: 0)
        s.board.didSave(s.lane, target: .gt(batchID: batch, caseID: s.caseID), caseID: s.caseID, pageCount: 1, serial: nil,
                        autoSorted: nil)
        var lane = try #require(s.board.lane(s.lane))
        // Mới một mặt GT: còn lẻ mặt nên còn ghim.
        #expect(lane.pinned && lane.pinnedUntilComplete)
        #expect(lane.message == "Đã thêm GT mặt 1 vào AB 123456 · chụp tiếp, hoặc bấm Xong.")
        #expect(s.board.target(for: s.lane, kind: .gcn, batchID: batch) == .gcn(batchID: batch, caseID: s.caseID))

        s.board.didSave(s.lane, target: .gt(batchID: batch, caseID: s.caseID), caseID: s.caseID, pageCount: 2, serial: nil,
                        autoSorted: nil)
        lane = try #require(s.board.lane(s.lane))
        // Thôi ghim, nhưng còn nhớ đây là hồ sơ đang bổ sung để bỏ trang vừa rồi thì ghim lại.
        #expect(!lane.pinned && lane.pinnedUntilComplete && !lane.snapshot.pinned)
        // Vẫn ở hồ sơ ấy, không đếm thêm hồ sơ; luồng thường chạy lại.
        #expect(lane.caseID == s.caseID && lane.batchID == batch && lane.caseCount == 0)
        #expect(lane.gcnCount == 2 && lane.gtCount == 2)
        #expect(lane.message == "Đã thêm GT mặt 2 vào AB 123456 · hồ sơ đã đủ. Chụp GCN là sang hồ sơ mới.")
        #expect(s.board.target(for: s.lane, kind: .gcn, batchID: batch) == .newCase(batchID: batch))
        #expect(s.board.target(for: s.lane, kind: .gt, batchID: batch) == .gt(batchID: batch, caseID: s.caseID))
    }

    @Test func missingGCNPageCompletesTheCaseAndUnpins() throws {
        var s = pinned(gcn: 1, gt: 2, serial: nil)
        s.board.didSave(s.lane, target: .gcn(batchID: batch, caseID: s.caseID), caseID: s.caseID, pageCount: 2, serial: nil,
                        autoSorted: nil)
        let lane = try #require(s.board.lane(s.lane))
        #expect(!lane.pinned && lane.pinnedUntilComplete && lane.caseID == s.caseID && lane.caseCount == 0)
        #expect(lane.message == "Đã thêm GCN trang 2 vào hồ sơ này · hồ sơ đã đủ. Chụp GCN là sang hồ sơ mới.")
        #expect(s.board.target(for: s.lane, kind: .gcn, batchID: batch) == .newCase(batchID: batch))
    }

    /// Trang vừa làm đủ hồ sơ bị bỏ (chụp hỏng): hồ sơ lại thiếu, ảnh chụp bù phải vào đúng hồ sơ ấy.
    /// Trước khi sửa, máy đã thôi ghim nên GCN chụp bù mở một hồ sơ mới.
    @Test func deletingTheCompletingPagePinsAgain() throws {
        var s = pinned(gcn: 1, gt: 2)
        let saved = page(.gcn, number: 2)
        s.board.didSave(s.lane, target: .gcn(batchID: batch, caseID: s.caseID), caseID: s.caseID, pageCount: 2, serial: nil,
                        autoSorted: nil, page: saved)
        #expect(s.board.lane(s.lane)?.pinned == false)
        s.board.didDelete(s.lane, pageCount: 1)
        let lane = try #require(s.board.lane(s.lane))
        #expect(lane.pinned && lane.pinnedUntilComplete && lane.gcnCount == 1 && lane.snapshot.pinned)
        #expect(lane.message == "Đã bỏ trang 2 của GCN. Vẫn đang bổ sung AB 123456.")
        #expect(s.board.target(for: s.lane, kind: .gcn, batchID: batch) == .gcn(batchID: batch, caseID: s.caseID))
        // Chụp bù xong thì lại đủ và thôi ghim như lần đầu.
        s.board.didSave(s.lane, target: .gcn(batchID: batch, caseID: s.caseID), caseID: s.caseID, pageCount: 2, serial: nil,
                        autoSorted: nil, page: page(.gcn, number: 2))
        #expect(s.board.lane(s.lane)?.pinned == false)
        #expect(s.board.target(for: s.lane, kind: .gcn, batchID: batch) == .newCase(batchID: batch))
    }

    /// Bỏ trang ở hồ sơ thường, hoặc sau khi máy đã sang hồ sơ mới, không được ghim máy vào đâu cả.
    @Test func deletingAPageOutsideASupplementNeverPins() throws {
        // Đã bổ sung đủ rồi sang hồ sơ mới theo luồng thường.
        var s = pinned(gcn: 2, gt: 1)
        s.board.didSave(s.lane, target: .gt(batchID: batch, caseID: s.caseID), caseID: s.caseID, pageCount: 2, serial: nil,
                        autoSorted: nil)
        let next = UUID()
        s.board.didSave(s.lane, target: .newCase(batchID: batch), caseID: next, pageCount: 1, serial: nil, autoSorted: nil,
                        page: page(.gcn, number: 1))
        var lane = try #require(s.board.lane(s.lane))
        #expect(!lane.pinned && !lane.pinnedUntilComplete && lane.caseID == next)
        s.board.didDelete(s.lane, pageCount: 0)
        lane = try #require(s.board.lane(s.lane))
        #expect(!lane.pinned && lane.message == "Đã bỏ trang 1 của GCN.")
        // Hồ sơ vốn đã đủ lúc ghim: bỏ trang thêm ngoài lệ không đổi gì, vẫn ghim tới khi bấm Xong.
        var full = pinned(gcn: 2, gt: 2)
        full.board.didSave(full.lane, target: .gt(batchID: batch, caseID: full.caseID), caseID: full.caseID, pageCount: 3,
                           serial: nil, autoSorted: nil, page: page(.gt, number: 3))
        full.board.didDelete(full.lane, pageCount: 2)
        let kept = try #require(full.board.lane(full.lane))
        #expect(kept.pinned && !kept.pinnedUntilComplete && kept.message == "Đã bỏ trang 3 của GT.")
    }

    @Test func autoSortedPageThatCompletesKeepsTheSuffix() throws {
        var s = pinned(gcn: 2, gt: 1)
        s.board.didSave(s.lane, target: .gt(batchID: batch, caseID: s.caseID), caseID: s.caseID, pageCount: 2, serial: nil,
                        autoSorted: .gt)
        let lane = try #require(s.board.lane(s.lane))
        #expect(!lane.pinned)
        #expect(lane.message == "Đã thêm GT mặt 2 vào AB 123456 · hồ sơ đã đủ. Chụp GCN là sang hồ sơ mới. Mac tự xếp vào GT.")
    }

    @Test func caseCompleteAtAttachStaysPinnedUntilNewCase() throws {
        var s = pinned(gcn: 2, gt: 2)
        for count in 3...4 {
            s.board.didSave(s.lane, target: .gt(batchID: batch, caseID: s.caseID), caseID: s.caseID, pageCount: count,
                            serial: nil, autoSorted: nil)
            #expect(s.board.lane(s.lane)?.pinned == true)
            #expect(s.board.lane(s.lane)?.message.hasSuffix("· chụp tiếp, hoặc bấm Xong.") == true)
        }
        #expect(s.board.target(for: s.lane, kind: .gcn, batchID: batch) == .gcn(batchID: batch, caseID: s.caseID))
        s.board.startNewCase(s.lane)
        #expect(s.board.lane(s.lane)?.pinned == false)
        #expect(s.board.target(for: s.lane, kind: .gcn, batchID: batch) == .newCase(batchID: batch))
    }

    @Test func recaptureDoesNotEndThePin() throws {
        // Thay trang không đổi số trang, nên không phải lúc xét đủ hay chưa.
        var s = pinned(gcn: 2, gt: 1)
        let saved = page(.gt, number: 1)
        s.board.didSave(s.lane, target: .recapture(batchID: batch, caseID: s.caseID, kind: .gt, pageID: saved.id),
                        caseID: s.caseID, pageCount: 1, serial: nil, autoSorted: nil, page: saved)
        let lane = try #require(s.board.lane(s.lane))
        #expect(lane.pinned && lane.pinnedUntilComplete)
    }

    @Test func snapshotCarriesPinnedThroughJSON() throws {
        let s = pinned(gcn: 1, gt: 0)
        let snapshot = try #require(s.board.lane(s.lane)?.snapshot)
        let data = try JSONEncoder().encode(snapshot)
        let back = try JSONDecoder().decode(PhoneLaneSnapshot.self, from: data)
        #expect(back == snapshot && back.pinned)
        // Trang web đọc đúng khóa "pinned".
        #expect(String(decoding: data, as: UTF8.self).contains("\"pinned\":true"))
        // Nơi dựng snapshot kiểu cũ không phải sửa.
        let plain = PhoneLaneSnapshot(lane: "ab", name: "Lan", gcn: 0, gt: 0, cases: 0, serial: nil, message: "", busy: false)
        #expect(!plain.pinned)
    }

    @Test func supplementSentences() {
        #expect(PhoneLinkBoard.supplementFeedback(kind: .gcn, pageCount: 2, name: "AB 123456", complete: false, autoSorted: nil)
            == "Đã thêm GCN trang 2 vào AB 123456 · chụp tiếp, hoặc bấm Xong.")
        #expect(PhoneLinkBoard.supplementFeedback(kind: .gt, pageCount: 1, name: nil, complete: false, autoSorted: .gt)
            == "Đã thêm GT mặt 1 vào hồ sơ này · chụp tiếp, hoặc bấm Xong. Mac tự xếp vào GT.")
        #expect(PhoneLinkBoard.supplementFeedback(kind: .gcn, pageCount: 2, name: nil, complete: true, autoSorted: .gcn)
            == "Đã thêm GCN trang 2 vào hồ sơ này · hồ sơ đã đủ. Chụp GCN là sang hồ sơ mới. Mac tự xếp vào GCN.")
    }
}

@Suite struct PhoneCaseInfoTests {
    @Test func eachNeedRule() {
        #expect(PhoneCaseInfo.need(gcn: 0, gt: 2) == "thiếu GCN")
        #expect(PhoneCaseInfo.need(gcn: 1, gt: 2) == "GCN mới 1 trang")
        #expect(PhoneCaseInfo.need(gcn: 2, gt: 0) == "thiếu GT")
        #expect(PhoneCaseInfo.need(gcn: 2, gt: 1) == "GT lẻ mặt")
        #expect(PhoneCaseInfo.need(gcn: 2, gt: 3) == "GT lẻ mặt")
    }

    @Test func needsJoinInOrder() {
        #expect(PhoneCaseInfo.need(gcn: 0, gt: 0) == "thiếu GCN · thiếu GT")
        #expect(PhoneCaseInfo.need(gcn: 0, gt: 1) == "thiếu GCN · GT lẻ mặt")
        #expect(PhoneCaseInfo.need(gcn: 1, gt: 0) == "GCN mới 1 trang · thiếu GT")
        #expect(PhoneCaseInfo.need(gcn: 1, gt: 3) == "GCN mới 1 trang · GT lẻ mặt")
    }

    @Test func nothingMissingIsNil() {
        #expect(PhoneCaseInfo.need(gcn: 2, gt: 2) == nil)
        #expect(PhoneCaseInfo.need(gcn: 2, gt: 4) == nil)
        // GCN nhiều hơn hai trang (có trang bổ sung) vẫn là đủ.
        #expect(PhoneCaseInfo.need(gcn: 3, gt: 2) == nil)
    }

    @Test func makeCountsPagesAndUsesTheSameRule() {
        let record = caseRecord(gcn: 1, gt: 3)
        let info = PhoneCaseInfo.make(record)
        #expect(info.id == record.id && info.gcn == 1 && info.gt == 3)
        #expect(info.need == "GCN mới 1 trang · GT lẻ mặt")
        #expect(PhoneCaseInfo.make(caseRecord(gcn: 2, gt: 2)).need == nil)
    }

    @Test func nameOnlyWhenTheCaseIsNamed() {
        #expect(PhoneCaseInfo.make(caseRecord(gcn: 2, gt: 2, serial: "ab123456", status: .auto)).name == "AB 123456")
        #expect(PhoneCaseInfo.make(caseRecord(gcn: 2, gt: 2, serial: "AB 123456", status: .confirmed)).name == "AB 123456")
        // Đề xuất chưa chắc, đang đọc, đọc hỏng: chưa phải tên.
        for status in [SerialStatus.suggested, .pending, .missing] {
            #expect(PhoneCaseInfo.make(caseRecord(gcn: 2, gt: 2, serial: "AB 123456", status: status)).name == nil)
        }
        #expect(PhoneCaseInfo.make(caseRecord(gcn: 2, gt: 2, status: .auto)).name == nil)
    }

    @Test func listPutsCasesNeedingAttentionFirstNewestFirst() {
        // Thứ tự vào là thứ tự của lô: cũ trước, mới sau.
        let oldDone = caseRecord(gcn: 2, gt: 2), oldMissing = caseRecord(gcn: 1, gt: 2)
        let newDone = caseRecord(gcn: 2, gt: 4), newMissing = caseRecord(gcn: 2, gt: 0)
        let list = PhoneCaseInfo.list([oldDone, oldMissing, newDone, newMissing])
        #expect(list.map(\.id) == [newMissing.id, oldMissing.id, newDone.id, oldDone.id])
        #expect(list.map { $0.need != nil } == [true, true, false, false])
        #expect(PhoneCaseInfo.list([]).isEmpty)
    }

    @Test func listRoundTripsThroughJSON() throws {
        let list = PhoneCaseList(cases: PhoneCaseInfo.list([caseRecord(gcn: 2, gt: 2, serial: "AB 123456", status: .auto),
                                                            caseRecord(gcn: 0, gt: 1)]))
        let data = try JSONEncoder().encode(list)
        #expect(try JSONDecoder().decode(PhoneCaseList.self, from: data) == list)
        let object = try #require(try JSONSerialization.jsonObject(with: data) as? [String: Any])
        let rows = try #require(object["cases"] as? [[String: Any]])
        #expect(rows.count == 2)
        // Trang web gửi lại đúng chuỗi `id` này qua /attach.
        let first = try #require(rows[0]["id"] as? String)
        #expect(UUID(uuidString: first) == list.cases[0].id)
        #expect(rows[0]["need"] as? String == "thiếu GCN · GT lẻ mặt" && rows[0]["name"] == nil)
        #expect(rows[1]["name"] as? String == "AB 123456" && rows[1]["need"] == nil)
        #expect(rows[1]["gcn"] as? Int == 2 && rows[1]["gt"] as? Int == 2)
    }
}

@Suite struct PhoneSupplementRouterTests {
    private let token = "k7m2p9q4"

    private func route(_ method: String, _ path: String, _ query: [String: String]) -> PhoneLinkRoute {
        PhoneLinkRouter.route(HTTPRequest(method: method, path: path, query: query), token: token)
    }

    @Test func casesIsGETWithALane() {
        #expect(route("GET", "/cases", ["t": token, "lane": "ab2c3d"]) == .cases(lane: "ab2c3d"))
        #expect(route("POST", "/cases", ["t": token, "lane": "ab2c3d"]) == .methodNotAllowed)
        #expect(route("GET", "/cases", ["t": "wrong", "lane": "ab2c3d"]) == .forbidden)
        #expect(route("GET", "/cases", ["t": token]) == .badRequest("Thiếu mã điện thoại."))
    }

    @Test func attachNeedsLaneAndCase() {
        let caseID = UUID().uuidString
        #expect(route("POST", "/attach", ["t": token, "lane": "ab2c3d", "case": caseID]) == .attach(lane: "ab2c3d", caseID: caseID))
        // Mã để nguyên chuỗi; hub mới kiểm có phải UUID không.
        #expect(route("POST", "/attach", ["t": token, "lane": "ab2c3d", "case": "x"]) == .attach(lane: "ab2c3d", caseID: "x"))
        #expect(route("POST", "/attach", ["t": token, "lane": "ab2c3d"]) == .badRequest("Thiếu mã hồ sơ."))
        #expect(route("POST", "/attach", ["t": token, "lane": "ab2c3d", "case": ""]) == .badRequest("Thiếu mã hồ sơ."))
        #expect(route("POST", "/attach", ["t": token, "case": caseID]) == .badRequest("Thiếu mã điện thoại."))
    }

    @Test func attachIsPOSTOnlyAndNeedsTheToken() {
        let caseID = UUID().uuidString
        #expect(route("GET", "/attach", ["t": token, "lane": "ab2c3d", "case": caseID]) == .methodNotAllowed)
        #expect(route("POST", "/attach", ["t": "wrong", "lane": "ab2c3d", "case": caseID]) == .forbidden)
        // Token trước tham số: người lạ không biết thiếu gì.
        #expect(route("POST", "/attach", [:]) == .forbidden)
    }
}

/// Kho giả trong bộ nhớ như ở PhoneLinkHubTests, thêm: ghi lại đích của từng trang, đổi được lô đang nhận ảnh,
/// và hồ sơ đã bị bỏ thì ném lỗi thay vì làm hỏng test.
@MainActor
private final class SupplementStore {
    var batch = Batch(name: "2026-11-10")
    var targets: [ScanTarget] = []
    var failNext = false
    /// Lô app trả về lúc này; mặc định là `batch`. `offline` là app chưa mở được lô.
    var currentBatch: UUID?
    var offline = false
    var focused: [(batch: UUID, caseID: UUID, lane: PhoneLane)] = []

    @discardableResult
    func add(gcn: Int, gt: Int, serial: String? = nil, status: SerialStatus = .pending) -> UUID {
        let record = caseRecord(gcn: gcn, gt: gt, serial: serial, status: status)
        batch.cases.append(record)
        return record.id
    }

    func record(_ id: UUID) -> CaseRecord? { batch.cases.first { $0.id == id } }

    func save(_ page: PagePayload, _ target: ScanTarget, _ lane: PhoneLane) throws -> ScanCommit {
        if failNext {
            failNext = false
            throw SmartDocError.storageFull
        }
        guard target.batchID == batch.id else { throw SmartDocError.batchNotFound }
        let record = PageRecord(file: "p\(targets.count).jpg", width: page.width, height: page.height)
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
            guard let index = batch.cases.firstIndex(where: { $0.id == id }) else { throw SmartDocError.caseNotFound }
            batch.cases[index].gcnPages.append(record)
            caseID = id
        case .gt(_, let id):
            guard let index = batch.cases.firstIndex(where: { $0.id == id }) else { throw SmartDocError.caseNotFound }
            batch.cases[index].gtPages.append(record)
            caseID = id
        case .recapture(_, let id, let kind, let pageID, _):
            guard let index = batch.cases.firstIndex(where: { $0.id == id }) else { throw SmartDocError.caseNotFound }
            var pages = batch.cases[index].pages(kind)
            guard let p = pages.firstIndex(where: { $0.id == pageID }) else { throw SmartDocError.pageNotFound }
            pages[p] = PageRecord(id: pageID, file: record.file, width: record.width, height: record.height)
            batch.cases[index].setPages(pages, kind: kind)
            caseID = id
        }
        targets.append(target)
        return ScanCommit(batch: batch, caseID: caseID, needsReading: target.kind == .gcn)
    }

    func delete(_ batchID: UUID, _ caseID: UUID, _ kind: DocumentKind, _ pageID: UUID) throws -> Batch {
        guard let index = batch.cases.firstIndex(where: { $0.id == caseID }) else { throw SmartDocError.caseNotFound }
        var pages = batch.cases[index].pages(kind)
        pages.removeAll { $0.id == pageID }
        batch.cases[index].setPages(pages, kind: kind)
        return batch
    }
}

@MainActor
@Suite struct PhoneSupplementHubTests {
    private let token = "abcdefghjk"

    /// `card` là ảnh tỷ lệ thẻ để thử tự xếp; `delay` để thử thứ tự trong chuỗi của máy.
    private func makeHub(store: SupplementStore, card: Bool = false,
                         delay: @escaping @Sendable (Data) async -> Void = { _ in }) -> PhoneLinkHub {
        let backend = PhoneLinkHub.Backend(
            process: { data in
                await delay(data)
                return card ? PagePayload(jpeg: data, width: 1000, height: 1600, crop: .cropped)
                    : PagePayload(jpeg: data, width: 2000, height: 2800, crop: .cropped)
            },
            save: { page, target, lane in try store.save(page, target, lane) },
            delete: { batchID, caseID, kind, pageID in try store.delete(batchID, caseID, kind, pageID) },
            pageFile: { _, page in FileManager.default.temporaryDirectory.appendingPathComponent(page.file) },
            batch: { store.offline ? nil : store.currentBatch ?? store.batch.id },
            lookup: { batchID, caseID in batchID == store.batch.id ? store.record(caseID) : nil },
            cases: { batchID in batchID == store.batch.id ? store.batch.cases : [] },
            focus: { batchID, caseID, lane in store.focused.append((batchID, caseID, lane)) })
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

    private func attach(_ hub: PhoneLinkHub, lane: String, caseID: UUID) async throws -> PhoneLaneSnapshot {
        let response = await hub.handle(post("/attach", ["t": token, "lane": lane, "case": caseID.uuidString]))
        #expect(response.status == 200)
        return try JSONDecoder().decode(PhoneLaneSnapshot.self, from: response.body)
    }

    private func state(_ hub: PhoneLinkHub, lane: String) async throws -> PhoneLaneSnapshot {
        let response = await hub.handle(get("/state", ["t": token, "lane": lane]))
        #expect(response.status == 200)
        return try JSONDecoder().decode(PhoneLaneSnapshot.self, from: response.body)
    }

    // MARK: /cases

    @Test func casesListsTheBatchNeedingAttentionFirst() async throws {
        let store = SupplementStore()
        let done = store.add(gcn: 2, gt: 2, serial: "AB 123456", status: .auto)
        let missingGT = store.add(gcn: 2, gt: 0, serial: "CS 000111", status: .suggested)
        let hub = makeHub(store: store)
        let lane = try await join(hub)
        let response = await hub.handle(get("/cases", ["t": token, "lane": lane]))
        #expect(response.status == 200)
        let list = try JSONDecoder().decode(PhoneCaseList.self, from: response.body)
        #expect(list.cases == [
            PhoneCaseInfo(id: missingGT, name: nil, gcn: 2, gt: 0, need: "thiếu GT"),
            PhoneCaseInfo(id: done, name: "AB 123456", gcn: 2, gt: 2, need: nil)
        ])
        // Xem danh sách không đổi gì ở máy hay ở lô.
        #expect(hub.lanes[0].caseID == nil && !hub.lanes[0].pinned && store.targets.isEmpty)
    }

    @Test func casesOfAnUnknownLaneIsGoneAndNoBatchIsEmpty() async throws {
        let store = SupplementStore()
        store.add(gcn: 1, gt: 0)
        let hub = makeHub(store: store)
        let gone = await hub.handle(get("/cases", ["t": token, "lane": "zz9zz9"]))
        #expect(gone.status == 404)
        let lane = try await join(hub)
        store.offline = true
        let response = await hub.handle(get("/cases", ["t": token, "lane": lane]))
        #expect(response.status == 200)
        #expect(try JSONDecoder().decode(PhoneCaseList.self, from: response.body) == PhoneCaseList(cases: []))
    }

    // MARK: /attach

    @Test func attachThenGCNUploadLandsInThatCase() async throws {
        let store = SupplementStore()
        let caseID = store.add(gcn: 1, gt: 2, serial: "AB 123456", status: .auto)
        store.add(gcn: 2, gt: 2)
        let hub = makeHub(store: store)
        let lane = try await join(hub, name: "Lan")
        let pinned = try await attach(hub, lane: lane, caseID: caseID)
        #expect(pinned.pinned && pinned.gcn == 1 && pinned.gt == 2 && pinned.cases == 0)
        #expect(pinned.serial == "AB 123456" && pinned.page == nil)
        #expect(pinned.message == "Bổ sung AB 123456 · chụp GCN hoặc GT còn thiếu.")

        // Hồ sơ đã có cả GCN lẫn GT: luồng thường sẽ mở hồ sơ mới, bổ sung thì phải vào đúng hồ sơ này.
        let reply = try await upload(hub, lane: lane, kind: "GCN", bytes: Data([1]))
        #expect(reply.ok)
        #expect(store.targets == [.gcn(batchID: store.batch.id, caseID: caseID)])
        #expect(store.batch.cases.count == 2 && store.record(caseID)?.gcnPages.count == 2)
        // Trang về là GCN trang 2 của hồ sơ ấy; hồ sơ vừa đủ nên máy tự thôi ghim, không đếm thêm hồ sơ.
        #expect(reply.lane?.page?.kind == .gcn && reply.lane?.page?.number == 2)
        #expect(reply.lane?.page?.id == store.record(caseID)?.gcnPages.last?.id)
        #expect(reply.lane?.gcn == 2 && reply.lane?.gt == 2 && reply.lane?.cases == 0)
        #expect(reply.lane?.pinned == false)
        #expect(reply.message == "Đã thêm GCN trang 2 vào AB 123456 · hồ sơ đã đủ. Chụp GCN là sang hồ sơ mới.")
        #expect(hub.lanes[0].caseID == caseID)
    }

    @Test func twoGTSidesCompleteTheCaseThenGCNIsTheNextPerson() async throws {
        let store = SupplementStore()
        let caseID = store.add(gcn: 2, gt: 0)
        let hub = makeHub(store: store)
        let lane = try await join(hub)
        _ = try await attach(hub, lane: lane, caseID: caseID)
        let front = try await upload(hub, lane: lane, kind: "GT", bytes: Data([1]))
        #expect(front.lane?.pinned == true && front.lane?.gt == 1)
        #expect(front.message == "Đã thêm GT mặt 1 vào hồ sơ này · chụp tiếp, hoặc bấm Xong.")
        let back = try await upload(hub, lane: lane, kind: "GT", bytes: Data([2]))
        #expect(back.lane?.pinned == false && back.lane?.gt == 2 && back.lane?.cases == 0)
        #expect(back.message == "Đã thêm GT mặt 2 vào hồ sơ này · hồ sơ đã đủ. Chụp GCN là sang hồ sơ mới.")
        #expect(store.record(caseID)?.gtPages.count == 2)

        // Quên bấm Xong cũng không sao: GCN của người sau mở hồ sơ mới.
        let next = try await upload(hub, lane: lane, kind: "GCN", bytes: Data([3]))
        #expect(store.targets == [.gt(batchID: store.batch.id, caseID: caseID), .gt(batchID: store.batch.id, caseID: caseID),
                                  .newCase(batchID: store.batch.id)])
        #expect(store.batch.cases.count == 2 && store.record(caseID)?.gcnPages.count == 2)
        #expect(next.lane?.cases == 1 && next.lane?.gcn == 1 && next.lane?.gt == 0 && next.lane?.pinned == false)
    }

    @Test func completeCaseStaysPinnedUntilNew() async throws {
        let store = SupplementStore()
        let caseID = store.add(gcn: 2, gt: 2)
        let hub = makeHub(store: store)
        let lane = try await join(hub)
        _ = try await attach(hub, lane: lane, caseID: caseID)
        for (index, kind) in ["GCN", "GT", "GCN"].enumerated() {
            let reply = try await upload(hub, lane: lane, kind: kind, bytes: Data([UInt8(index)]))
            #expect(reply.ok && reply.lane?.pinned == true && reply.lane?.cases == 0)
            #expect(reply.message.hasSuffix("· chụp tiếp, hoặc bấm Xong."))
        }
        #expect(store.batch.cases.count == 1)
        #expect(store.record(caseID)?.gcnPages.count == 4 && store.record(caseID)?.gtPages.count == 3)

        let fresh = await hub.handle(post("/new", ["t": token, "lane": lane]))
        let snapshot = try JSONDecoder().decode(PhoneLaneSnapshot.self, from: fresh.body)
        #expect(!snapshot.pinned && snapshot.gcn == 0 && snapshot.serial == nil)
        let reply = try await upload(hub, lane: lane, kind: "GCN", bytes: Data([9]))
        #expect(store.targets.last == .newCase(batchID: store.batch.id))
        #expect(store.batch.cases.count == 2 && reply.lane?.cases == 1 && reply.lane?.pinned == false)
        #expect(store.record(caseID)?.gcnPages.count == 4)
    }

    @Test func attachToAnUnknownCaseIs409AndKeepsTheLane() async throws {
        let store = SupplementStore()
        store.add(gcn: 1, gt: 0)
        let hub = makeHub(store: store)
        let lane = try await join(hub)
        let response = await hub.handle(post("/attach", ["t": token, "lane": lane, "case": UUID().uuidString]))
        // Không phải 404: trang web coi 404 là Mac đã quên máy.
        #expect(response.status == 409)
        let reply = try JSONDecoder().decode(PhoneLinkReply.self, from: response.body)
        #expect(!reply.ok && reply.message == "Hồ sơ này không còn trên Mac. Chọn hồ sơ khác.")
        #expect(reply.lane?.lane == lane && reply.lane?.pinned == false)
        #expect(store.focused.isEmpty)
        let after = try await state(hub, lane: lane)
        #expect(!after.pinned && after.gcn == 0)
        // Máy vẫn chụp hồ sơ mới như thường.
        let upload = try await upload(hub, lane: lane, kind: "GCN", bytes: Data([1]))
        #expect(upload.ok && store.targets == [.newCase(batchID: store.batch.id)])
    }

    @Test func attachWithoutABatchIs409() async throws {
        let store = SupplementStore()
        let caseID = store.add(gcn: 1, gt: 0)
        let hub = makeHub(store: store)
        let lane = try await join(hub)
        store.offline = true
        let response = await hub.handle(post("/attach", ["t": token, "lane": lane, "case": caseID.uuidString]))
        #expect(response.status == 409)
        #expect(!hub.lanes[0].pinned)
    }

    @Test func attachRejectsABadCodeAndAnUnknownLane() async throws {
        let store = SupplementStore()
        let caseID = store.add(gcn: 1, gt: 0)
        let hub = makeHub(store: store)
        let lane = try await join(hub)
        let bad = await hub.handle(post("/attach", ["t": token, "lane": lane, "case": "khong-phai-uuid"]))
        #expect(bad.status == 400)
        let reply = try JSONDecoder().decode(PhoneLinkReply.self, from: bad.body)
        #expect(!reply.ok && reply.message == "Mã hồ sơ không đúng.")
        let gone = await hub.handle(post("/attach", ["t": token, "lane": "zz9zz9", "case": caseID.uuidString]))
        #expect(gone.status == 404)
        let missing = await hub.handle(post("/attach", ["t": token, "lane": lane]))
        #expect(missing.status == 400)
        #expect(!hub.lanes[0].pinned && store.focused.isEmpty)
    }

    @Test func focusIsCalledOnceOnAttach() async throws {
        let store = SupplementStore()
        let caseID = store.add(gcn: 1, gt: 0)
        let hub = makeHub(store: store)
        let lane = try await join(hub, name: "Lan")
        _ = try await attach(hub, lane: lane, caseID: caseID)
        #expect(store.focused.count == 1)
        let call = try #require(store.focused.first)
        #expect(call.batch == store.batch.id && call.caseID == caseID)
        // Mac nhận máy ở trạng thái đã ghim, để nói được "Lan đang bổ sung…".
        #expect(call.lane.id == lane && call.lane.name == "Lan" && call.lane.pinned && call.lane.caseID == caseID)
        // Gửi ảnh và hỏi trạng thái không gọi lại.
        _ = try await upload(hub, lane: lane, kind: "GT", bytes: Data([1]))
        _ = try await state(hub, lane: lane)
        #expect(store.focused.count == 1)
    }

    @Test func attachWaitsForUploadsInFlight() async throws {
        let store = SupplementStore()
        let caseID = store.add(gcn: 2, gt: 0)
        // Ảnh bấm trước lúc chọn hồ sơ xử lý chậm; nó vẫn phải vào hồ sơ riêng của máy, không vào hồ sơ vừa ghim.
        let hub = makeHub(store: store, delay: { data in
            if data == Data([1]) { try? await Task.sleep(for: .milliseconds(150)) }
        })
        let lane = try await join(hub)
        async let first = upload(hub, lane: lane, kind: "GCN", bytes: Data([1]))
        try? await Task.sleep(for: .milliseconds(20))
        async let second = attach(hub, lane: lane, caseID: caseID)
        let (reply, pinned) = try await (first, second)
        #expect(reply.ok && store.targets == [.newCase(batchID: store.batch.id)])
        #expect(pinned.pinned && pinned.gcn == 2 && pinned.gt == 0 && pinned.cases == 1)
        #expect(hub.lanes[0].caseID == caseID && store.record(caseID)?.gcnPages.count == 2)
    }

    @Test func pinnedLaneKeepsItsBatchWhateverTheMacHasOpen() async throws {
        let store = SupplementStore()
        let caseID = store.add(gcn: 0, gt: 2)
        let hub = makeHub(store: store)
        let lane = try await join(hub)
        _ = try await attach(hub, lane: lane, caseID: caseID)
        // Mac sang lô khác: trang bổ sung vẫn về lô của hồ sơ đã ghim.
        store.currentBatch = UUID()
        let first = try await upload(hub, lane: lane, kind: "GCN", bytes: Data([1]))
        #expect(first.ok && first.lane?.pinned == true)
        // App chưa mở được lô (đang cập nhật): bổ sung không cần hỏi lô.
        store.offline = true
        let second = try await upload(hub, lane: lane, kind: "GCN", bytes: Data([2]))
        #expect(second.ok && second.lane?.pinned == false)
        #expect(store.targets == [.gcn(batchID: store.batch.id, caseID: caseID), .gcn(batchID: store.batch.id, caseID: caseID)])
        #expect(store.record(caseID)?.gcnPages.count == 2)
    }

    @Test func pinnedCaseRemovedOnTheMacFreesTheLane() async throws {
        let store = SupplementStore()
        let caseID = store.add(gcn: 1, gt: 0, serial: "AB 123456", status: .auto)
        let hub = makeHub(store: store)
        let lane = try await join(hub)
        _ = try await attach(hub, lane: lane, caseID: caseID)
        store.batch.cases.removeAll()
        let reply = try await upload(hub, lane: lane, kind: "GT", bytes: Data([1]))
        #expect(!reply.ok)
        #expect(reply.message == "Hồ sơ đang bổ sung không còn trên Mac. Chọn hồ sơ khác hoặc chụp hồ sơ mới.")
        #expect(reply.lane?.pinned == false && reply.lane?.busy == false)
        #expect(reply.lane?.gcn == 0 && reply.lane?.serial == nil && reply.lane?.message == reply.message)
        #expect(hub.lanes[0].caseID == nil && store.targets.isEmpty)
        // Gửi lại đúng ảnh ấy: thành hồ sơ mới, không lỗi mãi.
        let retry = try await upload(hub, lane: lane, kind: "GT", bytes: Data([1]))
        #expect(retry.ok && store.targets == [.newCaseFromGT(batchID: store.batch.id)])
    }

    @Test func otherSaveErrorsKeepThePin() async throws {
        let store = SupplementStore()
        let caseID = store.add(gcn: 1, gt: 0)
        let hub = makeHub(store: store)
        let lane = try await join(hub)
        _ = try await attach(hub, lane: lane, caseID: caseID)
        store.failNext = true
        let reply = try await upload(hub, lane: lane, kind: "GT", bytes: Data([1]))
        #expect(!reply.ok && reply.message.contains("chưa lưu được"))
        #expect(reply.lane?.pinned == true && reply.lane?.busy == false && reply.lane?.gcn == 1)
        let retry = try await upload(hub, lane: lane, kind: "GT", bytes: Data([1]))
        #expect(retry.ok && store.targets == [.gt(batchID: store.batch.id, caseID: caseID)])
    }

    @Test func cardPressedAsGCNIsSortedIntoThePinnedCasesGT() async throws {
        let store = SupplementStore()
        let caseID = store.add(gcn: 2, gt: 2)
        let hub = makeHub(store: store, card: true)
        hub.autoSort = true
        let lane = try await join(hub)
        _ = try await attach(hub, lane: lane, caseID: caseID)
        let reply = try await upload(hub, lane: lane, kind: "GCN", bytes: Data([1]))
        #expect(reply.ok && store.targets == [.gt(batchID: store.batch.id, caseID: caseID)])
        #expect(reply.lane?.gt == 3 && reply.lane?.gcn == 2 && reply.lane?.page?.kind == .gt)
        #expect(reply.message == "Đã thêm GT mặt 3 vào hồ sơ này · chụp tiếp, hoặc bấm Xong. Mac tự xếp vào GT.")
    }

    @Test func serialReadLaterShowsUpForAPinnedLane() async throws {
        let store = SupplementStore()
        let caseID = store.add(gcn: 0, gt: 2)
        let hub = makeHub(store: store)
        let lane = try await join(hub)
        let pinned = try await attach(hub, lane: lane, caseID: caseID)
        #expect(pinned.serial == nil && pinned.message.contains("hồ sơ chưa có tên"))
        _ = try await upload(hub, lane: lane, kind: "GCN", bytes: Data([1]))
        store.batch.cases[0].serial = Serial("AB 123456")
        store.batch.cases[0].serialStatus = .auto
        let named = try await state(hub, lane: lane)
        #expect(named.serial == "AB 123456" && named.pinned)
        // Trang sau báo luôn bằng tên vừa đọc được.
        let reply = try await upload(hub, lane: lane, kind: "GCN", bytes: Data([2]))
        #expect(reply.message == "Đã thêm GCN trang 2 vào AB 123456 · hồ sơ đã đủ. Chụp GCN là sang hồ sơ mới.")
    }

    @Test func retakeOfASupplementPageStaysInTheCase() async throws {
        let store = SupplementStore()
        let caseID = store.add(gcn: 2, gt: 0)
        let hub = makeHub(store: store)
        let lane = try await join(hub)
        _ = try await attach(hub, lane: lane, caseID: caseID)
        let first = try await upload(hub, lane: lane, kind: "GT", bytes: Data([1]))
        let page = try #require(first.lane?.page)
        let armed = await hub.handle(post("/retake", ["t": token, "lane": lane]))
        #expect(armed.status == 200)
        let replaced = try await upload(hub, lane: lane, kind: "GCN", bytes: Data([2]))
        #expect(replaced.ok && replaced.lane?.page?.id == page.id && replaced.lane?.pinned == true)
        #expect(store.record(caseID)?.gtPages.count == 1 && store.record(caseID)?.gcnPages.count == 2)
        #expect(store.batch.cases.count == 1)
    }

    // MARK: Phía Mac

    @Test func macCanAttachAndReleaseALane() async throws {
        let store = SupplementStore()
        let caseID = store.add(gcn: 2, gt: 1, serial: "AB 123456", status: .confirmed)
        let hub = makeHub(store: store)
        let lane = try await join(hub)
        let attached = await hub.attach(lane: lane, batchID: store.batch.id, caseID: caseID)
        #expect(attached)
        #expect(store.focused.count == 1)
        // Điện thoại biết qua /state: nút đổi thành Xong bổ sung, lời nhắc nói hồ sơ nào.
        let pinned = try await state(hub, lane: lane)
        #expect(pinned.pinned && pinned.gcn == 2 && pinned.gt == 1 && pinned.serial == "AB 123456")
        #expect(pinned.message == "Bổ sung AB 123456 · chụp GCN hoặc GT còn thiếu.")

        hub.release(lane: lane)
        let released = try await state(hub, lane: lane)
        #expect(!released.pinned && released.gt == 0 && released.serial == nil)
        let reply = try await upload(hub, lane: lane, kind: "GCN", bytes: Data([1]))
        #expect(reply.ok && store.targets == [.newCase(batchID: store.batch.id)])
        #expect(store.record(caseID)?.gcnPages.count == 2)
    }

    @Test func macAttachFailsForUnknownLaneCaseOrBatch() async throws {
        let store = SupplementStore()
        let caseID = store.add(gcn: 1, gt: 0)
        let hub = makeHub(store: store)
        let lane = try await join(hub)
        let noLane = await hub.attach(lane: "zz9zz9", batchID: store.batch.id, caseID: caseID)
        let noCase = await hub.attach(lane: lane, batchID: store.batch.id, caseID: UUID())
        let noBatch = await hub.attach(lane: lane, batchID: UUID(), caseID: caseID)
        #expect(!noLane && !noCase && !noBatch)
        #expect(!hub.lanes[0].pinned && store.focused.isEmpty)
        // Máy lạ: không làm gì, không hỏng.
        let before = hub.board
        hub.release(lane: "zz9zz9")
        #expect(hub.board == before)
    }

    @Test func oldBackendCallSitesStillWork() async throws {
        // Nơi dựng Backend kiểu cũ (không có cases, focus) vẫn chạy: danh sách rỗng, ghim không cần báo ai.
        let store = SupplementStore()
        let caseID = store.add(gcn: 1, gt: 0)
        let backend = PhoneLinkHub.Backend(
            process: { PagePayload(jpeg: $0, width: 2000, height: 2800, crop: .cropped) },
            save: { page, target, lane in try store.save(page, target, lane) },
            delete: { batchID, caseID, kind, pageID in try store.delete(batchID, caseID, kind, pageID) },
            pageFile: { _, page in FileManager.default.temporaryDirectory.appendingPathComponent(page.file) },
            batch: { store.batch.id },
            lookup: { _, caseID in store.record(caseID) })
        let hub = PhoneLinkHub(token: token, address: "192.168.1.5", backend: backend)
        let lane = try await join(hub)
        let response = await hub.handle(get("/cases", ["t": token, "lane": lane]))
        #expect(try JSONDecoder().decode(PhoneCaseList.self, from: response.body).cases.isEmpty)
        let pinned = try await attach(hub, lane: lane, caseID: caseID)
        #expect(pinned.pinned)
    }

    // MARK: Trang web

    @Test func pageOffersTheSupplementPicker() throws {
        let html = PhoneLinkPage.html(token: token)
        for needle in [
            "id=\"bFix\"", "Bổ sung hồ sơ cũ", "/cases", "/attach",
            "<section id=\"pick\" hidden>", "Chọn hồ sơ cần bổ sung", "id=\"list\"", "id=\"bBack\">Thôi",
            "Chưa có tên", "Lô này chưa có hồ sơ nào.", "chip warn",
            "Xong bổ sung", "Xong bổ sung? Ảnh gửi sau sẽ vào hồ sơ mới.",
            "Bắt đầu hồ sơ mới? Ảnh gửi sau sẽ vào hồ sơ khác.",
            "#app button,#card button,#pick button",            // đang gửi hay đang bận thì danh sách cũng khóa
            "if(running||busy||!lane)return;",                  // không mở danh sách khi đang gửi
            "if(running||busy)return;pick(false);act(\"/attach\",{\"case\":c.id});",
            "if(!joined)picking=false;"                         // Mac quên máy thì màn chọn cũng đóng
        ] {
            #expect(html.contains(needle), "thiếu \(needle)")
        }
        // Nút bổ sung đứng trước nút hồ sơ mới.
        let fix = try #require(html.range(of: "id=\"bFix\"")), new = try #require(html.range(of: "id=\"bNew\""))
        #expect(fix.lowerBound < new.lowerBound)
        // 409 của /attach phải hiện lời của Mac chứ không quên máy: chỉ 403 và 404 mới là mất phiên.
        #expect(html.contains("if(r.status===403||r.status===404)throw new Gone(r.status);"))
        // Vẫn giữ các luật của trang: chữ từ Mac qua textContent, không tải gì từ ngoài, đủ nhỏ.
        #expect(!html.contains("innerHTML") && !html.contains("insertAdjacentHTML"))
        #expect(!html.contains("http://") && !html.contains("https://"))
        #expect(html.utf8.count < 24_000)
        // Chưa có token thì không lộ gì của phần bổ sung.
        #expect(!PhoneLinkPage.html(token: nil).contains("/attach"))
    }
}
