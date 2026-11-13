import CoreGraphics
import Foundation

/// Bounds in a coordinate system aligned with the paper. All four detected corners are enclosed.
struct ScanPaperLayout {
    let quad: CropQuad
    let contour: [CGPoint]?
    let sourceSize: CGSize
    let bounds: CGRect
    let needsPerspective: Bool
    private let toPaper: CGAffineTransform

    init?(quad: CropQuad, sourceSize: CGSize, contour: [CGPoint]? = nil) {
        guard quad.isUsable, sourceSize.width > 0, sourceSize.height > 0 else { return nil }
        func point(_ p: CGPoint) -> CGPoint { CGPoint(x: p.x * sourceSize.width, y: p.y * sourceSize.height) }
        let tl = point(quad.topLeft), tr = point(quad.topRight), bl = point(quad.bottomLeft), br = point(quad.bottomRight)
        let x = CGVector(dx: (br.x - bl.x + tr.x - tl.x) / 2, dy: (br.y - bl.y + tr.y - tl.y) / 2)
        let y = CGVector(dx: (tl.x - bl.x + tr.x - br.x) / 2, dy: (tl.y - bl.y + tr.y - br.y) / 2)
        let w = hypot(x.dx, x.dy), h = hypot(y.dx, y.dy)
        guard w > 0, h > 0, (x.dx * y.dy - x.dy * y.dx) / (w*h) > 0.5 else { return nil }
        let toPaper = CGAffineTransform(a: x.dx/w, b: x.dy/w, c: y.dx/h, d: y.dy/h, tx: 0, ty: 0).inverted()
        let corners = [tl, tr, bl, br].map { $0.applying(toPaper) }
        let xs = corners.map(\.x), ys = corners.map(\.y)
        self.bounds = CGRect(x: xs.min()!, y: ys.min()!, width: xs.max()!-xs.min()!, height: ys.max()!-ys.min()!)
        self.quad = quad
        self.contour = contour
        self.sourceSize = sourceSize
        self.toPaper = toPaper
        // A parallelogram can be deskewed by drawing the original PDF, including its text layer.
        let mismatch = hypot(tr.x + bl.x - tl.x - br.x, tr.y + bl.y - tl.y - br.y)
        needsPerspective = mismatch > max(w,h) * 0.001
    }

    func draw(in rect: CGRect, context: CGContext, content: (CGRect) -> Void) {
        context.saveGState()
        context.clip(to: rect)
        context.translateBy(x: rect.minX, y: rect.minY)
        context.scaleBy(x: rect.width / bounds.width, y: rect.height / bounds.height)
        context.translateBy(x: -bounds.minX, y: -bounds.minY)
        context.concatenate(toPaper)
        DocumentCrop.clipPaper(contour, in: sourceSize, context: context)
        content(CGRect(origin: .zero, size: sourceSize))
        context.restoreGState()
    }
}
