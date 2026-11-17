import Foundation
import Testing
@testable import SmartDocCore

/// Gửi file trang lên Mac mà đứt giữa chừng (mạng chập chờn, app xuống nền) hay bị Mac từ chối vì lô vừa đổi: lượt sau chỉ
/// gửi phần Mac chưa nhận (`GET /sync/incoming`), và một iPhone ghi xong không xóa file iPhone khác đang gửi dở vào cùng lô.
/// Dữ liệu hư cấu (`LandFormLot`).
@Suite("Đồng bộ gửi tiếp phần dở")
struct FormSyncResumeTests {
    actor Tally {
        private(set) var puts = 0
        func add() -> Int {
            puts += 1
            return puts
        }
    }

    /// Đường tới hub đếm file trang gửi lên. `cutAfter`: gửi được chừng đó file thì mạng đứt. `oldMac`: Mac bản cũ, chưa
    /// biết `/sync/incoming`.
    struct Wire: FormSyncTransport {
        let inner: FormSyncTransport
        let tally = Tally()
        var cutAfter: Int?
        var oldMac = false

        func send(_ method: String, _ path: String, query: [String: String], body: Data?) async throws
            -> (status: Int, data: Data) {
            if oldMac, path == "/sync/incoming" { return (404, Data("Không có yêu cầu này.".utf8)) }
            if method == "PUT", path == "/sync/file" {
                let sent = await tally.add()
                if let cutAfter, sent > cutAfter { throw FormSyncError.unreachable }
            }
            return try await inner.send(method, path, query: query, body: body)
        }
    }

    /// Thêm một đơn đủ GT hai mặt (một mặt có ảnh toàn khung) và chữ ký vào lô: 4 file trang.
    static func addPerson(_ store: BatchStore, lot: UUID, name: String, parcel: Int) async throws {
        let (_, id) = try await store.addFormCase(batchID: lot, form: LandFormLot.record(name: name, number: String(parcel)))
        _ = try await store.addPages(batchID: lot, caseID: id, kind: .gt,
                                     images: [LandFormLot.page(gray: 0.9), LandFormLot.page(gray: 0.7, original: true)])
        _ = try await store.setSignature(batchID: lot, caseID: id, png: LandFormLot.signature())
    }

    static func fileCount(_ batch: Batch) -> Int { batch.cases.flatMap(\.allFiles).count }

    @Test("Mạng đứt giữa lúc gửi: lượt sau chỉ gửi file Mac chưa nhận")
    @MainActor
    func resumesAfterCut() async throws {
        let pair = try FormSyncTests.Pair()
        let (lot, _) = try await FormSyncTests.lot(in: pair.phone, people: ["Một", "Hai", "Ba"])
        let total = Self.fileCount(lot)
        #expect(total == 12)

        let cut = Wire(inner: pair.transport, cutAfter: 5)
        await #expect(throws: FormSyncError.unreachable) {
            try await pair.client.sync(peer: pair.hub.device, transport: cut)
        }
        #expect(await pair.mac.syncIncomingFiles(batchID: lot.id).count == 5)
        #expect(await pair.mac.loadAll().batches.isEmpty)

        let again = Wire(inner: pair.transport)
        _ = try await pair.client.sync(peer: pair.hub.device, transport: again)
        #expect(await again.tally.puts == total - 5)
        let onMac = try await pair.mac.batch(lot.id)
        #expect(FormSyncTests.names(onMac) == ["Một", "Hai", "Ba"])
        #expect(await FormSyncTests.filesPresent(pair.mac, onMac))
        #expect(await pair.mac.syncIncomingFiles(batchID: lot.id).isEmpty)
        #expect(!FileManager.default.fileExists(atPath: pair.mac.syncIncomingDir(batchID: lot.id).path))
    }

    @Test("Mac bản cũ chưa biết /sync/incoming: iPhone gửi đủ như trước")
    @MainActor
    func oldMacGetsEverything() async throws {
        let pair = try FormSyncTests.Pair()
        let (lot, _) = try await FormSyncTests.lot(in: pair.phone, people: ["Một", "Hai"])
        await #expect(throws: FormSyncError.unreachable) {
            try await pair.client.sync(peer: pair.hub.device, transport: Wire(inner: pair.transport, cutAfter: 3, oldMac: true))
        }
        let again = Wire(inner: pair.transport, oldMac: true)
        _ = try await pair.client.sync(peer: pair.hub.device, transport: again)
        #expect(await again.tally.puts == Self.fileCount(lot))
        #expect(await FormSyncTests.filesPresent(pair.mac, try await pair.mac.batch(lot.id)))
    }

    @Test("Hai iPhone gửi vào cùng lô: máy ghi xong trước không xóa file máy kia đang gửi dở")
    @MainActor
    func twoPhonesSameLot() async throws {
        let pair = try FormSyncTests.Pair()
        let (lot, _) = try await FormSyncTests.lot(in: pair.mac, people: ["Mac"])
        let second = try BatchStore(root: LandFormLot.tempDir().appendingPathComponent("Batches"))
        let secondClient = FormSyncClient(store: second, ledgerDirectory: try LandFormLot.tempDir())
        _ = try await pair.sync()
        _ = try await secondClient.sync(peer: pair.hub.device, transport: pair.transport)

        // Máy thứ hai gửi được 2 trong 4 file thì đứt; file bỏ dở từ hôm qua cũng còn nằm trong thư mục nhận.
        try await Self.addPerson(second, lot: lot.id, name: "Máy Hai", parcel: 40)
        await #expect(throws: FormSyncError.unreachable) {
            try await secondClient.sync(peer: pair.hub.device, transport: Wire(inner: pair.transport, cutAfter: 2))
        }
        let stale = pair.mac.syncIncomingDir(batchID: lot.id).appendingPathComponent("\(UUID().uuidString).jpg")
        try Data([1, 2, 3]).write(to: stale)
        try FileManager.default.setAttributes([.modificationDate: Date().addingTimeInterval(-2 * 86400)],
                                              ofItemAtPath: stale.path)

        // Máy đầu ghi xong vào cùng lô: lô trên Mac đổi, file máy hai gửi dở vẫn còn, file bỏ dở từ hôm qua thì dọn.
        try await Self.addPerson(pair.phone, lot: lot.id, name: "Máy Một", parcel: 30)
        _ = try await pair.sync()
        let waiting = await pair.mac.syncIncomingFiles(batchID: lot.id)
        #expect(waiting.count == 2)
        #expect(waiting[stale.lastPathComponent] == nil)

        // Máy hai gộp lại theo lô mới của Mac, chỉ gửi 2 file còn thiếu.
        let again = Wire(inner: pair.transport)
        _ = try await secondClient.sync(peer: pair.hub.device, transport: again)
        #expect(await again.tally.puts == 2)
        let onMac = try await pair.mac.batch(lot.id)
        #expect(Set(FormSyncTests.names(onMac)) == ["Mac", "Máy Một", "Máy Hai"])
        #expect(await FormSyncTests.filesPresent(pair.mac, onMac))
        #expect(!FileManager.default.fileExists(atPath: pair.mac.syncIncomingDir(batchID: lot.id).path))
    }

    @Test("Mac chỉ kể file đã nhận trọn, bỏ file tạm đang ghi")
    func listsOnlyFinishedFiles() async throws {
        let store = try BatchStore(root: LandFormLot.tempDir().appendingPathComponent("Batches"))
        let id = UUID()
        try await store.receiveSyncFile(batchID: id, name: "a.jpg", data: Data(count: 7))
        try Data([1]).write(to: store.syncIncomingDir(batchID: id).appendingPathComponent(".b.jpg.tmp"))
        #expect(await store.syncIncomingFiles(batchID: id) == ["a.jpg": 7])
        #expect(await store.syncIncomingFiles(batchID: UUID()).isEmpty)
    }
}
