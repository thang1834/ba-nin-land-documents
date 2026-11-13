import Foundation
import SmartDocCore
import UIKit

/// Ảnh toàn khung của một trang để cắt lại, đã xoay đúng như đang xem.
struct PageCropFrame {
    let image: UIImage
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

    /// Ảnh toàn khung (ảnh gốc nếu trang đã cắt, nếu không là chính trang) xoay đúng như đang xem. Nil khi không mở được.
    func cropFrame(batchID: UUID, page: PageRecord) async -> PageCropFrame? {
        let url = await store.baseURL(batchID: batchID, page: page)
        let rotation = page.rotation
        return await Task.detached(priority: .userInitiated) {
            guard let image = ImageTools.loadImage(url: url, maxEdge: Self.cropFramePixel),
                  let shown = ImageTools.rotated(image, degrees: rotation) else { return nil }
            return PageCropFrame(image: UIImage(cgImage: shown))
        }.value
    }

    /// Dò mép trên ảnh toàn khung đúng cỡ như lúc chụp (`ScanImport.phoneDecodeEdge`) và chưa xoay, như đường chụp, rồi
    /// đổi tứ giác sang hướng đang xem. Chậm vài giây với ảnh lớn: khung cắt hiện ảnh trước, góc nhảy tới mép khi dò xong.
    func detectCrop(batchID: UUID, page: PageRecord) async -> PageCropDetection? {
        let url = await store.baseURL(batchID: batchID, page: page)
        let rotation = page.rotation
        return await Task.detached(priority: .userInitiated) {
            guard let image = ImageTools.loadImage(url: url, maxEdge: ScanImport.phoneDecodeEdge) else { return nil }
            let analysis = DocumentCrop.analyze(image)
            return PageCropDetection(quad: analysis.quad?.rotated(clockwise: rotation),
                                     suggestion: analysis.suggestion?.rotated(clockwise: rotation),
                                     reason: analysis.reason)
        }.value
    }

    /// Cắt lại theo `quad` tính trên ảnh đang xem. Ảnh cắt lưu theo chiều gốc, độ xoay và làm rõ của trang giữ nguyên.
    /// Trả false khi không cắt được (lỗi đã báo), ví dụ trang đã đổi từ lúc mở khung cắt.
    func recrop(batchID: UUID, caseID: UUID, kind: DocumentKind, page: PageRecord, quad: CropQuad) async -> Bool {
        let hold = BackgroundHold("Cắt lại trang")
        defer { hold.end() }
        let url = await store.baseURL(batchID: batchID, page: page)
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

    /// Đổi kiểu làm rõ (nil là tắt). Chỉ đổi lựa chọn trong sổ ghi; ảnh nhỏ và trang xem lớn dựng lại theo kiểu mới. Trang
    /// PDF có chữ thật, nét vẽ hay ghi chú thì giữ nguyên và báo lý do.
    func setEnhancement(_ value: PageEnhancement?, batchID: UUID, caseID: UUID, kind: DocumentKind, pageIDs: [UUID]) {
        var blocked: EnhanceBlock?
        edit({ store in
            let change = try await store.setEnhancement(value, batchID: batchID, caseID: caseID, kind: kind, pageIDs: pageIDs)
            blocked = change.blocked.first
            return change.batch
        }, then: { [weak self] _ in
            if let blocked { self?.say(blocked.message) }
        })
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
