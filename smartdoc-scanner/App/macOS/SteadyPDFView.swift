import AppKit
import PDFKit

/// PDFView vẽ trang theo từng ô ở nền: gán tài liệu mới thì trang trắng mất vài khung hình rồi chữ mới hiện lại. Khung xem
/// tờ đơn dựng lại tài liệu sau mỗi lần lưu chữ vừa gõ, nên chỗ trắng đó thành nháy liên tục. `refresh` thay tài liệu mà
/// không nháy: phủ lên phần trang đang thấy một ảnh của trang mới vẽ ngay trong lượt này, đợi PDFView vẽ xong thì bỏ. Mức
/// phóng to và chỗ đang cuộn giữ nguyên, để đang soi một dòng mà gõ tiếp không bị đẩy về cả trang.
final class SteadyPDFView: PDFView {
    /// Ảnh phủ đang che trang nào, ở khung nào. Trang, khung hay chỗ cuộn đổi thì ảnh không còn khớp và bỏ ngay.
    private struct Cover {
        let view: NSImageView
        let page: PDFPage
        let pageRect: NSRect
    }

    /// Ảnh phủ ở lại bao lâu. PDFView vẽ xong một trang A4 trong vài chục mili giây; chừa rộng cho trang nặng.
    static var coverLifetime: TimeInterval = 0.5

    private var cover: Cover?

    /// Ảnh phủ đang hiện (cho test).
    var coverImageView: NSImageView? { cover?.view }

    override var document: PDFDocument? {
        willSet { removeCover() }
    }

    /// Thay bằng bản dựng lại của cùng giấy tờ: không nháy trắng, giữ mức phóng to và chỗ đang cuộn nếu trang cùng cỡ.
    func refresh(with document: PDFDocument, pageAt index: Int) {
        let zoomed = !autoScales
        let scale = scaleFactor
        let clip = documentView?.enclosingScrollView?.contentView
        let origin = clip?.bounds.origin
        let oldSize = currentPage?.bounds(for: displayBox).size
        self.document = document
        if zoomed { scaleFactor = scale } else { autoScales = true }
        guard let page = document.page(at: min(max(index, 0), max(document.pageCount - 1, 0))) else { return }
        go(to: page)
        layoutDocumentView()
        if zoomed, let clip, let origin, page.bounds(for: displayBox).size == oldSize,
           let scroll = documentView?.enclosingScrollView, scroll.contentView === clip {
            clip.scroll(to: origin)
            scroll.reflectScrolledClipView(clip)
        }
        showCover(of: page)
    }

    // MARK: Ảnh phủ

    private func showCover(of page: PDFPage) {
        removeCover()
        guard window != nil, page.rotation == 0, let geometry = coverGeometry(of: page),
              let image = Self.render(page, box: page.bounds(for: displayBox), displayBox: displayBox, pageRect: geometry.page,
                                      visible: geometry.visible, flipped: isFlipped,
                                      scale: window?.backingScaleFactor ?? 2) else { return }
        let view = PageCoverView(frame: geometry.visible)
        view.image = image
        addSubview(view, positioned: .above, relativeTo: nil)
        cover = Cover(view: view, page: page, pageRect: geometry.page)
        let center = NotificationCenter.default
        let check = #selector(coverMayBeStale(_:))
        center.addObserver(self, selector: check, name: .PDFViewScaleChanged, object: self)
        center.addObserver(self, selector: check, name: .PDFViewPageChanged, object: self)
        center.addObserver(self, selector: check, name: NSView.frameDidChangeNotification, object: self)
        if let clip = documentView?.enclosingScrollView?.contentView {
            center.addObserver(self, selector: check, name: NSView.boundsDidChangeNotification, object: clip)
            center.addObserver(self, selector: check, name: NSView.frameDidChangeNotification, object: clip)
        }
        perform(#selector(coverExpired), with: nil, afterDelay: Self.coverLifetime, inModes: [.common])
    }

    /// Khung trang (cả trang) và phần trang đang thấy, cùng trong hệ tọa độ của view này.
    private func coverGeometry(of page: PDFPage) -> (page: NSRect, visible: NSRect)? {
        guard let clip = documentView?.enclosingScrollView?.contentView else { return nil }
        let rect = convert(page.bounds(for: displayBox), from: page)
        let visible = rect.intersection(convert(clip.bounds, from: clip)).intersection(bounds)
        guard rect.width >= 1, rect.height >= 1, visible.width >= 1, visible.height >= 1 else { return nil }
        return (rect, visible)
    }

    @objc private func coverMayBeStale(_ note: Notification) {
        guard let cover else { return }
        let close = { (a: NSRect, b: NSRect) in
            abs(a.minX - b.minX) < 0.5 && abs(a.minY - b.minY) < 0.5 && abs(a.width - b.width) < 0.5 && abs(a.height - b.height) < 0.5
        }
        guard currentPage === cover.page, let geometry = coverGeometry(of: cover.page),
              close(geometry.page, cover.pageRect), close(geometry.visible, cover.view.frame) else {
            removeCover()
            return
        }
    }

    @objc private func coverExpired() { removeCover() }

    func removeCover() {
        guard let cover else { return }
        self.cover = nil
        NSObject.cancelPreviousPerformRequests(withTarget: self, selector: #selector(coverExpired), object: nil)
        let center = NotificationCenter.default
        for name in [Notification.Name.PDFViewScaleChanged, .PDFViewPageChanged, NSView.frameDidChangeNotification,
                     NSView.boundsDidChangeNotification] {
            center.removeObserver(self, name: name, object: nil)
        }
        cover.view.removeFromSuperview()
    }

    /// Vẽ phần `visible` của trang, đặt ở `pageRect` trong view, ra ảnh đúng độ phân giải màn hình.
    static func render(_ page: PDFPage, box: CGRect, displayBox: PDFDisplayBox, pageRect: NSRect, visible: NSRect,
                       flipped: Bool, scale: CGFloat) -> NSImage? {
        let width = Int((visible.width * scale).rounded(.up)), height = Int((visible.height * scale).rounded(.up))
        guard width > 0, height > 0, box.width > 0, box.height > 0,
              let space = CGColorSpace(name: CGColorSpace.sRGB),
              let context = CGContext(data: nil, width: width, height: height, bitsPerComponent: 8, bytesPerRow: 0, space: space,
                                      bitmapInfo: CGImageAlphaInfo.premultipliedFirst.rawValue
                                          | CGBitmapInfo.byteOrder32Little.rawValue) else { return nil }
        context.scaleBy(x: scale, y: scale)
        // Ảnh đứng thẳng, gốc dưới trái. View lật thì đỉnh trang ở `pageRect.minY`, không lật thì đáy trang ở đó.
        let shiftY = flipped ? visible.maxY - pageRect.maxY : pageRect.minY - visible.minY
        context.translateBy(x: pageRect.minX - visible.minX, y: shiftY)
        context.scaleBy(x: pageRect.width / box.width, y: pageRect.height / box.height)
        context.setFillColor(CGColor(gray: 1, alpha: 1))
        context.fill(CGRect(origin: .zero, size: box.size))
        page.draw(with: displayBox, to: context)
        guard let image = context.makeImage() else { return nil }
        return NSImage(cgImage: image, size: visible.size)
    }
}

/// Ảnh phủ không nhận chuột và không có trong cây trợ năng: chọn chữ, cuộn, phóng to đi thẳng xuống PDFView.
private final class PageCoverView: NSImageView {
    override init(frame: NSRect) {
        super.init(frame: frame)
        imageScaling = .scaleAxesIndependently
        imageFrameStyle = .none
        isEditable = false
        setAccessibilityElement(false)
    }

    required init?(coder: NSCoder) { fatalError("init(coder:) has not been implemented") }

    override func hitTest(_ point: NSPoint) -> NSView? { nil }
}
