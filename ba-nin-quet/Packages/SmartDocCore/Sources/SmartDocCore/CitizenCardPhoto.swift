import CoreGraphics
import Foundation
import ImageIO
import UniformTypeIdentifiers

/// Một mặt thẻ căn cước đã sẵn để in kèm Đơn đăng ký.
public struct CitizenCardScan: Sendable {
    /// Mặt thẻ đã cắt, nắn, xoay đúng chiều, làm rõ; nằm ngang.
    public let jpeg: Data
    public let width: Int
    public let height: Int
    /// false: không tìm được thẻ, giữ toàn ảnh.
    public let cropped: Bool
    /// Lời nhắc chụp lại, rỗng khi ổn.
    public let warnings: [String]

    public init(jpeg: Data, width: Int, height: Int, cropped: Bool, warnings: [String]) {
        self.jpeg = jpeg
        self.width = width
        self.height = height
        self.cropped = cropped
        self.warnings = warnings
    }
}

/// Ảnh mặt thẻ cho trang căn cước của Đơn đăng ký: cùng đường cắt, xoay, làm rõ với một trang GT của app, nên thẻ trong đơn
/// trông như thẻ trong file GT.
public enum CitizenCardPhoto {
    /// Cạnh dài lớn nhất của ảnh thẻ. Thẻ in rộng 85,6 mm: 2000 px là gần 600 dpi, quá đủ cho máy in văn phòng.
    public static let maxEdge: CGFloat = 2000
    static let quality: CGFloat = 0.9
    /// Thẻ ID-1: 85,6 × 54 mm.
    static let cardAspect = 85.6 / 54
    /// Tỷ lệ sau cắt lệch quá mức này thì nhiều khả năng mất một phần thẻ, hoặc cắt nhầm vật khác.
    static let aspectTolerance = 0.12
    /// Thẻ in rộng 85,6 mm: dưới 800 px là dưới 240 dpi, chữ nhỏ trên thẻ in ra bị vỡ.
    static let smallCardEdge = 800

    public static let unclearEdgesWarning = "Chưa thấy rõ mép thẻ — đặt thẻ trên nền tối màu, chụp thẳng từ trên xuống."
    public static let smallCardWarning = "Thẻ hơi nhỏ trong ảnh — đưa máy lại gần hơn."
    public static let partialCardWarning = "Ảnh có thể chưa trọn thẻ — chụp lại cho thấy đủ bốn góc."

    /// Lời nhắc chụp lại theo kết quả cắt. `width`, `height` là cỡ thẻ sau cắt, trước khi thu nhỏ để in. Không cắt được thì
    /// chưa có thẻ để đo, chỉ nhắc cách chụp.
    static func warnings(cropped: Bool, width: Int, height: Int) -> [String] {
        guard cropped, width > 0, height > 0 else { return [unclearEdgesWarning] }
        var result: [String] = []
        if max(width, height) < smallCardEdge { result.append(smallCardWarning) }
        let aspect = Double(max(width, height)) / Double(min(width, height))
        if abs(aspect / cardAspect - 1) > aspectTolerance { result.append(partialCardWarning) }
        return result
    }

    /// Thẻ luôn nằm ngang trên trang in. Ảnh đang đứng mà tỷ lệ là của thẻ thì chiều chữ chưa đo được (mặt sau ít chữ):
    /// xoay một phần tư vòng ngược kim đồng hồ như bản Python. Ảnh không phải tỷ lệ thẻ (ảnh giữ toàn khung) thì để nguyên.
    static func landscape(_ image: CGImage) -> CGImage {
        guard image.height > image.width,
              DocumentKindGuess.cardAspect.contains(Double(image.height) / Double(image.width)) else { return image }
        return ImageTools.rotated(image, degrees: 270) ?? image
    }

    static func encode(_ image: CGImage) -> Data? {
        let data = NSMutableData()
        guard let out = CGImageDestinationCreateWithData(data, UTType.jpeg.identifier as CFString, 1, nil) else {
            return nil
        }
        CGImageDestinationAddImage(out, image, [kCGImageDestinationLossyCompressionQuality: quality] as CFDictionary)
        return CGImageDestinationFinalize(out) ? data as Data : nil
    }

    /// Ảnh chụp từ điện thoại thành mặt thẻ như bản quét, theo đúng đường của app cho một ảnh GT: cắt và nắn
    /// (`ScanImport.payload(fromImage:)`), xoay theo chiều chữ (`autoOriented()`), làm rõ bằng công thức mặc định của GT,
    /// rồi đặt nằm ngang. JPEG chất lượng 0,9, cạnh dài tối đa `maxEdge`. Không tìm được thẻ thì giữ toàn ảnh và có lời
    /// nhắc trong `warnings`. Ảnh không giải mã được thì ném `SmartDocError.invalidImage` (file đứt giữa chừng:
    /// `.incompleteJPEG`, `.incompletePNG`). Đồng bộ và nặng (vài lượt Vision): gọi ở hàng đợi nền.
    public static func scan(_ data: Data) throws -> CitizenCardScan {
        try finished(ScanImport.payload(fromImage: data).autoOriented())
    }

    /// Phần sau khi trang đã cắt và đã đo chiều chữ: xoay, làm rõ, đặt nằm ngang, nén. Tách riêng để thử được trên một
    /// trang dựng sẵn, không phụ thuộc bộ dò mép và bộ đọc chữ.
    static func finished(_ page: PagePayload) throws -> CitizenCardScan {
        // Thu nhỏ ngay lúc giải mã: làm rõ chạy trên ảnh cỡ in, nhanh hơn mà bản in không khác.
        guard let decoded = ImageTools.decode(page.data, maxEdge: maxEdge),
              let turned = ImageTools.rotated(decoded, degrees: page.rotation) else { throw SmartDocError.invalidImage }
        let clear = ImageEnhancer.enhance(turned, formula: PageEnhancement.standard(for: .gt)) ?? turned
        let card = landscape(clear)
        guard let jpeg = encode(card) else { throw SmartDocError.invalidImage }
        let cropped = page.crop == .cropped
        return CitizenCardScan(jpeg: jpeg, width: card.width, height: card.height, cropped: cropped,
                               warnings: warnings(cropped: cropped, width: page.width, height: page.height))
    }

    /// Một trang GT đã lưu trong lô (file ảnh đã cắt, chưa làm rõ) thành JPEG như sẽ in: xoay `rotation`, làm rõ theo
    /// `enhancement` (nil thì không làm rõ), cạnh dài tối đa `maxEdge`. Trang quét bằng Scan Documents của iPhone là PDF một
    /// trang giữ nguyên dữ liệu gốc: dựng trang đó ra ảnh rồi làm tiếp như trang ảnh. Nil khi không đọc được file.
    public static func rendered(fileURL: URL, rotation: Int, enhancement: PageEnhancement?) -> Data? {
        guard let decoded = ImageTools.loadImage(url: fileURL, maxEdge: maxEdge),
              let turned = ImageTools.rotated(decoded, degrees: rotation) else { return nil }
        let shown = enhancement.flatMap { ImageEnhancer.enhance(turned, formula: $0) } ?? turned
        return encode(shown)
    }
}
