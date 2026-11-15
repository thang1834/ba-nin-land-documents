import AppKit
import SmartDocCore
import SwiftUI

/// Khung vẽ bản đồ: kéo để di, cuộn hai ngón để di, chụm hoặc cuộn bánh xe để phóng quanh con trỏ, bấm đúp để phóng to,
/// bấm một lần để chọn thửa, mũi tên để di. Toạ độ VN-2000 dưới con trỏ và thước tỉ lệ vẽ ngay trên khung, không đi qua
/// SwiftUI để rê chuột không làm dựng lại cả giao diện.
final class MapCanvasView: NSView {
    var scene: MapScene? {
        didSet {
            guard scene !== oldValue else { return }
            snapshot = nil
            highlightPath = scene?.path(for: highlight)
            if scene != nil { needsFit = true }
            needsDisplay = true
        }
    }
    /// Ranh thửa đang chọn, toạ độ file.
    var highlight: [MapPoint] = [] {
        didSet {
            guard highlight != oldValue else { return }
            highlightPath = scene?.path(for: highlight)
            needsDisplay = true
        }
    }
    private var highlightPath: CGPath?
    /// Bộ so sánh vẽ chồng (tờ 2 cấp), đã dựng theo toạ độ cảnh của `scene`.
    var overlay: MapOverlay? { didSet { if overlay !== oldValue { needsDisplay = true } } }
    /// Khung cần đưa vào giữa (toạ độ cảnh) khi khung vẽ chưa có kích thước, áp ở lần vẽ đầu.
    private var pendingFocus: (rect: CGRect, minimum: CGFloat)?
    var focusID: UUID?
    var darkBackground = false { didSet { if darkBackground != oldValue { needsDisplay = true } } }
    /// Ảnh nền (Apple, Google) vẽ ngay dưới ảnh nét và chữ, không vào ảnh vẽ sẵn: ô ảnh về lúc nào vẽ thêm lúc ấy.
    var basemap = MapBasemap.none { didSet { if basemap != oldValue { needsDisplay = true } } }
    var hiddenLevels: Set<Int> = [] { didSet { if hiddenLevels != oldValue { needsDisplay = true } } }
    var onPick: ((MapPoint) -> Void)?

    /// Tâm màn hình theo toạ độ cảnh và số điểm màn hình cho một mét.
    private var center = CGPoint.zero
    private var scale: CGFloat = 1
    private var needsFit = false
    private var dragStart: NSPoint?
    private var dragMoved = false
    private var cursor: CGPoint?
    private let readout = NSTextField(labelWithString: "")

    override init(frame: NSRect) {
        super.init(frame: frame)
        wantsLayer = true
        layerContentsRedrawPolicy = .onSetNeedsDisplay
        readout.font = .monospacedDigitSystemFont(ofSize: 11, weight: .regular)
        readout.textColor = .secondaryLabelColor
        readout.translatesAutoresizingMaskIntoConstraints = false
        addSubview(readout)
        NSLayoutConstraint.activate([
            readout.leadingAnchor.constraint(equalTo: leadingAnchor, constant: 10),
            readout.bottomAnchor.constraint(equalTo: bottomAnchor, constant: -8),
        ])
        setAccessibilityRole(.image)
        setAccessibilityLabel("Bản đồ")
    }

    @available(*, unavailable)
    required init?(coder: NSCoder) { fatalError() }

    override var isFlipped: Bool { false }
    override var acceptsFirstResponder: Bool { true }
    override var isOpaque: Bool { true }

    override func updateTrackingAreas() {
        super.updateTrackingAreas()
        trackingAreas.forEach(removeTrackingArea)
        addTrackingArea(NSTrackingArea(rect: bounds, options: [.mouseMoved, .mouseEnteredAndExited, .activeInKeyWindow, .inVisibleRect],
                                       owner: self))
    }

    override func setFrameSize(_ newSize: NSSize) {
        super.setFrameSize(newSize)
        needsDisplay = true
    }

    // MARK: Đổi toạ độ

    private func toScene(_ point: NSPoint) -> CGPoint {
        CGPoint(x: (point.x - bounds.midX) / scale + center.x, y: (point.y - bounds.midY) / scale + center.y)
    }

    /// Đưa khung (toạ độ cảnh) vào giữa màn hình, chừa lề; khung quá nhỏ (một thửa vài mét) thì giữ tối thiểu `minimum` mét.
    func fit(_ rect: CGRect, minimum: CGFloat = 40) {
        guard !rect.isNull else { return }
        guard bounds.width > 20, bounds.height > 20 else {
            pendingFocus = (rect, minimum)
            needsDisplay = true
            return
        }
        pendingFocus = nil
        let width = max(rect.width, minimum) * 1.15, height = max(rect.height, minimum) * 1.15
        scale = min(bounds.width / width, bounds.height / height)
        center = CGPoint(x: rect.midX, y: rect.midY)
        needsFit = false
        renderNow = true
        needsDisplay = true
        updateReadout()
    }

    func fitSheet() {
        if let scene {
            needsFit = false
            fit(scene.bounds, minimum: 1)
        }
    }

    func zoom(by factor: CGFloat, around point: NSPoint? = nil) {
        let anchor = point ?? NSPoint(x: bounds.midX, y: bounds.midY)
        let before = toScene(anchor)
        scale = min(max(scale * factor, 0.002), 400)
        let after = toScene(anchor)
        center.x += before.x - after.x
        center.y += before.y - after.y
        needsDisplay = true
        updateReadout()
    }

    // MARK: Vẽ

    /// Nét và chữ của tờ vẽ sẵn thành ảnh, rộng hơn khung một chút. Kéo, cuộn, chụm chỉ dời hay co giãn ảnh này (vài ms),
    /// ảnh đúng khung mới vẽ lại ở nền. Vẽ thẳng cả tờ mỗi khung hình mất khoảng 300 ms ở tờ nặng (DC 30 Cẩm Lý, 54 nghìn
    /// đoạn, M3 Pro): kéo, phóng khi xem cả tờ chỉ được ba khung một giây.
    private struct Snapshot: @unchecked Sendable {
        let image: CGImage
        let key: SnapshotKey
        /// Tâm ảnh (toạ độ cảnh), số điểm màn hình cho một mét và cỡ ảnh (điểm) lúc vẽ.
        let center: CGPoint
        let scale: CGFloat
        let size: CGSize
        /// Hệ màu của cửa sổ lúc vẽ: ảnh cùng hệ màu thì đặt lên khỏi phải đổi màu từng điểm ảnh mỗi khung.
        let colorSpace: CGColorSpace
    }

    /// Đổi một trong các thứ này thì ảnh cũ không dùng được, vẽ lại ngay.
    private struct SnapshotKey: Equatable {
        let scene: ObjectIdentifier
        let overlay: ObjectIdentifier?
        /// Có ảnh nền: ảnh vẽ sẵn trong suốt, chỉ có nét và chữ.
        let transparent: Bool
        let darkBackground: Bool
        let hiddenLevels: Set<Int>
        let pixelScale: CGFloat
    }

    private struct RenderJob: @unchecked Sendable {
        let scene: MapScene
        let overlay: MapOverlay?
        let key: SnapshotKey
        let center: CGPoint
        let scale: CGFloat
        let size: CGSize
        let colorSpace: CGColorSpace
    }

    private var snapshot: Snapshot?
    private var renderTask: Task<Void, Never>?
    /// Khung đã dời trong lúc đang vẽ ở nền: vẽ xong lượt ấy thì vẽ tiếp theo khung mới nhất.
    private var renderAgain = false
    /// Tăng mỗi lượt vẽ; ảnh vẽ ở nền về sau một lượt vẽ ngay thì bỏ.
    private var generation = 0
    /// Nhảy hẳn tới chỗ khác (xem cả tờ, tới thửa): vẽ ngay cho nét, không qua ảnh cũ phóng nhòe.
    private var renderNow = false
    private var colorSpace = CGColorSpace(name: CGColorSpace.sRGB) ?? CGColorSpaceCreateDeviceRGB()

    private nonisolated static func background(darkBackground: Bool) -> CGColor {
        darkBackground ? CGColor(gray: 0.04, alpha: 1) : CGColor(gray: 1, alpha: 1)
    }

    private var snapshotKey: SnapshotKey? {
        guard let scene else { return nil }
        return SnapshotKey(scene: ObjectIdentifier(scene), overlay: overlay.map(ObjectIdentifier.init), transparent: basemap != .none,
                           darkBackground: darkBackground, hiddenLevels: hiddenLevels,
                           pixelScale: window?.backingScaleFactor ?? 2)
    }

    /// Ảnh rộng hơn khung mỗi bên 15 % (số điểm tròn, để ảnh đúng khung trùng điểm ảnh màn hình): kéo hay thu nhỏ một
    /// chút không lộ khoảng trống.
    private var snapshotSize: CGSize {
        CGSize(width: bounds.width + 2 * (bounds.width * 0.15).rounded(), height: bounds.height + 2 * (bounds.height * 0.15).rounded())
    }

    private func renderJob() -> RenderJob? {
        guard let scene, let key = snapshotKey else { return nil }
        return RenderJob(scene: scene, overlay: overlay, key: key, center: center, scale: scale, size: snapshotSize, colorSpace: colorSpace)
    }

    private func isCurrent(_ snapshot: Snapshot) -> Bool {
        snapshot.key == snapshotKey && snapshot.center == center && snapshot.scale == scale && snapshot.size == snapshotSize
            && snapshot.colorSpace == colorSpace
    }

    override func viewDidChangeBackingProperties() {
        super.viewDidChangeBackingProperties()
        needsDisplay = true
    }

    override func draw(_ dirtyRect: NSRect) {
        guard let context = NSGraphicsContext.current?.cgContext else { return }
        if let space = context.colorSpace { colorSpace = space }
        if let pendingFocus, bounds.width > 20 {
            fit(pendingFocus.rect, minimum: pendingFocus.minimum)
        } else if needsFit, scene != nil, bounds.width > 20 {
            fitSheet()
        }
        context.setFillColor(Self.background(darkBackground: darkBackground))
        context.fill(bounds)
        guard let scene else { return }
        if basemap != .none { drawBasemap(scene, in: context) }
        if renderNow || snapshot?.key != snapshotKey, let job = renderJob() {
            renderNow = false
            generation += 1
            snapshot = Self.render(job)
        }
        if let snapshot {
            drawSnapshot(snapshot, in: context)
            if !isCurrent(snapshot) { scheduleRender() }
        }
        drawHighlight(in: context)
        drawScaleBar(in: context)
    }

    /// Ô ảnh nền phủ khung đang xem; ô chưa có thì vẽ tạm ô cha, ảnh về thì vẽ lại.
    private func drawBasemap(_ scene: MapScene, in context: CGContext) {
        let visible = CGRect(x: center.x - bounds.width / scale / 2, y: center.y - bounds.height / scale / 2,
                             width: bounds.width / scale, height: bounds.height / scale)
        context.saveGState()
        context.translateBy(x: bounds.midX, y: bounds.midY)
        context.scaleBy(x: scale, y: scale)
        context.translateBy(x: -center.x, y: -center.y)
        MapBasemapStore.shared.draw(in: context, origin: scene.origin, visible: visible, metersPerPoint: 1 / scale,
                                    style: basemap, observer: self) { [weak self] style, _ in
            MainActor.assumeIsolated {
                guard let self, self.basemap == style else { return }
                self.needsDisplay = true
            }
        }
        context.restoreGState()
    }

    /// Ảnh vẽ sẵn đặt theo khung đang xem: cùng tỉ lệ thì chỉ dời, khớp điểm ảnh màn hình; khác tỉ lệ thì co giãn tạm.
    private func drawSnapshot(_ snapshot: Snapshot, in context: CGContext) {
        let factor = scale / snapshot.scale
        let mid = CGPoint(x: (snapshot.center.x - center.x) * scale + bounds.midX, y: (snapshot.center.y - center.y) * scale + bounds.midY)
        let size = CGSize(width: snapshot.size.width * factor, height: snapshot.size.height * factor)
        var origin = CGPoint(x: mid.x - size.width / 2, y: mid.y - size.height / 2)
        context.saveGState()
        if factor == 1 {
            let pixel = snapshot.key.pixelScale
            origin = CGPoint(x: (origin.x * pixel).rounded() / pixel, y: (origin.y * pixel).rounded() / pixel)
            context.interpolationQuality = .none
        } else {
            context.interpolationQuality = .medium
        }
        context.draw(snapshot.image, in: CGRect(origin: origin, size: size))
        context.restoreGState()
    }

    /// Vẽ lại ảnh ở nền theo khung đang xem; đang vẽ dở thì xong lượt ấy rồi vẽ tiếp theo khung mới nhất.
    private func scheduleRender() {
        guard renderTask == nil else {
            renderAgain = true
            return
        }
        guard let job = renderJob() else { return }
        generation += 1
        let mine = generation
        renderTask = Task { [weak self] in
            let snapshot = await Task.detached(priority: .userInitiated) { MapCanvasView.render(job) }.value
            guard let self else { return }
            self.renderTask = nil
            if mine == self.generation, let snapshot {
                self.snapshot = snapshot
                self.needsDisplay = true
            } else if self.renderAgain {
                self.needsDisplay = true
            }
            self.renderAgain = false
        }
    }

    /// Thửa đang chọn vẽ đè lên ảnh, để chọn thửa khác không phải vẽ lại cả tờ: phần trong thửa vẽ lại riêng trên lớp tô,
    /// nét và chữ trong thửa nằm trên lớp tô như khi vẽ cả tờ.
    private func drawHighlight(in context: CGContext) {
        guard let highlightPath, let scene else { return }
        context.saveGState()
        context.translateBy(x: bounds.midX, y: bounds.midY)
        context.scaleBy(x: scale, y: scale)
        context.translateBy(x: -center.x, y: -center.y)
        context.saveGState()
        context.addPath(highlightPath)
        context.clip()
        let area = highlightPath.boundingBoxOfPath
        // Có ảnh nền thì giữ ảnh nền dưới lớp tô.
        if basemap == .none {
            context.setFillColor(Self.background(darkBackground: darkBackground))
            context.fill(area)
        }
        context.setFillColor(NSColor.controlAccentColor.withAlphaComponent(darkBackground ? 0.35 : 0.18).cgColor)
        context.fill(area)
        Self.drawContent(scene, in: context, visible: area, scale: scale, darkBackground: darkBackground, hidden: hiddenLevels)
        overlay?.draw(in: context, pointsPerMeter: scale, visible: area, darkBackground: darkBackground)
        context.restoreGState()
        context.addPath(highlightPath)
        context.setStrokeColor(NSColor.controlAccentColor.cgColor)
        context.setLineWidth(2.5 / scale)
        context.strokePath()
        context.restoreGState()
    }

    /// Vẽ nét và chữ của tờ vào một ảnh. Chạy được ngoài luồng chính: cảnh dựng sẵn và không đổi.
    private nonisolated static func render(_ job: RenderJob) -> Snapshot? {
        let pixel = job.key.pixelScale
        guard let context = CGContext(data: nil, width: Int((job.size.width * pixel).rounded(.up)),
                                      height: Int((job.size.height * pixel).rounded(.up)), bitsPerComponent: 8, bytesPerRow: 0,
                                      space: job.colorSpace,
                                      bitmapInfo: CGImageAlphaInfo.premultipliedFirst.rawValue | CGBitmapInfo.byteOrder32Little.rawValue)
        else { return nil }
        context.scaleBy(x: pixel, y: pixel)
        let bounds = CGRect(origin: .zero, size: job.size)
        if !job.key.transparent {
            context.setFillColor(background(darkBackground: job.key.darkBackground))
            context.fill(bounds)
        }
        let scale = job.scale
        let visible = CGRect(x: job.center.x - job.size.width / scale / 2, y: job.center.y - job.size.height / scale / 2,
                             width: job.size.width / scale, height: job.size.height / scale)
        context.translateBy(x: bounds.midX, y: bounds.midY)
        context.scaleBy(x: scale, y: scale)
        context.translateBy(x: -job.center.x, y: -job.center.y)
        drawContent(job.scene, in: context, visible: visible, scale: scale, darkBackground: job.key.darkBackground,
                    hidden: job.key.hiddenLevels)
        job.overlay?.draw(in: context, pointsPerMeter: scale, visible: visible, darkBackground: job.key.darkBackground)
        guard let image = context.makeImage() else { return nil }
        return Snapshot(image: image, key: job.key, center: job.center, scale: job.scale, size: job.size, colorSpace: job.colorSpace)
    }

    /// Nét và chữ của tờ nằm trong khung `visible` (toạ độ cảnh); ngữ cảnh đã đặt phép đổi toạ độ cảnh.
    private nonisolated static func drawContent(_ scene: MapScene, in context: CGContext, visible: CGRect, scale: CGFloat,
                                                darkBackground: Bool, hidden: Set<Int>) {
        context.setLineCap(.round)
        context.setLineJoin(.round)
        for stroke in scene.strokes where !hidden.contains(stroke.level) && stroke.box.insetBy(dx: -1, dy: -1).intersects(visible) {
            context.addPath(stroke.path)
            context.setStrokeColor(MapPalette.color(stroke.color, in: scene.palette, darkBackground: darkBackground))
            context.setLineWidth(MapPalette.lineWidth(stroke.weight) / scale)
            if let dashes = MapPalette.dashes(stroke.style) {
                context.setLineDash(phase: 0, lengths: dashes.map { $0 / scale })
            } else {
                context.setLineDash(phase: 0, lengths: [])
            }
            context.strokePath()
        }
        context.setLineDash(phase: 0, lengths: [])

        // Chữ nhỏ hơn khoảng 3 điểm trên màn hình chỉ thành vệt, lại tốn công vẽ nhất: bỏ.
        let minimumHeight = 3 / scale
        for label in scene.labels where label.height >= minimumHeight && !hidden.contains(label.level) && label.box.intersects(visible) {
            context.saveGState()
            context.translateBy(x: label.origin.x, y: label.origin.y)
            if label.rotation != 0 { context.rotate(by: label.rotation) }
            context.scaleBy(x: label.scale, y: label.scale)
            context.textPosition = .zero
            context.setFillColor(MapPalette.color(label.color, in: scene.palette, darkBackground: darkBackground))
            // Dòng CoreText dựng không có màu riêng: lấy màu tô của ngữ cảnh.
            CTLineDraw(label.line, context)
            context.restoreGState()
        }
    }

    /// Thước tỉ lệ ở góc dưới phải: độ dài tròn (1, 2, 5 × 10ⁿ mét) gần 100 điểm màn hình.
    private func drawScaleBar(in context: CGContext) {
        let target = 100 / scale
        let power = pow(10, floor(log10(target)))
        let meters = [1, 2, 5, 10].map { $0 * power }.last { $0 <= target } ?? power
        let length = meters * scale
        let right = bounds.maxX - 14, y: CGFloat = 14
        let color = darkBackground ? NSColor.white : NSColor.black
        context.setStrokeColor(color.withAlphaComponent(0.7).cgColor)
        context.setLineWidth(1.5)
        context.move(to: CGPoint(x: right - length, y: y + 4))
        context.addLine(to: CGPoint(x: right - length, y: y))
        context.addLine(to: CGPoint(x: right, y: y))
        context.addLine(to: CGPoint(x: right, y: y + 4))
        context.strokePath()
        let text = meters >= 1000 ? "\(Self.number(meters / 1000)) km" : "\(Self.number(meters)) m"
        let string = NSAttributedString(string: text, attributes: [.font: NSFont.systemFont(ofSize: 10),
                                                                   .foregroundColor: color.withAlphaComponent(0.7)])
        let size = string.size()
        NSGraphicsContext.saveGraphicsState()
        string.draw(at: NSPoint(x: right - length / 2 - size.width / 2, y: y + 3))
        NSGraphicsContext.restoreGraphicsState()
    }

    private static func number(_ value: CGFloat) -> String {
        value >= 1 ? String(Int(value.rounded())) : String(format: "%g", Double(value))
    }

    /// Toạ độ dưới con trỏ theo cách ghi của hồ sơ địa chính: X là hướng Bắc, Y là hướng Đông (VN-2000), đến centimet.
    private func updateReadout() {
        guard let scene, let cursor else {
            readout.stringValue = ""
            return
        }
        let world = scene.world(cursor)
        readout.stringValue = "X \(MapFormat.coordinate(world.y))   Y \(MapFormat.coordinate(world.x))"
        readout.textColor = darkBackground ? NSColor.white.withAlphaComponent(0.7) : .secondaryLabelColor
    }

    // MARK: Chuột và phím

    override func mouseMoved(with event: NSEvent) {
        cursor = toScene(convert(event.locationInWindow, from: nil))
        updateReadout()
    }

    override func mouseExited(with event: NSEvent) {
        cursor = nil
        updateReadout()
    }

    override func mouseDown(with event: NSEvent) {
        window?.makeFirstResponder(self)
        dragStart = convert(event.locationInWindow, from: nil)
        dragMoved = false
        if event.clickCount == 2, let start = dragStart { zoom(by: 2, around: start) }
    }

    override func mouseDragged(with event: NSEvent) {
        guard dragStart != nil else { return }
        dragMoved = true
        center.x -= event.deltaX / scale
        center.y += event.deltaY / scale
        NSCursor.closedHand.set()
        needsDisplay = true
    }

    override func mouseUp(with event: NSEvent) {
        defer { dragStart = nil }
        NSCursor.arrow.set()
        guard !dragMoved, event.clickCount == 1, let scene else { return }
        let point = toScene(convert(event.locationInWindow, from: nil))
        onPick?(scene.world(point))
    }

    override func scrollWheel(with event: NSEvent) {
        let at = convert(event.locationInWindow, from: nil)
        if event.hasPreciseScrollingDeltas && !event.modifierFlags.contains(.command) {
            // Bàn di chuột: hai ngón là di bản đồ.
            center.x -= event.scrollingDeltaX / scale
            center.y += event.scrollingDeltaY / scale
            needsDisplay = true
        } else {
            let delta = event.hasPreciseScrollingDeltas ? event.scrollingDeltaY / 50 : event.scrollingDeltaY / 5
            zoom(by: pow(2, delta), around: at)
        }
        cursor = toScene(at)
        updateReadout()
    }

    override func magnify(with event: NSEvent) {
        zoom(by: 1 + event.magnification, around: convert(event.locationInWindow, from: nil))
    }

    /// Mũi tên dời bản đồ một phần năm khung, như Bản đồ của Apple.
    private static let arrows: [NSEvent.SpecialKey: CGVector] = [.leftArrow: CGVector(dx: -1, dy: 0), .rightArrow: CGVector(dx: 1, dy: 0),
                                                                 .upArrow: CGVector(dx: 0, dy: 1), .downArrow: CGVector(dx: 0, dy: -1)]

    override func keyDown(with event: NSEvent) {
        if let key = event.specialKey, let direction = Self.arrows[key] {
            center.x += direction.dx * bounds.width / scale / 5
            center.y += direction.dy * bounds.height / scale / 5
            needsDisplay = true
            return
        }
        switch event.charactersIgnoringModifiers {
        case "+", "=": zoom(by: 1.5)
        case "-", "_": zoom(by: 1 / 1.5)
        case "0": fitSheet()
        default: super.keyDown(with: event)
        }
    }
}

/// Lệnh từ nút SwiftUI tới khung vẽ.
@MainActor
final class MapCanvasController {
    fileprivate weak var view: MapCanvasView?

    func zoomIn() { view?.zoom(by: 1.6) }
    func zoomOut() { view?.zoom(by: 1 / 1.6) }
    func fitSheet() { view?.fitSheet() }

}

/// Yêu cầu đưa một khung (toạ độ file) vào giữa màn hình; mỗi yêu cầu một mã để chỉ áp một lần.
struct MapFocus: Equatable {
    let id = UUID()
    let rect: MapRect
    var minimum: Double = 40
}

struct MapCanvas: NSViewRepresentable {
    let scene: MapScene?
    let overlay: MapOverlay?
    let highlight: [MapPoint]
    let focus: MapFocus?
    let darkBackground: Bool
    let basemap: MapBasemap
    let hiddenLevels: Set<Int>
    let controller: MapCanvasController
    let onPick: (MapPoint) -> Void

    func makeNSView(context: Context) -> MapCanvasView {
        let view = MapCanvasView()
        controller.view = view
        return view
    }

    func updateNSView(_ view: MapCanvasView, context: Context) {
        controller.view = view
        view.scene = scene
        view.overlay = overlay
        view.darkBackground = darkBackground
        view.basemap = basemap
        view.hiddenLevels = hiddenLevels
        view.onPick = onPick
        view.highlight = highlight
        if let focus, focus.id != view.focusID, let scene {
            view.focusID = focus.id
            view.fit(scene.localRect(focus.rect), minimum: focus.minimum)
        }
    }
}
