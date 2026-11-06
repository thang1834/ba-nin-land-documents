import CoreGraphics
import Foundation
import ImageIO

/// Dựng PDF A4 đúng chuẩn file đang dùng: ảnh ngang ra A4 ngang, ảnh dọc ra A4 dọc,
/// giữ tỷ lệ, lề trắng 3 mm, không logo, không lớp chữ.
public enum PDFComposer {
    public static let a4Short: CGFloat = 595.28
    public static let a4Long: CGFloat = 841.89
    public static let margin: CGFloat = 3 / 25.4 * 72

    public enum Source {
        case jpeg(url: URL, rotation: Int, enhancement: PageEnhancement? = nil)
        /// PDF một trang; dữ liệu ảnh được giữ nguyên, không nén lại, trừ khi chọn làm rõ.
        /// `fit` cho phép canh theo khung ảnh thay vì cả trang, khi chắc đó là bản quét có lề trắng.
        case pdf(url: URL, rotation: Int, enhancement: PageEnhancement? = nil, fit: Bool = false)

        public static func page(url: URL, rotation: Int, enhancement: PageEnhancement? = nil, fit: Bool = false) -> Source {
            url.pathExtension.lowercased() == "pdf"
                ? .pdf(url: url, rotation: rotation, enhancement: enhancement, fit: fit)
                : .jpeg(url: url, rotation: rotation, enhancement: enhancement)
        }
    }

    /// Khổ trang và khung ảnh cho một ảnh sau khi đã xoay.
    public static func layout(contentSize: CGSize) -> (page: CGSize, frame: CGRect) {
        let landscape = contentSize.width >= contentSize.height
        let page = landscape ? CGSize(width: a4Long, height: a4Short) : CGSize(width: a4Short, height: a4Long)
        let box = CGRect(origin: .zero, size: page).insetBy(dx: margin, dy: margin)
        let scale = min(box.width / contentSize.width, box.height / contentSize.height)
        let size = CGSize(width: contentSize.width * scale, height: contentSize.height * scale)
        let frame = CGRect(x: box.midX - size.width / 2, y: box.midY - size.height / 2,
                           width: size.width, height: size.height)
        return (page, frame)
    }

    private static func jpegImage(_ url: URL) throws -> CGImage {
        guard let provider = CGDataProvider(url: url as CFURL),
              let image = CGImage(jpegDataProviderSource: provider, decode: nil,
                                  shouldInterpolate: true, intent: .defaultIntent)
        else { throw SmartDocError.invalidImage }
        return image
    }

    /// Xoay `degrees` theo chiều kim đồng hồ quanh tâm khung đích.
    private static func apply(rotation degrees: Int, to frame: CGRect, ctx: CGContext) -> CGRect {
        guard degrees % 360 != 0 else { return frame }
        ctx.translateBy(x: frame.midX, y: frame.midY)
        ctx.rotate(by: -CGFloat(degrees) * .pi / 180)
        let turned = degrees % 180 != 0
        let w = turned ? frame.height : frame.width
        let h = turned ? frame.width : frame.height
        return CGRect(x: -w / 2, y: -h / 2, width: w, height: h)
    }

    /// Ghi file tạm rồi đổi tên, nên lỗi giữa chừng không để lại PDF dở.
    public static func write(_ sources: [Source], to url: URL) throws {
        guard !sources.isEmpty else { throw SmartDocError.emptyBatch }
        let tmp = url.deletingLastPathComponent().appendingPathComponent(".\(UUID().uuidString).pdf")
        var box = CGRect(x: 0, y: 0, width: a4Long, height: a4Short)
        guard let ctx = CGContext(tmp as CFURL, mediaBox: &box, nil) else { throw SmartDocError.invalidImage }
        do {
            for source in sources {
                try autoreleasepool {
                    switch source {
                    case .jpeg(let file, let rotation, let enhancement):
                        var image = try jpegImage(file)
                        if enhancement != nil {
                            // Lỗi thì dừng xuất: file ra phải đúng lựa chọn trên màn hình.
                            guard let enhanced = ImageEnhancer.embeddable(image) else { throw SmartDocError.invalidImage }
                            image = enhanced
                        }
                        let shown = image
                        try draw(size: CGSize(width: shown.width, height: shown.height), rotation: rotation, ctx: ctx) { rect in
                            ctx.draw(shown, in: rect)
                        }
                    case .pdf(let file, let rotation, let enhancement, let fit):
                        guard let page = CGPDFDocument(file as CFURL)?.page(at: 1) else { throw SmartDocError.invalidImage }
                        let frame = fit ? PaperFit.frame(of: page) : nil
                        var enhanced: CGImage?
                        var keepUnderlay = false
                        // Trang có chữ thật hay nét vẽ không bao giờ bị dựng lại thành ảnh, kể cả khi cờ đã bật.
                        if enhancement != nil, case .allowed(let hiddenText) = PDFContentInspector.inspect(page) {
                            guard let shown = ImageEnhancer.raster(page, showing: frame).flatMap(ImageEnhancer.embeddable) else {
                                throw SmartDocError.invalidImage
                            }
                            enhanced = shown
                            keepUnderlay = hiddenText
                        }
                        let size = frame.map { ImageTools.displaySize(of: $0, on: page) } ?? ImageTools.displaySize(page)
                        try draw(size: size, rotation: rotation, ctx: ctx) { rect in
                            guard let enhanced else { return ImageTools.draw(page, showing: frame, in: rect, context: ctx) }
                            // Lớp chữ nhận dạng nằm trong trang gốc, phủ ảnh đã làm rõ lên trên để không mất nó.
                            if keepUnderlay { ImageTools.draw(page, showing: frame, in: rect, context: ctx) }
                            ctx.draw(enhanced, in: rect)
                        }
                    }
                }
            }
            ctx.closePDF()
            if FileManager.default.fileExists(atPath: url.path) { try FileManager.default.removeItem(at: url) }
            try FileManager.default.moveItem(at: tmp, to: url)
        } catch {
            ctx.closePDF()
            try? FileManager.default.removeItem(at: tmp)
            throw error
        }
    }

    private static func draw(size: CGSize, rotation: Int, ctx: CGContext, content: (CGRect) -> Void) throws {
        let turned = rotation % 180 != 0
        let shown = turned ? CGSize(width: size.height, height: size.width) : size
        let (page, frame) = layout(contentSize: shown)
        var media = CGRect(origin: .zero, size: page)
        let info = [kCGPDFContextMediaBox as String: NSData(bytes: &media, length: MemoryLayout<CGRect>.size)]
        ctx.beginPDFPage(info as CFDictionary)
        ctx.setFillColor(CGColor(red: 1, green: 1, blue: 1, alpha: 1))
        ctx.fill(media)
        ctx.saveGState()
        let rect = apply(rotation: rotation, to: frame, ctx: ctx)
        content(rect)
        ctx.restoreGState()
        ctx.endPDFPage()
    }
}
