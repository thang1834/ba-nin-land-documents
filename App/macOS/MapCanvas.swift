import AppKit
import SmartDocCore
import SwiftUI

/// Khung vẽ bản đồ: kéo để di, cuộn hai ngón để di, chụm hoặc cuộn bánh xe để phóng quanh con trỏ, bấm đúp để phóng to,
/// bấm một lần để chọn thửa. Toạ độ VN-2000 dưới con trỏ và thước tỉ lệ vẽ ngay trên khung, không đi qua SwiftUI để rê
/// chuột không làm dựng lại cả giao diện.
final class MapCanvasView: NSView {
    var scene: MapScene? {
        didSet {
            guard scene !== oldValue else { return }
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
    /// Khung cần đưa vào giữa (toạ độ cảnh) khi khung vẽ chưa có kích thước, áp ở lần vẽ đầu.
    private var pendingFocus: (rect: CGRect, minimum: CGFloat)?
    var focusID: UUID?
    var darkBackground = false { didSet { if darkBackground != oldValue { needsDisplay = true } } }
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

    private var viewport: CGRect {
        let size = CGSize(width: bounds.width / scale, height: bounds.height / scale)
        return CGRect(x: center.x - size.width / 2, y: center.y - size.height / 2, width: size.width, height: size.height)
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

    override func draw(_ dirtyRect: NSRect) {
        guard let context = NSGraphicsContext.current?.cgContext else { return }
        if let pendingFocus, bounds.width > 20 {
            fit(pendingFocus.rect, minimum: pendingFocus.minimum)
        } else if needsFit, scene != nil, bounds.width > 20 {
            fitSheet()
        }
        let background = darkBackground ? CGColor(gray: 0.04, alpha: 1) : CGColor(gray: 1, alpha: 1)
        context.setFillColor(background)
        context.fill(bounds)
        guard let scene else { return }

        let visible = viewport
        context.saveGState()
        context.translateBy(x: bounds.midX, y: bounds.midY)
        context.scaleBy(x: scale, y: scale)
        context.translateBy(x: -center.x, y: -center.y)
        context.setLineCap(.round)
        context.setLineJoin(.round)

        if let highlightPath {
            context.addPath(highlightPath)
            context.setFillColor(NSColor.controlAccentColor.withAlphaComponent(darkBackground ? 0.35 : 0.18).cgColor)
            context.fillPath()
        }

        let hidden = hiddenLevels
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

        if let highlightPath {
            context.addPath(highlightPath)
            context.setStrokeColor(NSColor.controlAccentColor.cgColor)
            context.setLineWidth(2.5 / scale)
            context.strokePath()
        }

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
        context.restoreGState()
        drawScaleBar(in: context)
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

    override func keyDown(with event: NSEvent) {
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
    let highlight: [MapPoint]
    let focus: MapFocus?
    let darkBackground: Bool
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
        view.darkBackground = darkBackground
        view.hiddenLevels = hiddenLevels
        view.onPick = onPick
        view.highlight = highlight
        if let focus, focus.id != view.focusID, let scene {
            view.focusID = focus.id
            view.fit(scene.localRect(focus.rect), minimum: focus.minimum)
        }
    }
}

enum MapFormat {
    /// Toạ độ kiểu "2 345 678,12": cách nhóm nghìn bằng dấu cách, phẩy thập phân.
    static func coordinate(_ value: Double) -> String {
        let formatter = NumberFormatter()
        formatter.numberStyle = .decimal
        formatter.groupingSeparator = " "
        formatter.decimalSeparator = ","
        formatter.minimumFractionDigits = 2
        formatter.maximumFractionDigits = 2
        return formatter.string(from: NSNumber(value: value)) ?? String(value)
    }

    /// Diện tích kiểu "245,6 m²".
    static func area(_ value: Double) -> String {
        let formatter = NumberFormatter()
        formatter.numberStyle = .decimal
        formatter.groupingSeparator = "."
        formatter.decimalSeparator = ","
        formatter.minimumFractionDigits = 0
        formatter.maximumFractionDigits = 1
        return (formatter.string(from: NSNumber(value: value)) ?? String(value)) + " m²"
    }

    static func length(_ value: Double) -> String {
        let formatter = NumberFormatter()
        formatter.numberStyle = .decimal
        formatter.decimalSeparator = ","
        formatter.groupingSeparator = "."
        formatter.minimumFractionDigits = 2
        formatter.maximumFractionDigits = 2
        return formatter.string(from: NSNumber(value: value)) ?? String(value)
    }
}
