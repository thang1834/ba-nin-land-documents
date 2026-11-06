import Combine
import Foundation
import ObjCGuard

/// Nơi đợt chụp đang ghi vào. Hồ sơ mới chưa có `caseID` cho tới khi trang đầu lưu xong.
public struct DeskPlan: Equatable, Sendable {
    public let batchID: UUID
    public private(set) var caseID: UUID?
    public private(set) var kind: DocumentKind
    /// Loại giấy mở đầu của mỗi hồ sơ mới, gồm cả GT trước.
    public private(set) var firstKind: DocumentKind

    public init(batchID: UUID, first kind: DocumentKind = .gcn) {
        self.batchID = batchID
        self.kind = kind
        firstKind = kind
    }

    /// Chụp tiếp cho hồ sơ đã có, ví dụ hồ sơ đang chờ GCN.
    public init(batchID: UUID, caseID: UUID, kind: DocumentKind) {
        self.batchID = batchID
        self.caseID = caseID
        self.kind = kind
        firstKind = .gcn
    }

    public var target: ScanTarget {
        guard let caseID else {
            return kind == .gcn ? .newCase(batchID: batchID) : .newCaseFromGT(batchID: batchID)
        }
        return kind == .gcn ? .gcn(batchID: batchID, caseID: caseID) : .gt(batchID: batchID, caseID: caseID)
    }

    mutating func didSave(caseID: UUID) { self.caseID = caseID }

    mutating func show(_ kind: DocumentKind) {
        self.kind = kind
        // Đổi trước trang đầu là chọn lại giấy mở đầu, hồ sơ sau cũng theo đó.
        if caseID == nil { firstKind = kind }
    }

    mutating func nextCase() {
        caseID = nil
        kind = firstKind
    }
}

/// Ảnh đã chụp nhưng chưa lưu được, luôn đi kèm đích đã chốt lúc bấm chụp.
public struct DeskPendingShot: Identifiable, Sendable {
    public let id = UUID()
    public let page: PagePayload
    public let target: ScanTarget
}

public enum DeskPhase: Equatable, Sendable {
    case ready
    case capturing
    case saving
    /// Khóa chụp cho tới khi Thử lại hoặc Bỏ: chụp tiếp sẽ đảo thứ tự trang, hoặc tạo thêm hồ sơ khi trang đầu lỗi.
    case unsaved
    /// Không có ảnh từ camera đã chọn. Không tự đổi sang camera khác.
    case cameraLost
    case finished
}

/// Một đợt chụp trên bàn. Mỗi ảnh được lưu riêng ngay sau khi chụp, nên đóng cửa sổ hay mất iPhone
/// không ảnh hưởng các trang đã báo lưu.
@MainActor
public final class DeskSession: ObservableObject {
    public typealias Capture = @MainActor () async throws -> Data
    public typealias Process = @Sendable (Data) async throws -> PagePayload
    public typealias Save = @MainActor (PagePayload, ScanTarget) async throws -> ScanCommit
    public typealias Prepare = @MainActor () -> Process
    public typealias Abandon = @MainActor (DeskPendingShot) -> Void

    @Published public private(set) var plan: DeskPlan
    @Published public private(set) var phase: DeskPhase = .ready
    @Published public private(set) var pending: DeskPendingShot?
    /// Số trang đã lưu thật trong đợt này.
    @Published public private(set) var savedCount = 0
    /// Kết quả cắt của trang vừa lưu, để biết có cần mời cắt lại không.
    @Published public private(set) var lastCrop: CropResult?
    @Published public private(set) var notice: String?

    private let capture: Capture
    private let prepare: Prepare
    private let save: Save
    private let abandon: Abandon
    private var inFlight: Task<Void, Never>?
    private var cameraAway = false
    private var closing = false

    public convenience init(plan: DeskPlan, capture: @escaping Capture, process: @escaping Process,
                            save: @escaping Save, abandon: @escaping Abandon) {
        self.init(plan: plan, capture: capture, prepare: { process }, save: save, abandon: abandon)
    }

    /// `prepare` chạy ngay lúc bấm chụp, để ảnh dùng đúng lựa chọn tại thời điểm đó.
    public init(plan: DeskPlan, capture: @escaping Capture, prepare: @escaping Prepare,
                save: @escaping Save, abandon: @escaping Abandon) {
        self.plan = plan
        self.capture = capture
        self.prepare = prepare
        self.save = save
        self.abandon = abandon
    }

    /// Ảnh đang được lấy hoặc lưu.
    public var isShotInFlight: Bool { phase == .capturing || phase == .saving }

    public var canShoot: Bool { phase == .ready && !closing }

    /// Đổi đích chỉ khi không có ảnh đang đi, để ảnh luôn vào đúng đích lúc bấm chụp.
    private var canChangePlan: Bool { (phase == .ready || phase == .cameraLost) && !closing }

    /// Trả false nếu lần bấm bị bỏ qua vì đang lấy hoặc lưu ảnh.
    @discardableResult
    public func shoot() -> Bool {
        guard canShoot else { return false }
        phase = .capturing
        notice = nil
        let target = plan.target
        let process = prepare()
        inFlight = Task { await run(target, process) }
        return true
    }

    private func run(_ target: ScanTarget, _ process: @escaping Process) async {
        let data: Data
        do {
            data = try await capture()
        } catch {
            notice = "Không chụp được, trang này chưa được lưu. \(error.localizedDescription)"
            settle()
            return
        }
        phase = .saving
        let page: PagePayload
        do {
            page = try await process(data)
        } catch {
            notice = "Không đọc được ảnh vừa chụp, trang này chưa được lưu."
            settle()
            return
        }
        await store(page, to: target)
    }

    private func store(_ page: PagePayload, to target: ScanTarget) async {
        do {
            let result = try await save(page, target)
            pending = nil
            plan.didSave(caseID: result.caseID)
            savedCount += 1
            let count = result.batch.cases.first { $0.id == result.caseID }?.pages(target.kind).count ?? 0
            lastCrop = page.crop
            notice = ["Đã lưu trang \(count) của \(target.kind.rawValue).", Self.cropNote(page, kind: target.kind),
                      page.enhancement == nil ? nil : "Đã bật Làm rõ."]
                .compactMap { $0 }.joined(separator: " ")
        } catch {
            pending = DeskPendingShot(page: page, target: target)
            notice = "Chưa lưu được trang vừa chụp. \(error.localizedDescription)"
        }
        settle()
    }

    private static func cropNote(_ page: PagePayload, kind: DocumentKind) -> String? {
        switch page.crop {
        case nil:
            return nil
        case .keptWhole(let reason):
            return reason.message
        case .cropped:
            let megapixels = Double(page.width * page.height) / 1_000_000
            guard megapixels < BatchValidator.lowMegapixels[kind] ?? 0 else { return "Đã cắt theo giấy." }
            let text = String(format: "%.1f", megapixels).replacingOccurrences(of: ".", with: ",")
            return "Đã cắt theo giấy, còn \(text) MP. Nên đưa iPhone gần giấy hơn."
        }
    }

    private func settle() {
        phase = pending != nil ? .unsaved : cameraAway ? .cameraLost : .ready
    }

    public func retry() {
        guard let pending, phase == .unsaved, !closing else { return }
        phase = .saving
        inFlight = Task { await store(pending.page, to: pending.target) }
    }

    /// Chỉ khi người dùng chủ động bỏ ảnh.
    public func discardPending() {
        guard phase == .unsaved, !closing else { return }
        pending = nil
        notice = "Đã bỏ ảnh chưa lưu."
        settle()
    }

    /// Sang loại giấy khác của cùng hồ sơ.
    @discardableResult
    public func show(_ kind: DocumentKind) -> Bool {
        guard canChangePlan else { return false }
        plan.show(kind)
        lastCrop = nil
        return true
    }

    /// Kết thúc hồ sơ này. Trang sau mở hồ sơ mới.
    @discardableResult
    public func nextCase() -> Bool {
        guard canChangePlan else { return false }
        plan.nextCase()
        notice = nil
        lastCrop = nil
        return true
    }

    public func cameraDidDisappear() {
        cameraAway = true
        if phase == .ready { settle() }
    }

    public func cameraDidReturn() {
        cameraAway = false
        if phase == .cameraLost { settle() }
    }

    /// Đợi ảnh đang đi lưu xong. Ảnh không lưu được được chuyển ra ngoài qua `abandon`, không bị bỏ.
    public func finish() async {
        closing = true
        await inFlight?.value
        if let pending {
            abandon(pending)
            self.pending = nil
        }
        phase = .finished
    }
}

/// Phím chụp. Tách khỏi AppKit để kiểm được mọi nhánh.
public enum ShutterKey {
    public static let spaceKeyCode: UInt16 = 49

    public enum Decision: Equatable, Sendable {
        /// Chụp, và không chuyển phím đi tiếp.
        case shoot
        /// Nuốt phím: không chụp, cũng không để nút đang focus nhận Space.
        case swallow
        /// Để hệ thống xử lý như thường.
        case pass
    }

    public static func decide(keyCode: UInt16, isRepeat: Bool, hasModifiers: Bool,
                              cameraWindowActive: Bool, isEnteringText: Bool) -> Decision {
        guard keyCode == spaceKeyCode, cameraWindowActive, !isEnteringText, !hasModifiers else { return .pass }
        return isRepeat ? .swallow : .shoot
    }
}

public struct DeskDevice: Identifiable, Equatable, Sendable {
    public let id: String
    public let name: String
    /// iPhone dùng camera chính, không tính Desk View.
    public let isIPhone: Bool

    public init(id: String, name: String, isIPhone: Bool) {
        self.id = id
        self.name = name
        self.isIPhone = isIPhone
    }

    /// Không có iPhone thì trả nil: camera khác chỉ dùng khi người dùng tự chọn trong đúng cửa sổ này.
    public static func preferred(in devices: [DeskDevice], remembered: String?) -> DeskDevice? {
        let phones = devices.filter(\.isIPhone)
        return phones.first { $0.id == remembered } ?? phones.first
    }
}

/// Lỗi framework ném ra dưới dạng NSException.
public struct ObjCFailure: LocalizedError, Equatable {
    public let name: String
    public let reason: String

    public var errorDescription: String? { "Camera từ chối yêu cầu chụp." }
}

public enum ObjCExceptions {
    public static func catching(_ body: () -> Void) throws {
        if let exception = SDCatchException(body) {
            throw ObjCFailure(name: exception.name.rawValue, reason: exception.reason ?? "")
        }
    }
}

public struct DeskPhotoSize: Equatable, Sendable {
    public let width: Int
    public let height: Int

    public init(width: Int, height: Int) {
        self.width = width
        self.height = height
    }

    public var pixels: Int { width * height }

    /// Kích thước được phép yêu cầu là của format đang hoạt động ngay lúc này.
    /// Phiên chụp có thể tự đổi format, nên không được dùng lại số đã chọn trước đó.
    public static func largest(of sizes: [DeskPhotoSize]) -> DeskPhotoSize? {
        sizes.max { $0.pixels < $1.pixels }
    }
}

public struct DeskFormat: Equatable, Sendable {
    public let index: Int
    public let photoWidth: Int
    public let photoHeight: Int
    public let maxFrameRate: Double

    public init(index: Int, photoWidth: Int, photoHeight: Int, maxFrameRate: Double) {
        self.index = index
        self.photoWidth = photoWidth
        self.photoHeight = photoHeight
        self.maxFrameRate = maxFrameRate
    }

    public var pixels: Int { photoWidth * photoHeight }

    /// Lấy kích thước ảnh lớn nhất trên mọi format, không đoán theo tên thiết bị.
    /// Cùng kích thước thì lấy tốc độ khung thấp hơn cho máy đỡ nóng khi đặt cố định lâu.
    public static func best(_ formats: [DeskFormat]) -> DeskFormat? {
        formats.min { a, b in
            a.pixels != b.pixels ? a.pixels > b.pixels : a.maxFrameRate < b.maxFrameRate
        }
    }
}
