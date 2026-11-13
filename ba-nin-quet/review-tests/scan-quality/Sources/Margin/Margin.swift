// swift run --package-path review-tests/scan-quality Margin
// Pass --verify to assert that fitting the page retains the ink on paper.
import CoreGraphics
import Foundation
import SmartDocCore

private struct ProbeError: Error, CustomStringConvertible {
    let description: String
    init(_ message: String) { description = message }
}

@main
enum MarginInkProbe {
    private static let width = 2032, height = 1427
    // Synthetic outline from the aggregate band profile used in ScanPaperEdgesTests.
    private static let left = [8,9,11,11,11,10,11,11,11,11,12,11,11,9,8,6,5,4,3,4]
    private static let top = [4,5,6,6,7,8,8,9,8,10,10,10,8,7,6,5,4,5]
    private static let bottom = [0,0,0,2,4,5,7,8,8,8,7,7,6,5,0,3,0,0,0]

    private static func page(markWidth: Int) throws -> CGImage {
        guard let ctx = CGContext(data: nil, width: width, height: height, bitsPerComponent: 8, bytesPerRow: width * 4,
                                  space: CGColorSpace(name: CGColorSpace.sRGB)!, bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue) else {
            throw ProbeError("Cannot create synthetic page")
        }
        ctx.translateBy(x: 0, y: CGFloat(height))
        ctx.scaleBy(x: 1, y: -1)
        ctx.setFillColor(gray: 0.96, alpha: 1)
        ctx.fill(CGRect(x: 0, y: 0, width: width, height: height))
        ctx.setStrokeColor(gray: 0.08, alpha: 1)
        ctx.setLineWidth(4)
        ctx.stroke(CGRect(x: 18, y: 18, width: width - 36, height: height - 36))
        ctx.setFillColor(gray: 0.03, alpha: 1)
        func band(_ depths: [Int], length: CGFloat, point: (CGFloat, CGFloat) -> CGPoint) {
            ctx.beginPath()
            ctx.move(to: point(0, 0))
            ctx.addLine(to: point(0, CGFloat(depths[0])))
            for (index, depth) in depths.enumerated() {
                ctx.addLine(to: point(length * (CGFloat(index) + 0.5) / CGFloat(depths.count), CGFloat(depth)))
            }
            ctx.addLine(to: point(length, CGFloat(depths.last!)))
            ctx.addLine(to: point(length, 0))
            ctx.closePath()
            ctx.fillPath()
        }
        band(left, length: CGFloat(height)) { CGPoint(x: $1, y: $0) }
        band(top, length: CGFloat(width)) { CGPoint(x: $0, y: $1) }
        band(bottom, length: CGFloat(width)) { CGPoint(x: $0, y: CGFloat(height) - $1) }
        // Only paper is inked. The mark touches the measured dark background along this edge.
        ctx.setFillColor(red: 0.25, green: 0.05, blue: 0.05, alpha: 1)
        ctx.fill(CGRect(x: 700, y: 10, width: markWidth, height: 14))
        guard let image = ctx.makeImage() else { throw ProbeError("Cannot draw synthetic page") }
        return image
    }

    private static func countPixels(_ pdf: URL) throws -> (ink: Int, dark: Int) {
        guard let doc = CGPDFDocument(pdf as CFURL), let page = doc.page(at: 1),
              let image = ImageTools.render(page: page, maxEdge: CGFloat(width)) else {
            throw ProbeError("Cannot render PDF output")
        }
        var rgba = [UInt8](repeating: 0, count: image.width * image.height * 4)
        try rgba.withUnsafeMutableBytes { buffer in
            guard let ctx = CGContext(data: buffer.baseAddress, width: image.width, height: image.height,
                                      bitsPerComponent: 8, bytesPerRow: image.width * 4,
                                      space: CGColorSpace(name: CGColorSpace.sRGB)!,
                                      bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue) else { throw ProbeError("Cannot read pixels") }
            ctx.draw(image, in: CGRect(x: 0, y: 0, width: image.width, height: image.height))
        }
        var ink = 0
        var dark = 0
        for i in stride(from: 0, to: rgba.count, by: 4) {
            let r = Int(rgba[i]), g = Int(rgba[i+1]), b = Int(rgba[i+2])
            if (42...100).contains(r), r > g + 30, r > b + 30 { ink += 1 }
            if max(r, g, b) < 15 { dark += 1 }
        }
        return (ink, dark)
    }

    static func main() throws {
        let folder = FileManager.default.temporaryDirectory.appendingPathComponent("SmartDoc-margin-" + UUID().uuidString)
        try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
        defer { try? FileManager.default.removeItem(at: folder) }
        var failed = [Int]()
        for w in [0, 64, 96, 120, 160] {
            let image = try page(markWidth: w)
            let source = folder.appendingPathComponent("input-\(w).pdf")
            var media = CGRect(x: 0, y: 0, width: width, height: height)
            guard let pdf = CGContext(source as CFURL, mediaBox: &media, nil) else { throw ProbeError("Cannot create PDF") }
            pdf.beginPDFPage(nil)
            pdf.draw(image, in: media)
            pdf.endPDFPage()
            pdf.closePDF()
            func export(fit: Bool) throws -> (ink: Int, dark: Int) {
                let out = folder.appendingPathComponent("out-\(w)-\(fit).pdf")
                try PDFComposer.write([.pdf(url: source, rotation: 0, enhancement: nil, fit: fit)], to: out)
                return try countPixels(out)
            }
            let original = try export(fit: false), fitted = try export(fit: true)
            print("width=\(w) px, dark-red pixels: fit off \(original.ink), fit on \(fitted.ink); dark pixels: \(original.dark) -> \(fitted.dark)")
            if w == 0 {
                guard original.ink == 0, fitted.ink == 0 else { throw ProbeError("Ink counter found colour on the unmarked control") }
                guard original.dark > 1000, fitted.dark < original.dark / 2 else {
                    throw ProbeError("Fitting failed to clear the ordinary curved border")
                }
            } else {
                guard original.ink > w * 8 else { throw ProbeError("Synthetic ink was not visible in the control") }
                if Double(fitted.ink) < Double(original.ink) * 0.85 { failed.append(w) }
            }
        }
        if CommandLine.arguments.contains("--verify"), !failed.isEmpty {
            FileHandle.standardError.write(Data("FAIL: fitting removed ink at widths \(failed)\n".utf8))
            exit(1)
        }
    }
}
