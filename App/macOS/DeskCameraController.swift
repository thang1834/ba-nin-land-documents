import AVFoundation
import AppKit
import SmartDocCore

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

    init(_ continuation: CheckedContinuation<Data, Error>) {
        self.continuation = continuation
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
        ContinuityMenu.note("camera tren ban: anh that \(size.width)x\(size.height)")
        guard let data = photo.fileDataRepresentation() else { return finish(.failure(DeskCameraError.noPhoto)) }
        finish(.success(data))
    }

    func photoOutput(_ output: AVCapturePhotoOutput, didFinishCaptureFor settings: AVCaptureResolvedPhotoSettings, error: Error?) {
        finish(.failure(error ?? DeskCameraError.noPhoto))
    }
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
    @Published var rotation: Int {
        didSet {
            UserDefaults.standard.set(rotation, forKey: "deskRotation")
            applyRotation()
        }
    }
    /// Bật lại mỗi lần mở camera: tắt từ lần trước dễ bị quên, và ảnh gốc đã được giữ nên bật không còn rủi ro.
    @Published var autoCrop = true

    let session = AVCaptureSession()
    weak var previewLayer: AVCaptureVideoPreviewLayer? {
        didSet { applyRotation() }
    }
    /// Báo cho đợt chụp khi camera đã chọn mất hoặc có lại.
    var onAvailability: ((Bool) -> Void)?

    private let output = AVCapturePhotoOutput()
    private let queue = DispatchQueue(label: "SmartDoc.DeskCamera")
    private var device: AVCaptureDevice?
    private var observers: [NSObjectProtocol] = []
    private var suspended: NSKeyValueObservation?
    private var requests: [PhotoRequest] = []
    private var started = false
    /// Tăng mỗi lần mở và đóng. Việc chờ từ lượt trước không được tác động lên lượt sau.
    private var generation = 0
    private let askForAccess: @MainActor () async -> Bool

    init(askForAccess: (@MainActor () async -> Bool)? = nil) {
        self.askForAccess = askForAccess ?? Self.systemAccess
        rotation = UserDefaults.standard.integer(forKey: "deskRotation")
    }

    func start() async {
        guard !started else { return }
        started = true
        autoCrop = true
        generation += 1
        let current = generation
        let granted = await askForAccess()
        // Cửa sổ có thể đã đóng trong lúc macOS hỏi quyền: không mở lại camera đã đóng.
        guard current == generation else { return }
        access = granted ? .granted : .denied
        guard granted else { return }
        observe()
        refreshDevices()
        let remembered = UserDefaults.standard.string(forKey: "deskCamera")
        if let choice = DeskDevice.preferred(in: devices, remembered: remembered) { select(choice.id) }
    }

    func stop() {
        started = false
        generation += 1
        observers.forEach(NotificationCenter.default.removeObserver)
        observers = []
        suspended = nil
        device = nil
        selectedID = nil
        isLive = false
        failedToOpen = false
        photoSize = nil
        onAvailability = nil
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

    private func refreshDevices() {
        devices = discover().map { DeskDevice(id: $0.uniqueID, name: $0.localizedName, isIPhone: $0.isContinuityCamera) }
    }

    /// Chỉ gọi khi người dùng chọn, hoặc khi đúng iPhone quay lại.
    func select(_ id: String) {
        guard started, let chosen = discover().first(where: { $0.uniqueID == id }) else { return }
        selectedID = id
        if chosen.isContinuityCamera { UserDefaults.standard.set(id, forKey: "deskCamera") }
        device = chosen
        watchSuspension(of: chosen)
        updateLive(false)
        failedToOpen = false
        photoSize = nil
        let session = session, output = output, queue = queue, current = generation
        queue.async { [weak self] in
            let result = Self.open(session, output: output, device: chosen)
            let running = session.isRunning
            DispatchQueue.main.async {
                MainActor.assumeIsolated { self?.didConfigure(id: id, generation: current, photo: result, running: running) }
            }
        }
    }

    private func didConfigure(id: String, generation: Int, photo: CGSize?, running: Bool) {
        guard generation == self.generation, selectedID == id else { return }
        photoSize = photo
        failedToOpen = photo == nil
        applyRotation()
        updateLive(running && photo != nil)
    }

    /// Mở thiết bị với format cho ảnh lớn nhất. Trả về kích thước ảnh đang dùng được, nil nếu không mở được.
    private nonisolated static func open(_ session: AVCaptureSession, output: AVCapturePhotoOutput,
                                         device: AVCaptureDevice) -> CGSize? {
        session.beginConfiguration()
        let attached = attach(session, output: output, device: device)
        // Giữ khóa qua `startRunning`: thả sớm thì phiên chụp đặt lại format theo preset của nó.
        let locked = attached && (try? device.lockForConfiguration()) != nil
        defer { if locked { device.unlockForConfiguration() } }
        if locked, let best = bestFormat(of: device) {
            do { try ObjCExceptions.catching { device.activeFormat = device.formats[best.index] } } catch { note(error) }
            ContinuityMenu.note("camera tren ban: \(device.formats.count) format, chon \(best.photoWidth)x\(best.photoHeight)")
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
                                           device: AVCaptureDevice) -> Bool {
        session.inputs.forEach(session.removeInput)
        guard let input = try? AVCaptureDeviceInput(device: device), session.canAddInput(input) else { return false }
        session.addInput(input)
        if !session.outputs.contains(output) {
            guard session.canAddOutput(output) else { return false }
            session.addOutput(output)
        }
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
    }

    func turn() { rotation = (rotation + 90) % 360 }

    private func updateLive(_ live: Bool) {
        guard live != isLive else { return }
        isLive = live
        onAvailability?(live)
    }

    private func watchSuspension(of device: AVCaptureDevice) {
        suspended = device.observe(\.isSuspended, options: [.new]) { [weak self] device, _ in
            let paused = device.isSuspended
            DispatchQueue.main.async {
                MainActor.assumeIsolated { self?.cameraChanged(paused: paused) }
            }
        }
    }

    private func cameraChanged(paused: Bool) {
        updateLive(!paused && session.isRunning && device?.isConnected == true && photoSize != nil)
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
        on(AVCaptureDevice.wasConnectedNotification) { [weak self] _ in
            guard let self else { return }
            refreshDevices()
            if let selectedID {
                // Cùng thiết bị quay lại thì nối lại. Thiết bị khác không được thay thế âm thầm.
                if !isLive, devices.contains(where: { $0.id == selectedID }) { select(selectedID) }
            } else if let phone = DeskDevice.preferred(in: devices, remembered: nil) {
                select(phone.id)
            }
        }
        on(AVCaptureSession.runtimeErrorNotification, object: session) { [weak self] _ in self?.updateLive(false) }
        on(AVCaptureSession.wasInterruptedNotification, object: session) { [weak self] _ in self?.updateLive(false) }
        on(AVCaptureSession.interruptionEndedNotification, object: session) { [weak self] _ in self?.cameraChanged(paused: false) }
    }

    /// Lấy một ảnh từ photo output, không chụp màn hình preview.
    func capturePhoto() async throws -> Data {
        guard isLive, let device, device.isConnected, !device.isSuspended else { throw DeskCameraError.unavailable }
        let output = output, queue = queue
        return try await withCheckedThrowingContinuation { continuation in
            let request = PhotoRequest(continuation)
            request.onFinish = { [weak self, weak request] in
                DispatchQueue.main.async {
                    MainActor.assumeIsolated { self?.requests.removeAll { $0 === request } }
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
        let crop = autoCrop, turn = rotation
        return { data in
            let page: PagePayload = try await withCheckedThrowingContinuation { continuation in
                DispatchQueue.global(qos: .userInitiated).async {
                    continuation.resume(with: Result { try ScanImport.payload(fromImage: data, crop: crop, rotation: turn) })
                }
            }
            ContinuityMenu.note("camera tren ban: cat \(crop ? "bat" : "tat"), ket qua \(Self.describe(page.crop)), trang \(page.width)x\(page.height)")
            return page
        }
    }

    private nonisolated static func describe(_ result: CropResult?) -> String {
        switch result {
        case .cropped: return "da cat"
        case .keptWhole(let reason): return "giu toan anh (\(reason.rawValue))"
        case nil: return "khong co"
        }
    }
}
