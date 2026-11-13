import AVFoundation
import AppKit
import CoreImage
import SmartDocCore
import Vision

enum DeskCameraError: LocalizedError {
    case unavailable, noPhoto, timedOut

    var errorDescription: String? {
        switch self {
        case .unavailable: return "Camera đang không sẵn sàng."
        case .noPhoto: return "Camera không trả về ảnh."
        case .timedOut: return "Camera không phản hồi."
        }
    }
}

/// Giữ continuation của một lần chụp. Chỉ kết thúc một lần, dù ảnh về, lỗi hay hết giờ.
private final class PhotoRequest: NSObject, AVCapturePhotoCaptureDelegate {
    private var continuation: CheckedContinuation<Data, Error>?
    private let lock = NSLock()
    var onFinish: (() -> Void)?

    /// Nguồn ảnh cho nhật ký chẩn đoán: desk view hay camera thường.
    private let source: String

    init(_ continuation: CheckedContinuation<Data, Error>, source: String) {
        self.continuation = continuation
        self.source = source
    }

    func finish(_ result: Result<Data, Error>) {
        lock.lock()
        let pending = continuation
        continuation = nil
        lock.unlock()
        guard let pending else { return }
        pending.resume(with: result)
        onFinish?()
    }

    func photoOutput(_ output: AVCapturePhotoOutput, didFinishProcessingPhoto photo: AVCapturePhoto, error: Error?) {
        if let error { return finish(.failure(error)) }
        let size = photo.resolvedSettings.photoDimensions
        ContinuityMenu.note("camera tren ban: anh that \(size.width)x\(size.height) tu \(source)")
        guard let data = photo.fileDataRepresentation() else { return finish(.failure(DeskCameraError.noPhoto)) }
        finish(.success(data))
    }

    func photoOutput(_ output: AVCapturePhotoOutput, didFinishCaptureFor settings: AVCaptureResolvedPhotoSettings, error: Error?) {
        finish(.failure(error ?? DeskCameraError.noPhoto))
    }
}

/// Nhận khung giấy trên luồng video của phiên chụp, như CamScanner. Chạy trên hàng đợi riêng của đầu ra video:
/// bộ nhận tài liệu nhanh mỗi ~120 ms cho khung vẽ mượt; đúng `DocumentCrop.analyze` của app chạy ở hàng đợi khác
/// khi giấy dời hay kết quả cũ, cho màu và lý do. Ảnh phân tích là đúng vùng zoom ở độ phân giải thật, như ảnh sẽ lưu.
private final class LiveFrameWatcher: NSObject, AVCaptureVideoDataOutputSampleBufferDelegate {
    private let lock = NSLock()
    private var _zoom: CGFloat = 1
    private var _center = CGPoint(x: 0.5, y: 0.5)
    private var _enabled = true
    private var _autoShoot = true
    private var _minMegapixels = 0.0
    private var _lastSharpness = 0.0
    private var _pendingCapture = false
    /// Số lần bấm chụp tay, để biết cổng đã bảo chụp rồi mà người dùng có tự chụp tờ ấy chưa.
    private var _manualMarks = 0
    private var _framingMoving = false
    private var analyzing = false
    var zoom: CGFloat {
        get { lock.withLock { _zoom } }
        set { lock.withLock { _zoom = newValue } }
    }
    /// Tâm vùng zoom (0…1, gốc trên trái) trong khung hình như luồng video đưa tới.
    var center: CGPoint {
        get { lock.withLock { _center } }
        set { lock.withLock { _center = newValue } }
    }
    private var _rotation = 0
    /// Góc xoay của luồng video đưa tới, ghi vào mỗi khung giấy để nơi vẽ và tự canh biết chiều đã đo.
    var rotation: Int {
        get { lock.withLock { _rotation } }
        set { lock.withLock { _rotation = newValue } }
    }

    /// Đổi góc hay đổi camera: kết quả đo trong chiều cũ không dùng được nữa.
    func forget() {
        frameQueue.async { [self] in
            current = nil
            verdict = .checking
            verdictQuad = nil
            verdictAt = nil
            verdictOutline = nil
            gate.lost()
            report(nil)
        }
    }

    /// Báo kèm danh tính bộ nhận: controller bỏ khung của bộ nhận cũ (camera trước, lượt trước) đến muộn.
    private func report(_ outline: LiveOutline?) { onOutline(ObjectIdentifier(self), outline) }
    /// Vùng xem đang dời (tự canh giấy): chưa hỏi bộ cắt thật, vì lời đáp cho một vùng giữa đường là bỏ đi mà còn chiếm
    /// lượt, làm lời đáp cho vùng đã đứng yên về muộn và tự chụp chờ thêm.
    var framingMoving: Bool {
        get { lock.withLock { _framingMoving } }
        set { lock.withLock { _framingMoving = newValue } }
    }
    var enabled: Bool {
        get { lock.withLock { _enabled } }
        set { lock.withLock { _enabled = newValue } }
    }
    var autoShoot: Bool {
        get { lock.withLock { _autoShoot } }
        set { lock.withLock { _autoShoot = newValue } }
    }
    /// Trang nhỏ hơn chừng này (MP) thì không tự chụp, chỉ nhắc đưa gần.
    var minMegapixels: Double {
        get { lock.withLock { _minMegapixels } }
        set { lock.withLock { _minMegapixels = newValue } }
    }
    /// Số đo nét gần nhất, để ghi vào nhật ký lúc chụp.
    var lastSharpness: Double { lock.withLock { _lastSharpness } }

    private let frameQueue: DispatchQueue
    private let verdictQueue = DispatchQueue(label: "SmartDoc.DeskVerdict", qos: .utility)
    private let context = CIContext(options: [.cacheIntermediates: false])
    private let onOutline: @Sendable (ObjectIdentifier, LiveOutline?) -> Void
    /// Kèm số lần chụp tay lúc cổng bảo chụp, để `rearm(after:)` biết tờ ấy đã được chụp tay chưa.
    private let onAutoShoot: @Sendable (ObjectIdentifier, Int) -> Void
    // Chỉ chạm trên `frameQueue`.
    private var lastFast = Date.distantPast
    private var misses = 0
    private var current: CropQuad?
    private var verdict: LiveOutline.Verdict = .checking
    private var verdictQuad: CropQuad?
    private var verdictAt: Date?
    /// Tứ giác của bộ cắt thật, trong vùng zoom lúc phân tích. Khung vẽ và tự canh theo nó khi lời còn tươi.
    private var verdictOutline: (quad: CropQuad, region: CGRect)?
    private var gate = AutoShootGate()
    /// Lần gần nhất hỏi "tứ giác này là nền (khay, tấm lót) hay giấy tờ": tứ giác đứng yên thì dùng lại trong một giây.
    private var backdropCheck: (quad: CropQuad, at: Date, isBackdrop: Bool)?
    /// Lúc người dùng chụp tay trong khi app chưa thấy giấy tờ nào trong khay.
    private var blindCaptureAt: Date?

    init(frameQueue: DispatchQueue, onOutline: @escaping @Sendable (ObjectIdentifier, LiveOutline?) -> Void,
         onAutoShoot: @escaping @Sendable (ObjectIdentifier, Int) -> Void) {
        self.frameQueue = frameQueue
        self.onOutline = onOutline
        self.onAutoShoot = onAutoShoot
    }

    /// Người dùng vừa bấm chụp: khóa tự chụp cho tới khi giấy rời khung hay dời nhiều.
    func markCaptured() {
        lock.withLock {
            _pendingCapture = true
            _manualMarks += 1
        }
    }

    /// Đợt chụp không nhận lần tự chụp vừa rồi (đang lưu tờ trước, đang xem lớn): mở lại cổng để cùng tờ đang yên
    /// tự chụp khi đợt sẵn sàng. Người dùng đã bấm chụp tay từ lúc đó thì tờ này đã có ảnh, giữ khóa.
    func rearm(after marks: Int) {
        frameQueue.async { [self] in
            guard lock.withLock({ _manualMarks == marks && !_pendingCapture }) else { return }
            gate.rearm()
        }
    }

    /// Phương sai Laplacian của vùng giấy thu về ~480 px, trên ảnh xám 8 bit. `box` theo gốc dưới trái như CGContext.
    private static func sharpness(of image: CGImage, box: CGRect) -> Double {
        guard box.width >= 8, box.height >= 8 else { return 0 }
        let scale = min(1, 480 / box.width)
        let w = Int(box.width * scale), h = Int(box.height * scale)
        var bytes = [UInt8](repeating: 0, count: w * h)
        let drawn = bytes.withUnsafeMutableBytes { raw -> Bool in
            guard let context = CGContext(data: raw.baseAddress, width: w, height: h, bitsPerComponent: 8, bytesPerRow: w,
                                          space: CGColorSpaceCreateDeviceGray(), bitmapInfo: CGImageAlphaInfo.none.rawValue)
            else { return false }
            context.interpolationQuality = .medium
            context.draw(image, in: CGRect(x: -box.minX * scale, y: -box.minY * scale,
                                           width: CGFloat(image.width) * scale, height: CGFloat(image.height) * scale))
            return true
        }
        guard drawn, w > 2, h > 2 else { return 0 }
        var sum = 0.0, squares = 0.0
        var count = 0
        for y in 1..<(h - 1) {
            let row = y * w
            for x in 1..<(w - 1) {
                let i = row + x
                let lap = Double(4 * Int(bytes[i]) - Int(bytes[i - 1]) - Int(bytes[i + 1]) - Int(bytes[i - w]) - Int(bytes[i + w]))
                sum += lap
                squares += lap * lap
                count += 1
            }
        }
        guard count > 0 else { return 0 }
        let mean = sum / Double(count)
        return squares / Double(count) - mean * mean
    }

    func captureOutput(_ output: AVCaptureOutput, didOutput sampleBuffer: CMSampleBuffer, from connection: AVCaptureConnection) {
        guard enabled else {
            clear()
            return
        }
        let now = Date()
        guard now.timeIntervalSince(lastFast) >= 0.12, let buffer = CMSampleBufferGetImageBuffer(sampleBuffer) else { return }
        lastFast = now
        let width = CVPixelBufferGetWidth(buffer), height = CVPixelBufferGetHeight(buffer)
        let region = DeskZoom.region(width: width, height: height, zoom: zoom, center: center)
        // CIImage gốc dưới trái; vùng zoom tính từ gốc trên trái.
        let rect = CGRect(x: region.minX, y: CGFloat(height) - region.maxY, width: region.width, height: region.height)
        guard let image = context.createCGImage(CIImage(cvPixelBuffer: buffer).cropped(to: rect), from: rect) else { return }
        let request = VNDetectDocumentSegmentationRequest()
        try? VNImageRequestHandler(cgImage: image, options: [:]).perform([request])
        guard let found = request.results?.first, found.confidence >= 0.7, CropQuad(found).isUsable else {
            // Một khung hụt không làm khung nhấp nháy. Mất hẳn thì báo đều mỗi khung: tự canh đếm số lần mất để về khung
            // đầy rồi tìm lại, không kẹt ở vùng zoom đã không còn giấy.
            misses += 1
            if misses >= 2, !clear() { report(nil) }
            return
        }
        misses = 0
        // Bộ nhận tài liệu chỉ cho tứ giác gần đúng (lệch vài % quanh thẻ); dò lại mép màu ngay trên ảnh vùng zoom để
        // khung bám đúng mép như ảnh cắt sẽ ra.
        let quad = LiveOutline.refined(CropQuad(found), in: image)
        current = quad
        let sharpness = Self.sharpness(of: image, box: Self.pixelBox(of: quad, in: image))
        let megapixels = LiveOutline.megapixels(of: quad, region: region)
        lock.withLock { _lastSharpness = sharpness }
        // Bộ nhận nhanh hay bắt cả cái khay hay tấm lót (bề mặt trơn chạm mép khung) thay vì giấy tờ nằm trong đó. Khi ấy
        // chỉ bộ cắt thật biết giấy tờ ở đâu: hỏi nó dày hơn, vì cái khay đứng yên nên tứ giác nhanh không báo có gì đổi.
        let backdrop = isBackdrop(quad, in: image, now: now)
        let age = verdictAt.map { now.timeIntervalSince($0) }
        let (busy, moving) = lock.withLock { (analyzing, _framingMoving) }
        if !busy, !moving, LiveOutline.needsVerdict(previous: verdictQuad, current: quad, age: age,
                                                    maxAge: backdrop ? Self.backdropVerdictAge : LiveOutline.verdictMaxAge) {
            lock.withLock { analyzing = true }
            verdictQuad = quad
            verdictQueue.async { [self] in
                let analysis = DocumentCrop.analyze(image)
                let result: LiveOutline.Verdict = analysis.quad != nil ? .willCrop : .keepsWhole(analysis.reason ?? .noEdges)
                frameQueue.async {
                    self.verdict = result
                    self.verdictAt = Date()
                    self.verdictOutline = analysis.quad.map { ($0, region) }
                    self.lock.withLock { self.analyzing = false }
                }
            }
        }
        // Người dùng vừa bấm chụp bằng tay: khóa lại với đúng tứ giác đang thấy.
        let manual = lock.withLock { () -> Bool in
            let pending = _pendingCapture
            _pendingCapture = false
            return pending
        }
        let (shootOn, minimum) = lock.withLock { (_autoShoot, _minMegapixels) }
        // Lời "sẽ cắt" còn dùng được của bộ cắt thật, kèm vùng xem lúc nó phân tích.
        var confirmed: (quad: CropQuad, region: CGRect)?
        if verdict == .willCrop, let outline = verdictOutline, let age = verdictAt.map({ now.timeIntervalSince($0) }),
           age <= LiveOutline.verdictMaxAge {
            confirmed = outline
        }
        if backdrop {
            // Không bao giờ vẽ khung quanh cái khay, và tự canh, tự chụp không bám vào nó. Chưa thấy giấy tờ bên trong
            // (khay trống, tay đang che, chưa có lời đáp) thì coi như chưa có giấy.
            guard let confirmed else {
                if manual {
                    // Chụp tay khi app chưa thấy giấy tờ: khóa tự chụp cho tới khi bộ cắt, hỏi sau lần chụp này, nói khay đã trống.
                    gate.markCaptured(nil)
                    blindCaptureAt = now
                } else if case .keepsWhole = verdict, let answered = verdictAt, answered > (blindCaptureAt ?? .distantPast) {
                    gate.lost()
                    blindCaptureAt = nil
                }
                report(nil)
                return
            }
            // Đếm đứng yên và đo nét trên chính giấy tờ; chỉ làm được khi lời đáp thuộc đúng vùng xem hiện tại.
            let here = confirmed.region == region
            let subject = Self.pixelBox(of: confirmed.quad, in: image)
            let subjectSharpness = here ? Self.sharpness(of: image, box: subject) : sharpness
            let subjectMegapixels = LiveOutline.megapixels(of: confirmed.quad, region: confirmed.region)
            if here { lock.withLock { _lastSharpness = subjectSharpness } }
            if manual { gate.markCaptured(here ? confirmed.quad : nil) }
            let ready = here && shootOn && subjectSharpness >= LiveOutline.minSharpness && subjectMegapixels >= minimum
            if here, gate.frame(confirmed.quad, ready: ready) { onAutoShoot(ObjectIdentifier(self), lock.withLock { _manualMarks }) }
            report(LiveOutline(quad: confirmed.quad, verdict: .willCrop, sharpness: subjectSharpness, megapixels: subjectMegapixels,
                               hold: shootOn ? gate.hold : 0, region: confirmed.region, frame: CGSize(width: width, height: height),
                               rotation: rotation))
            return
        }
        if manual { gate.markCaptured(quad) }
        // Lời "sẽ cắt" chỉ dùng được khi tính trên tứ giác gần vị trí hiện tại.
        let verdictFresh = verdictQuad.map { LiveOutline.movement(from: $0, to: quad) <= 0.02 } ?? false
        // Bộ cắt thật là người quyết: lời còn tươi và đã thấy giấy thì khung vẽ, số MP và tự canh theo tứ giác của nó
        // (bám mép như ảnh cắt sẽ ra, đo trong vùng lúc phân tích), không theo bộ nhận nhanh có thể bắt nhầm bóng chân giá.
        var shownQuad = quad, shownRegion = region, shownMegapixels = megapixels
        if let confirmed {
            shownQuad = confirmed.quad
            shownRegion = confirmed.region
            shownMegapixels = LiveOutline.megapixels(of: confirmed.quad, region: confirmed.region)
        }
        let ready = shootOn && verdictFresh && verdict == .willCrop && sharpness >= LiveOutline.minSharpness && shownMegapixels >= minimum
        if gate.frame(quad, ready: ready) { onAutoShoot(ObjectIdentifier(self), lock.withLock { _manualMarks }) }
        report(LiveOutline(quad: shownQuad, verdict: verdict, sharpness: sharpness, megapixels: shownMegapixels,
                              hold: shootOn ? gate.hold : 0, region: shownRegion, frame: CGSize(width: width, height: height),
                              rotation: rotation))
    }

    /// Cái khay đứng yên nên phải tự hỏi lại bộ cắt thật dày hơn mức thường, để đặt giấy tờ mới vào là thấy ngay.
    private static let backdropVerdictAge: TimeInterval = 0.5

    /// Hộp bao của tứ giác trên ảnh vùng zoom, gốc dưới trái như Vision và CGContext.
    private static func pixelBox(of quad: CropQuad, in image: CGImage) -> CGRect {
        let xs = quad.corners.map(\.x), ys = quad.corners.map(\.y)
        return CGRect(x: (xs.min() ?? 0) * CGFloat(image.width), y: (ys.min() ?? 0) * CGFloat(image.height),
                      width: ((xs.max() ?? 0) - (xs.min() ?? 0)) * CGFloat(image.width),
                      height: ((ys.max() ?? 0) - (ys.min() ?? 0)) * CGFloat(image.height))
    }

    /// Phép thử đo màu trên ảnh cả khung, và khi màu nói là nền thì còn dò vùng chữ bằng Vision: tứ giác gần như đứng yên thì
    /// dùng lại kết quả trong một giây.
    private func isBackdrop(_ quad: CropQuad, in image: CGImage, now: Date) -> Bool {
        if let last = backdropCheck, now.timeIntervalSince(last.at) < 1, LiveOutline.movement(from: last.quad, to: quad) <= 0.015 {
            return last.isBackdrop
        }
        let result = DocumentCrop.isBackdrop(quad, in: image)
        backdropCheck = (quad, now, result)
        return result
    }

    /// Trả true nếu vừa báo mất giấy (lần đầu sau khi có giấy).
    @discardableResult
    private func clear() -> Bool {
        gate.lost()
        guard current != nil else { return false }
        current = nil
        verdict = .checking
        verdictQuad = nil
        verdictAt = nil
        verdictOutline = nil
        backdropCheck = nil
        blindCaptureAt = nil
        report(nil)
        return true
    }
}

/// Zoom, tâm vùng xem và công tắc tự canh giấy, tách khỏi controller để kéo thanh trượt hay pinch chỉ vẽ lại thanh zoom và
/// preview, không dựng lại cả cửa sổ camera mỗi khung.
@MainActor
final class DeskFramingState: ObservableObject {
    @Published fileprivate(set) var zoom: CGFloat = 1
    /// Tâm vùng xem (0…1, gốc trên trái) theo chiều hình đang hiện.
    @Published fileprivate(set) var center = CGPoint(x: 0.5, y: 0.5)
    /// Tự canh giấy như Center Stage: vùng xem đi theo tờ giấy. Bật thì thanh zoom chỉ hiển thị.
    @Published fileprivate(set) var autoFrame = false
}

/// Camera đã chọn và phiên AVFoundation. Thiết bị được ghim: mất thiết bị thì báo, không tự đổi sang camera khác.
@MainActor
final class DeskCameraController: ObservableObject {
    enum Access { case unknown, granted, denied }

    @Published private(set) var access: Access = .unknown
    @Published private(set) var devices: [DeskDevice] = []
    @Published private(set) var selectedID: String?
    /// Kích thước lớn nhất thiết bị công bố cho ảnh chụp. Ảnh thật ghi trong nhật ký chẩn đoán.
    @Published private(set) var photoSize: CGSize?
    /// Camera đã chọn đang cho hình.
    @Published private(set) var isLive = false
    /// Mở thiết bị đã chọn thất bại, khác với đang nối.
    @Published private(set) var failedToOpen = false
    /// Nhớ riêng cho Desk View và cho camera thường: Desk View đã đúng chiều người ngồi, camera thường theo cách gá iPhone.
    /// Góc xoay thật của luồng video đưa tới bộ nhận khung giấy (ép bằng góc preview; thiết bị không cho thì 0), để
    /// khung vẽ xoay bù phần chênh với preview.
    @Published private(set) var videoRotation = 0
    @Published var rotation: Int {
        didSet {
            UserDefaults.standard.set(rotation, forKey: rotationKey)
            applyRotation()
        }
    }
    /// Bật lại mỗi lần mở camera: tắt từ lần trước dễ bị quên, và ảnh gốc đã được giữ nên bật không còn rủi ro.
    @Published var autoCrop = true {
        didSet {
            liveWatcher?.enabled = autoCrop
            if !autoCrop { liveOutline = nil }
        }
    }
    /// Khung giấy đang thấy trên hình, kèm bộ cắt thật sẽ cắt hay giữ toàn ảnh. Nil khi chưa thấy giấy hay đang tắt Cắt theo giấy.
    @Published private(set) var liveOutline: LiveOutline?
    /// Tự chụp khi giấy đứng yên, khung xanh, ảnh nét và đủ lớn, như chế độ Batch của CamScanner. Nhớ lựa chọn.
    @Published var autoShoot: Bool {
        didSet {
            UserDefaults.standard.set(autoShoot, forKey: "deskAutoShoot")
            liveWatcher?.autoShoot = autoShoot
        }
    }
    /// Trang nhỏ hơn chừng này thì không tự chụp. Cửa sổ camera đặt theo loại giấy đang chụp.
    var autoShootMinimumMegapixels: Double = 0 {
        didSet { liveWatcher?.minMegapixels = autoShootMinimumMegapixels }
    }
    /// Đợt chụp bấm khi tự chụp quyết định; đặt bởi cửa sổ camera. Trả true nếu đợt nhận chụp; false thì cổng
    /// tự chụp mở lại để cùng tờ đang yên được chụp khi đợt sẵn sàng.
    var onAutoShoot: (() -> Bool)?
    /// Zoom số như thanh − + của Desk View: preview phóng một vùng, ảnh chụp chỉ giữ đúng vùng đó. Nhớ riêng theo loại camera.
    let framing = DeskFramingState()
    var zoom: CGFloat { framing.zoom }
    private var framingModel = DeskFraming()
    private var framingTicker: Timer?
    private var framingLogAt = Date.distantPast
    private var pinchStart: CGFloat?
    /// iPhone (hay Desk View của nó) có mặt nhưng camera đang bị app khác trên Mac dùng: Continuity Camera chỉ cho một app một lúc.
    @Published private(set) var phoneBusy = false
    private var rediscovery: DispatchWorkItem?
    private var lastInventory = ""
    /// Center Stage của macOS (theo khuôn mặt) đang hoạt động trên camera đã chọn: nó giành khung với tự canh giấy.
    @Published private(set) var systemCenterStage = false
    /// Người dùng vừa bật Center Stage của macOS trong Control Center nên app đã tắt Tự canh giấy để nhường (chế độ hợp tác).
    @Published private(set) var yieldedToSystemCenterStage = false
    private var persistZoom: DispatchWorkItem?

    /// Người dùng tự zoom (thanh trượt, − +, pinch): tắt tự canh giấy, đổi lớp preview ngay, ghi lưu sau khi tay dừng.
    func setZoom(_ value: CGFloat, manual: Bool = true) {
        let zoom = DeskZoom.clamped(value)
        if manual, framing.autoFrame { setAutoFrame(false) }
        guard zoom != framing.zoom else { return }
        framing.zoom = zoom
        framingModel.reset(zoom: zoom, center: framing.center)
        applyFraming()
        persistZoom?.cancel()
        let work = DispatchWorkItem { [weak self] in
            guard let self else { return }
            UserDefaults.standard.set(Double(self.framing.zoom), forKey: self.zoomKey)
        }
        persistZoom = work
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.4, execute: work)
    }

    func setAutoFrame(_ on: Bool) {
        guard framing.autoFrame != on else { return }
        framing.autoFrame = on
        UserDefaults.standard.set(on, forKey: "deskAutoFrame")
        if on {
            yieldedToSystemCenterStage = false
            Self.quietSystemCenterStage()
        }
        framingModel.reset(zoom: framing.zoom, center: framing.center)
        if !on, framing.center != CGPoint(x: 0.5, y: 0.5) {
            // Zoom tay luôn quanh tâm khung, như Desk View của macOS.
            framing.center = CGPoint(x: 0.5, y: 0.5)
            applyFraming()
        }
    }

    /// Pinch trên trackpad: `magnification` là tỷ lệ so với lúc bắt đầu cử chỉ.
    func pinch(magnification: CGFloat) {
        let start = pinchStart ?? framing.zoom
        pinchStart = start
        setZoom(start * magnification)
    }

    func endPinch() { pinchStart = nil }

    /// Lớp preview vừa đổi cỡ: transform có dời tâm phải tính lại theo cỡ mới.
    func previewLayoutChanged() { applyZoom() }

    /// Chế độ hợp tác theo header AVCaptureDevice.h: app được đặt `centerStageEnabled`, nhưng "the onus is on you to honor
    /// user intent" vì người dùng đổi được trong Control Center bất kỳ lúc nào. Ở chế độ `.user` mặc định, đặt là ném
    /// NSInvalidArgumentException nên không chạm vào. Đặt một lần khi khởi tạo, trước khi phiên chạy.
    private static func adoptCooperativeCenterStage() {
        guard AVCaptureDevice.centerStageControlMode == .user else { return }
        do {
            try ObjCExceptions.catching { AVCaptureDevice.centerStageControlMode = .cooperative }
            ContinuityMenu.note("center stage: che do hop tac")
        } catch { note(error) }
    }

    /// Tự canh giấy bật thì Center Stage của hệ thống phải tắt, nếu app được phép (không phải chế độ `.user`).
    private static func quietSystemCenterStage() {
        guard AVCaptureDevice.centerStageControlMode != .user, AVCaptureDevice.isCenterStageEnabled else { return }
        do {
            try ObjCExceptions.catching { AVCaptureDevice.isCenterStageEnabled = false }
            ContinuityMenu.note("center stage: app tat vi bat tu canh giay")
        } catch { note(error) }
    }

    /// Một bước tự canh theo khung giấy vừa nhận (hay mất giấy). Hộp giấy đo trong khung của luồng video, đổi về chiều hình đang hiện.
    private func autoFrame(with outline: LiveOutline?) {
        // Người dùng bật Center Stage của macOS trong lúc app đang tự canh: tôn trọng, nhường khung và nói lý do.
        let active = device?.isCenterStageActive ?? false
        if systemCenterStage != active { systemCenterStage = active }
        if framing.autoFrame, AVCaptureDevice.isCenterStageEnabled {
            setAutoFrame(false)
            yieldedToSystemCenterStage = true
            ContinuityMenu.note("center stage: nguoi dung bat trong Control Center, app tat tu canh giay")
            return
        }
        guard framing.autoFrame, photoSize != nil else { return }
        var box: CGRect?
        // Hộp đo trong chiều của luồng lúc đo (khung giấy mang theo góc và cỡ khung ấy), đổi về chiều hình đang hiện.
        if let outline, let raw = outline.box() {
            let turn = rotation - outline.rotation
            let corners = [CGPoint(x: raw.minX, y: raw.minY), CGPoint(x: raw.maxX, y: raw.minY),
                           CGPoint(x: raw.maxX, y: raw.maxY), CGPoint(x: raw.minX, y: raw.maxY)]
                .map { DeskZoom.rotated($0, clockwise: turn) }
            let xs = corners.map(\.x), ys = corners.map(\.y)
            box = CGRect(x: xs.min() ?? 0, y: ys.min() ?? 0, width: (xs.max() ?? 0) - (xs.min() ?? 0), height: (ys.max() ?? 0) - (ys.min() ?? 0))
        }
        let changed = framingModel.follow(box, at: Date().timeIntervalSinceReferenceDate)
        if changed { showFraming() }
        // Bộ nhận chỉ báo chừng 8 lần mỗi giây; quãng dời ngắn (0,18–0,4 giây) được vẽ theo nhịp riêng cho mượt.
        guard framingModel.isMoving else { return }
        runFramingTicker()
        if Date().timeIntervalSince(framingLogAt) >= 2 {
            framingLogAt = Date()
            let seen = box.map { String(format: "hop (%.2f, %.2f, %.2f, %.2f)", $0.minX, $0.minY, $0.width, $0.height) } ?? "mat giay"
            ContinuityMenu.note(String(format: "tu canh: %@, zoom %.2f tam (%.2f, %.2f)", seen, Double(framing.zoom),
                                       Double(framing.center.x), Double(framing.center.y)))
        }
    }

    private func showFraming() {
        framing.zoom = framingModel.zoom
        framing.center = framingModel.center
        applyFraming()
    }

    /// Chạy khi vùng xem đang dời, tự tắt khi tới nơi hay khi người dùng lấy lại quyền zoom.
    private func runFramingTicker() {
        guard framingTicker == nil else { return }
        liveWatcher?.framingMoving = true
        let timer = Timer(timeInterval: 1.0 / 60, repeats: true) { [weak self] _ in
            MainActor.assumeIsolated { self?.framingTick() }
        }
        RunLoop.main.add(timer, forMode: .common)
        framingTicker = timer
    }

    private func framingTick() {
        guard started, framing.autoFrame, framingModel.isMoving else {
            stopFramingTicker()
            return
        }
        if framingModel.advance(at: Date().timeIntervalSinceReferenceDate) { showFraming() }
        if !framingModel.isMoving { stopFramingTicker() }
    }

    private func stopFramingTicker() {
        framingTicker?.invalidate()
        framingTicker = nil
        liveWatcher?.framingMoving = false
    }

    /// Đưa zoom và tâm xuống lớp preview và bộ nhận khung giấy (tâm đổi về chiều của luồng video).
    private func applyFraming() {
        liveWatcher?.zoom = framing.zoom
        liveWatcher?.center = DeskZoom.rotated(framing.center, clockwise: videoRotation - rotation)
        applyZoom()
    }

    let session = AVCaptureSession()
    weak var previewLayer: AVCaptureVideoPreviewLayer? {
        didSet {
            applyRotation()
            applyZoom()
        }
    }
    /// Báo cho đợt chụp khi camera đã chọn mất hoặc có lại.
    var onAvailability: ((Bool) -> Void)?

    private let output = AVCapturePhotoOutput()
    private let videoOutput = AVCaptureVideoDataOutput()
    private let queue = DispatchQueue(label: "SmartDoc.DeskCamera")
    private let liveQueue = DispatchQueue(label: "SmartDoc.DeskLive", qos: .userInitiated)
    private var liveWatcher: LiveFrameWatcher?
    private var device: AVCaptureDevice?
    /// iPhone đứng sau Desk View đang chọn. iPhone mở khóa thì Desk View cũng dừng.
    private var phone: AVCaptureDevice?
    private var observers: [NSObjectProtocol] = []
    private var suspended: [NSKeyValueObservation] = []
    private var requests: [PhotoRequest] = []
    private var started = false
    /// Tăng mỗi lần mở và đóng. Việc chờ từ lượt trước không được tác động lên lượt sau.
    private var generation = 0
    /// Camera đang dùng do người dùng tự chọn trong danh sách: app không tự đổi sang camera khác.
    private var userChose = false
    /// Mục đã chọn, giữ cả khi thiết bị tạm biến khỏi danh sách, để chờ đúng nó quay lại.
    private var chosenEntry: DeskDevice?
    /// Camera Mac được chọn lúc không thấy iPhone nào: đó là dùng tạm, iPhone về thì chuyển lại như lời nhắc trên màn hình.
    /// iPhone có sẵn mà người dùng vẫn chọn camera Mac thì là chủ ý, không tự đổi.
    private var standingInForPhone = false
    /// Đã tự mở lại một lần sau lỗi phiên chụp. Chỉ người dùng chọn hay bấm Tìm lại mới cho thử tiếp: không vòng lặp.
    private var retriedAfterError = false
    /// Thiết bị về trong lúc đang chụp: xử lý khi ảnh về hay hết giờ, không đổi phiên giữa chừng.
    private var arrivalWhileShooting = false
    private var photoInFlight: Bool { !requests.isEmpty }
    private let askForAccess: @MainActor () async -> Bool

    /// Chỉ ghi khi người dùng tự chọn trong danh sách. Chọn tự động không ghi, để Desk View vẫn là mặc định.
    private static let choiceKey = "deskCameraChoice"
    private static var rememberedChoice: String? { UserDefaults.standard.string(forKey: choiceKey) }

    init(askForAccess: (@MainActor () async -> Bool)? = nil) {
        self.askForAccess = askForAccess ?? Self.systemAccess
        rotation = Self.landscape(UserDefaults.standard.integer(forKey: "deskRotation"))
        autoShoot = UserDefaults.standard.object(forKey: "deskAutoShoot") as? Bool ?? true
        framing.zoom = DeskZoom.clamped(CGFloat(UserDefaults.standard.double(forKey: "deskZoom")))
        framing.autoFrame = UserDefaults.standard.object(forKey: "deskAutoFrame") as? Bool ?? true
        framingModel.reset(zoom: framing.zoom, center: framing.center)
        Self.adoptCooperativeCenterStage()
        if framing.autoFrame { Self.quietSystemCenterStage() }
        videoOutput.videoSettings = [kCVPixelBufferPixelFormatTypeKey as String: kCVPixelFormatType_32BGRA]
        videoOutput.alwaysDiscardsLateVideoFrames = true
    }

    var selectedDevice: DeskDevice? { devices.first { $0.id == selectedID } }

    private var rotationKey: String { selectedDevice?.isDeskView == true ? "deskViewRotation" : "deskRotation" }
    private var zoomKey: String { selectedDevice?.isDeskView == true ? "deskViewZoom" : "deskZoom" }

    func start() async {
        guard !started else { return }
        started = true
        autoCrop = true
        userChose = false
        retriedAfterError = false
        generation += 1
        let current = generation
        let granted = await askForAccess()
        // Cửa sổ có thể đã đóng trong lúc macOS hỏi quyền: không mở lại camera đã đóng.
        guard current == generation else { return }
        access = granted ? .granted : .denied
        guard granted else { return }
        observe()
        refreshDevices()
        if let choice = DeskDevice.preferred(in: devices, remembered: Self.rememberedChoice) { select(choice.id, remember: false) }
        scheduleRediscovery()
    }

    func stop() {
        started = false
        generation += 1
        rediscovery?.cancel()
        rediscovery = nil
        observers.forEach(NotificationCenter.default.removeObserver)
        observers = []
        suspended = []
        device = nil
        phone = nil
        selectedID = nil
        chosenEntry = nil
        userChose = false
        standingInForPhone = false
        arrivalWhileShooting = false
        isLive = false
        failedToOpen = false
        photoSize = nil
        onAvailability = nil
        videoOutput.setSampleBufferDelegate(nil, queue: nil)
        stopFramingTicker()
        liveWatcher = nil
        liveOutline = nil
        let session = session
        queue.async { if session.isRunning { session.stopRunning() } }
    }

    private static func systemAccess() async -> Bool {
        switch AVCaptureDevice.authorizationStatus(for: .video) {
        case .authorized: return true
        case .notDetermined: return await AVCaptureDevice.requestAccess(for: .video)
        default: return false
        }
    }

    func openPrivacySettings() {
        if let url = URL(string: "x-apple.systempreferences:com.apple.preference.security?Privacy_Camera") {
            NSWorkspace.shared.open(url)
        }
    }

    private func discover() -> [AVCaptureDevice] {
        AVCaptureDevice.DiscoverySession(deviceTypes: [.continuityCamera, .deskViewCamera, .builtInWideAngleCamera, .external],
                                         mediaType: .video, position: .unspecified).devices
    }

    /// Người dùng bấm Tìm lại, hay vòng tự tìm mỗi 3 giây (`automatic`): quét lại danh sách và chọn iPhone nếu đã có.
    /// Camera đã chọn mà không mở được thì Tìm lại mở lại đúng nó; vòng tự tìm chỉ mở lại khi app khác vừa nhả iPhone,
    /// để không chớp "Đang nối camera" mỗi 3 giây.
    func rediscover(automatic: Bool = false) {
        guard started else { return }
        let wasBusy = phoneBusy
        refreshDevices()
        if let id = selectedID {
            if failedToOpen, !photoInFlight, devices.contains(where: { $0.id == id }), !automatic || (wasBusy && !phoneBusy) {
                if !automatic { retriedAfterError = false }
                select(id, remember: false)
            }
        } else if let choice = DeskDevice.preferred(in: devices, remembered: Self.rememberedChoice) {
            select(choice.id, remember: false)
        }
        scheduleRediscovery()
    }

    /// iPhone không bắn thông báo khi app khác thả camera, nên khi chưa chọn được iPhone thì cứ 3 giây quét lại một lần.
    private func scheduleRediscovery() {
        rediscovery?.cancel()
        guard started, selectedID == nil || failedToOpen || !devices.contains(where: \.isIPhone) else { return }
        let work = DispatchWorkItem { [weak self] in
            MainActor.assumeIsolated { self?.rediscover(automatic: true) }
        }
        rediscovery = work
        DispatchQueue.main.asyncAfter(deadline: .now() + 3, execute: work)
    }

    /// Desk View chỉ được nhận là của iPhone khi chính iPhone đó khai nó là camera đi kèm.
    @discardableResult
    private func refreshDevices() -> [AVCaptureDevice] {
        let found = discover()
        let phones = found.filter { $0.isContinuityCamera || $0.deviceType == .deskViewCamera }
        let busy = phones.contains { $0.isInUseByAnotherApplication }
        if phoneBusy != busy { phoneBusy = busy }
        // Nhật ký chỉ có loại và số lượng, không có tên thiết bị (tên do người dùng đặt).
        let inventory = "camera tren ban: thay \(found.count) thiet bi, iphone \(found.filter(\.isContinuityCamera).count), desk view \(found.filter { $0.deviceType == .deskViewCamera }.count), ban \(phones.filter(\.isInUseByAnotherApplication).count)"
        if inventory != lastInventory {
            lastInventory = inventory
            ContinuityMenu.note(inventory)
        }
        devices = DeskDevice.ordered(found.map { device in
            let kind: DeskDevice.Kind
            if device.isContinuityCamera {
                kind = .iPhone
            } else if device.deviceType == .deskViewCamera,
                      let owner = found.first(where: { $0.companionDeskViewCamera?.uniqueID == device.uniqueID }) {
                kind = .deskView(phoneID: owner.uniqueID)
            } else {
                kind = .other
            }
            return DeskDevice(id: device.uniqueID, name: device.localizedName, kind: kind)
        })
        return found
    }

    /// Chỉ gọi khi người dùng chọn, hoặc khi đúng thiết bị quay lại. `remember` chỉ khi người dùng tự chọn trong danh sách.
    func select(_ id: String, remember: Bool = true) {
        guard started else { return }
        let found = refreshDevices()
        guard let chosen = found.first(where: { $0.uniqueID == id }), let entry = selectedEntry(id) else { return }
        let previous = selectedID
        selectedID = id
        chosenEntry = entry
        if previous != id { standingInForPhone = entry.phoneID == nil && !devices.contains { $0.phoneID != nil } }
        // Chọn lại đúng camera đang dùng (nối lại, Tìm lại) giữ nguyên việc ai đã chọn nó.
        if remember {
            userChose = true
            retriedAfterError = false
        } else if previous != id {
            userChose = false
        }
        if remember, entry.phoneID != nil { UserDefaults.standard.set(id, forKey: Self.choiceKey) }
        device = chosen
        phone = entry.isDeskView ? found.first { $0.uniqueID == entry.phoneID } : nil
        rotation = Self.landscape(UserDefaults.standard.integer(forKey: rotationKey))
        framing.center = CGPoint(x: 0.5, y: 0.5)
        setZoom(DeskZoom.clamped(CGFloat(UserDefaults.standard.double(forKey: zoomKey))), manual: false)
        applyFraming()
        watchSuspension(of: [chosen, phone].compactMap { $0 })
        updateLive(false)
        failedToOpen = false
        photoSize = nil
        liveOutline = nil
        // Chỉ nhận từ đúng bộ nhận đang dùng: khung của camera trước đến muộn không được hiện hay kéo tự canh đi.
        let watcher = LiveFrameWatcher(frameQueue: liveQueue, onOutline: { [weak self] sender, outline in
            DispatchQueue.main.async {
                MainActor.assumeIsolated {
                    guard let self, let current = self.liveWatcher, ObjectIdentifier(current) == sender else { return }
                    if self.liveOutline != outline { self.liveOutline = outline }
                    self.autoFrame(with: outline)
                }
            }
        }, onAutoShoot: { [weak self] sender, marks in
            DispatchQueue.main.async {
                MainActor.assumeIsolated {
                    guard let self, let current = self.liveWatcher, ObjectIdentifier(current) == sender else { return }
                    guard self.autoShoot, self.onAutoShoot?() == true else {
                        current.rearm(after: marks)
                        return
                    }
                    ContinuityMenu.note("camera tren ban: tu chup, net \(Int(current.lastSharpness))")
                }
            }
        })
        watcher.zoom = framing.zoom
        watcher.center = DeskZoom.rotated(framing.center, clockwise: videoRotation - rotation)
        watcher.rotation = videoRotation
        watcher.enabled = autoCrop
        watcher.autoShoot = autoShoot
        watcher.minMegapixels = autoShootMinimumMegapixels
        liveWatcher = watcher
        // Bộ nhận mới chỉ gắn khi đã nối đúng thiết bị (`didConfigure`): trước đó luồng vẫn là của camera cũ.
        videoOutput.setSampleBufferDelegate(nil, queue: nil)
        let session = session, output = output, video = videoOutput, queue = queue, current = generation
        queue.async { [weak self] in
            let result = Self.open(session, output: output, video: video, device: chosen)
            let running = session.isRunning
            DispatchQueue.main.async {
                MainActor.assumeIsolated { self?.didConfigure(id: id, generation: current, photo: result, running: running) }
            }
        }
    }

    private func selectedEntry(_ id: String) -> DeskDevice? { devices.first { $0.id == id } }

    private func didConfigure(id: String, generation: Int, photo: CGSize?, running: Bool) {
        guard generation == self.generation, selectedID == id else { return }
        photoSize = photo
        // Nối được mà phiên không chạy cũng là không mở được: hiện Tìm lại thay vì chờ mãi.
        failedToOpen = photo == nil || !running
        applyRotation()
        if let liveWatcher { videoOutput.setSampleBufferDelegate(liveWatcher, queue: liveQueue) }
        // iPhone đang mở khóa lúc nối thì chưa có hình: không báo sẵn sàng để nút Chụp không hỏng ngầm.
        updateLive(running && photo != nil && !isPaused)
        if failedToOpen { scheduleRediscovery() }
    }

    /// Mở thiết bị với format cho ảnh lớn nhất. Trả về kích thước ảnh đang dùng được, nil nếu không mở được.
    private nonisolated static func open(_ session: AVCaptureSession, output: AVCapturePhotoOutput,
                                         video: AVCaptureVideoDataOutput, device: AVCaptureDevice) -> CGSize? {
        session.beginConfiguration()
        let attached = attach(session, output: output, video: video, device: device)
        // Giữ khóa qua `startRunning`: thả sớm thì phiên chụp đặt lại format theo preset của nó.
        let locked = attached && (try? device.lockForConfiguration()) != nil
        defer { if locked { device.unlockForConfiguration() } }
        if locked, let best = bestFormat(of: device) {
            do { try ObjCExceptions.catching { device.activeFormat = device.formats[best.index] } } catch { note(error) }
            ContinuityMenu.note("camera tren ban: mo \(label(device)), \(device.formats.count) format, chon \(best.photoWidth)x\(best.photoHeight)")
        }
        var size: DeskPhotoSize?
        if attached {
            do {
                try ObjCExceptions.catching {
                    size = matchOutput(output, to: device)
                    output.maxPhotoQualityPrioritization = .quality
                }
            } catch { note(error) }
        }
        session.commitConfiguration()
        guard attached else { return nil }
        if !session.isRunning { session.startRunning() }
        // Đọc lại sau khi chạy: chỉ tin format đang hoạt động thật.
        do { try ObjCExceptions.catching { size = matchOutput(output, to: device) } } catch { note(error) }
        let active = CMVideoFormatDescriptionGetDimensions(device.activeFormat.formatDescription)
        ContinuityMenu.note("camera tren ban: dang chay \(active.width)x\(active.height), anh toi da \(size?.width ?? 0)x\(size?.height ?? 0)")
        return size.map { CGSize(width: $0.width, height: $0.height) }
    }

    private nonisolated static func attach(_ session: AVCaptureSession, output: AVCapturePhotoOutput,
                                           video: AVCaptureVideoDataOutput, device: AVCaptureDevice) -> Bool {
        session.inputs.forEach(session.removeInput)
        guard let input = try? AVCaptureDeviceInput(device: device), session.canAddInput(input) else { return false }
        session.addInput(input)
        if !session.outputs.contains(output) {
            guard session.canAddOutput(output) else { return false }
            session.addOutput(output)
        }
        // Luồng video chỉ để nhận khung giấy; không có cũng vẫn chụp được.
        if !session.outputs.contains(video), session.canAddOutput(video) { session.addOutput(video) }
        return true
    }

    private nonisolated static func bestFormat(of device: AVCaptureDevice) -> DeskFormat? {
        var options: [DeskFormat] = []
        for (index, format) in device.formats.enumerated() {
            let rate = format.videoSupportedFrameRateRanges.map(\.maxFrameRate).max() ?? 0
            for size in format.supportedMaxPhotoDimensions {
                options.append(DeskFormat(index: index, photoWidth: Int(size.width), photoHeight: Int(size.height), maxFrameRate: rate))
            }
        }
        return DeskFormat.best(options)
    }

    /// Đưa output về kích thước lớn nhất của format đang hoạt động.
    @discardableResult
    private nonisolated static func matchOutput(_ output: AVCapturePhotoOutput, to device: AVCaptureDevice) -> DeskPhotoSize? {
        let sizes = device.activeFormat.supportedMaxPhotoDimensions.map { DeskPhotoSize(width: Int($0.width), height: Int($0.height)) }
        guard let largest = DeskPhotoSize.largest(of: sizes) else { return nil }
        if Int(output.maxPhotoDimensions.width) != largest.width || Int(output.maxPhotoDimensions.height) != largest.height {
            output.maxPhotoDimensions = CMVideoDimensions(width: Int32(largest.width), height: Int32(largest.height))
        }
        return largest
    }

    private nonisolated static func label(_ device: AVCaptureDevice) -> String {
        device.deviceType == .deskViewCamera ? "desk view" : "camera thuong"
    }

    /// Lý do là thông điệp của framework, không có nội dung hồ sơ.
    private nonisolated static func note(_ error: Error) {
        guard let failure = error as? ObjCFailure else { return }
        ContinuityMenu.note("camera tren ban: loi \(failure.name): \(failure.reason)")
    }

    private func applyRotation() {
        guard let connection = previewLayer?.connection else { return }
        let angle = CGFloat(rotation)
        if connection.isVideoRotationAngleSupported(angle) { connection.videoRotationAngle = angle }
        // Giấy trên bàn không được hiện ngược chữ.
        if connection.isVideoMirroringSupported {
            connection.automaticallyAdjustsVideoMirroring = false
            connection.isVideoMirrored = false
        }
        // Luồng video cho khung giấy giữ góc 0 và không gương, cùng chiều với ảnh chụp: chênh góc với preview do phép
        // đặt khung (`LiveOutline.layerPoint`) và phép quay tâm bù, đã có test. Xoay luồng theo preview từng làm luồng
        // và app lệch nhau một nhịp khi đổi góc, tự canh trôi lên mép và khung lật.
        var videoAngle = 0.0, videoMirrored = false
        if let live = videoOutput.connection(with: .video) {
            if live.isVideoRotationAngleSupported(0) { live.videoRotationAngle = 0 }
            if live.isVideoMirroringSupported {
                live.automaticallyAdjustsVideoMirroring = false
                live.isVideoMirrored = false
            }
            videoAngle = live.videoRotationAngle
            videoMirrored = live.isVideoMirrored
        }
        videoRotation = Int(videoAngle.rounded())
        liveWatcher?.rotation = videoRotation
        // Kết quả đo trong chiều cũ bỏ hết; tâm về giữa để tự canh bắt đầu lại từ khung đã biết.
        liveWatcher?.forget()
        framing.center = CGPoint(x: 0.5, y: 0.5)
        framingModel.reset(zoom: framing.zoom, center: framing.center)
        applyFraming()
        ContinuityMenu.note("camera tren ban: preview xoay \(Int(connection.videoRotationAngle)) guong \(connection.isVideoMirrored), luong video xoay \(Int(videoAngle)) guong \(videoMirrored)")
    }

    /// Lật hình 180°. Không còn xoay 90/270: hình camera luôn nằm ngang đầy khung như Smart Scan của CamScanner; chữ trong
    /// trang được tự xoay sau khi chụp, nên chiều preview chỉ là chuyện nhìn, và hình đứng trong khung ngang chỉ còn một dải hẹp.
    func turn() { rotation = (rotation + 180) % 360 }

    /// Mức xoay đã nhớ từ bản cũ có thể là 90/270; nay chỉ còn 0/180.
    private static func landscape(_ rotation: Int) -> Int { rotation % 180 == 0 ? ((rotation % 360) + 360) % 360 : 0 }

    /// Phóng preview quanh tâm vùng xem rồi dời tâm ấy về giữa lớp; lớp cha che phần tràn. Không animation để kéo thanh trượt
    /// hay pinch bám tay; tự canh giấy đã đi mượt từng bước.
    private func applyZoom() {
        guard let previewLayer else { return }
        let zoom = framing.zoom
        var transform = CATransform3DMakeScale(zoom, zoom, 1)
        if let size = photoSize, previewLayer.bounds.width > 0, previewLayer.bounds.height > 0 {
            // Hình vừa khít căn giữa lớp (resizeAspect); phép dời tâm nằm trong lõi và được kiểm trên CALayer thật.
            let sideways = rotation % 180 != 0
            let shown = sideways ? CGSize(width: size.height, height: size.width) : size
            let scale = min(previewLayer.bounds.width / shown.width, previewLayer.bounds.height / shown.height)
            let video = CGSize(width: shown.width * scale, height: shown.height * scale)
            transform = DeskZoom.previewTransform(zoom: zoom, center: framing.center, video: video, flipped: previewLayer.isGeometryFlipped)
        }
        CATransaction.begin()
        CATransaction.setDisableActions(true)
        previewLayer.transform = transform
        CATransaction.commit()
    }

    func zoomIn() { setZoom(DeskZoom.stepped(framing.zoom, direction: 1)) }
    func zoomOut() { setZoom(DeskZoom.stepped(framing.zoom, direction: -1)) }

    private func updateLive(_ live: Bool) {
        guard live != isLive else { return }
        isLive = live
        onAvailability?(live)
    }

    /// Desk View theo dõi cả iPhone của nó: iPhone mở khóa thì hình dừng, dù thiết bị ảo có báo hay không.
    private func watchSuspension(of watched: [AVCaptureDevice]) {
        suspended = watched.map { device in
            // `.initial`: thiết bị đã tạm dừng từ trước khi chọn cũng phải được tính.
            device.observe(\.isSuspended, options: [.initial, .new]) { [weak self] _, _ in
                DispatchQueue.main.async {
                    MainActor.assumeIsolated { self?.cameraChanged() }
                }
            }
        }
    }

    private var isPaused: Bool { device?.isSuspended == true || phone?.isSuspended == true }

    private func cameraChanged() {
        updateLive(!isPaused && session.isRunning && device?.isConnected == true && photoSize != nil)
    }

    private func observe() {
        let center = NotificationCenter.default
        func on(_ name: Notification.Name, object: Any? = nil, run: @escaping @MainActor (Notification) -> Void) {
            observers.append(center.addObserver(forName: name, object: object, queue: .main) { note in
                MainActor.assumeIsolated { run(note) }
            })
        }
        on(AVCaptureDevice.wasDisconnectedNotification) { [weak self] note in
            guard let self else { return }
            refreshDevices()
            if (note.object as? AVCaptureDevice)?.uniqueID == selectedID { updateLive(false) }
        }
        on(AVCaptureDevice.wasConnectedNotification) { [weak self] _ in self?.deviceArrived() }
        on(AVCaptureSession.runtimeErrorNotification, object: session) { [weak self] _ in self?.sessionFailed() }
        on(AVCaptureSession.wasInterruptedNotification, object: session) { [weak self] _ in self?.updateLive(false) }
        on(AVCaptureSession.interruptionEndedNotification, object: session) { [weak self] _ in self?.cameraChanged() }
    }

    /// Có thiết bị mới (kể cả micro, như AirPods). Chỉ nối lại đúng camera đã chọn; không bao giờ đổi khỏi camera người
    /// dùng tự chọn, và Desk View đang chờ quay lại không bị thay bằng camera chính của iPhone.
    private func deviceArrived() {
        refreshDevices()
        guard !photoInFlight else {
            arrivalWhileShooting = true
            return
        }
        guard let selectedID else {
            if let choice = DeskDevice.preferred(in: devices, remembered: Self.rememberedChoice) { select(choice.id, remember: false) }
            return
        }
        guard devices.contains(where: { $0.id == selectedID }) else { return }
        // Đang dùng tạm camera Mac vì lúc chọn không có iPhone: iPhone về là chuyển lại Desk View (hành vi từ 1.0.34, và là
        // điều dòng nhắc "iPhone về là app tự chuyển sang Desk View" hứa). Thiết bị khác cắm vào thì không rơi vào đây.
        if standingInForPhone, let choice = DeskDevice.preferred(in: devices, remembered: Self.rememberedChoice) {
            select(choice.id, remember: false)
            return
        }
        if !isLive {
            select(selectedID, remember: false)
        } else if !userChose, let current = chosenEntry, current.phoneID != nil,
                  let choice = DeskDevice.preferred(in: devices, remembered: Self.rememberedChoice),
                  choice.id != selectedID, choice.phoneID == current.phoneID {
            // App tự chọn camera chính vì Desk View của cùng iPhone về sau: lên Desk View, đúng mặc định.
            select(choice.id, remember: false)
        }
    }

    /// Phiên chụp báo lỗi: tự mở lại đúng camera một lần; vẫn hỏng thì hiện "Không mở được camera này" với Tìm lại.
    private func sessionFailed() {
        updateLive(false)
        guard let id = selectedID else { return }
        guard !retriedAfterError else {
            failedToOpen = true
            scheduleRediscovery()
            return
        }
        retriedAfterError = true
        let turn = generation
        DispatchQueue.main.asyncAfter(deadline: .now() + 1.5) { [weak self] in
            MainActor.assumeIsolated {
                guard let self, self.started, self.generation == turn, self.selectedID == id, !self.isLive else { return }
                // Thiết bị đã rời đi: chờ nó quay lại như khi mất kết nối.
                guard self.devices.contains(where: { $0.id == id }) else { return }
                if self.photoInFlight {
                    self.failedToOpen = true
                    self.scheduleRediscovery()
                } else {
                    self.select(id, remember: false)
                }
            }
        }
    }

    /// Lấy một ảnh từ photo output, không chụp màn hình preview.
    func capturePhoto() async throws -> Data {
        guard isLive, let device, device.isConnected, !isPaused else { throw DeskCameraError.unavailable }
        let output = output, queue = queue
        let source = selectedDevice?.isDeskView == true ? "desk view" : "camera thuong"
        liveWatcher?.markCaptured()
        ContinuityMenu.note("camera tren ban: chup, net \(Int(liveWatcher?.lastSharpness ?? 0))")
        return try await withCheckedThrowingContinuation { continuation in
            let request = PhotoRequest(continuation, source: source)
            request.onFinish = { [weak self, weak request] in
                DispatchQueue.main.async {
                    MainActor.assumeIsolated {
                        guard let self else { return }
                        self.requests.removeAll { $0 === request }
                        if self.requests.isEmpty, self.arrivalWhileShooting {
                            self.arrivalWhileShooting = false
                            self.deviceArrived()
                        }
                    }
                }
            }
            requests.append(request)
            queue.async { Self.capture(output, device: device, request: request) }
            // Thiết bị mất giữa chừng có thể không bao giờ gọi lại; không được khóa nút chụp mãi.
            DispatchQueue.main.asyncAfter(deadline: .now() + 15) { request.finish(.failure(DeskCameraError.timedOut)) }
        }
    }

    /// Dựng settings từ format đang hoạt động ngay trước khi chụp, trên cùng hàng đợi với phiên chụp.
    private nonisolated static func capture(_ output: AVCapturePhotoOutput, device: AVCaptureDevice, request: PhotoRequest) {
        guard output.connection(with: .video)?.isActive == true else {
            return request.finish(.failure(DeskCameraError.unavailable))
        }
        do {
            var issued = false
            try ObjCExceptions.catching {
                guard let size = matchOutput(output, to: device) else { return }
                let settings = AVCapturePhotoSettings()
                settings.maxPhotoDimensions = CMVideoDimensions(width: Int32(size.width), height: Int32(size.height))
                let wanted: AVCapturePhotoOutput.QualityPrioritization = device.activeFormat.isHighPhotoQualitySupported ? .quality : .balanced
                settings.photoQualityPrioritization = wanted.rawValue <= output.maxPhotoQualityPrioritization.rawValue
                    ? wanted : output.maxPhotoQualityPrioritization
                output.capturePhoto(with: settings, delegate: request)
                issued = true
            }
            if !issued { request.finish(.failure(DeskCameraError.noPhoto)) }
        } catch {
            note(error)
            request.finish(.failure(error))
        }
    }

    /// Chốt độ xoay và tùy chọn cắt ngay lúc đọc. Vision chạy trên hàng đợi thường,
    /// không chạy trên luồng của Swift concurrency vì nó chặn luồng trong lúc nhận.
    var processor: DeskSession.Process {
        let crop = autoCrop, turn = rotation, zoom = framing.zoom
        // Ảnh chụp về theo chiều gốc của cảm biến; tâm vùng xem đang theo chiều hình hiện nên quay ngược lại.
        let center = DeskZoom.rotated(framing.center, clockwise: -turn)
        return { data in
            let page: PagePayload = try await withCheckedThrowingContinuation { continuation in
                DispatchQueue.global(qos: .userInitiated).async {
                    continuation.resume(with: Result {
                        // Đo chiều chữ sau khi đã xoay theo preview: Desk View thường phải xoay preview 180°, và
                        // chiều preview không được tắt việc tự xoay. Không đọc được chữ thì giữ chiều đang thấy.
                        try ScanImport.payload(fromImage: data, crop: crop, rotation: turn, zoom: zoom, center: center).autoOriented()
                    })
                }
            }
            let zoomText = String(format: "%.2f tam (%.2f, %.2f)", Double(zoom), Double(center.x), Double(center.y))
            ContinuityMenu.note("camera tren ban: cat \(crop ? "bat" : "tat"), zoom \(zoomText), preview xoay \(turn), ket qua \(Self.describe(page.crop)), trang \(page.width)x\(page.height), chieu chu \(Self.describe(page.orientation))")
            return page
        }
    }

    private nonisolated static func describe(_ measure: OrientationMeasure?) -> String {
        guard let measure else { return "khong do" }
        let score = String(format: "diem %.0f, phan %.2f, chu GCN %d, mat %d, ma %d", measure.strength, measure.share,
                           measure.gcnPhrases, measure.faces, measure.codeLines)
        return measure.isConfident ? "xoay \(measure.rotation) (\(score))" : "chua ro (\(score))"
    }

    private nonisolated static func describe(_ result: CropResult?) -> String {
        switch result {
        case .cropped: return "da cat"
        case .keptWhole(let reason): return "giu toan anh (\(reason.rawValue))"
        case nil: return "khong co"
        }
    }
}
