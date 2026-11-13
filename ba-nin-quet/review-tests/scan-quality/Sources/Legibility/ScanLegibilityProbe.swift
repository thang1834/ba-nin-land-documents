// swift run -c release --package-path review-tests/scan-quality Legibility
// Uses only synthetic pages.
// Compare structural batch checks with OCR on known, labelled content.
import AppKit
import CoreImage
import CoreText
import Foundation
import SmartDocCore
import Vision

private enum Condition: String, CaseIterable {
    case clear, paleInk, softFocus, glareOverText, glareInMargin, sparse, blank
}

private struct ProbeError: Error, CustomStringConvertible {
    let description: String
    init(_ message: String) { description = message }
}

@main
enum ScanLegibilityProbe {
    private static let width = 1654, height = 2339
    private static let normalBox = CGRect(x: 0, y: 0, width: 595, height: 842)
    private static let ci = CIContext()
    private static let target = "482719"

    private static func scan(_ condition: Condition) throws -> CGImage {
        guard let ctx = CGContext(data: nil, width: width, height: height, bitsPerComponent: 8, bytesPerRow: width * 4,
                                  space: CGColorSpaceCreateDeviceRGB(), bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue) else {
            throw ProbeError("Cannot draw simulated page")
        }
        let paper = CGRect(x: 0, y: 0, width: width, height: height)
        ctx.setFillColor(gray: 0.97, alpha: 1)
        ctx.fill(paper)
        func text(_ value: String, x: Int, y: Int, size: CGFloat) {
            let font = CTFontCreateWithName("Helvetica" as CFString, size, nil)
            let ink = CGColor(gray: condition == .paleInk ? 0.67 : 0.18, alpha: 1)
            let line = NSAttributedString(string: value, attributes: [.font: font, .foregroundColor: ink])
            ctx.textPosition = CGPoint(x: x, y: y)
            CTLineDraw(CTLineCreateWithAttributedString(line), ctx)
        }
        if condition != .blank {
            if condition != .sparse {
                text("HO SO KIEM THU", x: 190, y: 2010, size: 60)
                for row in 0..<12 {
                    text("Dong thu \(row + 1)     Mau doi chieu van ban tren giay.", x: 190, y: 1690 - row * 90, size: 34)
                }
                ctx.setStrokeColor(red: 0.74, green: 0.12, blue: 0.15, alpha: 1)
                ctx.setLineWidth(5)
                ctx.strokeEllipse(in: CGRect(x: 1120, y: 420, width: 215, height: 215))
            }
            text("MA KIEM TRA   " + target, x: 190, y: 1820, size: 43)
        }
        if condition == .glareOverText || condition == .glareInMargin {
            let y = condition == .glareOverText ? 1805 : 90
            ctx.setFillColor(gray: 1, alpha: 1)
            ctx.fill(CGRect(x: 155, y: y, width: 680, height: 76))
        }
        guard let image = ctx.makeImage() else { throw ProbeError("Cannot get page pixels") }
        guard condition == .softFocus else { return image }
        let input = CIImage(cgImage: image)
        let blurred = input.clampedToExtent().applyingGaussianBlur(sigma: 13).cropped(to: input.extent)
        guard let result = ci.createCGImage(blurred, from: input.extent) else { throw ProbeError("Cannot blur fixture") }
        return result
    }

    private static func writePDF(_ images: [CGImage], to url: URL) throws {
        var box = normalBox
        guard let pdf = CGContext(url as CFURL, mediaBox: &box, nil) else { throw ProbeError("Cannot create test PDF") }
        for image in images {
            pdf.beginPDFPage(nil)
            pdf.draw(image, in: box)
            pdf.endPDFPage()
        }
        pdf.closePDF()
    }

    private static func readText(in image: CGImage) throws -> (found: Bool, lines: Int, meanConfidence: Double?) {
        let request = VNRecognizeTextRequest()
        request.recognitionLevel = .accurate
        request.usesLanguageCorrection = false
        request.recognitionLanguages = ["en-US"]
        try VNImageRequestHandler(cgImage: image, options: [:]).perform([request])
        let lines = (request.results ?? []).compactMap { $0.topCandidates(1).first }
        let found = lines.contains { $0.string.contains(target) }
        let sum = lines.reduce(0.0) { $0 + Double($1.confidence) }
        return (found, lines.count, lines.isEmpty ? nil : sum / Double(lines.count))
    }

    static func main() throws {
        let root = FileManager.default.temporaryDirectory.appendingPathComponent("SmartDoc-legibility-" + UUID().uuidString)
        try FileManager.default.createDirectory(at: root, withIntermediateDirectories: true)
        defer { try? FileManager.default.removeItem(at: root) }
        let clear = try scan(.clear)
        for condition in Condition.allCases {
            let folder = root.appendingPathComponent(condition.rawValue)
            try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
            let image = try scan(condition)
            try writePDF([clear, clear], to: folder.appendingPathComponent("AB 00000001-GCN.pdf"))
            try writePDF([clear, image], to: folder.appendingPathComponent("AB 00000001-GT.pdf"))
            let report = try BatchValidator.validate(folder: folder)
            guard report.cases.count == 1, let record = report.cases.first, let gt = record.gt,
                  gt.pageCount == 2, abs(gt.minMegapixels - Double(width * height) / 1_000_000) < 0.001 else {
                throw ProbeError("Invalid fixture: " + condition.rawValue)
            }
            let started = DispatchTime.now().uptimeNanoseconds
            let reading = try readText(in: image)
            let ocrMS = (DispatchTime.now().uptimeNanoseconds - started) / 1_000_000
            let issues = record.issues.map(\.message).joined(separator: ", ")
            let confidence = reading.meanConfidence.map { String(format: "%.2f", $0) } ?? "n/a"
            let targetStatus = condition == .blank ? "no target printed" : (reading.found ? "read" : "not read")
            print("\(condition.rawValue): GT \(image.width)x\(image.height), batch issues=\(record.issues.count) [\(issues)], target OCR=\(targetStatus), recognized lines=\(reading.lines), average confidence=\(confidence), OCR time=\(ocrMS) ms")
        }
    }
}
