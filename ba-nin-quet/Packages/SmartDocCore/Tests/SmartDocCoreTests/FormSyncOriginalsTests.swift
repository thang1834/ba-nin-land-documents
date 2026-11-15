import Foundation
import Testing
@testable import SmartDocCore

/// Lô quét: hồ sơ đã khớp với Mac thì iPhone bỏ ảnh toàn khung (chỉ để cắt lại), Mac giữ. Sổ ghi của lô không đổi, nên
/// đồng bộ không coi đó là một lần sửa và không gỡ gì trên Mac. Mọi dữ liệu là hư cấu (`LandFormLot`).
extension FormSyncTests {
    /// Hồ sơ GCN của `scanLot`: một trang đã cắt, kèm ảnh toàn khung.
    private static func cropped(_ store: BatchStore, _ lot: UUID) async throws -> (caseID: UUID, page: PageRecord) {
        let record = try #require(try await store.batch(lot).cases.first { !$0.gcnPages.isEmpty })
        return (record.id, try #require(record.gcnPages.first))
    }

    private static func has(_ store: BatchStore, _ lot: UUID, _ name: String) -> Bool {
        FileManager.default.fileExists(atPath: store.syncPagesDir(lot).appendingPathComponent(name).path)
    }

    @Test("Hồ sơ quét đã lên Mac: iPhone bỏ ảnh toàn khung, Mac giữ, sổ ghi hai bên không đổi")
    @MainActor
    func phoneReleasesOriginalsOnceTheMacHasThem() async throws {
        let pair = try Pair()
        let scan = try await Self.scanLot(in: pair.phone, name: "15.11.26")
        let (_, page) = try await Self.cropped(pair.phone, scan.id)
        let original = try #require(page.originalFile)
        #expect(Self.has(pair.phone, scan.id, original), "Chưa đồng bộ thì iPhone giữ đủ để cắt lại")

        let report = try await pair.sync()
        #expect(report.releasedOriginals == 1)
        #expect(!Self.has(pair.phone, scan.id, original))
        #expect(Self.has(pair.phone, scan.id, page.file), "Trang đã cắt là bản chính, không đụng tới")
        #expect(Self.has(pair.mac, scan.id, original) && Self.has(pair.mac, scan.id, page.file))
        #expect(try await pair.phone.batch(scan.id).cases == scan.cases, "Sổ ghi trên iPhone vẫn nhắc ảnh toàn khung")
        #expect(try await pair.mac.batch(scan.id).cases == scan.cases)
        #expect(await pair.phone.releasedOriginals(batchID: scan.id) == [original])
        #expect(await pair.mac.releasedOriginals(batchID: scan.id).isEmpty)
        #expect(await pair.phone.originalURL(batchID: scan.id, page: page) == nil)
        #expect(await pair.phone.baseURL(batchID: scan.id, page: page).lastPathComponent == page.file)

        // Lần sau không còn gì để làm, và Mac không thấy thay đổi nào.
        let again = try await pair.sync()
        #expect(again.isEmpty && again.releasedOriginals == 0)
        #expect(Self.has(pair.mac, scan.id, original))
    }

    @Test("Hai máy đã khớp từ trước (bản app cũ): lần đồng bộ không có gì đổi vẫn bỏ ảnh toàn khung trên iPhone")
    @MainActor
    func originalsAreReleasedEvenWhenNothingChanged() async throws {
        let pair = try Pair()
        let scan = try await Self.scanLot(in: pair.phone, name: "15.11.26")
        let (_, page) = try await Self.cropped(pair.phone, scan.id)
        let original = try #require(page.originalFile)
        _ = try await pair.sync()
        // Như máy vừa cập nhật app: hai bên khớp, ảnh toàn khung còn trên iPhone.
        try FileManager.default.copyItem(at: pair.mac.syncPagesDir(scan.id).appendingPathComponent(original),
                                         to: pair.phone.syncPagesDir(scan.id).appendingPathComponent(original))
        let report = try await pair.sync()
        #expect(report.isEmpty && report.releasedOriginals == 1)
        #expect(!Self.has(pair.phone, scan.id, original))
    }

    @Test("Lô quét của Mac về iPhone: không tải ảnh toàn khung, trang vẫn đủ")
    @MainActor
    func scanLotsFromTheMacArriveWithoutOriginals() async throws {
        let pair = try Pair()
        let scan = try await Self.scanLot(in: pair.mac, name: "15.11.26")
        let (_, page) = try await Self.cropped(pair.mac, scan.id)
        let original = try #require(page.originalFile)
        let report = try await pair.sync()
        #expect(report.changedHere == [scan.id] && report.releasedOriginals == 0)
        let phone = try await pair.phone.batch(scan.id)
        #expect(phone.cases == scan.cases)
        #expect(await Self.filesPresent(pair.phone, phone, originals: false))
        #expect(!Self.has(pair.phone, scan.id, original))
        #expect(await pair.phone.releasedOriginals(batchID: scan.id) == [original])
        #expect(Self.has(pair.mac, scan.id, original))
        #expect(try await pair.sync().isEmpty)
    }

    @Test("Hồ sơ vừa sửa trên iPhone, chưa gửi đi: ảnh toàn khung ở lại tới khi Mac nhận")
    @MainActor
    func originalsOfUnsentChangesStay() async throws {
        let pair = try Pair()
        let scan = try await Self.scanLot(in: pair.phone, name: "15.11.26")
        let (caseID, page) = try await Self.cropped(pair.phone, scan.id)
        let original = try #require(page.originalFile)
        // Kho biết Mac có hồ sơ nào: hồ sơ không nằm trong danh sách thì không bỏ.
        let revision = try await pair.phone.batch(scan.id).revision
        #expect(try await pair.phone.releaseOriginals(batchID: scan.id, cases: [], expectedRevision: revision) == 0)
        #expect(Self.has(pair.phone, scan.id, original))
        // Lô đã đổi từ lúc đọc ra thì không đụng gì.
        await #expect(throws: FormSyncError.self) {
            try await pair.phone.releaseOriginals(batchID: scan.id, cases: [caseID], expectedRevision: revision - 1)
        }
        #expect(Self.has(pair.phone, scan.id, original))
    }

    @Test("Sau khi bỏ ảnh toàn khung: Mac sửa thì iPhone nhận, iPhone sửa thì Mac nhận, Mac vẫn giữ ảnh toàn khung")
    @MainActor
    func editsStillFlowBothWaysAfterTheRelease() async throws {
        let pair = try Pair()
        let scan = try await Self.scanLot(in: pair.phone, name: "15.11.26")
        let (caseID, page) = try await Self.cropped(pair.phone, scan.id)
        let original = try #require(page.originalFile)
        _ = try await pair.sync()

        _ = try await pair.mac.setSerial(batchID: scan.id, caseID: caseID, serial: Serial("AB 123456"), status: .confirmed)
        var report = try await pair.sync()
        #expect(report.changedHere == [scan.id])
        #expect(try await pair.phone.batch(scan.id).cases.first { $0.id == caseID }?.serial == Serial("AB 123456"))
        #expect(!Self.has(pair.phone, scan.id, original), "Không tải lại ảnh toàn khung")

        _ = try await pair.phone.setSerial(batchID: scan.id, caseID: caseID, serial: Serial("AB 654321"), status: .confirmed)
        report = try await pair.sync()
        #expect(report.changedThere == 1)
        let mac = try #require(try await pair.mac.batch(scan.id).cases.first { $0.id == caseID })
        #expect(mac.serial == Serial("AB 654321"))
        #expect(mac.gcnPages.first?.originalFile == original)
        #expect(Self.has(pair.mac, scan.id, original))
        #expect(await pair.phone.releasedOriginals(batchID: scan.id) == [original])
    }

    @Test("iPhone cắt lại trên trang đang có: Mac nhận bản cắt mới và vẫn giữ ảnh toàn khung")
    @MainActor
    func recroppingOnThePhoneKeepsTheOriginalOnTheMac() async throws {
        let pair = try Pair()
        let scan = try await Self.scanLot(in: pair.phone, name: "15.11.26")
        let (caseID, page) = try await Self.cropped(pair.phone, scan.id)
        let original = try #require(page.originalFile)
        _ = try await pair.sync()

        _ = try await pair.phone.recropPage(batchID: scan.id, caseID: caseID, kind: .gcn, pageID: page.id, basedOn: page.file,
                                            image: LandFormLot.page(width: 300, height: 400, gray: 0.6))
        let (_, recropped) = try await Self.cropped(pair.phone, scan.id)
        #expect(recropped.file != page.file && recropped.originalFile == original)
        _ = try await pair.sync()
        let (_, mac) = try await Self.cropped(pair.mac, scan.id)
        #expect(mac == recropped)
        #expect(Self.has(pair.mac, scan.id, original) && Self.has(pair.mac, scan.id, recropped.file))
    }

    @Test("Về ảnh gốc trên iPhone khi ảnh chỉ còn trên Mac: báo rõ, không đổi gì")
    @MainActor
    func restoringOnThePhoneSaysTheOriginalIsOnTheMac() async throws {
        let pair = try Pair()
        let scan = try await Self.scanLot(in: pair.phone, name: "15.11.26")
        let (caseID, page) = try await Self.cropped(pair.phone, scan.id)
        _ = try await pair.sync()
        await #expect(throws: SmartDocError.originalOnMac) {
            try await pair.phone.restoreOriginal(batchID: scan.id, caseID: caseID, kind: .gcn, pageID: page.id)
        }
        #expect(try await pair.phone.batch(scan.id).cases == scan.cases)
    }

    @Test("Mac đưa trang về ảnh gốc: file đó thành trang, iPhone tải lại")
    @MainActor
    func restoringOnTheMacBringsTheFileBackToThePhone() async throws {
        let pair = try Pair()
        let scan = try await Self.scanLot(in: pair.phone, name: "15.11.26")
        let (caseID, page) = try await Self.cropped(pair.phone, scan.id)
        let original = try #require(page.originalFile)
        _ = try await pair.sync()
        #expect(!Self.has(pair.phone, scan.id, original))

        _ = try await pair.mac.restoreOriginal(batchID: scan.id, caseID: caseID, kind: .gcn, pageID: page.id)
        _ = try await pair.sync()
        let (_, now) = try await Self.cropped(pair.phone, scan.id)
        #expect(now.file == original && now.originalFile == nil)
        #expect(Self.has(pair.phone, scan.id, original), "Trang phải có file của nó")
        #expect(await pair.phone.releasedOriginals(batchID: scan.id).isEmpty)
    }

    @Test("Mac đã xóa hồ sơ, iPhone sửa nó sau đó: không kẹt vì thiếu ảnh toàn khung")
    @MainActor
    func aCaseTheMacDeletedGoesBackWithoutItsOriginal() async throws {
        let pair = try Pair()
        let scan = try await Self.scanLot(in: pair.phone, name: "15.11.26")
        let (caseID, page) = try await Self.cropped(pair.phone, scan.id)
        _ = try await pair.sync()

        _ = try await pair.mac.deleteCase(batchID: scan.id, caseID: caseID)
        _ = try await pair.phone.setSerial(batchID: scan.id, caseID: caseID, serial: Serial("AB 123456"), status: .confirmed)
        _ = try await pair.sync()
        let (_, mac) = try await Self.cropped(pair.mac, scan.id)
        #expect(mac.file == page.file && mac.originalFile == nil, "Không máy nào còn ảnh toàn khung")
        #expect(Self.has(pair.mac, scan.id, page.file))
        #expect(try await pair.phone.batch(scan.id).cases == pair.mac.batch(scan.id).cases)
        #expect(await pair.phone.releasedOriginals(batchID: scan.id).isEmpty)
        #expect(try await pair.sync().isEmpty)
    }

    @Test("Ảnh toàn khung đang mở trong khung Cắt lại thì chưa bỏ")
    @MainActor
    func anOriginalInUseIsKept() async throws {
        let pair = try Pair()
        let scan = try await Self.scanLot(in: pair.phone, name: "15.11.26")
        let (_, page) = try await Self.cropped(pair.phone, scan.id)
        let original = try #require(page.originalFile)
        await pair.phone.holdOriginal(original)
        #expect(try await pair.sync().releasedOriginals == 0)
        #expect(Self.has(pair.phone, scan.id, original))
        await pair.phone.endHold(original)
        #expect(try await pair.sync().releasedOriginals == 1)
        #expect(!Self.has(pair.phone, scan.id, original))
    }

    @Test("Lô đơn giữ nguyên ảnh toàn khung trên iPhone")
    @MainActor
    func formLotsKeepTheirOriginals() async throws {
        let pair = try Pair()
        let (lot, _) = try await Self.lot(in: pair.phone, people: ["Người Mẫu"])
        let names = try await pair.phone.batch(lot.id).cases.flatMap(\.originalFiles)
        #expect(!names.isEmpty)
        #expect(try await pair.sync().releasedOriginals == 0)
        _ = try await pair.sync()
        #expect(names.allSatisfy { Self.has(pair.phone, lot.id, $0) })
    }

    @Test("Chuyển hồ sơ sang lô khác sau khi bỏ ảnh toàn khung: không báo thiếu file, tên đi theo sang lô đích")
    @MainActor
    func movingACaseCarriesItsReleasedOriginal() async throws {
        let pair = try Pair()
        let scan = try await Self.scanLot(in: pair.phone, name: "15.11.26")
        let other = try await pair.phone.createBatch(name: "15.11.26-2")
        let (caseID, page) = try await Self.cropped(pair.phone, scan.id)
        let original = try #require(page.originalFile)
        _ = try await pair.sync()

        let moved = try await pair.phone.moveCases(fromBatch: scan.id, caseIDs: [caseID], toBatch: other.id)
        #expect(moved.target.cases.first?.gcnPages.first == page)
        #expect(Self.has(pair.phone, other.id, page.file))
        #expect(await pair.phone.releasedOriginals(batchID: other.id) == [original])
        #expect(await pair.phone.releasedOriginals(batchID: scan.id).isEmpty)
        // Đồng bộ tiếp không kẹt; Mac vẫn giữ hồ sơ cũ đủ ảnh toàn khung ở lô ban đầu.
        _ = try await pair.sync()
        #expect(Self.has(pair.mac, scan.id, original))
        #expect(Self.has(pair.mac, other.id, page.file))
    }
}
