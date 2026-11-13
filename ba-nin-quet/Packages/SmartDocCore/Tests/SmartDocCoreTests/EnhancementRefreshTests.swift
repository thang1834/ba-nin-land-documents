import CoreGraphics
import Foundation
import SmartDocCore
import Testing

/// Làm rõ lại cả lô theo công thức hiện tại: chỉ trang đang dùng công thức giữ màu đời trước mới đổi; trang chưa bật
/// Làm rõ, trang Trắng nền và trang đã ở công thức hiện tại giữ nguyên, cùng với file, độ xoay và tên.
@Suite struct EnhancementRefreshTests {
    private func fixtures() -> URL {
        if let directory = ProcessInfo.processInfo.environment["SMARTDOC_ENHANCE_FIXTURES"] {
            return URL(fileURLWithPath: directory)
        }
        return URL(fileURLWithPath: #filePath).deletingLastPathComponent().appendingPathComponent("Fixtures")
    }

    @Test func onlyPagesOnAnOlderColourFormulaMoveToTheCurrentOne() async throws {
        let tmp = FileManager.default.temporaryDirectory.appendingPathComponent("Enhance-Refresh-\(UUID())")
        defer { try? FileManager.default.removeItem(at: tmp) }
        let store = try BatchStore(root: tmp)
        let batch = try await store.createBatch(name: "SYNTHETIC")
        let data = try Data(contentsOf: fixtures().appendingPathComponent("desk-card-left.jpg"))
        let capture = try ScanImport.payload(fromImage: data, crop: true)

        // Hồ sơ 1: bốn trang GCN (đời trước, hiện tại, Trắng nền, chưa bật) và một trang GT ở công thức của tờ giấy.
        let first = try await store.commit(pages: [capture, capture, capture, capture], to: .newCase(batchID: batch.id))
        let gcn = try #require(first.batch.cases.first?.gcnPages.map(\.id))
        #expect(gcn.count == 4)
        _ = try await store.setEnhancement(.color3, batchID: batch.id, caseID: first.caseID, kind: .gcn, pageIDs: [gcn[0]])
        _ = try await store.setEnhancement(PageEnhancement.standard(for: .gcn), batchID: batch.id, caseID: first.caseID, kind: .gcn, pageIDs: [gcn[1]])
        _ = try await store.setEnhancement(.white1, batchID: batch.id, caseID: first.caseID, kind: .gcn, pageIDs: [gcn[2]])
        let withGT = try await store.commit(pages: [capture], to: .gt(batchID: batch.id, caseID: first.caseID))
        let gt = try #require(withGT.batch.cases.first?.gtPages.first)
        _ = try await store.setEnhancement(.color3, batchID: batch.id, caseID: first.caseID, kind: .gt, pageIDs: [gt.id])
        // Hồ sơ 2: một trang GCN ở công thức đầu tiên.
        let second = try await store.commit(pages: [capture], to: .newCase(batchID: batch.id))
        let other = try #require(second.batch.cases.first { $0.id == second.caseID }?.gcnPages.first)
        let before = try await store.setEnhancement(.color1, batchID: batch.id, caseID: second.caseID, kind: .gcn, pageIDs: [other.id])
        #expect(before.batch.olderEnhancementCount == 3, "color3 trên GCN, color3 trên GT, color1 trên GCN")
        let exported = try await store.markExported(batch.id, revision: before.batch.revision)
        #expect(!exported.changedSinceExport)

        let change = try await store.refreshEnhancement(batchID: batch.id)
        #expect(change.changed == 3 && change.blocked.isEmpty)
        #expect(change.batch.olderEnhancementCount == 0)
        #expect(change.batch.changedSinceExport, "bản xuất cũ không còn khớp: lô phải báo có thay đổi")
        let one = try #require(change.batch.cases.first { $0.id == first.caseID })
        #expect(one.gcnPages.map(\.enhancement) == [PageEnhancement.standard(for: .gcn), PageEnhancement.standard(for: .gcn), .white1, nil])
        #expect(one.gtPages.map(\.enhancement) == [PageEnhancement.standard(for: .gt)])
        let two = try #require(change.batch.cases.first { $0.id == second.caseID })
        #expect(two.gcnPages.map(\.enhancement) == [PageEnhancement.standard(for: .gcn)])
        // Chỉ đổi lựa chọn làm rõ: file trang, ảnh gốc và độ xoay giữ nguyên.
        let untouched = try #require(before.batch.cases.first { $0.id == first.caseID })
        #expect(one.gcnPages.map(\.file) == untouched.gcnPages.map(\.file))
        #expect(one.gcnPages.map(\.originalFile) == untouched.gcnPages.map(\.originalFile))
        #expect(one.gcnPages.map(\.rotation) == untouched.gcnPages.map(\.rotation))

        // Gọi lại không còn gì để đổi và không ghi thêm.
        let again = try await store.refreshEnhancement(batchID: batch.id)
        #expect(again.changed == 0 && again.batch.revision == change.batch.revision)
        // Mở lại từ đĩa vẫn thấy công thức mới.
        let reopened = try BatchStore(root: tmp)
        #expect(try await reopened.batch(batch.id).olderEnhancementCount == 0)
    }
}
