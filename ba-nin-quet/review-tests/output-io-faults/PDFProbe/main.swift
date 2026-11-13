import CoreGraphics
import CryptoKit
import Foundation
import SmartDocCore

enum PDFCheck: Error { case failed(String) }

func createPage(at url: URL) throws {
    var box = CGRect(x: 0, y: 0, width: 160, height: 240)
    guard let context = CGContext(url as CFURL, mediaBox: &box, nil) else { throw PDFCheck.failed("Thiếu PDF nguồn") }
    context.beginPDFPage(nil)
    for i in 0..<300 {
        context.setFillColor(gray: CGFloat(i % 9) / 8, alpha: 1)
        context.fill(CGRect(x: (i * 11) % 146, y: (i * 13) % 219, width: 14, height: 21))
    }
    context.endPDFPage()
    context.closePDF()
}

func signature(of url: URL) throws -> String {
    let bytes = try Data(contentsOf: url)
    guard let doc = CGPDFDocument(url as CFURL), doc.numberOfPages == 3,
          String(decoding: bytes.suffix(16), as: UTF8.self).trimmingCharacters(in: .whitespacesAndNewlines).hasSuffix("%%EOF")
    else { throw PDFCheck.failed("PDF ghi dở hoặc thiếu trang") }
    var result = [String(bytes.count)]
    for n in 1...doc.numberOfPages {
        guard let page = doc.page(at: n) else { throw PDFCheck.failed("Thiếu trang \(n)") }
        var pixels = [UInt8](repeating: 255, count: 64 * 64 * 4)
        try pixels.withUnsafeMutableBytes { buffer in
            guard let ctx = CGContext(data: buffer.baseAddress, width: 64, height: 64, bitsPerComponent: 8, bytesPerRow: 64 * 4,
                                      space: CGColorSpaceCreateDeviceRGB(), bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue)
            else { throw PDFCheck.failed("Không vẽ được trang \(n)") }
            ctx.concatenate(page.getDrawingTransform(.mediaBox, rect: CGRect(x: 0, y: 0, width: 64, height: 64), rotate: 0, preserveAspectRatio: true))
            ctx.drawPDFPage(page)
        }
        result.append(String(describing: SHA256.hash(data: Data(pixels))))
    }
    return result.joined(separator: "\n")
}

func verify() throws {
    let args = CommandLine.arguments
    guard args.count == 3, ["pdf-control", "pdf-short"].contains(args[2]) else { throw PDFCheck.failed("Sai chế độ thử") }
    let root = URL(fileURLWithPath: args[1])
    guard root.lastPathComponent.hasPrefix("CodexZipRead-") else { throw PDFCheck.failed("Cần thư mục thử riêng") }
    let input = root.appendingPathComponent("trang.pdf")
    let control = args[2] == "pdf-control"
    if control { try createPage(at: input) }
    let out = root.appendingPathComponent(args[2]).appendingPathComponent("batch.pdf")
    try PDFComposer.write([0, 90, 180].map { .pdf(url: input, rotation: $0) }, to: out)
    let value = try signature(of: out)
    let reference = root.appendingPathComponent("expected-pages")
    if control { try Data(value.utf8).write(to: reference) }
    else {
        guard try String(contentsOf: reference, encoding: .utf8) == value else { throw PDFCheck.failed("PDF khác bản đối chứng") }
        print("Sau khi hệ thống nhận từng phần, cả ba trang và số byte đều khớp đối chứng.")
    }
}

do { try verify() } catch { print("Phép thử ghi PDF thất bại.", error); exit(1) }
