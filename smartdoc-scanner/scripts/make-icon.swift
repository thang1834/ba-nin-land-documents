import AppKit

// Vẽ icon: trang giấy trong khung quét. Chạy: swift scripts/make-icon.swift <thư mục đích>
let out = URL(fileURLWithPath: CommandLine.arguments[1])

func draw(_ size: Int) -> Data {
    let s = CGFloat(size)
    let rep = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: size, pixelsHigh: size, bitsPerSample: 8,
                               samplesPerPixel: 4, hasAlpha: true, isPlanar: false,
                               colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0)!
    NSGraphicsContext.saveGraphicsState()
    NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep: rep)
    let body = NSRect(x: s * 0.1, y: s * 0.1, width: s * 0.8, height: s * 0.8)
    NSGradient(starting: NSColor(calibratedRed: 0.13, green: 0.52, blue: 0.95, alpha: 1),
               ending: NSColor(calibratedRed: 0.05, green: 0.27, blue: 0.70, alpha: 1))!
        .draw(in: NSBezierPath(roundedRect: body, xRadius: s * 0.18, yRadius: s * 0.18), angle: -90)
    let page = NSRect(x: s * 0.33, y: s * 0.25, width: s * 0.34, height: s * 0.5)
    NSColor.white.setFill()
    NSBezierPath(roundedRect: page, xRadius: s * 0.025, yRadius: s * 0.025).fill()
    NSColor(calibratedRed: 0.13, green: 0.52, blue: 0.95, alpha: 0.75).setFill()
    for i in 0..<4 {
        let w = i == 3 ? s * 0.13 : s * 0.22
        NSBezierPath(roundedRect: NSRect(x: s * 0.39, y: s * (0.62 - CGFloat(i) * 0.075), width: w, height: s * 0.028),
                     xRadius: s * 0.014, yRadius: s * 0.014).fill()
    }
    NSColor.white.setStroke()
    let line = s * 0.032, a = s * 0.25, b = s * 0.75, c = s * 0.1
    for (x, y, dx, dy) in [(a, a, c, c), (b, a, -c, c), (a, b, c, -c), (b, b, -c, -c)] as [(CGFloat, CGFloat, CGFloat, CGFloat)] {
        let path = NSBezierPath()
        path.lineWidth = line
        path.lineCapStyle = .round
        path.lineJoinStyle = .round
        path.move(to: NSPoint(x: x + dx, y: y))
        path.line(to: NSPoint(x: x, y: y))
        path.line(to: NSPoint(x: x, y: y + dy))
        path.stroke()
    }
    NSGraphicsContext.restoreGraphicsState()
    return rep.representation(using: .png, properties: [:])!
}

for size in [16, 32, 64, 128, 256, 512, 1024] {
    try! draw(size).write(to: out.appendingPathComponent("icon_\(size).png"))
}
