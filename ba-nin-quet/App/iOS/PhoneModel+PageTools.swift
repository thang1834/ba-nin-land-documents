import Foundation
import SmartDocCore
import UIKit

/// Ảnh để cắt lại một trang, đã xoay đúng như đang xem: ảnh toàn khung, hay chính trang đang có khi trang chưa cắt hoặc
/// ảnh toàn khung đã bỏ khỏi iPhone (Mac giữ, `BatchStore.releaseOriginals`).
struct PageCropFrame {
    let image: UIImage
    /// File đã mở ra `image`. Dò mép và cắt phải dùng đúng file này: tứ giác tính trên ảnh nào thì cắt trên ảnh đó.
    let base: URL
    /// `base` là ảnh toàn khung của một trang đã cắt, nên còn quay về ảnh gốc được.
    let hasOriginal: Bool
}

/// Kết quả dò mép trên ảnh toàn khung, đổi sang hướng đang xem.
struct PageCropDetection {
    /// Có giá trị khi app đủ chắc để tự cắt.
    let quad: CropQuad?
    /// Chỗ bắt đầu khi app không dám tự cắt.
    let suggestion: CropQuad?
    let reason: CropKeepReason?

    /// Bốn góc để bắt đầu chỉnh: mép nhận được, gợi ý, hoặc cả khung.
    var start: CropQuad { quad ?? suggestion ?? .inset(0) }
}

/// Công cụ sửa từng trang như bản Mac: cắt lại bốn góc, về ảnh gốc, kiểu làm rõ. Lần ghi đi qua chuỗi sửa của
/// `PhoneModel` (`edit`), nên đi đúng thứ tự với xoay, xóa trang; bìa GCN đổi thì đọc lại số seri ngay trong lượt nhận
/// bản mới.
extension PhoneModel {
    /// Cạnh dài của ảnh hiện trong khung cắt: đủ nét cho kính lúp phóng 2,5 lần mà không giữ cả ảnh 27 MP trong bộ nhớ.
    nonisolated static let cropFramePixel: CGFloat = 3000

    /// Ảnh toàn khung (ảnh gốc nếu trang đã cắt và ảnh còn trên máy, nếu không là chính trang) xoay đúng như đang xem. Nil
    /// khi không mở được. Giữ ảnh toàn khung lại tới `endCropFrame`, để đồng bộ không bỏ nó trong lúc đang cắt.
    func cropFrame(batchID: UUID, page: PageRecord) async -> PageCropFrame? {
        if let name = page.originalFile { await store.holdOriginal(name) }
        let original = await store.originalURL(batchID: batchID, page: page)
        let url = await store.baseURL(batchID: batchID, page: page)
        let rotation = page.rotation
        return await Task.detached(priority: .userInitiated) {
            guard let image = ImageTools.loadImage(url: url, maxEdge: Self.cropFramePixel),
                  let shown = ImageTools.rotated(image, degrees: rotation) else { return nil }
            return PageCropFrame(image: UIImage(cgImage: shown), base: url, hasOriginal: original != nil)
        }.value
    }

    /// Khung cắt đã đóng: thôi giữ ảnh toàn khung của trang.
    func endCropFrame(page: PageRecord) {
        guard let name = page.originalFile else { return }
        let store = store
        Task { await store.endHold(name) }
    }

    /// Dò mép trên ảnh toàn khung đúng cỡ như lúc chụp (`ScanImport.phoneDecodeEdge`) và chưa xoay, như đường chụp, rồi
    /// đổi tứ giác sang hướng đang xem. Chậm vài giây với ảnh lớn: khung cắt hiện ảnh trước, góc nhảy tới mép khi dò xong.
    func detectCrop(frame: PageCropFrame, page: PageRecord) async -> PageCropDetection? {
        let url = frame.base
        let rotation = page.rotation
        return await Task.detached(priority: .userInitiated) {
            guard let image = ImageTools.loadImage(url: url, maxEdge: ScanImport.phoneDecodeEdge) else { return nil }
            let analysis = DocumentCrop.analyze(image)
            return PageCropDetection(quad: analysis.quad?.rotated(clockwise: rotation),
                                     suggestion: analysis.suggestion?.rotated(clockwise: rotation),
                                     reason: analysis.reason)
        }.value
    }

    /// Cắt lại theo `quad` tính trên ảnh đang xem (`frame`). Ảnh cắt lưu theo chiều gốc, độ xoay và làm rõ của trang giữ
    /// nguyên. Trả false khi không cắt được (lỗi đã báo), ví dụ trang đã đổi từ lúc mở khung cắt.
    func recrop(batchID: UUID, caseID: UUID, kind: DocumentKind, page: PageRecord, frame: PageCropFrame, quad: CropQuad) async -> Bool {
        let hold = BackgroundHold("Cắt lại trang")
        defer { hold.end() }
        let url = frame.base
        let base = quad.rotated(clockwise: 360 - page.rotation)
        let image: PagePayload
        do {
            image = try await Task.detached(priority: .userInitiated) {
                try ScanImport.recropped(base: url, quad: base)
            }.value
        } catch {
            show(error)
            return false
        }
        return await pageEdit(batchID: batchID, caseID: caseID) { store in
            try await store.recropPage(batchID: batchID, caseID: caseID, kind: kind, pageID: page.id,
                                       basedOn: page.file, image: image)
        }.value
    }

    /// Bỏ phần đã cắt: trang về ảnh toàn khung.
    func restoreOriginal(batchID: UUID, caseID: UUID, kind: DocumentKind, page: PageRecord) async -> Bool {
        await pageEdit(batchID: batchID, caseID: caseID) { store in
            try await store.restoreOriginal(batchID: batchID, caseID: caseID, kind: kind, pageID: page.id)
        }.value
    }

    /// Một lần sửa trả `ScanCommit`: bìa GCN đổi mà hồ sơ chờ đọc thì đọc lại ngay trong lượt nhận bản mới, như chụp lại.
    private func pageEdit(batchID: UUID, caseID: UUID,
                          _ change: @escaping (BatchStore) async throws -> ScanCommit) -> Task<Bool, Never> {
        var reads = false
        return edit({ store in
            let result = try await change(store)
            reads = result.needsReading
            return result.batch
        }, then: { [weak self] _ in
            if reads { self?.startReading(batchID: batchID, caseID: caseID) }
        })
    }
}

/// Ảnh gốc của trang (toàn khung, chưa làm rõ, đúng chiều xoay) để so với trang đang xem. Dựng ngoài luồng chính, giữ
/// trong bộ nhớ đệm riêng như `PageImageLoader`.
@MainActor
enum PageOriginalImage {
    private static let cache: NSCache<NSString, UIImage> = {
        let cache = NSCache<NSString, UIImage>()
        cache.totalCostLimit = 64 * 1024 * 1024
        return cache
    }()

    static func key(batchID: UUID, page: PageRecord, maxPixel: CGFloat) -> String {
        "\(batchID.uuidString)|\(page.originalFile ?? page.file)|\(page.rotation)|\(Int(maxPixel.rounded()))"
    }

    static func cached(batchID: UUID, page: PageRecord, maxPixel: CGFloat) -> UIImage? {
        cache.object(forKey: key(batchID: batchID, page: page, maxPixel: maxPixel) as NSString)
    }

    static func image(batchID: UUID, page: PageRecord, maxPixel: CGFloat) async -> UIImage? {
        let key = key(batchID: batchID, page: page, maxPixel: maxPixel)
        if let hit = cache.object(forKey: key as NSString) { return hit }
        let url = await PhoneModel.shared.store.baseURL(batchID: batchID, page: page)
        let rotation = page.rotation
        let rendered = await Task.detached(priority: .userInitiated) {
            PageImageLoader.render(url: url, rotation: rotation, enhancement: nil, maxPixel: maxPixel)
        }.value
        guard let rendered else { return nil }
        let image = UIImage(cgImage: rendered)
        cache.setObject(image, forKey: key as NSString, cost: rendered.bytesPerRow * rendered.height)
        return image
    }
}
