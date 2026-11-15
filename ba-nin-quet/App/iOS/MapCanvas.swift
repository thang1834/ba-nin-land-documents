import CoreText
import SmartDocCore
import SwiftUI
import UIKit

/// Khung bản đồ của iPhone: `UIScrollView` để kéo, chụm, bấm đúp phóng to, bấm hai ngón thu nhỏ, có quán tính như ảnh; nội
/// dung vẽ bằng `CATiledLayer` (cùng `MapScene` với bản Mac), từng ô ở luồng nền và chỉ những ô trên màn hình, mỗi mức
/// phóng một bộ ô nên nét và chữ luôn sắc. Ranh thửa đang chọn là một lớp hình riêng phủ lên, đổi thửa không vẽ lại ô.
///
/// Toạ độ: cảnh tính bằng mét, trục y hướng Bắc (lên); nội dung của khung cuộn tính bằng điểm, trục y xuống, `k` điểm một
/// mét ở mức phóng 1.
final class MapCanvasView: UIView, UIScrollViewDelegate {
    /// Cạnh dài của nội dung ở mức phóng 1, điểm.
    private static let contentSide: CGFloat = 1024
    /// Phóng tối đa: số điểm màn hình cho một mét (một thửa 10 m rộng gần hết màn hình).
    private static let maxPointsPerMeter: CGFloat = 120

    private let scrollView = UIScrollView()
    private var content: MapTileView?
    private let highlightLayer = CAShapeLayer()
    private var scene: MapScene?
    /// Bộ so sánh vẽ chồng (tờ 2 cấp), dựng theo toạ độ cảnh của `scene`.
    private var overlay: MapOverlay?
    private var highlight: [MapPoint] = []
    private var darkBackground = false
    private var basemap = MapBasemap.none
    private var hiddenLevels: Set<Int> = []
    /// Phần bị thanh điều hướng, thanh tab, thẻ thửa che: xem cả tờ, đưa thửa vào giữa tính trong phần còn lại.
    private var obscured: UIEdgeInsets = .zero
    private var focusID: UUID?
    /// Khung cần đưa vào giữa khi khung vẽ chưa có kích thước.
    private var pendingFocus: (rect: MapRect, minimum: Double)?
    private var needsFit = false
    /// Vừa chạm chọn thửa khác: xem nó có bị thẻ thửa hay thanh trên che không (`revealHighlight`).
    private var needsReveal = false
    var onPick: ((MapPoint, Double) -> Void)?
    var onProbe: ((MapPoint) -> Void)?
    weak var viewport: MapViewport?

    override init(frame: CGRect) {
        super.init(frame: frame)
        scrollView.delegate = self
        scrollView.contentInsetAdjustmentBehavior = .never
        scrollView.showsVerticalScrollIndicator = false
        scrollView.showsHorizontalScrollIndicator = false
        scrollView.bouncesZoom = true
        scrollView.decelerationRate = .normal
        scrollView.autoresizingMask = [.flexibleWidth, .flexibleHeight]
        scrollView.frame = bounds
        addSubview(scrollView)

        highlightLayer.lineJoin = .round
        highlightLayer.lineCap = .round

        let doubleTap = UITapGestureRecognizer(target: self, action: #selector(doubleTapped(_:)))
        doubleTap.numberOfTapsRequired = 2
        let twoFingerTap = UITapGestureRecognizer(target: self, action: #selector(twoFingerTapped(_:)))
        twoFingerTap.numberOfTouchesRequired = 2
        let tap = UITapGestureRecognizer(target: self, action: #selector(tapped(_:)))
        tap.require(toFail: doubleTap)
        let press = UILongPressGestureRecognizer(target: self, action: #selector(pressed(_:)))
        [doubleTap, twoFingerTap, tap, press].forEach(scrollView.addGestureRecognizer)

        isAccessibilityElement = true
        accessibilityLabel = "Bản đồ"
        accessibilityTraits = [.image, .allowsDirectInteraction]
        applyColors()
    }

    @available(*, unavailable)
    required init?(coder: NSCoder) { fatalError() }

    // MARK: Cập nhật từ SwiftUI

    func update(scene: MapScene?, overlay: MapOverlay?, highlight: [MapPoint], darkBackground: Bool, basemap: MapBasemap,
                hiddenLevels: Set<Int>, obscured: UIEdgeInsets) {
        let sceneChanged = scene !== self.scene
        let looksChanged = darkBackground != self.darkBackground || basemap != self.basemap || hiddenLevels != self.hiddenLevels
            || overlay !== self.overlay
        self.darkBackground = darkBackground
        self.basemap = basemap
        self.hiddenLevels = hiddenLevels
        self.overlay = overlay
        if obscured != self.obscured {
            self.obscured = obscured
            updateInsets()
        }
        if sceneChanged {
            self.scene = scene
            install(scene)
        } else if looksChanged {
            content?.state = renderState()
            applyColors()
        }
        if sceneChanged || highlight != self.highlight {
            self.highlight = highlight
            updateHighlight()
            needsReveal = !sceneChanged && !highlight.isEmpty
        }
    }

    func focus(_ focus: MapFocus) {
        guard focus.id != focusID else { return }
        focusID = focus.id
        needsReveal = false
        // Tờ vừa mở (chưa xem cả tờ lần nào): đặt thẳng, không bay từ góc nội dung vào.
        // Lề rộng để thấy cả các thửa quanh thửa tìm được.
        fit(focus.rect, minimum: focus.minimum, margin: 1.8, animated: !needsFit)
    }

    /// Dựng nội dung mới cho tờ mới: lớp ô mới (không lẫn ô của tờ trước), mức phóng theo cỡ tờ.
    private func install(_ scene: MapScene?) {
        // Về mức phóng 1 khi nội dung cũ còn đó: khung cuộn chỉ nhận mức phóng khi có nội dung để phóng, đặt lúc chưa có
        // thì tờ mới mang mức phóng của tờ trước.
        scrollView.minimumZoomScale = 1
        scrollView.maximumZoomScale = 1
        scrollView.zoomScale = 1
        content?.removeFromSuperview()
        content = nil
        highlightLayer.removeFromSuperlayer()
        applyColors()
        guard let scene else {
            scrollView.contentSize = .zero
            return
        }
        let k = Self.contentSide / max(scene.bounds.width, scene.bounds.height)
        let size = CGSize(width: max(scene.bounds.width * k, 1), height: max(scene.bounds.height * k, 1))
        let maxZoom = max(4, Self.maxPointsPerMeter / k)
        let bias = Int(ceil(log2(maxZoom)))
        let view = MapTileView(frame: CGRect(origin: .zero, size: size), levelsOfDetailBias: bias)
        view.state = MapRenderState(scene: scene, overlay: overlay, k: k, darkBackground: darkBackground, basemap: basemap,
                                    hiddenLevels: hiddenLevels, screenScale: traitCollection.displayScale)
        view.layer.addSublayer(highlightLayer)
        scrollView.addSubview(view)
        content = view
        scrollView.contentSize = size
        scrollView.maximumZoomScale = maxZoom
        needsFit = true
        setNeedsLayout()
    }

    private func renderState() -> MapRenderState? {
        guard let scene, let content else { return nil }
        return MapRenderState(scene: scene, overlay: overlay, k: content.state?.k ?? 1, darkBackground: darkBackground,
                              basemap: basemap, hiddenLevels: hiddenLevels, screenScale: traitCollection.displayScale)
    }

    private func applyColors() {
        let color = darkBackground ? UIColor(white: 0.04, alpha: 1) : .white
        backgroundColor = color
        scrollView.backgroundColor = color
        highlightLayer.strokeColor = tintColor.cgColor
        highlightLayer.fillColor = tintColor.withAlphaComponent(darkBackground ? 0.35 : 0.18).cgColor
    }

    override func tintColorDidChange() {
        super.tintColorDidChange()
        applyColors()
    }

    // MARK: Đổi toạ độ

    private var k: CGFloat { content?.state?.k ?? 1 }

    /// Điểm nội dung (mức phóng 1) của một điểm file.
    private func contentPoint(_ point: MapPoint) -> CGPoint {
        guard let scene else { return .zero }
        let local = scene.local(point)
        return CGPoint(x: local.x * k, y: (scene.bounds.height - local.y) * k)
    }

    private func worldPoint(_ point: CGPoint) -> MapPoint? {
        guard let scene else { return nil }
        return scene.world(CGPoint(x: point.x / k, y: scene.bounds.height - point.y / k))
    }

    /// Phần khung không bị che, toạ độ của khung.
    private var visibleRect: CGRect {
        let rect = bounds.inset(by: obscured)
        return rect.width > 40 && rect.height > 40 ? rect : bounds
    }

    // MARK: Phóng, đưa vào giữa

    override func layoutSubviews() {
        super.layoutSubviews()
        if scrollView.frame != bounds { scrollView.frame = bounds }
        guard content != nil, bounds.width > 20, bounds.height > 20 else { return }
        updateMinimumZoom()
        if let pending = pendingFocus {
            pendingFocus = nil
            needsFit = false
            fit(pending.rect, minimum: pending.minimum, animated: false)
        } else if needsFit {
            needsFit = false
            fitSheet(animated: false)
        } else {
            updateInsets()
        }
    }

    /// Thu nhỏ được tới khi cả tờ còn bằng nửa phần nhìn thấy.
    private func updateMinimumZoom() {
        guard let content else { return }
        let visible = visibleRect
        let size = content.bounds.size
        let fit = min(visible.width / size.width, visible.height / size.height)
        scrollView.minimumZoomScale = min(fit * 0.5, scrollView.maximumZoomScale)
    }

    /// Lề để nội dung nhỏ hơn khung nằm giữa phần nhìn thấy, và kéo được mép tờ ra khỏi chỗ bị che.
    private func updateInsets() {
        guard let content else { return }
        let visible = visibleRect
        let size = content.frame.size
        let horizontal = max(0, (visible.width - size.width) / 2)
        let vertical = max(0, (visible.height - size.height) / 2)
        scrollView.contentInset = UIEdgeInsets(top: visible.minY + vertical, left: visible.minX + horizontal,
                                               bottom: bounds.height - visible.maxY + vertical,
                                               right: bounds.width - visible.maxX + horizontal)
    }

    func fitSheet(animated: Bool = true) {
        guard let scene else { return }
        let rect = MapRect(minX: scene.origin.x, minY: scene.origin.y, maxX: scene.origin.x + scene.bounds.width,
                           maxY: scene.origin.y + scene.bounds.height)
        fit(rect, minimum: 1, margin: 1.02, animated: animated)
    }

    /// Đưa khung (toạ độ file) vào giữa phần nhìn thấy, chừa lề; khung quá nhỏ (một thửa vài mét) thì giữ tối thiểu
    /// `minimum` mét.
    func fit(_ rect: MapRect, minimum: Double, margin: CGFloat = 1.3, animated: Bool) {
        guard content != nil, !rect.isEmpty else { return }
        needsFit = false
        guard bounds.width > 20, bounds.height > 20 else {
            pendingFocus = (rect, minimum)
            return
        }
        updateMinimumZoom()
        let visible = visibleRect
        let width = CGFloat(max(rect.width, minimum)) * k * margin, height = CGFloat(max(rect.height, minimum)) * k * margin
        let zoom = min(max(min(visible.width / width, visible.height / height), scrollView.minimumZoomScale),
                       scrollView.maximumZoomScale)
        let center = contentPoint(rect.center)
        let apply = {
            self.scrollView.zoomScale = zoom
            self.updateInsets()
            self.scrollView.contentOffset = self.clampedOffset(CGPoint(x: center.x * zoom - visible.midX,
                                                                       y: center.y * zoom - visible.midY))
        }
        if animated {
            UIView.animate(withDuration: 0.35, delay: 0, options: [.curveEaseInOut, .allowUserInteraction], animations: apply) { _ in
                self.zoomChanged()
            }
        } else {
            apply()
            zoomChanged()
        }
    }

    private func clampedOffset(_ offset: CGPoint) -> CGPoint {
        let inset = scrollView.contentInset
        let size = scrollView.contentSize
        let minX = -inset.left, maxX = max(minX, size.width + inset.right - scrollView.bounds.width)
        let minY = -inset.top, maxY = max(minY, size.height + inset.bottom - scrollView.bounds.height)
        return CGPoint(x: min(max(offset.x, minX), maxX), y: min(max(offset.y, minY), maxY))
    }

    /// Thửa vừa chạm chọn mà bị thẻ thửa vừa hiện, thanh trên hay mép màn che: kéo bản đồ vừa đủ cho thấy trọn thửa (thửa
    /// to hơn phần nhìn thấy thì thấy giữa thửa), giữ mức phóng, như Bản đồ của Apple đưa ghim ra khỏi thẻ.
    func revealHighlight() {
        guard needsReveal else { return }
        needsReveal = false
        guard let content, let path = highlightLayer.path, bounds.width > 20, bounds.height > 20 else { return }
        let visible = visibleRect.insetBy(dx: 12, dy: 12)
        var target = content.convert(path.boundingBoxOfPath, to: self)
        if target.width > visible.width || target.height > visible.height {
            target = CGRect(x: target.midX - 30, y: target.midY - 30, width: 60, height: 60)
        }
        let dx = target.minX < visible.minX ? target.minX - visible.minX : max(0, target.maxX - visible.maxX)
        let dy = target.minY < visible.minY ? target.minY - visible.minY : max(0, target.maxY - visible.maxY)
        guard dx != 0 || dy != 0 else { return }
        let offset = clampedOffset(CGPoint(x: scrollView.contentOffset.x + dx, y: scrollView.contentOffset.y + dy))
        UIView.animate(withDuration: 0.3, delay: 0, options: [.curveEaseInOut, .allowUserInteraction, .beginFromCurrentState]) {
            self.scrollView.contentOffset = offset
        }
    }

    /// Phóng quanh một điểm của khung (nút phóng: giữa phần nhìn thấy).
    func zoom(by factor: CGFloat, around point: CGPoint? = nil) {
        guard let content else { return }
        let anchor = point ?? CGPoint(x: visibleRect.midX, y: visibleRect.midY)
        let inContent = convert(anchor, to: content)
        let zoom = min(max(scrollView.zoomScale * factor, scrollView.minimumZoomScale), scrollView.maximumZoomScale)
        UIView.animate(withDuration: 0.3, delay: 0, options: [.curveEaseInOut, .allowUserInteraction]) {
            self.scrollView.zoomScale = zoom
            self.updateInsets()
            self.scrollView.contentOffset = self.clampedOffset(CGPoint(x: inContent.x * zoom - anchor.x,
                                                                       y: inContent.y * zoom - anchor.y))
        } completion: { _ in
            self.zoomChanged()
        }
    }

    func viewForZooming(in scrollView: UIScrollView) -> UIView? { content }

    func scrollViewDidZoom(_ scrollView: UIScrollView) {
        updateInsets()
        zoomChanged()
    }

    /// Nét ranh thửa giữ một độ dày trên màn hình; thước tỉ lệ theo mức phóng.
    private func zoomChanged() {
        let zoom = scrollView.zoomScale
        CATransaction.begin()
        CATransaction.setDisableActions(true)
        highlightLayer.lineWidth = 3 / zoom
        CATransaction.commit()
        viewport?.set(pointsPerMeter: k * zoom)
    }

    private func updateHighlight() {
        CATransaction.begin()
        CATransaction.setDisableActions(true)
        defer { CATransaction.commit() }
        guard highlight.count > 2 else {
            highlightLayer.path = nil
            return
        }
        let path = CGMutablePath()
        path.addLines(between: highlight.map(contentPoint))
        path.closeSubpath()
        highlightLayer.path = path
        highlightLayer.lineWidth = 3 / scrollView.zoomScale
    }

    // MARK: Chạm

    @objc private func tapped(_ gesture: UITapGestureRecognizer) {
        guard let content, let point = worldPoint(gesture.location(in: content)) else { return }
        // Chạm trượt nhãn: nhận nhãn trong khoảng 22 điểm quanh ngón tay.
        onPick?(point, Double(22 / (k * scrollView.zoomScale)))
    }

    @objc private func doubleTapped(_ gesture: UITapGestureRecognizer) {
        zoom(by: 2, around: gesture.location(in: self))
    }

    @objc private func twoFingerTapped(_ gesture: UITapGestureRecognizer) {
        zoom(by: 0.5, around: gesture.location(in: self))
    }

    @objc private func pressed(_ gesture: UILongPressGestureRecognizer) {
        guard gesture.state == .began, let content, let point = worldPoint(gesture.location(in: content)) else { return }
        UIImpactFeedbackGenerator(style: .light).impactOccurred()
        onProbe?(point)
    }
}

/// Những gì một ô cần để vẽ, chụp lại một lần: ô vẽ ở nhiều luồng nền cùng lúc.
struct MapRenderState: @unchecked Sendable {
    let scene: MapScene
    let overlay: MapOverlay?
    /// Điểm nội dung cho một mét ở mức phóng 1.
    let k: CGFloat
    let colors: [CGColor]
    let background: CGColor
    let basemap: MapBasemap
    let hiddenLevels: Set<Int>
    let darkBackground: Bool
    /// Điểm ảnh cho một điểm màn hình: lấy lại khi khung vào cửa sổ.
    var screenScale: CGFloat

    init(scene: MapScene, overlay: MapOverlay?, k: CGFloat, darkBackground: Bool, basemap: MapBasemap, hiddenLevels: Set<Int>,
         screenScale: CGFloat) {
        self.scene = scene
        self.overlay = overlay
        self.darkBackground = darkBackground
        self.k = k
        self.basemap = basemap
        colors = (0..<256).map { MapPalette.color($0, in: scene.palette, darkBackground: darkBackground) }
        background = darkBackground ? CGColor(gray: 0.04, alpha: 1) : CGColor(gray: 1, alpha: 1)
        self.hiddenLevels = hiddenLevels
        self.screenScale = max(screenScale, 1)
    }

    func color(_ index: Int) -> CGColor { colors.indices.contains(index) ? colors[index] : colors[0] }
}

/// Lớp ô: hiện ô mới nhanh, không mờ dần lâu như mặc định.
private final class MapTiledLayer: CATiledLayer {
    override class func fadeDuration() -> CFTimeInterval { 0.06 }
}

/// Nội dung của khung cuộn: mỗi ô vẽ ở luồng nền theo `MapRenderState` đang giữ.
final class MapTileView: UIView {
    override class var layerClass: AnyClass { MapTiledLayer.self }

    private let lock = NSLock()
    private var current: MapRenderState?

    var state: MapRenderState? {
        get { lock.withLock { current } }
        set {
            lock.withLock { current = newValue }
            layer.setNeedsDisplay()
        }
    }

    init(frame: CGRect, levelsOfDetailBias bias: Int) {
        super.init(frame: frame)
        let tiled = layer as! CATiledLayer
        tiled.levelsOfDetailBias = bias
        // Thu nhỏ tới 1/16 cỡ nội dung vẫn có ô đúng mức.
        tiled.levelsOfDetail = bias + 5
        tiled.tileSize = CGSize(width: 512, height: 512)
        isOpaque = true
    }

    @available(*, unavailable)
    required init?(coder: NSCoder) { fatalError() }

    override func didMoveToWindow() {
        super.didMoveToWindow()
        guard let window, var state, state.screenScale != max(window.traitCollection.displayScale, 1) else { return }
        state.screenScale = max(window.traitCollection.displayScale, 1)
        self.state = state
    }

    /// `CATiledLayer` gọi ở luồng nền, mỗi ô một lần cho mỗi mức chi tiết; `rect` là ô, toạ độ nội dung.
    override func draw(_ rect: CGRect) {
        guard let state = state, let context = UIGraphicsGetCurrentContext() else { return }
        let tile = context.boundingBoxOfClipPath.intersection(rect)
        context.setFillColor(state.background)
        context.fill(tile)
        let scene = state.scene
        let k = state.k
        let height = scene.bounds.height
        // Điểm màn hình cho một điểm nội dung ở mức chi tiết của ô này (luỹ thừa của 2).
        let ctm = context.ctm
        let zoom = max(hypot(ctm.a, ctm.b) / state.screenScale, 1e-6)
        let metersPerPoint = 1 / (zoom * k)
        let visible = CGRect(x: tile.minX / k, y: height - tile.maxY / k, width: tile.width / k, height: tile.height / k)

        context.saveGState()
        context.translateBy(x: 0, y: height * k)
        context.scaleBy(x: k, y: -k)
        context.setLineCap(.round)
        context.setLineJoin(.round)

        if state.basemap != .none {
            MapBasemapStore.shared.draw(in: context, origin: scene.origin, visible: visible, metersPerPoint: metersPerPoint,
                                        style: state.basemap, observer: self) { [weak self] style, key in
                MainActor.assumeIsolated { self?.basemapLoaded(style, key) }
            }
        }

        let hidden = state.hiddenLevels
        // Nét dày nhất chừng 9 điểm: nới khung để nét sát mép ô không bị cắt.
        let pad = max(10 * metersPerPoint, 0.05)
        for stroke in scene.strokes where !hidden.contains(stroke.level) && stroke.box.insetBy(dx: -pad, dy: -pad).intersects(visible) {
            context.addPath(stroke.path)
            context.setStrokeColor(state.color(stroke.color))
            context.setLineWidth(MapPalette.lineWidth(stroke.weight) * metersPerPoint)
            if let dashes = MapPalette.dashes(stroke.style) {
                context.setLineDash(phase: 0, lengths: dashes.map { $0 * metersPerPoint })
            } else {
                context.setLineDash(phase: 0, lengths: [])
            }
            context.strokePath()
        }
        context.setLineDash(phase: 0, lengths: [])

        // Chữ thấp hơn chừng 3 điểm trên màn hình chỉ thành vệt, lại tốn công vẽ nhất: bỏ.
        let minimumHeight = 3 * metersPerPoint
        context.textMatrix = .identity
        for label in scene.labels where label.height >= minimumHeight && !hidden.contains(label.level) && label.box.intersects(visible) {
            context.saveGState()
            context.translateBy(x: label.origin.x, y: label.origin.y)
            if label.rotation != 0 { context.rotate(by: label.rotation) }
            context.scaleBy(x: label.scale, y: label.scale)
            context.textPosition = .zero
            context.setFillColor(state.color(label.color))
            CTLineDraw(label.line, context)
            context.restoreGState()
        }
        // Bộ so sánh (tờ 2 cấp): ô vẽ ở mức chi tiết cao hơn mức đang xem tới 2 lần, số thửa phóng 1,4 cho đọc được.
        state.overlay?.draw(in: context, pointsPerMeter: zoom * k, visible: visible, darkBackground: state.darkBackground, textScale: 1.4)
        context.restoreGState()
    }

    /// Ảnh nền của một ô vừa về: vẽ lại phần nội dung ô đó phủ (mọi mức chi tiết).
    private func basemapLoaded(_ style: MapBasemap, _ key: MapTileKey) {
        guard let state, state.basemap == style else { return }
        let box = MapBasemapStore.shared.tile(key).box
        let scene = state.scene, k = state.k
        let low = scene.local(MapPoint(box.minX, box.minY)), high = scene.local(MapPoint(box.maxX, box.maxY))
        let rect = CGRect(x: low.x * k, y: (scene.bounds.height - high.y) * k, width: (high.x - low.x) * k,
                          height: (high.y - low.y) * k).insetBy(dx: -2, dy: -2).intersection(bounds)
        if !rect.isNull { layer.setNeedsDisplay(rect) }
    }
}

/// Mức phóng hiện tại cho thước tỉ lệ; báo ra SwiftUI chỉ khi đổi đáng kể để chụm không làm dựng lại cả màn.
@MainActor
final class MapViewport: ObservableObject {
    @Published private(set) var pointsPerMeter: CGFloat = 0

    func set(pointsPerMeter value: CGFloat) {
        guard value.isFinite, value > 0 else { return }
        if pointsPerMeter == 0 || abs(value - pointsPerMeter) / pointsPerMeter > 0.01 { pointsPerMeter = value }
    }
}

/// Lệnh từ nút SwiftUI tới khung vẽ.
@MainActor
final class MapCanvasController {
    fileprivate weak var view: MapCanvasView?
    let viewport = MapViewport()

    func zoomIn() { view?.zoom(by: 2) }
    func zoomOut() { view?.zoom(by: 0.5) }
    func fitSheet() { view?.fitSheet() }
}

struct MapCanvas: UIViewRepresentable {
    let scene: MapScene?
    let overlay: MapOverlay?
    let highlight: [MapPoint]
    let focus: MapFocus?
    let darkBackground: Bool
    let basemap: MapBasemap
    let hiddenLevels: Set<Int>
    let obscured: UIEdgeInsets
    let controller: MapCanvasController
    let onPick: (MapPoint, Double) -> Void
    let onProbe: (MapPoint) -> Void

    func makeUIView(context: Context) -> MapCanvasView {
        let view = MapCanvasView()
        controller.view = view
        view.viewport = controller.viewport
        return view
    }

    func updateUIView(_ view: MapCanvasView, context: Context) {
        controller.view = view
        view.viewport = controller.viewport
        view.onPick = onPick
        view.onProbe = onProbe
        view.update(scene: scene, overlay: overlay, highlight: highlight, darkBackground: darkBackground, basemap: basemap,
                    hiddenLevels: hiddenLevels, obscured: obscured)
        if let focus, scene != nil { view.focus(focus) }
        view.revealHighlight()
    }
}

/// Thước tỉ lệ: độ dài tròn (1, 2, 5 × 10ⁿ mét) gần 90 điểm màn hình.
struct MapScaleBar: View {
    @ObservedObject var viewport: MapViewport
    let dark: Bool

    var body: some View {
        if viewport.pointsPerMeter > 0 {
            let target = 90 / viewport.pointsPerMeter
            let power = pow(10, floor(log10(target)))
            let meters = [1, 2, 5, 10].map { $0 * power }.last { $0 <= target } ?? power
            let length = meters * viewport.pointsPerMeter
            let color: Color = dark ? .white.opacity(0.8) : .black.opacity(0.7)
            VStack(alignment: .center, spacing: 1) {
                Text(meters >= 1000 ? "\(Self.number(meters / 1000)) km" : "\(Self.number(meters)) m")
                    .font(.caption2.monospacedDigit())
                    .foregroundStyle(color)
                Path { path in
                    path.move(to: CGPoint(x: 0.75, y: 0))
                    path.addLine(to: CGPoint(x: 0.75, y: 5))
                    path.addLine(to: CGPoint(x: length - 0.75, y: 5))
                    path.addLine(to: CGPoint(x: length - 0.75, y: 0))
                }
                .stroke(color, lineWidth: 1.5)
                .frame(width: length, height: 6)
            }
            .padding(.horizontal, 6)
            .padding(.vertical, 3)
            .background(.ultraThinMaterial, in: RoundedRectangle(cornerRadius: 6))
            .accessibilityElement(children: .ignore)
            .accessibilityLabel("Thước tỉ lệ \(meters >= 1000 ? Self.number(meters / 1000) + " ki lô mét" : Self.number(meters) + " mét")")
        }
    }

    private static func number(_ value: CGFloat) -> String {
        value >= 1 ? String(Int(value.rounded())) : String(format: "%g", Double(value)).replacingOccurrences(of: ".", with: ",")
    }
}
