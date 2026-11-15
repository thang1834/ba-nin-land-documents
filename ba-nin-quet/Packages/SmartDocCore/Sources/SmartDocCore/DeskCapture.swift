import Combine
import CoreGraphics
import QuartzCore
import Foundation
import ObjCGuard

/// Trang sẽ được thay bằng ảnh chụp kế tiếp, như Retake của CamScanner. `expected` là trang lúc chọn: đã đổi thì kho từ chối.
public struct DeskRetake: Equatable, Sendable {
    public let pageID: UUID
    public let expected: PageRecord

    public init(page: PageRecord) {
        pageID = page.id
        expected = page
    }
}

/// Nơi đợt chụp đang ghi vào. Hồ sơ mới chưa có `caseID` cho tới khi trang đầu lưu xong.
public struct DeskPlan: Equatable, Sendable {
    public let batchID: UUID
    public private(set) var caseID: UUID?
    public private(set) var kind: DocumentKind
    /// Loại giấy mở đầu của mỗi hồ sơ mới, gồm cả GT trước.
    public private(set) var firstKind: DocumentKind
    /// Ảnh chụp kế tiếp thay trang này thay vì nối vào cuối. Xong một ảnh, hay đổi loại giấy/hồ sơ, là thôi.
    public private(set) var retake: DeskRetake?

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

    /// Mở đợt chụp đã nhắm vào một trang: ảnh đầu thay trang ấy, xong rồi chụp tiếp như thường.
    public init(batchID: UUID, caseID: UUID, kind: DocumentKind, retake page: PageRecord) {
        self.init(batchID: batchID, caseID: caseID, kind: kind)
        retake = DeskRetake(page: page)
    }

    public var target: ScanTarget { target(for: kind) }

    /// Đích nếu trang vừa chụp là loại `kind` (app tự xếp loại giấy); chụp lại một trang thì giữ nguyên trang ấy.
    public func target(for kind: DocumentKind) -> ScanTarget {
        guard let caseID else {
            return kind == .gcn ? .newCase(batchID: batchID) : .newCaseFromGT(batchID: batchID)
        }
        if let retake {
            return .recapture(batchID: batchID, caseID: caseID, kind: self.kind, pageID: retake.pageID, expectedPage: retake.expected)
        }
        return kind == .gcn ? .gcn(batchID: batchID, caseID: caseID) : .gt(batchID: batchID, caseID: caseID)
    }

    mutating func didSave(caseID: UUID) {
        self.caseID = caseID
        retake = nil
    }

    /// Chỉ có nghĩa khi hồ sơ đã có trang. Trả false nếu chưa có hồ sơ.
    @discardableResult
    mutating func beginRetake(_ page: PageRecord) -> Bool {
        guard caseID != nil else { return false }
        retake = DeskRetake(page: page)
        return true
    }

    mutating func cancelRetake() { retake = nil }

    mutating func show(_ kind: DocumentKind) {
        self.kind = kind
        retake = nil
        // Đổi trước trang đầu là chọn lại giấy mở đầu, hồ sơ sau cũng theo đó.
        if caseID == nil { firstKind = kind }
    }

    mutating func nextCase() {
        caseID = nil
        kind = firstKind
        retake = nil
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
    /// Trang vừa lưu. Không chắc là trang cuối: mặt trước chụp sau mặt sau được đưa lên trước ngay lúc lưu.
    @Published public private(set) var lastSavedPageID: UUID?
    @Published public private(set) var notice: String?
    /// Số ảnh không lấy hay không đọc được trong đợt này (trang đó không lưu). Ảnh kế bấm chụp xóa lời báo; app có hàng ảnh
    /// chờ (iPhone) dựa vào số này để vẫn biết vừa có ảnh hỏng.
    @Published public private(set) var failedShots = 0
    /// Camera đang dùng là Desk View: giấy là thứ dời được, nên lời khuyên khi trang ít điểm ảnh nói về giấy.
    /// App cập nhật lúc bấm chụp; chỉ đổi lời trong thông báo.
    public var usesDeskView = false
    /// Tự xếp loại giấy theo trang vừa chụp (thẻ căn cước vào GT, tờ giấy vào GCN) thay vì bắt chọn tab trước; tab đi
    /// theo trang vừa lưu. Chụp lại một trang thì không xếp lại.
    @Published public var autoSort = true
    /// Trang vừa lưu đã được tự xếp sang loại khác tab đang chọn, để bảng hồ sơ nói ra.
    @Published public private(set) var lastAutoSort: DocumentKindGuess.Guess?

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
            failedShots += 1
            settle()
            return
        }
        phase = .saving
        let page: PagePayload
        do {
            page = try await process(data)
        } catch {
            notice = "Không đọc được ảnh vừa chụp, trang này chưa được lưu."
            failedShots += 1
            settle()
            return
        }
        // Tự xếp loại giấy: thẻ căn cước đi vào GT dù tab đang là GCN, và ngược lại; tab theo trang vừa chụp.
        var destination = target
        lastAutoSort = nil
        if autoSort, plan.retake == nil, let guess = DocumentKindGuess.guess(page), guess.kind != target.kind {
            destination = plan.target(for: guess.kind)
            lastAutoSort = guess
        }
        // Thẻ vào GT thì làm rõ bằng công thức cho thẻ, không san phẳng nền.
        await store(page.suited(to: destination.kind), to: destination)
    }

    private func store(_ page: PagePayload, to target: ScanTarget) async {
        do {
            let result = try await save(page, target)
            pending = nil
            plan.didSave(caseID: result.caseID)
            savedCount += 1
            let record = result.batch.cases.first { $0.id == result.caseID }
            let count = record?.pages(target.kind).count ?? 0
            lastCrop = page.crop
            lastSavedPageID = result.pageIDs.last
            let saved: String
            if case .recapture(_, _, _, let pageID, _) = target,
               let index = record?.pages(target.kind).firstIndex(where: { $0.id == pageID }) {
                saved = "Đã chụp lại trang \(index + 1) của \(target.kind.rawValue)."
            } else {
                saved = "Đã lưu trang \(count) của \(target.kind.rawValue)."
            }
            if let guess = lastAutoSort, plan.kind != guess.kind { plan.show(guess.kind) }
            // Chỉ nói điều cần biết: tự xếp sang loại khác, giữ toàn ảnh vì sao, còn ít điểm ảnh, không đọc được chữ.
            // Việc bình thường (đã cắt, đã xoay, đã làm rõ) không nói, để dòng trạng thái gọn.
            let sorted = lastAutoSort.map { "Tự xếp vào \(target.kind.rawValue) (\($0.reason))." }
            // Lỡ chụp mặt sau trước: thứ tự trang khác thứ tự vừa chụp, nên phải nói.
            let frontFirst = result.frontsMovedUp > 0 ? CardSide.frontMovedNote : nil
            let husbandFirst = result.husbandMovedUp ? CardHolderSex.husbandFirstNote : nil
            notice = [saved, sorted, frontFirst, husbandFirst, Self.cropNote(page, kind: target.kind, deskView: usesDeskView), Self.orientationNote(page)]
                .compactMap { $0 }.joined(separator: " ")
        } catch {
            pending = DeskPendingShot(page: page, target: target)
            notice = "Chưa lưu được trang vừa chụp. \(error.localizedDescription)"
        }
        settle()
    }

    private static func cropNote(_ page: PagePayload, kind: DocumentKind, deskView: Bool) -> String? {
        switch page.crop {
        case nil:
            return nil
        case .keptWhole(let reason):
            return reason.message
        case .cropped:
            let megapixels = Double(page.width * page.height) / 1_000_000
            guard megapixels < BatchValidator.lowMegapixels[kind] ?? 0 else { return nil }
            let text = String(format: "%.1f", megapixels).replacingOccurrences(of: ".", with: ",")
            return "Còn \(text) MP, nên \(closerAdvice(deskView: deskView, sentence: false))."
        }
    }

    /// Lời khuyên khi trang còn ít điểm ảnh. Desk View nhìn mặt bàn trước máy: iPhone đứng yên trên giá, giấy đặt
    /// gần chân máy thì to hơn trong khung; camera cầm tay thì đưa iPhone lại gần.
    public static func closerAdvice(deskView: Bool, sentence: Bool) -> String {
        let advice = deskView ? "đặt giấy gần iPhone hơn" : "đưa iPhone gần giấy hơn"
        return sentence ? "Nên \(advice)." : advice
    }

    /// Không đọc được chữ thì nói để người dùng biết phải xoay tay nếu cần; xoay được là việc bình thường, không nói.
    private static func orientationNote(_ page: PagePayload) -> String? {
        guard let measure = page.orientation, !measure.isConfident else { return nil }
        return "Chưa đọc được chữ để tự xoay."
    }

    /// Gọi mỗi khi đợt chụp về trạng thái chờ (trang vừa lưu, ảnh hỏng, ảnh chưa lưu, bỏ ảnh chưa lưu, camera quay lại),
    /// sau khi `phase` đã đổi. App giữ hàng ảnh đã chụp (iPhone: camera mở lại ngay, không chờ trang trước lưu xong) đưa
    /// ảnh kế vào đợt chụp ở đây; gọi `shoot()` ngay trong lượt này được.
    public var onSettled: (@MainActor () -> Void)?

    private func settle() {
        phase = pending != nil ? .unsaved : cameraAway ? .cameraLost : .ready
        onSettled?()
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
        plan.cancelRetake()
        notice = "Đã bỏ ảnh chưa lưu."
        settle()
    }

    /// Ảnh chụp kế tiếp thay `page` tại chỗ, như Retake của CamScanner. Trả false khi đang chụp/lưu hay chưa có hồ sơ.
    @discardableResult
    public func retake(_ page: PageRecord, number: Int) -> Bool {
        guard canChangePlan, plan.beginRetake(page) else { return false }
        notice = "Chụp lại trang \(number) · ảnh mới thay vào đúng chỗ."
        return true
    }

    public func cancelRetake() {
        guard plan.retake != nil else { return }
        plan.cancelRetake()
        notice = nil
    }

    /// Sang loại giấy khác của cùng hồ sơ.
    @discardableResult
    public func show(_ kind: DocumentKind) -> Bool {
        guard canChangePlan else { return false }
        plan.show(kind)
        lastCrop = nil
        lastSavedPageID = nil
        return true
    }

    /// Kết thúc hồ sơ này. Trang sau mở hồ sơ mới.
    @discardableResult
    public func nextCase() -> Bool {
        guard canChangePlan else { return false }
        plan.nextCase()
        notice = nil
        lastCrop = nil
        lastSavedPageID = nil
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

    /// Đã bắt đầu đóng (`finish`): không nhận ảnh mới nữa.
    public var isClosing: Bool { closing }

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
    public static let tabKeyCode: UInt16 = 48
    public static let leftArrowKeyCode: UInt16 = 123
    public static let rightArrowKeyCode: UInt16 = 124

    public enum Decision: Equatable, Sendable {
        /// Chụp, và không chuyển phím đi tiếp.
        case shoot
        /// Đổi đích chụp GCN ⇄ GT (phím Tab), không chuyển phím đi tiếp.
        case toggleKind
        /// Đang xem lớn: mũi tên trái/phải sang trang khác.
        case previousPage
        case nextPage
        /// Nuốt phím: không chụp, cũng không để nút đang focus nhận Space.
        case swallow
        /// Để hệ thống xử lý như thường.
        case pass
    }

    public static func decide(keyCode: UInt16, isRepeat: Bool, hasModifiers: Bool,
                              cameraWindowActive: Bool, isEnteringText: Bool, previewOpen: Bool = false) -> Decision {
        guard cameraWindowActive, !isEnteringText, !hasModifiers else { return .pass }
        switch keyCode {
        case spaceKeyCode: return isRepeat ? .swallow : .shoot
        case tabKeyCode: return isRepeat ? .swallow : .toggleKind
        case leftArrowKeyCode where previewOpen: return .previousPage
        case rightArrowKeyCode where previewOpen: return .nextPage
        default: return .pass
        }
    }
}

public struct DeskDevice: Identifiable, Equatable, Sendable {
    public enum Kind: Equatable, Sendable {
        /// Camera chính của iPhone qua Continuity Camera.
        case iPhone
        /// Desk View của iPhone: hệ thống nắn phối cảnh thành hình nhìn thẳng từ trên xuống,
        /// nên giấy đặt lệch trên bàn vẫn là hình chữ nhật trong ảnh.
        case deskView(phoneID: String)
        /// Camera của Mac, webcam: chỉ dùng khi người dùng tự chọn.
        case other
    }

    public let id: String
    public let name: String
    public let kind: Kind

    public init(id: String, name: String, kind: Kind) {
        self.id = id
        self.name = name
        self.kind = kind
    }

    public init(id: String, name: String, isIPhone: Bool) {
        self.init(id: id, name: name, kind: isIPhone ? .iPhone : .other)
    }

    /// iPhone dùng camera chính, không tính Desk View.
    public var isIPhone: Bool { kind == .iPhone }

    public var isDeskView: Bool {
        if case .deskView = kind { return true }
        return false
    }

    /// iPhone đứng sau thiết bị này: chính nó, hoặc iPhone cho Desk View.
    public var phoneID: String? {
        switch kind {
        case .iPhone: return id
        case .deskView(let phoneID): return phoneID
        case .other: return nil
        }
    }

    /// Mặc định là Desk View của iPhone. `remembered` là lựa chọn gần nhất người dùng tự chọn trong danh sách,
    /// ví dụ camera chính của iPhone khi cần ảnh gần hơn; mất thiết bị đó thì lại về mặc định.
    /// Không có iPhone thì trả nil: camera khác chỉ dùng khi người dùng tự chọn trong đúng cửa sổ này.
    public static func preferred(in devices: [DeskDevice], remembered: String?) -> DeskDevice? {
        if let chosen = devices.first(where: { $0.id == remembered }), chosen.phoneID != nil { return chosen }
        guard let phone = devices.first(where: \.isIPhone) else { return nil }
        return devices.first { $0.kind == .deskView(phoneID: phone.id) } ?? phone
    }

    /// Thứ tự trong danh sách chọn: Desk View, rồi iPhone, rồi camera khác; cùng loại giữ thứ tự hệ thống.
    public static func ordered(_ devices: [DeskDevice]) -> [DeskDevice] {
        func rank(_ device: DeskDevice) -> Int {
            switch device.kind {
            case .deskView: return 0
            case .iPhone: return 1
            case .other: return 2
            }
        }
        return devices.enumerated().sorted { a, b in
            let (ra, rb) = (rank(a.element), rank(b.element))
            return ra != rb ? ra < rb : a.offset < b.offset
        }.map(\.element)
    }
}

/// Zoom số cho Camera trên bàn. macOS không cho đặt zoom trên thiết bị (`videoZoomFactor` không có trên macOS),
/// Desk View cũng chỉ có một cỡ 1920×1440, nên zoom là cắt vùng giữa khung: không thêm điểm ảnh, nhưng bóng giá đỡ
/// và vật ngoài rìa không lọt vào ảnh, và preview cho thấy đúng vùng sẽ lưu.
public enum DeskZoom {
    public static let range: ClosedRange<CGFloat> = 1...3
    public static let step: CGFloat = 0.25

    public static func clamped(_ zoom: CGFloat) -> CGFloat {
        guard zoom.isFinite else { return range.lowerBound }
        return min(max(zoom, range.lowerBound), range.upperBound)
    }

    /// Nấc kế tiếp theo chiều `direction` (dương phóng to, âm thu nhỏ), luôn rơi vào bội số của `step`.
    public static func stepped(_ zoom: CGFloat, direction: Int) -> CGFloat {
        let current = clamped(zoom) / step
        let next = direction > 0 ? (current + 1e-6).rounded(.down) + 1 : (current - 1e-6).rounded(.up) - 1
        return clamped(next * step)
    }

    /// Vùng giữ lại: tâm khung, kích thước nguyên; zoom ≤ 1 là cả khung.
    public static func region(width: Int, height: Int, zoom: CGFloat) -> CGRect {
        region(width: width, height: height, zoom: zoom, center: CGPoint(x: 0.5, y: 0.5))
    }

    /// Vùng giữ lại quanh `center` (0…1, gốc trên trái), kéo vào trong khung khi sát mép; zoom ≤ 1 là cả khung.
    /// Tự canh giấy dời tâm này theo tờ giấy, như Center Stage dời theo khuôn mặt.
    public static func region(width: Int, height: Int, zoom: CGFloat, center: CGPoint) -> CGRect {
        let z = clamped(zoom)
        guard z > 1 else { return CGRect(x: 0, y: 0, width: width, height: height) }
        let w = max(1, Int((CGFloat(width) / z).rounded()))
        let h = max(1, Int((CGFloat(height) / z).rounded()))
        let cx = center.x.isFinite ? center.x : 0.5, cy = center.y.isFinite ? center.y : 0.5
        let x = min(max(Int((cx * CGFloat(width) - CGFloat(w) / 2).rounded()), 0), width - w)
        let y = min(max(Int((cy * CGFloat(height) - CGFloat(h) / 2).rounded()), 0), height - h)
        return CGRect(x: x, y: y, width: w, height: h)
    }

    /// Tâm vùng xem kéo vào trong khung cho mức zoom này: vùng rộng 1/zoom không được lòi ra ngoài hình.
    public static func clampedCenter(_ center: CGPoint, zoom: CGFloat) -> CGPoint {
        let half = 0.5 / clamped(zoom)
        return CGPoint(x: min(max(center.x, half), 1 - half), y: min(max(center.y, half), 1 - half))
    }

    /// Transform cho lớp preview đã căn giữa trong lớp cha: phóng `zoom` quanh tâm rồi dời để tâm vùng xem `center`
    /// (0…1, gốc trên trái của hình; hình chiếm `video` điểm trong lớp, căn giữa) về giữa lớp. Lớp CALayer trên macOS
    /// gốc dưới trái trừ khi `flipped`. Được kiểm bằng `CALayer.convert` trên lớp thật trong test, không suy từ tài liệu.
    public static func previewTransform(zoom: CGFloat, center: CGPoint, video: CGSize, flipped: Bool) -> CATransform3D {
        let z = clamped(zoom)
        let c = clampedCenter(center, zoom: z)
        let dx = (c.x - 0.5) * video.width, dy = (c.y - 0.5) * video.height
        // Điểm cần về giữa đang lệch (dx, dy) trên hình chưa phóng; sau khi phóng quanh tâm nó lệch z lần, dời ngược lại.
        let tx = -dx * z
        let ty = (flipped ? -1 : 1) * dy * z
        return CATransform3DConcat(CATransform3DMakeScale(z, z, 1), CATransform3DMakeTranslation(tx, ty, 0))
    }

    /// Điểm chuẩn hóa (gốc trên trái) sau khi xoay ảnh `degrees` theo chiều kim đồng hồ (bội của 90).
    public static func rotated(_ point: CGPoint, clockwise degrees: Int) -> CGPoint {
        switch ((degrees % 360) + 360) % 360 {
        case 90: return CGPoint(x: 1 - point.y, y: point.x)
        case 180: return CGPoint(x: 1 - point.x, y: 1 - point.y)
        case 270: return CGPoint(x: point.y, y: 1 - point.x)
        default: return point
        }
    }
}

/// Tự canh giấy theo cách Center Stage của Apple cư xử, nhưng với tờ giấy thay vì khuôn mặt: không đuổi theo chuyển động nhỏ
/// (giấy còn trong vùng thoải mái của khung hiện tại thì giữ nguyên), chỉ dời khi giấy đã đứng yên ở chỗ mới hai lần nhận
/// liên tiếp (tay đang đặt giấy thì chưa đuổi), và về khung rộng sau một lúc không thấy giấy. Khác Center Stage ở tốc độ:
/// đây là máy quét, mỗi tờ giấy phải chờ khung tới nơi rồi mới tự chụp được, nên một lần dời là một nhịp ngắn có đầu có
/// cuối (0,18–0,4 giây, vào êm ra êm) thay vì lết theo tốc độ giới hạn mất vài giây. Vùng xem đi theo đường thẳng giữa hai
/// vùng hợp lệ nên luôn nằm trong khung, hình không bao giờ lộ dải đen.
public struct DeskFraming: Equatable, Sendable {
    /// Giấy chiếm chừng này cạnh vùng xem khi dời khung.
    public static let fill: CGFloat = 0.7
    /// Zoom tự canh không vượt mức này dù giấy nhỏ: phóng quá thì ảnh nhòe và bộ nhận chập chờn; người dùng vẫn zoom tay tới 3×.
    public static let maxZoom: CGFloat = 2.5
    /// Vùng thoải mái: giấy còn cách mép vùng xem ít nhất chừng này phần và chiếm trong khoảng `comfortFill` cạnh thì giữ khung.
    public static let comfortInset: CGFloat = 0.1
    public static let comfortFill: ClosedRange<CGFloat> = 0.45...0.9
    /// Số lần nhận liên tiếp giấy đứng ở cùng một đích mới rồi mới dời khung.
    public static let stableFrames = 2
    /// Thời gian một lần dời (giây): tỷ lệ với quãng đường, quãng ngắn không dưới `minMove`, cả khung không quá `maxMove`.
    public static let minMove: TimeInterval = 0.18
    public static let maxMove: TimeInterval = 0.4
    /// Giây cho mỗi phần khung phải đi (dời tâm cộng đổi cỡ vùng xem).
    public static let movePerTravel: TimeInterval = 0.5
    /// Hai đích gần nhau chừng này là một.
    public static let settleZoom: CGFloat = 0.06
    public static let settleShift: CGFloat = 0.015
    /// Không thấy giấy lâu chừng này giây thì về khung đầy, để tờ kế tiếp đặt chỗ khác vẫn được thấy.
    public static let patience: TimeInterval = 1.0
    /// Nhịp danh nghĩa của bộ nhận (giây), dùng cho `follow(_:)` không có đồng hồ.
    public static let step: TimeInterval = 0.125

    /// Một lần dời đang chạy: từ đâu, bắt đầu lúc nào, kéo dài bao lâu. Đích là `goalZoom`, `goalCenter`.
    private struct Move: Equatable, Sendable {
        var fromSize: CGFloat
        var fromCenter: CGPoint
        var start: TimeInterval
        var duration: TimeInterval
    }

    public private(set) var zoom: CGFloat
    public private(set) var center: CGPoint
    private var goalZoom: CGFloat
    private var goalCenter: CGPoint
    private var move: Move?
    private var candidateZoom: CGFloat = 1
    private var candidateCenter = CGPoint(x: 0.5, y: 0.5)
    private var candidateCount = 0
    private var lastTime: TimeInterval = 0
    private var lostSince: TimeInterval?

    /// Vùng xem đang trên đường tới đích: nơi gọi cần gọi `advance(at:)` theo nhịp vẽ cho tới khi hết.
    public var isMoving: Bool { move != nil }

    public init(zoom: CGFloat = 1, center: CGPoint = CGPoint(x: 0.5, y: 0.5)) {
        self.zoom = DeskZoom.clamped(zoom)
        self.center = DeskZoom.clampedCenter(center, zoom: self.zoom)
        goalZoom = self.zoom
        goalCenter = self.center
    }

    /// Khung đích cho hộp bao `box` (0…1, gốc trên trái): zoom để giấy chiếm `fill`, tâm là tâm giấy kéo vào trong khung.
    public static func target(for box: CGRect) -> (zoom: CGFloat, center: CGPoint) {
        guard box.width > 0, box.height > 0 else { return (1, CGPoint(x: 0.5, y: 0.5)) }
        let zoom = min(DeskZoom.clamped(min(fill / box.width, fill / box.height)), maxZoom)
        return (zoom, DeskZoom.clampedCenter(CGPoint(x: box.midX, y: box.midY), zoom: zoom))
    }

    /// Giấy còn nằm thoải mái trong vùng xem hiện tại: không sát mép và không quá nhỏ hay quá lớn.
    public func isComfortable(_ box: CGRect) -> Bool {
        let half = 0.5 / zoom
        let origin = CGPoint(x: center.x - half, y: center.y - half)
        let size = 1 / zoom
        let left = (box.minX - origin.x) / size, right = (box.maxX - origin.x) / size
        let top = (box.minY - origin.y) / size, bottom = (box.maxY - origin.y) / size
        guard left >= Self.comfortInset, top >= Self.comfortInset, right <= 1 - Self.comfortInset, bottom <= 1 - Self.comfortInset
        else { return false }
        let share = max(box.width, box.height) / size
        return Self.comfortFill.contains(share) || (zoom >= Self.maxZoom && share < Self.comfortFill.lowerBound)
            || (zoom <= 1 && share > Self.comfortFill.upperBound)
    }

    /// Một bước theo giấy, không có đồng hồ: coi như cách bước trước `step` giây.
    @discardableResult
    public mutating func follow(_ box: CGRect?) -> Bool { follow(box, at: lastTime + Self.step) }

    /// Một lần nhận tại thời điểm `time` (giây, tăng dần): xét hộp giấy rồi đi tiếp quãng đang dời. `box` nil là không thấy
    /// giấy. Trả true khi zoom hay tâm đổi trong lần gọi này; vừa nhận đích mới thì chưa đổi, xem `isMoving`.
    @discardableResult
    public mutating func follow(_ box: CGRect?, at time: TimeInterval) -> Bool {
        lastTime = time
        if let box {
            lostSince = nil
            if isComfortable(box) {
                candidateCount = 0
            } else {
                let wanted = Self.target(for: box)
                if abs(wanted.zoom - candidateZoom) < Self.settleZoom,
                   hypot(wanted.center.x - candidateCenter.x, wanted.center.y - candidateCenter.y) < Self.settleShift {
                    candidateCount += 1
                } else {
                    candidateZoom = wanted.zoom
                    candidateCenter = wanted.center
                    candidateCount = 1
                }
                if candidateCount >= Self.stableFrames { aim(zoom: wanted.zoom, center: wanted.center, at: time) }
            }
        } else {
            candidateCount = 0
            let since = lostSince ?? time
            lostSince = since
            if time - since >= Self.patience { aim(zoom: 1, center: CGPoint(x: 0.5, y: 0.5), at: time) }
        }
        return advance(at: time)
    }

    /// Nhận đích mới và bắt đầu một lần dời từ chỗ đang đứng. Đích chỉ nhúc nhích trong mức nhiễu của bộ nhận thì giữ đích
    /// cũ: mỗi lần khởi động lại là một lần lấy đà lại từ đầu, khung sẽ khựng.
    private mutating func aim(zoom wantedZoom: CGFloat, center wantedCenter: CGPoint, at time: TimeInterval) {
        let wanted = (zoom: DeskZoom.clamped(wantedZoom), center: DeskZoom.clampedCenter(wantedCenter, zoom: DeskZoom.clamped(wantedZoom)))
        guard abs(wanted.zoom - goalZoom) >= Self.settleZoom
            || hypot(wanted.center.x - goalCenter.x, wanted.center.y - goalCenter.y) >= Self.settleShift else { return }
        goalZoom = wanted.zoom
        goalCenter = wanted.center
        let travel = hypot(goalCenter.x - center.x, goalCenter.y - center.y) + abs(1 / goalZoom - 1 / zoom)
        guard travel > 1e-6 else {
            move = nil
            return
        }
        move = Move(fromSize: 1 / zoom, fromCenter: center, start: time,
                    duration: min(max(Self.movePerTravel * TimeInterval(travel), Self.minMove), Self.maxMove))
    }

    /// Đi tiếp quãng đang dời tới thời điểm `time`, không xét giấy: gọi theo nhịp vẽ để hình trượt mượt giữa hai lần nhận.
    /// Cỡ vùng xem (1/zoom) và tâm đi thẳng từ chỗ xuất phát tới đích theo đường cong vào êm ra êm; hai đầu đều là vùng
    /// hợp lệ nên mọi điểm giữa cũng nằm trong khung. Trả true khi zoom hay tâm đổi.
    @discardableResult
    public mutating func advance(at time: TimeInterval) -> Bool {
        guard let move else { return false }
        let u = CGFloat(min(max((time - move.start) / move.duration, 0), 1))
        let before = (zoom, center)
        if u >= 1 {
            zoom = goalZoom
            center = goalCenter
            self.move = nil
        } else {
            let p = u * u * (3 - 2 * u)
            let goalSize = 1 / goalZoom
            zoom = DeskZoom.clamped(1 / (move.fromSize + (goalSize - move.fromSize) * p))
            center = DeskZoom.clampedCenter(CGPoint(x: move.fromCenter.x + (goalCenter.x - move.fromCenter.x) * p,
                                                    y: move.fromCenter.y + (goalCenter.y - move.fromCenter.y) * p), zoom: zoom)
        }
        return zoom != before.0 || center != before.1
    }

    /// Người dùng tự zoom: nhận mức mới làm điểm xuất phát và làm đích.
    public mutating func reset(zoom: CGFloat, center: CGPoint) {
        self.zoom = DeskZoom.clamped(zoom)
        self.center = DeskZoom.clampedCenter(center, zoom: self.zoom)
        goalZoom = self.zoom
        goalCenter = self.center
        move = nil
        candidateCount = 0
        lostSince = nil
    }
}

/// Khung giấy nhận trực tiếp trên hình camera, như CamScanner. `quad` chuẩn hóa trong vùng zoom, gốc dưới trái (Vision).
/// Khung từ bộ nhận tài liệu nhanh để vẽ mượt; màu và lý do từ đúng bộ cắt thật của app chạy chậm hơn ở nền.
public struct LiveOutline: Equatable, Sendable {
    public enum Verdict: Equatable, Sendable {
        /// Bộ cắt thật chưa trả lời cho vị trí này.
        case checking
        case willCrop
        case keepsWhole(CropKeepReason)
    }

    public var quad: CropQuad
    public var verdict: Verdict
    /// Phương sai Laplacian trên vùng giấy (thu về ~480 px). Mờ thì không tự chụp và báo giữ yên.
    public var sharpness: Double
    /// Ước lượng số MP của trang sau khi cắt: diện tích tứ giác nhân điểm ảnh vùng zoom.
    public var megapixels: Double
    /// Tiến độ 0…1 của vòng đếm tự chụp.
    public var hold: Double
    /// Vùng zoom (pixel khung, gốc trên trái) mà `quad` được đo trong đó; `.zero` là chưa biết (nơi vẽ tự tính từ zoom hiện tại).
    /// Tự canh giấy dời vùng giữa hai khung hình, nên khung vẽ phải đi với đúng vùng đã đo.
    public var region: CGRect
    /// Cỡ khung hình của luồng đã đo (pixel) và góc xoay của luồng ấy lúc đo, để khung vẽ và tự canh dùng đúng chiều của
    /// khung đã đo chứ không phải chiều hiện tại: đổi góc giữa chừng không làm khung lật hay tự canh trôi.
    public var frame: CGSize
    public var rotation: Int

    public init(quad: CropQuad, verdict: Verdict, sharpness: Double = .infinity, megapixels: Double = 0, hold: Double = 0,
                region: CGRect = .zero, frame: CGSize = .zero, rotation: Int = 0) {
        self.quad = quad
        self.verdict = verdict
        self.sharpness = sharpness
        self.megapixels = megapixels
        self.hold = hold
        self.region = region
        self.frame = frame
        self.rotation = rotation
    }

    /// Hộp bao của giấy trong khung đầy (0…1, gốc trên trái, theo chiều của luồng đã đo), để tự canh giấy; nil khi chưa biết vùng.
    public func box(frame given: CGSize? = nil) -> CGRect? {
        let frame = given ?? self.frame
        guard region.width > 0, region.height > 0, frame.width > 0, frame.height > 0 else { return nil }
        let points = Self.devicePoints(quad, region: region, frame: frame)
        guard let minX = points.map(\.x).min(), let maxX = points.map(\.x).max(),
              let minY = points.map(\.y).min(), let maxY = points.map(\.y).max() else { return nil }
        return CGRect(x: minX, y: minY, width: maxX - minX, height: maxY - minY)
    }

    /// Ngưỡng nét đặt thấp để chỉ chặn ảnh mờ rõ rệt; số đo thật được ghi vào nhật ký mỗi lần chụp để chỉnh dần.
    public static let minSharpness: Double = 30

    public var isSharp: Bool { sharpness >= Self.minSharpness }

    /// Số MP của trang sau khi cắt, ước lượng từ tứ giác chuẩn hóa trong vùng zoom `region` (điểm ảnh).
    public static func megapixels(of quad: CropQuad, region: CGRect) -> Double {
        Double(quad.area * region.width * region.height) / 1_000_000
    }

    /// Khoảng dời lớn nhất của bốn góc, tính theo phần của khung.
    public static func movement(from a: CropQuad, to b: CropQuad) -> CGFloat {
        zip(a.corners, b.corners).map { hypot($0.x - $1.x, $0.y - $1.y) }.max() ?? 0
    }

    /// Có cần chạy lại bộ cắt thật: chưa có kết quả, giấy dời quá `threshold`, hay kết quả đã cũ quá `maxAge` giây
    /// (ánh sáng, bóng tay đổi mà giấy không dời).
    /// Lời của bộ cắt thật dùng được chừng này giây; lâu hơn thì phân tích lại dù giấy không dời (ánh sáng, bóng tay đổi).
    public static let verdictMaxAge: TimeInterval = 3

    public static func needsVerdict(previous: CropQuad?, current: CropQuad, age: TimeInterval?,
                                    threshold: CGFloat = 0.015, maxAge: TimeInterval = verdictMaxAge) -> Bool {
        guard let previous, let age else { return true }
        return age > maxAge || movement(from: previous, to: current) > threshold
    }

    /// Bốn góc (chuẩn hóa trong vùng zoom `region` tính bằng điểm ảnh, gốc dưới trái) về tọa độ chuẩn hóa của cả khung
    /// `frame`, gốc trên trái, như khung hình luồng video đưa tới.
    public static func devicePoints(_ quad: CropQuad, region: CGRect, frame: CGSize) -> [CGPoint] {
        guard frame.width > 0, frame.height > 0 else { return [] }
        return quad.corners.map { p in
            CGPoint(x: (region.minX + p.x * region.width) / frame.width,
                    y: (region.minY + (1 - p.y) * region.height) / frame.height)
        }
    }

    /// Tứ giác của bộ nhận tài liệu nhanh được dò lại theo mép màu trên chính ảnh vùng zoom, như bước cuối của bộ cắt;
    /// không đủ bằng chứng (mép lẫn nền, tứ giác lệch quá dải tìm) thì giữ nguyên.
    public static func refined(_ quad: CropQuad, in image: CGImage) -> CropQuad {
        EdgeRefiner.refine(quad, in: image) ?? quad
    }

    /// Điểm chuẩn hóa gốc trên trái trong khung hình `frame` (đã xoay `delivered` độ thuận chiều kim đồng hồ) về điểm trên
    /// lớp preview đang hiện khung xoay `shown` độ vừa khít `bounds` (resizeAspect, căn giữa). Lớp CALayer trên macOS có
    /// gốc dưới trái trừ khi `flipped`. Tự tính thay vì nhờ `layerPointConverted(fromCaptureDevicePoint:)` để chiều y và
    /// góc xoay của khung vẽ không phụ thuộc cách API hiểu lớp của AppKit.
    public static func layerPoint(_ point: CGPoint, frame: CGSize, delivered: Int, shown: Int, bounds: CGRect, flipped: Bool) -> CGPoint {
        var p = point
        let turns = (((shown - delivered) % 360) + 360) % 360
        switch turns {
        case 90: p = CGPoint(x: 1 - p.y, y: p.x)
        case 180: p = CGPoint(x: 1 - p.x, y: 1 - p.y)
        case 270: p = CGPoint(x: p.y, y: 1 - p.x)
        default: break
        }
        let sideways = ((shown % 360) + 360) % 360 == 90 || ((shown % 360) + 360) % 360 == 270
        let shownSize = sideways ? CGSize(width: frame.height, height: frame.width) : frame
        guard shownSize.width > 0, shownSize.height > 0, bounds.width > 0, bounds.height > 0 else { return bounds.origin }
        let scale = min(bounds.width / shownSize.width, bounds.height / shownSize.height)
        let video = CGSize(width: shownSize.width * scale, height: shownSize.height * scale)
        let x = bounds.minX + (bounds.width - video.width) / 2 + p.x * video.width
        let fromTop = (bounds.height - video.height) / 2 + p.y * video.height
        return CGPoint(x: x, y: flipped ? bounds.minY + fromTop : bounds.maxY - fromTop)
    }
}

/// Quyết định tự chụp như chế độ Batch của CamScanner, tách khỏi camera để kiểm được: giấy đứng yên đủ số khung,
/// bộ cắt thật bảo sẽ cắt, ảnh nét, đủ lớn, thì chụp đúng một lần; sau đó khóa cho tới khi giấy rời khung hay dời
/// nhiều, nên tờ chưa đổi không bị chụp lại (chỗ CamScanner bị chê). Khung lệch chỉ trừ một, tay run nhẹ không đếm lại từ đầu.
public struct AutoShootGate: Equatable, Sendable {
    public static let holdFrames = 6
    /// Góc dời tối đa giữa hai khung liên tiếp, theo phần của khung, để coi là đứng yên.
    public static let stableMovement: CGFloat = 0.008
    /// Dời quá chừng này so với lúc chụp thì coi là tờ khác.
    public static let rearmMovement: CGFloat = 0.25

    public private(set) var stableFrames = 0
    public private(set) var armed = true
    public private(set) var capturedQuad: CropQuad?
    private var previous: CropQuad?

    public init() {}

    public var hold: Double { Double(stableFrames) / Double(Self.holdFrames) }

    /// Một khung có giấy. `ready` là lời bộ cắt "sẽ cắt" cộng nét và đủ lớn. Trả true đúng một lần khi đủ điều kiện chụp.
    public mutating func frame(_ quad: CropQuad, ready: Bool) -> Bool {
        defer { previous = quad }
        if !armed, let capturedQuad, LiveOutline.movement(from: capturedQuad, to: quad) > Self.rearmMovement { armed = true }
        let moved = previous.map { LiveOutline.movement(from: $0, to: quad) } ?? .infinity
        if ready, moved <= Self.stableMovement {
            stableFrames = min(stableFrames + 1, Self.holdFrames)
        } else {
            stableFrames = max(stableFrames - 1, 0)
        }
        guard armed, stableFrames >= Self.holdFrames else { return false }
        markCaptured(quad)
        return true
    }

    /// Giấy rời khung: mở khóa và đếm lại.
    public mutating func lost() {
        armed = true
        stableFrames = 0
        previous = nil
    }

    /// Cổng đã bảo chụp nhưng đợt chụp chưa nhận (đang lưu ảnh trước, đang xem lớn): mở lại để cùng tờ đang yên
    /// tự chụp khi đợt sẵn sàng, không bắt người dùng xê dịch giấy. Đếm lại từ đầu nên không bắn liên tục.
    public mutating func rearm() {
        armed = true
        stableFrames = 0
        capturedQuad = nil
    }

    /// Sau mỗi lần chụp, tự hay bấm tay. Không biết tứ giác thì chỉ mở lại khi giấy rời khung.
    public mutating func markCaptured(_ quad: CropQuad?) {
        armed = false
        stableFrames = 0
        capturedQuad = quad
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
