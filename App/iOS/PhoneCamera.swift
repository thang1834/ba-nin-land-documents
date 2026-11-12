import AVFoundation
import UIKit

/// Camera sau của iPhone cho đợt chụp. Chụp ảnh đủ độ phân giải để bộ cắt của lõi còn nhiều điểm ảnh sau khi cắt (bộ
/// `cds_bn` của CamScanner có GCN trung vị 9,8 MP; Scan Documents chỉ cho chừng 4 MP).
///
/// Thiết bị ảo (ba camera, hai camera) được ưu tiên: hệ thống tự sang camera góc rộng khi giấy ở quá gần để lấy nét.
final class PhoneCamera: NSObject, @unchecked Sendable {
    enum CameraError: LocalizedError {
        case denied, unavailable, noPhoto

        var errorDescription: String? {
            switch self {
            case .denied: "SmartDoc chưa được dùng camera. Mở Cài đặt › SmartDoc › Camera để bật."
            case .unavailable: "Máy này không có camera sau dùng được."
            case .noPhoto: "Camera không trả ảnh."
            }
        }
    }

    /// Ảnh lớn hơn chừng này chỉ làm chậm bước cắt mà không thêm nét cho tờ giấy (cảm biến 48 MP gộp điểm ảnh).
    static let largestPixels = 25_000_000

    let session = AVCaptureSession()
    private let output = AVCapturePhotoOutput()
    private let queue = DispatchQueue(label: "smartdoc.camera")
    private var device: AVCaptureDevice?
    private var configured = false
    private var coordinator: AVCaptureDevice.RotationCoordinator?
    private var waiting: [Int64: CheckedContinuation<Data, Error>] = [:]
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
        if isFake { return }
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
                    if !session.isRunning { session.startRunning() }
                    continuation.resume()
                } catch {
                    continuation.resume(throwing: error)
                }
            }
        }
    }

    func stop() {
        queue.async { [self] in if session.isRunning { session.stopRunning() } }
    }

    /// Gắn khung xem để biết chiều chụp: ảnh ghi chiều trong EXIF, lõi dựng lại đúng chiều khi đọc.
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
        try camera.lockForConfiguration()
        if camera.isFocusModeSupported(.continuousAutoFocus) { camera.focusMode = .continuousAutoFocus }
        if camera.isExposureModeSupported(.continuousAutoExposure) { camera.exposureMode = .continuousAutoExposure }
        // Giấy thường gần máy: ưu tiên lấy nét gần.
        if camera.isAutoFocusRangeRestrictionSupported { camera.autoFocusRangeRestriction = .near }
        camera.unlockForConfiguration()
        device = camera
        configured = true
        makeCoordinator()
    }

    static func largest(_ sizes: [CMVideoDimensions]) -> CMVideoDimensions? {
        let fitting = sizes.filter { Int($0.width) * Int($0.height) <= largestPixels }
        return (fitting.isEmpty ? sizes : fitting).max { Int($0.width) * Int($0.height) < Int($1.width) * Int($1.height) }
    }

    /// Bấm vào khung xem để lấy nét và đo sáng ở điểm đó; tọa độ 0…1 của thiết bị.
    func focus(at point: CGPoint) {
        queue.async { [self] in
            guard let device, (try? device.lockForConfiguration()) != nil else { return }
            if device.isFocusPointOfInterestSupported {
                device.focusPointOfInterest = point
                device.focusMode = .autoFocus
            }
            if device.isExposurePointOfInterestSupported {
                device.exposurePointOfInterest = point
                device.exposureMode = .autoExpose
            }
            device.unlockForConfiguration()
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

    /// Một ảnh đủ độ phân giải, dạng HEIC hay JPEG kèm EXIF chiều chụp.
    @MainActor
    func capturePhoto() async throws -> Data {
        if let fakeShots {
            guard !fakeShots.isEmpty else { throw CameraError.noPhoto }
            let file = fakeShots[fakeIndex % fakeShots.count]
            fakeIndex += 1
            return try Data(contentsOf: file)
        }
        return try await withCheckedThrowingContinuation { continuation in
            queue.async { [self] in
                guard configured, session.isRunning else {
                    continuation.resume(throwing: CameraError.unavailable)
                    return
                }
                let settings = AVCapturePhotoSettings()
                settings.maxPhotoDimensions = output.maxPhotoDimensions
                settings.photoQualityPrioritization = .quality
                if let connection = output.connection(with: .video),
                   let angle = lock.withLock({ coordinator?.videoRotationAngleForHorizonLevelCapture }),
                   connection.isVideoRotationAngleSupported(angle) {
                    connection.videoRotationAngle = angle
                }
                lock.withLock { waiting[settings.uniqueID] = continuation }
                output.capturePhoto(with: settings, delegate: self)
            }
        }
    }
}

extension PhoneCamera: AVCapturePhotoCaptureDelegate {
    func photoOutput(_ output: AVCapturePhotoOutput, didFinishProcessingPhoto photo: AVCapturePhoto, error: Error?) {
        let continuation = lock.withLock { waiting.removeValue(forKey: photo.resolvedSettings.uniqueID) }
        if let error {
            continuation?.resume(throwing: error)
        } else if let data = photo.fileDataRepresentation() {
            continuation?.resume(returning: data)
        } else {
            continuation?.resume(throwing: CameraError.noPhoto)
        }
    }
}
