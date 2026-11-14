import CoreGraphics
import Foundation
import Vision

/// Chạy các request Vision của bộ cắt sao cho một lỗi tạm thời của Vision không thành "không chắc, giữ cả khung".
///
/// Trên máy Mac thật (đo 14/11/2026, 3 tiến trình đo song song lúc máy đang tải), lần đầu bộ đọc chữ chính xác nạp mô hình
/// ném lỗi e5rt, và từ đó mọi lượt đọc chữ chính xác trong tiến trình đều lỗi. Bộ cắt vốn coi lỗi đọc là "có chữ" hay
/// "không đọc được" để không cắt nhầm, nên cả loạt thẻ trên khăn hoa văn bị giữ cả khung: 42 trang giữ vì "nhiều vật giống
/// giấy" thay vì 6 khi bộ đọc chạy được. Ở đây mỗi request được thử lại một lần sau một quãng nghỉ ngắn; bộ đọc chữ còn lỗi
/// thì đọc bằng mức nhanh, một mô hình khác nhẹ hơn (659 trang thật, bộ đọc chính xác lỗi suốt lượt: 47 trang đang cắt bị
/// giữ cả khung nếu không có mức nhanh, còn 9 khi có). Vẫn lỗi thì trả lỗi, và nơi gọi giữ nguyên cách xử lý an toàn như trước.
enum CropVision {
    /// Số lần thử lại và quãng nghỉ trước mỗi lần.
    static let retries = 1
    static let pause: TimeInterval = 0.15

    /// Chỉ cho test: request nào làm hàm này trả true thì coi như Vision đã ném lỗi, kể cả ở lần thử lại.
    @TaskLocal static var failing: (@Sendable (VNRequest) -> Bool)?

    struct Failure: Error {}

    /// Chạy một request, thử lại khi lỗi.
    static func perform(_ request: VNRequest, on handler: VNImageRequestHandler) throws {
        var attempt = 0
        while true {
            do {
                if let failing, failing(request) { throw Failure() }
                try handler.perform([request])
                return
            } catch {
                guard attempt < retries else { throw error }
                attempt += 1
                Thread.sleep(forTimeInterval: pause)
            }
        }
    }

    /// Các dòng chữ bộ đọc đọc được. Thử mức chính xác (có thử lại), rồi mức nhanh. Nil khi cả hai đều lỗi.
    /// `regionOfInterest` theo tọa độ chuẩn hóa của Vision; nil là cả ảnh.
    static func recognize(_ image: CGImage, regionOfInterest: CGRect? = nil) -> [VNRecognizedTextObservation]? {
        reading(image, regionOfInterest: regionOfInterest)?.lines
    }

    /// Như `recognize`, kèm cho biết có phải đọc bằng mức nhanh. Mức nhanh đọc vân khăn, vân gỗ ra "chữ" với cùng độ tin
    /// 0,5 như chữ thật (đo trên ảnh thật 14/11/2026), nên dòng nó đọc chỉ là bằng chứng có chữ, không phân biệt được chữ
    /// với vân.
    static func reading(_ image: CGImage, regionOfInterest: CGRect? = nil) -> (lines: [VNRecognizedTextObservation], fast: Bool)? {
        let handler = VNImageRequestHandler(cgImage: image, options: [:])
        for level in [VNRequestTextRecognitionLevel.accurate, .fast] {
            let request = VNRecognizeTextRequest()
            request.recognitionLevel = level
            request.usesLanguageCorrection = false
            if let regionOfInterest { request.regionOfInterest = regionOfInterest }
            if (try? perform(request, on: handler)) != nil { return (request.results ?? [], level == .fast) }
        }
        return nil
    }

    /// Dòng đọc được đủ chắc là chữ: ít nhất hai chữ hay số, độ tin từ 0,45.
    static func isLegible(_ line: VNRecognizedTextObservation) -> Bool {
        guard let candidate = line.topCandidates(1).first else { return false }
        return candidate.confidence >= 0.45 && candidate.string.filter({ $0.isLetter || $0.isNumber }).count >= 2
    }

    /// Các vùng chữ của bộ dò vùng chữ, bốn góc mỗi vùng, tọa độ như `CropQuad`. Ném lỗi khi Vision vẫn lỗi sau khi thử lại.
    static func textRectangles(_ handler: VNImageRequestHandler) throws -> [[CGPoint]] {
        let text = VNDetectTextRectanglesRequest()
        try perform(text, on: handler)
        return (text.results ?? []).map { [$0.topLeft, $0.topRight, $0.bottomRight, $0.bottomLeft] }
    }
}
