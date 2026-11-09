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
        guard let bytes = try? Data(contentsOf: url),
              let provider = CGDataProvider(data: bytes as CFData),
              let source = CGImageSourceCreateWithDataProvider(provider, nil) else { throw SmartDocError.invalidImage }
        do { try ScanImport.checkJPEG(source, bytes: bytes) } catch { throw SmartDocError.invalidImage }
        guard let image = CGImage(jpegDataProviderSource: provider, decode: nil,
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

    /// Nhận PDF từ Core Graphics và ghi dần xuống file. Core Graphics không báo lỗi ghi lại cho người gọi,
    /// nên lỗi đầu tiên được giữ ở đây để `finish` báo.
    private final class OutputFile {
        private let descriptor: Int32
        private var failure: Error?

        init(_ url: URL) throws {
            descriptor = open(url.path, O_WRONLY | O_CREAT | O_EXCL, 0o666)
            guard descriptor >= 0 else { throw AtomicFile.posixError() }
        }

        deinit { close(descriptor) }

        func append(_ bytes: UnsafeRawPointer, count: Int) -> Int {
            guard failure == nil else { return 0 }
            do {
                try AtomicFile.writeAll(bytes, count: count, to: descriptor)
                return count
            } catch {
                failure = error
                return 0
            }
        }

        func finish() throws {
            if let failure { throw failure }
            try AtomicFile.flush(descriptor)
        }
    }

    public static func write(_ sources: [Source], to url: URL) throws {
        try write(sources, to: url, unreadablePage: { _ in SmartDocError.invalidImage })
    }

    /// Ghi dần vào file tạm cạnh file đích rồi mới đổi tên, nên file cũ chỉ bị thay khi bản mới đã đủ.
    /// Không để `CGContext` tự ghi ra đường dẫn, vì cách đó nuốt lỗi đĩa và để lại PDF thiếu mà vẫn báo xong.
    ///
    /// `unreadablePage` nhận số trang tính từ 1, chỉ dành cho lỗi đọc hoặc dựng một trang.
    /// Lỗi ghi file đích là lỗi khác: `storageFull` hoặc `outputNotWritten`, và chỉ báo sau khi đã duyệt hết các trang.
    public static func write(_ sources: [Source], to url: URL, unreadablePage: (Int) -> Error) throws {
        guard !sources.isEmpty else { throw SmartDocError.emptyBatch }
        func writing<Result>(_ step: () throws -> Result) throws -> Result {
            do {
                return try step()
            } catch SmartDocError.storageFull {
                throw SmartDocError.storageFull
            } catch {
                throw SmartDocError.outputNotWritten(url.lastPathComponent)
            }
        }
        let tmp = AtomicFile.temporary(for: url)
        defer { try? FileManager.default.removeItem(at: tmp) }
        let output = try writing { try OutputFile(tmp) }
        var callbacks = CGDataConsumerCallbacks(putBytes: { info, bytes, count in
            Unmanaged<OutputFile>.fromOpaque(info!).takeUnretainedValue().append(bytes, count: count)
        }, releaseConsumer: { info in
            Unmanaged<OutputFile>.fromOpaque(info!).release()
        })
        var box = CGRect(x: 0, y: 0, width: a4Long, height: a4Short)
        guard let consumer = CGDataConsumer(info: Unmanaged.passRetained(output).toOpaque(), cbks: &callbacks),
              let ctx = CGContext(consumer: consumer, mediaBox: &box, nil) else {
            throw SmartDocError.outputNotWritten(url.lastPathComponent)
        }
        for (index, source) in sources.enumerated() {
            do {
                try autoreleasepool {
                    switch source {
                    case .jpeg(let file, let rotation, let enhancement):
                        var image = try jpegImage(file)
                        if let enhancement {
                            // Lỗi thì dừng xuất: file ra phải đúng lựa chọn trên màn hình.
                            guard let enhanced = ImageEnhancer.embeddable(image, formula: enhancement) else { throw SmartDocError.invalidImage }
                            image = enhanced
                        }
                        let shown = image
                        try draw(size: CGSize(width: shown.width, height: shown.height), rotation: rotation, ctx: ctx) { rect in
                            ctx.draw(shown, in: rect)
                        }
                    case .pdf(let file, let rotation, let enhancement, let fit):
                        try drawPDF(file, rotation: rotation, enhancement: enhancement, fit: fit, context: ctx)
                    }
                }
            } catch SmartDocError.invalidImage {
                throw unreadablePage(index + 1)
            }
        }
        ctx.closePDF()
        try writing {
            try output.finish()
            guard rename(tmp.path, url.path) == 0 else { throw AtomicFile.posixError() }
        }
    }

    private static func drawPDF(_ file: URL, rotation: Int, enhancement: PageEnhancement?, fit: Bool, context: CGContext) throws {
        guard let page = CGPDFDocument(file as CFURL)?.page(at: 1) else { throw SmartDocError.invalidImage }
        let facts = fit || enhancement != nil ? PDFContentInspector.facts(page) : nil
        let (frame, paper) = fit ? facts.map { PaperFit.layout(of: page, facts: $0) } ?? (nil, nil) : (nil, nil)
        // Only an image-only PDF can be projectively resampled. Text layers must stay aligned with the image.
        if let paper, paper.needsPerspective, facts?.check == .allowed(hiddenText: false),
           let scan = ImageEnhancer.raster(page, showing: frame, facts: facts),
           let cut = DocumentCrop.apply(paper.quad, to: scan, contour: paper.contour),
           let shown = enhancement.map { ImageEnhancer.embeddable(cut, formula: $0) } ?? ImageEnhancer.compressed(cut) {
            try draw(size: CGSize(width: shown.width, height: shown.height), rotation: rotation, ctx: context) {
                context.draw(shown, in: $0)
            }
            return
        }

        var enhanced: CGImage?
        var keepUnderlay = false
        if let enhancement, case .allowed(let hiddenText) = facts?.check {
            guard let shown = ImageEnhancer.raster(page, showing: frame, facts: facts)
                .flatMap({ ImageEnhancer.embeddable($0, formula: enhancement) }) else {
                throw SmartDocError.invalidImage
            }
            enhanced = shown
            keepUnderlay = hiddenText
        }
        let size = paper?.bounds.size ?? frame.map { ImageTools.displaySize(of: $0, on: page) } ?? ImageTools.displaySize(page)
        try draw(size: size, rotation: rotation, ctx: context) { rect in
            func paint(_ target: CGRect) {
                if enhanced == nil || keepUnderlay { ImageTools.draw(page, showing: frame, in: target, context: context) }
                if let enhanced { context.draw(enhanced, in: target) }
            }
            if let paper { paper.draw(in: rect, context: context, content: paint) }
            else { paint(rect) }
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
