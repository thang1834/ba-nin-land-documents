import SmartDocCore
import SwiftUI
import UIKit

/// Ảnh của một trang như sẽ in: đúng chiều xoay, làm rõ nếu trang có bật, thu nhỏ theo cỡ cần xem.
///
/// File trang không bao giờ bị sửa: xoay và làm rõ áp lên bản thu nhỏ lúc xem, như bản xem trước của bản Mac
/// (`DeskView`) và ảnh gửi điện thoại (`PhoneLinkThumbnail`). PDF một trang (trang nhập từ file) được vẽ trang 1 qua
/// `ImageTools.loadImage` và cũng được làm rõ khi trang có bật, giống bản Mac.
///
/// Dùng chung cho ảnh nhỏ trong lưới, dòng danh sách và trang xem lớn: cùng trang, cùng cỡ chỉ dựng một lần, kể cả khi
/// nhiều nơi cùng hỏi một lúc.
@MainActor
final class PageImageLoader {
    static let shared = PageImageLoader()

    /// Cỡ dùng cho trang xem lớn.
    static let fullPixel: CGFloat = 2400
    /// Cỡ mặc định của ảnh nhỏ; trang xem lớn hiện tạm ảnh này trong lúc dựng bản lớn.
    static let thumbnailPixel: CGFloat = 300

    private let cache: NSCache<NSString, UIImage> = {
        let cache = NSCache<NSString, UIImage>()
        // Một trang 2400 px chừng 16 MB; đủ cho vài trang lớn và cả trăm ảnh nhỏ. Máy thiếu bộ nhớ thì NSCache tự dọn.
        cache.totalCostLimit = 160 * 1024 * 1024
        return cache
    }()

    private var running: [String: Task<UIImage?, Never>] = [:]

    /// Làm rõ tốn CPU (bỏ bóng, tìm mặt người trên thẻ): vài trang một lúc để lưới cuộn nhanh không làm nghẽn máy.
    private let queue: OperationQueue = {
        let queue = OperationQueue()
        queue.name = "PageImageLoader"
        queue.maxConcurrentOperationCount = max(1, min(3, ProcessInfo.processInfo.activeProcessorCount - 2))
        queue.qualityOfService = .userInitiated
        return queue
    }()

    private init() {}

    /// Khóa của một bản dựng: đổi file (chụp lại, cắt lại), xoay hay làm rõ là bản khác.
    nonisolated static func key(batchID: UUID, page: PageRecord, maxPixel: CGFloat) -> String {
        "\(batchID.uuidString)|\(page.file)|\(page.width)x\(page.height)|\(page.rotation)|\(page.enhancement?.rawValue ?? "-")|\(Int(maxPixel.rounded()))"
    }

    /// Bản đã dựng, không chờ. Dùng để vẽ ngay khung đầu tiên thay vì chớp ô trống.
    func cached(batchID: UUID, page: PageRecord, maxPixel: CGFloat) -> UIImage? {
        cache.object(forKey: Self.key(batchID: batchID, page: page, maxPixel: maxPixel) as NSString)
    }

    /// Dựng (hoặc lấy lại) ảnh của trang ngoài luồng chính. Nil khi file không mở được.
    func image(batchID: UUID, page: PageRecord, maxPixel: CGFloat,
               priority: Operation.QueuePriority = .normal) async -> UIImage? {
        let key = Self.key(batchID: batchID, page: page, maxPixel: maxPixel)
        if let hit = cache.object(forKey: key as NSString) { return hit }
        if let task = running[key] { return await task.value }
        let queue = queue
        let task = Task<UIImage?, Never> {
            let url = await PhoneModel.shared.pageURL(batchID: batchID, page: page)
            let rotation = page.rotation, formula = page.enhancement
            let rendered: CGImage? = await withCheckedContinuation { continuation in
                let operation = BlockOperation {
                    continuation.resume(returning: Self.render(url: url, rotation: rotation, enhancement: formula,
                                                               maxPixel: maxPixel))
                }
                operation.queuePriority = priority
                queue.addOperation(operation)
            }
            return rendered.map { UIImage(cgImage: $0) }
        }
        running[key] = task
        let image = await task.value
        if running[key] == task { running[key] = nil }
        if let image, let cg = image.cgImage {
            cache.setObject(image, forKey: key as NSString, cost: cg.bytesPerRow * cg.height)
        }
        return image
    }

    /// Như `DeskView` của bản Mac: mở thu nhỏ, xoay theo chiều kim đồng hồ, rồi làm rõ theo công thức đã ghi của trang.
    nonisolated static func render(url: URL, rotation: Int, enhancement: PageEnhancement?, maxPixel: CGFloat) -> CGImage? {
        guard let raw = ImageTools.loadImage(url: url, maxEdge: maxPixel),
              let turned = ImageTools.rotated(raw, degrees: rotation) else { return nil }
        return enhancement.flatMap { ImageEnhancer.enhance(turned, formula: $0) } ?? turned
    }
}

extension PageRecord {
    /// Tỷ lệ rộng/cao khi hiển thị, sau khi xoay. Dùng giữ chỗ đúng hình trước khi ảnh dựng xong.
    var displayAspect: CGFloat {
        guard width > 0, height > 0 else { return 1 / 1.414 }
        let ratio = CGFloat(width) / CGFloat(height)
        return (rotation / 90) % 2 == 0 ? ratio : 1 / ratio
    }
}
