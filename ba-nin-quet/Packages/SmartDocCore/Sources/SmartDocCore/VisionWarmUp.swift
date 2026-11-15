import CoreGraphics
import Foundation
import Vision

/// Nạp sẵn các mô hình Vision mà bộ cắt, nắn, xoay trang và bộ đọc số seri dùng (tìm giấy, tách vật, dò và đọc chữ, tìm
/// mặt, mã QR căn cước) ngay khi mở app và khi màn chụp mở, trong lúc người dùng còn ngắm trang đầu. Vision nạp mỗi mô hình ở lần dùng
/// đầu trong tiến trình: không nạp sẵn thì trang đầu sau khi mở app phải chờ thêm chừng ấy rồi mới lưu (trên Mac đo được
/// lần nạp đầu 38–95 giây khi máy đang tải, 14/11/2026; lần đầu sau khi Vision dựng lại mô hình 36,8 giây, các lần sau
/// 0,16 giây, 15/11/2026). Chạy một lần mỗi lần mở app, ở hàng đợi nền ưu tiên thấp, lỗi thì bỏ qua. Dùng chung cho Mac
/// và iPhone.
public enum VisionWarmUp {
    private static let once: Void = {
        guard let image = sample() else { return }
        let handler = VNImageRequestHandler(cgImage: image, options: [:])
        // Bộ cắt đọc chữ ở mức chính xác không sửa chính tả; bộ xoay trang đọc tiếng Việt.
        let crop = VNRecognizeTextRequest()
        crop.recognitionLevel = .accurate
        crop.usesLanguageCorrection = false
        let turn = VNRecognizeTextRequest()
        turn.recognitionLevel = .accurate
        turn.recognitionLanguages = ["vi-VT", "en-US"]
        turn.usesLanguageCorrection = false
        let requests: [VNRequest] = [VNDetectRectanglesRequest(), VNDetectDocumentSegmentationRequest(),
                                     VNDetectTextRectanglesRequest(), crop, turn,
                                     VNGenerateForegroundInstanceMaskRequest(), VNDetectFaceRectanglesRequest(),
                                     VNDetectBarcodesRequest()]
        // Lần lượt từng request, như bộ cắt: gộp vào một lệnh làm Vision chờ hàng đợi nội bộ.
        for request in requests { try? handler.perform([request]) }
    }()

    /// Bắt đầu nạp ở nền; gọi nhiều lần chỉ nạp một lần.
    public static func start() {
        DispatchQueue.global(qos: .utility).async { _ = once }
    }

    /// Ảnh nhỏ có một ô sáng và vài vạch tối, đủ để mỗi request chạy hết đường của nó.
    private static func sample() -> CGImage? {
        let width = 640, height = 480
        guard let context = CGContext(data: nil, width: width, height: height, bitsPerComponent: 8, bytesPerRow: 0,
                                      space: CGColorSpaceCreateDeviceRGB(),
                                      bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue) else { return nil }
        context.setFillColor(CGColor(red: 0.35, green: 0.25, blue: 0.2, alpha: 1))
        context.fill(CGRect(x: 0, y: 0, width: width, height: height))
        context.setFillColor(CGColor(gray: 0.95, alpha: 1))
        context.fill(CGRect(x: 120, y: 90, width: 400, height: 300))
        context.setFillColor(CGColor(gray: 0.1, alpha: 1))
        for row in 0..<5 { context.fill(CGRect(x: 160, y: 140 + row * 40, width: 300 - row * 30, height: 14)) }
        return context.makeImage()
    }
}
