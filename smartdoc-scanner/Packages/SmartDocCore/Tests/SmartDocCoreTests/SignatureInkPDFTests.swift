import CoreGraphics
import Foundation
import ImageIO
import Testing
@testable import SmartDocCore

/// Chữ ký dạng PDF: bản phác thảo ký trên iPhone gửi về Mac qua Continuity ("Thêm bản phác thảo"), hay file PDF chọn tay.
@Suite struct SignatureInkPDFTests {
    /// PDF một trang 400 × 300 pt, vẽ bằng `draw` (gốc tọa độ ở góc dưới trái như PDF).
    private func pdf(_ draw: (CGContext) -> Void) throws -> Data {
        let data = NSMutableData()
        let consumer = try #require(CGDataConsumer(data: data as CFMutableData))
        var box = CGRect(x: 0, y: 0, width: 400, height: 300)
        let context = try #require(CGContext(consumer: consumer, mediaBox: &box, nil))
        context.beginPDFPage(nil)
        draw(context)
        context.endPDFPage()
        context.closePDF()
        return data as Data
    }

    /// Ảnh đã chuẩn hóa: bề rộng, bề cao, alpha từng điểm (hàng trên cùng trước), có điểm nào khác đen không.
    private func decode(_ png: Data) throws -> (width: Int, height: Int, alpha: (Int, Int) -> UInt8, blackOnly: Bool) {
        let source = try #require(CGImageSourceCreateWithData(png as CFData, nil))
        let image = try #require(CGImageSourceCreateImageAtIndex(source, 0, nil))
        let w = image.width, h = image.height
        var bytes = [UInt8](repeating: 0, count: w * h * 4)
        let sRGB = try #require(CGColorSpace(name: CGColorSpace.sRGB))
        try bytes.withUnsafeMutableBytes { raw in
            let context = try #require(CGContext(data: raw.baseAddress, width: w, height: h, bitsPerComponent: 8,
                                                 bytesPerRow: w * 4, space: sRGB,
                                                 bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue))
            context.setBlendMode(.copy)
            context.draw(image, in: CGRect(x: 0, y: 0, width: w, height: h))
        }
        let black = stride(from: 0, to: bytes.count, by: 4).allSatisfy { bytes[$0] == 0 && bytes[$0 + 1] == 0 && bytes[$0 + 2] == 0 }
        let copy = bytes
        return (w, h, { x, y in copy[(y * w + x) * 4 + 3] }, black)
    }

    private func failure(_ data: Data) -> SignatureInk.Failure? {
        do {
            _ = try SignatureInk.normalized(data)
            return nil
        } catch {
            return error as? SignatureInk.Failure
        }
    }

    /// Thanh dài bên trái (x 50…70, y 50…250) và thanh ngắn bên phải ở phía trên (x 300…320, y 200…250): đọc ra biết ảnh
    /// có bị lật hay không. Trang dựng gấp 6 (2400 / 400), hộp bao 1620 × 1200 cộng lề 8 rồi thu về rộng 1200.
    private func twoBars(_ context: CGContext, colour: CGColor = CGColor(red: 0, green: 0, blue: 0, alpha: 1)) {
        context.setFillColor(colour)
        context.fill(CGRect(x: 50, y: 50, width: 20, height: 200))
        context.fill(CGRect(x: 300, y: 200, width: 20, height: 50))
    }

    @Test func vectorSketchOnATransparentPageKeepsItsShapeAndOrientation() throws {
        let data = try pdf { twoBars($0) }
        let normalized = try SignatureInk.normalized(data)
        let out = try decode(normalized)
        #expect(out.width == 1200)
        #expect(abs(out.height - 892) <= 1)
        #expect(out.blackOnly)
        #expect(out.alpha(0, 0) == 0)
        #expect(out.alpha(50, 700) == 255)     // thanh dài bên trái, xuống tận dưới
        #expect(out.alpha(1150, 100) == 255)   // thanh ngắn bên phải nằm ở trên
        #expect(out.alpha(1150, 700) == 0)     // bên phải phía dưới trống: ảnh không bị lật
    }

    @Test func sketchOnAWhitePageLiftsTheInkOffThePaper() throws {
        let data = try pdf { context in
            context.setFillColor(CGColor(red: 1, green: 1, blue: 1, alpha: 1))
            context.fill(CGRect(x: 0, y: 0, width: 400, height: 300))
            twoBars(context, colour: CGColor(red: 0.1, green: 0.2, blue: 0.8, alpha: 1))
        }
        let normalized = try SignatureInk.normalized(data)
        let out = try decode(normalized)
        // Nền trắng cả trang không thành nét: hộp bao vẫn chỉ ôm hai thanh.
        #expect(out.width == 1200)
        #expect(abs(out.height - 892) <= 1)
        #expect(out.blackOnly)
        #expect(out.alpha(0, 0) == 0)
        #expect(out.alpha(50, 700) == 255)
        #expect(out.alpha(1150, 700) == 0)
    }

    @Test func blankOrBrokenPDFSaysWhatToDo() throws {
        let blank = try pdf { _ in }
        #expect(failure(blank) == .empty)
        let white = try pdf { context in
            context.setFillColor(CGColor(red: 1, green: 1, blue: 1, alpha: 1))
            context.fill(CGRect(x: 0, y: 0, width: 400, height: 300))
        }
        #expect(failure(white) == .empty)
        #expect(failure(Data("%PDF-1.4\nkhông phải PDF".utf8)) == .broken)
    }
}
