import CoreGraphics
import Foundation
import ImageIO
import Testing
import UniformTypeIdentifiers
@testable import SmartDocCore

@Suite struct PhoneVerdictTests {
    @Test func croppedGCNWithEnoughPixelsIsOK() {
        let verdict = PhoneVerdict.make(crop: .cropped, width: 2000, height: 1500, kind: .gcn)
        #expect(verdict.level == "ok")
        #expect(verdict.text.contains("Đã cắt theo giấy"))
        // Dấu phẩy thập phân kiểu Việt.
        #expect(verdict.text.contains("3,0 MP"))
    }

    @Test func croppedGCNBelowTheFloorWarns() {
        // 1,0 MP dưới mức 2,0 MP của GCN.
        let verdict = PhoneVerdict.make(crop: .cropped, width: 1000, height: 1000, kind: .gcn)
        #expect(verdict.level == "warn")
        #expect(verdict.text.contains("Còn 1,0 MP"))
    }

    @Test func croppedGTUsesItsOwnFloor() {
        // 0,7 MP đủ cho GT (mức 0,5) dù sẽ là cảnh báo nếu là GCN.
        let verdict = PhoneVerdict.make(crop: .cropped, width: 1000, height: 700, kind: .gt)
        #expect(verdict.level == "ok")
    }

    @Test func keptWholeWithoutEdgesWarns() {
        let verdict = PhoneVerdict.make(crop: .keptWhole(.noEdges), width: 3000, height: 2000, kind: .gcn)
        #expect(verdict.level == "warn")
        #expect(verdict.text == CropKeepReason.noEdges.message)
    }

    @Test func keptWholeBecausePaperFillsTheFrameIsOK() {
        let verdict = PhoneVerdict.make(crop: .keptWhole(.fillsFrame), width: 3000, height: 2000, kind: .gcn)
        #expect(verdict.level == "ok")
        #expect(verdict.text == CropKeepReason.fillsFrame.message)
    }

    @Test func noCropInfoIsJustSaved() {
        let verdict = PhoneVerdict.make(crop: nil, width: 2000, height: 1500, kind: .gt)
        #expect(verdict.level == "ok")
        #expect(verdict.text.contains("Đã lưu"))
    }
}

@Suite struct PhoneLinkRouterV2Tests {
    private let token = "tok"

    private func route(_ method: String, _ path: String, _ query: [String: String]) -> PhoneLinkRoute {
        PhoneLinkRouter.route(HTTPRequest(method: method, path: path, query: query), token: token)
    }

    @Test func thumbNeedsLaneAndPage() {
        #expect(route("GET", "/thumb", ["t": "tok", "lane": "ab", "page": "X"]) == .thumb(lane: "ab", page: "X"))
        let missing = route("GET", "/thumb", ["t": "tok", "lane": "ab"])
        guard case .badRequest = missing else {
            Issue.record("Thiếu page phải là badRequest, nhận \(missing)")
            return
        }
    }

    @Test func thumbIsGETOnly() {
        #expect(route("POST", "/thumb", ["t": "tok", "lane": "ab", "page": "X"]) == .methodNotAllowed)
    }

    @Test func thumbWithWrongTokenIsForbidden() {
        #expect(route("GET", "/thumb", ["t": "nope", "lane": "ab", "page": "X"]) == .forbidden)
    }

    @Test func retakeArmsOrCancels() {
        #expect(route("POST", "/retake", ["t": "tok", "lane": "ab"]) == .retake(lane: "ab", cancel: false))
        #expect(route("POST", "/retake", ["t": "tok", "lane": "ab", "cancel": "1"]) == .retake(lane: "ab", cancel: true))
    }

    @Test func deleteIsPOSTOnly() {
        #expect(route("POST", "/delete", ["t": "tok", "lane": "ab", "page": "X"]) == .delete(lane: "ab", page: "X"))
        #expect(route("GET", "/delete", ["t": "tok", "lane": "ab", "page": "X"]) == .methodNotAllowed)
    }
}

/// Ảnh thử vẽ bằng CoreGraphics: giấy sáng có khối tối, để làm rõ có việc mà làm.
enum TestImages {
    static func jpegFile(width: Int, height: Int, rotatedEXIF: Bool = false) throws -> URL {
        let space = CGColorSpace(name: CGColorSpace.sRGB)!
        guard let ctx = CGContext(data: nil, width: width, height: height, bitsPerComponent: 8, bytesPerRow: 0,
                                  space: space, bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue) else {
            throw CocoaError(.fileWriteUnknown)
        }
        ctx.setFillColor(CGColor(srgbRed: 0.86, green: 0.84, blue: 0.80, alpha: 1))
        ctx.fill(CGRect(x: 0, y: 0, width: width, height: height))
        ctx.setFillColor(CGColor(srgbRed: 0.15, green: 0.15, blue: 0.2, alpha: 1))
        ctx.fill(CGRect(x: width / 5, y: height / 3, width: width / 2, height: height / 6))
        guard let image = ctx.makeImage() else { throw CocoaError(.fileWriteUnknown) }

        let dir = FileManager.default.temporaryDirectory.appendingPathComponent("PhoneLinkV2-\(UUID().uuidString)")
        try FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        let url = dir.appendingPathComponent("page.jpg")
        guard let dest = CGImageDestinationCreateWithURL(url as CFURL, UTType.jpeg.identifier as CFString, 1, nil) else {
            throw CocoaError(.fileWriteUnknown)
        }
        var props: [CFString: Any] = [kCGImageDestinationLossyCompressionQuality: 0.9]
        // Hướng 6: điện thoại cầm dọc, điểm ảnh lưu nằm ngang; khi hiển thị phải quay 90°.
        if rotatedEXIF { props[kCGImagePropertyOrientation] = 6 }
        CGImageDestinationAddImage(dest, image, props as CFDictionary)
        guard CGImageDestinationFinalize(dest) else { throw CocoaError(.fileWriteUnknown) }
        return url
    }
}

@Suite struct PhoneLinkThumbnailTests {
    private func decoded(_ data: Data?) throws -> CGImage {
        let data = try #require(data)
        return try #require(ImageTools.decode(data, maxEdge: 10_000))
    }

    @Test func shrinksToMaxEdgeKeepingAspect() throws {
        let url = try TestImages.jpegFile(width: 2000, height: 1400)
        let data = PhoneLinkThumbnail.jpeg(fileURL: url, rotation: 0, enhancement: nil)
        let image = try decoded(data)
        #expect(image.width <= 640 && image.height <= 640)
        #expect(max(image.width, image.height) == 640)
        // 10:7 giữ được trong ±1 px.
        #expect(abs(image.height - image.width * 7 / 10) <= 1)
        // Đủ nhẹ để gửi qua Wi-Fi yếu.
        #expect(try #require(data).count < 200_000)
    }

    @Test func rotationSwapsAspect() throws {
        let url = try TestImages.jpegFile(width: 2000, height: 1400)
        let image = try decoded(PhoneLinkThumbnail.jpeg(fileURL: url, rotation: 90, enhancement: nil))
        #expect(image.width < image.height)
        #expect(max(image.width, image.height) <= 640)
    }

    @Test func exifOrientationIsApplied() throws {
        // File chụp dọc từ iPhone: điểm ảnh ngang nhưng phải hiện dọc.
        let url = try TestImages.jpegFile(width: 2000, height: 1400, rotatedEXIF: true)
        let image = try decoded(PhoneLinkThumbnail.jpeg(fileURL: url, rotation: 0, enhancement: nil))
        #expect(image.width < image.height)
    }

    @Test func enhancementStillDecodes() throws {
        let url = try TestImages.jpegFile(width: 2000, height: 1400)
        let image = try decoded(PhoneLinkThumbnail.jpeg(fileURL: url, rotation: 0, enhancement: .color1))
        #expect(max(image.width, image.height) <= 640)
    }

    @Test func missingFileGivesNil() {
        let url = FileManager.default.temporaryDirectory.appendingPathComponent("khong-co-\(UUID().uuidString).jpg")
        #expect(PhoneLinkThumbnail.jpeg(fileURL: url, rotation: 0, enhancement: nil) == nil)
    }
}

@Suite struct PhoneLinkBoardV2Tests {
    private func page(_ kind: DocumentKind = .gcn, number: Int = 1, id: UUID = UUID()) -> PhonePageInfo {
        PhonePageInfo(id: id, kind: kind, number: number, level: "ok", verdict: "x",
                      thumb: "/thumb?t=tok&lane=ab&page=\(id.uuidString)&v=1")
    }

    /// Một máy đã lưu một trang GCN vào hồ sơ mới.
    private func savedBoard() -> (board: PhoneLinkBoard, lane: String, batch: UUID, caseID: UUID, page: PhonePageInfo) {
        var board = PhoneLinkBoard()
        let lane = board.join(name: "Lan").id
        let batch = UUID(), caseID = UUID()
        let saved = page()
        board.didSave(lane, target: .newCase(batchID: batch), caseID: caseID, pageCount: 1, serial: nil,
                      autoSorted: nil, page: saved)
        return (board, lane, batch, caseID, saved)
    }

    @Test func armRetakeNeedsAPage() {
        var board = PhoneLinkBoard()
        let lane = board.join(name: nil).id
        let armed = board.armRetake(lane)
        #expect(armed == false)
        #expect(board.lane(lane)?.retake == false)
    }

    @Test func didSaveKeepsThePage() {
        let s = savedBoard()
        let lane = s.board.lane(s.lane)
        #expect(lane?.page == s.page)
        #expect(lane?.snapshot.page == s.page)
        #expect(lane?.snapshot.retake == false)
    }

    @Test func armRetakeSaysWhichPage() {
        var s = savedBoard()
        let armed = s.board.armRetake(s.lane)
        #expect(armed)
        let lane = s.board.lane(s.lane)
        #expect(lane?.retake == true)
        #expect(lane?.message.contains("Chụp lại trang 1 của GCN") == true)
    }

    @Test func armedTargetReplacesThePageWhateverButtonWasPressed() {
        var s = savedBoard()
        s.board.armRetake(s.lane)
        // Nút GT và lô khác đều bị bỏ qua: loại theo trang, lô theo máy.
        let target = s.board.target(for: s.lane, kind: .gt, batchID: UUID())
        #expect(target == .recapture(batchID: s.batch, caseID: s.caseID, kind: .gcn, pageID: s.page.id, expectedPage: nil))
    }

    @Test func recaptureSaveReplacesWithoutCounting() throws {
        var s = savedBoard()
        s.board.armRetake(s.lane)
        let before = try #require(s.board.lane(s.lane))
        let target = try #require(s.board.target(for: s.lane, kind: .gcn, batchID: s.batch))
        let replaced = page(number: 1, id: s.page.id)
        s.board.didSave(s.lane, target: target, caseID: s.caseID, pageCount: 1, serial: nil, autoSorted: nil,
                        page: replaced)
        let after = try #require(s.board.lane(s.lane))
        #expect(after.caseCount == before.caseCount)
        #expect(after.gcnCount == before.gcnCount)
        #expect(after.gtCount == before.gtCount)
        #expect(after.page == replaced)
        #expect(after.retake == false)
        #expect(after.message.contains("Đã thay trang"))
    }

    @Test func cancelRetakeClearsIt() {
        var s = savedBoard()
        s.board.armRetake(s.lane)
        s.board.cancelRetake(s.lane)
        #expect(s.board.lane(s.lane)?.retake == false)
        // Trang vẫn còn để chụp lại sau.
        #expect(s.board.lane(s.lane)?.page == s.page)
    }

    @Test func didDeleteDropsThePage() {
        var s = savedBoard()
        s.board.didDelete(s.lane, pageCount: 0)
        let lane = s.board.lane(s.lane)
        #expect(lane?.gcnCount == 0)
        #expect(lane?.page == nil)
        #expect(lane?.message.contains("Đã bỏ trang 1 của GCN") == true)
    }

    @Test func startNewCaseForgetsThePage() {
        var s = savedBoard()
        s.board.armRetake(s.lane)
        s.board.startNewCase(s.lane)
        #expect(s.board.lane(s.lane)?.page == nil)
        #expect(s.board.lane(s.lane)?.retake == false)
    }

    @Test func snapshotRoundTripsWithPageAndRetake() throws {
        var s = savedBoard()
        s.board.armRetake(s.lane)
        let snapshot = try #require(s.board.lane(s.lane)?.snapshot)
        #expect(snapshot.retake)
        let data = try JSONEncoder().encode(snapshot)
        let back = try JSONDecoder().decode(PhoneLaneSnapshot.self, from: data)
        #expect(back == snapshot)
        #expect(back.page == s.page)
        // Điện thoại đọc kind dạng "GCN".
        let json = String(decoding: data, as: UTF8.self)
        #expect(json.contains("\"kind\":\"GCN\""))
    }
}
