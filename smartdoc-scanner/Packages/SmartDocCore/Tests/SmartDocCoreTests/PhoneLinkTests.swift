import CoreGraphics
import Foundation
import Testing
@testable import SmartDocCore

@Suite struct PhoneLinkIDTests {
    @Test func hasTheRequestedLength() {
        #expect(PhoneLinkID.random(6).count == 6)
        #expect(PhoneLinkID.random(16).count == 16)
        #expect(PhoneLinkID.random(0).isEmpty)
    }

    @Test func usesOnlyUnambiguousCharacters() {
        let allowed = Set("23456789abcdefghjkmnpqrstuvwxyz")
        let id = PhoneLinkID.random(500)
        #expect(id.allSatisfy { allowed.contains($0) })
        #expect(!id.contains("0") && !id.contains("o") && !id.contains("1") && !id.contains("l"))
    }

    @Test func differsBetweenCalls() { #expect(PhoneLinkID.random(16) != PhoneLinkID.random(16)) }
}

@Suite struct PhoneLinkBoardTests {
    private let batch = UUID()

    /// Một máy đã gom hồ sơ `caseID` với số trang cho trước.
    private func board(gcn: Int, gt: Int, caseID: UUID = UUID()) -> (PhoneLinkBoard, String) {
        var board = PhoneLinkBoard()
        let id = board.join(name: "Lan").id
        if gcn > 0 {
            board.didSave(id, target: .newCase(batchID: batch), caseID: caseID, pageCount: gcn, serial: nil, autoSorted: nil)
        }
        if gt > 0 {
            let target: ScanTarget = gcn > 0 ? .gt(batchID: batch, caseID: caseID) : .newCaseFromGT(batchID: batch)
            board.didSave(id, target: target, caseID: caseID, pageCount: gt, serial: nil, autoSorted: nil)
        }
        return (board, id)
    }

    @Test func joinNamesPhonesInOrder() {
        var board = PhoneLinkBoard()
        let first = board.join(name: nil)
        let second = board.join(name: "   ")
        let third = board.join(name: " Lan ")
        let fourth = board.join(name: "")
        #expect(first.name == "iPhone 1")
        #expect(second.name == "iPhone 2")
        #expect(third.name == "Lan")
        #expect(fourth.name == "iPhone 4")
        #expect(board.lanes.map(\.id) == [first.id, second.id, third.id, fourth.id])
        #expect(Set(board.lanes.map(\.id)).count == 4)
        #expect(first.id.count == 6)
        #expect(board.lane(third.id) == third)
        #expect(board.lane("zzzzzz") == nil)
        #expect(!first.busy && first.caseCount == 0 && first.caseID == nil && !first.message.isEmpty)
    }

    @Test func joinCutsLongNames() {
        var board = PhoneLinkBoard()
        let lane = board.join(name: "Nguyễn Thị Phương Thảo Bộ phận một cửa")
        #expect(lane.name.count == 24)
        #expect(lane.name == String("Nguyễn Thị Phương Thảo Bộ phận một cửa".prefix(24)))
    }

    @Test func touchUpdatesLastSeen() {
        var board = PhoneLinkBoard()
        let start = Date(timeIntervalSince1970: 1_000)
        let id = board.join(name: nil, now: start).id
        board.touch(id, now: start.addingTimeInterval(30))
        #expect(board.lane(id)?.lastSeen == start.addingTimeInterval(30))
        #expect(board.lane(id)?.joinedAt == start)
    }

    @Test func noCaseStartsANewOne() {
        let (board, id) = board(gcn: 0, gt: 0)
        #expect(board.target(for: id, kind: .gcn, batchID: batch) == .newCase(batchID: batch))
        #expect(board.target(for: id, kind: .gt, batchID: batch) == .newCaseFromGT(batchID: batch))
        #expect(board.target(for: "nope", kind: .gcn, batchID: batch) == nil)
    }

    @Test func gcnAfterGTIsTheNextPerson() {
        let caseID = UUID()
        let (board, id) = board(gcn: 1, gt: 1, caseID: caseID)
        #expect(board.target(for: id, kind: .gcn, batchID: batch) == .newCase(batchID: batch))
        #expect(board.target(for: id, kind: .gt, batchID: batch) == .gt(batchID: batch, caseID: caseID))
    }

    @Test func otherBatchStartsANewCase() {
        let (board, id) = board(gcn: 1, gt: 0)
        let other = UUID()
        #expect(board.target(for: id, kind: .gcn, batchID: other) == .newCase(batchID: other))
        #expect(board.target(for: id, kind: .gt, batchID: other) == .newCaseFromGT(batchID: other))
    }

    @Test func pagesGoIntoTheOpenCase() {
        let caseID = UUID()
        let (board, id) = board(gcn: 2, gt: 0, caseID: caseID)
        #expect(board.target(for: id, kind: .gcn, batchID: batch) == .gcn(batchID: batch, caseID: caseID))
        #expect(board.target(for: id, kind: .gt, batchID: batch) == .gt(batchID: batch, caseID: caseID))
        let (gtFirst, gtID) = self.board(gcn: 0, gt: 1, caseID: caseID)
        #expect(gtFirst.target(for: gtID, kind: .gcn, batchID: batch) == .gcn(batchID: batch, caseID: caseID))
    }

    @Test func didSaveUpdatesTheLane() {
        var board = PhoneLinkBoard()
        let id = board.join(name: "Lan").id
        let first = UUID()
        board.setBusy(id, true)
        #expect(board.lane(id)?.busy == true)
        board.didSave(id, target: .newCase(batchID: batch), caseID: first, pageCount: 1, serial: "AB 123456", autoSorted: nil)
        var lane = try! #require(board.lane(id))
        #expect(lane.caseID == first && lane.batchID == batch)
        #expect(lane.gcnCount == 1 && lane.gtCount == 0 && lane.caseCount == 1)
        #expect(lane.serial == "AB 123456" && !lane.busy)
        #expect(lane.message == "Hồ sơ 1 · đã nhận GCN trang 1 · chụp tiếp GCN hoặc chụp GT.")

        board.didSave(id, target: .gt(batchID: batch, caseID: first), caseID: first, pageCount: 1, serial: nil, autoSorted: nil)
        lane = try! #require(board.lane(id))
        #expect(lane.gcnCount == 1 && lane.gtCount == 1 && lane.caseCount == 1)
        #expect(lane.serial == "AB 123456")
        #expect(lane.message == "Đã nhận GT mặt 1 · chụp mặt sau hoặc GCN của người tiếp theo.")

        // Người tiếp theo: đếm lại từ 0 rồi mới cộng.
        let second = UUID()
        board.didSave(id, target: .newCase(batchID: batch), caseID: second, pageCount: 1, serial: nil, autoSorted: nil)
        lane = try! #require(board.lane(id))
        #expect(lane.caseID == second && lane.caseCount == 2)
        #expect(lane.gcnCount == 1 && lane.gtCount == 0 && lane.serial == nil)
        #expect(lane.message.hasPrefix("Hồ sơ 2 · "))
    }

    @Test func didSaveCountsAutoSortedPagesUnderTheirRealKind() {
        let caseID = UUID()
        var (board, id) = board(gcn: 1, gt: 0, caseID: caseID)
        board.didSave(id, target: .gcn(batchID: batch, caseID: caseID), caseID: caseID, pageCount: 1, serial: nil,
                      autoSorted: .gt)
        let lane = try! #require(board.lane(id))
        #expect(lane.gcnCount == 1 && lane.gtCount == 1)
        #expect(lane.message.hasSuffix(" Mac tự xếp vào GT."))
    }

    @Test func didFailKeepsTheErrorText() {
        var board = PhoneLinkBoard()
        let id = board.join(name: nil).id
        board.setBusy(id, true)
        board.didFail(id, message: "Ảnh quá tối, chụp lại.")
        #expect(board.lane(id)?.busy == false)
        #expect(board.lane(id)?.message == "Ảnh quá tối, chụp lại.")
    }

    @Test func startNewCaseDropsTheOpenCase() {
        var (board, id) = board(gcn: 2, gt: 1)
        board.setSerial(id, "CS 000111")
        board.startNewCase(id)
        let lane = try! #require(board.lane(id))
        #expect(lane.caseID == nil && lane.gcnCount == 0 && lane.gtCount == 0 && lane.serial == nil)
        #expect(lane.caseCount == 1)
        #expect(lane.message == "Hồ sơ mới · chụp GCN trước.")
        #expect(board.target(for: id, kind: .gt, batchID: batch) == .newCaseFromGT(batchID: batch))
    }

    @Test func setSerialArrivesLater() {
        var (board, id) = board(gcn: 1, gt: 0)
        #expect(board.lane(id)?.serial == nil)
        board.setSerial(id, "DA 765432")
        #expect(board.lane(id)?.serial == "DA 765432")
        #expect(board.lane(id)?.snapshot.serial == "DA 765432")
        board.setSerial(id, nil)
        #expect(board.lane(id)?.serial == nil)
    }

    @Test func feedbackSentences() {
        #expect(PhoneLinkBoard.feedback(kind: .gcn, pageCount: 1, newCase: true, caseNumber: 3, autoSorted: nil)
            == "Hồ sơ 3 · đã nhận GCN trang 1 · chụp tiếp GCN hoặc chụp GT.")
        #expect(PhoneLinkBoard.feedback(kind: .gcn, pageCount: 2, newCase: false, caseNumber: 3, autoSorted: nil)
            == "Đã nhận GCN trang 2 · chụp tiếp hoặc chụp GT.")
        #expect(PhoneLinkBoard.feedback(kind: .gt, pageCount: 2, newCase: false, caseNumber: 3, autoSorted: nil)
            == "Đã nhận GT mặt 2 · chụp mặt sau hoặc GCN của người tiếp theo.")
        #expect(PhoneLinkBoard.feedback(kind: .gt, pageCount: 1, newCase: true, caseNumber: 4, autoSorted: nil)
            == "Hồ sơ 4 · đã nhận GT · chụp GCN để đặt tên.")
        #expect(PhoneLinkBoard.feedback(kind: .gt, pageCount: 1, newCase: false, caseNumber: 1, autoSorted: .gt)
            == "Đã nhận GT mặt 1 · chụp mặt sau hoặc GCN của người tiếp theo. Mac tự xếp vào GT.")
    }

    @Test func snapshotRoundTripsThroughJSON() throws {
        var (board, id) = board(gcn: 1, gt: 2)
        board.setSerial(id, "AB 123456")
        let snapshot = try #require(board.lane(id)?.snapshot)
        #expect(snapshot.lane == id && snapshot.name == "Lan" && snapshot.gcn == 1 && snapshot.gt == 2 && snapshot.cases == 1)
        let data = try JSONEncoder().encode(snapshot)
        #expect(try JSONDecoder().decode(PhoneLaneSnapshot.self, from: data) == snapshot)
        let keys = try #require(try JSONSerialization.jsonObject(with: data) as? [String: Any]).keys
        #expect(Set(keys).isSuperset(of: ["lane", "name", "gcn", "gt", "cases", "serial", "message", "busy"]))
    }
}

@Suite struct PhoneLinkRouterTests {
    private let token = "k7m2p9q4"

    private func route(_ method: String, _ path: String, _ query: [String: String] = [:], body: Data = Data()) -> PhoneLinkRoute {
        PhoneLinkRouter.route(HTTPRequest(method: method, path: path, query: query, body: body), token: token)
    }

    private func authed(_ extra: [String: String]) -> [String: String] { extra.merging(["t": token]) { a, _ in a } }

    @Test func pageIsNeverForbidden() {
        #expect(route("GET", "/", ["t": token]) == .page(authorized: true))
        #expect(route("GET", "/") == .page(authorized: false))
        #expect(route("GET", "/", ["t": "wrong"]) == .page(authorized: false))
        #expect(route("POST", "/") == .methodNotAllowed)
    }

    @Test func join() {
        #expect(route("POST", "/join", authed(["name": "Lan"])) == .join(name: "Lan"))
        #expect(route("POST", "/join", authed([:])) == .join(name: nil))
        #expect(route("POST", "/join", authed(["name": "  "])) == .join(name: nil))
        #expect(route("GET", "/join", authed([:])) == .methodNotAllowed)
    }

    @Test func stateAndNewCase() {
        #expect(route("GET", "/state", authed(["lane": "ab2c3d"])) == .state(lane: "ab2c3d"))
        #expect(route("POST", "/new", authed(["lane": "ab2c3d"])) == .newCase(lane: "ab2c3d"))
        #expect(route("POST", "/state", authed(["lane": "ab2c3d"])) == .methodNotAllowed)
        #expect(route("GET", "/new", authed(["lane": "ab2c3d"])) == .methodNotAllowed)
        if case .badRequest = route("GET", "/state", authed([:])) {} else { Issue.record("thiếu lane phải là badRequest") }
        if case .badRequest = route("POST", "/new", authed(["lane": ""])) {} else { Issue.record("lane rỗng phải là badRequest") }
    }

    @Test func upload() {
        let jpeg = Data([0xFF, 0xD8, 0xFF])
        func upload(_ kind: String, _ method: String = "POST") -> PhoneLinkRoute {
            route(method, "/upload", authed(["lane": "ab2c3d", "kind": kind]), body: jpeg)
        }
        #expect(upload("GCN") == .upload(lane: "ab2c3d", kind: .gcn))
        #expect(upload("gcn") == .upload(lane: "ab2c3d", kind: .gcn))
        #expect(upload("Gt") == .upload(lane: "ab2c3d", kind: .gt))
        #expect(upload("GT", "GET") == .methodNotAllowed)
    }

    @Test func uploadRejectsBadParameters() {
        let jpeg = Data([0xFF, 0xD8])
        for query in [["kind": "GCN"], ["lane": "ab2c3d", "kind": "CCCD"], ["lane": "ab2c3d"]] {
            if case .badRequest(let reason) = route("POST", "/upload", authed(query), body: jpeg) {
                #expect(!reason.isEmpty)
            } else {
                Issue.record("\(query) phải là badRequest")
            }
        }
        if case .badRequest = route("POST", "/upload", authed(["lane": "ab2c3d", "kind": "GT"])) {} else {
            Issue.record("thân rỗng phải là badRequest")
        }
    }

    @Test func apiNeedsTheExactToken() {
        #expect(route("POST", "/join") == .forbidden)
        #expect(route("POST", "/join", ["t": "K7M2P9Q4"]) == .forbidden)
        #expect(route("GET", "/state", ["t": "wrong", "lane": "ab2c3d"]) == .forbidden)
        #expect(route("POST", "/upload", ["lane": "ab2c3d", "kind": "GCN"], body: Data([1])) == .forbidden)
        // Kiểm token trước tham số: không lộ cho người lạ biết tham số nào thiếu.
        #expect(route("POST", "/upload", ["t": "wrong"]) == .forbidden)
        #expect(PhoneLinkRouter.route(HTTPRequest(method: "POST", path: "/join", query: ["t": ""]), token: "") == .forbidden)
    }

    @Test func unknownPathsAreNotFound() {
        #expect(route("GET", "/favicon.ico", ["t": token]) == .notFound)
        #expect(route("GET", "/upload/x", ["t": token]) == .notFound)
        #expect(route("DELETE", "/nothing") == .notFound)
    }
}

@Suite struct PhoneLinkPageTests {
    private let token = "k7m2p9q4"

    @Test func embedsTheTokenOnceAsAJSString() {
        let html = PhoneLinkPage.html(token: token)
        #expect(html.components(separatedBy: token).count == 2)
        #expect(html.contains("\"\(token)\""))
    }

    @Test func talksToEveryEndpoint() {
        let html = PhoneLinkPage.html(token: token)
        for needle in ["/upload", "/state", "/join", "/new", "capture=\"environment\"", "prefers-color-scheme",
                       "smartdoc.lane.", "Chụp GCN", "Chụp GT", "Hồ sơ mới", "viewport-fit=cover"] {
            #expect(html.contains(needle), "thiếu \(needle)")
        }
    }

    @Test func letsThePhoneReviewRetakeAndDropThePage() {
        let html = PhoneLinkPage.html(token: token)
        for needle in ["/thumb", "/retake", "/delete", "id=\"shot\"", "Chụp lại", "Bỏ trang này", "Gửi lại", "Bỏ qua",
                       "Thôi", "cancel", "URL.createObjectURL", "URL.revokeObjectURL", "confirm("] {
            #expect(html.contains(needle), "thiếu \(needle)")
        }
    }

    @Test func trustsOnlyThumbPathsAndTextContent() {
        let html = PhoneLinkPage.html(token: token)
        #expect(html.contains("indexOf(\"/thumb?\")===0"))
        #expect(!html.contains("innerHTML"))
        #expect(!html.contains("insertAdjacentHTML"))
        #expect(!html.contains("document.write"))
    }

    @Test func loadsNothingFromOutside() {
        let html = PhoneLinkPage.html(token: token)
        #expect(!html.contains("http://") && !html.contains("https://"))
        #expect(html.utf8.count < 24_000)
    }

    @Test func announcesStatusAndGuardsFailureCases() {
        let html = PhoneLinkPage.html(token: token)
        for needle in [
            "id=\"msg\" role=\"status\" aria-live=\"polite\"",   // VoiceOver nghe được trạng thái gửi
            "MAX=40*1024*1024", "job.f.size>MAX",               // ảnh quá giới hạn của Mac không gửi đi rồi hỏng
            "if(status===403)$(\"join\").hidden=true;",         // mã QR cũ: không để nút Bắt đầu hỏng
            "!e.isComposing", "if(b.disabled)return;",          // Enter không vào phiên hai lần
            "@media (max-height:700px)",                        // màn thấp: nút chụp không bị đẩy khuất
            "AbortController",                                  // mất mạng giữa chừng không treo mãi
            "s.message&&!failed&&s.message!==muted",            // /state không xóa lời báo lỗi
            "queue=failed.concat(queue)",                       // chụp tiếp khi đang lỗi giữ ảnh chưa gửi
            "Mac đã nhận ảnh này."                              // Gửi lại không tạo trang trùng
        ] {
            #expect(html.contains(needle), "thiếu \(needle)")
        }
    }

    @Test func withoutTokenOnlyAsksToScan() {
        let html = PhoneLinkPage.html(token: nil)
        #expect(!html.contains("/upload"))
        #expect(!html.contains("<script"))
        #expect(html.contains("Quét mã QR trên màn hình Mac để bắt đầu."))
    }

    @Test func escapesHostileTokens() {
        let html = PhoneLinkPage.html(token: "a\"</script><b>'\\\n")
        #expect(!html.contains("</script><b>"))
        #expect(html.components(separatedBy: "</script>").count == 2)
        #expect(PhoneLinkPage.jsString("a\"</script>\\\n") == "\"a\\\"\\u003c/script\\u003e\\\\\\u000a\"")
    }
}

@Suite struct QRCodeTests {
    @Test func hasTheRequestedSide() throws {
        let image = try #require(QRCode.image("http://192.168.1.5:8787/?t=abc", side: 300))
        #expect(image.width == 300 && image.height == 300)
    }

    @Test func emptyTextHasNoImage() { #expect(QRCode.image("", side: 300) == nil) }

    @Test func isBlackOnWhite() throws {
        let image = try #require(QRCode.image("http://192.168.1.5:8787/?t=abc", side: 200))
        let gray = try #require(CGContext(data: nil, width: 200, height: 200, bitsPerComponent: 8, bytesPerRow: 200,
                                          space: CGColorSpaceCreateDeviceGray(), bitmapInfo: CGImageAlphaInfo.none.rawValue))
        gray.draw(image, in: CGRect(x: 0, y: 0, width: 200, height: 200))
        let pixels = try #require(gray.data).bindMemory(to: UInt8.self, capacity: 200 * 200)
        let values = Set((0..<(200 * 200)).map { pixels[$0] })
        #expect(values == [0, 255])
        #expect(pixels[0] == 255)    // góc là lề trắng
    }
}
