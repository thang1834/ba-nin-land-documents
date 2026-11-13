import AVFoundation
import CoreImage
import ImageIO
import SmartDocCore
import UIKit
import Vision

/// Khung giấy đang thấy trên hình camera, như Camera trên bàn của bản Mac: biết trước khi bấm chụp ảnh sẽ được cắt theo
/// giấy hay giữ toàn ảnh, và vì sao.
struct LiveFrame: Equatable {
    /// Bốn góc, chuẩn hóa 0…1 gốc trên trái, theo chiều của ảnh đã đo (`delivered` độ so với chiều cảm biến). Với camera
    /// thật, `delivered` là 0 nên đây đúng là tọa độ "capture device point" của khung xem.
    var corners: [CGPoint]
    var verdict: LiveOutline.Verdict
    /// Ước lượng số MP của trang sau khi cắt, trên ảnh đầy đủ mà lõi sẽ cắt.
    var megapixels: Double
    /// Cỡ ảnh đã đo (điểm ảnh), để vẽ đúng tỷ lệ trên ảnh mẫu.
    var size: CGSize
    var delivered: Int

    enum Look: Equatable {
        /// Bộ cắt chưa trả lời cho vị trí này.
        case checking
        case crops
        /// Sẽ cắt nhưng trang còn ít điểm ảnh.
        case small
        case keeps(CropKeepReason)
    }

    func look(minimumMegapixels: Double) -> Look {
        switch verdict {
        case .checking: return .checking
        case .keepsWhole(let reason): return .keeps(reason)
        case .willCrop: return megapixels < minimumMegapixels ? .small : .crops
        }
    }

    /// Bốn góc trong hệ tọa độ "capture device point" (chiều cảm biến, gốc trên trái).
    var devicePoints: [CGPoint] {
        delivered % 360 == 0 ? corners : corners.map { DeskZoom.rotated($0, clockwise: -delivered) }
    }
}

extension LiveFrame.Look {
    var color: UIColor {
        switch self {
        case .checking: .white
        case .crops: .systemGreen
        case .small: .systemYellow
        case .keeps: .systemOrange
        }
    }

    /// Lời ngắn cạnh khung, chỉ khi người dùng cần làm gì đó: khung xanh không cần lời.
    var hint: String? {
        switch self {
        case .checking, .crops: nil
        case .small: "Đưa iPhone gần giấy hơn"
        case .keeps(let reason):
            switch reason {
            case .off: "Cắt theo giấy đang tắt"
            case .noEdges: "Chưa rõ mép giấy"
            case .touchesFrame: "Giấy chạm mép khung"
            case .ambiguous: "Nhiều vật giống giấy"
            case .irregular: "Hình quá méo"
            case .weakEdges: "Mép giấy lẫn vào nền"
            case .fillsFrame: "Giấy gần kín khung"
            }
        }
    }
}

/// Trạng thái khung giấy cho giao diện. Chỉ đổi trên luồng chính.
final class LiveFrameModel: ObservableObject {
    @Published fileprivate(set) var frame: LiveFrame?
    /// Ảnh mẫu đang "trước ống kính" khi chạy camera giả (Simulator): không có luồng video, khung vẽ trên ảnh này.
    @Published fileprivate(set) var still: CGImage?
}

/// Nhận khung giấy trên luồng video của phiên chụp, theo đúng cách của Camera trên bàn bản Mac: bộ nhận tài liệu nhanh
/// cho khung vẽ, `DocumentCrop.analyze` của app chạy ở hàng đợi khác cho màu và lý do. Ảnh phân tích là khung video thu
/// nhỏ; nhận nhanh nhiều nhất `interval` một lần, bộ cắt thật nhiều nhất `verdictInterval` một lần và chỉ khi giấy dời
/// hay lời đã cũ, để đỡ pin và không tranh máy với bước cắt ảnh vừa chụp.
final class LiveFrameWatcher: NSObject, AVCaptureVideoDataOutputSampleBufferDelegate, @unchecked Sendable {
    static let interval: TimeInterval = 0.2
    static let verdictInterval: TimeInterval = 0.4
    /// Cạnh dài của ảnh phân tích. Bộ cắt tự thu về 640 cho bản đồ màu, bộ dò mép về 2000, nên 1280 không làm lời khác ảnh thật.
    static let analysisEdge: CGFloat = 1280
    /// Mất giấy chừng này giây mới ẩn khung: một khung hụt không làm khung nhấp nháy.
    static let missTolerance: TimeInterval = 0.5
    /// Tay cầm máy rung nhẹ: dời ít hơn chừng này thì khung trôi êm về chỗ mới, nhiều hơn thì nhảy ngay.
    static let smoothingLimit: CGFloat = 0.06
    /// Khung của bộ cắt thật dùng tiếp khi giấy dời chưa quá chừng này kể từ lúc phân tích.
    static let verdictDrift: CGFloat = 0.05

    let model = LiveFrameModel()
    /// Hàng đợi riêng của đầu ra video; mọi trạng thái nhận khung chỉ chạm trên đó.
    let frameQueue = DispatchQueue(label: "smartdoc.camera.frames", qos: .userInitiated)
    private let lock = NSLock()
    private var _enabled = false
    private var _photoPixels = 0.0
    private let verdictQueue = DispatchQueue(label: "smartdoc.camera.verdict", qos: .utility)
    private let context = CIContext(options: [.cacheIntermediates: false])

    // Chỉ chạm trên `frameQueue`.
    private var lastPass = Date.distantPast
    private var lastSeen: Date?
    private var shown: CropQuad?
    private var verdict: LiveOutline.Verdict = .checking
    /// Lời mới khác lời đang hiện phải lặp lại một lần mới đổi màu, để mép giấy sát ranh giới không làm khung chớp xanh-cam.
    private var candidate: LiveOutline.Verdict?
    /// Tứ giác nhanh lúc hỏi bộ cắt thật, tứ giác bộ cắt thật trả về và lúc trả lời.
    private var verdictQuad: CropQuad?
    private var verdictOutline: CropQuad?
    private var verdictAt: Date?
    private var verdictAsked = Date.distantPast
    private var analyzing = false
    /// Tăng mỗi lần xóa trạng thái: lời của bộ cắt về muộn cho cảnh cũ thì bỏ.
    private var generation = 0
    private var backdropCheck: (quad: CropQuad, at: Date, isBackdrop: Bool)?
    private var published: LiveFrame?

    /// Bật khi màn camera mở, tắt khi đóng: tắt thì bỏ mọi khung hình còn tới. Đổi chiều nào cũng xóa khung cũ, để mở lại
    /// camera không hiện thoáng khung của lần trước.
    var enabled: Bool {
        get { lock.withLock { _enabled } }
        set {
            lock.withLock { _enabled = newValue }
            frameQueue.async { [self] in reset() }
        }
    }

    /// Số điểm ảnh của ảnh mà lõi sẽ cắt (ảnh chụp thu về `ScanImport.phoneDecodeEdge`), để ước lượng số MP của trang.
    var photoPixels: Double {
        get { lock.withLock { _photoPixels } }
        set { lock.withLock { _photoPixels = newValue } }
    }

    static func decodedPixels(width: Int, height: Int) -> Double {
        let longEdge = CGFloat(max(width, height))
        guard longEdge > 0 else { return 0 }
        let scale = min(1, ScanImport.phoneDecodeEdge / longEdge)
        return Double(CGFloat(width) * scale * CGFloat(height) * scale)
    }

    // MARK: Luồng video

    func captureOutput(_ output: AVCaptureOutput, didOutput sampleBuffer: CMSampleBuffer, from connection: AVCaptureConnection) {
        guard enabled else { return }
        let now = Date()
        guard now.timeIntervalSince(lastPass) >= Self.interval, let buffer = CMSampleBufferGetImageBuffer(sampleBuffer) else { return }
        lastPass = now
        guard let image = downscaled(buffer) else { return }
        step(image, at: now, delivered: Int(connection.videoRotationAngle.rounded()))
    }

    private func downscaled(_ buffer: CVPixelBuffer) -> CGImage? {
        let width = CGFloat(CVPixelBufferGetWidth(buffer)), height = CGFloat(CVPixelBufferGetHeight(buffer))
        guard width > 0, height > 0 else { return nil }
        let scale = min(1, Self.analysisEdge / max(width, height))
        let image = CIImage(cvPixelBuffer: buffer).transformed(by: CGAffineTransform(scaleX: scale, y: scale))
        let rect = CGRect(x: 0, y: 0, width: (width * scale).rounded(.down), height: (height * scale).rounded(.down))
        return context.createCGImage(image, from: rect)
    }

    /// Một lượt nhận trên ảnh đã thu nhỏ. `found` là tứ giác đã nhận sẵn (ảnh mẫu). Chạy trên `frameQueue`.
    private func step(_ image: CGImage, at now: Date, delivered: Int, found: CropQuad? = nil) {
        guard let quad = found ?? fastQuad(in: image) else {
            if let lastSeen, now.timeIntervalSince(lastSeen) > Self.missTolerance { reset() }
            return
        }
        lastSeen = now
        let backdrop = isBackdrop(quad, in: image, now: now)
        askVerdict(image, quad: quad, now: now)
        // Lời "sẽ cắt" còn tươi của bộ cắt thật, cho cảnh chưa dời mấy: vẽ theo tứ giác của nó (bám mép như ảnh cắt sẽ ra),
        // dời theo đúng khoảng giấy đã trôi trên hình kể từ lúc phân tích.
        var confirmed: CropQuad?
        if verdict == .willCrop, let outline = verdictOutline, let base = verdictQuad, let at = verdictAt,
           now.timeIntervalSince(at) <= LiveOutline.verdictMaxAge, LiveOutline.movement(from: base, to: quad) <= Self.verdictDrift {
            confirmed = Self.shifted(outline, by: Self.offset(from: base, to: quad))
        }
        // Bộ nhận nhanh hay bắt cả cái khay, tấm lót thay vì giấy tờ nằm trên đó: khi ấy chỉ vẽ khung bộ cắt thật đã thấy.
        let target: CropQuad
        if backdrop {
            guard let confirmed else { return hide() }
            target = confirmed
        } else {
            target = confirmed ?? quad
        }
        let drawn = smoothed(target)
        let frame = LiveFrame(corners: drawn.corners.map { CGPoint(x: $0.x, y: 1 - $0.y) }, verdict: verdict,
                              megapixels: Double(drawn.area) * photoPixels / 1_000_000,
                              size: CGSize(width: image.width, height: image.height), delivered: delivered)
        publish(frame)
    }

    private func fastQuad(in image: CGImage) -> CropQuad? {
        let request = VNDetectDocumentSegmentationRequest()
        try? VNImageRequestHandler(cgImage: image, options: [:]).perform([request])
        guard let found = request.results?.first, found.confidence >= 0.7, CropQuad(found).isUsable else { return nil }
        // Bộ nhận tài liệu chỉ cho tứ giác gần đúng; dò lại mép màu để khung bám đúng mép như ảnh cắt sẽ ra.
        return LiveOutline.refined(CropQuad(found), in: image)
    }

    private func askVerdict(_ image: CGImage, quad: CropQuad, now: Date) {
        let age = verdictAt.map { now.timeIntervalSince($0) }
        guard !analyzing, now.timeIntervalSince(verdictAsked) >= Self.verdictInterval,
              LiveOutline.needsVerdict(previous: verdictQuad, current: quad, age: age) else { return }
        analyzing = true
        verdictAsked = now
        let asked = generation
        verdictQueue.async { [self] in
            let analysis = DocumentCrop.analyze(image)
            frameQueue.async { [self] in
                analyzing = false
                guard asked == generation else { return }
                // Cảnh khác hẳn (sang tờ khác) thì nhận lời ngay; cùng cảnh thì lời đổi phải lặp lại mới đổi màu.
                let fresh = verdictQuad.map { LiveOutline.movement(from: $0, to: quad) > 0.1 } ?? true
                accept(analysis.quad != nil ? .willCrop : .keepsWhole(analysis.reason ?? .noEdges), immediately: fresh)
                // Tứ giác nhanh của đúng khung hình đã phân tích đi cùng lời, để dời khung bộ cắt theo đúng gốc.
                verdictQuad = quad
                verdictOutline = analysis.quad
                verdictAt = Date()
            }
        }
    }

    private func accept(_ new: LiveOutline.Verdict, immediately: Bool) {
        if immediately || verdict == .checking || new == verdict || candidate == new {
            verdict = new
            candidate = nil
        } else {
            candidate = new
        }
    }

    private func isBackdrop(_ quad: CropQuad, in image: CGImage, now: Date) -> Bool {
        if let last = backdropCheck, now.timeIntervalSince(last.at) < 1, LiveOutline.movement(from: last.quad, to: quad) <= 0.03 {
            return last.isBackdrop
        }
        let result = DocumentCrop.isBackdrop(quad, in: image)
        backdropCheck = (quad, now, result)
        return result
    }

    /// Lọc rung tay: dời ít thì đi nửa đường mỗi lượt, dời nhiều (sang tờ khác) thì theo ngay.
    private func smoothed(_ quad: CropQuad) -> CropQuad {
        guard let previous = shown, LiveOutline.movement(from: previous, to: quad) <= Self.smoothingLimit else {
            shown = quad
            return quad
        }
        func mix(_ a: CGPoint, _ b: CGPoint) -> CGPoint { CGPoint(x: (a.x + b.x) / 2, y: (a.y + b.y) / 2) }
        let next = CropQuad(topLeft: mix(previous.topLeft, quad.topLeft), topRight: mix(previous.topRight, quad.topRight),
                            bottomRight: mix(previous.bottomRight, quad.bottomRight), bottomLeft: mix(previous.bottomLeft, quad.bottomLeft))
        shown = next
        return next
    }

    /// Dời trung bình của bốn góc: không phụ thuộc hai bộ nhận gọi góc nào là "trên trái".
    private static func offset(from a: CropQuad, to b: CropQuad) -> CGVector {
        let pairs = zip(a.corners, b.corners)
        return CGVector(dx: pairs.map { $1.x - $0.x }.reduce(0, +) / 4, dy: pairs.map { $1.y - $0.y }.reduce(0, +) / 4)
    }

    private static func shifted(_ quad: CropQuad, by offset: CGVector) -> CropQuad {
        func move(_ p: CGPoint) -> CGPoint { CGPoint(x: p.x + offset.dx, y: p.y + offset.dy) }
        return CropQuad(topLeft: move(quad.topLeft), topRight: move(quad.topRight),
                        bottomRight: move(quad.bottomRight), bottomLeft: move(quad.bottomLeft))
    }

    // MARK: Báo lên giao diện

    private func publish(_ frame: LiveFrame?) {
        guard frame != published else { return }
        published = frame
        let model = model
        DispatchQueue.main.async { model.frame = frame }
    }

    /// Ẩn khung nhưng giữ lời của bộ cắt (cái khay đang che giấy tờ trong chốc lát).
    private func hide() {
        shown = nil
        publish(nil)
    }

    /// Mất giấy, tắt camera hay đổi ảnh mẫu: quên hết. Chạy trên `frameQueue`.
    private func reset() {
        generation += 1
        lastSeen = nil
        shown = nil
        verdict = .checking
        candidate = nil
        verdictQuad = nil
        verdictOutline = nil
        verdictAt = nil
        verdictAsked = .distantPast
        backdropCheck = nil
        publish(nil)
    }

    // MARK: Camera giả

    /// Camera giả không có luồng video: đo một lần trên ảnh sẽ được "chụp" kế tiếp, đúng các bước của luồng thật, để
    /// thử khung vẽ trên Simulator. `nil` là xóa ảnh mẫu.
    func showStill(_ url: URL?) {
        frameQueue.async { [self] in
            reset()
            let image = url.flatMap(Self.decodeStill)
            let model = model
            DispatchQueue.main.async { model.still = image }
            guard let url, let image else { return }
            if let size = Self.pixelSize(url) { photoPixels = Self.decodedPixels(width: size.width, height: size.height) }
            let now = Date()
            let analysis = DocumentCrop.analyze(image)
            // Bộ nhận tài liệu của Vision không chạy đúng trên Simulator (độ tin cậy 0 hay một tứ giác vô nghĩa cho mọi ảnh):
            // ảnh mẫu lấy tứ giác của bộ cắt thật, rồi gợi ý Cắt lại của nó, để vẫn thử được khung vẽ. Camera thật giữ đúng
            // luật của bản Mac.
            guard let quad = analysis.quad ?? analysis.suggestion ?? fastQuad(in: image) else { return }
            verdictQuad = quad
            verdictOutline = analysis.quad
            verdictAt = now
            accept(analysis.quad != nil ? .willCrop : .keepsWhole(analysis.reason ?? .noEdges), immediately: true)
            // Đã có lời cho đúng cảnh này: lượt nhận chỉ còn chọn tứ giác để vẽ, không hỏi lại bộ cắt.
            verdictAsked = now
            step(image, at: now, delivered: 0, found: quad)
        }
    }

    private static func decodeStill(_ url: URL) -> CGImage? {
        guard let source = CGImageSourceCreateWithURL(url as CFURL, nil) else { return nil }
        let options: [CFString: Any] = [
            kCGImageSourceCreateThumbnailFromImageAlways: true,
            kCGImageSourceCreateThumbnailWithTransform: true,
            kCGImageSourceThumbnailMaxPixelSize: analysisEdge,
        ]
        return CGImageSourceCreateThumbnailAtIndex(source, 0, options as CFDictionary)
    }

    private static func pixelSize(_ url: URL) -> (width: Int, height: Int)? {
        guard let source = CGImageSourceCreateWithURL(url as CFURL, nil),
              let properties = CGImageSourceCopyPropertiesAtIndex(source, 0, nil) as? [CFString: Any],
              let width = (properties[kCGImagePropertyPixelWidth] as? NSNumber)?.intValue,
              let height = (properties[kCGImagePropertyPixelHeight] as? NSNumber)?.intValue else { return nil }
        return (width, height)
    }
}
