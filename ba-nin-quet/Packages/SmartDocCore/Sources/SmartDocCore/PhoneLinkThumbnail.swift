import CoreGraphics
import Foundation
import ImageIO
import UniformTypeIdentifiers

/// Ảnh xem trước của một trang cho điện thoại: nhỏ, đúng chiều, và trông như trang sẽ in (làm rõ nếu trang có bật).
/// File trang là ảnh đã cắt nhưng chưa làm rõ, vì làm rõ chỉ áp lúc dựng PDF; ở đây áp lên bản nhỏ cho rẻ.
public enum PhoneLinkThumbnail {
    public static let maxEdge: CGFloat = 640
    static let quality: CGFloat = 0.72

    public static func jpeg(fileURL: URL, rotation: Int, enhancement: PageEnhancement?) -> Data? {
        guard let decoded = ImageTools.loadImage(url: fileURL, maxEdge: maxEdge),
              let turned = ImageTools.rotated(decoded, degrees: rotation) else { return nil }
        let shown = enhancement.flatMap { ImageEnhancer.enhance(turned, formula: $0) } ?? turned
        return encode(shown)
    }

    static func encode(_ image: CGImage) -> Data? {
        let data = NSMutableData()
        guard let dest = CGImageDestinationCreateWithData(data, UTType.jpeg.identifier as CFString, 1, nil) else { return nil }
        CGImageDestinationAddImage(dest, image, [kCGImageDestinationLossyCompressionQuality: quality] as CFDictionary)
        return CGImageDestinationFinalize(dest) ? data as Data : nil
    }
}
