import CoreGraphics
import CoreImage
import CoreImage.CIFilterBuiltins
import Foundation

public enum QRCode {
    /// Ảnh QR vuông cạnh `side` điểm ảnh, mức sửa lỗi "M", phóng không làm mờ (nearest neighbour), có lề trắng (quiet
    /// zone) của chính CIQRCodeGenerator. nil khi chuỗi rỗng hoặc Core Image lỗi. Nền trắng, ô đen, bất kể giao diện.
    public static func image(_ text: String, side: Int) -> CGImage? {
        guard !text.isEmpty, side > 0 else { return nil }
        let filter = CIFilter.qrCodeGenerator()
        filter.message = Data(text.utf8)
        filter.correctionLevel = "M"
        guard let output = filter.outputImage, !output.extent.isEmpty,
              let modules = CIContext(options: [.useSoftwareRenderer: true]).createCGImage(output, from: output.extent)
        else { return nil }

        guard let context = CGContext(data: nil, width: side, height: side, bitsPerComponent: 8, bytesPerRow: 0,
                                      space: CGColorSpaceCreateDeviceGray(), bitmapInfo: CGImageAlphaInfo.none.rawValue)
        else { return nil }
        context.setFillColor(gray: 1, alpha: 1)
        context.fill(CGRect(x: 0, y: 0, width: side, height: side))
        context.interpolationQuality = .none
        // Phóng theo bội nguyên để ô nào cũng đều nhau; phần dư thành lề trắng, giúp camera bắt mã dễ hơn.
        let count = max(modules.width, modules.height)
        let scale = side >= count ? CGFloat(side / count) : CGFloat(side) / CGFloat(count)
        let drawn = CGFloat(count) * scale
        let origin = (CGFloat(side) - drawn) / 2
        context.draw(modules, in: CGRect(x: origin.rounded(.down), y: origin.rounded(.down), width: drawn, height: drawn))
        return context.makeImage()
    }
}
