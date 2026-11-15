import AppKit
import SmartDocCore
import SwiftUI

/// Ảnh nhỏ của một trang như sẽ in (đúng chiều xoay, làm rõ nếu trang có bật), cho dòng hồ sơ của danh sách. Cùng cách làm
/// với `PageImageLoader` của bản iPhone: file trang không bị sửa, cùng trang cùng cỡ chỉ dựng một lần dù nhiều dòng cùng hỏi,
/// bản đã dựng giữ trong `NSCache` để cuộn lại hay đổi lô quay về không phải dựng lại.
@MainActor
final class PageThumbnails {
    static let shared = PageThumbnails()

    private let cache: NSCache<NSString, NSImage> = {
        let cache = NSCache<NSString, NSImage>()
        // Ảnh 120 px chừng 60 KB: vài trăm dòng vẫn dưới mức này. Máy thiếu bộ nhớ thì NSCache tự dọn.
        cache.totalCostLimit = 48 * 1024 * 1024
        return cache
    }()

    private var running: [String: Task<NSImage?, Never>] = [:]

    /// Làm rõ tốn CPU: vài trang một lúc, ưu tiên thấp, để cuộn một lô dài không tranh máy với bản quét đang về.
    private let queue: OperationQueue = {
        let queue = OperationQueue()
        queue.name = "PageThumbnails"
        queue.maxConcurrentOperationCount = max(1, min(3, ProcessInfo.processInfo.activeProcessorCount - 2))
        queue.qualityOfService = .utility
        return queue
    }()

    private init() {}

    /// Khóa của một bản dựng: đổi file (chụp lại, cắt lại), xoay hay làm rõ là bản khác.
    nonisolated static func key(batchID: UUID, page: PageRecord, maxPixel: CGFloat) -> String {
        "\(batchID.uuidString)|\(page.file)|\(page.width)x\(page.height)|\(page.rotation)|\(page.enhancement?.rawValue ?? "-")|\(Int(maxPixel.rounded()))"
    }

    /// Bản đã dựng, không chờ: dòng vừa cuộn tới vẽ ngay ảnh thay vì chớp ô trống.
    func cached(batchID: UUID, page: PageRecord, maxPixel: CGFloat) -> NSImage? {
        cache.object(forKey: Self.key(batchID: batchID, page: page, maxPixel: maxPixel) as NSString)
    }

    /// Dựng (hoặc lấy lại) ảnh của trang ngoài luồng chính. Nil khi file không mở được.
    func image(batchID: UUID, page: PageRecord, maxPixel: CGFloat, store: BatchStore) async -> NSImage? {
        let key = Self.key(batchID: batchID, page: page, maxPixel: maxPixel)
        if let hit = cache.object(forKey: key as NSString) { return hit }
        if let task = running[key] { return await task.value }
        let queue = queue
        let task = Task<NSImage?, Never> {
            let url = await store.pageURL(batchID: batchID, page: page)
            let rotation = page.rotation, formula = page.enhancement
            let rendered: CGImage? = await withCheckedContinuation { continuation in
                queue.addOperation {
                    continuation.resume(returning: Self.render(url: url, rotation: rotation, enhancement: formula, maxPixel: maxPixel))
                }
            }
            return rendered.map { NSImage(cgImage: $0, size: .zero) }
        }
        running[key] = task
        let image = await task.value
        if running[key] == task { running[key] = nil }
        if let image, let cg = image.cgImage(forProposedRect: nil, context: nil, hints: nil) {
            cache.setObject(image, forKey: key as NSString, cost: cg.bytesPerRow * cg.height)
        }
        return image
    }

    nonisolated static func render(url: URL, rotation: Int, enhancement: PageEnhancement?, maxPixel: CGFloat) -> CGImage? {
        guard let raw = ImageTools.loadImage(url: url, maxEdge: maxPixel),
              let turned = ImageTools.rotated(raw, degrees: rotation) else { return nil }
        return enhancement.flatMap { ImageEnhancer.enhance(turned, formula: $0) } ?? turned
    }
}

/// Ảnh bìa của một hồ sơ ở đầu dòng danh sách, như dòng lô của bản iPhone: trang 1 GCN (tờ đơn đã ký với hồ sơ đơn), chưa có
/// thì mặt trước thẻ. Khung cố định, ảnh nằm vừa trong khung theo đúng tỷ lệ, để mọi dòng thẳng cột dù bìa ngang hay dọc.
struct CaseThumbnail: View {
    let batchID: UUID
    let record: CaseRecord
    @Environment(\.displayScale) private var displayScale
    @State private var loaded: (key: String, image: NSImage)?

    static let size = CGSize(width: 48, height: 36)
    private static let maxPixel: CGFloat = 120

    private var page: PageRecord? { record.gcnPages.first ?? record.gtPages.first }

    var body: some View {
        let page = page
        let key = page.map { PageThumbnails.key(batchID: batchID, page: $0, maxPixel: Self.maxPixel) }
        let image = page.flatMap { PageThumbnails.shared.cached(batchID: batchID, page: $0, maxPixel: Self.maxPixel) }
            ?? loaded.flatMap { $0.key == key ? $0.image : nil }
        let shape = RoundedRectangle(cornerRadius: 4, style: .continuous)
        ZStack {
            if let image {
                Image(nsImage: image)
                    .resizable()
                    .interpolation(.medium)
                    .aspectRatio(contentMode: .fit)
                    .clipShape(shape)
                    .overlay(shape.strokeBorder(Color.primary.opacity(0.15), lineWidth: 1 / max(displayScale, 1)))
            } else {
                shape.fill(.quaternary.opacity(0.6))
                if page == nil {
                    Image(systemName: record.isForm ? "doc.text" : "doc").foregroundStyle(.tertiary)
                }
            }
        }
        .frame(width: Self.size.width, height: Self.size.height)
        .accessibilityHidden(true)
        .task(id: key) {
            guard let page, let key else { return }
            if let image = await PageThumbnails.shared.image(batchID: batchID, page: page, maxPixel: Self.maxPixel,
                                                             store: AppModel.shared.store) {
                loaded = (key, image)
            }
        }
    }
}
