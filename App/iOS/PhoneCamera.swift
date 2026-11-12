import AVFoundation
import SmartDocCore
import UIKit

/// Camera sau của iPhone cho đợt chụp. Chụp ảnh lớn nhất máy cho (48 MP trên máy có cảm biến 48 MP) để bộ cắt của lõi còn
/// nhiều điểm ảnh sau khi cắt: thẻ chỉ chiếm phần nhỏ khung hình, ảnh 12 MP chỉ còn chừng 2 MP cho thẻ (đo trên ảnh thẻ
/// chụp bằng iPhone 15 Pro Max ngày 12/11/2026). Lõi dựng ảnh về `ScanImport.phoneDecodeEdge` trước khi cắt.
///
/// Thiết bị ảo (ba camera, hai camera) được ưu tiên: hệ thống tự sang camera góc rộng khi giấy ở quá gần để lấy nét.
final class PhoneCamera: NSObject, @unchecked Sendable {
    enum CameraError: LocalizedError {
        case denied, unavailable, noPhoto, timedOut

        var errorDescription: String? {
            switch self {
            case .denied: "SmartDoc chưa được dùng camera. Mở Cài đặt › SmartDoc › Camera để bật."
            case .unavailable: "Camera đang không dùng được."
            case .noPhoto: "Camera không trả ảnh."
            case .timedOut: "Camera không trả ảnh kịp."
            }
        }
    }

    /// Ảnh lớn hơn chừng này không có trên iPhone hiện nay; chặn trên để khỏi chọn nhầm định dạng lạ.
    static let largestPixels = 50_000_000
    /// Chờ lấy nét xong trước khi chụp nhiều nhất chừng này: lâu hơn thì người dùng thấy nút chụp chậm.
    static let focusWait: TimeInterval = 0.6

    let session = AVCaptureSession()
    private let output = AVCapturePhotoOutput()
    private let queue = DispatchQueue(label: "smartdoc.camera")
    /// Luồng video cỡ khung xem cho khung giấy trực tiếp; ảnh chụp vẫn đi riêng qua `output`.
    private let videoOutput = AVCaptureVideoDataOutput()
    private let watcher = LiveFrameWatcher()
    /// Khung giấy đang thấy trên hình, cho màn camera vẽ.
    var live: LiveFrameModel { watcher.model }
    private var device: AVCaptureDevice?
    private var configured = false
    private var coordinator: AVCaptureDevice.RotationCoordinator?
    private var requests: [PhotoRequest] = []
    private let lock = NSLock()

    /// Ảnh giả cho Simulator và kiểm thử: thư mục ảnh lấy lần lượt thay camera (biến môi trường `SMARTDOC_FAKE_CAMERA`).
    private let fakeShots: [URL]? = {
        guard let path = ProcessInfo.processInfo.environment["SMARTDOC_FAKE_CAMERA"] else { return nil }
        let folder = URL(fileURLWithPath: path, isDirectory: true)
        let files = (try? FileManager.default.contentsOfDirectory(at: folder, includingPropertiesForKeys: nil)) ?? []
        return files.filter { ["jpg", "jpeg", "heic", "png"].contains($0.pathExtension.lowercased()) }
            .sorted { $0.lastPathComponent < $1.lastPathComponent }
    }()
    private var fakeIndex = 0

    var isFake: Bool { fakeShots != nil }

    /// Xin quyền rồi mở camera. Gọi lại khi đã mở thì không làm gì.
    func start() async throws {
        if isFake {
            await showNextFake()
            return
        }
        switch AVCaptureDevice.authorizationStatus(for: .video) {
        case .authorized: break
        case .notDetermined:
            guard await AVCaptureDevice.requestAccess(for: .video) else { throw CameraError.denied }
        default: throw CameraError.denied
        }
        try await withCheckedThrowingContinuation { (continuation: CheckedContinuation<Void, Error>) in
            queue.async { [self] in
                do {
                    try configureIfNeeded()
                    resetFocus()
                    if !session.isRunning { session.startRunning() }
                    watcher.enabled = true
                    continuation.resume()
                } catch {
                    continuation.resume(throwing: error)
                }
            }
        }
    }

    func stop() {
        // Màn camera đóng: thôi phân tích ngay, khung hình còn trên đường tới bị bỏ; dừng phiên là dừng luôn luồng video.
        watcher.enabled = false
        if isFake { watcher.showStill(nil) }
        queue.async { [self] in if session.isRunning { session.stopRunning() } }
        // Ảnh đang chờ không bao giờ về khi phiên đã dừng: trả lỗi để đợt chụp đóng được.
        lock.withLock { requests }.forEach { $0.finish(.failure(CameraError.unavailable)) }
    }

    /// Khung xem có thể gắn trước khi camera mở xong; bộ điều phối chiều được dựng khi đã có cả hai.
    func attach(preview: AVCaptureVideoPreviewLayer) {
        queue.async { [self] in
            previewLayer = preview
            makeCoordinator()
        }
    }

    private weak var previewLayer: AVCaptureVideoPreviewLayer?
    private var angleObservation: NSKeyValueObservation?

    /// Chạy trên `queue`.
    private func makeCoordinator() {
        guard let device, let preview = previewLayer else { return }
        let made = AVCaptureDevice.RotationCoordinator(device: device, previewLayer: preview)
        lock.withLock { coordinator = made }
        // Khung xem xoay theo máy; ảnh chụp lấy góc của bộ điều phối ngay lúc bấm.
        angleObservation = made.observe(\.videoRotationAngleForHorizonLevelPreview, options: [.initial, .new]) { [weak preview] made, _ in
            let angle = made.videoRotationAngleForHorizonLevelPreview
            DispatchQueue.main.async {
                guard let connection = preview?.connection, connection.isVideoRotationAngleSupported(angle) else { return }
                connection.videoRotationAngle = angle
            }
        }
    }

    private func configureIfNeeded() throws {
        guard !configured else { return }
        let discovery = AVCaptureDevice.DiscoverySession(
            deviceTypes: [.builtInTripleCamera, .builtInDualWideCamera, .builtInDualCamera, .builtInWideAngleCamera],
            mediaType: .video, position: .back)
        guard let camera = discovery.devices.first else { throw CameraError.unavailable }
        session.beginConfiguration()
        defer { session.commitConfiguration() }
        session.sessionPreset = .photo
        let input = try AVCaptureDeviceInput(device: camera)
        guard session.canAddInput(input), session.canAddOutput(output) else { throw CameraError.unavailable }
        session.addInput(input)
        session.addOutput(output)
        output.maxPhotoQualityPrioritization = .quality
        if let largest = Self.largest(camera.activeFormat.supportedMaxPhotoDimensions) {
            output.maxPhotoDimensions = largest
        }
        watcher.photoPixels = LiveFrameWatcher.decodedPixels(width: Int(output.maxPhotoDimensions.width),
                                                             height: Int(output.maxPhotoDimensions.height))
        addVideoOutput()
        device = camera
        configured = true
        makeCoordinator()
    }

    /// Khung video cỡ khung xem, bỏ khung trễ, giữ chiều cảm biến (góc 0) để khung giấy đo được là tọa độ "capture device
    /// point" của khung xem. Không thêm được thì camera vẫn chụp như thường, chỉ không có khung giấy. Chạy trên `queue`,
    /// trong lúc cấu hình phiên.
    private func addVideoOutput() {
        guard session.canAddOutput(videoOutput) else { return }
        session.addOutput(videoOutput)
        videoOutput.alwaysDiscardsLateVideoFrames = true
        let native = kCVPixelFormatType_420YpCbCr8BiPlanarFullRange
        if videoOutput.availableVideoPixelFormatTypes.contains(native) {
            videoOutput.videoSettings = [kCVPixelBufferPixelFormatTypeKey as String: native]
        }
        videoOutput.automaticallyConfiguresOutputBufferDimensions = false
        videoOutput.deliversPreviewSizedOutputBuffers = true
        if let connection = videoOutput.connection(with: .video), connection.isVideoRotationAngleSupported(0) {
            connection.videoRotationAngle = 0
        }
        videoOutput.setSampleBufferDelegate(watcher, queue: watcher.frameQueue)
    }

    static func largest(_ sizes: [CMVideoDimensions]) -> CMVideoDimensions? {
        let fitting = sizes.filter { Int($0.width) * Int($0.height) <= largestPixels }
        return (fitting.isEmpty ? sizes : fitting).max { Int($0.width) * Int($0.height) < Int($1.width) * Int($1.height) }
    }

    /// Lấy nét, đo sáng liên tục ở giữa khung. Mỗi lần mở camera đều về đây: điểm chạm của đợt trước không áp sang đợt sau.
    /// Chạy trên `queue`.
    private func resetFocus() {
        guard let device, (try? device.lockForConfiguration()) != nil else { return }
        defer { device.unlockForConfiguration() }
        if device.isFocusPointOfInterestSupported { device.focusPointOfInterest = CGPoint(x: 0.5, y: 0.5) }
        if device.isFocusModeSupported(.continuousAutoFocus) { device.focusMode = .continuousAutoFocus }
        if device.isExposurePointOfInterestSupported { device.exposurePointOfInterest = CGPoint(x: 0.5, y: 0.5) }
        if device.isExposureModeSupported(.continuousAutoExposure) { device.exposureMode = .continuousAutoExposure }
        // Giấy thường gần máy: ưu tiên lấy nét gần.
        if device.isAutoFocusRangeRestrictionSupported { device.autoFocusRangeRestriction = .near }
        device.isSubjectAreaChangeMonitoringEnabled = false
    }

    /// Bấm vào khung xem: lấy nét và đo sáng theo điểm đó nhưng vẫn liên tục, để dời máy sang tờ khác vẫn nét
    /// (lấy nét một lần sẽ khóa nét cho mọi ảnh sau). Tọa độ 0…1 của thiết bị.
    func focus(at point: CGPoint) {
        queue.async { [self] in
            guard let device, (try? device.lockForConfiguration()) != nil else { return }
            defer { device.unlockForConfiguration() }
            if device.isFocusPointOfInterestSupported {
                device.focusPointOfInterest = point
                if device.isFocusModeSupported(.continuousAutoFocus) { device.focusMode = .continuousAutoFocus }
            }
            if device.isExposurePointOfInterestSupported {
                device.exposurePointOfInterest = point
                if device.isExposureModeSupported(.continuousAutoExposure) { device.exposureMode = .continuousAutoExposure }
            }
        }
    }

    var hasTorch: Bool { device?.hasTorch == true }

    /// Đèn bật liên tục thay vì đèn nháy: đèn nháy làm lóa mặt giấy bóng của GCN.
    func setTorch(_ on: Bool) {
        queue.async { [self] in
            guard let device, device.hasTorch, (try? device.lockForConfiguration()) != nil else { return }
            device.torchMode = on ? .on : .off
            device.unlockForConfiguration()
        }
    }

    /// Một ảnh đủ độ phân giải, dạng HEIC hay JPEG kèm EXIF chiều chụp. Camera bị ngắt giữa chừng (cuộc gọi, app khác
    /// giành camera) có thể không bao giờ gọi lại, nên có hạn chờ: nút chụp không bị khóa mãi.
    @MainActor
    func capturePhoto() async throws -> Data {
        if let fakeShots {
            guard !fakeShots.isEmpty else { throw CameraError.noPhoto }
            let file = fakeShots[fakeIndex % fakeShots.count]
            fakeIndex += 1
            showNextFake()
            return try Data(contentsOf: file)
        }
        return try await withCheckedThrowingContinuation { continuation in
            let request = PhotoRequest(continuation)
            request.onFinish = { [weak self, weak request] in
                guard let self else { return }
                self.lock.withLock { self.requests.removeAll { $0 === request } }
            }
            lock.withLock { requests.append(request) }
            queue.async { [self] in capture(request) }
            DispatchQueue.main.asyncAfter(deadline: .now() + 15) { request.finish(.failure(CameraError.timedOut)) }
        }
    }

    /// Camera giả: khung giấy vẽ trên ảnh sẽ được "chụp" kế tiếp.
    @MainActor
    private func showNextFake() {
        guard let fakeShots, !fakeShots.isEmpty else { return }
        watcher.showStill(fakeShots[fakeIndex % fakeShots.count])
    }

    /// Chạy trên `queue`.
    private func capture(_ request: PhotoRequest) {
        guard configured, session.isRunning, let device, output.connection(with: .video)?.isActive == true else {
            return request.finish(.failure(CameraError.unavailable))
        }
        // Ống kính còn đang chạy nét (vừa đưa máy lại gần giấy) thì chờ một chút: ảnh chụp lúc đó mờ cả trang.
        let deadline = Date().addingTimeInterval(Self.focusWait)
        while device.isAdjustingFocus, Date() < deadline { Thread.sleep(forTimeInterval: 0.03) }
        do {
            var issued = false
            try ObjCExceptions.catching {
                let settings = AVCapturePhotoSettings()
                settings.maxPhotoDimensions = output.maxPhotoDimensions
                settings.photoQualityPrioritization = output.maxPhotoQualityPrioritization
                if let connection = output.connection(with: .video),
                   let angle = lock.withLock({ coordinator?.videoRotationAngleForHorizonLevelCapture }),
                   connection.isVideoRotationAngleSupported(angle) {
                    connection.videoRotationAngle = angle
                }
                output.capturePhoto(with: settings, delegate: request)
                issued = true
            }
            if !issued { request.finish(.failure(CameraError.noPhoto)) }
        } catch {
            request.finish(.failure(error))
        }
    }
}

/// Một lần chụp: trả kết quả đúng một lần, dù camera gọi lại bao nhiêu lần, quá hạn hay phiên bị dừng. Gọi từ hàng đợi
/// camera, luồng chính (quá hạn) và luồng của AVFoundation; mọi trạng thái nằm sau khóa.
private final class PhotoRequest: NSObject, AVCapturePhotoCaptureDelegate, @unchecked Sendable {
    private var continuation: CheckedContinuation<Data, Error>?
    private let lock = NSLock()
    var onFinish: (() -> Void)?

    init(_ continuation: CheckedContinuation<Data, Error>) {
        self.continuation = continuation
    }

    func finish(_ result: Result<Data, Error>) {
        let pending: CheckedContinuation<Data, Error>? = lock.withLock {
            defer { continuation = nil }
            return continuation
        }
        guard let pending else { return }
        pending.resume(with: result)
        onFinish?()
    }

    func photoOutput(_ output: AVCapturePhotoOutput, didFinishProcessingPhoto photo: AVCapturePhoto, error: Error?) {
        if let error { return finish(.failure(error)) }
        guard let data = photo.fileDataRepresentation() else { return finish(.failure(PhoneCamera.CameraError.noPhoto)) }
        finish(.success(data))
    }

    /// Lần gọi cuối của mỗi lần chụp: ảnh chưa về thì không bao giờ về nữa.
    func photoOutput(_ output: AVCapturePhotoOutput, didFinishCaptureFor settings: AVCaptureResolvedPhotoSettings, error: Error?) {
        finish(.failure(error ?? PhoneCamera.CameraError.noPhoto))
    }
}
